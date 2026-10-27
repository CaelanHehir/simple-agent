"""
"""

from pydantic import ValidationError
from pydantic_core import ErrorDetails
from typing import Optional
from .models import SandboxConfig
from .errors import ConfigError


def _format_loc(loc: tuple[str | int, ...]) -> str:
    """
    """

    pieces = [f"[{k}]" if isinstance(k, int) else f".{k}" for k in loc]
    path = "".join(pieces).lstrip(".")

    return path + ": " if path else ""


def _format_error(e: ErrorDetails) -> str:
    """
    """

    if e['type'] == 'json_invalid':
        return e['msg']
    if e['type'] == 'value_error':
        return str(e['ctx']['error'])
    prefix = _format_loc(e['loc'])

    return prefix + e['msg'] + f" (got {e['input']!r})"


def format_validation_error(exc: ValidationError, path: str) -> str:
    """
    """

    count = exc.error_count()

    header = f"{count} error{'s' if count != 1 else ''} in {path!r}:"
    lines = ["\t- " + _format_error(e) for e in exc.errors()]

    return "\n".join([header] + lines)


def load_sandbox_config(path: Optional[str]) -> SandboxConfig:
    """
    """

    if path is None:
        return SandboxConfig()
    try:
        with open(path) as f:
            text = f.read()
    except FileNotFoundError as e:
        raise ConfigError(f'File not found: {path!r}') from e
    except PermissionError as e:
        raise ConfigError(f'Invalid access right for file: {path!r}') from e
    except OSError as e:
        raise ConfigError(f'Invalid file path: {path!r}') from e

    try:
        return SandboxConfig.model_validate_json(text)
    except ValidationError as e:
        raise ConfigError(format_validation_error(e, path)) from e
