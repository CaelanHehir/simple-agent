"""Error-feedback test suite for LLM observations (Issue #51).

Covers all five required feedback paths:
1. No valid code block found (UnparsedOutput -> explicit format error).
2. Malformed code block interpreted anyway with an explanation note.
3. edit_file introducing syntax or lint errors (with atomic rollback).
4. Truncated tool output marker (@truncate_output and context truncation).
5. Execution timeout preserving partial output in LLM feedback.
"""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from src.constants import MAX_FUNCTION_OUTPUT_LENGTH
from src.errors import McpToolError
from src.llm.formatting import CodeOutput, UnparsedOutput, format_python
from src.llm.formatting import multi_formatter
from src.llm.base_llm import LLM_Manager
from src.llm.data_class import SolutionOutput, StepMetrics
from src.mcp_server.tools.file_tools import edit_file, read_file
from src.mcp_server.tools.helpers import truncate_output
from src.sandbox.models import ExecutionResult, Outcome, SandboxConfig
from src.sandbox.parent.sandbox import Sandbox


def _make_manager(
    monkeypatch: pytest.MonkeyPatch,
    benchmark: str = "mbpp",
) -> LLM_Manager:
    """Create an LLM_Manager with a dummy API key and no network calls."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key-1")
    so_out = SolutionOutput(
        task_id="test-51",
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
    """Return a fake generate_response that records StepMetrics per reply."""
    iterator = iter(replies)

    def _fake(_context: str, _bench: list[int]) -> str:
        try:
            raw = next(iterator)
        except StopIteration:
            raise KeyError("no more replies")
        mgr.list_step.append(
            StepMetrics(
                step=mgr.step,
                input_tokens=100,
                output_tokens=20,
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


# ---------------------------------------------------------------------------
# 1. No valid code block found
# ---------------------------------------------------------------------------

def test_unparsed_output_returns_explicit_feedback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parsed = multi_formatter("I think we should check the file first.")
    assert isinstance(parsed, UnparsedOutput)
    assert not parsed.interpreted
    assert parsed.malformed_input

    mgr = _make_manager(monkeypatch)
    replies = [
        "I am just thinking aloud without any code block.",
        "```python\nfinal_answer('recovered')\n```<end_code>",
    ]
    sandbox_calls: list[str] = []

    def fake_sandbox(code: str) -> ExecutionResult:
        sandbox_calls.append(code)
        return ExecutionResult(
            outcome=Outcome.SUCCESS,
            final_answer="recovered",
        )

    monkeypatch.setattr(mgr, "generate_response", _mock_generate(mgr, replies))
    mgr.agent_loop([10, 50_000, 5_000, 60_000], fake_sandbox)

    assert len(sandbox_calls) == 1
    assert mgr.so_out.success is True
    assert mgr.so_out.solution == "recovered"
    step1_feedback = mgr.list_step[0].sandbox_output
    assert "No valid code block was found" in step1_feedback
    assert "```python" in step1_feedback
    assert "No valid code block was found" in mgr.history[1]["content"]


# ---------------------------------------------------------------------------
# 2. Malformed code block interpreted anyway with explanation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected_code", [
    (
        "```python\nprint('unclosed')",
        "print('unclosed')",
    ),
    (
        "```python\nThought: check\nCode:\n"
        "```python\nprint('nested')\n```<end_code>",
        "print('nested')",
    ),
])
def test_malformed_python_block_parsed_and_flagged(
    raw: str,
    expected_code: str,
) -> None:
    res = format_python(raw)
    assert isinstance(res, CodeOutput)
    assert res.interpreted is True
    assert res.malformed_input is True
    assert str(res) == expected_code


def test_malformed_block_executed_with_explanation_in_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mgr = _make_manager(monkeypatch)
    replies = [
        "```python\nprint('ran-anyway')",
        "```python\nfinal_answer('done')\n```<end_code>",
    ]
    executed: list[str] = []

    def fake_sandbox(code: str) -> ExecutionResult:
        executed.append(code)
        if "final_answer" in code:
            return ExecutionResult(
                outcome=Outcome.SUCCESS,
                final_answer="done",
            )
        return ExecutionResult(
            outcome=Outcome.SUCCESS,
            stdout="ran-anyway\n",
        )

    monkeypatch.setattr(mgr, "generate_response", _mock_generate(mgr, replies))
    mgr.agent_loop([10, 50_000, 5_000, 60_000], fake_sandbox)

    assert executed[0] == "print('ran-anyway')"
    assert mgr.so_out.success is True
    step1_obs = mgr.list_step[0].sandbox_output
    assert "ran-anyway" in step1_obs
    assert "malformed" in step1_obs
    assert "interpreted anyway" in step1_obs
    assert "malformed" in mgr.history[1]["content"]


# ---------------------------------------------------------------------------
# 3. edit_file introducing syntax or lint errors
# ---------------------------------------------------------------------------

def test_edit_file_rejects_syntax_error_and_preserves_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TESTBED_PATH", str(tmp_path))
    target = tmp_path / "sample.py"
    original = "def add(a, b):\n    return a + b\n"
    target.write_text(original, encoding="utf-8")

    with pytest.raises(McpToolError) as exc_info:
        edit_file(
            "/testbed/sample.py",
            "def add(a, b):",
            "def add(a, b:",
        )

    msg = str(exc_info.value)
    assert "line 1" in msg
    assert "^" in msg
    assert target.read_text(encoding="utf-8") == original


def test_edit_file_rejects_new_lint_error_and_preserves_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TESTBED_PATH", str(tmp_path))
    target = tmp_path / "clean.py"
    original = "def greet():\n    return 'hi'\n"
    target.write_text(original, encoding="utf-8")

    with pytest.raises(McpToolError) as exc_info:
        edit_file(
            "/testbed/clean.py",
            "def greet():",
            "import os\n\n\ndef greet():",
        )

    msg = str(exc_info.value)
    assert "Edit introduced lint errors:" in msg
    assert "F401" in msg
    assert target.read_text(encoding="utf-8") == original


def test_edit_file_reports_missing_and_duplicate_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TESTBED_PATH", str(tmp_path))
    target = tmp_path / "dup.py"
    target.write_text("x = 1\nx = 1\n", encoding="utf-8")

    with pytest.raises(McpToolError, match="Could not find"):
        edit_file("/testbed/dup.py", "y = 2", "y = 3")

    with pytest.raises(McpToolError, match="Found 2 occurrences"):
        edit_file("/testbed/dup.py", "x = 1", "x = 2")


# ---------------------------------------------------------------------------
# 4. Truncated tool output marker
# ---------------------------------------------------------------------------

def test_truncate_output_decorator_adds_marker() -> None:
    @truncate_output
    def big_tool() -> str:
        return "A" * (MAX_FUNCTION_OUTPUT_LENGTH + 500)

    out = big_tool()
    assert "Output was truncated to fit maximum allowed size" in out
    assert f"({MAX_FUNCTION_OUTPUT_LENGTH})" in out
    assert "Removed 500 characters." in out


def test_read_file_truncates_large_file_with_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TESTBED_PATH", str(tmp_path))
    big = tmp_path / "big.txt"
    big.write_text(
        "line-content-0123456789\n" * 1000,
        encoding="utf-8",
    )

    out = read_file("/testbed/big.txt", 1, 1000)
    assert "Output was truncated to fit maximum allowed size" in out
    assert "Removed " in out


def test_build_context_prompt_truncates_long_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mgr = _make_manager(monkeypatch)
    long_stdout = "HEAD_" + ("x" * 3000) + "_TAIL"
    obs = mgr.build_context_prompt(
        "```python\nprint('big')\n```<end_code>",
        ExecutionResult(outcome=Outcome.SUCCESS, stdout=long_stdout),
    )
    assert "...[truncated]..." in obs
    assert obs.startswith("HEAD_")
    assert obs.endswith("_TAIL")


# ---------------------------------------------------------------------------
# 5. Execution timeout with partial output
# ---------------------------------------------------------------------------

def test_timeout_preserves_partial_output_and_feeds_back_to_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = SandboxConfig(max_execution_time_seconds=3)
    mgr = _make_manager(monkeypatch)
    replies = [
        (
            "```python\n"
            "print('partial-before-timeout')\n"
            "while True:\n"
            "    pass\n"
            "```<end_code>"
        ),
        "```python\nfinal_answer('after-timeout')\n```<end_code>",
    ]
    monkeypatch.setattr(mgr, "generate_response", _mock_generate(mgr, replies))

    with Sandbox(cfg) as sb:
        mgr.agent_loop([10, 50_000, 5_000, 60_000], sb.execute)

    assert mgr.so_out.success is True
    assert mgr.so_out.solution == "after-timeout"
    step1_obs = mgr.list_step[0].sandbox_output
    assert "partial-before-timeout" in step1_obs
    assert "3 seconds" in step1_obs or "stopped" in step1_obs
    assert "partial-before-timeout" in mgr.history[1]["content"]
