import ast
import glob
from pathlib import Path
from mcp.server import MCPServer
from src.errors import McpToolError


def search_code(pattern: str, file_pattern: str) -> str:
    """ Search for a specific reference in files following a certain pattern.

    Args:
        pattern: The reference pattern to look for
        file_pattern: The type of file to search through

    Returns:
        A string containing all found occurrences of 'pattern' in the \
        corresponding files.

    Raises:
        McpToolError, if no matching files were found.
    """
    matches = ""
    files = glob.glob(file_pattern, recursive=True)
    for file in files:
        file_path = Path(file)
        with open(file_path, "r") as fd:
            file_content = fd.readlines()
            nb_lines = len(file_content)
            for i in range(nb_lines):
                line = file_content[i].strip()
                if pattern in line:
                    matches += f"{file_path}:{i + 1}\t{line}\n"
    if not matches:
        tool_used = f"search_code('{pattern}', '{file_pattern}')"
        raise McpToolError(tool_used, "No matching files were found.")
    return matches


def search_function_or_class_definition_in_code(name: str) -> str:
    """ Search the current working directory for a function or class
    definition.

    Args:
        name: The name of the function or class to search for

    Returns:
        The function or class definition, and the location where it was found.

    Raises:
        McpToolError, if the function or class could not be found.
    """
    matches = ""

    files = glob.glob("**/*.py", recursive=True)
    files = [f for f in files if "__pycache__" not in f]

    targets = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    for file in files:
        file_path = Path(file)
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
                        matches += f"{file_path}:{line_nb}\t{line}\n"
        except (SyntaxError, FileNotFoundError, UnicodeDecodeError):
            continue

    if not matches:
        tool_used = f"search_function_or_class_definition_in_code('{name}')"
        raise McpToolError(tool_used,
                           f"Could not find '{name}' definition in codebase.")
    return matches


def find_references(name: str, filepath: str, line: int) -> str:
    """ Search the current working directory for references to a given function
    or class.

    Args:
        name: The name of the target function or class
        filepath: The path to the file where the function or class is defined
        line: The line in which the function or class is defined

    Returns:
        All references to the function or class in the codebase.

    Raises:
        McpToolError, if the function or class is never referenced, or if its \
        definition could not be found.
    """
    tool_used = f"find_references('{name}', '{filepath}', '{line}')"

    symbol = None
    matches = ""
    targets = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    # Search for the function or class definition
    try:
        source_path = Path(filepath)
        with open(source_path, "r") as fd:
            file_content = fd.read()
        tree = ast.parse(file_content, str(source_path))
        for node in ast.walk(tree):
            if isinstance(node, targets):
                if node.name == name and node.lineno == line:
                    symbol = node
                    break
    except (SyntaxError, FileNotFoundError, UnicodeDecodeError) as e:
        raise McpToolError(tool_used, ("An error occurred while searching for "
                                       f"target reference: {e}"))

    if symbol is None:
        raise McpToolError(tool_used, (f"'{name}' definition not found in "
                                       "codebase."))
    print(symbol.name)


def register(mcp: MCPServer) -> None:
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
    print()

    definition = "register"
    print(f"Searching for '{definition}' definition in codebase:")
    try:
        print(search_function_or_class_definition_in_code(definition))
    except McpToolError as e:
        print(e)
    print()

    f_name = "register"
    f_source = "src/mcp_server/tools/code_tools.py"
    line = 127
    print(f"Searching for references to {f_name} in codebase:")
    try:
        print(find_references(f_name, f_source, line))
    except McpToolError as e:
        print(e)
