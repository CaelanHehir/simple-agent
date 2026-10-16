from mcp.server import MCPServer


def register(mcp: MCPServer) -> None:
    @mcp.tool()
    def exec_tool_example() -> str:
        """ Placeholder function for swe-bench

        Args:
          None

        Returns:
          Example output

        Raises:
          None
        """
        return "working"
