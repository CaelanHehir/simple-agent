"""
"""

import sys
import argparse
import codeop
import traceback
import gnureadline  # noqa: F401
from .errors import ConfigError
from .loader import load_sandbox_config
from .models import SandboxConfig


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI args parser using argparse."""

    arg_parser = argparse.ArgumentParser(
            prog="agent_smith_sandbox",
            description="""
Run the sandbox with optional template file, and options.
"""
    )
    arg_parser.add_argument('config_path', nargs="?", default=None)
    arg_parser.add_argument('--mcp-stdio')
    arg_parser.add_argument('--mcp-server')

    return arg_parser


def interactive_sandbox(config: SandboxConfig, visible: bool = True) -> None:
    """
    """

    print("\nLauching interactive sandbox...")
    namespace = {}
    buffer = []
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
                            print("".join(traceback.format_exc()), end="", file=sys.stderr)
                        except Exception:
                            print("".join(traceback.format_exc()), end="", file=sys.stderr)
                        buffer = []
                except SyntaxError as e:
                    print("".join(traceback.format_exception_only(type(e), e)), file=sys.stderr)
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
