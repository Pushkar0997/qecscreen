"""Tanner-graph features of CSS check matrices (M0-FEAT-01, M1-FEAT-01).

Each check type has its own Tanner graph: the bipartite graph of ``H_X``
(qubits and X checks), and separately of ``H_Z``. Every M0 graph feature is
computed on each and stored twice, as ``<name>_x`` and ``<name>_z``. The
stacked graph of ``[H_X; H_Z]`` is not used: an X check and a Z check overlap
on an even number of qubits (CSS commutation), so its 4-cycles are forced in
every nontrivial CSS code. They say nothing about a code beyond that it is CSS.

The single-matrix functions here take one matrix ``h`` (checks x qubits,
CONTRACT orientation). Every check and every qubit is a vertex.

Cycles (M0-FEAT-02) are simple cycles, each counted once as a subgraph, not
once per starting vertex or direction. A Tanner graph is bipartite, so every
cycle has even length and alternates check, qubit. ``girth`` is the length of
the shortest cycle; a graph with no cycle has no girth and stores null
(CONTRACT: explicit nulls).

Spectral (M0-FEAT-04): ``lambda2`` is the second-smallest eigenvalue of the
normalised Laplacian ``I - D^-1/2 A D^-1/2``. It is 0 exactly when the graph
is disconnected, and is then stored as 0 (owner, 2026-10-01) without an
eigensolve, so a vertex of degree 0, where ``D^-1/2`` is undefined, never
reaches one. ``n_components`` is the number of connected components.

Extended Tanner features (M1-FEAT-01): ``extended_tanner_features(h_x, h_z)``
adds check-overlap off-diagonal statistics (trapping-set / 4-cycle density
proxies) and scale-invariant structural ratios (``rate_k_over_n``,
``d_upper_over_sqrt_n`` per INV-5, per-qubit cycle densities, and
``check_weight_xz_ratio`` for asymmetric CSS families).
"""

from __future__ import annotations

import math
from typing import Any

import networkx as nx
import numpy as np

from qecscreen.codes.distance import estimate_d_upper
from qecscreen.codes.validate import validate

__all__ = [
    "EXTENDED_TANNER_FEATURES",
    "cycle_counts",
    "extended_tanner_features",
    "graph_features",
    "tanner_graph",
]

EXTENDED_TANNER_FEATURES = (
    "overlap_max_x",
    "overlap_max_z",
    "overlap_mean_x",
    "overlap_mean_z",
    "overlap_ge2_frac_x",
    "overlap_ge2_frac_z",
    "rate_k_over_n",
    "d_upper_over_sqrt_n",
    "cycle4_per_qubit_x",
    "cycle4_per_qubit_z",
    "cycle6_per_qubit_x",
    "cycle6_per_qubit_z",
    "check_weight_xz_ratio",
)


def _qubit_degree(h: np.ndarray) -> dict[str, Any]:
    """Qubit degree in the graph: the number of checks of this type a qubit is in."""
    degree = h.sum(axis=0, dtype=np.int64)
    return {
        "qubit_degree_min": int(degree.min()),
        "qubit_degree_max": int(degree.max()),
        "qubit_degree_mean": float(degree.mean()),
    }


def tanner_graph(h: np.ndarray) -> nx.Graph:
    """Qubits are vertices ``0..n-1``, checks ``n..n+m-1``; one edge per 1 in ``h``."""
    m, n = h.shape
    graph = nx.Graph()
    graph.add_nodes_from(range(n + m))
    checks, qubits = np.nonzero(h)
    graph.add_edges_from(zip(qubits.tolist(), (n + checks).tolist()))
    return graph


def cycle_counts(h: np.ndarray) -> tuple[int, int]:
    """``(4-cycles, 6-cycles)`` of the Tanner graph of ``h``, each simple cycle once.

    With ``O = h h^T`` (qubits two checks share) and ``T[a,b,c]`` (qubits three
    checks share): a 4-cycle is two checks and two shared qubits, so there are
    ``sum_{a<b} C(O_ab, 2)``. A 6-cycle is three checks ``a, b, c`` and three
    distinct qubits, one shared by each pair. Of the ``O_ab O_bc O_ca`` choices,
    inclusion-exclusion removes those reusing a qubit, which must lie in all
    three: ``O_ab O_bc O_ca - T (O_ab + O_bc + O_ca) + 2T``. Each 6-cycle is
    one unordered triple of checks and one such choice.
    """
    hi = h.astype(np.int64)
    o = hi @ hi.T
    m = o.shape[0]
    upper = np.triu_indices(m, 1)
    four = int((o[upper] * (o[upper] - 1) // 2).sum())

    t = np.einsum("aq,bq,cq->abc", hi, hi, hi)
    o_ab, o_bc, o_ca = o[:, :, None], o[None, :, :], o.T[:, None, :]
    choices = o_ab * o_bc * o_ca - t * (o_ab + o_bc + o_ca) + 2 * t
    a, b, c = np.ogrid[:m, :m, :m]
    distinct = (a != b) & (b != c) & (a != c)
    ordered = int(choices[distinct].sum())  # each unordered triple 3! times
    if ordered % 6:  # pragma: no cover - an identity, not a data condition
        raise AssertionError(f"ordered 6-cycle count {ordered} is not a multiple of 6")
    return four, ordered // 6


def _cycles(h: np.ndarray) -> dict[str, Any]:
    four, six = cycle_counts(h)
    if four:
        girth: int | None = 4
    elif six:
        girth = 6
    else:
        g = nx.girth(tanner_graph(h))
        girth = None if g == float("inf") else int(g)
    return {"cycle4_count": four, "cycle6_count": six, "girth": girth}


def _spectral(h: np.ndarray) -> dict[str, Any]:
    graph = tanner_graph(h)
    components = nx.number_connected_components(graph)
    if components > 1:
        return {"lambda2": 0.0, "n_components": components}
    m, n = h.shape
    adjacency = np.zeros((n + m, n + m))
    adjacency[:n, n:] = h.T
    adjacency[n:, :n] = h
    inv_sqrt = 1.0 / np.sqrt(adjacency.sum(axis=1))
    laplacian = np.eye(n + m) - inv_sqrt[:, None] * adjacency * inv_sqrt[None, :]
    eigenvalues = np.linalg.eigvalsh(laplacian)  # ascending
    return {"lambda2": float(eigenvalues[1]), "n_components": components}


def graph_features(h: np.ndarray) -> dict[str, Any]:
    """Every Tanner-graph feature of ``h``, unsuffixed; the caller adds ``_x`` / ``_z``."""
    return {**_qubit_degree(h), **_cycles(h), **_spectral(h)}


def _overlap_stats(h: np.ndarray) -> tuple[int, float, float]:
    """Off-diagonal check-overlap stats ``(max, mean, frac_ge2)`` from ``O = h @ h.T``."""
    hi = h.astype(np.int64)
    m = hi.shape[0]
    if m < 2:
        return 0, 0.0, 0.0
    o = hi @ hi.T
    upper = o[np.triu_indices(m, 1)]
    return int(upper.max()), float(upper.mean()), float((upper >= 2).mean())


def extended_tanner_features(
    h_x: np.ndarray,
    h_z: np.ndarray,
    *,
    d_upper: int | None = None,
    seed: int = 0,
    cycle4_x: int | None = None,
    cycle6_x: int | None = None,
    cycle4_z: int | None = None,
    cycle6_z: int | None = None,
) -> dict[str, Any]:
    """Scale-invariant Tanner and check-overlap features for CSS pair ``(h_x, h_z)`` (M1-FEAT-01).

    Computes off-diagonal check-overlap statistics (trapping-set / 4-cycle
    density proxies), normalized code rate ``k / n``, INV-5 distance ratio
    ``d_upper / sqrt(n)``, per-qubit 4- and 6-cycle densities, and the X/Z
    mean check-weight ratio. Optional precomputed ``d_upper`` and cycle counts
    avoid redundant work when called from ``compute_features_m1``.
    """
    n, k = validate(h_x, h_z)  # INV-8: k via GF(2) rank
    if d_upper is None:
        d_upper_val, _ = estimate_d_upper(h_x, h_z, seed=seed)
    else:
        d_upper_val = int(d_upper)

    if cycle4_x is None or cycle6_x is None:
        c4_x, c6_x = cycle_counts(h_x)
    else:
        c4_x, c6_x = int(cycle4_x), int(cycle6_x)

    if cycle4_z is None or cycle6_z is None:
        c4_z, c6_z = cycle_counts(h_z)
    else:
        c4_z, c6_z = int(cycle4_z), int(cycle6_z)

    omax_x, omean_x, oge2_x = _overlap_stats(h_x)
    omax_z, omean_z, oge2_z = _overlap_stats(h_z)

    wx_mean = float(h_x.sum(axis=1, dtype=np.int64).mean())
    wz_mean = float(h_z.sum(axis=1, dtype=np.int64).mean())
    if wz_mean <= 0.0:
        raise ValueError("H_Z has zero mean check weight; cannot form check_weight_xz_ratio")

    row = {
        "overlap_max_x": omax_x,
        "overlap_max_z": omax_z,
        "overlap_mean_x": omean_x,
        "overlap_mean_z": omean_z,
        "overlap_ge2_frac_x": oge2_x,
        "overlap_ge2_frac_z": oge2_z,
        "rate_k_over_n": float(k / n),
        "d_upper_over_sqrt_n": float(d_upper_val / math.sqrt(n)),
        "cycle4_per_qubit_x": float(c4_x / n),
        "cycle4_per_qubit_z": float(c4_z / n),
        "cycle6_per_qubit_x": float(c6_x / n),
        "cycle6_per_qubit_z": float(c6_z / n),
        "check_weight_xz_ratio": float(wx_mean / wz_mean),
    }
    assert tuple(row) == EXTENDED_TANNER_FEATURES
    return row
