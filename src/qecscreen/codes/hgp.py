"""Hypergraph product (HGP) code generator (Tillich & Zemor 2014).

Construction: given two binary classical parity-check matrices
``H_1`` of shape ``(m_1, n_1)`` and ``H_2`` of shape ``(m_2, n_2)`` (``uint8``
in ``{0, 1}``):

    H_X = [H_1 (x) I_{n_2}  |  I_{m_1} (x) H_2^T]
    H_Z = [I_{n_1} (x) H_2  |  H_1^T (x) I_{m_2}]

where ``(x)`` is the Kronecker product. The resulting quantum CSS code has
``n = n_1 * n_2 + m_1 * m_2`` physical qubits, ``m_x = m_1 * n_2`` X checks,
``m_z = n_1 * m_2`` Z checks, and exact structural CSS commutation
``H_X H_Z^T = H_1 (x) H_2^T + H_1 (x) H_2^T = 0 (mod 2)``.

Parameterized classical base matrices use rectangular circulant/banded
specifications ``(m, n, shifts)`` where row ``r in 0..m-1`` has 1s at
``(r + s) mod n`` XOR-summed over ``shifts``. That keeps ``params_json``
compact and 100% bit-identically regenerable (INV-7), while supporting both
symmetric (``H_1 == H_2``) and asymmetric (``H_1 != H_2``) CSS codes.
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np

from qecscreen.codes.distance import estimate_d_upper
from qecscreen.codes.validate import InvalidCodeError, validate

__all__ = [
    "PROGRAM_PREFIX",
    "MIN_D_UPPER",
    "HGP_TEMPLATES",
    "classical_circulant",
    "hgp_from_matrices",
    "generate",
    "admissible_hgp_codes",
]

PROGRAM_PREFIX = "hgp_v1"
MIN_D_UPPER = 3

# Each template tuple: (name, shifts1, m1_offset, shifts2, m2_offset, symmetric)
# where m_i = n_i - m_i_offset (1 <= m_i <= n_i).
# Includes symmetric (H_1 == H_2) and asymmetric (H_1 != H_2) templates.
HGP_TEMPLATES: list[tuple[str, list[int], int, list[int], int, bool]] = [
    ("sym_surface_2_2", [0, 1], 1, [0, 1], 1, True),
    ("sym_toric_2_2", [0, 1], 0, [0, 1], 0, True),
    ("sym_cyc_3_3", [0, 1, 3], 3, [0, 1, 3], 3, True),
    ("sym_cyc_3_3b", [0, 1, 2], 2, [0, 1, 2], 2, True),
    ("sym_cyc_4_4", [0, 1, 2, 4], 3, [0, 1, 2, 4], 3, True),
    ("asym_rep_wt3", [0, 1], 1, [0, 1, 3], 3, False),
    ("asym_tor_wt3", [0, 1], 0, [0, 1, 2], 2, False),
    ("asym_wt3_wt4", [0, 1, 3], 3, [0, 1, 2, 4], 3, False),
    ("asym_rep_wt4", [0, 1], 1, [0, 1, 2, 4], 3, False),
    ("asym_rect_2_2", [0, 1], 1, [0, 1], 1, False),
]


def _check_binary_matrix(mat: np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(mat)
    if arr.dtype == np.bool_ or not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(
            f"{name} must be an integer array with values in {{0, 1}}; got dtype {arr.dtype}"
        )
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        raise ValueError(f"{name} must be a non-empty 2-D matrix; got shape {arr.shape}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError(f"{name} must contain only 0 and 1 over GF(2)")
    return arr.astype(np.uint8, copy=False)


def classical_circulant(m: int, n: int, shifts: Sequence[int]) -> np.ndarray:
    """Build an ``(m, n)`` binary parity-check matrix with row ``r`` at ``(r + s) % n``."""
    if isinstance(m, bool) or not isinstance(m, (int, np.integer)) or int(m) <= 0:
        raise ValueError(f"m must be a positive integer; got m={m!r}")
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or int(n) <= 0:
        raise ValueError(f"n must be a positive integer; got n={n!r}")
    if not shifts:
        raise ValueError("shifts must be non-empty")

    m_int, n_int = int(m), int(n)
    mat = np.zeros((m_int, n_int), dtype=np.uint8)
    rows = np.arange(m_int)
    for s in shifts:
        mat[rows, (rows + int(s)) % n_int] ^= 1
    return mat


def hgp_from_matrices(
    h1: np.ndarray, h2: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Construct the Tillich-Zemor hypergraph product ``(H_X, H_Z)`` of ``h1`` and ``h2``."""
    a = _check_binary_matrix(h1, "h1")
    b = _check_binary_matrix(h2, "h2")
    m1, n1 = a.shape
    m2, n2 = b.shape

    eye_n2 = np.eye(n2, dtype=np.uint8)
    eye_m1 = np.eye(m1, dtype=np.uint8)
    eye_n1 = np.eye(n1, dtype=np.uint8)
    eye_m2 = np.eye(m2, dtype=np.uint8)

    h_x = np.hstack([np.kron(a, eye_n2), np.kron(eye_m1, b.T)]).astype(np.uint8)
    h_z = np.hstack([np.kron(eye_n1, b), np.kron(a.T, eye_m2)]).astype(np.uint8)
    return h_x, h_z


def generate(
    m1: int,
    n1: int,
    shifts1: Sequence[int],
    m2: int,
    n2: int,
    shifts2: Sequence[int],
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate an HGP code from two parameterized classical circulant matrices.

    Parameters
    ----------
    m1, n1, shifts1:
        Parameters for the first classical parity-check matrix ``H_1``.
    m2, n2, shifts2:
        Parameters for the second classical parity-check matrix ``H_2``.
    seed:
        Accepted for interface consistency with ``ids.regenerate``. The
        construction is deterministic and consumes no randomness.

    Returns
    -------
    (H_X, H_Z):
        Two ``uint8`` arrays in ``{0, 1}`` with ``n = n1*n2 + m1*m2`` columns.
    """
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise ValueError(f"seed must be an int; got {type(seed)}")
    h1 = classical_circulant(m1, n1, shifts1)
    h2 = classical_circulant(m2, n2, shifts2)
    return hgp_from_matrices(h1, h2)


def _has_shift_cancellation(n: int, shifts: Sequence[int]) -> bool:
    reduced = [int(s) % n for s in shifts]
    return len(reduced) != len(set(reduced))


def admissible_hgp_codes(
    budget: int, *, min_d_upper: int = MIN_D_UPPER
) -> list[dict[str, Any]]:
    """Enumerate admissible symmetric and asymmetric HGP codes with ``n <= budget``.

    Every emitted code passes ``validate(h_x, h_z)`` (INV-8) and satisfies
    ``estimate_d_upper(h_x, h_z, seed=0) >= min_d_upper``.
    """
    if budget < 13:
        raise ValueError(
            f"budget={budget} is too small for any d_upper>=3 HGP code (needs >= 13)"
        )
    out: list[dict[str, Any]] = []
    for name, s1, off1, s2, off2, symmetric in HGP_TEMPLATES:
        pid = f"{PROGRAM_PREFIX}_{name}"
        min_n1 = max(3, max(s1) + 1, off1 + 1)
        min_n2 = max(3, max(s2) + 1, off2 + 1)
        for n1 in range(min_n1, budget + 1):
            m1 = n1 - off1
            if m1 < 1 or _has_shift_cancellation(n1, s1):
                continue
            if n1 * min_n2 + m1 * (min_n2 - off2) > budget:
                break
            n2_values = [n1] if symmetric else range(min_n2, budget + 1)
            for n2 in n2_values:
                if name == "asym_rect_2_2" and n1 >= n2:
                    continue
                m2 = n2 - off2
                if m2 < 1 or _has_shift_cancellation(n2, s2):
                    continue
                if n1 * n2 + m1 * m2 > budget:
                    break
                h_x, h_z = generate(m1, n1, s1, m2, n2, s2, seed=0)
                try:
                    n, k = validate(h_x, h_z)
                except InvalidCodeError:
                    continue
                d_upper, _ = estimate_d_upper(h_x, h_z, seed=0)
                if d_upper >= min_d_upper:
                    out.append(
                        {
                            "m1": m1,
                            "n1": n1,
                            "shifts1": list(s1),
                            "m2": m2,
                            "n2": n2,
                            "shifts2": list(s2),
                            "construction_program_id": pid,
                            "n": n,
                            "k": k,
                            "d_upper": d_upper,
                        }
                    )
    return out
