"""How a tool of this package refuses a call, and two number formats.

``BadInput`` keeps the shape the code had in precis (a message and one call
or form to try next) and is a ``DispatchError``, so it reaches the assistant
as ``[error:BadInput] ...`` with a ``hint:`` line.
"""

from __future__ import annotations

import math

from mcp_dispatch import DispatchError


class BadInput(DispatchError):
    """A call that cannot be answered as sent. ``next`` is what to send
    instead, as it is sent."""

    def __init__(self, message: str, next: str | None = None) -> None:
        super().__init__("BadInput", message, hint=next)


class Unavailable(DispatchError):
    """A tool whose library is not installed here."""

    def __init__(self, message: str, next: str | None = None) -> None:
        super().__init__("Unavailable", message, hint=next)


def format_number(x: float) -> str:
    """A bare number at the precision it needs to be read back exactly,
    with no trailing ``.0``."""
    if not math.isfinite(x):
        raise BadInput(f"cannot format a non-finite number: {x!r}")
    if x == 0:
        return "0"
    if x == int(x) and abs(x) < 1e16:
        return str(int(x))
    text = repr(float(x))
    return text[:-2] if text.endswith(".0") else text


def format_angle_both(radians: float) -> str:
    """An angle in both forms, for a caller who named no unit:
    ``"90° (1.5708 rad)"``."""
    if not math.isfinite(radians):
        raise BadInput(f"cannot format a non-finite angle: {radians!r}")
    return f"{math.degrees(radians):.3g}° ({radians:.5g} rad)"
