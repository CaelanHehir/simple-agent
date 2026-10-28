"""
"""

import traceback
import codeop
import sys
from .channel import Channel
from .models import SandboxConfig, ExecutionResult
from .worker import SandboxWorker


def print_exec_result(result: ExecutionResult, verbose: bool = True) -> None:
    """
    """

    to_print: list[str] = []
    to_print.append(result.stdout)
    if verbose:
        to_print.append("\nExecutionResult:\n")
        to_print.append(f"\tOutcome: {result.outcome.value}\n")
        to_print.append("\tstdout: " + result.stdout)
        to_print.append(f"\tstderr: {result.full_traceback}\n")
        to_print.append(f"\tllm_feedback: {result.llm_feedback}\n")
        to_print.append(f"\tfinal_answer: {result.final_answer}")

    print("".join(to_print))


def repl_interface(config: SandboxConfig) -> None:
    """
    """

    channel = Channel(sys.stdin, sys.stdout)
    worker = SandboxWorker(config, channel)
    buffer: list[str] = []
    step = 1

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
                        result = worker.execute(
                            "\n".join(buffer), step, "single"
                        )
                        step += 1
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
