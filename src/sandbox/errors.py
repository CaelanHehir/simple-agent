"""
"""


class ConfigError(Exception):
    """Custom exception for sandbox config errors."""
    pass


class FinalAnswer(BaseException):
    """Custom exception that will be raised by final_answer()."""
    pass


class ToolError(BaseException):
    """
    """
