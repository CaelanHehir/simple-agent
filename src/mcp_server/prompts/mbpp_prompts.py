from mcp.server.fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.prompt()
    def mbpp_benchmark_prompt(example_arg1, example_arg2) -> str:
        """ Example description """
        return "Example prompt"
