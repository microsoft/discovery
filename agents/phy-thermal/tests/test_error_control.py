"""Generic manufactured-field/development FEM controls, not campaign evidence.

No container, installed runtime, operator configuration or scientific run store
is used. Analytic fields test the diagnostic algebra; explicitly called tiny
FEM solves test integration/step tracking, not production or physical validation.
"""

from __future__ import annotations

from copy import deepcopy
import json

import numpy as np
import pytest

from discovery_thermal.thermal.catalog import ERROR_METRICS, known_metrics
from discovery_thermal.thermal.error_control import ErrorIndicatorHistory, P1ResidualIndicators
from discovery_thermal.thermal.mesh import build
from discovery_thermal.thermal.models import CaseBundle
from discovery_thermal.thermal.solver import (
    STEFAN_BOLTZMANN, _Operator, _boundary_law, solve,
)


def case(d=1, n=4, *, k=2.0, source=0.0, area=1.0):
    data = {
        "name": "manufactured-error-control",
        "problem": {
            "mesh": {"axes": [np.linspace(0.0, 1.0, n + 1).tolist() for _ in range(d)]},
            "materials": {"solid": {"conductivity_W_mK": k, "density_kg_m3": 2.0,
                "heat_capacity_J_kgK": 3.0, "heat_source_W_m3": source}},
            "default_material": "solid",
            "boundaries": {letter + side: {"kind": "insulated"}
                for letter in "xyz"[:d] for side in ("min", "max")},
        },
        "contract": {"id": "diagnostic-development", "title": "Generic diagnostic regression",
            "requested_prompt": "Test equation-level residual diagnostics, not engineering results.",
            "regime": "steady", "objectives": [{"id": "measurement", "description": "Development measurement",
                "check_ids": ["completed"]}], "checks": [{"id": "completed", "metric": "execution.completed",
                "operator": "true", "category": "execution", "rationale": "Test numerical development completion."}]},
    }
    data["problem"]["boundaries"].update(xmin={"kind": "temperature", "temperature_K": 400.0},
        xmax={"kind": "heat_flux", "outward_flux_W_m2": 20.0})
    if d == 1:
        data["problem"]["cross_section_m2"] = area
    elif d == 2:
        data["problem"]["thickness_m"] = area
    return data


def indicators(data, field, previous=None, dt=None):
    bundle = CaseBundle.model_validate(data)
    mesh = build(bundle.problem)
    operator = _Operator(bundle, mesh)
    temperature = field(mesh.mesh.p.T)
    old = previous(mesh.mesh.p.T) if previous else None
    measured = P1ResidualIndicators(operator, _boundary_law, STEFAN_BOLTZMANN).measure(
        temperature, old, dt, step=1, time_s=dt or 0.0, converged=True)
    return bundle, mesh, measured


@pytest.mark.parametrize("d", [1, 2, 3])
@pytest.mark.parametrize("kind", ["heat_flux", "convection", "radiation", "convection_radiation"])
def test_affine_solution_matches_every_supported_natural_law(d, kind):
    data = case(d)
    boundary = {"kind": kind}
    if kind == "heat_flux":
        boundary["outward_flux_W_m2"] = 20.0
    elif kind == "convection":
        boundary.update(h_W_m2K=5.0, ambient_K=386.0)
    else:
        radiation = 20.0
        if kind == "convection_radiation":
            boundary.update(h_W_m2K=1.0, ambient_K=385.0)
            radiation -= 5.0
        boundary.update(emissivity=0.5,
            radiation_temperature_K=(390.0**4 - radiation / (0.5 * STEFAN_BOLTZMANN))**0.25)
    data["problem"]["boundaries"]["xmax"] = boundary
    bundle, _, measured = indicators(data, lambda p: 400 - 10 * p[:, 0])
    assert measured["totals"]["indicator_sq"] < 1e-17
    assert measured["totals"]["interior_jump_W"] < 1e-10
    assert measured["boundaries"]["xmin"]["flux_law_residual_available"] is False
    assert measured["boundaries"]["xmax"]["flux_law_residual_available"] is True
    assert all(known_metrics(bundle)[name] == signature for name, signature in ERROR_METRICS.items())


@pytest.mark.parametrize("d", [1, 2, 3])
def test_quadratic_nodal_field_has_residual_indicators_that_reduce_with_resolution(d):
    measurements = []
    for n in (3, 6):
        data = case(d, n, k=1.0, source=2.0)
        data["problem"]["boundaries"].update(xmin={"kind": "temperature", "temperature_K": 300.0},
            xmax={"kind": "temperature", "temperature_K": 300.0})
        _, _, measured = indicators(data, lambda p: 300 + p[:, 0] * (1 - p[:, 0]))
        measurements.append(measured)
        assert measured["totals"]["cell_residual_sq"] > 0
        assert measured["totals"]["interior_jump_sq"] > 0
    assert measurements[0]["totals"]["cell_residual_sq"] / measurements[1]["totals"]["cell_residual_sq"] == pytest.approx(4)
    assert measurements[1]["totals"]["interior_jump_sq"] < measurements[0]["totals"]["interior_jump_sq"]


@pytest.mark.parametrize("d", [1, 2, 3])
def test_fitted_conductivity_interface_checks_heat_flux_not_gradient_jump(d):
    data = case(d, n=2)
    data["problem"]["materials"]["other"] = {**data["problem"]["materials"]["solid"], "conductivity_W_mK": 8.0}
    data["problem"]["regions"] = [{"name": "right-material", "material": "other",
        "lower_m": [0.5, 0.0, 0.0][:d], "upper_m": [1.0] * d}]
    data["problem"]["boundaries"]["xmax"]["outward_flux_W_m2"] = 80.0
    _, _, measured = indicators(data, lambda p: np.where(p[:, 0] <= 0.5,
        400 - 40 * p[:, 0], 380 - 10 * (p[:, 0] - 0.5)))
    assert measured["totals"]["interior_jump_sq"] < 1e-18
    assert measured["totals"]["boundary_residual_sq"] < 1e-18


@pytest.mark.parametrize("d", [1, 2, 3])
def test_diagonal_conductivity_and_linear_temperature_law_have_correct_strong_residual(d):
    data = case(d, k=[2.0, 4.0, 8.0][:d], source=-0.018)
    data["problem"]["materials"]["solid"].update(coefficient_per_K=0.001, reference_K=300.0,
        valid_temperature_K=[250.0, 500.0])
    data["problem"]["boundaries"]["xmin"]["temperature_K"] = 350.0
    data["problem"]["boundaries"]["xmax"]["outward_flux_W_m2"] = -6.318
    _, _, measured = indicators(data, lambda p: 350 + 3 * p[:, 0])
    assert measured["totals"]["cell_residual_sq"] < 1e-17
    assert measured["totals"]["interior_jump_sq"] < 1e-17
    assert measured["totals"]["boundary_residual_sq"] < 1e-17


@pytest.mark.parametrize("d", [1, 2, 3])
def test_backward_euler_storage_is_included_in_cell_residual(d):
    data = case(d, source=6.0)
    data["contract"]["regime"] = "transient"
    data["problem"]["time"] = {"end_time_s": 0.1, "step_s": 0.1, "initial_temperature_K": 300.0}
    data["problem"]["boundaries"] = {name: {"kind": "insulated"} for name in data["problem"]["boundaries"]}
    _, _, measured = indicators(data, lambda p: np.full(len(p), 300.1),
        previous=lambda p: np.full(len(p), 300.0), dt=0.1)
    assert measured["totals"]["cell_residual_sq"] < 1e-18
    assert measured["totals"]["interior_jump_sq"] == 0


@pytest.mark.parametrize("d", [1, 2])
def test_cross_section_and_thickness_scale_indicators_physically(d):
    measurements = []
    for scale in (1.0, 2.0):
        data = case(d, source=3.0, area=scale)
        _, _, measured = indicators(data, lambda p: 400 - 7 * p[:, 0])
        measurements.append(measured["totals"])
    for key in ("indicator_sq", "cell_residual_sq", "boundary_residual_sq", "boundary_mismatch_W"):
        assert measurements[1][key] == pytest.approx(2 * measurements[0][key])


def test_localization_is_bounded_and_directional_interval_totals_are_consistent():
    _, _, measured = indicators(case(3, n=5, source=3.0), lambda p: 400 - 7 * p[:, 0])
    assert len(measured["largest_cells"]) == 64
    assert len(measured["largest_facets"]) <= 32
    assert len({row["element"] for row in measured["largest_cells"]}) == 64
    assert sum(measured["direction_indicator_sq_WK"]) == pytest.approx(measured["totals"]["indicator_sq"])
    for row in measured["axis_intervals"]:
        assert len(row["interval_indicator_sq_WK"]) == 5
        assert sum(row["interval_indicator_sq_WK"]) == pytest.approx(measured["direction_indicator_sq_WK"][row["axis"]])


def test_missing_attempted_step_never_reports_a_zero_or_partial_maximum():
    bundle, _, measured = indicators(case(), lambda p: 400 - 7 * p[:, 0])
    history = ErrorIndicatorHistory(bundle.problem)
    assert history.metrics()["error.max_indicator_sq"]["value"] is None
    history.begin_step()
    history.record(measured)
    assert history.report()["complete"] is True
    history.begin_step()
    assert history.report()["complete"] is False and history.report()["maxima"] is None
    assert history.metrics()["error.max_indicator_sq"]["status"] == "missing"
    assert history.metrics()["error.recorded_steps"]["value"] == 1
    assert history.metrics()["error.attempted_steps"]["value"] == 2


def test_development_solver_tracks_every_step_despite_history_decimation(tmp_path):
    data = case(n=12)
    data["contract"]["regime"] = "transient"
    data["problem"]["boundaries"]["xmin"]["temperature_K"] = 300.0
    data["problem"]["boundaries"]["xmax"] = {"kind": "temperature", "temperature_K": 300.0}
    axis = np.asarray(data["problem"]["mesh"]["axes"][0])
    data["problem"]["time"] = {"end_time_s": 0.1, "step_s": 0.02,
        "initial_temperature_K": (300 + 10 * np.sin(np.pi * axis)).tolist()}
    full = solve(CaseBundle.model_validate(data))
    data["diagnostics"] = {"save_history_every": 4}
    decimated = solve(CaseBundle.model_validate(data), tmp_path / "fresh")
    assert full["errors"] == decimated["errors"] == []
    assert len(full["history"]) == 5 and len(decimated["history"]) == 2
    for name in ERROR_METRICS:
        if name.startswith("error.max_"):
            assert decimated["metrics"][name]["value"] == pytest.approx(full["metrics"][name]["value"])
    report = json.loads((tmp_path / "fresh/error-indicators.json").read_text(encoding="utf-8"))
    assert report == decimated["error_indicators"]
    assert report["recorded_steps"] == report["attempted_steps"] == 5
    assert report["temporal_error_estimated"] is False and report["flux_recovered"] is False


def test_input_schema_and_serialization_do_not_gain_default_fields():
    bundle = CaseBundle.model_validate(case())
    assert set(bundle.diagnostics.model_dump()) == {"quantities", "derived", "energy_tolerance",
        "algebraic_energy_tolerance", "energy_scale_W", "save_history_every"}
    before = deepcopy(bundle.model_dump())
    result = solve(bundle)
    assert bundle.model_dump() == before and result["errors"] == []


def test_existing_indicator_artifact_refuses_before_solving(tmp_path):
    destination = tmp_path / "existing"
    destination.mkdir()
    (destination / "error-indicators.json").write_text("preserve", encoding="utf-8")
    result = solve(CaseBundle.model_validate(case()), destination)
    assert result["solver_invoked"] is False
    assert result["metrics"]["error.indicators_complete"]["value"] is False
    assert (destination / "error-indicators.json").read_text(encoding="utf-8") == "preserve"


def test_nonfinite_field_is_not_a_valid_error_indicator():
    with pytest.raises(ValueError, match="finite"):
        indicators(case(), lambda p: np.full(len(p), np.nan))


@pytest.mark.parametrize("d", [2, 3])
def test_skewed_simplex_gradient_chain_rule_is_physical_inverse_transpose(d):
    data = case(d)
    points = ([[0.0, 0.0], [1.0, 0.2], [0.3, 0.9]] if d == 2 else
              [[0.0, 0.0, 0.0], [1.0, 0.2, 0.1], [0.3, 0.9, 0.2], [0.1, 0.2, 0.8]])
    rows = [list(row) for row in __import__("itertools").combinations(range(d + 1), d)]
    data["problem"]["mesh"] = {"kind": "simplex", "points": points,
        "cells": [list(range(d + 1))], "boundaries": {"outer": rows}}
    data["problem"]["boundaries"] = {"outer": {"kind": "temperature", "temperature_K": 350.0}}
    diagonal = [2.0, 4.0, 8.0][:d]
    gradient = np.asarray([3.0, -2.0, 1.0][:d])
    divergence = 0.001 * sum(k * g**2 for k, g in zip(diagonal, gradient))
    data["problem"]["materials"]["solid"].update(conductivity_W_mK=diagonal,
        coefficient_per_K=0.001, reference_K=300.0, heat_source_W_m3=-divergence,
        valid_temperature_K=[250.0, 500.0])
    data["diagnostics"] = {"quantities": []}
    _, _, measured = indicators(data, lambda p: 350 + p @ gradient)
    assert measured["totals"]["cell_residual_sq"] < 1e-23
    assert measured["axis_intervals"] == []