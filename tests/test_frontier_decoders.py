"""Tests for M1-FRONTIER-01: frontier decoder adapters, paired McNemar calibration, and INV-6 guard."""

from __future__ import annotations

import builtins
import json
import math

import numpy as np
import pytest
import stim

from qecscreen.circuits.build import build_memory_circuit
from qecscreen.evaluate.frontier_decoders import (
    BpOsdAdapter,
    RelayBpAdapter,
    TesseractAdapter,
    mcnemar_exact,
    run_paired_decoder_calibration,
)
from qecscreen.evaluate.rows import CALIBRATION_MARKER, CalibrationOutputError, reject_calibration
from qecscreen.protocol import P_PILOT

SMALL_BB = {"l": 2, "m": 3, "a_exps": [(1, 0), (0, 2)], "b_exps": [(0, 1), (2, 0)]}


class _ConstantAdapter:
    """Deterministic dummy adapter predicting either all-zeros or all-ones."""

    def __init__(self, name: str, fill_value: int) -> None:
        self.name = name
        self.library = "dummy"
        self.version = "0.0.0"
        self.params = {"fill_value": fill_value}
        self._fill = fill_value

    def compile(self, dem: stim.DetectorErrorModel):
        n_obs = int(dem.num_observables)
        fill = self._fill

        class _Compiled:
            def decode_batch(self, syndromes: np.ndarray) -> np.ndarray:
                return np.full((len(syndromes), n_obs), fill, dtype=np.uint8)

        return _Compiled()


def test_bposd_adapter_decodes_small_bb_circuit():
    circuit = build_memory_circuit(SMALL_BB, p=P_PILOT, rounds=3)
    dem = circuit.detector_error_model(decompose_errors=False)
    adapter = BpOsdAdapter()
    compiled = adapter.compile(dem)
    sampler = circuit.compile_detector_sampler(seed=123)
    syndromes, obs = sampler.sample(shots=16, separate_observables=True)
    pred = compiled.decode_batch(syndromes)
    assert pred.shape == obs.shape
    assert pred.dtype == np.uint8
    assert set(np.unique(pred)).issubset({0, 1})


def test_mcnemar_exact_known_values():
    assert mcnemar_exact(0, 0) == 1.0
    assert math.isclose(mcnemar_exact(5, 5), 1.0, rel_tol=1e-12)
    # 10 vs 0 discordant pairs: exact two-sided binomial p = 2 * (0.5)^10 = 2 / 1024
    assert math.isclose(mcnemar_exact(10, 0), 2.0 / 1024.0, rel_tol=1e-12)
    assert math.isclose(mcnemar_exact(0, 10), 2.0 / 1024.0, rel_tol=1e-12)
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 5)


def test_paired_calibration_and_reject_calibration_guard(tmp_path):
    circuit = build_memory_circuit(SMALL_BB, p=0.05, rounds=3)
    dec_a = _ConstantAdapter("always_zero", 0)
    dec_b = _ConstantAdapter("always_one", 1)
    report = run_paired_decoder_calibration(
        {"bb_small": circuit},
        [dec_a, dec_b],
        p=0.05,
        max_shots=128,
        min_failures=50,
        seed=20261207,
        out_dir=tmp_path,
    )
    assert report[CALIBRATION_MARKER] is True
    code_res = report["codes"]["bb_small"]
    assert code_res["shots"] == 128
    pair = code_res["pairwise"]["always_zero__vs__always_one"]
    assert pair["n01_a_pass_b_fail"] + pair["n10_a_fail_b_pass"] > 0
    assert 0.0 <= pair["mcnemar_p"] <= 1.0

    # INV-6 guard: reject_calibration must refuse both the dict and saved JSON file/dir.
    with pytest.raises(CalibrationOutputError):
        reject_calibration(report)
    saved = tmp_path / "paired_decoder_calibration.json"
    assert saved.exists()
    parsed = json.loads(saved.read_text(encoding="utf-8"))
    assert parsed[CALIBRATION_MARKER] is True
    with pytest.raises(CalibrationOutputError):
        reject_calibration(saved)
    with pytest.raises(CalibrationOutputError):
        reject_calibration(tmp_path)


@pytest.mark.parametrize(
    ("cls", "blocked_mod", "expected_msg"),
    [
        (RelayBpAdapter, "relay_bp", "relay-bp"),
        (TesseractAdapter, "tesseract_decoder", "tesseract-decoder"),
    ],
)
def test_missing_optional_decoders_raise_clean_import_error(monkeypatch, cls, blocked_mod, expected_msg):
    real_import = builtins.__import__

    def _blocked_import(name, *args, **kwargs):
        if name == blocked_mod or name.startswith(blocked_mod + "."):
            raise ImportError(f"simulated missing {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    with pytest.raises(ImportError, match=expected_msg):
        cls()
