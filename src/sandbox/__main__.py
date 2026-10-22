"""
"""

import sys
import codeop
import traceback
import builtins
from importlib.util import find_spec
from importlib import import_module
import gnureadline  # noqa: F401
from typing import Any, Mapping, Sequence
from types import ModuleType
from .errors import ConfigError, FinalAnswer
from .args import build_arg_parser
from .loader import load_sandbox_config
from .models import SandboxConfig, ExecutionResult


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

        answer_storage["answer"] = answer
        raise FinalAnswer(answer)

    namespace["__builtins__"]["final_answer"] = final_answer

    return namespace, answer_storage


def execute(source: str, namespace: dict[str, Any]) -> ExecutionResult:
    """
    """

    # check if the code syntax is correct
    try:
        code_obj = compile(source, "<sandbox>", "exec")
    except SyntaxError as e:
        full_traceback = "".join(traceback.format_exception(e))
        llm_traceback = "".join(traceback.format_exception_only(type(e), e))
        return ExecutionResult(
            full_traceback=full_traceback,
            llm_traceback=llm_traceback
        )

    # exec the code
    try:
        exec(code_obj, namespace)
    except Exception as e:
        full_traceback = "".join(traceback.format_exception(e))
        llm_traceback = "".join(traceback.format_exception_only(type(e), e))
        print(llm_traceback)


def interactive_sandbox(config: SandboxConfig, visible: bool = True) -> None:
    """
    """

    print("\nLauching interactive sandbox...")
    namespace, answer_storage = build_namespace(config)
    buffer: list[str] = []

    try:
        while True:
            try:
                if not buffer:
                    user_input = input(">>> ")
                else:
                    user_input = input("... ")
                if user_input == "exit":
                    break
                buffer.append(user_input)
                try:
                    code_obj = codeop.compile_command("\n".join(buffer))
                    if code_obj is None:
                        continue
                    else:
                        result = execute("\n".join(buffer), namespace)
                        buffer = []
                except SyntaxError as e:
                    print("".join(
                        traceback.format_exception_only(type(e), e)
                        ), file=sys.stderr)
                    buffer = []
            except KeyboardInterrupt:
                print("\nKeyboardInterrupt", file=sys.stderr)
                buffer = []
    except EOFError:
        pass
    finally:
        print("\nShutting down interactive sandbox...")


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
    interactive_sandbox(config, visible=False)


if __name__ == "__main__":
    main()
