"""Typed metrics produced by the thermal adapter and its isolated worker.

Boundary metrics depend on the actual boundary conditions, not on selectors in
diagnostic requests.  Pass a complete bundle when binding boundary checks.
Invalid, forward, or boolean-derived operands never become bindable outputs;
the host must additionally reject invalid derived declarations at freeze time.
"""

from __future__ import annotations

from ..core.models import Check
from ..core.units import validate
from .models import CaseBundle, Diagnostics

B, N = "bool", "number"

ERROR_METRICS: dict[str, tuple[str, str]] = {
    "error.indicators_complete": (B, "1"),
    "error.attempted_steps": (N, "1"),
    "error.recorded_steps": (N, "1"),
    **{f"error.{prefix}{name}": (N, unit)
       for prefix in ("", "max_") for name, unit in (
           ("indicator_sq", "W*K"), ("cell_residual_sq", "W*K"),
           ("interior_jump_sq", "W*K"), ("boundary_residual_sq", "W*K"),
           ("interior_jump_W", "W"), ("boundary_mismatch_W", "W"))},
}

_ALWAYS: dict[str, tuple[str, str]] = {
    "mesh.valid": (B, "1"),
    "mesh.cells": (N, "1"),
    "mesh.nodes": (N, "1"),
    "mesh.dimensions": (N, "1"),
    "mesh.h_m": (N, "m"),
    "execution.solver_ok": (B, "1"),
    "execution.completed": (B, "1"),
    "execution.output_budget_ok": (B, "1"),
    "fields.T.finite": (B, "1"),
    "fields.T.final_min": (N, "K"),
    "fields.T.final_max": (N, "K"),
    "solver.converged": (B, "1"),
    "solver.residual": (N, "1"),
    "solver.residual_W": (N, "W"),
    "time.final_s": (N, "s"),
    "time.target_reached": (B, "1"),
    "energy.source_W": (N, "W"),
    "energy.outward_W": (N, "W"),
    "energy.storage_W": (N, "W"),
    "energy.boundary_law_and_reaction_W": (N, "W"),
    "energy.imbalance_relative": (N, "1"),
    "energy.algebraic_imbalance_relative": (N, "1"),
    "energy.max_algebraic_imbalance_relative": (N, "1"),
    "energy.algebraic_balance_ok": (B, "1"),
    "energy.max_imbalance_relative": (N, "1"),
    "energy.balance_ok": (B, "1"),
    "runtime.limits_enforced": (B, "1"),
    "runtime.input_matches": (B, "1"),
    "worker.code_matches": (B, "1"),
    **ERROR_METRICS,
}

# These predicates are mandatory, not author-adjustable defaults.  In
# particular, energy.balance_ok is bound to the frozen energy_tolerance by the
# adapter; the identically balanced reaction diagnostic cannot replace it.
BASELINE: list[Check] = [
    Check(id="baseline_mesh", metric="mesh.valid", operator="true", category="mesh",
          rationale="The numerical mesh must be conforming, connected, and geometrically valid."),
    Check(id="baseline_solver", metric="execution.solver_ok", operator="true",
          category="execution",
          rationale="Native numerical execution must succeed, including positive coefficients "
                    "and all declared material temperature-validity ranges."),
    Check(id="baseline_completed", metric="execution.completed", operator="true",
          category="execution",
            rationale="The numerical solve and requested diagnostics must complete successfully."),
    Check(id="baseline_temperature_finite", metric="fields.T.finite", operator="true",
          category="admissibility",
          rationale="The final native nodal temperature field must contain no nonfinite values."),
    Check(id="baseline_positive", metric="fields.T.final_min", operator="gt", threshold=0.0,
          unit="K", category="admissibility",
          rationale=r"Every final nodal temperature must exceed $0\,\mathrm{K}$."),
    Check(id="baseline_converged", metric="solver.converged", operator="true",
          category="stationarity",
          rationale="The exact free-degree-of-freedom heat residual must converge at the steady "
                  "solve or every transient step; this is not physical stationarity."),
    Check(id="baseline_limits", metric="runtime.limits_enforced", operator="true",
          category="execution",
            rationale="The isolated worker must attest that runtime limits were enforced."),
    Check(id="baseline_worker_identity", metric="runtime.input_matches", operator="true",
          category="setup",
          rationale="The worker's executed input must match the complete frozen case bundle."),
    Check(id="baseline_output", metric="execution.output_budget_ok", operator="true",
          category="execution",
          rationale="Collected output must fit the frozen post-run output-size assessment budget."),
    Check(id="baseline_horizon", metric="time.target_reached", operator="true",
          category="horizon", failure="incomplete",
          rationale="Every prescribed step must converge through the exact declared time horizon."),
    Check(id="baseline_energy", metric="energy.balance_ok", operator="true",
          category="conservation",
          rationale="The maximum independent Fourier-flux energy imbalance over all attempted "
                    "steps must satisfy frozen diagnostics.energy_tolerance; algebraic reaction "
                    "closure alone is insufficient."),
        Check(id="baseline_energy_algebraic", metric="energy.algebraic_balance_ok", operator="true",
            category="conservation",
            rationale="The separate maximum reaction/boundary-law/storage imbalance must satisfy "
                  "frozen diagnostics.algebraic_energy_tolerance at every attempted step; "
                  "net Fourier flux cancellation must not hide an unconverged boundary law."),
]


def known_metrics(value: CaseBundle | Diagnostics) -> dict[str, tuple[str, str]]:
    """Return metric names mapped to their actual ``(kind, unit)`` signatures.

    Worker attestations are catalogued but are not fabricated by the native
    numerical solver.  Diagnostics alone cannot establish boundary names or
    whether a boundary produces a law integral or a temperature reaction.
    """
    if isinstance(value, CaseBundle):
        diagnostics, boundaries = value.diagnostics, value.problem.boundaries
    elif isinstance(value, Diagnostics):
        diagnostics, boundaries = value, {}
    else:
        raise TypeError("known_metrics requires a thermal CaseBundle or Diagnostics")

    out = dict(_ALWAYS)
    for name, boundary in boundaries.items():
        prefix = f"boundary.{name}"
        out[f"{prefix}.fourier_outward_W"] = (N, "W")
        out[f"{prefix}.temperature_K"] = (N, "K")
        suffix = "reaction_outward_W" if boundary.kind == "temperature" else "law_outward_W"
        out[f"{prefix}.{suffix}"] = (N, "W")
    for quantity in diagnostics.quantities:
        out[f"quantity.{quantity.name}"] = (N, quantity.unit)
    for derived in diagnostics.derived:
        try:
            validate(derived, {name: unit for name, (kind, unit) in out.items() if kind == N})
        except ValueError:
            continue
        out[f"derived.{derived.name}"] = (N, derived.unit)
    return out