"""Tests for M1-FIX-02 (BB non-cancellation), M1-CODES-01 (GB), M1-CODES-02 (HGP), and M1-CODES-03 (ids)."""

from __future__ import annotations

import json

import numpy as np
import pytest

from qecscreen.circuits.schedule import bb_schedule
from qecscreen.codes import bb, gb, hgp
from qecscreen.codes.distance import estimate_d_upper
from qecscreen.codes.ids import (
    canonical_params_json,
    code_id,
    family,
    gb_params_json,
    hgp_params_json,
    params_json,
    regenerate,
)
from qecscreen.codes.sample import (
    admissible_bb_codes_m1,
    admissible_codes,
    has_monomial_cancellation,
)
from qecscreen.codes.validate import InvalidCodeError, validate


# --- M1-FIX-02: BB non-cancellation guard ------------------------------------


def test_m1_fix02_has_monomial_cancellation():
    # mixed_3_5 at l=2: (1, 0) and (3, 0) collapse mod 2 in b_exps
    assert has_monomial_cancellation(
        2, 7, [(4, 0), (0, 1), (1, 3)], [(0, 4), (1, 0), (2, 1), (3, 0), (0, 2)]
    )
    # [[72,12,6]] reference has no cancellation
    assert not has_monomial_cancellation(
        6, 6, [(3, 0), (0, 1), (0, 2)], [(0, 3), (1, 0), (2, 0)]
    )
    with pytest.raises(ValueError):
        has_monomial_cancellation(0, 6, [(0, 0)], [(0, 0)])


def test_m1_fix02_admissible_m1_excludes_d036_and_preserves_m0_default():
    # Fast check on budget=56 (includes both D-036 codes: l=2,m=7 n=28 and l=2,m=14 n=56)
    default_56 = admissible_codes(56)
    m1_56 = admissible_bb_codes_m1(56)
    assert len(default_56) - len(m1_56) == 2

    ids_default = {
        code_id(c["construction_program_id"], params_json(c["l"], c["m"], c["a_exps"], c["b_exps"]))
        for c in default_56
    }
    ids_m1 = {
        code_id(c["construction_program_id"], params_json(c["l"], c["m"], c["a_exps"], c["b_exps"]))
        for c in m1_56
    }
    excluded = sorted(ids_default - ids_m1)
    assert excluded == [
        "bb_v1_mixed_3_5-41659195d87b",
        "bb_v1_mixed_3_5-be2d62a58d7d",
    ]
    # Every M1-admitted BB code must build cleanly under bb_schedule
    for c in m1_56[:25]:
        bb_schedule(c["l"], c["m"], c["a_exps"], c["b_exps"])


@pytest.mark.slow
def test_m1_fix02_budget_72_m0_preserved_and_m1_is_242():
    from qecscreen.evaluate.pilot import m0_population, population_digest

    pop = m0_population()
    assert len(pop) == 244
    assert population_digest(pop).startswith("5008e14e")

    m1_72 = admissible_bb_codes_m1(72)
    assert len(m1_72) == 242
    m1_ids = {
        code_id(c["construction_program_id"], params_json(c["l"], c["m"], c["a_exps"], c["b_exps"]))
        for c in m1_72
    }
    assert "bb_v1_mixed_3_5-be2d62a58d7d" not in m1_ids
    assert "bb_v1_mixed_3_5-41659195d87b" not in m1_ids


# --- M1-CODES-01: Generalized Bicycle (GB) codes -----------------------------


@pytest.mark.parametrize(
    "l,a_exps,b_exps,expected_n,expected_k,expected_wt,expected_d",
    [
        # Panteleev & Kalachev (2021) Table 1 published GB codes
        (24, [0, 2, 8, 15], [0, 2, 12, 17], 48, 6, 8, 8),
        (23, [0, 5, 8, 12], [0, 1, 5, 7], 46, 2, 8, 9),
        (63, [0, 1, 14, 16, 22], [0, 3, 13, 20, 42], 126, 28, 10, 8),
    ],
)
def test_m1_codes01_gb_published_references(
    l, a_exps, b_exps, expected_n, expected_k, expected_wt, expected_d
):
    h_x, h_z = gb.generate(l, a_exps, b_exps, seed=0)
    assert h_x.dtype == np.uint8 and h_z.dtype == np.uint8
    assert h_x.shape == (l, expected_n) and h_z.shape == (l, expected_n)
    n, k = validate(h_x, h_z)
    assert (n, k) == (expected_n, expected_k)
    assert np.all(h_x.sum(axis=1) == expected_wt)
    assert np.all(h_z.sum(axis=1) == expected_wt)
    d_upper, _ = estimate_d_upper(h_x, h_z, seed=0)
    assert d_upper >= expected_d


def test_m1_codes01_gb_templates_canonical_and_diverse():
    assert gb.PROGRAM_PREFIX == "gb_v1"
    assert len(gb.GB_TEMPLATES) >= 8
    names = [name for name, _, _ in gb.GB_TEMPLATES]
    assert len(names) == len(set(names))
    keys = [gb.template_key(a, b) for _, a, b in gb.GB_TEMPLATES]
    assert len(keys) == len(set(keys))
    # Span polynomial weights 3, 4, and 5
    weights = {len(a) for _, a, _ in gb.GB_TEMPLATES} | {len(b) for _, _, b in gb.GB_TEMPLATES}
    assert {3, 4, 5}.issubset(weights)


def test_m1_codes01_admissible_gb_codes_budget_48():
    codes = gb.admissible_gb_codes(48)
    assert len(codes) >= 30
    programs = {c["construction_program_id"] for c in codes}
    assert len(programs) >= 8
    for c in codes:
        assert c["n"] <= 48
        assert c["d_upper"] >= 3
        assert not gb.has_monomial_cancellation(c["l"], c["a_exps"], c["b_exps"])
        h_x, h_z = gb.generate(c["l"], c["a_exps"], c["b_exps"], seed=0)
        n, k = validate(h_x, h_z)
        assert (n, k) == (c["n"], c["k"])


# --- M1-CODES-02: Hypergraph Product (HGP) codes -----------------------------


def test_m1_codes02_hgp_known_constructions():
    # Planar surface code [[13, 1, 3]]: H1 = H2 = R_3 (2x3 repetition)
    hx_s, hz_s = hgp.generate(2, 3, [0, 1], 2, 3, [0, 1], seed=0)
    assert validate(hx_s, hz_s) == (13, 1)
    assert estimate_d_upper(hx_s, hz_s, seed=0)[0] == 3

    # Toric code [[18, 2, 3]]: H1 = H2 = cyclic R_3 (3x3)
    hx_t, hz_t = hgp.generate(3, 3, [0, 1], 3, 3, [0, 1], seed=0)
    assert validate(hx_t, hz_t) == (18, 2)
    assert estimate_d_upper(hx_t, hz_t, seed=0)[0] == 3

    # Hamming [7,4,3] x Hamming [7,4,3] -> [[58, 16, 3]]
    hx_h, hz_h = hgp.generate(3, 7, [0, 1, 2, 4], 3, 7, [0, 1, 2, 4], seed=0)
    assert validate(hx_h, hz_h) == (58, 16)
    assert estimate_d_upper(hx_h, hz_h, seed=0)[0] == 3


def test_m1_codes02_hgp_asymmetry_and_admissible_budget_48():
    assert hgp.PROGRAM_PREFIX == "hgp_v1"
    codes = hgp.admissible_hgp_codes(48)
    assert len(codes) >= 20
    has_sym = False
    has_asym = False
    for c in codes:
        assert c["n"] <= 48
        assert c["d_upper"] >= 3
        h_x, h_z = hgp.generate(
            c["m1"], c["n1"], c["shifts1"], c["m2"], c["n2"], c["shifts2"], seed=0
        )
        assert h_x.dtype == np.uint8 and h_z.dtype == np.uint8
        n, k = validate(h_x, h_z)
        assert (n, k) == (c["n"], c["k"])
        if h_x.shape[0] == h_z.shape[0] and c["shifts1"] == c["shifts2"] and c["n1"] == c["n2"]:
            has_sym = True
        if h_x.shape[0] != h_z.shape[0] or not np.isclose(
            h_x.sum(axis=1).mean(), h_z.sum(axis=1).mean()
        ):
            has_asym = True
    assert has_sym and has_asym


def test_m1_codes02_hgp_rejects_bad_inputs():
    with pytest.raises(ValueError):
        hgp.hgp_from_matrices(np.ones((2, 2), dtype=bool), np.ones((2, 2), dtype=np.uint8))
    with pytest.raises(ValueError):
        hgp.hgp_from_matrices(np.ones((2, 2), dtype=float), np.ones((2, 2), dtype=np.uint8))
    with pytest.raises(ValueError):
        hgp.classical_circulant(0, 3, [0, 1])


# --- M1-CODES-03: Multi-family ids & INV-7 regenerate round-trip -------------


def test_m1_codes03_family_mapping():
    assert family("bb_v1") == "BB"
    assert family("bb_v1_sym_3_3") == "BB"
    assert family("gb_v1") == "GB"
    assert family("gb_v1_wt4_4_pk48") == "GB"
    assert family("hgp_v1") == "HGP"
    assert family("hgp_v1_asym_rep_wt3") == "HGP"
    with pytest.raises(KeyError):
        family("unknown_v1_foo")


def test_m1_codes03_regenerate_roundtrip_all_three_families():
    # 1. BB
    bb_params = {"l": 6, "m": 6, "a_exps": [(3, 0), (0, 1), (0, 2)], "b_exps": [(0, 3), (1, 0), (2, 0)]}
    bb_pid = "bb_v1_sym_3_3"
    bb_pj = canonical_params_json(bb_pid, bb_params)
    assert bb_pj == params_json(**bb_params)
    bb_row = {
        "construction_program_id": bb_pid,
        "params_json": bb_pj,
        "code_id": code_id(bb_pid, bb_pj),
        "seed": 0,
    }
    hx_bb, hz_bb = bb.generate(6, 6, bb_params["a_exps"], bb_params["b_exps"], seed=0)
    rx_bb, rz_bb = regenerate(bb_row)
    assert np.array_equal(rx_bb, hx_bb) and np.array_equal(rz_bb, hz_bb)

    # 2. GB
    gb_params = {"l": 24, "a_exps": [0, 2, 8, 15], "b_exps": [0, 2, 12, 17]}
    gb_pid = "gb_v1_wt4_4_pk48"
    gb_pj = canonical_params_json(gb_pid, gb_params)
    assert gb_pj == gb_params_json(**gb_params)
    gb_row = {
        "construction_program_id": gb_pid,
        "params_json": gb_pj,
        "code_id": code_id(gb_pid, gb_pj),
        "seed": 0,
    }
    hx_gb, hz_gb = gb.generate(24, gb_params["a_exps"], gb_params["b_exps"], seed=0)
    rx_gb, rz_gb = regenerate(gb_row)
    assert np.array_equal(rx_gb, hx_gb) and np.array_equal(rz_gb, hz_gb)

    # 3. HGP (asymmetric)
    hgp_params = {"m1": 2, "n1": 3, "shifts1": [0, 1], "m2": 3, "n2": 6, "shifts2": [0, 1, 3]}
    hgp_pid = "hgp_v1_asym_rep_wt3"
    hgp_pj = canonical_params_json(hgp_pid, hgp_params)
    assert hgp_pj == hgp_params_json(**hgp_params)
    hgp_row = {
        "construction_program_id": hgp_pid,
        "params_json": hgp_pj,
        "code_id": code_id(hgp_pid, hgp_pj),
        "seed": 0,
    }
    hx_hgp, hz_hgp = hgp.generate(**hgp_params, seed=0)
    rx_hgp, rz_hgp = regenerate(hgp_row)
    assert np.array_equal(rx_hgp, hx_hgp) and np.array_equal(rz_hgp, hz_hgp)


def test_m1_codes03_regenerate_rejects_tampering_and_noncanonical():
    gb_pj = gb_params_json(24, [0, 2, 8, 15], [0, 2, 12, 17])
    pid = "gb_v1_wt4_4_pk48"
    # Tampered code_id
    with pytest.raises(ValueError, match="code_id"):
        regenerate(
            {
                "construction_program_id": pid,
                "params_json": gb_pj,
                "code_id": f"{pid}-000000000000",
                "seed": 0,
            }
        )
    # Non-canonical whitespace in params_json (even if code_id matches it)
    non_canon = json.dumps(json.loads(gb_pj), indent=2)
    with pytest.raises(ValueError, match="canonical"):
        regenerate(
            {
                "construction_program_id": pid,
                "params_json": non_canon,
                "code_id": code_id(pid, non_canon),
                "seed": 0,
            }
        )
