"""Synthetic study/runner controls: no container, solver, or scientific campaign.

Study journals use the real isolated integrity implementation.  Member states,
including native-shaped final/live flags, are exclusively in-memory test doubles.
They are not production evidence.  Loading the new study under an isolated
module name lets these controls run while the parent implements runner.py,
without installing a fake runner into the production package permanently.
"""

from __future__ import annotations

import ast
from copy import deepcopy
import importlib.util
import itertools
import json
import math
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest

from discovery_thermal.core.hashing import sha256_json
from discovery_thermal.core.models import Assessment, Evidence, Metric, Verdict
from discovery_thermal.thermal import catalog, models, solver
import discovery_thermal.thermal as thermal_package


def _bundle(n=4, *, transient=False, dimensions=1):
    axes = [[i / n for i in range(n + 1)] for _ in range(dimensions)]
    boundaries = {axis + side: {"kind": "insulated"}
                  for axis in "xyz"[:dimensions] for side in ("min", "max")}
    boundaries.update(xmin={"kind": "temperature", "temperature_K": 300.0},
                      xmax={"kind": "temperature", "temperature_K": 400.0})
    problem = {"mesh": {"axes": axes}, "materials": {"solid": {
        "conductivity_W_mK": 2.0, "density_kg_m3": 3.0, "heat_capacity_J_kgK": 4.0}},
        "default_material": "solid", "boundaries": boundaries}
    if dimensions == 1:
        problem["cross_section_m2"] = 0.1
    elif dimensions == 2:
        problem["thickness_m"] = 0.1
    if transient:
        problem["time"] = {"end_time_s": 1.0, "step_s": 0.1, "max_steps": 100,
                           "initial_temperature_K": 300.0}
    return {
        "name": f"synthetic-member-{n}", "problem": problem,
        "diagnostics": {"quantities": [
            {"name": "mean", "kind": "temperature_mean"},
            {"name": "reservoir", "kind": "boundary_temperature", "boundary": "xmin"},
            {"name": "power", "kind": "heat_rate_out", "boundary": "xmax"},
            {"name": "probe", "kind": "probe", "point_m": [0.25] * dimensions}],
            "derived": [{"name": "delta", "op": "difference", "a": "quantity.mean",
                         "b": "quantity.reservoir", "unit": "K"}]},
        "contract": {"id": "synthetic-health", "title": "Synthetic member control",
                     "requested_prompt": "Exercise the study framework with fake runner state only.",
                     "regime": "transient" if transient else "steady",
                     "checks": [{"id": "completed", "metric": "execution.completed", "operator": "true",
                                 "category": "execution", "rationale": "A synthetic framework health predicate."}],
                     "objectives": [{"id": "health", "description": "Synthetic framework health only.",
                                     "check_ids": ["completed"]}]},
        "budget": {"max_attempts": 4, "max_cells": 200000},
    }


def _criterion(kind="range", *, metric="quantity.power", identifier="cross"):
    result = {"id": identifier, "kind": kind, "metric": metric,
              "rationale": "Compare only preregistered, commensurate synthetic member measurements."}
    result.update({"gci": {"max_gci_pct": 5.0}, "range": {"bounds": [0.0, 1000.0]},
                   "monotonic": {"parameter": "x", "direction": "increasing"},
                   "best": {"goal": "minimize"}}[kind])
    return result


def _spec(kind="sweep", *, cross="range", metric="quantity.power", transient=False, dimensions=1):
    members = []
    for i, size in enumerate((0.125, 0.25, 0.5)):
        n = round(1 / size) if kind == "refinement" else 4
        data = _bundle(n, transient=transient or kind == "temporal_refinement", dimensions=dimensions)
        data["name"] = f"synthetic-m{i}"
        member = {"name": f"m{i}", "bundle": data, "parameters": {"x": float(i)}}
        if kind == "temporal_refinement":
            data["problem"]["time"]["step_s"] = size
            member["h"] = size
        elif kind == "refinement":
            member["h"] = math.sqrt(dimensions) * size
        members.append(member)
    return {"id": "synthetic-study", "title": "Synthetic thermal study", "kind": kind,
            "requested_prompt": "Test deterministic study behavior without performing scientific execution.",
            "members": members,
            "criteria": [{"id": "health", "kind": "all_accept",
                          "rationale": "Require finalized live-accepted fake runner states."}, _criterion(cross, metric=metric)]}


class _FakeRunner(ModuleType):
    def __init__(self, base):
        super().__init__("discovery_thermal.thermal.runner")
        self.base = base
        self.states = {}
        self.calls = []
        self.reads = []
        self.freeze_hook = None

    def runs_root(self, create=False):
        self.calls.append(("runs_root", create))
        path = self.base / "runs"
        if create:
            path.mkdir(parents=True, exist_ok=True)
        return path

    def run_dir(self, run_id):
        return self.states[run_id]["path"]

    def freeze(self, data, *, study_member=False):
        bundle = models.CaseBundle.model_validate(data)
        self.calls.append(("freeze", bundle.name, study_member))
        if self.freeze_hook:
            self.freeze_hook(bundle)
        bundle = bundle.model_copy(update={"contract": bundle.contract.model_copy(update={"authority": "frozen"})})
        return bundle, {"warnings": [], "estimate": {}}

    def prepare(self, data, parent_run_id=None, *, study=None):
        bundle = models.CaseBundle.model_validate(data)
        self.calls.append(("prepare", bundle.name, study))
        run_id = f"run-{len(self.states) + 1}"
        path = self.runs_root(create=True) / run_id
        path.mkdir()
        parent = self.states.get(parent_run_id)
        lineage = {"root": parent["plan"]["lineage"]["root"] if parent else run_id,
                   "parent": parent_run_id,
                   "attempt": parent["plan"]["lineage"]["attempt"] + 1 if parent else 1}
        self.states[run_id] = {
            "path": path, "records": [], "bundle": bundle,
            "plan": {"run_id": run_id, "lineage": lineage, "budget": bundle.budget.model_dump(mode="json"),
                     "contract_sha256": sha256_json(bundle.contract), "case_sha256": sha256_json(bundle.problem)},
            "pending": [], "started": False, "children": [], "assessment": None,
            "evidence": None, "final": None,
        }
        self.bump(run_id, "prepared")
        if parent:
            parent["children"].append(run_id)
            self.bump(parent_run_id, "child_prepared")
        return {"run_id": run_id}

    def verified(self, run_id):
        self.reads.append(run_id)
        return self.states[run_id]

    def summary(self, run_id):
        return {"run_id": run_id, "final": self.states[run_id]["final"]}

    def bump(self, run_id, event="synthetic_progress"):
        records = self.states[run_id]["records"]
        body = {"run_id": run_id, "event": event, "seq": len(records)}
        records.append({**body, "hash": sha256_json(body)})

    def finish(self, run_id, value=100.0, *, metric="quantity.power", unit="W", verdict="ACCEPT", live=True):
        state = self.states[run_id]
        state["evidence"] = Evidence(
            run_id=run_id, origin="synthetic", solver_invoked=False,
            contract_sha256=state["plan"]["contract_sha256"], case_sha256=state["plan"]["case_sha256"],
            metrics={metric: Metric(value=value, unit=unit, source="in-memory study regression control")})
        state["assessment"] = Assessment(
            run_id=run_id, verdict=Verdict(verdict), evidence_origin="synthetic", solver_invoked=False,
            live_acceptance=False, contract_sha256=state["plan"]["contract_sha256"], checks=[],
            unresolved=[], limitations=["Synthetic framework control, not scientific evidence."])
        state["final"] = {"final_verdict": verdict, "live_acceptance": live}
        state["started"] = True
        self.bump(run_id, "synthetic_finalized")

    def child(self, parent_run_id):
        return self.prepare(self.states[parent_run_id]["bundle"].model_dump(mode="json"), parent_run_id)["run_id"]


@pytest.fixture
def harness(tmp_path, monkeypatch):
    fake = _FakeRunner(tmp_path / "store")
    monkeypatch.setenv("DISCOVERY_THERMAL_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(tmp_path / "keys" / "journal.key"))
    monkeypatch.setenv("DISCOVERY_THERMAL_RUNS", str(fake.base / "runs"))
    monkeypatch.setitem(sys.modules, "discovery_thermal.thermal.runner", fake)
    monkeypatch.setattr(thermal_package, "runner", fake, raising=False)
    name = "discovery_thermal.thermal._study_synthetic_controls"
    spec = importlib.util.spec_from_file_location(name, Path(models.__file__).with_name("study.py"))
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)

    def no_science(*args, **kwargs):
        pytest.fail("Study controls must not invoke a heat solver or a production execution route")

    monkeypatch.setattr(solver, "solve", no_science)
    return SimpleNamespace(study=module, runner=fake, base=tmp_path, monkeypatch=monkeypatch)


def _stage(harness, spec=None, *, values=(100.01, 100.04, 100.16), metric="quantity.power", unit="W"):
    spec = spec or _spec()
    prepared = harness.study.prepare(spec)
    for (name, run_id), value in zip(prepared["members"].items(), values):
        harness.runner.finish(run_id, value, metric=metric, unit=unit)
    return prepared


def _cross(result, identifier="cross"):
    return next(criterion for criterion in result["criteria"] if criterion["id"] == identifier)


def _no_staging(harness):
    assert not harness.runner.base.exists()
    assert not any(call[0] == "prepare" for call in harness.runner.calls)
    assert not (harness.base / "keys").exists()


def _snapshot(path):
    return {p.relative_to(path).as_posix(): ("dir",) if p.is_dir() else (p.read_bytes(), p.stat().st_mtime_ns)
            for p in path.rglob("*")}


def test_isolated_thermal_models_and_preserved_generic_algorithms(harness):
    sut = harness.study
    assert sut.CaseBundle is models.CaseBundle
    assert sut.gci.__module__ == "discovery_thermal.core.gci"
    assert sut.quadratic_surrogate.__module__ == "discovery_thermal.core.design"
    tree = ast.parse(Path(sut.__file__).read_text(encoding="utf-8"))
    imports = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not any("discovery_physics" in module or "thermal_analysis" in module for module in imports)


@pytest.mark.parametrize("kind", ["sweep", "refinement", "temporal_refinement", "candidates"])
def test_exact_supported_study_kinds(kind, harness):
    spec = _spec(kind, cross="gci" if "refinement" in kind else "range")
    assert harness.study.Study.model_validate(spec).kind == kind


@pytest.mark.parametrize("kind", ["mesh_refinement", "temporal", "design", "legacy", ""])
def test_other_study_kinds_are_refused(kind, harness):
    spec = _spec()
    spec["kind"] = kind
    with pytest.raises(ValueError):
        harness.study.prepare(spec)
    _no_staging(harness)


@pytest.mark.parametrize("change", [
    "duplicate_member", "duplicate_criterion", "no_health", "no_gci", "two_grids", "four_grids",
    "duplicate_h", "missing_h", "wrong_dependency", "different_dependency_metric", "candidate_gci",
    "sweep_gci", "too_many_accepted", "bad_bounds", "tied_parameter", "bad_design_bounds",
    "missing_design_parameter", "outside_design_bounds", "uncertainty_on_range", "minimum_on_range",
])
def test_invalid_study_is_refused_before_any_freeze_or_staging(change, harness):
    spec = _spec("refinement", cross="gci")
    if change == "duplicate_member":
        spec["members"][-1]["name"] = "m0"
    elif change == "duplicate_criterion":
        spec["criteria"][-1]["id"] = "health"
    elif change == "no_health":
        spec["criteria"] = spec["criteria"][1:]
    elif change == "no_gci":
        spec["criteria"][-1] = _criterion()
    elif change == "two_grids":
        spec["members"].pop()
    elif change == "four_grids":
        spec["members"].append({**deepcopy(spec["members"][-1]), "name": "m3", "h": 1.0})
    elif change == "duplicate_h":
        spec["members"][-1]["h"] = spec["members"][0]["h"]
    elif change == "missing_h":
        spec["members"][-1].pop("h")
    elif change in {"wrong_dependency", "different_dependency_metric"}:
        spec["criteria"].append({**_criterion("best", metric="solver.residual" if change.startswith("different") else "quantity.power"),
                                  "id": "best", "uncertainty_from": "health" if change.startswith("wrong") else "cross"})
    elif change in {"candidate_gci", "sweep_gci"}:
        spec["kind"] = "candidates" if change.startswith("candidate") else "sweep"
    elif change == "too_many_accepted":
        spec["criteria"][0]["min_accepted"] = 4
    elif change == "bad_bounds":
        spec["criteria"].append({**_criterion(), "id": "range", "bounds": [1.0, 1.0]})
    elif change == "tied_parameter":
        spec["criteria"].append({**_criterion("monotonic"), "id": "ordered"})
        spec["members"][1]["parameters"]["x"] = 0.0
    elif change in {"bad_design_bounds", "missing_design_parameter", "outside_design_bounds"}:
        spec["design_bounds"] = {"x": [1.0, 0.0] if change.startswith("bad") else [0.0, 2.0]}
        if change.startswith("missing"):
            spec["members"][-1]["parameters"].clear()
        elif change.startswith("outside"):
            spec["members"][-1]["parameters"]["x"] = 3.0
    elif change == "uncertainty_on_range":
        spec["criteria"].append({**_criterion(), "id": "range", "uncertainty_from": "cross"})
    else:
        spec["criteria"].append({**_criterion(), "id": "range", "min_accepted": 2})
    with pytest.raises(ValueError):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


@pytest.mark.parametrize("kind,field", [("gci", "max_gci_pct"), ("range", "bounds"),
                                      ("best", "goal"), ("monotonic", "direction"), ("monotonic", "parameter")])
def test_incomplete_criteria_are_refused(kind, field, harness):
    criterion = _criterion(kind)
    criterion.pop(field)
    with pytest.raises(ValueError, match="requires"):
        harness.study.Criterion.model_validate(criterion)


def test_every_bundle_is_model_validated_before_freeze(harness):
    spec = _spec()
    spec["members"][-1]["bundle"]["problem"]["materials"]["solid"]["conductivity_W_mK"] = -1.0
    with pytest.raises(ValueError):
        harness.study.prepare(spec)
    assert harness.runner.calls == []
    _no_staging(harness)


def test_freeze_refusal_on_last_member_stages_nothing(harness):
    def refuse(bundle):
        if bundle.name == "synthetic-m2":
            raise ValueError("synthetic final-member lint refusal")

    harness.runner.freeze_hook = refuse
    with pytest.raises(ValueError, match="final-member"):
        harness.study.prepare(_spec())
    assert len([call for call in harness.runner.calls if call[0] == "freeze"]) == 3
    _no_staging(harness)


@pytest.mark.parametrize("unit", ["kW", "1", "", " "])
@pytest.mark.parametrize("kind", ["range", "monotonic", "best", "gci"])
def test_common_numeric_units_precede_freeze_and_staging(unit, kind, harness):
    spec = _spec("refinement" if kind == "gci" else "sweep", cross=kind)
    original = catalog.known_metrics

    def declared(bundle):
        assert isinstance(bundle, models.CaseBundle)
        known = original(bundle)
        if bundle.name == "synthetic-m2":
            known["quantity.power"] = (catalog.N, unit)
        return known

    harness.monkeypatch.setattr(harness.study, "known_metrics", declared)
    with pytest.raises(ValueError, match="unit"):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


@pytest.mark.parametrize("metric", ["quantity.unknown", "execution.completed"])
def test_unknown_or_boolean_metric_is_refused_before_freeze(metric, harness):
    with pytest.raises(ValueError, match="numeric metric"):
        harness.study.prepare(_spec(metric=metric))
    _no_staging(harness)


def test_last_member_missing_a_declared_quantity_stages_nothing(harness):
    spec = _spec()
    spec["members"][-1]["bundle"]["diagnostics"]["quantities"].pop(2)
    with pytest.raises(ValueError, match="member 'm2'.*numeric metric"):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


@pytest.mark.parametrize("change", ["quantity_kind", "probe_point", "derived_formula", "solver_settings", "time_method", "readout"])
def test_common_methods_are_validated_before_freeze(change, harness):
    metric = "quantity.probe" if change == "probe_point" else "derived.delta" if change == "derived_formula" else "quantity.mean"
    if change == "readout":
        metric = "quantity.power"
    spec = _spec(metric=metric)
    data = spec["members"][-1]["bundle"]
    if change == "quantity_kind":
        data["diagnostics"]["quantities"][0]["kind"] = "temperature_max"
    elif change == "probe_point":
        data["diagnostics"]["quantities"][-1]["point_m"] = [0.5]
    elif change == "derived_formula":
        data["diagnostics"]["derived"][0]["factor"] = 2.0
    elif change == "solver_settings":
        data["problem"]["solver"] = {"relative_tolerance": 1e-8}
    elif change == "time_method":
        data["problem"]["time"] = {"end_time_s": 1.0, "step_s": 0.1, "initial_temperature_K": 300.0}
        data["contract"]["regime"] = "transient"
    else:
        data["problem"]["boundaries"]["xmax"] = {"kind": "convection", "h_W_m2K": 5.0, "ambient_K": 300.0}
    with pytest.raises(ValueError, match="methods differ"):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


@pytest.mark.parametrize("metric", ["energy.imbalance_relative", "energy.max_imbalance_relative", "energy.algebraic_imbalance_relative"])
def test_relative_energy_metrics_require_the_same_normalization_method(metric, harness):
    spec = _spec(metric=metric)
    spec["members"][-1]["bundle"]["diagnostics"]["energy_scale_W"] = 100.0
    with pytest.raises(ValueError, match="methods differ"):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


def test_shared_derived_dag_is_hashed_once_per_node_not_exponentially_expanded(harness):
    data = _bundle()
    derived = data["diagnostics"]["derived"]
    derived.append({"name": "second", "op": "scale", "a": "derived.delta", "unit": "K"})
    for index in range(2, 64):
        derived.append({"name": f"d{index}", "op": "difference",
                        "a": "derived.second" if index == 2 else f"derived.d{index - 1}",
                        "b": "derived.delta" if index == 2 else "derived.second" if index == 3 else f"derived.d{index - 2}",
                        "unit": "K"})
    bundle = models.CaseBundle.model_validate(data)
    assert catalog.known_metrics(bundle)["derived.d63"] == (catalog.N, "K")
    calls = []
    original = harness.study.sha256_json
    harness.monkeypatch.setattr(harness.study, "sha256_json", lambda value: calls.append(None) or original(value))
    method = harness.study._metric_method(bundle, "derived.d63")
    assert len(calls) == 66 and len(json.dumps(method)) < 1000
    assert harness.study._temperature_difference(bundle, "derived.d63") is True


def test_boundary_metrics_bind_with_full_case_bundle(harness):
    original = catalog.known_metrics
    seen = []

    def full_bundle(bundle):
        assert isinstance(bundle, models.CaseBundle)
        seen.append(bundle.name)
        return original(bundle)

    harness.monkeypatch.setattr(harness.study, "known_metrics", full_bundle)
    prepared = harness.study.prepare(_spec(metric="boundary.xmax.reaction_outward_W"))
    assert len(prepared["members"]) == 3 and set(seen) == {"synthetic-m0", "synthetic-m1", "synthetic-m2"}


def test_prepare_preserves_input_and_freezes_every_member_before_first_staging(harness):
    spec = _spec()
    original = deepcopy(spec)
    prepared = harness.study.prepare(spec)
    operations = [call[0] for call in harness.runner.calls if call[0] in {"freeze", "prepare"}]
    assert operations == ["freeze"] * 3 + ["prepare"] * 3
    assert spec == original
    _, stored, members = harness.study._verified_study(prepared["study_id"])
    assert members == prepared["members"]
    assert all(member.bundle["contract"]["authority"] == "frozen" for member in stored.members)
    assert all(call[2] is True for call in harness.runner.calls if call[0] == "freeze")


@pytest.mark.parametrize("field", ["problem", "diagnostics", "budget"])
def test_freeze_cannot_change_the_prevalidated_case_or_budget(field, harness):
    original = harness.runner.freeze

    def changed(*args, **kwargs):
        bundle, info = original(*args, **kwargs)
        data = bundle.model_dump(mode="json")
        if field == "problem":
            data[field]["cross_section_m2"] = 0.2
        elif field == "diagnostics":
            data[field]["energy_scale_W"] = 2.0
        else:
            data[field]["wall_seconds"] = 7200
        return models.CaseBundle.model_validate(data), info

    harness.monkeypatch.setattr(harness.runner, "freeze", changed)
    with pytest.raises(ValueError, match="freeze must preserve"):
        harness.study.prepare(_spec())
    _no_staging(harness)


@pytest.mark.parametrize("dimensions", [1, 2, 3])
def test_spatial_h_matches_actual_simplex_maximum_edge_without_solving(dimensions, harness):
    spec = _spec("refinement", cross="gci", dimensions=dimensions)
    prepared = harness.study.prepare(spec)
    assert len(prepared["members"]) == 3
    _, frozen, _ = harness.study._verified_study(prepared["study_id"])
    assert [member.h for member in frozen.members] == [math.sqrt(dimensions) * size for size in (0.125, 0.25, 0.5)]


@pytest.mark.parametrize("dimensions", [1, 2, 3])
def test_wrong_or_axis_only_h_is_refused_before_any_freeze(dimensions, harness):
    spec = _spec("refinement", cross="gci", dimensions=dimensions)
    for member in spec["members"]:
        member["h"] /= math.sqrt(dimensions) if dimensions > 1 else 2.0
    with pytest.raises(ValueError, match="maximum actual mesh edge"):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


@pytest.mark.parametrize("relative_error,allowed", [(5e-9, True), (5e-8, False)])
def test_declared_spatial_h_has_an_explicit_tolerance(relative_error, allowed, harness):
    spec = _spec("refinement", cross="gci")
    for member in spec["members"]:
        member["h"] *= 1 + relative_error
    if allowed:
        assert harness.study.prepare(spec)["members"]
    else:
        with pytest.raises(ValueError, match="relative tolerance 1e-8"):
            harness.study.prepare(spec)
        _no_staging(harness)


def test_spatial_cell_budget_precedes_geometry_allocation(harness):
    spec = _spec("refinement", cross="gci")
    spec["members"][-1]["bundle"]["budget"]["max_cells"] = 1
    harness.monkeypatch.setattr(harness.study, "build", lambda *a: pytest.fail("over-budget mesh allocated"))
    with pytest.raises(ValueError, match="max_cells"):
        harness.study.prepare(spec)
    _no_staging(harness)


@pytest.mark.parametrize("change", ["geometry", "material", "boundary", "scale", "time_horizon", "time_step"])
def test_spatial_refinement_cannot_silently_change_physics(change, harness):
    spec = _spec("refinement", cross="gci", transient=True)
    problem = spec["members"][-1]["bundle"]["problem"]
    if change == "geometry":
        problem["mesh"]["axes"][0][-1] = 2.0
    elif change == "material":
        problem["materials"]["solid"]["conductivity_W_mK"] = 3.0
    elif change == "boundary":
        problem["boundaries"]["xmax"]["temperature_K"] = 450.0
    elif change == "scale":
        problem["cross_section_m2"] = 0.2
    else:
        problem["time"]["end_time_s" if change == "time_horizon" else "step_s"] = 0.5
    with pytest.raises(ValueError, match="same problem"):
        harness.study.prepare(spec)
    _no_staging(harness)


@pytest.mark.parametrize("explicit", ["cell_materials", "simplex"])
def test_spatial_refinement_refuses_unnormalized_explicit_labels_and_domains(explicit, harness):
    spec = _spec("refinement", cross="gci")
    for member in spec["members"]:
        problem = member["bundle"]["problem"]
        axis = problem["mesh"]["axes"][0]
        if explicit == "cell_materials":
            problem["cell_materials"] = ["solid"] * (len(axis) - 1)
        else:
            problem["mesh"] = {"kind": "simplex", "points": [[x] for x in axis],
                               "cells": [[i, i + 1] for i in range(len(axis) - 1)],
                               "boundaries": {"xmin": [[0]], "xmax": [[len(axis) - 1]]}}
    with pytest.raises(ValueError, match="normaliz"):
        harness.study.prepare(spec)
    _no_staging(harness)


@pytest.mark.parametrize("changed", [False, True])
def test_spatial_initial_nodal_field_requires_same_p1_reprojection(changed, harness):
    spec = _spec("refinement", cross="gci", transient=True)
    for member in spec["members"]:
        problem = member["bundle"]["problem"]
        problem["time"]["initial_temperature_K"] = [300 + 5 * (1 - abs(2 * x - 1))
                                                    for x in problem["mesh"]["axes"][0]]
    if changed:
        spec["members"][0]["bundle"]["problem"]["time"]["initial_temperature_K"][1] += 0.01
        with pytest.raises(ValueError, match="reproject"):
            harness.study.prepare(spec)
        _no_staging(harness)
    else:
        assert len(harness.study.prepare(spec)["members"]) == 3


def test_uniform_scalar_and_nodal_initial_fields_are_equivalent(harness):
    spec = _spec("refinement", cross="gci", transient=True)
    problem = spec["members"][0]["bundle"]["problem"]
    problem["time"]["initial_temperature_K"] = [300.0] * len(problem["mesh"]["axes"][0])
    assert harness.study.prepare(spec)["members"]


def test_temporal_refinement_uses_step_seconds_and_same_horizon_without_mesh_build(harness):
    spec = _spec("temporal_refinement", cross="gci", metric="derived.delta")
    harness.monkeypatch.setattr(harness.study, "build", lambda *a: pytest.fail("Temporal h comes from step_s"))
    prepared = _stage(harness, spec, metric="derived.delta", unit="K")
    result = harness.study.assess(prepared["study_id"])
    detail = _cross(result)["detail"]
    assert result["verdict"] == "ACCEPT" and detail["h_unit"] == "s"
    assert detail["h"] == [0.125, 0.25, 0.5]
    assert "no physical validation" in detail["scope"]


@pytest.mark.parametrize("change", ["h", "mesh", "horizon", "initial", "steady"])
def test_temporal_refinement_refuses_incoherent_series_before_freeze(change, harness):
    spec = _spec("temporal_refinement", cross="gci", metric="derived.delta")
    member = spec["members"][-1]
    problem = member["bundle"]["problem"]
    if change == "h":
        member["h"] = 0.4
    elif change == "mesh":
        problem["mesh"]["axes"][0].insert(1, 0.125)
    elif change == "horizon":
        problem["time"]["end_time_s"] = 0.5
    elif change == "initial":
        problem["time"]["initial_temperature_K"] = 301.0
    else:
        problem.pop("time")
        member["bundle"]["contract"]["regime"] = "steady"
    with pytest.raises(ValueError):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


def test_temporal_max_steps_can_differ_without_changing_physics(harness):
    spec = _spec("temporal_refinement", cross="gci", metric="derived.delta")
    spec["members"][-1]["bundle"]["problem"]["time"]["max_steps"] = 200
    assert harness.study.prepare(spec)["members"]


def test_temporal_declared_h_cannot_disguise_identically_shortened_steps(harness):
    spec = _spec("temporal_refinement", cross="gci", metric="derived.delta")
    for member, step in zip(spec["members"], (2.0, 4.0, 8.0)):
        member["h"] = step
        member["bundle"]["problem"]["time"]["step_s"] = step
    with pytest.raises(ValueError, match="shortened identical steps"):
        harness.study.prepare(spec)
    assert not any(call[0] == "freeze" for call in harness.runner.calls)
    _no_staging(harness)


@pytest.mark.parametrize("kind", ["refinement", "temporal_refinement"])
@pytest.mark.parametrize("metric", ["quantity.mean", "fields.T.final_max", "derived.alias"])
def test_temperature_gci_cannot_normalize_by_absolute_kelvin_or_a_renamed_alias(kind, metric, harness):
    spec = _spec(kind, cross="gci", metric=metric)
    for member in spec["members"]:
        member["bundle"]["diagnostics"]["derived"].append(
            {"name": "alias", "op": "scale", "a": "quantity.mean", "unit": "K"})
    with pytest.raises(ValueError, match="thermal rise"):
        harness.study.prepare(spec)
    _no_staging(harness)


def test_scaled_temperature_difference_is_a_valid_gci_observable(harness):
    spec = _spec("temporal_refinement", cross="gci", metric="derived.scaled_delta")
    for member in spec["members"]:
        member["bundle"]["diagnostics"]["derived"].append(
            {"name": "scaled_delta", "op": "scale", "a": "derived.delta", "factor": 2.0, "unit": "K"})
    assert harness.study.prepare(spec)["members"]


@pytest.mark.parametrize("kind", ["range", "monotonic", "best", "gci"])
@pytest.mark.parametrize("problem", ["missing", "invalid", "bool", "string", "nonfinite", "unit"])
def test_unusable_recorded_metrics_are_unknown_not_arithmetic_errors(kind, problem, harness):
    spec = _spec("refinement" if kind == "gci" else "candidates" if kind == "best" else "sweep", cross=kind)
    prepared = _stage(harness, spec)
    metrics = harness.runner.states[prepared["members"]["m1"]]["evidence"].metrics
    if problem == "missing":
        metrics.clear()
    else:
        metrics["quantity.power"] = Metric.model_construct(
            value={"invalid": None, "bool": True, "string": "100", "nonfinite": math.inf, "unit": 100.0}[problem],
            unit="K" if problem == "unit" else "W", source="deliberately malformed control",
            status="invalid" if problem == "invalid" else "measured")
    result = harness.study.assess(prepared["study_id"])
    assert result["verdict"] == "INCONCLUSIVE" and _cross(result)["state"] == "UNKNOWN"
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("kind", ["range", "monotonic", "best", "gci"])
def test_same_unit_comparisons_pass_and_preserve_units(kind, harness):
    spec = _spec("refinement" if kind == "gci" else "sweep", cross=kind)
    prepared = _stage(harness, spec)
    result = harness.study.assess(prepared["study_id"])
    assert result["verdict"] == "ACCEPT" and _cross(result)["unit"] == "W"
    assert "Recorded comparison unit: `W`." in Path(result["report"]).read_text(encoding="utf-8")


@pytest.mark.parametrize("values,expected", [((1.0, 2.0, 3.0), "PASS"), ((1.0, 1.0, 3.0), "FAIL"),
                                              ((3.0, 2.0, 1.0), "FAIL")])
def test_monotonic_is_strict_and_ordered_by_parameter(values, expected, harness):
    spec = _spec(cross="monotonic")
    spec["members"] = [spec["members"][2], spec["members"][0], spec["members"][1]]
    prepared = harness.study.prepare(spec)
    for name, run_id in prepared["members"].items():
        harness.runner.finish(run_id, values[int(name[-1])])
    result = harness.study.assess(prepared["study_id"])
    assert _cross(result)["state"] == expected
    assert _cross(result)["detail"]["ordered_values"] == list(values)


@pytest.mark.parametrize("values,expected", [((0.0, 500.0, 1000.0), "PASS"), ((-1.0, 5.0, 10.0), "FAIL")])
def test_range_is_inclusive(values, expected, harness):
    result = harness.study.assess(_stage(harness, values=values)["study_id"])
    assert _cross(result)["state"] == expected


@pytest.mark.parametrize("values,state", [((100.01, 100.04, 100.16), "PASS"),
                                        ((100.0, 100.0, 100.0), "UNKNOWN"),
                                        ((100.0, 102.0, 103.0), "FAIL"),
                                        ((100.0, 101.0, 101.0), "FAIL"),
                                        ((100.01, 100.04, 100.02), "UNKNOWN"),
                                        ((0.0, 0.1, 0.5), "UNKNOWN")])
def test_gci_states_and_nonfinite_core_detail_are_json_safe(values, state, harness):
    prepared = _stage(harness, _spec("refinement", cross="gci"), values=values)
    result = harness.study.assess(prepared["study_id"])
    assert _cross(result)["state"] == state
    json.dumps(result, allow_nan=False)
    assert harness.study.status(prepared["study_id"])["assessment"]["verdict"] == result["verdict"]


def test_gci_orders_three_distinct_levels_not_input_order(harness):
    spec = _spec("refinement", cross="gci")
    spec["members"] = spec["members"][::-1]
    prepared = harness.study.prepare(spec)
    for name, run_id in prepared["members"].items():
        harness.runner.finish(run_id, [100.01, 100.04, 100.16][int(name[-1])])
    detail = _cross(harness.study.assess(prepared["study_id"]))["detail"]
    assert detail["members"] == ["m0", "m1", "m2"] and detail["h"] == [0.125, 0.25, 0.5]


@pytest.mark.parametrize("problem", ["raises", "too_large"])
def test_gci_numerical_failure_or_exceeded_threshold_is_not_acceptance(problem, harness):
    spec = _spec("refinement", cross="gci")
    if problem == "too_large":
        spec["criteria"][-1]["max_gci_pct"] = 1e-8
    else:
        def overflow(*args):
            raise OverflowError("synthetic extreme-ratio control")
        harness.monkeypatch.setattr(harness.study, "gci", overflow)
    result = harness.study.assess(_stage(harness, spec)["study_id"])
    assert _cross(result)["state"] == ("UNKNOWN" if problem == "raises" else "FAIL")
    assert result["verdict"] != "ACCEPT"


@pytest.mark.parametrize("live", [False, 1, "true"])
def test_only_literal_live_acceptance_qualifies(live, harness):
    prepared = _stage(harness)
    harness.runner.states[prepared["members"]["m0"]]["final"]["live_acceptance"] = live
    result = harness.study.assess(prepared["study_id"])
    assert result["verdict"] == "REJECT" and _cross(result)["state"] == "UNKNOWN"


@pytest.mark.parametrize("pending,expected", [(True, "INCONCLUSIVE"), (False, "REJECT")])
def test_all_accept_distinguishes_unfinished_and_failed_members(pending, expected, harness):
    prepared = _stage(harness)
    state = harness.runner.states[prepared["members"]["m2"]]
    state["final"] = None if pending else {"final_verdict": "REJECT", "live_acceptance": False}
    assert harness.study.assess(prepared["study_id"])["verdict"] == expected


@pytest.mark.parametrize("goal,expected", [("minimize", "m0"), ("maximize", "m2")])
def test_best_uses_goal_and_accepted_pool_only(goal, expected, harness):
    spec = _spec("candidates", cross="best")
    spec["criteria"][-1]["goal"] = goal
    result = harness.study.assess(_stage(harness, spec)["study_id"])
    assert result["verdict"] == "ACCEPT" and _cross(result)["detail"]["best"] == expected


@pytest.mark.parametrize("values,pct,state", [((100.0, 100.5, 110.0), 1.0, "UNKNOWN"),
                                            ((100.0, 100.5, 110.0), 0.1, "PASS"),
                                            ((100.0, 100.0, 110.0), 0.0, "UNKNOWN")])
def test_best_respects_fixed_uncertainty_and_ties(values, pct, state, harness):
    spec = _spec("candidates", cross="best")
    spec["criteria"][-1]["uncertainty_pct"] = pct
    result = harness.study.assess(_stage(harness, spec, values=values)["study_id"])
    assert _cross(result)["state"] == state


def test_best_tolerates_failed_member_but_not_unfinished_competitor(harness):
    spec = _spec("candidates", cross="best")
    spec["criteria"][0]["min_accepted"] = 2
    prepared = _stage(harness, spec)
    failed = harness.runner.states[prepared["members"]["m2"]]
    failed["final"] = {"final_verdict": "REJECT", "live_acceptance": False}
    failed["evidence"].metrics["quantity.power"].unit = "wrong"
    result = harness.study.assess(prepared["study_id"])
    assert result["verdict"] == "ACCEPT"
    assert _cross(result)["detail"]["excluded_not_accepted"] == ["m2"]
    failed["final"] = None
    assert _cross(harness.study.assess(prepared["study_id"]))["state"] == "UNKNOWN"


def _dependent(order):
    spec = _spec("refinement", cross="gci")
    spec["criteria"][-1]["id"] = "grid"
    criteria = {"health": spec["criteria"][0], "grid": spec["criteria"][-1],
                "best": {**_criterion("best", identifier="best"), "uncertainty_from": "grid"}}
    spec["criteria"] = [criteria[name] for name in order]
    return spec


@pytest.mark.parametrize("order", list(itertools.permutations(("health", "best", "grid"))))
def test_forward_gci_dependency_is_evaluated_once_with_per_member_uncertainty(order, harness):
    spec = _dependent(order)
    original = deepcopy(spec)
    calls = []
    native = harness.study.gci

    def counted(*args):
        calls.append(args)
        return native(*args)

    harness.monkeypatch.setattr(harness.study, "gci", counted)
    result = harness.study.assess(_stage(harness, spec)["study_id"])
    assert [c["id"] for c in result["criteria"]] == list(order)
    assert _cross(result, "grid")["state"] == "PASS"
    # These are grid levels for ONE physical design, not independently proven
    # candidates.  Correct discretization bands overlap: do not invent a winner.
    ranking = _cross(result, "best")
    assert ranking["state"] == "UNKNOWN" and result["verdict"] == "INCONCLUSIVE"
    bands = ranking["detail"]["uncertainty_by_member"]
    assert bands == pytest.approx({"m0": 0.0125, "m1": 0.05, "m2": 0.2})
    assert bands["m1"] > bands["m0"] * 3
    assert len(calls) == 1 and spec == original


@pytest.mark.parametrize("problem", ["missing", "failed", "oscillatory", "fine_pair_only"])
def test_unavailable_or_incoherent_gci_never_defaults_to_zero_uncertainty(problem, harness):
    spec = _dependent(("best", "health", "grid"))
    values = (100.01, 100.04, 100.02) if problem == "oscillatory" else (100.0, 100.0, 101.0) if problem == "fine_pair_only" else (100.01, 100.04, 100.16)
    if problem == "failed":
        spec["criteria"][-1]["max_gci_pct"] = 1e-8
    prepared = _stage(harness, spec, values=values)
    if problem == "missing":
        harness.runner.states[prepared["members"]["m1"]]["evidence"].metrics.clear()
    result = harness.study.assess(prepared["study_id"])
    assert _cross(result, "best")["state"] == "UNKNOWN"
    assert result["verdict"] == ("REJECT" if problem == "failed" else "INCONCLUSIVE")


def test_shared_gci_reference_is_not_recomputed_for_each_ranking(harness):
    spec = _dependent(("best", "grid", "health"))
    spec["criteria"].insert(0, {**spec["criteria"][0], "id": "second_best", "goal": "maximize"})
    calls = []
    original = harness.study.gci
    harness.monkeypatch.setattr(harness.study, "gci", lambda *a: calls.append(a) or original(*a))
    result = harness.study.assess(_stage(harness, spec)["study_id"])
    assert len(calls) == 1 and _cross(result, "second_best")["state"] == "UNKNOWN"


def test_advisory_surrogate_only_sees_consistent_accepted_values(harness):
    spec = _spec("candidates", cross="best")
    spec["design_bounds"] = {"x": [0.0, 2.0]}
    seen = []

    def advisory(points, values, bounds, goal):
        seen.append((points, values, bounds, goal))
        return {"ok": False, "advisory": True, "reason": "synthetic short-data control"}

    harness.monkeypatch.setattr(harness.study, "quadratic_surrogate", advisory)
    prepared = _stage(harness, spec)
    result = harness.study.assess(prepared["study_id"])
    assert seen == [([{"x": 0.0}, {"x": 1.0}, {"x": 2.0}], [100.01, 100.04, 100.16], {"x": (0.0, 2.0)}, "minimize")]
    assert result["surrogate"]["advisory"] is True
    harness.runner.states[prepared["members"]["m1"]]["evidence"].metrics["quantity.power"].unit = "K"
    seen.clear()
    result = harness.study.assess(prepared["study_id"])
    assert seen == [] and result["surrogate"]["ok"] is False


@pytest.mark.parametrize("study_id", ["../bad", "S20261125T000000Z-12345678\n", "S20261125T000000Z-12345678"])
def test_status_missing_or_invalid_id_does_not_create_any_store(study_id, harness):
    with pytest.raises((ValueError, FileNotFoundError)):
        harness.study.status(study_id)
    _no_staging(harness)
    assert not any(call == ("runs_root", True) for call in harness.runner.calls)


@pytest.mark.parametrize("missing", ["journal", "journal_lock", "key", "key_lock"])
def test_status_never_recreates_missing_journals_keys_or_lock_sidecars(missing, harness):
    prepared = harness.study.prepare(_spec())
    path = harness.study.study_dir(prepared["study_id"])
    key = harness.study.integrity.key_path()
    selected = {"journal": path / "journal.jsonl", "journal_lock": path / "journal.lock",
                "key": key, "key_lock": key.with_name(key.name + ".lock")}[missing]
    selected.unlink()
    before = _snapshot(harness.base)
    with pytest.raises(harness.study.integrity.IntegrityError, match="read-only replay"):
        harness.study.status(prepared["study_id"])
    assert _snapshot(harness.base) == before


def test_new_study_status_is_one_bounded_read_only_snapshot(harness):
    prepared = harness.study.prepare(_spec())
    harness.runner.reads.clear()
    before = _snapshot(harness.base)
    state = harness.study.status(prepared["study_id"])
    assert state["assessment"] is None and state["recorded_assessment"] is None and state["stale"] is False
    assert all(member["started"] is False and member["final"] is None for member in state["members"].values())
    assert harness.runner.reads == list(prepared["members"].values())
    assert _snapshot(harness.base) == before


def test_assessment_pins_every_journal_tip_and_current_status_replays_without_writes(harness):
    prepared = _stage(harness, _spec("refinement", cross="gci"))
    result = harness.study.assess(prepared["study_id"])
    event = harness.study.integrity.verify_journal(harness.study.study_dir(prepared["study_id"]))[-1]
    assert event["assessment_sha256"] == sha256_json(event["record"])
    assert result["study_sha256"] == event["record"]["study_sha256"]
    for name, run_id in prepared["members"].items():
        tip = harness.runner.states[run_id]["records"][-1]["hash"]
        assert result["members"][name]["journal_tip_sha256"] == tip
        assert result["members"][name]["lineage_tips"] == [{"run_id": run_id, "journal_tip_sha256": tip}]
    calls = []
    original = harness.study.gci
    harness.monkeypatch.setattr(harness.study, "gci", lambda *a: calls.append(a) or original(*a))

    def no_write(*args, **kwargs):
        pytest.fail("status must not create directories, freeze, solve, or journal decisions")

    harness.monkeypatch.setattr(Path, "mkdir", no_write)
    harness.monkeypatch.setattr(harness.study.integrity, "append", no_write)
    harness.monkeypatch.setattr(harness.study, "build", no_write)
    harness.monkeypatch.setattr(harness.runner, "freeze", no_write)
    before = _snapshot(harness.base)
    state = harness.study.status(prepared["study_id"])
    assert state["assessment"] == event["record"] and state["stale"] is False
    assert len(calls) == 1 and _snapshot(harness.base) == before


def test_mutable_assessment_and_report_sidecars_are_never_trusted(harness):
    prepared = _stage(harness)
    expected = harness.study.assess(prepared["study_id"])
    path = harness.study.study_dir(prepared["study_id"])
    (path / "study_assessment.json").write_text("not JSON; forged ACCEPT", encoding="utf-8")
    (path / "study_report.md").write_text("forged report", encoding="utf-8")
    before = _snapshot(harness.base)
    current = harness.study.status(prepared["study_id"])
    assert current["assessment"]["criteria"] == expected["criteria"]
    assert _snapshot(harness.base) == before


def test_member_progress_invalidates_current_assessment_but_retains_recorded_history(harness):
    prepared = _stage(harness)
    first = harness.study.assess(prepared["study_id"])
    harness.runner.bump(prepared["members"]["m1"])
    before = _snapshot(harness.base)
    state = harness.study.status(prepared["study_id"])
    assert state["stale"] is True and state["assessment"] is None
    assert state["recorded_assessment"]["members"] == first["members"]
    assert _snapshot(harness.base) == before
    second = harness.study.assess(prepared["study_id"])
    assert first["members"] != second["members"]
    assert harness.study.status(prepared["study_id"])["stale"] is False


def test_child_and_ancestor_tips_are_both_pinned(harness):
    prepared = _stage(harness)
    harness.study.assess(prepared["study_id"])
    parent = prepared["members"]["m0"]
    child = harness.runner.child(parent)
    harness.runner.finish(child, 100.01)
    assert harness.study.status(prepared["study_id"])["stale"] is True
    current = harness.study.assess(prepared["study_id"])
    assert [item["run_id"] for item in current["members"]["m0"]["lineage_tips"]] == [parent, child]
    assert current["members"]["m0"]["leaf_run"] == child
    harness.runner.bump(parent, "synthetic_ancestor_progress")
    state = harness.study.status(prepared["study_id"])
    assert state["stale"] is True and state["assessment"] is None


@pytest.mark.parametrize("change", ["branch", "cycle", "parent", "root", "attempt", "contract", "budget", "over_budget"])
def test_lineage_traversal_is_bounded_and_fails_closed(change, harness):
    spec = _spec()
    if change == "over_budget":
        spec["members"][0]["bundle"]["budget"]["max_attempts"] = 1
    prepared = harness.study.prepare(spec)
    parent = prepared["members"]["m0"]
    child = harness.runner.child(parent)
    pstate, cstate = harness.runner.states[parent], harness.runner.states[child]
    if change == "branch":
        pstate["children"].append("unused-run")
    elif change == "cycle":
        cstate["children"] = [parent]
    elif change in {"parent", "root", "attempt"}:
        cstate["plan"]["lineage"][change] = 7 if change == "attempt" else "other"
    elif change == "contract":
        cstate["bundle"] = cstate["bundle"].model_copy(update={
            "contract": cstate["bundle"].contract.model_copy(update={"title": "Changed frozen contract"})})
    elif change == "budget":
        cstate["bundle"] = cstate["bundle"].model_copy(update={
            "budget": cstate["bundle"].budget.model_copy(update={"max_attempts": 8})})
    harness.runner.reads.clear()
    with pytest.raises(harness.study.integrity.IntegrityError):
        harness.study.status(prepared["study_id"])
    assert len(harness.runner.reads) <= 8


@pytest.mark.parametrize("change", ["problem", "diagnostics"])
def test_corrected_leaf_cannot_silently_change_frozen_cross_run_problem(change, harness):
    prepared = _stage(harness)
    child = harness.runner.child(prepared["members"]["m0"])
    state = harness.runner.states[child]
    data = state["bundle"].model_dump(mode="json")
    if change == "problem":
        data["problem"]["materials"]["solid"]["heat_source_W_m3"] = 10.0
    else:
        data["diagnostics"]["quantities"][2]["boundary"] = "xmin"
    state["bundle"] = models.CaseBundle.model_validate(data)
    harness.runner.finish(child, 100.01)
    result = harness.study.assess(prepared["study_id"])
    assert result["verdict"] == "INCONCLUSIVE"
    assert "differ from preregistered" in _cross(result)["detail"]["issue"]


def test_replay_rejects_recomputed_criterion_drift_even_when_tips_match(harness):
    prepared = _stage(harness)
    harness.study.assess(prepared["study_id"])
    # Deliberately violate fake runner's verified-state guarantee without moving
    # its hash, demonstrating the study's independent expected-digest replay.
    harness.runner.states[prepared["members"]["m0"]]["evidence"].metrics["quantity.power"].value = 2000.0
    with pytest.raises(harness.study.integrity.IntegrityError, match="recomputed study assessment"):
        harness.study.status(prepared["study_id"])


def test_signed_but_false_study_verdict_is_recomputed_not_blindly_trusted(harness):
    prepared = _stage(harness, values=(2000.0, 2001.0, 2002.0))
    path, model, members, _ = harness.study._load_study(prepared["study_id"])
    record = harness.study._compute(prepared["study_id"], model, harness.study._leaves(model, members))
    assert record["verdict"] == "REJECT"
    record["verdict"] = "ACCEPT"
    harness.study.integrity.append(path, "study_assessed", record=record, assessment_sha256=sha256_json(record))
    with pytest.raises(harness.study.integrity.IntegrityError, match="recomputed study assessment"):
        harness.study.status(prepared["study_id"])


def test_frozen_spec_tampering_is_refused(harness):
    prepared = harness.study.prepare(_spec())
    path = harness.study.study_dir(prepared["study_id"]) / "study.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(harness.study.integrity.IntegrityError, match="study.json changed"):
        harness.study.status(prepared["study_id"])


def test_assessment_refuses_a_moving_member_snapshot_without_signing(harness):
    prepared = _stage(harness)
    original = harness.study._leaves
    calls = []

    def advancing(*args):
        calls.append(None)
        if len(calls) == 2:
            harness.runner.bump(prepared["members"]["m0"])
        return original(*args)

    harness.monkeypatch.setattr(harness.study, "_leaves", advancing)
    with pytest.raises(harness.study.integrity.IntegrityError, match="changed during assessment"):
        harness.study.assess(prepared["study_id"])
    path = harness.study.study_dir(prepared["study_id"])
    assert len(harness.study.integrity.verify_journal(path)) == 1
    assert not (path / "study_assessment.json").exists()


def test_load_spec_resolves_files_relative_to_spec_and_refuses_ambiguity(harness):
    source = harness.base / "inputs"
    source.mkdir()
    spec = _spec()
    bundle = spec["members"][0].pop("bundle")
    spec["members"][0]["bundle_file"] = "member.json"
    (source / "member.json").write_text(json.dumps(bundle), encoding="utf-8")
    path = source / "study.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    loaded = harness.study.load_spec(path)
    assert loaded["members"][0]["bundle"] == bundle and "bundle_file" not in loaded["members"][0]
    spec["members"][0]["bundle"] = bundle
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(ValueError, match="not both"):
        harness.study.load_spec(path)