"""Bridge between the async McpClient and the blocking Sandbox.
"""

from anyio.from_thread import start_blocking_portal
from contextlib import ExitStack
from datetime import timedelta
from mcp import Tool
from mcp.types import CallToolResult, TextContent
from functools import partial
from typing import Any
from types import TracebackType
from src.mcp_server.McpClient import McpClient
from src.constants import TOOL_CALL_TIMEOUT
from src.errors import ToolError
from src.sandbox.models import ToolSpec


def get_tool_specs(mcp_tools: list[Tool]) -> list[ToolSpec]:
    spec_list: list[ToolSpec] = []
    for tool in mcp_tools:
        tool_spec = ToolSpec(name=tool.name, description=tool.description,
                             input_schema=tool.inputSchema)
        spec_list.append(tool_spec)
    return spec_list


class McpLayer:
    """
    """

    def __init__(self, server_args: list[str] | str) -> None:
        """
        """

        self._stack = ExitStack()
        try:
            self._portal = self._stack.enter_context(start_blocking_portal())
            self._client = self._stack.enter_context(
                self._portal.wrap_async_context_manager(
                    McpClient(server_args)))
            self.tools = get_tool_specs(
                self._portal.call(self._client.discover_tools))
        except BaseException:
            self._stack.close()
            raise

    def __enter__(self) -> "McpLayer":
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

    def call(self, name: str, args: dict[str, Any]) -> str:
        """
        """

        future = self._portal.start_task_soon(
            partial(
                self._client.get_session().call_tool,
                # mcp 1.x: a timedelta (2.x took seconds)
                read_timeout_seconds=timedelta(seconds=TOOL_CALL_TIMEOUT)
            ),
            name,
            args
        )
        try:
            result = future.result()
        except BaseException:
            future.cancel()
            raise

        if not isinstance(result, CallToolResult):
            raise TypeError(
                f"call_tool returned {type(result).__name__} instead of "
                "CallToolResult"
            )

        texts = []
        for block in result.content:
            if isinstance(block, TextContent):
                texts.append(block.text)
        text = "\n".join(texts)

        if result.isError:
            # the server's text only: no args (token budget)
            raise ToolError(
                text or f"tool '{name}' failed without an error message"
            )

        return text

    def close(self) -> None:
        """
        """

        self._stack.close()
