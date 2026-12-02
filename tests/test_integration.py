"""End-to-end integration test suite (Issue #53).

Covers:
1. MBPP agent loop (mocked LLM + real Sandbox + stdio MCP server).
2. SWE-bench agent loop (mocked LLM + real Sandbox + stdio MCP + git repo).
3. All three supported output formats (Python, JSON, XML) in the agent loop.
4. Streamable HTTP MCP transport with a live FastMCP server.
5. Simulated 429 RateLimitError API key rotation in LLM_Manager.
"""

from pathlib import Path
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import openai
import pytest

from src.llm.base_llm import LLM_Manager
from src.llm.data_class import SolutionOutput, StepMetrics
from src.sandbox.loader import load_sandbox_config
from src.sandbox.models import SandboxConfig
from src.sandbox.parent.sandbox import Sandbox


def _make_manager(
    monkeypatch: pytest.MonkeyPatch,
    benchmark: str = "mbpp",
    keys: str = "test-key-1",
) -> LLM_Manager:
    """Create an LLM_Manager with dummy API key(s) and no .env side effects."""
    monkeypatch.setenv("GROQ_API_KEY", keys)
    so_out = SolutionOutput(
        task_id="integration-53",
        benchmark=benchmark,
        success=False,
        solution="",
        iterations=0,
        total_requests=0,
        total_input_tokens=0,
        total_output_tokens=0,
        total_time_seconds=0.0,
    )
    with patch("src.llm.base_llm.load_dotenv"):
        return LLM_Manager(
            name="test-model",
            base_url="https://api.groq.com/openai/v1",
            solution_out=so_out,
            pr_sys="system prompt",
            pr_us="user prompt",
        )


def _mock_generate(mgr: LLM_Manager, replies: list[str]) -> Any:
    """Return a fake generate_response yielding scripted replies."""
    iterator = iter(replies)

    def _fake(_context: str, _bench: list[int]) -> str:
        try:
            raw = next(iterator)
        except StopIteration:
            raise KeyError("no more replies")
        mgr.list_step.append(
            StepMetrics(
                step=mgr.step,
                input_tokens=120,
                output_tokens=30,
                request_time_ms=1.0,
                api_url=mgr.base_url,
                model_name=mgr.name,
                llm_output=raw,
                retries=mgr.retries,
            )
        )
        mgr.step += 1
        return raw

    return _fake


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise TimeoutError(f"Server on port {port} did not start in {timeout}s")


# ---------------------------------------------------------------------------
# 1. MBPP end-to-end loop (stdio MCP + real Sandbox)
# ---------------------------------------------------------------------------

def test_mbpp_end_to_end_stdio_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mgr = _make_manager(monkeypatch, benchmark="mbpp")
    code = "def double(n):\n    return n * 2"
    replies = [
        (
            "```python\n"
            f"res = run_tests({code!r}, "
            "['assert double(3) == 6', 'assert double(0) == 0'])\n"
            "print(res)\n"
            "```<end_code>"
        ),
        f"```python\nfinal_answer({code!r})\n```<end_code>",
    ]
    monkeypatch.setattr(mgr, "generate_response", _mock_generate(mgr, replies))

    cfg = load_sandbox_config("configs/mbpp.json")
    with Sandbox(
        config=cfg,
        mcp_server=[sys.executable, "mcp_tools_mbpp.py"],
    ) as sb:
        mgr.agent_loop([10, 50_000, 5_000, 60_000], sb.execute)

    assert mgr.so_out.success is True
    assert mgr.so_out.iterations == 2
    assert mgr.so_out.solution == code
    assert '"success": true' in mgr.list_step[0].sandbox_output.lower()


# ---------------------------------------------------------------------------
# 2. SWE-bench end-to-end loop (stdio MCP + real Sandbox + temp git repo)
# ---------------------------------------------------------------------------

def test_swebench_end_to_end_stdio_loop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subprocess.run(
        ["git", "init"], cwd=tmp_path, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    buggy = tmp_path / "buggy.py"
    buggy.write_text("def inc(x):\n    return x - 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "buggy.py"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=tmp_path, check=True, capture_output=True,
    )

    monkeypatch.setenv("TESTBED_PATH", str(tmp_path))
    monkeypatch.delenv("DOCKER_CONTAINER_ID", raising=False)

    mgr = _make_manager(monkeypatch, benchmark="swebench")
    replies = [
        (
            "```python\n"
            "print(read_file('/testbed/buggy.py', 1, 10))\n"
            "```<end_code>"
        ),
        (
            "```python\n"
            "print(edit_file('/testbed/buggy.py', "
            "'return x - 1', 'return x + 1'))\n"
            "```<end_code>"
        ),
        "```python\nfinal_answer(get_patch())\n```<end_code>",
    ]
    monkeypatch.setattr(mgr, "generate_response", _mock_generate(mgr, replies))

    cfg = load_sandbox_config("configs/swebench.json")
    with Sandbox(
        config=cfg,
        mcp_server=[sys.executable, "mcp_tools_swebench.py"],
    ) as sb:
        mgr.agent_loop([10, 50_000, 5_000, 60_000], sb.execute)

    assert mgr.so_out.success is True
    assert mgr.so_out.iterations == 3
    assert mgr.so_out.solution.lstrip().startswith("diff --git")
    assert "+    return x + 1" in mgr.so_out.solution


# ---------------------------------------------------------------------------
# 3. All supported output formats (Python, JSON, XML) in the agent loop
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw_reply", [
    "```python\nfinal_answer('ok-fmt')\n```<end_code>",
    (
        "<tool_call>\n"
        '{"name": "final_answer", "arguments": {"answer": "ok-fmt"}}\n'
        "</tool_call>"
    ),
    (
        '<invoke name="final_answer">\n'
        '<parameter name="answer">ok-fmt</parameter>\n'
        "</invoke>"
    ),
])
def test_supported_output_formats_in_agent_loop(
    raw_reply: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mgr = _make_manager(monkeypatch, benchmark="mbpp")
    monkeypatch.setattr(
        mgr, "generate_response", _mock_generate(mgr, [raw_reply])
    )
    with Sandbox(SandboxConfig()) as sb:
        mgr.agent_loop([5, 50_000, 5_000, 60_000], sb.execute)

    assert mgr.so_out.success is True
    assert mgr.so_out.solution == "ok-fmt"
    assert mgr.so_out.iterations == 1


# ---------------------------------------------------------------------------
# 4. Streamable HTTP MCP transport
# ---------------------------------------------------------------------------

def test_streamable_http_mcp_transport() -> None:
    port = _find_free_port()
    server_script = (
        "from mcp.server.fastmcp import FastMCP; "
        "from src.mcp_server.tools import exec_tools_mbpp; "
        f"m = FastMCP('HTTP Test', host='127.0.0.1', port={port}, "
        "log_level='WARNING'); "
        "exec_tools_mbpp.register(m); "
        "m.run(transport='streamable-http')"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", server_script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        cfg = load_sandbox_config("configs/mbpp.json")
        with Sandbox(
            config=cfg,
            mcp_server=f"http://127.0.0.1:{port}/mcp",
        ) as sb:
            res = sb.execute(
                "out = run_tests('def f(x): return x + 1', "
                "['assert f(2) == 3'])\n"
                "print(out)"
            )
        assert res.stdout
        assert '"success": true' in res.stdout.lower()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


# ---------------------------------------------------------------------------
# 5. Simulated 429 RateLimitError API key rotation
# ---------------------------------------------------------------------------

def test_rate_limit_rotates_to_next_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clients_created: list[str] = []

    def fake_openai_ctor(*_args: Any, **kwargs: Any) -> MagicMock:
        api_key = kwargs["api_key"]
        clients_created.append(api_key)
        client = MagicMock()

        def fake_create(**_create_kwargs: Any) -> Any:
            if api_key == "key-1":
                req = httpx.Request("POST", "https://api.groq.com/openai/v1")
                resp: Any = httpx.Response(429, request=req)
                raise openai.RateLimitError(
                    "rate limit exceeded", response=resp, body=None
                )
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=(
                                "```python\n"
                                "final_answer('rotated-ok')\n"
                                "```<end_code>"
                            )
                        )
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=80, completion_tokens=15),
            )

        client.chat.completions.create.side_effect = fake_create
        return client

    monkeypatch.setattr("src.llm.base_llm.OpenAI", fake_openai_ctor)
    monkeypatch.setattr("src.llm.base_llm.time.sleep", lambda _s: None)

    mgr = _make_manager(monkeypatch, benchmark="mbpp", keys="key-1,key-2")
    with Sandbox(SandboxConfig()) as sb:
        mgr.agent_loop([5, 50_000, 5_000, 60_000], sb.execute)

    assert "key-1" in clients_created
    assert "key-2" in clients_created
    assert mgr.retries == 1
    assert mgr.so_out.success is True
    assert mgr.so_out.solution == "rotated-ok"
    assert mgr.so_out.total_requests == 2
    assert mgr.so_out.total_input_tokens == 80
    assert mgr.so_out.total_output_tokens == 15
