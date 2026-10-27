"""
"""

import sys
import signal
import subprocess
from types import TracebackType
from typing import Literal
from .errors import SandboxError
from .models import SandboxConfig, ExecutionResult, Outcome
from .protocol import Code, PARENT_INCOMING_ADAPTER
from .channel import Channel
from .constants import CHILD_CLOSE_TIMEOUT_SECONDS


class Sandbox:
    """
    """

    def __init__(self, config: SandboxConfig) -> None:
        """
        """

        self._config = config
        self._child: subprocess.Popen[str]
        self._channel: Channel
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

    def _reset_message(self, code: int, forced: bool) -> str:
        """
        """

        if forced:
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

        return (
            f"The execution environment {cause}. All variables, functions "
            "and imports from previous steps are lost; redefine anything "
            "you need."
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

        self._channel.send(Code(source=source, mode=mode))

        result = self._channel.receive(PARENT_INCOMING_ADAPTER)

        # TOOLCALL ATTENTION A GERER
        if isinstance(result, ExecutionResult):
            return result

        code, forced = self._close_child()
        self._spawn_child()

        return ExecutionResult(
            outcome=Outcome.RESET,
            llm_error=self._reset_message(code, forced)
        )
