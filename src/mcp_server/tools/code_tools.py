import os
import ast
import jedi
import glob
from pathlib import PurePosixPath
from mcp.server.fastmcp import FastMCP
from src.errors import McpToolError
from src.mcp_server.tools.helpers import (
    get_testbed_root,
    resolve_testbed_path,
    to_virtual_path,
    truncate_output,
)


@truncate_output
def search_code(pattern: str, file_pattern: str) -> str:
    """ Search for a specific reference in files following a certain pattern.

    Args:
        pattern: The reference pattern to look for. Regexes not supported.
        file_pattern: The type of file to search through

    Returns:
        A string containing all found occurrences of 'pattern' in the \
        corresponding files, or "No matches found.".

    Raises:
        McpToolError, if 'file_pattern' is outside the testbed.
    """
    tool_used = f"search_code('{pattern}', '{file_pattern}')"
    matches = ""
    root = get_testbed_root()
    posix = PurePosixPath(file_pattern)

    if posix == PurePosixPath("/testbed"):
        rel_pattern = "**/*"
    elif posix.is_absolute():
        try:
            rel_pattern = str(posix.relative_to("/testbed"))
        except ValueError:
            try:
                rel_pattern = str(posix.relative_to(root.as_posix()))
            except ValueError:
                raise McpToolError(
                    tool_used,
                    f"Access denied: '{file_pattern}' is outside the testbed."
                )
    else:
        rel_pattern = file_pattern
        if "/" not in rel_pattern and not rel_pattern.startswith("**"):
            rel_pattern = f"**/{rel_pattern}"

    files = glob.glob(rel_pattern, root_dir=root, recursive=True)
    for file in files:
        file_path = (root / file).resolve()
        if not file_path.is_relative_to(root) or not file_path.is_file():
            continue
        try:
            with open(file_path, "r", errors="replace") as fd:
                file_content = fd.readlines()
                nb_lines = len(file_content)
                for i in range(nb_lines):
                    line = file_content[i].strip()
                    if pattern in line:
                        vpath = to_virtual_path(file_path)
                        matches += f"{vpath}:{i + 1} {line}\n"
        except (OSError, UnicodeDecodeError):
            continue
    if not matches:
        return "No matches found."
    return matches + "\n"


@truncate_output
def search_function_or_class_definition_in_code(name: str) -> str:
    """ Search the testbed for a function or class definition.

    Args:
        name: The name of the function or class to search for.

    Returns:
        The function or class definition, and the location where it was found.

    Raises:
        McpToolError, if the function or class could not be found.

    Example:
        search_function_or_class_definition_in_code("Generator")

        output: <filepath>:<line> class Generator(...)
    """
    matches = ""
    root = get_testbed_root()

    files = glob.glob("**/*.py", root_dir=root, recursive=True)
    files = [f for f in files if "__pycache__" not in f]

    targets = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    for file in files:
        file_path = (root / file).resolve()
        if not file_path.is_relative_to(root):
            continue
        try:
            with open(file_path, "r") as fd:
                file_content = fd.read()
            # Convert the file content to an AST
            tree = ast.parse(file_content, str(file_path))
            # Check each tree node for functions or classes, then check if the
            # name matches the target name
            for node in ast.walk(tree):
                if isinstance(node, targets):
                    if node.name == name:
                        line_nb = node.lineno
                        line = file_content.splitlines()[line_nb - 1].strip()
                        vpath = to_virtual_path(file_path)
                        matches += f"{vpath}:{line_nb} {line}\n"
        except (SyntaxError, FileNotFoundError, UnicodeDecodeError):
            continue

    if not matches:
        tool_used = f"search_function_or_class_definition_in_code('{name}')"
        raise McpToolError(tool_used, f"Could not find '{name}' definition in "
                           "codebase.")
    return matches + "\n"


@truncate_output
def find_references(name: str, filepath: str, line: int) -> str:
    tool_used = f"find_references('{name}', '{filepath}', '{line}')"

    repo_root = get_testbed_root()
    target = resolve_testbed_path(filepath, tool_used)

    # Search for the symbol at the given location
    if not target.is_file():
        raise McpToolError(tool_used, f"File not found: '{filepath}'.")
    lines = target.read_text(encoding="utf-8").splitlines()
    if not 1 <= line <= len(lines):
        raise McpToolError(tool_used, f"Line {line} is out of range for "
                           f"'{filepath}' (total lines: {len(lines)}).")
    if name in lines[line - 1]:
        match_col = lines[line - 1].index(name)
    else:
        raise McpToolError(tool_used, f"Symbol '{name}' not found on line "
                           f"{line} of '{filepath}'.")

    # Search for all references to the symbol
    script = jedi.Script(path=target, project=jedi.Project(repo_root))
    refs = script.get_references(line=line, column=match_col,
                                 include_builtins=False)

    # Format output
    matches = ""
    for ref in refs:
        ref_path = ref.module_path.resolve()
        if ref_path == target and ref.line == line:
            continue
        rel = os.path.relpath(ref_path, repo_root)
        matches += (f"{rel}:{ref.line} "
                    f"{ref.get_line_code().strip()}\n")

    if not matches:
        raise McpToolError(tool_used, f"No references found for '{name}'.")

    return matches + "\n"


def register(mcp: FastMCP) -> None:
    mcp.tool()(search_code)
    mcp.tool()(search_function_or_class_definition_in_code)
    mcp.tool()(find_references)


if __name__ == "__main__":
    root_dir = "src/mcp_server/tools"
    file_pattern = f"{root_dir}/*.py"
    pattern = "def "

    print(f"Searching '{file_pattern}' for references to '{pattern}':")
    try:
        print(search_code(pattern, file_pattern))
    except McpToolError as e:
        print(e)

    definition = "register"
    print(f"Searching for '{definition}' definition in codebase:")
    try:
        print(search_function_or_class_definition_in_code(definition))
    except McpToolError as e:
        print(e)

    f_name = "register"
    f_source = "src/mcp_server/tools/code_tools.py"
    line = 126
    print(f"Searching for references to '{f_name}' in codebase:")
    try:
        print(find_references(f_name, f_source, line))
    except McpToolError as e:
        print(e)
