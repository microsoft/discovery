"""Editable, data-only heat-transfer examples, never alternative solve paths.

Closed-form equations below define independent scalar reference data.  Only the
transient initial condition is a prescribed nodal field.  No example imports a
solver, supplies a solved field, fits a reference to output, or solves a root.
"""

from __future__ import annotations

import math

from .catalog import BASELINE
from .models import CaseBundle, Quantity

KINDS = ("slab", "generated_slab", "multilayer", "convection", "radiation", "transient")

_CONDUCTION_SOURCE = (
    "Independent analytic reference: F. P. Incropera et al., Fundamentals of Heat and Mass "
    "Transfer, 7th ed. (Wiley, 2011), one-dimensional plane-wall conduction and thermal "
    "resistance. The equations and their illustrative inputs are stated explicitly here; "
    "they are reference data, not an implementation of the numerical solve. "
)


def _material(conductivity: float = 10.0, source: float = 0.0) -> dict:
    return {"conductivity_W_mK": conductivity, "density_kg_m3": 1000.0,
            "heat_capacity_J_kgK": 1000.0, "heat_source_W_m3": source}


def _base(kind: str, *, cells: int = 10, hot: float = 400.0) -> dict:
    return {
        "name": f"thermal-{kind}",
        "problem": {
            "mesh": {"axes": [[0.1 * i / cells for i in range(cells + 1)]]},
            "materials": {"solid": _material()}, "default_material": "solid",
            "cross_section_m2": 0.01,
            "boundaries": {"xmin": {"kind": "temperature", "temperature_K": hot},
                           "xmax": {"kind": "temperature", "temperature_K": 300.0}},
        },
        "diagnostics": {"quantities": [], "derived": [], "energy_tolerance": 0.02,
                        "energy_scale_W": 1.0, "save_history_every": 1},
        "contract": {
            "id": f"example-{kind}", "title": f"Native thermal {kind.replace('_', ' ')} benchmark",
            "requested_prompt": "Solve this editable solid heat-transfer problem with the native "
                                "finite-element adapter and assess only the preregistered checks.",
            "regime": "steady", "authority": "proposed",
            "checks": [check.model_dump(mode="json") for check in BASELINE],
            "objectives": [
                {"id": "run_health", "claim": "numerical_health",
                 "description": "Complete the declared problem with admissible native numerical "
                                "output, matching input identity, and enforced worker limits.",
                 "check_ids": [check.id for check in BASELINE
                               if check.id not in {"baseline_converged", "baseline_energy", "baseline_energy_algebraic"}]},
                {"id": "nonlinear_convergence", "claim": "stationarity",
                 "description": "Converge the exact assembled nonlinear residual at every required "
                                "solve; no claim of physical transient stationarity is made.",
                 "check_ids": ["baseline_converged"]},
                {"id": "independent_energy", "claim": "conservation",
                 "description": "Bound independent Fourier-flux energy closure, including storage, "
                                "over every attempted step, not just assembled reaction closure.",
                 "check_ids": ["baseline_energy", "baseline_energy_algebraic"]},
            ],
            "assumptions": [
                {"parameter": "material_identity",
                 "value": "illustrative solid, not certified copper",
                 "source": "documented_default",
                 "justification": "Synthetic properties are not a certified specification."},
                {"parameter": "cross_section_m2", "value": 0.01, "unit": "m2",
                 "source": "documented_default",
                 "justification": "The constant physical cross-section converts flux to power."},
            ],
            "limitations": [
                "A single mesh and time step establish neither mesh independence nor physical "
                "validation; any such claim requires a separately preregistered study.",
                "There is no lateral heat loss, fluid advection, phase change, or contact jump.",
                "Heat-rate quantities use boundary laws or temperature-constraint reactions; "
                "independent Fourier-gradient closure remains a mandatory separate check.",
                "These are unapproved example inputs, not evidence that an isolated worker ran "
                "or that its runtime limits were enforced.",
            ],
        },
        "budget": {"max_attempts": 1, "wall_seconds": 3600, "cpus": 1, "memory_mb": 1024,
                   "max_cells": 200000, "max_output_mb": 64, "mpi_ranks": 1},
    }


def _reference(data: dict, name: str, operand: str, reference: float, *,
               unit: str = "K", tolerance: float = 0.1) -> None:
    derived_name = f"{name}_error_pct"
    check_id = f"{name}_reference"
    data["diagnostics"]["derived"].append({
        "name": derived_name, "op": "abs_rel_error_pct", "a": operand,
        "reference": reference, "reference_unit": unit, "unit": "%",
    })
    data["contract"]["checks"].append({
        "id": check_id, "metric": f"derived.{derived_name}", "operator": "le",
        "threshold": tolerance, "unit": "%", "category": "reference",
        "rationale": f"Compare the native {name} with the independently stated analytic reference; "
                     "the target and tolerance are fixed before numerical execution.",
    })
    data["contract"]["objectives"].append({
        "id": f"benchmark_{name}", "claim": "reference_agreement",
        "description": f"Test independent analytic agreement for {name}, not physical validation.",
        "check_ids": [check_id],
    })


def _quantity(data: dict, name: str, kind: str, bounds: tuple[float, float], *,
              boundary: str | None = None, point: list[float] | None = None,
              reference: float | None = None) -> None:
    quantity = Quantity(name=name, kind=kind, boundary=boundary, point_m=point)
    data["diagnostics"]["quantities"].append(quantity.model_dump(mode="json"))
    check_id = f"{name}_range"
    data["contract"]["checks"].append({
        "id": check_id, "metric": f"quantity.{name}", "operator": "between",
        "threshold": list(bounds), "unit": quantity.unit,
        "category": "boundary" if kind == "heat_rate_out" else "admissibility",
        "rationale": f"Require the computed {name} to lie inside its preregistered physical "
                     "engineering interval; the interval alone is not reference validation.",
    })
    data["contract"]["objectives"].append({
        "id": f"measure_{name}", "claim": "quantity",
        "description": f"Measure {name} from the numerical field or physical boundary integral.",
        "check_ids": [check_id],
    })
    if reference is not None:
        _reference(data, name, f"quantity.{name}", reference, unit=quantity.unit)


def _slab() -> dict:
    data = _base("slab")
    data["contract"]["reference"] = _CONDUCTION_SOURCE + (
        r"For $L=0.1\,\mathrm{m}$, $A=0.01\,\mathrm{m^2}$, "
        r"$k=10\,\mathrm{W/(m\,K)}$, $T_h=400\,\mathrm{K}$ and $T_c=300\,\mathrm{K}$: "
        r"$T(x)=T_h+(T_c-T_h)x/L$, $\overline T=(T_h+T_c)/2=350\,\mathrm{K}$, "
        r"and $Q_{out}=kA(T_h-T_c)/L=100\,\mathrm{W}$."
    )
    _quantity(data, "mean", "temperature_mean", (300.0, 400.0), reference=350.0)
    _quantity(data, "cold_power", "heat_rate_out", (0.0, 200.0), boundary="xmax", reference=100.0)
    return data


def _generated_slab() -> dict:
    # Boundary gradients of a P1 parabola are approximate.  Eighty cells meet
    # the unchanged independent two-percent energy tolerance, without replacing
    # constitutive fluxes by exactly balanced Dirichlet reactions.
    data = _base("generated_slab", cells=80, hot=300.0)
    data["problem"]["materials"]["solid"] = _material(source=100000.0)
    data["contract"]["reference"] = _CONDUCTION_SOURCE + (
        r"Uniform generation $\dot q=10^5\,\mathrm{W/m^3}$, $L=0.1\,\mathrm{m}$, "
        r"$A=0.01\,\mathrm{m^2}$, $k=10\,\mathrm{W/(m\,K)}$, and both ends "
        r"$T_b=300\,\mathrm{K}$ give $T(x)=T_b+\dot q x(L-x)/(2k)$. "
        r"Its interior engineering peak is $T_{\max}=T_b+\dot q L^2/(8k)=312.5\,\mathrm{K}$; "
        r"its volume mean is $\overline T=T_b+\dot q L^2/(12k)="
        r"308.3333333333333\,\mathrm{K}$, not the peak. "
        r"Each end removes $Q_{out}=\dot q AL/2=50\,\mathrm{W}$. "
        "The analytic curve defines independent references only; it is not supplied as a solution."
    )
    _quantity(data, "mean", "temperature_mean", (300.0, 313.0),
              reference=300.0 + 100000.0 * 0.1**2 / (12.0 * 10.0))
    _quantity(data, "max", "temperature_max", (300.0, 313.0), reference=312.5)
    _quantity(data, "cold_power", "heat_rate_out", (0.0, 100.0), boundary="xmax", reference=50.0)
    data["contract"]["limitations"].append(
        "The peak is a declared interior engineering quantity, not a raw field-extreme "
        "validation claim. The volume mean is available for a separately designed mesh study.")
    return data


def _multilayer() -> dict:
    data = _base("multilayer", cells=20)
    data["problem"]["materials"]["insulator"] = _material(1.0)
    data["problem"]["regions"] = [
        {"name": "first_half", "material": "solid", "lower_m": [0.0], "upper_m": [0.05]},
        {"name": "second_half", "material": "insulator", "lower_m": [0.05], "upper_m": [0.1]},
    ]
    resistance_first = 0.05 / (10.0 * 0.01)
    resistance_second = 0.05 / (1.0 * 0.01)
    power = 100.0 / (resistance_first + resistance_second)
    interface = 400.0 - power * resistance_first
    mean = (400.0 + 2.0 * interface + 300.0) / 4.0
    data["contract"]["reference"] = _CONDUCTION_SOURCE + (
        r"Two perfectly bonded layers each have $L_i=0.05\,\mathrm{m}$ and "
        r"$A=0.01\,\mathrm{m^2}$, with $k_1=10\,\mathrm{W/(m\,K)}$ and "
        r"$k_2=1\,\mathrm{W/(m\,K)}$. For $T_h=400\,\mathrm{K}$ and "
        r"$T_c=300\,\mathrm{K}$, $R_i=L_i/(k_i A)$, $Q=(T_h-T_c)/(R_1+R_2)$, "
        r"$T_i=T_h-QR_1$, and $\overline T=(T_h+2T_i+T_c)/4$. "
        "The interface probe is exactly at the fitted material interface."
    )
    _quantity(data, "mean", "temperature_mean", (300.0, 400.0), reference=mean)
    _quantity(data, "interface", "probe", (300.0, 400.0), point=[0.05], reference=interface)
    _quantity(data, "cold_power", "heat_rate_out", (0.0, 100.0), boundary="xmax", reference=power)
    return data


def _convection() -> dict:
    data = _base("convection")
    data["problem"]["boundaries"]["xmax"] = {"kind": "convection", "h_W_m2K": 100.0,
                                               "ambient_K": 300.0}
    data["contract"]["reference"] = _CONDUCTION_SOURCE + (
        r"For $L=0.1\,\mathrm{m}$, $A=0.01\,\mathrm{m^2}$, "
        r"$k=10\,\mathrm{W/(m\,K)}$, $h=100\,\mathrm{W/(m^2\,K)}$, "
        r"$T_h=400\,\mathrm{K}$ and $T_\infty=300\,\mathrm{K}$: "
        r"$Q=(T_h-T_\infty)/(L/(kA)+1/(hA))=50\,\mathrm{W}$, "
        r"$T_s=T_\infty+Q/(hA)=350\,\mathrm{K}$, and "
        r"$\overline T=(T_h+T_s)/2=375\,\mathrm{K}$."
    )
    _quantity(data, "mean", "temperature_mean", (300.0, 400.0), reference=375.0)
    _quantity(data, "surface", "boundary_temperature", (300.0, 400.0),
              boundary="xmax", reference=350.0)
    _quantity(data, "cold_power", "heat_rate_out", (0.0, 100.0), boundary="xmax", reference=50.0)
    return data


def _radiation() -> dict:
    data = _base("radiation", hot=600.0)
    data["problem"]["boundaries"]["xmax"] = {"kind": "radiation", "emissivity": 0.8,
                                               "radiation_temperature_K": 300.0}
    data["contract"]["reference"] = (
        "No external validation claimed. This is a nonlinear gray-surface/large-isothermal-"
        r"reservoir engineering screen with $\epsilon=0.8$, $T_h=600\,\mathrm{K}$ and "
        r"$T_r=300\,\mathrm{K}$, using the Stefan--Boltzmann boundary law "
        r"$q''_{out}=\epsilon\sigma(T_s^4-T_r^4)$. Positive passive cooling bounds "
        r"$T_r<T_s<T_h$ and $0<Q<kA(T_h-T_r)/L=300\,\mathrm{W}$. "
        "No scalar root is solved to manufacture a reference temperature; the interval and "
        "independent energy closure are the complete registered claims."
    )
    _quantity(data, "mean", "temperature_mean", (300.0, 600.0))
    _quantity(data, "surface", "boundary_temperature", (300.0, 600.0), boundary="xmax")
    _quantity(data, "cold_power", "heat_rate_out", (0.0, 300.0), boundary="xmax")
    data["contract"]["limitations"].append(
        "Radiation is exchange with a prescribed reservoir, not enclosure/view-factor "
        "radiation or a preregistered independent-root agreement benchmark.")
    return data


def _transient() -> dict:
    data = _base("transient", cells=20, hot=300.0)
    axis = data["problem"]["mesh"]["axes"][0]
    data["problem"]["time"] = {
        "end_time_s": 1.0, "step_s": 0.1, "max_steps": 10,
        "initial_temperature_K": [300.0 + 10.0 * math.sin(math.pi * x / 0.1) for x in axis],
    }
    data["budget"]["max_end_time"] = 1.0
    data["contract"]["regime"] = "transient"
    data["contract"]["reference"] = (
        "Independent analytic reference: H. S. Carslaw and J. C. Jaeger, Conduction of Heat "
        "in Solids, 2nd ed. (Oxford University Press, 1959), separation of variables for "
        r"the one-dimensional heat equation. Here $L=0.1\,\mathrm{m}$, "
        r"$\alpha=k/(\rho c_p)=10^{-5}\,\mathrm{m^2/s}$ and both ends stay at "
        r"$T_b=300\,\mathrm{K}$. The prescribed initial condition is "
        r"$T(x,0)=T_b+10\sin(\pi x/L)\,\mathrm{K}$; the independent continuum reference is "
        r"$T(x,t)=T_b+10\sin(\pi x/L)e^{-\alpha\pi^2t/L^2}\,\mathrm{K}$. "
        r"The center excess is $10e^{-\alpha\pi^2t/L^2}\,\mathrm{K}$ and the volume-mean "
        r"excess is $(20/\pi)e^{-\alpha\pi^2t/L^2}\,\mathrm{K}$. "
        r"Both are compared at $t=1\,\mathrm{s}$ with two-percent tolerance on the excess, "
        "not on the much larger absolute Kelvin temperature."
    )
    _quantity(data, "mean", "temperature_mean", (300.0, 310.0))
    _quantity(data, "center", "probe", (300.0, 310.0), point=[0.05])
    _quantity(data, "reservoir", "boundary_temperature", (299.999, 300.001), boundary="xmin")
    decay = math.exp(-1e-5 * math.pi**2 * 1.0 / 0.1**2)
    for name, reference in (("center", 10.0 * decay), ("mean", 20.0 / math.pi * decay)):
        excess = f"{name}_excess"
        data["diagnostics"]["derived"].append({
            "name": excess, "op": "difference", "a": f"quantity.{name}",
            "b": "quantity.reservoir", "unit": "K",
        })
        data["contract"]["checks"].append({
            "id": f"{excess}_range", "metric": f"derived.{excess}", "operator": "between",
            "threshold": [0.0, 10.0], "unit": "K", "category": "admissibility",
            "rationale": "Passive diffusion must retain a positive excess smaller than the "
                         "prescribed initial peak at the declared final time.",
        })
        data["contract"]["objectives"].append({
            "id": f"measure_{excess}", "claim": "quantity",
            "description": f"Measure {name} temperature excess above the fixed reservoir.",
            "check_ids": [f"{excess}_range"],
        })
        _reference(data, excess, f"derived.{excess}", reference, tolerance=2.0)
    return data


def bundle(kind: str) -> dict:
    """Build a fresh, model-valid proposed example without executing numerics."""
    if not isinstance(kind, str):
        raise TypeError("example kind must be a string")
    builders = {"slab": _slab, "generated_slab": _generated_slab, "multilayer": _multilayer,
                "convection": _convection, "radiation": _radiation, "transient": _transient}
    if kind not in builders:
        raise ValueError(f"unknown thermal example {kind!r}; choose one of {', '.join(KINDS)}")
    return CaseBundle.model_validate(builders[kind]()).model_dump(mode="json")