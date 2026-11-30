"""Read-only, entry-contained phy-thermal source/package checks.

This is not a secret scanner, artifact build, license clearance, publication
approval, native-route test, or scientific validation. Generated/private assets are reported but never
read or included in public-source counts. Findings never echo matched content,
external link targets, or absolute workstation paths.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import stat
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "tools/thermal/src/discovery_thermal"
REQUIRED = (
    "agent.yaml", "metadata.yaml", "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md",
    "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "pyproject.toml",
    "config/operator.example.json", "docs/architecture.md", "docs/installation.md",
    "docs/supported-physics.md", "docs/sources.md", "docs/validation.md", "docs/provenance.json",
    "scripts/install-runtime.ps1", "scripts/install-workspace.ps1",
    "scripts/validate_manifests.py", "scripts/check_release.py", "tests/test_distribution.py",
    "skills/phy-thermal/SKILL.md", "skills/phy-thermal/phy-thermal.agent.md",
    "skills/phy-thermal/scripts/project_results.py", "skills/phy-thermal/scripts/render_report.py",
    "tools/thermal/tool.yaml", "tools/thermal/metadata.yaml", "tools/thermal/pyproject.toml",
    "tools/thermal/Dockerfile", "tools/thermal/entrypoint.sh",
    f"{PACKAGE}/__init__.py", f"{PACKAGE}/cli.py", f"{PACKAGE}/service.py",
    f"{PACKAGE}/worker.py", f"{PACKAGE}/thermal/models.py", f"{PACKAGE}/thermal/solver.py",
    f"{PACKAGE}/thermal/error_control.py", f"{PACKAGE}/thermal/refinement.py",
    "tests/test_error_control.py", "tests/test_refinement_advice.py", "docs/error-control.md",
)
CACHES = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".hypothesis"}
GENERATED = {"build", "dist", "htmlcov", ".tox", ".nox", "node_modules"}
PRIVATE = {".discovery", ".venv", "venv", "keys", ".ssh", ".gnupg", "runs", "studies"}
PRIVATE_EXTENSIONS = {".key", ".pem", ".pfx", ".p12", ".exe", ".dll", ".pyd", ".so",
                      ".whl", ".zip", ".7z", ".kdbx", ".der"}
RECEIPTS = {"results-manifest.json", "report-receipt.json", "evidence-snapshot.json",
            "runtime-install.json", "workspace-install.json", "journal.jsonl"}
PATTERNS = {
    "absolute_user_path": re.compile(r"(?i)(?:[a-z]:[/\\]+Users[/\\]+|/(?:Users|home)/[^/\s]+/)"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "github_token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    "storage_key": re.compile(r"(?i)AccountKey\s*=\s*[A-Za-z0-9+/]{40,}={0,2}"),
    "credential_url": re.compile(r"https?://[^\s/@:]+:[^\s/@]+@", re.I),
    "signed_access_url": re.compile(r"[?&]sig=[A-Za-z0-9%+/=_-]{16,}", re.I),
}
DEPENDENCIES = {"scikit-fem==12.0.2", "numpy>=2.0,<3", "scipy>=1.14,<2", "pydantic>=2.9,<3"}
IMPORTS = sys.stdlib_module_names | {"discovery_thermal", "numpy", "scipy", "skfem",
                                    "pydantic", "matplotlib", "__future__"}


def _label(relative: str) -> str:
    if len(relative) > 256 or any(ord(c) < 32 for c in relative) or any(
        pattern.search(relative) for pattern in PATTERNS.values()
    ):
        return "<redacted-source-path>"
    return relative


def _finding(findings: list[dict], relative: str, issue: str, **extra) -> None:
    findings.append({"path": _label(relative), "issue": issue, **extra})


def _linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _excluded(path: Path, directory: bool) -> str | None:
    name = path.name.casefold()
    if name == ".git":
        return "checkout_metadata"
    if name in CACHES or (directory and name == "v" and (path / "cache/nodeids").is_file()):
        return "generated_cache_inside_contribution"
    if name.endswith((".egg-info", ".dist-info")) or name in GENERATED:
        return "generated_build_metadata_inside_contribution"
    if name == "local-evidence" or name.startswith("results-") or name in RECEIPTS or (
        name.startswith(("runtime-install-", "workspace-install-")) and name.endswith(".json")
    ):
        return "generated_results_inside_contribution"
    if (name in PRIVATE or name == ".env" or name.startswith(".env.")
            or name.endswith(".local.json")):
        return "private_state_inside_contribution"
    if path.suffix.casefold() in PRIVATE_EXTENSIONS:
        return "private_or_binary_asset"
    if name.endswith((".pyc", ".pyo", ".log")) or name in {".coverage", ".ds_store", "thumbs.db"}:
        return "generated_file_inside_contribution"
    return None


def source_files(root: Path, findings: list[dict] | None = None) -> Iterator[Path]:
    """Never enter excluded directories, symlinks, junctions, or private state."""
    findings = [] if findings is None else findings
    root = Path(root)

    def failed(_error):
        _finding(findings, ".", "source_inventory_unreadable")

    for base, directories, filenames in os.walk(root, followlinks=False, onerror=failed):
        kept = []
        for name in sorted(directories + filenames):
            path = Path(base) / name
            relative = path.relative_to(root).as_posix()
            try:
                info = path.lstat()
            except OSError:
                _finding(findings, relative, "source_asset_unreadable")
                continue
            directory = stat.S_ISDIR(info.st_mode)
            if _linked(info) or (not directory and info.st_nlink != 1):
                _finding(findings, relative, "linked_asset_requires_review")
                continue
            issue = _excluded(path, directory)
            if issue:
                if issue != "checkout_metadata":
                    _finding(findings, relative, issue)
                continue
            if directory:
                kept.append(name)
            elif stat.S_ISREG(info.st_mode):
                yield path
            else:
                _finding(findings, relative, "nonregular_source_asset")
        directories[:] = kept


def _markdown_targets(text: str) -> list[str]:
    prose, fence = [], None
    for line in text.splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None:
            prose.append(line)
    text = re.sub(r"`+[^`\n]*`+", "", "\n".join(prose))
    targets = re.findall(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|[^\s)]+)", text)
    targets += re.findall(r"(?m)^\s{0,3}\[[^\]\n]+\]:\s*(<[^>\n]+>|\S+)", text)
    targets += re.findall(r"(?i)\b(?:href|src)\s*=\s*[\"']([^\"']+)[\"']", text)
    return [target[1:-1] if target.startswith("<") and target.endswith(">") else target
            for target in targets]


def _check_links(root: Path, path: Path, text: str, public: set[str], findings: list[dict]) -> None:
    relative = path.relative_to(root).as_posix()
    for target in _markdown_targets(text):
        try:
            parsed = urlsplit(target)
            if parsed.scheme in {"http", "https", "mailto"}:
                continue
            if parsed.scheme or parsed.netloc:
                raise ValueError("nonpublic link scheme")
            if not parsed.path:  # Same-page fragment, not a file lookup.
                continue
            decoded = unquote(parsed.path)
            if "\\" in decoded or any(ord(c) < 32 for c in decoded):
                raise ValueError("ambiguous link")
            resolved = Path(os.path.abspath(path.parent / decoded))
            if not resolved.is_relative_to(root):
                raise ValueError("link leaves entry")
            for parent in (resolved, *resolved.parents):
                if parent == root:
                    break
                if parent.exists() and _linked(parent.lstat()):
                    raise ValueError("linked destination")
                if _excluded(parent, parent.is_dir()):
                    raise ValueError("nonpublic destination")
            name = resolved.relative_to(root).as_posix()
            if not resolved.exists():
                _finding(findings, relative, "missing_link")
            elif not resolved.is_dir() and name not in public:
                raise ValueError("destination absent from source inventory")
        except (OSError, ValueError):
            # Never include target: it can itself be a private absolute path,
            # capability URL, secret-bearing query, or credential.
            _finding(findings, relative, "link_outside_public_entry")


def _check_imports(tree: ast.AST, relative: str, findings: list[dict]) -> None:
    if not relative.startswith(PACKAGE + "/"):
        return
    depth = len(Path(relative.removeprefix("tools/thermal/src/")).parent.parts)
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [item.name for item in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level > depth:
                _finding(findings, relative, "import_outside_package", line=node.lineno)
            elif node.level == 0:
                names = [node.module or ""]
        if any(name.split(".", 1)[0] not in IMPORTS for name in names):
            _finding(findings, relative, "undeclared_or_sibling_import", line=node.lineno)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "__import__"):
            _finding(findings, relative, "dynamic_import_requires_review", line=node.lineno)


def _check_package(documents: dict, findings: list[dict]) -> None:
    project = documents.get("tools/thermal/pyproject.toml", {}).get("project", {})
    version = project.get("version")
    identities = {
        "agent.yaml": {"name": "phy-thermal", "version": version},
        "metadata.yaml": {"name": "phy-thermal", "version": version,
                          "associated_tools": ["agents/phy-thermal/tools/thermal"]},
        "tools/thermal/tool.yaml": {"name": "phy-thermal", "version": version,
                                    "license": "MIT AND BSD-3-Clause"},
        "tools/thermal/metadata.yaml": {
            "name": "phy-thermal", "version": version, "distribution": "discovery-physics-thermal",
            "namespace": "discovery_thermal", "cli": "discovery-thermal",
            "service": "discovery_thermal.service", "adapter": "scikit-fem12", "solver": "heat",
            "image": f"localhost/phy-thermal:{version}", "license": "MIT AND BSD-3-Clause",
        },
    }
    for name, fields in identities.items():
        doc = documents.get(name)
        if not isinstance(doc, dict) or any(doc.get(key) != value for key, value in fields.items()):
            _finding(findings, name, "manifest_identity_mismatch")
    if (project.get("name") != "discovery-physics-thermal" or not isinstance(version, str)
            or project.get("scripts") != {"discovery-thermal": "discovery_thermal.cli:main"}
            or project.get("requires-python") != ">=3.11"):
        _finding(findings, "tools/thermal/pyproject.toml", "package_identity_mismatch")
    dependencies = project.get("dependencies", [])
    if not isinstance(dependencies, list) or set(dependencies) != DEPENDENCIES:
        _finding(findings, "tools/thermal/pyproject.toml", "dependency_boundary_mismatch")
    package = documents.get("tools/thermal/pyproject.toml", {})
    if package.get("tool", {}).get("setuptools", {}).get("packages", {}).get("find") != {
        "where": ["src"], "include": ["discovery_thermal*"]
    }:
        _finding(findings, "tools/thermal/pyproject.toml", "package_discovery_mismatch")
    notice = " ".join(str(documents.get("LICENSE", "")).split())
    readme = project.get("readme", {})
    embedded = readme.get("text", "") if isinstance(readme, dict) else ""
    if (project.get("license") != "MIT" or project.get("license-files") != [] or not notice
            or notice not in " ".join(embedded.split())):
        _finding(findings, "tools/thermal/pyproject.toml", "embedded_license_missing_or_mismatched")
    dockerfile = documents.get("tools/thermal/Dockerfile", "")
    if not re.search(r"(?m)^COPY\s+LICENSE\s+THIRD_PARTY_NOTICES\.md\s+", dockerfile):
        _finding(findings, "tools/thermal/Dockerfile", "image_license_copy_missing")


def check(root: Path = ROOT) -> dict:
    root = Path(root).absolute()
    findings: list[dict] = []
    counts = dict.fromkeys(("files", "bytes", "python", "json", "yaml", "toml", "markdown"), 0)
    if not root.is_dir() or _linked(root.lstat()):
        return {"scope": "bounded_source_check_not_publication_approval", "counts": counts,
                "findings": [{"path": ".", "issue": "entry_missing_or_linked"}], "ok": False}
    root = root.resolve()
    files = list(source_files(root, findings))
    public = {path.relative_to(root).as_posix() for path in files}
    for name in REQUIRED:
        if name not in public:
            _finding(findings, name, "required_asset_missing")
    documents, markdown, inventory = {}, {}, {}
    for path in files:
        relative = path.relative_to(root).as_posix()
        try:
            data = path.read_bytes()
            counts["files"] += 1
            counts["bytes"] += len(data)
            inventory[relative] = hashlib.sha256(data).hexdigest()
            text = data.decode("utf-8")
            if "\0" in text:
                raise ValueError("NUL in source")
            for number, line in enumerate(text.splitlines(), 1):
                for issue, pattern in PATTERNS.items():
                    if pattern.search(line):
                        _finding(findings, relative, issue, line=number)
            suffix = path.suffix.casefold()
            if suffix == ".py":
                tree = ast.parse(text, filename=relative)
                counts["python"] += 1
                _check_imports(tree, relative, findings)
            elif suffix == ".json":
                documents[relative] = json.loads(text)
                counts["json"] += 1
            elif suffix in {".yaml", ".yml"}:
                documents[relative] = yaml.safe_load(text)
                counts["yaml"] += 1
            elif suffix == ".toml":
                documents[relative] = tomllib.loads(text)
                counts["toml"] += 1
            elif suffix == ".md":
                markdown[path] = text
                counts["markdown"] += 1
            if relative in {"LICENSE", "tools/thermal/Dockerfile"}:
                documents[relative] = text
        except (OSError, UnicodeError, ValueError, SyntaxError, yaml.YAMLError) as exc:
            _finding(findings, relative, "syntax_encoding_or_read_error", detail=type(exc).__name__)
    for path, text in markdown.items():
        _check_links(root, path, text, public, findings)
    try:
        _check_package(documents, findings)
    except (AttributeError, TypeError, ValueError):
        _finding(findings, "tools/thermal/pyproject.toml", "malformed_packaging_document")
    return {
        "scope": "bounded_source_check_not_publication_approval",
        "entry": "agents/phy-thermal",
        "counts": counts,
        "inventory_sha256": hashlib.sha256(json.dumps(
            inventory, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest(),
        "findings": findings,
        "ok": not findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        result = check(args.entry)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__,
                          "detail": "Source checking failed; native exception text is withheld."}))
        return 2
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())