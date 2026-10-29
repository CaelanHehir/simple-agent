import asyncio
from functools import wraps
from contextlib import asynccontextmanager
from typing import Any, Callable, AsyncGenerator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from src.errors import McpError


BASE_SERVER_PATH = "src.mcp_server.mcp_server_"
HTTP_SERVER_URL = "http://127.0.0.1:8000/mcp"


def safe_connection(func: Callable) -> Callable:
    @wraps(func)
    async def connect(*args, **kwargs) -> Any:
        """ Used to catch possible errors when connecting to the MCP server """
        try:
            output = await func(*args, **kwargs)
        except Exception:
            raise McpError("An error occurred while attempting to connect to "
                           "the MCP server. If using HTTP transport, make "
                           "sure the target server is valid and currently "
                           "running.")
        return output
    return connect


class Mcp_Client:
    def __init__(self, server_type: str, transport_type: str) -> None:
        self.server_type = server_type
        self.transport_type = transport_type

        self.server_path = f"src.mcp_server.mcp_server_{server_type}"
        self.http_url = HTTP_SERVER_URL

    @asynccontextmanager
    async def _get_client_session(self) -> AsyncGenerator[ClientSession, None]:
        if self.transport_type == "stdio":
            params = StdioServerParameters(command="python",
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
        else:
            raise McpError("Encountered unsupported MCP transport type "
                           f"'{self.transport_type}'. Please use 'stdio' or "
                           "'streamable-http'.")

    @safe_connection
    async def discover_tools(self) -> str:
        async with self._get_client_session() as server:
            tools = await server.list_tools()
        return tools.tools

    @safe_connection
    async def request_tool_call(self, name: str, args: dict[Any, Any]) -> str:
        async with self._get_client_session() as server:
            output = await server.call_tool(name, args)
        formatted_output = "\n".join(c.text for c in output.content)
        return formatted_output


async def main():
    print("\n--- STDIO TESTS ---\n")
    mcp_swebench = Mcp_Client("swebench", "stdio")
    print("Swe_bench tools:")
    tools = await mcp_swebench.discover_tools()
    print(tools)
    print()

    mcp_mbpp = Mcp_Client("mbpp", "stdio")
    print("MBPP tools:")
    print(await mcp_mbpp.discover_tools())
    print()

    print("Tool call:")
    tool_used = tools[0]
    tool_name = tool_used.name
    tool_args = {"directory": "src/mcp_server", "pattern": "*.py"}
    print(await mcp_swebench.request_tool_call(tool_name, tool_args))

    print("\n--- HTTP TESTS ---\n")
    mcp_swebench = Mcp_Client("swebench", "streamable-http")
    print("Swe_bench tools:")
    try:
        print(await mcp_swebench.discover_tools())
    except McpError as e:
        print(e)
    print()


if __name__ == "__main__":
    asyncio.run(main())
