"""
"""

import sys
import codeop
import traceback
import builtins
import gnureadline  # noqa: F401
from typing import Any
from .errors import ConfigError, FinalAnswer
from .args import build_arg_parser
from .loader import load_sandbox_config
from .models import SandboxConfig


def final_answer(answer: str) -> None:
    """"""
    raise FinalAnswer(answer)


def build_namespace(config: SandboxConfig) -> dict[str, Any]:
    """
    """

    namespace: dict[str, Any] = {}

    # building ["__builtins__"]
    namespace["__builtins__"] = {}
    for name in config.authorized_builtins:
        namespace["__builtins__"][name] = getattr(builtins, name)

    return namespace


def interactive_sandbox(config: SandboxConfig, visible: bool = True) -> None:
    """
    """

    print("\nLauching interactive sandbox...")
    namespace: dict[str, Any] = build_namespace(config)
    buffer: list[str] = []
    history_buffer = []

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
                history_buffer.append(user_input)
                try:
                    code_obj = codeop.compile_command("\n".join(buffer))
                    if code_obj is None:
                        continue
                    else:
                        try:
                            exec(code_obj, namespace)
                        except KeyboardInterrupt:
                            print("".join(
                                traceback.format_exc()
                                ), end="", file=sys.stderr)
                        except Exception:
                            print("".join(
                                traceback.format_exc()
                                ), end="", file=sys.stderr)
                        buffer = []
                except SyntaxError as e:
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


def main() -> None:
    """
    """

    # CLI args
    arg_parser = build_arg_parser()
    args = arg_parser.parse_args()

    # load the SandboxConfig
    try:
        config: SandboxConfig = load_sandbox_config(args.config_path)
    except ConfigError as e:
        print(f"\n[CONFIGERROR] {e}\n", file=sys.stderr)
        sys.exit(1)

    # print debug info
    print("\n======== DEBUG ========\n")
    print("CLI args:")
    print("--> " + str(args), end="\n\n")
    print("SandboxConfig:")
    print(config)
    print("\n=======================\n")

    # launch the sandbox
    interactive_sandbox(config, visible=False)


if __name__ == "__main__":
    main()
