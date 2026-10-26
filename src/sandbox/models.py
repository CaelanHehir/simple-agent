"""
"""

import builtins
from enum import Enum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .constants import (
    MAX_EXECUTION_TIME_SECONDS, DEFAULT_EXECUTION_TIME_SECONDS,
    MIN_EXECUTION_TIME_SECONDS, MAX_MEMORY_MB, DEFAULT_MEMORY_MB,
    MIN_MEMORY_MB
)


class SandboxConfig(BaseModel):
    """Sandbox configuration for student solutions.

    Uses allowlist approach: only imports in authorized_imports are allowed.
    Everything else is blocked by default.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        validate_assignment=True
    )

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
        "isinstance", "issubclass", "callable", "hash",
        # output
        "print",
        # needed by the `class` statement
        "__build_class__",
        # exceptions the code may raise or catch
        "Exception", "ArithmeticError", "AssertionError", "AttributeError",
        "IndexError", "KeyError", "LookupError", "NameError",
        "NotImplementedError", "OverflowError", "RecursionError",
        "RuntimeError", "StopIteration", "TypeError", "ValueError",
        "ZeroDivisionError",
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
        "/testbed", "/tmp/agent"
    ])

    max_execution_time_seconds: int = Field(
        default=DEFAULT_EXECUTION_TIME_SECONDS,
        ge=MIN_EXECUTION_TIME_SECONDS,
        le=MAX_EXECUTION_TIME_SECONDS)
    max_memory_mb: int = Field(
        default=DEFAULT_MEMORY_MB,
        ge=MIN_MEMORY_MB,
        le=MAX_MEMORY_MB)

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


class Outcome(str, Enum):
    """
    """

    SUCCESS = "SUCCESS"
    COMPILE = "COMPILE_ERROR"
    RUNTIME = "RUNTIME_ERROR"


class ExecutionResult(BaseModel):
    """
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        validate_assignment=True
    )

    type: Literal["observation"] = "observation"
    outcome: Outcome
    stdout: str = ""
    full_traceback: str = ""
    llm_traceback: str = ""
    final_answer: str | None = None
