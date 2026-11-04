"""
"""

import sys
from typing import Any
from inspect import cleandoc
from src.sandbox.models import SandboxConfig, ToolSpec


MAPPING = {
    "string": "str",
    "integer": "int",
    "number": "float",
    "boolean": "bool",
    "null": "None"
}


def _schema_to_type(schema: dict[str, Any]) -> str:
    """
    """

    # anyOf / oneOf branch
    json_any = schema.get("anyOf") or schema.get("oneOf")
    if isinstance(json_any, list):
        any_type = []
        if not json_any:
            return "Any"
        for option in json_any:
            if isinstance(option, dict):
                any_type.append(_schema_to_type(option))
            else:
                any_type.append("Any")
        return ' | '.join(any_type)

    # type check
    json_type = schema.get("type")
    # list branch
    if json_type == "array":
        extra = schema.get("items")
        if isinstance(extra, dict):
            item_type = _schema_to_type(extra)
            return f"list[{item_type}]"
        return "list[Any]"
    # dict branch
    elif json_type == "object":
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict):
            item_type = _schema_to_type(extra)
            return f"dict[str, {item_type}]"
        return "dict"
    elif isinstance(json_type, str) and json_type in MAPPING:
        return MAPPING[json_type]
    return "Any"


def _format_param(
    name: str,
    schema: dict[str, Any],
    required: list[str]
) -> str:
    """
    """

    default = ""
    if "default" in schema:
        default = ' = ' + repr(schema["default"])
    param_type = _schema_to_type(schema)
    if name not in required and not default:
        return name + ': ' + param_type + ' = ...'
    return name + ': ' + param_type + default


def _format_tool(tool: ToolSpec) -> str:
    """
    """

    tool_name = tool.name
    required = tool.input_schema.get("required", [])
    if not isinstance(required, list):
        required = []
    params = []
    properties = tool.input_schema.get("properties", {})
    if isinstance(properties, dict):
        for name, data in properties.items():
            if not isinstance(data, dict):
                data = {}
            params.append(_format_param(name, data, required))
        formatted_params = ", ".join(params)
    else:
        formatted_params = ""

    prototype = (tool_name + '(' + formatted_params + ')' + ' -> str')
    if tool.description is not None:
        description = '\n\n' + cleandoc(tool.description)
    else:
        description = ''

    return prototype + description


def _compact_imports(imports: list[str]) -> list[str]:
    """Merge `x` + `x.*` into one `x.*` entry for the manual (the config
    needs both: `x.*` alone allows only the submodules). A lone `x.*` is
    marked as submodules only. Order of first appearance kept."""

    entries = set(imports)
    shown: list[str] = []
    for name in imports:
        if name.endswith(".*"):
            base = name[:-2]
            shown.append(
                name if base in entries else f"{name} (submodules only)"
            )
        elif f"{name}.*" not in entries:
            shown.append(name)
        # else: shown with its `.*` entry
    return list(dict.fromkeys(shown))


def _environment_rules(config: SandboxConfig) -> list[str]:
    """One bullet per sandbox rule that changes how the code must be written,
    all generated from `config`. Kept terse: resent on every LLM call."""

    version = f"{sys.version_info.major}.{sys.version_info.minor}"

    rules = [
        f"Restricted Python {version}. Variables, functions and imports "
        "persist between steps (unless told the environment restarted).",
        "Only print() output is shown to you.",
        f"Per step: {config.max_execution_time_seconds}s, "
        f"{config.max_memory_mb} MB. On timeout, output printed so far is "
        "kept.",
    ]

    imports = _compact_imports(config.authorized_imports)
    if not imports:
        rules.append("No imports allowed.")
    else:
        rule = f"Imports: {', '.join(imports)}"
        if any(".*" in name for name in imports):
            rule += " (`x.*` = x and its submodules)"
        rules.append(rule + ". Others raise ImportError.")

    # the directories only matter to the LLM's own code if it can open
    # files; tools run on the server, outside the sandbox
    if "open" not in config.authorized_builtins:
        rules.append("No open(): your code cannot open files.")
    elif config.allowed_directories:
        directories = ", ".join(config.allowed_directories)
        rules.append(f"File access only under: {directories}.")
    else:
        rules.append("No file access.")

    rules.append("No network.")

    return rules


def build_manual(config: SandboxConfig, tools: list[ToolSpec]) -> str:
    """The sandbox part of the system prompt: environment rules, tools,
    final_answer. Built once by Sandbox; the orchestrator adds its own intro
    and response format around it."""

    sections = ["# Sandbox manual"]
    sections.append(
        "\n".join(f"- {rule}" for rule in _environment_rules(config))
    )

    sections.append("## Tools")
    if tools:
        sections.append(
            "Predefined Python functions. Arguments: JSON values only (pass "
            "code as a source string). Return a str (lists: one item per "
            "line). Raise ToolError on failure (catchable)."
        )
        sections.extend(_format_tool(tool) for tool in tools)
    else:
        sections.append("No tools are available.")

    sections.append("## Final answer")
    sections.append(
        "final_answer(answer: str) -> None\n\n"
        "Submits the answer and ends the task at once."
    )

    return "\n\n".join(sections)
