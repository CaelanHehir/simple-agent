import os
import asyncio
from functools import wraps
from contextlib import AsyncExitStack
from mcp.shared.exceptions import McpError as SdkMcpError
from exceptiongroup import BaseExceptionGroup
from httpx import TransportError, UnsupportedProtocol
from mcp import Tool, ClientSession, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client
from mcp.client.stdio import stdio_client, get_default_environment
from typing import Any, Callable, ParamSpec, TypeVar, Awaitable, Concatenate
from src.sandbox.models import ToolSpec
from src.constants import MCP_CONNECT_TIMEOUT
from src.errors import McpError, McpClientError


T = TypeVar("T")
P = ParamSpec("P")
R = TypeVar("R")
AsyncMethod = Callable[Concatenate[T, P], Awaitable[R]]


def get_tool_specs(mcp_tools: list[Tool]) -> list[ToolSpec]:
    spec_list: list[ToolSpec] = []
    for tool in mcp_tools:
        tool_spec = ToolSpec(name=tool.name, description=tool.description,
                             input_schema=tool.inputSchema)
        spec_list.append(tool_spec)
    return spec_list


def safe_connection(func: AsyncMethod[T, P, R]) -> AsyncMethod[T, P, R]:
    """ Used to catch possible errors when connecting to the MCP server """
    @wraps(func)
    async def safe_connect(
        self: T, /, *args: P.args, **kwargs: P.kwargs
    ) -> R:
        error_text = ("An unexpected error occurred while attempting to "
                      "connect to the MCP server.")
        try:
            return await func(self, *args, **kwargs)
        except BaseExceptionGroup as eg:
            if eg.subgroup((OSError, TransportError,
                            UnsupportedProtocol)) is None:
                raise
            raise McpClientError(error_text) from eg
        except (TimeoutError, asyncio.TimeoutError) as e:
            raise McpClientError(f"{error_text} (connection timeout)") from e
        except RuntimeError as e:
            if "Attempted to exit cancel scope in a different task" in str(e):
                raise McpClientError(error_text) from e
            raise
        except (OSError, TransportError, UnsupportedProtocol,
                SdkMcpError) as e:
            raise McpClientError(error_text) from e
    return safe_connect


class McpClient:
    """Client class for connecting to and interacting with an MCP server.

    This class manages transport selection (STDIO or streamable HTTP),
    connection lifecycle, tool discovery, and tool invocation.

    Attributes:
        server_args (list[str]): The command and arguments used to connect to \
        a MCP server via STDIO.
        server_args (str): The MCP server's url, used to connect via HTTP.

    Raises:
        McpClientError: If server configuration is invalid or \
        connection/setup fails.
    """
    def __init__(self, server_args: list[str] | str) -> None:
        if isinstance(server_args, str):
            if not server_args.startswith(("http://", "https://")):
                raise McpClientError("Invalid HTTP URL. The streamable-http "
                                     "transport requires an URL starting with "
                                     "'http://' or 'https://'.")
            self.transport_type = "streamable-http"
            self.http_url = server_args
        elif isinstance(server_args, list):
            self.transport_type = "stdio"
            if any(not isinstance(arg, str) for arg in server_args):
                raise McpClientError("Invalid STDIO server configuration: "
                                     f"{server_args}. Expected format: "
                                     "'<executable> <arguments>'.\n"
                                     "Example: python mcp_tools_swebench.py")
            try:
                self.executable = server_args[0]
                self.args = server_args[1:]
            except IndexError:
                raise McpClientError("Invalid STDIO server configuration: "
                                     f"{server_args}. Expected format: "
                                     "'<executable> <arguments>'.\n"
                                     "Example: python mcp_tools_swebench.py")
        else:
            raise McpClientError("Invalid server config. Expected 'str' or "
                                 "'list[str]'.")

        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    @safe_connection
    async def connect(self) -> None:
        if self._session is not None:
            return

        stack = AsyncExitStack()
        try:
            if self.transport_type == "stdio":
                env = {**get_default_environment(),
                       **{k: os.environ[k] for k in
                          ("DOCKER_HOST", "DOCKER_CONFIG",
                           "DOCKER_CONTAINER_ID", "TESTBED_PATH")
                           if k in os.environ}}
                params = StdioServerParameters(command=self.executable,
                                               args=self.args,
                                               env=env)
                context = stdio_client(params)
                read, write = await stack.enter_async_context(context)
            else:
                context = streamable_http_client(self.http_url)
                # No asyncio.wait_for here: on 3.10 it runs its argument in a
                # new task, so the transport's anyio task group would be
                # entered in that task and exited by close() in another one
                # ("Attempted to exit cancel scope in a different task").
                # Entering does no network I/O anyway: the timeout that
                # matters is the one on session.initialize() below.
                read, write, _ = await stack.enter_async_context(context)

            session_instance = ClientSession(read, write)
            session = await stack.enter_async_context(session_instance)
            await asyncio.wait_for(session.initialize(),
                                   timeout=MCP_CONNECT_TIMEOUT)

        except BaseException:
            await stack.aclose()
            raise
        self._stack = stack
        self._session = session

    async def close(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = None
        self._session = None

    async def __aenter__(self) -> "McpClient":
        await self.connect()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    def get_session(self) -> ClientSession:
        if self._session is None:
            raise McpClientError("Client is not connected to an MCP server. "
                                 "Use the 'connect()' method, or 'async with "
                                 "McpClient(...) as ...' before making "
                                 "requests.")
        return self._session

    @safe_connection
    async def discover_tools(self) -> list[Tool]:
        server = self.get_session()
        tools = await server.list_tools()
        return tools.tools

    @safe_connection
    async def request_tool_call(
        self, name: str, args: dict[Any, Any]
    ) -> dict[str, Any] | None:
        server = self.get_session()
        output = await server.call_tool(name, args)
        if output.isError:
            raise McpClientError("An error occurred while calling tool "
                                 f"{name} with args {args}.\n"
                                 f"{output.structuredContent}")
        return output.structuredContent


async def main() -> None:
    swebench_server_args = ["python", "mcp_tools_swebench.py"]
    # mbpp_server = "src.mcp_server.mcp_server_mbpp"
    # http_server = "http://127.0.0.1:8000/mcp"

    print("\n--- STDIO TESTS ---\n")
    try:
        mcp_swebench = McpClient(swebench_server_args)
        await mcp_swebench.connect()
        print("Swe_bench tools:")
        tools = await mcp_swebench.discover_tools()
        print(tools)
    except McpError as e:
        print(e)
        return
    print()

    # mcp_mbpp = McpClient("mbpp", "stdio", mbpp_server)
    # await mcp_mbpp.connect()
    # print("MBPP tools:")
    # print(await mcp_mbpp.discover_tools())
    # print()
    # await mcp_mbpp.close()

    # print("\n--- HTTP TESTS ---\n")
    # mcp_swebench_http = McpClient("swebench", "streamable-http", http_server)

    # print("Swe_bench tools:")
    # try:
    #     await mcp_swebench_http.connect()
    #     print(await mcp_swebench_http.discover_tools())
    # except McpError as e:
    #     print(e)
    # print()
    # await mcp_swebench_http.close()

    print("\n--- TOOL CALLING TESTS ---\n")
    tool_name = "list_files"
    tool_args: dict[str, Any] = {
        "directory": "src/mcp_server",
        "pattern": "*",
    }
    print(f"Calling {tool_name}...")
    try:
        output = await mcp_swebench.request_tool_call(tool_name, tool_args)
    except McpError as e:
        print(e)
        return
    if output is not None:
        print(output["result"])
    print()

    tool_name = "run_command"
    tool_args = {"command": "ls -A", "workdir": None}
    print(f"Calling {tool_name}...")
    try:
        output = await mcp_swebench.request_tool_call(tool_name, tool_args)
    except McpError as e:
        print(e)
        return
    if output is not None:
        print(output["result"])
    print()

    # tool_name = "get_patch"
    # tool_args = {}
    # print(f"Calling {tool_name}...")
    # output = await mcp_swebench.request_tool_call(tool_name, tool_args)
    # print(output["result"])
    # print()

    await mcp_swebench.close()

if __name__ == "__main__":
    asyncio.run(main())
