"""Data/catalogue contracts and development-only native reference controls.

Native-shaped evidence below is an in-memory deterministic-check fixture, not
an isolated-worker attestation.  Numerical example tests deliberately retain
synthetic provenance and cannot grant production live acceptance.
"""

from __future__ import annotations

import json
import math
from copy import deepcopy

import pytest
from discovery_thermal.core.checks import assess, evaluate_check
from discovery_thermal.core.derived import compute
from discovery_thermal.core.hashing import sha256_json
from discovery_thermal.core.lint import ContractRejected, inject_baseline, lint
from discovery_thermal.core.models import (
    Assumption,
    Check,
    Confirmation,
    Contract,
    Derived,
    Evidence,
    Metric,
    Objective,
    Verdict,
)
from discovery_thermal.thermal.catalog import BASELINE, B, N, known_metrics
from discovery_thermal.thermal.examples import KINDS, bundle
from discovery_thermal.thermal.models import CaseBundle, Diagnostics, Quantity
from pydantic import ValidationError

_KINDS = ("slab", "generated_slab", "multilayer", "convection", "radiation", "transient")
_WORKER_METRICS = {"runtime.limits_enforced", "runtime.input_matches",
                   "execution.output_budget_ok", "worker.code_matches"}
_EXPECTED_BASELINE = {
    "baseline_mesh": ("mesh.valid", "true", None, "1", "mesh", "hard"),
    "baseline_solver": ("execution.solver_ok", "true", None, "1", "execution", "hard"),
    "baseline_completed": ("execution.completed", "true", None, "1", "execution", "hard"),
    "baseline_temperature_finite": ("fields.T.finite", "true", None, "1", "admissibility", "hard"),
    "baseline_positive": ("fields.T.final_min", "gt", 0.0, "K", "admissibility", "hard"),
    "baseline_converged": ("solver.converged", "true", None, "1", "stationarity", "hard"),
    "baseline_limits": ("runtime.limits_enforced", "true", None, "1", "execution", "hard"),
    "baseline_worker_identity": ("runtime.input_matches", "true", None, "1", "setup", "hard"),
    "baseline_output": ("execution.output_budget_ok", "true", None, "1", "execution", "hard"),
    "baseline_horizon": ("time.target_reached", "true", None, "1", "horizon", "incomplete"),
    "baseline_energy": ("energy.balance_ok", "true", None, "1", "conservation", "hard"),
    "baseline_energy_algebraic": ("energy.algebraic_balance_ok", "true", None, "1", "conservation", "hard"),
}


def _changed(check: Check, **updates) -> Check:
    return Check.model_validate({**check.model_dump(), **updates})


def _contract(checks: list[Check] | None = None, *, authority="frozen") -> Contract:
    if checks is None:
        checks = [Check(id="residual", metric="solver.residual", operator="le", threshold=1e-6,
                        category="execution", rationale="Bound the measured nonlinear residual.")]
    return Contract(
        id="contract-controls", title="Thermal contract controls",
        requested_prompt="Test deterministic contract behavior without an isolated worker.",
        regime="transient", authority=authority, checks=checks,
        objectives=[Objective(id="requested", claim="custom", description="An authored objective.",
                              check_ids=[check.id for check in checks])],
    )


def _evidence(contract: Contract) -> Evidence:
    """Native-shaped fixture only: there is no worker, store, or scientific run."""
    metrics = {check.metric: Metric(value=300.0 if check.unit == "K" else True,
                                   unit=check.unit, source="in-memory baseline control fixture")
               for check in BASELINE}
    metrics["solver.residual"] = Metric(value=1e-12, source="in-memory baseline control fixture")
    return Evidence(run_id="in-memory", origin="native", solver_invoked=True,
                    contract_sha256=sha256_json(contract), case_sha256="in-memory", metrics=metrics)


def test_baseline_definitions_and_metric_signatures_are_explicit():
    assert (B, N) == ("bool", "number")
    actual = {check.id: (check.metric, check.operator, check.threshold, check.unit,
                         check.category, check.failure) for check in BASELINE}
    assert actual == _EXPECTED_BASELINE
    assert len(BASELINE) == len(actual) == len({check.metric for check in BASELINE})
    positive = next(check for check in BASELINE if check.id == "baseline_positive")
    assert type(positive.threshold) is float
    assert lint(inject_baseline(_contract(), BASELINE), known_metrics(Diagnostics())) == ([], [])


def test_catalogue_is_fresh_and_energy_and_worker_checks_cannot_disappear():
    known = known_metrics(Diagnostics())
    assert {name: known[name] for name in _WORKER_METRICS} == {
        name: (B, "1") for name in _WORKER_METRICS}
    assert known["energy.balance_ok"] == (B, "1")
    assert known["energy.max_imbalance_relative"] == (N, "1")
    assert known["energy.algebraic_imbalance_relative"] == (N, "1")
    assert known["solver.residual_W"] == (N, "W")
    assert known["energy.boundary_law_and_reaction_W"] == (N, "W")
    assert "energy.imbalance_W" not in known  # History data is not an emitted metric.
    known.clear()
    assert known_metrics(Diagnostics())["energy.balance_ok"] == (B, "1")


def test_diagnostics_alone_do_not_invent_boundary_metrics():
    case = CaseBundle.model_validate(bundle("convection"))
    full, partial = known_metrics(case), known_metrics(case.diagnostics)
    assert not any(name.startswith("boundary.") for name in partial)
    assert partial["quantity.surface"] == (N, "K")
    assert partial["derived.surface_error_pct"] == (N, "%")
    nonboundary = {name: spec for name, spec in full.items() if not name.startswith("boundary.")}
    assert nonboundary == partial
    assert full["boundary.xmin.reaction_outward_W"] == (N, "W")
    assert full["boundary.xmax.law_outward_W"] == (N, "W")
    assert "boundary.xmin.law_outward_W" not in full
    assert "boundary.xmax.reaction_outward_W" not in full


@pytest.mark.parametrize("value", [None, {}, [], "slab", object()])
def test_catalogue_refuses_other_input_types(value):
    with pytest.raises(TypeError, match="CaseBundle or Diagnostics"):
        known_metrics(value)


@pytest.mark.parametrize("boundary", [
    {"kind": "temperature", "temperature_K": 300.0},
    {"kind": "heat_flux", "outward_flux_W_m2": 20.0},
    {"kind": "convection", "h_W_m2K": 100.0, "ambient_K": 300.0},
    {"kind": "radiation", "emissivity": 0.8, "radiation_temperature_K": 300.0},
    {"kind": "convection_radiation", "h_W_m2K": 100.0, "ambient_K": 300.0,
     "emissivity": 0.8, "radiation_temperature_K": 300.0},
    {"kind": "insulated"},
], ids=lambda boundary: boundary["kind"])
def test_boundary_catalogue_matches_actual_law_or_reaction(boundary):
    data = bundle("slab")
    data["problem"]["boundaries"]["xmax"] = boundary
    known = known_metrics(CaseBundle.model_validate(data))
    suffix = "reaction_outward_W" if boundary["kind"] == "temperature" else "law_outward_W"
    expected = {"boundary.xmax.fourier_outward_W": (N, "W"),
                "boundary.xmax.temperature_K": (N, "K"), f"boundary.xmax.{suffix}": (N, "W")}
    actual = {name: spec for name, spec in known.items() if name.startswith("boundary.xmax.")}
    assert actual == expected


def test_explicit_mesh_boundary_names_not_tensor_names_are_catalogued():
    data = bundle("slab")
    data["problem"]["mesh"] = {"kind": "simplex", "points": [[0.0], [0.1]], "cells": [[0, 1]],
                               "boundaries": {"hot": [[0]], "cooling": [[1]]}}
    data["problem"]["boundaries"] = {"hot": {"kind": "temperature", "temperature_K": 400.0},
                                       "cooling": {"kind": "insulated"}}
    data["diagnostics"] = {}
    known = known_metrics(CaseBundle.model_validate(data))
    assert known["boundary.hot.reaction_outward_W"] == (N, "W")
    assert known["boundary.cooling.law_outward_W"] == (N, "W")
    assert not any(name.startswith(("boundary.xmin.", "boundary.xmax.")) for name in known)


@pytest.mark.parametrize(("kind", "selector", "unit"), [
    ("temperature_mean", {}, "K"), ("temperature_min", {}, "K"),
    ("temperature_max", {}, "K"),
    ("boundary_temperature", {"boundary": "cold"}, "K"),
    ("heat_rate_out", {"boundary": "cold"}, "W"),
    ("probe", {"point_m": [0.05]}, "K"), ("thermal_energy", {}, "J"),
])
def test_quantity_signatures_come_from_the_quantity_model(kind, selector, unit):
    diagnostics = Diagnostics(quantities=[Quantity(name="output", kind=kind, **selector)])
    assert known_metrics(diagnostics)["quantity.output"] == (N, unit)


def test_valid_derived_outputs_bind_in_order_with_explicit_units():
    case = CaseBundle.model_validate(bundle("slab"))
    case.diagnostics.derived = [
        Derived(name="rise", op="difference", a="fields.T.final_max", b="quantity.mean", unit="K"),
        Derived(name="relative_rise", op="ratio", a="derived.rise", b="quantity.mean", unit="1"),
        Derived(name="heat_flux", op="scale", a="quantity.cold_power", factor=100.0,
                factor_unit="1/m2", unit="W/m2"),
        Derived(name="power_error", op="abs_rel_error_pct", a="quantity.cold_power",
                reference=100.0, reference_unit="W", unit="%"),
    ]
    known = known_metrics(case)
    assert {name: spec for name, spec in known.items() if name.startswith("derived.")} == {
        "derived.rise": (N, "K"), "derived.relative_rise": (N, "1"),
        "derived.heat_flux": (N, "W/m2"), "derived.power_error": (N, "%"),
    }


@pytest.mark.parametrize("definition", [
    {"op": "difference", "a": "quantity.cold_power", "b": "quantity.mean", "unit": "W"},
    {"op": "difference", "a": "quantity.mean", "unit": "K"},
    {"op": "scale", "a": "energy.balance_ok", "unit": "1"},
    {"op": "scale", "a": "quantity.misspelled", "unit": "K"},
    {"op": "scale", "a": "quantity.cold_power", "unit": "K"},
    {"op": "scale", "a": "quantity.mean", "unit": "Celsius"},
    {"op": "scale", "a": "quantity.cold_power", "factor": 0.001, "unit": "kW"},
    {"op": "scale", "a": "quantity.cold_power", "factor_unit": "W/(m2)", "unit": "W"},
    {"op": "abs_rel_error_pct", "a": "quantity.cold_power", "reference": 0.0, "unit": "%"},
    {"op": "abs_rel_error_pct", "a": "quantity.cold_power", "reference": 100.0,
     "reference_unit": "K", "unit": "%"},
    {"op": "abs_rel_error_pct", "a": "quantity.cold_power", "reference": 100.0, "unit": "1"},
    {"op": "abs_rel_error_pct", "a": "quantity.cold_power", "reference": 100.0,
     "factor": 2.0, "unit": "%"},
    {"op": "scale", "a": "derived.future", "unit": "K"},
])
def test_invalid_or_forward_derived_outputs_and_their_dependents_cannot_bind(definition):
    case = CaseBundle.model_validate(bundle("slab"))
    case.diagnostics.derived = [Derived(name="bad", **definition),
                                Derived(name="dependent", op="scale", a="derived.bad",
                                        unit=definition["unit"]),
                                Derived(name="future", op="scale", a="quantity.mean", unit="K")]
    known = known_metrics(case)
    assert "derived.bad" not in known and "derived.dependent" not in known
    assert known["derived.future"] == (N, "K")
    check = Check(id="bad_output", metric="derived.bad", operator="le", threshold=1.0,
                  unit=definition["unit"], category="admissibility",
                  rationale="An invalid derived output must never bind a criterion.")
    assert any("not produced" in error for error in lint(_contract([check]), known)[0])


def test_boundary_derived_outputs_require_a_bundle_not_diagnostic_guessing():
    case = CaseBundle.model_validate(bundle("convection"))
    case.diagnostics.derived = [Derived(name="boundary_power", op="scale",
                                        a="boundary.xmax.law_outward_W", unit="W")]
    assert known_metrics(case)["derived.boundary_power"] == (N, "W")
    assert "derived.boundary_power" not in known_metrics(case.diagnostics)


@pytest.mark.parametrize("change", ["unit", "boolean", "string", "missing", "invalid"])
def test_derived_computation_rechecks_actual_evidence(change):
    derived = Derived(name="power_error", op="abs_rel_error_pct", a="power",
                      reference=100.0, reference_unit="W", unit="%")
    metric = Metric(value=100.0, unit="W", source="in-memory derived control")
    assert compute([derived], {"power": metric})["derived.power_error"].value == 0.0
    if change == "unit":
        metric.unit = "K"
    elif change == "boolean":
        metric.value = True
    elif change == "string":
        metric.value = "100"
    else:
        metric.status = change
    result = compute([derived], {"power": metric})["derived.power_error"]
    assert result.status in {"missing", "invalid"} and result.value is None


@pytest.mark.parametrize("canonical", BASELINE, ids=lambda check: check.id)
@pytest.mark.parametrize("alias", [False, True], ids=["reserved_id", "metric_alias"])
@pytest.mark.parametrize("change", ["predicate", "threshold_type", "unit", "category", "failure"])
def test_mandatory_baseline_semantics_cannot_be_weakened_or_relabelled(canonical, alias, change):
    positive = canonical.operator == "gt"
    updates = {
        "predicate": {"operator": "ge", "threshold": 0.0} if positive else {
            "operator": "eq", "threshold": False},
        "threshold_type": {"threshold": 0} if positive else {"operator": "eq", "threshold": 1},
        "unit": {"unit": "s"}, "category": {"category": "reference"},
        "failure": {"failure": "hard" if canonical.failure == "incomplete" else "incomplete"},
    }[change]
    if alias:
        updates["id"] = "authored_alias"
    candidate = _changed(canonical, **updates)
    contract = _contract([candidate])
    before = contract.model_dump()
    with pytest.raises(ContractRejected) as caught:
        inject_baseline(contract, BASELINE)
    assert candidate.id in str(caught.value) and canonical.id in str(caught.value)
    assert canonical.metric in str(caught.value)
    assert contract.model_dump() == before


@pytest.mark.parametrize("canonical", BASELINE, ids=lambda check: check.id)
@pytest.mark.parametrize("bad_first", [False, True])
def test_compatible_baseline_cannot_hide_a_conflicting_alias(canonical, bad_first):
    bad = _changed(canonical, id="conflict", operator="eq", threshold=False)
    checks = [bad, canonical] if bad_first else [canonical, bad]
    with pytest.raises(ContractRejected, match="conflict"):
        inject_baseline(_contract(checks), BASELINE)


@pytest.mark.parametrize("canonical", BASELINE, ids=lambda check: check.id)
def test_reserved_baseline_id_cannot_be_moved_to_an_unrelated_metric(canonical):
    moved = _changed(canonical, metric="solver.residual")
    compatible = _changed(canonical, id="compatible_alias")
    with pytest.raises(ContractRejected, match=canonical.id):
        inject_baseline(_contract([moved, compatible]), BASELINE)


@pytest.mark.parametrize("reserved", ["baseline_typo", "baseline_energy_optional"])
def test_unknown_baseline_prefixed_ids_are_reserved(reserved):
    candidate = _changed(_contract().checks[0], id=reserved)
    with pytest.raises(ContractRejected, match="reserved"):
        inject_baseline(_contract([candidate, *BASELINE]), BASELINE)


@pytest.mark.parametrize("aliases", [False, True])
@pytest.mark.parametrize("boolean_eq", [False, True])
def test_equivalent_true_predicates_keep_authored_ids_and_rationales(aliases, boolean_eq):
    checks = list(_contract().checks)
    for index, canonical in enumerate(BASELINE):
        updates = {"rationale": "Independently worded, semantically identical mandatory predicate."}
        if aliases:
            updates["id"] = f"health_{index}"
        if boolean_eq and canonical.operator == "true":
            updates.update(operator="eq", threshold=True)
        checks.append(_changed(canonical, **updates))
    contract = _contract(checks)
    assert inject_baseline(contract, BASELINE) is contract
    assert lint(contract, known_metrics(Diagnostics())) == ([], [])


def test_baselines_are_injected_once_without_replacing_authored_objectives():
    authored = _contract()
    before = authored.model_dump()
    injected = inject_baseline(authored, BASELINE)
    assert authored.model_dump() == before
    assert injected.checks == [*authored.checks, *BASELINE]
    assert injected.objectives[0] == authored.objectives[0]
    assert injected.objectives[-1].id == "baseline_run_health"
    assert injected.objectives[-1].check_ids == [check.id for check in BASELINE]
    restored = Contract.model_validate_json(injected.model_dump_json())
    assert inject_baseline(restored, BASELINE) is restored


def test_reserved_baseline_objective_cannot_replace_the_requested_science():
    contract = _contract()
    contract.objectives[0] = Objective(id="baseline_run_health", claim="custom",
                                      description="An unrelated user objective.",
                                      check_ids=["residual"])
    with pytest.raises(ContractRejected, match="objective.*reserved"):
        inject_baseline(contract, BASELINE)


def test_healthy_native_shaped_baseline_fixture_can_accept():
    contract = inject_baseline(_contract(), BASELINE)
    result = assess(contract, _evidence(contract))
    assert result.verdict == Verdict.ACCEPT and not result.unresolved


@pytest.mark.parametrize("canonical", BASELINE, ids=lambda check: check.id)
def test_baseline_failure_precedence_is_hard_except_for_the_horizon(canonical):
    contract = inject_baseline(_contract(), BASELINE)
    evidence = _evidence(contract)
    evidence.metrics[canonical.metric].value = 0.0 if canonical.operator == "gt" else False
    result = assess(contract, evidence)
    expected = Verdict.CORRECT_AND_RERUN if canonical.failure == "incomplete" else Verdict.REJECT
    assert result.verdict == expected and not result.live_acceptance
    failed = next(check for check in result.checks if check.id == canonical.id)
    assert failed.state == "FAIL" and failed.failure == canonical.failure


@pytest.mark.parametrize("canonical", BASELINE, ids=lambda check: check.id)
@pytest.mark.parametrize("problem", ["absent", "invalid", "missing", "unit", "type"])
def test_missing_or_malformed_mandatory_evidence_never_passes(canonical, problem):
    contract = inject_baseline(_contract(), BASELINE)
    evidence = _evidence(contract)
    if problem == "absent":
        del evidence.metrics[canonical.metric]
    elif problem in {"invalid", "missing"}:
        evidence.metrics[canonical.metric].status = problem
    elif problem == "unit":
        evidence.metrics[canonical.metric].unit = "s"
    else:
        evidence.metrics[canonical.metric].value = True if canonical.operator == "gt" else 1
    result = assess(contract, evidence)
    assert result.verdict == Verdict.INCONCLUSIVE and not result.live_acceptance
    assert next(check for check in result.checks if check.id == canonical.id).state == "UNKNOWN"


def test_exact_algebraic_closure_cannot_hide_independent_energy_failure():
    algebraic = Check(id="algebraic", metric="energy.algebraic_imbalance_relative",
                      operator="le", threshold=1e-12, category="conservation",
                      rationale="Report reaction closure without replacing Fourier closure.")
    contract = inject_baseline(_contract([algebraic]), BASELINE)
    evidence = _evidence(contract)
    evidence.metrics[algebraic.metric] = Metric(value=0.0, source="in-memory algebraic control")
    evidence.metrics["energy.balance_ok"].value = False
    assert assess(contract, evidence).verdict == Verdict.REJECT
    del evidence.metrics["energy.balance_ok"]
    assert assess(contract, evidence).verdict == Verdict.INCONCLUSIVE


@pytest.mark.parametrize("value", [0.0, -0.01, 0.100001, math.inf, math.nan, True])
def test_energy_tolerance_cannot_disable_independent_balance(value):
    data = bundle("slab")
    data["diagnostics"]["energy_tolerance"] = value
    with pytest.raises(ValidationError):
        CaseBundle.model_validate(data)


def test_energy_tolerance_is_part_of_frozen_input_identity_not_a_check_threshold():
    first = bundle("slab")
    second = deepcopy(first)
    second["diagnostics"]["energy_tolerance"] = 0.01
    first_hash = sha256_json(CaseBundle.model_validate(first))
    second_hash = sha256_json(CaseBundle.model_validate(second))
    assert first_hash != second_hash
    assert first["contract"]["checks"] == second["contract"]["checks"]
    energy = next(check for check in BASELINE if check.id == "baseline_energy")
    assert energy.operator == "true" and energy.threshold is None


@pytest.mark.parametrize(("metric", "operator", "threshold", "unit", "message"), [
    ("not.produced", "le", 1.0, "1", "not produced"),
    ("fields.T.final_min", "gt", 0.0, "degC", "unit"),
    ("solver.residual", "true", None, "1", "numeric"),
    ("solver.converged", "le", 1.0, "1", "boolean"),
    ("solver.converged", "eq", 1, "1", "non-boolean"),
])
def test_lint_rejects_unknown_wrong_unit_and_wrong_type_checks(
        metric, operator, threshold, unit, message):
    check = Check(id="bad", metric=metric, operator=operator, threshold=threshold, unit=unit,
                  category="execution", rationale="Reject criteria unsupported by the metric type.")
    errors, _ = lint(_contract([check]), known_metrics(Diagnostics()))
    assert any(message in error for error in errors)


def test_raw_field_extremes_cannot_be_reference_checks_but_declared_peak_quantities_can():
    case = CaseBundle.model_validate(bundle("generated_slab"))
    raw = Check(id="raw_peak", metric="fields.T.final_max", operator="between",
                threshold=[312.0, 313.0], unit="K", category="reference",
                rationale="This raw field extreme is not a declared engineering quantity.")
    bad = case.contract.model_copy(update={"checks": [*case.contract.checks, raw]})
    assert any("single-cell extreme" in error for error in lint(bad, known_metrics(case))[0])
    assert lint(case.contract, known_metrics(case)) == ([], [])


@pytest.mark.parametrize("change", ["proposed", "synthetic", "hash", "uncovered"])
def test_baseline_injection_never_grants_authority_provenance_or_objective_coverage(change):
    authored = _contract(authority="proposed" if change == "proposed" else "frozen")
    contract = inject_baseline(authored, BASELINE)
    if change == "uncovered":
        contract.objectives[0].check_ids = []
    evidence = _evidence(contract)
    if change == "synthetic":
        evidence.origin = "synthetic"
    elif change == "hash":
        evidence.contract_sha256 = "different-contract"
    result = assess(contract, evidence)
    assert result.verdict == Verdict.INCONCLUSIVE and not result.live_acceptance
    assert result.unresolved


def test_confirmation_required_assumptions_survive_serialization_and_baseline_injection():
    assumption = Assumption(parameter="ambient_temperature", value=300.0, unit="K",
                            source="needs_confirmation",
                            justification="The user must supply the actual ambient temperature.")
    data = bundle("convection")
    data["contract"]["assumptions"].append(assumption.model_dump(mode="json"))
    case = CaseBundle.model_validate_json(json.dumps(data))
    contract = inject_baseline(case.contract, BASELINE)
    assert contract.authority == "proposed"
    pending = [item for item in contract.assumptions if item.source == "needs_confirmation"]
    assert pending == [assumption]
    confirmation = Confirmation(parameter=assumption.parameter, decision="confirmed",
                                confirmed_by="test-user", note="Explicit test-only confirmation.")
    assert Confirmation.model_validate_json(confirmation.model_dump_json()) == confirmation
    # A separate confirmation record does not rewrite assumption provenance.
    assert assumption.source == "needs_confirmation"


@pytest.mark.parametrize("updates", [
    {"decision": "approved"}, {"decision": True}, {"confirmed_by": ""},
    {"confirmed_by": True}, {"parameter": ""}, {"automatic": True},
])
def test_user_confirmation_records_require_an_explicit_supported_decision(updates):
    record = {"parameter": "ambient_temperature", "decision": "confirmed", "confirmed_by": "user"}
    with pytest.raises(ValidationError):
        Confirmation.model_validate({**record, **updates})


@pytest.mark.parametrize(("path", "value"), [
    (("solver",), "analytic"), (("adapter",), "openfoam-foundation14"),
    (("script",), "solve.py"), (("problem", "velocity_m_s"), [1.0]),
    (("problem", "phase_change"), {"latent_heat": 1000.0}),
    (("problem", "contact_resistance"), 0.01),
    (("problem", "view_factors"), [[1.0]]),
    (("problem", "temperature_expression"), "300 + x"),
    (("problem", "materials", "solid", "conductivity_W_mK"), True),
    (("problem", "materials", "solid", "conductivity_W_mK"), "10 W/m/K"),
    (("problem", "materials", "solid", "conductivity_W_mK"), -1.0),
    (("problem", "materials", "solid", "conductivity_W_mK"), [10.0, 20.0]),
    (("problem", "materials", "solid", "coefficient_per_K"), 0.001),
    (("problem", "boundaries", "xmax", "temperature_K"), 0.0),
    (("problem", "boundaries", "xmax", "temperature_K"), math.inf),
    (("problem", "boundaries", "xmax", "ambient_K"), 300.0),
    (("problem", "boundaries", "xmax", "kind"), "enclosure_radiation"),
    (("problem", "mesh", "axes"), [[0.0, 0.1, 0.05]]),
    (("budget", "mpi_ranks"), 2), (("budget", "max_cells"), 1),
])
def test_unsupported_physics_executable_inputs_and_wrong_types_are_rejected(path, value):
    data = bundle("slab")
    target = data
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        CaseBundle.model_validate(data)


@pytest.mark.parametrize("target", ["quantity", "derived", "check", "objective"])
def test_duplicate_contract_and_output_names_are_rejected(target):
    data = bundle("slab")
    if target == "quantity":
        data["diagnostics"]["quantities"].append(deepcopy(data["diagnostics"]["quantities"][0]))
    elif target == "derived":
        data["diagnostics"]["derived"][0]["name"] = data["diagnostics"]["quantities"][0]["name"]
    else:
        key = "checks" if target == "check" else "objectives"
        data["contract"][key].append(deepcopy(data["contract"][key][0]))
    with pytest.raises(ValidationError):
        CaseBundle.model_validate(data)


@pytest.mark.parametrize("kind", _KINDS)
def test_examples_are_fresh_model_valid_fully_mapped_and_lint_without_warnings(kind):
    assert KINDS == _KINDS
    data = bundle(kind)
    before = deepcopy(data)
    case = CaseBundle.model_validate_json(json.dumps(data, allow_nan=False))
    assert case.contract.authority == "proposed"
    assert case.contract.regime == ("transient" if case.problem.time else "steady")
    assert inject_baseline(case.contract, BASELINE) is case.contract
    assert lint(case.contract, known_metrics(case)) == ([], [])
    checks = {check.id for check in case.contract.checks}
    mapped = {cid for objective in case.contract.objectives for cid in objective.check_ids}
    assert checks == mapped
    assert all(objective.check_ids for objective in case.contract.objectives)
    assert not any(objective.claim in {"physical_validation", "mesh_independence"}
                   for objective in case.contract.objectives)
    data["problem"]["materials"]["solid"]["conductivity_W_mK"] = 123.0
    data["contract"]["checks"][0]["rationale"] = "A changed rationale in this returned dictionary."
    assert bundle(kind) == before


@pytest.mark.parametrize("value", [None, 1, {}, []])
def test_example_kind_requires_a_string(value):
    with pytest.raises(TypeError, match="string"):
        bundle(value)


@pytest.mark.parametrize("value", ["", "SLAB", "unknown", "../slab", "analytic"])
def test_unknown_example_kinds_are_not_inferred(value):
    with pytest.raises(ValueError, match="unknown thermal example"):
        bundle(value)


@pytest.mark.parametrize(("kind", "references"), [
    ("slab", {"mean": 350.0, "cold_power": 100.0}),
    ("generated_slab", {"mean": 308.3333333333333, "max": 312.5, "cold_power": 50.0}),
    ("multilayer", {"mean": 370.45454545454544, "interface": 390.90909090909093,
                     "cold_power": 18.181818181818183}),
    ("convection", {"mean": 375.0, "surface": 350.0, "cold_power": 50.0}),
])
def test_steady_reference_values_are_honest_independent_engineering_scalars(kind, references):
    case = CaseBundle.model_validate(bundle(kind))
    assert "Incropera" in case.contract.reference
    definitions = {derived.name: derived for derived in case.diagnostics.derived}
    for name, expected in references.items():
        derived = definitions[f"{name}_error_pct"]
        assert derived.op == "abs_rel_error_pct" and derived.a == f"quantity.{name}"
        assert derived.reference == pytest.approx(expected, rel=1e-13)
        assert derived.unit == "%"
        quantity = next(q for q in case.diagnostics.quantities if q.name == name)
        assert derived.reference_unit == quantity.unit


def test_transient_reference_uses_temperature_excess_and_exact_volume_mean():
    case = CaseBundle.model_validate(bundle("transient"))
    assert len(case.problem.mesh.axes[0]) == 21
    assert case.problem.time.step_s == 0.1 and case.problem.time.end_time_s == 1.0
    assert case.problem.time.initial_temperature_K[10] == pytest.approx(310.0)
    material = case.problem.materials["solid"]
    alpha = material.conductivity_W_mK / (material.density_kg_m3 * material.heat_capacity_J_kgK)
    assert alpha == pytest.approx(1e-5)
    decay = math.exp(-alpha * math.pi**2 / 0.1**2)
    expected = {"center": 10.0 * decay, "mean": 20.0 / math.pi * decay}
    definitions = {derived.name: derived for derived in case.diagnostics.derived}
    for name, reference in expected.items():
        excess = definitions[f"{name}_excess"]
        error = definitions[f"{name}_excess_error_pct"]
        assert excess.op == "difference" and excess.b == "quantity.reservoir" and excess.unit == "K"
        assert error.a == f"derived.{name}_excess" and error.reference == pytest.approx(reference)
        assert error.reference_unit == "K" and error.unit == "%"
        check = next(c for c in case.contract.checks if c.metric == f"derived.{error.name}")
        assert check.threshold == 2.0
    assert "Carslaw" in case.contract.reference


def test_radiation_screen_has_no_manufactured_root_reference_or_validation_claim():
    case = CaseBundle.model_validate(bundle("radiation"))
    assert not case.diagnostics.derived
    assert not any(check.category in {"reference", "validation"} for check in case.contract.checks)
    assert {q.kind for q in case.diagnostics.quantities} == {
        "temperature_mean", "boundary_temperature", "heat_rate_out"}
    assert "No scalar root is solved" in case.contract.reference


def test_independent_energy_predicate_uses_declared_tolerance_not_algebraic_closure():
    solver = pytest.importorskip("discovery_thermal.thermal.solver")
    data = bundle("generated_slab")
    data["diagnostics"]["energy_tolerance"] = 0.01
    case = CaseBundle.model_validate(data)
    before = sha256_json(case)
    result = solver.solve(case)
    assert result["solver_invoked"] and not result["errors"]
    metrics = result["metrics"]
    assert metrics["energy.max_imbalance_relative"]["value"] == pytest.approx(1.0 / 80.0)
    assert metrics["energy.algebraic_imbalance_relative"]["value"] < 1e-9
    assert metrics["energy.balance_ok"]["value"] is False
    assert sha256_json(case) == before
    energy = next(check for check in BASELINE if check.id == "baseline_energy")
    evidence = Evidence(run_id="development-tolerance", origin="synthetic", solver_invoked=True,
                        contract_sha256=sha256_json(case.contract), case_sha256=before,
                        metrics=metrics)
    assert evaluate_check(energy, evidence).state == "FAIL"


@pytest.mark.parametrize("kind", _KINDS)
def test_example_native_catalogue_and_preregistered_numerical_checks(kind, monkeypatch):
    # Development numerics only.  Missing worker attestations remain UNKNOWN;
    # neither running on the host nor matching an analytic reference grants a
    # live sandbox/scientific acceptance certificate.
    solver = pytest.importorskip("discovery_thermal.thermal.solver")
    native = solver.native_solve
    calls = []

    def counted(*args, **kwargs):
        calls.append(args[0].shape)
        return native(*args, **kwargs)

    monkeypatch.setattr(solver, "native_solve", counted)
    case = CaseBundle.model_validate(bundle(kind))
    result = solver.solve(case)
    assert calls and result["solver_invoked"] and not result["errors"]
    json.dumps(result, allow_nan=False)
    metrics = {name: Metric.model_validate(value) for name, value in result["metrics"].items()}
    metrics.update(compute(case.diagnostics.derived, metrics))
    known = known_metrics(case)
    assert set(metrics) == set(known) - _WORKER_METRICS
    for name, metric in metrics.items():
        assert metric.status == "measured", (name, metric)
        assert known[name] == (B if type(metric.value) is bool else N, metric.unit)
    evidence = Evidence(run_id="development-example", origin="synthetic", solver_invoked=True,
                        contract_sha256=sha256_json(case.contract), case_sha256=sha256_json(case),
                        metrics=metrics)
    for check in case.contract.checks:
        evaluated = evaluate_check(check, evidence)
        expected = "UNKNOWN" if check.metric in _WORKER_METRICS else "PASS"
        assert evaluated.state == expected, evaluated
    assessment = assess(case.contract, evidence)
    assert assessment.verdict == Verdict.INCONCLUSIVE and not assessment.live_acceptance