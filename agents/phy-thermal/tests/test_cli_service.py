"""CLI/service boundary controls and isolated journal integrations.

No image, machine, worker, or numerical solver is started. Native-shaped
successes below are explicitly mocked, not scientific or isolation evidence.
The real-runner service integration deliberately produces a blocked packet.
"""

from __future__ import annotations

import base64
import gzip
import json
import os
import shlex
import stat
import subprocess
import sys
import zipfile
import zlib
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from discovery_thermal import cli, service
from discovery_thermal.core import integrity
from discovery_thermal.core.lint import ContractRejected
from discovery_thermal.thermal import examples, runner
from discovery_thermal.thermal.models import CaseBundle

ENTRY = Path(__file__).resolve().parents[1]
EMPTY_CONFIRMATIONS = "W10="


def _encoded(data: bytes) -> str:
    return base64.b64encode(gzip.compress(data, mtime=0)).decode("ascii")


def _payload(value) -> str:
    return _encoded(json.dumps(value, allow_nan=False).encode("utf-8"))


def _plain(value) -> str:
    return base64.b64encode(json.dumps(value, allow_nan=False).encode("utf-8")).decode("ascii")


def _put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, allow_nan=False), encoding="utf-8")
    return path


def _snapshot(path):
    return {p.relative_to(path).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in path.rglob("*") if p.is_file()} if path.exists() else {}


def _forbidden(*args, **kwargs):
    pytest.fail("Boundary tests must not start a container, worker, or native solver")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith(("DISCOVERY_THERMAL_", "DISCOVERY_PHYSICS_")):
            monkeypatch.delenv(name)
    home = tmp_path / "host-home"
    for name in ("HOME", "USERPROFILE", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("DISCOVERY_THERMAL_HOME", str(home / "DiscoveryThermal"))
    monkeypatch.setenv("DISCOVERY_THERMAL_RUNS", str(tmp_path / "host-store/runs"))
    monkeypatch.setenv("DISCOVERY_THERMAL_SLOTS", str(tmp_path / "isolated-slots"))
    monkeypatch.setattr(service, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(runner, "container_runtime", _forbidden)
    monkeypatch.setattr(runner, "_launch", _forbidden)


@pytest.fixture
def bundle():
    return examples.bundle("slab")


def _pending(bundle, *parameters):
    data = deepcopy(bundle)
    data["contract"]["assumptions"].extend({
        "parameter": parameter, "value": "synthetic unknown", "source": "needs_confirmation",
        "justification": "Only an actual supplied user decision can clear this assumption.",
    } for parameter in parameters)
    return data


def _confirmation(parameter):
    return {"parameter": parameter, "decision": "confirmed", "confirmed_by": "Test human"}


def _spec(bundle):
    return {
        "id": "transport-study", "title": "Synthetic transport study", "kind": "sweep",
        "requested_prompt": "Exercise orchestration with mocked workers, not thermal science.",
        "members": [{"name": name, "bundle": {**deepcopy(bundle), "name": name}}
                    for name in ("first", "second", "third")],
        "criteria": [{"id": "all", "kind": "all_accept",
                      "rationale": "Every mocked member must be finalized live-accepted."}],
    }


class _FakeLifecycle:
    """In-memory native-shaped results; NEVER an observation of platform isolation."""

    def __init__(self):
        self.calls = []
        self.bundles = {}
        self.actions = {}
        self.prepare_hook = None
        self.execute_hook = None
        self.summary = {
            "verified": True,
            "assessment": {"verdict": "ACCEPT", "evidence_origin": "native",
                           "solver_invoked": True, "live_acceptance": True},
            "runtime": {"bounded_executor": True, "container_exit": 0, "timed_out": False,
                        "execution_stopped": True},
            "fixture_only": "Synthetic orchestration control, not scientific evidence.",
        }

    def prepare(self, data, parent_run_id=None, *, study=None):
        self.calls.append(("prepare", data["name"], parent_run_id, study))
        if self.prepare_hook:
            self.prepare_hook(data)
        bundle = CaseBundle.model_validate(data)
        run_id = f"20261124T000000Z-{len(self.bundles) + 1:08x}"
        self.bundles[run_id] = bundle
        path = runner.runs_root(create=True) / run_id
        path.mkdir()
        return {"run_id": run_id, "assumptions_needing_confirmation": [
            a.model_dump(mode="json") for a in bundle.contract.assumptions
            if a.source == "needs_confirmation"]}

    def confirm(self, run_id, supplied):
        self.calls.append(("confirm", run_id, deepcopy(supplied)))
        return {"run_id": run_id, "still_pending": []}

    def execute(self, run_id, **kwargs):
        self.calls.append(("execute", run_id, kwargs))
        if self.execute_hook:
            self.execute_hook(run_id)
        return {"run_id": run_id, **deepcopy(self.summary)}

    def propose(self, run_id, proposal):
        self.calls.append(("propose", run_id, deepcopy(proposal)))
        self.actions[run_id] = proposal["action"]
        return {"run_id": run_id, "approved": True, "action": proposal["action"], "reasons": []}

    def finalize(self, run_id):
        self.calls.append(("finalize", run_id))
        accepted = self.actions[run_id] == "ACCEPT"
        return {"run_id": run_id, "final_verdict": "ACCEPT" if accepted else "REJECT",
                "live_acceptance": accepted}

    def verify(self, run_id):
        self.calls.append(("verify", run_id))
        return {"run_id": run_id, "ok": True}

    def read(self, run_id):
        self.calls.append(("summary", run_id))
        return {"run_id": run_id, **deepcopy(self.summary)}


@pytest.fixture
def lifecycle(monkeypatch):
    fake = _FakeLifecycle()
    original = runner.freeze

    def freeze(data, *, study_member=False):
        fake.calls.append(("freeze", data.get("name"), study_member))
        return original(data, study_member=study_member)

    monkeypatch.setattr(runner, "freeze", freeze)
    for name in ("prepare", "confirm", "execute", "propose", "finalize", "verify"):
        monkeypatch.setattr(runner, name, getattr(fake, name))
    monkeypatch.setattr(runner, "summary", fake.read)
    return fake


@pytest.fixture
def study_lifecycle(lifecycle, monkeypatch):
    from discovery_thermal.thermal import study

    def prepare(spec):
        lifecycle.calls.append(("study.prepare",))
        members = {m["name"]: runner.prepare(m["bundle"], study="synthetic-study")["run_id"]
                   for m in spec["members"]}
        return {"study_id": "synthetic-study", "members": members}

    def assess(study_id):
        lifecycle.calls.append(("study.assess", study_id))
        return {"study_id": study_id, "verdict": "INCONCLUSIVE", "fixture_only": True}

    def status(study_id):
        lifecycle.calls.append(("study.status", study_id))
        return {"study_id": study_id, "stale": False, "fixture_only": True}

    for name, function in (("prepare", prepare), ("assess", assess), ("status", status)):
        monkeypatch.setattr(study, name, function)
    return lifecycle


@pytest.mark.parametrize("which", ["bundle", "proposal", "confirmation", "study"])
def test_cli_native_schemas(which, capsys):
    from discovery_thermal.core.models import Confirmation
    from discovery_thermal.core.policy import Proposal
    from discovery_thermal.thermal.study import Study

    expected = {"bundle": CaseBundle, "proposal": Proposal,
                "confirmation": Confirmation, "study": Study}
    assert cli.main(["schema", which]) == 0
    assert json.loads(capsys.readouterr().out) == expected[which].model_json_schema()


def test_cli_lightweight_routes_do_not_import_numerical_libraries():
    # A fresh interpreter is necessary: other thermal test modules import SciPy.
    script = r"""
import contextlib, importlib.abc, io, json, sys
class NoNumerics(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'scipy', 'skfem'}:
            raise AssertionError('eager numerical import: ' + fullname)
sys.meta_path.insert(0, NoNumerics())
from discovery_thermal import cli, service
cli.runner.summary = lambda rid: {'run_id': rid, 'state': 'prepared'}
for args in (['capabilities'], ['schema'], ['schema', 'proposal'],
             ['schema', 'confirmation'], ['schema', 'study'], ['status', 'read-only-control']):
    capture = io.StringIO()
    with contextlib.redirect_stdout(capture):
        assert cli.main(args) == 0
    assert isinstance(json.loads(capture.getvalue()), dict)
assert 'discovery_thermal.thermal.study' not in sys.modules
assert not any(k.split('.')[0] in {'scipy', 'skfem'} for k in sys.modules)
print('lightweight imports OK')
"""
    completed = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", script],
                               capture_output=True, text=True, timeout=60, check=False)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "lightweight imports OK"


@pytest.mark.parametrize("kind", examples.KINDS)
def test_example_exact_kinds_exclusive_utf8_data(tmp_path, kind, capsys):
    destination = tmp_path / "results/inputs" / f"{kind}.json"
    assert cli.main(["example", kind, str(destination)]) == 0
    assert json.loads(capsys.readouterr().out) == {"written": str(destination)}
    assert cli._json(destination) == examples.bundle(kind)
    before = destination.read_bytes()
    assert cli.main(["example", kind, str(destination)]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "FileExistsError"
    assert destination.read_bytes() == before


@pytest.mark.parametrize("source", ["agents", "acquired", "package"])
def test_example_refuses_source_destinations(tmp_path, source, capsys):
    root = tmp_path / source
    if source == "acquired":
        root.mkdir()
        (root / "agent.yaml").touch()
    elif source == "package":
        (root / "src/discovery_thermal").mkdir(parents=True)
        (root / "pyproject.toml").touch()
    destination = root / "inputs/example.json"
    assert cli.main(["example", "slab", str(destination)]) == 2
    assert not destination.exists()
    assert json.loads(capsys.readouterr().out)["errors"] == []


@pytest.mark.parametrize("text", [
    b'{"a":1,"a":2}', b'{"outer":{"a":1,"a":2}}', b'{"x":NaN}',
    b'{"x":Infinity}', b'{"x":-Infinity}', b'{"x":1e999}', b'{"x":-1e999}',
    b'{} {}', b'{', b'\xff', b'\xef\xbb\xbf{}',
])
def test_cli_all_input_json_is_strict_utf8_finite_unique(tmp_path, text):
    path = tmp_path / "input.json"
    path.write_bytes(text)
    with pytest.raises((ValueError, UnicodeError)):
        cli._json(path)


def test_cli_bounded_read_counts_bytes_and_accepts_exact_boundary(tmp_path, monkeypatch):
    text = '{"name":"\u03bb"}'
    path = tmp_path / "input.json"
    path.write_text(text, encoding="utf-8")
    size = len(text.encode("utf-8"))
    monkeypatch.setattr(cli, "MAX_JSON_BYTES", size)
    assert cli._json(path) == {"name": "\u03bb"}
    monkeypatch.setattr(cli, "MAX_JSON_BYTES", size - 1)
    with pytest.raises(ValueError, match="64 MiB|byte limit"):
        cli._json(path)
    with pytest.raises(ValueError, match="regular"):
        cli._json(tmp_path)


@pytest.mark.parametrize("command", ["lint", "prepare", "propose", "confirm", "design-sample"])
def test_cli_routes_use_bounded_duplicate_rejecting_reader(command, tmp_path, lifecycle, capsys):
    path = tmp_path / "input.json"
    path.write_text('{"secret":"first","secret":"second"}', encoding="utf-8")
    args = ([command, "run", str(path)] if command in {"confirm", "propose"}
            else [command, str(path)])
    assert cli.main(args) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "ValueError"
    assert lifecycle.calls == []


@pytest.mark.parametrize("name", ["status", "verify", "finalize"])
def test_cli_one_explicit_lifecycle_operation(name, monkeypatch, capsys):
    calls = []
    for operation in ("summary", "verify", "finalize", "prepare", "execute", "propose"):
        monkeypatch.setattr(runner, operation, lambda *a, _op=operation, **k:
                            calls.append((_op, a, k)) or {"operation": _op})
    assert cli.main([name, "test-run"]) == 0
    expected = "summary" if name == "status" else name
    assert json.loads(capsys.readouterr().out) == {"operation": expected}
    assert calls == [(expected, ("test-run",), {})]


@pytest.mark.parametrize("flag,kwargs", [
    (None, {"detach": False, "_queued": False}),
    ("--detach", {"detach": True, "_queued": False}),
    ("--_queued", {"detach": False, "_queued": True}),
])
def test_cli_execute_hidden_queue_flag_exact_parent_protocol(flag, kwargs, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(runner, "execute", lambda *a, **k: calls.append((a, k)) or {"ok": True})
    assert cli.main(["execute", "test-run", *([flag] if flag else [])]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True}
    assert calls == [(("test-run",), kwargs)]


def test_cli_queue_help_hides_internal_flag_and_refuses_double_mode(capsys, lifecycle):
    with pytest.raises(SystemExit) as exited:
        cli.main(["execute", "--help"])
    assert exited.value.code == 0
    help_text = capsys.readouterr().out
    assert "--detach" in help_text and "--_queued" not in help_text
    assert cli.main(["execute", "run", "--detach", "--_queued"]) == 2
    assert lifecycle.calls == []
    assert json.loads(capsys.readouterr().out)["error"] == "ValueError"


def test_cli_prepare_parent_and_supplied_confirmation_roundtrip(
    tmp_path, bundle, monkeypatch, capsys):
    calls = []
    path = _put(tmp_path / "bundle.json", bundle)
    monkeypatch.setattr(runner, "prepare", lambda *a, **k:
                        calls.append((a, k)) or {"run_id": "run"})
    assert cli.main(["prepare", str(path), "--parent", "parent-run"]) == 0
    assert calls == [((bundle, "parent-run"), {})]
    capsys.readouterr()
    decision = _confirmation("material")
    path = _put(tmp_path / "confirmations.json", decision)
    monkeypatch.setattr(runner, "confirm", lambda *a: calls.append(a) or {"still_pending": []})
    assert cli.main(["confirm", "run", str(path)]) == 0
    assert calls[-1] == ("run", [decision])
    assert json.loads(capsys.readouterr().out) == {"still_pending": []}


def test_cli_study_inputs_are_bounded_including_bundle_files(tmp_path, bundle, monkeypatch, capsys):
    from discovery_thermal.thermal import study

    spec = _spec(bundle)
    member = spec["members"][0]
    _put(tmp_path / "member.json", member.pop("bundle"))
    member["bundle_file"] = "member.json"
    path = _put(tmp_path / "study.json", spec)
    calls = []
    monkeypatch.setattr(study, "prepare", lambda data: calls.append(data) or {"prepared": True})
    assert cli.main(["study-prepare", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == {"prepared": True}
    assert "bundle_file" not in calls[0]["members"][0]
    assert calls[0]["members"][0]["bundle"]["name"] == "first"
    (tmp_path / "member.json").write_text('{"x":1,"x":2}', encoding="utf-8")
    assert cli.main(["study-prepare", str(path)]) == 2
    assert len(calls) == 1
    assert json.loads(capsys.readouterr().out)["errors"] == []


@pytest.mark.parametrize("command,operation", [
    ("study-status", "status"), ("study-assess", "assess"),
])
def test_cli_study_status_never_assesses(command, operation, monkeypatch, capsys):
    from discovery_thermal.thermal import study

    calls = []
    for name in ("status", "assess", "prepare"):
        monkeypatch.setattr(study, name, lambda *a, _name=name:
                            calls.append((_name, a)) or {"operation": _name})
    assert cli.main([command, "test-study"]) == 0
    assert calls == [(operation, ("test-study",))]
    assert json.loads(capsys.readouterr().out) == {"operation": operation}


def test_cli_design_sample_is_data_only_deterministic(tmp_path, capsys):
    path = _put(tmp_path / "space.json", {"bounds": {"k": [1.0, 3.0]}, "n": 4, "seed": 7})
    assert cli.main(["design-sample", str(path)]) == 0
    first = json.loads(capsys.readouterr().out)
    assert cli.main(["design-sample", str(path)]) == 0
    assert first == json.loads(capsys.readouterr().out)
    assert len(first["points"]) == 4
    assert all(1.0 <= point["k"] <= 3.0 for point in first["points"])
    _put(path, {"bounds": {"k": [True, 3.0]}, "n": 4})
    assert cli.main(["design-sample", str(path)]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "ValueError"


@pytest.mark.parametrize("fault", ["validation", "contract", "method", "runtime"])
def test_cli_exceptions_are_return2_json_lists_without_values_or_bound_methods(
        fault, monkeypatch, capsys):
    sentinel = "PRIVATE-INPUT-MUST-NOT-BE-PRINTED"

    class MethodError(ValueError):
        def errors(self):
            pytest.fail("unknown exception errors methods must not be invoked")

    def refuse():
        if fault == "validation":
            CaseBundle.model_validate({"name": sentinel, "problem": sentinel})
        if fault == "contract":
            raise ContractRejected([sentinel])
        if fault == "method":
            raise MethodError(sentinel)
        raise RuntimeError(sentinel)

    monkeypatch.setattr(runner, "capabilities", refuse)
    assert cli.main(["capabilities"]) == 2
    text = capsys.readouterr().out
    result = json.loads(text)
    assert isinstance(result["errors"], list)
    assert sentinel not in text and "bound method" not in text and "Traceback" not in text


@pytest.mark.parametrize("args", [
    [], ["exec", "PRIVATE-ARGUMENT"], ["geometry", "part", "out"], ["reassess", "run"],
    ["execute", "run", "--_platform"], ["execute", "run", "--det"],
    ["capabilities", "--secret", "PRIVATE-ARGUMENT"],
])
def test_cli_exposes_no_arbitrary_execution_or_unrequested_commands(args, capsys, lifecycle):
    assert cli.main(args) == 2
    text = capsys.readouterr().out
    assert "PRIVATE-ARGUMENT" not in text
    assert isinstance(json.loads(text)["errors"], list)
    assert lifecycle.calls == []


@pytest.mark.parametrize("compressed", [False, True])
def test_service_payload_utf8_and_exact_decoded_boundary(compressed, monkeypatch):
    text = '{"name":"\u03bb"}'
    args = (_encoded(text.encode("utf-8")), None) if compressed else (None, text)
    monkeypatch.setattr(service, "MAX_PAYLOAD_BYTES", len(text.encode("utf-8")))
    assert service._decode(*args) == {"name": "\u03bb"}
    monkeypatch.setattr(service, "MAX_PAYLOAD_BYTES", len(text.encode("utf-8")) - 1)
    with pytest.raises(ValueError, match="byte limit"):
        service._decode(*args)


@pytest.mark.parametrize("tail", [b"garbage", b"\x00", gzip.compress(b" "), gzip.compress(b"{}")])
def test_gzip_concatenation_and_every_trailing_byte_are_refused(tail):
    payload = base64.b64encode(gzip.compress(b"{}") + tail).decode("ascii")
    with pytest.raises(ValueError, match="single gzip member"):
        service._decode(payload)


@pytest.mark.parametrize("fault", ["header", "truncated", "checksum", "size", "not-gzip"])
def test_gzip_eof_checksum_and_length_footer_are_required(fault):
    raw = gzip.compress(b'{"ok":true}', mtime=0)
    malformed = {
        "header": raw[:8], "truncated": raw[:-1],
        "checksum": raw[:-8] + bytes([raw[-8] ^ 1]) + raw[-7:],
        "size": raw[:-1] + bytes([raw[-1] ^ 1]), "not-gzip": b"not gzip",
    }[fault]
    with pytest.raises(ValueError, match="gzip"):
        service._decode(base64.b64encode(malformed).decode("ascii"))


def test_gzip_bomb_fails_at_production_bound_before_json(monkeypatch):
    payload = _encoded(b'{"value":"' + b"x" * (service.MAX_PAYLOAD_BYTES + 1) + b'"}')
    assert len(payload) < service.MAX_ENCODED_CHARS
    monkeypatch.setattr(service, "_loads", _forbidden)
    with pytest.raises(ValueError, match="exceeds"):
        service._decode(payload)


def test_decompressor_always_receives_allocation_bound_and_never_unbounded_flush(monkeypatch):
    original = zlib.decompressobj
    calls = []

    class Bounded:
        def __init__(self, *args):
            self.decoder = original(*args)

        def decompress(self, data, max_length=0):
            assert 0 < max_length <= service.MAX_PAYLOAD_BYTES + 1
            calls.append(max_length)
            return self.decoder.decompress(data, max_length)

        def __getattr__(self, name):
            assert name != "flush"
            return getattr(self.decoder, name)

    monkeypatch.setattr(service.zlib, "decompressobj", Bounded)
    assert service._decode(_payload({})) == {}
    assert calls == [service.MAX_PAYLOAD_BYTES + 1]


@pytest.mark.parametrize("encoded", ["", "!not_base64!", "e30=\n", "e30", "\u03bb"])
def test_gzip_and_confirmation_base64_are_strict(encoded):
    for decoder in (service._decode, service._decode_confirmations):
        with pytest.raises(ValueError):
            decoder(encoded)


def test_base64_encoded_bound_is_checked_before_decode(monkeypatch):
    monkeypatch.setattr(service.base64, "b64decode", _forbidden)
    for decoder in (service._decode, service._decode_confirmations):
        with pytest.raises(ValueError, match="65536"):
            decoder("A" * 65540)


@pytest.mark.parametrize("raw", [
    b"[]", b"null", b"true", b'"text"', b'{} {}', b'\xff',
    b'{"x":1,"x":2}', b'{"x":{"v":1,"v":2}}', b'{"x":NaN}', b'{"x":1e999}',
])
def test_service_payload_requires_unique_finite_utf8_json_object(raw):
    with pytest.raises((ValueError, UnicodeError)):
        service._decode(_encoded(raw))


def test_confirmation_transport_is_plain_base64_bounded_json_list(monkeypatch):
    assert service._decode_confirmations(EMPTY_CONFIRMATIONS) == []
    decision = [_confirmation("material")]
    assert service._decode_confirmations(_plain(decision)) == decision
    for raw in (b"{}", b'[{"parameter":"a","parameter":"b"}]', b"[NaN]", b"[1e999]", b"\xff"):
        with pytest.raises((ValueError, UnicodeError)):
            service._decode_confirmations(base64.b64encode(raw).decode("ascii"))
    with pytest.raises((ValueError, UnicodeError)):
        service._decode_confirmations(_payload(decision))
    monkeypatch.setattr(service, "MAX_PAYLOAD_BYTES", 2)
    with pytest.raises(ValueError, match="byte limit"):
        service._decode_confirmations(_plain([1]))


@pytest.mark.parametrize("raw", [None, "{}"])
def test_service_requires_exactly_one_payload(raw):
    with pytest.raises(ValueError, match="exactly one"):
        service._decode(None if raw is None else _payload({}), raw)


def test_service_evaluate_freezes_confirms_executes_once_then_finalizes_and_verifies(
        bundle, tmp_path, lifecycle):
    data = _pending(bundle, "material", "ambient")
    decisions = [_confirmation("ambient"), _confirmation("material")]
    output = tmp_path / "job-output"
    result = service.run_evaluation(data, decisions, output)
    assert [call[0] for call in lifecycle.calls] == [
        "freeze", "prepare", "confirm", "execute", "propose", "finalize", "verify", "summary"]
    assert lifecycle.calls[2][2] == decisions
    assert lifecycle.calls[3][2] == {"_platform": True}
    assert result["action"] == "ACCEPT" and result["integrity"]["ok"] is True
    assert result["route_qualification"]["qualified"] is False
    assert "2 CPUs and 8 GiB" in result["route_qualification"]["note"]
    assert "1 CPU and 1 GiB" in result["route_qualification"]["note"]
    assert "unsigned" in result["summary_authority"]
    assert json.loads((output / "result.json").read_text(encoding="utf-8")) == result
    assert (output / "runs").is_dir() and not (output / "studies").exists()


@pytest.mark.parametrize("fault", [
    "absent", "missing-one", "extra", "duplicate", "wrong-decision", "missing-human",
    "blank-human", "not-list",
])
def test_service_never_auto_confirms_and_refuses_before_staging(
        bundle, tmp_path, lifecycle, fault):
    data = _pending(bundle, "material", "ambient")
    decisions = [_confirmation("material"), _confirmation("ambient")]
    if fault == "absent":
        decisions = None
    elif fault == "missing-one":
        decisions.pop()
    elif fault == "extra":
        decisions.append(_confirmation("extra"))
    elif fault == "duplicate":
        decisions.append(deepcopy(decisions[0]))
    elif fault == "wrong-decision":
        decisions[0]["decision"] = "assumed"
    elif fault == "missing-human":
        decisions[0].pop("confirmed_by")
    elif fault == "blank-human":
        decisions[0]["confirmed_by"] = "  "
    else:
        decisions = decisions[0]
    output = tmp_path / "job-output"
    before = dict(os.environ)
    with pytest.raises(ValueError):
        service.run_evaluation(data, decisions, output)
    assert [call[0] for call in lifecycle.calls] == ["freeze"]
    assert not output.exists() and dict(os.environ) == before


def test_service_refuses_unsolicited_confirmations_and_duplicate_pending_parameters(
        bundle, tmp_path, lifecycle):
    with pytest.raises(ValueError, match="exactly"):
        service.run_evaluation(bundle, [_confirmation("unsolicited")], tmp_path / "output-one")
    with pytest.raises(ValueError, match="unique"):
        service.run_evaluation(_pending(bundle, "same", "same"), [_confirmation("same")],
                               tmp_path / "output-two")
    assert all(call[0] == "freeze" for call in lifecycle.calls)


@pytest.mark.parametrize("mutation", ["prepared-pending", "still-pending"])
def test_service_rechecks_native_confirmation_state_before_execute(
        mutation, bundle, tmp_path, lifecycle, monkeypatch):
    data = _pending(bundle, "material")
    if mutation == "prepared-pending":
        original = runner.prepare

        def prepare(*args, **kwargs):
            result = original(*args, **kwargs)
            result["assumptions_needing_confirmation"] = []
            return result

        monkeypatch.setattr(runner, "prepare", prepare)
    else:
        monkeypatch.setattr(runner, "confirm", lambda *a: {"still_pending": ["material"]})
    with pytest.raises(ValueError, match="pending|confirmation"):
        service.run_evaluation(data, [_confirmation("material")], tmp_path / "output")
    assert not any(call[0] == "execute" for call in lifecycle.calls)


@pytest.mark.parametrize("change", [
    {"verdict": "REJECT"}, {"verdict": "CORRECT_AND_RERUN"}, {"verdict": "INCONCLUSIVE"},
    {"live_acceptance": False}, {"solver_invoked": False}, {"evidence_origin": "synthetic"},
])
def test_service_accept_requires_native_live_assessment_otherwise_stops_without_retry(
        change, bundle, tmp_path, lifecycle):
    lifecycle.summary["assessment"].update(change)
    result = service.run_evaluation(bundle, [], tmp_path / "job-output")
    assert result["action"] == "FAIL_SAFELY"
    assert result["final"]["live_acceptance"] is False
    assert [call[0] for call in lifecycle.calls].count("execute") == 1
    assert [call[0] for call in lifecycle.calls].count("prepare") == 1


def test_service_unverified_native_shaped_result_cannot_request_accept(bundle, tmp_path, lifecycle):
    lifecycle.summary["verified"] = False
    assert service.run_evaluation(bundle, [], tmp_path / "job-output")["action"] == "FAIL_SAFELY"


def test_service_verification_failure_never_publishes_success_result(
        bundle, tmp_path, lifecycle, monkeypatch):
    monkeypatch.setattr(runner, "verify", lambda *a: {"ok": False})
    output = tmp_path / "job-output"
    with pytest.raises(ValueError, match="verification failed"):
        service.run_evaluation(bundle, [], output)
    assert not (output / "result.json").exists()
    assert any(call[0] == "finalize" for call in lifecycle.calls)


def test_service_home_and_key_are_private_ephemeral_outside_export_and_env_restored(
        bundle, tmp_path, lifecycle):
    output = tmp_path / "job-output"
    seen = {}

    def inspect(_data):
        seen["home"] = Path(os.environ["HOME"])
        seen["key"] = integrity.key_path()
        seen["bytes"] = integrity._key()
        assert not seen["home"].resolve().is_relative_to(output.resolve())
        assert not seen["key"].resolve().is_relative_to(output.resolve())
        assert os.environ["DISCOVERY_THERMAL_RUNS"] == str(output / "runs")
        assert "DISCOVERY_THERMAL_IN_CONTAINER" not in os.environ

    lifecycle.prepare_hook = inspect
    before = dict(os.environ)
    result = service.run_evaluation(bundle, [], output)
    assert dict(os.environ) == before
    assert not seen["home"].exists() and not seen["key"].exists()
    assert result["key_custody"] == "private ephemeral per-job key"
    assert str(seen["key"]) not in json.dumps(result)
    assert not any("key" in item.name for item in output.rglob("*"))


def test_service_operator_external_key_is_used_not_copied_or_removed(
        bundle, tmp_path, lifecycle, monkeypatch):
    key = tmp_path / "operator-secrets/journal.key"
    key.parent.mkdir()
    key.write_bytes(b"synthetic-private-key-bytes" * 2)
    key.chmod(0o600)
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(key))
    lifecycle.prepare_hook = lambda data: integrity._key()
    before = key.read_bytes()
    result = service.run_evaluation(bundle, [], tmp_path / "job-output")
    assert key.read_bytes() == before
    assert os.environ["DISCOVERY_THERMAL_KEY_FILE"] == str(key)
    assert result["key_custody"] == "operator-managed external key"
    assert not any(p.name == "journal.key" for p in (tmp_path / "job-output").rglob("*"))


@pytest.mark.parametrize("selection", ["inside", "relative", "hardlink"])
def test_service_unsafe_key_selection_refuses_before_staging(
        selection, bundle, tmp_path, lifecycle, monkeypatch):
    output = tmp_path / "job-output"
    key = output / "secret.key" if selection == "inside" else tmp_path / "secret.key"
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_bytes(b"synthetic-key" * 4)
    if selection == "hardlink":
        os.link(key, tmp_path / "key-alias")
    selection = "relative.key" if selection == "relative" else str(key)
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", selection)
    with pytest.raises(ValueError):
        service.run_evaluation(bundle, [], output)
    assert not any(call[0] == "prepare" for call in lifecycle.calls)


def test_service_environment_is_restored_even_on_infrastructure_exception(
        bundle, tmp_path, lifecycle):
    def fail(_run_id):
        raise RuntimeError("synthetic infrastructure refusal")

    lifecycle.execute_hook = fail
    before = dict(os.environ)
    with pytest.raises(RuntimeError):
        service.run_evaluation(bundle, [], tmp_path / "job-output")
    assert dict(os.environ) == before
    assert not any(call[0] in {"finalize", "propose"} for call in lifecycle.calls)
    assert sum(call[0] == "execute" for call in lifecycle.calls) == 1


@pytest.mark.parametrize("existing", ["result.json", "runs", "studies"])
def test_service_rejects_existing_output_before_freeze_or_any_stage(
        existing, bundle, tmp_path, lifecycle, capsys):
    output = tmp_path / "job-output"
    output.mkdir()
    if existing.endswith(".json"):
        (output / existing).write_text("original", encoding="utf-8")
    else:
        (output / existing).mkdir()
    before = _snapshot(output)
    assert service.main(["evaluate", "--bundle-b64gz", _payload(bundle),
                         "--confirmations-b64", EMPTY_CONFIRMATIONS], output=output) == 2
    assert lifecycle.calls == []
    assert _snapshot(output) == before
    assert json.loads(capsys.readouterr().out)["error"] == "FileExistsError"


def test_service_result_write_is_exclusive_even_after_a_race(tmp_path):
    output = tmp_path / "job-output"
    service._write_result(output, {"original": True})
    before = _snapshot(output)
    with pytest.raises(FileExistsError):
        service._write_result(output, {"replacement": True})
    assert _snapshot(output) == before


def test_service_output_selector_is_operator_only_not_bundle_data(
        bundle, tmp_path, lifecycle, monkeypatch, capsys):
    output = tmp_path / "operator-output"
    monkeypatch.setenv("DISCOVERY_THERMAL_OUTPUT", str(output))
    data = {**bundle, "output": str(tmp_path / "untrusted-output")}
    assert service.main(["evaluate", "--bundle-json", json.dumps(data),
                         "--confirmations-b64", EMPTY_CONFIRMATIONS]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "ValidationError"
    assert not (tmp_path / "untrusted-output").exists()
    assert (output / "result.json").is_file()
    assert all(call[0] == "freeze" for call in lifecycle.calls)


@pytest.mark.parametrize("fault", ["relative", "traversal", "source", "reparse"])
def test_service_destination_safety_precedes_any_native_action(
        fault, tmp_path, bundle, lifecycle, monkeypatch):
    output = tmp_path / "job-output"
    if fault == "relative":
        output = Path("relative-output")
    elif fault == "traversal":
        output = tmp_path / "nested/../output"
    elif fault == "source":
        output = tmp_path / "agents/phy-thermal/output"
    else:
        original = Path.lstat

        def lstat(path, *args, **kwargs):
            if path == output:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "lstat", lstat)
    with pytest.raises(ValueError):
        service.run_evaluation(bundle, [], output)
    assert lifecycle.calls == []


def test_service_study_all_confirmations_refused_atomically_after_every_bundle_preflight(
        bundle, tmp_path, study_lifecycle):
    spec = _spec(bundle)
    spec["members"][0]["bundle"] = _pending(spec["members"][0]["bundle"], "first-unknown")
    spec["members"][-1]["bundle"] = _pending(spec["members"][-1]["bundle"], "last-unknown")
    output = tmp_path / "job-output"
    with pytest.raises(service.StudyConfirmationRequired) as refusal:
        service.run_study(spec, output)
    assert refusal.value.pending_parameters_by_member == {
        "first": ["first-unknown"], "third": ["last-unknown"]}
    assert [call[0] for call in study_lifecycle.calls] == ["freeze"] * 3
    assert all(call[2] is True for call in study_lifecycle.calls)
    assert not output.exists()


def test_study_invalid_last_bundle_takes_precedence_over_first_pending_assumption(
        bundle, tmp_path, study_lifecycle):
    spec = _spec(bundle)
    spec["members"][0]["bundle"] = _pending(spec["members"][0]["bundle"], "unknown")
    spec["members"][-1]["bundle"]["problem"]["materials"]["solid"]["conductivity_W_mK"] = -1.0
    with pytest.raises(ValueError) as refusal:
        service.run_study(spec, tmp_path / "job-output")
    assert not isinstance(refusal.value, service.StudyConfirmationRequired)
    assert study_lifecycle.calls == []
    assert not (tmp_path / "job-output").exists()


def test_study_last_freeze_refusal_stages_nothing(bundle, tmp_path, study_lifecycle, monkeypatch):
    original = runner.freeze

    def freeze(data, **kwargs):
        if data["name"] == "third":
            raise ContractRejected(["synthetic last-member lint refusal"])
        return original(data, **kwargs)

    monkeypatch.setattr(runner, "freeze", freeze)
    with pytest.raises(ContractRejected):
        service.run_study(_spec(bundle), tmp_path / "job-output")
    assert all(call[0] == "freeze" for call in study_lifecycle.calls)
    assert not (tmp_path / "job-output").exists()


def test_service_study_sequence_is_explicit_single_attempt_no_continuations(
        bundle, tmp_path, study_lifecycle):
    result = service.run_study(_spec(bundle), tmp_path / "job-output")
    calls = study_lifecycle.calls
    assert [call[0] for call in calls[:4]] == ["freeze"] * 3 + ["study.prepare"]
    execution = [call for call in calls if call[0] == "execute"]
    assert len(execution) == 3 and all(call[2] == {"_platform": True} for call in execution)
    for name, member in result["members"].items():
        run_id = member["run_id"]
        assert name in {"first", "second", "third"}
        assert [call[0] for call in calls if len(call) > 1 and call[1] == run_id] == [
            "execute", "propose", "finalize", "verify", "summary"]
    assert [call[0] for call in calls[-2:]] == ["study.assess", "study.status"]
    assert result["unexecuted_members"] == [] and result["stopped_after"] is None
    assert (tmp_path / "job-output/runs").is_dir()


def test_study_keeps_numerical_failure_finalizations_without_retry(
        bundle, tmp_path, study_lifecycle):
    study_lifecycle.summary["assessment"].update(verdict="CORRECT_AND_RERUN", live_acceptance=False)
    result = service.run_study(_spec(bundle), tmp_path / "job-output")
    assert len(result["members"]) == 3
    assert all(member["action"] == "FAIL_SAFELY" for member in result["members"].values())
    assert all(member["final"]["final_verdict"] == "REJECT"
               for member in result["members"].values())
    assert sum(call[0] == "execute" for call in study_lifecycle.calls) == 3


def test_study_stops_after_infrastructure_failure_and_retains_unexecuted_members(
        bundle, tmp_path, study_lifecycle):
    study_lifecycle.summary["assessment"].update(verdict="REJECT", live_acceptance=False)
    study_lifecycle.summary["runtime"]["container_exit"] = 2
    result = service.run_study(_spec(bundle), tmp_path / "job-output")
    assert result["stopped_after"] == "first"
    assert result["unexecuted_members"] == ["second", "third"]
    assert result["members"]["first"]["final"]["final_verdict"] == "REJECT"
    assert sum(call[0] == "execute" for call in study_lifecycle.calls) == 1
    assert [call[0] for call in study_lifecycle.calls[-2:]] == ["study.assess", "study.status"]


@pytest.mark.parametrize("action,flag", [
    ("lint", "--bundle-b64gz"), ("evaluate", "--bundle-b64gz"), ("study", "--spec-b64gz"),
])
def test_service_bad_transport_is_return2_before_any_runner_action(
        action, flag, tmp_path, lifecycle, capsys):
    args = [action, flag, _encoded(b'{"x":NaN}')]
    if action == "evaluate":
        args += ["--confirmations-b64", EMPTY_CONFIRMATIONS]
    output = tmp_path / "job-output"
    assert service.main(args, output=output) == 2
    result = json.loads(capsys.readouterr().out)
    assert isinstance(result["errors"], list) and lifecycle.calls == []
    assert json.loads((output / "result.json").read_text(encoding="utf-8")) == result
    assert not (output / "runs").exists() and not (output / "studies").exists()


def test_service_lint_cannot_prepare_execute_confirm_or_assess(bundle, monkeypatch, capsys):
    from discovery_thermal.thermal import study

    for name in ("prepare", "execute", "confirm", "finalize", "propose"):
        monkeypatch.setattr(runner, name, _forbidden)
    for name in ("prepare", "assess", "status"):
        monkeypatch.setattr(study, name, _forbidden)
    before = dict(os.environ)
    assert service.main(["lint", "--bundle-b64gz", _payload(bundle)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True and result["route_qualification"]["qualified"] is False
    assert before == dict(os.environ)
    assert not (service.OUTPUT / "runs").exists() and not (service.OUTPUT / "studies").exists()


@pytest.mark.parametrize("args", [
    ["capabilities"], ["status", "run"], ["exec", "PRIVATE-ARGUMENT"],
    ["evaluate", "--bundle-json", "{}"],
    ["study", "--spec-b64gz", "e30=", "--confirmations-b64", EMPTY_CONFIRMATIONS],
    ["lint", "--bundle-json", "{}", "--output", "PRIVATE-ARGUMENT"],
])
def test_service_exact_actions_and_transport_no_arbitrary_execution(args, lifecycle, capsys):
    assert service.main(args) == 2
    text = capsys.readouterr().out
    assert "PRIVATE-ARGUMENT" not in text and isinstance(json.loads(text)["errors"], list)
    assert lifecycle.calls == []


def test_service_manifest_action_commands_and_inputs_match_exact_parser(
        bundle, tmp_path, lifecycle, monkeypatch, capsys):
    manifest = yaml.safe_load((ENTRY / "tools/thermal/tool.yaml").read_text(encoding="utf-8"))
    assert {action["name"] for action in manifest["actions"]} == {"lint", "evaluate", "study"}
    monkeypatch.setattr(service, "run_study", lambda spec, output: {"fixture_only": True})
    for action in manifest["actions"]:
        supplied = {"bundle_b64gz": _payload(bundle), "spec_b64gz": _payload(_spec(bundle)),
                    "confirmations_b64": EMPTY_CONFIRMATIONS}
        command = action["command"]
        properties = action["input_schema"]["properties"]
        assert set(action["input_schema"]["required"]) == set(properties)
        for name in properties:
            assert "{{ " + name + " }}" in command
            command = command.replace("{{ " + name + " }}", supplied[name])
        argv = shlex.split(command)
        assert argv[:3] == ["python", "-m", "discovery_thermal.service"]
        assert service.main(argv[3:], output=tmp_path / action["name"]) == 0
        assert isinstance(json.loads(capsys.readouterr().out), dict)


def test_sandbox_cli_journals_status_verify_and_export_are_read_only(
        bundle, tmp_path, capsys, monkeypatch):
    prepared = runner.prepare(_pending(bundle, "material"))
    run_id = prepared["run_id"]
    confirmation = _put(tmp_path / "confirm.json", [_confirmation("material")])
    assert cli.main(["confirm", run_id, str(confirmation)]) == 0
    assert json.loads(capsys.readouterr().out)["still_pending"] == []
    store = runner.runs_root()
    before = _snapshot(store)
    key_before = _snapshot(integrity.key_path().parent)
    monkeypatch.setattr(runner, "execute", _forbidden)
    monkeypatch.setattr(runner, "finalize", _forbidden)
    assert cli.main(["status", run_id]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "prepared"
    assert cli.main(["verify", run_id]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert cli.main(["recommend-refinement", run_id]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "NO_ASSESSED_EVIDENCE"
    destination = tmp_path / "exports/run.zip"
    assert cli.main(["export", run_id, str(destination)]) == 0
    assert json.loads(capsys.readouterr().out)["archive"] == str(destination)
    with zipfile.ZipFile(destination) as archive:
        assert "journal.jsonl" in archive.namelist()
        assert not any("key" in name for name in archive.namelist())
    assert _snapshot(store) == before
    assert _snapshot(integrity.key_path().parent) == key_before


def test_sandbox_service_actual_runner_blocked_platform_packet_is_finalized_verified_not_accepted(
        bundle, tmp_path, monkeypatch):
    launches = []

    def blocked_launch(path, plan, runtime, image_id):
        launches.append((path, plan, runtime, image_id))
        # No worker, evidence, solve, cgroup probe or platform-enforcement claim.
        return {"container_exit": 2, "timed_out": False, "wall_s": 0.0,
                "bounded_executor": False, "executor": "mocked-platform-child",
            "execution_stopped": True,
                "image_id": image_id}

    monkeypatch.setattr(runner, "_launch", blocked_launch)
    output = tmp_path / "job-output"
    result = service.run_evaluation(bundle, [], output)
    assert len(launches) == 1 and launches[0][2] is None
    assert result["action"] == "FAIL_SAFELY"
    assert result["final"]["final_verdict"] == "REJECT"
    assert result["final"]["live_acceptance"] is False
    assert result["integrity"]["ok"] is True
    assert result["infrastructure_failure"] is True
    assert result["route_qualification"]["qualified"] is False
    path = output / "runs" / result["run_id"]
    lines = (path / "journal.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [record["event"] for record in records] == [
        "prepared", "execution_started", "assessed", "ruling", "finalized"]
    assert not any("key" in item.name for item in output.rglob("*"))
    assert not (path / "output/evidence.json").exists()


def test_runner_platform_child_receives_no_key_or_operator_selectors(tmp_path, monkeypatch):
    path = tmp_path / "synthetic-run"
    path.mkdir()
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(tmp_path / "not-read.key"))
    monkeypatch.setenv("DISCOVERY_PHYSICS_KEY_FILE", str(tmp_path / "not-read-physics.key"))
    seen = {}

    class Process:
        returncode = 2

        def __init__(self, argv, **kwargs):
            seen.update(argv=argv, **kwargs)

        def wait(self, *, timeout):
            assert timeout == 60
            return self.returncode

    monkeypatch.setattr(runner.subprocess, "Popen", Process)
    actual = runner._launch
    # The autouse guard replaces _launch; obtain its exact source function
    # without invoking a numerical library or executing any worker command.
    assert actual is _forbidden
    import importlib.util

    name = "discovery_thermal.thermal._runner_child_environment_controls"
    spec = importlib.util.spec_from_file_location(name, Path(runner.__file__))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module._launch(path, {"budget": {"wall_seconds": 60}}, None, "unqualified")
    assert result["container_exit"] == 2
    assert not any(name.startswith(("DISCOVERY_THERMAL_", "DISCOVERY_PHYSICS_"))
                   for name in seen["env"])
    assert seen["argv"][:3] == [sys.executable, "-m", "discovery_thermal.worker"]
    assert "not-read.key" not in json.dumps(seen["argv"])


@pytest.mark.parametrize("stopped", [False, None, 1, "true", "missing"])
def test_service_unconfirmed_worker_is_not_proposed_or_finalized(bundle, lifecycle, tmp_path, stopped):
    runtime = lifecycle.summary["runtime"]
    if stopped == "missing":
        runtime.pop("execution_stopped")
    else:
        runtime["execution_stopped"] = stopped
    result = service.run_evaluation(bundle, [], tmp_path / "unconfirmed-output")
    assert result["execution_unconfirmed"] is True
    assert result["infrastructure_failure"] is True
    assert result["action"] is result["ruling"] is result["final"] is None
    assert [call[0] for call in lifecycle.calls if call[0] in {
        "execute", "propose", "finalize", "verify"}] == ["execute", "verify"]


def test_service_study_stops_after_unconfirmed_child_without_fabricated_final(
        bundle, study_lifecycle, tmp_path):
    study_lifecycle.summary["runtime"]["execution_stopped"] = False
    result = service.run_study(_spec(bundle), tmp_path / "unconfirmed-study-output")
    assert result["stopped_after"] == "first"
    assert result["unexecuted_members"] == ["second", "third"]
    assert result["members"]["first"]["final"] is None
    assert result["members"]["first"]["execution_unconfirmed"] is True
    assert len([call for call in study_lifecycle.calls if call[0] == "execute"]) == 1
    assert not any(call[0] in {"propose", "finalize"} for call in study_lifecycle.calls)


@pytest.mark.parametrize("action", ["cli", "service"])
def test_lint_internal_validation_exceptions_never_disclose_inputs(
        action, tmp_path, capsys):
    sentinel = "PRIVATE-VALIDATION-INPUT-DO-NOT-DISCLOSE"
    data = {"name": sentinel, "problem": sentinel}
    if action == "cli":
        path = _put(tmp_path / "invalid.json", data)
        code = cli.main(["lint", str(path)])
    else:
        code = service.main(["lint", "--bundle-b64gz", _payload(data)])
    assert code == 0  # Lint's negative result is data, matching the native CLI contract.
    text = capsys.readouterr().out
    result = json.loads(text)
    assert result["ok"] is False and isinstance(result["errors"], list)
    assert result["errors"] and sentinel not in text


def test_sandbox_detach_native_parent_records_exact_hidden_cli_protocol(
        bundle, tmp_path, monkeypatch, capsys):
    prepared = runner.prepare(bundle)
    run_id = prepared["run_id"]
    calls = []

    class Process:
        pid = 123456789

        def __init__(self, argv, **kwargs):
            calls.append((argv, kwargs))

    monkeypatch.setattr(runner.subprocess, "Popen", Process)
    assert cli.main(["execute", run_id, "--detach"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "queued"
    assert len(calls) == 1
    assert calls[0][0] == [sys.executable, "-m", "discovery_thermal.cli",
                           "execute", run_id, "--_queued"]
    path = runner.run_dir(run_id)
    records = integrity.verify_journal(path)
    assert [event["event"] for event in records] == ["prepared", "execution_queued"]
    before = _snapshot(path)
    assert cli.main(["status", run_id]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["state"] == "queued" and status["liveness"]["running"] is None
    assert _snapshot(path) == before
    assert cli.main(["execute", run_id, "--detach"]) == 2
    assert len(calls) == 1
    assert isinstance(json.loads(capsys.readouterr().out)["errors"], list)


def test_sandbox_study_real_journals_stops_blocked_child_and_status_is_read_only(
        bundle, tmp_path, monkeypatch, capsys):
    from discovery_thermal.thermal import study

    launches = []

    def blocked_launch(path, plan, runtime, image_id):
        launches.append(path)
        assert runtime is None
        return {"container_exit": 2, "timed_out": False, "wall_s": 0.0,
            "bounded_executor": False, "executor": "mocked-platform-child",
            "execution_stopped": True}

    output = tmp_path / "job-output"
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(tmp_path / "operator/journal.key"))
    monkeypatch.setattr(runner, "_launch", blocked_launch)
    result = service.run_study(_spec(bundle), output)
    assert len(launches) == 1
    assert result["study"]["verdict"] == "REJECT"
    assert result["stopped_after"] == "first"
    assert result["unexecuted_members"] == ["second", "third"]
    assert len(list((output / "runs").iterdir())) == 3
    assert len(list((output / "studies").iterdir())) == 1
    assert integrity.key_path().is_file()
    assert not any("key" in path.name for path in output.rglob("*"))
    monkeypatch.setenv("DISCOVERY_THERMAL_RUNS", str(output / "runs"))
    monkeypatch.setattr(study, "assess", _forbidden)
    before = _snapshot(output)
    assert cli.main(["study-status", result["prepared"]["study_id"]]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["assessment"]["verdict"] == "REJECT" and status["stale"] is False
    assert _snapshot(output) == before
    assert len(launches) == 1


def test_platform_minimum_inherited_limits_exceed_example_budget_not_enforcement(
        bundle, tmp_path, lifecycle):
    from discovery_thermal import worker

    # This is injected metadata, NOT a live platform/cgroup observation.
    observed = {
        "source": "fixture-procfs-sysfs", "errors": [], "cgroup_version": 2,
        "cpus": 2.0, "memory_bytes": 8 * 1024**3, "pids": 256,
        "uids": [10001] * 4, "cap_eff": 0, "no_new_privs": 1,
        "root_read_only": True, "network_capability": False,
        "network": {"isolated": True, "non_loopback_up": []},
    }
    budget = CaseBundle.model_validate(bundle).budget
    assert (budget.cpus, budget.memory_mb) == (1, 1024)
    errors = worker._limits_errors(observed, budget)
    assert any("CPU effective limit exceeds" in error for error in errors)
    assert any("memory effective limit exceeds" in error for error in errors)
    lifecycle.summary["assessment"].update(verdict="REJECT", live_acceptance=False,
                                           solver_invoked=False)
    lifecycle.summary["runtime"].update(container_exit=2, bounded_executor=False)
    result = service.run_evaluation(bundle, [], tmp_path / "job-output")
    assert result["action"] == "FAIL_SAFELY"
    assert result["route_qualification"]["qualified"] is False
    assert result["infrastructure_failure"] is True
    assert (bundle["budget"]["cpus"], bundle["budget"]["memory_mb"]) == (1, 1024)