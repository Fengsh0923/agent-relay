"""Local output checks. No model calls or filesystem access."""

import json
import re


class ContractError(ValueError):
    pass


_PLACEHOLDER = re.compile(r"暂缺|待补充|待填写|\bTODO\b|\bPLACEHOLDER\b|\[占位\]", re.I)
FORMATS = ("text", "markdown", "json", "ndjson")


def _reject_constant(value):
    raise ContractError("non-finite JSON value")


def validate_output(
    output: str,
    contract: str = "text",
    *,
    min_chars: int = 1,
    forbid_placeholders: bool = False,
) -> str:
    """Require nonempty text or JSON objects. Never put the payload in an error."""
    if contract not in FORMATS:
        raise ContractError("unknown format")
    if type(min_chars) is not int or min_chars < 1:
        raise ContractError("invalid minimum")
    if not isinstance(output, str) or not output.strip():
        raise ContractError("empty or non-text output")
    if len(output.strip()) < min_chars:
        raise ContractError("output too short")
    if contract in ("text", "markdown"):
        if forbid_placeholders and _PLACEHOLDER.search(output):
            raise ContractError("placeholder")
        return output
    rows = (output,) if contract == "json" else output.splitlines()
    for row in rows:
        if not row.strip():
            continue
        try:
            value = json.loads(row, parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            raise ContractError("invalid JSON") from None
        if not isinstance(value, dict):
            raise ContractError("expected JSON object")
    return output
