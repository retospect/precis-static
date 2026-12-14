"""How a tool of this package refuses a call.

``BadInput`` keeps the shape the code had in precis (a message and one call
or form to try next) and is a ``DispatchError``, so it reaches the assistant
as ``[error:BadInput] ...`` with a ``hint:`` line.
"""

from __future__ import annotations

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
