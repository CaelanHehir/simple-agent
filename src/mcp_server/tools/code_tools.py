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
        None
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
    files = glob.glob("**/*.py", recursive=True)
    files = [f for f in files if "__pycache__" not in f]

    targets = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    for file in files:
        file_path = Path(file)
        try:
            with open(file_path, "r") as fd:
                file_content = fd.read()
            tree = ast.parse(file_content, str(file_path))
            for node in ast.walk(tree):
                if isinstance(node, targets):
                    if node.name == name:
                        line_nb = node.lineno
                        line = file_content.splitlines()[line_nb - 1].strip()
                        return f"{file_path}:{line_nb}\t{line}"
        except (SyntaxError, FileNotFoundError, UnicodeDecodeError):
            continue

    raise McpToolError("")


def find_references(name: str, filepath: str, line: str) -> str:
    pass


def register(mcp: MCPServer) -> None:
    mcp.tool()(search_code)
    mcp.tool()(search_function_or_class_definition_in_code)
    mcp.tool()(find_references)


if __name__ == "__main__":
    root_dir = "src/mcp_server/tools/"
    file_pattern = f"{root_dir}/*.py"
    pattern = "def "

    print(f"Searching '{file_pattern}' for references to '{pattern}':")
    print(search_code(pattern, file_pattern))
    print()

    definition = "find_references"
    print(f"Searching for '{definition}' definition in codebase:")
    print(search_function_or_class_definition_in_code(definition))
    print()
