import glob
from mcp.server import MCPServer


def list_files(directory: str, pattern: str) -> list[str]:
    """ Lists files in a directory matching a given pattern.
    Uses 0-based line indexes.

    Args:
        directory: The directory to search through
        pattern: The file pattern to search for

    Returns:
        A list of strings containing the names of matching files

    Raises:
        None
    """
    matches = glob.glob(pattern, root_dir=directory, recursive=True)
    files = [f"{directory}/{match}" for match in matches]
    return files


def read_file(filepath: str, start_line: int, end_line: int) -> str:
    """ Read the content of a file.
    Uses 0-based line indexes.

    Args:
        filepath: Path to the file to read
        start_line: First line to read
        end_line: Last line to read

    Returns:
        A string containing the read content

    Raises:
        None
    """
    content = ""
    with open(filepath, "r") as f:
        file_content = f.readlines()
        nb_lines = len(file_content) - 1
        start_line = max(0, start_line)
        end_line = min(end_line, nb_lines)
        for i in range(start_line, end_line + 1):
            content += f"{i}.\t{file_content[i]}"
    return content


def edit_file(filepath: str, old_str: str, new_str: str) -> bool:
    """ Replace the first occurrance of string in a file with a new string

    Args:
        filepath: Path to the file to edit
        old_str: The exact content to edit
        new_str: The editted content


    Returns:
        True if the file was successfully modified, False otherwise

    Raises:
        None
    """
    with open(filepath, "r+") as f:
        old_content = f.read()
        updated_content = old_content.replace(old_str, new_str, 1)
    if updated_content == old_content:
        return False

    with open(filepath, "w") as f:
        f.write(updated_content)
    return True


def register(mcp: MCPServer) -> None:
    mcp.tool()(list_files)
    mcp.tool()(read_file)
    mcp.tool()(edit_file)


if __name__ == "__main__":
    root = "src/mcp_server/tools"
    files = list_files(root, "*.py")
    print(files)

    for file in files:
        print(f"File: {file}")
        print(read_file(file, 0, 25))
        print("\n")

    print("File edit test:")
    target = "test.txt"
    old = "Hello\nWorld"
    new = "Howdy\nPartner"
    result = edit_file(target, old, new)
    print("Edit successful" if result else "Edit unsuccessful")
