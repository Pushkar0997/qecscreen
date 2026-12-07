"""M1-FRONTIER-01: Pluggable frontier decoder adapters and paired McNemar calibration harness.

Provides a clean ``DecoderAdapter`` protocol over Stim detector error models
with:
- ``BpOsdAdapter``: pinned ``ldpc`` ``BpOsdDecoder`` (always available).
- ``RelayBpAdapter``: optional Apache-2.0 IBM ``relay-bp`` (clean ``ImportError`` if absent).
- ``TesseractAdapter``: optional Apache-2.0 Google ``tesseract-decoder`` (clean ``ImportError`` if absent).

``run_paired_decoder_calibration`` samples shared detector syndromes once per
circuit (D-029 paired methodology), decodes identical shots across all decoders,
computes exact two-sided McNemar p-values, failure ratios, ms/shot, and peak
RSS, and tags every returned record and written JSON file with
``"calibration": true`` so ``qecscreen.evaluate.rows.reject_calibration``
refuses it as a dataset label (INV-6).
"""

from __future__ import annotations

import datetime
import hashlib
import importlib
import importlib.metadata
import json
import os
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np
import stim
from scipy.stats import binomtest

from qecscreen.evaluate.rows import CALIBRATION_MARKER
from qecscreen.evaluate.run import CompiledBpOsd, dem_matrices, detector_error_model
from qecscreen.protocol import DECODER_PARAMS, SHOT_BATCH, installed_decoder_version

__all__ = [
    "BpOsdAdapter",
    "CompiledDecoder",
    "DecoderAdapter",
    "RelayBpAdapter",
    "TesseractAdapter",
    "mcnemar_exact",
    "run_paired_decoder_calibration",
]


@runtime_checkable
class CompiledDecoder(Protocol):
    """A decoder compiled for one Stim DEM."""

    def decode_batch(self, syndromes: np.ndarray) -> np.ndarray:
        """Decode ``(n_shots, num_detectors)`` uint8/bool syndromes -> ``(n_shots, num_observables)`` uint8."""
        ...


@runtime_checkable
class DecoderAdapter(Protocol):
    """Pluggable decoder adapter interface for paired frontier calibration."""

    name: str
    library: str
    version: str
    params: dict[str, Any]

    def compile(self, dem: stim.DetectorErrorModel) -> CompiledDecoder:
        """Compile a decoder instance for ``dem``."""
        ...


class _CompiledBpOsdWrapper:
    def __init__(self, compiled: CompiledBpOsd) -> None:
        self._compiled = compiled

    def decode_batch(self, syndromes: np.ndarray) -> np.ndarray:
        syn = np.asarray(syndromes, dtype=np.uint8)
        packed = np.packbits(syn, axis=1, bitorder="little")
        pred_packed = self._compiled.decode_shots_bit_packed(
            bit_packed_detection_event_data=packed
        )
        return np.unpackbits(
            pred_packed,
            axis=1,
            count=self._compiled.num_observables,
            bitorder="little",
        ).astype(np.uint8)


class BpOsdAdapter:
    """Pinned ``ldpc`` ``BpOsdDecoder`` adapter (CONTRACT protocol v1 defaults)."""

    def __init__(self, *, name: str = "bp_osd", params: Mapping[str, Any] | None = None) -> None:
        self.name = name
        self.library = "ldpc"
        self.version = installed_decoder_version()
        self.params = dict(DECODER_PARAMS if params is None else params)

    def compile(self, dem: stim.DetectorErrorModel) -> CompiledDecoder:
        return _CompiledBpOsdWrapper(CompiledBpOsd(dem))


def _require_optional_package(import_name: str, pip_name: str) -> tuple[Any, str]:
    """Import an optional Apache-2.0 decoder or raise a clear ``ImportError`` (never fall back)."""
    try:
        mod = importlib.import_module(import_name)
    except ImportError as exc:
        raise ImportError(
            f"Optional Apache-2.0 decoder package {pip_name!r} (module {import_name!r}) "
            f"is not installed. Install it with `pip install {pip_name}` — "
            "qecscreen never silently falls back to another decoder."
        ) from exc
    try:
        ver = importlib.metadata.version(pip_name)
    except importlib.metadata.PackageNotFoundError:
        ver = str(getattr(mod, "__version__", "unknown"))
    return mod, ver


class _CompiledRelayBp:
    def __init__(self, decoder: Any, obs_matrix: Any) -> None:
        self._decoder = decoder
        self._obs_matrix = obs_matrix

    def decode_batch(self, syndromes: np.ndarray) -> np.ndarray:
        syn = np.asarray(syndromes, dtype=np.uint8)
        if hasattr(self._decoder, "decode_batch"):
            corr = np.asarray(self._decoder.decode_batch(syn), dtype=np.uint8)
            return np.asarray((corr @ self._obs_matrix.T) % 2, dtype=np.uint8)
        n_shots = syn.shape[0]
        n_obs = self._obs_matrix.shape[0]
        out = np.empty((n_shots, n_obs), dtype=np.uint8)
        for i in range(n_shots):
            corr = np.asarray(self._decoder.decode(syn[i]), dtype=np.uint8)
            out[i] = np.asarray((self._obs_matrix @ corr) % 2, dtype=np.uint8)
        return out


class RelayBpAdapter:
    """Optional Apache-2.0 IBM ``relay-bp`` adapter (lazy import; clean ``ImportError`` if absent)."""

    def __init__(
        self,
        *,
        name: str = "relay_bp",
        pre_iter: int = 80,
        num_sets: int = 300,
        set_max_iter: int = 60,
        gamma0: float = 0.1,
    ) -> None:
        mod, ver = _require_optional_package("relay_bp", "relay-bp")
        self._mod = mod
        self.name = name
        self.library = "relay-bp"
        self.version = ver
        self.params = {
            "pre_iter": int(pre_iter),
            "num_sets": int(num_sets),
            "set_max_iter": int(set_max_iter),
            "gamma0": float(gamma0),
        }

    def compile(self, dem: stim.DetectorErrorModel) -> CompiledDecoder:
        mats = dem_matrices(dem)
        if hasattr(self._mod, "RelayDecoderF64"):
            dec = self._mod.RelayDecoderF64(
                mats.check_matrix,
                error_priors=mats.priors,
                **self.params,
            )
            return _CompiledRelayBp(dec, mats.observables_matrix)
        raise ImportError(
            "Installed `relay_bp` does not expose `RelayDecoderF64`; "
            "check `relay-bp` version compatibility."
        )


class _CompiledTesseract:
    def __init__(self, decoder: Any, num_observables: int) -> None:
        self._decoder = decoder
        self._num_observables = num_observables

    def decode_batch(self, syndromes: np.ndarray) -> np.ndarray:
        syn = np.asarray(syndromes, dtype=np.bool_)
        if hasattr(self._decoder, "decode_batch"):
            return np.asarray(self._decoder.decode_batch(syn), dtype=np.uint8)
        n_shots = syn.shape[0]
        out = np.zeros((n_shots, self._num_observables), dtype=np.uint8)
        for i in range(n_shots):
            pred = self._decoder.decode(syn[i])
            out[i] = np.asarray(pred, dtype=np.uint8)
        return out


class TesseractAdapter:
    """Optional Apache-2.0 Google ``tesseract-decoder`` adapter (clean ``ImportError`` if absent)."""

    def __init__(
        self,
        *,
        name: str = "tesseract",
        det_beam: int = 15,
        beam_climbing: bool = True,
    ) -> None:
        mod, ver = _require_optional_package("tesseract_decoder", "tesseract-decoder")
        self._mod = mod
        self.name = name
        self.library = "tesseract-decoder"
        self.version = ver
        self.params = {
            "det_beam": int(det_beam),
            "beam_climbing": bool(beam_climbing),
        }

    def compile(self, dem: stim.DetectorErrorModel) -> CompiledDecoder:
        tesseract_mod = getattr(self._mod, "tesseract", self._mod)
        cfg_cls = getattr(tesseract_mod, "TesseractConfig", None)
        if cfg_cls is None:
            raise ImportError(
                "Installed `tesseract_decoder` does not expose `TesseractConfig`; "
                "check `tesseract-decoder` version compatibility."
            )
        cfg = cfg_cls(dem=dem, **self.params)
        dec = cfg.compile_decoder()
        return _CompiledTesseract(dec, int(dem.num_observables))


def mcnemar_exact(n01: int, n10: int) -> float:
    """Exact two-sided McNemar test p-value from discordant paired counts ``(n01, n10)``."""
    if n01 < 0 or n10 < 0:
        raise ValueError(f"discordant counts must be >= 0; got n01={n01}, n10={n10}")
    total = n01 + n10
    if total == 0:
        return 1.0
    return float(binomtest(min(n01, n10), n=total, p=0.5, alternative="two-sided").pvalue)


def _peak_rss_mb() -> float | None:
    """Best-effort process peak RSS in MiB (Unix ``resource``; ``None`` if unavailable)."""
    try:
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux reports KiB, macOS reports bytes.
        divisor = 1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0
        return float(usage / divisor)
    except Exception:  # pragma: no cover - Windows fallback
        return None


def _circuit_seed(base_seed: int, code_id: str) -> int:
    digest = hashlib.sha256(f"{base_seed}|{code_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") & ((1 << 63) - 1)


def run_paired_decoder_calibration(
    circuits_by_id: Mapping[str, stim.Circuit],
    decoders: Sequence[DecoderAdapter],
    *,
    p: float,
    max_shots: int = 2048,
    min_failures: int = 100,
    wall_cap_s: float = 300.0,
    seed: int = 20261207,
    out_dir: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Run paired shot-for-shot decoder calibration with exact McNemar statistics (M1-FRONTIER-01).

    Every returned payload and every written JSON artifact is tagged with
    ``"calibration": true`` (``CALIBRATION_MARKER``) so
    ``qecscreen.evaluate.rows.reject_calibration`` refuses it as a dataset label.
    """
    if not circuits_by_id:
        raise ValueError("circuits_by_id must be non-empty")
    if not decoders:
        raise ValueError("decoders must be non-empty")
    names = [d.name for d in decoders]
    if len(set(names)) != len(names):
        raise ValueError(f"decoder names must be unique; got {names}")
    if max_shots < 1 or min_failures < 1 or wall_cap_s <= 0:
        raise ValueError("max_shots >= 1, min_failures >= 1, and wall_cap_s > 0 are required")

    per_code: dict[str, Any] = {}
    for code_id, circuit in circuits_by_id.items():
        dem = detector_error_model(circuit)
        compiled = {d.name: d.compile(dem) for d in decoders}
        sampler = circuit.compile_detector_sampler(seed=_circuit_seed(seed, code_id))

        fail_flags: dict[str, list[np.ndarray]] = {d.name: [] for d in decoders}
        decode_secs: dict[str, float] = {d.name: 0.0 for d in decoders}
        fail_counts: dict[str, int] = {d.name: 0 for d in decoders}

        shots_done = 0
        t_code_start = time.perf_counter()
        while shots_done < max_shots:
            if (time.perf_counter() - t_code_start) >= wall_cap_s:
                break
            batch = min(SHOT_BATCH, max_shots - shots_done)
            syndromes, obs_flips = sampler.sample(shots=batch, separate_observables=True)
            obs_u8 = np.asarray(obs_flips, dtype=np.uint8)
            for d in decoders:
                t0 = time.perf_counter()
                pred = compiled[d.name].decode_batch(syndromes)
                decode_secs[d.name] += time.perf_counter() - t0
                failed = np.any(np.asarray(pred, dtype=np.uint8) != obs_u8, axis=1)
                fail_flags[d.name].append(failed)
                fail_counts[d.name] += int(failed.sum())
            shots_done += batch
            if all(c >= min_failures for c in fail_counts.values()):
                break

        concat_flags = {
            name: np.concatenate(chunks) if chunks else np.zeros(0, dtype=bool)
            for name, chunks in fail_flags.items()
        }

        decoder_stats = {}
        for d in decoders:
            fails = fail_counts[d.name]
            secs = decode_secs[d.name]
            decoder_stats[d.name] = {
                "library": d.library,
                "version": d.version,
                "shots": shots_done,
                "failures": fails,
                "fail_fraction": float(fails / shots_done) if shots_done else 0.0,
                "decode_seconds": float(secs),
                "ms_per_shot": float(1000.0 * secs / shots_done) if shots_done else 0.0,
            }

        pairwise: dict[str, Any] = {}
        for i in range(len(decoders)):
            for j in range(i + 1, len(decoders)):
                na, nb = decoders[i].name, decoders[j].name
                fa, fb = concat_flags[na], concat_flags[nb]
                n01 = int((~fa & fb).sum())  # A succeeded, B failed
                n10 = int((fa & ~fb).sum())  # A failed, B succeeded
                fails_a, fails_b = fail_counts[na], fail_counts[nb]
                ratio = float(fails_b / fails_a) if fails_a > 0 else (None if fails_b > 0 else 1.0)
                secs_a, secs_b = decode_secs[na], decode_secs[nb]
                speedup = float(secs_a / secs_b) if secs_b > 0 else None
                pairwise[f"{na}__vs__{nb}"] = {
                    "decoder_a": na,
                    "decoder_b": nb,
                    "n01_a_pass_b_fail": n01,
                    "n10_a_fail_b_pass": n10,
                    "mcnemar_p": mcnemar_exact(n01, n10),
                    "failure_ratio_b_over_a": ratio,
                    "speedup_a_over_b": speedup,
                }

        per_code[code_id] = {
            "shots": shots_done,
            "wall_seconds": float(time.perf_counter() - t_code_start),
            "decoders": decoder_stats,
            "pairwise": pairwise,
        }

    report: dict[str, Any] = {
        CALIBRATION_MARKER: True,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "p": float(p),
        "max_shots": int(max_shots),
        "min_failures": int(min_failures),
        "wall_cap_s": float(wall_cap_s),
        "seed": int(seed),
        "peak_rss_mb": _peak_rss_mb(),
        "decoders": [
            {"name": d.name, "library": d.library, "version": d.version, "params": d.params}
            for d in decoders
        ],
        "codes": per_code,
    }

    if out_dir is not None:
        target_dir = Path(out_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_dir / "paired_decoder_calibration.json"
        tmp_path = out_path.with_name(out_path.name + ".tmp")
        tmp_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp_path, out_path)

    return report
