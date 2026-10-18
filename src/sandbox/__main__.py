"""
"""

import argparse
import codeop
import traceback
import gnureadline
from print_color import print
from .config import prompt_in, prompt_start


def interactive_sandbox() -> None:
    """
    """

    print("Lauching interactive sandbox...")
    namespace = {}
    buffer = []
    history_buffer = []

    try:
        while True:
            if not buffer:
                user_input = input(prompt_start)
            else:
                user_input = input(prompt_in)
            if user_input == "exit":
                break
            buffer.append(user_input)
            history_buffer.append(user_input)
            try:
                code_obj = codeop.compile_command("\n".join(buffer))
                if code_obj is None:
                    continue
                else:
                    exec(code_obj, namespace)
                    buffer = []
            except SyntaxError as e:
                print("".join(traceback.format_exception_only(type(e), e)))
                buffer = []

    except KeyboardInterrupt:
        pass
    finally:
        print("\nShutting down interactive sandbox...")


def main() -> None:
    """
    """

    # setup argparse
    arg_parser = argparse.ArgumentParser(
        prog="agent_smith_sandbox",
        description="""
Run the sandbox with optional template file, and options.
"""
    )
    arg_parser.add_argument('template_file_path', nargs="?", default=None)
    arg_parser.add_argument('--mcp-stdio')
    arg_parser.add_argument('--mcp-server')

    args = arg_parser.parse_args()
    print("\nCLI args:")
    print("--> " + str(args), end="\n\n")

    if args.template_file_path is None:
        interactive_sandbox()
    else:
        pass


if __name__ == "__main__":
    main()
