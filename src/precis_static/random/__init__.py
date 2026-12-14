"""``random``: a short random name, from the operating system's randomness.

``random/slug`` mints an opaque identifier for when an assistant needs a
name that is unique and says nothing: a tag value, a correlation id. The
default alphabet is lower-case letters and digits without the ones that are
taken for each other (``0`` and ``o``, ``1`` and ``l``).

Distilled from the ``view='slug'`` half of ``precis/handlers/random.py`` of
precis-mcp. The other half picked a random block of the corpus and needs a
database, so it stayed. Dice are arithmetic and no part of this: nothing
here is seeded, so nothing can be replayed.
"""

from __future__ import annotations

import secrets
from typing import Any

from mcp_dispatch import GET, Plugin, action

from precis_static import BadInput

__all__ = ["Random"]

_CROCKFORD = "abcdefghijkmnpqrstuvwxyz23456789"
ALPHABETS: dict[str, str] = {
    "crockford": _CROCKFORD,
    "lower": "abcdefghijklmnopqrstuvwxyz",
    "alnum": "abcdefghijklmnopqrstuvwxyz0123456789",
}
MIN_LEN, MAX_LEN = 1, 64
_NEXT = 'get {"path": "random/slug", "len": 8}'


class Random(Plugin):
    """Random short names that say nothing, for tags and correlation ids."""

    @action(GET)
    def slug(self, call: Any, *, len: int = 4, alphabet: str = "crockford") -> str:
        """Mint a random short identifier.

        Args:
            len: How many characters, 1 to 64, e.g. 8.
            alphabet: "crockford" (letters and digits without 0, o, 1, l),
                "lower" (a-z), "alnum" (a-z and 0-9), or your own characters,
                two or more, e.g. "abc123".

        Returns:
            The identifier alone on one line. Four characters of the
            default alphabet are one in a million; take more where a clash
            would matter.

        Example:
            get {"path": "random/slug", "len": 8}
        """
        if isinstance(len, bool) or not MIN_LEN <= len <= MAX_LEN:
            raise BadInput(
                f"`len` is a whole number from {MIN_LEN} to {MAX_LEN}, got {len!r}",
                next=_NEXT,
            )
        letters = ALPHABETS.get(alphabet, alphabet)
        if not isinstance(letters, str) or letters.__len__() < 2:
            raise BadInput(
                f"`alphabet` is one of {', '.join(sorted(ALPHABETS))}, or two or"
                f" more characters of your own, got {alphabet!r}",
                next=_NEXT,
            )
        if letters.__len__() != set(letters).__len__():
            raise BadInput(
                f"`alphabet` names a character twice: {alphabet!r}", next=_NEXT
            )
        return "".join(secrets.choice(letters) for _ in range(len))
