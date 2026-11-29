"""What every test file shares: a registry with the five plugins, and a call.

A call goes through the registry, as an assistant's does: ``call`` gives the
answer or raises the refusal, ``said`` gives either as the text an assistant
reads. The clock of ``time`` is pinned (a Friday, 14:30 UTC) and the server's
zone is Zurich, so nothing here reads the wall clock or the host's zone.
"""

from __future__ import annotations

from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from mcp_dispatch import Bound, Registry, command

from precis_static.calc import Calc
from precis_static.chem import Chem
from precis_static.random import Random
from precis_static.time import Time
from precis_static.words import Words

NOW = datetime(2026, 10, 9, 14, 30, tzinfo=UTC)
ZURICH = ZoneInfo("Europe/Zurich")
ROOT = Path(__file__).resolve().parent.parent


class PinnedTime(Time):
    """A clock that stands still at 2026-10-09T14:30:00Z, in Zurich."""

    def __init__(self) -> None:
        super().__init__(clock=lambda: NOW, local_zone=ZURICH)

    @classmethod
    def skills_dir(cls) -> Path | None:
        # the skills are beside the class this one stands in for
        return Time.skills_dir()


def clock(now: datetime = NOW, zone: tzinfo = ZURICH) -> Time:
    """A ``Time`` made by hand, for a test that needs another instant."""
    return Time(clock=lambda: now, local_zone=zone)


def build_registry() -> Registry:
    registry = Registry(skills_from="files")
    registry.register("calc", Calc)
    registry.register("chem", Chem)
    registry.register("random", Random)
    registry.register("time", PinnedTime)
    registry.register("words", Words)
    return registry


def call(registry: Registry, path: str, **arguments: Any) -> str:
    """The answer to ``get {"path": path, ...}``; a refusal is raised."""
    found = registry.resolve("get", {"path": path, **arguments})
    assert isinstance(found, Bound), f"{path} answered with help"
    return found.run(None)


def said(registry: Registry, path: str, **arguments: Any) -> str:
    """The same call as text: the answer, or ``[error:Code] ...``."""
    return command.answer(registry, "get", {"path": path, **arguments})


def lines(text: str) -> dict[str, str]:
    """``key: value`` lines of an answer as a dict."""
    return {
        key.strip(): value.strip()
        for key, value in (line.split(":", 1) for line in text.splitlines())
    }
