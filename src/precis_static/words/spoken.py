"""A key's last bits as words, and the words back as those bits.

Each word stands for seven bits. The last word is a noun and names the key's
last seven bits; the word before it is an adjective and names the seven
before those; then a colour, an adjective, a colour and so on towards the
front of the key. A name of fewer words is therefore the end of the longer
one: ``giant eagle`` and ``pine giant eagle`` are the same key told apart
from fewer and from more others.

Nothing here knows which keys exist. How many bits are enough, and what to
do when a name fits several keys, is the host's.
"""

from __future__ import annotations

import re

from precis_static.words.lists import ADJECTIVES, COLORS, NOUNS

WORD_BITS = 7
_BASE = 1 << WORD_BITS
assert len(COLORS) == len(ADJECTIVES) == len(NOUNS) == _BASE
assert len(set(COLORS + ADJECTIVES + NOUNS)) == 3 * _BASE

_BETWEEN = re.compile(r"[\s,\-]+")
_PLACE = {
    kind: {word: place for place, word in enumerate(words)}
    for kind, words in (("noun", NOUNS), ("adjective", ADJECTIVES), ("colour", COLORS))
}
ORDER = "a noun last, before it an adjective, a colour, an adjective and so on"


def _kind_at(back: int) -> tuple[str, list[str]]:
    """The kind and the list of the word ``back`` places from the end."""
    if back == 0:
        return "noun", NOUNS
    return ("adjective", ADJECTIVES) if back % 2 else ("colour", COLORS)


def word_count(bits: int) -> int:
    """How many words tell ``bits`` bits apart: the fewest of seven bits each."""
    return -(-bits // WORD_BITS)


def to_words(key: int, bits: int = 21) -> str:
    """The name of ``key``: its last bits as words, at least ``bits`` of them.

    ``bits`` is rounded up to whole words, and every word carries its full
    seven bits. ``ValueError`` for a negative key or fewer than one bit.
    """
    if key < 0:
        raise ValueError("a key is 0 or more")
    if bits < 1:
        raise ValueError("a name stands for 1 bit or more")
    digits = [(key >> (WORD_BITS * back)) % _BASE for back in range(word_count(bits))]
    return " ".join(
        _kind_at(back)[1][digit] for back, digit in reversed(list(enumerate(digits)))
    )


def to_number(spoken: str) -> tuple[int, int]:
    """``(number, bits)`` of a name: every key whose last ``bits`` bits are
    ``number`` has it, and no other.

    Words may be set apart by spaces, hyphens or commas, in any case.
    ``ValueError`` names the first word that is not of its list.
    """
    words = [word for word in _BETWEEN.split(spoken.strip().lower()) if word]
    if not words:
        raise ValueError("there are no words to read")
    number = 0
    for at, word in enumerate(words):
        kind, _ = _kind_at(len(words) - 1 - at)
        place = _PLACE[kind].get(word)
        if place is None:
            raise ValueError(
                f"{word!r} is not one of the {kind}s of a name"
                f" (word {at + 1} of {len(words)}; the order is {ORDER})"
            )
        number = number << WORD_BITS | place
    return number, WORD_BITS * len(words)
