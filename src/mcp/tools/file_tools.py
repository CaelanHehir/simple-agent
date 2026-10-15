from mcp.server import MCPServer


def register(mcp: MCPServer) -> None:
    @mcp.tool()
    def file_tool_example() -> str:
        return "working"
