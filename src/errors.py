from mcp.server.mcpserver.exceptions import ToolError as McpServerToolError


class AgentError(Exception):
    pass


# MCP errors
class McpError(AgentError):
    pass


class McpClientError(McpError):
    pass


class McpToolError(McpError, McpServerToolError):
    def __init__(self, tool_called: str, error_message: str):
        super().__init__()

        self.tool_called = tool_called
        self.error_message = error_message

    def __str__(self) -> str:
        return ("A tool call resulted in an error."
                f"\nTool used: {self.tool_called}\n"
                f"Error message: {self.error_message}")


# Sandbox errors
class ConfigError(Exception):
    """Custom exception for sandbox config errors."""
    pass


class SandboxError(Exception):
    """Sandbox runtime error."""
    pass


class ToolError(Exception):
    """
    """

    __module__ = "builtins"


class ExecutionTimeout(BaseException):
    """Raised when sandbox execution exceeds the configured limit."""
    pass


class ExecutionInterrupted(BaseException):
    """Raised when sandbox execution is interrupted (e.g., SIGINT)."""
    pass


class FinalAnswer(BaseException):
    """Custom exception that will be raised by final_answer()."""
    pass
