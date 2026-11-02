"""
"""

import sys
import gnureadline  # noqa: F401
from src.errors import ConfigError
from src.sandbox.repl import repl_interface
from src.sandbox.models import SandboxConfig
from src.sandbox.args import build_arg_parser
from src.sandbox.loader import load_sandbox_config

from src.mcp_server.McpClient import McpClient
from src.errors import McpError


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

    print("McpClient:")
    try:
        _ = McpClient(args.mcp_stdio or args.mcp_server)
        print("Client successfully initialized\n")
    except McpError:
        print("Could not create an McpClient instance with the provided "
              "arguments.\n")

    print("SandboxConfig:")
    print(config)

    print("\n=======================\n")

    # launch the sandbox
    if args.mcp_stdio is None and args.mcp_server is None:
        repl_interface(config)


if __name__ == "__main__":
    main()
