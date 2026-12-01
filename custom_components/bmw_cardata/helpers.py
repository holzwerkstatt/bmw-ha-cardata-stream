"""Small helpers shared by the modules of the integration."""
from __future__ import annotations

from typing import Any, Iterable


def mask(value: Any) -> str:
    """Shorten an identifier (VIN, GCID) for logs: only the last 4 characters.

    Users post logs in public issues; the full VIN and account id do not
    belong there. Debug logs still show everything.
    """
    text = str(value or "")
    return f"…{text[-4:]}" if len(text) > 4 else "…"


def mask_all(values: Iterable[Any]) -> str:
    """Masked, comma-separated list."""
    return ", ".join(mask(value) for value in values)
