"""Real disposable OS-process integrity controls, never thermal sandbox evidence.

No numerical worker, engine, image, operator configuration or active journal is
used. Each child receives an explicit private key/store/lock destination. Event
and pipe handshakes coordinate tests without timer-based status polling.
"""

from __future__ import annotations

import multiprocessing
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from discovery_thermal.core import integrity
from discovery_thermal.core.locking import file_lock
from discovery_thermal.core.slots import slot


def _append_child(base, key, barrier, connection, count):
    os.environ["DISCOVERY_THERMAL_KEY_FILE"] = key
    try:
        barrier.wait(timeout=45)
        for index in range(count):
            integrity.append(Path(base), "process-control", pid=os.getpid(), index=index)
        connection.send({"ok": True})
    except Exception as exc:
        connection.send({"ok": False, "error": type(exc).__name__})
    finally:
        connection.close()


def _lock_child(path, shared, acquired, release, connection, crash=False, use_slot=False, attempting=None):
    try:
        context = slot(Path(path), 1, 2, poll_s=0.01) if use_slot else file_lock(Path(path), shared=shared)
        if attempting is not None:
            attempting.set()
        with context:
            acquired.set()
            if not release.wait(timeout=45):
                raise TimeoutError("test-only release handshake expired")
            if crash:
                os._exit(23)
        connection.send({"ok": True})
    except Exception as exc:
        connection.send({"ok": False, "error": type(exc).__name__})
    finally:
        connection.close()


def _finish(processes, connections, *, expected=0):
    try:
        results = []
        for process, connection in zip(processes, connections, strict=True):
            assert connection.poll(60), "owned integrity child did not return a result"
            results.append(connection.recv())
            process.join(timeout=15)
            assert process.exitcode == expected
        assert all(result == {"ok": True} for result in results), results
    finally:
        for process in processes:
            if process.is_alive():
                process.kill()
                process.join(timeout=15)
        for connection in connections:
            connection.close()


@pytest.fixture
def private_key(tmp_path, monkeypatch):
    key = tmp_path.resolve() / "keys/journal.key"
    monkeypatch.setenv("DISCOVERY_THERMAL_KEY_FILE", str(key))
    return key


@pytest.mark.parametrize("separate_runs", [False, True], ids=["same-journal", "first-key-race"])
def test_concurrent_process_appends_and_initial_key_are_consistent(tmp_path, private_key, separate_runs):
    ctx = multiprocessing.get_context("spawn")
    count, workers = 6, 4
    runs = [tmp_path.resolve() / f"run-{i if separate_runs else 0}" for i in range(workers)]
    for path in set(runs):
        path.mkdir()
    barrier = ctx.Barrier(workers)
    processes, connections = [], []
    try:
        for path in runs:
            parent, child = ctx.Pipe(duplex=False)
            process = ctx.Process(target=_append_child,
                                  args=(str(path), str(private_key), barrier, child, count))
            process.start()
            child.close()
            processes.append(process)
            connections.append(parent)
        _finish(processes, connections)
    finally:
        for process in processes:
            if process.is_alive():
                process.kill()
                process.join(timeout=15)
    key_ids = set()
    total = 0
    for path in set(runs):
        records = integrity.verify_journal(path)
        expected = count if separate_runs else workers * count
        assert len(records) == expected
        assert [r["seq"] for r in records] == list(range(expected))
        assert len({(r["pid"], r["index"]) for r in records}) == expected
        key_ids.update(r["key_id"] for r in records)
        total += len(records)
        assert (path / "journal.lock").is_file()
    assert total == workers * count and len(key_ids) == 1
    assert private_key.stat().st_size == 32
    assert private_key.with_name("journal.key.lock").is_file()


def test_concurrent_threads_append_one_complete_chain(tmp_path, private_key):
    path = tmp_path / "run"
    path.mkdir()

    def append(index):
        return integrity.append(path, "thread-control", index=index)["seq"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        sequences = list(pool.map(append, range(32)))
    assert sorted(sequences) == list(range(32))
    records = integrity.verify_journal(path)
    assert len(records) == 32 and {r["index"] for r in records} == set(range(32))


def test_shared_locks_overlap_but_exclude_a_writer(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    lock = tmp_path / "cooperative.lock"
    releases = [ctx.Event(), ctx.Event(), ctx.Event()]
    acquired = [ctx.Event(), ctx.Event(), ctx.Event()]
    attempting = ctx.Event()
    processes, connections = [], []
    try:
        for index in range(3):
            parent, child = ctx.Pipe(duplex=False)
            process = ctx.Process(target=_lock_child, args=(
                str(lock), index < 2, acquired[index], releases[index], child,
                False, False, attempting if index == 2 else None))
            process.start()
            child.close()
            processes.append(process)
            connections.append(parent)
            if index < 2:
                assert acquired[index].wait(timeout=45), "readers must coexist across processes"
        assert attempting.wait(timeout=45), "writer must reach its lock attempt before exclusion is tested"
        assert not acquired[2].wait(timeout=0.25)
        releases[0].set()
        processes[0].join(timeout=15)
        assert processes[0].exitcode == 0
        assert not acquired[2].wait(timeout=0.25), "one remaining reader must exclude the writer"
        releases[1].set()
        assert acquired[2].wait(timeout=45)
        releases[2].set()
        _finish(processes, connections)
        assert lock.is_file(), "lock pathname must remain stable after release"
    finally:
        for release in releases:
            release.set()
        for process in processes:
            if process.is_alive():
                process.kill()
                process.join(timeout=15)
        for connection in connections:
            connection.close()


@pytest.mark.parametrize("use_slot", [False, True], ids=["journal-lock", "solve-slot"])
def test_process_death_releases_owned_lock_without_removing_sidecar(tmp_path, use_slot):
    ctx = multiprocessing.get_context("spawn")
    path = tmp_path / ("slots" if use_slot else "journal.lock")
    acquired, release = ctx.Event(), ctx.Event()
    parent, child = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_lock_child,
                          args=(str(path), False, acquired, release, child, True, use_slot))
    processes = [process]
    connections = [parent]
    try:
        process.start()
        child.close()
        assert acquired.wait(timeout=45)
        sidecar = path / "slot-0.lock" if use_slot else path
        before = sidecar.stat()
        release.set()
        process.join(timeout=15)
        assert process.exitcode == 23
        acquired2, release2 = ctx.Event(), ctx.Event()
        parent2, child2 = ctx.Pipe(duplex=False)
        successor = ctx.Process(target=_lock_child, args=(
            str(path), False, acquired2, release2, child2, False, use_slot))
        successor.start()
        child2.close()
        processes.append(successor)
        connections.append(parent2)
        try:
            assert acquired2.wait(timeout=45), "OS must release a crashed owner's lock"
        finally:
            release2.set()
        _finish([successor], [parent2])
        assert os.path.samestat(before, sidecar.stat()), "do not replace or unlink persistent locks"
    finally:
        release.set()
        for owned in processes:
            if owned.pid is not None and owned.is_alive():
                owned.kill()
                owned.join(timeout=15)
        for connection in connections:
            connection.close()