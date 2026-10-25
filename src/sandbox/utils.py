"""
"""

import builtins
from importlib import import_module
from importlib.util import find_spec
from typing import Any, Mapping, Sequence
from types import ModuleType
from .models import SandboxConfig, ExecutionResult
from .errors import FinalAnswer


def print_exec_result(result: ExecutionResult, verbose: bool = True) -> None:
    """
    """

    to_print: list[str] = []
    to_print.append(result.stdout)
    if verbose:
        to_print.append("\nExecutionResult:\n")
        to_print.append(f"\tOutcome: {result.outcome.value}\n")
        to_print.append("\tstdout: " + result.stdout)
        to_print.append(f"\tstderr: {result.full_traceback}\n")
        to_print.append(f"\tllm_traceback: {result.llm_traceback}\n")
        to_print.append(f"\tfinal_answer: {result.final_answer}")

    print("".join(to_print))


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

    # build safe import
    def safe_import(
            name: str,
            globals: Mapping[str, object] | None = None,
            locals: Mapping[str, object] | None = None,
            fromlist: Sequence[str] | None = (),
            level: int = 0
    ) -> ModuleType:
        """
        """

        # import check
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

    # build final answer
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
