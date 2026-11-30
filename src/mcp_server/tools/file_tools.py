import os
import ast
import glob
import tempfile
import subprocess
from math import inf
from pathlib import Path
from mcp.server import MCPServer
from src.errors import McpToolError
from src.mcp_server.tools.helpers import truncate_output


def list_files(directory: str, pattern: str) -> list[str]:
    """ Lists files in a directory matching a given pattern.

    Args:
        directory: The directory to search through
        pattern: The file pattern to search for

    Returns:
        A list of strings containing the names of matching files.

    Raises:
        McpToolError, if no matching files were found.
    """
    testbed = os.environ.get("TESTBED_PATH")
    if testbed and directory.startswith("/testbed"):
        directory = directory.replace("/testbed", testbed, 1)
    path = Path(directory)
    matches = glob.glob(pattern, root_dir=path)
    if not matches:
        tool_used = f"list_files('{directory}', '{pattern}')"
        raise McpToolError(tool_used, "No matching files were found.")
    found = [f"{path}/{f}" for f in matches]
    return found


@truncate_output
def read_file(filepath: str, start_line: int = 0, end_line: int = inf) -> str:
    """ Read the content of a file. Uses 1-based line indexes.

    Args:
        filepath: Path to the file to read
        start_line: First line to read
        end_line: Last line to read

    Returns:
        A string containing the read content.

    Raises:
        McpToolError, if an error occurred while reading the file.
    """
    start = start_line - 1
    end = end_line - 1
    content = ""
    testbed = os.environ.get("TESTBED_PATH")
    if testbed and filepath.startswith("/testbed"):
        filepath = filepath.replace("/testbed", testbed, 1)
    path = Path(filepath)
    try:
        with open(path, "r") as fd:
            file_content = fd.readlines()
            nb_lines = len(file_content) - 1
            start = max(0, start)
            end = min(end, nb_lines)
            for i in range(start, end + 1):
                content += f"{i + 1}.\t{file_content[i]}"
    except Exception as e:
        tool_used = f"read_file('{filepath}', {start_line}, {end_line})"
        raise McpToolError(tool_used, e)
    return content


def edit_file(filepath: str, old_str: str, new_str: str) -> str:
    """ Replace the first occurrence of string in a file with a new string.
    There should be a single occurrence of old_str in the file.

    Args:
        filepath: Path to the file to edit
        old_str: The exact content to edit
        new_str: The editted content

    Returns:
        None

    Raises:
        McpToolError, if the number of occurrences of old_str is not 1, or if \
        the change would have introduced syntax or lint errors. Edits that    \
        would introduce an error in the target file are not applied.
    """
    tool_used = f"edit_file('{filepath}', '{old_str}', '{new_str}')"

    testbed = os.environ.get("TESTBED_PATH")
    if testbed and filepath.startswith("/testbed"):
        filepath = filepath.replace("/testbed", testbed, 1)
    path = Path(filepath)

    if not old_str:
        raise McpToolError(tool_used,
                           "'old_str' must not be empty.")

    file_content = path.read_text()

    count = file_content.count(old_str)
    if count == 0:
        raise McpToolError(tool_used,
                           f"Could not find '{old_str}' in {filepath}.")
    elif count > 1:
        raise McpToolError(tool_used, f"Found {count} occurrences of "
                           f"'{old_str}' in file. There should only be 1 "
                           "occurrence of the string to edit.")

    # Write to a temporary file first
    updated_content = file_content.replace(old_str, new_str)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as t:
        t.write(updated_content)
        tmp_name = t.name

    # Check for errors if the edited file is a .py
    if path.suffix == ".py":
        # Check temp file for syntax errors
        try:
            ast.parse(updated_content, tmp_name)
        except SyntaxError as e:
            error_msg = f"Edit caused '{e.msg}' error on line {e.lineno}."
            if e.text is not None:
                # Add the failing line of code with a pointer under the error
                error_msg += f"\n{e.end_lineno}.    {e.text.rstrip()}"
                if e.offset is not None:
                    pointer = (" " * (e.offset - 1)) + "^"
                    error_msg += f"\n    {pointer}"
            os.remove(tmp_name)
            raise McpToolError(tool_used, error_msg)

        # Check temp file for lint errors (only fail on newly introduced ones)
        before_lint = subprocess.run(["flake8", str(path)],
                                     capture_output=True, text=True)
        before_rules = {
            line.split(":", 3)[-1].strip()
            for line in before_lint.stdout.splitlines()
            if ":" in line
        }
        result = subprocess.run(["flake8", tmp_name],
                                capture_output=True, text=True)
        new_errors = [
            line for line in result.stdout.splitlines()
            if ":" in line and line.split(":", 3)[-1].strip() not in before_rules
        ]
        if new_errors:
            os.remove(tmp_name)
            res_output = "\n".join(new_errors)
            raise McpToolError(tool_used, "Edit introduced lint errors:"
                               f"\n{res_output}")

    # Replace original file with temp file
    os.replace(tmp_name, path)
    return f"OK: 1 replacement in {filepath} (syntax check passed)"


def register(mcp: MCPServer) -> None:
    mcp.tool()(list_files)
    mcp.tool()(read_file)
    mcp.tool()(edit_file)


if __name__ == "__main__":
    root = "src/"
    files = list_files(root, "*.py")
    print(files)

    for file in files:
        path = Path(file)
        if not path.is_dir():
            print(f"File: {file}")
            try:
                print(read_file(file, 1, 25))
            except Exception as e:
                print(e)
            print("\n")

    print("File edit test:")
    target = "test.py"
    old = "test()"
    new = "abc()"
    try:
        edit_file(target, old, new)
        print("File edit successful.")
    except Exception as e:
        print(e)
