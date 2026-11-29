"""``words``: a name to say aloud for an id, from a few short common words.

An id such as ``adfa0923`` is hard to say and to remember. ``words/of``
gives its last bits as words (``pine giant eagle``), ``words/read`` gives the
bits back. The caller says how many bits must be told apart and gets the
fewest words that carry them; the shorter name is the end of the longer one,
so a host shows two words while few things are in play and adds words in
front as more are.

Distilled from ``precis/handle_words.py`` of precis-mcp: the same lists and
the same reading from the key's end, so a number below 2,097,152 has the
three words it has there. What stayed with each host is everything that
needs to know which keys exist: how many words are enough, and which key a
name means when several share it.
"""

from __future__ import annotations

import re
from typing import Any

from mcp_dispatch import GET, Plugin, action

from precis_static._refuse import BadInput
from precis_static.words.lists import ADJECTIVES, COLORS, NOUNS
from precis_static.words.spoken import WORD_BITS, to_number, to_words, word_count

__all__ = [
    "ADJECTIVES",
    "COLORS",
    "MAX_BITS",
    "NOUNS",
    "WORD_BITS",
    "Words",
    "to_number",
    "to_words",
    "word_count",
]

MAX_BITS = 256
_MAX_HEX = MAX_BITS // 4
_HEX = re.compile(r"[0-9a-fA-F]+")
_NEXT_OF = 'get {"path": "words/of", "hex": "adfa0923"}'
_NEXT_READ = 'get {"path": "words/read", "q": "pine giant eagle"}'


class Words(Plugin):
    """Names to say aloud for ids: a key's last bits as a few common words."""

    @action(GET)
    def of(
        self,
        call: Any,
        *,
        hex: str | None = None,
        number: int | None = None,
        bits: int = 21,
    ) -> str:
        """Name a key by its last bits, as short common words to say aloud.

        Args:
            hex: The key in hexadecimal, hyphens allowed, e.g. "adfa0923".
                Give this or `number`, not both.
            number: The key as a whole number, 0 or more, e.g. 648264.
            bits: How many of the key's last bits the name must tell apart,
                1 to 256, e.g. 14. A word carries 7 and the name has the
                fewest words that do: 14 is two words, 21 three, 35 five.

        Returns:
            The name alone on one line: a noun last, adjectives and colours
            in turn before it. A name of fewer bits is the end of the longer
            one, so ask for more bits to put words in front when more keys
            must be told apart. Keys that end in the same bits share a name.

        Example:
            get {"path": "words/of", "hex": "adfa0923"}
        """
        if (hex is None) == (number is None):
            raise BadInput(
                "give the key as `hex` or as `number`, one of the two", next=_NEXT_OF
            )
        if isinstance(bits, bool) or not 1 <= bits <= MAX_BITS:
            raise BadInput(
                f"`bits` is a whole number from 1 to {MAX_BITS}, got {bits!r}",
                next=_NEXT_OF,
            )
        if hex is not None:
            digits = hex.replace("-", "")
            if not _HEX.fullmatch(digits) or len(digits) > _MAX_HEX:
                raise BadInput(
                    f"`hex` is 1 to {_MAX_HEX} of the digits 0-9 and a-f, hyphens"
                    f" between them allowed, got {hex!r}",
                    next=_NEXT_OF,
                )
            key = int(digits, 16)
        else:
            if number is None or isinstance(number, bool) or number < 0:
                raise BadInput(
                    f"`number` is a whole number, 0 or more, got {number!r}",
                    next='get {"path": "words/of", "number": 648264}',
                )
            if number.bit_length() > MAX_BITS:
                raise BadInput(f"`number` has more than {MAX_BITS} bits", next=_NEXT_OF)
            key = number
        return to_words(key, bits)

    @action(GET)
    def read(self, call: Any, *, q: str) -> str:
        """Read a name back: the last bits of every key that has it.

        Args:
            q: The words, set apart by spaces, hyphens or commas, in any
                case, e.g. "pine giant eagle".

        Returns:
            One line: the number the words stand for, also in hexadecimal,
            and how many last bits of a key it is. Every key that ends in
            those bits has this name. When it fits several keys, ask the
            person which one is meant, or for the next word in front.

        Example:
            get {"path": "words/read", "q": "pine giant eagle"}
        """
        most = word_count(MAX_BITS)
        try:
            number, bits = to_number(q)
        except ValueError as problem:
            raise BadInput(str(problem), next=_NEXT_READ) from None
        if bits > WORD_BITS * most:
            raise BadInput(f"a name has at most {most} words", next=_NEXT_READ)
        return f"{number} (hex {number:x}): the last {bits} bits of a key"
