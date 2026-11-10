"""
"""

import argparse
import shlex
from urllib.parse import urlparse


def _validate_stdio_args(arg: str) -> list[str]:
    """
    """

    try:
        args = shlex.split(arg)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"Invalid value: {arg!r}") from e
    if not args:
        raise argparse.ArgumentTypeError(
            f"Invalid value: {arg!r}: the argument to --mcp-stdio should not "
            "be an empty string or a string containing only whitespaces"
        )

    return args


def _validate_server_args(arg: str) -> str:
    """
    """

    try:
        parsed = urlparse(arg)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"Invalid URL: {arg!r}") from e
    if parsed.scheme not in ['http', 'https']:
        raise argparse.ArgumentTypeError(
            f"Invalid URL {arg!r}: must start with http:// or "
            "https:// (eg. http://localhost:8000/mcp)"
        )
    if not parsed.hostname:
        raise argparse.ArgumentTypeError(
            f"Invalid URL {arg!r}: please make sure the URL contains "
            "a hostname (eg. http://localhost:8000/mcp)"
        )

    return arg


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI args parser using argparse."""

    arg_parser = argparse.ArgumentParser(
            prog="sandbox",
            description="""
Run the sandbox with optional template file, and options for connection
to the MCP server via stdio or http.
"""
    )
    arg_parser.add_argument(
        'config_path',
        nargs="?",
        default=None,
        help="path to the sandbox template file",
        metavar="TEMPLATE_FILE_PATH"
        )
    group = arg_parser.add_mutually_exclusive_group()
    group.add_argument(
        '--mcp-stdio',
        type=_validate_stdio_args,
        help="command to run the MCP server (eg. 'python mcp_tools_mbpp.py')",
        metavar="CMD"
    )
    group.add_argument(
        '--mcp-server',
        type=_validate_server_args,
        help="MCP server URL (eg. 'http://localhost:8000/mcp')",
        metavar="URL"
        )

    return arg_parser
