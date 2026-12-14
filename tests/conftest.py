from __future__ import annotations

import sys
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from mcp_dispatch import Registry

import precis_static
from tests import helpers

Get = Callable[..., str]


def pytest_configure(config: pytest.Config) -> None:
    """Supply real wheel entry points for the source-only package check.

    The checker puts src on sys.path without installing this distribution.
    Append the wheel last so code still comes from the measured source.
    Never substitute for missing metadata in an installed test.
    """
    try:
        distribution("precis-static")
    except PackageNotFoundError:
        assert Path(precis_static.__file__).is_relative_to(helpers.ROOT / "src")
        from hatchling.build import build_wheel

        folder = TemporaryDirectory()
        config.add_cleanup(folder.cleanup)
        wheel = str(Path(folder.name) / build_wheel(folder.name))
        sys.path.append(wheel)
        config.add_cleanup(lambda: sys.path.remove(wheel))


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
