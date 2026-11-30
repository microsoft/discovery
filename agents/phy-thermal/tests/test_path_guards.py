"""Disposable path refusals only; no real store, runtime, solver or host changes."""

from __future__ import annotations

import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from discovery_thermal import cli
from discovery_thermal.core import integrity, locking


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith(("DISCOVERY_THERMAL_", "DISCOVERY_PHYSICS_")):
            monkeypatch.delenv(name)
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("DISCOVERY_THERMAL_HOME", str(home / "DiscoveryThermal"))
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(home / "keys/journal.key"))
    monkeypatch.chdir(tmp_path)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def mark_link(monkeypatch, path, kind="reparse"):
    original = Path.lstat

    def marked(self, *args, **kwargs):
        info = original(self, *args, **kwargs)
        if self == path:
            return SimpleNamespace(
                st_mode=(stat.S_IFLNK | 0o700) if kind == "symlink" else info.st_mode,
                st_file_attributes=getattr(info, "st_file_attributes", 0) | 0x400,
            )
        return info

    monkeypatch.setattr(Path, "lstat", marked)


def watch_reads(monkeypatch, selected):
    original, opened = Path.open, []

    def read(self, *args, **kwargs):
        if self == selected:
            opened.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", read)
    return opened


def test_json_validates_the_path_before_stat_or_open(tmp_path, monkeypatch):
    path = write_json(tmp_path / "input.json", {})
    original_stat, original_open = Path.stat, Path.open

    def refuse(_):
        raise cli._InputError("data path control refused this fixture")

    def checked_stat(self, *args, **kwargs):
        if self == path:
            pytest.fail("A refused JSON path must not be inspected")
        return original_stat(self, *args, **kwargs)

    def checked_open(self, *args, **kwargs):
        if self == path:
            pytest.fail("A refused JSON path must not be opened")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(cli, "_data_path", refuse)
    monkeypatch.setattr(Path, "stat", checked_stat)
    monkeypatch.setattr(Path, "open", checked_open)
    with pytest.raises(ValueError, match="data path control refused"):
        cli._json(path)


@pytest.mark.parametrize("absolute", [False, True])
def test_json_refuses_traversal_before_reading(tmp_path, monkeypatch, absolute):
    write_json(tmp_path / "outside.json", {"fixture": "not an authorized read"})
    (tmp_path / "selected").mkdir()
    path = Path("selected/../outside.json")
    if absolute:
        path = tmp_path / path
    opened = watch_reads(monkeypatch, path)
    with pytest.raises(ValueError, match="traversal"):
        cli._json(path)
    assert opened == []


@pytest.mark.parametrize("kind", ["symlink", "reparse"])
@pytest.mark.parametrize("position", ["parent", "leaf"])
def test_json_refuses_link_metadata_before_reading(tmp_path, monkeypatch, kind, position):
    path = write_json(tmp_path / "inputs/bundle.json", {})
    mark_link(monkeypatch, path.parent if position == "parent" else path, kind)
    opened = watch_reads(monkeypatch, path)
    with pytest.raises(ValueError, match="symlinks|reparse"):
        cli._json(path)
    assert opened == []


@pytest.mark.parametrize("command", ["lint", "prepare", "confirm", "propose", "study-prepare", "design-sample"])
def test_every_file_input_cli_route_refuses_traversal(tmp_path, monkeypatch, capsys, command):
    write_json(tmp_path / "outside.json", {"synthetic": "must not be dispatched"})
    (tmp_path / "inputs").mkdir()
    selected = tmp_path / "inputs/../outside.json"
    opened = watch_reads(monkeypatch, selected)
    calls = []
    for name in ("prepare", "confirm", "propose"):
        monkeypatch.setattr(cli.runner, name, lambda *args, **kwargs: calls.append(args))
    args = [command, "synthetic-run", str(selected)] if command in {"confirm", "propose"} else [command, str(selected)]
    assert cli.main(args) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["error"] == "ValueError"
    assert "traversal" in result["detail"]
    assert opened == calls == []


@pytest.mark.parametrize("absolute", [False, True])
def test_normal_json_inputs_still_allow_plain_relative_and_absolute_paths(tmp_path, absolute):
    path = write_json(tmp_path / "inputs/example input.json", {"normal": True})
    assert cli._json(path if absolute else Path("inputs/example input.json")) == {"normal": True}


@pytest.mark.parametrize("reference", ["traversal", "absolute"])
def test_study_bundle_files_cannot_escape_the_spec_directory(tmp_path, monkeypatch, reference):
    outside = write_json(tmp_path / "outside.json", {"fixture": "outside study"})
    filename = "../outside.json" if reference == "traversal" else str(outside)
    spec = write_json(tmp_path / "study/spec.json", {"members": [
        {"name": "first", "bundle_file": filename}, {"name": "second", "bundle": {}}]})
    selected = spec.parent / filename
    opened = watch_reads(monkeypatch, selected)
    with pytest.raises(ValueError, match="traversal|relative|directory"):
        cli._study_spec(spec)
    assert opened == []


def test_study_accepts_nested_relative_bundle_file_and_inline_member(tmp_path):
    write_json(tmp_path / "study/data/member.json", {"fixture": "nested member"})
    write_json(tmp_path / "study/spec.json", {"members": [
        {"name": "first", "bundle_file": "data/member.json"},
        {"name": "second", "bundle": {"fixture": "inline member"}}]})
    result = cli._study_spec(Path("study/spec.json"))
    assert result["members"] == [
        {"name": "first", "bundle": {"fixture": "nested member"}},
        {"name": "second", "bundle": {"fixture": "inline member"}}]


@pytest.mark.parametrize("kind", ["symlink", "reparse"])
@pytest.mark.parametrize("position", ["ancestor", "parent", "leaf"])
def test_private_lock_refuses_all_link_components_before_os_open(tmp_path, monkeypatch, kind, position):
    path = tmp_path / "private/keys/journal.lock"
    path.parent.mkdir(parents=True)
    path.touch()
    marked = {"ancestor": path.parent.parent, "parent": path.parent, "leaf": path}[position]
    mark_link(monkeypatch, marked, kind)
    original, opened = os.open, []

    def observe(file, *args, **kwargs):
        if Path(file) == path:
            opened.append(file)
        return original(file, *args, **kwargs)

    monkeypatch.setattr(os, "open", observe)
    with pytest.raises(OSError, match="symlink|reparse|linked"):
        with locking.file_lock(path):
            pytest.fail("A linked private path must never acquire a lock")
    assert opened == []


def test_key_checks_parent_components_before_making_directories(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir()
    key = private / "new/keys/journal.key"
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(key))
    mark_link(monkeypatch, private)
    original, attempted = Path.mkdir, []

    def observe(self, *args, **kwargs):
        if self == key.parent:
            attempted.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", observe)
    with pytest.raises((OSError, integrity.IntegrityError), match="symlink|reparse|linked"):
        integrity._key()
    assert attempted == []
    assert not (private / "new").exists()


@pytest.mark.parametrize("position", ["parent", "leaf"])
def test_key_reader_refuses_reparse_components_before_reading(tmp_path, monkeypatch, position):
    key = tmp_path / "private/keys/journal.key"
    key.parent.mkdir(parents=True)
    key.write_bytes(b"synthetic-test-key-not-a-production-key")
    key.chmod(0o600)
    mark_link(monkeypatch, key.parent if position == "parent" else key)
    with pytest.raises((OSError, integrity.IntegrityError), match="symlink|reparse|linked"):
        integrity._read_key(key)


@pytest.mark.parametrize("operation", ["lock", "key"])
def test_private_operations_do_not_resolve_away_the_selected_parent(tmp_path, monkeypatch, operation):
    private = tmp_path / "private"
    private.mkdir()
    original = Path.resolve

    def reject(self, *args, **kwargs):
        if self == private or self.is_relative_to(private):
            pytest.fail("Private paths must be checked lexically, not resolved through their parents")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", reject)
    if operation == "lock":
        with locking.file_lock(private / "journal.lock"):
            assert (private / "journal.lock").is_file()
    else:
        monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(private / "journal.key"))
        first = integrity._key()
        assert len(first) == 32 and integrity._key(create=False) == first


@contextmanager
def junction(tmp_path):
    if os.name != "nt":
        pytest.skip("Native Windows junction control; POSIX link control is separate")
    import _winapi

    if not hasattr(_winapi, "CreateJunction"):
        pytest.skip("This Python build does not expose the native junction helper")
    target, link = tmp_path / "outside-target", tmp_path / "selected-junction"
    target.mkdir()
    _winapi.CreateJunction(str(target), str(link))
    try:
        assert link.lstat().st_file_attributes & 0x400
        yield link, target
    finally:
        link.rmdir()  # Remove only this disposable junction, never its target.


@pytest.mark.parametrize("operation", ["json", "lock", "key"])
def test_native_windows_junction_is_refused_without_target_writes(tmp_path, monkeypatch, operation):
    with junction(tmp_path) as (link, target):
        write_json(target / "input.json", {"fixture": "not a production input"})
        before = {path.name: path.read_bytes() for path in target.iterdir()}
        with pytest.raises((OSError, ValueError, integrity.IntegrityError), match="symlink|reparse|linked"):
            if operation == "json":
                cli._json(link / "input.json")
            elif operation == "lock":
                with locking.file_lock(link / "journal.lock"):
                    pytest.fail("A junction parent must not be followed")
            else:
                monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(link / "new/journal.key"))
                integrity._key()
        assert {path.name: path.read_bytes() for path in target.iterdir()} == before


@pytest.mark.skipif(os.name == "nt", reason="Native POSIX symlink controls; Windows junctions run separately")
@pytest.mark.parametrize("operation", ["json", "lock", "key"])
def test_native_posix_symlinked_parent_is_refused(tmp_path, monkeypatch, operation):
    target, link = tmp_path / "target", tmp_path / "link"
    target.mkdir()
    link.symlink_to(target, target_is_directory=True)
    write_json(target / "input.json", {})
    with pytest.raises((OSError, ValueError, integrity.IntegrityError), match="symlink|reparse|linked"):
        if operation == "json":
            cli._json(link / "input.json")
        elif operation == "lock":
            with locking.file_lock(link / "journal.lock"):
                pytest.fail("A symbolic parent must not be followed")
        else:
            monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(link / "journal.key"))
            integrity._key()