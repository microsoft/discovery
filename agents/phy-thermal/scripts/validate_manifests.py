"""Validate phy-thermal's three registration documents using local public schemas.

No schemas are downloaded.
Supply a reviewed Discovery checkout's docs/schemas directory. The tool-level
metadata inventory is descriptive, not a fourth agent registration document.
An optional fresh receipt belongs outside contribution source. Schema acceptance
does not establish application visibility, deployment, or scientific validation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
import yaml
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_SCHEMA_COMMIT = "298615100204c0dfe81a11598346ab8977ee2da6"
PAIRS = {
    "tool-definition-schema.json": "tools/thermal/tool.yaml",
    "agent-schema-v2.json": "agent.yaml",
    "metadata-schema.json": "metadata.yaml",
}


def validate(schema_dir: Path, *, entry: Path = ROOT,
             source_commit: str | None = None) -> dict:
    """Use only the supplied local schema registry; never echo instance values."""
    if source_commit is not None and (
        len(source_commit) != 40 or any(c not in "0123456789abcdef" for c in source_commit)
    ):
        raise ValueError("source commit must be a complete lowercase hexadecimal Git commit")
    schema_dir = Path(schema_dir)
    if not schema_dir.is_dir() or any(not (schema_dir / name).is_file() for name in PAIRS):
        raise FileNotFoundError("the local cache must contain all three public schemas")
    resources, hashes = {}, {}
    for path in sorted(schema_dir.glob("*.json")):
        # Registry retrieval is deliberately local-only. Relative references in
        # the public schemas resolve by filename (and by $id when one exists).
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
        hashes[path.name] = hashlib.sha256(raw).hexdigest()
        if not isinstance(data, dict):
            continue
        resource = Resource.from_contents(data, default_specification=DRAFT7)
        resources[path.name] = resource
        if isinstance(data.get("$id"), str):
            resources[data["$id"]] = resource
    registry = Registry().with_resources(resources.items())
    results = []
    for schema_name, relative in PAIRS.items():
        raw = (Path(entry) / relative).read_bytes()
        result = {
            "manifest": relative,
            "schema": schema_name,
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "schema_sha256": hashes[schema_name],
        }
        try:
            data = yaml.safe_load(raw.decode("utf-8"))
        except (UnicodeError, yaml.YAMLError):
            result.update(errors=1, parse_error=True)
        else:
            schema = resources[schema_name].contents
            validator = jsonschema.validators.validator_for(schema)
            validator.check_schema(schema)
            # ValidationError messages/json_path can contain secrets supplied
            # as values or property names. Retain counts, not those messages.
            errors = validator(schema, registry=registry).iter_errors(data)
            result["errors"] = sum(1 for _ in errors)
        results.append(result)
    errors = sum(item["errors"] for item in results)
    return {
        "scope": "public_manifest_schemas_only_not_runtime_or_scientific_validation",
        "entry": "agents/phy-thermal",
        "generated_utc": datetime.now(UTC).isoformat(),
        "source_repository": "https://github.com/microsoft/discovery",
        "source_commit": source_commit,
        "commit_note": "Caller-supplied provenance; schema byte hashes are recorded independently.",
        "schema_hashes": hashes,
        "manifest_results": results,
        "errors": errors,
        "ok": errors == 0,
    }


def write_receipt(path: Path, result: dict, *, entry: Path = ROOT) -> None:
    """Exclusively create a caller-selected receipt, never inside source or links."""
    path = Path(path).expanduser()
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("receipt must be an explicit absolute path without traversal")
    if path.resolve().is_relative_to(Path(entry).resolve()) or any(
        part.casefold() == "agents" for part in path.parts
    ):
        raise ValueError("receipt must be outside contribution source")
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("receipt must not traverse symlinks or reparse points")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=1, allow_nan=False)
        stream.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schema_dir", type=Path)
    parser.add_argument("--source-commit",
                        help=f"Reviewed public revision, e.g. {PUBLIC_SCHEMA_COMMIT}")
    parser.add_argument("--receipt", type=Path, help="Fresh absolute evidence path outside source")
    args = parser.parse_args(argv)
    try:
        result = validate(args.schema_dir, source_commit=args.source_commit)
        if args.receipt is not None:
            write_receipt(args.receipt, result)
    except Exception as exc:
        # File, parser and reference-resolution exceptions can contain private
        # absolute paths/values. Do not copy their messages into the output.
        print(json.dumps({"ok": False, "error": type(exc).__name__,
                          "detail": "Local schema validation or fresh receipt creation failed; "
                                    "input values and paths are withheld."}))
        return 2
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())