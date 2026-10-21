"""
"""

import sys
import codeop
import traceback
import builtins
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

        def check_wildcard_import(name: str) -> bool:
            """
            """

            mod_tree = name.split(".")
            if len(mod_tree) == 1:
                return name in config.authorized_imports
            lookup = ""
            for i, mod in enumerate(mod_tree, 1):
                if i == len(mod_tree):
                    continue
                lookup += mod + "."
                if (lookup + "*") in config.authorized_imports:
                    return True

            return False

        # import check
        if level != 0:
            raise ImportError(
                f"{name!r} module is not allowed, "
                "only absolute imports are authorized."
            )
        if not check_wildcard_import(name):
            raise ImportError(
                f"{name!r} module is not in the "
                "authorized imports from the sandbox config template."
            )
        if fromlist is not None:
            for item in fromlist:
                full_name = name + "." + item
                if not check_wildcard_import(name):
                    raise ImportError(
                        f"{full_name!r} module is not in "
                        "the authorized imports from the sandbox "
                        "config template."
                    )

        return builtins.__import__(name, globals, locals, fromlist, level)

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
