"""Isolated host lifecycle regressions, NOT real sandbox execution evidence.

The positive transport double writes native-shaped packets using metrics and
field/history files from a real, tiny scikit-fem solve. Its Linux provenance is
explicitly SYNTHETIC: these tests isolate host decisions, not container security.
A separate double calls the real development worker and retains its developer
marker, which must prevent production acceptance. No engine, image installation,
image build, native worker subprocess, or scientific campaign is started here.
All records, signing keys, configuration and real concurrency locks are private
to tmp_path. Production integrity, checks, policy and lifecycle code stay real.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from discovery_thermal import worker
from discovery_thermal.core import integrity
from discovery_thermal.core.hashing import canonical_json, sha256_json
from discovery_thermal.core.integrity import IntegrityError
from discovery_thermal.core.lint import ContractRejected
from discovery_thermal.thermal import examples, runner, solver
from discovery_thermal.thermal.catalog import BASELINE
from discovery_thermal.thermal.models import CaseBundle

_RUNTIME = "synthetic-test-container-runtime"
_IMAGE = "test-only/phy-thermal:synthetic-transport"
_IMAGE_ID = "sha256:" + "1" * 64
_SYNTHETIC = "TEST ONLY: synthetic transport of tiny FEM results; not sandbox execution"
_REAL_LAUNCH = runner._launch
_MIB = 1024**2


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data) -> None:
    path.write_text(canonical_json(data) + "\n", encoding="utf-8")


def _snapshot(root: Path) -> dict:
    """Include directory membership, byte hashes, lengths and write timestamps."""
    result = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.stat()
        name = path.relative_to(root).as_posix()
        result[name] = (("directory", info.st_mtime_ns) if path.is_dir() else
                        ("file", hashlib.sha256(path.read_bytes()).hexdigest(),
                         info.st_size, info.st_mtime_ns))
    return result


def _case(*, transient: bool = False, pending: int = 0, attempts: int = 3) -> dict:
    data = examples.bundle("slab")
    data["name"] = "synthetic-lifecycle-slab"
    data["contract"]["title"] = "Synthetic host lifecycle transport control"
    data["problem"]["mesh"]["axes"] = [[0.0, 0.025, 0.05, 0.075, 0.1]]
    data["budget"].update(max_attempts=attempts, wall_seconds=60, cpus=1,
                          memory_mb=512, max_cells=64, max_output_mb=4)
    if transient:
        # Equilibrium initial data keep this a two-step host regression, not
        # another transient accuracy benchmark or a scientific campaign.
        data["problem"]["time"] = {
            "end_time_s": 1.0, "step_s": 0.5, "max_steps": 8,
            "initial_temperature_K": [400.0, 375.0, 350.0, 325.0, 300.0],
        }
        data["contract"]["regime"] = "transient"
        data["budget"]["max_end_time"] = 1.0
    assumptions = [
        {"parameter": "hot_reservoir_K", "value": 400.0, "unit": "K",
         "source": "needs_confirmation",
         "justification": "An explicit test user must confirm the hot reservoir."},
        {"parameter": "cold_reservoir_K", "value": 300.0, "unit": "K",
         "source": "needs_confirmation",
         "justification": "An explicit test user must confirm the cold reservoir."},
    ]
    data["contract"]["assumptions"].extend(assumptions[:pending])
    return data


def _confirmation(parameter: str = "hot_reservoir_K") -> dict:
    return {"parameter": parameter, "decision": "confirmed", "confirmed_by": "test-user",
            "note": "Explicit synthetic lifecycle test confirmation, not deployment approval."}


def _proposal(action: str = "ACCEPT", **extra) -> dict:
    return {"action": action, "rationale": "Exercise the deterministic host lifecycle gate.",
            **extra}


def _bool_metric(value: bool) -> dict:
    return {"value": value, "unit": "1", "status": "measured", "source": _SYNTHETIC}


def _observations(budget: dict) -> dict:
    """Native-SHAPED fixture only; real worker injection still marks development."""
    return {
        "source": "linux-procfs-sysfs", "errors": [], "cgroup_version": 2,
        "cpus": budget["cpus"], "memory_bytes": budget["memory_mb"] * _MIB,
        "pids": 256, "uids": [10001] * 4, "cap_eff": 0, "no_new_privs": 1,
        "root_read_only": True, "network_capability": False,
        "network": {"isolated": True, "non_loopback_up": []},
        "qualification": _SYNTHETIC,
    }


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    # Resolve both roots: Windows pytest paths can otherwise mix 8.3 and long
    # spellings. Do not consult or alter the operator's actual configuration.
    root = tmp_path.resolve()
    home, runs = root / "thermal-home", root / "native-runs"
    key, slots = root / "signing" / "journal.key", root / "isolated-slots"
    config_path = root / "operator.json"
    settings = {"runtime": _RUNTIME, "image": _IMAGE, "allow_unenforced_limits": False,
                "max_concurrent_runs": 1, "queue_timeout_s": 1}
    _write_json(config_path, settings)
    for name, value in {
        "HOME": root / "os-home", "USERPROFILE": root / "os-home",
        "LOCALAPPDATA": root / "app-data", "DISCOVERY_THERMAL_HOME": home,
        "DISCOVERY_THERMAL_RUNS": runs, "DISCOVERY_THERMAL_KEY_FILE": key,
        "DISCOVERY_THERMAL_CONFIG": config_path, "DISCOVERY_THERMAL_SLOTS": slots,
        "DISCOVERY_PHYSICS_HOME": root / "unused-physics-home",
    }.items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.setattr(runner.config, "load", lambda: dict(settings))
    monkeypatch.setattr(runner.config, "slot_directory", lambda: slots)
    monkeypatch.setattr(runner, "container_runtime", lambda: _RUNTIME)
    inspections = []
    image_result = SimpleNamespace(returncode=0, stdout=_IMAGE_ID + "\n", stderr="")

    def image_inspection_only(argv, **kwargs):
        expected = [_RUNTIME, "image", "inspect", _IMAGE, "--format", "{{.Id}}"]
        assert argv == expected, "Only a mocked, read-only image inspection is permitted"
        assert kwargs["timeout"] == 60 and kwargs["check"] is False
        inspections.append(list(argv))
        return subprocess.CompletedProcess(argv, image_result.returncode,
                                           image_result.stdout, image_result.stderr)

    def forbidden(*args, **kwargs):
        pytest.fail("Lifecycle tests must not start a process or an unmocked worker launch")

    monkeypatch.setattr(runner.subprocess, "run", image_inspection_only)
    monkeypatch.setattr(runner.subprocess, "Popen", forbidden)
    monkeypatch.setattr(runner, "_launch", forbidden)
    return SimpleNamespace(root=root, home=home, runs=runs, key=key, slots=slots,
                           config=config_path, settings=settings, inspections=inspections,
                           image_result=image_result, monkeypatch=monkeypatch)


@pytest.fixture
def transport(isolated, monkeypatch):
    control = SimpleNamespace(calls=[], packets=[], mutate=None, codec="canonical",
                              checksum="raw", padding=0, host={}, development=False)

    def fake_launch(path, plan, rt, image_id):
        assert rt == _RUNTIME and image_id == _IMAGE_ID
        control.calls.append(plan["run_id"])
        output = path / "output"
        if control.development:
            packet = worker.execute(path / "input", output,
                                    observations=_observations(plan["budget"]))
        else:
            # The numerical metrics and fields are REAL. Only transport and
            # Linux provenance below are fake; this is never sandbox evidence.
            frozen = CaseBundle.model_validate(_read_json(path / "input/bundle.json"))
            result = solver.solve(frozen, output=output)
            assert result["solver_invoked"] is True and not result["errors"], result["errors"]
            metrics = deepcopy(result["metrics"])
            for name in ("runtime.input_matches", "worker.code_matches",
                         "runtime.limits_enforced", "execution.output_budget_ok"):
                metrics[name] = _bool_metric(True)
            packet = {
                "schema_version": "1.0", "run_id": plan["run_id"],
                **{name: plan[name] for name in (
                    "contract_sha256", "case_sha256", "bundle_sha256", "code_sha256")},
                "solver_invoked": result["solver_invoked"], "metrics": metrics, "errors": [],
                "artifacts": {"fields": "fields.json", "history": "history.json"},
                "runtime": {"observation_mode": "linux", "limits_enforced": True,
                            "limits": _observations(plan["budget"]), "solver_build": "12.0.2",
                            "qualification": _SYNTHETIC},
            }
            if control.mutate:
                control.mutate(packet)
            # Nonfinite encoding is enabled ONLY for deliberate rejection tests.
            encoded = (json.dumps(packet, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False, allow_nan=True).encode("utf-8")
                       if control.codec == "nonfinite" else canonical_json(packet).encode("utf-8"))
            raw = encoded
            if control.codec == "extra-whitespace":
                raw += b"\n"
            elif control.codec == "duplicate-key":
                raw = b'{"solver_invoked":false,' + encoded[1:]
            with (output / "evidence.json").open("xb") as stream:
                stream.write(raw)
            if control.checksum != "missing":
                digest = hashlib.sha256(encoded if control.checksum == "before-rewrite"
                                        else raw).hexdigest()
                if control.checksum == "wrong":
                    digest = "0" * 64
                with (output / "evidence.sha256").open("xb") as stream:
                    stream.write(digest.encode("ascii") + b"\n")
            if control.padding:
                (output / "padding.bin").write_bytes(b"x" * control.padding)
        control.packets.append(deepcopy(packet))
        count = sum(item.stat().st_size for item in output.rglob("*") if item.is_file())
        return {"bounded_executor": True, "container_exit": 0, "timed_out": False,
            "execution_stopped": True,
                "output_bytes": count, "wall_s": 0.001, "image": _IMAGE,
                "image_id": image_id, "executor": "synthetic-test-transport", **control.host}

    monkeypatch.setattr(runner, "_launch", fake_launch)
    return control


def _execute(transport, data: dict | None = None):
    prepared = runner.prepare(_case() if data is None else data)
    run_id = prepared["run_id"]
    return run_id, runner.execute(run_id)


def _check(status: dict, identifier: str) -> dict:
    return next(item for item in status["assessment"]["checks"] if item["id"] == identifier)


def test_generic_advice_reads_signed_new_artifact_without_changing_lifecycle(transport, isolated):
    """Real tiny FEM/journal with explicitly fake runtime; NOT sandbox qualification."""
    run_id, status = _execute(transport)
    before = {p.relative_to(isolated.root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
              for p in isolated.root.rglob("*") if p.is_file()}
    output = runner.recommend_refinement(run_id)
    assert output["state"] == "NO_REQUIRED_SPATIAL_CORRECTION"
    assert output["artifact_sha256"] == integrity.file_sha256(runner.run_dir(run_id) / "output/error-indicators.json")
    assert output["authorizes_execution"] is False
    assert runner.verify(run_id)["ok"] is True
    assert before == {p.relative_to(isolated.root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                      for p in isolated.root.rglob("*") if p.is_file()}
    assert status["metrics"]["error.indicators_complete"]["value"] is True


def _cannot_accept(run_id: str):
    """Either reject malformed transport or assess it fail-closed, never accept."""
    try:
        status = runner.execute(run_id)
    except (ValueError, IntegrityError):
        verified = runner.verify(run_id)
        assert not verified["ok"] or verified["verdict"] != "ACCEPT"
        with pytest.raises((PermissionError, IntegrityError, ValueError)):
            runner.propose(run_id, _proposal())
        return None
    assert status["assessment"]["verdict"] != "ACCEPT"
    assert status["assessment"]["live_acceptance"] is False
    assert runner.propose(run_id, _proposal())["approved"] is False
    final = runner.finalize(run_id)
    assert final["final_verdict"] != "ACCEPT" and final["live_acceptance"] is False
    assert runner.verify(run_id)["ok"] is True
    return status


def _refined(data: dict, subdivisions: int = 2) -> dict:
    child = deepcopy(data)
    axis = child["problem"]["mesh"]["axes"][0]
    child["problem"]["mesh"]["axes"] = [[
        value for lo, hi in zip(axis, axis[1:], strict=False)
        for value in [lo, *[lo + (hi - lo) * j / subdivisions
                           for j in range(1, subdivisions)]]
    ] + [axis[-1]]]
    return child


def _correction_parent(transport, *, action="REFINE_MESH", transient=False,
                       attempts=3, failure=None):
    if failure:
        name, value = failure

        def mutate(packet):
            packet["metrics"][name]["value"] = value

        transport.mutate = mutate
    run_id, status = _execute(transport, _case(transient=transient, attempts=attempts))
    proposal = _proposal(action, **({"refinement_factor": 2.0}
                                   if action == "REFINE_MESH" else {}))
    ruling = runner.propose(run_id, proposal)
    frozen = runner.verified(run_id)["bundle"].model_dump(mode="json")
    return run_id, status, ruling, frozen


def test_freeze_is_pure_injects_mandatory_checks_once_and_preserves_authored_science(isolated):
    data = _case()
    baseline_ids = {check.id for check in BASELINE}
    data["contract"]["checks"] = [check for check in data["contract"]["checks"]
                                  if check["id"] not in baseline_ids]
    data["contract"]["objectives"] = [objective for objective in data["contract"]["objectives"]
                                      if not set(objective["check_ids"]) & baseline_ids]
    before_data, before_files = deepcopy(data), _snapshot(isolated.root)
    frozen, info = runner.freeze(data)
    twice, repeated = runner.freeze(frozen.model_dump(mode="json"))
    assert data == before_data and _snapshot(isolated.root) == before_files
    assert frozen.contract.authority == "frozen" and twice == frozen
    assert info == repeated and info["estimate"]["cells"] == 4
    assert info["estimate"]["steps"] == 1
    assert {check.id for check in frozen.contract.checks} >= baseline_ids
    assert len(frozen.contract.checks) == len(data["contract"]["checks"]) + len(BASELINE)
    assert frozen.contract.checks[:len(data["contract"]["checks"])] == \
        CaseBundle.model_validate(data).contract.checks


def test_prepare_pins_complete_frozen_inputs_and_never_executes(isolated):
    data = _case(pending=1)
    original = deepcopy(data)
    prepared = runner.prepare(data)
    run_id = prepared["run_id"]
    path = runner.run_dir(run_id)
    st = runner.verified(run_id)
    frozen, plan = st["bundle"], st["plan"]
    assert data == original and prepared["authority"] == "frozen"
    assert plan["contract_sha256"] == sha256_json(frozen.contract)
    assert plan["case_sha256"] == plan["frozen_sha256"] == sha256_json(frozen.problem)
    assert plan["bundle_sha256"] == sha256_json(frozen)
    assert plan["budget"] == frozen.budget.model_dump(mode="json")
    assert prepared["lineage"] == {"root": run_id, "parent": None, "attempt": 1}
    for filename in ("bundle.json", "plan.json"):
        assert (path / filename).read_bytes() == (path / "input" / filename).read_bytes()
    assert st["pending"] == ["hot_reservoir_K"]
    assert [record["event"] for record in st["records"]] == ["prepared"]
    assert all((path / name).is_file() for name in ("mutation.lock", "journal.lock"))
    assert isolated.key.is_file() and not isolated.key.is_relative_to(path)
    assert not (path / "output").exists() and not isolated.slots.exists()
    assert isolated.inspections == []


@pytest.mark.parametrize("study_member", [False, True])
def test_lint_and_prepare_reject_undeclared_science_before_creating_records(
        isolated, study_member):
    data = _case()
    data["contract"]["checks"][-1]["metric"] = "quantity.not_declared"
    before = _snapshot(isolated.root)
    result = runner.lint_bundle(data, study_member=study_member)
    assert result["ok"] is False and result["errors"]
    with pytest.raises(ContractRejected):
        runner.prepare(data, study="test-only-study" if study_member else None)
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("canonical", BASELINE, ids=lambda check: check.id)
@pytest.mark.parametrize("alias", [False, True], ids=["reserved-id", "metric-alias"])
def test_baseline_tampering_is_refused_by_actual_prepare_before_any_write(
        isolated, canonical, alias):
    data = _case()
    for check in data["contract"]["checks"]:
        if check["id"] == canonical.id:
            check.update(operator="eq", threshold=False)
            if alias:
                old_id = check["id"]
                check["id"] = "authored_conflicting_alias"
                for objective in data["contract"]["objectives"]:
                    objective["check_ids"] = [check["id"] if key == old_id else key
                                              for key in objective["check_ids"]]
    before = _snapshot(isolated.root)
    with pytest.raises(ContractRejected, match="mandatory baseline"):
        runner.prepare(data)
    assert _snapshot(isolated.root) == before and not isolated.runs.exists()


def test_synthetic_transport_complete_confirmed_lifecycle_uses_real_tiny_fem(
        isolated, transport):
    data = _case(pending=1)
    prepared = runner.prepare(data)
    run_id = prepared["run_id"]
    assert runner.confirm(run_id, [_confirmation()])["still_pending"] == []
    status = runner.execute(run_id)
    assert status["assessment"]["verdict"] == "ACCEPT"
    assert status["assessment"]["live_acceptance"] is True
    assert all(check["state"] == "PASS" for check in status["assessment"]["checks"])
    assert status["metrics"]["quantity.mean"]["value"] == pytest.approx(350.0)
    assert status["metrics"]["quantity.cold_power"]["value"] == pytest.approx(100.0)
    assert status["runtime"]["qualification"] == _SYNTHETIC
    path = runner.run_dir(run_id)
    raw = (path / "output/evidence.json").read_bytes()
    assert (path / "output/evidence.sha256").read_bytes() == \
        hashlib.sha256(raw).hexdigest().encode("ascii") + b"\n"
    assert status["runtime"]["output_bytes"] == sum(
        item.stat().st_size for item in (path / "output").rglob("*") if item.is_file())
    assert _read_json(path / "output/fields.json")["T"] == pytest.approx(
        [400.0, 375.0, 350.0, 325.0, 300.0])
    assert str(isolated.key) not in raw.decode("utf-8")
    assert str(isolated.config) not in raw.decode("utf-8")
    assert runner.propose(run_id, _proposal())["approved"] is True
    final = runner.finalize(run_id)
    assert final["final_verdict"] == "ACCEPT" and final["live_acceptance"] is True
    receipt = runner.verify(run_id)
    assert receipt["ok"] is True and receipt["records"] == 6
    assert receipt["verdict"] == receipt["final"] == "ACCEPT"
    events = [item["event"] for item in runner.verified(run_id)["records"]]
    assert events == ["prepared", "assumptions_confirmed", "execution_started", "assessed",
                      "ruling", "finalized"]
    assert transport.calls == [run_id] and len(isolated.inspections) == 1
    assert isolated.slots.is_dir() and (isolated.slots / "slot-0.lock").is_file()


def test_real_development_worker_marker_cannot_grant_production_acceptance(transport):
    transport.development = True
    run_id, status = _execute(transport)
    raw = transport.packets[0]
    assert raw["solver_invoked"] is True and raw["errors"] == []
    assert raw["metrics"]["execution.completed"]["value"] is True
    assert raw["runtime"]["observation_mode"] == "developer-injected"
    # Even native-looking injected observations do not erase the mode marker.
    assert raw["runtime"]["limits"]["source"] == "linux-procfs-sysfs"
    assert raw["runtime"]["limits_enforced"] is True
    assert raw["metrics"]["runtime.input_matches"]["value"] is True
    assert status["assessment"]["live_acceptance"] is False
    assert _check(status, "baseline_worker_identity")["state"] == "FAIL"
    assert runner.propose(run_id, _proposal())["approved"] is False
    final = runner.finalize(run_id)
    assert final["final_verdict"] != "ACCEPT" and final["live_acceptance"] is False
    assert runner.verify(run_id)["ok"] is True


@pytest.mark.parametrize("stage", ["prepared", "assessed"])
@pytest.mark.parametrize("relative", [
    "bundle.json", "plan.json", "input/bundle.json", "input/plan.json",
])
def test_input_byte_tampering_blocks_verification_and_mutation(
        isolated, transport, stage, relative):
    prepared = runner.prepare(_case())
    run_id = prepared["run_id"]
    if stage == "assessed":
        runner.execute(run_id)
    path = runner.run_dir(run_id) / relative
    path.write_bytes(path.read_bytes() + b"\n")  # Semantic equality is not byte identity.
    before = _snapshot(isolated.root)
    assert runner.verify(run_id)["ok"] is False
    with pytest.raises(IntegrityError):
        runner.execute(run_id)
    with pytest.raises(IntegrityError):
        runner.propose(run_id, _proposal())
    with pytest.raises(IntegrityError):
        runner.finalize(run_id)
    assert _snapshot(isolated.root) == before
    assert len(transport.calls) == (1 if stage == "assessed" else 0)


@pytest.mark.parametrize("change", [
    "fields.json", "history.json", "evidence.json", "evidence.sha256", "added", "removed",
])
def test_output_artifact_tree_tampering_blocks_recomputed_decisions(
        isolated, transport, change):
    run_id, _ = _execute(transport)
    output = runner.run_dir(run_id) / "output"
    if change == "added":
        (output / "unregistered.txt").write_bytes(b"test-only added artifact")
    elif change == "removed":
        (output / "history.json").unlink()
    else:
        path = output / change
        path.write_bytes(path.read_bytes() + b" ")
    before = _snapshot(isolated.root)
    assert runner.verify(run_id)["ok"] is False
    with pytest.raises(IntegrityError, match="artifacts changed"):
        runner.summary(run_id)
    with pytest.raises(IntegrityError):
        runner.propose(run_id, _proposal())
    with pytest.raises(IntegrityError):
        runner.finalize(run_id)
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("filename", [
    "evidence.json", "assessment.json", "state.json", "report.md", "ruling.json",
    "final_decision.json",
])
def test_convenience_file_tampering_never_changes_signed_recomputation(
        isolated, transport, filename):
    run_id, original = _execute(transport)
    runner.propose(run_id, _proposal())
    expected_final = runner.finalize(run_id)
    path = runner.run_dir(run_id)
    journal = (path / "journal.jsonl").read_bytes()
    (path / filename).write_bytes(b"not JSON: fabricated REJECT convenience content\n")
    before = _snapshot(isolated.root)
    status = runner.summary(run_id)
    assert status["assessment"] == original["assessment"]
    assert status["final"] == expected_final and status["final"]["live_acceptance"] is True
    assert runner.verify(run_id)["ok"] is True
    assert runner.finalize(run_id) == expected_final
    assert (path / "journal.jsonl").read_bytes() == journal
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("checksum", ["missing", "wrong"])
def test_synthetic_transport_missing_or_bad_digest_cannot_accept(transport, checksum):
    transport.checksum = checksum
    run_id = runner.prepare(_case())["run_id"]
    status = _cannot_accept(run_id)
    assert status is not None
    assert status["runtime"]["protocol_errors"]
    assert any("checksum" in item for item in status["assessment"]["unresolved"])


def test_synthetic_transport_checksum_binds_raw_packet_bytes_not_reserialized_json(transport):
    transport.codec, transport.checksum = "extra-whitespace", "before-rewrite"
    run_id = runner.prepare(_case())["run_id"]
    status = _cannot_accept(run_id)
    output = runner.run_dir(run_id) / "output"
    assert (output / "evidence.sha256").read_text(encoding="ascii").strip() != \
        hashlib.sha256((output / "evidence.json").read_bytes()).hexdigest()
    assert status is None or status["runtime"]["protocol_errors"]


def test_synthetic_transport_duplicate_packet_keys_cannot_accept(transport):
    transport.codec = "duplicate-key"
    run_id = runner.prepare(_case())["run_id"]
    _cannot_accept(run_id)
    assert (runner.run_dir(run_id) / "output/evidence.json").read_bytes().count(
        b'"solver_invoked":') == 2


@pytest.mark.parametrize("field", [
    "run_id", "contract_sha256", "case_sha256", "bundle_sha256", "code_sha256",
])
def test_synthetic_transport_each_identity_mismatch_blocks_acceptance(transport, field):
    def mutate(packet):
        packet[field] = "20990101T000000Z-deadbeef" if field == "run_id" else "f" * 64

    transport.mutate = mutate
    run_id = runner.prepare(_case())["run_id"]
    status = _cannot_accept(run_id)
    assert status is not None
    assert _check(status, "baseline_worker_identity")["state"] == "FAIL"


@pytest.mark.parametrize("mode", [None, "fixture", "developer-injected"])
def test_synthetic_transport_requires_production_observation_mode(transport, mode):
    def mutate(packet):
        packet["runtime"]["observation_mode"] = mode

    transport.mutate = mutate
    run_id = runner.prepare(_case())["run_id"]
    _cannot_accept(run_id)


def test_host_code_change_after_freeze_blocks_before_inspection_or_launch(isolated, transport):
    run_id = runner.prepare(_case())["run_id"]
    original = runner.verified(run_id)["plan"]["code_sha256"]
    changed = "f" * 64 if original != "f" * 64 else "e" * 64
    isolated.monkeypatch.setattr(runner, "code_sha", lambda: changed)
    before = _snapshot(isolated.root)
    with pytest.raises(IntegrityError, match="source changed"):
        runner.execute(run_id)
    assert _snapshot(isolated.root) == before
    assert isolated.inspections == [] and transport.calls == []


@pytest.mark.parametrize("name", [
    "runtime.input_matches", "worker.code_matches", "runtime.limits_enforced",
])
def test_synthetic_transport_negative_worker_attestations_cannot_accept(transport, name):
    def mutate(packet):
        packet["metrics"][name]["value"] = False

    transport.mutate = mutate
    _cannot_accept(runner.prepare(_case())["run_id"])


@pytest.mark.parametrize("name", [
    "runtime.input_matches", "worker.code_matches", "runtime.limits_enforced",
])
@pytest.mark.parametrize("field,value", [("unit", "s"), ("status", "invalid")])
def test_synthetic_transport_invalid_attestation_units_or_status_cannot_be_laundered(
        transport, name, field, value):
    def mutate(packet):
        packet["metrics"][name][field] = value

    transport.mutate = mutate
    _cannot_accept(runner.prepare(_case())["run_id"])


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf], ids=["NaN", "Inf", "-Inf"])
def test_synthetic_transport_nonfinite_wire_metrics_fail_closed(transport, value):
    def mutate(packet):
        packet["metrics"]["quantity.mean"]["value"] = value

    transport.mutate, transport.codec = mutate, "nonfinite"
    run_id = runner.prepare(_case())["run_id"]
    _cannot_accept(run_id)
    assert transport.calls == [run_id]


@pytest.mark.parametrize("unit", ["degC", "W", " "])
def test_synthetic_transport_actual_quantity_units_are_checked(transport, unit):
    def mutate(packet):
        packet["metrics"]["quantity.mean"]["unit"] = unit

    transport.mutate = mutate
    status = _cannot_accept(runner.prepare(_case())["run_id"])
    assert status is not None and _check(status, "mean_range")["state"] == "UNKNOWN"


@pytest.mark.parametrize("value", ["NaN", "350.0", True])
def test_synthetic_transport_nonnumeric_quantity_values_never_pass(transport, value):
    def mutate(packet):
        packet["metrics"]["quantity.mean"]["value"] = value

    transport.mutate = mutate
    status = _cannot_accept(runner.prepare(_case())["run_id"])
    # Strict record validation may reject textual NaN before an assessment;
    # that is also fail-closed, not a requirement to manufacture UNKNOWN.
    assert status is None or _check(status, "mean_range")["state"] == "UNKNOWN"


@pytest.mark.parametrize("host", [
    {"bounded_executor": False}, {"container_exit": 7}, {"timed_out": True},
], ids=["unbounded", "nonzero-exit", "whole-worker-timeout"])
def test_synthetic_transport_requires_bounded_successful_host_execution(transport, host):
    transport.host = host
    status = _cannot_accept(runner.prepare(_case())["run_id"])
    assert status is not None and _check(status, "baseline_limits")["state"] == "FAIL"


def test_host_recounts_exact_output_bytes_instead_of_trusting_packet_or_launch(transport):
    data = _case()
    data["budget"]["max_output_mb"] = 1
    transport.padding, transport.host = _MIB, {"output_bytes": 0}
    run_id = runner.prepare(data)["run_id"]
    status = _cannot_accept(run_id)
    assert status is not None
    actual = sum(path.stat().st_size for path in (runner.run_dir(run_id) / "output").rglob("*")
                 if path.is_file())
    assert actual > _MIB and status["runtime"]["output_bytes"] == actual
    assert transport.packets[0]["metrics"]["execution.output_budget_ok"]["value"] is True
    assert _check(status, "baseline_output")["state"] == "FAIL"


@pytest.mark.parametrize("change", ["imbalance", "unit", "missing"])
def test_host_recomputes_independent_energy_gate_from_frozen_tolerance(transport, change):
    def mutate(packet):
        packet["metrics"]["energy.balance_ok"] = _bool_metric(True)
        if change == "imbalance":
            packet["metrics"]["energy.max_imbalance_relative"]["value"] = 0.5
        elif change == "unit":
            packet["metrics"]["energy.max_imbalance_relative"]["unit"] = "W"
        else:
            del packet["metrics"]["energy.max_imbalance_relative"]

    transport.mutate = mutate
    status = _cannot_accept(runner.prepare(_case())["run_id"])
    assert status is not None
    assert _check(status, "baseline_energy")["state"] == (
        "FAIL" if change == "imbalance" else "UNKNOWN")


def test_false_accept_and_fabricated_conveniences_are_refused_and_one_refusal_is_binding(
        isolated, transport):
    def mutate(packet):
        packet["metrics"]["quantity.mean"]["value"] = 450.0

    transport.mutate = mutate
    run_id, status = _execute(transport)
    assert status["assessment"]["verdict"] == "REJECT"
    path = runner.run_dir(run_id)
    _write_json(path / "assessment.json", {"verdict": "ACCEPT", "live_acceptance": True})
    _write_json(path / "evidence.json", {"origin": "native", "solver_invoked": True})
    refused = runner.propose(run_id, _proposal())
    assert refused["approved"] is False
    _write_json(path / "ruling.json", {"approved": True, "terminal_verdict": "ACCEPT"})
    before = _snapshot(isolated.root)
    for action in ("ACCEPT", "FAIL_SAFELY", "REBUILD_CASE"):
        with pytest.raises(PermissionError, match="one ruling"):
            runner.propose(run_id, _proposal(action))
    assert _snapshot(isolated.root) == before
    final = runner.finalize(run_id)
    assert final["scientific_verdict"] == "REJECT"
    assert final["final_verdict"] == "INCONCLUSIVE" and final["live_acceptance"] is False
    assert runner.verify(run_id)["ok"] is True


def test_unknown_citation_refusal_cannot_be_replaced_by_a_second_accept(transport):
    run_id, status = _execute(transport)
    assert status["assessment"]["verdict"] == "ACCEPT"
    refused = runner.propose(run_id, _proposal(evidence_cited=["not.real.evidence"]))
    assert refused["approved"] is False
    with pytest.raises(PermissionError):
        runner.propose(run_id, _proposal())
    final = runner.finalize(run_id)
    assert final["final_verdict"] == "INCONCLUSIVE" and final["live_acceptance"] is False


def test_duplicate_execute_and_ruling_are_refused_but_finalize_is_read_only_idempotent(
        isolated, transport):
    run_id, _ = _execute(transport)
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="already queued/started"):
        runner.execute(run_id)
    assert _snapshot(isolated.root) == before and transport.calls == [run_id]
    runner.propose(run_id, _proposal())
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="one ruling"):
        runner.propose(run_id, _proposal())
    assert _snapshot(isolated.root) == before
    final = runner.finalize(run_id)
    before = _snapshot(isolated.root)
    assert runner.finalize(run_id) == final
    assert _snapshot(isolated.root) == before and transport.calls == [run_id]


def test_pending_confirmations_gate_execution_and_partial_confirmations_still_block(
        isolated, transport):
    run_id = runner.prepare(_case(pending=2))["run_id"]
    status = runner.summary(run_id)
    assert status["state"] == "awaiting_confirmation"
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="confirmations"):
        runner.execute(run_id)
    with pytest.raises(PermissionError):
        runner.propose(run_id, _proposal())
    with pytest.raises(PermissionError):
        runner.finalize(run_id)
    assert _snapshot(isolated.root) == before
    assert transport.calls == [] and isolated.inspections == []
    assert runner.confirm(run_id, [_confirmation()])["still_pending"] == ["cold_reservoir_K"]
    with pytest.raises(PermissionError, match="confirmations"):
        runner.execute(run_id)
    assert runner.confirm(run_id, [_confirmation("cold_reservoir_K")])["still_pending"] == []
    assert runner.execute(run_id)["assessment"]["verdict"] == "ACCEPT"
    assumptions = runner.verified(run_id)["bundle"].contract.assumptions
    assert len([item for item in assumptions if item.source == "needs_confirmation"]) == 2


@pytest.mark.parametrize("confirmations", [
    [], [_confirmation("unknown")], [_confirmation(), _confirmation()],
    [{**_confirmation(), "decision": "approved"}],
    [{**_confirmation(), "confirmed_by": ""}],
    [{**_confirmation(), "automatic": True}],
], ids=["empty", "unknown", "duplicate", "wrong-decision", "no-user", "automatic"])
def test_invalid_confirmations_append_nothing(isolated, confirmations):
    run_id = runner.prepare(_case(pending=1))["run_id"]
    before = _snapshot(isolated.root)
    with pytest.raises(ValueError):
        runner.confirm(run_id, confirmations)
    assert _snapshot(isolated.root) == before
    assert runner.summary(run_id)["pending_assumptions"] == ["hot_reservoir_K"]


def test_already_confirmed_parameter_cannot_be_confirmed_again(isolated):
    run_id = runner.prepare(_case(pending=2))["run_id"]
    runner.confirm(run_id, [_confirmation()])
    before = _snapshot(isolated.root)
    with pytest.raises(ValueError, match="currently pending"):
        runner.confirm(run_id, [_confirmation()])
    assert _snapshot(isolated.root) == before


def test_confirmation_after_execution_started_is_refused_without_a_write(isolated, transport):
    run_id = runner.prepare(_case(pending=1))["run_id"]
    runner.confirm(run_id, [_confirmation()])
    runner.execute(run_id)
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="precede"):
        runner.confirm(run_id, [_confirmation()])
    assert _snapshot(isolated.root) == before


def test_signed_confirmation_replay_after_execution_is_detected_by_verification(transport):
    run_id, _ = _execute(transport)
    integrity.append(runner.run_dir(run_id), "assumptions_confirmed",
                     confirmations=[_confirmation()])
    result = runner.verify(run_id)
    assert result["ok"] is False and "confirmation recorded after" in result["error"]


def test_detached_request_is_only_queued_once_and_cannot_accept_or_confirm(
        isolated, transport):
    created = []

    def fake_popen(argv, **kwargs):
        created.append(list(argv))
        assert kwargs["stdin"] == subprocess.DEVNULL
        return SimpleNamespace(pid=123456)

    isolated.monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)
    run_id = runner.prepare(_case())["run_id"]
    queued = runner.execute(run_id, detach=True)
    assert queued["state"] == "queued" and queued["pid"] == 123456
    assert created == [[sys.executable, "-m", "discovery_thermal.cli", "execute", run_id,
                        "--_queued"]]
    before = _snapshot(isolated.root)
    status = runner.summary(run_id)
    assert status["state"] == "queued" and status["liveness"]["running"] is None
    for detach in (False, True):
        with pytest.raises(PermissionError):
            runner.execute(run_id, detach=detach)
    with pytest.raises(PermissionError, match="precede"):
        runner.confirm(run_id, [_confirmation()])
    with pytest.raises(PermissionError):
        runner.finalize(run_id)
    assert _snapshot(isolated.root) == before
    assert transport.calls == [] and isolated.inspections == []
    # Claim the recorded request through the real host execution path, with
    # only its transport replaced. A queue label is not evidence of execution.
    assert runner.execute(run_id, _queued=True)["assessment"]["verdict"] == "ACCEPT"
    assert transport.calls == [run_id] and len(created) == 1


def test_internal_queued_flag_without_record_is_not_an_authorization(isolated, transport):
    run_id = runner.prepare(_case())["run_id"]
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="no recorded"):
        runner.execute(run_id, _queued=True)
    assert _snapshot(isolated.root) == before and transport.calls == []


def test_detached_spawn_oserror_is_replayable_without_consuming_a_worker_attempt(isolated, transport):
    created = []
    sentinel = "PRIVATE-DETACH-LAUNCH-ERROR-MUST-NOT-BE-JOURNALED"

    def fail(argv, **kwargs):
        created.append(list(argv))
        raise OSError(sentinel)

    isolated.monkeypatch.setattr(runner.subprocess, "Popen", fail)
    run_id = runner.prepare(_case(attempts=1))["run_id"]
    path = runner.run_dir(run_id)
    frozen = {name: (path / name).read_bytes() for name in ("bundle.json", "plan.json")}
    with pytest.raises(OSError):
        runner.execute(run_id, detach=True)
    status = runner.summary(run_id)
    state = runner.verified(run_id)
    assert status["state"] == "queue_failed" and state["queued"] is False
    assert status["liveness"]["running"] is False
    assert state["started"] is False and state["assessed"] is None
    assert status["assessment"] is None and status["final"] is None
    assert status["metrics"] == {} and runner.verify(run_id)["ok"] is True
    assert len(created) == 1 and transport.calls == [] and not (path / "output").exists()
    assert not isolated.slots.exists() and isolated.inspections == []
    records = state["records"]
    assert [row["event"] for row in records] == ["prepared", "execution_queued", "execution_queue_failed"]
    assert records[-1]["queue_seq"] == records[-2]["seq"]
    assert records[-1]["child_created"] is False and records[-1]["failure_stage"] == "process_create"
    assert sentinel not in (path / "journal.jsonl").read_text(encoding="utf-8")
    assert state["plan"]["attempt"] == 1 and state["plan"]["budget"]["max_attempts"] == 1
    for action in (lambda: runner.execute(run_id, _queued=True), lambda: runner.finalize(run_id),
                   lambda: runner.propose(run_id, _proposal("ACCEPT"))):
        with pytest.raises(PermissionError):
            action()
    # A failed creation has no worker to duplicate. Only a separate, explicit
    # request may try again; it must not overwrite the first attempt's log.
    log_before = (path / "execute.log").read_bytes()
    logs = []

    def success(argv, **kwargs):
        created.append(list(argv))
        logs.append(Path(kwargs["stdout"].name))
        return SimpleNamespace(pid=123456)

    isolated.monkeypatch.setattr(runner.subprocess, "Popen", success)
    queued = runner.execute(run_id, detach=True)
    assert queued["state"] == "queued" and len(created) == 2
    assert len(logs) == 1 and logs[0] != path / "execute.log"
    assert (path / "execute.log").read_bytes() == log_before
    assert {name: (path / name).read_bytes() for name in frozen} == frozen
    assert runner.verified(run_id)["started"] is False
    with pytest.raises(PermissionError):
        runner.execute(run_id, detach=True)
    assert len(created) == 2 and transport.calls == []


def test_detached_spawn_log_open_failure_does_not_leave_an_active_queue(isolated, transport):
    run_id = runner.prepare(_case())["run_id"]
    path = runner.run_dir(run_id)
    log = path / "execute.log"
    log.write_bytes(b"preserve pre-existing log")
    with pytest.raises(FileExistsError):
        runner.execute(run_id, detach=True)
    st = runner.verified(run_id)
    assert st["queued"] is False and st["started"] is False
    assert runner.summary(run_id)["state"] == "queue_failed"
    assert st["records"][-1]["failure_stage"] == "log_open"
    assert log.read_bytes() == b"preserve pre-existing log" and transport.calls == []


def test_detached_spawn_unknown_failure_does_not_clear_the_queue(isolated, transport):
    def unknown(*args, **kwargs):
        raise RuntimeError("synthetic unknown ownership, not a proven OSError")

    isolated.monkeypatch.setattr(runner.subprocess, "Popen", unknown)
    run_id = runner.prepare(_case())["run_id"]
    with pytest.raises(RuntimeError):
        runner.execute(run_id, detach=True)
    assert runner.summary(run_id)["state"] == "queued"
    assert runner.verified(run_id)["queued"] is True
    with pytest.raises(PermissionError):
        runner.execute(run_id)
    assert transport.calls == []


def test_detached_spawn_close_error_after_returned_child_keeps_active_queue(isolated, transport):
    run_id = runner.prepare(_case())["run_id"]
    path = runner.run_dir(run_id)
    original = Path.open

    class CloseFailure:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self.stream

        def __exit__(self, *args):
            self.stream.close()
            raise OSError("synthetic parent log-close failure after a child was returned")

    def opened(self, *args, **kwargs):
        stream = original(self, *args, **kwargs)
        return CloseFailure(stream) if self == path / "execute.log" else stream

    isolated.monkeypatch.setattr(Path, "open", opened)
    isolated.monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: SimpleNamespace(pid=123456))
    with pytest.raises(OSError):
        runner.execute(run_id, detach=True)
    assert runner.summary(run_id)["state"] == "queued"
    assert [row["event"] for row in runner.verified(run_id)["records"]] == ["prepared", "execution_queued"]
    with pytest.raises(PermissionError):
        runner.execute(run_id)
    assert transport.calls == []


def test_detached_spawn_failed_creation_allows_only_explicit_same_budget_execution(isolated, transport):
    calls = []

    def failed(*args, **kwargs):
        calls.append(True)
        raise OSError("synthetic process creation failure")

    isolated.monkeypatch.setattr(runner.subprocess, "Popen", failed)
    run_id = runner.prepare(_case(attempts=1))["run_id"]
    before = runner.verified(run_id)["plan"]
    with pytest.raises(OSError):
        runner.execute(run_id, detach=True)
    assert calls == [True] and transport.calls == []
    # This separate caller request, not the failed launch, starts the only
    # permitted worker using the original frozen plan and allowance.
    status = runner.execute(run_id)
    assert status["assessment"] is not None and transport.calls == [run_id]
    assert runner.verified(run_id)["plan"] == before
    assert [row["event"] for row in runner.verified(run_id)["records"]].count("execution_started") == 1
    with pytest.raises(PermissionError):
        runner.execute(run_id)
    assert calls == [True] and transport.calls == [run_id]


@pytest.mark.parametrize("change", [
    {"queue_seq": 999}, {"queue_seq": True}, {"child_created": True},
    {"failure_stage": "worker"}, {"launch_error": "unknown"},
])
def test_detached_spawn_failure_must_match_the_active_request(isolated, change):
    isolated.monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: SimpleNamespace(pid=123456))
    run_id = runner.prepare(_case())["run_id"]
    runner.execute(run_id, detach=True)
    queue = runner.verified(run_id)["records"][-1]
    event = {"queue_seq": queue["seq"], "child_created": False,
             "failure_stage": "process_create", "launch_error": "OSError", **change}
    integrity.append(runner.run_dir(run_id), "execution_queue_failed", **event)
    assert runner.verify(run_id)["ok"] is False


@pytest.mark.parametrize("event", [
    {"queue_seq": 1, "child_created": False, "failure_stage": "process_create", "launch_error": "OSError"},
    {"queue_seq": -1, "child_created": False, "failure_stage": "process_create", "launch_error": "OSError"},
    {"queue_seq": 1, "child_created": True, "failure_stage": "process_create", "launch_error": "OSError"},
    {"queue_seq": 1, "child_created": False, "failure_stage": "worker", "launch_error": "OSError"},
])
def test_detached_spawn_failure_replay_requires_its_active_queue(isolated, event):
    run_id = runner.prepare(_case())["run_id"]
    integrity.append(runner.run_dir(run_id), "execution_queue_failed", **event)
    assert runner.verify(run_id)["ok"] is False


def test_direct_status_and_verify_unknown_run_do_not_create_native_directories(isolated):
    run_id = "20990101T000000Z-deadbeef"
    before = _snapshot(isolated.root)
    assert runner.runs_root() == isolated.runs
    with pytest.raises(FileNotFoundError):
        runner.summary(run_id)
    assert runner.verify(run_id)["ok"] is False
    assert _snapshot(isolated.root) == before
    assert all(not path.exists() for path in (
        isolated.home, isolated.runs, isolated.key.parent, isolated.slots))


@pytest.mark.parametrize("run_id", ["../escape", "bad", "20261124T000000Z-ABCDEF01"])
def test_invalid_direct_status_identity_creates_nothing(isolated, run_id):
    before = _snapshot(isolated.root)
    with pytest.raises(ValueError, match="run id"):
        runner.summary(run_id)
    assert runner.verify(run_id)["ok"] is False
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("missing", ["journal", "journal-lock", "key", "key-lock"])
def test_verify_missing_journal_key_or_persistent_lock_never_recreates_it(isolated, missing):
    run_id = runner.prepare(_case())["run_id"]
    path = runner.run_dir(run_id)
    absent = {"journal": path / "journal.jsonl", "journal-lock": path / "journal.lock",
              "key": isolated.key, "key-lock": isolated.key.with_name("journal.key.lock")}[missing]
    absent.unlink()
    before = _snapshot(isolated.root)
    assert runner.verify(run_id)["ok"] is False
    with pytest.raises(IntegrityError, match="missing"):
        runner.verified(run_id)
    assert not absent.exists() and _snapshot(isolated.root) == before


@pytest.mark.parametrize("stage", ["prepared", "assessed", "finalized"])
def test_repeated_read_only_snapshots_preserve_every_byte_hash_and_write_time(
        isolated, transport, stage):
    run_id = runner.prepare(_case())["run_id"]
    if stage != "prepared":
        runner.execute(run_id)
    if stage == "finalized":
        runner.propose(run_id, _proposal())
        runner.finalize(run_id)
    expected = runner.summary(run_id)
    before = _snapshot(isolated.root)
    for _ in range(3):
        assert runner.summary(run_id) == expected
        assert runner.verify(run_id)["ok"] is True
        assert runner.verified(run_id)["plan"]["run_id"] == run_id
    assert _snapshot(isolated.root) == before


def test_refinement_child_preserves_contract_budget_and_root_and_is_single_use(
        isolated, transport):
    parent, _, ruling, frozen = _correction_parent(transport)
    assert ruling["approved"] is True
    child = runner.prepare(_refined(frozen), parent_run_id=parent)
    st = runner.verified(child["run_id"])
    assert child["lineage"] == {"root": parent, "parent": parent, "attempt": 2}
    assert st["bundle"].contract.model_dump() == frozen["contract"]
    assert st["bundle"].budget.model_dump() == frozen["budget"]
    assert st["plan"]["contract_sha256"] == runner.verified(parent)["plan"]["contract_sha256"]
    assert st["plan"]["case_sha256"] != runner.verified(parent)["plan"]["case_sha256"]
    assert runner.verified(parent)["children"] == [child["run_id"]]
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="already used"):
        runner.prepare(_refined(frozen), parent_run_id=parent)
    assert _snapshot(isolated.root) == before
    assert runner.verify(parent)["ok"] is True and runner.verify(child["run_id"])["ok"]
    assert transport.calls == [parent]  # Staging a correction does not run it.


@pytest.mark.parametrize("field,value", [
    ("max_attempts", 4), ("wall_seconds", 61), ("cpus", 2), ("memory_mb", 1024),
    ("max_cells", 65), ("max_output_mb", 5), ("max_end_time", 2.0),
])
def test_correction_cannot_change_any_valid_frozen_budget_cap(
        isolated, transport, field, value):
    parent, _, ruling, frozen = _correction_parent(transport)
    assert ruling["approved"] is True
    child = _refined(frozen)
    child["budget"][field] = value
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="complete frozen budget"):
        runner.prepare(child, parent_run_id=parent)
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("field", ["contract", "diagnostics"])
def test_correction_cannot_relax_same_contract_or_diagnostics(isolated, transport, field):
    parent, _, ruling, frozen = _correction_parent(transport)
    assert ruling["approved"] is True
    child = _refined(frozen)
    if field == "contract":
        child["contract"]["checks"][-1]["threshold"] = 0.2
    else:
        child["diagnostics"]["energy_tolerance"] = 0.03
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="preserve contract"):
        runner.prepare(child, parent_run_id=parent)
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("change", ["same-grid", "nonnested", "bounds", "too-fine", "physics"])
def test_refinement_is_only_the_specifically_approved_nested_same_problem(
        isolated, transport, change):
    parent, _, ruling, frozen = _correction_parent(transport)
    assert ruling["approved"] is True
    child = _refined(frozen)
    if change == "same-grid":
        child["problem"]["mesh"] = deepcopy(frozen["problem"]["mesh"])
    elif change == "nonnested":
        child["problem"]["mesh"]["axes"] = [[0.0, 0.02, 0.04, 0.06, 0.08, 0.1]]
    elif change == "bounds":
        child["problem"]["mesh"]["axes"][0][-1] = 0.11
    elif change == "too-fine":
        child = _refined(frozen, 4)
    else:
        child["problem"]["materials"]["solid"]["conductivity_W_mK"] = 12.0
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError):
        runner.prepare(child, parent_run_id=parent)
    assert _snapshot(isolated.root) == before


def test_attempt_exhaustion_refuses_correction_and_stages_no_child(isolated, transport):
    parent, _, ruling, frozen = _correction_parent(transport, attempts=1)
    assert ruling["approved"] is False and "attempt budget exhausted" in " ".join(ruling["reasons"])
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="no unused approved correction"):
        runner.prepare(_refined(frozen), parent_run_id=parent)
    assert _snapshot(isolated.root) == before


def test_finalized_parent_cannot_consume_an_old_correction_permission(isolated, transport):
    parent, _, ruling, frozen = _correction_parent(transport)
    assert ruling["approved"] is True
    runner.finalize(parent)
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="no unused approved correction"):
        runner.prepare(_refined(frozen), parent_run_id=parent)
    assert _snapshot(isolated.root) == before


def test_rebuild_changes_solver_settings_only_and_never_executes_a_child(isolated, transport):
    parent, _, ruling, frozen = _correction_parent(
        transport, action="REBUILD_CASE", failure=("execution.solver_ok", False))
    assert ruling["approved"] is True
    child = deepcopy(frozen)
    child["problem"]["solver"]["relaxation"] = 0.5
    prepared = runner.prepare(child, parent_run_id=parent)
    assert prepared["lineage"]["attempt"] == 2 and transport.calls == [parent]
    assert runner.verify(prepared["run_id"])["ok"] is True


def test_rebuild_cannot_change_physics_even_when_a_setup_defect_was_approved(isolated, transport):
    parent, _, ruling, frozen = _correction_parent(
        transport, action="REBUILD_CASE", failure=("execution.solver_ok", False))
    assert ruling["approved"] is True
    frozen["problem"]["cross_section_m2"] = 0.02
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="solver settings only"):
        runner.prepare(frozen, parent_run_id=parent)
    assert _snapshot(isolated.root) == before


def test_time_step_reduction_stages_only_smaller_step_with_same_horizon_and_budget(transport):
    parent, _, ruling, frozen = _correction_parent(
        transport, action="REDUCE_TIME_STEP", transient=True,
        failure=("execution.solver_ok", False))
    assert ruling["approved"] is True
    child = deepcopy(frozen)
    child["problem"]["time"]["step_s"] = 0.25
    prepared = runner.prepare(child, parent_run_id=parent)
    new = runner.verified(prepared["run_id"])["bundle"]
    assert new.problem.time.step_s == 0.25 and new.problem.time.end_time_s == 1.0
    assert new.problem.time.max_steps == frozen["problem"]["time"]["max_steps"]
    assert new.budget.model_dump() == frozen["budget"]
    assert sha256_json(new.contract) == sha256_json(frozen["contract"])
    assert transport.calls == [parent]


@pytest.mark.parametrize("change", ["same", "larger", "horizon", "steps-cap", "initial-state"])
def test_time_step_correction_cannot_change_any_other_physical_or_step_setting(
        isolated, transport, change):
    parent, _, ruling, frozen = _correction_parent(
        transport, action="REDUCE_TIME_STEP", transient=True,
        failure=("execution.solver_ok", False))
    assert ruling["approved"] is True
    child = deepcopy(frozen)
    time_data = child["problem"]["time"]
    time_data["step_s"] = 0.25
    if change == "same":
        time_data["step_s"] = 0.5
    elif change == "larger":
        time_data["step_s"] = 1.0
    elif change == "horizon":
        time_data["end_time_s"] = 0.75
    elif change == "steps-cap":
        time_data["max_steps"] = 16
    else:
        time_data["initial_temperature_K"] = 300.0
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="reduce only step_s"):
        runner.prepare(child, parent_run_id=parent)
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("change", ["step-count", "end-cap"])
def test_time_step_reduction_cannot_expand_frozen_step_or_end_caps(
        isolated, transport, change):
    parent, _, ruling, frozen = _correction_parent(
        transport, action="REDUCE_TIME_STEP", transient=True,
        failure=("execution.solver_ok", False))
    assert ruling["approved"] is True
    child = deepcopy(frozen)
    if change == "step-count":
        child["problem"]["time"]["step_s"] = 0.0625
    else:
        child["problem"]["time"].update(step_s=0.25, end_time_s=1.5)
    before = _snapshot(isolated.root)
    with pytest.raises(ValueError, match="max_steps|max_end_time"):
        runner.prepare(child, parent_run_id=parent)
    assert _snapshot(isolated.root) == before


@pytest.mark.parametrize("transient,failure", [
    (False, ("execution.solver_ok", False)), (True, None),
    (True, ("energy.max_imbalance_relative", 0.5)), (True, ("quantity.mean", 351.0)),
], ids=["steady", "healthy", "conservation-only", "reference-only"])
def test_time_step_reduction_needs_transient_numerical_or_admissibility_failure(
        transport, transient, failure):
    _, _, ruling, _ = _correction_parent(
        transport, action="REDUCE_TIME_STEP", transient=transient, failure=failure)
    assert ruling["approved"] is False


def test_unenforced_limits_setting_is_not_a_host_fallback(isolated, transport):
    run_id = runner.prepare(_case())["run_id"]
    isolated.settings["allow_unenforced_limits"] = True
    before = _snapshot(isolated.root)
    with pytest.raises(PermissionError, match="no unenforced-limits fallback"):
        runner.execute(run_id)
    assert _snapshot(isolated.root) == before
    assert isolated.inspections == [] and transport.calls == []


@pytest.mark.parametrize("returncode,stdout", [(1, ""), (0, "mutable:tag"), (0, "f" * 63)])
def test_missing_or_unpinned_image_is_refused_without_build_pull_or_start(
        isolated, transport, returncode, stdout):
    run_id = runner.prepare(_case())["run_id"]
    isolated.image_result.returncode, isolated.image_result.stdout = returncode, stdout
    before = _snapshot(isolated.root)
    with pytest.raises(RuntimeError, match="no build or pull"):
        runner.execute(run_id)
    assert _snapshot(isolated.root) == before
    assert len(isolated.inspections) == 1 and transport.calls == []


def test_launch_failure_is_recorded_once_and_does_not_silently_retry(isolated):
    calls = []

    def failed_spawn(argv, **kwargs):
        calls.append(list(argv))
        raise OSError("test-only transport launch failure")

    isolated.monkeypatch.setattr(runner, "_launch", _REAL_LAUNCH)
    isolated.monkeypatch.setattr(runner.subprocess, "Popen", failed_spawn)
    run_id = runner.prepare(_case())["run_id"]
    status = runner.execute(run_id)
    assert status["assessment"]["live_acceptance"] is False
    assert status["runtime"]["bounded_executor"] is False
    assert status["runtime"]["launch_error"] == "OSError"
    assert status["runtime"]["execution_stopped"] is True
    assert status["runtime"]["container_exit"] is None
    assert runner.verify(run_id)["ok"] is True
    with pytest.raises(PermissionError):
        runner.execute(run_id)
    assert len(calls) == 1 and calls[0][:2] == [_RUNTIME, "run"]
    assert runner.propose(run_id, _proposal("FAIL_SAFELY"))["approved"] is True
    assert runner.finalize(run_id)["live_acceptance"] is False


@pytest.mark.parametrize("container", [True, False], ids=["container", "platform-child"])
@pytest.mark.parametrize("timeout", [False, True], ids=["completed", "hard-timeout"])
def test_real_launch_command_and_whole_worker_timeout_with_only_fake_processes(
        isolated, container, timeout):
    run_id = runner.prepare(_case())["run_id"]
    st = runner.verified(run_id)
    waits, commands, captures, kills = [], [], [], []

    class FakeProcess:
        pid = 123456
        returncode = None

        def poll(self):
            return self.returncode

        def wait(self, *, timeout):
            waits.append(timeout)
            if len(waits) == 1 and hard_timeout:
                raise subprocess.TimeoutExpired("synthetic-worker", timeout)
            self.returncode = -9 if hard_timeout else 0
            return self.returncode

        def kill(self):
            kills.append(True)

    hard_timeout = timeout

    def fake_popen(argv, **kwargs):
        # Retain environment NAMES only, never credential/config values.
        captures.append({"argv": list(argv), "env_names": set(kwargs["env"]),
                         "stdin": kwargs["stdin"], "stderr": kwargs["stderr"]})
        assert kwargs["start_new_session"] is (os.name != "nt")
        assert kwargs["close_fds"] is True
        assert Path(kwargs["stdout"].name) == st["path"] / "worker.log"
        return FakeProcess()

    def fake_cleanup(argv, **kwargs):
        commands.append(list(argv))
        assert kwargs["timeout"] == 30 and kwargs["check"] is False
        return subprocess.CompletedProcess(argv, 0, "", "")

    isolated.monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)
    isolated.monkeypatch.setattr(runner.subprocess, "run", fake_cleanup)
    if os.name != "nt":
        isolated.monkeypatch.setattr(runner.os, "killpg", lambda pid, sig: kills.append(True))
    result = _REAL_LAUNCH(st["path"], st["plan"], _RUNTIME if container else None, _IMAGE_ID)
    assert len(captures) == 1
    assert waits == ([60, 30] if timeout else [60])
    assert result["timed_out"] is timeout
    assert result["container_exit"] == (-9 if timeout else 0)
    assert result["bounded_executor"] is True
    assert result["execution_stopped"] is True and result["process_reaped"] is True
    assert result["cleanup_errors"] == []
    assert not any(name.startswith(("DISCOVERY_THERMAL_", "DISCOVERY_PHYSICS_"))
                   for name in captures[0]["env_names"])
    assert captures[0]["stdin"] == subprocess.DEVNULL
    assert captures[0]["stderr"] == subprocess.STDOUT
    argv = captures[0]["argv"]
    expected_cleanup = []
    if container:
        assert argv[:3] == [_RUNTIME, "run", "--rm"]
        for flag, value in (("--pull", "never"), ("--network", "none"),
                            ("--user", "10001:10001"), ("--cap-drop", "ALL"),
                            ("--security-opt", "no-new-privileges"), ("--cpus", "1"),
                            ("--memory", "512m"), ("--memory-swap", "512m"),
                            ("--pids-limit", "4096")):
            assert argv[argv.index(flag) + 1] == value
        assert "--read-only" in argv
        mounts = [argv[index + 1] for index, value in enumerate(argv) if value == "-v"]
        assert mounts == [f"{st['path'] / 'input'}:/input:ro",
                          f"{st['path'] / 'output'}:/output:rw"]
        assert argv[-6:] == [_IMAGE_ID, "python", "-m", "discovery_thermal.worker",
                            "/input", "/output"]
        assert all(str(secret_path) not in " ".join(argv)
                   for secret_path in (isolated.key, isolated.config, isolated.home))
    else:
        assert argv == [sys.executable, "-m", "discovery_thermal.worker",
                        str(st["path"] / "input"), str(st["path"] / "output")]
    if timeout:
        if os.name == "nt":
            expected_cleanup.append(["taskkill", "/PID", "123456", "/T", "/F"])
        else:
            assert kills == [True]
        if container:
            expected_cleanup.append([_RUNTIME, "kill", f"pt-{run_id}"])
    if container:
        expected_cleanup.append([_RUNTIME, "rm", "-f", f"pt-{run_id}"])
    assert commands == expected_cleanup
    assert not (st["path"] / "output").exists()


@pytest.mark.parametrize("fault,worker_timeout", [
    ("runtime-kill-timeout", True), ("runtime-kill-oserror", True),
    ("tree-timeout", True), ("reap-timeout", True),
    ("remove-timeout", False), ("remove-oserror", False),
    ("remove-nonzero", False), ("inspection-timeout", False),
    ("inspection-nonzero", False), ("container-remains", False),
])
def test_launch_cleanup_failures_remain_independent_and_truthful(
        isolated, fault, worker_timeout):
    """Fault injection only: no process, container, or sandbox is started."""
    run_id = runner.prepare(_case())["run_id"]
    st = runner.verified(run_id)
    commands, waits, direct_kills = [], [], []

    class FakeProcess:
        pid = 123456
        returncode = None

        def poll(self):
            return self.returncode

        def wait(self, *, timeout):
            waits.append(timeout)
            if (worker_timeout and len(waits) == 1) or fault == "reap-timeout":
                raise subprocess.TimeoutExpired("test-only-worker", timeout)
            self.returncode = -9 if worker_timeout else 0
            return self.returncode

        def kill(self):
            direct_kills.append(True)

    def fake_cleanup(argv, **kwargs):
        commands.append(list(argv))
        stage = ("tree" if argv[0] == "taskkill" else
                 "runtime-kill" if argv[1] == "kill" else
                 "remove" if argv[1] == "rm" else "inspection")
        assert kwargs["timeout"] == 30
        if fault == stage + "-timeout":
            raise subprocess.TimeoutExpired("test-only-cleanup", 30)
        if fault == stage + "-oserror":
            raise OSError("test-only-cleanup-error")
        if stage == "remove" and fault in {
                "remove-nonzero", "inspection-timeout", "inspection-nonzero", "container-remains"}:
            return subprocess.CompletedProcess(argv, 1, b"", b"")
        if stage == "inspection":
            return subprocess.CompletedProcess(
                argv, 1 if fault == "inspection-nonzero" else 0,
                b"container-still-present\n" if fault == "container-remains" else b"", b"")
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    if os.name != "nt":
        def fake_killpg(pid, sig):
            assert pid == 123456
            commands.append(["test-only-killpg", pid, int(sig)])
            if fault == "tree-timeout":
                raise OSError("test-only-process-group-error")
        isolated.monkeypatch.setattr(runner.os, "killpg", fake_killpg)
    isolated.monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: FakeProcess())
    isolated.monkeypatch.setattr(runner.subprocess, "run", fake_cleanup)
    result = _REAL_LAUNCH(st["path"], st["plan"], _RUNTIME, _IMAGE_ID)
    assert result["timed_out"] is worker_timeout
    assert result["container_exit"] == (None if fault == "reap-timeout" else -9 if worker_timeout else 0)
    assert result["process_reaped"] is (fault != "reap-timeout")
    unresolved = {"tree-timeout", "reap-timeout", "inspection-timeout",
                  "inspection-nonzero", "container-remains"}
    assert result["execution_stopped"] is (fault not in unresolved)
    assert result["cleanup_errors"]
    assert any(command[:2] == [_RUNTIME, "rm"] for command in commands)
    if worker_timeout:
        assert waits == [60, 30]
        assert any(command[0] in {"taskkill", "test-only-killpg"} for command in commands)
    if fault == "tree-timeout":
        assert direct_kills == [True]


@pytest.mark.parametrize("stopped", [False, None, 1, "true"], ids=["false", "null", "number", "text"])
def test_unconfirmed_cleanup_does_not_read_pin_or_finalize_worker_artifacts(
    isolated, transport, monkeypatch, stopped):
    """Even a complete plausible packet is unsafe to snapshot while mutable."""
    transport.host.update(execution_stopped=stopped, process_reaped=False,
                          container_exit=None, timed_out=True,
                          cleanup_errors=[{"stage": "reap", "error": "TimeoutExpired"}])
    image_only = runner.subprocess.run

    def allow_exact_liveness(argv, **kwargs):
        if argv == [_RUNTIME, "inspect", "--format", "{{json .State}}", f"pt-{run_id}"]:
            return subprocess.CompletedProcess(argv, 0, '{"Running":true}', "")
        return image_only(argv, **kwargs)

    def never_assess(*args, **kwargs):
        pytest.fail("Do not snapshot or pin possibly live worker output")

    monkeypatch.setattr(runner.subprocess, "run", allow_exact_liveness)
    monkeypatch.setattr(runner, "_assess_run", never_assess)
    run_id = runner.prepare(_case())["run_id"]
    result = runner.execute(run_id)
    assert result["state"] == "execution_unconfirmed"
    assert result["assessment"] is None and result["final"] is None
    assert result["runtime"]["execution_stopped"] is False
    assert result["liveness"]["running"] is True
    assert runner.verify(run_id) == {
        "run_id": run_id, "ok": True, "records": 3,
        "journal_tip_sha256": result["journal_tip_sha256"], "verdict": None, "final": None,
    }
    state = runner.verified(run_id)
    assert [r["event"] for r in state["records"]] == [
        "prepared", "execution_started", "execution_unconfirmed"]
    assert not (state["path"] / "assessment.json").exists()
    marker = isolated.slots / f"thermal-execution-unconfirmed-{run_id}.json"
    assert _read_json(marker)["requires_operator_inspection"] is True
    with pytest.raises(PermissionError, match="duplicate|already"):
        runner.execute(run_id)
    with pytest.raises(PermissionError):
        runner.propose(run_id, _proposal())
    with pytest.raises(PermissionError):
        runner.finalize(run_id)
    host = {**transport.host, "bounded_executor": True, "output_bytes": 128}
    evidence = runner._build_evidence(state["bundle"], state["plan"], transport.packets[-1], host)
    assert evidence.metrics["runtime.limits_enforced"].value is False
    assert evidence.metrics["execution.solver_ok"].value is False
    # A different results store must not bypass the unresolved thermal barrier.
    monkeypatch.setenv("DISCOVERY_THERMAL_RUNS", str(isolated.root / "other-runs"))
    other = runner.prepare(_case())["run_id"]
    with pytest.raises(PermissionError, match="operator inspection"):
        runner.execute(other)
    assert transport.calls == [run_id]


def test_unexpected_launcher_exception_preserves_unconfirmed_execution(isolated, monkeypatch):
    def failed(*args, **kwargs):
        raise RuntimeError("test-only-unexpected-owner-error")

    monkeypatch.setattr(runner, "_launch", failed)
    image_only = runner.subprocess.run

    def inspect(argv, **kwargs):
        if argv[:3] == [_RUNTIME, "inspect", "--format"]:
            return subprocess.CompletedProcess(argv, 1, "", "")
        return image_only(argv, **kwargs)

    monkeypatch.setattr(runner.subprocess, "run", inspect)
    run_id = runner.prepare(_case())["run_id"]
    result = runner.execute(run_id)
    assert result["state"] == "execution_unconfirmed" and result["assessment"] is None
    assert result["runtime"]["launch_error"] == "RuntimeError"
    assert result["runtime"]["container_exit"] is None
    assert runner.verify(run_id)["ok"] is True


@pytest.mark.parametrize("group_error", [None, "gone", "denied"])
def test_posix_process_group_timeout_is_separate_from_single_pid_fallback(isolated, monkeypatch, group_error):
    """POSIX branch doubles on every host; not native Linux execution evidence."""
    run_id = runner.prepare(_case())["run_id"]
    st = runner.verified(run_id)
    calls = []

    class Process:
        pid = 123456
        returncode = None

        def wait(self, *, timeout):
            calls.append(("wait", timeout))
            if timeout == 60:
                raise subprocess.TimeoutExpired("test-only-posix", timeout)
            self.returncode = -9
            return self.returncode

        def kill(self):
            calls.append(("pid-kill",))

    def killpg(pid, sig):
        calls.append(("group-kill", pid))
        if group_error == "gone":
            raise ProcessLookupError("test-only-gone")
        if group_error == "denied":
            raise PermissionError("test-only-denied")

    def spawn(argv, **kwargs):
        assert kwargs["start_new_session"] is True
        return Process()

    monkeypatch.setattr(runner, "os", SimpleNamespace(name="posix", environ=os.environ, killpg=killpg))
    monkeypatch.setattr(runner, "signal", SimpleNamespace(SIGKILL=9))
    monkeypatch.setattr(runner.subprocess, "Popen", spawn)
    result = _REAL_LAUNCH(st["path"], st["plan"], None, _IMAGE_ID)
    assert result["timed_out"] is True and result["process_reaped"] is True
    assert result["execution_stopped"] is (group_error != "denied")
    assert ("group-kill", 123456) in calls
    assert (("pid-kill",) in calls) is (group_error == "denied")


def test_timeout_terminates_owned_launcher_tree_before_runtime_kill(isolated, monkeypatch):
    """Runtime-first kill can remove the PID before taskkill traverses helpers."""
    run_id = runner.prepare(_case())["run_id"]
    st = runner.verified(run_id)
    calls, waits = [], []

    class Process:
        pid = 123456
        returncode = None

        def poll(self):
            return self.returncode

        def wait(self, *, timeout):
            waits.append(timeout)
            if len(waits) == 1:
                raise subprocess.TimeoutExpired("test-only-owned-runtime", timeout)
            return self.returncode

        def kill(self):
            pass

    owned = Process()

    def cleanup(argv, **kwargs):
        calls.append(list(argv))
        if argv[0] == "taskkill":
            if owned.returncode is not None:
                return subprocess.CompletedProcess(argv, 128, b"", b"test-only: process not found")
            owned.returncode = -9
        elif argv[1] == "kill":
            # The old code explicitly induces the asynchronous client-exit
            # race that was reproduced with native taskkill stderr.
            if owned.returncode is None:
                owned.returncode = 137
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(runner, "os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *args, **kwargs: owned)
    monkeypatch.setattr(runner.subprocess, "run", cleanup)
    result = _REAL_LAUNCH(st["path"], st["plan"], _RUNTIME, _IMAGE_ID)
    assert [call[0] if call[0] == "taskkill" else call[1] for call in calls] == ["taskkill", "kill", "rm"]
    assert result["execution_stopped"] is True
    assert result["timed_out"] is True and result["process_reaped"] is True
    assert result["cleanup_errors"] == []


def test_dead_launcher_parent_never_authorizes_tree_cleanup_or_reused_pid(isolated, monkeypatch):
    """An absent parent may have a surviving helper; its exit is not proof."""
    run_id = runner.prepare(_case())["run_id"]
    st = runner.verified(run_id)
    calls, waits = [], []

    class Process:
        pid = 123456
        returncode = None

        def poll(self):
            self.returncode = 137
            return self.returncode

        def wait(self, *, timeout):
            waits.append(timeout)
            if len(waits) == 1:
                raise subprocess.TimeoutExpired("test-only-dead-parent", timeout)
            self.returncode = 137
            return self.returncode

        def kill(self):
            pass

    def cleanup(argv, **kwargs):
        calls.append(list(argv))
        if argv[0] == "taskkill":
            return subprocess.CompletedProcess(argv, 128, b"", b"test-only: process not found")
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(runner, "os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(runner.subprocess, "run", cleanup)
    result = _REAL_LAUNCH(st["path"], st["plan"], _RUNTIME, _IMAGE_ID)
    assert not any(call[0] == "taskkill" for call in calls), "never target a known-exited/reusable PID"
    assert result["execution_stopped"] is False
    assert result["process_reaped"] is True and result["container_exit"] == 137
    assert any(e["error"] == "parent-exited-before-tree-confirmation" for e in result["cleanup_errors"])