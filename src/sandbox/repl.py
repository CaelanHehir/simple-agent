"""
"""

import traceback
import codeop
import sys
from .channel import Channel
from .models import SandboxConfig
from .utils import print_exec_result
from .worker import SandboxWorker


def repl_interface(config: SandboxConfig) -> None:
    """
    """

    print("\nLauching interactive sandbox...")
    channel = Channel(sys.stdin, sys.stdout)
    worker = SandboxWorker(config, channel)
    buffer: list[str] = []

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
                        result = worker.execute("\n".join(buffer), "single")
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
    finally:
        print("\nShutting down interactive sandbox...")
