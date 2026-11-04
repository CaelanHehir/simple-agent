from mcp.server.fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.resource("config://example")
    def resource_example() -> str:
        return "Example resource"
