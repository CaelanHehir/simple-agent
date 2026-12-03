"""
"""

import builtins
from enum import Enum
from typing import Annotated, Any, Literal
from pydantic import (
    AfterValidator, BaseModel, ConfigDict, Field, field_validator
)
from src.constants import (
    MAX_EXECUTION_TIME_SECONDS, DEFAULT_EXECUTION_TIME_SECONDS,
    MIN_EXECUTION_TIME_SECONDS, MAX_MEMORY_MB, DEFAULT_MEMORY_MB,
    MIN_MEMORY_MB
)


def _utf8_safe(text: str) -> str:
    """
    """

    # lone surrogates can't be encoded: escape them as \udXXX
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


# text that must survive the JSON encoding of a message, on both sides
# (runtime strings in the child, LLM text and tool output in the parent)
Utf8Str = Annotated[str, AfterValidator(_utf8_safe)]


class SandboxModel(BaseModel):
    """
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        validate_assignment=True
    )


class SandboxConfig(SandboxModel):
    """Sandbox configuration for student solutions.

    Uses allowlist approach: only imports in authorized_imports are allowed.
    Everything else is blocked by default.
    """

    authorized_builtins: list[str] = Field(default_factory=lambda: [
        # types / constructors
        "bool", "int", "float", "complex", "str", "bytes", "bytearray",
        "list", "tuple", "dict", "set", "frozenset", "range", "slice",
        # numeric
        "abs", "divmod", "pow", "round", "sum", "min", "max",
        # conversions / text
        "chr", "ord", "bin", "oct", "hex", "repr", "ascii", "format",
        # iteration
        "len", "iter", "next", "enumerate", "zip", "map", "filter",
        "sorted", "reversed", "all", "any",
        # introspection (safe subset)
        "isinstance", "issubclass", "callable", "hash", "type", "dir",
        # output & files (file access enforced by SandboxAudit allowlist)
        "print", "open",
        # needed by the `class` statement, and common in class bodies
        "__build_class__", "object", "super",
        "property", "staticmethod", "classmethod",
        # exceptions the code may raise or catch
        "Exception", "ArithmeticError", "AssertionError", "AttributeError",
        "IndexError", "KeyError", "LookupError", "NameError",
        "NotImplementedError", "OverflowError", "RecursionError",
        "RuntimeError", "StopIteration", "TypeError", "ValueError",
        "ZeroDivisionError",
        "ImportError", "ModuleNotFoundError", "MemoryError", "TimeoutError",
        "OSError", "FileNotFoundError", "PermissionError",
    ])
    authorized_imports: list[str] = Field(default_factory=lambda: [
        "math", "math.*",
        "collections", "collections.*",
        "itertools", "re", "json",
        "typing", "typing.*",
        "functools", "operator",
        "heapq", "bisect", "copy",
        "string", "random",
        "datetime", "datetime.*",
        "array", "cmath",
    ])

    allowed_directories: list[str] = Field(default_factory=lambda: [
        "/testbed", "/tmp/agent", "/tmp/test_bed"
    ])
    read_only_directories: list[str] = Field(default_factory=list)

    max_execution_time_seconds: int = Field(
        default=DEFAULT_EXECUTION_TIME_SECONDS,
        ge=MIN_EXECUTION_TIME_SECONDS,
        le=MAX_EXECUTION_TIME_SECONDS)
    max_memory_mb: int = Field(
        default=DEFAULT_MEMORY_MB,
        ge=MIN_MEMORY_MB,
        le=MAX_MEMORY_MB)

    # server tool names (not Python names) the MCP server must expose;
    # empty = no check (unknown server, CLI)
    required_tools: list[str] = Field(default_factory=list)

    @field_validator("authorized_builtins")
    @classmethod
    def _validate_builtins(cls, value: list[str]) -> list[str]:
        """
        """

        missing_names: list[str] = []
        for name in value:
            if not hasattr(builtins, name):
                missing_names.append(name)

        if missing_names:
            raise ValueError(
                "Incorrect names in the 'authorized_builtins': "
                f"{missing_names!r}"
            )

        return value


class ToolSpec(SandboxModel):
    """
    """

    # built from an unknown server's tools: extra fields (title,
    # annotations, ...) are dropped, not rejected
    model_config = ConfigDict(extra="ignore", strict=False)

    name: str
    description: str | None = None
    input_schema: dict[str, Any] = Field(default_factory=dict)


class ToolSpecs(SandboxModel):
    """
    """

    # wrapper: one JSON document for the whole list (argv[2] of the child)
    tools: list[ToolSpec] = Field(default_factory=list)


class Outcome(str, Enum):
    """
    """

    SUCCESS = "SUCCESS"
    COMPILE = "COMPILE_ERROR"
    RUNTIME = "RUNTIME_ERROR"
    HALTED = "HALTED"
    RESET = "RESET"


class ExecutionResult(SandboxModel):
    """
    """

    type: Literal["observation"] = "observation"
    outcome: Outcome
    stdout: Utf8Str = ""
    full_traceback: Utf8Str = ""
    llm_feedback: Utf8Str = ""
    final_answer: Utf8Str | None = None
