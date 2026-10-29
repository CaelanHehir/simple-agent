"""
"""


class ConfigError(Exception):
    """Custom exception for sandbox config errors."""
    pass


class SandboxError(Exception):
    """"""
    pass


class ExecutionTimeout(BaseException):
    """"""
    pass


class ExecutionInterrupted(BaseException):
    """"""
    pass


class FinalAnswer(BaseException):
    """Custom exception that will be raised by final_answer()."""
    pass


class ToolError(BaseException):
    """
    """
