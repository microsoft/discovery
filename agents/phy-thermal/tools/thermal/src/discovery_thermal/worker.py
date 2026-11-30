"""Keyless, data-only numerical worker: ``python -m discovery_thermal.worker IN OUT``.

IN contains a complete, model-dumped frozen ``bundle.json`` and ``plan.json``.
Only those two input files are read; operator configuration and environment
overrides cannot authorize an unenforced run. OUT must be a fresh, separate
directory (an existing empty container mountpoint is fine). All files use
exclusive creation. The trusted parent must pin the whole output tree and apply
a hard timeout to the *entire process*, including startup, assembly and writes.
The monotonic solver deadline is cooperative, not a hard timeout or live quota.
A hard kill, unsafe destination or failed filesystem can prevent final evidence.

``execute`` returns the raw packet after writing canonical ``evidence.json`` and
its SHA-256 plus newline in ``evidence.sha256``. ``runtime.exit_code`` is 2 for
invalid/changed inputs or code, blocked isolation/resource preflight, or worker
I/O/protocol failures; it is 0 for a valid numerical packet, even when numerical
execution, convergence or the post-run output-size assessment failed. A readable
plan is retained in failure evidence; an unreadable plan gets empty identities.
Unsafe/nonfresh destinations raise rather than overwrite existing evidence.

``observe_limits(root=fixture_root, proc=fixture_proc)`` and explicit
``execute(..., observations=...)`` are development APIs, visibly labelled in the
packet. ``main`` never supplies either override. They are not native isolation
attestations. Production observations inspect Linux procfs/sysfs without changing
host settings, opening network connections, or reading credentials/configuration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import re
import socket
import stat
import sys
import time
from contextlib import ExitStack
from copy import deepcopy
from importlib import metadata
from pathlib import Path, PurePosixPath

from .core.hashing import canonical_json, sha256_json
from .core.models import Metric
from .identity import code_sha
from .thermal.models import CaseBundle, ThermalBudget

_MIB = 1024**2
_PLAN_MAX_BYTES = _MIB
_EVIDENCE_HEADROOM = 4096
_HASH_KEYS = ("contract_sha256", "case_sha256", "bundle_sha256", "code_sha256")
_CAPS = {"max_attempts", "wall_seconds", "cpus", "memory_mb", "max_cells",
         "max_output_mb", "mpi_ranks"}
_HEX = re.compile(r"[0-9a-f]{64}\Z")


def _positive_int(text: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,19}", text):
        raise ValueError("expected a positive kernel integer")
    return int(text)


def _posix_path(text: str) -> PurePosixPath:
    if not text.startswith("/") or ".." in text.split("/") or "\x00" in text:
        raise ValueError("invalid absolute kernel path")
    return PurePosixPath(text)


def _mounts(proc: Path) -> list[dict]:
    mounts = []
    for line in (proc / "self/mountinfo").read_text(encoding="utf-8").splitlines():
        left, right = line.split(" - ", 1)
        fields, filesystem = left.split(), right.split()
        if len(fields) < 6 or len(filesystem) < 3:
            raise ValueError("incomplete mountinfo record")

        def unescape(text: str) -> str:
            return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), text)

        mounts.append({"root": _posix_path(unescape(fields[3])),
                       "path": _posix_path(unescape(fields[4])),
                       "options": fields[5].split(","), "type": filesystem[0]})
    if not mounts:
        raise ValueError("mountinfo is empty")
    return mounts


def _at(root: Path, path: PurePosixPath) -> Path:
    return root.joinpath(*path.parts[1:])


def _cpuset_count(text: str) -> int:
    intervals = []
    for item in text.split(","):
        if not re.fullmatch(r"[0-9]+(?:-[0-9]+)?", item):
            raise ValueError("invalid effective cpuset")
        ends = [int(n) for n in item.split("-")]
        lo, hi = ends[0], ends[-1]
        if hi < lo:
            raise ValueError("reversed effective cpuset")
        intervals.append((lo, hi))
    previous, count = -1, 0
    for lo, hi in sorted(intervals):
        if lo <= previous:
            raise ValueError("overlapping effective cpuset")
        count += hi - lo + 1
        previous = hi
    return count


def _observe_cgroup(root: Path, proc: Path, mounts: list[dict]) -> dict:
    entries = [line.split(":", 2) for line in
               (proc / "self/cgroup").read_text(encoding="utf-8").splitlines()]
    unified = [entry[2] for entry in entries
               if len(entry) == 3 and entry[0] == "0" and entry[1] == ""]
    if len(unified) != 1:
        raise ValueError("one unified cgroup v2 membership is required")
    membership = _posix_path(unified[0])
    candidates = []
    for mount in mounts:
        if mount["type"] != "cgroup2":
            continue
        if membership.is_relative_to(mount["root"]):
            relative = membership.relative_to(mount["root"])
        elif membership == PurePosixPath("/"):
            # A private cgroup namespace can expose the container's own root
            # at the mountpoint while mountinfo retains a non-/ mount root.
            relative = PurePosixPath(".")
        else:
            continue
        candidates.append((len(mount["root"].parts), mount, mount["path"] / relative))
    if not candidates:
        raise ValueError("membership cannot be resolved through a cgroup2 mount")
    _, mount, leaf = max(candidates, key=lambda item: item[0])
    quotas, memories, pids, hierarchy = [], [], [], []
    current = leaf
    while True:
        row = {"path": str(current)}
        for filename, values in (("cpu.max", quotas), ("memory.max", memories),
                                 ("pids.max", pids)):
            try:
                text = (_at(root, current) / filename).read_text(encoding="ascii").strip()
            except FileNotFoundError:
                # The true cgroupfs root need not have controller limit files.
                # A missing leaf is never treated as enforced, however.
                if current != leaf and current == mount["path"]:
                    row[filename] = None
                    continue
                raise ValueError(f"{filename} is unavailable") from None
            row[filename] = text
            if filename == "cpu.max":
                parts = text.split()
                if len(parts) != 2:
                    raise ValueError("malformed cpu.max")
                period = _positive_int(parts[1])
                if parts[0] != "max":
                    values.append(_positive_int(parts[0]) / period)
            elif text != "max":
                values.append(_positive_int(text))
        hierarchy.append(row)
        if current == mount["path"]:
            break
        current = current.parent
    quota = min(quotas) if quotas else None
    cpuset_file = _at(root, leaf) / "cpuset.cpus.effective"
    cpuset = (_cpuset_count(cpuset_file.read_text(encoding="ascii").strip())
              if cpuset_file.exists() else None)
    # A finite cpuset alone does not excuse an unlimited CPU quota. Hidden
    # ancestors can only tighten these observed visible-hierarchy upper bounds.
    cpus = min(quota, cpuset) if quota is not None and cpuset is not None else quota
    return {"cgroup_version": 2, "cgroup_membership": str(membership),
            "cgroup_mount_root": str(mount["root"]), "cgroup_mountpoint": str(mount["path"]),
            "cgroup_hierarchy": hierarchy, "cpu_quota_cpus": quota, "cpuset_cpus": cpuset,
            "cpus": cpus, "memory_bytes": min(memories) if memories else None,
            "pids": min(pids) if pids else None,
            "limit_scope": "visible hierarchy upper bounds; hidden ancestors may tighten"}


def _observe_status(proc: Path) -> dict:
    entries: dict[str, list[str]] = {}
    for line in (proc / "self/status").read_text(encoding="ascii").splitlines():
        key, separator, value = line.partition(":")
        if separator and key in {"Uid", "CapEff", "NoNewPrivs"}:
            if key in entries:
                raise ValueError("duplicate process security metadata")
            entries[key] = value.split()
    uid = entries["Uid"]
    caps, privileges = entries["CapEff"], entries["NoNewPrivs"]
    if (len(uid) != 4 or any(not re.fullmatch(r"[0-9]+", n) for n in uid)
            or len(caps) != 1 or not re.fullmatch(r"[0-9a-fA-F]{1,16}", caps[0])
            or len(privileges) != 1 or privileges[0] not in {"0", "1"}):
        raise ValueError("malformed process security metadata")
    effective = int(caps[0], 16)
    return {"uids": [int(n) for n in uid], "cap_eff": effective,
            "no_new_privs": int(privileges[0]), "network_capability": effective != 0}


def _observe_network(root: Path, *, corroborate: bool) -> dict:
    interfaces = []
    for entry in sorted((root / "sys/class/net").iterdir()):
        state = (entry / "operstate").read_text(encoding="ascii").strip()
        flags_text = (entry / "flags").read_text(encoding="ascii").strip()
        if not re.fullmatch(r"0x[0-9a-fA-F]+", flags_text):
            raise ValueError("invalid network interface flags")
        flags = int(flags_text, 16)
        if state not in {
            "unknown", "notpresent", "down", "lowerlayerdown", "testing", "dormant", "up"}:
            raise ValueError("invalid network operstate")
        interfaces.append({"name": entry.name, "operstate": state, "flags": flags,
                           "loopback": bool(flags & 8), "up": bool(flags & 1) or state == "up"})
    if not interfaces:
        raise ValueError("network interface inventory is unavailable")
    if corroborate:
        if {name for _, name in socket.if_nameindex()} != {item["name"] for item in interfaces}:
            raise ValueError("socket/sysfs interface inventories disagree")
    active = [item["name"] for item in interfaces if item["up"] and not item["loopback"]]
    return {"interfaces": interfaces, "non_loopback_up": active, "isolated": not active,
            "socket_inventory": "matched" if corroborate else "fixture: not queried",
            "scope": "interface/security observation; parent must attest network=none"}


def observe_limits(root: Path | None = None, proc: Path | None = None) -> dict:
    """Observe, never configure, isolation. ``root`` is an entire fixture filesystem.

    Absolute mountinfo paths are rebased below ``root``; ``proc`` optionally
    selects a separate procfs fixture. Only the default call also corroborates
    real interface names with ``socket.if_nameindex`` (no traffic probe).
    Unavailable or malformed observations are returned as errors, not guessed.
    """
    native = root is None and proc is None
    observed = {"source": "linux-procfs-sysfs" if native else "fixture-procfs-sysfs",
                "errors": []}
    if native and not sys.platform.startswith("linux"):
        observed["errors"].append("Linux procfs/sysfs observations are required")
        return observed
    root = Path("/") if root is None else Path(root)
    proc = root / "proc" if proc is None else Path(proc)
    mounts = None
    try:
        mounts = _mounts(proc)
        root_mounts = [mount for mount in mounts if mount["path"] == PurePosixPath("/")]
        if not root_mounts:
            raise ValueError("root mount is unavailable")
        observed["root_read_only"] = all("ro" in mount["options"] and "rw" not in mount["options"]
                                         for mount in root_mounts)
    except (OSError, ValueError, UnicodeError):
        observed["errors"].append("root mount metadata is unavailable or malformed")
    try:
        if mounts is None:
            raise ValueError("mountinfo is unavailable")
        observed.update(_observe_cgroup(root, proc, mounts))
    except (OSError, ValueError, UnicodeError, OverflowError):
        observed["errors"].append("cgroup v2 limits are unavailable or malformed")
    try:
        observed.update(_observe_status(proc))
    except (OSError, KeyError, ValueError, UnicodeError):
        observed["errors"].append("process security metadata is unavailable or malformed")
    try:
        observed["network"] = _observe_network(root, corroborate=native)
    except (OSError, ValueError, UnicodeError):
        observed["errors"].append("network isolation observations are unavailable or malformed")
    return observed


def _limits_errors(observed: dict, budget: ThermalBudget | None) -> list[str]:
    errors = list(observed.get("errors", []))
    if type(observed.get("cgroup_version")) is not int or observed["cgroup_version"] != 2:
        errors.append("cgroup v2 is required")
    for key, maximum, label in (
            ("cpus", budget.cpus if budget else None, "CPU"),
            ("memory_bytes", budget.memory_mb * _MIB if budget else None, "memory"),
            ("pids", 4096, "PIDs")):
        value = observed.get(key)
        valid = type(value) in (int, float) and math.isfinite(value) and value > 0
        if key != "cpus":
            valid = valid and type(value) is int
        if not valid:
            errors.append(f"{label} effective limit is unavailable, invalid or unlimited")
        elif maximum is None or value > maximum:
            errors.append(f"{label} effective limit exceeds the frozen cap or its cap is invalid")
    uids = observed.get("uids")
    if (not isinstance(uids, list) or len(uids) != 4
            or any(type(n) is not int or n <= 0 for n in uids)):
        errors.append("all process UIDs must be non-root")
    if type(observed.get("cap_eff")) is not int or observed["cap_eff"] != 0:
        errors.append("CapEff must be zero")
    if type(observed.get("no_new_privs")) is not int or observed["no_new_privs"] != 1:
        errors.append("NoNewPrivs must be one")
    if observed.get("root_read_only") is not True:
        errors.append("the actual root mount must be read-only")
    network = observed.get("network")
    if not isinstance(network, dict):
        network = {}
    if (network.get("isolated") is not True or network.get("non_loopback_up") != []
            or observed.get("network_capability") is not False):
        errors.append("network isolation requires no UP non-loopback interfaces "
                      "and no capabilities")
    return errors


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _checked_path(path: Path) -> Path:
    path = Path(path)
    if ".." in path.parts:
        raise ValueError("data paths must not contain parent traversal")
    path = Path(os.path.abspath(path))
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if _is_link(info):
            raise ValueError("data paths must not traverse symlinks, junctions or reparse points")
        if item != path and not stat.S_ISDIR(info.st_mode):
            raise ValueError("data path parent is not a directory")
    return path


def _destination(input_dir: Path, output_dir: Path) -> Path:
    input_dir = _checked_path(input_dir)
    output = _checked_path(output_dir)
    # Do not resolve links away: even an input alias must not conceal overlap.
    if output.is_relative_to(input_dir) or input_dir.is_relative_to(output):
        raise ValueError("input and output directories must be disjoint")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise FileExistsError("worker output must be a fresh, empty directory")
    output.mkdir(parents=True, exist_ok=True)
    _checked_path(output)
    return output


def _read_json(path: Path, maximum: int) -> tuple[dict, bytes]:
    path = _checked_path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
        raise ValueError("input must be a size-bounded regular JSON file")
    with path.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError("input JSON exceeds its read budget")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON object key")
            result[key] = value
        return result

    def constant(_text):
        raise ValueError("nonfinite JSON constant")

    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    if not isinstance(value, dict):
        raise ValueError("input JSON must be an object")
    return value, raw


def _input_hashes(data: dict, bundle_bytes: bytes, plan_bytes: bytes) -> dict:
    return {"contract_sha256": sha256_json(data["contract"]),
            "case_sha256": sha256_json(data["problem"]), "bundle_sha256": sha256_json(data),
            "bundle_file_sha256": hashlib.sha256(bundle_bytes).hexdigest(),
            "plan_file_sha256": hashlib.sha256(plan_bytes).hexdigest()}


def _metric(value: bool, source: str) -> dict:
    return {"value": value, "unit": "1", "status": "measured", "source": source}


def _execution_failed(packet: dict, source: str) -> None:
    for name in ("execution.completed", "execution.solver_ok"):
        packet["metrics"][name] = _metric(False, source)


def _versions() -> dict:
    result = {"distribution": "scikit-fem", "python": platform.python_version()}
    distributions = (("solver_build", "scikit-fem"), ("numpy", "numpy"), ("scipy", "scipy"))
    for key, distribution in distributions:
        try:
            result[key] = metadata.version(distribution)
        except metadata.PackageNotFoundError:
            result[key] = "unavailable"
    return result


def _output_estimate(bundle: CaseBundle) -> dict:
    mesh, transient = bundle.problem.mesh, bundle.problem.time
    nodes = (math.prod(len(axis) for axis in mesh.axes)
             if mesh.kind == "tensor" else len(mesh.points))
    cells, dimensions = mesh.estimated_cells, mesh.dimensions
    steps = max(1, math.ceil(transient.end_time_s / transient.step_s - 1e-12)) if transient else 1
    every = bundle.diagnostics.save_history_every
    records = (steps + every - 1) // every
    # Mandatory successful-output JSON syntax alone: no numerical allocation.
    # Only this deliberately low lower bound can refuse a solve. The rough
    # forecast is advisory, not a quota or a promised upper bound.
    minimum = nodes * (2 * dimensions + 4) + cells * (2 * dimensions + 8) + records * 3
    material_width = max(len(name.encode("utf-8")) for name in bundle.problem.materials)
    rough = (nodes * (32 * (dimensions + 1) + 8)
             + cells * ((dimensions + 1) * (len(str(nodes)) + 1) + material_width + 8)
             + records * (512 + 512 * len(bundle.problem.boundaries)))
    return {"minimum_solver_output_bytes": minimum, "rough_solver_output_bytes": rough}


def _solve(bundle: CaseBundle, output: Path, *, deadline: float) -> dict:
    # In production even numerical-library imports occur only after preflight.
    from .thermal.solver import solve

    return solve(bundle, output=output, deadline=deadline)


def _solver_packet(result: dict, packet: dict) -> None:
    if (not isinstance(result, dict) or type(result.get("solver_invoked")) is not bool
            or not isinstance(result.get("metrics"), dict)
            or not isinstance(result.get("errors"), list)):
        raise ValueError("invalid solver result structure")
    packet["solver_invoked"] = result["solver_invoked"]
    if len(result["metrics"]) > 2048 or len(result["errors"]) > 128:
        raise ValueError("oversized solver evidence metadata")
    for name, value in result["metrics"].items():
        if not isinstance(name, str) or not 1 <= len(name) <= 256:
            raise ValueError("invalid solver metric name")
        packet["metrics"][name] = Metric.model_validate(value).model_dump(mode="json")
    for error in result["errors"]:
        if not isinstance(error, str):
            raise ValueError("invalid solver error")
        packet["errors"].append(error[:2000])
    # Do not copy solver runtime, absolute paths, arbitrary keys or large arrays.
    result.pop("fields", None)
    result.pop("history", None)
    result.pop("error_indicators", None)  # Bounded localization stays in its pinned output artifact.


def _output_files(output: Path) -> tuple[dict, int]:
    sizes = {}
    pending = [output]
    while pending:
        directory = pending.pop()
        _checked_path(directory)
        for path in directory.iterdir():
            _checked_path(path)
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                sizes[path.relative_to(output).as_posix()] = info.st_size
            else:
                raise ValueError("worker output contains a link or nonregular artifact")
    return sizes, sum(sizes.values())


def _write_packet(packet: dict, output: Path, budget: ThermalBudget | None) -> None:
    _checked_path(output)
    for name in ("evidence.json", "evidence.sha256"):
        path = _checked_path(output / name)
        if path.exists():
            raise FileExistsError("worker evidence already exists")
    try:
        sizes, known_bytes = _output_files(output)
    except (OSError, ValueError):
        # A bad solver artifact must not suppress otherwise safe failure
        # evidence. Never follow it or claim its unknown size was measured.
        sizes, known_bytes = {}, None
        packet["errors"].append("worker artifact tree could not be safely measured")
        packet["runtime"]["exit_code"] = 2
        _execution_failed(packet, "worker artifact tree verification failed")
    for kind in ("fields", "history"):
        if f"{kind}.json" in sizes:
            packet["artifacts"][kind] = f"{kind}.json"
    if "error-indicators.json" in sizes:
        packet["artifacts"]["error_indicators"] = "error-indicators.json"
    pair = {"fields", "history"} <= packet["artifacts"].keys()
    completed = packet["metrics"]["execution.completed"]["value"] is True
    if (completed or packet["artifacts"]) and not pair:
        packet["errors"].append("solver field/history artifact pair is missing or incomplete")
        packet["runtime"]["exit_code"] = 2
        _execution_failed(packet, "worker artifact verification failed")
    indicator = packet["metrics"].get("error.indicators_complete", {})
    if indicator.get("value") is True and "error_indicators" not in packet["artifacts"]:
        packet["errors"].append("complete error-indicator measurements require their native artifact")
        packet["runtime"]["exit_code"] = 2
        _execution_failed(packet, "error-indicator artifact verification failed")
    limit = budget.max_output_mb * _MIB if budget else None
    assessment = {"known_file_bytes": sizes, "known_bytes": known_bytes,
                  "max_bytes": limit, "evidence_headroom_bytes": _EVIDENCE_HEADROOM,
                  "assessed_total_with_headroom_bytes": 0,
                  "method": "post-run files plus encoded packet, digest and headroom; "
                            "not a live quota"}
    packet["runtime"]["output_budget"] = assessment
    source = "worker pre-write size assessment; parent must recount the complete output tree"
    packet["metrics"]["execution.output_budget_ok"] = _metric(False, source)
    for _ in range(8):
        encoded_size = len(canonical_json(packet).encode("utf-8"))
        total = (known_bytes or 0) + encoded_size + 65 + _EVIDENCE_HEADROOM
        ok = known_bytes is not None and limit is not None and total <= limit
        if (total == assessment["assessed_total_with_headroom_bytes"]
                and ok == packet["metrics"]["execution.output_budget_ok"]["value"]):
            break
        assessment["assessed_total_with_headroom_bytes"] = total
        packet["metrics"]["execution.output_budget_ok"] = _metric(ok, source)
    if not packet["metrics"]["execution.output_budget_ok"]["value"]:
        packet["errors"].append("output budget assessment failed or its frozen cap is unavailable")
        # Include the failure message too. A failed assessment stays false.
        for _ in range(4):
            total = ((known_bytes or 0) + len(canonical_json(packet).encode("utf-8"))
                     + 65 + _EVIDENCE_HEADROOM)
            if assessment["assessed_total_with_headroom_bytes"] == total:
                break
            assessment["assessed_total_with_headroom_bytes"] = total
    encoded = canonical_json(packet).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest().encode("ascii") + b"\n"
    _checked_path(output)
    with ExitStack() as stack:
        evidence = stack.enter_context((output / "evidence.json").open("xb"))
        checksum = stack.enter_context((output / "evidence.sha256").open("xb"))
        evidence.write(encoded)
        checksum.write(digest)


def execute(input_dir: Path, output_dir: Path, *, observations: dict | None = None,
            started_at: float | None = None) -> dict:
    """Execute once and write raw evidence; injected observations are development-only.

    ``started_at`` lets the CLI include argument processing in its cooperative
    budget. It is an absolute monotonic start, not a new solver-only time budget.
    No frozen budget is relaxed, and there is no native-production bypass flag.
    """
    t0 = time.monotonic() if started_at is None else started_at
    input_dir = Path(input_dir)
    output = _destination(input_dir, Path(output_dir))
    runtime = {**_versions(), "exit_code": 2, "limits_enforced": False,
               "observation_mode": "linux" if observations is None else "developer-injected",
               "timeout_control": "parent hard timeout covers the entire worker process",
               "solver_call_started": False, "cooperative_deadline_exceeded": False}
    packet = {"schema_version": "1.0", "run_id": "", **{key: "" for key in _HASH_KEYS},
              "solver_invoked": False, "metrics": {}, "errors": [], "runtime": runtime,
              "artifacts": {}}
    metrics, errors = packet["metrics"], packet["errors"]
    budget = bundle = before = None
    input_ok = code_ok = False
    deadline = None
    maximum = _PLAN_MAX_BYTES
    for name in ("execution.completed", "execution.solver_ok"):
        metrics[name] = _metric(False, "worker has not completed a numerical solve")
    plan = None
    # Observe code identity before buffering/model-validating a potentially
    # large mesh. The comparison below precedes CaseBundle validation as well
    # as numerical imports, mesh construction and solver allocation.
    try:
        runtime["code_sha256_before"] = code_sha()
    except Exception:
        errors.append("worker source identity could not be observed")
    try:
        plan, plan_bytes = _read_json(input_dir / "plan.json", _PLAN_MAX_BYTES)
        run_id = plan.get("run_id")
        if isinstance(run_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", run_id):
            packet["run_id"] = run_id
        for key in _HASH_KEYS:
            value = plan.get(key)
            if isinstance(value, str) and _HEX.fullmatch(value):
                packet[key] = value
        if not packet["run_id"] or any(not packet[key] for key in _HASH_KEYS):
            raise ValueError("plan identity fields are invalid")
        code_ok = runtime.get("code_sha256_before") == packet["code_sha256"]
        if not isinstance(plan.get("budget"), dict) or not _CAPS <= plan["budget"].keys():
            raise ValueError("plan must explicitly supply every positive resource cap")
        # Literal[1] can normalize True to 1 even on a strict model; resource
        # authorization must never rely on that Python equality/coercion.
        if any(type(plan["budget"][key]) is not int or plan["budget"][key] <= 0
               for key in _CAPS):
            raise ValueError("resource caps must be positive integers, not booleans")
        budget = ThermalBudget.model_validate(plan["budget"])
        deadline = t0 + budget.wall_seconds
        # Bound JSON buffering before any model or numerical mesh allocation.
        maximum = budget.memory_mb * _MIB // 4
        data, bundle_bytes = _read_json(input_dir / "bundle.json", maximum)
        before = _input_hashes(data, bundle_bytes, plan_bytes)
        runtime["input_hashes_before"] = before
        if any(before[key] != packet[key] for key in _HASH_KEYS[:-1]):
            raise ValueError("frozen input hashes do not match the plan")
        if not code_ok:
            raise ValueError("code identity must match before model allocation")
        bundle = CaseBundle.model_validate(data)
        if sha256_json(bundle) != before["bundle_sha256"]:
            raise ValueError("bundle must be a complete model-dumped frozen record")
        if bundle.contract.authority != "frozen":
            raise ValueError("contract authority must be frozen")
        if sha256_json(budget) != sha256_json(bundle.budget):
            raise ValueError("plan and frozen bundle budgets differ")
        if (bundle.problem.time is not None and budget.max_end_time is not None
                and bundle.problem.time.end_time_s > budget.max_end_time):
            raise ValueError("physical time horizon exceeds the frozen cap")
        input_ok = True
        del data, bundle_bytes
    except Exception:
        # Do not serialize validation exceptions: they may echo input contents.
        errors.append("input validation failed: require complete frozen bundle, "
                      "matching hashes and positive caps")
    if not code_ok:
        errors.append("worker source identity does not match code_sha256")
    observed = observe_limits() if observations is None else deepcopy(observations)
    runtime["limits"] = observed
    runtime["network_capability"] = observed.get("network_capability")
    limits_errors = _limits_errors(observed, budget)
    runtime["limits_errors"] = limits_errors
    runtime["limits_enforced"] = not limits_errors
    errors.extend(limits_errors)
    if input_ok and code_ok and not limits_errors:
        runtime["output_precheck"] = _output_estimate(bundle)
        if runtime["output_precheck"]["minimum_solver_output_bytes"] > budget.max_output_mb * _MIB:
            errors.append("mandatory successful solver output cannot fit the frozen output cap")
        elif time.monotonic() >= deadline:
            runtime["cooperative_deadline_exceeded"] = True
            errors.append("cooperative whole-worker deadline expired before solving")
        else:
            runtime["exit_code"] = 0
            runtime["solver_call_started"] = True
            try:
                _solver_packet(_solve(bundle, output, deadline=deadline), packet)
            except Exception as exc:
                errors.append(f"worker solver call failed ({type(exc).__name__}); "
                              "no traceback or configuration recorded")
                runtime["exit_code"] = 2
    if before is not None:
        try:
            _plan, plan_bytes = _read_json(input_dir / "plan.json", _PLAN_MAX_BYTES)
            data, bundle_bytes = _read_json(input_dir / "bundle.json", maximum)
            after = _input_hashes(data, bundle_bytes, plan_bytes)
            runtime["input_hashes_after"] = after
            if before != after:
                raise ValueError("input changed")
        except Exception:
            input_ok = False
            errors.append("input files changed or became unreadable during worker execution")
    try:
        actual_code = code_sha()
        runtime["code_sha256_after"] = actual_code
        if actual_code != packet["code_sha256"]:
            code_ok = False
            errors.append("worker source identity changed or mismatched after execution")
    except Exception:
        code_ok = False
        errors.append("worker source identity could not be rechecked")
    if not input_ok or not code_ok:
        runtime["exit_code"] = 2
    if runtime["exit_code"] == 2:
        _execution_failed(packet, "worker preflight, identity or protocol verification failed")
    if deadline is not None and time.monotonic() >= deadline:
        runtime["cooperative_deadline_exceeded"] = True
        errors.append("cooperative whole-worker deadline exceeded; parent owns hard interruption")
        _execution_failed(packet, "worker deadline expired before final evidence")
    metrics["runtime.input_matches"] = _metric(
        input_ok, "canonical frozen identities and before/after input byte hashes")
    metrics["worker.code_matches"] = _metric(
        code_ok, "shared code_sha source identity before and after execution")
    metrics["runtime.limits_enforced"] = _metric(
        not limits_errors, "observed cgroup v2, process security, root mount and interfaces")
    runtime["elapsed_before_evidence_s"] = max(0.0, time.monotonic() - t0)
    _write_packet(packet, output, budget)
    return packet


def main(argv: list[str] | None = None) -> int:
    """CLI: only two data directories; no config, fixture or bypass arguments."""
    t0 = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args(argv)
    try:
        packet = execute(args.input_dir, args.output_dir, started_at=t0)
    except Exception:
        print("thermal worker could not create fresh, safe evidence", file=sys.stderr)
        return 2
    return packet["runtime"]["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())