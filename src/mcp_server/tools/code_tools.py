from mcp.server import MCPServer


"""
search_code(pattern, file_pattern),
search_function_or_class_definition_in_code(name),
find_references(name, filepath, line)
"""


def search_code(pattern: str, file_pattern: str) -> str:
    pass


def search_function_or_class_definition_in_code(name: str) -> str:
    pass


def find_references(name: str, filepath: str, line: str) -> str:
    pass


def register(mcp: MCPServer) -> None:
    mcp.tool()(search_code)
    mcp.tool()(search_function_or_class_definition_in_code)
    mcp.tool()(find_references)
