"""
"""

import traceback
import codeop
import sys
from src.sandbox.models import ExecutionResult
from src.sandbox.parent.sandbox import Sandbox


def print_exec_result(result: ExecutionResult, verbose: bool = True) -> None:
    """
    """

    to_print: list[str] = []
    to_print.append(result.stdout)
    if verbose:
        to_print.append("\nExecutionResult:\n")
        to_print.append(f"\tOutcome: {result.outcome.value}\n")
        to_print.append("\tstdout: " + result.stdout + "\n")
        to_print.append(f"\tfull_tracebacks: {result.full_traceback}\n")
        to_print.append(f"\tllm_feedback: {result.llm_feedback}\n")
        to_print.append(f"\tfinal_answer: {result.final_answer}")

    print("".join(to_print))


def _only_blank_or_comments(lines: list[str]) -> bool:
    """True if no line holds code. `codeop` compiles such a source as
    `pass`, but sending the raw text would be a SyntaxError in the child's
    "single" mode: like Python's REPL, nothing to run."""

    return all(
        not line.strip() or line.lstrip().startswith("#") for line in lines
    )


def repl_interface(sandbox: Sandbox) -> None:
    """
    """

    buffer: list[str] = []

    # the code runs in a child process, like the agent's; closed on exit
    with sandbox:
        try:
            while True:
                try:
                    if not buffer:
                        user_input = input(">>> ")
                    else:
                        user_input = input("... ")
                    if user_input == "exit":
                        break
                    buffer.append(user_input)
                    if _only_blank_or_comments(buffer):
                        buffer = []
                        continue
                    try:
                        code_obj = codeop.compile_command("\n".join(buffer))
                        if code_obj is None:
                            continue
                        else:
                            result = sandbox.execute(
                                "\n".join(buffer), "single"
                            )
                            print_exec_result(result)
                            buffer = []
                    except (ValueError, SyntaxError) as e:
                        print("".join(
                            traceback.format_exception_only(type(e), e)
                            ), file=sys.stderr)
                        buffer = []
                except KeyboardInterrupt:
                    print("\nKeyboardInterrupt", file=sys.stderr)
                    buffer = []
        except EOFError:
            pass
