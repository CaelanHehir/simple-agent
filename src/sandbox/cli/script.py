"""
Non-interactive mode: stdin is a pipe or a file (`cat f.py | uv run sandbox`).
The input is split into its top-level statements, each run as its own step,
like typing them into the REPL: a statement that ends its step (an uncaught
error, `final_answer`, a timeout and restart) doesn't stop the ones after it.
Unlike the REPL, no blank line is needed after a block.
"""

import ast
import sys
from src.sandbox.models import ExecutionResult, Outcome
from src.sandbox.parent.sandbox import Sandbox


def _statement_chunks(source: str) -> list[str]:
    """Split `source` into one piece of code per top-level statement.

    Each piece keeps its original line numbers (padded with blank lines), so
    tracebacks point at the right line of the input. Statements sharing a
    line (`a = 1; b = 2`) stay together. Input that doesn't parse is
    returned whole: the step then reports the SyntaxError as usual."""

    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return [source]

    # (first line, last line) of each statement, 1-based; a decorated def /
    # class starts at its first decorator
    spans: list[list[int]] = []
    for node in tree.body:
        start = node.lineno
        decorators = getattr(node, "decorator_list", [])
        if decorators:
            start = min(start, *(d.lineno for d in decorators))
        end = node.end_lineno if node.end_lineno is not None else start
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])

    lines = source.splitlines(keepends=True)
    return [
        "\n" * (start - 1) + "".join(lines[start - 1:end])
        for start, end in spans
    ]


def _print_result(result: ExecutionResult) -> None:
    """Output on stdout as printed; what went wrong (traceback, timeout or
    restart message, the LLM's version) on stderr."""

    sys.stdout.write(result.stdout)
    if result.final_answer is not None:
        print(f"final_answer: {result.final_answer}")
    sys.stdout.flush()
    if result.llm_feedback:
        print(result.llm_feedback.rstrip("\n"), file=sys.stderr)
        sys.stderr.flush()


def run_script(sandbox: Sandbox) -> int:
    """Run all of stdin, one top-level statement per step, printing each
    result as it comes. Returns the exit code for `main`: 0 if every step
    succeeded, 1 otherwise."""

    exit_code = 0
    # closes the child (and the MCP server) at the end, like the REPL
    with sandbox:
        for chunk in _statement_chunks(sys.stdin.read()):
            result = sandbox.execute(chunk)
            _print_result(result)
            if result.outcome != Outcome.SUCCESS:
                exit_code = 1
    return exit_code
