import os
from mcp.server.fastmcp import FastMCP
from src.constants import TOOL_TIMEOUT
from src.errors import McpError, McpToolError
from src.mcp_server.tools.helpers import (
    execute,
    get_testbed_root,
    resolve_testbed_path,
    truncate_output,
)


@truncate_output
def run_command(command: str, workdir: str | None = None) -> str:
    """ Runs a specified command from within the specified directory.

    Args:
        command: The command to execute
        workdir: The location from which to execute the command

    Returns:
        A string containing the command's output.

    Raises:
        McpToolError, if the command timed out or caused an error.
    """
    tool_used = f"run_command('{command}', '{workdir}')"
    if workdir is None:
        resolved_workdir = str(get_testbed_root())
    else:
        resolved_workdir = str(resolve_testbed_path(workdir, tool_used))
    try:
        result = execute(command, resolved_workdir, TOOL_TIMEOUT)
    except McpError as e:
        raise McpToolError(tool_used, str(e))
    if result["timed_out"]:
        raise McpToolError(tool_used, f"Timed out after {TOOL_TIMEOUT}s")

    return f"stdout: {result['stdout']}\nstderr: {result['stderr']}"


@truncate_output
def run_tests() -> str:
    """ Executes the evaluation script.

    Args:
        None

    Returns:
        The evaluation script's output.

    Raises:
        McpToolError, if an error occurred while attempting to run the script.
    """
    testbed = str(get_testbed_root())
    script = "/eval.sh" if os.environ.get("DOCKER_CONTAINER_ID") else "eval.sh"
    if not os.environ.get("DOCKER_CONTAINER_ID"):
        if not os.path.isfile(os.path.join(testbed, script)):
            return "ERROR: no eval script configured (eval.sh missing)."
    try:
        result = execute(["bash", script], testbed, TOOL_TIMEOUT)
    except McpError as e:
        raise McpToolError("run_tests()", str(e)) from e
    if result["timed_out"]:
        raise McpToolError("run_tests()", f"Timed out after {TOOL_TIMEOUT}s")

    return f"stderr: {result['stderr']}\nstdout: {result['stdout']}"


def get_patch() -> str:
    """ Runs 'git -c core.fileMode=false diff' to get a git diff.

    Args:
        None

    Returns:
        A string containing the diff.

    Raises:
        McpToolError, if the command was not able to be executed.
    """
    workdir = str(get_testbed_root())
    try:
        git_add_result = execute(
            "git -c safe.directory=/tnc/testbed add -N -- .", workdir
        )
        if git_add_result["return_code"] != 0:
            raise McpError("Failed to add unstaged files: "
                           f"{git_add_result['stderr']}")
        patch_result = execute(
            "git -c safe.directory=/tnc/testbed -c core.fileMode=false diff",
            workdir,
        )
        if patch_result["return_code"] != 0:
            raise McpError("Failed to retrieve git diff: "
                           f"{patch_result['stderr']}")
    except McpError as e:
        raise McpToolError("get_patch()", str(e))

    if not patch_result["stdout"]:
        return "No changes made."
    return str(patch_result["stdout"])


def register(mcp: FastMCP) -> None:
    mcp.tool()(run_command)
    mcp.tool()(run_tests)
    mcp.tool()(get_patch)
