"""Worker protocol controls; fixture observations are NOT native isolation proof.

All solver calls are mocked except the one explicitly labelled development-only
native regression. Full container process/isolation validation belongs to the
trusted parent and is deliberately not run by this test module.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import time
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from discovery_thermal import worker
from discovery_thermal.core.hashing import canonical_json, sha256_json
from discovery_thermal.identity import code_sha
from discovery_thermal.thermal.models import CaseBundle


def _put(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _group(root, relative="sys/fs/cgroup", *, cpu="200000 100000", memory="536870912", pids="256"):
    for filename, content in (("cpu.max", cpu), ("memory.max", memory), ("pids.max", pids)):
        _put(root / relative / filename, content + "\n")


@pytest.fixture
def linux_root(tmp_path):
    root = tmp_path / "linux"
    _put(root / "proc/self/cgroup", "0::/\n")
    _put(root / "proc/self/mountinfo",
         "25 1 0:25 / / ro,relatime - overlay overlay rw\n"
         "30 25 0:30 / /sys/fs/cgroup ro,nosuid,nodev,noexec - cgroup2 cgroup rw\n")
    _put(root / "proc/self/status", "Name:\tpython\nUid:\t10001\t10001\t10001\t10001\n"
         "CapEff:\t0000000000000000\nNoNewPrivs:\t1\n")
    _put(root / "sys/class/net/lo/operstate", "unknown\n")
    _put(root / "sys/class/net/lo/flags", "0x9\n")
    _group(root)
    return root


@pytest.fixture
def frozen():
    return CaseBundle.model_validate({
        "name": "worker-control",
        "problem": {
            "mesh": {"axes": [[i / 8 for i in range(9)]]},
            "materials": {"solid": {"conductivity_W_mK": 2.0, "density_kg_m3": 1.0,
                                      "heat_capacity_J_kgK": 1.0}},
            "default_material": "solid", "cross_section_m2": 0.3,
            "boundaries": {"xmin": {"kind": "temperature", "temperature_K": 400.0},
                           "xmax": {"kind": "temperature", "temperature_K": 300.0}},
        },
        "diagnostics": {"quantities": [{"name": "mean", "kind": "temperature_mean"}]},
        "contract": {
            "id": "worker-contract", "title": "Worker protocol control",
            "requested_prompt": "Require an actual numerical execution, not a worker assertion.",
            "regime": "steady", "authority": "frozen",
            "objectives": [{"id": "execution", "description": "Complete the native solve.",
                            "check_ids": ["completed"]}],
            "checks": [{"id": "completed", "metric": "execution.completed", "operator": "true",
                        "category": "execution",
                        "rationale": "Require actual completed numerics."}],
        },
        "budget": {"max_attempts": 1, "wall_seconds": 60, "cpus": 2, "memory_mb": 512,
                   "max_cells": 500000, "max_output_mb": 4, "mpi_ranks": 1},
    }).model_dump(mode="json")


def _inputs(tmp_path, frozen, *, changes=None):
    destination = tmp_path / "input"
    destination.mkdir()
    plan = {"run_id": "worker-test-001", "contract_sha256": sha256_json(frozen["contract"]),
            "case_sha256": sha256_json(frozen["problem"]),
            "bundle_sha256": sha256_json(frozen),
            "code_sha256": code_sha(), "budget": deepcopy(frozen["budget"])}
    plan.update(changes or {})
    _put(destination / "bundle.json", canonical_json(frozen))
    _put(destination / "plan.json", canonical_json(plan))
    return destination, tmp_path / "output", plan


def _value(packet, name):
    assert packet["metrics"][name]["status"] == "measured"
    return packet["metrics"][name]["value"]


def _fake_result(output, *, errors=None, padding=0):
    fields = {"T": [400.0, 300.0], "synthetic_test_padding": "x" * padding}
    history = [{"synthetic_test": True}]
    for name, value in (("fields.json", fields), ("history.json", history)):
        with (output / name).open("x", encoding="utf-8") as stream:
            json.dump(value, stream, separators=(",", ":"), allow_nan=False)
    ok = not errors
    return {"solver_invoked": True, "fields": fields, "history": history,
            "metrics": {"execution.completed": worker._metric(ok, "synthetic protocol fixture"),
                        "execution.solver_ok": worker._metric(ok, "synthetic protocol fixture")},
            "errors": errors or [], "runtime": {"must_not_copy": "secret-sentinel"},
            "artifacts": {"arbitrary": "/never/copy/solver/paths"}}


@pytest.fixture
def fake_solver(monkeypatch):
    calls = []

    def solve(bundle, output, *, deadline):
        calls.append((bundle, output, deadline))
        return _fake_result(output)

    monkeypatch.setattr(worker, "_solve", solve)
    return calls


def _packet(input_dir, output, linux_root):
    return worker.execute(input_dir, output, observations=worker.observe_limits(root=linux_root))


def test_observe_private_cgroup_namespace_and_security_metadata(linux_root, monkeypatch):
    def forbidden():
        pytest.fail("a fixture must not consult the host interface inventory")

    monkeypatch.setattr(worker.socket, "if_nameindex", forbidden)
    observed = worker.observe_limits(root=linux_root)
    assert observed["errors"] == []
    assert observed["source"] == "fixture-procfs-sysfs"
    assert observed["cgroup_membership"] == "/"
    assert observed["cpus"] == 2.0
    assert observed["memory_bytes"] == 512 * 1024**2
    assert observed["pids"] == 256
    assert observed["uids"] == [10001] * 4
    assert observed["cap_eff"] == 0
    assert observed["no_new_privs"] == 1
    assert observed["root_read_only"] is True
    assert observed["network_capability"] is False
    assert observed["network"]["isolated"] is True


def test_resolve_platform_subpath_mount_root_and_mountinfo_escapes(linux_root):
    _put(linux_root / "proc/self/cgroup", "0::/platform tenant/jobs/worker\n")
    _put(linux_root / "proc/self/mountinfo",
         "25 1 0:25 / / ro - overlay overlay rw\n"
         "30 25 0:30 /platform\\040tenant /sys/fs/cgroup\\040space ro - cgroup2 cgroup rw\n")
    _group(linux_root, "sys/fs/cgroup space", cpu="max 100000", memory="max", pids="max")
    _group(linux_root, "sys/fs/cgroup space/jobs", cpu="150000 100000",
           memory="400000000", pids="200")
    _group(linux_root, "sys/fs/cgroup space/jobs/worker", cpu="400000 100000",
           memory="800000000", pids="1000")
    observed = worker.observe_limits(root=linux_root)
    assert observed["errors"] == []
    assert observed["cgroup_mount_root"] == "/platform tenant"
    assert observed["cgroup_hierarchy"][0]["path"] == "/sys/fs/cgroup space/jobs/worker"
    assert (observed["cpus"], observed["memory_bytes"], observed["pids"]) == (1.5, 400000000, 200)


def test_host_mount_resolves_own_group_not_bounded_unrelated_mount_root(linux_root):
    _put(linux_root / "proc/self/cgroup", "0::/platform/own\n")
    _group(linux_root, "sys/fs/cgroup/platform", cpu="max 100000",
           memory="max", pids="max")
    _group(linux_root, "sys/fs/cgroup/platform/own", cpu="100000 100000",
           memory="300000000", pids="64")
    observed = worker.observe_limits(root=linux_root)
    assert observed["errors"] == []
    assert observed["cgroup_hierarchy"][0]["path"].endswith("/platform/own")
    assert (observed["cpus"], observed["memory_bytes"], observed["pids"]) == (1.0, 300000000, 64)


def test_private_namespace_with_nonroot_mount_root(linux_root):
    path = linux_root / "proc/self/mountinfo"
    text = path.read_text(encoding="utf-8").replace("0:30 / /sys", "0:30 /container/own /sys")
    _put(path, text)
    observed = worker.observe_limits(root=linux_root)
    assert observed["errors"] == []
    assert observed["cgroup_hierarchy"][0]["path"] == "/sys/fs/cgroup"


def test_effective_parent_limits_and_cpuset(linux_root):
    _put(linux_root / "proc/self/cgroup", "0::/child\n")
    _group(linux_root, "sys/fs/cgroup/child", cpu="max 100000",
           memory="max", pids="max")
    _put(linux_root / "sys/fs/cgroup/child/cpuset.cpus.effective", "3\n")
    observed = worker.observe_limits(root=linux_root)
    assert observed["errors"] == []
    assert observed["cpus"] == 1
    assert observed["cpu_quota_cpus"] == 2
    assert observed["memory_bytes"] == 512 * 1024**2


def test_real_cgroup_root_may_omit_controller_files_but_leaf_may_not(linux_root):
    _put(linux_root / "proc/self/cgroup", "0::/child\n")
    _group(linux_root, "sys/fs/cgroup/child")
    for name in ("cpu.max", "memory.max", "pids.max"):
        (linux_root / "sys/fs/cgroup" / name).unlink()
    assert worker.observe_limits(root=linux_root)["errors"] == []
    (linux_root / "sys/fs/cgroup/child/cpu.max").unlink()
    assert worker.observe_limits(root=linux_root)["errors"]


@pytest.mark.parametrize(("filename", "value"), [
    ("cpu.max", "max 100000"), ("cpu.max", "0 100000"), ("cpu.max", "100000 0"),
    ("cpu.max", "100000"), ("cpu.max", "100000 100000 extra"), ("cpu.max", "300000 100000"),
    ("memory.max", "max"), ("memory.max", "0"), ("memory.max", "-1"),
    ("memory.max", "536870913"), ("pids.max", "max"), ("pids.max", "0"),
    ("pids.max", "4097"), ("pids.max", "bad"),
])
def test_invalid_unlimited_or_excessive_limits_block_before_solve(
        tmp_path, frozen, linux_root, fake_solver, filename, value):
    _put(linux_root / "sys/fs/cgroup" / filename, value)
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = _packet(input_dir, output, linux_root)
    assert fake_solver == []
    assert packet["solver_invoked"] is False
    assert packet["runtime"]["exit_code"] == 2
    assert packet["runtime"]["limits_enforced"] is False
    assert _value(packet, "runtime.limits_enforced") is False
    assert packet["errors"]
    assert (output / "evidence.sha256").is_file()


@pytest.mark.parametrize(("old", "new"), [
    ("10001\t10001\t10001\t10001", "10001\t10001\t0\t10001"),
    ("0000000000000000", "0000000000000400"), ("NoNewPrivs:\t1", "NoNewPrivs:\t0"),
    ("CapEff:", "MissingCapEff:"),
])
def test_process_privileges_fail_closed(tmp_path, frozen, linux_root, fake_solver, old, new):
    path = linux_root / "proc/self/status"
    _put(path, path.read_text(encoding="utf-8").replace(old, new))
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = _packet(input_dir, output, linux_root)
    assert not packet["runtime"]["limits_enforced"]
    assert packet["errors"] and not packet["solver_invoked"]
    assert fake_solver == []


def test_root_mount_must_be_vfs_readonly_not_just_superblock(
    tmp_path, frozen, linux_root, fake_solver):
    path = linux_root / "proc/self/mountinfo"
    _put(path, path.read_text(encoding="utf-8").replace("/ / ro,relatime - overlay overlay rw",
                                                       "/ / rw,relatime - overlay overlay ro"))
    observed = worker.observe_limits(root=linux_root)
    assert observed["root_read_only"] is False
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = worker.execute(input_dir, output, observations=observed)
    assert not packet["solver_invoked"] and fake_solver == []
    assert packet["runtime"]["exit_code"] == 2


@pytest.mark.parametrize(("state", "flags"), [("up", "0x0"), ("unknown", "0x1"), ("down", "0x1")])
def test_up_nonloopback_blocks_even_if_operstate_and_admin_flags_disagree(
        tmp_path, frozen, linux_root, fake_solver, state, flags):
    _put(linux_root / "sys/class/net/eth0/operstate", state)
    _put(linux_root / "sys/class/net/eth0/flags", flags)
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["limits"]["network"]["non_loopback_up"] == ["eth0"]
    assert fake_solver == []
    assert not packet["solver_invoked"]


def test_network_down_and_socket_inventory_controls(linux_root, monkeypatch):
    _put(linux_root / "sys/class/net/eth0/operstate", "down")
    _put(linux_root / "sys/class/net/eth0/flags", "0x0")
    monkeypatch.setattr(worker.socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    assert worker._observe_network(linux_root, corroborate=True)["isolated"]
    monkeypatch.setattr(worker.socket, "if_nameindex", lambda: [(1, "lo")])
    with pytest.raises(ValueError, match="inventories disagree"):
        worker._observe_network(linux_root, corroborate=True)


@pytest.mark.parametrize("membership", [
    "0::/../../outside\n", "0::relative\n", "1:cpu:/\n", "0::/\n0::/two\n"])
def test_unresolvable_membership_never_falls_back_to_unrelated_root(linux_root, membership):
    _put(linux_root / "proc/self/cgroup", membership)
    assert worker.observe_limits(root=linux_root)["errors"]


def test_valid_packet_is_exclusive_canonical_small_and_uses_solver_artifacts(
        tmp_path, frozen, linux_root, fake_solver):
    input_dir, output, plan = _inputs(tmp_path, frozen)
    output.mkdir()  # A pre-created empty container output mount is valid.
    started = time.monotonic() - 3
    packet = worker.execute(input_dir, output, observations=worker.observe_limits(root=linux_root),
                            started_at=started)
    assert len(fake_solver) == 1
    assert fake_solver[0][2] == started + frozen["budget"]["wall_seconds"]
    assert isinstance(fake_solver[0][0], CaseBundle)
    assert packet["runtime"]["exit_code"] == 0
    assert packet["errors"] == []
    assert packet["solver_invoked"] is True
    for name in ("runtime.input_matches", "worker.code_matches", "runtime.limits_enforced",
                 "execution.output_budget_ok", "execution.completed"):
        assert _value(packet, name) is True
    assert packet["runtime"]["observation_mode"] == "developer-injected"
    assert packet["runtime"]["solver_build"] == "12.0.2"
    assert packet["runtime"]["distribution"] == "scikit-fem"
    assert all(packet["runtime"][name] != "unavailable" for name in ("numpy", "scipy", "python"))
    assert (packet["runtime"]["input_hashes_before"]
            == packet["runtime"]["input_hashes_after"])
    assert packet["artifacts"] == {"fields": "fields.json", "history": "history.json"}
    assert set(packet) == {
        "schema_version", "run_id", "contract_sha256", "case_sha256", "bundle_sha256",
        "code_sha256", "solver_invoked", "metrics", "errors", "runtime", "artifacts"}
    raw = (output / "evidence.json").read_bytes()
    assert raw == canonical_json(packet).encode("utf-8")
    assert ((output / "evidence.sha256").read_bytes()
            == hashlib.sha256(raw).hexdigest().encode() + b"\n")
    assert sha256_json(packet) == (output / "evidence.sha256").read_text(encoding="ascii").strip()
    assert all(packet[key] == plan[key] for key in worker._HASH_KEYS)
    assert b"secret-sentinel" not in raw and b"must_not_copy" not in raw
    assert "fields" not in packet and "history" not in packet
    before = {path.name: path.read_bytes() for path in output.iterdir()}
    with pytest.raises(FileExistsError):
        _packet(input_dir, output, linux_root)
    assert {path.name: path.read_bytes() for path in output.iterdir()} == before
    assert len(fake_solver) == 1


@pytest.mark.parametrize("key", worker._HASH_KEYS)
def test_each_identity_hash_is_validated_before_solver(
    tmp_path, frozen, linux_root, fake_solver, key):
    input_dir, output, _ = _inputs(tmp_path, frozen, changes={key: "0" * 64})
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert not packet["solver_invoked"] and fake_solver == []
    assert packet["errors"]
    if key == "code_sha256":
        assert not _value(packet, "worker.code_matches")
    else:
        assert not _value(packet, "runtime.input_matches")


def test_code_mismatch_blocks_even_model_allocation(
        tmp_path, frozen, linux_root, fake_solver, monkeypatch):
    input_dir, output, _ = _inputs(tmp_path, frozen, changes={"code_sha256": "0" * 64})

    def forbidden(*args, **kwargs):
        pytest.fail("a mismatched source identity must not model-validate/allocate the mesh")

    monkeypatch.setattr(worker.CaseBundle, "model_validate", forbidden)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2 and fake_solver == []


@pytest.mark.parametrize(("name", "value"), [
    ("cpus", 0), ("cpus", True), ("memory_mb", -1), ("wall_seconds", 0),
    ("max_output_mb", 0), ("max_cells", 0), ("max_attempts", 0),
    ("mpi_ranks", 0), ("mpi_ranks", True),
])
def test_positive_explicit_caps_required_before_solve(
    tmp_path, frozen, linux_root, fake_solver, name, value):
    budget = {**frozen["budget"], name: value}
    input_dir, output, _ = _inputs(tmp_path, frozen, changes={"budget": budget})
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert not _value(packet, "runtime.input_matches")
    assert fake_solver == []


@pytest.mark.parametrize("kind", ["missing_cap", "different_budget", "proposed", "incomplete"])
def test_complete_frozen_bundle_and_identical_plan_budget_required(
        tmp_path, frozen, linux_root, fake_solver, kind):
    changes = {}
    if kind == "missing_cap":
        changes["budget"] = {
            key: value for key, value in frozen["budget"].items() if key != "cpus"}
    elif kind == "different_budget":
        changes["budget"] = {**frozen["budget"], "cpus": 1}
    elif kind == "proposed":
        frozen["contract"]["authority"] = "proposed"
    else:
        del frozen["problem"]["solver"]
    input_dir, output, _ = _inputs(tmp_path, frozen, changes=changes)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert not _value(packet, "runtime.input_matches")
    assert fake_solver == []


@pytest.mark.parametrize("filename", ["plan.json", "bundle.json"])
@pytest.mark.parametrize("text", ['{"duplicate":1,"duplicate":2}', '{"invalid":NaN}', '[]', '{'])
def test_bad_json_still_produces_failure_evidence(
    tmp_path, frozen, linux_root, fake_solver, filename, text):
    input_dir, output, _ = _inputs(tmp_path, frozen)
    _put(input_dir / filename, text)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert not packet["solver_invoked"] and fake_solver == []
    assert (output / "evidence.json").read_bytes() == canonical_json(packet).encode()


@pytest.mark.parametrize("filename", ["plan.json", "bundle.json"])
def test_input_byte_changes_after_solve_are_recorded_and_reject(
        tmp_path, frozen, linux_root, monkeypatch, filename):
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def solve(_bundle, output, *, deadline):
        path = input_dir / filename
        # Even semantically identical JSON must not change in the mounted input.
        _put(path, path.read_text(encoding="utf-8") + "\n")
        return _fake_result(output)

    monkeypatch.setattr(worker, "_solve", solve)
    packet = _packet(input_dir, output, linux_root)
    assert packet["solver_invoked"] is True
    assert not _value(packet, "runtime.input_matches")
    assert not _value(packet, "execution.completed")
    assert packet["runtime"]["input_hashes_before"] != packet["runtime"]["input_hashes_after"]
    assert packet["runtime"]["exit_code"] == 2


def test_code_identity_is_rechecked_after_solver(
    tmp_path, frozen, linux_root, fake_solver, monkeypatch):
    input_dir, output, plan = _inputs(tmp_path, frozen)
    values = iter([plan["code_sha256"], "f" * 64])
    monkeypatch.setattr(worker, "code_sha", lambda: next(values))
    packet = _packet(input_dir, output, linux_root)
    assert len(fake_solver) == 1
    assert not _value(packet, "worker.code_matches")
    assert packet["runtime"]["exit_code"] == 2


def test_no_environment_or_plan_config_can_excuse_failed_observations(
        tmp_path, frozen, linux_root, fake_solver, monkeypatch):
    input_dir, output, _ = _inputs(tmp_path, frozen, changes={
        "allow_unenforced_limits": True, "config": {"allow_unenforced_limits": True}})
    monkeypatch.setenv("DISCOVERY_THERMAL_ALLOW_UNENFORCED_LIMITS", "1")
    monkeypatch.setenv("DISCOVERY_THERMAL_API_KEY", "runtime-secret-sentinel")
    _put(input_dir / "config.json",
         '{"allow_unenforced_limits":true,"key":"runtime-secret-sentinel"}')
    observed = worker.observe_limits(root=linux_root)
    observed["cpus"] = None
    calls = []

    def observe():
        calls.append(True)
        return observed

    monkeypatch.setattr(worker, "observe_limits", observe)
    assert worker.main([str(input_dir), str(output)]) == 2
    packet = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
    assert calls == [True] and fake_solver == []
    assert not packet["runtime"]["limits_enforced"]
    assert "runtime-secret-sentinel" not in canonical_json(packet)
    assert not packet["solver_invoked"]


@pytest.mark.parametrize("option", [
    "--native", "--nativeproduction", "--allow-unenforced-limits", "--observations"])
def test_cli_has_no_isolation_bypass_arguments(option):
    with pytest.raises(SystemExit) as exc:
        worker.main(["input", "output", option])
    assert exc.value.code == 2


def test_cli_subprocess_returns_two_with_packet_for_invalid_input(tmp_path, frozen):
    input_dir, output, _ = _inputs(tmp_path, frozen, changes={"bundle_sha256": "0" * 64})
    env = {**os.environ, "DISCOVERY_THERMAL_ALLOW_UNENFORCED_LIMITS": "1"}
    process = subprocess.run([sys.executable, "-B", "-m", "discovery_thermal.worker",
                              str(input_dir), str(output)], capture_output=True, text=True,
                             encoding="utf-8", env=env, timeout=60, check=False)
    assert process.returncode == 2, process.stderr
    packet = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
    assert packet["solver_invoked"] is False
    assert packet["runtime"]["observation_mode"] == "linux"
    assert not _value(packet, "runtime.input_matches")


@pytest.mark.parametrize("where", ["same", "inside", "ancestor"])
def test_input_output_overlap_is_refused_without_writes(tmp_path, frozen, fake_solver, where):
    input_dir, _, _ = _inputs(tmp_path, frozen)
    output = {"same": input_dir, "inside": input_dir / "output", "ancestor": tmp_path}[where]
    before = (input_dir / "bundle.json").read_bytes()
    with pytest.raises(ValueError, match="disjoint"):
        worker.execute(input_dir, output, observations={})
    assert (input_dir / "bundle.json").read_bytes() == before
    assert fake_solver == []


@pytest.mark.parametrize("filename", [
    "evidence.json", "evidence.sha256", "fields.json", "history.json", "other"])
def test_any_existing_output_is_preserved(tmp_path, frozen, fake_solver, filename):
    input_dir, output, _ = _inputs(tmp_path, frozen)
    _put(output / filename, "existing bytes")
    with pytest.raises(FileExistsError):
        worker.execute(input_dir, output, observations={})
    assert (output / filename).read_bytes() == b"existing bytes"
    assert fake_solver == []


def _symlink(link, target, *, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip("this Windows account cannot create symlinks")


def test_symlink_output_parent_refused(tmp_path, frozen, fake_solver):
    input_dir, _, _ = _inputs(tmp_path, frozen)
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    _symlink(link, target, directory=True)
    with pytest.raises(ValueError, match="symlinks"):
        worker.execute(input_dir, link / "output", observations={})
    assert list(target.iterdir()) == [] and fake_solver == []


def test_symlink_bundle_gets_failure_evidence_without_solver(
    tmp_path, frozen, linux_root, fake_solver):
    input_dir, output, _ = _inputs(tmp_path, frozen)
    original = input_dir / "bundle.json"
    target = input_dir / "original.json"
    original.rename(target)
    _symlink(original, target)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert not packet["solver_invoked"] and fake_solver == []


@pytest.mark.parametrize(("mode", "attributes"), [(stat.S_IFDIR, 0x400), (stat.S_IFLNK, 0)])
def test_link_metadata_is_rejected_without_following_it(tmp_path, monkeypatch, mode, attributes):
    path = tmp_path / "junction"
    path.mkdir()
    original = Path.lstat

    def lstat(item, *args, **kwargs):
        if item == path:
            return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
        return original(item, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", lstat)
    with pytest.raises(ValueError, match="junctions"):
        worker._checked_path(path / "child")


def test_huge_successful_output_lower_bound_prevents_numerical_allocation(
        tmp_path, frozen, linux_root, fake_solver):
    frozen["problem"]["mesh"]["axes"] = [[i / 500 for i in range(501)]] * 2
    frozen["problem"]["cross_section_m2"] = None
    frozen["problem"]["thickness_m"] = 0.1
    frozen["problem"]["boundaries"].update(ymin={"kind": "insulated"}, ymax={"kind": "insulated"})
    frozen["budget"]["max_output_mb"] = 1
    frozen = CaseBundle.model_validate(frozen).model_dump(mode="json")
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = _packet(input_dir, output, linux_root)
    assert fake_solver == [] and not packet["solver_invoked"]
    assert packet["runtime"]["output_precheck"]["minimum_solver_output_bytes"] > 1024**2
    assert packet["runtime"]["exit_code"] == 2


def test_output_size_assessment_includes_fields_history_evidence_and_digest(
        tmp_path, frozen, linux_root, monkeypatch):
    frozen["budget"]["max_output_mb"] = 1
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def solve(_bundle, output, *, deadline):
        return _fake_result(output, padding=1024**2 - 1024)

    monkeypatch.setattr(worker, "_solve", solve)
    packet = _packet(input_dir, output, linux_root)
    assert packet["solver_invoked"] and packet["runtime"]["exit_code"] == 0
    assert (output / "fields.json").stat().st_size < 1024**2
    assert not _value(packet, "execution.output_budget_ok")
    assessment = packet["runtime"]["output_budget"]
    assert assessment["known_bytes"] == sum(
        (output / name).stat().st_size for name in ("fields.json", "history.json"))
    assert assessment["assessed_total_with_headroom_bytes"] > 1024**2
    actual_size = sum(path.stat().st_size for path in output.iterdir())
    assert actual_size > 1024**2
    assert assessment["assessed_total_with_headroom_bytes"] >= actual_size
    assert (output / "evidence.json").stat().st_size < 50000
    assert "not a live quota" in assessment["method"]


def test_numerical_rejection_is_exit_zero_not_a_missing_packet(
        tmp_path, frozen, linux_root, monkeypatch):
    input_dir, output, _ = _inputs(tmp_path, frozen)
    observed = worker.observe_limits(root=linux_root)

    def solve(_bundle, output, *, deadline):
        return _fake_result(output, errors=["synthetic convergence rejection"])

    monkeypatch.setattr(worker, "_solve", solve)
    monkeypatch.setattr(worker, "observe_limits", lambda: observed)
    assert worker.main([str(input_dir), str(output)]) == 0
    packet = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
    assert packet["solver_invoked"] and not _value(packet, "execution.completed")
    assert packet["errors"] == ["synthetic convergence rejection"]


def test_deadline_is_whole_worker_and_minimal_failure_evidence_survives(
        tmp_path, frozen, linux_root, fake_solver):
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = worker.execute(input_dir, output, observations=worker.observe_limits(root=linux_root),
                            started_at=time.monotonic() - 61)
    assert fake_solver == []
    assert packet["runtime"]["cooperative_deadline_exceeded"]
    assert not packet["solver_invoked"] and packet["runtime"]["exit_code"] == 2
    assert (output / "evidence.json").is_file()


def test_deadline_after_solver_does_not_claim_completed_execution(
    tmp_path, frozen, linux_root, monkeypatch):
    input_dir, output, _ = _inputs(tmp_path, frozen)
    now = {"value": time.monotonic()}
    monkeypatch.setattr(worker.time, "monotonic", lambda: now["value"])

    def solve(_bundle, output, *, deadline):
        now["value"] = deadline + 1
        return _fake_result(output)

    monkeypatch.setattr(worker, "_solve", solve)
    packet = _packet(input_dir, output, linux_root)
    assert packet["solver_invoked"] and packet["runtime"]["exit_code"] == 0
    assert packet["runtime"]["cooperative_deadline_exceeded"]
    assert not _value(packet, "execution.completed")


def test_unexpected_solver_exception_is_sanitized_and_still_has_evidence(
        tmp_path, frozen, linux_root, monkeypatch):
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def solve(_bundle, output, *, deadline):
        raise RuntimeError("never-record-this-secret-sentinel")

    monkeypatch.setattr(worker, "_solve", solve)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert packet["runtime"]["solver_call_started"]
    assert not packet["solver_invoked"]
    assert "never-record-this-secret-sentinel" not in canonical_json(packet)
    assert (output / "evidence.sha256").is_file()


@pytest.mark.parametrize("written", [[], ["fields.json"], ["history.json"]])
def test_solver_cannot_claim_completion_without_both_artifacts(
        tmp_path, frozen, linux_root, monkeypatch, written):
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def solve(_bundle, output, *, deadline):
        result = _fake_result(output)
        for name in ("fields.json", "history.json"):
            if name not in written:
                (output / name).unlink()
        return result

    monkeypatch.setattr(worker, "_solve", solve)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert not _value(packet, "execution.completed")
    assert packet["solver_invoked"] and packet["errors"]
    assert (output / "evidence.sha256").is_file()


@pytest.mark.parametrize("artifact_present", [False, True])
def test_complete_generic_indicator_metric_requires_registered_native_artifact(
        tmp_path, frozen, linux_root, monkeypatch, artifact_present):
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def controlled(_bundle, output, *, deadline):
        result = _fake_result(output)
        result["metrics"]["error.indicators_complete"] = {
            "value": True, "unit": "1", "status": "measured", "source": "Synthetic artifact protocol fixture"}
        if artifact_present:
            (output / "error-indicators.json").write_text('{"fixture_only":true}', encoding="utf-8")
        return result

    monkeypatch.setattr(worker, "_solve", controlled)
    packet = _packet(input_dir, output, linux_root)
    assert ("error_indicators" in packet["artifacts"]) == artifact_present
    assert packet["runtime"]["exit_code"] == (0 if artifact_present else 2)
    assert _value(packet, "execution.completed") == artifact_present


def test_invalid_solver_metadata_cannot_keep_a_partial_success_metric(
        tmp_path, frozen, linux_root, monkeypatch):
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def solve(_bundle, output, *, deadline):
        result = _fake_result(output)
        result["metrics"]["invalid"] = {"value": float("nan"), "source": "invalid control"}
        return result

    monkeypatch.setattr(worker, "_solve", solve)
    packet = _packet(input_dir, output, linux_root)
    assert packet["runtime"]["exit_code"] == 2
    assert packet["solver_invoked"] and not _value(packet, "execution.completed")
    assert (output / "evidence.sha256").is_file()


def test_unmeasurable_artifacts_still_allow_safe_failure_evidence(
        tmp_path, frozen, linux_root, monkeypatch, fake_solver):
    input_dir, output, _ = _inputs(tmp_path, frozen)

    def invalid(_output):
        raise ValueError("unsafe artifact test control")

    monkeypatch.setattr(worker, "_output_files", invalid)
    packet = _packet(input_dir, output, linux_root)
    assert len(fake_solver) == 1 and packet["runtime"]["exit_code"] == 2
    assert not _value(packet, "execution.output_budget_ok")
    assert packet["runtime"]["output_budget"]["known_bytes"] is None
    assert (output / "evidence.sha256").is_file()


def test_development_only_one_real_native_solve_with_explicit_fixture_observations(
        tmp_path, frozen, linux_root):
    """Actual FEM numerics, explicitly NOT a native container-isolation test."""
    input_dir, output, _ = _inputs(tmp_path, frozen)
    packet = worker.execute(input_dir, output, observations=worker.observe_limits(root=linux_root))
    assert packet["errors"] == []
    assert packet["runtime"]["exit_code"] == 0
    assert packet["runtime"]["observation_mode"] == "developer-injected"
    assert packet["runtime"]["limits"]["source"] == "fixture-procfs-sysfs"
    assert packet["solver_invoked"] and _value(packet, "execution.completed")
    assert packet["metrics"]["quantity.mean"]["value"] == pytest.approx(350.0)
    assert "native P1" in packet["metrics"]["quantity.mean"]["source"]
    fields = json.loads((output / "fields.json").read_text(encoding="utf-8"))
    assert fields["T"] == pytest.approx([400.0 - 100.0 * i / 8 for i in range(9)])
    assert len(json.loads((output / "history.json").read_text(encoding="utf-8"))) == 1
    assert "fields" not in packet and "history" not in packet