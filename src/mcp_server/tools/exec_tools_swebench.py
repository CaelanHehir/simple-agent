from mcp.server import MCPServer
from src.errors import McpError, McpToolError
from src.mcp_server.tools.helpers import execute


def run_command(command: str, workdir: str) -> str:
    try:
        output = execute(command, workdir)
    except McpError as e:
        raise McpToolError(f"run_command('{command}', '{workdir}')", e)
    return output


def run_tests() -> str:
    pass


def get_patch() -> str:
    try:
        diff = execute("git -c core.fileMode=false diff")
    except McpError as e:
        raise McpToolError("get_patch()", e)

    return diff


def register(mcp: MCPServer) -> None:
    mcp.tool()(run_command)
    mcp.tool()(run_tests)
    mcp.tool()(get_patch)
