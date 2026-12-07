"""The feature table: one row per code, keyed on ``code_id`` (D-009, architecture §3).

Features live in their own Parquet, apart from measurements and predictions,
so INV-1 holds by construction. They are computed **from the code alone**: a
record's ``code_id``, ``construction_program_id``, ``params_json`` and
``seed`` (``IDENTITY_KEYS``) go through ``codes.ids.regenerate`` (INV-7),
and ``d_upper`` is ``estimate_d_upper`` at the same seed, the call that
admitted the code and built its measurement row (D-031). No other key of a
record is read, so a measurement column (``true_*``, ``shots``, ``failures``)
cannot reach a feature, whatever the input carries.

``compute_features(population)`` produces the M0 table (``FEATURE_SET =
"m0_features_v1"``). ``compute_features_m1(population)`` produces the M1
table (``M1_FEATURE_SET = "m1_features_v1"``), combining every M0 feature
with ``extended_tanner_features`` (M1-FEAT-01) and zero-decoding
``circuit_dem_features`` (M1-FEAT-02). Every row carries ``feature_set`` so
two feature files are never silently mixed.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from qecscreen.codes import ids
from qecscreen.codes.distance import estimate_d_upper
from qecscreen.features.circuit import circuit_features
from qecscreen.features.dem_features import circuit_dem_features
from qecscreen.features.structural import GRAPH_FEATURES, structural_features
from qecscreen.features.tanner import extended_tanner_features
from qecscreen.protocol import P_PILOT

__all__ = [
    "FEATURE_COLUMNS",
    "FEATURE_SCHEMA",
    "FEATURE_SET",
    "FEATURES_FILE",
    "IDENTITY_KEYS",
    "M1_FEATURE_COLUMNS",
    "M1_FEATURE_SCHEMA",
    "M1_FEATURE_SET",
    "M1_FEATURES_FILE",
    "code_features",
    "code_features_m1",
    "compute_features",
    "compute_features_m1",
    "write_features",
    "write_features_m1",
]

IDENTITY_KEYS = ("code_id", "construction_program_id", "params_json", "seed")
FEATURE_SET = "m0_features_v1"
FEATURES_FILE = "m0_features.parquet"  # owner, 2026-10-01, under data/ (architecture §2)

M1_FEATURE_SET = "m1_features_v1"
M1_FEATURES_FILE = "m1_features.parquet"


def _per_type(fields: list[tuple[str, pa.DataType]]) -> list[tuple[str, pa.DataType]]:
    """Each graph feature as ``_x`` then ``_z`` (``structural.GRAPH_FEATURES`` order)."""
    assert tuple(name for name, _ in fields) == GRAPH_FEATURES
    return [(f"{name}_{t}", dtype) for name, dtype in fields for t in ("x", "z")]


FEATURE_SCHEMA = pa.schema([
    ("code_id", pa.string()),
    ("feature_set", pa.string()),
    ("n", pa.int32()),
    ("k", pa.int32()),
    ("d_upper", pa.int32()),
    ("phi_from_d_upper", pa.float64()),
    ("check_weight_min", pa.int32()),
    ("check_weight_max", pa.int32()),
    ("check_weight_mean", pa.float64()),
    ("n_ancilla", pa.int32()),
    ("n_total", pa.int32()),
    *_per_type([
        ("qubit_degree_min", pa.int32()),
        ("qubit_degree_max", pa.int32()),
        ("qubit_degree_mean", pa.float64()),
        ("cycle4_count", pa.int64()),
        ("cycle6_count", pa.int64()),
        ("girth", pa.int32()),  # null for a graph with no cycle
        ("lambda2", pa.float64()),  # 0 for a disconnected graph
        ("n_components", pa.int32()),
    ]),
    ("cx_per_round", pa.int32()),
    ("cx_total", pa.int32()),
    ("circuit_ticks", pa.int32()),
])
FEATURE_COLUMNS = tuple(FEATURE_SCHEMA.names)

M1_FEATURE_SCHEMA = pa.schema([
    *list(FEATURE_SCHEMA),
    # M1-FEAT-01: extended Tanner & scale-invariant ratios
    ("overlap_max_x", pa.int32()),
    ("overlap_max_z", pa.int32()),
    ("overlap_mean_x", pa.float64()),
    ("overlap_mean_z", pa.float64()),
    ("overlap_ge2_frac_x", pa.float64()),
    ("overlap_ge2_frac_z", pa.float64()),
    ("rate_k_over_n", pa.float64()),
    ("d_upper_over_sqrt_n", pa.float64()),
    ("cycle4_per_qubit_x", pa.float64()),
    ("cycle4_per_qubit_z", pa.float64()),
    ("cycle6_per_qubit_x", pa.float64()),
    ("cycle6_per_qubit_z", pa.float64()),
    ("check_weight_xz_ratio", pa.float64()),
    # M1-FEAT-02: zero-decoding circuit-level DEM structural features
    ("dem_num_detectors", pa.int32()),
    ("dem_num_observables", pa.int32()),
    ("dem_num_mechanisms", pa.int64()),
    ("dem_merged_mechanisms", pa.int64()),
    ("dem_total_error_prob", pa.float64()),
    ("dem_error_prob_per_qubit", pa.float64()),
    ("dem_hyperedge_degree_mean", pa.float64()),
    ("dem_hyperedge_degree_max", pa.int32()),
    ("dem_hyperedge_frac_gt2", pa.float64()),
    ("dem_obs_flip_frac", pa.float64()),
    ("dem_detector_degree_mean", pa.float64()),
    ("dem_detector_degree_max", pa.int32()),
])
M1_FEATURE_COLUMNS = tuple(M1_FEATURE_SCHEMA.names)


def code_features(record: Mapping[str, Any]) -> dict[str, Any]:
    """One M0 feature row for the code ``record`` identifies. Reads only ``IDENTITY_KEYS``."""
    identity = {key: record[key] for key in IDENTITY_KEYS}
    h_x, h_z = ids.regenerate(identity)
    d_upper, _ = estimate_d_upper(h_x, h_z, seed=int(identity["seed"]))
    row = {
        "code_id": identity["code_id"],
        "feature_set": FEATURE_SET,
        **structural_features(h_x, h_z, d_upper),
        **circuit_features(json.loads(identity["params_json"]), d_upper),  # regenerate checked it
    }
    assert tuple(row) == FEATURE_COLUMNS
    return row


def compute_features(population: Iterable[Mapping[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """The M0 feature table for ``population``, columns ``FEATURE_COLUMNS``, one row per code."""
    if isinstance(population, pd.DataFrame):
        population = population.loc[:, list(IDENTITY_KEYS)].to_dict("records")
    rows = [code_features(record) for record in population]
    table = pa.Table.from_pylist(rows, schema=FEATURE_SCHEMA)
    frame = table.to_pandas()
    if frame["code_id"].duplicated().any():
        raise ValueError("a code_id appears twice; the feature table has one row per code")
    return frame


def write_features(frame: pd.DataFrame, data_dir: str | os.PathLike[str]) -> Path:
    """Write ``compute_features``'s ``frame`` to ``<data_dir>/m0_features.parquet``; return its path.

    ``data_dir`` must be a directory named ``data`` (architecture §2), and the
    file must not exist yet: as with the measurements, nothing overwrites it.
    The frame must have exactly ``FEATURE_COLUMNS``, one row per ``code_id``,
    and ``feature_set`` equal to ``FEATURE_SET`` on every row.
    """
    return _write_feature_table(
        frame,
        data_dir,
        filename=FEATURES_FILE,
        columns=FEATURE_COLUMNS,
        columns_name="FEATURE_COLUMNS",
        schema=FEATURE_SCHEMA,
        feature_set=FEATURE_SET,
    )


def _general_circuit_features(h_x: Any, h_z: Any, d_upper: int) -> dict[str, int]:
    """Fallback circuit-count proxies for non-BB CSS codes (König-minimum X+Z depth)."""
    cx_per_round = int(h_x.sum() + h_z.sum())
    delta_x = max(int(h_x.sum(axis=1).max()), int(h_x.sum(axis=0).max()))
    delta_z = max(int(h_z.sum(axis=1).max()), int(h_z.sum(axis=0).max()))
    ticks_per_round = delta_x + delta_z + 2
    return {
        "cx_per_round": cx_per_round,
        "cx_total": cx_per_round * int(d_upper),
        "circuit_ticks": ticks_per_round * int(d_upper) + 2,
    }


def code_features_m1(record: Mapping[str, Any], *, p: float = P_PILOT) -> dict[str, Any]:
    """One M1 feature row for ``record`` (M0 + extended Tanner + zero-decoding DEM).

    Reads only ``IDENTITY_KEYS`` (INV-1).
    """
    identity = {key: record[key] for key in IDENTITY_KEYS}
    h_x, h_z = ids.regenerate(identity)
    seed = int(identity["seed"])
    d_upper, _ = estimate_d_upper(h_x, h_z, seed=seed)
    struct = structural_features(h_x, h_z, d_upper)
    params = json.loads(identity["params_json"])
    if str(identity["construction_program_id"]).startswith("bb_v1"):
        circ = circuit_features(params, d_upper)
    else:
        circ = _general_circuit_features(h_x, h_z, d_upper)
    ext = extended_tanner_features(
        h_x,
        h_z,
        d_upper=d_upper,
        seed=seed,
        cycle4_x=struct["cycle4_count_x"],
        cycle6_x=struct["cycle6_count_x"],
        cycle4_z=struct["cycle4_count_z"],
        cycle6_z=struct["cycle6_count_z"],
    )
    dem = circuit_dem_features(identity, p=p, rounds=d_upper, d_upper=d_upper)
    row = {
        "code_id": identity["code_id"],
        "feature_set": M1_FEATURE_SET,
        **struct,
        **circ,
        **ext,
        **dem,
    }
    assert tuple(row) == M1_FEATURE_COLUMNS
    return row


def compute_features_m1(
    population: Iterable[Mapping[str, Any]] | pd.DataFrame,
    *,
    p: float = P_PILOT,
) -> pd.DataFrame:
    """The M1 feature table for ``population``, columns ``M1_FEATURE_COLUMNS``, one row per code."""
    if isinstance(population, pd.DataFrame):
        population = population.loc[:, list(IDENTITY_KEYS)].to_dict("records")
    rows = [code_features_m1(record, p=p) for record in population]
    table = pa.Table.from_pylist(rows, schema=M1_FEATURE_SCHEMA)
    frame = table.to_pandas()
    if frame["code_id"].duplicated().any():
        raise ValueError("a code_id appears twice; the feature table has one row per code")
    return frame


def write_features_m1(frame: pd.DataFrame, data_dir: str | os.PathLike[str]) -> Path:
    """Write ``compute_features_m1``'s ``frame`` to ``<data_dir>/m1_features.parquet``."""
    return _write_feature_table(
        frame,
        data_dir,
        filename=M1_FEATURES_FILE,
        columns=M1_FEATURE_COLUMNS,
        columns_name="M1_FEATURE_COLUMNS",
        schema=M1_FEATURE_SCHEMA,
        feature_set=M1_FEATURE_SET,
    )


def _write_feature_table(
    frame: pd.DataFrame,
    data_dir: str | os.PathLike[str],
    *,
    filename: str,
    columns: tuple[str, ...],
    columns_name: str,
    schema: pa.Schema,
    feature_set: str,
) -> Path:
    data = Path(data_dir)
    if data.name != "data":
        raise ValueError(f"features go under data/ (architecture §2), not {data}")
    target = data / filename
    if target.exists():
        raise FileExistsError(f"{target} exists; write_features does not overwrite it")
    if tuple(frame.columns) != columns:
        raise ValueError(f"columns {tuple(frame.columns)} are not {columns_name} {columns}")
    if frame.empty:
        raise ValueError("no rows: an empty feature table is not written")
    if frame["code_id"].duplicated().any():
        raise ValueError("a code_id appears twice; the feature table has one row per code")
    if set(frame["feature_set"]) != {feature_set}:
        raise ValueError(f"feature_set {sorted(set(frame['feature_set']))} is not [{feature_set!r}]")
    table = pa.Table.from_pandas(frame, schema=schema, preserve_index=False)
    tmp = target.with_name(target.name + ".tmp")
    pq.write_table(table, tmp)
    os.replace(tmp, target)
    return target
