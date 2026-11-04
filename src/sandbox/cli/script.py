"""
Non-interactive mode: stdin is a pipe or a file (`cat f.py | uv run sandbox`),
so it is run as one script, like `python` does, not line by line.
"""

import sys
from src.sandbox.models import Outcome
from src.sandbox.parent.sandbox import Sandbox


def run_script(sandbox: Sandbox) -> int:
    """Run all of stdin as one step in "exec" mode and print it like
    `python file.py`: output on stdout, the error (if any) on stderr.
    Returns the exit code for `main`: 0 on success, 1 otherwise."""

    # closes the child (and the MCP server) at the end, like the REPL
    with sandbox:
        source = sys.stdin.read()
        result = sandbox.execute(source)

    # the step's output, as printed (no newline added: print() put its own)
    sys.stdout.write(result.stdout)
    if result.final_answer is not None:
        print(f"final_answer: {result.final_answer}")
    sys.stdout.flush()

    # what went wrong: traceback, timeout or restart message (the LLM's
    # version: sandbox frames only, as the user's own code is shown)
    if result.llm_feedback:
        print(result.llm_feedback.rstrip("\n"), file=sys.stderr)

    return 0 if result.outcome == Outcome.SUCCESS else 1
