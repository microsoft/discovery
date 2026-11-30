"""Generic P1 residual measurements; never recover flux or decide acceptance.

Cell strong residuals include source, backward-Euler storage and divergence of
the declared conductivity law. Internal normal-flux jumps and natural-boundary
law residuals are weighted by conductivity and simplex normal height. The
squared indicators have physical units W*K; they are ADVISORY measurements,
not certified energy-norm/quantity error bounds or a mesh-convergence result.

No geometry/case names select algorithms. Frozen inputs and the native solution
are unchanged. Localization is bounded; maxima cover all attempted steps,
independently of saved history. H(div) recovery/mixed elements are NOT provided.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
from skfem.quadrature import get_quadrature
from skfem.refdom import RefLine, RefTri

from ..core.hashing import sha256_json
from .catalog import ERROR_METRICS

SCHEMA = "phy-thermal-error-indicators/1"
METHOD = "p1-residual-jump-v1"
MAX_LOCAL_CELLS = 64
MAX_LOCAL_FACETS = 32
TOTALS = ("indicator_sq", "cell_residual_sq", "interior_jump_sq",
          "boundary_residual_sq", "interior_jump_W", "boundary_mismatch_W")


def _nonnegative(values: np.ndarray) -> None:
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("residual indicator is nonfinite or negative")


def _linear_square_mean(values: np.ndarray) -> np.ndarray:
    """Exact mean square of an affine field on a simplex, including a point."""
    n = values.shape[1]
    return (np.sum(values**2, axis=1) + np.sum(values, axis=1)**2) / (n * (n + 1))


class P1ResidualIndicators:
    """Measure on an existing validated P1 operator, without a new mesh/solve."""

    def __init__(self, operator, boundary_law, radiation_constant: float):
        self.operator = operator
        self.boundary_law = boundary_law
        self.sigma = radiation_constant
        data = operator.data
        self.points, self.cells = data.mesh.p.T, data.mesh.t.T
        self.dimensions = self.points.shape[1]
        self.facets = data.mesh.facets.T
        self.owners = data.mesh.f2t.T
        self.cell_centers = self.points[self.cells].mean(axis=1)
        vertices = self.points[self.facets]
        self.facet_centers = vertices.mean(axis=1)
        d = self.dimensions
        if d == 1:
            vector = np.sign(self.facet_centers - self.cell_centers[self.owners[:, 0]])
        elif d == 2:
            edge = vertices[:, 1] - vertices[:, 0]
            vector = np.column_stack((edge[:, 1], -edge[:, 0]))
        else:
            vector = np.cross(vertices[:, 1] - vertices[:, 0],
                              vertices[:, 2] - vertices[:, 0]) / 2
        inward = self.cell_centers[self.owners[:, 0]] - self.facet_centers
        vector[np.einsum("ni,ni->n", vector, inward) > 0] *= -1
        self.facet_measures = np.linalg.norm(vector, axis=1)
        if not np.isfinite(self.facet_measures).all() or np.any(self.facet_measures <= 0):
            raise ValueError("indicator facet measure must be finite and positive")
        self.normals = vector / self.facet_measures[:, None]
        self.volumes = data.element_measures
        self.heights = d * self.volumes[self.owners[:, 0]] / self.facet_measures
        self.interior = np.flatnonzero(self.owners[:, 1] >= 0)
        self.diameters = np.zeros(len(self.cells))
        for i, j in combinations(range(d + 1), 2):
            self.diameters = np.maximum(self.diameters,
                np.linalg.norm(self.points[self.cells[:, i]] - self.points[self.cells[:, j]], axis=1))
        if d == 1:
            self.barycentric, self.quad_weights = np.ones((1, 1)), np.ones(1)
        else:
            x, weights = get_quadrature(RefLine if d == 2 else RefTri, 10)
            self.barycentric = np.vstack((1 - x.sum(axis=0), x))
            self.quad_weights = weights / weights.sum()
        _nonnegative(self.quad_weights)
        self.source = np.asarray([operator.problem.materials[str(name)].heat_source_W_m3
                                  for name in data.material_per_element])
        self.capacity = np.asarray([operator.problem.materials[str(name)].density_kg_m3
            * operator.problem.materials[str(name)].heat_capacity_J_kgK
            for name in data.material_per_element])

    def _normal_flux(self, facet_ids, owner_ids, temperatures, gradients):
        op = self.operator
        projection = -np.einsum("ni,ni->n",
            op.k0[:, owner_ids].T * gradients[owner_ids], self.normals[facet_ids])
        factor = 1 + op.coefficient[owner_ids, None] * (
            temperatures - op.reference[owner_ids, None])
        return projection[:, None] * factor

    def _normal_conductivity(self, facet_ids, owner_ids, temperatures):
        op = self.operator
        diagonal = np.einsum("ni,ni->n", op.k0[:, owner_ids].T, self.normals[facet_ids]**2)
        values = diagonal[:, None] * (1 + op.coefficient[owner_ids, None]
            * (temperatures - op.reference[owner_ids, None]))
        if not np.isfinite(values).all() or np.any(values <= 0):
            raise ValueError("indicator normal conductivity must be finite and positive")
        return values

    def measure(self, temperature, previous, dt, *, step: int, time_s: float,
                converged: bool) -> dict:
        op, data = self.operator, self.operator.data
        d, count = self.dimensions, len(self.cells)
        op.validate(temperature)
        differences = temperature[self.cells[:, 1:]] - temperature[self.cells[:, :1]]
        # J has physical edge vectors as COLUMNS; inverse rows are barycentric
        # gradients. Physical grad(T) = J^{-T} * nodal differences.
        gradients = np.einsum("nij,ni->nj", data.inverse_jacobians, differences)
        # For P1, Hess(T)=0 INSIDE each cell, but grad(K(T)) is not zero:
        # div(K(T) grad(T)) = alpha * sum_i(k0_i * (partial_i T)^2).
        divergence = op.coefficient * np.sum(op.k0.T * gradients**2, axis=1)
        residual = np.broadcast_to((self.source + divergence)[:, None], (count, d + 1)).copy()
        if previous is not None:
            if dt is None or not np.isfinite(dt) or dt <= 0 or previous.shape != temperature.shape:
                raise ValueError("indicator storage requires a positive step and matching old field")
            residual -= self.capacity[:, None] * (
                temperature[self.cells] - previous[self.cells]) / dt
        elif dt is not None:
            raise ValueError("indicator time step requires the old field")
        conductivity = op.conductivity(temperature[self.cells])
        minimum_k = conductivity.min(axis=(0, 2))
        cell_sq = self.diameters**2 / minimum_k * self.volumes * op.scale * _linear_square_mean(residual)
        interior_sq = np.zeros(count)
        boundary_sq = np.zeros(count)
        direction = np.broadcast_to(cell_sq[:, None] / d, (count, d)).copy()
        facet_sq = np.zeros(len(self.facets))
        facet_power = np.zeros(len(self.facets))
        interior_power = 0.0
        ids = self.interior
        if ids.size:
            first, second = self.owners[ids, 0], self.owners[ids, 1]
            values = temperature[self.facets[ids]]
            jump = self._normal_flux(ids, first, values, gradients) - self._normal_flux(ids, second, values, gradients)
            mean_t = values.mean(axis=1, keepdims=True)
            ka = self._normal_conductivity(ids, first, mean_t)[:, 0]
            kb = self._normal_conductivity(ids, second, mean_t)[:, 0]
            harmonic_k = 2 / (1 / ka + 1 / kb)
            height = (self.heights[ids] + d * self.volumes[second] / self.facet_measures[ids]) / 2
            integral = self.facet_measures[ids] * op.scale * _linear_square_mean(jump)
            indicator = height / harmonic_k * integral
            power = np.sqrt(integral * self.facet_measures[ids] * op.scale)
            facet_sq[ids], facet_power[ids] = indicator, power
            np.add.at(interior_sq, first, indicator / 2)
            np.add.at(interior_sq, second, indicator / 2)
            np.add.at(direction, first, indicator[:, None] / 2 * self.normals[ids]**2)
            np.add.at(direction, second, indicator[:, None] / 2 * self.normals[ids]**2)
            interior_power = float(power.sum())
        boundary_reports = {}
        for name, ids in data.boundary_facets.items():
            boundary = op.problem.boundaries[name]
            if boundary.kind == "temperature":
                boundary_reports[name] = {"kind": boundary.kind, "flux_law_residual_available": False,
                    "reason": "Prescribed temperature has no independently supplied normal-flux law"}
                continue
            owners = self.owners[ids, 0]
            values = temperature[self.facets[ids]] @ self.barycentric
            flux = self._normal_flux(ids, owners, values, gradients)
            law = self.boundary_law(boundary, values)[2]
            residual_face = flux - law
            kn = self._normal_conductivity(ids, owners, values)
            derivative = np.zeros_like(values)
            if boundary.kind in {"convection", "convection_radiation"}:
                derivative += boundary.h_W_m2K
            if boundary.kind in {"radiation", "convection_radiation"}:
                derivative += 4 * boundary.emissivity * self.sigma * values**3
            weights = self.heights[ids, None] / (kn + self.heights[ids, None] * derivative)
            area = self.facet_measures[ids] * op.scale
            integral = area * (residual_face**2 @ self.quad_weights)
            indicator = area * (weights * residual_face**2 @ self.quad_weights)
            power = np.sqrt(integral * area)
            facet_sq[ids], facet_power[ids] = indicator, power
            np.add.at(boundary_sq, owners, indicator)
            np.add.at(direction, owners, indicator[:, None] * self.normals[ids]**2)
            boundary_reports[name] = {"kind": boundary.kind, "flux_law_residual_available": True,
                "indicator_sq_WK": float(indicator.sum()), "rms_power_sum_W": float(power.sum()),
                "signed_gradient_minus_law_W": float((area * (residual_face @ self.quad_weights)).sum()),
                "facets": len(ids)}
        total = cell_sq + interior_sq + boundary_sq
        for values in (cell_sq, interior_sq, boundary_sq, total, direction, facet_sq, facet_power):
            _nonnegative(values)
        totals = {"indicator_sq": float(total.sum()), "cell_residual_sq": float(cell_sq.sum()),
            "interior_jump_sq": float(interior_sq.sum()), "boundary_residual_sq": float(boundary_sq.sum()),
            "interior_jump_W": interior_power,
            "boundary_mismatch_W": sum(row.get("rms_power_sum_W", 0.0) for row in boundary_reports.values())}
        _nonnegative(np.asarray(list(totals.values())))
        ranking = np.lexsort((np.arange(count), -total))[:MAX_LOCAL_CELLS]
        local_cells = [{"element": int(i), "center_m": self.cell_centers[i].tolist(),
            "material": str(data.material_per_element[i]), "indicator_sq_WK": float(total[i]),
            "cell_residual_sq_WK": float(cell_sq[i]), "interior_jump_sq_WK": float(interior_sq[i]),
            "boundary_residual_sq_WK": float(boundary_sq[i])} for i in ranking]
        active = np.flatnonzero(facet_sq > 0)
        ordered = active[np.lexsort((active, -facet_sq[active]))][:MAX_LOCAL_FACETS]
        local_facets = [{"facet": int(i), "owners": [int(n) for n in self.owners[i] if n >= 0],
            "center_m": self.facet_centers[i].tolist(), "normal_from_first_owner": self.normals[i].tolist(),
            "indicator_sq_WK": float(facet_sq[i]), "rms_mismatch_power_W": float(facet_power[i])} for i in ordered]
        axes = []
        if op.problem.mesh.kind == "tensor":
            for axis, coordinates in enumerate(op.problem.mesh.axes):
                interval = np.searchsorted(coordinates, self.cell_centers[:, axis], side="right") - 1
                if np.any(interval < 0) or np.any(interval >= len(coordinates) - 1):
                    raise ValueError("indicator cell center lies outside tensor intervals")
                scores = np.bincount(interval, weights=direction[:, axis], minlength=len(coordinates) - 1)
                _nonnegative(scores)
                axes.append({"axis": axis, "interval_indicator_sq_WK": scores.tolist()})
        return {"step": step, "time_s": time_s, "converged": converged, "totals": totals,
            "direction_indicator_sq_WK": direction.sum(axis=0).tolist(), "axis_intervals": axes,
            "boundaries": boundary_reports, "largest_cells": local_cells, "largest_facets": local_facets,
            "localization_cell_count": count, "localization_facet_count": len(self.facets),
            "localization_limits": {"cells": MAX_LOCAL_CELLS, "facets": MAX_LOCAL_FACETS}}


class ErrorIndicatorHistory:
    """Maxima over ALL attempts; incomplete computation never looks like zero."""

    def __init__(self, problem):
        self.case_sha256 = sha256_json(problem)
        self.attempted = 0
        self.recorded = 0
        self.last = self.worst = None
        self.maxima = dict.fromkeys(TOTALS, 0.0)

    def begin_step(self):
        self.attempted += 1

    def record(self, snapshot):
        if snapshot["step"] != self.attempted or self.recorded != self.attempted - 1:
            raise ValueError("error indicator steps must be complete and consecutive")
        _nonnegative(np.asarray([snapshot["totals"][name] for name in TOTALS]))
        self.recorded += 1
        self.last = snapshot
        for name in TOTALS:
            self.maxima[name] = max(self.maxima[name], snapshot["totals"][name])
        if self.worst is None or snapshot["totals"]["indicator_sq"] > self.worst["totals"]["indicator_sq"]:
            self.worst = snapshot

    @property
    def complete(self):
        return self.attempted > 0 and self.attempted == self.recorded

    def report(self):
        return {"schema": SCHEMA, "method": METHOD, "case_sha256": self.case_sha256,
            "complete": self.complete, "attempted_steps": self.attempted, "recorded_steps": self.recorded,
            "maxima": self.maxima if self.complete else None, "worst_total_step": self.worst,
            "squared_indicator_unit": "W*K", "power_indicator_unit": "W",
            "authority": "advisory native diagnostic measurements; never an acceptance ruling",
            "interpretation": "Geometry/conductivity-weighted residual indicators, not certified error bounds or quantity uncertainty",
            "localization_scope": "Largest total-indicator attempted step, not a union of component maxima",
            "temporal_error_estimated": False, "flux_recovered": False}

    def metrics(self):
        metrics = {}
        for name, (_, unit) in ERROR_METRICS.items():
            key = name.removeprefix("error.")
            if key == "indicators_complete":
                value, status = self.complete, "measured"
            elif key in {"attempted_steps", "recorded_steps"}:
                value, status = self.attempted if key == "attempted_steps" else self.recorded, "measured"
            elif self.complete:
                value = self.maxima[key[4:]] if key.startswith("max_") else self.last["totals"][key]
                status = "measured"
            else:
                value, status = None, "missing"
            metrics[name] = {"value": value, "unit": unit, "status": status,
                "source": "advisory P1 residual/jump diagnostics; maxima cover all attempted steps, not error bounds"}
        return metrics