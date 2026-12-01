"""Development-only native FEM edge regressions; never a host execution route.

Scalar roots are independent references, not substitutes for native assembly
and sparse solves.  These tests make no scientific acceptance decisions.
"""

from __future__ import annotations

import json

import numpy as np
import pytest
from discovery_thermal.thermal import solver
from discovery_thermal.thermal.mesh import build
from discovery_thermal.thermal.models import CaseBundle
from scipy.optimize import brentq


def _slab(d=1, n=2, *, length=1.0, k=2.0, area=0.4, source=0.0):
    problem = {
        "mesh": {"axes": [np.linspace(0.0, length, n + 1).tolist()]
                 + [[0.0, 0.5, 1.0] for _ in range(d - 1)]},
        "materials": {"solid": {"conductivity_W_mK": k, "density_kg_m3": 1.0,
                                "heat_capacity_J_kgK": 1.0, "heat_source_W_m3": source}},
        "default_material": "solid",
        "boundaries": {axis + side: {"kind": "insulated"}
                       for axis in "xyz"[:d] for side in ("min", "max")},
    }
    problem["boundaries"].update({
        "xmin": {"kind": "temperature", "temperature_K": 400.0},
        "xmax": {"kind": "temperature", "temperature_K": 300.0},
    })
    if d == 1:
        problem["cross_section_m2"] = area
    elif d == 2:
        problem["thickness_m"] = 0.2
    return problem


def _radiation(*, n=1, k=2.0, area=0.4):
    problem = _slab(n=n, length=0.2, k=k, area=area)
    problem["boundaries"]["xmin"]["temperature_K"] = 600.0
    problem["boundaries"]["xmax"] = {
        "kind": "radiation", "emissivity": 0.8, "radiation_temperature_K": 300.0,
    }
    return problem


def _bundle(problem, **diagnostics):
    return CaseBundle.model_validate({
        "name": "native-numerical-edges", "problem": problem, "diagnostics": diagnostics,
        "contract": {
            "id": "development-edges", "title": "Native numerical edge regression",
            "requested_prompt": "Exercise numerical edge cases without host acceptance decisions.",
            "regime": "transient" if problem.get("time") else "steady",
            "objectives": [{"id": "health", "description": "Native execution evidence",
                            "check_ids": ["completed"]}],
            "checks": [{"id": "completed", "metric": "execution.completed", "operator": "true",
                        "category": "execution", "rationale": "Require an actual native solve."}],
        },
    })


def _value(result, name):
    metric = result["metrics"][name]
    assert metric["status"] == "measured", (name, metric, result["errors"])
    return metric["value"]


def _completed(result):
    assert result["errors"] == []
    assert result["solver_invoked"] is True
    for name in ("execution.completed", "execution.solver_ok", "solver.converged",
                 "time.target_reached", "fields.T.finite"):
        assert _value(result, name) is True, name
    json.dumps(result, allow_nan=False)


def _endpoint_bundle(d, temperature):
    problem = _slab(d=d)
    problem["materials"]["solid"].update(
        coefficient_per_K=0.004, reference_K=500.0, valid_temperature_K=[300.0, 500.0])
    problem["boundaries"] = {
        name: {"kind": "temperature", "temperature_K": temperature}
        for name in problem["boundaries"]
    }
    return _bundle(problem)


def test_steady_radiation_starts_within_solid_range_not_reservoir_range(record_property):
    problem = _radiation(n=12, k=20.0)
    problem["materials"]["solid"].update(
        coefficient_per_K=0.001, reference_K=600.0, valid_temperature_K=[500.0, 650.0])
    bundle = _bundle(problem)
    frozen_input = bundle.model_dump_json()
    operator = solver._Operator(bundle, build(bundle.problem))
    initial = solver._initial_temperature(operator)
    np.testing.assert_array_equal(initial[operator.fixed], operator.prescribed)
    np.testing.assert_array_equal(initial[operator.free], 500.0)
    reference = brentq(
        lambda t: 100.0 * ((600.0 - t) - 0.0005 * (t - 600.0) ** 2)
        - 0.8 * solver.STEFAN_BOLTZMANN * (t**4 - 300.0**4), 500.0, 600.0, xtol=1e-12)
    result = solver.solve(bundle)
    _completed(result)
    assert 558.0 < reference < 559.0
    assert _value(result, "boundary.xmax.temperature_K") == pytest.approx(reference, abs=3e-7)
    assert _value(result, "fields.T.final_min") >= 500.0
    assert _value(result, "fields.T.final_max") == 600.0
    assert bundle.model_dump_json() == frozen_input
    record_property("reference_surface_K", reference)
    record_property("surface_K", _value(result, "boundary.xmax.temperature_K"))
    record_property("minimum_K", _value(result, "fields.T.final_min"))
    record_property("algebraic_max", _value(result, "energy.max_algebraic_imbalance_relative"))


def test_steady_initial_guess_uses_adjacent_intersections_not_a_global_range():
    problem = _slab(n=3)
    material = problem["materials"]["solid"]
    material["valid_temperature_K"] = [500.0, 550.0]
    problem["materials"]["middle"] = {**material, "valid_temperature_K": [550.0, 600.0]}
    problem["materials"]["right"] = {**material, "valid_temperature_K": [600.0, 650.0]}
    problem["cell_materials"] = ["solid", "middle", "right"]
    problem["boundaries"]["xmin"]["temperature_K"] = 500.0
    problem["boundaries"]["xmax"]["temperature_K"] = 650.0
    bundle = _bundle(problem)
    operator = solver._Operator(bundle, build(bundle.problem))
    assert max(operator.lower) > min(operator.upper)
    initial = solver._initial_temperature(operator)
    np.testing.assert_array_equal(initial, [500.0, 550.0, 600.0, 650.0])
    operator.validate(initial)


@pytest.mark.parametrize("transient", [False, True])
def test_incompatible_shared_node_ranges_fail_clearly_before_native_solve(transient):
    problem = _slab(n=2)
    material = problem["materials"]["solid"]
    material["valid_temperature_K"] = [500.0, 550.0]
    problem["materials"]["right"] = {
        **material, "valid_temperature_K": [550.0 + 1e-6, 650.0],
    }
    problem["cell_materials"] = ["solid", "right"]
    problem["boundaries"]["xmin"]["temperature_K"] = 525.0
    problem["boundaries"]["xmax"]["temperature_K"] = 600.0
    if transient:
        problem["time"] = {"initial_temperature_K": [525.0, 550.0, 600.0],
                           "end_time_s": 0.1, "step_s": 0.1}
    bundle = _bundle(problem)
    with pytest.raises(ValueError, match=r"incompatible.*valid_temperature_K.*shared node"):
        solver._Operator(bundle, build(bundle.problem))
    result = solver.solve(bundle)
    assert result["errors"] and "shared node" in result["errors"][0]
    assert result["solver_invoked"] is False
    assert _value(result, "execution.completed") is False


def test_transient_initial_data_is_not_bounded_or_overwritten_by_dirichlet_values():
    problem = _slab()
    problem["materials"]["solid"]["valid_temperature_K"] = [500.0, 650.0]
    problem["boundaries"]["xmin"]["temperature_K"] = 600.0
    problem["boundaries"]["xmax"]["temperature_K"] = 600.0
    problem["time"] = {"initial_temperature_K": [525.0, 550.0, 575.0],
                       "end_time_s": 0.1, "step_s": 0.1}
    bundle = _bundle(problem)
    operator = solver._Operator(bundle, build(bundle.problem))
    np.testing.assert_array_equal(solver._initial_temperature(operator), [525.0, 550.0, 575.0])
    _completed(solver.solve(bundle))


@pytest.mark.parametrize("temperature", [500.0 - 1e-6, 650.0 + 1e-6])
def test_invalid_transient_initial_data_is_rejected_not_bounded(temperature):
    problem = _slab()
    problem["materials"]["solid"]["valid_temperature_K"] = [500.0, 650.0]
    problem["boundaries"]["xmin"]["temperature_K"] = 600.0
    problem["boundaries"]["xmax"]["temperature_K"] = 600.0
    problem["time"] = {"initial_temperature_K": temperature, "end_time_s": 0.1, "step_s": 0.1}
    result = solver.solve(_bundle(problem))
    assert result["errors"] and "valid_temperature_K" in result["errors"][0]
    assert result["solver_invoked"] is False


@pytest.mark.parametrize("d", [2, 3])
@pytest.mark.parametrize("endpoint", [300.0, 500.0])
@pytest.mark.parametrize("one_ulp_outside", [False, True])
def test_constant_endpoint_field_completes_actual_native_solve(
        d, endpoint, one_ulp_outside, monkeypatch, record_property):
    temperature = (float(np.nextafter(endpoint, -np.inf if endpoint == 300.0 else np.inf))
                   if one_ulp_outside else endpoint)
    bundle = _endpoint_bundle(d, temperature)
    data = build(bundle.problem)
    calls = []
    native = solver.native_solve

    def counted(matrix, rhs, *args, **kwargs):
        calls.append(matrix.shape)
        return native(matrix, rhs, *args, **kwargs)

    monkeypatch.setattr(solver, "native_solve", counted)
    result = solver.solve(bundle)
    _completed(result)
    assert calls == [(1, 1)]
    nodal = np.asarray(result["fields"]["T"])
    for node, prescribed in data.dirichlet_values.items():
        assert nodal[node] == prescribed == temperature
    np.testing.assert_allclose(nodal, temperature, rtol=0.0, atol=4e-12)
    assert _value(result, "energy.algebraic_balance_ok") is True
    record_property("dimension", d)
    record_property("endpoint_K", endpoint)
    record_property("prescribed_K", temperature)
    record_property("minimum_K", float(nodal.min()))
    record_property("maximum_K", float(nodal.max()))


@pytest.mark.parametrize("d", [2, 3])
@pytest.mark.parametrize("endpoint", [300.0, 500.0])
def test_endpoint_operator_volume_facets_and_properties_are_not_clipped(
    d, endpoint, record_property):
    bundle = _endpoint_bundle(d, endpoint)
    operator = solver._Operator(bundle, build(bundle.problem))
    temperature = np.full(operator.basis.N, endpoint)
    original = temperature.tobytes()
    samples = [np.asarray(operator.basis.interpolate(temperature))]
    evaluation = operator.evaluate(temperature, None, None)
    energy, boundaries = operator.energy(temperature, evaluation)
    for surface in operator.surface.values():
        values = np.asarray(surface.interpolate(temperature))
        samples.append(values)
        operator.conductivity(values, surface.tind)
    assert temperature.tobytes() == original
    assert all(np.isfinite(value) for value in energy.values())
    assert len(boundaries) == 2 * d
    outside = float(np.nextafter(endpoint, -np.inf if endpoint == 300.0 else np.inf))
    values = np.full_like(operator.basis.dx, outside)
    original_values = values.tobytes()
    conductivity = operator.conductivity(values)
    expected = operator.k0[:, :, None] * (
        1.0 + operator.coefficient[:, None] * (values - operator.reference[:, None]))[None, :, :]
    np.testing.assert_array_equal(conductivity, expected)
    at_endpoint = operator.conductivity(np.full_like(values, endpoint))
    assert np.any(conductivity != at_endpoint), "roundoff allowance must not clip property inputs"
    assert values.tobytes() == original_values
    np.testing.assert_array_equal(operator.lower, 300.0)
    np.testing.assert_array_equal(operator.upper, 500.0)
    record_property("quadrature_minimum_K", min(float(values.min()) for values in samples))
    record_property("quadrature_maximum_K", max(float(values.max()) for values in samples))


@pytest.mark.parametrize("d", [2, 3])
@pytest.mark.parametrize("endpoint", [300.0, 500.0])
@pytest.mark.parametrize("location", ["nodal", "volume", "facet"])
def test_real_one_microkelvin_violation_is_rejected_at_every_validation_layer(
    d, endpoint, location):
    bundle = _endpoint_bundle(d, endpoint)
    operator = solver._Operator(bundle, build(bundle.problem))
    outside = endpoint + (-1e-6 if endpoint == 300.0 else 1e-6)
    if location == "nodal":
        values = np.full(operator.basis.N, outside)
        arguments = (values,)
        check = operator.validate
    elif location == "volume":
        values = np.full_like(operator.basis.dx, outside)
        arguments = (values,)
        check = operator.conductivity
    else:
        surface = next(iter(operator.surface.values()))
        values = np.full_like(surface.dx, outside)
        arguments = (values, surface.tind)
        check = operator.conductivity
    original = values.tobytes()
    with pytest.raises(ValueError, match="valid"):
        check(*arguments)
    assert values.tobytes() == original


@pytest.mark.parametrize("d", [1, 2, 3])
@pytest.mark.parametrize("endpoint", [300.0, 500.0])
def test_real_prescribed_range_violation_is_not_clipped_into_a_solution(d, endpoint):
    temperature = endpoint + (-1e-6 if endpoint == 300.0 else 1e-6)
    bundle = _endpoint_bundle(d, temperature)
    operator = solver._Operator(bundle, build(bundle.problem))
    np.testing.assert_array_equal(operator.prescribed, temperature)
    result = solver.solve(bundle)
    assert result["errors"] and "valid_temperature_K" in result["errors"][0]
    assert result["solver_invoked"] is False
    assert _value(result, "execution.completed") is False
    assert _value(result, "energy.algebraic_balance_ok") is False
    assert result["metrics"]["energy.max_algebraic_imbalance_relative"]["status"] == "missing"


def test_out_of_range_native_candidate_is_backtracked_not_clipped():
    problem = _slab(n=1)
    problem["materials"]["solid"]["valid_temperature_K"] = [500.0, 650.0]
    problem["boundaries"]["xmin"]["temperature_K"] = 600.0
    problem["boundaries"]["xmax"] = {"kind": "heat_flux", "outward_flux_W_m2": 300.0}
    problem["solver"] = {"max_nonlinear_iterations": 1}
    result = solver.solve(_bundle(problem))
    assert result["solver_invoked"] is True
    assert result["errors"] and "convergence" in result["errors"][0]
    # Native candidate is 450 K: rejection then half-relaxation gives 525 K,
    # whereas clipping that candidate to the physical bound would give 500 K.
    np.testing.assert_allclose(result["fields"]["T"], [600.0, 525.0], rtol=0.0, atol=1e-10)
    assert _value(result, "solver.converged") is False


def test_base_energy_evidence_is_false_or_missing_before_any_attempt():
    result = solver._base_result()
    for name in ("energy.balance_ok", "energy.algebraic_balance_ok"):
        assert _value(result, name) is False
    for name in ("energy.max_imbalance_relative", "energy.max_algebraic_imbalance_relative"):
        assert result["metrics"][name]["value"] is None
        assert result["metrics"][name]["status"] == "missing"


def test_loose_native_radiation_convergence_cannot_hide_algebraic_imbalance(record_property):
    problem = _radiation()
    problem["solver"] = {"absolute_tolerance_W": 20.0, "max_nonlinear_iterations": 1}
    bundle = _bundle(problem)
    assert bundle.diagnostics.algebraic_energy_tolerance == 1e-8
    result = solver.solve(bundle)
    _completed(result)
    assert result["history"][-1]["iterations"] == 1
    assert 0.9 < _value(result, "solver.residual_W") < 20.0
    assert _value(result, "energy.max_imbalance_relative") < 1e-10
    assert _value(result, "energy.balance_ok") is True
    algebraic = _value(result, "energy.max_algebraic_imbalance_relative")
    assert algebraic > bundle.diagnostics.algebraic_energy_tolerance
    assert algebraic == _value(result, "energy.algebraic_imbalance_relative")
    assert _value(result, "energy.algebraic_balance_ok") is False
    assert "verdict" not in result
    for name in ("solver.residual_W", "energy.max_imbalance_relative",
                 "energy.max_algebraic_imbalance_relative", "energy.balance_ok",
                 "energy.algebraic_balance_ok"):
        record_property(name, _value(result, name))


@pytest.mark.parametrize("tolerance, expected", [(1e-6, False), (1e-3, True)])
def test_algebraic_balance_uses_declared_tolerance_not_solver_or_independent_tolerance(
        tolerance, expected, record_property):
    problem = _radiation(area=1e-5)
    problem["solver"] = {"absolute_tolerance_W": 20.0, "max_nonlinear_iterations": 1}
    result = solver.solve(_bundle(problem, algebraic_energy_tolerance=tolerance))
    _completed(result)
    algebraic = _value(result, "energy.max_algebraic_imbalance_relative")
    assert 1e-6 < algebraic < 1e-3
    assert _value(result, "energy.algebraic_balance_ok") is expected
    assert _value(result, "energy.balance_ok") is True
    record_property("declared_algebraic_tolerance", tolerance)
    record_property("algebraic_max", algebraic)


def test_independent_energy_failure_is_not_replaced_by_algebraic_success(record_property):
    problem = _slab(n=4, source=100.0)
    problem["boundaries"]["xmin"]["temperature_K"] = 300.0
    result = solver.solve(_bundle(problem))
    _completed(result)
    assert _value(result, "energy.max_imbalance_relative") == pytest.approx(0.25, abs=1e-10)
    assert _value(result, "energy.balance_ok") is False
    assert _value(result, "energy.max_algebraic_imbalance_relative") < 1e-8
    assert _value(result, "energy.algebraic_balance_ok") is True
    assert "independent" in result["metrics"]["energy.max_imbalance_relative"]["source"]
    assert "algebraic" in result["metrics"]["energy.max_algebraic_imbalance_relative"]["source"]
    record_property("independent_max", _value(result, "energy.max_imbalance_relative"))
    record_property("algebraic_max", _value(result, "energy.max_algebraic_imbalance_relative"))


def test_decimated_history_does_not_hide_either_attempted_energy_maximum(record_property):
    problem = _radiation()
    problem["solver"] = {"absolute_tolerance_W": 20.0}
    problem["time"] = {"initial_temperature_K": 450.0, "end_time_s": 0.2, "step_s": 0.02}
    full = solver.solve(_bundle(problem, algebraic_energy_tolerance=1e-3))
    decimated = solver.solve(_bundle(
        problem, algebraic_energy_tolerance=1e-3, save_history_every=4))
    _completed(full)
    _completed(decimated)
    assert [row["step"] for row in decimated["history"]] == [4, 8, 10]
    for key in ("imbalance_relative", "algebraic_imbalance_relative"):
        maximum = max(row["energy"][key] for row in full["history"])
        saved_maximum = max(row["energy"][key] for row in decimated["history"])
        assert maximum > saved_maximum
        metric = "energy.max_" + key
        assert _value(decimated, metric) == pytest.approx(maximum, abs=1e-12)
        assert _value(full, metric) == pytest.approx(maximum, abs=1e-12)
        record_property(metric, maximum)
        record_property("saved_history_max_" + key, saved_maximum)
    assert _value(decimated, "energy.algebraic_imbalance_relative") < 1e-3
    assert _value(decimated, "energy.algebraic_balance_ok") is False
    assert _value(decimated, "energy.balance_ok") is False
    np.testing.assert_array_equal(full["fields"]["T"], decimated["fields"]["T"])


def test_unconverged_attempt_still_contributes_algebraic_energy_evidence():
    problem = _radiation()
    problem["solver"] = {"max_nonlinear_iterations": 1}
    result = solver.solve(_bundle(problem))
    assert result["errors"] and "convergence" in result["errors"][0]
    assert result["solver_invoked"] is True
    assert _value(result, "execution.completed") is False
    assert len(result["history"]) == 1
    assert result["history"][0]["converged"] is False
    attempted = result["history"][0]["energy"]["algebraic_imbalance_relative"]
    assert attempted > 1e-8
    assert _value(result, "energy.max_algebraic_imbalance_relative") == attempted
    assert _value(result, "energy.algebraic_balance_ok") is False


def test_energy_diagnostics_keep_exclusive_native_artifact_output(tmp_path):
    problem = _radiation()
    problem["solver"] = {"absolute_tolerance_W": 20.0}
    bundle = _bundle(problem)
    destination = tmp_path / "exclusive-native-evidence"
    result = solver.solve(bundle, destination)
    _completed(result)
    assert _value(result, "energy.algebraic_balance_ok") is False
    before = {name: (destination / name).read_bytes() for name in ("fields.json", "history.json")}
    assert json.loads(before["fields.json"]) == result["fields"]
    assert json.loads(before["history.json"]) == result["history"]
    refused = solver.solve(bundle, destination)
    assert refused["errors"] and "already exists" in refused["errors"][0]
    assert refused["solver_invoked"] is False
    assert _value(refused, "execution.completed") is False
    assert _value(refused, "energy.algebraic_balance_ok") is False
    assert before == {name: (destination / name).read_bytes() for name in before}