"""Pure recommendation and mocked journal-reader controls, not solver evidence.

Native-shaped metrics/states here are explicit synthetic fixtures. No container,
heat solve, operator settings, signing key or real scientific campaign is used.
Advice remains non-authoritative even in a positive fixture.
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from discovery_thermal import cli
from discovery_thermal.core.hashing import sha256_json
from discovery_thermal.core.integrity import IntegrityError, file_sha256
from discovery_thermal.core.models import Assessment, CheckResult, Evidence, Metric
from discovery_thermal.thermal import examples, refinement, runner
from discovery_thermal.thermal.catalog import ERROR_METRICS
from discovery_thermal.thermal.models import CaseBundle

FIXTURE = "Synthetic recommendation control only; not a native observation"


def state(d=1, n=4):
    data = examples.bundle("slab")
    data["problem"]["mesh"]["axes"] = [[i / n for i in range(n + 1)] for _ in range(d)]
    if d > 1:
        data["problem"]["cross_section_m2"] = None
        if d == 2:
            data["problem"]["thickness_m"] = 1.0
        for letter in "yz"[:d - 1]:
            for side in ("min", "max"):
                data["problem"]["boundaries"][letter + side] = {"kind": "insulated"}
    data["budget"].update(max_cells=500000, max_attempts=3)
    data["contract"]["authority"] = "frozen"
    bundle = CaseBundle.model_validate(data)
    totals = {"indicator_sq": 1.0, "cell_residual_sq": 0.2,
        "interior_jump_sq": 0.3, "boundary_residual_sq": 0.5,
        "interior_jump_W": 2.0, "boundary_mismatch_W": 3.0}
    scores = [1 / n] * n
    report = {"schema": refinement.INDICATOR_SCHEMA, "method": refinement.INDICATOR_METHOD,
        "case_sha256": sha256_json(bundle.problem), "complete": True,
        "attempted_steps": 1, "recorded_steps": 1, "maxima": totals.copy(),
        "squared_indicator_unit": "W*K", "power_indicator_unit": "W",
        "temporal_error_estimated": False, "flux_recovered": False,
        "worst_total_step": {"step": 1, "time_s": 0.0, "converged": True,
            "totals": totals.copy(), "direction_indicator_sq_WK": [1.0] + [0.0] * (d - 1),
            "axis_intervals": [{"axis": i, "interval_indicator_sq_WK": scores.copy() if i == 0 else [0.0] * n}
                               for i in range(d)]}}
    metrics = {name: Metric(value=True, source=FIXTURE) for name in (
        "runtime.input_matches", "runtime.limits_enforced", "mesh.valid", "execution.solver_ok",
        "execution.completed", "fields.T.finite", "solver.converged", "time.target_reached",
        "energy.algebraic_balance_ok")}
    metrics["energy.balance_ok"] = Metric(value=False, source=FIXTURE)
    for name, (_, unit) in ERROR_METRICS.items():
        key = name.removeprefix("error.")
        value = (True if key == "indicators_complete" else 1 if key in {"attempted_steps", "recorded_steps"}
                 else totals[key.removeprefix("max_")])
        metrics[name] = Metric(value=value, unit=unit, source=FIXTURE)
    failed = CheckResult(id="baseline_energy", state="FAIL", metric="energy.balance_ok", value=False,
        category="conservation", failure="hard", reason=FIXTURE)
    assessment = Assessment(run_id="20261128T000000Z-00000001", verdict="REJECT",
        evidence_origin="native", solver_invoked=True, live_acceptance=False,
        contract_sha256=sha256_json(bundle.contract), checks=[failed], unresolved=[], limitations=[])
    evidence = Evidence(run_id=assessment.run_id, origin="native", solver_invoked=True,
        contract_sha256=sha256_json(bundle.contract), case_sha256=sha256_json(bundle.problem),
        metrics=metrics, runtime={"execution_stopped": True, "fixture_only": FIXTURE})
    record = {"bundle": bundle, "plan": {"run_id": assessment.run_id, "attempt": 1,
        "contract_sha256": evidence.contract_sha256, "case_sha256": evidence.case_sha256,
        "code_sha256": "0" * 64}, "records": [{"hash": "1" * 64}], "evidence": evidence,
        "assessment": assessment, "assessed": {"output_files": {}}, "execution_unconfirmed": None,
        "final": None, "ruling": None, "children": [], "pending": []}
    return record, report


def advice(record, report):
    return refinement.recommend(record, report, artifact_sha256="2" * 64)


@pytest.mark.parametrize("d", [1, 2, 3])
def test_pure_plan_preserves_old_coordinates_and_directionally_marks_intervals(d):
    record, report = state(d)
    before = record["bundle"].model_dump()
    output = advice(record, report)
    planned = output["mesh_plan"]
    assert output["authorizes_execution"] is False and output["changes_frozen_inputs"] is False
    assert output["new_lineage_required"] is True  # Hard failure is never waived.
    assert planned["state"] == "BOUNDED_TENSOR_MIDPOINT_PLAN"
    assert planned["marked_intervals"] == [[0, 1]] + [[] for _ in range(d - 1)]
    assert planned["captured_indicator_fraction"] == 0.5 and planned["marking_target_reached"] is True
    for old, new in zip(record["bundle"].problem.mesh.axes, planned["mesh"]["axes"]):
        assert set(old).issubset(new) and old[0] == new[0] and old[-1] == new[-1]
    assert planned["size"]["necessary_size_caps_fit"] is True
    assert planned["size"]["memory_feasibility"] == planned["size"]["wall_time_feasibility"] == "UNKNOWN"
    assert planned["convergence_or_uncertainty_prediction"] is None
    assert record["bundle"].model_dump() == before


def test_plan_changes_with_evidence_not_geometry_or_case_names():
    record, report = state(2)
    report["worst_total_step"]["direction_indicator_sq_WK"] = [0.0, 1.0]
    report["worst_total_step"]["axis_intervals"][0]["interval_indicator_sq_WK"] = [0.0] * 4
    report["worst_total_step"]["axis_intervals"][1]["interval_indicator_sq_WK"] = [0.1, 0.1, 0.1, 0.7]
    output = advice(record, report)
    assert output["mesh_plan"]["marked_intervals"] == [[], [3]]


def test_frozen_cell_cap_blocks_even_a_single_insertion():
    record, report = state()
    record["bundle"] = record["bundle"].model_copy(update={"budget": record["bundle"].budget.model_copy(update={"max_cells": 4})})
    output = advice(record, report)
    assert output["mesh_plan"]["mesh"] is None
    assert output["mesh_plan"]["state"] == "FROZEN_SIZE_CAPS_BLOCK_REFINEMENT"
    assert output["authorizes_execution"] is False


def test_node_and_output_lower_bound_caps_are_necessary_not_full_cost(monkeypatch):
    record, report = state()
    monkeypatch.setattr(refinement, "MAX_NODES", 6)
    output = advice(record, report)["mesh_plan"]
    assert output["size"]["nodes"] == 6 and output["marking_target_reached"] is False
    record, report = state(2, n=300)
    record["bundle"] = record["bundle"].model_copy(update={"budget": record["bundle"].budget.model_copy(update={"max_output_mb": 1})})
    assert advice(record, report)["mesh_plan"]["mesh"] is None


@pytest.mark.parametrize("block", ["final", "attempts", "child", "hard"])
def test_no_advice_can_waive_finalized_exhausted_or_hard_failure_rules(block):
    record, report = state()
    if block == "final":
        record["final"] = {"final_verdict": "REJECT"}
    elif block == "attempts":
        record["plan"]["attempt"] = record["bundle"].budget.max_attempts
    elif block == "child":
        record["children"] = ["existing-child"]
    output = advice(record, report)
    assert output["new_lineage_required"] is True
    assert output["same_lineage_correction_approved"] is False
    assert output["requires_user_approval"] is True


def test_exact_mesh_contract_checks_are_reported_not_silently_changed():
    record, report = state()
    data = record["bundle"].model_dump()
    data["contract"]["checks"].append({"id": "exact_cells", "metric": "mesh.cells", "operator": "eq",
        "threshold": 4, "category": "mesh", "rationale": "An exact frozen cell count cannot change."})
    record["bundle"] = CaseBundle.model_validate(data)
    output = advice(record, report)
    assert output["incompatible_frozen_mesh_checks"] == ["exact_cells"]
    assert output["new_lineage_required"] is True


def test_same_lineage_flag_requires_an_existing_covering_ruling():
    record, report = state()
    record["assessment"].checks[0].failure = "incomplete"
    record["ruling"] = {"approved": True, "action": "REFINE_MESH", "proposal": {"refinement_factor": 1.1}}
    assert advice(record, report)["same_lineage_correction_approved"] is False
    record["ruling"]["proposal"]["refinement_factor"] = 2.0
    output = advice(record, report)
    assert output["same_lineage_correction_approved"] is True
    assert output["requires_native_action_and_child_preflight"] is True
    assert output["authorizes_execution"] is False


@pytest.mark.parametrize("metric", ["solver.converged", "execution.solver_ok", "energy.algebraic_balance_ok", "time.target_reached"])
def test_spatial_plan_is_not_a_fix_for_nonconvergence_physics_or_missing_horizon(metric):
    record, report = state()
    record["evidence"].metrics[metric] = Metric(value=False, source=FIXTURE)
    output = advice(record, report)
    assert output["state"] == "REVIEW_NUMERICAL_OR_PHYSICS_FAILURE" and output["mesh_plan"] is None


@pytest.mark.parametrize("change", ["unconfirmed", "unexecuted", "legacy", "incomplete", "not_native", "not_stopped", "limits"])
def test_missing_or_unsafe_evidence_never_yields_a_plan(change):
    record, report = state()
    if change == "unconfirmed":
        record["execution_unconfirmed"] = {"execution_stopped": False}
    elif change == "unexecuted":
        record["assessed"] = None
    elif change == "legacy":
        report = None
    elif change == "incomplete":
        report["complete"] = False
    elif change == "not_native":
        record["evidence"].origin = "synthetic"
    elif change == "not_stopped":
        record["evidence"].runtime["execution_stopped"] = False
    else:
        record["evidence"].metrics["runtime.limits_enforced"] = Metric(value=False, source=FIXTURE)
    output = advice(record, report)
    assert output["mesh_plan"] is None and output["authorizes_execution"] is False


def test_passed_contract_does_not_create_a_new_error_tolerance():
    record, report = state()
    record["evidence"].metrics["energy.balance_ok"] = Metric(value=True, source=FIXTURE)
    record["assessment"].checks[0].state = "PASS"
    output = advice(record, report)
    assert output["state"] == "NO_REQUIRED_SPATIAL_CORRECTION"
    assert output["mesh_plan"] is None and output["error_bound_or_gci"] is None


def test_simultaneous_admissibility_or_reference_failure_blocks_mesh_advice():
    record, report = state()
    record["assessment"].checks.append(CheckResult(id="bad_temperature", state="FAIL",
        metric="fields.T.final_min", value=-1.0, unit="K", category="admissibility",
        failure="hard", reason=FIXTURE))
    output = advice(record, report)
    assert output["state"] == "REVIEW_OTHER_HARD_FAILURE" and output["mesh_plan"] is None


def test_explicit_cell_material_map_is_not_implicitly_remapped():
    record, report = state()
    before = record["bundle"].problem
    record["bundle"] = record["bundle"].model_copy(update={"problem": before.model_copy(
        update={"cell_materials": [before.default_material] * before.mesh.estimated_cells})})
    report["case_sha256"] = sha256_json(record["bundle"].problem)
    output = advice(record, report)
    assert output["mesh_plan"]["state"] == "UNSUPPORTED_MESH_PLAN"
    assert output["mesh_plan"]["mesh"] is None


@pytest.mark.parametrize("change", ["wrong_case", "wrong_units", "nan", "negative", "boolean", "wrong_dimension", "bad_total", "metric_mismatch", "axis_type"])
def test_invalid_indicator_units_types_or_localization_fail_closed(change):
    record, report = state()
    if change == "wrong_case":
        report["case_sha256"] = "bad"
    elif change == "wrong_units":
        report["squared_indicator_unit"] = "W"
    elif change in {"nan", "negative", "boolean"}:
        report["maxima"]["indicator_sq"] = {"nan": float("nan"), "negative": -1, "boolean": True}[change]
    elif change == "wrong_dimension":
        report["worst_total_step"]["direction_indicator_sq_WK"] = [1, 0]
    elif change == "bad_total":
        report["worst_total_step"]["totals"]["indicator_sq"] = 2.0
    elif change == "metric_mismatch":
        record["evidence"].metrics["error.max_indicator_sq"] = Metric(value=2.0, unit="W*K", source=FIXTURE)
    else:
        report["worst_total_step"]["axis_intervals"][0]["axis"] = False
    with pytest.raises(ValueError):
        advice(record, report)


@pytest.mark.parametrize("key,limit", [("largest_cells", 64), ("largest_facets", 32)])
def test_unbounded_localization_cannot_enter_readonly_advice(key, limit):
    record, report = state()
    report["worst_total_step"][key] = [{"center_m": [0.5], "indicator_sq_WK": 1.0}] * (limit + 1)
    with pytest.raises(ValueError, match="bound"):
        advice(record, report)


def _tree(path):
    return {str(p.relative_to(path)): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in path.rglob("*") if p.is_file()}


def _pinned(tmp_path):
    record, report = state()
    path = tmp_path / "native-record"
    (path / "output").mkdir(parents=True)
    artifact = path / "output/error-indicators.json"
    artifact.write_text(json.dumps(report), encoding="utf-8")
    record["path"] = path
    record["assessed"]["output_files"]["error-indicators.json"] = file_sha256(artifact)
    return record, artifact


def _no_mutation(*args, **kwargs):
    pytest.fail("Read-only advice must not run a lifecycle action, numerical solver or journal write")


def test_runner_reads_only_pinned_artifact_and_does_not_mutate(tmp_path, monkeypatch):
    record, _ = _pinned(tmp_path)
    monkeypatch.setattr(runner, "verified", lambda rid: record)
    for name in ("execute", "prepare", "propose", "finalize", "freeze", "_launch"):
        monkeypatch.setattr(runner, name, _no_mutation)
    monkeypatch.setattr(runner.integrity, "append", _no_mutation)
    before = _tree(tmp_path)
    output = runner.recommend_refinement(record["plan"]["run_id"])
    assert output["state"] == "SPATIAL_RESOLUTION_REVIEW"
    assert _tree(tmp_path) == before


def test_runner_refuses_tampered_or_advancing_native_evidence(tmp_path, monkeypatch):
    record, artifact = _pinned(tmp_path)
    monkeypatch.setattr(runner, "verified", lambda rid: record)
    original = artifact.read_bytes()
    artifact.write_bytes(original + b" ")
    with pytest.raises(IntegrityError):
        runner.recommend_refinement(record["plan"]["run_id"])
    artifact.write_bytes(original)
    later = {**record, "records": [{"hash": "3" * 64}]}
    states = iter((record, later))
    monkeypatch.setattr(runner, "verified", lambda rid: next(states))
    with pytest.raises(IntegrityError, match="advanced"):
        runner.recommend_refinement(record["plan"]["run_id"])


def test_cli_exposes_only_readonly_advice_operation(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(runner, "recommend_refinement", lambda rid:
        calls.append(rid) or {"authorizes_execution": False})
    monkeypatch.setattr(runner, "execute", _no_mutation)
    assert cli.main(["recommend-refinement", "test-run"]) == 0
    assert json.loads(capsys.readouterr().out) == {"authorizes_execution": False}
    assert calls == ["test-run"]


def test_new_advice_import_is_lightweight_and_has_no_numerical_or_routing_names():
    import ast

    path = Path(refinement.__file__)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any(isinstance(node, ast.Import) and any(name.name in {"numpy", "scipy", "skfem"} for name in node.names)
                   or isinstance(node, ast.ImportFrom) and node.module in {"numpy", "scipy", "skfem"} for node in imports)
    before, report = state()
    copy = deepcopy(before["bundle"].model_dump())
    assert advice(before, report)["changes_frozen_inputs"] is False
    assert before["bundle"].model_dump() == copy