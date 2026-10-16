from mcp.server import MCPServer


def register(mcp: MCPServer) -> None:
    @mcp.resource("config://example")
    def resource_example() -> str:
        return "Example resource"
