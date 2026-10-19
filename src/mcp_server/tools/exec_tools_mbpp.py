from mcp.server import MCPServer


def run_command(command: str, workdir: str) -> str:
    pass


def run_tests(code: str, test_list: str) -> str:
    pass


def get_patch() -> str:
    pass


def register(mcp: MCPServer) -> None:
    mcp.tool()(run_command)
    mcp.tool()(run_tests)
    mcp.tool()(get_patch)
