"""
"""

import sys
import subprocess
from types import TracebackType
from .errors import SandboxError
from .models import SandboxConfig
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
                f"pipes {self._child.pid}: cannot open the channel"
            )

    def _close_child(self) -> None:
        """
        """

        # EOF on the child's stdin: it leaves its loop and exits 0
        self._channel.close()
        try:
            self._child.wait(timeout=CHILD_CLOSE_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            # still busy (not reading): force it, then reap it
            self._child.kill()
            self._child.wait()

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
