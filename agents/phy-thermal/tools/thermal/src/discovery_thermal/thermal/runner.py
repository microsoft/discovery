"""Frozen, evidence-gated thermal lifecycles.

No model calls, task dependencies, runtime installation, or host reconfiguration.
Only signed, hash-pinned inputs and worker artifacts participate in a verdict.
Convenience assessment/status/report files are never decision authorities.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
import uuid
import zipfile
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from ..core import config, integrity
from ..core.checks import assess
from ..core.derived import compute
from ..core.hashing import sha256_json
from ..core.integrity import IntegrityError
from ..core.lint import ContractRejected, inject_baseline, lint
from ..core.locking import file_lock
from ..core.models import Confirmation, Evidence, Metric, Verdict
from ..core.policy import Proposal, rule
from ..core.report import render
from ..core.slots import slot
from ..identity import code_sha
from .catalog import BASELINE, known_metrics
from .models import CaseBundle

_RUN_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")
_CORRECTIONS = {"REFINE_MESH", "REDUCE_TIME_STEP", "REBUILD_CASE"}
_MIB = 1024**2


def _safe_path(value: Path | str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("an explicit absolute path without parent traversal is required")
    for candidate in (path, *path.parents):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("native records must not traverse symlinks or junctions")
    return path


def runs_root(*, create: bool = False) -> Path:
    path = _safe_path(os.environ.get("DISCOVERY_THERMAL_RUNS") or config.home() / "runs")
    if create:
        if any(part.casefold() == "agents" for part in path.parts):
            raise ValueError("native results cannot be written in contribution source")
        for parent in (path, *path.parents):
            if (parent / "agent.yaml").is_file() and (parent / "tools/thermal").is_dir():
                raise ValueError("native results cannot be written in acquired source")
        path.mkdir(parents=True, exist_ok=True)
    return path


def run_dir(run_id: str) -> Path:
    if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
        raise ValueError("invalid run id")
    path = _safe_path(runs_root() / run_id)
    if not path.is_dir():
        raise FileNotFoundError(f"unknown run {run_id}")
    return path


def _read(path: Path) -> dict:
    _safe_path(path)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise IntegrityError("native input must be an unlinked regular JSON file")
    if path.stat().st_size > 64 * _MIB:
        raise IntegrityError("native JSON record exceeds the bounded read limit")
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("duplicate native JSON object key")
            value[key] = item
        return value

    def constant(_):
        raise ValueError("nonfinite native JSON value")

    data = json.loads(path.read_text(encoding="utf-8"), parse_constant=constant,
                      object_pairs_hook=pairs)
    if not isinstance(data, dict):
        raise ValueError("native record must be a JSON object")
    return data


def _write(path: Path, data: Any, *, fresh: bool = True) -> None:
    _safe_path(path)
    with path.open("x" if fresh else "w", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=1, ensure_ascii=False, allow_nan=False, default=str)
        stream.write("\n")


def _state(path: Path, state: str, **extra: Any) -> None:
    # Unsigned optional progress hints must never kill the journal owner.
    try:
        _write(path / "state.json", {"state": state, "time": time.time(), "pid": os.getpid(), **extra}, fresh=False)
    except OSError:
        pass


def _tree(path: Path) -> dict[str, str]:
    _safe_path(path)
    if not path.is_dir():
        raise IntegrityError("pinned artifact directory is missing")
    files = {}
    for item in sorted(path.rglob("*")):
        _safe_path(item)
        info = item.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise IntegrityError("artifact tree contains a nonregular or multiply linked file")
        files[item.relative_to(path).as_posix()] = integrity.file_sha256(item)
    return files


def freeze(bundle_data: dict, *, study_member: bool = False) -> tuple[CaseBundle, dict]:
    """Validate and inject mandatory checks without running a numerical solver."""
    bundle = CaseBundle.model_validate(bundle_data)
    contract = inject_baseline(bundle.contract, BASELINE).model_copy(update={"authority": "frozen"})
    bundle = bundle.model_copy(update={"contract": contract})
    known = known_metrics(bundle)
    errors, warnings = lint(contract, known, study_member=study_member)
    for declaration in bundle.diagnostics.derived:
        if f"derived.{declaration.name}" not in known:
            errors.append(f"derived '{declaration.name}' has missing, forward, boolean or dimensionally invalid operands")
    if bundle.problem.time and bundle.budget.max_end_time is not None and \
            bundle.problem.time.end_time_s > bundle.budget.max_end_time:
        errors.append("physical horizon exceeds frozen budget.max_end_time")
    d = bundle.problem.mesh.dimensions
    mesh = bundle.problem.mesh
    nodes = math.prod(len(a) for a in mesh.axes) if mesh.kind == "tensor" else len(mesh.points)
    if nodes > 500000:
        errors.append("mesh exceeds the supported 500000-node adapter limit")
    if mesh.kind == "tensor":
        # Two different-temperature faces in different coordinate directions
        # share nodes; no ambiguous corner rule or last-write-wins convention.
        faces = [(name, boundary.temperature_K) for name, boundary in bundle.problem.boundaries.items()
                 if boundary.kind == "temperature"]
        if any(a[0][0] != b[0][0] and a[1] != b[1] for i, a in enumerate(faces) for b in faces[i + 1:]):
            errors.append("intersecting tensor faces prescribe different nodal temperatures")
        for quantity in bundle.diagnostics.quantities:
            if quantity.point_m is not None and any(not axis[0] <= x <= axis[-1]
                                                     for x, axis in zip(quantity.point_m, mesh.axes)):
                errors.append(f"probe '{quantity.name}' is outside the domain")
    else:
        # Explicit geometry receives the same deterministic topology/embedding
        # preflight as execution; invalid overlapping cells must not be staged.
        from .mesh import build, locate_point

        try:
            data = build(bundle.problem)
            for quantity in bundle.diagnostics.quantities:
                if quantity.point_m is not None:
                    locate_point(data, quantity.point_m)
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        raise ContractRejected(errors)
    steps = math.ceil(bundle.problem.time.end_time_s / bundle.problem.time.step_s - 1e-12) if bundle.problem.time else 1
    return bundle, {"warnings": warnings, "estimate": {
        "cells": mesh.estimated_cells, "nodes": nodes, "dimensions": d, "steps": steps,
        "wall_s": None, "note": "No calibrated runtime estimate; sparse factorization and nonlinear costs are problem dependent.",
        "wall_cap_scope": "whole worker process; host startup/queue are not scientific horizons",
        "output_limit_scope": "post-run assessment, not live disk quota"}}


def lint_bundle(data: dict, *, study_member: bool = False) -> dict:
    try:
        bundle, info = freeze(data, study_member=study_member)
    except (ValueError, TypeError) as exc:
        detail = getattr(exc, "errors", None)
        return {"ok": False, "errors": detail if isinstance(detail, list) else [str(exc)]}
    return {"ok": True, "errors": [], **info, "checks": len(bundle.contract.checks),
            "contract_sha256": sha256_json(bundle.contract)}


def _child_allowed(parent: dict, child: CaseBundle) -> None:
    old = parent["bundle"]
    ruling = parent["ruling"]
    if not ruling or not ruling["approved"] or ruling["action"] not in _CORRECTIONS or parent["final"]:
        raise PermissionError("parent has no unused approved correction")
    if parent["children"] or parent["plan"]["attempt"] >= old.budget.max_attempts:
        raise PermissionError("correction already used or frozen attempt budget exhausted")
    for field in ("contract", "budget", "diagnostics"):
        if sha256_json(getattr(old, field)) != sha256_json(getattr(child, field)):
            raise PermissionError("corrections must preserve contract, diagnostics and the complete frozen budget")
    a, b = old.problem.model_dump(mode="json"), child.problem.model_dump(mode="json")
    action = ruling["action"]
    if action == "REFINE_MESH":
        am, bm = a.pop("mesh"), b.pop("mesh")
        if a["time"] is not None and b["time"] is not None:
            initial_a, initial_b = a["time"].pop("initial_temperature_K"), b["time"].pop("initial_temperature_K")
            if isinstance(initial_a, list) or isinstance(initial_b, list):
                import numpy as np

                from .mesh import build

                coarse, refined = build(old.problem), build(child.problem)
                values = np.asarray(initial_a if isinstance(initial_a, list) else [initial_a] * coarse.basis.N)
                actual = np.asarray(initial_b if isinstance(initial_b, list) else [initial_b] * refined.basis.N)
                projected = coarse.basis.interpolator(values)(refined.mesh.p)
                if not np.allclose(actual, projected, rtol=1e-13, atol=1e-10):
                    raise PermissionError("refinement must reproject the identical old P1 initial temperature field")
            elif initial_a != initial_b:
                raise PermissionError("refinement must preserve the initial temperature field")
        if am["kind"] != "tensor" or bm["kind"] != "tensor" or a != b:
            raise PermissionError("bounded mesh correction supports only the same tensor-grid physical problem")
        if (len(am["axes"]) != len(bm["axes"]) or any(x[0] != y[0] or x[-1] != y[-1]
                or not set(x).issubset(y) for x, y in zip(am["axes"], bm["axes"]))
                or child.problem.mesh.estimated_cells <= old.problem.mesh.estimated_cells):
            raise PermissionError("refinement must preserve bounds and old coordinates and increase resolution")
        factor = ruling["proposal"]["refinement_factor"]
        if child.problem.mesh.estimated_cells > old.problem.mesh.estimated_cells * factor**old.problem.mesh.dimensions * (1 + 1e-12):
            raise PermissionError("refined mesh exceeds the specifically approved refinement factor")
    elif action == "REDUCE_TIME_STEP":
        if a["time"] is None or b["time"] is None:
            raise PermissionError("time-step correction requires a transient problem")
        before, after = a["time"].pop("step_s"), b["time"].pop("step_s")
        if after >= before or a != b:
            raise PermissionError("time-step correction must reduce only step_s within all frozen caps")
    else:
        old_solver, new_solver = a.pop("solver"), b.pop("solver")
        if (new_solver["relative_tolerance"] > old_solver["relative_tolerance"]
            or new_solver["absolute_tolerance_W"] > old_solver["absolute_tolerance_W"]):
            raise PermissionError("a numerical correction must never relax frozen residual tolerances")
        if a != b:
            raise PermissionError("rebuild may change numerical solver settings only; changed physics requires a new disclosed lineage")


def prepare(bundle_data: dict, parent_run_id: str | None = None, *, study: str | None = None) -> dict:
    bundle, info = freeze(bundle_data, study_member=study is not None)
    parent_path = run_dir(parent_run_id) if parent_run_id else None
    with file_lock(parent_path / "mutation.lock") if parent_path else nullcontext():
        parent = verified(parent_run_id) if parent_run_id else None
        if parent:
            _child_allowed(parent, bundle)
        run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
        path = runs_root(create=True) / run_id
        path.mkdir(exist_ok=False)
        (path / "input").mkdir()
        lineage = {"root": parent["plan"]["lineage"]["root"] if parent else run_id,
                   "parent": parent_run_id, "attempt": parent["plan"]["attempt"] + 1 if parent else 1}
        plan = {"run_id": run_id, "attempt": lineage["attempt"], "lineage": lineage,
                "adapter": bundle.adapter, "solver": bundle.solver,
                "budget": bundle.budget.model_dump(mode="json"), "study": study,
                "contract_sha256": sha256_json(bundle.contract), "case_sha256": sha256_json(bundle.problem),
                "frozen_sha256": sha256_json(bundle.problem), "bundle_sha256": sha256_json(bundle),
                "code_sha256": code_sha()}
        for dest, data in ((path / "bundle.json", bundle.model_dump(mode="json")),
                           (path / "input/bundle.json", bundle.model_dump(mode="json")),
                           (path / "plan.json", plan), (path / "input/plan.json", plan)):
            _write(dest, data)
        # Create persistent mutation lock before any read-only inspection.
        with file_lock(path / "mutation.lock"):
            pass
        pending = [a.model_dump(mode="json") for a in bundle.contract.assumptions if a.source == "needs_confirmation"]
        integrity.append(path, "prepared", bundle_sha256=integrity.file_sha256(path / "bundle.json"),
                         plan_sha256=integrity.file_sha256(path / "plan.json"), input_files=_tree(path / "input"),
                         pending_assumptions=[a["parameter"] for a in pending], lint_warnings=info["warnings"],
                         estimate=info["estimate"], code_sha256=plan["code_sha256"])
        if parent:
            integrity.append(parent_path, "child_prepared", child=run_id)
        _state(path, "prepared")
        return {"run_id": run_id, "contract_sha256": plan["contract_sha256"], "case_sha256": plan["case_sha256"],
                "lineage": lineage, "assumptions_needing_confirmation": pending,
                "authority": "frozen", "lint_warnings": info["warnings"], "estimate": info["estimate"]}


def _metric(value: bool, source: str) -> Metric:
    return Metric(value=value, unit="1", source=source)


def _build_evidence(bundle: CaseBundle, plan: dict, raw: dict | None, host: dict) -> Evidence:
    errors = []
    raw = raw or {}
    metrics = {name: Metric.model_validate(value) for name, value in raw.get("metrics", {}).items()}

    def attested(name: str) -> bool:
        metric = metrics.get(name)
        return (metric is not None and metric.status == "measured"
                and metric.unit == "1" and metric.value is True)

    identity = all(raw.get(key) == plan[key] for key in (
        "run_id", "contract_sha256", "case_sha256", "bundle_sha256", "code_sha256"))
    identity = identity and raw.get("runtime", {}).get("observation_mode") == "linux"
    observed = raw.get("runtime", {}).get("limits", {})
    from ..worker import _limits_errors

    limits = (host.get("bounded_executor") is True and host.get("container_exit") == 0
              and host.get("execution_stopped") is True
              and not host.get("timed_out") and observed.get("source") == "linux-procfs-sysfs"
              and raw.get("runtime", {}).get("limits_enforced") is True
              and attested("runtime.limits_enforced") and not _limits_errors(observed, bundle.budget))
    matches = identity and attested("runtime.input_matches")
    code_matches = identity and attested("worker.code_matches")
    metrics["runtime.input_matches"] = _metric(matches and code_matches, "host verified frozen input/code identities; native worker before/after hashes")
    metrics["worker.code_matches"] = _metric(code_matches, "host and executed worker source digests")
    metrics["runtime.limits_enforced"] = _metric(limits, "bounded parent launch plus native worker cgroup/security observations")
    metrics["execution.output_budget_ok"] = _metric(host["output_bytes"] <= bundle.budget.max_output_mb * _MIB,
                                                     "exact post-run artifact bytes; not live quota")
    energy = metrics.get("energy.max_imbalance_relative")
    if energy and energy.status == "measured" and type(energy.value) in (int, float) and energy.unit == "1":
        metrics["energy.balance_ok"] = _metric(0 <= energy.value <= bundle.diagnostics.energy_tolerance,
                                                "host recomputed maximum independent Fourier closure against frozen tolerance")
    else:
        metrics["energy.balance_ok"] = Metric(value=None, unit="1", status="missing", source="independent Fourier closure unavailable")
    algebraic = metrics.get("energy.max_algebraic_imbalance_relative")
    if algebraic and algebraic.status == "measured" and type(algebraic.value) in (int, float) and algebraic.unit == "1":
        metrics["energy.algebraic_balance_ok"] = _metric(
            0 <= algebraic.value <= bundle.diagnostics.algebraic_energy_tolerance,
            "host recomputed separate maximum algebraic closure against frozen tolerance")
    else:
        metrics["energy.algebraic_balance_ok"] = Metric(value=None, unit="1", status="missing", source="algebraic closure unavailable")
    if (host.get("container_exit") != 0 or host.get("timed_out")
            or host.get("execution_stopped") is not True):
        metrics["execution.solver_ok"] = _metric(False, "whole-worker process failed or exceeded its time budget")
    if not raw:
        errors.append("worker produced no native evidence packet")
    errors.extend(raw.get("errors", []))
    if not identity:
        errors.append("worker identity or production observation provenance does not match the frozen plan")
    if host.get("protocol_errors"):
        errors.extend(host["protocol_errors"])
    metrics.update(compute(bundle.diagnostics.derived, metrics))
    return Evidence(run_id=plan["run_id"], origin="native", solver_invoked=raw.get("solver_invoked") is True,
                    contract_sha256=plan["contract_sha256"], case_sha256=plan["case_sha256"],
                    metrics=metrics, errors=errors,
                    artifacts={k: v for k, v in raw.get("artifacts", {}).items() if isinstance(v, str)},
                    runtime={**raw.get("runtime", {}), **host})


def _ruling(st: dict, proposal_data: dict) -> dict:
    proposal = Proposal.model_validate(proposal_data)
    bundle, plan = st["bundle"], st["plan"]
    cells = st["evidence"].metrics.get("mesh.cells")
    ruling = rule(st["assessment"], proposal, attempts_used=plan["attempt"], max_attempts=bundle.budget.max_attempts,
                  cells=cells.value if cells and type(cells.value) in (int, float) else None,
                  max_cells=bundle.budget.max_cells, dimensions=bundle.problem.mesh.dimensions,
                  known_evidence=set(st["evidence"].metrics))
    result = {"action": proposal.action, "proposal": proposal.model_dump(mode="json"), **ruling.model_dump(mode="json")}
    if proposal.action == "REDUCE_TIME_STEP" and bundle.problem.time is None:
        result.update(approved=False, reasons=[*result["reasons"], "a steady problem has no physical time step"])
    return result


def _final(st: dict) -> dict:
    a, ruling = st["assessment"], st["ruling"]
    if ruling and ruling.get("terminal_verdict") and ruling["approved"]:
        verdict = Verdict(ruling["terminal_verdict"])
    elif ruling and not ruling["approved"]:
        verdict = Verdict.INCONCLUSIVE
    else:
        verdict = Verdict.INCONCLUSIVE if a.verdict == Verdict.CORRECT_AND_RERUN else a.verdict
    return {"run_id": st["plan"]["run_id"], "final_verdict": verdict.value,
            "live_acceptance": verdict == Verdict.ACCEPT and a.live_acceptance,
            "scientific_verdict": a.verdict.value, "ruling": ruling}


def verified(run_id: str) -> dict:
    """Read/recompute without initializing directories, keys, or absent locks."""
    path = run_dir(run_id)
    key = integrity.key_path()
    for item in (path / "journal.jsonl", path / "journal.lock", key, key.with_name(key.name + ".lock")):
        if not item.is_file():
            raise IntegrityError("journal, signing key or persistent lock missing; inspection cannot initialize it")
    records = integrity.verify_journal(path)
    prep = records[0]
    if prep["event"] != "prepared":
        raise IntegrityError("journal does not begin with preparation")
    integrity.require_file(path / "bundle.json", prep.get("bundle_sha256"), "frozen bundle")
    integrity.require_file(path / "plan.json", prep.get("plan_sha256"), "frozen plan")
    bundle, plan = CaseBundle.model_validate(_read(path / "bundle.json")), _read(path / "plan.json")
    if (plan["run_id"] != run_id or sha256_json(bundle.contract) != plan["contract_sha256"]
            or sha256_json(bundle.problem) != plan["case_sha256"] or sha256_json(bundle) != plan["bundle_sha256"]
            or sha256_json(bundle.budget) != sha256_json(plan["budget"])):
        raise IntegrityError("frozen plan and bundle identity differ")
    if _tree(path / "input") != prep.get("input_files"):
        raise IntegrityError("staged inputs changed after preparation")
    st = {"path": path, "records": records, "prepared": prep, "bundle": bundle, "plan": plan,
          "pending": list(prep.get("pending_assumptions", [])), "started": False, "queued": False,
            "children": [], "assessment": None, "evidence": None, "assessed": None, "ruling": None, "final": None,
                        "execution_unconfirmed": None, "queue_request": None, "queue_failure": None}
    for event in records[1:]:
        kind = event["event"]
        if kind == "assumptions_confirmed":
            if st["started"] or st["queued"]:
                raise IntegrityError("confirmation recorded after execution was queued")
            items = [Confirmation.model_validate(c) for c in event["confirmations"]]
            if len({c.parameter for c in items}) != len(items) or any(c.parameter not in st["pending"] for c in items):
                raise IntegrityError("confirmation does not match a pending assumption")
            st["pending"] = [p for p in st["pending"] if p not in {c.parameter for c in items}]
        elif kind == "execution_queued":
            if st["queued"] or st["started"] or st["pending"]:
                raise IntegrityError("invalid duplicate or unconfirmed queue request")
            st["queued"] = True
            st["queue_request"] = event["seq"]
            st["queue_failure"] = None
        elif kind == "execution_queue_failed":
            if (not st["queued"] or st["started"] or st["assessed"]
                    or type(event.get("queue_seq")) is not int
                    or event["queue_seq"] != st["queue_request"]
                    or event.get("child_created") is not False
                    or event.get("failure_stage") not in {"log_open", "process_create"}
                    or event.get("launch_error") != "OSError"):
                raise IntegrityError("invalid detached process-creation failure")
            st["queued"] = False
            st["queue_request"] = None
            st["queue_failure"] = event
        elif kind == "execution_started":
            if st["started"] or st["pending"]:
                raise IntegrityError("duplicate or unconfirmed execution")
            st["started"] = True
            st["queue_failure"] = None
        elif kind == "execution_unconfirmed":
            host = event.get("runtime_host")
            if (not st["started"] or st["assessed"] or st["execution_unconfirmed"] is not None
                    or not isinstance(host, dict) or host.get("execution_stopped") is not False):
                raise IntegrityError("invalid or duplicate unconfirmed execution")
            st["execution_unconfirmed"] = host
        elif kind == "assessed":
            if not st["started"] or st["assessed"] or st["execution_unconfirmed"] is not None:
                raise IntegrityError("invalid or duplicate worker assessment")
            if _tree(path / "output") != event["output_files"]:
                raise IntegrityError("native worker artifacts changed after assessment")
            raw = _read(path / "output/evidence.json") if event["raw_present"] else None
            evidence = _build_evidence(bundle, plan, raw, event["runtime_host"])
            assessment = assess(bundle.contract, evidence)
            if sha256_json(evidence) != event["evidence_sha256"] or sha256_json(assessment) != event["assessment_sha256"]:
                raise IntegrityError("recomputed evidence or assessment differs from its pinned signed record")
            st.update(evidence=evidence, assessment=assessment, assessed=event)
        elif kind == "ruling":
            if not st["assessment"] or st["ruling"] or st["final"]:
                raise IntegrityError("invalid or duplicate action ruling")
            computed = _ruling(st, event["record"]["proposal"])
            if computed != event["record"]:
                raise IntegrityError("action ruling differs from deterministic recomputation")
            st["ruling"] = computed
        elif kind == "finalized":
            if not st["assessment"] or st["final"]:
                raise IntegrityError("invalid or duplicate finalization")
            computed = _final(st)
            if computed != event["record"]:
                raise IntegrityError("final verdict differs from deterministic recomputation")
            st["final"] = computed
        elif kind == "child_prepared":
            if st["children"] or not st["ruling"] or not st["ruling"]["approved"] or st["ruling"]["action"] not in _CORRECTIONS:
                raise IntegrityError("invalid or duplicate correction child")
            st["children"].append(event["child"])
        else:
            raise IntegrityError(f"unsupported journal event {kind}")
    return st


def confirm(run_id: str, confirmations: list[dict]) -> dict:
    path = run_dir(run_id)
    with file_lock(path / "mutation.lock"):
        st = verified(run_id)
        if st["started"] or st["queued"]:
            raise PermissionError("confirmations must precede queued execution")
        items = [Confirmation.model_validate(c) for c in confirmations]
        if not items or len({c.parameter for c in items}) != len(items) or any(c.parameter not in st["pending"] for c in items):
            raise ValueError("supply unique confirmations of currently pending assumptions only")
        integrity.append(path, "assumptions_confirmed", confirmations=[c.model_dump(mode="json") for c in items])
        return {"run_id": run_id, "still_pending": verified(run_id)["pending"]}


def container_runtime() -> str:
    selected = config.load()["runtime"]
    if selected != "auto":
        found = shutil.which(selected)
        if found:
            return found
        raise RuntimeError("configured container executable is unavailable; operator installation is separate")
    for name in ("podman", "docker"):
        if found := shutil.which(name):
            return found
    raise RuntimeError("an operator-installed, running Podman or Docker engine is required")


def image() -> str:
    return config.load()["image"]


def _container_argv(rt: str, path: Path, out: Path, budget: dict, image_id: str) -> list[str]:
    return [rt, "run", "--rm", "--pull", "never", "--name", f"pt-{path.name}",
            "--network", "none", "--read-only", "--user", "10001:10001", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--pids-limit", "4096", "--cpus", str(budget["cpus"]),
            "--memory", f"{budget['memory_mb']}m", "--memory-swap", f"{budget['memory_mb']}m",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m", "-e", "HOME=/tmp",
            "-v", f"{path / 'input'}:/input:ro", "-v", f"{out}:/output:rw", image_id,
            "python", "-m", "discovery_thermal.worker", "/input", "/output"]


def _terminate_process_tree(process, cleanup_command, errors: list[dict]) -> bool:
    """Confirm an owned launcher tree, never infer it from a parent's exit.

    A Windows PID whose owned process handle already reports exit must not be
    targeted: it may be reused, and surviving helpers are not disproved by that
    parent's exit. POSIX launchers own a session/process group, so descendants
    can still be targeted even when the group leader has exited.
    """
    if os.name == "nt":
        try:
            exited = process.poll() is not None
        except OSError as exc:
            errors.append({"stage": "process-tree", "error": type(exc).__name__})
            return False
        if exited:
            errors.append({"stage": "process-tree", "error": "parent-exited-before-tree-confirmation"})
            return False
        result = cleanup_command("process-tree", [
            "taskkill", "/PID", str(process.pid), "/T", "/F"])
        return result is not None and result.returncode == 0
    try:
        os.killpg(process.pid, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return True
    except OSError as exc:
        errors.append({"stage": "process-tree", "error": type(exc).__name__})
        return False


def _launch(path: Path, plan: dict, rt: str | None, image_id: str) -> dict:
    """Bound the worker wait, independently attempt cleanup, preserve uncertainty.

    Cleanup has no exact deadline and is never evidence of a successful solve.
    If process-tree shutdown or container removal remains unconfirmed, callers
    must not snapshot an output directory that a worker could still mutate.
    """
    output = path / "output"
    argv = (_container_argv(rt, path, output, plan["budget"], image_id) if rt else
            [sys.executable, "-m", "discovery_thermal.worker", str(path / "input"), str(output)])
    selected_image = image() if rt else "platform-container"
    env = os.environ.copy()
    # A worker neither receives nor needs host signing-key or config selectors.
    for key in list(env):
        if key.startswith(("DISCOVERY_THERMAL_", "DISCOVERY_PHYSICS_")):
            env.pop(key)
    started = time.monotonic()
    timed_out = False
    process_reaped = False
    tree_stopped = True
    container_absent = rt is None
    cleanup_errors = []
    launch_error = None
    process = None

    def cleanup_command(stage: str, command: list[str]):
        try:
            result = subprocess.run(command, capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            cleanup_errors.append({"stage": stage, "error": type(exc).__name__})
            return None
        if result.returncode != 0:
            cleanup_errors.append({"stage": stage, "error": "nonzero-exit", "exit_code": result.returncode})
        return result

    with (path / "worker.log").open("xb") as log:
        try:
            process = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL, env=env, close_fds=True,
                                       start_new_session=os.name != "nt")
        except OSError as exc:
            # Popen failed before it returned an owned executor. There are no
            # worker artifacts to trust, but a normal failure can be assessed.
            launch_error = type(exc).__name__
        if process is not None:
            try:
                process.wait(timeout=plan["budget"]["wall_seconds"])
                process_reaped = True
            except (OSError, subprocess.SubprocessError) as exc:
                timed_out = isinstance(exc, subprocess.TimeoutExpired)
                if not timed_out:
                    cleanup_errors.append({"stage": "worker-wait", "error": type(exc).__name__})
                # Keep the launcher parent available while its helper tree is
                # traversed. Runtime-first kill asynchronously ends the Podman
                # client and races taskkill's lookup of that same Windows PID.
                tree_stopped = _terminate_process_tree(process, cleanup_command, cleanup_errors)
                if rt:
                    cleanup_command("runtime-kill", [rt, "kill", f"pt-{path.name}"])
                if not tree_stopped:
                    try:
                        process.kill()
                    except OSError as error:
                        cleanup_errors.append({"stage": "process-kill", "error": type(error).__name__})
                try:
                    process.wait(timeout=30)
                    process_reaped = True
                except (OSError, subprocess.SubprocessError) as error:
                    cleanup_errors.append({"stage": "reap", "error": type(error).__name__})
            finally:
                if rt:
                    removed = cleanup_command("container-remove", [rt, "rm", "-f", f"pt-{path.name}"])
                    container_absent = removed is not None and removed.returncode == 0
                    if not container_absent:
                        # --rm can win the race with explicit removal. One
                        # exact-name inventory distinguishes absence from an
                        # unavailable engine, without polling or trusting labels.
                        found = cleanup_command("container-inspect", [
                            rt, "ps", "--all", "--filter", f"name=^pt-{path.name}$", "--format", "{{.ID}}"])
                        container_absent = found is not None and found.returncode == 0 and not found.stdout.strip()
                        if found is not None and found.returncode == 0 and found.stdout.strip():
                            cleanup_errors.append({"stage": "container-inspect", "error": "container-still-present"})
    stopped = process is None or (process_reaped and tree_stopped and container_absent)
    return {"container_exit": process.returncode if process is not None else None, "timed_out": timed_out,
            "process_reaped": process_reaped, "execution_stopped": stopped, "cleanup_errors": cleanup_errors,
            **({"launch_error": launch_error} if launch_error else {}),
            "wall_s": round(time.monotonic() - started, 6), "image": selected_image,
            "image_id": image_id, "bounded_executor": process is not None,
            "executor": "container" if rt else "platform-child",
            "wall_cap_scope": "entire worker process including writes; queue and prelaunch inspection excluded",
            "resource_limits": "observed by worker, not inferred from requested flags", "mpi_ranks": 1}


def _assess_run(path: Path, plan: dict, host: dict) -> dict:
    if host.get("execution_stopped") is not True:
        raise IntegrityError("worker shutdown is unconfirmed; output must not be read or pinned")
    output = path / "output"
    _state(path, "assessing")
    files = _tree(output)
    raw = _read(output / "evidence.json") if "evidence.json" in files else None
    protocol_errors = []
    if raw is not None:
        signature = output / "evidence.sha256"
        if (not signature.is_file()
                or signature.read_text(encoding="ascii").strip() != files["evidence.json"]):
            protocol_errors.append("worker packet checksum is missing or invalid")
    host = {**host, "output_bytes": sum((output / name).stat().st_size for name in files),
            "protocol_errors": protocol_errors}
    host["output_mb"] = host["output_bytes"] / _MIB
    bundle = CaseBundle.model_validate(_read(path / "bundle.json"))
    evidence = _build_evidence(bundle, plan, raw, host)
    assessment = assess(bundle.contract, evidence)
    _write(path / "evidence.json", evidence.model_dump(mode="json"))
    _write(path / "assessment.json", assessment.model_dump(mode="json"))
    with (path / "report.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(render(bundle, plan, evidence, assessment))
    integrity.append(path, "assessed", evidence_sha256=sha256_json(evidence),
                     assessment_sha256=sha256_json(assessment), output_files=files,
                     raw_present=raw is not None, runtime_host=host, code_sha256=code_sha())
    _state(path, "done", verdict=assessment.verdict.value)
    return summary(plan["run_id"])


def execute(run_id: str, *, detach: bool = False, _queued: bool = False, _platform: bool = False) -> dict:
    path = run_dir(run_id)
    with file_lock(path / "mutation.lock"):
        st = verified(run_id)
        if st["started"] or st["assessed"] or (st["queued"] and not _queued):
            raise PermissionError("execution already queued/started; never duplicate or silently retry")
        if st["pending"]:
            raise PermissionError(f"user confirmations are required before execution: {st['pending']}")
        if _queued and not st["queued"]:
            raise PermissionError("no recorded detached execution request")
        if code_sha() != st["plan"]["code_sha256"]:
            raise IntegrityError("source changed after freezing; prepare a new disclosed lineage")
        cfg = config.load()
        if cfg["allow_unenforced_limits"]:
            raise PermissionError("thermal execution has no unenforced-limits fallback; operator action required")
        if detach:
            if _platform:
                raise ValueError("platform actions cannot detach their owned child worker")
            queued = integrity.append(path, "execution_queued")
            prior_requests = any(row["event"] == "execution_queued" for row in st["records"])
            log_path = path / (f"execute-queue-{queued['seq']}.log" if prior_requests else "execute.log")
            child, failure_stage = None, "log_open"
            try:
                with log_path.open("xb") as log:
                    failure_stage = "process_create"
                    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
                    child = subprocess.Popen([sys.executable, "-m", "discovery_thermal.cli", "execute", run_id, "--_queued"],
                                             stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                             creationflags=flags, start_new_session=os.name != "nt", close_fds=True)
            except OSError:
                # Only a failed creation with no returned child permits this
                # replayable rollback. Never unqueue uncertain child ownership.
                if child is not None:
                    raise
                integrity.append(path, "execution_queue_failed", queue_seq=queued["seq"],
                    failure_stage=failure_stage, launch_error="OSError", child_created=False)
                _state(path, "queue_failed")
                raise
            _state(path, "queued", pid=child.pid)
            return {"run_id": run_id, "state": "queued", "pid": child.pid,
                    "note": "Inspect status on demand. A saved queue label does not prove a live process."}
        rt, image_id = None, "platform-container-unqualified"
        if not _platform:
            rt = container_runtime()
            inspected = subprocess.run([rt, "image", "inspect", image(), "--format", "{{.Id}}"],
                                       capture_output=True, text=True, timeout=60, check=False)
            image_id = inspected.stdout.strip()
            if inspected.returncode or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", image_id):
                raise RuntimeError("matching thermal worker image is not installed; no build or pull attempted")
        slots = config.slot_directory()
        with slot(slots, cfg["max_concurrent_runs"], cfg["queue_timeout_s"]):
            if any(slots.glob("thermal-execution-unconfirmed-*.json")):
                raise PermissionError("an earlier thermal execution has unconfirmed shutdown; "
                                      "operator inspection is required before any new worker")
            (path / "output").mkdir(exist_ok=False)
            integrity.append(path, "execution_started", executor="platform-child" if _platform else "container",
                             runtime=rt, image_id=image_id)
            _state(path, "running", container=f"pt-{run_id}")
            try:
                host = _launch(path, st["plan"], rt, image_id)
            except Exception as exc:
                # An unexpected launcher failure does not establish that its
                # executor stopped. Never turn partial/mutable output into a
                # pinned assessment, even if a plausible packet already exists.
                host = {"container_exit": None, "timed_out": isinstance(exc, subprocess.TimeoutExpired),
                        "wall_s": None, "image": image() if rt else "platform-container", "image_id": image_id,
                        "bounded_executor": False, "launch_error": type(exc).__name__, "execution_stopped": False}
            if host.get("execution_stopped") is not True:
                host = {**host, "execution_stopped": False}
                # The OS slot closes when this call returns. Persist a fail-
                # closed thermal launch barrier across results stores first;
                # never silently reuse the capacity of a possibly live worker.
                _write(slots / f"thermal-execution-unconfirmed-{run_id}.json", {
                    "run_id": run_id, "run_store": str(path.parent), "runtime_host": host,
                    "requires_operator_inspection": True})
                integrity.append(path, "execution_unconfirmed", runtime_host=host)
                _state(path, "execution_unconfirmed")
                return summary(run_id)
            return _assess_run(path, st["plan"], host)


def summary(run_id: str) -> dict:
    st = verified(run_id)
    out = {"run_id": run_id, "state": "done" if st["assessed"] else "prepared",
           "pending_assumptions": st["pending"], "verified": True,
           "contract": st["bundle"].contract.model_dump(mode="json"), "plan": st["plan"],
           "assessment": st["assessment"].model_dump(mode="json") if st["assessment"] else None,
           "metrics": {k: v.model_dump(mode="json") for k, v in st["evidence"].metrics.items()} if st["evidence"] else {},
           "runtime": st["evidence"].runtime if st["evidence"] else st["execution_unconfirmed"] or {},
           "final": st["final"], "ruling": st["ruling"],
           "journal_tip_sha256": st["records"][-1]["hash"],
           "lint_warnings": st["prepared"].get("lint_warnings", []),
           "estimate": st["prepared"].get("estimate")}
    if st["pending"]:
        out["state"] = "awaiting_confirmation"
    if st["queue_failure"] is not None:
        out.update(state="queue_failed", queue_failure={key: st["queue_failure"][key]
            for key in ("queue_seq", "failure_stage", "launch_error", "child_created")},
            liveness={"running": False, "note": "detached executor creation failed; a new explicit request is required"})
    if st["queued"] and not st["started"]:
        out.update(state="queued", liveness={"running": None, "note": "saved queue request only"})
    if st["started"] and not st["assessed"]:
        event = integrity.last(st["records"], "execution_started")
        out.update(state="execution_unconfirmed", liveness={"running": None})
        if event.get("runtime"):
            try:
                response = subprocess.run([event["runtime"], "inspect", "--format", "{{json .State}}", f"pt-{run_id}"],
                                          capture_output=True, text=True, timeout=20, check=False)
                live = json.loads(response.stdout) if response.returncode == 0 else None
                if isinstance(live, dict) and type(live.get("Running")) is bool:
                    state = ("execution_unconfirmed" if st["execution_unconfirmed"] is not None else
                             "running" if live["Running"] else "executor_not_running")
                    out.update(state=state,
                               liveness={"running": live["Running"], "source": "fresh exact-container inspection"})
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        log = st["path"] / "worker.log"
        if log.is_file():
            out["log"] = {"bytes": log.stat().st_size, "age_s": max(0, time.time() - log.stat().st_mtime)}
    return out


def propose(run_id: str, proposal_data: dict) -> dict:
    path = run_dir(run_id)
    with file_lock(path / "mutation.lock"):
        st = verified(run_id)
        if st["ruling"] or st["final"] or not st["assessed"]:
            raise PermissionError("one ruling is allowed only after assessment and before finalization")
        result = _ruling(st, proposal_data)
        integrity.append(path, "ruling", record=result)
        _write(path / "ruling.json", result)
        return {"run_id": run_id, **result}


def finalize(run_id: str) -> dict:
    path = run_dir(run_id)
    with file_lock(path / "mutation.lock"):
        st = verified(run_id)
        if st["final"]:
            return st["final"]
        if not st["assessed"]:
            raise PermissionError("an unexecuted request has no native final verdict")
        result = _final(st)
        integrity.append(path, "finalized", record=result)
        _write(path / "final_decision.json", result)
        return result


def verify(run_id: str) -> dict:
    try:
        st = verified(run_id)
    except (IntegrityError, ValueError, OSError, KeyError) as exc:
        return {"run_id": run_id, "ok": False, "error": str(exc)}
    return {"run_id": run_id, "ok": True, "records": len(st["records"]),
            "journal_tip_sha256": st["records"][-1]["hash"],
            "verdict": st["assessment"].verdict.value if st["assessment"] else None,
            "final": st["final"]["final_verdict"] if st["final"] else None}


def recommend_refinement(run_id: str) -> dict:
    """Read pinned new diagnostics; never assess, rule, stage or execute work."""
    from .refinement import recommend

    state = verified(run_id)
    record, digest = None, None
    if state["assessed"] is not None:
        digest = state["assessed"]["output_files"].get("error-indicators.json")
        if digest is not None:
            path = state["path"] / "output/error-indicators.json"
            integrity.require_file(path, digest, "error-indicators.json")
            record = _read(path)
    advice = recommend(state, record, artifact_sha256=digest)
    after = verified(run_id)
    if state["records"][-1]["hash"] != after["records"][-1]["hash"]:
        raise IntegrityError("run advanced during recommendation; no consistent advice returned")
    return advice


def export(run_id: str, destination: Path) -> dict:
    st = verified(run_id)
    destination = _safe_path(destination)
    if destination.is_relative_to(st["path"]) or any(p.casefold() == "agents" for p in destination.parts):
        raise ValueError("export must be outside native records and contribution source")
    if not verify(run_id)["ok"]:
        raise IntegrityError("cannot export unverified native records")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclude unsigned hints/logs; archive only verified inputs, journal and
    # pinned native output. Signing keys remain outside every export.
    files = [st["path"] / name for name in ("bundle.json", "plan.json", "journal.jsonl")]
    files += [st["path"] / "input" / name for name in st["prepared"]["input_files"]]
    if st["assessed"]:
        files += [st["path"] / "output" / name for name in st["assessed"]["output_files"]]
    with destination.open("xb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in files:
            archive.write(item, item.relative_to(st["path"]).as_posix())
    return {"run_id": run_id, "archive": str(destination), "sha256": integrity.file_sha256(destination),
            "note": "HMAC is not publicly verifiable; no signing key is exported."}


def capabilities() -> dict:
    return {"agent": "phy-thermal", "adapter": "scikit-fem12", "backend_version": "12.0.2",
            "solver": "heat", "dimensions": [1, 2, 3], "elements": "conforming P1 simplex",
            "physics": ["steady/transient conduction", "fitted multiple materials", "diagonal anisotropy",
                        "linear temperature-dependent conductivity in a declared range", "volumetric heat sources",
                        "prescribed temperature/flux", "Robin convection", "gray reservoir radiation"],
            "unsupported": ["resolved fluid flow or conjugate CFD", "phase change", "finite contact jumps",
                            "moving meshes", "enclosure/view-factor radiation", "arbitrary user code or expressions"],
            "acceptance": "frozen deterministic contract plus independently measured Fourier energy closure",
            "error_control": "advisory cell residual, internal normal-flux jump and natural-boundary mismatch; no certified error bound",
            "refinement_advice": "read-only recommend-refinement with pinned diagnostics and bounded nested tensor midpoints; no automatic execution",
            "runtime": "local production requires an operator-installed bounded Linux container; no native host fallback",
            "qualification": "capability declaration is not deployment or Scientific Researcher dispatch evidence"}