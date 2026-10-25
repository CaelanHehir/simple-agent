"""
"""

import sys
import gnureadline  # noqa: F401
from .errors import ConfigError
from .args import build_arg_parser
from .loader import load_sandbox_config
from .models import SandboxConfig
from .repl import repl_interface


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
    if args.mcp_stdio is None and args.mcp_server is None:
        repl_interface(config)


if __name__ == "__main__":
    main()
