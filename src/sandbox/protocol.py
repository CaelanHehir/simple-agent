"""
"""

from pydantic import BaseModel, ConfigDict
from typing import Literal, Any
from enum import Enum
from .models import SandboxModel


class Code(SandboxModel):
    """
    """

    type: Literal["code"] = "code"
    source: str
    mode: Literal["exec", "single"] = "exec"


class ToolCall(SandboxModel):
    """
    """

    type: Literal["tool_call"] = "tool_call"
    name: str
    args: dict[str, Any]
    id: int


class ToolOutcome(str, Enum):
    """
    """

    SUCCESS = "SUCCESS"
    TOOL_ERROR = "TOOL_ERROR"
    UNAVAILABLE = "UNAVAILABLE"


class ToolResult(SandboxModel):
    """
    """

    type: Literal["tool_result"] = "tool_result"
    outcome: ToolOutcome
    content: str
    id: int
