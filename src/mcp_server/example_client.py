import sys
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from src.errors import McpError


async def display_info(server: ClientSession) -> None:
    """ Displays general server information (tools, prompts, etc...)

    Args:
      server: A ClientSession connected to an MCP server

    Returns:
      None

    Raises:
      None
    """
    # List available tools
    tools = await server.list_tools()
    print("Tools:")
    for t in tools.tools:
        print(f"Name: {t.name}")
        print(f"Args: {t.input_schema['properties']}")
        print(f"Description: {t.description}")
        print()
    print()

    # Example tool call
    t1 = tools.tools[0]
    t1_args = {"directory": "src/mcp_server", "pattern": "*.py"}
    print("Example tool call:")
    print(f"Calling tool '{t1.name}' with args {t1_args}:")
    result = await server.call_tool(t1.name, t1_args)
    print(f"Result: {result.content[0].text}")
    print("\n")

    # List prompts
    prompts = await server.list_prompts()
    print("Prompts:")
    for p in prompts.prompts:
        print(f"Name: {p.name}")
        print(f"Args: {[a.name for a in p.arguments]}")
        print(f"Description: {p.description}")
        print()
    print()

    # List resources
    resources = await server.list_resources()
    print("Resources:")
    for r in resources.resources:
        print(f"Name: {r.name}")
        print()
    print()

    # Lookup resource
    print("Resource lookup example:")
    data = await server.read_resource("config://example")
    print(f"Contents: {data.contents[0].text}")
    print()


async def start_stdio_server() -> None:
    """ Starts the MCP server in a separate process and communicates with it
        via stdio.

    Args:
      None

    Returns:
      None

    Raises:
      None
    """
    params = StdioServerParameters(command="python",
                                   args=["-m",
                                         "src.mcp_server.mcp_tools_mbpp",
                                         "stdio"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as server:
            await server.initialize()

            # Display server information
            await display_info(server)


async def contact_http_server() -> None:
    """ Communicates with a running MCP server via HTTP.

    Args:
      None

    Returns:
      None

    Raises:
      None
    """
    async with (streamable_http_client("http://127.0.0.1:8000/mcp")
                as (read, write)):
        async with ClientSession(read, write) as server:
            await server.initialize()

            # Display server information
            await display_info(server)


async def orchestrator(transport_type: str = "stdio") -> None:
    """ Communicates with an MCP server.

    Args:
      transport_type: the transport type to use, either stdio or HTTP

    Returns:
      None

    Raises:
      McpError, if unable to start or connect to the MCP server.
    """
    if transport_type == "stdio":
        try:
            await start_stdio_server()
        except Exception:
            raise McpError("Unable to start or connect to the MCP server via "
                           "stdio.")
    else:
        try:
            await contact_http_server()
        except Exception:
            raise McpError("Unable to connect to the MCP server via HTTP. "
                           "Make sure the server running.")


async def main() -> None:
    args = sys.argv

    transport_type = "stdio"
    if len(args) >= 2:
        transport_type = args[1].lower().strip()

    await orchestrator(transport_type)


if __name__ == "__main__":
    asyncio.run(main())
