"""
"""

import traceback
import codeop
import sys
from typing import Callable
from src.sandbox.models import SandboxConfig, ExecutionResult, ToolSpec
from src.sandbox.sandbox import Sandbox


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


def repl_interface(config: SandboxConfig, call_fn: Callable | None = None,
                   tools: list[ToolSpec] | None = None) -> None:
    """
    """

    buffer: list[str] = []

    # the code runs in a child process, like the agent's
    with Sandbox(config, call_fn, tools) as sandbox:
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
