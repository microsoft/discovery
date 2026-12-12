"""Development-only native FEM regressions, not a production host execution route.

Every successful numerical test calls the actual scikit-fem sparse solver.
Closed-form fields and scalar series-resistance roots are references *only*;
the adapter must assemble and solve the finite-element system independently.
"""

from __future__ import annotations

from copy import deepcopy
import json
import math
import time

import numpy as np
import pytest
from scipy.optimize import brentq

from discovery_thermal.thermal.mesh import build, locate_point
from discovery_thermal.thermal.models import CaseBundle, Problem
from discovery_thermal.thermal import solver as solver_module
from discovery_thermal.thermal.solver import STEFAN_BOLTZMANN, solve


def _material(k=2.0, *, source=0.0, density=1.0, capacity=1.0, **extra):
    return {"conductivity_W_mK": k, "density_kg_m3": density,
            "heat_capacity_J_kgK": capacity, "heat_source_W_m3": source, **extra}


def _problem(d=1, n=16, *, length=1.0, k=2.0, area=0.3, source=0.0):
    axes = [np.linspace(0.0, length, n + 1).tolist()]
    if d >= 2:
        axes.append([0.0, 0.25, 0.5])
    if d == 3:
        axes.append([0.0, 0.15, 0.3])
    boundaries = {letter + side: {"kind": "insulated"}
                  for letter in "xyz"[:d] for side in ("min", "max")}
    boundaries.update({"xmin": {"kind": "temperature", "temperature_K": 400.0},
                       "xmax": {"kind": "temperature", "temperature_K": 300.0}})
    problem = {"mesh": {"axes": axes}, "materials": {"solid": _material(k, source=source)},
               "default_material": "solid", "boundaries": boundaries}
    if d == 1:
        problem["cross_section_m2"] = area
    elif d == 2:
        problem["thickness_m"] = 0.2
    return problem


def _bundle(problem, quantities=None, **diagnostics):
    return CaseBundle.model_validate({
        "name": "native-numerics", "problem": problem,
        "diagnostics": {"quantities": quantities or [], **diagnostics},
        "contract": {"id": "development-reference", "title": "Native numerical regression",
                     "requested_prompt": "Compare actual FEM output with independent reference values.",
                     "regime": "transient" if problem.get("time") else "steady",
                     "objectives": [{"id": "numerics", "description": "Native execution health",
                                     "check_ids": ["completed"]}],
                     "checks": [{"id": "completed", "metric": "execution.completed", "operator": "true",
                                 "category": "execution", "rationale": "Require an actual completed numerical solve."}]},
    })


def _value(result, name):
    metric = result["metrics"][name]
    assert metric["status"] == "measured", (name, metric, result["errors"])
    return metric["value"]


def _success(result):
    assert result["errors"] == []
    assert result["solver_invoked"] is True
    for metric in ("mesh.valid", "execution.completed", "execution.solver_ok", "fields.T.finite",
                   "solver.converged", "time.target_reached"):
        assert _value(result, metric) is True, metric
    json.dumps(result, allow_nan=False)


def _explicit(points, cells, boundaries):
    d = len(points[0])
    problem = {"mesh": {"kind": "simplex", "points": points, "cells": cells, "boundaries": boundaries},
               "materials": {"solid": _material()}, "default_material": "solid",
               "boundaries": {name: {"kind": "temperature", "temperature_K": 300.0} for name in boundaries}}
    if d == 1:
        problem["cross_section_m2"] = 1.0
    elif d == 2:
        problem["thickness_m"] = 1.0
    return problem


def test_native_linear_slab_metrics_and_quantities(monkeypatch, tmp_path):
    calls = []
    native = solver_module.native_solve

    def counted(*args, **kwargs):
        calls.append(args[0].shape)
        return native(*args, **kwargs)

    monkeypatch.setattr(solver_module, "native_solve", counted)
    problem = _problem(n=20, length=2.0, k=4.0)
    quantities = [{"name": name, "kind": kind} for name, kind in (
        ("mean", "temperature_mean"), ("minimum", "temperature_min"), ("maximum", "temperature_max"),
        ("energy", "thermal_energy"))]
    quantities += [{"name": "midpoint", "kind": "probe", "point_m": [0.73]},
                   {"name": "right_temperature", "kind": "boundary_temperature", "boundary": "xmax"},
                   {"name": "right_power", "kind": "heat_rate_out", "boundary": "xmax"}]
    destination = tmp_path / "fresh-fields"
    result = solve(_bundle(problem, quantities), destination)
    _success(result)
    assert calls == [(19, 19)]
    points = np.asarray(result["fields"]["points"])
    np.testing.assert_allclose(result["fields"]["T"], 400.0 - 50.0 * points[:, 0], atol=2e-10)
    expected = {"quantity.mean": 350.0, "quantity.minimum": 300.0, "quantity.maximum": 400.0,
                "quantity.energy": 210.0, "quantity.midpoint": 363.5,
                "quantity.right_temperature": 300.0, "quantity.right_power": 60.0,
                "boundary.xmax.fourier_outward_W": 60.0, "boundary.xmin.fourier_outward_W": -60.0,
                "boundary.xmax.reaction_outward_W": 60.0,
                "energy.source_W": 0.0, "energy.storage_W": 0.0}
    for metric, value in expected.items():
        assert _value(result, metric) == pytest.approx(value, abs=2e-9)
    for metric in ("solver.residual", "energy.imbalance_relative", "energy.algebraic_imbalance_relative"):
        assert _value(result, metric) < 1e-8
    required = {"mesh.valid", "mesh.cells", "mesh.nodes", "mesh.dimensions", "mesh.h_m",
                "execution.completed", "execution.solver_ok", "fields.T.finite", "fields.T.final_min",
                "fields.T.final_max", "solver.converged", "solver.residual", "time.final_s",
                "time.target_reached", "energy.imbalance_relative", "energy.algebraic_imbalance_relative",
                "energy.source_W", "energy.outward_W", "energy.storage_W", "energy.max_imbalance_relative"}
    assert required <= result["metrics"].keys()
    assert _value(result, "mesh.cells") == 20
    assert _value(result, "mesh.nodes") == 21
    assert _value(result, "mesh.dimensions") == 1
    assert _value(result, "mesh.h_m") == pytest.approx(0.1)
    assert result["metrics"]["quantity.energy"]["unit"] == "J"
    assert result["metrics"]["quantity.right_power"]["unit"] == "W"
    assert result["metrics"]["quantity.midpoint"]["unit"] == "K"
    assert "reaction" in result["metrics"]["quantity.right_power"]["source"].lower()
    assert "Fourier" in result["metrics"]["energy.outward_W"]["source"]
    assert json.loads((destination / "fields.json").read_text(encoding="utf-8"))["T"] == result["fields"]["T"]
    assert json.loads((destination / "history.json").read_text(encoding="utf-8")) == result["history"]
    before = (destination / "fields.json").read_bytes()
    refused = solve(_bundle(problem), destination)
    assert refused["errors"] and not refused["solver_invoked"]
    assert not _value(refused, "execution.completed")
    assert (destination / "fields.json").read_bytes() == before


def test_source_parabola_has_converging_not_fictitiously_exact_boundary_flux():
    errors = []
    for n in (8, 16, 32, 64):
        problem = _problem(n=n, k=2.0, area=0.5, source=100.0)
        problem["boundaries"]["xmin"]["temperature_K"] = 300.0
        result = solve(_bundle(problem))
        _success(result)
        x = np.asarray(result["fields"]["points"])[:, 0]
        np.testing.assert_allclose(result["fields"]["T"], 300.0 + 25.0 * x * (1.0 - x), atol=2e-9)
        assert _value(result, "energy.source_W") == pytest.approx(50.0)
        assert _value(result, "energy.outward_W") == pytest.approx(50.0 * (1.0 - 1.0 / n), abs=2e-8)
        assert _value(result, "boundary.xmax.reaction_outward_W") == pytest.approx(25.0, abs=2e-8)
        assert _value(result, "boundary.xmax.fourier_outward_W") == pytest.approx(25.0 * (1.0 - 1.0 / n), abs=2e-8)
        independent = _value(result, "energy.imbalance_relative")
        assert independent == pytest.approx(1.0 / n, abs=2e-9)
        assert _value(result, "energy.algebraic_imbalance_relative") < 1e-9
        assert _value(result, "energy.balance_ok") == (n == 64)
        errors.append(independent)
    np.testing.assert_allclose(np.asarray(errors[:-1]) / errors[1:], 2.0, atol=1e-6)


def test_fitted_multilayer_series_resistance():
    problem = _problem(n=20, area=0.2, k=1.0)
    problem["materials"]["other"] = _material(4.0)
    problem["regions"] = [
        {"name": "first", "material": "solid", "lower_m": [0.0], "upper_m": [0.5]},
        {"name": "second", "material": "other", "lower_m": [0.5], "upper_m": [1.0]},
    ]
    data = build(Problem.model_validate(problem))
    assert data.material_per_element.tolist() == ["solid"] * 10 + ["other"] * 10
    result = solve(_bundle(problem))
    _success(result)
    power = 100.0 / (0.5 / (1.0 * 0.2) + 0.5 / (4.0 * 0.2))
    x = np.asarray(result["fields"]["points"])[:, 0]
    reference = np.where(x <= 0.5, 400.0 - power * x / 0.2,
                         400.0 - power * (0.5 / 0.2 + (x - 0.5) / 0.8))
    np.testing.assert_allclose(result["fields"]["T"], reference, atol=3e-9)
    assert _value(result, "boundary.xmax.fourier_outward_W") == pytest.approx(power, abs=3e-9)
    assert _value(result, "energy.imbalance_relative") < 1e-8


def test_explicit_orientation_and_element_material_order_are_preserved():
    problem = _explicit([[0.0], [0.5], [1.0]], [[1, 0], [2, 1]], {"left": [[0]], "right": [[2]]})
    problem["materials"]["other"] = _material(8.0)
    problem["cell_materials"] = ["solid", "other"]
    problem["boundaries"]["left"]["temperature_K"] = 400.0
    result = solve(_bundle(problem))
    _success(result)
    assert result["fields"]["points"] == [[0.0], [0.5], [1.0]]
    assert result["fields"]["cell_materials"] == ["solid", "other"]
    assert _value(result, "boundary.right.fourier_outward_W") == pytest.approx(100 / (0.5 / 2 + 0.5 / 8), abs=2e-8)


@pytest.mark.parametrize("d", [2, 3])
def test_multidimensional_diagonal_anisotropic_slab(d):
    problem = _problem(d=d, n=5, k=[2.0, 4.0, 8.0][:d])
    result = solve(_bundle(problem, [{"name": "interior", "kind": "probe", "point_m": [0.37, 0.2, 0.1][:d]}]))
    _success(result)
    points = np.asarray(result["fields"]["points"])
    np.testing.assert_allclose(result["fields"]["T"], 400.0 - 100.0 * points[:, 0], atol=2e-8)
    area = 0.5 * (0.2 if d == 2 else 0.3)
    assert _value(result, "boundary.xmax.fourier_outward_W") == pytest.approx(200.0 * area, abs=2e-8)
    assert _value(result, "quantity.interior") == pytest.approx(363.0, abs=2e-8)
    assert _value(result, "mesh.cells") == 5 * 2 ** (d - 1) * math.factorial(d)
    assert _value(result, "energy.imbalance_relative") < 1e-7
    for boundary in ("ymin", "ymax", "zmin", "zmax")[:2 * (d - 1)]:
        assert abs(_value(result, f"boundary.{boundary}.fourier_outward_W")) < 2e-8


@pytest.mark.parametrize("d", [2, 3])
def test_explicit_multidimensional_simplex_arrays(d):
    problem = _problem(d=d, n=2)
    seed = build(Problem.model_validate(problem))
    problem["mesh"] = {"kind": "simplex", "points": seed.mesh.p.T.tolist(),
                       "cells": seed.mesh.t.T[:, ::-1].tolist(),
                       "boundaries": {name: seed.mesh.facets[:, facets].T.tolist()
                                      for name, facets in seed.boundary_facets.items()}}
    result = solve(_bundle(problem))
    _success(result)
    np.testing.assert_allclose(result["fields"]["T"],
                               400 - 100 * np.asarray(result["fields"]["points"])[:, 0], atol=2e-8)


def test_robin_boundary_series_resistance():
    problem = _problem(n=16, k=2.0)
    problem["boundaries"]["xmax"] = {"kind": "convection", "h_W_m2K": 5.0, "ambient_K": 300.0}
    result = solve(_bundle(problem, [{"name": "cooling", "kind": "heat_rate_out", "boundary": "xmax"}]))
    _success(result)
    power = 100.0 / (1.0 / (2.0 * 0.3) + 1.0 / (5.0 * 0.3))
    for name in ("boundary.xmax.law_outward_W", "boundary.xmax.fourier_outward_W", "quantity.cooling"):
        assert _value(result, name) == pytest.approx(power, abs=2e-8)
    assert _value(result, "boundary.xmax.temperature_K") == pytest.approx(300.0 + power / 1.5, abs=2e-8)
    assert "law" in result["metrics"]["quantity.cooling"]["source"]


@pytest.mark.parametrize("with_convection", [False, True])
def test_gray_reservoir_radiation_against_independent_scalar_root(with_convection):
    hot, reservoir, emissivity = 600.0, 300.0, 0.8
    problem = _problem(n=12, length=0.2, k=2.0, area=0.4)
    problem["boundaries"]["xmin"]["temperature_K"] = hot
    boundary = {"kind": "radiation", "emissivity": emissivity, "radiation_temperature_K": reservoir}
    h, ambient = (3.0, 320.0) if with_convection else (0.0, 300.0)
    if with_convection:
        boundary.update(kind="convection_radiation", h_W_m2K=h, ambient_K=ambient)
    problem["boundaries"]["xmax"] = boundary
    reference = brentq(lambda temperature: 10.0 * (hot - temperature)
                      - emissivity * STEFAN_BOLTZMANN * (temperature**4 - reservoir**4)
                      - h * (temperature - ambient), reservoir, hot, xtol=1e-12)
    result = solve(_bundle(problem))
    _success(result)
    assert _value(result, "boundary.xmax.temperature_K") == pytest.approx(reference, abs=3e-7)
    power = 0.4 * 10 * (hot - reference)
    assert _value(result, "boundary.xmax.law_outward_W") == pytest.approx(power, rel=3e-9)
    assert _value(result, "boundary.xmax.fourier_outward_W") == pytest.approx(power, rel=3e-9)
    assert _value(result, "solver.residual") < 2e-10
    assert result["history"][-1]["iterations"] > 1


def test_temperature_dependent_conductivity_uses_quadrature_picard():
    problem = _problem(n=32, k=2.0, area=0.4)
    problem["boundaries"]["xmin"]["temperature_K"] = 500.0
    beta = 0.002
    problem["materials"]["solid"].update(coefficient_per_K=beta, reference_K=300.0,
                                           valid_temperature_K=[250.0, 600.0])
    result = solve(_bundle(problem))
    _success(result)
    x = np.asarray(result["fields"]["points"])[:, 0]
    transformed = (200.0 + beta * 200.0**2 / 2) * (1 - x)
    reference = 300.0 + (np.sqrt(1 + 2 * beta * transformed) - 1) / beta
    np.testing.assert_allclose(result["fields"]["T"], reference, atol=3e-7)
    expected = 0.4 * 2.0 * (200 + beta * 200**2 / 2)
    assert _value(result, "boundary.xmax.reaction_outward_W") == pytest.approx(expected, rel=3e-9)
    assert _value(result, "energy.algebraic_imbalance_relative") < 1e-8


def test_material_heat_sources_integrate_per_element():
    problem = _problem(n=20, k=2.0, area=0.5, source=10.0)
    problem["materials"]["other"] = _material(2.0, source=30.0)
    problem["regions"] = [{"name": "right", "material": "other", "lower_m": [0.5], "upper_m": [1.0]}]
    problem["boundaries"]["xmin"]["temperature_K"] = 300.0
    result = solve(_bundle(problem))
    _success(result)
    assert _value(result, "energy.source_W") == pytest.approx(10.0, abs=1e-10)
    assert _value(result, "energy.boundary_law_and_reaction_W") == pytest.approx(10.0, abs=1e-8)
    assert 0 < _value(result, "energy.imbalance_relative") < 0.1


def test_prescribed_outward_flux_and_its_sign():
    problem = _problem(n=12, area=0.2, k=2.0)
    problem["boundaries"]["xmax"] = {"kind": "heat_flux", "outward_flux_W_m2": 50.0}
    result = solve(_bundle(problem))
    _success(result)
    assert _value(result, "fields.T.final_min") == pytest.approx(375.0, abs=2e-8)
    assert _value(result, "boundary.xmax.fourier_outward_W") == pytest.approx(10.0, abs=2e-8)
    assert _value(result, "boundary.xmax.law_outward_W") == pytest.approx(10.0, abs=2e-8)
    assert _value(result, "boundary.xmin.reaction_outward_W") == pytest.approx(-10.0, abs=2e-8)


def _sine_problem(n, dt, end):
    problem = _problem(n=n, k=1.0, area=0.03)
    problem["materials"]["solid"] = _material(1.0, density=2.0, capacity=3.0)
    problem["boundaries"]["xmin"]["temperature_K"] = 300.0
    x = np.asarray(problem["mesh"]["axes"][0])
    problem["time"] = {"end_time_s": end, "step_s": dt,
                       "initial_temperature_K": (300 + 10 * np.sin(np.pi * x)).tolist()}
    return problem


def test_backward_euler_uses_consistent_not_lumped_capacity():
    n, dt = 12, 0.03
    result = solve(_bundle(_sine_problem(n, dt, dt)))
    _success(result)
    theta, h = np.pi / n, 1.0 / n
    eigenvalue = 6 * (1 - math.cos(theta)) / (6.0 * h**2 * (2 + math.cos(theta)))
    x = np.asarray(result["fields"]["points"])[:, 0]
    reference = 300 + 10 * np.sin(np.pi * x) / (1 + dt * eigenvalue)
    np.testing.assert_allclose(result["fields"]["T"], reference, atol=2e-9)


def test_time_step_much_larger_than_horizon_still_performs_one_shortened_step():
    result = solve(_bundle(_sine_problem(12, 1e12, 0.1)))
    _success(result)
    assert len(result["history"]) == 1
    assert result["history"][0]["dt_s"] == 0.1
    assert _value(result, "time.final_s") == 0.1


def test_backward_euler_temporal_refinement_against_sine_transient():
    errors = []
    for dt in (0.05, 0.025, 0.0125):
        result = solve(_bundle(_sine_problem(100, dt, 0.15)))
        _success(result)
        x = np.asarray(result["fields"]["points"])[:, 0]
        reference = 300 + 10 * np.sin(np.pi * x) * np.exp(-np.pi**2 * 0.15 / 6.0)
        errors.append(float(np.max(np.abs(np.asarray(result["fields"]["T"]) - reference))))
        assert _value(result, "time.final_s") == pytest.approx(0.15)
    assert errors[0] > errors[1] > errors[2]
    assert 1.7 < errors[0] / errors[1] < 2.2
    assert 1.7 < errors[1] / errors[2] < 2.2


@pytest.mark.parametrize("d", [1, 2, 3])
def test_transient_storage_physical_volume_and_shortened_final_step(d):
    problem = _problem(d=d, n=4, k=1.0, area=0.07, source=4.0)
    problem["materials"]["solid"] = _material(1.0, density=2.0, capacity=5.0, source=4.0)
    problem["boundaries"] = {name: {"kind": "insulated"} for name in problem["boundaries"]}
    problem["time"] = {"end_time_s": 0.35, "step_s": 0.1, "initial_temperature_K": 300.0}
    result = solve(_bundle(problem, [{"name": "energy", "kind": "thermal_energy"}]))
    _success(result)
    volume = 0.07 if d == 1 else 0.1 if d == 2 else 0.15
    np.testing.assert_allclose(result["fields"]["T"], 300.14, atol=3e-9)
    assert result["history"][-1]["dt_s"] == pytest.approx(0.05)
    assert len(result["history"]) == 4
    assert _value(result, "time.final_s") == 0.35
    assert _value(result, "energy.source_W") == pytest.approx(4 * volume)
    assert _value(result, "energy.storage_W") == pytest.approx(4 * volume, abs=3e-8)
    assert _value(result, "quantity.energy") == pytest.approx(10 * volume * 300.14, abs=3e-8)
    assert _value(result, "energy.max_imbalance_relative") < 1e-7


def test_history_decimation_does_not_hide_stepwise_energy_maximum():
    problem = _sine_problem(20, 0.02, 0.2)
    full = solve(_bundle(problem, save_history_every=1))
    decimated = solve(_bundle(problem, save_history_every=4))
    _success(full)
    _success(decimated)
    assert len(decimated["history"]) == 3
    assert decimated["history"][-1]["time_s"] == 0.2
    maximum = max(row["energy"]["imbalance_relative"] for row in full["history"])
    assert _value(decimated, "energy.max_imbalance_relative") == pytest.approx(maximum, abs=1e-10)


def test_failed_nonlinear_iteration_cannot_report_success():
    problem = _problem(n=6, k=2.0, length=0.2)
    problem["boundaries"]["xmin"]["temperature_K"] = 600.0
    problem["boundaries"]["xmax"] = {"kind": "radiation", "emissivity": 0.8, "radiation_temperature_K": 300.0}
    problem["solver"] = {"max_nonlinear_iterations": 1}
    result = solve(_bundle(problem))
    assert result["solver_invoked"] is True
    assert result["errors"] and "convergence" in result["errors"][0]
    for metric in ("execution.completed", "execution.solver_ok", "solver.converged", "time.target_reached"):
        assert _value(result, metric) is False
    assert result["history"][-1]["converged"] is False
    json.dumps(result, allow_nan=False)


def test_conductivity_validity_range_is_not_extrapolated():
    problem = _problem(n=8)
    problem["materials"]["solid"].update(coefficient_per_K=0.001, reference_K=300.0,
                                           valid_temperature_K=[310.0, 500.0])
    result = solve(_bundle(problem))
    assert result["errors"] and "valid_temperature_K" in result["errors"][0]
    assert not result["solver_invoked"]
    assert not _value(result, "execution.solver_ok")


def test_deadline_and_cell_budget_precede_allocation(monkeypatch):
    bundle = _bundle(_problem())
    expired = solve(bundle, deadline=time.monotonic() - 1.0)
    assert not expired["solver_invoked"]
    assert expired["errors"] and "deadline" in expired["errors"][0]

    def forbidden(*args, **kwargs):
        pytest.fail("over-budget mesh reached the allocation routine")

    monkeypatch.setattr(solver_module, "build", forbidden)
    invalid = bundle.model_copy(update={"budget": bundle.budget.model_copy(update={"max_cells": 1})})
    result = solve(invalid)
    assert not result["solver_invoked"]
    assert result["errors"] and "before allocation" in result["errors"][0]


def test_probe_outside_domain_is_not_nearest_node_interpolation():
    result = solve(_bundle(_problem(), [{"name": "outside", "kind": "probe", "point_m": [1.0001]}]))
    assert result["errors"] and "outside" in result["errors"][0]
    assert not result["solver_invoked"]
    assert not _value(result, "execution.completed")


def test_probe_inside_bounding_box_but_outside_nonconvex_domain():
    problem = _explicit(
        [[0., 0.], [1., 0.], [2., 0.], [0., 1.], [1., 1.], [2., 1.], [0., 2.], [1., 2.]],
        [[0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4], [3, 4, 7], [3, 7, 6]],
        {"outer": [[0, 1], [1, 2], [2, 5], [5, 4], [4, 7], [7, 6], [6, 3], [3, 0]]})
    data = build(Problem.model_validate(problem))
    with pytest.raises(ValueError, match="outside"):
        locate_point(data, [1.5, 1.5])
    nodes, weights = locate_point(data, [0.25, 0.75])
    assert len(nodes) == 3
    assert weights.sum() == pytest.approx(1.0)
    np.testing.assert_allclose(weights @ data.mesh.p.T[nodes], [0.25, 0.75], atol=1e-12)


@pytest.mark.parametrize("problem,match", [
    (_explicit([[0., 0.], [1., 0.], [2., 0.]], [[0, 1, 2]], {"outer": [[0, 1], [1, 2], [2, 0]]}), "degenerate"),
    (_explicit([[0.], [0.5], [1.], [2.]], [[0, 1], [1, 2]], {"left": [[0]], "right": [[2]]}), "dangling"),
    (_explicit([[0.], [1.], [2.], [3.]], [[0, 1], [2, 3]], {"left": [[0]], "right": [[3]]}), "disconnected"),
    (_explicit([[0., 0.], [1., 0.], [0.5, 1.], [0.5, -1.], [0.5, 2.]],
               [[0, 1, 2], [1, 0, 3], [0, 1, 4]], {"outer": [[0, 2]]}), "nonmanifold"),
    (_explicit([[0., 0.], [1., 0.], [0., 1.], [0.2, 0.3]],
               [[0, 1, 2], [0, 1, 3]], {"outer": [[0, 2], [1, 2], [0, 3], [1, 3]]}), "overlapping"),
    (_explicit([[0.], [0.5], [1.]], [[0, 1], [1, 2]], {"left": [[0]], "right": [[2]], "bad": [[1]]}), "interior"),
    (_explicit([[0., 0.], [1., 0.], [0., 1.], [1., 1.]], [[0, 1, 2], [1, 3, 2]],
               {"outer": [[0, 1], [0, 2], [1, 3], [2, 3]], "bad": [[0, 3]]}), "outside"),
    (_explicit([[0.], [0.5], [1.]], [[0, 1], [1, 2]], {"left": [[0], [0]], "right": [[2]]}), "conflicting"),
    (_explicit([[0., 0.], [1., 0.], [0., 1.]], [[0, 1, 2]], {"outer": [[0, 1], [1, 2]]}), "uncovered"),
])
def test_invalid_meshes_are_rejected_before_native_heat_solve(problem, match):
    with pytest.raises(ValueError, match=match):
        build(Problem.model_validate(problem))
    result = solve(_bundle(problem))
    assert result["errors"] and match in result["errors"][0]
    assert not result["solver_invoked"]
    assert _value(result, "mesh.valid") is False


def test_boundary_tags_may_not_overlap_between_names():
    problem = _explicit([[0.], [1.]], [[0, 1]], {"left": [[0]], "right": [[1]], "also_left": [[0]]})
    with pytest.raises(ValueError, match="conflicting"):
        build(Problem.model_validate(problem))


def test_conflicting_dirichlet_values_at_shared_corner_are_rejected():
    problem = _problem(d=2, n=4)
    problem["boundaries"]["ymin"] = {"kind": "temperature", "temperature_K": 350.0}
    with pytest.raises(ValueError, match="conflicting prescribed temperatures"):
        build(Problem.model_validate(problem))


def test_overlapping_regions_and_unfitted_material_interfaces_are_rejected():
    problem = _problem(n=4)
    problem["materials"]["other"] = _material(3.0)
    problem["regions"] = [
        {"name": "a", "material": "solid", "lower_m": [0.0], "upper_m": [0.75]},
        {"name": "b", "material": "other", "lower_m": [0.5], "upper_m": [1.0]},
    ]
    with pytest.raises(ValueError, match="overlapping material regions"):
        build(Problem.model_validate(problem))
    unfitted = _explicit([[0.], [1.]], [[0, 1]], {"left": [[0]], "right": [[1]]})
    unfitted["regions"] = [{"name": "middle", "material": "solid", "lower_m": [0.25], "upper_m": [0.75]}]
    with pytest.raises(ValueError, match="crosses material interface"):
        build(Problem.model_validate(unfitted))
    outside = deepcopy(unfitted)
    outside["regions"][0].update(lower_m=[-0.25], upper_m=[0.5])
    with pytest.raises(ValueError, match="outside"):
        build(Problem.model_validate(outside))


def test_all_prescribed_single_element_still_calls_native_library(monkeypatch):
    calls = []
    native = solver_module.native_solve

    def counted(*args, **kwargs):
        calls.append(args[0].shape)
        return native(*args, **kwargs)

    monkeypatch.setattr(solver_module, "native_solve", counted)
    result = solve(_bundle(_problem(n=1)))
    _success(result)
    assert calls == [(0, 0)]
    assert _value(result, "boundary.xmax.fourier_outward_W") == pytest.approx(60.0)


def test_declared_energy_scale_controls_zero_source_normalization():
    problem = _problem(n=8, source=1e-6)
    problem["boundaries"]["xmin"]["temperature_K"] = 300.0
    result = solve(_bundle(problem, energy_scale_W=100.0))
    _success(result)
    imbalance = abs(_value(result, "energy.outward_W") - _value(result, "energy.source_W"))
    assert _value(result, "energy.imbalance_relative") == pytest.approx(imbalance / 100.0, abs=1e-14)


def test_finite_input_products_cannot_emit_infinite_json_evidence():
    problem = _problem(n=4)
    problem["materials"]["solid"].update(density_kg_m3=1e308, heat_capacity_J_kgK=1e308)
    result = solve(_bundle(problem))
    assert result["errors"] and "representable" in result["errors"][0]
    assert not result["solver_invoked"]
    assert not _value(result, "execution.completed")
    json.dumps(result, allow_nan=False)