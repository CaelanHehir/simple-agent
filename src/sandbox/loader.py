"""
"""

from pydantic import ValidationError
from typing import Optional
from .models import SandboxConfig
from .errors import ConfigError


def format_validation_error(exc: ValidationError, path: str) -> str:
    """
    """

    error_msgs: list[str] = []
    error_count: int = exc.error_count()

    if error_count == 1:
        error_msgs.append(f"{error_count} error in {path!r}:")
    else:
        error_msgs.append(f"{error_count} errors in {path!r}:")
    for error in exc.errors():
        # print(error['type'])
        if error['type'] == 'json_invalid':
            error_msgs.append(f"\t- {error['msg']}")
            continue
        elif error['type'] == 'value_error':
            error_msgs.append(f"\t- {str(error['ctx']['error'])}")
            continue
        error_key = ""
        for key in error['loc']:
            if isinstance(key, int):
                error_key += f"[{key}]"
                continue
            if not error_key:
                error_key += key
            else:
                error_key += f".{key}"
        if error_key:
            error_key += ": "
        error_msgs.append(
            f"\t- {error_key}{error['msg']} (got {error['input']!r})."
        )

    return "\n".join(error_msgs)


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
