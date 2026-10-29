import sys
import asyncio
from functools import wraps
from httpx2 import TransportError
from contextlib import asynccontextmanager
from exceptiongroup import BaseExceptionGroup
from typing import (Any, Callable, Literal, AsyncGenerator, ParamSpec, TypeVar,
                    Awaitable)
from mcp import ClientSession, StdioServerParameters, Tool
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from src.errors import McpError


BASE_SERVER_PATH = "src.mcp_server.mcp_server_"
HTTP_SERVER_URL = "http://127.0.0.1:8000/mcp"
P = ParamSpec("P")
R = TypeVar("R")


def safe_connection(func: Callable[P, Awaitable[R]]
                    ) -> Callable[P, Awaitable[R]]:
    """ Used to catch possible errors when connecting to the MCP server """
    @wraps(func)
    async def connect(*args: P.args, **kwargs: P.kwargs) -> R:
        error_text = ("An error occurred while attempting to connect to "
                      "the MCP server. If using HTTP transport, make "
                      "sure the target server is valid and currently "
                      "running.")
        try:
            return await func(*args, **kwargs)
        except BaseExceptionGroup as eg:
            if eg.subgroup((OSError, TransportError)) is None:
                raise
            raise McpError(error_text) from eg
        except (OSError, TransportError) as e:
            raise McpError(error_text) from e
    return connect


class McpClient:
    def __init__(self, server_type: Literal["mbpp", "swebench"],
                 transport_type: Literal["stdio", "streamable-http"]) -> None:
        if transport_type not in ("stdio", "streamable-http"):
            raise ValueError(f"Unsupported transport type '{transport_type}'")
        if server_type not in ("mbpp", "swebench"):
            raise ValueError(f"Undefined MCP server '{server_type}'")

        self.server_type = server_type
        self.transport_type = transport_type

        self.server_path = f"src.mcp_server.mcp_server_{server_type}"
        self.http_url = HTTP_SERVER_URL

    @asynccontextmanager
    async def _get_client_session(self) -> AsyncGenerator[ClientSession, None]:
        if self.transport_type == "stdio":
            params = StdioServerParameters(command=sys.executable,
                                           args=["-m",
                                                 self.server_path,
                                                 self.transport_type])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as server:
                    await server.initialize()
                    yield server
        elif self.transport_type == "streamable-http":
            async with (streamable_http_client(self.http_url)
                        as (read, write)):
                async with ClientSession(read, write) as server:
                    await server.initialize()
                    yield server

    @safe_connection
    async def discover_tools(self) -> list[Tool]:
        async with self._get_client_session() as server:
            tools = await server.list_tools()
        return tools.tools

    @safe_connection
    async def request_tool_call(self, name: str,
                                args: dict[Any, Any]) -> dict | None:
        async with self._get_client_session() as server:
            output = await server.call_tool(name, args)

        if output.is_error:
            raise McpError(f"An error occurred while calling tool {name} "
                           f"with args {args}.\n{output.content[0].text}")
        return output.structured_content


async def main():
    print("\n--- STDIO TESTS ---\n")
    mcp_swebench = McpClient("swebench", "stdio")
    print("Swe_bench tools:")
    tools = await mcp_swebench.discover_tools()
    print(tools)
    print()

    mcp_mbpp = McpClient("mbpp", "stdio")
    print("MBPP tools:")
    print(await mcp_mbpp.discover_tools())
    print()

    print("Tool call:")
    tool_used = tools[0]
    tool_name = tool_used.name
    tool_args = {"directory": "src/mcp_server", "pattern": "*.py"}
    print(await mcp_swebench.request_tool_call(tool_name, tool_args))

    print("\n--- HTTP TESTS ---\n")
    mcp_swebench = McpClient("swebench", "streamable-http")
    print("Swe_bench tools:")
    try:
        print(await mcp_swebench.discover_tools())
    except McpError as e:
        print(e)
    print()


if __name__ == "__main__":
    asyncio.run(main())
