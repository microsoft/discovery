"""Frozen, evidence-gated thermal studies.

The core design helper is advisory. Thermal GCI uses general unequal-ratio
order solving and refuses
unidentified zero uncertainty. A GCI belongs to one three-member refinement
series, not to different candidate designs.  Each design needs its own study;
this API does not compose uncertainty estimates from other studies.

Spatial refinement currently supports tensor grids and fitted material regions,
not arbitrary changing simplex domains or explicit element-material labels.
Declared spatial sizes are maximum *simplex edge lengths*, in metres, checked
against ``build(problem).diagnostics['h_m']`` to relative tolerance 1e-8 before
freeze/staging.  Temporal sizes are time steps in seconds, at the same horizon
on the same mesh.  Temperature GCI must use a derived temperature difference,
not a percentage of absolute Kelvin temperature.  None of these numerical
criteria establishes physical validation.

Assessments pin every observed member/ancestor journal tip.  Read operations
never create a study store, assess a study, or trust the convenience assessment
file.  A current signed assessment is replayed without writing; an assessment
whose member tips changed is exposed only as recorded, stale history.
"""

from __future__ import annotations

import json
import math
import re
import time
import uuid
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import Field, model_validator

from ..core import integrity
from ..core.design import quadratic_surrogate
from ..core.gci import gci
from ..core.hashing import sha256_json
from ..core.models import Identifier, Number, Positive, Record, Verdict
from . import runner
from .catalog import N, known_metrics
from .mesh import build
from .models import CaseBundle

_STUDY_ID = re.compile(r"S[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_REFINEMENTS = {"refinement", "temporal_refinement"}
_SIZE_RTOL = 1e-8


class Member(Record):
    name: Identifier
    bundle: dict
    parameters: dict[str, Number] = Field(default_factory=dict, max_length=8)
    h: Positive | None = None  # Maximum mesh edge (m), or temporal step (s).


class Criterion(Record):
    """Every criterion addresses the same complete, frozen study membership."""

    id: Identifier
    kind: Literal["all_accept", "gci", "monotonic", "range", "best"]
    metric: str | None = Field(default=None, min_length=1, max_length=128)
    max_gci_pct: Positive | None = None
    safety_factor: float = Field(default=1.25, ge=1.0, le=3.0)
    parameter: str | None = Field(default=None, min_length=1, max_length=64)
    direction: Literal["increasing", "decreasing"] | None = None
    bounds: list[Number] | None = None
    goal: Literal["minimize", "maximize"] | None = None
    uncertainty_pct: float = Field(default=0.0, ge=0, le=100, allow_inf_nan=False)
    uncertainty_from: Identifier | None = None
    min_accepted: int | None = Field(default=None, ge=1)
    rationale: str = Field(min_length=8, max_length=2000)

    @model_validator(mode="after")
    def complete(self) -> Criterion:
        need = {"gci": ("metric", "max_gci_pct"),
                "monotonic": ("metric", "parameter", "direction"),
                "range": ("metric", "bounds"), "best": ("metric", "goal"), "all_accept": ()}[self.kind]
        missing = [key for key in need if getattr(self, key) is None]
        if missing:
            raise ValueError(f"{self.kind} criterion requires {missing}")
        if self.bounds is not None and (len(self.bounds) != 2 or not self.bounds[0] < self.bounds[1]):
            raise ValueError("bounds must be two increasing numbers")
        if self.uncertainty_from is not None and self.kind != "best":
            raise ValueError("uncertainty_from applies only to a best criterion")
        if self.min_accepted is not None and self.kind != "all_accept":
            raise ValueError("min_accepted applies only to all_accept")
        return self


class Study(Record):
    schema_version: Literal["1.0"] = "1.0"
    id: Identifier
    title: str = Field(min_length=5, max_length=256)
    requested_prompt: str = Field(min_length=5, max_length=32000)
    kind: Literal["sweep", "refinement", "temporal_refinement", "candidates"]
    members: list[Member] = Field(min_length=2, max_length=32)
    criteria: list[Criterion] = Field(min_length=1, max_length=32)
    design_bounds: dict[str, list[Number]] = Field(default_factory=dict, max_length=6)

    @model_validator(mode="after")
    def consistent(self) -> Study:
        if len({m.name for m in self.members}) != len(self.members):
            raise ValueError("member names must be unique")
        by_id = {c.id: c for c in self.criteria}
        if len(by_id) != len(self.criteria):
            raise ValueError("criterion ids must be unique")
        if not any(c.kind == "all_accept" for c in self.criteria):
            raise ValueError("a study must include an all_accept criterion")
        grids = [c for c in self.criteria if c.kind == "gci"]
        if self.kind in _REFINEMENTS and not grids:
            raise ValueError("a refinement study needs a gci criterion")
        if grids:
            if self.kind not in _REFINEMENTS:
                raise ValueError("GCI requires a dedicated refinement study for each design, not a candidate/sweep GCI")
            if len(self.members) != 3 or any(m.h is None for m in self.members):
                raise ValueError("GCI requires exactly three members with distinct h in a dedicated study")
            sizes = sorted(m.h for m in self.members)
            if any(math.isclose(a, b, rel_tol=_SIZE_RTOL) for a, b in zip(sizes, sizes[1:])):
                raise ValueError("GCI requires three distinct h, ordered fine to coarse for computation")
        for c in self.criteria:
            if c.min_accepted is not None and c.min_accepted > len(self.members):
                raise ValueError("min_accepted exceeds the study membership")
            if c.parameter is not None and any(c.parameter not in m.parameters for m in self.members):
                raise ValueError(f"every member must set parameter {c.parameter!r}")
            if c.kind == "monotonic" and len({m.parameters[c.parameter] for m in self.members}) != len(self.members):
                raise ValueError("monotonic parameter values must be distinct")
            if c.uncertainty_from:
                dependency = by_id.get(c.uncertainty_from)
                if dependency is None or dependency.kind != "gci":
                    raise ValueError("uncertainty_from must name a gci criterion")
                if dependency.metric != c.metric:
                    raise ValueError("uncertainty_from must use the same metric and complete member set")
        for parameter, bounds in self.design_bounds.items():
            if len(bounds) != 2 or not bounds[0] < bounds[1]:
                raise ValueError(f"design bounds for {parameter!r} must be two increasing numbers")
            if any(parameter not in m.parameters or not bounds[0] <= m.parameters[parameter] <= bounds[1]
                   for m in self.members):
                raise ValueError(f"every member must set {parameter!r} within its design bounds")
        return self


def studies_root(*, create: bool = False) -> Path:
    path = runner.runs_root(create=False).parent / "studies"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def study_dir(study_id: str) -> Path:
    if not isinstance(study_id, str) or not _STUDY_ID.fullmatch(study_id):
        raise ValueError("invalid study id")
    path = studies_root() / study_id
    if not path.is_dir():
        raise FileNotFoundError(f"unknown study {study_id}")
    return path


def load_spec(path: Path) -> dict:
    """Read a spec, resolving optional bundle_file paths relative to that spec."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    for member in data.get("members", []):
        if "bundle_file" in member:
            if "bundle" in member:
                raise ValueError("supply bundle or bundle_file, not both")
            member["bundle"] = json.loads((path.parent / member.pop("bundle_file")).read_text(encoding="utf-8"))
    return data


def _metric_unit(criterion: Criterion, bundles: dict[str, CaseBundle]) -> str:
    units = {}
    for name, bundle in bundles.items():
        spec = known_metrics(bundle).get(criterion.metric)
        if spec is None or spec[0] != N:
            raise ValueError(f"criterion {criterion.id!r}: member {name!r} must declare numeric metric {criterion.metric!r}")
        unit = spec[1]
        if not isinstance(unit, str) or not unit.strip():
            raise ValueError(f"criterion {criterion.id!r}: member {name!r} has a blank metric unit")
        units[name] = unit
    if len(set(units.values())) != 1:
        raise ValueError(f"criterion {criterion.id!r}: metric unit mismatch across members: {units}")
    return next(iter(units.values()))


def _metric_method(bundle: CaseBundle, metric: str) -> dict:
    """Bind readout/derived definitions, including reaction versus boundary law."""
    quantities = {f"quantity.{q.name}": q for q in bundle.diagnostics.quantities}
    derived = {f"derived.{d.name}": d for d in bundle.diagnostics.derived}
    memo: dict[str, str] = {}

    def definition(name: str, seen: frozenset[str] = frozenset()) -> str:
        if name in seen:
            raise ValueError("cyclic derived metric definition")
        if name in memo:
            return memo[name]
        if name in quantities:
            quantity = quantities[name]
            out = quantity.model_dump(mode="json")
            if quantity.kind == "heat_rate_out":
                boundary = bundle.problem.boundaries[quantity.boundary]
                out["readout"] = "dirichlet_reaction" if boundary.kind == "temperature" else "boundary_law"
        elif name in derived:
            d = derived[name]
            out = {"derived": d.model_dump(mode="json"), "a": definition(d.a, seen | {name}),
                   "b": definition(d.b, seen | {name}) if d.b is not None else None}
        else:
            out = {"native_metric": name}
            if name in {"energy.imbalance_relative", "energy.max_imbalance_relative", "energy.algebraic_imbalance_relative"}:
                out["normalization_scale_W"] = bundle.diagnostics.energy_scale_W
        # A permitted 64-node derived DAG must not expand into an exponential
        # expression tree during validation or read-only replay.
        memo[name] = sha256_json(out)
        return memo[name]

    return {"adapter": bundle.adapter, "solver": bundle.solver,
            "solver_settings": bundle.problem.solver.model_dump(mode="json"),
            "time_method": "backward_euler_consistent_capacity" if bundle.problem.time else "steady",
            "metric": definition(metric)}


def _temperature_difference(bundle: CaseBundle, metric: str) -> bool:
    """Recognize offset-cancelling derived temperature differences, not aliases."""
    derived = {f"derived.{d.name}": d for d in bundle.diagnostics.derived}
    known = known_metrics(bundle)
    memo: dict[str, tuple[float | None, bool]] = {}

    def offset(name: str, seen: frozenset[str] = frozenset()) -> tuple[float | None, bool]:
        if name in seen or known.get(name) != (N, "K"):
            return None, False
        if name in memo:
            return memo[name]
        if name not in derived:
            return 1.0, False
        d = derived[name]
        a, delta = offset(d.a, seen | {name})
        if a is None or d.factor == 0:
            return None, False
        if d.op == "scale":
            result = a * d.factor, delta
        elif d.op == "difference" and d.a != d.b:
            b, _ = offset(d.b, seen | {name})
            result = ((a - b) * d.factor, True) if b is not None else (None, False)
        else:
            result = None, False
        memo[name] = result
        return result

    weight, difference = offset(metric)
    return difference and weight == 0.0


def _bind_criterion(c: Criterion, bundles: dict[str, CaseBundle]) -> str:
    unit = _metric_unit(c, bundles)
    methods = {name: sha256_json(_metric_method(bundle, c.metric)) for name, bundle in bundles.items()}
    if len(set(methods.values())) != 1:
        raise ValueError(f"criterion {c.id!r}: metric methods differ across members (selectors, derived definitions, or readout)")
    if c.kind == "gci" and unit == "K" and not all(_temperature_difference(b, c.metric) for b in bundles.values()):
        raise ValueError("temperature GCI requires a derived temperature difference (thermal rise), not absolute Kelvin")
    return unit


def _refinement_definition(bundle: CaseBundle, kind: str) -> dict:
    problem = bundle.problem
    definition = problem.model_dump(mode="json")
    if kind == "refinement":
        if problem.cell_materials is not None:
            raise ValueError("spatial refinement with explicit cell_materials requires normalization; use fitted regions")
        if problem.mesh.kind != "tensor":
            raise ValueError("spatial refinement currently requires tensor meshes; changing simplex domains are not normalized")
        definition["mesh"] = {"kind": "tensor", "bounds_m": [[axis[0], axis[-1]] for axis in problem.mesh.axes]}
        if problem.time:
            # Checked independently by P1 nodal reprojection during preflight.
            definition["time"].pop("initial_temperature_K")
    else:
        if problem.time is None:
            raise ValueError("temporal_refinement requires transient members")
        definition["time"].pop("step_s")
        definition["time"].pop("max_steps")  # Allocation guard, not a change of physical horizon.
    return definition


def _preflight(study: Study, bundles: dict[str, CaseBundle]) -> None:
    """All validation here is read-only and precedes even runner.freeze."""
    for criterion in study.criteria:
        if criterion.kind != "all_accept":
            _bind_criterion(criterion, bundles)
    if study.kind in _REFINEMENTS:
        definitions = {sha256_json(_refinement_definition(b, study.kind)) for b in bundles.values()}
        if len(definitions) != 1:
            raise ValueError("refinement members must have the same problem, geometry bounds, materials, boundaries, scales, and time horizon")
    if study.kind == "temporal_refinement":
        for member in study.members:
            transient = bundles[member.name].problem.time
            if transient.step_s > transient.end_time_s:
                raise ValueError("temporal step_s must not exceed the horizon: shortened identical steps are not refinement")
            if not math.isclose(member.h, transient.step_s, rel_tol=_SIZE_RTOL):
                raise ValueError(f"member {member.name!r}: temporal h must match time.step_s in seconds")
        steps = sorted(bundle.problem.time.step_s for bundle in bundles.values())
        if any(math.isclose(a, b, rel_tol=_SIZE_RTOL) for a, b in zip(steps, steps[1:])):
            raise ValueError("temporal GCI requires three distinct actual time steps")
        return
    sized = [m for m in study.members if m.h is not None]
    if not sized:
        return
    # Keep only the reference mesh and the current mesh allocated.  No solve,
    # matrix assembly, runtime, signing key, or filesystem staging is involved.
    reference = max(sized, key=lambda member: member.h)
    reference_data = None
    reference_values = None
    actual_sizes = []
    for member in [reference, *(m for m in sized if m.name != reference.name)]:
        bundle = bundles[member.name]
        if bundle.problem.mesh.estimated_cells > bundle.budget.max_cells:
            raise ValueError("mesh exceeds max_cells before allocation")
        data = build(bundle.problem)
        actual = data.diagnostics.get("h_m")
        if type(actual) not in (int, float) or not math.isfinite(actual) or actual <= 0:
            raise ValueError("mesh build did not return a finite positive h_m")
        if not math.isclose(member.h, actual, rel_tol=_SIZE_RTOL):
            raise ValueError(f"member {member.name!r}: h must match maximum actual mesh edge h_m in metres (relative tolerance 1e-8)")
        actual_sizes.append(actual)
        if study.kind == "refinement" and bundle.problem.time:
            initial = bundle.problem.time.initial_temperature_K
            values = np.asarray(initial if isinstance(initial, list) else [initial] * data.basis.N, dtype=float)
            if member.name == reference.name:
                reference_data, reference_values = data, values
            else:
                projected = reference_data.basis.interpolator(reference_values)(data.mesh.p)
                if not np.isfinite(projected).all() or not np.allclose(values, projected, rtol=1e-13, atol=1e-10):
                    raise ValueError("spatial refinement initial nodal temperatures must reproject the same coarsest P1 initial field")
    if study.kind == "refinement":
        ordered = sorted(actual_sizes)
        if any(math.isclose(a, b, rel_tol=_SIZE_RTOL) for a, b in zip(ordered, ordered[1:])):
            raise ValueError("GCI requires three distinct actual mesh sizes")


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def prepare(spec: dict) -> dict:
    """Validate every member/comparison before staging any member; never solve."""
    study = Study.model_validate(spec)
    bundles = {m.name: CaseBundle.model_validate(m.bundle) for m in study.members}
    _preflight(study, bundles)
    frozen = {name: runner.freeze(b.model_dump(mode="json"), study_member=True)[0] for name, b in bundles.items()}
    for name, bundle in frozen.items():
        original = bundles[name]
        if not isinstance(bundle, CaseBundle) or any(sha256_json(getattr(bundle, field)) != sha256_json(getattr(original, field))
                                                     for field in ("problem", "diagnostics", "budget")):
            raise ValueError("freeze must preserve the validated thermal problem, diagnostics, and budget")
    for c in study.criteria:
        if c.kind != "all_accept":
            _bind_criterion(c, frozen)
    study = study.model_copy(update={"members": [m.model_copy(update={"bundle": frozen[m.name].model_dump(mode="json")})
                                               for m in study.members]})
    sid = "S" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    path = studies_root(create=True) / sid
    path.mkdir()
    _write(path / "study.json", study.model_dump(mode="json"))
    members = {m.name: runner.prepare(m.bundle, study=sid)["run_id"] for m in study.members}
    if len(set(members.values())) != len(members):
        raise integrity.IntegrityError("runner returned duplicate study member run ids")
    integrity.append(path, "prepared", study_sha256=integrity.file_sha256(path / "study.json"), members=members)
    return {"study_id": sid, "members": members, "criteria": [c.id for c in study.criteria],
            "next": "execute each member within its budget, finalize each lineage, then use discovery-thermal study-assess"}


def _load_study(study_id: str) -> tuple[Path, Study, dict[str, str], list[dict]]:
    path = study_dir(study_id)
    # The shared integrity layer normally initializes persistent lock sidecars.
    # A study read must instead fail closed if one was removed, not recreate it.
    key = integrity.key_path()
    if not all(item.is_file() for item in (path / "journal.jsonl", path / "journal.lock",
                                           key, key.with_name(key.name + ".lock"))):
        raise integrity.IntegrityError("study journal, signing key, or persistent lock is missing; read-only replay cannot initialize it")
    records = integrity.verify_journal(path)
    if records[0].get("event") != "prepared":
        raise integrity.IntegrityError("study journal does not start with preparation")
    integrity.require_file(path / "study.json", records[0].get("study_sha256"), "study.json")
    study = Study.model_validate(json.loads((path / "study.json").read_text(encoding="utf-8")))
    members = records[0].get("members")
    if not isinstance(members, dict) or set(members) != {m.name for m in study.members} or \
            any(not isinstance(rid, str) or not rid for rid in members.values()) or len(set(members.values())) != len(members):
        raise integrity.IntegrityError("journaled study membership differs from the frozen spec")
    for event in records[1:]:
        record = event.get("record")
        if event.get("event") != "study_assessed" or not isinstance(record, dict) or \
                sha256_json(record) != event.get("assessment_sha256") or \
                record.get("study_sha256") != sha256_json(study) or record.get("study_id") != study_id:
            raise integrity.IntegrityError("invalid journaled study assessment or digest")
    return path, study, members, records


def _verified_study(study_id: str) -> tuple[Path, Study, dict[str, str]]:
    """Compatibility-shaped accessor for the frozen spec and root membership."""
    path, study, members, _ = _load_study(study_id)
    return path, study, members


def _leaf(run_id: str) -> dict:
    """One bounded lineage traversal, not a running-state polling loop."""
    current = run_id
    tips = []
    root_bundle = None
    cap = 8  # ThermalBudget's hard schema bound; tightened to the root budget.
    for attempt in range(1, cap + 1):
        st = runner.verified(current)
        bundle = st["bundle"]
        plan = st["plan"]
        lineage = plan["lineage"]
        if root_bundle is None:
            root_bundle = bundle
            cap = root_bundle.budget.max_attempts
        if attempt > cap or plan["run_id"] != current or lineage != {
                "root": run_id, "parent": tips[-1]["run_id"] if tips else None, "attempt": attempt}:
            raise integrity.IntegrityError("invalid or over-budget study member lineage")
        if sha256_json(bundle.contract) != sha256_json(root_bundle.contract) or \
                sha256_json(bundle.budget) != sha256_json(root_bundle.budget):
            raise integrity.IntegrityError("study member lineage changed its frozen contract or budget")
        records = st["records"]
        tip = records[-1].get("hash") if records else None
        if not isinstance(tip, str) or not _DIGEST.fullmatch(tip):
            raise integrity.IntegrityError("study member has no verified journal tip")
        tips.append({"run_id": current, "journal_tip_sha256": tip})
        children = st["children"]
        if not children:
            return {**st, "_lineage_tips": tips, "_root_bundle": root_bundle}
        if len(children) != 1 or not isinstance(children[0], str) or children[0] in {item["run_id"] for item in tips}:
            raise integrity.IntegrityError("branched or cyclic study member lineage")
        current = children[0]
    raise integrity.IntegrityError("study member lineage exceeds the supported attempt limit")


def _leaves(study: Study, members: dict[str, str]) -> dict[str, dict]:
    leaves = {}
    for member in study.members:
        st = _leaf(members[member.name])
        if sha256_json(st["_root_bundle"]) != sha256_json(CaseBundle.model_validate(member.bundle)):
            raise integrity.IntegrityError("study member root bundle differs from its frozen study definition")
        leaves[member.name] = st
    return leaves


def _member_records(leaves: dict[str, dict]) -> dict:
    return {name: {"root_run": st["_lineage_tips"][0]["run_id"], "leaf_run": st["plan"]["run_id"],
                   "journal_tip_sha256": st["_lineage_tips"][-1]["journal_tip_sha256"],
                   "lineage_tips": st["_lineage_tips"],
                   "final": st["final"]["final_verdict"] if st["final"] else None,
                   "live_acceptance": st["final"].get("live_acceptance") is True if st["final"] else False}
            for name, st in leaves.items()}


def _value(st: dict, metric: str, unit: str) -> float | None:
    evidence = st["evidence"]
    value = evidence.metrics.get(metric) if evidence is not None else None
    if value is None or value.status != "measured" or value.unit != unit or type(value.value) not in (int, float):
        return None
    return float(value.value) if math.isfinite(value.value) else None


def _finite_json(value):
    """Core GCI can report infinity for a known divergent sequence; JSON cannot."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _finite_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_json(item) for item in value]
    return value


def _gci_bands(c: Criterion, study: Study, values: dict[str, float], dependency: dict) -> dict[str, float] | None:
    """Never apply a fine-grid percentage globally to the other grid levels."""
    detail = dependency.get("detail")
    if dependency.get("state") != "PASS" or not isinstance(detail, dict) or \
            set(detail.get("members", [])) != set(values) or len(values) != len(study.members):
        return None
    pct = detail.get("gci_fine_pct")
    if type(pct) not in (int, float) or not math.isfinite(pct) or pct < 0:
        return None
    if detail.get("status") == "converged" and len(set(values.values())) == 1:
        return dict.fromkeys(values, 0.0)
    order, extrapolated = detail.get("order"), detail.get("extrapolated")
    if detail.get("status") != "monotonic" or type(order) not in (int, float) or order <= 0 or \
            type(extrapolated) not in (int, float) or not math.isfinite(order) or not math.isfinite(extrapolated):
        return None
    grid = next(criterion for criterion in study.criteria if criterion.id == c.uncertainty_from)
    bands = {name: grid.safety_factor * abs(value - extrapolated) for name, value in values.items()}
    return bands if all(math.isfinite(band) for band in bands.values()) else None


def _compute(study_id: str, study: Study, leaves: dict[str, dict], *, expected_digest: str | None = None) -> dict:
    """Pure criterion evaluation; also used to replay a current signed decision."""
    bundles = {m.name: CaseBundle.model_validate(m.bundle) for m in study.members}
    members = _member_records(leaves)
    final = {name: record["final"] for name, record in members.items()}
    accepted = {name for name, record in members.items()
                if record["final"] == Verdict.ACCEPT.value and record["live_acceptance"]}
    changed = [name for name, st in leaves.items() if sha256_json(st["bundle"].problem) != sha256_json(bundles[name].problem)
               or sha256_json(st["bundle"].diagnostics) != sha256_json(bundles[name].diagnostics)]
    results = {}
    checked_values = {}
    # GCI is evaluated once before any dependent ranking, preserving authored
    # output order.  A forward reference must not turn uncertainty into zero.
    for c in sorted(study.criteria, key=lambda criterion: criterion.kind == "best"):
        r = {"id": c.id, "kind": c.kind, "rationale": c.rationale}
        values = {}
        if c.kind != "all_accept":
            try:
                unit = _bind_criterion(c, bundles)
                if changed:
                    raise ValueError(f"leaf problem/diagnostics differ from preregistered members: {changed}; prepare a new study")
                _bind_criterion(c, {name: st["bundle"] for name, st in leaves.items()})
            except ValueError as exc:
                r.update(state="UNKNOWN", detail={"issue": str(exc)})
                results[c.id] = r
                continue
            r["unit"] = unit
            required = accepted if c.kind == "best" else set(leaves)
            recorded_units = {name: leaves[name]["evidence"].metrics[c.metric].unit for name in sorted(required)
                              if leaves[name]["evidence"] is not None and c.metric in leaves[name]["evidence"].metrics}
            if any(recorded != unit for recorded in recorded_units.values()):
                r.update(state="UNKNOWN", detail={"issue": "recorded metric unit mismatch", "expected_unit": unit,
                                                   "recorded_units": recorded_units})
                results[c.id] = r
                continue
            values = {name: _value(st, c.metric, unit) for name, st in leaves.items()}
            missing = sorted(name for name in required if values[name] is None)
            if missing:
                r.update(state="UNKNOWN", detail={"issue": "metric missing, invalid or non-finite", "members": missing})
                results[c.id] = r
                continue
            checked_values[c.id] = {name: value for name, value in values.items() if name in accepted and value is not None}
        if c.kind == "all_accept":
            pending = [name for name, verdict in final.items() if verdict is None]
            failed = [name for name, verdict in final.items() if verdict is not None and name not in accepted]
            need = c.min_accepted or len(study.members)
            state = "PASS" if len(accepted) >= need else "UNKNOWN" if len(accepted) + len(pending) >= need else "FAIL"
            r.update(state=state, detail={"accepted": sorted(accepted), "required": need,
                                         "not_finalized": pending, "not_accepted": failed})
        elif c.kind != "best" and set(leaves) != accepted:
            r.update(state="UNKNOWN", detail="every member must be finalized live ACCEPT before cross-run criteria apply")
        elif c.kind == "gci":
            ordered = sorted(study.members, key=lambda member: member.h)
            try:
                result = gci([m.h for m in ordered], [values[m.name] for m in ordered], c.safety_factor)
                detail = _finite_json(result.as_dict())
                detail.update(members=[m.name for m in ordered], h=[m.h for m in ordered],
                              h_unit="s" if study.kind == "temporal_refinement" else "m",
                              scope="numerical discretization estimate only; no physical validation")
                if result.status == "converged":
                    state = "PASS"
                elif result.status == "divergent":
                    state = "FAIL"
                elif result.status == "monotonic" and result.gci_fine_pct is not None and math.isfinite(result.gci_fine_pct):
                    state = "PASS" if result.gci_fine_pct <= c.max_gci_pct else "FAIL"
                else:
                    state = "UNKNOWN"
                r.update(state=state, detail=detail)
            except (ArithmeticError, ValueError) as exc:
                r.update(state="UNKNOWN", detail={"issue": f"GCI unavailable: {exc}"})
        elif c.kind == "monotonic":
            seq = [values[m.name] for m in sorted(study.members, key=lambda member: member.parameters[c.parameter])]
            ok = all(b > a for a, b in zip(seq, seq[1:])) if c.direction == "increasing" else all(b < a for a, b in zip(seq, seq[1:]))
            r.update(state="PASS" if ok else "FAIL", detail={"ordered_values": seq})
        elif c.kind == "range":
            lo, hi = c.bounds
            bad = {name: value for name, value in values.items() if not lo <= value <= hi}
            r.update(state="FAIL" if bad else "PASS", detail={"values": values, "outside": bad})
        elif c.kind == "best":
            pool = checked_values[c.id]
            if len(pool) < 2 or any(verdict is None for verdict in final.values()):
                r.update(state="UNKNOWN", detail="fewer than two accepted candidates, or members not finalized")
            else:
                ranked = sorted(pool.items(), key=lambda item: item[1], reverse=c.goal == "maximize")
                bands = {name: c.uncertainty_pct / 100 * abs(value) for name, value in pool.items()}
                if c.uncertainty_from:
                    dependency = next(item for item in study.criteria if item.id == c.uncertainty_from)
                    gci_bands = _gci_bands(c, study, pool, results.get(c.uncertainty_from, {}))
                    if dependency.metric != c.metric or gci_bands is None:
                        r.update(state="UNKNOWN", detail="referenced GCI unavailable or not coherent for the same metric and member set")
                        results[c.id] = r
                        continue
                    bands = {name: max(bands[name], gci_bands[name]) for name in pool}
                (best, vb), (second, vs) = ranked[:2]
                margin, band = abs(vb - vs), bands[best] + bands[second]
                if not math.isfinite(margin) or not math.isfinite(band):
                    r.update(state="UNKNOWN", detail={"issue": "ranking arithmetic is non-finite"})
                else:
                    r.update(state="PASS" if margin > band else "UNKNOWN", detail={
                        "ranking": ranked, "best": best, "runner_up": second, "margin": margin,
                        "combined_uncertainty": band, "uncertainty_pct": c.uncertainty_pct,
                        "uncertainty_by_member": bands, "uncertainty_from": c.uncertainty_from,
                        "excluded_not_accepted": sorted(set(values) - accepted)})
        results[c.id] = r
    states = [result["state"] for result in results.values()]
    record = {"study_id": study_id,
              "verdict": "REJECT" if "FAIL" in states else "INCONCLUSIVE" if "UNKNOWN" in states else "ACCEPT",
              "criteria": [results[c.id] for c in study.criteria], "members": members, "study_sha256": sha256_json(study)}
    if study.design_bounds:
        bounds = {key: tuple(value) for key, value in study.design_bounds.items()}
        for c in study.criteria:
            if c.kind == "best":
                values = checked_values.get(c.id, {})
                points = [(m.parameters, values[m.name]) for m in study.members if m.name in values]
                record["surrogate"] = quadratic_surrogate([p for p, _ in points], [v for _, v in points], bounds, c.goal) \
                    if points else {"ok": False, "reason": "no unit/method-consistent accepted points"}
                break
    record = _finite_json(record)
    if expected_digest is not None and sha256_json(record) != expected_digest:
        raise integrity.IntegrityError("recomputed study assessment differs from the journaled record")
    return record


def verified(study_id: str) -> dict:
    """Read-only replay of a current assessment, or explicitly stale history."""
    path, study, members, records = _load_study(study_id)
    leaves = _leaves(study, members)
    event = integrity.last(records, "study_assessed")
    recorded = event["record"] if event else None
    stale = recorded is not None and recorded.get("members") != _member_records(leaves)
    assessment = _compute(study_id, study, leaves, expected_digest=event["assessment_sha256"]) \
        if event and not stale else None
    return {"path": path, "records": records, "study": study, "members": members, "leaves": leaves,
            "assessment": assessment, "recorded_assessment": recorded, "stale": stale}


def status(study_id: str) -> dict:
    state = verified(study_id)
    members = {}
    for name, st in state["leaves"].items():
        members[name] = {"root_run": state["members"][name], "leaf_run": st["plan"]["run_id"],
                         "final": st["final"]["final_verdict"] if st["final"] else None,
                         "verdict": st["assessment"].verdict.value if st["assessment"] else None,
                         "started": st["started"], "pending": st["pending"],
                         "journal_tip_sha256": st["_lineage_tips"][-1]["journal_tip_sha256"]}
    return {"study_id": study_id, "members": members, "assessment": state["assessment"],
            "recorded_assessment": state["recorded_assessment"] if state["stale"] else None, "stale": state["stale"]}


def assess(study_id: str) -> dict:
    path, study, members, _ = _load_study(study_id)
    leaves = _leaves(study, members)
    record = _compute(study_id, study, leaves)
    # Bounded consistency check, not an automatic retry or a monitor.  If a
    # member advances during evaluation, leave no newly signed decision behind.
    if record["members"] != _member_records(_leaves(study, members)):
        raise integrity.IntegrityError("study members changed during assessment; request a fresh assessment explicitly")
    integrity.append(path, "study_assessed", record=record, assessment_sha256=sha256_json(record))
    _write(path / "study_assessment.json", record)
    (path / "study_report.md").write_text(_report(study, record), encoding="utf-8")
    return {**record, "report": str(path / "study_report.md")}


def _report(study: Study, record: dict) -> str:
    unit = r"$\mathrm{s}$" if study.kind == "temporal_refinement" else r"$\mathrm{m}$"
    lines = [f"# {study.title}", "", f"**Study verdict:** `{record['verdict']}` ({study.kind})", "",
             "Acceptance means only that the frozen cross-run criteria passed on the pinned member snapshot.",
             "Discretization estimates are not physical validation or a guarantee of continuum accuracy.",
             "Each candidate design requires its own dedicated refinement study; a fine-grid GCI is never a global design uncertainty.",
             "Temperature GCI uses a derived thermal rise/difference, not absolute Kelvin temperature.", "",
             "## Request", "", study.requested_prompt.strip(), "", "## Members", "",
             f"| Member | Parameters | $h$ ({unit}) | Final | Leaf run | Journal tip |", "|---|---|---|---|---|---|"]
    for member in study.members:
        info = record["members"][member.name]
        lines.append(f"| {member.name} | {json.dumps(member.parameters)} | {member.h or ''} | {info['final']} | "
                     f"`{info['leaf_run']}` | `{info['journal_tip_sha256']}` |")
    lines += ["", "## Criteria", ""]
    for result in record["criteria"]:
        lines += [f"### {result['id']} ({result['kind']}): {result['state']}", "", result["rationale"], ""]
        if "unit" in result:
            lines += [f"Recorded comparison unit: `{result['unit']}`.", ""]
        lines += ["```json", json.dumps(result.get("detail"), indent=1, allow_nan=False), "```", ""]
    if "surrogate" in record:
        lines += ["## Surrogate (advisory only)", "", "```json", json.dumps(record["surrogate"], indent=1), "```", "",
                  "A surrogate is not evidence. Verify any suggested point with a new, frozen, contract-checked run."]
    return "\n".join(lines) + "\n"