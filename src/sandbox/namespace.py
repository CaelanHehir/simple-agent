"""
"""

import builtins
import keyword
import json
from importlib import import_module
from importlib.util import find_spec
from string import ascii_letters, digits
from typing import Any, Mapping, Sequence, Callable, NoReturn
from types import ModuleType, FunctionType
from src.constants import RESERVED_BUILTIN_NAMES, SANITIZED_TOOL_PREFIX
from src.sandbox.models import SandboxConfig, ToolSpec
from src.errors import FinalAnswer, ConfigError, ToolError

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


def reject_unsendable(obj: Any) -> NoReturn:
    """`default=` callback for json.dumps: called on any object json
    cannot encode, at any depth. Always raises, never converts.
    """

    message = (
        f"Object of type {type(obj).__name__} is not JSON serializable"
    )
    if isinstance(obj, FunctionType):
        message += (
            ". Tool arguments are sent as JSON: "
            "pass the source code as a string."
        )
    raise TypeError(message)


def describe_unsendable(value: Any) -> str | None:
    """None if `value` can be sent to a tool as JSON, else why not."""

    try:
        json.dumps(value, allow_nan=False, default=reject_unsendable)
    except (TypeError, ValueError) as e:
        return str(e)
    return None


def make_tool_fn(
    call_fn: Callable[[str, dict[str, Any]], str],
    tool_name: str,
    schema: dict[str, Any],
    description: str | None = None
) -> Callable[..., str]:
    """
    """

    params = list(schema.get("properties", {}).keys())
    required = schema.get("required", [])

    def wrapper(*args: Any, **kwargs: Any) -> str:
        """
        """

        if len(args) > len(params):
            # Python's wording: "argument" only for 1, "was" only for 1
            plural = "" if len(params) == 1 else "s"
            verb = "was" if len(args) == 1 else "were"
            raise TypeError(
                f"{tool_name}() takes {len(params)} positional "
                f"argument{plural} but {len(args)} {verb} given"
            )
        bound = {key: value for key, value in zip(params, args)}

        for kw in kwargs:
            if kw not in params:
                raise TypeError(
                    f"{tool_name}() got an unexpected keyword argument "
                    f"'{kw}'"
                )
            if kw in bound:
                raise TypeError(
                    f"{tool_name}() got multiple values for argument "
                    f"'{kw}'"
                )
            bound[kw] = kwargs[kw]

        missing: list[str] = []
        for param in required:
            if param not in bound:
                missing.append(param)

        if missing:
            # Python's wording: 'a' / 'a' and 'b' / 'a', 'b', and 'c'
            plural = "" if len(missing) == 1 else "s"
            quoted = [f"'{name}'" for name in missing]
            if len(quoted) <= 2:
                names = " and ".join(quoted)
            else:
                names = ", ".join(quoted[:-1]) + ", and " + quoted[-1]
            raise TypeError(
                f"{tool_name}() missing {len(missing)} required positional "
                f"argument{plural}: {names}"
            )

        for param, value in bound.items():
            reason = describe_unsendable(value)
            if reason is not None:
                raise TypeError(
                    f"{tool_name}() argument '{param}': {reason}"
                )

        return call_fn(tool_name, bound)

    wrapper.__name__ = tool_name
    wrapper.__qualname__ = tool_name
    wrapper.__doc__ = description

    return wrapper


def build_namespace(
    config: SandboxConfig,
    tools: list[ToolSpec],
    call_fn: Callable[[str, dict[str, Any]], str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    """

    namespace: dict[str, Any] = {}
    answer_storage: dict[str, Any] = {"answer": None}
    added_builtins: dict[str, Any] = {}

    # build builtins
    namespace["__builtins__"] = {}
    for name in config.authorized_builtins:
        namespace["__builtins__"][name] = getattr(builtins, name)

    for tool in tools:
        tool_fn = make_tool_fn(
            call_fn=call_fn,
            tool_name=tool.name,
            schema=tool.input_schema,
            description=tool.description
        )
        namespace["__builtins__"][tool_fn.__name__] = tool_fn

    # import helper
    def check_auth_import(name: str) -> bool:
        """
        """

        if name in config.authorized_imports:
            return True
        mod_tree = name.split(".")
        lookup = ""
        for mod in mod_tree[:-1]:
            lookup += mod + "."
            if (lookup + "*") in config.authorized_imports:
                return True

        return False

    # safe import replacement
    def safe_import(
            name: str,
            globals: Mapping[str, object] | None = None,
            locals: Mapping[str, object] | None = None,
            fromlist: Sequence[str] | None = (),
            level: int = 0
    ) -> ModuleType:
        """
        """

        if level != 0:
            raise ImportError(
                f"{name!r} module is not allowed, "
                "only absolute imports are authorized."
            )
        if not check_auth_import(name):
            raise ImportError(
                f"{name!r} module is not in the "
                "authorized imports from the sandbox config template."
            )
        if fromlist is not None:
            if "*" in fromlist:
                raise ImportError(
                    "Wildcards imports are not allowed, please import "
                    "the names you need explicitly."
                )
            parent = import_module(name)
            if parent.__spec__ is not None:
                is_package = (
                    parent.__spec__.submodule_search_locations is not None
                    )
            for item in fromlist:
                full_name = name + "." + item
                if is_package and find_spec(full_name):
                    if not check_auth_import(full_name):
                        raise ImportError(
                            f"{full_name!r} module is not in "
                            "the authorized imports from the sandbox "
                            "config template."
                        )
                    continue
                curr = getattr(parent, item, None)
                if (isinstance(curr, ModuleType)
                        and not check_auth_import(curr.__name__)):
                    raise ImportError(
                        f"{curr.__name__!r} module is not in "
                        "the authorized imports from the sandbox "
                        "config template."
                    )

        module = builtins.__import__(name, globals, locals, fromlist, level)

        return module

    added_builtins["__import__"] = safe_import

    def final_answer(answer: str) -> None:
        """"""

        if not isinstance(answer, str):
            raise TypeError(
                f"Answer {answer!r} does not have the correct type. "
                "Make sure to pass the answer as a string."
            )
        answer_storage["answer"] = answer
        raise FinalAnswer(answer)

    added_builtins["final_answer"] = final_answer
    added_builtins["ToolError"] = ToolError

    if set(added_builtins.keys()) != RESERVED_BUILTIN_NAMES:
        raise ValueError(
            "build_namespace and RESERVED_BUILTIN_NAMES disagree: "
            "installed but not reserved: "
            f"{sorted(added_builtins.keys() - RESERVED_BUILTIN_NAMES)}, "
            "reserved but not installed: "
            f"{sorted(RESERVED_BUILTIN_NAMES - added_builtins.keys())}"
        )

    namespace["__builtins__"].update(added_builtins)

    return namespace, answer_storage
