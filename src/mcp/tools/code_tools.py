from mcp.server import MCPServer


def register(mcp: MCPServer) -> None:
    @mcp.tool()
    def code_tool_example() -> str:
        return "working"
