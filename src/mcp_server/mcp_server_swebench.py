import sys
import asyncio
from src.errors import McpError
from mcp.server.fastmcp import FastMCP
from src.mcp_server.prompts import swebench_prompts
from src.mcp_server.resources import example_resource
from src.mcp_server.tools import exec_tools_swebench, file_tools, code_tools
import os


def server_setup() -> FastMCP:
    """ Creates an MCP server and registers its tools, prompts, and
        resources.

    Args:
      None

    Returns:
      An FastMCP instance.

    Raises:
      None
    """
    mcp = FastMCP("Simple Agent MCP Server", log_level="WARNING")

    file_tools.register(mcp)
    code_tools.register(mcp)
    exec_tools_swebench.register(mcp)

    swebench_prompts.register(mcp)

    example_resource.register(mcp)

    return mcp


def run_server(mcp: FastMCP, transport_type: str = "stdio") -> None:
    """ Runs an MCP server using the specified transport type.

    Args:
      mcp: An FastMCP instance
      transport_type: the transport type to use, either stdio or HTTP

    Returns:
      None

    Raises:
      McpError, if the provided transport type is invalid
    """
    if transport_type not in ["stdio", "streamable-http"]:
        raise McpError(f"Invalid data transfer type '{transport_type}'. "
                       "Supported types: 'stdio', 'streamable-http'.")

    try:
        # FastMCP.run wants a Literal: the check above only narrows at
        # runtime, so pick the literal explicitly
        mcp.run(transport="stdio" if transport_type == "stdio"
                else "streamable-http")
    except asyncio.exceptions.CancelledError:
        pass


def main() -> None:
    args = sys.argv
    testbed = os.environ.get("TESTBED_PATH")
    if testbed and os.path.isdir(testbed):
        os.chdir(testbed)
    if len(args) > 1:
        transport_type = args[1].lower().strip()
    else:
        transport_type = "stdio"

    mcp = server_setup()
    run_server(mcp, transport_type)


if __name__ == "__main__":
    main()
