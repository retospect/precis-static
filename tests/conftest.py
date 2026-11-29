from __future__ import annotations

from collections.abc import Callable

import pytest
from mcp_dispatch import Registry

from tests import helpers

Get = Callable[..., str]


@pytest.fixture(scope="session")
def registry() -> Registry:
    return helpers.build_registry()


@pytest.fixture
def calc(registry: Registry) -> Callable[[str], str]:
    """``calc/eval`` for one expression; a refusal is raised."""
    return lambda q: helpers.call(registry, "calc/eval", q=q)


@pytest.fixture
def get(registry: Registry) -> Get:
    """Any path through the ``get`` tool; a refusal is raised."""
    return lambda path, **arguments: helpers.call(registry, path, **arguments)


@pytest.fixture
def said(registry: Registry) -> Get:
    """Any path through the ``get`` tool, as the text an assistant reads."""
    return lambda path, **arguments: helpers.said(registry, path, **arguments)
