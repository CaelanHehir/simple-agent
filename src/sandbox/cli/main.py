"""
"""

import sys
import gnureadline  # noqa: F401
from src.errors import ConfigError
from src.sandbox.cli.repl import repl_interface
from src.sandbox.models import SandboxConfig
from src.sandbox.cli.args import build_arg_parser
from src.sandbox.cli.script import run_script
from src.sandbox.loader import load_sandbox_config
from src.sandbox.parent.sandbox import Sandbox
from src.errors import McpClientError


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
    # print("\n======== DEBUG ========\n")
    # print("CLI args:")
    # print("--> " + str(args), end="\n\n")

    # print("McpClient:")
    # try:
    #     _ = McpClient(args.mcp_stdio or args.mcp_server)
    #     print("Client successfully initialized\n")
    # except McpError:
    #     print("Could not create an McpClient instance with the provided "
    #           "arguments.\n")

    # print("SandboxConfig:")
    # print(config)

    # print("\n=======================\n")

    # launch the sandbox (and its MCP server, if any)
    try:
        sandbox = Sandbox(config, mcp_server=args.mcp_stdio or args.mcp_server)
    except McpClientError as e:
        print(f"\n[MCPERROR] {e}\n", file=sys.stderr)
        sys.exit(1)
    except ConfigError as e:
        print(f"\n[CONFIGERROR] {e}\n", file=sys.stderr)
        sys.exit(1)

    if sys.stdin.isatty():
        repl_interface(sandbox)
    else:
        run_script(sandbox)


if __name__ == "__main__":
    main()
