import os
import signal
import subprocess
from functools import wraps
from typing import Any, Callable
from src.errors import McpError
from src.constants import MAX_FUNCTION_OUTPUT_LENGTH


def truncate_output(func: Callable) -> Callable:
    @wraps(func)
    def truncation(*args, **kwargs) -> Any:
        max_len = MAX_FUNCTION_OUTPUT_LENGTH
        output = func(*args, **kwargs)
        # Don't attempt to truncate non-string content
        if not isinstance(output, str):
            return output

        output_len = len(output)
        # Truncate output with explicit message
        if output_len > max_len:
            output = output[0:max_len - 1]
            removed = output_len - max_len
            output += ("...\nOutput was truncated to fit maximum allowed "
                       f"size ({max_len}). Removed {removed} characters.")
        return output
    return truncation


def execute(command: str, workdir: str = ".",
            timeout: float | None = None) -> str:
    try:
        proc = subprocess.Popen(
            command, cwd=workdir, shell=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", start_new_session=True)
    except Exception as e:
        raise McpError(e)

    try:
        output, errors = proc.communicate(timeout=timeout)
        return (f"stdout: {output}\nstderr: {errors}\n"
                f"return code {proc.returncode}")
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return ("Process timed out, no output received.")
