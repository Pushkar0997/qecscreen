"""Tests for M1-CIRC-01 (Konig CSS scheduler) and M1-CIRC-02 (general Z/X CSS memory circuits)."""

from __future__ import annotations

import numpy as np
import pytest
import stim

from qecscreen.circuits.build import (
    build_css_memory_circuit,
    build_memory_circuit,
    x_logical_basis,
    z_logical_basis,
)
from qecscreen.circuits.schedule import (
    CSS_EDGE_COLOR_SCHEDULING,
    Schedule,
    bb_schedule,
    css_edge_color_schedule,
    verify_schedule_matches,
)
from qecscreen.codes import bb, gb, hgp
from qecscreen.codes.validate import InvalidCodeError, validate
from qecscreen.linalg import gf2_rank

BB_REF = {
    "l": 6,
    "m": 6,
    "a_exps": [(3, 0), (0, 1), (0, 2)],
    "b_exps": [(0, 3), (1, 0), (2, 0)],
}
GATE_NAMES = {"R", "RX", "CX", "M", "MX"}


def _representative_codes():
    """Return (name, h_x, h_z, rounds) for BB, GB, symmetric HGP, and asymmetric HGP."""
    hx_bb, hz_bb = bb.generate(
        BB_REF["l"], BB_REF["m"], BB_REF["a_exps"], BB_REF["b_exps"], seed=0
    )
    hx_gb, hz_gb = gb.generate(24, [0, 2, 8, 15], [0, 2, 12, 17], seed=0)
    hx_sym_hgp, hz_sym_hgp = hgp.generate(2, 3, [0, 1], 2, 3, [0, 1], seed=0)
    # Asymmetric HGP: m1=2, n1=3, shifts1=[0,1] x m2=4, n2=7, shifts2=[0,1,3]
    # n = 3*7 + 2*4 = 29, m_x = 2*7 = 14, m_z = 3*4 = 12 (different check counts & weights!)
    hx_asym_hgp, hz_asym_hgp = hgp.generate(2, 3, [0, 1], 4, 7, [0, 1, 3], seed=0)
    return [
        ("bb_72_12_6", hx_bb, hz_bb, 4),
        ("gb_48_6_8", hx_gb, hz_gb, 4),
        ("hgp_sym_13_1_3", hx_sym_hgp, hz_sym_hgp, 3),
        ("hgp_asym_29", hx_asym_hgp, hz_asym_hgp, 3),
    ]


def _ticks(circuit: stim.Circuit) -> list[list[stim.CircuitInstruction]]:
    ticks: list[list[stim.CircuitInstruction]] = [[]]
    for inst in circuit.flattened():
        if inst.name == "TICK":
            ticks.append([])
        elif isinstance(inst, stim.CircuitInstruction):
            ticks[-1].append(inst)
    return [t for t in ticks if t]


def _qubits(inst: stim.CircuitInstruction) -> list[int]:
    return [t.value for t in inst.targets_copy() if t.is_qubit_target]


# --- M1-CIRC-01: Konig-minimum deterministic CSS edge-coloring scheduler -----


@pytest.mark.parametrize("name,h_x,h_z,_rounds", _representative_codes())
def test_m1_circ01_konig_depth_matching_and_determinism(name, h_x, h_z, _rounds):
    sched1 = css_edge_color_schedule(h_x, h_z)
    sched2 = css_edge_color_schedule(h_x, h_z)
    assert sched1 == sched2
    assert sched1.method == CSS_EDGE_COLOR_SCHEDULING == "css_edge_color_xz_phased_v1"

    delta_x = max(int(h_x.sum(axis=1).max()), int(h_x.sum(axis=0).max()))
    delta_z = max(int(h_z.sum(axis=1).max()), int(h_z.sum(axis=0).max()))
    assert len(sched1.x_layers) == delta_x
    assert len(sched1.z_layers) == delta_z
    assert sched1.depth == delta_x + delta_z

    verify_schedule_matches(h_x, h_z, sched1)


def test_m1_circ01_verify_schedule_rejects_corrupted_schedules():
    h_x, h_z = hgp.generate(2, 3, [0, 1], 2, 3, [0, 1], seed=0)
    sched = css_edge_color_schedule(h_x, h_z)

    # Missing layer -> missing edges
    bad_missing = Schedule(x_layers=sched.x_layers[:-1], z_layers=sched.z_layers, method=sched.method)
    with pytest.raises(ValueError, match="edge for edge"):
        verify_schedule_matches(h_x, h_z, bad_missing)

    # Duplicate vertex in a single layer -> not a valid matching
    first_edge = sched.x_layers[0][0]
    bad_dup = Schedule(
        x_layers=(sched.x_layers[0] + (first_edge,),) + sched.x_layers[1:],
        z_layers=sched.z_layers,
        method=sched.method,
    )
    with pytest.raises(ValueError, match="not a valid matching"):
        verify_schedule_matches(h_x, h_z, bad_dup)


# --- M1-CIRC-02: General CSS Z- and X-basis memory circuits ------------------


@pytest.mark.parametrize("name,h_x,h_z,_rounds", _representative_codes())
def test_m1_circ02_x_logical_basis_valid_and_deterministic(name, h_x, h_z, _rounds):
    _, k = validate(h_x, h_z)
    x_logs = x_logical_basis(h_x, h_z)
    assert x_logs.dtype == np.uint8 and x_logs.shape == (k, h_x.shape[1])
    # Commutes with all Z checks
    assert not ((h_z.astype(np.int64) @ x_logs.T.astype(np.int64)) % 2).any()
    # Independent of X stabilizers and of each other
    assert gf2_rank(np.vstack([h_x, x_logs])) == gf2_rank(h_x) + k
    assert np.array_equal(x_logs, x_logical_basis(h_x, h_z))


@pytest.mark.parametrize("memory_basis", ["Z", "X"])
@pytest.mark.parametrize("name,h_x,h_z,rounds", _representative_codes())
def test_m1_circ02_p0_zero_events_valid_dem_and_noise_sensitivity(
    name, h_x, h_z, rounds, memory_basis
):
    _, k = validate(h_x, h_z)
    m_x, m_z = h_x.shape[0], h_z.shape[0]
    sched = css_edge_color_schedule(h_x, h_z)

    clean = build_css_memory_circuit(
        h_x, h_z, sched, p=0.0, rounds=rounds, memory_basis=memory_basis
    )
    expected_dets = (
        (m_z + (rounds - 1) * (m_x + m_z) + m_z)
        if memory_basis == "Z"
        else (m_x + (rounds - 1) * (m_x + m_z) + m_x)
    )
    assert clean.num_detectors == expected_dets
    assert clean.num_observables == k

    dets, obs = clean.compile_detector_sampler(seed=0).sample(
        1000, separate_observables=True
    )
    assert dets.shape == (1000, expected_dets)
    assert obs.shape == (1000, k)
    assert not dets.any()
    assert not obs.any()

    noisy = build_css_memory_circuit(
        h_x, h_z, sched, p=0.002, rounds=rounds, memory_basis=memory_basis
    )
    dem = noisy.detector_error_model(decompose_errors=False)
    assert dem.num_detectors == expected_dets
    assert dem.num_observables == k
    assert dem.num_errors > 0

    # Every tick touches each qubit at most once
    for tick in _ticks(noisy):
        touched = [q for inst in tick if inst.name in GATE_NAMES for q in _qubits(inst)]
        assert len(touched) == len(set(touched))

    # Noise sensitivity: p > 0 fires detectors
    noisy_dets = noisy.compile_detector_sampler(seed=1).sample(256)
    assert noisy_dets.any()


def test_m1_circ02_bb_z_basis_matches_build_memory_circuit_identically():
    h_x, h_z = bb.generate(
        BB_REF["l"], BB_REF["m"], BB_REF["a_exps"], BB_REF["b_exps"], seed=0
    )
    sched = bb_schedule(BB_REF["l"], BB_REF["m"], BB_REF["a_exps"], BB_REF["b_exps"])
    c_legacy = build_memory_circuit(BB_REF, p=0.002, rounds=6)
    c_general = build_css_memory_circuit(h_x, h_z, sched, p=0.002, rounds=6, memory_basis="Z")
    assert str(c_general) == str(c_legacy)


def test_m1_circ02_rejects_invalid_arguments_and_non_css():
    h_x, h_z = hgp.generate(2, 3, [0, 1], 2, 3, [0, 1], seed=0)
    sched = css_edge_color_schedule(h_x, h_z)

    with pytest.raises(ValueError, match="memory_basis"):
        build_css_memory_circuit(h_x, h_z, sched, p=0.001, rounds=2, memory_basis="Y")
    with pytest.raises(ValueError, match="rounds"):
        build_css_memory_circuit(h_x, h_z, sched, p=0.001, rounds=0)
    with pytest.raises(ValueError, match="p must be"):
        build_css_memory_circuit(h_x, h_z, sched, p=1.0, rounds=2)

    # Non-commuting matrices rejected before circuit construction (INV-8)
    bad_hz = h_z.copy()
    bad_hz[0, 0] ^= 1
    bad_sched = css_edge_color_schedule(h_x, bad_hz)
    with pytest.raises(InvalidCodeError):
        build_css_memory_circuit(h_x, bad_hz, bad_sched, p=0.001, rounds=2)
