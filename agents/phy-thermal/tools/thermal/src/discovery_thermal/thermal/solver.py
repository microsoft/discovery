"""Native scikit-fem P1 heat conduction; numerical evidence, not verdicts.

The host worker owns isolation and hard resource enforcement.  ``deadline`` is
an absolute ``time.monotonic()`` deadline checked cooperatively between native
operations; it cannot interrupt a running sparse factorization.  All loads and
coefficients are time independent, and transient integration is backward Euler
with the *consistent* capacity matrix, including area/thickness bookkeeping.
"""

from __future__ import annotations

from contextlib import ExitStack
import json
import math
from pathlib import Path
import time
import warnings

import numpy as np
import skfem
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import MatrixRankWarning
from skfem import BilinearForm, FacetBasis, LinearForm, asm, solve as native_solve

from .error_control import ErrorIndicatorHistory, P1ResidualIndicators
from .mesh import MeshData, build, locate_point
from .models import Boundary, CaseBundle

STEFAN_BOLTZMANN = 5.670374419e-8  # W / (m^2 K^4), gray reservoir convention.


@BilinearForm
def _diffusion(u, v, w):
    return np.sum(w.conductivity * u.grad * v.grad, axis=0)


@BilinearForm
def _weighted_mass(u, v, w):
    return w.weight * u * v


@LinearForm
def _load(v, w):
    return w.load * v


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError("thermal solve exceeded its cooperative monotonic deadline")


def _outside_temperature_interval(temperature: np.ndarray, lower: np.ndarray,
                                  upper: np.ndarray) -> np.ndarray:
    """Allow only floating-point roundoff; never alter temperatures or bounds.

    P1 interpolation can move a constant endpoint field a few ULPs outside
    its closed interval.  Compare each endpoint separately so a remote bound
    cannot inflate the allowance at the other end.  Differences also avoid
    subtracting an infinite allowance from an undeclared upper bound.
    """
    relative_roundoff = 64.0 * np.finfo(float).eps
    below = ((temperature < lower)
             & (lower - temperature > relative_roundoff * np.maximum(np.abs(temperature), np.abs(lower))))
    above = ((temperature > upper)
             & (temperature - upper > relative_roundoff * np.maximum(np.abs(temperature), np.abs(upper))))
    return below | above


def _boundary_law(boundary: Boundary, temperature: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Secant coefficient, reservoir forcing, and exact outward boundary flux."""
    coefficient = np.zeros_like(temperature)
    forcing = np.zeros_like(temperature)
    outward = np.zeros_like(temperature)
    if boundary.kind == "heat_flux":
        outward += boundary.outward_flux_W_m2
    if boundary.kind in {"convection", "convection_radiation"}:
        coefficient += boundary.h_W_m2K
        forcing += boundary.h_W_m2K * boundary.ambient_K
        outward += boundary.h_W_m2K * (temperature - boundary.ambient_K)
    if boundary.kind in {"radiation", "convection_radiation"}:
        reservoir = boundary.radiation_temperature_K
        # This factorization is exactly epsilon*sigma*(T**4 - Tsur**4),
        # avoiding subtractive cancellation near radiative equilibrium.
        with np.errstate(over="raise", invalid="raise"):
            secant = boundary.emissivity * STEFAN_BOLTZMANN * (temperature + reservoir) * (temperature**2 + reservoir**2)
            coefficient += secant
            forcing += secant * reservoir
            outward += secant * (temperature - reservoir)
    return coefficient, forcing, outward


class _Operator:
    def __init__(self, bundle: CaseBundle, data: MeshData):
        self.problem, self.data, self.basis = bundle.problem, data, data.basis
        self.diagnostics = bundle.diagnostics
        self.scale = float(self.problem.measure_scale)
        self.energy_scale = float(bundle.diagnostics.energy_scale_W)
        d = self.problem.mesh.dimensions
        materials = [self.problem.materials[name] for name in data.material_per_element]
        self.k0 = np.asarray([([m.conductivity_W_mK] * d if isinstance(m.conductivity_W_mK, (int, float))
                               else m.conductivity_W_mK) for m in materials], dtype=float).T
        self.coefficient = np.asarray([m.coefficient_per_K for m in materials])
        self.reference = np.asarray([m.reference_K for m in materials])
        self.lower = np.asarray([m.valid_temperature_K[0] if m.valid_temperature_K else 0.0 for m in materials])
        self.upper = np.asarray([m.valid_temperature_K[1] if m.valid_temperature_K else np.inf for m in materials])
        self.node_lower = np.zeros(self.basis.N)
        self.node_upper = np.full(self.basis.N, np.inf)
        for nodes in data.mesh.t:
            np.maximum.at(self.node_lower, nodes, self.lower)
            np.minimum.at(self.node_upper, nodes, self.upper)
        incompatible = np.flatnonzero(self.node_lower > self.node_upper)
        if incompatible.size:
            node = int(incompatible[0])
            raise ValueError(
                "incompatible adjacent material valid_temperature_K ranges at shared node "
                f"{node}: lower {self.node_lower[node]:.17g} K exceeds upper {self.node_upper[node]:.17g} K")
        capacity = np.asarray([m.density_kg_m3 * m.heat_capacity_J_kgK for m in materials])
        source = np.asarray([m.heat_source_W_m3 for m in materials])
        if not np.isfinite(capacity).all() or not np.isfinite(self.k0).all():
            raise ValueError("material capacity or conductivity is not numerically representable")
        shape = self.basis.dx.shape
        self.mass = asm(_weighted_mass, self.basis,
                        weight=np.broadcast_to(capacity[:, None] * self.scale, shape)).tocsr()
        self.source = asm(_load, self.basis, load=np.broadcast_to(source[:, None] * self.scale, shape))
        if not np.isfinite(self.mass.data).all() or not np.isfinite(self.source).all():
            raise ValueError("capacity or source assembly produced a nonfinite coefficient")
        self.surface = {name: FacetBasis(data.mesh, self.basis.elem, facets=facets, intorder=6)
                        for name, facets in data.boundary_facets.items()}
        self.fixed = np.asarray(sorted(data.dirichlet_values), dtype=int)
        self.prescribed = np.asarray([data.dirichlet_values[int(i)] for i in self.fixed])
        self.free = np.setdiff1d(np.arange(self.basis.N), self.fixed)
        self.reaction_weights: dict[str, np.ndarray] = {}
        total = np.zeros(self.basis.N)
        for name, surface in self.surface.items():
            if self.problem.boundaries[name].kind == "temperature":
                weights = asm(_load, surface, load=np.ones_like(surface.dx) * self.scale)
                self.reaction_weights[name] = weights
                total += weights
        for name, weights in self.reaction_weights.items():
            self.reaction_weights[name] = np.divide(weights, total, out=np.zeros_like(weights), where=total > 0)

    def validate(self, temperature: np.ndarray) -> None:
        if not np.isfinite(temperature).all() or np.any(temperature <= 0):
            raise ValueError("nodal temperatures must remain finite and strictly positive in kelvin")
        nodal = temperature[self.data.mesh.t.T]
        if np.any(_outside_temperature_interval(nodal, self.lower[:, None], self.upper[:, None])):
            raise ValueError("temperature is outside a material's declared valid_temperature_K range")

    def conductivity(self, temperature: np.ndarray, elements: np.ndarray | None = None) -> np.ndarray:
        index = slice(None) if elements is None else elements
        if (not np.isfinite(temperature).all() or np.any(temperature <= 0)
            or np.any(_outside_temperature_interval(temperature, self.lower[index, None], self.upper[index, None]))):
            raise ValueError("quadrature temperature is outside the material validity range in kelvin")
        factor = 1.0 + self.coefficient[index, None] * (temperature - self.reference[index, None])
        conductivity = self.k0[:, index, None] * factor[None, :, :]
        if not np.isfinite(conductivity).all() or np.any(conductivity <= 0):
            raise ValueError("temperature-dependent conductivity became nonpositive or nonfinite")
        return conductivity

    def evaluate(self, temperature: np.ndarray, previous: np.ndarray | None, dt: float | None) -> dict:
        """Assemble coefficients and the *exact nonlinear* weak residual."""
        self.validate(temperature)
        conductivity = self.conductivity(np.asarray(self.basis.interpolate(temperature)))
        stiffness = asm(_diffusion, self.basis, conductivity=conductivity * self.scale).tocsr()
        robin = csr_matrix(stiffness.shape)
        rhs = self.source.copy()
        boundary_load = np.zeros(self.basis.N)
        for name, surface in self.surface.items():
            boundary = self.problem.boundaries[name]
            if boundary.kind in {"temperature", "insulated"}:
                continue
            values = np.asarray(surface.interpolate(temperature))
            coefficient, forcing, outward = _boundary_law(boundary, values)
            if boundary.kind != "heat_flux":
                robin += asm(_weighted_mass, surface, weight=coefficient * self.scale)
                rhs += asm(_load, surface, load=forcing * self.scale)
            else:
                rhs -= asm(_load, surface, load=outward * self.scale)
            # Do not use a linearized boundary expression to judge convergence.
            boundary_load += asm(_load, surface, load=outward * self.scale)
        conduction = stiffness @ temperature
        storage = np.zeros(self.basis.N) if previous is None else self.mass @ ((temperature - previous) / dt)
        residual = conduction + boundary_load + storage - self.source
        if (not np.isfinite(stiffness.data).all() or not np.isfinite(robin.data).all()
                or not np.isfinite(rhs).all() or not np.isfinite(residual).all()):
            raise ValueError("nonfinite native matrix, load, or nonlinear residual")
        norm = float(np.linalg.norm(residual[self.free]))
        normalization = max(self.energy_scale, *(float(np.linalg.norm(term[self.free]))
                            for term in (conduction, boundary_load, storage, self.source)))
        if not math.isfinite(norm) or not math.isfinite(normalization):
            raise ValueError("nonfinite assembled heat residual")
        return {"stiffness": stiffness, "matrix": stiffness + robin, "rhs": rhs,
                "residual": residual, "storage_vector": storage, "residual_W": norm,
                "residual_relative": norm / normalization, "normalization_W": normalization}

    def energy(self, temperature: np.ndarray, evaluation: dict) -> tuple[dict, dict]:
        """Independent Fourier integration and separate algebraic reaction closure."""
        reports: dict[str, dict] = {}
        fourier_total = 0.0
        algebraic_total = 0.0
        for name, surface in self.surface.items():
            boundary = self.problem.boundaries[name]
            field = surface.interpolate(temperature)
            conductivity = self.conductivity(np.asarray(field), surface.tind)
            fourier_density = -np.sum(surface.normals * conductivity * field.grad, axis=0)
            fourier = float(np.sum(fourier_density * surface.dx) * self.scale)
            area = float(np.sum(surface.dx) * self.scale)
            mean = float(np.sum(np.asarray(field) * surface.dx) * self.scale / area)
            if boundary.kind == "temperature":
                # r_D = external heat supplied inward by the temperature
                # constraint, so its physical outward rate is -sum(r_D).
                reaction = -float(self.reaction_weights[name] @ evaluation["residual"])
                law = None
                consistent = reaction
            else:
                reaction = None
                law = float(np.sum(_boundary_law(boundary, np.asarray(field))[2] * surface.dx) * self.scale)
                consistent = law
            reports[name] = {"kind": boundary.kind, "temperature_mean_K": mean,
                             "measure_m2": area, "fourier_outward_W": fourier,
                             "boundary_law_outward_W": law, "dirichlet_reaction_outward_W": reaction,
                             "consistent_outward_W": consistent}
            if area <= 0 or not all(math.isfinite(value) for value in (area, mean, fourier, consistent)):
                raise ValueError("nonfinite or unrepresentable boundary energy diagnostic")
            fourier_total += fourier
            algebraic_total += consistent
        source = float(np.sum(self.source))
        storage = float(np.sum(evaluation["storage_vector"]))
        independent_norm = max(abs(fourier_total), abs(source), abs(storage), self.energy_scale)
        algebraic_norm = max(abs(algebraic_total), abs(source), abs(storage), self.energy_scale)
        energy = {"source_W": source, "outward_W": fourier_total, "storage_W": storage,
                  "boundary_law_and_reaction_W": algebraic_total,
                  "imbalance_W": fourier_total + storage - source,
                  "imbalance_relative": abs(fourier_total + storage - source) / independent_norm,
                  "algebraic_imbalance_relative": abs(algebraic_total + storage - source) / algebraic_norm}
        if not all(math.isfinite(value) for value in energy.values()):
            raise ValueError("nonfinite integrated energy diagnostic")
        return energy, reports


def _initial_temperature(operator: _Operator) -> np.ndarray:
    problem = operator.problem
    if problem.time is not None:
        initial = problem.time.initial_temperature_K
        temperature = (np.asarray(initial, dtype=float).copy() if isinstance(initial, list)
                       else np.full(operator.basis.N, float(initial)))
    else:
        reservoirs = []
        for boundary in problem.boundaries.values():
            reservoirs.extend(float(value) for value in (boundary.temperature_K, boundary.ambient_K,
                                                        boundary.radiation_temperature_K) if value is not None)
        temperature = np.full(operator.basis.N, float(np.mean(reservoirs)) if reservoirs else 293.15)
    # Do NOT overwrite transient t=0 data: the first BE storage increment must
    # include any actual initial/boundary incompatibility.  Only the trial state
    # is constrained when the first time step is assembled.
    if problem.time is None:
        # Bound ONLY the steady free-node starting guess, using every adjacent
        # material's interval.  A reservoir need not be a valid solid temperature.
        # Prescribed data, subsequent iterates, and properties are never clipped.
        free = operator.free
        temperature[free] = np.clip(temperature[free], operator.node_lower[free], operator.node_upper[free])
        temperature[operator.fixed] = operator.prescribed
    operator.validate(temperature)
    return temperature


def _step(operator: _Operator, initial: np.ndarray, previous: np.ndarray | None,
          dt: float | None, state: dict, deadline: float | None) -> tuple[np.ndarray, dict, int, bool]:
    settings = operator.problem.solver
    guess = initial.copy()
    guess[operator.fixed] = operator.prescribed
    evaluation = operator.evaluate(guess, previous, dt)
    for iteration in range(1, settings.max_nonlinear_iterations + 1):
        _check_deadline(deadline)
        matrix, rhs = evaluation["matrix"], evaluation["rhs"].copy()
        if previous is not None:
            matrix = matrix + operator.mass / dt
            rhs += operator.mass @ previous / dt
        free, fixed = operator.free, operator.fixed
        condensed = matrix[free][:, free].tocsr()
        reduced_rhs = rhs[free] - matrix[free][:, fixed] @ operator.prescribed
        state["solver_invoked"] = True
        with warnings.catch_warnings():
            warnings.simplefilter("error", MatrixRankWarning)
            solution = np.asarray(native_solve(condensed, reduced_rhs), dtype=float)
        _check_deadline(deadline)
        if not np.isfinite(solution).all():
            raise ValueError("native sparse solve produced a nonfinite temperature")
        candidate = guess.copy()
        candidate[free] = solution
        candidate[fixed] = operator.prescribed
        relaxation = float(settings.relaxation)
        accepted = False
        last_error: Exception | None = None
        # Residual-based backtracking stabilizes the secant radiation/Picard
        # iteration; neither a small update nor a linearized residual suffices.
        for _ in range(24):
            _check_deadline(deadline)
            trial = guess + relaxation * (candidate - guess)
            trial[fixed] = operator.prescribed
            try:
                trial_evaluation = operator.evaluate(trial, previous, dt)
            except (ValueError, FloatingPointError, OverflowError) as exc:
                last_error = exc
                relaxation *= 0.5
                continue
            converged = (trial_evaluation["residual_W"] <= settings.absolute_tolerance_W
                         + settings.relative_tolerance * trial_evaluation["normalization_W"])
            if converged or trial_evaluation["residual_W"] <= evaluation["residual_W"] * (1 - 1e-4 * relaxation):
                guess, evaluation, accepted = trial, trial_evaluation, True
                break
            relaxation *= 0.5
        if not accepted:
            detail = f": {last_error}" if last_error else ""
            raise ValueError("nonlinear iteration cannot reduce the exact free-DOF residual" + detail)
        if converged:
            return guess, evaluation, iteration, True
    return guess, evaluation, settings.max_nonlinear_iterations, False


def _metric(value, unit: str, source: str, status: str = "measured") -> dict:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return {"value": None, "unit": unit, "source": source, "status": "invalid"}
    return {"value": value, "unit": unit, "source": source, "status": status}


def _base_result() -> dict:
    result = {"metrics": {}, "errors": [], "solver_invoked": False, "history": [], "fields": {}}
    for name in ("mesh.valid", "execution.completed", "execution.solver_ok", "fields.T.finite",
                 "solver.converged", "time.target_reached", "energy.balance_ok", "energy.algebraic_balance_ok"):
        result["metrics"][name] = _metric(False, "1", "thermal adapter execution state")
    for name, unit in {"mesh.cells": "1", "mesh.nodes": "1", "mesh.dimensions": "1", "mesh.h_m": "m",
                       "fields.T.final_min": "K", "fields.T.final_max": "K", "solver.residual": "1",
                       "energy.imbalance_relative": "1", "energy.algebraic_imbalance_relative": "1",
                       "energy.source_W": "W", "energy.outward_W": "W", "energy.storage_W": "W",
                       "energy.max_imbalance_relative": "1", "energy.max_algebraic_imbalance_relative": "1"}.items():
        result["metrics"][name] = _metric(None, unit, "not available: native solve not completed", "missing")
    result["metrics"]["time.final_s"] = _metric(0.0, "s", "last converged backward Euler time; zero for steady")
    return result


def _update_evidence(result: dict, operator: _Operator, temperature: np.ndarray, evaluation: dict,
                     energy: dict, boundaries: dict, max_imbalance: float,
                     max_algebraic_imbalance: float) -> None:
    metrics = result["metrics"]
    metrics["fields.T.finite"] = _metric(bool(np.isfinite(temperature).all()), "1", "native P1 nodal field")
    metrics["fields.T.final_min"] = _metric(float(temperature.min()), "K", "native P1 nodal minimum")
    metrics["fields.T.final_max"] = _metric(float(temperature.max()), "K", "native P1 nodal maximum")
    metrics["solver.residual"] = _metric(evaluation["residual_relative"], "1", "exact nonlinear weak residual on free DOFs only")
    metrics["solver.residual_W"] = _metric(evaluation["residual_W"], "W", "L2 norm of exact nonlinear free-DOF heat residual")
    sources = {"imbalance_relative": "independent exterior integral of -n dot k(T) grad(T), plus storage minus generation",
               "algebraic_imbalance_relative": "consistent constrained-nodal reactions plus explicit boundary laws and storage",
               "source_W": "material volumetric generation integrated by P1 quadrature",
               "outward_W": "independent exterior Fourier integral -n dot k(T) grad(T), not reactions",
               "storage_W": "consistent capacity matrix times the backward Euler temperature increment",
               "boundary_law_and_reaction_W": "explicit natural boundary laws plus outward Dirichlet nodal reactions"}
    for key, source in sources.items():
        metrics["energy." + key] = _metric(energy[key], "1" if "relative" in key else "W", source)
    metrics["energy.max_imbalance_relative"] = _metric(max_imbalance, "1", "maximum independent Fourier energy imbalance over all attempted steps")
    metrics["energy.max_algebraic_imbalance_relative"] = _metric(
        max_algebraic_imbalance, "1", "maximum algebraic reaction-and-boundary-law energy imbalance over all attempted steps")
    metrics["energy.balance_ok"] = _metric(
        max_imbalance <= operator.diagnostics.energy_tolerance, "1",
        "independent maximum Fourier imbalance compared with declared diagnostic tolerance")
    metrics["energy.algebraic_balance_ok"] = _metric(
        max_algebraic_imbalance <= operator.diagnostics.algebraic_energy_tolerance, "1",
        "maximum algebraic reaction-and-boundary-law imbalance compared with declared algebraic diagnostic tolerance")
    for name, report in boundaries.items():
        prefix = "boundary." + name
        metrics[prefix + ".fourier_outward_W"] = _metric(report["fourier_outward_W"], "W", "constitutive -n dot k(T) grad(T) facet quadrature")
        metrics[prefix + ".temperature_K"] = _metric(report["temperature_mean_K"], "K", "facet-measure weighted P1 temperature")
        if report["boundary_law_outward_W"] is not None:
            metrics[prefix + ".law_outward_W"] = _metric(report["boundary_law_outward_W"], "W", "exact prescribed flux / convection / gray-reservoir radiation law")
        if report["dirichlet_reaction_outward_W"] is not None:
            metrics[prefix + ".reaction_outward_W"] = _metric(report["dirichlet_reaction_outward_W"], "W", "negative constrained-nodal heat reaction; shared nodes partitioned by facet measure")


def _quantities(result: dict, bundle: CaseBundle, operator: _Operator, temperature: np.ndarray,
                boundaries: dict, probes: dict) -> None:
    basis = operator.basis
    for quantity in bundle.diagnostics.quantities:
        kind = quantity.kind
        if kind == "temperature_mean":
            value = float(np.sum(np.asarray(basis.interpolate(temperature)) * basis.dx) / np.sum(basis.dx))
            source = "volume-weighted native P1 field quadrature"
        elif kind in {"temperature_min", "temperature_max"}:
            value = float(temperature.min() if kind == "temperature_min" else temperature.max())
            source = "native P1 nodal field extremum"
        elif kind == "boundary_temperature":
            value, source = boundaries[quantity.boundary]["temperature_mean_K"], "facet-measure weighted P1 boundary quadrature"
        elif kind == "heat_rate_out":
            report = boundaries[quantity.boundary]
            value = report["consistent_outward_W"]
            source = ("outward consistent Dirichlet nodal reaction (not Fourier gradient)" if report["kind"] == "temperature"
                      else "outward exact boundary-law integral (not Fourier gradient)")
        elif kind == "probe":
            nodes, weights = probes[quantity.name]
            value, source = float(weights @ temperature[nodes]), "geometric containing-simplex P1 barycentric interpolation"
        else:  # The data-only Quantity enum leaves only thermal_energy.
            value, source = float(np.sum(operator.mass @ temperature)), "consistent capacity integral of absolute Kelvin temperature (reference zero kelvin)"
        result["metrics"]["quantity." + quantity.name] = _metric(value, quantity.unit, source)


def _output_precheck(output: Path | None) -> None:
    if output is None:
        return
    for path in (output, *output.parents):
        if path.is_symlink():
            raise ValueError("thermal field output must not traverse symlinks")
    if output.exists() and not output.is_dir():
        raise ValueError("thermal output must be a directory")
    if any((output / name).exists() or (output / name).is_symlink()
           for name in ("fields.json", "history.json", "error-indicators.json")):
        raise FileExistsError("thermal fields/history output already exists; choose a fresh destination")


def _save_output(result: dict, output: Path) -> None:
    _output_precheck(output)
    output.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        files = {name: stack.enter_context((output / name).open("x", encoding="utf-8", newline="\n"))
                 for name in ("fields.json", "history.json", "error-indicators.json")}
        json.dump(result["fields"], files["fields.json"], allow_nan=False, separators=(",", ":"))
        json.dump(result["history"], files["history.json"], allow_nan=False, separators=(",", ":"))
        json.dump(result["error_indicators"], files["error-indicators.json"], allow_nan=False,
                  separators=(",", ":"))
    result["artifacts"] = {"fields": str(output / "fields.json"), "history": str(output / "history.json"),
                           "error_indicators": str(output / "error-indicators.json")}


def solve(bundle: CaseBundle, output: Path | None = None, *, deadline: float | None = None) -> dict:
    """Solve actual native P1 FEM equations and return JSON-compatible evidence.

    ``heat_rate_out`` quantities use prescribed boundary laws or consistent
    Dirichlet reactions.  Their independent gradient counterparts are always
    reported separately.  Energy discretization checks are not replaced with
    the identically balanced algebraic closure, and this adapter grants no
    scientific ACCEPT verdict.  Derived quantities belong to the host layer.
    """
    result = _base_result()
    error_history = ErrorIndicatorHistory(bundle.problem)
    operator = None
    temperature = None
    completed = False
    reached = False
    converged = False
    final_time = 0.0
    field_time = 0.0
    boundaries: dict = {}
    try:
        _check_deadline(deadline)
        if skfem.__version__ != "12.0.2":
            raise ValueError(f"scikit-fem==12.0.2 is required, found {skfem.__version__}")
        # Repeat budget checks before *any* mesh allocation, even for callers
        # bypassing ordinary model validation during development.
        problem = bundle.problem
        if problem.mesh.estimated_cells > bundle.budget.max_cells:
            raise ValueError("mesh exceeds the frozen max_cells budget before allocation")
        if (problem.time is not None and bundle.budget.max_end_time is not None
                and problem.time.end_time_s > bundle.budget.max_end_time):
            raise ValueError("time horizon exceeds the frozen max_end_time budget")
        _output_precheck(output)
        data = build(problem)
        result["mesh_diagnostics"] = data.diagnostics
        for key in ("valid", "cells", "nodes", "dimensions", "h_m"):
            result["metrics"]["mesh." + key] = _metric(data.diagnostics[key], "m" if key == "h_m" else "1", "validated native conforming P1 simplex mesh")
        _check_deadline(deadline)
        probes = {q.name: locate_point(data, q.point_m) for q in bundle.diagnostics.quantities if q.kind == "probe"}
        operator = _Operator(bundle, data)
        indicators = P1ResidualIndicators(operator, _boundary_law, STEFAN_BOLTZMANN)
        temperature = _initial_temperature(operator)
        target = 0.0 if problem.time is None else float(problem.time.end_time_s)
        steps = 1 if problem.time is None else max(1, math.ceil(target / problem.time.step_s - 1e-12))
        if problem.time is not None and steps > problem.time.max_steps:
            raise ValueError("transient horizon exceeds max_steps")
        max_imbalance = 0.0
        max_algebraic_imbalance = 0.0
        for step in range(1, steps + 1):
            _check_deadline(deadline)
            error_history.begin_step()
            next_time = target if step == steps else min(target, step * problem.time.step_s)
            dt = None if problem.time is None else next_time - final_time
            if dt is not None and (not math.isfinite(dt) or dt <= 0):
                raise ValueError("transient step length is nonpositive or unrepresentable")
            previous = None if problem.time is None else temperature.copy()
            temperature, evaluation, iterations, converged = _step(operator, temperature, previous, dt, result, deadline)
            field_time = next_time
            energy, boundaries = operator.energy(temperature, evaluation)
            max_imbalance = max(max_imbalance, energy["imbalance_relative"])
            max_algebraic_imbalance = max(max_algebraic_imbalance, energy["algebraic_imbalance_relative"])
            _update_evidence(result, operator, temperature, evaluation, energy, boundaries,
                             max_imbalance, max_algebraic_imbalance)
            _check_deadline(deadline)
            error_snapshot = indicators.measure(temperature, previous, dt, step=step,
                time_s=next_time, converged=bool(converged))
            error_history.record(error_snapshot)
            thermal_energy = float(np.sum(operator.mass @ temperature))
            if not math.isfinite(thermal_energy):
                raise ValueError("thermal energy is not numerically representable")
            if (step % bundle.diagnostics.save_history_every == 0 or step == steps or not converged):
                result["history"].append({"step": step, "time_s": next_time, "dt_s": dt,
                    "iterations": iterations, "converged": converged,
                    "residual": evaluation["residual_relative"], "residual_W": evaluation["residual_W"],
                    "temperature_min_K": float(temperature.min()), "temperature_max_K": float(temperature.max()),
                    "thermal_energy_J": thermal_energy,
                    "energy": energy, "boundaries": boundaries,
                    "error_indicators": error_snapshot["totals"]})
            if not converged:
                raise ValueError(f"nonlinear solve failed exact residual convergence in {iterations} iterations at time {next_time:g} s")
            final_time = next_time
        reached = final_time == target
        completed = reached and converged and result["solver_invoked"]
        _quantities(result, bundle, operator, temperature, boundaries, probes)
        _check_deadline(deadline)
    except Exception as exc:
        result["errors"].append(f"{type(exc).__name__}: {exc}")
        completed = False
        converged = False
    result["metrics"].update(error_history.metrics())
    result["error_indicators"] = error_history.report()
    if operator is not None and temperature is not None and np.isfinite(temperature).all():
        result["fields"] = {"T": temperature.tolist(), "temperature_unit": "K", "length_unit": "m",
                            "points": operator.data.mesh.p.T.tolist(), "cells": operator.data.mesh.t.T.tolist(),
                            "cell_materials": operator.data.material_per_element.tolist(),
                            "time_s": field_time, "converged": bool(converged and completed),
                            "boundaries": boundaries}
    if output is not None and result["fields"]:
        try:
            _save_output(result, output)
        except Exception as exc:
            result["errors"].append(f"{type(exc).__name__}: {exc}")
            completed = False
    metrics = result["metrics"]
    metrics["time.final_s"] = _metric(final_time, "s", "last converged backward Euler time; zero for steady")
    metrics["time.target_reached"] = _metric(bool(reached), "1", "all prescribed steps converged through the exact time horizon")
    metrics["solver.converged"] = _metric(bool(converged and completed), "1", "exact nonlinear residual checked on free DOFs after native sparse solves")
    metrics["execution.completed"] = _metric(bool(completed), "1", "native solve and requested diagnostics completed")
    metrics["execution.solver_ok"] = _metric(bool(completed and not result["errors"] and result["solver_invoked"]), "1", "native numerical execution status, not scientific acceptance")
    return result