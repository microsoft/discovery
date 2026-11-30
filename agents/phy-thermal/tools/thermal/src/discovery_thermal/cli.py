"""The data-only ``discovery-thermal`` interface (JSON in, JSON out).

Lifecycle commands are deliberately explicit. Inspection never executes,
finalizes, or assesses a study. The caller's results wrapper owns the full
project/results policy; this interface additionally refuses source outputs.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import stat
from pathlib import Path
from typing import Any

from .thermal import runner

MAX_JSON_BYTES = 64 * 1024**2


class _InputError(ValueError):
    """An input refusal with a static, safe-to-publish explanation."""


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        # argparse's message can contain the complete supplied argument/secret.
        raise _InputError("invalid command arguments; use --help for supported arguments")


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise _InputError("duplicate JSON object key")
        result[key] = value
    return result


def _constant(_value):
    raise _InputError("nonfinite JSON value")


def _float(value):
    number = float(value)
    if not math.isfinite(number):
        raise _InputError("nonfinite JSON number")
    return number


def _loads(data: bytes | str, *, maximum: int = MAX_JSON_BYTES) -> Any:
    if len(data) > maximum:
        raise _InputError("input JSON exceeds its byte limit")
    if isinstance(data, bytes):
        text = data.decode("utf-8")
    else:
        text = data
        if len(text.encode("utf-8")) > maximum:
            raise _InputError("input JSON exceeds its byte limit")
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)


def _json(path: Path) -> Any:
    path = _data_path(path)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_JSON_BYTES:
        raise _InputError("input must be a regular JSON file of at most 64 MiB")
    with path.open("rb") as stream:
        data = stream.read(MAX_JSON_BYTES + 1)
    return _loads(data, maximum=MAX_JSON_BYTES)


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise _InputError("input JSON must be an object")
    return value


def _data_path(value: Path) -> Path:
    path = Path(value).expanduser()
    if ".." in path.parts or any(ord(c) < 32 or ord(c) == 127 for c in str(path)):
        raise _InputError("data paths must not contain traversal or control characters")
    path = Path(os.path.abspath(path))
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise _InputError("data paths must not traverse symlinks, junctions or reparse points")
        if item != path and not stat.S_ISDIR(info.st_mode):
            raise _InputError("data path parent must be a directory")
    return path


def _outside_source(path: Path) -> None:
    if any(part.casefold() == "agents" for part in path.parts):
        raise _InputError("generated output must be outside contribution source")
    if path.is_relative_to(Path(__file__).resolve().parent):
        raise _InputError("generated output must be outside installed package source")
    for parent in (path.parent, *path.parent.parents):
        if (parent / "agent.yaml").is_file() or (
            (parent / "pyproject.toml").is_file()
            and (parent / "src/discovery_thermal").is_dir()
        ):
            raise _InputError("generated output must be outside acquired contribution source")


def _error(exc: Exception) -> dict:
    """Never serialize exception inputs, contexts, bound methods, or key bytes.

    Even model-validator messages and dictionary-key locations can contain an
    entire caller value. Publish error types/counts, not that untrusted text.
    Only our static input-refusal explanations are safe to copy verbatim.
    """
    from pydantic import ValidationError

    detail = "operation refused; input values and native exception text are withheld"
    issues = getattr(exc, "errors", None)
    if isinstance(exc, ValidationError):
        detail = "input does not match the declared data-only schema; values are omitted"
        issues = exc.errors(include_input=False, include_context=False, include_url=False)
    elif isinstance(exc, _InputError):
        detail = str(exc)
    elif isinstance(exc, (json.JSONDecodeError, UnicodeError)):
        detail = "input must contain exactly one valid UTF-8 JSON value"
    elif isinstance(exc, FileExistsError):
        detail = "destination already exists; existing data was not overwritten"
    elif isinstance(exc, FileNotFoundError):
        detail = "requested input or native record is missing"
    errors = []
    if isinstance(issues, list):
        for issue in issues[:64]:
            kind = issue.get("type") if isinstance(issue, dict) else None
            if not isinstance(kind, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,80}", kind):
                kind = "validation_error"
            errors.append({"type": kind, "message": "An input or contract criterion was refused."})
    name = "ValueError" if type(exc) is _InputError else type(exc).__name__
    return {"error": name, "detail": detail, "errors": errors}


def _study_spec(path: Path) -> dict:
    """Resolve baseline bundle_file inputs using the same bounded JSON reader."""
    path = _data_path(path)
    data = _object(_json(path))
    members = data.get("members")
    if not isinstance(members, list) or not 2 <= len(members) <= 32:
        raise _InputError("a study requires between 2 and 32 members")
    for member in members:
        if isinstance(member, dict) and "bundle_file" in member:
            if "bundle" in member:
                raise _InputError("supply bundle or bundle_file, not both")
            filename = member.pop("bundle_file")
            if not isinstance(filename, str) or not filename:
                raise _InputError("bundle_file must be a nonempty data-file path")
            reference = Path(filename)
            if reference.is_absolute() or reference.drive or reference.root:
                raise _InputError("bundle_file must be relative to the study directory")
            selected = _data_path(path.parent / reference)
            if not selected.is_relative_to(path.parent):
                raise _InputError("bundle_file must stay within the study directory")
            member["bundle"] = _object(_json(selected))
    return data


def _study_schema() -> dict:
    """Publish the native field schema without importing numerical preflight.

    Study currently imports mesh/SciPy/scikit-fem at module scope. These are
    field declarations only, NOT an alternate validator or lifecycle. A parity
    test compares the complete generated schema with native Study's schema.
    All study preparation/assessment continues through that native class.
    """
    from typing import Literal

    from pydantic import Field, create_model

    from .core.models import Identifier, Number, Positive, Record

    member = create_model(
        "Member", __base__=Record,
        name=(Identifier, ...), bundle=(dict, ...),
        parameters=(dict[str, Number], Field(default_factory=dict, max_length=8)),
        h=(Positive | None, None),
    )
    criterion = create_model(
        "Criterion", __base__=Record,
        __doc__="Every criterion addresses the same complete, frozen study membership.",
        id=(Identifier, ...),
        kind=(Literal["all_accept", "gci", "monotonic", "range", "best"], ...),
        metric=(str | None, Field(default=None, min_length=1, max_length=128)),
        max_gci_pct=(Positive | None, None),
        safety_factor=(float, Field(default=1.25, ge=1.0, le=3.0)),
        parameter=(str | None, Field(default=None, min_length=1, max_length=64)),
        direction=(Literal["increasing", "decreasing"] | None, None),
        bounds=(list[Number] | None, None), goal=(Literal["minimize", "maximize"] | None, None),
        uncertainty_pct=(float, Field(default=0.0, ge=0, le=100, allow_inf_nan=False)),
        uncertainty_from=(Identifier | None, None),
        min_accepted=(int | None, Field(default=None, ge=1)),
        rationale=(str, Field(min_length=8, max_length=2000)),
    )
    study = create_model(
        "Study", __base__=Record,
        schema_version=(Literal["1.0"], "1.0"), id=(Identifier, ...),
        title=(str, Field(min_length=5, max_length=256)),
        requested_prompt=(str, Field(min_length=5, max_length=32000)),
        kind=(Literal["sweep", "refinement", "temporal_refinement", "candidates"], ...),
        members=(list[member], Field(min_length=2, max_length=32)),
        criteria=(list[criterion], Field(min_length=1, max_length=32)),
        design_bounds=(dict[str, list[Number]], Field(default_factory=dict, max_length=6)),
    )
    return study.model_json_schema()


def _lint_bundle(data: dict) -> dict:
    result = runner.lint_bundle(data)
    if result.get("ok") is False:
        # Native lint catches validation exceptions internally. Their formatted
        # strings can include input values just like an uncaught ValidationError.
        issues = result.get("errors")
        count = min(len(issues), 64) if isinstance(issues, list) and issues else 1
        return {"ok": False, "errors": [
            {"type": "validation_error", "message": "An input or contract criterion was refused."}
            for _ in range(count)
        ], "detail": "lint refused; input values and exception text are withheld"}
    return result


def _parser() -> argparse.ArgumentParser:
    from .thermal.examples import KINDS

    parser = _Parser(prog="discovery-thermal")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("capabilities")
    schema = sub.add_parser("schema")
    schema.add_argument("which", nargs="?", default="bundle",
                        choices=["bundle", "study", "proposal", "confirmation"])
    example = sub.add_parser("example", help="exclusively write an editable thermal bundle")
    example.add_argument("kind", choices=KINDS)
    example.add_argument("out", type=Path)
    sub.add_parser("lint").add_argument("bundle", type=Path)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("bundle", type=Path)
    prepare.add_argument("--parent")
    confirm = sub.add_parser("confirm", help="record supplied USER decisions, never invent them")
    confirm.add_argument("run_id")
    confirm.add_argument("confirmations", type=Path)
    execute = sub.add_parser("execute")
    execute.add_argument("run_id")
    mode = execute.add_mutually_exclusive_group()
    mode.add_argument("--detach", action="store_true", help="queue once; inspect status on demand")
    mode.add_argument("--_queued", action="store_true", help=argparse.SUPPRESS)
    for name in ("status", "verify", "finalize"):
        sub.add_parser(name).add_argument("run_id")
    advice = sub.add_parser("recommend-refinement", help="read-only mesh advice; no ruling, solve or changed budget")
    advice.add_argument("run_id")
    propose = sub.add_parser("propose")
    propose.add_argument("run_id")
    propose.add_argument("proposal", type=Path)
    sub.add_parser("study-prepare").add_argument("spec", type=Path)
    for name in ("study-status", "study-assess"):
        sub.add_parser(name).add_argument("study_id")
    export = sub.add_parser("export")
    export.add_argument("run_id")
    export.add_argument("dest", type=Path)
    sub.add_parser("design-sample").add_argument("spec", type=Path)
    return parser


def _dispatch(args: argparse.Namespace) -> dict:
    command = args.cmd
    if command == "capabilities":
        return runner.capabilities()
    if command == "schema":
        # No schema route imports mesh/SciPy/scikit-fem.
        if args.which == "study":
            return _study_schema()
        if args.which == "proposal":
            from .core.policy import Proposal

            return Proposal.model_json_schema()
        if args.which == "confirmation":
            from .core.models import Confirmation

            return Confirmation.model_json_schema()
        from .thermal.models import CaseBundle

        return CaseBundle.model_json_schema()
    if command == "example":
        from .thermal.examples import bundle

        destination = _data_path(args.out)
        _outside_source(destination)
        text = json.dumps(bundle(args.kind), indent=1, allow_nan=False) + "\n"
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        return {"written": str(destination)}
    if command == "lint":
        return _lint_bundle(_object(_json(args.bundle)))
    if command == "prepare":
        return runner.prepare(_object(_json(args.bundle)), args.parent)
    if command == "confirm":
        data = _json(args.confirmations)
        if not isinstance(data, (dict, list)):
            raise _InputError("confirmations must be an object or a list of objects")
        return runner.confirm(args.run_id, data if isinstance(data, list) else [data])
    if command == "execute":
        return runner.execute(args.run_id, detach=args.detach, _queued=args._queued)
    if command == "status":
        return runner.summary(args.run_id)
    if command == "verify":
        return runner.verify(args.run_id)
    if command == "recommend-refinement":
        return runner.recommend_refinement(args.run_id)
    if command == "propose":
        return runner.propose(args.run_id, _object(_json(args.proposal)))
    if command == "finalize":
        return runner.finalize(args.run_id)
    if command.startswith("study-"):
        from .thermal import study

        if command == "study-prepare":
            return study.prepare(_study_spec(args.spec))
        if command == "study-status":
            return study.status(args.study_id)
        return study.assess(args.study_id)
    if command == "export":
        return runner.export(args.run_id, _data_path(args.dest))
    if command == "design-sample":
        from .core.design import latin_hypercube

        data = _object(_json(args.spec))
        if set(data) - {"bounds", "n", "seed"}:
            raise _InputError("design sampling accepts only bounds, n and seed")
        bounds, n, seed = data.get("bounds"), data.get("n"), data.get("seed", 0)
        if type(n) is not int or not 2 <= n <= 64 or type(seed) is not int or seed < 0:
            raise _InputError(
                "design sampling requires integer n in 2..64 and a nonnegative integer seed")
        if not isinstance(bounds, dict) or not 1 <= len(bounds) <= 6:
            raise _InputError("design sampling requires between 1 and 6 parameter bounds")
        for name, pair in bounds.items():
            if (not name or len(name) > 96 or not isinstance(pair, list) or len(pair) != 2
                    or any(type(value) not in (int, float) for value in pair)
                    or not pair[0] < pair[1] or not math.isfinite(pair[1] - pair[0])):
                raise _InputError("design bounds must be named, finite increasing numeric pairs")
        selected = {key: tuple(pair) for key, pair in bounds.items()}
        return {"points": latin_hypercube(selected, n, seed)}
    raise _InputError("unsupported command")


def main(argv: list[str] | None = None) -> int:
    try:
        out = _dispatch(_parser().parse_args(argv))
        text = json.dumps(out, indent=1, allow_nan=False)
        code = 0
    except Exception as exc:  # Refusals are bounded, secret-free JSON, not tracebacks.
        text = json.dumps(_error(exc), indent=1, allow_nan=False)
        code = 2
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())