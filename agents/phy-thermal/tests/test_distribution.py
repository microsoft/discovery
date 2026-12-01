"""Independent thermal distribution and disposable-installer regression controls.

These checks do not import scientific results from other implementations and do not
build/install a wheel, run an image/solver, or qualify native Discovery dispatch.
Run with -B and explicit results-contained pytest temp/cache/output paths.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tools/thermal/src"
SKILL = ROOT / "skills/phy-thermal"
PWSH = shutil.which("pwsh")
CLI_COMMANDS = {
    "capabilities", "schema", "example", "lint", "prepare", "confirm", "execute", "status",
    "verify", "propose", "finalize", "study-prepare", "study-assess", "study-status", "export",
    "design-sample",
    "recommend-refinement",
}
PUBLIC_COMMANDS = CLI_COMMANDS - {"design-sample"}
SERVICE_ACTIONS = {"lint", "evaluate", "study"}


def _load(path: Path, name: str) -> ModuleType:
    # Compile literal source without import-loader bytecode or sys.modules state.
    module = ModuleType(name)
    module.__file__ = str(path)
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)
    return module


release = _load(ROOT / "scripts/check_release.py", "thermal_distribution_release")
manifests = _load(ROOT / "scripts/validate_manifests.py", "thermal_distribution_manifests")


def _put(path: Path, text: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return path


def _snapshot(path: Path) -> dict:
    return {p.relative_to(path).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(),
                                           p.stat().st_mtime_ns)
            for p in path.rglob("*") if p.is_file()} if path.exists() else {}


def _environment(tmp_path: Path) -> dict:
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("DISCOVERY_THERMAL_")}
    home = tmp_path / "h"
    home.mkdir(exist_ok=True)
    selected_home = _ordinary(home)
    env.update({
        "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
        "HOME": selected_home, "USERPROFILE": selected_home, "LOCALAPPDATA": selected_home,
        "TMP": selected_home, "TEMP": selected_home, "TMPDIR": selected_home,
        "DISCOVERY_THERMAL_HOME": _ordinary(home / "DiscoveryThermal"),
        "DISCOVERY_THERMAL_RUNS": _ordinary(home / "native/runs"),
        "DISCOVERY_THERMAL_SLOTS": _ordinary(home / "slots"),
    })
    return env


def _run(arguments: list[str], tmp_path: Path, *, env: dict | None = None):
    return subprocess.run(arguments, cwd=tmp_path, env=env or _environment(tmp_path),
                          capture_output=True, text=True, encoding="utf-8", timeout=120,
                          check=False)


def _ordinary(path: Path) -> str:
    spelling = str(path)
    # Windows PowerShell -File's authorization layer rejects the extended
    # prefix even for a normal copied file. This does not change policy/bytes.
    if (os.name == "nt" and spelling.startswith("\\\\?\\")
            and not spelling.startswith("\\\\?\\UNC\\")):
        return spelling[4:]
    return spelling


def _install(project: Path, tmp_path: Path, *arguments: str, entry: Path = ROOT):
    return _run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
                 _ordinary(entry / "scripts/install-workspace.ps1"),
                 "-ProjectPath", _ordinary(project), *arguments], tmp_path)


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "p"
    project.mkdir()
    _put(project / ".github/copilot-instructions.md", b"unrelated project policy\r\n")
    _put(project / ".github/agents/unrelated.agent.md", b"unrelated existing companion\r\n")
    _put(project / ".github/skills/unrelated/SKILL.md", b"unrelated existing skill\r\n")
    return project


def _stage(tmp_path: Path) -> Path:
    entry = tmp_path / "s"
    _put(entry / "scripts/install-workspace.ps1",
         (ROOT / "scripts/install-workspace.ps1").read_bytes())
    shutil.copytree(SKILL, entry / "skills/phy-thermal", ignore=shutil.ignore_patterns(
        "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "*.pyc", "*.pyo"))
    return entry


def _frontmatter(path: Path) -> dict:
    match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)",
                     path.read_bytes().decode("utf-8"), re.S)
    assert match, f"anchored YAML frontmatter is required: {path.name}"
    value = yaml.safe_load(match.group(1))
    assert isinstance(value, dict)
    return value


def _subcommands(parser: argparse.ArgumentParser) -> dict:
    actions = [item for item in parser._actions if isinstance(item, argparse._SubParsersAction)]
    assert len(actions) == 1
    return actions[0].choices


def test_distribution_namespace_version_and_entrypoint_are_independent():
    project = tomllib.loads((ROOT / "tools/thermal/pyproject.toml").read_text(encoding="utf-8"))
    package = project["project"]
    assert package["name"] == "discovery-physics-thermal"
    assert package["scripts"] == {"discovery-thermal": "discovery_thermal.cli:main"}
    assert package["requires-python"] == ">=3.11"
    assert project["tool"]["setuptools"]["packages"]["find"] == {
        "where": ["src"], "include": ["discovery_thermal*"]}
    assert [p.name for p in SRC.iterdir() if p.is_dir() and not p.name.endswith(".egg-info")] == [
        "discovery_thermal"]
    tree = ast.parse((SRC / "discovery_thermal/__init__.py").read_text(encoding="utf-8"))
    version = next(ast.literal_eval(node.value) for node in tree.body
                   if isinstance(node, ast.Assign) and any(
                       isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets))
    assert version == package["version"] == "0.1.0"


def test_dependencies_and_optional_plotting_match_actual_package():
    data = tomllib.loads((ROOT / "tools/thermal/pyproject.toml").read_text(encoding="utf-8"))
    assert set(data["project"]["dependencies"]) == {
        "scikit-fem==12.0.2", "numpy>=2.0,<3", "scipy>=1.14,<2", "pydantic>=2.9,<3"}
    assert data["project"]["optional-dependencies"]["plot"] == ["matplotlib>=3.9,<4"]
    assert data["build-system"]["build-backend"] == "setuptools.build_meta"
    assert "setuptools>=77,<83" in data["build-system"]["requires"]


def test_standalone_metadata_embeds_complete_mit_and_image_retains_notices():
    package = tomllib.loads((ROOT / "tools/thermal/pyproject.toml").read_text(
        encoding="utf-8"))["project"]
    assert package["license"] == "MIT" and package["license-files"] == []
    notice = " ".join((ROOT / "LICENSE").read_text(encoding="utf-8").split())
    assert notice.startswith("MIT License Copyright (c) Microsoft Corporation.")
    assert notice in " ".join(package["readme"]["text"].split())
    docker = (ROOT / "tools/thermal/Dockerfile").read_text(encoding="utf-8")
    assert re.search(
        r"(?m)^COPY LICENSE THIRD_PARTY_NOTICES\.md /usr/share/licenses/phy-thermal/", docker)
    assert 'licenses="MIT AND BSD-3-Clause"' in docker
    assert re.search(r"(?m)^USER 10001:10001$", docker)
    command = json.loads(re.search(r"(?m)^CMD (.+)$", docker).group(1))
    assert command == ["python", "-m", "discovery_thermal.worker", "/input", "/output"]
    assert (SRC / "discovery_thermal/worker.py").is_file()
    assert "exec \"$@\"" in (ROOT / "tools/thermal/entrypoint.sh").read_text(encoding="utf-8")


def test_runtime_import_graph_has_no_sibling_or_legacy_imports():
    allowed = sys.stdlib_module_names | {"discovery_thermal", "skfem", "numpy", "scipy",
                                        "pydantic", "matplotlib", "__future__"}
    for path in (SRC / "discovery_thermal").rglob("*.py"):
        relative = path.relative_to(SRC)
        depth = len(relative.parent.parts)
        tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 11))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(item.name.split(".")[0] in allowed for item in node.names), relative
            elif isinstance(node, ast.ImportFrom):
                assert node.level <= depth, relative
                if node.level == 0:
                    assert node.module.split(".")[0] in allowed, relative


def test_thermal_defaults_do_not_read_sibling_config_or_create_keys(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith(("DISCOVERY_THERMAL_", "DISCOVERY_PHYSICS_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    config = importlib.import_module("discovery_thermal.core.config")
    integrity = importlib.import_module("discovery_thermal.core.integrity")
    runner = importlib.import_module("discovery_thermal.thermal.runner")
    _put(tmp_path / "DiscoveryPhysics/config.json", '{"image":"must-not-inherit"}\n')
    before = _snapshot(tmp_path)
    assert config.home() == tmp_path / "DiscoveryThermal"
    assert config.config_path() == tmp_path / "DiscoveryThermal/config.json"
    assert integrity.key_path() == tmp_path / "DiscoveryThermal/keys/journal.key"
    assert runner.runs_root() == tmp_path / "DiscoveryThermal/runs"
    # Shared solve slots are intentional, not shared thermal state/key custody.
    assert config.slot_directory() == tmp_path / "DiscoveryPhysics/slots"
    assert config.load() == json.loads((ROOT / "config/operator.example.json").read_text(
        encoding="utf-8"))
    assert _snapshot(tmp_path) == before


def test_fresh_namespace_imports_without_sibling_source_or_numerical_imports(tmp_path):
    code = r"""
import importlib.abc, json, pathlib, sys
class Boundary(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'discovery_physics', 'thermal_analysis', 'scipy', 'skfem'}:
            raise AssertionError('undeclared dependency crossed the lightweight boundary')
sys.meta_path.insert(0, Boundary())
from discovery_thermal import cli, service
root = pathlib.Path(sys.argv[1]).resolve()
assert pathlib.Path(cli.__file__).resolve().is_relative_to(root)
assert pathlib.Path(service.__file__).resolve().is_relative_to(root)
assert not any(k.startswith(('discovery_physics', 'thermal_analysis')) for k in sys.modules)
assert set(cli._parser()._subparsers._group_actions[0].choices)
assert set(service._parser()._subparsers._group_actions[0].choices) == {'lint', 'evaluate', 'study'}
print(json.dumps({'namespace': 'discovery_thermal', 'sibling_imported': False}))
"""
    result = _run([sys.executable, "-X", "utf8", "-B", "-c", code, str(SRC)], tmp_path)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["sibling_imported"] is False


@pytest.mark.parametrize("command", sorted(CLI_COMMANDS))
def test_each_actual_cli_command_has_nonexecuting_help(tmp_path, command):
    result = _run([sys.executable, "-X", "utf8", "-B", "-m", "discovery_thermal.cli",
                   command, "--help"], tmp_path)
    assert result.returncode == 0, result.stderr
    assert f"discovery-thermal {command}" in result.stdout
    assert not list((tmp_path / "h").rglob("journal.jsonl"))
    assert not list((tmp_path / "h").rglob("journal.key"))


def test_manifest_identities_and_tool_path_stay_inside_entry():
    docs = {name: yaml.safe_load((ROOT / name).read_text(encoding="utf-8")) for name in (
        "agent.yaml", "metadata.yaml", "tools/thermal/tool.yaml", "tools/thermal/metadata.yaml")}
    assert all(value["name"] == "phy-thermal" and value["version"] == "0.1.0"
               for value in docs.values())
    assert docs["metadata.yaml"]["associated_tools"] == ["agents/phy-thermal/tools/thermal"]
    for supplied in docs["metadata.yaml"]["associated_tools"]:
        relative = Path(supplied).relative_to("agents/phy-thermal")
        assert ".." not in relative.parts and (ROOT / relative / "tool.yaml").is_file()
    inventory = docs["tools/thermal/metadata.yaml"]
    assert tuple(inventory[key] for key in ("distribution", "namespace", "cli", "service")) == (
        "discovery-physics-thermal", "discovery_thermal", "discovery-thermal",
        "discovery_thermal.service")
    assert inventory["adapter"] == "scikit-fem12" and inventory["solver"] == "heat"


def test_agent_and_documentation_are_standalone():
    forbidden = re.compile(r"openfoam|discoveryphysics|discovery_physics|discovery-physics(?!-thermal)",
                           re.IGNORECASE)
    files = [p for p in ROOT.rglob("*") if p.is_file()
             and p.suffix in {".md", ".yaml", ".json"}]
    assert files
    for path in files:
        assert not forbidden.search(path.read_text(encoding="utf-8")), path.relative_to(ROOT)


def test_component_inventory_is_entry_local_and_preserves_licensing():
    inventory = json.loads((ROOT / "docs/provenance.json").read_text(encoding="utf-8"))
    assert inventory["schema_version"] == "2.0"
    assert inventory["identities"]["agent"] == "phy-thermal"
    assert inventory["license"]["source"] == "MIT"
    assert inventory["license"]["copyright"] == "Copyright (c) Microsoft Corporation."
    assert "Copyright (c) Microsoft Corporation." in (ROOT / "LICENSE").read_text(encoding="utf-8")
    for component in inventory["components"]:
        path = ROOT / component["path"]
        assert path.resolve().is_relative_to(ROOT.resolve()) and path.is_dir()
        assert component["license"] == "MIT"
    assert {d["name"] for d in inventory["dependencies"]} == {
        "scikit-fem", "NumPy", "SciPy", "pydantic"}


def test_runtime_and_helpers_do_not_advertise_unrelated_agents():
    paths = [*SRC.rglob("*.py"), *SKILL.rglob("*.py"), *ROOT.glob("scripts/*.py")]
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                assert "openfoam" not in (ast.get_docstring(node) or "").casefold(), path.relative_to(ROOT)


@pytest.mark.parametrize("action_name", sorted(SERVICE_ACTIONS))
def test_each_catalog_command_parses_against_actual_service_not_shell(action_name):
    service = importlib.import_module("discovery_thermal.service")
    parser = service._parser()
    assert set(_subcommands(parser)) == SERVICE_ACTIONS
    tool = yaml.safe_load((ROOT / "tools/thermal/tool.yaml").read_text(encoding="utf-8"))
    assert {item["name"] for item in tool["actions"]} == SERVICE_ACTIONS
    action = next(item for item in tool["actions"] if item["name"] == action_name)
    names = re.findall(r"{{\s*([a-z][a-z0-9_]*)\s*}}", action["command"])
    assert set(names) == set(action["input_schema"]["properties"])
    assert set(names) == set(action["input_schema"]["required"])
    tokens = shlex.split(re.sub(r"{{\s*[a-z][a-z0-9_]*\s*}}", "W10=", action["command"]))
    assert tokens[:3] == ["python", "-m", "discovery_thermal.service"]
    assert tokens[3] == action_name and action["infra_node"] == "worker"
    parsed = parser.parse_args(tokens[3:])  # Parse only: never dispatch a service action.
    assert parsed.action == action_name
    for field in names:
        assert getattr(parsed, field) == "W10="
        assert action["input_schema"]["properties"][field]["maxLength"] <= 65536
    assert action["output_mount_configurations"][0]["mount_path"] == "/output"


@pytest.mark.parametrize("relative", ["SKILL.md", "phy-thermal.agent.md"])
def test_frontmatter_is_anchored_parseable_and_thermal_specific(relative):
    data = _frontmatter(SKILL / relative)
    assert data["name"] == "phy-thermal" and 1 <= len(data["description"]) <= 1024
    if relative == "SKILL.md":
        assert data["license"] == "MIT" and data["metadata"]["version"] == "0.1.0"
    else:
        assert data["user-invocable"] is True
    text = (SKILL / relative).read_text(encoding="utf-8")
    assert "DISCOVERY_THERMAL_CLI" in text and "discovery-thermal" in text


def test_documented_cli_and_results_wrapper_commands_are_implemented():
    cli = importlib.import_module("discovery_thermal.cli")
    assert set(_subcommands(cli._parser())) == CLI_COMMANDS
    policy = _load(SKILL / "scripts/project_results.py", "thermal_distribution_policy")
    assert policy.COMMANDS == CLI_COMMANDS
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    selected = skill.split("CLI vocabulary is exactly", 1)[1].split("Schemas:", 1)[0]
    assert set(re.findall(r"`([a-z][a-z-]+)`", selected)) == PUBLIC_COMMANDS


def test_report_has_only_real_flags_and_readonly_native_operations(tmp_path):
    report = _load(SKILL / "scripts/render_report.py", "thermal_distribution_report")
    assert report.INSPECTIONS == {"status", "verify", "study-status"}
    tree = ast.parse((SKILL / "scripts/render_report.py").read_text(encoding="utf-8"))
    flags = {arg.value for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument"
             for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)}
    assert flags == {"--project-root", "--results-dir", "--slug", "--runs-root", "--run", "--study",
                     "--blocked-reason", "--bundle", "--out", "--title", "--cli"}
    for path in (ROOT / "README.md", SKILL / "SKILL.md", SKILL / "phy-thermal.agent.md",
                 ROOT / "agent.yaml", ROOT / "docs/installation.md"):
        assert "--analysis" not in path.read_text(encoding="utf-8")
    result = _run([sys.executable, "-X", "utf8", "-B", str(SKILL / "scripts/render_report.py"),
                   "--help"], tmp_path)
    assert result.returncode == 0 and "--analysis" not in result.stdout


def test_all_public_python_parses_with_minimum_language_version():
    files = [path for path in release.source_files(ROOT) if path.suffix == ".py"]
    assert files
    for path in files:
        ast.parse(path.read_text(encoding="utf-8"), filename=path.relative_to(ROOT).as_posix(),
                  feature_version=(3, 11))


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed for real parser validation")
@pytest.mark.parametrize("script", ["install-workspace.ps1", "install-runtime.ps1"])
def test_powershell_scripts_parse_without_execution(tmp_path, script):
    env = _environment(tmp_path)
    env["THERMAL_PARSER_INPUT"] = str(ROOT / "scripts" / script)
    code = ("$tokens=$null; $problems=$null; "
            "[void][System.Management.Automation.Language.Parser]::ParseFile("
            "$env:THERMAL_PARSER_INPUT,[ref]$tokens,[ref]$problems); "
            "@{errors=@($problems).Count} | ConvertTo-Json -Compress; "
            "if (@($problems).Count) {exit 1}")
    result = _run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", code],
                  tmp_path, env=env)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["errors"] == 0


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed for documentation parser checks")
@pytest.mark.parametrize("relative", ["skills/phy-thermal/SKILL.md", "docs/installation.md"])
def test_powershell_documentation_blocks_parse_without_execution(tmp_path, relative):
    blocks = re.findall(r"```powershell\s*\n(.*?)\n```",
                        (ROOT / relative).read_text(encoding="utf-8"), re.S)
    assert blocks
    code = ("$count=0; foreach ($source in (ConvertFrom-Json $env:THERMAL_PARSER_BLOCKS)) {"
            "$tokens=$null; $problems=$null; "
            "[void][System.Management.Automation.Language.Parser]::ParseInput("
            "$source,[ref]$tokens,[ref]$problems); $count+=@($problems).Count}; "
            "@{errors=$count} | ConvertTo-Json -Compress; if ($count) {exit 1}")
    env = _environment(tmp_path)
    env["THERMAL_PARSER_BLOCKS"] = json.dumps(blocks)
    result = _run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", code],
                  tmp_path, env=env)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["errors"] == 0


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise the workspace installer")
def test_workspace_complete_skill_idempotence_and_optional_companion(tmp_path):
    project = _project(tmp_path)
    before = _snapshot(project)
    first = _install(project, tmp_path)
    assert first.returncode == 0, first.stderr
    installed = project / ".github/skills/phy-thermal"
    expected = {p.relative_to(SKILL).as_posix(): p.read_bytes()
                for p in release.source_files(SKILL)}
    assert {p.relative_to(installed).as_posix(): p.read_bytes() for p in installed.rglob("*")
            if p.is_file()} == expected
    assert not (project / ".github/agents/phy-thermal.agent.md").exists()
    times = _snapshot(installed)
    assert _install(project, tmp_path).returncode == 0
    assert _snapshot(installed) == times
    assert _install(project, tmp_path, "-IncludeAgent").returncode == 0
    assert (project / ".github/agents/phy-thermal.agent.md").read_bytes() == (
        SKILL / "phy-thermal.agent.md").read_bytes()
    after = _snapshot(project)
    assert all(after[name] == value for name, value in before.items())
    assert not list(project.rglob("*.exe")) and not (project / "venv").exists()


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise collision preflight")
@pytest.mark.parametrize("resource", ["SKILL.md", "scripts/project_results.py",
                                     "scripts/render_report.py", "phy-thermal.agent.md"])
def test_each_skill_collision_refuses_before_copy_and_force_is_selected_only(tmp_path, resource):
    project = _project(tmp_path)
    collision = _put(project / ".github/skills/phy-thermal" / resource, b"local customization\r\n")
    before = _snapshot(project)
    refused = _install(project, tmp_path, "-IncludeAgent")
    assert refused.returncode != 0 and "Existing file differs" in refused.stderr
    assert _snapshot(project) == before
    # .github/agents already exists with unrelated content: inspect the selected
    # target rather than incorrectly asserting the parent directory is absent.
    assert not (project / ".github/agents/phy-thermal.agent.md").exists()
    assert _install(project, tmp_path, "-IncludeAgent", "-Force").returncode == 0
    assert collision.read_bytes() == (SKILL / resource).read_bytes()
    assert (project / ".github/agents/unrelated.agent.md").read_bytes() == (
        b"unrelated existing companion\r\n")
    assert (project / ".github/copilot-instructions.md").read_bytes() == (
        b"unrelated project policy\r\n")


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise companion preflight")
def test_agent_picker_collision_does_not_partially_install_skill(tmp_path):
    project = _project(tmp_path)
    _put(project / ".github/agents/phy-thermal.agent.md", b"custom selected companion\r\n")
    before = _snapshot(project)
    result = _install(project, tmp_path, "-IncludeAgent")
    assert result.returncode != 0 and "Existing file differs" in result.stderr
    assert _snapshot(project) == before
    assert not (project / ".github/skills/phy-thermal/SKILL.md").exists()


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise parent preflight")
def test_file_in_helper_parent_path_is_not_overwritten_even_with_force(tmp_path):
    project = _project(tmp_path)
    _put(project / ".github/skills/phy-thermal/scripts", b"not a directory\r\n")
    before = _snapshot(project)
    result = _install(project, tmp_path, "-IncludeAgent", "-Force")
    assert result.returncode != 0 and "Destination parent" in result.stderr
    assert _snapshot(project) == before


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise resource preflight")
@pytest.mark.parametrize("resource", ["SKILL.md", "scripts/project_results.py",
                                     "scripts/render_report.py"])
def test_each_required_resource_missing_refuses_without_any_target_change(tmp_path, resource):
    entry = _stage(tmp_path)
    (entry / "skills/phy-thermal" / resource).unlink()
    project = _project(tmp_path)
    before = _snapshot(project)
    result = _install(project, tmp_path, "-IncludeAgent", "-Force", entry=entry)
    assert result.returncode != 0 and "Required skill resource is missing" in result.stderr
    assert _snapshot(project) == before
    assert not (project / ".github/skills/phy-thermal/SKILL.md").exists()
    assert not (project / ".github/agents/phy-thermal.agent.md").exists()


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise full-folder installation")
def test_all_supplied_resources_copy_but_caches_and_metadata_do_not(tmp_path):
    entry = _stage(tmp_path)
    supplied = entry / "skills/phy-thermal"
    _put(supplied / "assets/context.json", b'{"kind":"input context, not solver evidence"}\n')
    directories = ["__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv",
                   "build", "dist", "node_modules", "test.egg-info", "test.dist-info"]
    for name in directories:
        _put(supplied / "scripts" / name / "excluded.txt", b"generated, never copy\n")
    for name in ("loose.pyc", "loose.pyo", ".coverage"):
        _put(supplied / "scripts" / name, b"generated bytecode or coverage\n")
    project = _project(tmp_path)
    result = _install(project, tmp_path, "-IncludeAgent", entry=entry)
    assert result.returncode == 0, result.stderr
    installed = project / ".github/skills/phy-thermal"
    assert (installed / "assets/context.json").read_bytes() == (
        supplied / "assets/context.json").read_bytes()
    assert not list(installed.rglob("excluded.txt"))
    assert not list(installed.rglob("*.pyc")) and not list(installed.rglob("*.pyo"))
    assert not (installed / "scripts/.coverage").exists()
    for resource in ("scripts/project_results.py", "scripts/render_report.py", "SKILL.md"):
        assert (installed / resource).read_bytes() == (supplied / resource).read_bytes()


@pytest.mark.skipif(not PWSH, reason="PowerShell 7 is needed to exercise WhatIf")
def test_workspace_whatif_preserves_existing_unrelated_github(tmp_path):
    project = _project(tmp_path)
    before = _snapshot(project)
    result = _install(project, tmp_path, "-IncludeAgent", "-WhatIf")
    assert result.returncode == 0, result.stderr
    assert _snapshot(project) == before


@pytest.mark.skipif(not PWSH or os.name != "nt", reason="Windows x64 runtime-installer preflight")
def test_runtime_whatif_does_not_install_or_touch_project(tmp_path):
    project = _project(tmp_path)
    before = _snapshot(project)
    destination = tmp_path / "runtime"
    result = _run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
                   _ordinary(ROOT / "scripts/install-runtime.ps1"), "-InstallRoot",
                   _ordinary(destination), "-WhatIf"], tmp_path)
    assert not destination.exists() and _snapshot(project) == before
    if result.returncode != 0:
        # Do not bypass the real installer or clear host/OneDrive attributes to
        # manufacture a positive-path result. Preserve the observed refusal and
        # explicitly mark that positive WhatIf coverage as unexecuted here.
        assert "InstallRoot ancestors must be unlinked directories" in result.stderr
        pytest.skip("Runtime WhatIf positive path blocked by the host's reparse-point ancestor")


@pytest.mark.skipif(not PWSH or os.name != "nt", reason="Windows x64 sibling-root preflight")
def test_runtime_installer_refuses_sibling_data_root_without_writes(tmp_path):
    sibling = tmp_path / "physics"
    _put(sibling / "sentinel.json", '{"preserve":true}\n')
    env = _environment(tmp_path)
    env["DISCOVERY_PHYSICS_HOME"] = _ordinary(sibling)
    before = _snapshot(sibling)
    result = _run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
                   _ordinary(ROOT / "scripts/install-runtime.ps1"), "-InstallRoot",
                   _ordinary(sibling / "thermal"), "-WhatIf"], tmp_path, env=env)
    assert result.returncode != 0 and "must not overlap" in result.stderr
    assert _snapshot(sibling) == before


def test_clean_public_source_copy_checks_counts_links_imports_and_license(tmp_path):
    # A disposable source-only fixture, NOT a wheel build or installed-package
    # claim. Excluded live-source caches remain reported by the separate audit.
    entry = tmp_path / "entry"
    for path in release.source_files(ROOT):
        _put(entry / path.relative_to(ROOT), path.read_bytes())
    before = _snapshot(entry)
    result = release.check(entry)
    assert result["ok"], result["findings"]
    files = [p for p in entry.rglob("*") if p.is_file()]
    assert result["counts"]["files"] == len(files)
    assert result["counts"]["bytes"] == sum(p.stat().st_size for p in files)
    assert result["counts"]["python"] == sum(p.suffix == ".py" for p in files)
    assert _snapshot(entry) == before


@pytest.mark.parametrize(("name", "issue"), [
    ("results-private/payload.txt", "generated_results_inside_contribution"),
    ("local-evidence/payload.txt", "generated_results_inside_contribution"),
    ("keys/payload.txt", "private_state_inside_contribution"),
    (".venv/payload.txt", "private_state_inside_contribution"),
    (".discovery/payload.txt", "private_state_inside_contribution"),
    ("test.egg-info/PKG-INFO", "generated_build_metadata_inside_contribution"),
    (".pytest_cache/private.txt", "generated_cache_inside_contribution"),
    ("results-manifest.json", "generated_results_inside_contribution"),
    ("journal.key", "private_or_binary_asset"),
])
def test_generated_private_assets_are_flagged_excluded_and_never_read(
    tmp_path, monkeypatch, name, issue,
):
    entry = tmp_path / "entry"
    selected = _put(entry / name, b"NEVER-ECHO-OR-READ-PRIVATE-CONTENT\x00\xff")
    original = Path.read_bytes

    def guarded(path):
        assert path != selected, "private/generated data must not be opened"
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guarded)
    result = release.check(entry)
    assert any(item["issue"] == issue for item in result["findings"])
    assert result["counts"]["files"] == result["counts"]["bytes"] == 0
    assert "NEVER-ECHO" not in json.dumps(result) and not result["ok"]


@pytest.mark.parametrize(("payload", "issue"), [
    ("C:" + "/Users/" + "synthetic-user/private", "absolute_user_path"),
    ("-----BEGIN " + "PRIVATE KEY-----", "private_key"),
    ("ghp_" + "x" * 35, "github_token"),
    ("AccountKey" + "=" + "a" * 45, "storage_key"),
    ("https://" + "synthetic-user:synthetic-password@example.invalid/", "credential_url"),
    ("https://example.invalid/?" + "sig=" + "b" * 24, "signed_access_url"),
])
def test_privacy_findings_do_not_echo_matched_values(tmp_path, payload, issue):
    entry = tmp_path / "entry"
    _put(entry / "README.md", payload)
    result = release.check(entry)
    assert any(item["issue"] == issue for item in result["findings"])
    assert payload not in json.dumps(result)


@pytest.mark.parametrize("markup", [
    "[outside](../private.txt)", "![outside](%2e%2e/private.txt)",
    "[outside][ref]\n\n[ref]: ../private.txt", '<img src="../private.txt">',
])
def test_link_audit_includes_images_reference_links_and_html_without_echo(tmp_path, markup):
    entry = tmp_path / "entry"
    _put(entry / "README.md", markup)
    _put(tmp_path / "private.txt", "outside the entry; never inventory this")
    result = release.check(entry)
    assert any(item["issue"] == "link_outside_public_entry" for item in result["findings"])
    assert "private.txt" not in json.dumps(result)
    assert result["counts"]["files"] == 1


@pytest.mark.parametrize("statement", ["import discovery_physics",
                                       "from thermal_analysis import solver",
                                       "from knowledge.thermal_analysis import solver"])
def test_source_checker_rejects_actual_sibling_and_legacy_import_nodes(tmp_path, statement):
    entry = tmp_path / "entry"
    _put(entry / "tools/thermal/src/discovery_thermal/example.py", statement + "\n")
    result = release.check(entry)
    assert any(item["issue"] == "undeclared_or_sibling_import" for item in result["findings"])


def _schema_fixture(tmp_path: Path) -> tuple[Path, Path]:
    schemas, entry = tmp_path / "schemas", tmp_path / "entry"
    common = {"$schema": "http://json-schema.org/draft-07/schema#", "type": "object",
              "required": ["name"], "properties": {"name": {"const": "phy-thermal"}}}
    _put(schemas / "common-schema.json", json.dumps(common))
    _put(schemas / "unrelated-array.json", "[]")
    for schema, relative in manifests.PAIRS.items():
        _put(schemas / schema, json.dumps({"$schema": common["$schema"], "$id": schema,
                                          "$ref": "common-schema.json"}))
        _put(entry / relative, "name: phy-thermal\n")
    # This descriptive inventory deliberately is NOT a registration document.
    _put(entry / "tools/thermal/metadata.yaml", "not: a fourth registration\n")
    return schemas, entry


def test_manifest_validator_checks_exact_three_thermal_registrations_with_local_refs(tmp_path):
    schemas, entry = _schema_fixture(tmp_path)
    result = manifests.validate(schemas, entry=entry, source_commit=manifests.PUBLIC_SCHEMA_COMMIT)
    assert result["ok"] and result["errors"] == 0
    assert {item["manifest"] for item in result["manifest_results"]} == {
        "agent.yaml", "metadata.yaml", "tools/thermal/tool.yaml"}
    for item in result["manifest_results"]:
        assert item["manifest_sha256"] == hashlib.sha256(
            (entry / item["manifest"]).read_bytes()).hexdigest()
        assert item["schema_sha256"] == hashlib.sha256(
            (schemas / item["schema"]).read_bytes()).hexdigest()
    assert "unrelated-array.json" in result["schema_hashes"]


def test_manifest_error_receipt_never_serializes_failing_instance_values(tmp_path):
    schemas, entry = _schema_fixture(tmp_path)
    secret = "SYNTHETIC-DO-NOT-ECHO-INSTANCE-VALUE"
    _put(entry / "agent.yaml", "name: " + secret + "\n")
    result = manifests.validate(schemas, entry=entry)
    assert not result["ok"] and result["errors"] == 1
    assert secret not in json.dumps(result)


def test_manifest_validator_missing_cache_fails_without_network(tmp_path):
    with pytest.raises(FileNotFoundError):
        manifests.validate(tmp_path / "absent")


def test_manifest_receipt_is_fresh_and_outside_source(tmp_path):
    schemas, entry = _schema_fixture(tmp_path)
    result = manifests.validate(schemas, entry=entry)
    receipt = tmp_path / "evidence/manifest.json"
    manifests.write_receipt(receipt, result, entry=entry)
    before = receipt.read_bytes()
    with pytest.raises(FileExistsError):
        manifests.write_receipt(receipt, result, entry=entry)
    with pytest.raises(ValueError, match="outside contribution"):
        manifests.write_receipt(entry / "new-receipt.json", result, entry=entry)
    assert receipt.read_bytes() == before and not (entry / "new-receipt.json").exists()