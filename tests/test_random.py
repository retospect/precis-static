"""``random/slug``: a random short identifier.

Ported from the ``view='slug'`` tests of ``tests/test_random.py`` of
precis-mcp. What was ``args={'len': ..., 'alphabet': ...}`` is two plain
arguments; a value of the wrong type is refused by the type hint before the
action runs.
"""

from __future__ import annotations

from typing import Any

import pytest
from mcp_dispatch import Bound, DispatchError, Registry

from precis_static._refuse import BadInput
from precis_static.random import ALPHABETS, MAX_LEN, MIN_LEN, Random
from tests.conftest import Get

HINT = 'get {"path": "random/slug", "len": 8}'
CROCKFORD = "abcdefghijkmnpqrstuvwxyz23456789"


def test_slug_default_4_chars_crockford(get: Get) -> None:
    slug = get("random/slug")
    assert "\n" not in slug  # the identifier alone, on one line
    assert len(slug) == 4
    assert all(c in CROCKFORD for c in slug), (
        f"slug {slug!r} has characters outside the Crockford alphabet"
    )


def test_crockford_leaves_out_what_is_taken_for_each_other() -> None:
    assert ALPHABETS["crockford"] == CROCKFORD
    assert len(CROCKFORD) == 32
    assert not set("01lo") & set(CROCKFORD)


def test_slug_needs_nothing_from_the_host() -> None:
    """Minting is stateless: no store, no ``call``, a plugin made by hand."""
    assert len(Random().slug(None)) == 4


def test_slug_freshly_random(get: Get) -> None:
    """Successive calls differ: 4 characters of 32 are about one in a million."""
    slugs = {get("random/slug") for _ in range(20)}
    # one birthday collision in 20 draws is about 1 in 5000, two about 1 in
    # 10^8: freshness is what is tested, not uniqueness
    assert len(slugs) >= 19


def test_slug_custom_length(get: Get) -> None:
    assert len(get("random/slug", len=8)) == 8
    assert len(get("random/slug", len=MIN_LEN)) == 1
    assert len(get("random/slug", len=MAX_LEN)) == 64


def test_len_sent_as_text_of_a_number_is_read(get: Get) -> None:
    # the command line sends every value as text
    assert len(get("random/slug", len="8")) == 8


@pytest.mark.parametrize("n", [0, 65, -1])
def test_slug_length_out_of_range(get: Get, n: int) -> None:
    with pytest.raises(BadInput) as refused:
        get("random/slug", len=n)
    assert refused.value.render() == (
        f"[error:BadInput] `len` is a whole number from 1 to 64, got {n}\nhint: {HINT}"
    )


@pytest.mark.parametrize("n", ["four", "eight", 8.5, None, [8]])
def test_slug_non_integer_length(registry: Registry, n: Any) -> None:
    """A length that is no whole number is a refusal, not a TypeError."""
    with pytest.raises(DispatchError) as refused:
        registry.resolve("get", {"path": "random/slug", "len": n})
    assert refused.value.code == "BadInput"
    assert refused.value.message.startswith("random/slug: `len`: ")
    assert refused.value.hint == (
        'random/slug(len=4, alphabet="crockford");'
        ' the path "random/slug?" explains them'
    )


def test_a_yes_is_no_length() -> None:
    yes: Any = True
    with pytest.raises(BadInput, match="whole number"):
        Random().slug(None, len=yes)


def test_slug_named_alphabets(get: Get) -> None:
    slug = get("random/slug", len=20, alphabet="lower")
    assert all(c in "abcdefghijklmnopqrstuvwxyz" for c in slug)
    slug = get("random/slug", len=20, alphabet="alnum")
    assert all(c in "abcdefghijklmnopqrstuvwxyz0123456789" for c in slug)
    slug = get("random/slug", len=20, alphabet="crockford")
    assert all(c in CROCKFORD for c in slug)


def test_slug_custom_alphabet_literal(get: Get) -> None:
    """Characters of the caller's own are taken as they are."""
    slug = get("random/slug", len=32, alphabet="ab")
    assert len(slug) == 32
    assert set(slug) <= {"a", "b"}


def test_every_character_of_an_alphabet_is_drawn(get: Get) -> None:
    # 64 draws of 3: one is missing about once in 10^11
    assert set(get("random/slug", len=64, alphabet="xyz")) == {"x", "y", "z"}


def test_slug_alphabet_too_short(get: Get) -> None:
    """An alphabet of one character would mint the same slug every time."""
    with pytest.raises(BadInput) as twice:
        get("random/slug", alphabet="aaa")  # three characters, one distinct
    assert twice.value.render() == (
        f"[error:BadInput] `alphabet` names a character twice: 'aaa'\nhint: {HINT}"
    )
    with pytest.raises(BadInput) as short:
        get("random/slug", alphabet="x")
    assert short.value.render() == (
        "[error:BadInput] `alphabet` is one of alnum, crockford, lower, or two or"
        " more characters of your own, got 'x'\n"
        f"hint: {HINT}"
    )
    with pytest.raises(BadInput):
        get("random/slug", alphabet="")


def test_slug_alphabet_that_is_no_text(registry: Registry) -> None:
    with pytest.raises(DispatchError) as refused:
        registry.resolve("get", {"path": "random/slug", "alphabet": 42})
    assert refused.value.code == "BadInput"
    assert "`alphabet`" in refused.value.message
    not_text: Any = 42
    with pytest.raises(BadInput, match="alphabet"):
        Random().slug(None, alphabet=not_text)


def test_bad_slug_len_names_a_working_call(registry: Registry, get: Get) -> None:
    """A refused length names a call that works."""
    with pytest.raises(BadInput) as refused:
        get("random/slug", len=100)
    assert refused.value.hint == HINT
    ((tool, arguments),) = list(registry.example_calls(refused.value.hint))
    found = registry.resolve(tool, arguments)
    assert isinstance(found, Bound)
    assert len(found.run(None)) == 8
