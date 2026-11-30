"""Real owned Windows helper-process cleanup, not sandbox or numerical evidence.

Each test owns a benign Python parent/child and retains native handles before
cleanup. Handles, not a possibly reused PID lookup, establish child termination.
No runtime/image/configuration/key or scientific worker is touched.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

import pytest
from discovery_thermal.thermal import runner

pytestmark = pytest.mark.skipif(os.name != "nt", reason="native Windows process handles required")


def _api():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel


def _owned_pair():
    child = "import threading; threading.Event().wait(120)"
    program = ("import subprocess,sys,json; p=subprocess.Popen([sys.executable,'-X','utf8','-B','-c',"
               + repr(child) + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
               "print(json.dumps({'child_pid':p.pid}),flush=True);sys.stdin.buffer.read()")
    parent = subprocess.Popen([sys.executable, "-X", "utf8", "-B", "-c", program],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            line = pool.submit(parent.stdout.readline).result(timeout=30)
        pid = json.loads(line)["child_pid"]
        kernel = _api()
        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE.
        handle = kernel.OpenProcess(0x00100000 | 0x1000 | 0x0001, False, pid)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        assert kernel.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT: live child.
        return parent, kernel, handle
    except Exception:
        subprocess.run(["taskkill", "/PID", str(parent.pid), "/T", "/F"],
                       capture_output=True, timeout=30, check=False)
        parent.wait(timeout=30)
        raise


def _cleanup(parent, kernel, child_handle):
    # Terminate only the retained native handle belonging to this test's child.
    if kernel.WaitForSingleObject(child_handle, 0) == 258:
        assert kernel.TerminateProcess(child_handle, 1)
    assert kernel.WaitForSingleObject(child_handle, 30000) == 0
    kernel.CloseHandle(child_handle)
    if parent.poll() is None:
        parent.kill()
    parent.wait(timeout=30)
    parent.stdin.close()
    parent.stdout.close()


def test_owned_windows_tree_termination_stops_real_helper():
    parent, kernel, handle = _owned_pair()
    calls, errors = [], []

    def command(stage, argv):
        calls.append((stage, argv))
        result = subprocess.run(argv, capture_output=True, timeout=30, check=False)
        assert result.returncode == 0
        return result

    try:
        assert runner._terminate_process_tree(parent, command, errors) is True
        parent.wait(timeout=30)
        assert kernel.WaitForSingleObject(handle, 30000) == 0
        assert len(calls) == 1 and calls[0][0] == "process-tree"
        assert errors == []
    finally:
        _cleanup(parent, kernel, handle)


def test_exited_windows_parent_does_not_hide_real_surviving_helper():
    parent, kernel, handle = _owned_pair()
    errors = []

    def forbidden(*args, **kwargs):
        pytest.fail("Never pass an exited parent's reusable PID to taskkill")

    try:
        parent.kill()  # Deliberately leave the owned helper alive as a negative control.
        parent.wait(timeout=30)
        assert kernel.WaitForSingleObject(handle, 0) == 258
        assert runner._terminate_process_tree(parent, forbidden, errors) is False
        assert errors == [{"stage": "process-tree", "error": "parent-exited-before-tree-confirmation"}]
        assert kernel.WaitForSingleObject(handle, 0) == 258
    finally:
        _cleanup(parent, kernel, handle)