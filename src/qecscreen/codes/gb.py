"""Generalized bicycle (GB) code generator (Kovalev & Pryadko 2013; Panteleev & Kalachev 2021).

Construction: let ``S_l`` be the ``l x l`` cyclic shift permutation matrix over
GF(2) mapping ``r -> (r + 1) mod l``. Given two check polynomials
``A(x) = sum_{e in a_exps} S_l^e`` and ``B(x) = sum_{e in b_exps} S_l^e``
(summed mod 2):

    H_X = [A | B]
    H_Z = [B^T | A^T]

All circulants over Z_l commute (``A B = B A``), so ``H_X H_Z^T = A B + B A = 0``
over GF(2) structurally. Code validity and logical qubit count ``k`` are still
verified via ``qecscreen.codes.validate.validate`` (INV-8) during admission.
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np

from qecscreen.codes.distance import estimate_d_upper
from qecscreen.codes.validate import InvalidCodeError, validate

__all__ = [
    "PROGRAM_PREFIX",
    "MIN_D_UPPER",
    "GB_TEMPLATES",
    "has_monomial_cancellation",
    "template_key",
    "generate",
    "admissible_gb_codes",
]

PROGRAM_PREFIX = "gb_v1"
MIN_D_UPPER = 3
_MIN_L = 4

# Canonical polynomial templates spanning weights 3..5 (check weights 6..10).
# Every template is structurally distinct under A/B swap and cyclic shift
# (verified via template_key) and produces non-cancelling, d_upper >= 3 codes.
GB_TEMPLATES: list[tuple[str, list[int], list[int]]] = [
    ("wt3_3_p3a", [0, 1, 2], [0, 1, 5]),
    ("wt3_3_p3b", [0, 1, 5], [0, 4, 5]),
    ("wt3_3_p7", [0, 1, 3], [0, 2, 6]),
    ("wt3_4_p3", [0, 1, 2], [0, 1, 3, 4]),
    ("wt3_5_p3", [0, 1, 5], [0, 3, 4, 5, 6]),
    ("wt4_4_ev1", [0, 1, 3, 4], [0, 1, 2, 5]),
    ("wt4_4_ev2", [0, 2, 5, 7], [0, 1, 4, 6]),
    ("wt4_4_pk48", [0, 2, 8, 15], [0, 2, 12, 17]),  # Panteleev-Kalachev [[48,6,8]] shape
    ("wt4_5_p3", [0, 1, 3, 4], [0, 1, 2, 4, 7]),
    ("wt5_5_p5", [0, 1, 2, 3, 4], [0, 2, 4, 6, 8]),
]


def _translate_to_origin(exps: Sequence[int]) -> tuple[int, ...]:
    lo = min(exps)
    return tuple(sorted(int(e) - int(lo) for e in exps))


def template_key(
    a_exps: Sequence[int], b_exps: Sequence[int]
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Canonical form of a GB template under A/B swap and monomial shift."""
    a = _translate_to_origin(a_exps)
    b = _translate_to_origin(b_exps)
    return min((a, b), (b, a))


def has_monomial_cancellation(
    l: int, a_exps: Sequence[int], b_exps: Sequence[int]
) -> bool:
    """Return True if two monomials in A or in B collapse modulo ``l``."""
    if l <= 0:
        raise ValueError(f"l must be a positive integer; got l={l}")
    a_mod = [int(e) % l for e in a_exps]
    if len(a_mod) != len(set(a_mod)):
        return True
    b_mod = [int(e) % l for e in b_exps]
    return len(b_mod) != len(set(b_mod))


def _circulant_matrix(l: int, exps: Sequence[int]) -> np.ndarray:
    """GF(2) sum (XOR) of cyclic shift matrices ``S_l^e`` for ``e in exps``."""
    mat = np.zeros((l, l), dtype=np.uint8)
    rows = np.arange(l)
    for e in exps:
        mat[rows, (rows + int(e)) % l] ^= 1
    return mat


def generate(
    l: int,
    a_exps: Sequence[int],
    b_exps: Sequence[int],
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate a Generalized Bicycle code's parity-check matrices ``(H_X, H_Z)``.

    Parameters
    ----------
    l:
        Cyclic group order. The code has ``n = 2 * l`` physical qubits and ``l``
        checks of each type.
    a_exps, b_exps:
        Integer exponents of ``A(x)`` and ``B(x)`` over ``F_2[x] / (x^l - 1)``.
    seed:
        Accepted for interface consistency with ``ids.regenerate``. The
        construction is deterministic and consumes no randomness.

    Returns
    -------
    (H_X, H_Z):
        Two ``(l, 2*l)`` ``uint8`` arrays with entries in ``{0, 1}``.
    """
    if isinstance(l, bool) or not isinstance(l, (int, np.integer)) or int(l) <= 0:
        raise ValueError(f"l must be a positive integer; got l={l!r}")
    if not a_exps or not b_exps:
        raise ValueError("a_exps and b_exps must each be non-empty")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise ValueError(f"seed must be an int; got {type(seed)}")

    l_int = int(l)
    a = _circulant_matrix(l_int, a_exps)
    b = _circulant_matrix(l_int, b_exps)
    h_x = np.hstack([a, b]).astype(np.uint8)
    h_z = np.hstack([b.T, a.T]).astype(np.uint8)
    return h_x, h_z


def admissible_gb_codes(
    budget: int, *, min_d_upper: int = MIN_D_UPPER
) -> list[dict[str, Any]]:
    """Enumerate every admissible, non-cancelling GB code with ``n = 2*l <= budget``.

    Every emitted code passes ``validate(h_x, h_z)`` (INV-8), has no monomial
    cancellation modulo ``l``, and satisfies ``estimate_d_upper(h_x, h_z, seed=0)
    >= min_d_upper``.
    """
    if budget < 2 * _MIN_L:
        raise ValueError(
            f"budget={budget} is too small for minimum l={_MIN_L} (needs >= {2 * _MIN_L})"
        )
    max_l = budget // 2
    out: list[dict[str, Any]] = []
    for name, a_exps, b_exps in GB_TEMPLATES:
        pid = f"{PROGRAM_PREFIX}_{name}"
        for l in range(_MIN_L, max_l + 1):
            if has_monomial_cancellation(l, a_exps, b_exps):
                continue
            h_x, h_z = generate(l, a_exps, b_exps, seed=0)
            try:
                n, k = validate(h_x, h_z)
            except InvalidCodeError:
                continue
            d_upper, _ = estimate_d_upper(h_x, h_z, seed=0)
            if d_upper >= min_d_upper:
                out.append(
                    {
                        "l": l,
                        "a_exps": list(a_exps),
                        "b_exps": list(b_exps),
                        "construction_program_id": pid,
                        "n": n,
                        "k": k,
                        "d_upper": d_upper,
                    }
                )
    return out
