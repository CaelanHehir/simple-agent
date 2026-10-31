"""
"""

import os
import traceback
import io
import signal
import sys
from contextlib import redirect_stdout
from typing import Literal, Any
from types import FrameType
from .channel import Channel
from .errors import FinalAnswer, ExecutionTimeout, ExecutionInterrupted
from .models import SandboxConfig, ExecutionResult, Outcome
from .protocol import ToolCall, ToolOutcome, TOOL_RESULT_ADAPTER
from .namespace import build_namespace
from .constants import PROTOCOL_ERROR_EXIT_CODE, TOOL_ERROR_PREFIX


class SandboxWorker:
    """
    """

    def __init__(
            self,
            config: SandboxConfig,
            tools: list[dict[str, Any]],
            io_channel: Channel
    ) -> None:
        """
        """

        self._sources: dict[str, list[str]] = {}
        self._io_channel: Channel = io_channel
        self._config = config
        self._halted: bool = False
        self._running: bool = False
        # current step's stdout: read by sigterm_handler
        self._buffer: io.StringIO = io.StringIO()
        # one call in flight at a time: the id only checks the reply
        self._tool_call_id: int = 0

        # TEMPORARY (item 12): stands in for list_tools() until item 10.
        # Same shape as an MCP Tool (name, description, inputSchema).
        fake_tools: list[dict[str, Any]] = [
            {
                "name": "run_tests",
                "description": "Checks that the submitted code passes a "
                               "list of tests.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string"},
                        "test_list": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["code", "test_list"],
                },
            },
            {
                "name": "echo",
                "description": "Returns its message, repeated `times` "
                               "times.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "message": {"type": "string"},
                        "times": {"type": "integer", "default": 1},
                    },
                    "required": ["message"],
                },
            },
        ]

        n_s, a_s = build_namespace(config, fake_tools, self._call_tool)
        self._namespace: dict[str, Any] = n_s
        self._answer_storage: dict[str, Any] = a_s

    def sigint_handler(self, signum: int, frame: FrameType | None) -> Any:
        """
        """

        if not self._running:
            return
        raise ExecutionInterrupted()

    def sigalrm_handler(self, signum: int, frame: FrameType | None) -> Any:
        """
        """

        self._halted = True
        raise ExecutionTimeout()

    def sigterm_handler(self, signum: int, frame: FrameType | None) -> Any:
        """
        """

        # idle: the parent will kill() after the grace if it meant it
        if not self._running:
            return
        # the parent's hard timeout: send the partial stdout, then die.
        # Best effort: a send can fail here (pipe gone, or the signal landed
        # in the middle of another write on the channel)
        try:
            self._io_channel.send(ExecutionResult(
                outcome=Outcome.RESET,
                stdout=self._buffer.getvalue()
            ))
        except BaseException:
            pass
        # die from the signal itself (exit code -SIGTERM for the parent),
        # like Python does for an uncaught KeyboardInterrupt
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTERM)
        os._exit(1)

    def _build_compile_id(self, step: int) -> str:
        """
        """

        return f"<sandbox-{step}>"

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

    def _call_tool(self, name: str, args: dict[str, Any]) -> str:
        """
        """

        self._tool_call_id += 1
        call = ToolCall(name=name, args=args, id=self._tool_call_id)
        remaining, _ = signal.setitimer(signal.ITIMER_REAL, 0)
        try:
            self._io_channel.send(call)
            result = self._io_channel.receive(TOOL_RESULT_ADAPTER)
        finally:
            signal.setitimer(signal.ITIMER_REAL, remaining)
        if result is None:
            os._exit(0)
        if result.id != call.id:
            # out of sync = our bug: os._exit can't be caught by the LLM's
            # code; the parent sees EOF, resets and respawns a clean pipe
            print(
                f"[sandbox.child] protocol error: tool call '{name}' sent "
                f"id {call.id}, received a result for id {result.id}",
                file=sys.stderr, flush=True
            )
            os._exit(PROTOCOL_ERROR_EXIT_CODE)
        match result.outcome:
            case ToolOutcome.SUCCESS:
                return result.content
            case ToolOutcome.TOOL_ERROR:
                return TOOL_ERROR_PREFIX + result.content
            case ToolOutcome.UNAVAILABLE:
                return (
                    f"{TOOL_ERROR_PREFIX}Tool '{name}' is not available "
                    "right now."
                )

    def execute(
            self,
            source: str,
            step: int,
            mode: Literal["exec", "single"] = "exec"
            ) -> ExecutionResult:
        """
        """

        # reset
        self._answer_storage["answer"] = None
        self._halted = False

        # check if the code syntax is correct
        compile_id = self._build_compile_id(step)
        self._sources[compile_id] = source.split("\n")
        try:
            code_obj = compile(source, compile_id, mode)
        except (ValueError, SyntaxError) as e:
            return ExecutionResult(
                outcome=Outcome.COMPILE,
                full_traceback="".join(traceback.format_exception(e)),
                llm_feedback="".join(
                    traceback.format_exception_only(type(e), e))
            )

        # create the stdout buffer
        buffer = io.StringIO()
        self._buffer = buffer
        full_traceback = ""
        llm_feedback = ""
        outcome = Outcome.SUCCESS

        # exec the code
        try:
            try:
                self._running = True
                signal.setitimer(
                    signal.ITIMER_REAL,
                    self._config.max_execution_time_seconds
                )
                with redirect_stdout(buffer):
                    exec(code_obj, self._namespace)
            finally:
                self._running = False
                signal.setitimer(signal.ITIMER_REAL, 0)
        except FinalAnswer:
            pass
        except ExecutionTimeout:
            pass
        except ExecutionInterrupted:
            pass
        except Exception as e:
            outcome = Outcome.RUNTIME
            full_traceback = "".join(traceback.format_exception(e))
            llm_feedback = self._format_user_traceback(e)

        # check timeout
        if self._halted:
            outcome = Outcome.HALTED
            note = (
                "Your code was stopped because it ran longer than "
                f"{self._config.max_execution_time_seconds} seconds. Any "
                "output printed before that is shown above. Variables, "
                "functions and imports defined before the timeout are kept, "
                "but anything being modified at that moment may be incomplete."
            )
            # one blank line between an existing traceback and the note
            llm_feedback = llm_feedback.rstrip("\n")
            separator = "\n\n" if llm_feedback else ""
            llm_feedback = llm_feedback + separator + note
            full_traceback = full_traceback.rstrip("\n")
            separator = "\n\n" if full_traceback else ""
            full_traceback = full_traceback + separator + note
        # check answer
        if self._answer_storage["answer"] is not None:
            outcome = Outcome.SUCCESS
            llm_feedback = ""

        # runtime strings are made JSON-safe by the model (Utf8Str)
        return ExecutionResult(
            outcome=outcome,
            stdout=buffer.getvalue(),
            full_traceback=full_traceback,
            llm_feedback=llm_feedback,
            final_answer=self._answer_storage["answer"]
        )
