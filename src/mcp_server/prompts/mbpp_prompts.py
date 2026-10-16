from mcp.server import MCPServer


def register(mcp: MCPServer) -> None:
    @mcp.prompt()
    def mbpp_benchmark_prompt(example_arg1, example_arg2) -> str:
        """ Example description """
        return "Example prompt"
