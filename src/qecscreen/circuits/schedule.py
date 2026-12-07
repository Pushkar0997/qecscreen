"""Syndrome-extraction schedules for BB and general CSS codes (D-025, M1-CIRC-01).

Two schedules live here:

1. ``bb_schedule`` (``bb_monomial_matching_xz_phased_v2``): M0's frozen BB-only
   monomial-matching schedule. Kept untouched so every M0 circuit and label is
   byte-identical.
2. ``css_edge_color_schedule`` (``css_edge_color_xz_phased_v1``): M1's general
   deterministic Konig-minimum bipartite edge-coloring X-then-Z phased CSS
   scheduler for arbitrary CSS parity-check matrices ``(H_X, H_Z)`` (BB, GB,
   symmetric and asymmetric HGP).

In both schedules, X checks and Z checks are extracted in separate phases, X
first, and never interleaved. Within one check type all CNOTs point the same
way and commute, so layer order inside a phase cannot change what is measured.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from qecscreen.codes.bb import _monomial_matrix, generate
from qecscreen.protocol import SCHEDULING

__all__ = [
    "CSS_EDGE_COLOR_SCHEDULING",
    "Schedule",
    "bb_schedule",
    "css_edge_color_schedule",
    "verify_schedule_matches",
]

CSS_EDGE_COLOR_SCHEDULING = "css_edge_color_xz_phased_v1"

# One layer: (check index within its type, data qubit), at most one edge per vertex.
Layer = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Schedule:
    """CNOT layers for one round. ``x_layers`` run before ``z_layers``."""

    x_layers: tuple[Layer, ...]
    z_layers: tuple[Layer, ...]
    method: str = SCHEDULING

    @property
    def depth(self) -> int:
        """CNOT layers per round."""
        return len(self.x_layers) + len(self.z_layers)


def _matching(perm: np.ndarray, offset: int) -> Layer:
    """Layer for one permutation matrix: row ``c`` pairs with its single 1."""
    return tuple((c, offset + int(np.flatnonzero(perm[c])[0])) for c in range(perm.shape[0]))


def bb_schedule(
    l: int,
    m: int,
    a_exps: Sequence[tuple[int, int]],
    b_exps: Sequence[tuple[int, int]],
) -> Schedule:
    """The ``bb_monomial_matching_xz_phased_v2`` schedule for a BB code.

    Raises if the layers do not reproduce ``generate``'s ``H_X`` and ``H_Z``
    edge for edge, e.g. when a polynomial repeats a monomial and two terms
    cancel over GF(2). A schedule that measures something other than the
    checks would still produce a circuit, and a plausible LER.
    """
    lm = l * m
    a = [_monomial_matrix(l, m, i, j) for i, j in a_exps]
    b = [_monomial_matrix(l, m, i, j) for i, j in b_exps]

    x_layers = tuple(_matching(p, 0) for p in a) + tuple(_matching(p, lm) for p in b)
    z_layers = tuple(_matching(p.T, 0) for p in b) + tuple(_matching(p.T, lm) for p in a)

    h_x, h_z = generate(l, m, a_exps, b_exps, seed=0)
    for name, layers, h in (("X", x_layers, h_x), ("Z", z_layers, h_z)):
        rebuilt = np.zeros_like(h)
        for layer in layers:
            for c, q in layer:
                rebuilt[c, q] += 1
        if not np.array_equal(rebuilt, h):
            raise ValueError(
                f"{name}-phase layers do not reproduce H_{name} edge for edge; a "
                "polynomial likely repeats a monomial. This schedule cannot "
                "extract that code's checks (D-025)."
            )
    return Schedule(x_layers=x_layers, z_layers=z_layers)


def _as_binary_2d(mat: np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(mat)
    if arr.dtype == np.bool_ or not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"{name} must be an integer array in {{0, 1}}; got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2-D; got shape {arr.shape}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError(f"{name} must contain only 0 and 1")
    return arr.astype(np.uint8, copy=False)


def _max_bipartite_degree(h: np.ndarray) -> int:
    if h.size == 0:
        return 0
    return max(int(h.sum(axis=1).max()), int(h.sum(axis=0).max()))


def _konig_bipartite_edge_coloring(h: np.ndarray) -> tuple[Layer, ...]:
    """Deterministic Konig-minimum edge coloring of the bipartite graph of ``h``.

    Uses Kempe-chain alternating-path recoloring in deterministic row-major
    edge order. By Konig's line coloring theorem for bipartite graphs, this
    always produces exactly ``Delta = max(max_row_weight, max_col_weight)``
    edge-disjoint matchings.
    """
    m, n = h.shape
    delta = _max_bipartite_degree(h)
    if delta == 0:
        return ()

    color_u: list[dict[int, int]] = [{} for _ in range(m)]
    color_v: list[dict[int, int]] = [{} for _ in range(n)]

    for u in range(m):
        for v in np.flatnonzero(h[u]):
            v_int = int(v)
            chosen: int | None = None
            for c in range(delta):
                if c not in color_u[u] and c not in color_v[v_int]:
                    chosen = c
                    break
            if chosen is not None:
                color_u[u][chosen] = v_int
                color_v[v_int][chosen] = u
                continue

            # No common free color: find smallest free color c1 at u and c2 at v,
            # then swap along the maximal (c1, c2) alternating Kempe path from v.
            c1 = next(c for c in range(delta) if c not in color_u[u])
            c2 = next(c for c in range(delta) if c not in color_v[v_int])

            path: list[tuple[int, int, int]] = []
            curr_v = v_int
            while c1 in color_v[curr_v]:
                next_u = color_v[curr_v][c1]
                path.append((next_u, curr_v, c1))
                if c2 not in color_u[next_u]:
                    break
                next_v = color_u[next_u][c2]
                path.append((next_u, next_v, c2))
                curr_v = next_v

            for pu, pv, col in path:
                del color_u[pu][col]
                del color_v[pv][col]
            for pu, pv, col in path:
                new_col = c2 if col == c1 else c1
                color_u[pu][new_col] = pv
                color_v[pv][new_col] = pu

            color_u[u][c1] = v_int
            color_v[v_int][c1] = u

    return tuple(
        tuple((u, color_u[u][c]) for u in range(m) if c in color_u[u])
        for c in range(delta)
    )


def verify_schedule_matches(
    h_x: np.ndarray, h_z: np.ndarray, schedule: Schedule
) -> None:
    """Verify ``schedule`` is a valid matching decomposition of ``(h_x, h_z)``."""
    hx = _as_binary_2d(h_x, "h_x")
    hz = _as_binary_2d(h_z, "h_z")
    if hx.shape[1] != hz.shape[1]:
        raise ValueError(
            f"h_x has {hx.shape[1]} columns but h_z has {hz.shape[1]}"
        )
    for name, layers, h in (("X", schedule.x_layers, hx), ("Z", schedule.z_layers, hz)):
        m, n = h.shape
        rebuilt = np.zeros_like(h, dtype=np.int64)
        for layer_idx, layer in enumerate(layers):
            seen_checks: set[int] = set()
            seen_data: set[int] = set()
            for c, q in layer:
                if not (0 <= c < m) or not (0 <= q < n):
                    raise ValueError(
                        f"{name}-phase layer {layer_idx} contains out-of-bounds edge ({c}, {q}) "
                        f"for shape {(m, n)}"
                    )
                if c in seen_checks or q in seen_data:
                    raise ValueError(
                        f"{name}-phase layer {layer_idx} is not a valid matching: "
                        f"duplicate vertex in edge ({c}, {q})"
                    )
                seen_checks.add(c)
                seen_data.add(q)
                rebuilt[c, q] += 1
        if not np.array_equal(rebuilt, h):
            raise ValueError(
                f"{name}-phase layers do not reproduce H_{name} edge for edge"
            )


def css_edge_color_schedule(h_x: np.ndarray, h_z: np.ndarray) -> Schedule:
    """Deterministic Konig-minimum X-then-Z phased CSS schedule for arbitrary ``(H_X, H_Z)``.

    Produces ``Delta(H_X)`` X-phase matching layers followed by ``Delta(H_Z)``
    Z-phase matching layers, and verifies matching validity and edge-for-edge
    reconstruction of ``H_X`` and ``H_Z`` before returning.
    """
    hx = _as_binary_2d(h_x, "h_x")
    hz = _as_binary_2d(h_z, "h_z")
    if hx.shape[1] != hz.shape[1]:
        raise ValueError(
            f"h_x has {hx.shape[1]} columns but h_z has {hz.shape[1]}"
        )

    x_layers = _konig_bipartite_edge_coloring(hx)
    z_layers = _konig_bipartite_edge_coloring(hz)
    sched = Schedule(
        x_layers=x_layers,
        z_layers=z_layers,
        method=CSS_EDGE_COLOR_SCHEDULING,
    )
    verify_schedule_matches(hx, hz, sched)
    expected_depth = _max_bipartite_degree(hx) + _max_bipartite_degree(hz)
    if sched.depth != expected_depth:  # pragma: no cover - impossible by Konig's theorem
        raise RuntimeError(
            f"schedule depth {sched.depth} != Konig minimum {expected_depth}"
        )
    return sched
