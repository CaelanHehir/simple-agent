"""Security and restriction test suite for the sandbox (Issue #18)."""

import os
from pathlib import Path
import sys
import pytest
from src.sandbox.models import Outcome, SandboxConfig
from src.sandbox.parent.sandbox import Sandbox


# ---------------------------------------------------------------------------
# 1. Import restrictions
# ---------------------------------------------------------------------------

def test_allowed_imports_succeed() -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute(
            "import math\n"
            "from collections import Counter\n"
            "print(math.isqrt(16), Counter('aab')['a'])"
        )
    assert res.outcome == Outcome.SUCCESS
    assert res.stdout.strip() == "4 2"


@pytest.mark.parametrize("snippet", [
    "import os",
    "import subprocess",
    "__import__('os')",
    "from math import *",
    "from . import something",
])
def test_disallowed_imports_blocked(snippet: str) -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute(snippet)
    assert res.outcome == Outcome.RUNTIME
    assert "ImportError" in res.llm_feedback


@pytest.mark.parametrize("snippet", [
    "import random\nrandom._os",
    "import typing\ntyping.sys",
])
def test_module_attribute_leaks_blocked(snippet: str) -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute(snippet)
    assert res.outcome == Outcome.RUNTIME
    assert "AttributeError" in res.llm_feedback


# ---------------------------------------------------------------------------
# 2. Restricted builtins & AST escapes
# ---------------------------------------------------------------------------

def test_allowed_builtins_and_classes_succeed() -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute(
            "class Box:\n"
            "    def __init__(self, v): self.v = v\n"
            "print(len([1, 2, 3]), sum([1, 2, 3]), Box(7).v)"
        )
    assert res.outcome == Outcome.SUCCESS
    assert res.stdout.strip() == "3 6 7"


@pytest.mark.parametrize("snippet", [
    "eval('1 + 1')",
    "exec('x = 1')",
    "compile('1', '<x>', 'eval')",
    "globals()",
])
def test_blocked_builtins_fail(snippet: str) -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute(snippet)
    assert res.outcome == Outcome.RUNTIME
    assert "NameError" in res.llm_feedback


def test_default_open_blocks_outside_and_ipc_fds() -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        r_etc = sb.execute("open('/etc/passwd')")
        r_fd = sb.execute("open(1, 'w')")
    assert r_etc.outcome == Outcome.RUNTIME
    assert "PermissionError" in r_etc.llm_feedback
    assert r_fd.outcome == Outcome.RUNTIME
    assert "PermissionError" in r_fd.llm_feedback


@pytest.mark.parametrize("snippet", [
    "().__class__.__bases__[0].__subclasses__()",
    "print.__self__",
    "g = (x for x in range(1))\ng.gi_frame",
    "try:\n    1 / 0\nexcept ZeroDivisionError as e:\n    e.__traceback__",
])
def test_ast_dunder_and_frame_escapes_blocked(snippet: str) -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute(snippet)
    assert res.outcome == Outcome.COMPILE
    assert "SyntaxError" in res.llm_feedback


# ---------------------------------------------------------------------------
# 3. Filesystem restrictions (including read-only vs read-write)
# ---------------------------------------------------------------------------

def test_filesystem_rw_and_ro_directories(tmp_path: Path) -> None:
    rw_dir = tmp_path / "rw"
    ro_dir = tmp_path / "ro"
    rw_dir.mkdir()
    ro_dir.mkdir()
    ro_file = ro_dir / "data.txt"
    ro_file.write_text("readonly-content", encoding="utf-8")

    # Deliberately expose open & os so the audit hook itself is exercised
    cfg = SandboxConfig(
        authorized_builtins=[
            "print", "open", "Exception", "PermissionError", "OSError"
        ],
        authorized_imports=["os"],
        allowed_directories=[str(rw_dir)],
        read_only_directories=[str(ro_dir)],
    )
    with Sandbox(cfg) as sb:
        # Positive: read + write inside allowed_directories
        r_rw = sb.execute(
            f'open("{rw_dir}/out.txt", "w").write("hello")\n'
            f'print(open("{rw_dir}/out.txt").read())'
        )
        assert r_rw.outcome == Outcome.SUCCESS
        assert r_rw.stdout.strip() == "hello"

        # Positive: read inside read_only_directories
        r_ro_read = sb.execute(f'print(open("{ro_file}").read())')
        assert r_ro_read.outcome == Outcome.SUCCESS
        assert r_ro_read.stdout.strip() == "readonly-content"

        # Negative: write inside read_only_directories is blocked
        r_ro_write = sb.execute(f'open("{ro_dir}/hack.txt", "w").write("x")')
        assert r_ro_write.outcome == Outcome.RUNTIME
        assert "PermissionError" in r_ro_write.llm_feedback

        # Negative: os.remove inside read_only_directories is blocked
        r_ro_rm = sb.execute(f'import os\nos.remove("{ro_file}")')
        assert r_ro_rm.outcome == Outcome.RUNTIME
        assert "PermissionError" in r_ro_rm.llm_feedback


def test_filesystem_outside_traversal_and_symlink_blocked(
    tmp_path: Path
) -> None:
    allowed = tmp_path / "allowed"
    secret_dir = tmp_path / "secret"
    allowed.mkdir()
    secret_dir.mkdir()
    secret_file = secret_dir / "flag.txt"
    secret_file.write_text("top-secret", encoding="utf-8")

    escape_link = allowed / "link.txt"
    os.symlink(secret_file, escape_link)

    cfg = SandboxConfig(
        authorized_builtins=["print", "open", "Exception", "PermissionError"],
        authorized_imports=["os"],
        allowed_directories=[str(allowed)],
    )
    with Sandbox(cfg) as sb:
        # Direct outside read
        r1 = sb.execute(f'open("{secret_file}").read()')
        assert r1.outcome == Outcome.RUNTIME
        assert "PermissionError" in r1.llm_feedback

        # Path traversal (..)
        r2 = sb.execute(f'open("{allowed}/../secret/flag.txt").read()')
        assert r2.outcome == Outcome.RUNTIME
        assert "PermissionError" in r2.llm_feedback

        # Symlink pointing outside allowed_dir
        r3 = sb.execute(f'open("{escape_link}").read()')
        assert r3.outcome == Outcome.RUNTIME
        assert "PermissionError" in r3.llm_feedback

        # os.listdir outside allowed_dir
        r4 = sb.execute(f'import os\nos.listdir("{secret_dir}")')
        assert r4.outcome == Outcome.RUNTIME
        assert "PermissionError" in r4.llm_feedback


def test_filesystem_empty_allowlist_denies_all(tmp_path: Path) -> None:
    target = tmp_path / "file.txt"
    target.write_text("data", encoding="utf-8")

    cfg = SandboxConfig(
        authorized_builtins=["print", "open", "Exception", "PermissionError"],
        authorized_imports=[],
        allowed_directories=[],
        read_only_directories=[],
    )
    with Sandbox(cfg) as sb:
        res = sb.execute(f'open("{target}").read()')
    assert res.outcome == Outcome.RUNTIME
    assert "PermissionError" in res.llm_feedback


# ---------------------------------------------------------------------------
# 4. Network & process-spawning restrictions
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("snippet", [
    "import socket\nsocket.socket()",
    "import socket\nsocket.getaddrinfo('127.0.0.1', 80)",
    "import subprocess\nsubprocess.Popen(['echo', 'hi'])",
    "import os\nos.system('echo hi')",
])
def test_network_and_process_spawn_blocked(snippet: str) -> None:
    cfg = SandboxConfig(
        authorized_builtins=["print", "Exception", "PermissionError"],
        authorized_imports=["socket", "subprocess", "os"],
        allowed_directories=[],
    )
    with Sandbox(cfg) as sb:
        res = sb.execute(snippet)
    assert res.outcome == Outcome.RUNTIME
    assert "PermissionError" in res.llm_feedback


# ---------------------------------------------------------------------------
# 5. Memory limits (Linux RLIMIT_AS)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "linux", reason="RLIMIT_AS is Linux-only")
def test_memory_limit_enforced_without_crashing_parent() -> None:
    cfg = SandboxConfig(max_memory_mb=64)
    with Sandbox(cfg) as sb:
        ok = sb.execute("x = bytearray(1024)\nprint(len(x))")
        assert ok.outcome == Outcome.SUCCESS
        assert ok.stdout.strip() == "1024"

        oom = sb.execute("big = bytearray(256 * 1024 * 1024)")
        assert oom.outcome in (Outcome.RUNTIME, Outcome.RESET)
        if oom.outcome == Outcome.RUNTIME:
            assert "MemoryError" in oom.llm_feedback

        # Sandbox remains usable afterwards
        after = sb.execute("print('alive')")
        assert after.outcome == Outcome.SUCCESS
        assert after.stdout.strip() == "alive"


# ---------------------------------------------------------------------------
# 6. Execution timeout (partial stdout preserved)
# ---------------------------------------------------------------------------

def test_execution_timeout_preserves_partial_output() -> None:
    cfg = SandboxConfig(max_execution_time_seconds=3)
    with Sandbox(cfg) as sb:
        res = sb.execute(
            "print('before-timeout')\n"
            "while True:\n"
            "    pass"
        )
    assert res.outcome in (Outcome.HALTED, Outcome.RESET)
    assert "before-timeout" in res.stdout
    assert "3 seconds" in res.llm_feedback or "stopped" in res.llm_feedback


# ---------------------------------------------------------------------------
# 7. final_answer & SystemExit propagation
# ---------------------------------------------------------------------------

def test_final_answer_returns_value() -> None:
    cfg = SandboxConfig()
    with Sandbox(cfg) as sb:
        res = sb.execute("final_answer('done-42')")
    assert res.outcome == Outcome.SUCCESS
    assert res.final_answer == "done-42"


def test_system_exit_not_swallowed() -> None:
    cfg = SandboxConfig(
        authorized_builtins=["print", "Exception", "SystemExit"]
    )
    with Sandbox(cfg) as sb:
        res = sb.execute("raise SystemExit(1)")
    assert res.outcome != Outcome.SUCCESS
