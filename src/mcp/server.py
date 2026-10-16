import sys
from mcp.server import MCPServer
from src.errors import McpError
from src.mcp.tools import file_tools, code_tools, exec_tools
from src.mcp.prompts import mbpp_prompts, swebench_prompts
from src.mcp.resources import example_resource


def server_setup() -> MCPServer:
    """ Creates an MCP server and registers its tools, prompts, and
        resources.

    Args:
      None

    Returns:
      An MCPServer instance.

    Raises:
      None
    """
    mcp = MCPServer("Agent Smith MCP Server")

    file_tools.register(mcp)
    code_tools.register(mcp)
    exec_tools.register(mcp)

    mbpp_prompts.register(mcp)
    swebench_prompts.register(mcp)

    example_resource.register(mcp)

    return mcp


def run_server(mcp: MCPServer, transport_type: str) -> None:
    """ Runs an MCP server using the specified transport type.

    Args:
      mcp: An MCPServer instance
      transport_type: the transport type to use, either stdio or HTTP

    Returns:
      None

    Raises:
      McpError, if the provided transport type is invalid
    """
    if transport_type not in ["stdio", "streamable-http"]:
        raise McpError(f"Invalid data transfer type '{transport_type}'. "
                       "Supported types: 'stdio', 'streamable-http'.")

    mcp = server_setup()
    mcp.run(transport=transport_type)


def main() -> None:
    args = sys.argv

    if len(args) < 2:
        raise McpError("No transport type provided. "
                       "Expected: 'stdio' or 'streamable-http'.")

    transport_type = args[1].lower().strip()
    mcp = server_setup()

    run_server(mcp, transport_type)


if __name__ == "__main__":
    main()
