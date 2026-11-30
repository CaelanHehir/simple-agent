"""
"""

import threading
import sys
import signal
import subprocess
import time
from types import TracebackType
from typing import Literal, Callable, Any
from src.errors import SandboxError
from src.sandbox.models import (
    SandboxConfig, ExecutionResult, Outcome, ToolSpec, ToolSpecs
)
from src.sandbox.parent.tool_names import (
    assign_python_names, check_required_tools, validate_tool_names
)
from src.sandbox.parent.mcp_layer import McpLayer
from src.sandbox.protocol import (
    Code, ToolCall, ToolResult, ToolOutcome, PARENT_INCOMING_ADAPTER,
    READY_ADAPTER
)
from src.sandbox.channel import Channel
from src.sandbox.parent.manual import build_manual
from src.constants import (
    CHILD_CLOSE_TIMEOUT_SECONDS, HARD_TIMEOUT_GRACE_SECONDS,
    SIGTERM_GRACE_SECONDS
)


def _no_tool_backend(name: str, args: dict[str, Any]) -> str:
    """
    """

    raise SandboxError(f"no tool backend configured to run '{name}'")


class Sandbox:
    """
    """

    def __init__(
            self,
            config: SandboxConfig,
            mcp_server: list[str] | str | None = None
    ) -> None:
        """
        `mcp_server`: a list = stdio command (argv, e.g. `shlex.split`), a
        str = HTTP URL (McpClient's convention); None = no tools. The server
        must expose every name in `config.required_tools`.
        """

        self._config = config
        self._layer: McpLayer | None = None
        self._call_fn: Callable[[str, dict[str, Any]], str] = _no_tool_backend
        self._tools: list[ToolSpec] = []
        self._server_names: dict[str, str] = {}

        self._step = 1
        self._child: subprocess.Popen[str]
        self._channel: Channel
        self._timed_out = False
        self._pending_note = ""

        # __exit__ never runs if __init__ raises: close the layer here
        try:
            server_tools: list[ToolSpec] = []
            if mcp_server is not None:
                self._layer = McpLayer(mcp_server)
                server_tools = self._layer.tools
                self._call_fn = self._layer.call
            check_required_tools(server_tools, config.required_tools)
            # the child and the manual only see Python names; `_run_tool`
            # translates back with `_server_names` (python -> server name)
            self._tools, self._server_names = assign_python_names(
                server_tools, config
            )
            # safety net: after renaming, a failure here is our bug
            validate_tool_names(self._tools, self._config)
            self._manual = build_manual(self._config, self._tools)
            self._spawn_child()
        except BaseException:
            if self._layer is not None:
                self._layer.close()
            raise

    @property
    def manual(self) -> str:
        """
        """

        return self._manual

    def _spawn_child(self) -> None:
        """
        """

        try:
            self._child = subprocess.Popen(
                args=[
                    sys.executable, "-X", "utf8", "-m",
                    "src.sandbox.child", self._config.model_dump_json(),
                    ToolSpecs(tools=self._tools).model_dump_json()
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                encoding="utf-8",
                env={},
                start_new_session=True
            )
        except OSError as e:
            raise SandboxError(
                f"Cannot start the sandbox child process: {e}"
            ) from e
        if self._child.stdout is not None and self._child.stdin is not None:
            self._channel = Channel(self._child.stdout, self._child.stdin)
        else:
            self._child.kill()
            self._child.wait()
            raise SandboxError(
                "Child process started without stdin/stdout "
                f"pipes (pid {self._child.pid}): cannot open the channel"
            )

        # handshake: EOF = died before reporting (traceback on stderr)
        ready = self._channel.receive(READY_ADAPTER)
        if ready is None or ready.error is not None:
            # don't trust a failed child to exit by itself
            code, _ = self._close_child()
            detail = (
                f":\n{ready.error}" if ready is not None else "; see stderr"
            )
            raise SandboxError(
                f"Sandbox child failed to start (exit code {code}){detail}"
            )

    def _close_child(self) -> tuple[int, bool]:
        """
        """

        # EOF on the child's stdin: it leaves its loop and exits 0
        self._channel.close()
        try:
            code = self._child.wait(timeout=CHILD_CLOSE_TIMEOUT_SECONDS)
            return (code, False)
        except subprocess.TimeoutExpired:
            # still busy (not reading): force it, then reap it
            self._child.kill()
            code = self._child.wait()
            return (code, True)

    def _on_hard_timeout(self) -> None:
        """
        """

        self._timed_out = True
        # SIGTERM first: the child sends its partial stdout, then dies.
        # Still alive after the grace (stuck in C code, or idle) → kill
        self._child.terminate()
        try:
            self._child.wait(timeout=SIGTERM_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            self._child.kill()

    def _reset_message(
        self, code: int, forced: bool, code_sent: bool, timed_out: bool,
        has_output: bool = False
    ) -> str:
        """
        """

        # checked first: our own kill also shows up as SIGKILL in `code`
        if timed_out:
            cause = (
                "was stopped because your code ran longer than "
                f"{self._config.max_execution_time_seconds} seconds, and "
                "was restarted"
            )
        elif forced:
            cause = "stopped responding and was restarted"
        elif code < 0:
            try:
                sig_name = signal.Signals(-code).name
            except ValueError:
                # signal number unknown to this platform's enum
                sig_name = f"signal {-code}"
            cause = f"was killed ({sig_name}) and restarted"
        else:
            cause = f"exited unexpectedly (exit code {code}) and was restarted"

        if code_sent:
            status = (
                "Your code may have partly run before that: any side "
                "effects (files written, ...) may have happened."
            )
            if has_output:
                status += " Any output printed before that is shown above."
        else:
            status = (
                "Your code was not executed; you can send it again."
            )

        return (
            f"The execution environment {cause}. {status} All variables, "
            "functions and imports from previous steps are lost; redefine "
            "anything you need."
        )

    def _deliver_pending_note(
        self, result: ExecutionResult
    ) -> ExecutionResult:
        """
        """

        note = self._pending_note
        self._pending_note = ""
        # a RESET already says the environment was restarted: no stacking
        if not note or result.outcome == Outcome.RESET:
            return result
        # the note is about an earlier step: it comes first
        separator = "\n\n" if result.llm_feedback else ""
        result.llm_feedback = note + separator + result.llm_feedback
        separator = "\n\n" if result.full_traceback else ""
        result.full_traceback = note + separator + result.full_traceback
        return result

    def __enter__(self) -> "Sandbox":
        """"""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None
    ) -> None:
        """"""

        self.close()

    def close(self) -> None:
        """Stop the child, then the MCP server (reverse of `__init__`)."""

        try:
            self._close_child()
        finally:
            if self._layer is not None:
                self._layer.close()
                self._layer = None

    def _run_tool(self, call: ToolCall) -> ToolResult:
        """
        """

        # never forward a name just because the child asked
        server_name = self._server_names.get(call.name)
        if server_name is None:
            return ToolResult(
                outcome=ToolOutcome.UNAVAILABLE,
                id=call.id
                )
        try:
            result = self._call_fn(server_name, call.args)
        except Exception as e:
            return ToolResult(
                outcome=ToolOutcome.TOOL_ERROR,
                content=str(e),
                id=call.id
            )

        if not isinstance(result, str):
            return ToolResult(
                outcome=ToolOutcome.TOOL_ERROR,
                content=(
                    f"Tool '{call.name}' returned {type(result).__name__} "
                    "instead of str"
                ),
                id=call.id
            )

        return ToolResult(
            outcome=ToolOutcome.SUCCESS,
            content=result,
            id=call.id
        )

    def execute(
        self,
        source: str,
        mode: Literal["exec", "single"] = "exec"
    ) -> ExecutionResult:
        """
        """

        # increment step and spawn hard timer
        step = self._step
        self._step += 1
        self._timed_out = False
        timer_interval: float = self._config.max_execution_time_seconds
        timer_interval += HARD_TIMEOUT_GRACE_SECONDS
        timer = threading.Timer(
            interval=timer_interval,
            function=self._on_hard_timeout
        )

        deadline = time.monotonic() + timer_interval
        timer.start()
        # True while the timer is stopped for a tool call
        timer_paused = False
        try:
            self._channel.send(Code(source=source, step=step, mode=mode))
        except BrokenPipeError:
            code_sent = False
            result = None
        else:
            code_sent = True
            try:
                while True:
                    result = self._channel.receive(PARENT_INCOMING_ADAPTER)
                    if isinstance(result, ExecutionResult | None):
                        break
                    # measured before pausing: a Ctrl-C from here on finds it
                    time_left = deadline - time.monotonic()
                    timer_paused = True
                    timer.cancel()
                    timer.join()
                    if self._timed_out:
                        result = None
                        break
                    tool_result = self._run_tool(result)
                    try:
                        timer = threading.Timer(
                            interval=time_left,
                            function=self._on_hard_timeout
                        )
                        deadline = time.monotonic() + time_left
                        timer.start()
                        timer_paused = False
                        self._channel.send(tool_result)
                    except BrokenPipeError:
                        result = None
                        break
            except KeyboardInterrupt:
                if timer_paused:
                    timer.cancel()
                    timer.join()
                    if not self._timed_out:
                        timer = threading.Timer(
                            interval=time_left,
                            function=self._on_hard_timeout
                        )
                        timer.start()
                self._child.send_signal(signal.SIGINT)
                try:
                    while True:
                        drained = self._channel.receive(
                            PARENT_INCOMING_ADAPTER
                            )
                        if isinstance(drained, ExecutionResult | None):
                            break
                except KeyboardInterrupt:
                    # second Ctrl-C: the code ignored the first one
                    self._child.kill()
                    drained = None
                if self._timed_out or drained is None:
                    self._close_child()
                    self._spawn_child()
                    self._pending_note = (
                        "The previous step was interrupted and the execution "
                        "environment was restarted. All variables, functions "
                        "and imports from previous steps are lost; redefine "
                        "anything you need."
                    )
                raise
        finally:
            timer.cancel()
            timer.join()

        # a RESET from the child = its last words after our SIGTERM
        if (
            isinstance(result, ExecutionResult)
            and result.outcome != Outcome.RESET
        ):
            if self._timed_out:
                self._close_child()
                self._spawn_child()
                note = (
                    "The result of this step is complete, but the execution "
                    "environment was restarted right after it. All variables, "
                    "functions and imports from previous steps are lost; "
                    "redefine anything you need."
                )
                # one blank line between an existing traceback and the note
                feedback = result.llm_feedback.rstrip("\n")
                separator = "\n\n" if feedback else ""
                result.llm_feedback = feedback + separator + note
                full_traceback = result.full_traceback.rstrip("\n")
                separator = "\n\n" if full_traceback else ""
                result.full_traceback = full_traceback + separator + note
            return self._deliver_pending_note(result)

        partial_stdout = (
            result.stdout if isinstance(result, ExecutionResult) else ""
        )
        code, forced = self._close_child()
        self._spawn_child()

        message = self._reset_message(
            code, forced, code_sent, self._timed_out,
            has_output=bool(partial_stdout)
        )
        return self._deliver_pending_note(ExecutionResult(
            outcome=Outcome.RESET,
            stdout=partial_stdout,
            full_traceback=message,
            llm_feedback=message
        ))
