"""Project-owned thermal results and explicit installed-CLI routing (stdlib only).

Inspection never initializes a campaign. Only an
explicit ``run`` invokes the installed discovery-thermal CLI; scientific action
authorization, operator configuration and signing keys remain its responsibility.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

MARKER = "results-manifest.json"
SCHEMA = "phy-thermal-project-results/1"
# A marked project container can hold outputs from both tools. Never rewrite its
# marker merely because it was initialized by the other reviewed helper.
COMPATIBLE_SCHEMAS = frozenset({SCHEMA, "phy-openfoam-project-results/1"})
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FOLDER = re.compile(r"^results-[a-z0-9]+(?:-[a-z0-9]+)*$")
SUBDIRECTORIES = ("inputs", "analysis", "logs", "exports", "runs", "studies")
READ_ONLY = frozenset({"capabilities", "schema", "status", "verify", "study-status", "recommend-refinement"})
COMMANDS = READ_ONLY | {
    "example", "lint", "prepare", "execute", "propose", "confirm", "finalize",
    "study-prepare", "study-assess", "export", "design-sample",
}
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
MAX_MARKER = 65536


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def lexical(path: Path | str, *, base: Path | None = None) -> Path:
    """Keep the original spelling long enough to reject traversal and aliases."""
    if not str(path) or any(ord(c) < 32 or ord(c) == 127 for c in str(path)):
        raise ValueError("Paths must be nonempty and contain no control characters")
    path = Path(path).expanduser()
    if ".." in path.parts:
        raise ValueError("Parent traversal is not a results destination")
    for part in path.parts:
        if part == path.anchor:
            continue
        if (any(c in part for c in '<>:"|?*') or (os.name != "nt" and "\\" in part)
                or part.endswith((".", " "))
                or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", part.split(".")[0])):
            raise ValueError("Paths must not use device names, streams or ambiguous components")
    if not path.is_absolute():
        if base is None or path.drive:
            raise ValueError("An explicit absolute project root is required; CWD is not project identity")
        path = base / path
    return Path(os.path.abspath(path))


def linked(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def no_links(path: Path, stop: Path) -> None:
    for candidate in (path, *path.parents):
        if linked(candidate):
            raise ValueError("Symlink/junction/reparse-point paths require an unlinked location")
        if candidate == stop:
            break


def source_location(path: Path) -> bool:
    if any(part.casefold() == "agents" for part in path.parts):
        return True
    return any(
        (parent / "agent.yaml").is_file() and (parent / "metadata.yaml").is_file()
        and any((parent / "tools" / tool).is_dir() for tool in ("thermal", "openfoam"))
        for parent in (path, *path.parents)
    )


def project_root(value: Path | str) -> Path:
    path = lexical(value)
    no_links(path, Path(path.anchor))
    resolved = path.resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError("Project root must be an existing directory")
    if source_location(path) or source_location(resolved):
        raise ValueError("The project root cannot be agents or an acquired contribution-source entry")
    return resolved


def validate_container(project: Path | str, value: Path | str,
                       *, require_marker: bool = True) -> Path:
    original_project = lexical(project)
    project = project_root(original_project)
    original_value = lexical(value, base=original_project)
    if source_location(original_value):
        raise ValueError("Generated results must never be written under agents or contribution source")
    no_links(original_value, original_project)
    path = lexical(value, base=project)
    resolved = path.resolve()
    if path.parent.resolve() != project or resolved.parent != project:
        raise ValueError("Results must be a direct child of the explicitly selected project root")
    if not FOLDER.fullmatch(path.name) or len(path.name) > 160:
        raise ValueError("Results folder must be named results-<portable-lowercase-slug>")
    if source_location(path) or source_location(resolved):
        raise ValueError("Generated results must never be written under agents or contribution source")
    no_links(path, project)
    if require_marker:
        marker = path / MARKER
        if not path.is_dir() or linked(marker) or not marker.is_file():
            raise ValueError("Select an initialized project results folder with an unlinked manifest")
        if marker.stat().st_size > MAX_MARKER:
            raise ValueError("The project results manifest exceeds the read limit")
        data = json.loads(marker.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("The project results manifest must be an object")
        recorded = data.get("project_root")
        schema = data.get("schema")
        if (not isinstance(schema, str) or schema not in COMPATIBLE_SCHEMAS or data.get("folder") != path.name
                or not isinstance(recorded, str) or lexical(recorded).resolve() != project):
            raise ValueError("Results manifest does not belong to this explicit project and folder")
    return resolved


def validate_destination(project: Path | str, results: Path | str, value: Path | str,
                         *, new: bool = False, allow_root: bool = False) -> Path:
    project = project_root(project)
    results = validate_container(project, results)
    path = lexical(value, base=results)
    no_links(path, project)
    resolved = path.resolve()
    if not path.is_relative_to(results) or not resolved.is_relative_to(results):
        raise ValueError("Generated output must stay inside the selected project results folder")
    if resolved == results and not allow_root:
        raise ValueError("Select a file or subdirectory inside the results folder")
    if source_location(path) or source_location(resolved):
        raise ValueError("Generated output must never be written under agents or contribution source")
    if new and (path.exists() or path.is_symlink()):
        raise FileExistsError("Output already exists; preserve it and select a fresh results destination")
    return resolved


def validate_output(project: Path | str, results: Path | str, value: Path | str,
                    *, new: bool = False, allow_root: bool = False) -> Path:
    """Ordinary inputs/exports/reports must not be written into native records."""
    results = validate_container(project, results)
    path = validate_destination(project, results, value, new=new, allow_root=allow_root)
    relative = path.relative_to(results).parts
    if relative and relative[0].casefold() in {"runs", "studies"}:
        raise ValueError("Generated files must be outside native run and study stores")
    if any((parent / "journal.jsonl").exists() for parent in (path, *path.parents)):
        raise ValueError("Generated files must not modify a signed native record")
    return path


def initialize(project: Path | str, slug: str, *, exact: bool = False) -> dict:
    project = project_root(project)
    if not isinstance(slug, str) or not SLUG.fullmatch(slug) or len(slug) > 80:
        raise ValueError("Slug must contain 1-80 lowercase letters/digits separated by single hyphens")
    suffix = "" if exact else (
        "-" + datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz") + "-" + uuid.uuid4().hex[:8]
    )
    path = validate_container(project, project / ("results-" + slug + suffix), require_marker=False)
    if any((parent / "journal.jsonl").exists() for parent in (path, *path.parents)):
        raise ValueError("Results cannot be initialized inside a signed native record")
    path.mkdir(exist_ok=False)
    data = {
        "schema": SCHEMA, "created_utc": now(), "project_root": str(project),
        "folder": path.name, "slug": slug, "results_root": str(path),
        "paths": {name: str(path / name) for name in SUBDIRECTORIES},
        "report": str(path / "report.html"),
        "runtime_configuration_and_signing_keys": "Remain in the original operator data root; never copied here.",
    }
    with (path / MARKER).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
    for name in SUBDIRECTORIES:
        (path / name).mkdir()
    return data


def cli_path(explicit: str | None = None) -> str:
    selected = explicit or os.environ.get("DISCOVERY_THERMAL_CLI")
    if selected:
        found = shutil.which(selected)
        if not found:
            raise FileNotFoundError("The explicitly selected installed thermal CLI is unavailable")
        return found
    found = shutil.which("discovery-thermal")
    if found:
        return found
    home = Path(os.environ.get("DISCOVERY_THERMAL_HOME") or
                str(Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DiscoveryThermal"))
    candidate = home / "venv" / (
        "Scripts/discovery-thermal.exe" if os.name == "nt" else "bin/discovery-thermal"
    )
    if not candidate.is_file():
        raise FileNotFoundError("Thermal CLI is not installed; no installation or alternative route was attempted")
    return str(candidate)


def valid_identifier(value: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value) or ".." in value:
        raise ValueError("Native identifiers must be portable single path components, not options or paths")
    return value


def route_arguments(project: Path, results: Path, arguments: list[str]) -> list[str]:
    """Parse the implemented native grammar before locating any output argument."""
    project = project_root(project)
    results = validate_container(project, results)
    if not arguments or arguments[0] not in COMMANDS:
        raise ValueError("Select an implemented discovery-thermal command, not an arbitrary shell command")
    args = list(arguments)
    op = args[0]
    options = {"prepare": {"--parent": 1}, "execute": {"--detach": 0},
               "export": {"--include-fields": 0}}.get(op, {})
    indexes, seen = [], set()
    index = 1
    while index < len(args):
        token = args[index]
        if token.startswith("-"):
            key, equals, value = token.partition("=")
            if key not in options or key in seen or (equals and (options[key] == 0 or not value)):
                raise ValueError("Unsupported native option; use only the implemented command arguments")
            seen.add(key)
            if options[key]:
                if not equals:
                    index += 1
                    if index >= len(args) or args[index].startswith("-"):
                        raise ValueError("Native option requires its value")
                    value = args[index]
                valid_identifier(value)
        else:
            indexes.append(index)
        index += 1
    counts = {"capabilities": {0}, "schema": {0, 1}, "example": {2}, "lint": {1},
              "prepare": {1}, "execute": {1}, "status": {1}, "verify": {1},
              "propose": {2}, "confirm": {2}, "finalize": {1}, "study-prepare": {1},
              "study-assess": {1}, "study-status": {1}, "export": {2}, "design-sample": {1},
              "recommend-refinement": {1}}
    if len(indexes) not in counts[op]:
        raise ValueError("Native command requires its documented explicit positional arguments")
    if op in {"execute", "status", "verify", "propose", "confirm", "finalize",
              "study-assess", "study-status", "export", "example", "recommend-refinement"}:
        valid_identifier(args[indexes[0]])
    inputs = indexes if op in {"lint", "prepare", "study-prepare", "design-sample"} else (
        indexes[1:] if op in {"confirm", "propose"} else []
    )
    for index in inputs:
        path = lexical(args[index], base=results)
        no_links(path, Path(path.anchor))
        path = path.resolve(strict=True)
        if not path.is_file() or path.suffix.casefold() != ".json":
            raise ValueError("Native data input must be an existing JSON file")
        args[index] = str(path)
    if op in {"example", "export"}:
        target = validate_output(project, results, args[indexes[-1]], new=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Check again after mkdir; do not normalize through a newly linked parent.
        validate_output(project, results, target, new=True)
        args[indexes[-1]] = str(target)
    return args


def run_native(project: Path | str, results: Path | str, arguments: list[str],
               cli: str | None = None) -> int:
    project = project_root(project)
    results = validate_container(project, results)
    for folder in ("runs", "studies", "logs"):
        target = validate_destination(project, results, folder)
        if not target.is_dir() or any((p / "journal.jsonl").exists() for p in (target, *target.parents)):
            raise ValueError("Native stores and retained logs must be unlinked directories outside signed records")
    executable = cli_path(cli)
    args = route_arguments(project, results, arguments)
    env = os.environ.copy()
    env["DISCOVERY_THERMAL_RUNS"] = str(results / "runs")
    command = [executable, *args]
    process = subprocess.run(command, cwd=results, env=env, capture_output=True,
                             text=True, encoding="utf-8", check=False)
    # Inspection is a snapshot, not permission to create a log/report/campaign.
    if args[0] not in READ_ONLY:
        receipt = validate_output(
            project, results, results / "logs" / ("cli-" + uuid.uuid4().hex + ".json"), new=True
        )
        with receipt.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump({"utc": now(), "argv": command, "exit_code": process.returncode,
                       "stdout": process.stdout, "stderr": process.stderr,
                       "runs_root": str(results / "runs")}, stream, indent=2)
            stream.write("\n")
    sys.stdout.write(process.stdout)
    sys.stderr.write(process.stderr)
    return process.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    init = actions.add_parser("init", help="Create a new marked project results folder, without a CLI call")
    init.add_argument("--project-root", type=Path, required=True)
    init.add_argument("--slug", required=True)
    init.add_argument("--exact", action="store_true", help="Use results-<slug>; collisions are refused")
    inspect = actions.add_parser("check", help="Read-only project/results/destination validation")
    inspect.add_argument("--project-root", type=Path, required=True)
    inspect.add_argument("--results-dir", type=Path, required=True)
    inspect.add_argument("--destination", type=Path)
    run = actions.add_parser("run", help="Explicitly invoke only the installed discovery-thermal CLI")
    run.add_argument("--project-root", type=Path, required=True)
    run.add_argument("--results-dir", type=Path, required=True)
    run.add_argument("--cli")
    run.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.action == "init":
            print(json.dumps(initialize(args.project_root, args.slug, exact=args.exact), indent=2))
        elif args.action == "check":
            path = validate_container(args.project_root, args.results_dir)
            if args.destination is not None:
                path = validate_destination(args.project_root, path, args.destination, allow_root=True)
            print(json.dumps({"ok": True, "path": str(path)}))
        else:
            arguments = args.arguments[1:] if args.arguments[:1] == ["--"] else args.arguments
            return run_native(args.project_root, args.results_dir, arguments, args.cli)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())