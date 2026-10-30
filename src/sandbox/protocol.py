"""
"""

from pydantic import TypeAdapter, Field
from typing import Literal, Any, Annotated, Union
from enum import Enum
from .models import SandboxModel, ExecutionResult, Utf8Str


class Code(SandboxModel):
    """
    """

    type: Literal["code"] = "code"
    source: Utf8Str
    # numbered by the parent: survives child resets
    step: int = Field(ge=1)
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
    content: Utf8Str = ""
    id: int


ParentIncoming = Annotated[
    Union[ToolCall, ExecutionResult],
    Field(discriminator="type")
]
PARENT_INCOMING_ADAPTER: TypeAdapter[ParentIncoming] = TypeAdapter(
    ParentIncoming
    )
CODE_ADAPTER: TypeAdapter[Code] = TypeAdapter(Code)
TOOL_RESULT_ADAPTER: TypeAdapter[ToolResult] = TypeAdapter(ToolResult)
