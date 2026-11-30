"""Bounded catalog actions: lint, evaluate, study. No nested runtime or retries.

Only an explicit evaluate/study action may execute its owned platform child.
The worker observes actual Linux isolation/cgroup limits; this module neither
sets them nor treats a platform resource request as proof of enforcement.
Keys stay outside exported output. Default per-job keys disappear after the
same-job verification; an explicitly selected operator key is never copied.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import tempfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .cli import (
    _data_path,
    _error,
    _InputError,
    _lint_bundle,
    _loads,
    _object,
    _outside_source,
    _Parser,
)
from .thermal import runner

OUTPUT = Path("/output")
MAX_ENCODED_CHARS = 65536
MAX_PAYLOAD_BYTES = 16 * 1024**2


class StudyConfirmationRequired(_InputError):
    def __init__(self, pending_parameters_by_member: dict[str, list[str]]) -> None:
        self.pending_parameters_by_member = pending_parameters_by_member
        super().__init__(
            "The study service has no member-scoped confirmation transport; nothing was staged. "
            "Use separately authorized local discovery-thermal study-prepare and confirm commands "
            "with actual user decisions before execution."
        )


def _base64(text: str) -> bytes:
    if not isinstance(text, str) or not text:
        raise _InputError("a nonempty base64 payload is required")
    if len(text) > MAX_ENCODED_CHARS:
        raise _InputError("encoded payload exceeds 65536 characters")
    try:
        return base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise _InputError("invalid base64 payload") from exc


def _decode(b64gz: str | None, raw: str | None = None) -> dict:
    """One UTF-8 JSON object, one checksum-verified gzip member, bounded allocation."""
    if (b64gz is None) == (raw is None):
        raise _InputError("exactly one bundle/spec payload is required")
    if b64gz is not None:
        compressed = _base64(b64gz)
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            data = decoder.decompress(compressed, MAX_PAYLOAD_BYTES + 1)
        except zlib.error as exc:
            raise _InputError("invalid gzip payload or checksum") from exc
        if len(data) > MAX_PAYLOAD_BYTES or decoder.unconsumed_tail:
            raise _InputError("decoded payload exceeds its 16 MiB byte limit")
        if not decoder.eof:
            raise _InputError("incomplete gzip payload")
        if decoder.unused_data:
            raise _InputError("trailing data after the single gzip member")
    else:
        if not isinstance(raw, str):
            raise _InputError("plain bundle payload must be UTF-8 JSON text")
        data = raw
    return _object(_loads(data, maximum=MAX_PAYLOAD_BYTES))


def _decode_confirmations(encoded: str) -> list:
    data = _loads(_base64(encoded), maximum=MAX_PAYLOAD_BYTES)
    if not isinstance(data, list):
        raise _InputError(
            "confirmation transport must contain a JSON list of actual user decisions")
    return data


def _output_root(output: Path | None) -> Path:
    # This selector is operator/process data, never a field from a bundle.
    path = Path(output) if output is not None else Path(os.environ.get(
        "DISCOVERY_THERMAL_OUTPUT", str(OUTPUT)))
    if not path.is_absolute():
        raise _InputError("service output must be an explicit absolute data path")
    path = _data_path(path)
    _outside_source(path)
    if path.exists() and not path.is_dir():
        raise _InputError("service output must be a directory")
    return path


def _fresh_output(output: Path) -> None:
    for name in ("result.json", "runs", "studies"):
        path = _data_path(output / name)
        if path.exists():
            raise FileExistsError("service output already contains a result or native store")


def _unsigned(data: dict, key_mode: str | None = None) -> dict:
    return {
        **data,
        "summary_authority": "unsigned convenience summary, not a signature or decision authority",
        "key_custody": key_mode or "not established by this summary",
        "verification_scope": (
            "Native HMAC verification is same-job only with an ephemeral key unless an operator "
            "explicitly supplies a durable external DISCOVERY_THERMAL_KEY_FILE. "
            "No key is exported; "
            "HMAC is not a public signature."
        ),
        "route_qualification": {
            "qualified": False,
            "route": "platform-child",
            "note": (
                "Deployment/child enforcement is unqualified. The worker must observe actual "
                "CPU and memory limits no greater than the frozen budget, plus isolation. "
                "The catalog minimum is 2 CPUs and 8 GiB; examples request 1 CPU and 1 GiB. "
                "Inheriting those larger platform limits fails preflight, not passes enforcement. "
                "No native installs, nested containers, policy changes or retries are attempted."
            ),
        },
    }


def _write_result(output: Path, data: dict) -> None:
    # Serialize first, then exclusively create. Never overwrite another job/result.
    text = json.dumps(data, indent=1, allow_nan=False) + "\n"
    output = _data_path(output)
    output.mkdir(parents=True, exist_ok=True)
    destination = _data_path(output / "result.json")
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def _external_key(path: Path, output: Path) -> Path:
    if not path.is_absolute():
        raise _InputError("an operator signing-key selector must be an explicit absolute path")
    path = _data_path(path)
    if path.resolve().is_relative_to(output.resolve()):
        raise _InputError("signing keys must be outside exported service output")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise _InputError("operator signing key must be a private, singly linked regular file")
    return path


@contextmanager
def _job_environment(output: Path) -> Iterator[str]:
    """Isolate this one service process/job, restoring every selector on exit.

    The native runner strips key/config selectors from its child's environment.
    Never set a pretend IN_CONTAINER/limits-enforced switch. A private HOME is
    scratch/key custody, not an isolation attestation or a resource-policy edit.
    """
    selected = os.environ.get("DISCOVERY_THERMAL_KEY_FILE")
    durable = _external_key(Path(selected), output) if selected is not None else None
    base = Path(tempfile.gettempdir()).resolve()
    if base.is_relative_to(output.resolve()):
        raise _InputError("private temporary storage must be outside exported service output")
    with tempfile.TemporaryDirectory(prefix="discovery-thermal-job-", dir=base) as directory:
        private = _data_path(Path(directory).resolve())
        if private.is_relative_to(output.resolve()):
            raise _InputError("private job storage must be outside exported service output")
        home = private / "home"
        home.mkdir(mode=0o700)
        key = durable or private / "keys/journal.key"
        updates = {
            "HOME": str(home), "USERPROFILE": str(home), "LOCALAPPDATA": str(home),
            "TMPDIR": str(private), "TEMP": str(private), "TMP": str(private),
            "DISCOVERY_THERMAL_HOME": str(home / "DiscoveryThermal"),
            "DISCOVERY_THERMAL_RUNS": str(output / "runs"),
            "DISCOVERY_THERMAL_KEY_FILE": str(key),
        }
        previous = {name: os.environ.get(name) for name in updates}
        try:
            os.environ.update(updates)
            yield "operator-managed external key" if durable else "private ephemeral per-job key"
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


def _confirmations(bundle, supplied: list[dict] | None) -> tuple[list[dict], list[str]]:
    from .core.models import Confirmation

    if supplied is not None and not isinstance(supplied, list):
        raise _InputError("confirmations must be a list of supplied human decisions")
    items = [Confirmation.model_validate(item) for item in supplied or []]
    if any(len(item.confirmed_by.strip()) < 2 for item in items):
        raise _InputError("confirmations require a nonblank supplied human attribution")
    parameters = [item.parameter for item in items]
    pending = [a.parameter for a in bundle.contract.assumptions if a.source == "needs_confirmation"]
    if len(set(pending)) != len(pending) or len(set(parameters)) != len(parameters):
        raise _InputError("pending assumptions and confirmations must have unique parameters")
    if set(parameters) != set(pending):
        raise _InputError("supply actual user confirmations matching exactly all pending "
                          "assumptions before staging")
    # Attribution is caller-supplied, not authenticated or invented by this service.
    return [item.model_dump(mode="json", exclude_unset=True) for item in items], pending


def _drive(run_id: str) -> dict:
    """Execute exactly once; preserve numerical rejection and never create corrections."""
    executed = runner.execute(run_id, _platform=True)
    if (executed.get("runtime") or {}).get("execution_stopped") is not True:
        # A possibly live worker cannot supply a stable artifact snapshot or
        # native final verdict. Stop a study here; never propose/finalize it.
        return {"run_id": run_id, "action": None, "ruling": None, "final": None,
                "summary": executed, "integrity": runner.verify(run_id),
                "infrastructure_failure": True, "execution_unconfirmed": True}
    assessment = executed.get("assessment") or {}
    accept = (
        executed.get("verified") is True and assessment.get("verdict") == "ACCEPT"
        and assessment.get("evidence_origin") == "native"
        and assessment.get("solver_invoked") is True and assessment.get("live_acceptance") is True
    )
    action = "ACCEPT" if accept else "FAIL_SAFELY"
    ruling = runner.propose(run_id, {
        "action": action,
        "rationale": (
            "All frozen checks passed on verified live native evidence; no broader claim."
            if accept else "Stop after this single attempt; preserve failed or incomplete evidence."
        ),
    })
    final = runner.finalize(run_id)
    integrity = runner.verify(run_id)
    if integrity.get("ok") is not True:
        raise _InputError(
            "native verification failed after finalization; preserve artifacts and stop")
    summary = runner.summary(run_id)
    runtime = executed.get("runtime") or {}
    infrastructure_failure = (
        runtime.get("bounded_executor") is not True
        or type(runtime.get("container_exit")) is not int
        or runtime["container_exit"] != 0 or runtime.get("timed_out") is True
        or bool(runtime.get("launch_error"))
    )
    return {"run_id": run_id, "action": action, "ruling": ruling, "final": final,
            "summary": summary, "integrity": integrity,
            "infrastructure_failure": infrastructure_failure}


def run_evaluation(bundle: dict, confirmations: list[dict] | None, output: Path) -> dict:
    """One authorized evaluation; direct callers receive exceptions on refusal.

    Freeze and exact confirmation validation precede any native staging, HOME,
    or key creation. A numerical REJECT is a completed action, not an exception.
    Only the CLI boundary writes a separate error summary on exceptions.
    """
    output = _output_root(output)
    _fresh_output(output)
    frozen, _ = runner.freeze(bundle)
    supplied, pending = _confirmations(frozen, confirmations)
    with _job_environment(output) as key_mode:
        _fresh_output(output)
        prepared = runner.prepare(frozen.model_dump(mode="json"))
        staged = [a["parameter"] for a in prepared["assumptions_needing_confirmation"]]
        if len(set(staged)) != len(staged) or set(staged) != set(pending):
            raise _InputError(
                "prepared pending assumptions differ from the preflight; execution refused")
        run_id = prepared["run_id"]
        if supplied:
            confirmed = runner.confirm(run_id, supplied)
            if confirmed.get("still_pending") != []:
                raise _InputError("native confirmation did not clear all pending assumptions; "
                                  "execution refused")
        driven = _drive(run_id)
        result = _unsigned({"prepared": prepared, **driven}, key_mode)
        _write_result(output, result)
        return result


def _validate_service_study(spec: dict) -> dict:
    """Preflight every member and comparison before any study or member staging."""
    from .thermal import study
    from .thermal.models import CaseBundle

    validated = study.Study.model_validate(spec)
    bundles = {m.name: CaseBundle.model_validate(m.bundle) for m in validated.members}
    study._preflight(validated, bundles)
    frozen = {name: runner.freeze(b.model_dump(mode="json"), study_member=True)[0]
              for name, b in bundles.items()}
    pending = {name: [a.parameter for a in b.contract.assumptions
                      if a.source == "needs_confirmation"]
               for name, b in frozen.items()}
    pending = {name: parameters for name, parameters in pending.items() if parameters}
    if pending:
        raise StudyConfirmationRequired(pending)
    return validated.model_dump(mode="json")


def run_study(spec: dict, output: Path) -> dict:
    from .thermal import study

    output = _output_root(output)
    _fresh_output(output)
    validated = _validate_service_study(spec)
    with _job_environment(output) as key_mode:
        _fresh_output(output)
        prepared = study.prepare(validated)
        names = [m["name"] for m in validated["members"]]
        run_ids = prepared["members"]
        if set(run_ids) != set(names) or len(set(run_ids.values())) != len(names):
            raise _InputError("prepared study membership differs from preflight; execution refused")
        members = {}
        stopped_after = None
        for name in names:
            members[name] = _drive(run_ids[name])
            if members[name]["infrastructure_failure"]:
                stopped_after = name
                break
        # This is the explicitly authorized study action, never a reporting path.
        result = _unsigned({
            "prepared": prepared, "members": members,
            "study": study.assess(prepared["study_id"]),
            "status": study.status(prepared["study_id"]), "stopped_after": stopped_after,
            "unexecuted_members": [name for name in names if name not in members],
        }, key_mode)
        _write_result(output, result)
        return result


def _parser():
    parser = _Parser(prog="discovery-thermal-service")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("lint", "evaluate"):
        command = sub.add_parser(action)
        payload = command.add_mutually_exclusive_group(required=True)
        payload.add_argument("--bundle-b64gz")
        payload.add_argument("--bundle-json")
        if action == "evaluate":
            command.add_argument("--confirmations-b64", required=True)
    sub.add_parser("study").add_argument("--spec-b64gz", required=True)
    return parser


def main(argv: list[str] | None = None, *, output: Path | None = None) -> int:
    root = None
    writable = False
    try:
        args = _parser().parse_args(argv)
        root = _output_root(output)
        _fresh_output(root)
        writable = True
        if args.action == "study":
            result = run_study(_decode(args.spec_b64gz), root)
        else:
            bundle = _decode(args.bundle_b64gz, args.bundle_json)
            if args.action == "evaluate":
                result = run_evaluation(bundle, _decode_confirmations(args.confirmations_b64), root)
            else:
                result = _unsigned(_lint_bundle(bundle))
                _write_result(root, result)
        text = json.dumps(result, indent=1, allow_nan=False)
        code = 0
    except Exception as exc:
        result = _unsigned(_error(exc))
        if isinstance(exc, StudyConfirmationRequired):
            result["pending_parameters_by_member"] = exc.pending_parameters_by_member
        if root is not None and writable:
            try:
                _write_result(root, result)
            except Exception:
                # Preserve the primary refusal and every existing native artifact.
                result["result_written"] = False
        text = json.dumps(result, indent=1, allow_nan=False)
        code = 2
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())