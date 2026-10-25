from functools import wraps
from typing import Any, Callable


MAX_FUNCTION_OUTPUT_LENGTH = 50


def truncate_output(func: Callable) -> Callable:
    @wraps(func)
    def truncation(*args, **kwargs) -> Any:
        max_len = MAX_FUNCTION_OUTPUT_LENGTH
        output = func(*args, **kwargs)
        # Don't attempt to truncate non-string content
        if not isinstance(output, str):
            return output

        output_len = len(output)
        if output_len > max_len:
            output = output[0:max_len - 1]
            removed = output_len - max_len
            output += ("...\nOutput was truncated to fit maximum allowed "
                       f"size. Removed {removed} characters.")
        return output
    return truncation
