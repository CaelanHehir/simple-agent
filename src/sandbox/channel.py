"""
"""

from pydantic import TypeAdapter
from typing import IO, TypeVar
from src.sandbox.models import SandboxModel


T = TypeVar("T")


class Channel:
    """
    """

    def __init__(self, in_stream: IO[str], out_stream: IO[str]) -> None:
        """
        """

        self._in_stream = in_stream
        self._out_stream = out_stream

    def send(self, msg: SandboxModel) -> None:
        """
        """

        serialized_msg = msg.model_dump_json() + "\n"
        self._out_stream.write(serialized_msg)
        self._out_stream.flush()

    def receive(self, expected: TypeAdapter[T]) -> T | None:
        """
        """

        line = self._in_stream.readline()
        if not line:
            return None

        msg = expected.validate_json(line)

        return msg

    def close(self) -> None:
        """
        """

        try:
            self._out_stream.close()
        except BrokenPipeError:
            # the reader is already gone: nothing left to tell it
            pass
        self._in_stream.close()
