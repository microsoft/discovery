"""Review regressions: pure guards and tiny, NON-SANDBOX development numerics.

No engine, campaign, worker process, native run store, key, or operator settings
are used.  Approved-parent dictionaries and host packets are explicit test
doubles.  Native-shaped core-check fixtures contain real FEM metrics but only
synthetic runtime booleans: a core ACCEPT here is not isolated-worker evidence.
Host packet controls retain developer-injected mode, never Linux provenance.
Public study/GCI behavior belongs to the separate study regression suite.
"""

from __future__ import annotations

import json
from copy import deepcopy

import numpy as np
import pytest
from discovery_thermal.core.checks import assess, evaluate_check
from discovery_thermal.core.derived import compute
from discovery_thermal.core.hashing import sha256_json
from discovery_thermal.core.lint import ContractRejected
from discovery_thermal.core.models import Evidence, Metric, Verdict
from discovery_thermal.thermal import examples, runner, solver
from discovery_thermal.thermal.mesh import build
from discovery_thermal.thermal.models import CaseBundle

_NON_SANDBOX = "TEST ONLY: in-memory review fixture, NOT isolated-worker execution"
_RUNTIME_METRICS = (
    "runtime.limits_enforced", "runtime.input_matches",
    "execution.output_budget_ok", "worker.code_matches",
)
_ENERGY = (
    ("energy.max_imbalance_relative", "energy.balance_ok",
     "baseline_energy", "energy_tolerance"),
    ("energy.max_algebraic_imbalance_relative", "energy.algebraic_balance_ok",
     "baseline_energy_algebraic", "algebraic_energy_tolerance"),
)
_MIB = 1024**2


@pytest.fixture(autouse=True)
def scratch_only(tmp_path, monkeypatch):
    """Fail rather than fall through to any lifecycle or actual host runtime."""
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    for name, child in {
        "DISCOVERY_THERMAL_HOME": "unused-home",
        "DISCOVERY_THERMAL_RUNS": "unused-runs",
        "DISCOVERY_THERMAL_CONFIG": "unused-config.json",
        "DISCOVERY_THERMAL_KEY_FILE": "unused-key",
        "DISCOVERY_THERMAL_SLOTS": "unused-slots",
    }.items():
        monkeypatch.setenv(name, str(root / child))

    def forbidden(*args, **kwargs):
        pytest.fail("Review tests must not access operator settings, stores, or executors")

    for name in (
        "prepare", "execute", "confirm", "propose", "finalize", "verified",
        "runs_root", "run_dir", "container_runtime", "_launch",
    ):
        monkeypatch.setattr(runner, name, forbidden)
    for name in ("home", "load", "slot_directory"):
        monkeypatch.setattr(runner.config, name, forbidden)
    monkeypatch.setattr(runner.subprocess, "run", forbidden)
    monkeypatch.setattr(runner.subprocess, "Popen", forbidden)
    yield root
    # Only the explicitly requested tiny solver's field/history files may exist.
    assert {path for path in root.rglob("*") if path.is_file()} <= {
        root / "native/fields.json", root / "native/history.json", root / "native/error-indicators.json",
    }


def _case(kind="slab"):
    data = examples.bundle(kind)
    data["name"] = f"review-{kind}"
    data["budget"].update(max_attempts=3, wall_seconds=60, cpus=1, memory_mb=512,
                          max_cells=64, max_output_mb=4)
    if kind == "slab":
        data["problem"]["mesh"]["axes"] = [[0.0, 0.05, 0.1]]
    elif kind == "radiation":
        data["problem"]["mesh"]["axes"] = [[0.0, 0.1]]
    elif kind == "transient":
        data["problem"]["time"]["max_steps"] = 40
    return data


def _parent(frozen, action="REBUILD_CASE"):
    """Only _child_allowed's inputs; NOT a verified state or real approval."""
    return {
        "bundle": frozen, "plan": {"attempt": 1}, "children": [], "final": None,
        "ruling": {"approved": True, "action": action,
                   "proposal": {"refinement_factor": 2.0} if action == "REFINE_MESH" else {}},
    }


def _refined_pair(representation="nodal"):
    data = _case("transient")
    initial = data["problem"]["time"]["initial_temperature_K"]
    if representation == "scalar-to-nodal":
        data["problem"]["time"]["initial_temperature_K"] = 300.0
    elif representation == "nodal-to-scalar":
        data["problem"]["time"]["initial_temperature_K"] = [300.0] * len(initial)
    old, _ = runner.freeze(data)
    coarse = build(old.problem)
    child_data = old.model_dump(mode="json")
    axis = old.problem.mesh.axes[0]
    refined_axis = [value for lo, hi in zip(axis, axis[1:], strict=False)
                    for value in (lo, (lo + hi) / 2.0)] + [axis[-1]]
    child_data["problem"]["mesh"]["axes"] = [refined_axis]
    # This scalar is used only to construct the new native mesh, never solved.
    child_data["problem"]["time"]["initial_temperature_K"] = 300.0
    refined = build(CaseBundle.model_validate(child_data).problem)
    initial = old.problem.time.initial_temperature_K
    values = np.asarray(initial if isinstance(initial, list) else [initial] * coarse.basis.N)
    projected = coarse.basis.interpolator(values)(refined.mesh.p)
    child_data["problem"]["time"]["initial_temperature_K"] = (
        300.0 if representation == "nodal-to-scalar" else projected.tolist())
    child, _ = runner.freeze(child_data)
    return old, child


def _correction_pair(action):
    if action == "REFINE_MESH":
        return _refined_pair()
    old, _ = runner.freeze(_case("transient" if action == "REDUCE_TIME_STEP" else "slab"))
    data = old.model_dump(mode="json")
    if action == "REDUCE_TIME_STEP":
        data["problem"]["time"]["step_s"] /= 2.0
    else:
        data["problem"]["solver"]["relative_tolerance"] /= 10.0
    child, _ = runner.freeze(data)
    return old, child


def _check(frozen, identifier):
    return next(check for check in frozen.contract.checks if check.id == identifier)


def _metric(value, *, unit="1", status="measured"):
    return {"value": value, "unit": unit, "status": status, "source": _NON_SANDBOX}


def _plan(frozen):
    return {
        "run_id": "in-memory-review-no-native-run",
        "contract_sha256": sha256_json(frozen.contract),
        "case_sha256": sha256_json(frozen.problem), "bundle_sha256": sha256_json(frozen),
        "code_sha256": "test-only-no-executed-worker-code-digest",
    }


def _host_fixture(frozen):
    """Branch inputs only: the source token below is NOT a procfs observation.

    Keeping developer-injected mode makes the host identity gate fail even for
    the positive limits-parser control.  This fixture can never attest a run.
    """
    plan = _plan(frozen)
    metrics = {name: _metric(True) for name in _RUNTIME_METRICS}
    for maximum, gate, _, _ in _ENERGY:
        metrics[maximum], metrics[gate] = _metric(0.0), _metric(True)
    raw = {
        **plan, "solver_invoked": True, "metrics": metrics, "errors": [],
        "runtime": {
            "observation_mode": "developer-injected", "qualification": _NON_SANDBOX,
            "limits_enforced": True,
            "limits": {
                "source": "linux-procfs-sysfs", "qualification": _NON_SANDBOX,
                "errors": [], "cgroup_version": 2, "cpus": frozen.budget.cpus,
                "memory_bytes": frozen.budget.memory_mb * _MIB, "pids": 256,
                "uids": [10001] * 4, "cap_eff": 0, "no_new_privs": 1,
                "root_read_only": True, "network_capability": False,
                "network": {"isolated": True, "non_loopback_up": []},
            },
        },
    }
    host = {"bounded_executor": True, "container_exit": 0, "timed_out": False,
            "execution_stopped": True,
            "output_bytes": 128, "qualification": _NON_SANDBOX}
    return plan, raw, host


@pytest.mark.parametrize("kind", examples.KINDS)
@pytest.mark.parametrize("omissions", ["energy-only", "all-baselines"])
def test_freeze_injects_both_mandatory_energy_checks_once(kind, omissions, scratch_only):
    data = examples.bundle(kind)
    energy_ids = {row[2] for row in _ENERGY}
    removed_ids = (energy_ids if omissions == "energy-only" else {
        check["id"] for check in data["contract"]["checks"]
        if check["id"].startswith("baseline_")
    })
    data["contract"]["checks"] = [check for check in data["contract"]["checks"]
                                   if check["id"] not in removed_ids]
    for objective in data["contract"]["objectives"]:
        objective["check_ids"] = [name for name in objective["check_ids"]
                                  if name not in removed_ids]
    data["contract"]["objectives"] = [item for item in data["contract"]["objectives"]
                                       if item["check_ids"]]
    original = deepcopy(data)
    frozen, _ = runner.freeze(data)
    repeated, _ = runner.freeze(frozen.model_dump(mode="json"))
    assert frozen == repeated and data == original
    assert frozen.contract.authority == "frozen"
    covered = {name for item in frozen.contract.objectives for name in item.check_ids}
    for _, metric, identifier, _ in _ENERGY:
        checks = [check for check in frozen.contract.checks if check.metric == metric]
        assert len(checks) == 1
        check = checks[0]
        assert (check.id, check.operator, check.threshold, check.unit,
                check.category, check.failure) == (
                    identifier, "true", None, "1", "conservation", "hard")
        assert identifier in covered
    assert not list(scratch_only.iterdir())


@pytest.mark.parametrize("energy", _ENERGY, ids=[row[2] for row in _ENERGY])
@pytest.mark.parametrize("alias", [False, True], ids=["reserved-id", "metric-alias"])
@pytest.mark.parametrize("change", ["predicate", "incomplete"])
def test_freeze_refuses_weakened_energy_baselines(energy, alias, change):
    data = _case()
    identifier = energy[2]
    check = next(item for item in data["contract"]["checks"] if item["id"] == identifier)
    if change == "predicate":
        check.update(operator="eq", threshold=False)
    else:
        check["failure"] = "incomplete"
    if alias:
        check["id"] = "authored_energy_alias"
        for objective in data["contract"]["objectives"]:
            objective["check_ids"] = [check["id"] if name == identifier else name
                                      for name in objective["check_ids"]]
    original = deepcopy(data)
    with pytest.raises(ContractRejected, match="mandatory baseline"):
        runner.freeze(data)
    assert runner.lint_bundle(data)["ok"] is False
    assert data == original


@pytest.mark.parametrize("kind", ["slab", "radiation"])
def test_real_tiny_fem_metrics_reach_core_gate_only_with_explicit_runtime_stubs(
        kind, scratch_only, monkeypatch, record_property):
    data = _case(kind)
    if kind == "radiation":
        data["problem"]["solver"].update(max_nonlinear_iterations=1, absolute_tolerance_W=20.0)
    frozen, _ = runner.freeze(data)
    original = frozen.model_dump_json()
    calls = []
    native_solve = solver.native_solve

    def counted(matrix, rhs, *args, **kwargs):
        calls.append(matrix.shape)
        return native_solve(matrix, rhs, *args, **kwargs)

    monkeypatch.setattr(solver, "native_solve", counted)
    output = scratch_only / "native"
    result = solver.solve(frozen, output)
    assert result["solver_invoked"] is True and result["errors"] == []
    assert calls == [(1, 1)]
    assert "runtime" not in result and "verdict" not in result
    assert frozen.model_dump_json() == original
    for name in ("fields", "history"):
        assert json.loads((output / f"{name}.json").read_text(encoding="utf-8")) == result[name]
    assert all(name not in result["metrics"] for name in _RUNTIME_METRICS)
    metrics = {name: Metric.model_validate(value) for name, value in result["metrics"].items()}
    metrics.update(compute(frozen.diagnostics.derived, metrics))
    # Native-SHAPED solely to exercise assess; there is no worker attestation.
    evidence = Evidence(
        run_id="in-memory-nonsandbox-core-control", origin="native", solver_invoked=True,
        contract_sha256=sha256_json(frozen.contract), case_sha256=sha256_json(frozen.problem),
        metrics=metrics, runtime={"observation_mode": "nonsandbox-development",
                                 "qualification": _NON_SANDBOX},
    )
    without_runtime = assess(frozen.contract, evidence)
    assert without_runtime.verdict != Verdict.ACCEPT and not without_runtime.live_acceptance
    for identifier in ("baseline_limits", "baseline_worker_identity", "baseline_output"):
        assert evaluate_check(_check(frozen, identifier), evidence).state == "UNKNOWN"
    for name in _RUNTIME_METRICS:
        evidence.metrics[name] = Metric.model_validate(_metric(True))
    evidence.runtime["synthetic_runtime_metrics"] = list(_RUNTIME_METRICS)
    core_result = assess(frozen.contract, evidence)
    states = {check.id: check.state for check in core_result.checks}
    assert states["baseline_energy"] == "PASS"
    assert result["metrics"]["energy.max_imbalance_relative"]["value"] < 1e-10
    if kind == "radiation":
        assert result["history"][-1]["iterations"] == 1
        assert 0.1 < result["metrics"]["solver.residual_W"]["value"] < 20.0
        assert result["metrics"]["solver.converged"]["value"] is True
        assert (result["metrics"]["energy.max_algebraic_imbalance_relative"]["value"]
                > frozen.diagnostics.algebraic_energy_tolerance)
        assert core_result.verdict == Verdict.REJECT and not core_result.live_acceptance
        assert {name: state for name, state in states.items() if state != "PASS"} == {
            "baseline_energy_algebraic": "FAIL",
        }
    else:
        assert core_result.verdict == Verdict.ACCEPT and set(states.values()) == {"PASS"}
        assert evidence.metrics["quantity.mean"].value == pytest.approx(350.0)
        assert evidence.metrics["quantity.cold_power"].value == pytest.approx(100.0)
        assert states["baseline_energy_algebraic"] == "PASS"
        # The same metrics explicitly labelled synthetic cannot confer ACCEPT.
        synthetic = evidence.model_copy(update={"origin": "synthetic"})
        assert assess(frozen.contract, synthetic).verdict == Verdict.INCONCLUSIVE
    # Crucially, real metrics WITHOUT invented runtime provenance fail the host
    # gate even when the native-shaped core-only positive control passed.
    host = {"bounded_executor": False, "container_exit": 0, "timed_out": False,
            "output_bytes": sum(path.stat().st_size for path in output.iterdir())}
    host_evidence = runner._build_evidence(frozen, _plan(frozen), result, host)
    host_result = assess(frozen.contract, host_evidence)
    assert host_result.verdict != Verdict.ACCEPT and not host_result.live_acceptance
    assert host_evidence.metrics["runtime.input_matches"].value is False
    assert host_evidence.metrics["runtime.limits_enforced"].value is False
    record_property("scope", _NON_SANDBOX)


@pytest.mark.parametrize("updates", [
    {"absolute_tolerance_W": 2e-9},
    {"absolute_tolerance_W": 20.0, "max_nonlinear_iterations": 1},
    {"relative_tolerance": 1e-9},
    {"absolute_tolerance_W": 2e-9, "relative_tolerance": 1e-11},
    {"relative_tolerance": 1e-9, "absolute_tolerance_W": 1e-10},
], ids=["absolute", "loose-one-iteration", "relative", "absolute-tradeoff", "relative-tradeoff"])
def test_rebuild_never_relaxes_either_frozen_residual_tolerance(updates):
    old, _ = runner.freeze(_case())
    data = old.model_dump(mode="json")
    data["problem"]["solver"].update(updates)
    child, _ = runner.freeze(data)
    parent = _parent(old)
    original = deepcopy(parent)
    with pytest.raises(PermissionError, match="never relax.*residual tolerances"):
        runner._child_allowed(parent, child)
    assert parent == original


@pytest.mark.parametrize("updates", [
    {}, {"absolute_tolerance_W": 1e-10}, {"relative_tolerance": 1e-11},
    {"absolute_tolerance_W": 1e-10, "relative_tolerance": 1e-11},
    {"max_nonlinear_iterations": 160, "relaxation": 0.5},
], ids=["unchanged", "absolute", "relative", "both", "other-numerics"])
def test_rebuild_allows_unchanged_or_tighter_numerical_settings_only(updates):
    old, _ = runner.freeze(_case())
    data = old.model_dump(mode="json")
    data["problem"]["solver"].update(updates)
    child, _ = runner.freeze(data)
    parent = _parent(old)
    before = deepcopy(parent)
    assert runner._child_allowed(parent, child) is None
    assert parent == before
    for field in ("contract", "budget", "diagnostics"):
        assert sha256_json(getattr(old, field)) == sha256_json(getattr(child, field))


@pytest.mark.parametrize("representation", ["nodal", "scalar-to-nodal", "nodal-to-scalar"])
def test_refinement_accepts_reprojection_of_identical_old_p1_initial_field(representation):
    old, child = _refined_pair(representation)
    coarse, refined = build(old.problem), build(child.problem)
    before, after = old.problem.time.initial_temperature_K, child.problem.time.initial_temperature_K
    coarse_values = np.asarray(before if isinstance(before, list) else [before] * coarse.basis.N)
    refined_values = np.asarray(after if isinstance(after, list) else [after] * refined.basis.N)
    expected = coarse.basis.interpolator(coarse_values)(refined.mesh.p)
    np.testing.assert_allclose(refined_values, expected, rtol=0.0, atol=1e-12)
    assert child.problem.mesh.estimated_cells == 2 * old.problem.mesh.estimated_cells
    assert set(old.problem.mesh.axes[0]).issubset(child.problem.mesh.axes[0])
    parent = _parent(old, "REFINE_MESH")
    original = deepcopy(parent)
    assert runner._child_allowed(parent, child) is None
    assert parent == original


@pytest.mark.parametrize("change", [
    "inserted-node-field", "solver-method", "material", "time-step",
])
def test_refinement_refuses_changed_field_method_material_or_time_step(change):
    old, valid = _refined_pair()
    data = valid.model_dump(mode="json")
    if change == "inserted-node-field":
        data["problem"]["time"]["initial_temperature_K"][1] += 0.25
        # All OLD nodal values remain unchanged; only an inserted node differs.
        np.testing.assert_allclose(
            data["problem"]["time"]["initial_temperature_K"][::2],
            old.problem.time.initial_temperature_K, rtol=0.0, atol=1e-12)
    elif change == "solver-method":
        data["problem"]["solver"]["relaxation"] = 0.5
    elif change == "material":
        data["problem"]["materials"]["solid"]["conductivity_W_mK"] = 11.0
    else:
        data["problem"]["time"]["step_s"] /= 2.0
    child, _ = runner.freeze(data)
    parent = _parent(old, "REFINE_MESH")
    original = deepcopy(parent)
    with pytest.raises(PermissionError, match="initial temperature field|same tensor-grid"):
        runner._child_allowed(parent, child)
    assert parent == original


@pytest.mark.parametrize("action", ["REFINE_MESH", "REBUILD_CASE", "REDUCE_TIME_STEP"])
@pytest.mark.parametrize("change", [
    "contract", "budget", "fourier-tolerance", "algebraic-tolerance",
])
def test_all_corrections_preserve_complete_contract_budget_and_energy_diagnostics(action, change):
    old, valid = _correction_pair(action)
    assert runner._child_allowed(_parent(old, action), valid) is None
    data = valid.model_dump(mode="json")
    if change == "contract":
        reference = next(check for check in data["contract"]["checks"]
                         if check["category"] == "reference")
        reference["threshold"] *= 2.0
    elif change == "budget":
        data["budget"]["wall_seconds"] += 1
    elif change == "fourier-tolerance":
        data["diagnostics"]["energy_tolerance"] *= 2.0
    else:
        data["diagnostics"]["algebraic_energy_tolerance"] *= 2.0
    child, _ = runner.freeze(data)
    parent = _parent(old, action)
    original = deepcopy(parent)
    message = "preserve contract, diagnostics.*complete frozen budget"
    with pytest.raises(PermissionError, match=message):
        runner._child_allowed(parent, child)
    assert parent == original


@pytest.mark.parametrize("change", [
    "no-ruling", "unapproved", "wrong-action", "finalized", "used", "exhausted",
])
def test_direct_child_guard_still_requires_unused_approved_correction(change):
    old, child = _correction_pair("REBUILD_CASE")
    parent = _parent(old)
    if change == "no-ruling":
        parent["ruling"] = None
    elif change == "unapproved":
        parent["ruling"]["approved"] = False
    elif change == "wrong-action":
        parent["ruling"]["action"] = "ACCEPT"
    elif change == "finalized":
        parent["final"] = {"final_verdict": "INCONCLUSIVE"}
    elif change == "used":
        parent["children"] = ["not-a-real-run-id"]
    else:
        parent["plan"]["attempt"] = old.budget.max_attempts
    original = deepcopy(parent)
    with pytest.raises(PermissionError):
        runner._child_allowed(parent, child)
    assert parent == original


def _simplex_case(*, overlapping):
    data = _case()
    data["problem"]["mesh"] = {
        "kind": "simplex",
        "points": [[0.0, 0.0], [0.1, 0.0], [0.0, 0.1],
                   [0.02, 0.03 if overlapping else -0.03]],
        "cells": [[0, 1, 2], [0, 1, 3]],
        "boundaries": {"xmin": [[0, 2], [1, 2]], "xmax": [[0, 3], [1, 3]]},
    }
    data["problem"].pop("cross_section_m2")
    data["problem"]["thickness_m"] = 0.01
    data["problem"]["boundaries"]["xmax"] = {"kind": "insulated"}
    return data


def test_overlapping_simplex_is_model_valid_but_lint_and_freeze_refuse_geometry(scratch_only):
    data = _simplex_case(overlapping=True)
    assert CaseBundle.model_validate(data).problem.mesh.estimated_cells == 2
    original = deepcopy(data)
    linted = runner.lint_bundle(data)
    assert linted["ok"] is False
    assert any("overlapping simplex elements" in error for error in linted["errors"])
    with pytest.raises(ContractRejected, match="overlapping simplex elements"):
        runner.freeze(data)
    assert data == original and not list(scratch_only.iterdir())


def test_adjacent_nonoverlapping_simplexes_pass_the_same_freeze_preflight(scratch_only):
    data = _simplex_case(overlapping=False)
    original = deepcopy(data)
    frozen, info = runner.freeze(data)
    assert runner.lint_bundle(data)["ok"] is True
    assert info["estimate"]["cells"] == 2
    assert build(frozen.problem).diagnostics["valid"] is True
    assert data == original and not list(scratch_only.iterdir())


@pytest.mark.parametrize("claim", [True, False, 1], ids=["true", "false", "numeric-fake"])
def test_host_energy_numbers_override_claims_without_attesting_development_provenance(claim):
    frozen, _ = runner.freeze(_case())
    plan, raw, host = _host_fixture(frozen)
    for _, gate, _, _ in _ENERGY:
        raw["metrics"][gate] = _metric(claim)
    original = deepcopy((plan, raw, host))
    evidence = runner._build_evidence(frozen, plan, raw, host)
    for _, gate, identifier, _ in _ENERGY:
        assert evidence.metrics[gate].value is True
        assert evaluate_check(_check(frozen, identifier), evidence).state == "PASS"
    assert evidence.metrics["runtime.limits_enforced"].value is True  # Parser control ONLY.
    assert evidence.runtime["observation_mode"] == "developer-injected"
    assert evidence.metrics["runtime.input_matches"].value is False
    assert evidence.metrics["worker.code_matches"].value is False
    assert any("provenance" in error for error in evidence.errors)
    assert not assess(frozen.contract, evidence).live_acceptance
    assert (plan, raw, host) == original


@pytest.mark.parametrize("energy", _ENERGY, ids=[row[2] for row in _ENERGY])
@pytest.mark.parametrize("defect", [
    "negative", "excessive", "absent", "invalid", "missing", "wrong-unit",
    "boolean-true", "boolean-false", "string", "null",
])
def test_host_recomputes_both_energy_gates_and_refuses_bad_numbers(energy, defect):
    maximum, gate, identifier, tolerance = energy
    frozen, _ = runner.freeze(_case())
    plan, raw, host = _host_fixture(frozen)
    metric = raw["metrics"][maximum]
    if defect == "negative":
        metric["value"] = -1.0
    elif defect == "excessive":
        metric["value"] = 2.0 * getattr(frozen.diagnostics, tolerance)
    elif defect == "absent":
        del raw["metrics"][maximum]
    elif defect in {"invalid", "missing"}:
        metric["status"] = defect
    elif defect == "wrong-unit":
        metric["unit"] = "W"
    else:
        metric["value"] = {"boolean-true": True, "boolean-false": False,
                           "string": "0", "null": None}[defect]
    original = deepcopy((plan, raw, host))
    evidence = runner._build_evidence(frozen, plan, raw, host)
    check = evaluate_check(_check(frozen, identifier), evidence)
    if defect in {"negative", "excessive"}:
        assert check.state == "FAIL"
        assert evidence.metrics[gate].value is False
        assert evidence.metrics[gate].status == "measured"
    else:
        assert check.state == "UNKNOWN"
        assert evidence.metrics[gate].value is None
        assert evidence.metrics[gate].status == "missing"
    for _, other, _, _ in _ENERGY:
        if other != gate:
            assert evidence.metrics[other].value is True
    result = assess(frozen.contract, evidence)
    assert result.verdict != Verdict.ACCEPT and not result.live_acceptance
    assert raw["metrics"][gate]["value"] is True  # An untrusted assertion never wins.
    assert (plan, raw, host) == original


@pytest.mark.parametrize("limit", ["cpus", "memory_bytes", "pids"])
def test_host_rechecks_observed_limits_above_frozen_caps_despite_true_flags(limit):
    frozen, _ = runner.freeze(_case())
    plan, raw, host = _host_fixture(frozen)
    raw["runtime"]["limits"][limit] = {
        "cpus": frozen.budget.cpus + 1,
        "memory_bytes": frozen.budget.memory_mb * _MIB + 1, "pids": 4097,
    }[limit]
    original = deepcopy((plan, raw, host))
    evidence = runner._build_evidence(frozen, plan, raw, host)
    assert raw["metrics"]["runtime.limits_enforced"]["value"] is True
    assert evidence.metrics["runtime.limits_enforced"].value is False
    assert evaluate_check(_check(frozen, "baseline_limits"), evidence).state == "FAIL"
    assert not assess(frozen.contract, evidence).live_acceptance
    assert (plan, raw, host) == original


@pytest.mark.parametrize(("section", "field", "value"), [
    ("limits", "cpus", True), ("limits", "memory_bytes", True),
    ("limits", "pids", True), ("limits", "cgroup_version", True),
    ("limits", "uids", [True] * 4), ("limits", "cap_eff", False),
    ("limits", "no_new_privs", True), ("limits", "root_read_only", 1),
    ("limits", "network_capability", 0), ("network", "isolated", 1),
    ("runtime", "limits_enforced", 1), ("host", "bounded_executor", 1),
    ("metric", "value", 1), ("metric", "value", "true"),
    ("metric", "unit", "W"), ("metric", "status", "invalid"),
    ("metric", "status", "missing"),
])
def test_host_limit_gate_refuses_boolean_numeric_fakes_and_malformed_attestations(
        section, field, value):
    frozen, _ = runner.freeze(_case())
    plan, raw, host = _host_fixture(frozen)
    targets = {
        "limits": raw["runtime"]["limits"], "network": raw["runtime"]["limits"]["network"],
        "runtime": raw["runtime"], "host": host,
        "metric": raw["metrics"]["runtime.limits_enforced"],
    }
    targets[section][field] = value
    original = deepcopy((plan, raw, host))
    evidence = runner._build_evidence(frozen, plan, raw, host)
    assert evidence.metrics["runtime.limits_enforced"].value is False
    assert evaluate_check(_check(frozen, "baseline_limits"), evidence).state == "FAIL"
    assert not assess(frozen.contract, evidence).live_acceptance
    assert (plan, raw, host) == original