"""
"""

import ast
from src.constants import ALLOWED_DUNDER_ATTRIBUTES, FORBIDDEN_ATTRIBUTES


def reject_forbidden_attr(
    tree: ast.AST,
    filename: str,
    lines: list[str]
) -> None:
    """
    """

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRIBUTES:
                raise SyntaxError(
                    f"attribute '{node.attr}' is not allowed in the sandbox "
                    "(frame, generator and traceback internals are blocked)",
                    _error_details(node, filename, lines)
                )
            if node.attr in ALLOWED_DUNDER_ATTRIBUTES:
                continue
            if node.attr.startswith("__"):
                raise SyntaxError(
                    f"attribute '{node.attr}' is not allowed in the sandbox: "
                    "names starting with '__' are blocked, except "
                    f"{', '.join(sorted(ALLOWED_DUNDER_ATTRIBUTES))}",
                    _error_details(node, filename, lines)
                )


def _error_details(
    node: ast.Attribute,
    filename: str,
    lines: list[str]
) -> tuple[str, int, int, str]:
    """The `(filename, lineno, offset, text)` tuple a real SyntaxError
    carries, so it prints with its location like one from `compile`."""

    # lineno is 1-based, list indexes 0-based
    index = node.lineno - 1
    text = lines[index] if 0 <= index < len(lines) else ""
    # `^` under the attribute name, not the start of the whole chain
    # (col_offset = start of `print` in `print.__self__`): the name ends
    # at end_col_offset. Offsets are 0-based, SyntaxError's is 1-based
    end = node.end_col_offset
    offset = end - len(node.attr) if end is not None else node.col_offset
    return (filename, node.lineno, offset + 1, text)
