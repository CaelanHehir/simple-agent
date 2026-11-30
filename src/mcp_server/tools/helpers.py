import os
import shlex
import signal
import subprocess
from functools import wraps
from multiprocessing.connection import Connection
from typing import Any, Callable, Sequence
from src.errors import McpError
from src.constants import MAX_FUNCTION_OUTPUT_LENGTH


def truncate_output(func: Callable) -> Callable:
    @wraps(func)
    def truncation(*args, **kwargs) -> str:
        """ Truncates the function's output if it exceeds the character
        limit. """
        max_len = MAX_FUNCTION_OUTPUT_LENGTH
        output = func(*args, **kwargs)
        # Don't attempt to truncate non-string content
        if not isinstance(output, str):
            return output

        output_len = len(output)
        # Truncate output with explicit message
        if output_len > max_len:
            removed = output_len - max_len
            output = output[output_len - max_len:]
            output = (f"...\nOutput was truncated to fit maximum allowed "
                      f"size ({max_len}). Removed {removed} characters."
                      f"\n{output}")
        return output
    return truncation


def execute(command: str | Sequence[str], workdir: str | None = None,
            timeout: float | None = None) -> dict[str, Any]:
    """ Runs a command safely in the specified directory.

    Args:
        command: The command to execute
        workdir: The location from which to execute the command
        timeout: The maximum time to wait for the output

    Returns:
        Returns a dictionary containing the output and other useful info.
            stdout: subprocess stdout output
            stderr: subprocess stderr output
            return_code: the subprocess return code
            time_out: boolean

    Raises:
        McpToolError, if the command timed out or caused an error.
    """
    container_id = os.environ.get("DOCKER_CONTAINER_ID")

    if workdir is None:
        workdir = os.environ.get("TESTBED_PATH", ".")

    if isinstance(command, str):
        args = shlex.split(command)
    else:
        args = list(command)

    if not args:
        raise McpError("Empty command")

    try:
        if container_id:
            if not isinstance(command, str):
                cmd_str = " ".join(shlex.quote(a) for a in args)
            else:
                cmd_str = command
            env_cmd = (
                "export PATH=/opt/miniconda3/envs/testbed/bin:"
                "/opt/miniconda3/bin:$PATH; " + cmd_str
            )
            args = [
                "docker", "exec", "-w", "/testbed",
                container_id, "bash", "-c", env_cmd
            ]
            workdir = None
        proc = subprocess.Popen(
            args, cwd=workdir, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", start_new_session=True)
    except Exception as e:
        raise McpError(e)

    try:
        output, errors = proc.communicate(timeout=timeout)
        return {"stdout": output, "stderr": errors,
                "return_code": proc.returncode,
                "timed_out": False}
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        raise
    return {"stdout": None, "stderr": None,
            "return_code": proc.returncode,
            "timed_out": True}


# Helper functions for mbpp

def test_code(test: str, namespace: dict) -> dict:
    """ Runs one assertion inside a namespace containing python code. """
    try:
        exec(compile(test, "<test>", "exec"), namespace, namespace)
    except AssertionError:
        return {"status": "failed", "detail": ""}
    except BaseException as e:
        return {"status": "error", "detail": f"{type(e).__name__}: {e}"}

    return {"status": "passed", "detail": ""}


def test_sequence(code: str, test_list: list[str], conn: Connection) -> None:
    """ Runs the tests in a child process. """
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)

    ns = {}
    try:
        exec(compile(code, "<generated_code>", "exec"), ns, ns)
    except BaseException as e:
        conn.send({"success": False, "output": f"{type(e).__name__}: {e}"})
        return

    failures = []
    for number, test in enumerate(test_list, 1):
        result = test_code(test, ns)
        if result["status"] == "failed":
            failures.append(f"Test #{number} failed: {test}")
        elif result["status"] == "error":
            failures.append(f"Test #{number} raised {result['detail']} in: "
                            f"{test}")

    if failures:
        conn.send({"success": False, "output": "\n".join(failures)})
    else:
        conn.send({"success": True,
                   "output": f"Code passed all {len(test_list)} tests!"})
