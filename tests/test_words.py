"""``words/of`` and ``words/read``: a key's last bits as words, and back.

The lists and the reading from the key's end are those of
``precis/handle_words.py`` of precis-mcp, so the names pinned here are the
names a number has there. What is new: the caller asks for bits and gets the
fewest words that carry them, and a key can be given in hexadecimal.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any

import pytest
from mcp_dispatch import Bound, DispatchError, Registry

from precis_static._refuse import BadInput
from precis_static.words import (
    ADJECTIVES,
    COLORS,
    MAX_BITS,
    NOUNS,
    WORD_BITS,
    Words,
    to_number,
    to_words,
    word_count,
)
from tests.conftest import Get

OF = 'get {"path": "words/of", "hex": "adfa0923"}'
OF_NUMBER = 'get {"path": "words/of", "number": 648264}'
READ = 'get {"path": "words/read", "q": "pine giant eagle"}'
KEY = 0xADFA0923
ORDER = "a noun last, before it an adjective, a colour, an adjective and so on"


# ── the lists ───────────────────────────────────────────────────────


def test_each_list_has_128_words_and_no_word_is_on_two() -> None:
    assert len(COLORS) == len(ADJECTIVES) == len(NOUNS) == 2**WORD_BITS
    assert len(set(COLORS + ADJECTIVES + NOUNS)) == 3 * 2**WORD_BITS


def test_every_word_is_lower_case_letters_alone() -> None:
    for word in COLORS + ADJECTIVES + NOUNS:
        assert word.isascii() and word.isalpha() and word.islower(), word


def test_the_lists_are_the_contract() -> None:
    # a word's place is its seven bits: any edit of a list renames keys, on
    # every host that shows these names
    assert (COLORS[0], ADJECTIVES[0], NOUNS[0]) == ("amber", "active", "acorn")
    assert (COLORS[-1], ADJECTIVES[-1], NOUNS[-1]) == ("velvety", "snappy", "teapot")
    in_order = "\n".join(COLORS + ADJECTIVES + NOUNS).encode()
    assert hashlib.sha256(in_order).hexdigest() == (
        "3c6efed354f3ce049aa4629c3655fdbeeed19ce0f463b64271f8c027ac9cb3a3"
    )


# ── a key to its name ───────────────────────────────────────────────


def test_three_words_by_default(get: Get) -> None:
    name = get("words/of", hex="adfa0923")
    assert name == "pine giant eagle"  # the name alone, on one line


def test_a_number_has_the_three_words_it_has_in_precis(get: Get) -> None:
    assert get("words/of", number=648264) == "saffron sticky otter"
    assert get("words/of", number=0) == "amber active acorn"


def test_hex_and_number_name_the_same_key(get: Get) -> None:
    assert get("words/of", number=KEY) == get("words/of", hex="adfa0923")
    assert get("words/of", hex="ADFA0923") == "pine giant eagle"
    assert get("words/of", hex="adfa-0923") == "pine giant eagle"


def test_a_number_sent_as_text_is_read(get: Get) -> None:
    # the command line sends every value as text
    assert get("words/of", number="648264", bits="14") == "sticky otter"


@pytest.mark.parametrize(
    ("bits", "words"),
    [(1, 1), (7, 1), (8, 2), (14, 2), (15, 3), (21, 3), (28, 4), (32, 5), (35, 5)],
)
def test_bits_asked_for_give_the_fewest_words_that_carry_them(
    get: Get, bits: int, words: int
) -> None:
    assert word_count(bits) == words
    assert len(get("words/of", hex="adfa0923", bits=bits).split()) == words


def test_a_shorter_name_is_the_end_of_the_longer_one(get: Get) -> None:
    names = [get("words/of", hex="adfa0923", bits=7 * n) for n in range(1, 6)]
    assert names == [
        "eagle",
        "giant eagle",
        "pine giant eagle",
        "bouncy pine giant eagle",
        "cyan bouncy pine giant eagle",
    ]


def test_the_front_of_a_key_is_what_is_cut_off(get: Get) -> None:
    # 21 bits are the last five hex digits and one bit of the sixth
    assert get("words/of", hex="ffffffadfa0923") == "pine giant eagle"
    assert get("words/of", hex="1a0923") == "pine giant eagle"
    assert get("words/of", hex="0923", bits=14) == "giant eagle"
    assert get("words/of", hex="adfa0924") != "pine giant eagle"


def test_a_uuid_is_a_key(get: Get) -> None:
    name = get("words/of", hex="550e8400-e29b-41d4-a716-446655440000", bits=28)
    assert name == "nimble jade active acorn"


def test_words_past_the_front_of_a_key_are_the_first_of_their_lists() -> None:
    assert to_words(5, 35) == f"amber active amber active {NOUNS[5]}"


def test_keys_that_differ_in_the_bits_asked_for_have_different_names() -> None:
    assert len({to_words(key) for key in range(5000)}) == 5000
    assert len({to_words(key, 14) for key in range(2**14)}) == 2**14
    assert to_words(2**14 + 7, 14) == to_words(7, 14)


def test_naming_needs_nothing_from_the_host() -> None:
    assert Words().of(None, hex="adfa0923") == "pine giant eagle"
    assert Words().read(None, q="giant eagle").startswith("2339 ")


# ── a name back to its bits ─────────────────────────────────────────


def test_a_name_reads_back_as_the_last_bits_of_its_key(get: Get) -> None:
    assert get("words/read", q="pine giant eagle") == (
        "1706275 (hex 1a0923): the last 21 bits of a key"
    )
    assert KEY % 2**21 == 1706275
    assert get("words/read", q="giant eagle") == (
        "2339 (hex 923): the last 14 bits of a key"
    )


@pytest.mark.parametrize(
    "said",
    [
        "Pine Giant Eagle",
        "pine-giant-eagle",
        "pine, giant, eagle",
        " pine  giant\teagle ",
    ],
)
def test_a_name_is_read_however_it_is_set_apart(said: str) -> None:
    assert to_number(said) == (1706275, 21)


def test_every_name_reads_back_to_the_bits_it_was_made_of() -> None:
    draw = random.Random(20261129)
    for _ in range(2000):
        key = draw.getrandbits(draw.randint(1, MAX_BITS))
        bits = draw.randint(1, 70)
        carried = WORD_BITS * word_count(bits)
        assert to_number(to_words(key, bits)) == (key % 2**carried, carried)


def test_the_longest_name_reads_back(get: Get) -> None:
    longest = to_words(2**MAX_BITS - 1, MAX_BITS)
    assert len(longest.split()) == word_count(MAX_BITS) == 37
    assert get("words/read", q=longest).endswith(": the last 259 bits of a key")


# ── refusals ────────────────────────────────────────────────────────


def refusal(get: Get, path: str, **arguments: Any) -> str:
    with pytest.raises(BadInput) as refused:
        get(path, **arguments)
    return refused.value.render()


def test_a_key_is_given_once(get: Get) -> None:
    said = f"[error:BadInput] give the key as `hex` or as `number`, one of the two\nhint: {OF}"
    assert refusal(get, "words/of") == said
    assert refusal(get, "words/of", hex="ff", number=255) == said
    assert refusal(get, "words/of", bits=14) == said


@pytest.mark.parametrize("key", ["0xadfa0923", "llama", "", "-", "ad fa", "f" * 65])
def test_hex_that_is_not_hex_is_refused(get: Get, key: str) -> None:
    assert refusal(get, "words/of", hex=key) == (
        "[error:BadInput] `hex` is 1 to 64 of the digits 0-9 and a-f, hyphens"
        f" between them allowed, got {key!r}\nhint: {OF}"
    )


def test_a_number_below_zero_or_too_long_is_refused(get: Get) -> None:
    assert refusal(get, "words/of", number=-3) == (
        "[error:BadInput] `number` is a whole number, 0 or more, got -3\n"
        f"hint: {OF_NUMBER}"
    )
    assert get("words/of", number=2**MAX_BITS - 1, bits=7) == "teapot"
    assert refusal(get, "words/of", number=2**MAX_BITS) == (
        f"[error:BadInput] `number` has more than 256 bits\nhint: {OF}"
    )


@pytest.mark.parametrize("bits", [0, -7, 257])
def test_bits_out_of_range_are_refused(get: Get, bits: int) -> None:
    assert refusal(get, "words/of", hex="adfa0923", bits=bits) == (
        f"[error:BadInput] `bits` is a whole number from 1 to 256, got {bits}\n"
        f"hint: {OF}"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        {"hex": 40219358},
        {"number": 6.5},
        {"number": "many"},
        {"hex": "ff", "bits": "few"},
    ],
)
def test_a_value_of_the_wrong_type_is_a_refusal(
    registry: Registry, arguments: dict[str, Any]
) -> None:
    with pytest.raises(DispatchError) as refused:
        registry.resolve("get", {"path": "words/of", **arguments})
    assert refused.value.code == "BadInput"
    assert refused.value.message.startswith("words/of: `")
    assert refused.value.hint == (
        'words/of(hex=null, number=null, bits=21); the path "words/of?" explains them'
    )


def test_a_yes_is_no_number_and_no_count_of_bits() -> None:
    yes: Any = True
    with pytest.raises(BadInput, match="`number` is a whole number"):
        Words().of(None, number=yes)
    with pytest.raises(BadInput, match="`bits` is a whole number"):
        Words().of(None, hex="ff", bits=yes)


def test_a_word_that_is_not_of_its_list_is_named(get: Get) -> None:
    assert refusal(get, "words/read", q="green llama shoe") == (
        "[error:BadInput] 'llama' is not one of the adjectives of a name"
        f" (word 2 of 3; the order is {ORDER})\nhint: {READ}"
    )
    # the right words in the wrong order
    assert refusal(get, "words/read", q="eagle giant") == (
        "[error:BadInput] 'eagle' is not one of the adjectives of a name"
        f" (word 1 of 2; the order is {ORDER})\nhint: {READ}"
    )
    assert refusal(get, "words/read", q="giant pine eagle").startswith(
        "[error:BadInput] 'giant' is not one of the colours of a name (word 1 of 3;"
    )
    assert refusal(get, "words/read", q="adfa0923").startswith(
        "[error:BadInput] 'adfa0923' is not one of the nouns of a name (word 1 of 1;"
    )


@pytest.mark.parametrize("said", ["", "  ", " - , "])
def test_no_words_are_refused(get: Get, said: str) -> None:
    assert refusal(get, "words/read", q=said) == (
        f"[error:BadInput] there are no words to read\nhint: {READ}"
    )


def test_more_words_than_the_longest_name_are_refused(get: Get) -> None:
    too_long = "active " + to_words(0, MAX_BITS)
    assert len(too_long.split()) == 38
    assert refusal(get, "words/read", q=too_long) == (
        f"[error:BadInput] a name has at most 37 words\nhint: {READ}"
    )


@pytest.mark.parametrize(
    ("hint", "answer"),
    [
        (OF, "pine giant eagle"),
        (OF_NUMBER, "saffron sticky otter"),
        (READ, "1706275 (hex 1a0923): the last 21 bits of a key"),
    ],
)
def test_every_hint_is_a_call_that_works(
    registry: Registry, hint: str, answer: str
) -> None:
    ((tool, arguments),) = list(registry.example_calls(hint))
    found = registry.resolve(tool, arguments)
    assert isinstance(found, Bound)
    assert found.run(None) == answer


def test_the_functions_refuse_what_the_actions_refuse() -> None:
    with pytest.raises(ValueError, match="0 or more"):
        to_words(-1)
    with pytest.raises(ValueError, match="1 bit or more"):
        to_words(5, 0)
    with pytest.raises(ValueError, match="'shoe' is not one of the nouns"):
        to_number("shoe")
