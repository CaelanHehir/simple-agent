"""
"""

from pydantic import TypeAdapter
from typing import TextIO, TypeVar
from .models import SandboxModel


T = TypeVar("T")


class Channel:
    """
    """

    def __init__(self, in_stream: TextIO, out_stream: TextIO) -> None:
        """
        """

        self._in_stream: TextIO = in_stream
        self._out_stream: TextIO = out_stream

    def send(self, msg: SandboxModel) -> None:
        """
        """

        serialized_msg: str = msg.model_dump_json() + "\n"
        self._out_stream.write(serialized_msg)
        self._out_stream.flush()

    def receive(self, expected: TypeAdapter[T]) -> T | None:
        """
        """

        line: str = self._in_stream.readline()
        if not line:
            return None

        msg = expected.validate_json(line)

        return msg
