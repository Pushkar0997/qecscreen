"""Zero-decoding circuit-level DEM structural features (M1-FEAT-02, INV-1).

Extracts fast structural proxies directly from Stim's undecomposed flattened
detector error model (``circuit.detector_error_model(decompose_errors=False).flattened()``)
without running any Monte Carlo sampling or decoding.

INV-1 hard rule: this module never reads ``true_*``, ``shots``, or ``failures``,
and never invokes a sampler or decoder. ``circuit_dem_features`` reads only the
code identity keys (``IDENTITY_KEYS``) and builds the circuit from the code
parameters alone.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import numpy as np
import stim

from qecscreen.circuits import build as circuits_build
from qecscreen.circuits import schedule as circuits_schedule
from qecscreen.codes import ids
from qecscreen.codes.distance import estimate_d_upper
from qecscreen.protocol import P_PILOT

__all__ = [
    "DEM_FEATURES",
    "circuit_dem_features",
    "dem_features_from_circuit",
]

_IDENTITY_KEYS = ("code_id", "construction_program_id", "params_json", "seed")

DEM_FEATURES = (
    "dem_num_detectors",
    "dem_num_observables",
    "dem_num_mechanisms",
    "dem_merged_mechanisms",
    "dem_total_error_prob",
    "dem_error_prob_per_qubit",
    "dem_hyperedge_degree_mean",
    "dem_hyperedge_degree_max",
    "dem_hyperedge_frac_gt2",
    "dem_obs_flip_frac",
    "dem_detector_degree_mean",
    "dem_detector_degree_max",
)


def dem_features_from_circuit(
    circuit: stim.Circuit,
    *,
    n_data_qubits: int | None = None,
) -> dict[str, float | int]:
    """Structural DEM proxies from ``circuit`` with zero sampling and zero decoding.

    Builds ``circuit.detector_error_model(decompose_errors=False).flattened()``
    (matching CONTRACT's ``dem_undecomposed_merge_by_symptom_v1`` DEM settings)
    and summarizes hyperedge degrees, symptom merging, observable-flip fraction,
    detector incidence degrees, and total error probability.
    """
    dem = circuit.detector_error_model(decompose_errors=False).flattened()
    num_detectors = int(dem.num_detectors)
    num_observables = int(dem.num_observables)

    num_mechanisms = 0
    total_error_prob = 0.0
    hyperedge_deg_sum = 0
    hyperedge_deg_max = 0
    hyperedge_gt2_count = 0
    obs_flip_count = 0
    merged_symptoms: set[tuple[tuple[int, ...], tuple[int, ...]]] = set()
    det_degrees = [0] * num_detectors

    for line in str(dem).splitlines():
        if not line.startswith("error("):
            continue
        num_mechanisms += 1
        rparen = line.find(")")
        total_error_prob += float(line[6:rparen])

        dets: set[int] = set()
        obs: set[int] = set()
        for tok in line[rparen + 1 :].split():
            c0 = tok[0]
            if c0 == "D":
                val = int(tok[1:])
                if val in dets:
                    dets.remove(val)
                else:
                    dets.add(val)
            elif c0 == "L":
                val = int(tok[1:])
                if val in obs:
                    obs.remove(val)
                else:
                    obs.add(val)

        deg = len(dets)
        hyperedge_deg_sum += deg
        if deg > hyperedge_deg_max:
            hyperedge_deg_max = deg
        if deg > 2:
            hyperedge_gt2_count += 1
        if obs:
            obs_flip_count += 1

        for d_idx in dets:
            det_degrees[d_idx] += 1

        merged_symptoms.add((tuple(sorted(dets)), tuple(sorted(obs))))

    denom_qubits = int(n_data_qubits) if n_data_qubits is not None else max(int(circuit.num_qubits), 1)
    if denom_qubits <= 0:
        raise ValueError(f"n_data_qubits must be >= 1; got {denom_qubits}")

    if num_mechanisms > 0:
        hyperedge_deg_mean = float(hyperedge_deg_sum / num_mechanisms)
        hyperedge_frac_gt2 = float(hyperedge_gt2_count / num_mechanisms)
        obs_flip_frac = float(obs_flip_count / num_mechanisms)
    else:
        hyperedge_deg_mean = 0.0
        hyperedge_frac_gt2 = 0.0
        obs_flip_frac = 0.0

    if num_detectors > 0:
        det_deg_arr = np.asarray(det_degrees, dtype=np.int64)
        det_deg_mean = float(det_deg_arr.mean())
        det_deg_max = int(det_deg_arr.max())
    else:
        det_deg_mean = 0.0
        det_deg_max = 0

    row: dict[str, float | int] = {
        "dem_num_detectors": num_detectors,
        "dem_num_observables": num_observables,
        "dem_num_mechanisms": num_mechanisms,
        "dem_merged_mechanisms": len(merged_symptoms),
        "dem_total_error_prob": float(total_error_prob),
        "dem_error_prob_per_qubit": float(total_error_prob / denom_qubits),
        "dem_hyperedge_degree_mean": hyperedge_deg_mean,
        "dem_hyperedge_degree_max": hyperedge_deg_max,
        "dem_hyperedge_frac_gt2": hyperedge_frac_gt2,
        "dem_obs_flip_frac": obs_flip_frac,
        "dem_detector_degree_mean": det_deg_mean,
        "dem_detector_degree_max": det_deg_max,
    }
    assert tuple(row) == DEM_FEATURES
    return row


def _build_circuit_for_record(
    identity: Mapping[str, Any],
    h_x: np.ndarray,
    h_z: np.ndarray,
    *,
    p: float,
    rounds: int,
) -> stim.Circuit:
    """Build a memory circuit for ``identity`` (BB via M0 builder; general CSS if available)."""
    program_id = str(identity["construction_program_id"])
    params = json.loads(identity["params_json"])
    if program_id.startswith("bb_v1"):
        return circuits_build.build_memory_circuit(params, p=p, rounds=rounds)

    build_css = getattr(circuits_build, "build_css_memory_circuit", None)
    edge_sched = getattr(circuits_schedule, "css_edge_color_schedule", None)
    if callable(build_css) and callable(edge_sched):
        sched = edge_sched(h_x, h_z)
        return build_css(h_x, h_z, sched, p=p, rounds=rounds, memory_basis="Z")

    raise NotImplementedError(
        f"General CSS circuit builder is not available for construction_program_id={program_id!r}"
    )


def circuit_dem_features(
    record: Mapping[str, Any],
    *,
    p: float = P_PILOT,
    rounds: int | None = None,
    d_upper: int | None = None,
) -> dict[str, float | int]:
    """Zero-decoding DEM features for the code identified by ``record`` (INV-1).

    Reads only ``code_id``, ``construction_program_id``, ``params_json``, and
    ``seed`` from ``record``. Uses ``rounds`` if given, otherwise ``d_upper``
    (or ``estimate_d_upper`` at ``record['seed']``, matching CONTRACT's
    ``r = d_upper`` rule).
    """
    identity = {key: record[key] for key in _IDENTITY_KEYS}
    h_x, h_z = ids.regenerate(identity)
    n = int(h_x.shape[1])
    if rounds is not None:
        r = int(rounds)
    elif d_upper is not None:
        r = int(d_upper)
    else:
        r, _ = estimate_d_upper(h_x, h_z, seed=int(identity["seed"]))
    circuit = _build_circuit_for_record(identity, h_x, h_z, p=p, rounds=r)
    return dem_features_from_circuit(circuit, n_data_qubits=n)
