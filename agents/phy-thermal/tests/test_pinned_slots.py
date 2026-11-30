"""Disposable artifact/slot guards; no real store, runtime or solver is used."""

from __future__ import annotations

import hashlib
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from discovery_thermal.core import integrity, slots


def mark_metadata(monkeypatch, selected, mode=None, *, reparse=False):
    original = Path.lstat

    def marked(self, *args, **kwargs):
        info = original(self, *args, **kwargs)
        if self == selected:
            return SimpleNamespace(st_mode=info.st_mode if mode is None else mode,
                st_file_attributes=getattr(info, "st_file_attributes", 0) | (0x400 if reparse else 0))
        return info

    monkeypatch.setattr(Path, "lstat", marked)


@pytest.mark.parametrize("metadata", ["symlink", "reparse", "directory", "fifo"])
def test_require_file_rejects_bad_leaf_before_hashing(tmp_path, monkeypatch, metadata):
    path = tmp_path / "bundle.json"
    path.write_bytes(b"synthetic pinned input")
    mode = {"symlink": stat.S_IFLNK, "directory": stat.S_IFDIR, "fifo": stat.S_IFIFO}.get(metadata)
    mark_metadata(monkeypatch, path, mode, reparse=metadata == "reparse")
    calls = []
    monkeypatch.setattr(integrity, "file_sha256", lambda value: calls.append(value) or "expected")
    with pytest.raises(integrity.IntegrityError):
        integrity.require_file(path, "expected", "frozen bundle")
    assert calls == []


@pytest.mark.parametrize("metadata", ["symlink", "reparse"])
def test_require_file_rejects_linked_parent_before_hashing(tmp_path, monkeypatch, metadata):
    parent = tmp_path / "store"
    parent.mkdir()
    path = parent / "plan.json"
    path.write_bytes(b"synthetic pinned plan")
    mark_metadata(monkeypatch, parent, stat.S_IFLNK if metadata == "symlink" else None,
        reparse=metadata == "reparse")
    calls = []
    monkeypatch.setattr(integrity, "file_sha256", lambda value: calls.append(value) or "expected")
    with pytest.raises(integrity.IntegrityError):
        integrity.require_file(path, "expected", "frozen plan")
    assert calls == []


def test_require_file_missing_digest_and_missing_file_never_hash(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(integrity, "file_sha256", lambda value: calls.append(value) or "expected")
    with pytest.raises(integrity.IntegrityError, match="no journaled digest"):
        integrity.require_file(tmp_path / "missing.json", None, "artifact")
    with pytest.raises(integrity.IntegrityError):
        integrity.require_file(tmp_path / "missing.json", "expected", "artifact")
    assert calls == []


@pytest.mark.parametrize("metadata", ["symlink", "reparse", "fifo"])
def test_hashing_refuses_nonregular_metadata_before_open(tmp_path, monkeypatch, metadata):
    path = tmp_path / "artifact.json"
    path.write_bytes(b"synthetic artifact")
    mark_metadata(monkeypatch, path, stat.S_IFLNK if metadata == "symlink" else
        stat.S_IFIFO if metadata == "fifo" else None, reparse=metadata == "reparse")
    original, opened = Path.open, []

    def observed(self, *args, **kwargs):
        if self == path:
            opened.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", observed)
    with pytest.raises(integrity.IntegrityError):
        integrity.file_sha256(path)
    assert opened == []


def test_hashing_checks_descriptor_identity_before_reading(tmp_path, monkeypatch):
    path, other = tmp_path / "pinned.json", tmp_path / "replacement.json"
    path.write_bytes(b"identical synthetic bytes")
    other.write_bytes(path.read_bytes())
    original, redirected = os.open, []

    def opened(selected, *args, **kwargs):
        if Path(selected) == path:
            redirected.append(selected)
            return original(other, *args, **kwargs)
        return original(selected, *args, **kwargs)

    monkeypatch.setattr(os, "open", opened)
    with pytest.raises(integrity.IntegrityError, match="changed|identity"):
        integrity.require_file(path, hashlib.sha256(path.read_bytes()).hexdigest(), "artifact")
    assert redirected


def test_hashing_unchanged_files_is_byte_exact_and_read_only(tmp_path):
    path = tmp_path / "artifact.json"
    payload = b"synthetic\r\nraw bytes\x00\xff\n"
    path.write_bytes(payload)
    before = path.stat()
    expected = hashlib.sha256(payload).hexdigest()
    assert integrity.file_sha256(path) == expected
    integrity.require_file(path, expected, "artifact")
    with pytest.raises(integrity.IntegrityError, match="changed"):
        integrity.require_file(path, "0" * 64, "artifact")
    assert path.read_bytes() == payload and path.stat().st_mtime_ns == before.st_mtime_ns


@pytest.mark.parametrize("metadata", ["symlink", "reparse"])
def test_slot_checks_directory_before_mkdir_or_lock(tmp_path, monkeypatch, metadata):
    parent = tmp_path / "private"
    parent.mkdir()
    directory = parent / "new/slots"
    mark_metadata(monkeypatch, parent, stat.S_IFLNK if metadata == "symlink" else None,
        reparse=metadata == "reparse")
    original, created, locked = Path.mkdir, [], []

    def mkdir(self, *args, **kwargs):
        if self == directory:
            created.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir)
    monkeypatch.setattr(slots, "_try_lock", lambda fh: locked.append(fh) or True)
    with pytest.raises(OSError, match="symlink|reparse|linked"):
        with slots.slot(directory, 1, 0):
            pytest.fail("A redirected slot directory must not be used")
    assert created == locked == []
    assert not (parent / "new").exists()


@pytest.mark.parametrize("metadata", ["symlink", "reparse", "fifo"])
def test_slot_checks_lock_metadata_before_opening_or_locking(tmp_path, monkeypatch, metadata):
    directory = tmp_path / "slots"
    directory.mkdir()
    path = directory / "slot-0.lock"
    path.write_bytes(b"preserve stable sidecar")
    mark_metadata(monkeypatch, path, stat.S_IFLNK if metadata == "symlink" else
        stat.S_IFIFO if metadata == "fifo" else None, reparse=metadata == "reparse")
    locked = []
    monkeypatch.setattr(slots, "_try_lock", lambda fh: locked.append(fh) or True)
    with pytest.raises(OSError, match="symlink|reparse|regular|linked"):
        with slots.slot(directory, 1, 0):
            pytest.fail("A linked or nonregular slot file must not be locked")
    assert locked == [] and path.read_bytes() == b"preserve stable sidecar"


def test_slot_rechecks_file_identity_before_acquisition(tmp_path, monkeypatch):
    directory = tmp_path / "slots"
    directory.mkdir()
    path, other = directory / "slot-0.lock", tmp_path / "other.lock"
    path.write_bytes(b"sidecar")
    other.write_bytes(b"unrelated sidecar")
    original, locked = os.open, []

    def opened(selected, *args, **kwargs):
        return original(other if Path(selected) == path else selected, *args, **kwargs)

    monkeypatch.setattr(os, "open", opened)
    monkeypatch.setattr(slots, "_try_lock", lambda fh: locked.append(fh) or True)
    with pytest.raises(OSError, match="changed|identity"):
        with slots.slot(directory, 1, 0):
            pytest.fail("An unrelated opened file cannot supply execution capacity")
    assert locked == []


def test_slot_path_replacement_after_lock_is_not_yielded(tmp_path, monkeypatch):
    directory = tmp_path / "slots"
    directory.mkdir()
    path, other = directory / "slot-0.lock", tmp_path / "other.lock"
    path.write_bytes(b"stable sidecar")
    other.write_bytes(b"different sidecar")
    original = Path.lstat
    replaced = False

    def metadata(self, *args, **kwargs):
        return original(other if self == path and replaced else self, *args, **kwargs)

    def locked(_):
        nonlocal replaced
        replaced = True
        return True

    monkeypatch.setattr(Path, "lstat", metadata)
    monkeypatch.setattr(slots, "_try_lock", locked)
    with pytest.raises(OSError, match="changed|identity"):
        with slots.slot(directory, 1, 0):
            pytest.fail("A replaced slot pathname must not authorize work")


def test_real_slot_capacity_timeout_and_stable_sidecars(tmp_path):
    directory = tmp_path / "slots"
    with slots.slot(directory, 2, 0) as first:
        assert first == 0
        with slots.slot(directory, 2, 0) as second:
            assert second == 1
            names = [directory / "slot-0.lock", directory / "slot-1.lock"]
            before = [path.stat() for path in names]
            waited = []
            with pytest.raises(slots.QueueTimeout):
                with slots.slot(directory, 2, 0, on_wait=lambda: waited.append(True), poll_s=0):
                    pytest.fail("A saturated shared namespace cannot grant a third slot")
            assert waited == [True]
        with slots.slot(directory, 2, 0) as successor:
            assert successor == 1
    assert all(os.path.samestat(info, path.stat()) for info, path in zip(before, names))
    with slots.slot(directory, 2, 0) as again:
        assert again == 0


@contextmanager
def junction(tmp_path):
    if os.name != "nt":
        pytest.skip("Native Windows junction control; POSIX control is separate")
    import _winapi

    if not hasattr(_winapi, "CreateJunction"):
        pytest.skip("Native junction helper not provided by this Python build")
    target, link = tmp_path / "outside", tmp_path / "junction"
    target.mkdir()
    _winapi.CreateJunction(str(target), str(link))
    try:
        assert link.lstat().st_file_attributes & 0x400
        yield target, link
    finally:
        link.rmdir()


@pytest.mark.parametrize("operation", ["pinned", "hash", "slot"])
def test_native_windows_junction_refusal_preserves_outside_bytes(tmp_path, operation):
    with junction(tmp_path) as (target, link):
        payload = target / "artifact.json"
        payload.write_bytes(b"synthetic outside bytes")
        before = {path.name: path.read_bytes() for path in target.iterdir()}
        with pytest.raises((OSError, integrity.IntegrityError), match="symlink|reparse|linked|regular|unsafe"):
            if operation == "pinned":
                integrity.require_file(link / payload.name, hashlib.sha256(payload.read_bytes()).hexdigest(), "artifact")
            elif operation == "hash":
                integrity.file_sha256(link / payload.name)
            else:
                with slots.slot(link / "new/slots", 1, 0):
                    pytest.fail("A junction cannot redirect the shared slot namespace")
        assert {path.name: path.read_bytes() for path in target.iterdir()} == before


@pytest.mark.skipif(os.name == "nt", reason="Native POSIX symlink controls; native Windows junctions run separately")
@pytest.mark.parametrize("operation", ["pinned", "slot"])
def test_native_posix_symlink_refused(tmp_path, operation):
    outside, link = tmp_path / "outside", tmp_path / "link"
    outside.mkdir()
    link.symlink_to(outside, target_is_directory=True)
    payload = outside / "artifact.json"
    payload.write_bytes(b"synthetic bytes")
    with pytest.raises((OSError, integrity.IntegrityError), match="symlink|linked|unsafe"):
        if operation == "pinned":
            integrity.require_file(link / payload.name, hashlib.sha256(payload.read_bytes()).hexdigest(), "artifact")
        else:
            with slots.slot(link / "slots", 1, 0):
                pytest.fail("A symbolic parent must not redirect execution capacity")