"""``random/slug``: a random short identifier.

Ported from the ``view='slug'`` tests of ``tests/test_random.py`` of
precis-mcp. What was ``args={'len': ..., 'alphabet': ...}`` is two plain
arguments; a value of the wrong type is refused by the type hint before the
action runs.
"""

from __future__ import annotations

from typing import Any

import pytest
from mcp_dispatch import DispatchError, Registry

from precis_static import BadInput
from precis_static.random import ALPHABETS, MAX_LEN, MIN_LEN, Random
from tests.conftest import Get

HINT = 'get {"path": "random/slug", "len": 8}'
CROCKFORD = "abcdefghijkmnpqrstuvwxyz23456789"


def test_slug_defaults(get: Get) -> None:
    """The default name uses four unambiguous Crockford characters."""
    assert ALPHABETS["crockford"] == CROCKFORD
    slug = get("random/slug")
    assert len(slug) == 4 and set(slug) <= set(CROCKFORD)


def test_slug_draws_each_character_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every character comes from a fresh draw, even across calls without a host."""
    draws = iter("abcbca")

    def choose(alphabet: str) -> str:
        assert alphabet == "abc"
        return next(draws)

    monkeypatch.setattr("precis_static.random.secrets.choice", choose)
    plugin = Random()
    assert plugin.slug(None, len=3, alphabet="abc") == "abc"
    assert plugin.slug(None, len=3, alphabet="abc") == "bca"


def test_slug_custom_length(get: Get) -> None:
    """Accept both length boundaries and numeric text from the CLI."""
    assert len(get("random/slug", len=MIN_LEN)) == 1
    assert len(get("random/slug", len=MAX_LEN)) == 64
    assert len(get("random/slug", len="8")) == 8


@pytest.mark.parametrize("n", [0, 65, -1])
def test_slug_length_out_of_range(get: Get, n: int) -> None:
    with pytest.raises(BadInput) as refused:
        get("random/slug", len=n)
    assert refused.value.render() == (
        f"[error:BadInput] `len` is a whole number from 1 to 64, got {n}\nhint: {HINT}"
    )


@pytest.mark.parametrize("n", ["four", 8.5, None, [8]])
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


@pytest.mark.parametrize(
    ("name", "letters"),
    [
        ("lower", "abcdefghijklmnopqrstuvwxyz"),
        ("alnum", "abcdefghijklmnopqrstuvwxyz0123456789"),
        ("crockford", CROCKFORD),
        ("ab", "ab"),
    ],
)
def test_slug_uses_the_selected_alphabet(get: Get, name: str, letters: str) -> None:
    """Named alphabets expand to their characters and custom ones pass through."""
    slug = get("random/slug", len=20, alphabet=name)
    assert len(slug) == 20 and set(slug) <= set(letters)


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
