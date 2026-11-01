class AgentError(Exception):
    pass


class TimeoutError(Exception):
    pass


class FunctionCallError(AgentError):
    pass


class McpError(AgentError):
    def __init__(self, error_message: str):
        super().__init__()

        self.error_message = error_message

    def __str__(self) -> str:
        return f"McpError: {self.error_message}"


class McpClientError(McpError):
    pass


class McpToolError(McpError):
    def __init__(self, tool_called: str, error_message: str):
        super().__init__()

        self.tool_called = tool_called
        self.error_message = error_message

    def __str__(self) -> str:
        return ("A tool call resulted in an error."
                f"\nTool used: {self.tool_called}\n"
                f"Error message: {self.error_message}")
