"""Deterministic, READ-ONLY mesh advice; no acceptance or execution authority.

Residual indicators guide nested tensor midpoint proposals without any scenario
router. A necessary cell/node/output lower-bound check is NOT a resource-cost
prediction. Advice does not change a bundle, override hard failures, create a
lineage, rule on an action, or allocate another execution. Local adaptive
simplex meshes and a new flux formulation remain outside this implementation.
"""

from __future__ import annotations

import math

from ..core.hashing import sha256_json
from ..core.models import Metric
from .catalog import ERROR_METRICS
from .models import CaseBundle

SCHEMA = "phy-thermal-refinement-advice/1"
INDICATOR_SCHEMA = "phy-thermal-error-indicators/1"
INDICATOR_METHOD = "p1-residual-jump-v1"
MARKING_FRACTION = 0.5  # Algorithm parameter, never an acceptance/error tolerance.
MAX_NODES = 500000
MAX_AXIS_POINTS = 10001
TOTALS = ("indicator_sq", "cell_residual_sq", "interior_jump_sq",
          "boundary_residual_sq", "interior_jump_W", "boundary_mismatch_W")


def _number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-28)


def validate_report(bundle: CaseBundle, report: dict, metrics: dict[str, Metric]) -> dict:
    """Validate bounded native measurements; a signature is not schema validity."""
    if not isinstance(report, dict) or report.get("schema") != INDICATOR_SCHEMA or report.get("method") != INDICATOR_METHOD:
        raise ValueError("unsupported error-indicator record")
    if report.get("case_sha256") != sha256_json(bundle.problem):
        raise ValueError("error indicators belong to a different frozen case")
    if (report.get("complete") is not True or type(report.get("attempted_steps")) is not int
            or not 1 <= report["attempted_steps"] <= 100000
            or report.get("recorded_steps") != report["attempted_steps"]
            or type(report.get("recorded_steps")) is not int
            or report.get("squared_indicator_unit") != "W*K" or report.get("power_indicator_unit") != "W"
            or report.get("temporal_error_estimated") is not False or report.get("flux_recovered") is not False):
        raise ValueError("complete, unit-consistent native error measurements are required")
    maxima = report.get("maxima")
    worst = report.get("worst_total_step")
    if not isinstance(maxima, dict) or set(maxima) != set(TOTALS) or not all(_number(v) for v in maxima.values()):
        raise ValueError("invalid maximum residual indicator measurements")
    if (not isinstance(worst, dict) or worst.get("converged") is not True
            or type(worst.get("step")) is not int or not 1 <= worst["step"] <= report["attempted_steps"]
            or not _number(worst.get("time_s"))):
        raise ValueError("refinement advice requires a converged worst-indicator step")
    totals = worst.get("totals")
    if (not isinstance(totals, dict) or set(totals) != set(TOTALS)
            or not all(_number(v) for v in totals.values())
            or not _same(sum(totals[k] for k in TOTALS[1:4]), totals["indicator_sq"])
            or not _same(totals["indicator_sq"], maxima["indicator_sq"])
            or any(maxima[k] < totals[k] and not _same(maxima[k], totals[k]) for k in TOTALS)):
        raise ValueError("inconsistent residual indicator totals")
    direction = worst.get("direction_indicator_sq_WK")
    d = bundle.problem.mesh.dimensions
    if (not isinstance(direction, list) or len(direction) != d or not all(_number(v) for v in direction)
            or not _same(sum(direction), totals["indicator_sq"])):
        raise ValueError("invalid directional error indicator measurements")
    axes = worst.get("axis_intervals")
    if bundle.problem.mesh.kind == "tensor":
        if (not isinstance(axes, list) or len(axes) != d
                or [row.get("axis") if isinstance(row, dict) else None for row in axes] != list(range(d))):
            raise ValueError("one indicator array per actual tensor axis is required")
        for i, row in enumerate(axes):
            scores = row.get("interval_indicator_sq_WK")
            if (type(row["axis"]) is not int or not isinstance(scores, list)
                    or len(scores) != len(bundle.problem.mesh.axes[i]) - 1 or not all(_number(v) for v in scores)
                    or not _same(sum(scores), direction[i])):
                raise ValueError("invalid tensor interval localization")
    elif axes != []:
        raise ValueError("simplex localization cannot imply tensor interval scores")
    for key, maximum in (("largest_cells", 64), ("largest_facets", 32)):
        rows = worst.get(key, [])
        if not isinstance(rows, list) or len(rows) > maximum:
            raise ValueError("residual localization exceeds its supported record bound")
        for row in rows:
            center = row.get("center_m") if isinstance(row, dict) else None
            if (not isinstance(center, list) or len(center) != d
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in center)
                    or not _number(row.get("indicator_sq_WK"))):
                raise ValueError("residual localization has invalid geometric or indicator values")
    for name in ("error.indicators_complete", "error.attempted_steps", "error.recorded_steps",
                 *("error.max_" + key for key in TOTALS)):
        metric = metrics.get(name)
        expected = (True if name == "error.indicators_complete" else report[name.removeprefix("error.")]
                    if name in {"error.attempted_steps", "error.recorded_steps"} else maxima[name.removeprefix("error.max_")])
        if (metric is None or metric.status != "measured" or metric.unit != ERROR_METRICS[name][1]
                or isinstance(metric.value, bool) != isinstance(expected, bool) or metric.value != expected):
            raise ValueError("pinned indicator artifact and native metrics disagree")
    return worst


def _size(counts: list[int], bundle: CaseBundle) -> dict:
    d = len(counts)
    cells = math.prod(counts) * math.factorial(d)
    nodes = math.prod(n + 1 for n in counts)
    transient = bundle.problem.time
    steps = math.ceil(transient.end_time_s / transient.step_s - 1e-12) if transient else 1
    history_rows = (steps + bundle.diagnostics.save_history_every - 1) // bundle.diagnostics.save_history_every
    minimum_output = nodes * (2 * d + 4) + cells * (2 * d + 8) + history_rows * 3
    budget = bundle.budget
    return {"cells": cells, "nodes": nodes, "axis_points": [n + 1 for n in counts],
        "minimum_solver_output_bytes": minimum_output,
        "necessary_size_caps_fit": cells <= budget.max_cells and nodes <= MAX_NODES
            and all(n + 1 <= MAX_AXIS_POINTS for n in counts)
            and minimum_output <= budget.max_output_mb * 1024**2,
        "memory_feasibility": "UNKNOWN", "wall_time_feasibility": "UNKNOWN",
        "complete_output_feasibility": "UNKNOWN",
        "scope": "Necessary topology and output-syntax lower bounds only, not full allocation feasibility"}


def tensor_plan(bundle: CaseBundle, worst: dict) -> dict:
    """At most one midpoint per old interval, no mesh allocation or case change."""
    axes = bundle.problem.mesh.axes
    if bundle.problem.mesh.kind != "tensor" or bundle.problem.cell_materials is not None:
        return {"state": "UNSUPPORTED_MESH_PLAN", "mesh": None,
                "reason": "Nested tensor axes without an explicit per-cell material map are required"}
    scores = [row["interval_indicator_sq_WK"] for row in worst["axis_intervals"]]
    total = sum(sum(row) for row in scores)
    if total <= 0:
        return {"state": "NO_MEASURED_SPATIAL_INDICATOR", "mesh": None,
                "reason": "Zero measured indicators do not prove zero continuum or quantity error"}
    counts = [len(axis) - 1 for axis in axes]
    ordered, midpoint = [], {}
    for axis, (coordinates, values) in enumerate(zip(axes, scores)):
        valid = []
        for index, value in enumerate(values):
            if value <= 0:
                continue
            lo, hi = coordinates[index:index + 2]
            mid = lo / 2 + hi / 2
            if not math.isfinite(mid) or not lo < mid < hi:
                continue
            midpoint[axis, index] = mid
            valid.append(index)
        ordered.append(sorted(valid, key=lambda i: (-values[i], i)))
    pointers = [0] * len(axes)
    marked = [[] for _ in axes]
    covered = 0.0
    first_blocked = None
    while covered < MARKING_FRACTION * total:
        choices = []
        current_cells = math.prod(counts) * math.factorial(len(axes))
        for axis in range(len(axes)):
            if pointers[axis] >= len(ordered[axis]):
                continue
            index = ordered[axis][pointers[axis]]
            increased = counts.copy()
            increased[axis] += 1
            size = _size(increased, bundle)
            if not size["necessary_size_caps_fit"]:
                if first_blocked is None:
                    first_blocked = {"axis": axis, "interval": index, "size": size}
                continue
            benefit = scores[axis][index] / (size["cells"] - current_cells)
            choices.append((benefit, -axis, -index, axis, index))
        if not choices:
            break
        _, _, _, axis, index = max(choices)
        pointers[axis] += 1
        marked[axis].append(index)
        counts[axis] += 1
        covered += scores[axis][index]
    if not any(marked):
        return {"state": "FROZEN_SIZE_CAPS_BLOCK_REFINEMENT" if first_blocked else "NO_REPRESENTABLE_MIDPOINT",
            "mesh": None,
                "first_blocked_candidate": first_blocked,
                "reason": "No representable midpoint insertion fits necessary frozen size caps"}
    proposed_axes = []
    for axis, coordinates in enumerate(axes):
        inserted = set(marked[axis])
        proposed_axes.append([value for i, lo in enumerate(coordinates[:-1])
            for value in ([lo, midpoint[axis, i]] if i in inserted else [lo])] + [coordinates[-1]])
    size = _size(counts, bundle)
    assert size["necessary_size_caps_fit"]
    if covered > total and not _same(covered, total):
        raise ValueError("marked interval score exceeds the measured indicator total")
    return {"state": "BOUNDED_TENSOR_MIDPOINT_PLAN", "mesh": {"kind": "tensor", "axes": proposed_axes},
        "marked_intervals": [sorted(row) for row in marked], "size": size,
        "marking_fraction_parameter": MARKING_FRACTION, "captured_indicator_fraction": min(1.0, covered / total),
        "marking_target_reached": covered >= MARKING_FRACTION * total,
        "worst_indicator_step": worst["step"], "old_coordinates_and_interfaces_preserved": True,
        "physics_and_solution_changed": False, "mesh_generated": False,
        "convergence_or_uncertainty_prediction": None}


def _metric_true(metrics, name):
    value = metrics.get(name)
    return value is not None and value.status == "measured" and value.unit == "1" and value.value is True


def _mesh_checks(bundle, plan):
    if plan.get("mesh") is None:
        return []
    predicted = {"mesh.cells": plan["size"]["cells"], "mesh.nodes": plan["size"]["nodes"],
                 "mesh.dimensions": bundle.problem.mesh.dimensions}
    incompatible = []
    for check in bundle.contract.checks:
        if check.metric not in predicted:
            continue
        value, t = predicted[check.metric], check.threshold
        operations = {"eq": lambda: value == t, "lt": lambda: value < t, "le": lambda: value <= t,
            "gt": lambda: value > t, "ge": lambda: value >= t,
            "between": lambda: t[0] < value < t[1], "true": lambda: False}
        if not operations[check.operator]():
            incompatible.append(check.id)
    return incompatible


def recommend(state: dict, report: dict | None, *, artifact_sha256: str | None) -> dict:
    """Interpret verified state, never rule or mutate. Gate provenance in runner."""
    bundle, plan = state["bundle"], state["plan"]
    result = {"schema": SCHEMA, "run_id": plan["run_id"], "contract_sha256": plan["contract_sha256"],
        "case_sha256": plan["case_sha256"], "code_sha256": plan["code_sha256"],
        "journal_tip_sha256": state["records"][-1]["hash"], "artifact_sha256": artifact_sha256,
        "authority": "Read-only advice, not a native verdict, action ruling or execution authorization",
        "authorizes_execution": False, "changes_frozen_inputs": False,
        "native_final": state["final"]["final_verdict"] if state["final"] else None,
        "mesh_plan": None, "new_lineage_required": None, "same_lineage_correction_approved": False,
        "resource_cost_estimate": None, "error_bound_or_gci": None}
    if state["execution_unconfirmed"] is not None:
        return {**result, "state": "STOP_UNCONFIRMED_EXECUTION", "reason": "Operator inspection is required; no advice can release another worker"}
    evidence, assessment = state["evidence"], state["assessment"]
    if evidence is None or assessment is None or state["assessed"] is None:
        return {**result, "state": "NO_ASSESSED_EVIDENCE", "reason": "Unexecuted work cannot support error-control advice"}
    metrics = evidence.metrics
    if (evidence.origin != "native" or evidence.solver_invoked is not True
            or evidence.runtime.get("execution_stopped") is not True
            or not all(_metric_true(metrics, key) for key in ("runtime.input_matches", "runtime.limits_enforced"))):
        return {**result, "state": "STOP_INFRASTRUCTURE_OR_PROVENANCE", "reason": "Verified native solver identity, enforced limits and stopped execution are required"}
    if report is None:
        return {**result, "state": "INDICATORS_UNAVAILABLE", "reason": "Historical or missing indicators cannot be recreated or treated as zero by this inspection"}
    if (assessment.unresolved or not all(_metric_true(metrics, key) for key in (
            "mesh.valid", "execution.solver_ok", "execution.completed", "fields.T.finite",
            "solver.converged", "time.target_reached", "energy.algebraic_balance_ok"))):
        return {**result, "state": "REVIEW_NUMERICAL_OR_PHYSICS_FAILURE", "reason": "Mesh advice must not conceal nonconvergence, invalid physics, missing horizon or weak-equation imbalance"}
    if isinstance(report, dict) and report.get("complete") is False:
        return {**result, "state": "INDICATORS_INCOMPLETE", "reason": "All attempted steps need measured indicators; partial maxima cannot guide another run"}
    worst = validate_report(bundle, report, metrics)
    result.update(indicator_maxima=report["maxima"], localization=worst,
                  native_assessment=assessment.verdict.value)
    failed = [check for check in assessment.checks if check.state != "PASS"]
    spatial = (not _metric_true(metrics, "energy.balance_ok")
               or any(check.category == "discretization" for check in failed))
    if not spatial:
        return {**result, "state": "NO_REQUIRED_SPATIAL_CORRECTION", "reason": "No registered spatial/gradient check failed; positive indicators alone do not create a new tolerance or a convergence claim"}
    other_hard = [check for check in failed if check.state == "FAIL" and check.failure == "hard"
        and check.category not in {"discretization", "conservation"}]
    if other_hard:
        return {**result, "state": "REVIEW_OTHER_HARD_FAILURE", "failed_checks": [check.id for check in other_hard],
            "reason": "Spatial advice cannot diagnose away a simultaneous setup, admissibility, reference or execution failure"}
    mesh_plan = tensor_plan(bundle, worst)
    result["mesh_plan"] = mesh_plan
    hard = [check for check in assessment.checks if check.state == "FAIL" and check.failure == "hard"]
    incompatible = _mesh_checks(bundle, mesh_plan)
    result["incompatible_frozen_mesh_checks"] = incompatible
    result["remaining_attempts"] = max(0, bundle.budget.max_attempts - plan["attempt"])
    result["new_lineage_required"] = bool(state["final"] or hard or incompatible
        or result["remaining_attempts"] == 0 or state["children"])
    ruling = state["ruling"]
    result["same_lineage_correction_approved"] = bool(not result["new_lineage_required"] and ruling
        and ruling.get("approved") is True and ruling.get("action") == "REFINE_MESH"
        and mesh_plan.get("mesh") is not None and not state["pending"]
        and type(ruling.get("proposal", {}).get("refinement_factor")) in (int, float)
        and 1 < ruling["proposal"]["refinement_factor"] <= 2
        and mesh_plan["size"]["cells"] <= bundle.problem.mesh.estimated_cells
            * ruling["proposal"]["refinement_factor"] ** bundle.problem.mesh.dimensions * (1 + 1e-12))
    result.update(state="SPATIAL_RESOLUTION_REVIEW", reason="Converged weak equations but failed spatial/gradient criteria: review localized indicators and the bounded plan",
        requires_user_approval=True, requires_native_action_and_child_preflight=True,
        restriction="Hard/finalized/exhausted outcomes and changed contract/budget require a disclosed new lineage; advice cannot waive any restriction")
    return result