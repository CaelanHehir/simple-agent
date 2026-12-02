from mcp.server.fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.prompt()
    def mbpp_benchmark_prompt(example_arg1: str, example_arg2: str) -> str:
        """ Example description """
        return "Example prompt"
