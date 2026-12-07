"""Tests for M1-FEAT-01..03: extended Tanner features, zero-decoding DEM features, and m1_features_v1."""

from __future__ import annotations

import math
import time
from collections.abc import Mapping

import numpy as np
import pandas as pd
import pytest

from qecscreen.circuits.build import build_memory_circuit
from qecscreen.codes import ids
from qecscreen.codes.bb import generate as generate_bb
from qecscreen.features import (
    DEM_FEATURES,
    EXTENDED_TANNER_FEATURES,
    FEATURE_COLUMNS,
    FEATURE_SET,
    IDENTITY_KEYS,
    M1_FEATURE_COLUMNS,
    M1_FEATURE_SET,
    circuit_dem_features,
    code_features,
    code_features_m1,
    compute_features,
    compute_features_m1,
    dem_features_from_circuit,
    extended_tanner_features,
    write_features_m1,
)
from qecscreen.protocol import P_PILOT

REFERENCE = ("bb_v1_sym_3_3", 6, 6, [(3, 0), (0, 1), (0, 2)], [(0, 3), (1, 0), (2, 0)])  # [[72,12,6]]
SMALL = ("bb_v1_pair_2_2", 2, 3, [(1, 0), (0, 2)], [(0, 1), (2, 0)])  # [[12,2,<=3]]
LARGE_TRI = ("bb_v1_tri_3_3", 12, 3, [(1, 0), (0, 1), (1, 1)], [(0, 0), (2, 1), (1, 2)])  # [[72,4,<=6]]

MEASUREMENT_ONLY = {
    "shots": 40960,
    "failures": 3,
    "true_ler": 0.25,
    "true_ler_ub": 0.5,
    "true_ler_ci_low": 0.1,
    "true_ler_ci_high": 0.9,
    "censored": True,
    "decode_seconds": 1.0,
    "protocol_hash": "a" * 64,
    "p": 0.002,
    "rounds": 6,
}


def _record(program, l, m, a_exps, b_exps, seed=0):
    pj = ids.params_json(l, m, a_exps, b_exps)
    return {
        "code_id": ids.code_id(program, pj),
        "construction_program_id": program,
        "params_json": pj,
        "seed": seed,
    }


class _SpyRecord(Mapping):
    def __init__(self, data):
        self._data = dict(data)
        self.read: list[str] = []

    def __getitem__(self, key):
        self.read.append(key)
        return self._data[key]

    def __iter__(self):
        self.read.append("<iter>")
        return iter(self._data)

    def __len__(self):
        return len(self._data)


def test_extended_tanner_features_reference_bb_code():
    h_x, h_z = generate_bb(6, 6, [(3, 0), (0, 1), (0, 2)], [(0, 3), (1, 0), (2, 0)], seed=0)
    feat = extended_tanner_features(h_x, h_z, d_upper=6)
    assert tuple(feat) == EXTENDED_TANNER_FEATURES
    assert math.isclose(feat["rate_k_over_n"], 12 / 72, rel_tol=1e-12)
    assert math.isclose(feat["d_upper_over_sqrt_n"], 6 / math.sqrt(72), rel_tol=1e-12)
    assert math.isclose(feat["check_weight_xz_ratio"], 1.0, rel_tol=1e-12)
    assert 0.0 <= feat["overlap_ge2_frac_x"] <= 1.0
    assert 0.0 <= feat["overlap_ge2_frac_z"] <= 1.0
    assert feat["overlap_max_x"] >= 1
    assert feat["cycle4_per_qubit_x"] >= 0.0
    assert feat["cycle6_per_qubit_x"] >= 0.0


def test_extended_tanner_features_asymmetric_css_check_weight_ratio():
    """Shor [[9,1,3]]-like asymmetric CSS checks: H_X weight 6 (2 checks), H_Z weight 2 (6 checks)."""
    h_x = np.array(
        [
            [1, 1, 1, 1, 1, 1, 0, 0, 0],
            [0, 0, 0, 1, 1, 1, 1, 1, 1],
        ],
        dtype=np.uint8,
    )
    h_z = np.array(
        [
            [1, 1, 0, 0, 0, 0, 0, 0, 0],
            [0, 1, 1, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 1, 1, 0, 0, 0, 0],
            [0, 0, 0, 0, 1, 1, 0, 0, 0],
            [0, 0, 0, 0, 0, 0, 1, 1, 0],
            [0, 0, 0, 0, 0, 0, 0, 1, 1],
        ],
        dtype=np.uint8,
    )
    feat = extended_tanner_features(h_x, h_z, d_upper=3)
    assert math.isclose(feat["check_weight_xz_ratio"], 6.0 / 2.0, rel_tol=1e-12)
    assert feat["overlap_max_x"] == 3
    assert math.isclose(feat["overlap_ge2_frac_x"], 1.0, rel_tol=1e-12)
    assert feat["overlap_max_z"] == 1
    assert math.isclose(feat["overlap_ge2_frac_z"], 0.0, rel_tol=1e-12)


def test_dem_features_from_circuit_reference_speed_and_values():
    params = {"l": 6, "m": 6, "a_exps": [(3, 0), (0, 1), (0, 2)], "b_exps": [(0, 3), (1, 0), (2, 0)]}
    circuit = build_memory_circuit(params, p=P_PILOT, rounds=6)
    t0 = time.perf_counter()
    feat = dem_features_from_circuit(circuit, n_data_qubits=72)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.25, f"dem_features_from_circuit took {elapsed:.3f}s on [[72,12,6]]"
    assert tuple(feat) == DEM_FEATURES
    assert feat["dem_num_observables"] == 12
    assert feat["dem_num_detectors"] > 0
    assert feat["dem_num_mechanisms"] >= feat["dem_merged_mechanisms"] > 0
    assert feat["dem_total_error_prob"] > 0.0
    assert math.isclose(feat["dem_error_prob_per_qubit"], feat["dem_total_error_prob"] / 72, rel_tol=1e-12)
    assert 0.0 <= feat["dem_hyperedge_frac_gt2"] <= 1.0
    assert 0.0 <= feat["dem_obs_flip_frac"] <= 1.0
    assert feat["dem_hyperedge_degree_max"] >= feat["dem_hyperedge_degree_mean"] > 0.0
    assert feat["dem_detector_degree_max"] >= feat["dem_detector_degree_mean"] > 0.0


def test_inv1_spy_m1_features_and_dem_never_read_measurement_columns():
    rec = _record(*SMALL)
    spy1 = _SpyRecord({**rec, **MEASUREMENT_ONLY})
    _ = circuit_dem_features(spy1, p=P_PILOT)
    assert set(spy1.read) <= set(IDENTITY_KEYS)

    spy2 = _SpyRecord({**rec, **MEASUREMENT_ONLY})
    row = code_features_m1(spy2, p=P_PILOT)
    assert set(spy2.read) <= set(IDENTITY_KEYS)
    assert row["feature_set"] == M1_FEATURE_SET

    df_in = pd.DataFrame([{**rec, **MEASUREMENT_ONLY}])
    out = compute_features_m1(df_in, p=P_PILOT)
    assert tuple(out.columns) == M1_FEATURE_COLUMNS
    assert not [c for c in out.columns if c.startswith(("true_", "pred_"))]


def test_inv5_distance_naming_in_m1_columns():
    assert "d_upper" in M1_FEATURE_COLUMNS
    assert "d_upper_over_sqrt_n" in M1_FEATURE_COLUMNS
    assert "d" not in M1_FEATURE_COLUMNS
    assert "d_over_sqrt_n" not in M1_FEATURE_COLUMNS
    assert all("d=" not in c for c in M1_FEATURE_COLUMNS)


def test_m1_features_reference_under_one_second_and_no_nan_or_inf():
    rec_ref = _record(*REFERENCE)
    t0 = time.perf_counter()
    row_ref = code_features_m1(rec_ref, p=P_PILOT)
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0, f"code_features_m1 on [[72,12,6]] took {elapsed:.3f}s (limit 1.0s)"
    assert row_ref["n"] == 72 and row_ref["k"] == 12 and row_ref["d_upper"] == 6

    records = [_record(*c) for c in (REFERENCE, SMALL, LARGE_TRI)]
    frame = compute_features_m1(records, p=P_PILOT)
    assert tuple(frame.columns) == M1_FEATURE_COLUMNS
    numeric = frame.drop(columns=["code_id", "feature_set"])
    assert not numeric.isna().any().any()
    assert np.isfinite(numeric.to_numpy(dtype="float64")).all()


def test_m0_features_backwards_compatibility_and_write_m1(tmp_path):
    rec = _record(*SMALL)
    m0_row = code_features(rec)
    m1_row = code_features_m1(rec)
    assert m0_row["feature_set"] == FEATURE_SET
    assert m1_row["feature_set"] == M1_FEATURE_SET
    for col in FEATURE_COLUMNS:
        if col == "feature_set":
            continue
        assert m1_row[col] == m0_row[col], f"M1 diverged from M0 on column {col}"

    m0_df = compute_features([rec])
    assert tuple(m0_df.columns) == FEATURE_COLUMNS

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    m1_df = compute_features_m1([rec])
    out_path = write_features_m1(m1_df, data_dir)
    assert out_path.name == "m1_features.parquet"
    assert out_path.exists()
