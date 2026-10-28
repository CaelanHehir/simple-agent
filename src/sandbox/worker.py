"""
"""

import traceback
import io
from contextlib import redirect_stdout
from typing import Literal, Any
from .channel import Channel
from .errors import FinalAnswer
from .models import SandboxConfig, ExecutionResult, Outcome
from .namespace import build_namespace


def _utf8_safe(text: str) -> str:
    """
    """

    # lone surrogates can't be encoded: escape them as \udXXX
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


class SandboxWorker:
    """
    """

    def __init__(self, config: SandboxConfig, io_channel: Channel) -> None:
        """
        """

        self._iteration_id: int = 1
        self._sources: dict[str, list[str]] = {}
        self._io_channel: Channel = io_channel

        n_s, a_s = build_namespace(config)
        self._namespace: dict[str, Any] = n_s
        self._answer_storage: dict[str, Any] = a_s

    def _build_compile_id(self) -> str:
        """
        """

        compile_id: str = f"<sandbox-{self._iteration_id}>"
        self._iteration_id += 1

        return compile_id

    def _format_user_traceback(self, e: Exception) -> str:
        """
        """

        formatted: list[str] = []
        tb = e.__traceback__
        header = "Traceback (most recent call last):"
        endline = "".join(traceback.format_exception_only(type(e), e))

        # loop through traceback frames
        for frame in traceback.extract_tb(tb):
            if frame.filename in self._sources:
                if (
                    frame.lineno is not None
                    and 0 < frame.lineno <= len(self._sources[frame.filename])
                ):
                    first = (
                        f"  Step {frame.filename.split('-')[1].rstrip('>')}, "
                        f"line {frame.lineno}, in {frame.name}"
                        )
                    second = "    " + self._sources[
                        frame.filename][frame.lineno - 1].lstrip()
                    formatted.append(first)
                    formatted.append(second)
                else:
                    first = (
                        f"  Step {frame.filename.split('-')[1].rstrip('>')}, "
                        f"in {frame.name}"
                        )
                    formatted.append(first)

        if formatted:
            formatted.insert(0, header)
        formatted.append(endline)

        return "\n".join(formatted)

    def execute(
            self,
            source: str,
            mode: Literal["exec", "single"] = "exec"
            ) -> ExecutionResult:
        """
        """

        # reset answer_storage
        self._answer_storage["answer"] = None

        # check if the code syntax is correct
        compile_id = self._build_compile_id()
        self._sources[compile_id] = source.split("\n")
        try:
            code_obj = compile(source, compile_id, mode)
        except (ValueError, SyntaxError) as e:
            return ExecutionResult(
                outcome=Outcome.COMPILE,
                full_traceback="".join(traceback.format_exception(e)),
                llm_error="".join(
                    traceback.format_exception_only(type(e), e))
            )

        # create the stdout buffer
        buffer = io.StringIO()
        full_traceback = ""
        llm_error = ""
        outcome = Outcome.SUCCESS

        # exec the code
        try:
            with redirect_stdout(buffer):
                exec(code_obj, self._namespace)
        except FinalAnswer:
            pass
        except Exception as e:
            outcome = Outcome.RUNTIME
            full_traceback = "".join(traceback.format_exception(e))
            llm_error = self._format_user_traceback(e)

        # check answer
        if self._answer_storage["answer"] is not None:
            outcome = Outcome.SUCCESS
            llm_error = ""

        # strings produced at runtime must survive the JSON encoding
        answer = self._answer_storage["answer"]
        return ExecutionResult(
            outcome=outcome,
            stdout=_utf8_safe(buffer.getvalue()),
            full_traceback=_utf8_safe(full_traceback),
            llm_error=_utf8_safe(llm_error),
            final_answer=_utf8_safe(answer) if answer is not None else None
        )
