"""
"""

import threading
import sys
import signal
import subprocess
from types import TracebackType
from typing import Literal
from .errors import SandboxError
from .models import SandboxConfig, ExecutionResult, Outcome
from .protocol import Code, PARENT_INCOMING_ADAPTER
from .channel import Channel
from .constants import CHILD_CLOSE_TIMEOUT_SECONDS, HARD_TIMEOUT_GRACE_SECONDS


class Sandbox:
    """
    """

    def __init__(self, config: SandboxConfig) -> None:
        """
        """

        self._config = config
        # set here, not in _spawn_child: the numbering survives resets
        self._step = 1
        self._child: subprocess.Popen[str]
        self._channel: Channel
        self._timed_out = False
        self._spawn_child()

    def _spawn_child(self) -> None:
        """
        """

        self._child = subprocess.Popen(
            args=[
                sys.executable, "-X", "utf8", "-m",
                "sandbox.child", self._config.model_dump_json()
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            env={}
        )
        if self._child.stdout is not None and self._child.stdin is not None:
            self._channel = Channel(self._child.stdout, self._child.stdin)
        else:
            self._child.kill()
            self._child.wait()
            raise SandboxError(
                "Child process started without stdin/stdout "
                f"pipes (pid {self._child.pid}): cannot open the channel"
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
        self._child.kill()

    def _reset_message(
        self, code: int, forced: bool, code_sent: bool, timed_out: bool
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
        else:
            status = (
                "Your code was not executed; you can send it again."
            )

        return (
            f"The execution environment {cause}. {status} All variables, "
            "functions and imports from previous steps are lost; redefine "
            "anything you need."
        )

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

        self._close_child()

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

        timer.start()
        try:
            self._channel.send(Code(source=source, step=step, mode=mode))
        except BrokenPipeError:
            code_sent = False
            result = None
        else:
            code_sent = True
            result = self._channel.receive(PARENT_INCOMING_ADAPTER)
        finally:
            timer.cancel()
            timer.join()

        # TOOLCALL ATTENTION A GERER
        if isinstance(result, ExecutionResult):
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
            return result

        code, forced = self._close_child()
        self._spawn_child()

        return ExecutionResult(
            outcome=Outcome.RESET,
            llm_feedback=self._reset_message(
                code, forced, code_sent, self._timed_out
            )
        )
