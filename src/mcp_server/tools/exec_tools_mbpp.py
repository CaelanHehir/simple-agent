from mcp.server import MCPServer


def run_tests(code: str, test_list: str) -> str:
    pass


def register(mcp: MCPServer) -> None:
    mcp.tool()(run_tests)
