"""A code's stored identity: ``params_json``, ``code_id``, ``family``, and ``regenerate`` (INV-7).

``params_json`` is the canonical JSON of a BB code's parameters: keys ``l``,
``m``, ``a_exps``, ``b_exps``, sorted, no whitespace, exponents as lists of
ints. ``gb_params_json`` and ``hgp_params_json`` provide the analogous
canonical JSON for GB and HGP codes, and ``canonical_params_json`` dispatches
by ``construction_program_id`` family. ``code_id`` is CONTRACT's
``{program_id}-{sha256(params_json)[:12]}``.

``regenerate(row)`` rebuilds ``H_X`` and ``H_Z`` from what a row stores:
``construction_program_id``, ``params_json`` and ``seed``. It checks the
row's ``code_id`` against the formula first, so a row whose parameters were
edited after its id was derived is refused, not silently regenerated as a
different code.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from qecscreen.codes.bb import generate as generate_bb
from qecscreen.codes.gb import generate as generate_gb
from qecscreen.codes.hgp import generate as generate_hgp

__all__ = [
    "params_json",
    "gb_params_json",
    "hgp_params_json",
    "canonical_params_json",
    "code_id",
    "family",
    "regenerate",
]

# construction_program_id prefix -> family (spec/architecture.md §3).
_FAMILIES = {"bb_v1": "BB", "gb_v1": "GB", "hgp_v1": "HGP"}


def params_json(l: int, m: int, a_exps: Sequence[Sequence[int]], b_exps: Sequence[Sequence[int]]) -> str:
    """Canonical JSON of a BB code's parameters (sorted keys, no whitespace)."""
    params = {
        "a_exps": [list(map(int, e)) for e in a_exps],
        "b_exps": [list(map(int, e)) for e in b_exps],
        "l": int(l),
        "m": int(m),
    }
    return json.dumps(params, sort_keys=True, separators=(",", ":"))


def gb_params_json(l: int, a_exps: Sequence[int], b_exps: Sequence[int]) -> str:
    """Canonical JSON of a GB code's parameters (sorted keys, no whitespace)."""
    params = {
        "a_exps": [int(e) for e in a_exps],
        "b_exps": [int(e) for e in b_exps],
        "l": int(l),
    }
    return json.dumps(params, sort_keys=True, separators=(",", ":"))


def hgp_params_json(
    m1: int,
    n1: int,
    shifts1: Sequence[int],
    m2: int,
    n2: int,
    shifts2: Sequence[int],
) -> str:
    """Canonical JSON of an HGP code's parameters (sorted keys, no whitespace)."""
    params = {
        "m1": int(m1),
        "m2": int(m2),
        "n1": int(n1),
        "n2": int(n2),
        "shifts1": [int(s) for s in shifts1],
        "shifts2": [int(s) for s in shifts2],
    }
    return json.dumps(params, sort_keys=True, separators=(",", ":"))


def canonical_params_json(construction_program_id: str, params: Mapping[str, Any]) -> str:
    """Dispatch canonical parameter JSON serialization by construction program family."""
    fam = family(construction_program_id)
    if fam == "BB":
        return params_json(params["l"], params["m"], params["a_exps"], params["b_exps"])
    if fam == "GB":
        return gb_params_json(params["l"], params["a_exps"], params["b_exps"])
    if fam == "HGP":
        return hgp_params_json(
            params["m1"],
            params["n1"],
            params["shifts1"],
            params["m2"],
            params["n2"],
            params["shifts2"],
        )
    raise KeyError(f"no canonical serializer for family {fam!r}")  # pragma: no cover


def code_id(construction_program_id: str, params: str) -> str:
    """``{program_id}-{sha256(params_json)[:12]}`` (CONTRACT, IDs)."""
    digest = hashlib.sha256(params.encode("utf-8")).hexdigest()[:12]
    return f"{construction_program_id}-{digest}"


def family(construction_program_id: str) -> str:
    """Map ``bb_v1_*`` / ``gb_v1_*`` / ``hgp_v1_*`` to family; ``KeyError`` if unknown (N-09)."""
    for prefix, name in _FAMILIES.items():
        if construction_program_id == prefix or construction_program_id.startswith(prefix + "_"):
            return name
    raise KeyError(
        f"no family for construction_program_id {construction_program_id!r}; "
        f"known prefixes: {sorted(_FAMILIES)}"
    )


def regenerate(row: Mapping[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """``(H_X, H_Z)`` from a row's ``construction_program_id``, ``params_json`` and ``seed`` (INV-7)."""
    program = row["construction_program_id"]
    stored = row["params_json"]
    if code_id(program, stored) != row["code_id"]:
        raise ValueError(
            f"code_id {row['code_id']!r} does not match its construction_program_id and "
            "params_json under CONTRACT's formula; refusing to regenerate"
        )
    fam = family(program)
    params = json.loads(stored)
    if fam == "BB":
        if params_json(**params) != stored:
            raise ValueError("params_json is not in canonical form")
        return generate_bb(
            params["l"],
            params["m"],
            [tuple(e) for e in params["a_exps"]],
            [tuple(e) for e in params["b_exps"]],
            seed=int(row["seed"]),
        )
    if fam == "GB":
        if gb_params_json(**params) != stored:
            raise ValueError("params_json is not in canonical form")
        return generate_gb(
            params["l"],
            params["a_exps"],
            params["b_exps"],
            seed=int(row["seed"]),
        )
    if fam == "HGP":
        if hgp_params_json(**params) != stored:
            raise ValueError("params_json is not in canonical form")
        return generate_hgp(
            params["m1"],
            params["n1"],
            params["shifts1"],
            params["m2"],
            params["n2"],
            params["shifts2"],
            seed=int(row["seed"]),
        )
    raise KeyError(f"no generator for family {fam!r}")  # pragma: no cover
