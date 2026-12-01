"""Small helpers shared by the modules of the integration."""
from __future__ import annotations

import re
from typing import Any, Iterable

# 17 characters, no I, O or Q: the shape of a vehicle identification number
_VIN_RE = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")

# Descriptors carrying the vehicle's position or navigation destination
_LOCATION_PARTS = ("currentLocation", "destinationSet")


def mask(value: Any) -> str:
    """Shorten an identifier (VIN, GCID) for logs: only the last 4 characters.

    Users post logs, debug logs included, in public issues; the full VIN and
    account id do not belong there.
    """
    text = str(value or "")
    return f"…{text[-4:]}" if len(text) > 4 else "…"


def mask_all(values: Iterable[Any]) -> str:
    """Masked, comma-separated list."""
    return ", ".join(mask(value) for value in values)


def redact(text: Any, *identifiers: Any) -> str:
    """Mask the given identifiers and anything shaped like a VIN in text."""
    result = str(text)
    for ident in identifiers:
        ident = str(ident or "")
        if len(ident) > 4:
            result = result.replace(ident, mask(ident))
    return _VIN_RE.sub(lambda match: mask(match.group()), result)


def is_location(descriptor: str) -> bool:
    """True for descriptors whose value reveals where the vehicle is or goes."""
    return any(part in descriptor for part in _LOCATION_PARTS)
