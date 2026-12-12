"""Synthetic path/report unit tests for thermal results and presentation.

No thermal solver, operator key, container, numerical dependency, real campaign,
installed-runtime qualification or native Discovery dispatch is exercised here.
Only the no-runtime blocked helper is additionally run as a standalone process.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest

ENTRY = Path(__file__).resolve().parents[1]
SCRIPTS = ENTRY / "skills/phy-thermal/scripts"
SPEC = importlib.util.spec_from_file_location("phy_thermal_test_report", SCRIPTS / "render_report.py")
assert SPEC is not None and SPEC.loader is not None
report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(report)
policy = report.results_policy
RUN = "20261124T010203Z-1234abcd"
SECOND = "20261124T010204Z-8765abcd"
STUDY = "S20261124T010203Z-1234abcd"
MALICIOUS = '</text><script>alert("not-executable")</script><img src="https://invalid.test/x" onerror="x">'


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def digest_tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def layout(tmp_path):
    project = tmp_path / "user project"
    project.mkdir()
    marker = policy.initialize(project, "reporting", exact=True)
    return project.resolve(), Path(marker["results_root"]), marker


def bundle() -> dict:
    return {
        "name": "synthetic-input", "problem": {"mesh": {"kind": "tensor", "axes": [[0.0, 0.5, 1.0]]}},
        "contract": {"title": "Synthetic thermal contract " + MALICIOUS,
                     "objectives": [{"id": "measurement", "description": MALICIOUS}],
                     "assumptions": [{"parameter": "source", "value": MALICIOUS,
                                      "unit": "1", "source": "user"}],
                     "limitations": ["Unit fixture, not scientific validation", MALICIOUS],
                     "reference": "No physical validation."},
        "budget": {"wall_seconds": 7200, "cpus": 2},
    }


def fields() -> dict:
    return {"points": [[0.0], [0.5], [1.0]], "cells": [[0, 1], [1, 2]],
            "T": [400.0, 350.0, 300.0], "temperature_unit": "K", "length_unit": "m",
            "time_s": 12.5, "converged": True}


def state(verdict="ACCEPT", final=True) -> dict:
    return {
        "run_id": RUN, "state": "done", "verified": True,
        "assessment": {"verdict": verdict, "live_acceptance": verdict == "ACCEPT",
                       "solver_invoked": True, "checks": [
                           {"id": "health", "state": "PASS", "metric": "execution.completed",
                            "value": True, "threshold": None, "unit": "1", "reason": "native fixture"}],
                       "unresolved": []},
        "final": {"final_verdict": verdict, "live_acceptance": verdict == "ACCEPT"} if final else None,
        "metrics": {
            "quantity.mean": {"value": 350.0, "unit": "K", "status": "measured", "source": "native nodal field"},
            "energy.imbalance_relative": {"value": 0.02, "unit": "1", "status": "measured", "source": "independent Fourier integral"},
            "energy.algebraic_imbalance_relative": {"value": 1e-12, "unit": "1", "status": "measured", "source": "assembled reactions and storage"},
            "boundary.right.fourier_outward_W": {"value": 42.0, "unit": "W", "status": "measured", "source": "gradient quadrature"},
            "boundary.right.law_outward_W": {"value": 41.0, "unit": "W", "status": "measured", "source": "reservoir boundary law"},
            "boundary.left.reaction_outward_W": {"value": -41.0, "unit": "W", "status": "measured", "source": "Dirichlet reaction"},
            "unknown.quantity": {"value": None, "unit": "K", "status": "missing", "source": MALICIOUS},
        },
        "runtime": {"wall_s": 30.0, "image_id": "synthetic-image"},
        "contract": bundle()["contract"], "plan": {"budget": bundle()["budget"]},
    }


def fixture_native(tmp_path, monkeypatch, status=None, verification=None, study=None):
    root = tmp_path / "original-store/runs"
    run = root / RUN
    write_json(run / "bundle.json", bundle())
    write_json(run / "plan.json", {"budget": bundle()["budget"], "contract_sha256": "synthetic-contract"})
    write_json(run / "output/fields.json", fields())
    (run / "output/temperature.svg").write_text('<svg onload="execute"><script>x</script></svg>', encoding="utf-8")
    write_json(root.parent / "keys/credentials.json", {"synthetic_secret": "DO-NOT-COPY-THIS-FIXTURE"})
    calls = []

    def fake_native(cli, runs_root, operation, identifier):
        assert operation in report.INSPECTIONS
        assert runs_root == root.resolve()
        calls.append((operation, identifier))
        if operation == "study-status":
            return copy.deepcopy(study or {"study_id": STUDY, "members": {"fine": {"leaf_run": RUN}}})
        if operation == "verify":
            return copy.deepcopy(verification if verification is not None else {"run_id": identifier, "ok": True, "records": 7})
        result = copy.deepcopy(status if status is not None else state())
        result["run_id"] = identifier
        return result

    monkeypatch.setattr(report, "native", fake_native)
    monkeypatch.setattr(report, "resolve_cli", lambda explicit: "synthetic-installed-cli")
    return root.resolve(), run.resolve(), calls


class HTMLFacts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.sections = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attributes = dict(attrs)
        if tag == "section":
            self.sections.append(attributes.get("id"))
        assert not any(key.casefold().startswith("on") for key in attributes)
        assert not any(key.casefold() in {"href", "xlink:href", "src"} for key in attributes)

    def handle_data(self, data):
        self.text.append(data)


def test_initialize_requires_explicit_project_and_refuses_collision(tmp_path, monkeypatch):
    project = tmp_path / "user project"
    project.mkdir()
    monkeypatch.chdir(ENTRY)
    marker = policy.initialize(project, "thermal-screen", exact=True)
    results = Path(marker["results_root"])
    assert results == project.resolve() / "results-thermal-screen"
    assert marker["schema"] == "phy-thermal-project-results/1"
    assert {p.name for p in results.iterdir()} == {*policy.SUBDIRECTORIES, policy.MARKER}
    with pytest.raises(FileExistsError):
        policy.initialize(project, "thermal-screen", exact=True)
    newer = policy.initialize(project, "thermal-screen")
    assert Path(newer["results_root"]) != results
    with pytest.raises(ValueError, match="absolute"):
        policy.initialize(Path("relative-project"), "blocked")


@pytest.mark.parametrize("slug", ["", ".", "../escape", "UPPER", "under_score", "a--b", "a/b", "a\\b", "x" * 81])
def test_bad_slug_creates_nothing(tmp_path, slug):
    with pytest.raises(ValueError):
        policy.initialize(tmp_path, slug)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("tool", ["thermal", "openfoam"])
def test_source_and_case_insensitive_agents_are_not_projects(tmp_path, tool):
    acquired = tmp_path / "renamed-acquisition"
    (acquired / "tools" / tool).mkdir(parents=True)
    (acquired / "agent.yaml").write_text("{}", encoding="utf-8")
    (acquired / "metadata.yaml").write_text("{}", encoding="utf-8")
    agent_path = tmp_path / "AgEnTs/entry"
    agent_path.mkdir(parents=True)
    for path in (acquired, acquired / "tools" / tool, agent_path):
        with pytest.raises(ValueError, match="project root"):
            policy.initialize(path, "forbidden")
        assert not list(path.glob("results-*"))


def test_shared_openfoam_marker_accepted_without_rewrite(layout):
    project, results, marker = layout
    marker["schema"] = "phy-openfoam-project-results/1"
    write_json(results / policy.MARKER, marker)
    before = (results / policy.MARKER).read_bytes()
    assert policy.validate_container(project, results) == results
    assert (results / policy.MARKER).read_bytes() == before


@pytest.mark.parametrize("change", [{"schema": "unknown/1"}, {"folder": "results-other"},
                                  {"project_root": "."}, {"project_root": None}])
def test_marker_identity_cannot_be_forged(layout, change):
    project, results, marker = layout
    marker.update(change)
    write_json(results / policy.MARKER, marker)
    with pytest.raises(ValueError):
        policy.validate_container(project, results)


@pytest.mark.parametrize("value", [[], "not a marker", None])
def test_non_object_marker_refused(layout, value):
    project, results, _ = layout
    write_json(results / policy.MARKER, value)
    with pytest.raises(ValueError, match="object"):
        policy.validate_container(project, results)


def test_only_marked_direct_project_children_are_containers(layout):
    project, results, _ = layout
    unmarked = project / "results-unmarked"
    unmarked.mkdir()
    with pytest.raises(ValueError, match="manifest"):
        policy.validate_container(project, unmarked)
    with pytest.raises(ValueError, match="direct child"):
        policy.validate_container(project, results / "results-nested")


@pytest.mark.parametrize("path", ["../escape", "analysis/../../escape", "AgEnTs/new", "agents/new",
                                 "analysis/new:stream", "analysis/NUL.json", "analysis/trailing./out"])
def test_destination_refuses_traversal_aliases_devices_and_agents(layout, path):
    project, results, _ = layout
    before = digest_tree(project)
    with pytest.raises(ValueError):
        policy.validate_destination(project, results, path)
    assert digest_tree(project) == before


def test_renamed_source_nested_under_results_is_not_an_output(layout):
    project, results, _ = layout
    source = results / "analysis/renamed-entry"
    (source / "tools/thermal").mkdir(parents=True)
    for name in ("agent.yaml", "metadata.yaml"):
        (source / name).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="contribution source"):
        policy.validate_destination(project, results, source / "new-report")


def test_real_symlink_is_refused_when_supported(layout, tmp_path):
    project, results, _ = layout
    outside = tmp_path / "outside"
    outside.mkdir()
    link = results / "analysis/alias"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot create real symlinks; simulated reparse test is separate")
    with pytest.raises(ValueError, match="Symlink/junction"):
        policy.validate_destination(project, results, link / "new.json")


def test_simulated_junction_and_linked_marker_are_refused(layout, monkeypatch):
    project, results, _ = layout
    junction = results / "analysis/junction"
    junction.mkdir()
    original = policy.linked
    monkeypatch.setattr(policy, "linked", lambda path: path in {junction, results / policy.MARKER} or original(path))
    with pytest.raises(ValueError):
        policy.validate_container(project, results)
    monkeypatch.setattr(policy, "linked", lambda path: path == junction or original(path))
    with pytest.raises(ValueError, match="Symlink/junction"):
        policy.validate_destination(project, results, junction / "new.json")


def test_native_command_allowlist_is_exact():
    assert policy.COMMANDS == {
        "capabilities", "schema", "example", "lint", "prepare", "execute", "status", "verify",
        "propose", "confirm", "finalize", "study-prepare", "study-assess", "study-status", "export", "design-sample",
        "recommend-refinement",
    }


@pytest.mark.parametrize("command", ["tutorial", "geometry", "continue", "reassess", "cancel", "compact", "recover", "powershell"])
def test_no_unsupported_or_arbitrary_command_route(layout, command):
    project, results, _ = layout
    with pytest.raises(ValueError, match="implemented"):
        policy.route_arguments(project, results, [command])


def test_wrapper_child_environment_only_and_mutating_command_log(layout, monkeypatch, capsys):
    project, results, _ = layout
    write_json(results / "inputs/bundle.json", bundle())
    for key in ("DISCOVERY_THERMAL_HOME", "DISCOVERY_THERMAL_CONFIG", "DISCOVERY_THERMAL_KEY_FILE",
                "DISCOVERY_THERMAL_MAX_CONCURRENT", "DISCOVERY_THERMAL_IMAGE", "DISCOVERY_PHYSICS_RUNS"):
        monkeypatch.setenv(key, "unchanged-synthetic-value")
    before = dict(os.environ)
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=2, stdout='{"ok":false}\n', stderr="synthetic refusal\n")

    monkeypatch.setattr(policy, "cli_path", lambda _: "synthetic-installed-cli")
    monkeypatch.setattr(policy.subprocess, "run", fake_run)
    assert policy.run_native(project, results, ["lint", "inputs/bundle.json"]) == 2
    assert dict(os.environ) == before
    argv, options = calls[0]
    assert argv == ["synthetic-installed-cli", "lint", str(results / "inputs/bundle.json")]
    assert options["cwd"] == results
    assert options["env"] == {**before, "DISCOVERY_THERMAL_RUNS": str(results / "runs")}
    logs = list((results / "logs").glob("cli-*.json"))
    assert len(logs) == 1
    logged = json.loads(logs[0].read_text(encoding="utf-8"))
    assert logged["exit_code"] == 2 and logged["stderr"] == "synthetic refusal\n"
    assert "unchanged-synthetic-value" not in logs[0].read_text(encoding="utf-8")
    captured = capsys.readouterr()
    assert captured.out == '{"ok":false}\n' and captured.err == "synthetic refusal\n"


@pytest.mark.parametrize("command", [["status", RUN], ["verify", RUN], ["study-status", STUDY],
                                   ["capabilities"], ["schema", "bundle"], ["recommend-refinement", RUN]])
def test_inspection_writes_nothing(layout, monkeypatch, command):
    project, results, _ = layout
    before = digest_tree(project)
    monkeypatch.setattr(policy, "cli_path", lambda _: "synthetic-installed-cli")
    monkeypatch.setattr(policy.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="{}", stderr=""))
    assert policy.run_native(project, results, command) == 0
    assert digest_tree(project) == before
    assert list((results / "logs").iterdir()) == []


def test_generic_indicator_report_is_advisory_and_fenced_by_verification(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    root, run, _ = fixture_native(tmp_path, monkeypatch)
    write_json(run / "output/error-indicators.json", {"schema": "phy-thermal-error-indicators/1",
        "complete": True, "authority": "advisory", "localization": {"cell": 1}})
    before = digest_tree(root)
    generated = report.generate(project=project, results=results, root=root, cli="fixture", run_ids=[RUN])
    snapshot = json.loads(Path(generated["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["runs"][0]["error_indicators"]["complete"] is True
    document = Path(generated["report"]).read_text(encoding="utf-8")
    assert "Generic error indicators" in document
    assert "They do not replace either energy gate" in document
    assert "establish a certified error bound" in document
    assert digest_tree(root) == before


@pytest.mark.parametrize("command", [["example", "slab", "inputs/new.json"],
                                   ["export", "--include-fields", RUN, "exports/new.zip"],
                                   ["export", RUN, "exports/new.zip", "--include-fields"]])
def test_generated_destination_routed_and_never_overwritten(layout, command):
    project, results, _ = layout
    routed = policy.route_arguments(project, results, command)
    relative = "inputs/new.json" if command[0] == "example" else "exports/new.zip"
    assert str(results / relative) in routed
    (results / relative).write_text("original", encoding="utf-8")
    with pytest.raises(FileExistsError):
        policy.route_arguments(project, results, command)
    assert (results / relative).read_text(encoding="utf-8") == "original"


@pytest.mark.parametrize("command", [
    ["export", "--include-fields", RUN, "../escape.zip"],
    ["export", "--include-fields=true", RUN, "exports/x.zip"],
    ["export", RUN, "exports/x.zip", "--unknown", "outside.zip"],
    ["export", RUN, "runs/other/x.zip"], ["example", "slab", "studies/new.json"],
    ["execute", RUN, "--runtime", "alternate"], ["prepare", "--parent"],
    ["export", "../run", "exports/x.zip"],
])
def test_options_cannot_shift_or_bypass_output_guard(layout, command):
    project, results, _ = layout
    before = digest_tree(project)
    with pytest.raises((ValueError, FileNotFoundError)):
        policy.route_arguments(project, results, command)
    assert digest_tree(project) == before


def test_prepare_parent_options_and_relative_input_use_results_not_cwd(layout, monkeypatch):
    project, results, _ = layout
    path = results / "inputs/bundle.json"
    write_json(path, bundle())
    monkeypatch.chdir(ENTRY)
    for command in (["prepare", "--parent", RUN, "inputs/bundle.json"],
                    ["prepare", "inputs/bundle.json", "--parent=" + RUN]):
        assert str(path) in policy.route_arguments(project, results, command)


def test_cli_resolution_uses_thermal_names_only(monkeypatch, tmp_path):
    monkeypatch.delenv("DISCOVERY_THERMAL_CLI", raising=False)
    monkeypatch.setenv("DISCOVERY_PHYSICS_CLI", "must-not-be-used")
    monkeypatch.setenv("DISCOVERY_THERMAL_HOME", str(tmp_path / "operator-thermal"))
    calls = []
    monkeypatch.setattr(policy.shutil, "which", lambda name: calls.append(name) or None)
    with pytest.raises(FileNotFoundError, match="no installation"):
        policy.cli_path()
    assert calls == ["discovery-thermal"]
    candidate = tmp_path / "operator-thermal/venv" / (
        "Scripts/discovery-thermal.exe" if os.name == "nt" else "bin/discovery-thermal")
    candidate.parent.mkdir(parents=True)
    candidate.write_text("synthetic path probe only", encoding="utf-8")
    assert policy.cli_path() == str(candidate)
    with pytest.raises(FileNotFoundError, match="explicitly"):
        policy.cli_path("explicit-missing-cli")


def test_reporting_native_allowlist_routes_original_store_and_preserves_audit_failure(tmp_path, monkeypatch):
    calls = []
    before = dict(os.environ)

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=2, stdout=json.dumps({"run_id": RUN, "ok": False,
                                                              "records": 3, "error": "synthetic tamper"}), stderr="")

    monkeypatch.setattr(report.subprocess, "run", fake_run)
    audit = report.native("approved-cli", tmp_path, "verify", RUN)
    assert audit == {"run_id": RUN, "ok": False, "records": 3, "error": "synthetic tamper"}
    argv, options = calls[0]
    assert argv == ["approved-cli", "verify", RUN]
    assert options["env"] == {**before, "DISCOVERY_THERMAL_RUNS": str(tmp_path)}
    assert dict(os.environ) == before
    for operation in ("execute", "finalize", "prepare", "study-assess", "reassess", "cancel"):
        with pytest.raises(ValueError):
            report.native("approved-cli", tmp_path, operation, RUN)
    for identifier in ("../run", "--help", "a/b", "a\\b", "a:stream"):
        with pytest.raises(ValueError):
            report.native("approved-cli", tmp_path, "status", identifier)
    assert len(calls) == 1


@pytest.mark.parametrize("response", [[], {"run_id": SECOND}, {"error": "failed"}])
def test_native_malformed_or_wrong_identity_is_not_acceptance(tmp_path, monkeypatch, response):
    monkeypatch.setattr(report.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=json.dumps(response), stderr=""))
    with pytest.raises((ValueError, RuntimeError)):
        report.native("synthetic-cli", tmp_path, "status", RUN)


@pytest.mark.parametrize("verification,current,expected", [
    ({"ok": True}, state(), "ACCEPT"), ({"ok": False}, state(), "UNVERIFIED"),
    ({"ok": "true"}, state(), "UNVERIFIED"), ({"ok": 1}, state(), "UNVERIFIED"),
    ({"ok": True}, state(final=False), "NOT FINAL"),
    ({"ok": True}, state("REJECT"), "REJECT"),
    ({"ok": True}, state("INCONCLUSIVE"), "INCONCLUSIVE"),
    ({"ok": True}, state("CORRECT_AND_RERUN"), "CORRECT_AND_RERUN"),
    ({"ok": True}, {**state(), "verified": False}, "UNVERIFIED"),
    ({"ok": True}, {**state(), "final": {"final_verdict": "ACCEPT", "live_acceptance": "true"}}, "UNKNOWN"),
])
def test_final_acceptance_requires_exact_booleans_final_and_live(verification, current, expected):
    assert report.final_label({"verification": verification, "status": current}) == expected


@pytest.mark.parametrize("change", [{"live_acceptance": False}, {"verdict": "REJECT"},
                                  {"unresolved": ["pending assumption"]},
                                  {"checks": [{"id": "x", "state": "UNKNOWN"}]},
                                  {"checks": [{"id": "x", "state": "FAIL"}]}])
def test_final_accept_cannot_conceal_conflicting_live_evidence(change):
    current = state()
    current["assessment"].update(change)
    assert report.final_label({"verification": {"ok": True}, "status": current}) == "UNKNOWN"


def test_offline_report_safe_field_sampling_provenance_receipt_and_store_preservation(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    root, _, calls = fixture_native(tmp_path, monkeypatch)
    before = digest_tree(root.parent)
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN], title="Thermal " + MALICIOUS)
    document = Path(result["report"]).read_text(encoding="utf-8")
    facts = HTMLFacts()
    facts.feed(document)
    assert facts.sections[0] == "executive-summary"
    assert not {"script", "iframe", "link", "object", "image", "foreignobject"} & set(facts.tags)
    assert "Content-Security-Policy" in document
    assert "&lt;script&gt;" in document and "onload=\"execute\"" not in document
    assert "T [K]" in document and "12.5 s" in document
    assert "Nodal samples 3/3; cell outlines 2/2" in document
    assert RUN + "/output/fields.json" in document
    assert "Independent constitutive-gradient flux / closure" in document
    assert "Prescribed boundary-law flux" in document and "Assembled reaction / storage closure" in document
    assert "missing" in document and "UNKNOWN" in document and "null" in document
    assert "not automatically total lineage cost, CPU time or human effort" in document
    assert "7200" in document and "30.0 s" in document
    assert "DO-NOT-COPY-THIS-FIXTURE" not in document
    assert {op for op, _ in calls} == {"status", "verify"}
    assert digest_tree(root.parent) == before
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["runs"][0]["status"] == state()
    assert "svg" not in snapshot["runs"][0]["image"]
    assert snapshot["project_results"]["source_runs_root"] == str(root)
    receipt = json.loads(Path(result["receipt"]).read_text(encoding="utf-8"))
    assert receipt["report_sha256"] == report.sha(Path(result["report"]))
    assert receipt["snapshot_sha256"] == report.sha(Path(result["snapshot"]))
    assert receipt["solver_executed"] is False and receipt["assessment_performed"] is False


def test_failed_verification_preserves_rejection_unknowns_without_reading_assets(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    current = state("REJECT")
    current["assessment"]["checks"].append({"id": "independent_flux", "state": "UNKNOWN", "value": None, "reason": MALICIOUS})
    root, _, _ = fixture_native(tmp_path, monkeypatch, status=current,
                                 verification={"ok": False, "records": 2, "error": "hash mismatch"})
    monkeypatch.setattr(report, "read_json", lambda *_: pytest.fail("Unverified native assets must not be read"))
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    run = snapshot["runs"][0]
    assert run["label"] == "UNVERIFIED"
    assert run["status"]["final"]["final_verdict"] == "REJECT"
    assert run["status"]["assessment"]["checks"][-1]["state"] == "UNKNOWN"
    text = Path(result["report"]).read_text(encoding="utf-8")
    assert "hash mismatch" in text and "No numerical temperature image is available" in text


def test_inspection_errors_still_package_unknown_report(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    root = tmp_path / "original/runs"
    root.mkdir(parents=True)
    monkeypatch.setattr(report, "resolve_cli", lambda _: "synthetic-cli")
    monkeypatch.setattr(report, "native", lambda *a: (_ for _ in ()).throw(RuntimeError("synthetic unavailable")))
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["runs"][0]["verification"]["ok"] is None
    assert snapshot["runs"][0]["status"] == {}
    assert snapshot["runs"][0]["label"] == "UNVERIFIED"


@pytest.mark.parametrize("members", [{"fine": {"leaf_run": RUN}, "coarse": {"run_id": SECOND}},
                                  [{"leaf_run_id": RUN}, {"run_id": SECOND}], [RUN, SECOND]])
def test_study_selects_exact_current_members_once_without_assessment(tmp_path, monkeypatch, members):
    root, _, calls = fixture_native(tmp_path, monkeypatch, study={"study_id": STUDY, "members": members})
    data = report.collect("synthetic-cli", root, [RUN], [STUDY, STUDY])
    assert {item["run_id"] for item in data["runs"]} == {RUN, SECOND}
    assert calls.count(("study-status", STUDY)) == 1
    assert calls.count(("status", RUN)) == 1
    assert data["studies"][0]["assessment"] is None
    assert all(operation in report.INSPECTIONS for operation, _ in calls)


def test_stale_study_assessment_is_preserved_but_not_current(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    study = {"study_id": STUDY, "members": {"fine": {"leaf_run": RUN}},
             "assessment": {"verdict": "ACCEPT", "members": {"fine": {"leaf_run": SECOND}},
                            "checks": [{"state": "UNKNOWN", "reason": MALICIOUS}]}}
    root, _, _ = fixture_native(tmp_path, monkeypatch, study=study)
    result = report.generate(project=project, results=results, root=root, study_ids=[STUDY])
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["studies"][0]["assessment"] == study["assessment"]
    assert snapshot["studies"][0]["assessment_stale"] is True
    text = Path(result["report"]).read_text(encoding="utf-8")
    assert "STALE · NOT A CURRENT CONCLUSION" in text and "UNKNOWN" in text


def test_blocked_no_runtime_report_uses_input_box_never_initial_temperature(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    source = tmp_path / "input.json"
    input_bundle = bundle()
    input_bundle["problem"]["time"] = {"initial_temperature_K": 987654.0}
    write_json(source, input_bundle)
    monkeypatch.setattr(report, "resolve_cli", lambda *_: pytest.fail("Blocked report must not resolve a runtime"))
    monkeypatch.setattr(report, "native", lambda *_: pytest.fail("Blocked report must not inspect a native record"))
    result = report.generate(project=project, results=results, blocked="Missing runtime " + MALICIOUS, bundle=source)
    text = Path(result["report"]).read_text(encoding="utf-8")
    facts = HTMLFacts()
    facts.feed(text)
    assert "BLOCKED · NOT RUN" in text and "NOT a simulation" in text
    assert "NOT simulated temperature" in text and "Input schematic only" in text
    assert "987654" not in text and "&lt;script&gt;" in text
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["runs"] == [] and snapshot["studies"] == []
    assert snapshot["input_bundle"]["sha256"] == report.sha(source)


def test_standalone_blocked_report_needs_only_stdlib(layout):
    project, results, _ = layout
    process = subprocess.run([sys.executable, "-I", "-S", "-B", str(SCRIPTS / "render_report.py"),
                              "--project-root", str(project), "--results-dir", str(results),
                              "--blocked-reason", "No installed runtime; standalone unit control"],
                             capture_output=True, text=True, encoding="utf-8", check=False, timeout=60)
    assert process.returncode == 0, process.stdout + process.stderr
    result = json.loads(process.stdout)
    assert Path(result["report"]).is_file() and result["solver_executed"] is False


def test_both_scripts_import_stdlib_only():
    for name in ("project_results.py", "render_report.py"):
        tree = ast.parse((SCRIPTS / name).read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append((node.module or "").split(".")[0])
        assert set(imports) <= sys.stdlib_module_names | {"__future__"}


def test_missing_solution_never_reads_supplied_svg(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    root, run, _ = fixture_native(tmp_path, monkeypatch)
    (run / "output/fields.json").unlink()
    write_json(run / "bundle.json", {"problem": {"mesh": {"kind": "simplex"}}})
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    text = Path(result["report"]).read_text(encoding="utf-8")
    assert "No numerical temperature image is available" in text
    assert "supplied SVG was not used" in text
    assert '<svg onload="execute">' not in text and "<circle" not in text


def test_safe_svg_escapes_units_and_limits_node_cell_samples(monkeypatch):
    monkeypatch.setattr(report, "MAX_PLOT_NODES", 5)
    monkeypatch.setattr(report, "MAX_PLOT_CELLS", 6)
    f = fields()
    f.update(points=[[float(i)] for i in range(30)], cells=[[i, i + 1] for i in range(29)],
             T=[300.0 + i for i in range(30)], temperature_unit=MALICIOUS, length_unit=MALICIOUS)
    image = report.temperature_svg(f, RUN + MALICIOUS)
    assert image is not None
    assert image["sampled_nodes"] == 5 and image["sampled_cells"] == 6
    assert image["svg"].count("<circle") == 5
    assert "&lt;script&gt;" in image["svg"] and "<script>" not in image["svg"]
    facts = HTMLFacts()
    facts.feed(image["svg"])


@pytest.mark.parametrize("changes", [{"T": [300.0]}, {"T": [True, 300, 400]},
                                    {"T": [300.0, float("nan"), 400.0]},
                                    {"cells": [[0, 999]]}, {"points": [[0.0], [0.0], [0.0]]},
                                    {"converged": False}])
def test_invalid_or_unsolved_fields_cannot_make_temperature_plot(changes):
    f = fields()
    f.update(changes)
    assert report.temperature_svg(f, RUN) is None


def test_excessive_fields_and_unsafe_input_schematic_are_refused(monkeypatch):
    monkeypatch.setattr(report, "MAX_FIELD_NODES", 2)
    assert report.temperature_svg(fields(), RUN) is None
    assert report.geometry_svg({"problem": {"mesh": {"axes": [[0, MALICIOUS]]}}}) is None
    assert report.geometry_svg({"problem": {"mesh": {"axes": [[0, 0]]}}}) is None
    assert report.geometry_svg({"problem": {"mesh": {"kind": "simplex", "points": [[0]]}}}) is None


@pytest.mark.parametrize("relative", ["../escape.json", "/absolute.json", "bad\\name.json", "https:bad.json"])
def test_asset_path_refuses_traversal(tmp_path, relative):
    with pytest.raises(ValueError):
        report.inside(tmp_path, relative)


def test_json_size_nonfinite_and_key_inputs_refused(tmp_path):
    huge = tmp_path / "large.json"
    huge.write_text("{}" + " " * 100, encoding="utf-8")
    with pytest.raises(ValueError, match="limit"):
        report.read_json(huge, limit=20)
    bad = tmp_path / "nan.json"
    bad.write_text('{"T": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="Non-finite"):
        report.read_json(bad)
    for path in (tmp_path / "journal.key", tmp_path / "keys/disguised.json", tmp_path / "credentials.json"):
        with pytest.raises(ValueError, match="keys or credentials"):
            report.read_json(path)


@pytest.mark.parametrize("relative", ["../outside", "agents/new", "AgEnTs/new", "runs/report", "studies/report"])
def test_report_output_refusal_happens_before_any_runtime(layout, monkeypatch, relative):
    project, results, _ = layout
    before = digest_tree(project)
    monkeypatch.setattr(report, "resolve_cli", lambda *_: pytest.fail("Path refusal must precede runtime discovery"))
    with pytest.raises(ValueError):
        report.generate(project=project, results=results, out=Path(relative), blocked="No runtime")
    assert digest_tree(project) == before


def test_reports_never_overwrite_any_member_of_delivery(layout):
    project, results, _ = layout
    (results / "evidence-snapshot.json").write_text("original snapshot", encoding="utf-8")
    with pytest.raises(FileExistsError):
        report.generate(project=project, results=results, blocked="No run")
    assert not (results / "report.html").exists()
    assert (results / "evidence-snapshot.json").read_text(encoding="utf-8") == "original snapshot"
    first = report.generate(project=project, results=results, out=Path("reports/v1"), blocked="No run")
    before = Path(first["report"]).read_bytes()
    with pytest.raises(FileExistsError):
        report.generate(project=project, results=results, out=Path("reports/v1"), blocked="No run")
    assert Path(first["report"]).read_bytes() == before
    second = report.generate(project=project, results=results, out=Path("reports/v2"), blocked="No run")
    assert Path(second["report"]).is_relative_to(results)


def test_signed_records_and_original_stores_are_not_report_destinations(layout):
    project, results, _ = layout
    signed = results / "analysis/signed"
    signed.mkdir()
    (signed / "journal.jsonl").write_text("retained journal", encoding="utf-8")
    with pytest.raises(ValueError, match="signed native record"):
        report.generate(project=project, results=results, out=signed / "new", blocked="No run")
    root = results / "analysis/legacy-runs"
    root.mkdir()
    studies = root.parent / "studies"
    studies.mkdir()
    for destination in (root / "report", studies / "report"):
        with pytest.raises(ValueError, match="original native"):
            report.generate(project=project, results=results, out=destination, root=root, blocked="No run")


def test_report_requires_explicit_project_marked_results_and_original_root(layout):
    project, results, _ = layout
    with pytest.raises(TypeError):
        report.generate(blocked="No project identity")
    with pytest.raises(ValueError, match="explicit original runs root"):
        report.generate(project=project, results=results, run_ids=[RUN])
    with pytest.raises(ValueError, match="Select existing"):
        report.generate(project=project, results=results)
    with pytest.raises(ValueError, match="blocked reason"):
        report.generate(project=project, results=results, blocked="  ")


def test_cli_parser_requires_exactly_one_results_selection(layout):
    project, results, _ = layout
    prefix = ["--project-root", str(project), "--blocked-reason", "No run"]
    for selection in ([], ["--results-dir", str(results), "--slug", "also-new"]):
        with pytest.raises(SystemExit) as exc:
            report.main(prefix + selection)
        assert exc.value.code == 2


def test_cli_can_initialize_new_blocked_report_and_check_read_only(tmp_path, capsys):
    assert report.main(["--project-root", str(tmp_path), "--slug", "blocked", "--blocked-reason", "No runtime"]) == 0
    generated = json.loads(capsys.readouterr().out)
    results = Path(generated["report"]).parent
    assert results.parent == tmp_path.resolve()
    before = digest_tree(tmp_path)
    assert policy.main(["check", "--project-root", str(tmp_path), "--results-dir", str(results)]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert digest_tree(tmp_path) == before


@pytest.mark.parametrize("value", [[], {}])
def test_unhashable_marker_schema_is_a_structured_refusal(layout, capsys, value):
    project, results, marker = layout
    marker["schema"] = value
    write_json(results / policy.MARKER, marker)
    assert policy.main(["check", "--project-root", str(project), "--results-dir", str(results)]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "ValueError"


def test_link_detector_checks_windows_reparse_attribute():
    import stat

    fake = SimpleNamespace(lstat=lambda: SimpleNamespace(st_mode=stat.S_IFDIR,
                                                        st_file_attributes=0x400))
    assert policy.linked(fake) is True


@pytest.mark.parametrize("value", [[], {}, "UNRECOGNIZED"])
def test_unknown_final_value_is_retained_without_claiming_acceptance(value):
    current = state()
    current["final"]["final_verdict"] = value
    assert report.final_label({"status": current, "verification": {"ok": True}}) == "UNKNOWN"


@pytest.mark.parametrize("checks", ["unknown", None, ["PASS"], {"check": "PASS"}])
def test_malformed_live_checks_do_not_vacuously_accept(checks):
    current = state()
    current["assessment"]["checks"] = checks
    assert report.final_label({"status": current, "verification": {"ok": True}}) == "UNKNOWN"


@pytest.mark.parametrize("pin_matches", [True, False])
def test_explicit_native_field_pin_enforced_and_fingerprinted(layout, tmp_path, monkeypatch, pin_matches):
    project, results, _ = layout
    root, run, _ = fixture_native(tmp_path, monkeypatch)
    digest = report.sha(run / "output/fields.json")
    current = state()
    current["runtime"]["fields_sha256"] = digest if pin_matches else "0" * 64
    fixture_native(tmp_path, monkeypatch, status=current)
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    item = snapshot["runs"][0]
    if pin_matches:
        assert item["image"]["sha256"] == digest
        assert item["image"]["explicit_native_digest"] == digest
        assert item["label"] == "ACCEPT"
    else:
        assert item["image"] is None and item["asset_integrity"] is False
        assert item["label"] == "UNVERIFIED"


@pytest.mark.parametrize("later", [{"ok": False, "error": "later audit failed"},
                                  RuntimeError("later audit unavailable")])
def test_later_verification_cannot_be_hidden_by_first_pass(layout, tmp_path, monkeypatch, later):
    project, results, _ = layout
    root, _, _ = fixture_native(tmp_path, monkeypatch)
    previous = report.native
    audits = []

    def fake_native(cli, runs_root, operation, identifier):
        if operation == "verify":
            audits.append(identifier)
            if len(audits) > 1:
                if isinstance(later, Exception):
                    raise later
                return copy.deepcopy(later)
        return previous(cli, runs_root, operation, identifier)

    monkeypatch.setattr(report, "native", fake_native)
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    item = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))["runs"][0]
    assert item["verification"]["ok"] is True
    assert item["verification_after_assets"]["ok"] is not True
    assert item["label"] == "UNVERIFIED" and item["image"] is None


def test_field_mutation_during_audit_withholds_visual_and_acceptance(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    root, run, _ = fixture_native(tmp_path, monkeypatch)
    previous = report.native
    audits = []

    def fake_native(cli, runs_root, operation, identifier):
        if operation == "verify":
            audits.append(identifier)
            if len(audits) > 1:
                changed = fields()
                changed["T"][0] = 999.0
                write_json(run / "output/fields.json", changed)
        return previous(cli, runs_root, operation, identifier)

    monkeypatch.setattr(report, "native", fake_native)
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    item = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))["runs"][0]
    assert item["asset_integrity"] is False and item["image"] is None
    assert item["label"] == "UNVERIFIED"


@pytest.mark.parametrize("flag", [None, "true", 1])
def test_missing_or_nonboolean_field_convergence_never_invents_a_solution(flag):
    f = fields()
    f["converged"] = flag
    assert report.temperature_svg(f, RUN) is None


def test_unrepresentably_large_field_numbers_are_refused():
    f = fields()
    f["T"][0] = 10 ** 400
    assert report.temperature_svg(f, RUN) is None


def test_relative_bundle_resolves_from_explicit_results(layout, monkeypatch):
    project, results, _ = layout
    write_json(results / "inputs/bundle.json", bundle())
    monkeypatch.chdir(ENTRY)
    result = report.generate(project=project, results=results, blocked="No runtime",
                             bundle=Path("inputs/bundle.json"))
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["input_bundle"]["source"] == str(results / "inputs/bundle.json")


def test_unknown_native_metric_shapes_preserved_without_measured_or_unit_invention(layout, tmp_path, monkeypatch):
    project, results, _ = layout
    current = state("INCONCLUSIVE")
    current["metrics"] = {"custom.metric": [7.0, MALICIOUS], "partial.metric": {"status": "UNKNOWN"}}
    current["assessment"]["checks"] = {"unresolved-check": {"state": "UNKNOWN", "value": None, "reason": MALICIOUS}}
    root, _, _ = fixture_native(tmp_path, monkeypatch, status=current)
    result = report.generate(project=project, results=results, root=root, run_ids=[RUN])
    snapshot = json.loads(Path(result["snapshot"]).read_text(encoding="utf-8"))
    assert snapshot["runs"][0]["status"] == current
    text = Path(result["report"]).read_text(encoding="utf-8")
    assert "unparsed native value" in text and "not recorded" in text and "UNKNOWN" in text