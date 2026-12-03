"""Tests for external SIGTERM/SIGKILL timeout handling (Issue #45)."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import pytest


def _pid_alive(pid: int) -> bool:
    """Return True if a process with the given PID still exists."""
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _wait_for_file(path: Path, timeout: float = 15.0) -> dict[str, int]:
    """Wait until a JSON file is written and return its parsed contents."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.stat().st_size > 0:
            try:
                data: dict[str, int] = json.loads(
                    path.read_text(encoding="utf-8")
                )
                return data
            except json.JSONDecodeError:
                pass
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for {path}")


def _wait_pid_dead(pid: int, timeout: float = 5.0) -> bool:
    """Wait up to timeout seconds for pid to terminate."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        time.sleep(0.1)
    return not _pid_alive(pid)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals required")
def test_sigterm_flushes_output_and_kills_sandbox_and_mcp(
    tmp_path: Path
) -> None:
    ready_file = tmp_path / "ready.json"
    flushed_file = tmp_path / "flushed.txt"

    driver = f"""
import json, time
from pathlib import Path
from src.agent_cli import install_sigterm_handler
from src.sandbox.loader import load_sandbox_config
from src.sandbox.parent.sandbox import Sandbox

install_sigterm_handler()
cfg = load_sandbox_config("configs/mbpp.json")
sb = Sandbox(cfg, mcp_server=["python", "mcp_tools_mbpp.py"])
try:
    with sb:
        child_pid = sb._child.pid
        Path({str(ready_file)!r}).write_text(
            json.dumps({{"child_pid": child_pid}}), encoding="utf-8"
        )
        time.sleep(60)
finally:
    Path({str(flushed_file)!r}).write_text("flushed", encoding="utf-8")
"""
    proc = subprocess.Popen(
        [sys.executable, "-c", driver],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        info = _wait_for_file(ready_file)
        child_pid = info["child_pid"]
        assert _pid_alive(child_pid)

        # Send SIGTERM to the process group, just like moulinette run-agent
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            exit_code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
            pytest.fail("Process did not exit gracefully on SIGTERM")

        assert exit_code == 128 + signal.SIGTERM
        assert flushed_file.read_text(encoding="utf-8") == "flushed"
        assert _wait_pid_dead(child_pid), "Sandbox child orphaned"
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals required")
def test_sigterm_during_busy_sandbox_leaves_no_orphan(tmp_path: Path) -> None:
    ready_file = tmp_path / "ready_busy.json"
    flushed_file = tmp_path / "flushed_busy.txt"

    driver = f"""
import json
from pathlib import Path
from src.agent_cli import install_sigterm_handler
from src.sandbox.models import SandboxConfig
from src.sandbox.parent.sandbox import Sandbox

install_sigterm_handler()
cfg = SandboxConfig(max_execution_time_seconds=30)
sb = Sandbox(cfg)
try:
    with sb:
        child_pid = sb._child.pid
        Path({str(ready_file)!r}).write_text(
            json.dumps({{"child_pid": child_pid}}), encoding="utf-8"
        )
        sb.execute("while True:\\n    pass")
finally:
    Path({str(flushed_file)!r}).write_text("flushed", encoding="utf-8")
"""
    proc = subprocess.Popen(
        [sys.executable, "-c", driver],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        info = _wait_for_file(ready_file)
        child_pid = info["child_pid"]
        time.sleep(0.3)
        assert _pid_alive(child_pid)

        os.killpg(proc.pid, signal.SIGTERM)
        try:
            exit_code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
            pytest.fail("Busy sandbox did not exit gracefully on SIGTERM")

        assert exit_code == 128 + signal.SIGTERM
        assert flushed_file.read_text(encoding="utf-8") == "flushed"
        assert _wait_pid_dead(child_pid), "Busy sandbox child orphaned"
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
