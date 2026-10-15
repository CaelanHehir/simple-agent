from mcp.server import MCPServer
from tools import file_tools, code_tools, exec_tools


def server_setup() -> MCPServer:
    mcp = MCPServer("Agent Smith MCP Server")

    file_tools.register(mcp)
    code_tools.register(mcp)
    exec_tools.register(mcp)

    return mcp


def main() -> None:
    mcp = server_setup()
    mcp.run()


if __name__ == "__main__":
    main()
