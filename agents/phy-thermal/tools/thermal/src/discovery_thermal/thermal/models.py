"""Data-only heat-transfer inputs; no user expressions, scripts, or solver aliases."""

from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..core.models import Budget, Contract, Derived, Identifier, Number, Positive, Record

Index = Annotated[int, Field(ge=0, strict=True)]


class Mesh(Record):
    """Tensor grids or explicitly supplied conforming P1 simplex meshes in metres.

    Explicit points are node-major; cells/facets contain zero-based node indices.
    Tensor boundaries have names xmin/xmax, ymin/ymax, and zmin/zmax.
    """

    kind: Literal["tensor", "simplex"] = "tensor"
    axes: list[list[Number]] | None = Field(default=None, max_length=3)
    points: list[list[Number]] | None = Field(default=None, max_length=500000)
    cells: list[list[Index]] | None = Field(default=None, max_length=2000000)
    boundaries: dict[Identifier, list[list[Index]]] = Field(default_factory=dict, max_length=128)

    @model_validator(mode="after")
    def consistent(self) -> Mesh:
        if self.kind == "tensor":
            if not self.axes or not 1 <= len(self.axes) <= 3:
                raise ValueError("tensor mesh requires one to three axes")
            if self.points is not None or self.cells is not None or self.boundaries:
                raise ValueError("tensor mesh uses axes and automatic boundary names only")
            for axis in self.axes:
                if len(axis) < 2 or len(axis) > 10001:
                    raise ValueError("each axis needs 2..10001 coordinates in metres")
                if any(b <= a for a, b in zip(axis, axis[1:])):
                    raise ValueError("axis coordinates must be strictly increasing")
        else:
            if self.axes is not None or not self.points or not self.cells:
                raise ValueError("simplex mesh requires points and cells, not axes")
            d = len(self.points[0])
            if d not in (1, 2, 3) or any(len(p) != d for p in self.points):
                raise ValueError("points must have a consistent dimension of one, two, or three")
            if len({tuple(p) for p in self.points}) != len(self.points):
                raise ValueError("duplicate mesh coordinates are not conforming input")
            for cell in self.cells:
                if len(cell) != d + 1 or len(set(cell)) != d + 1 or max(cell) >= len(self.points):
                    raise ValueError("invalid simplex connectivity")
            if len({tuple(sorted(c)) for c in self.cells}) != len(self.cells):
                raise ValueError("duplicate mesh cells")
            for facets in self.boundaries.values():
                if not facets:
                    raise ValueError("boundary tags cannot be empty")
                for facet in facets:
                    if len(facet) != d or len(set(facet)) != d or max(facet) >= len(self.points):
                        raise ValueError("invalid boundary facet connectivity")
        return self

    @property
    def dimensions(self) -> int:
        return len(self.axes) if self.kind == "tensor" else len(self.points[0])

    @property
    def estimated_cells(self) -> int:
        if self.kind == "simplex":
            return len(self.cells)
        return math.prod(len(axis) - 1 for axis in self.axes) * math.factorial(self.dimensions)


class Material(Record):
    """Diagonal positive conductivity; optional linear temperature dependence.

    k_i(T) = conductivity_i * (1 + coefficient_per_K * (T - reference_K)).
    Density and heat capacity are constant. All entries use SI units.
    """

    conductivity_W_mK: Positive | list[Positive]
    density_kg_m3: Positive
    heat_capacity_J_kgK: Positive
    heat_source_W_m3: Number = 0.0
    coefficient_per_K: Number = 0.0
    reference_K: Positive = 293.15
    valid_temperature_K: list[Positive] | None = None

    @model_validator(mode="after")
    def valid_range(self) -> Material:
        if isinstance(self.conductivity_W_mK, list) and not 1 <= len(self.conductivity_W_mK) <= 3:
            raise ValueError("diagonal conductivity requires one to three positive components")
        limits = self.valid_temperature_K
        if limits is not None:
            if len(limits) != 2 or limits[0] >= limits[1]:
                raise ValueError("valid_temperature_K requires two increasing positive bounds")
            if any(1 + self.coefficient_per_K * (t - self.reference_K) <= 0 for t in limits):
                raise ValueError("conductivity must stay positive throughout its declared range")
        if self.coefficient_per_K and limits is None:
            raise ValueError("temperature-dependent conductivity needs an explicit validity range")
        return self


class Region(Record):
    name: Identifier
    material: Identifier
    lower_m: list[Number] = Field(min_length=1, max_length=3)
    upper_m: list[Number] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def bounds(self) -> Region:
        if len(self.lower_m) != len(self.upper_m) or any(b <= a for a, b in zip(self.lower_m, self.upper_m)):
            raise ValueError("region bounds must have equal dimension and increasing limits")
        return self


class Boundary(Record):
    """Outward flux is positive cooling; prescribed temperature uses kelvin."""

    kind: Literal["temperature", "heat_flux", "convection", "radiation", "convection_radiation", "insulated"]
    temperature_K: Positive | None = None
    outward_flux_W_m2: Number | None = None
    h_W_m2K: Positive | None = None
    ambient_K: Positive | None = None
    emissivity: Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)] | None = None
    radiation_temperature_K: Positive | None = None

    @model_validator(mode="after")
    def exact_parameters(self) -> Boundary:
        required = {
            "temperature": {"temperature_K"}, "heat_flux": {"outward_flux_W_m2"},
            "convection": {"h_W_m2K", "ambient_K"},
            "radiation": {"emissivity", "radiation_temperature_K"},
            "convection_radiation": {"h_W_m2K", "ambient_K", "emissivity", "radiation_temperature_K"},
            "insulated": set(),
        }[self.kind]
        supplied = {key for key in type(self).model_fields if key != "kind" and getattr(self, key) is not None}
        if supplied != required:
            raise ValueError(f"{self.kind} requires exactly {sorted(required)}; received {sorted(supplied)}")
        return self


class Time(Record):
    end_time_s: Positive
    step_s: Positive
    initial_temperature_K: Positive | list[Positive]
    max_steps: int = Field(default=10000, ge=1, le=100000)

    @model_validator(mode="after")
    def step_budget(self) -> Time:
        if math.ceil(self.end_time_s / self.step_s - 1e-12) > self.max_steps:
            raise ValueError("time horizon exceeds max_steps")
        if isinstance(self.initial_temperature_K, list) and not self.initial_temperature_K:
            raise ValueError("initial nodal temperatures cannot be empty")
        return self


class Solver(Record):
    max_nonlinear_iterations: int = Field(default=80, ge=1, le=500)
    relative_tolerance: Annotated[float, Field(gt=0, le=1e-3, allow_inf_nan=False)] = 1e-10
    absolute_tolerance_W: Positive = 1e-9
    relaxation: Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)] = 1.0


class Problem(Record):
    mesh: Mesh
    materials: dict[Identifier, Material] = Field(min_length=1, max_length=128)
    default_material: Identifier
    regions: list[Region] = Field(default_factory=list, max_length=128)
    cell_materials: list[Identifier] | None = None
    boundaries: dict[Identifier, Boundary] = Field(min_length=1, max_length=128)
    cross_section_m2: Positive | None = None
    thickness_m: Positive | None = None
    time: Time | None = None
    solver: Solver = Field(default_factory=Solver)

    @model_validator(mode="after")
    def physics(self) -> Problem:
        d = self.mesh.dimensions
        if self.default_material not in self.materials:
            raise ValueError("default_material must name a declared material")
        if (d == 1) != (self.cross_section_m2 is not None) or (d == 2) != (self.thickness_m is not None):
            raise ValueError("supply cross_section_m2 only for 1D, thickness_m only for 2D, neither for 3D")
        if len({r.name for r in self.regions}) != len(self.regions):
            raise ValueError("region names must be unique")
        if self.regions and self.cell_materials is not None:
            raise ValueError("use either fitted regions or explicit cell_materials")
        for region in self.regions:
            if len(region.lower_m) != d or region.material not in self.materials:
                raise ValueError("region dimension/material is inconsistent")
            if self.mesh.kind == "tensor":
                for axis, lo, hi in zip(self.mesh.axes, region.lower_m, region.upper_m):
                    if lo not in axis or hi not in axis:
                        raise ValueError("material interfaces must align with tensor mesh coordinates")
        if self.cell_materials is not None:
            if len(self.cell_materials) != self.mesh.estimated_cells or any(m not in self.materials for m in self.cell_materials):
                raise ValueError("cell_materials must map every cell to a declared material")
        for material in self.materials.values():
            k = material.conductivity_W_mK
            if isinstance(k, list) and len(k) != d:
                raise ValueError("diagonal conductivity length must equal mesh dimension")
        names = ({f"{a}{side}" for a in "xyz"[:d] for side in ("min", "max")}
                 if self.mesh.kind == "tensor" else set(self.mesh.boundaries))
        if set(self.boundaries) != names:
            raise ValueError("every exterior boundary must have exactly one explicit thermal condition")
        if self.time is None and not any(b.kind in {"temperature", "convection", "radiation", "convection_radiation"}
                                         for b in self.boundaries.values()):
            raise ValueError("steady pure-Neumann problems have an undetermined absolute temperature")
        if self.time and isinstance(self.time.initial_temperature_K, list):
            n = (math.prod(len(a) for a in self.mesh.axes) if self.mesh.kind == "tensor" else len(self.mesh.points))
            if len(self.time.initial_temperature_K) != n:
                raise ValueError("initial nodal temperatures must cover every mesh node")
        return self

    @property
    def measure_scale(self) -> float:
        return self.cross_section_m2 or self.thickness_m or 1.0


class Quantity(Record):
    name: Identifier
    kind: Literal["temperature_mean", "temperature_min", "temperature_max", "boundary_temperature", "heat_rate_out", "probe", "thermal_energy"]
    boundary: Identifier | None = None
    point_m: list[Number] | None = Field(default=None, max_length=3)

    @model_validator(mode="after")
    def selector(self) -> Quantity:
        if (self.kind in {"boundary_temperature", "heat_rate_out"}) != (self.boundary is not None):
            raise ValueError("a boundary selector is required only for a boundary quantity")
        if (self.kind == "probe") != (self.point_m is not None):
            raise ValueError("point_m is required only for a probe")
        return self

    @property
    def unit(self) -> str:
        return "W" if self.kind == "heat_rate_out" else "J" if self.kind == "thermal_energy" else "K"


class Diagnostics(Record):
    quantities: list[Quantity] = Field(default_factory=list, max_length=64)
    derived: list[Derived] = Field(default_factory=list, max_length=64)
    # Independent constitutive boundary-flux closure, not just assembled reactions.
    energy_tolerance: Annotated[float, Field(gt=0, le=0.1, allow_inf_nan=False)] = 0.02
    # Separate mandatory weak-form/reaction closure; no cancellation with the
    # independent Fourier check and no change through numerical corrections.
    algebraic_energy_tolerance: Annotated[float, Field(gt=0, le=1e-3, allow_inf_nan=False)] = 1e-8
    energy_scale_W: Positive = 1.0
    save_history_every: int = Field(default=1, ge=1, le=100000)


class ThermalBudget(Budget):
    max_attempts: int = Field(default=1, ge=1, le=8)
    wall_seconds: int = Field(default=3600, ge=1, le=14400)
    mpi_ranks: Literal[1] = 1


class CaseBundle(Record):
    schema_version: Literal["1.0"] = "1.0"
    name: Identifier
    adapter: Literal["scikit-fem12"] = "scikit-fem12"
    solver: Literal["heat"] = "heat"
    problem: Problem
    diagnostics: Diagnostics = Field(default_factory=Diagnostics)
    contract: Contract
    budget: ThermalBudget = Field(default_factory=ThermalBudget)

    @model_validator(mode="after")
    def matching_contract(self) -> CaseBundle:
        if self.contract.regime != ("transient" if self.problem.time else "steady"):
            raise ValueError("contract regime must agree with the actual thermal problem")
        if self.problem.mesh.estimated_cells > self.budget.max_cells:
            raise ValueError("mesh exceeds the frozen max_cells (simplex elements) budget")
        names = [q.name for q in self.diagnostics.quantities] + [v.name for v in self.diagnostics.derived]
        if len(names) != len(set(names)):
            raise ValueError("quantity and derived names must be unique")
        for quantity in self.diagnostics.quantities:
            if quantity.boundary and quantity.boundary not in self.problem.boundaries:
                raise ValueError("quantity names an unknown boundary")
            if quantity.point_m is not None and len(quantity.point_m) != self.problem.mesh.dimensions:
                raise ValueError("probe dimension differs from mesh dimension")
        return self