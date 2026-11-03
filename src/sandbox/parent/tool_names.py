"""Parent-side tool checks: Python names for server tools, required tools.

Never imported by the child (it only ever sees the final Python names).
"""

import keyword
from string import ascii_letters, digits
from src.constants import RESERVED_BUILTIN_NAMES, SANITIZED_TOOL_PREFIX
from src.sandbox.models import SandboxConfig, ToolSpec
from src.errors import ConfigError

VALID_ASCII = ascii_letters + digits + "_"


def sanitize_tool_name(tool_name: str) -> str:
    """
    """

    chars = list(tool_name)
    for i, char in enumerate(chars):
        if char not in VALID_ASCII:
            chars[i] = "_"

    python_name: str = ''.join(chars)
    if not python_name.isidentifier() or python_name.startswith("_"):
        python_name = SANITIZED_TOOL_PREFIX + python_name
    if keyword.iskeyword(python_name):
        python_name = python_name + "_"

    return python_name


def assign_python_names(
        tools: list[ToolSpec],
        config: SandboxConfig
) -> tuple[list[ToolSpec], dict[str, str]]:
    """Give every tool a callable Python name.

    Returns the specs renamed (copies, the caller's list is untouched) and
    `python_name -> server_name` for every tool, renamed or not. A name
    already taken (sandbox builtin, reserved name, earlier tool) gets
    `_2`, `_3`, ... appended.
    """

    taken: set[str] = set(config.authorized_builtins) | RESERVED_BUILTIN_NAMES
    renamed: list[ToolSpec] = []
    server_names: dict[str, str] = {}

    for tool in tools:
        base = sanitize_tool_name(tool.name)
        python_name = base
        suffix = 2
        while python_name in taken:
            python_name = f"{base}_{suffix}"
            suffix += 1

        taken.add(python_name)
        server_names[python_name] = tool.name
        renamed.append(tool.model_copy(update={"name": python_name}))

    return renamed, server_names


def check_required_tools(
        tools: list[ToolSpec],
        required: frozenset[str]
) -> None:
    """Raise ConfigError listing every required server name not exposed."""

    missing = required - {tool.name for tool in tools}
    if missing:
        names = ", ".join(f"'{name}'" for name in sorted(missing))
        raise ConfigError(
            f"The MCP server does not expose the required tool(s): {names}"
        )


def validate_tool_names(
        tools: list[ToolSpec],
        config: SandboxConfig
) -> None:
    """
    """

    seen: set[str] = set()
    for tool in tools:
        name = tool.name
        if not name.isidentifier():
            raise ConfigError(
                f"MCP tool {name!r} is not a valid Python identifier: "
                "the code could not call it by name."
            )
        if name in keyword.kwlist:
            raise ConfigError(
                f"MCP tool {name!r} is a Python keyword: "
                "the code could not call it by name."
            )
        if (
            name in config.authorized_builtins
            or name in RESERVED_BUILTIN_NAMES
        ):
            raise ConfigError(
                f"MCP tool {name!r} clashes with a sandbox builtin "
                "of the same name."
            )
        if name in seen:
            raise ConfigError(
                f"MCP tool {name!r} is listed more than once by the server."
            )
        if name.startswith("__"):
            raise ConfigError(
                f"MCP tool {name!r} starts with '__': names reserved "
                "for Python internals are not allowed."
            )
        seen.add(name)
