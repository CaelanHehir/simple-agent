"""
"""

import builtins
from importlib import import_module
from importlib.util import find_spec
from typing import Any, Mapping, Sequence, Callable, Optional
from types import ModuleType
from .models import SandboxConfig
from .errors import FinalAnswer


def make_tool_fn(
        call_fn: Callable[[str, dict[str, Any]], str],
        tool_name: str,
        schema: dict[str, Any],
        description: Optional[str] = None
) -> Callable[..., str]:
    """
    """

    params = list(schema.get("properties", {}).keys())
    required = schema.get("required", [])

    def wrapper(*args: Any, **kwargs: Any) -> str:
        """
        """

        if len(args) > len(params):
            raise TypeError(
                f"{tool_name}() takes {len(params)} positional argument"
                + ('s ' if len(params) != 1 else ' ')
                + f"but {len(args)} "
                + ('were' if len(args) > 1 else 'was')
                + " given"
            )
        bound = {key: value for key, value in zip(params, args)}

        for keyword in kwargs:
            if keyword not in params:
                raise TypeError(
                    f"{tool_name}() got an unexpected keyword argument "
                    f"'{keyword}'"
                )
            if keyword in bound:
                raise TypeError(
                    f"{tool_name}() got multiple values for argument "
                    f"'{keyword}'"
                )
            bound[keyword] = kwargs[keyword]

        missing: list[str] = []
        for param in required:
            if param not in bound:
                missing.append(param)

        if missing:
            missing_msg = (
                f"{tool_name}() missing {len(missing)} required positional argument"
                + ('s' if len(missing) > 1 else '')
            )
            missing_args = ""
            if len(missing) == 1:
                missing_args = f"'{missing[0]}'"
            elif len(missing) == 2:
                missing_args = f"'{missing[0]}' and '{missing[1]}'"
            else:
                for i, arg in enumerate(missing, 1):
                    missing_args += f"'{arg}'"
                    if i < len(missing) - 1:
                        missing_args += ", "
                    elif i == len(missing) - 1:
                        missing_args += ", and "
            raise TypeError(f"{missing_msg}: {missing_args}")

        return call_fn(tool_name, bound)

    wrapper.__name__ = tool_name
    wrapper.__qualname__ = tool_name
    wrapper.__doc__ = description

    return wrapper


def build_namespace(
    config: SandboxConfig
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    """

    namespace: dict[str, Any] = {}
    answer_storage: dict[str, Any] = {"answer": None}

    # build builtins
    namespace["__builtins__"] = {}
    for name in config.authorized_builtins:
        namespace["__builtins__"][name] = getattr(builtins, name)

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

    namespace["__builtins__"]["__import__"] = safe_import

    def final_answer(answer: str) -> None:
        """"""

        if not isinstance(answer, str):
            raise TypeError(
                f"Answer {answer!r} does not have the correct type. "
                "Make sure to pass the answer as a string."
            )
        answer_storage["answer"] = answer
        raise FinalAnswer(answer)

    namespace["__builtins__"]["final_answer"] = final_answer

    return namespace, answer_storage
