import json
import multiprocessing
from mcp.server.fastmcp import FastMCP
from src.constants import TOOL_TIMEOUT
from src.mcp_server.tools.helpers import test_sequence


def run_tests(code: str, test_list: list[str]) -> str:
    """ Checks that the submitted code passes a list of tests.

    Args:
        code: A string containing python code
        test_list: A list of python assertions the code must pass

    Returns:
        A json string containing a success boolean and an output field.

    Raises:
        None.
    """
    result = {"success": False, "output": ""}

    if not test_list:
        result["output"] = "No tests were provided."
        return json.dumps(result)

    # Runs test_sequence in a child process.
    # "spawn", not "fork": FastMCP calls this tool from a worker thread, and
    # fork copies only the calling thread; locks held by the other threads
    # stay taken forever in the child, which hangs until TOOL_TIMEOUT
    # ("Timed out after 5s." on macOS). spawn starts a fresh interpreter
    # (~0.1 s); test_sequence is module-level, so it can be sent to it.
    ctx = multiprocessing.get_context("spawn")
    receiver, sender = ctx.Pipe(False)
    proc = ctx.Process(target=test_sequence, args=(code, test_list, sender))
    proc.start()
    # Wait up to TOOL_TIMEOUT seconds for the child process output
    proc.join(TOOL_TIMEOUT)

    if proc.is_alive():
        # Process timed out
        proc.kill()
        proc.join()
        result["output"] = f"Timed out after {TOOL_TIMEOUT}s."
        return json.dumps(result)
    if not receiver.poll():
        # Process never sent a response
        result["output"] = ("No output received. The code may have resulted "
                            "in a crash.")
        return json.dumps(result)

    result = receiver.recv()
    return json.dumps(result)


def register(mcp: FastMCP) -> None:
    mcp.tool()(run_tests)
