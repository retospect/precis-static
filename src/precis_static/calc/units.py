"""Recognize physical quantities and convert their units with Pint."""

from __future__ import annotations

import re
import tokenize
from typing import Any

import pint

from precis_static._refuse import BadInput

from ._hints import EVAL

# ── unit conversion (pint) ─────────────────────────────────────────
#
# calc's second job: local, offline, unambiguous unit conversion. A
# query carrying an explicit ``to`` / ``in`` / ``->`` clause is routed
# here *before* sympy: sympy would read ``3 ft to m`` as the product of
# free symbols and cheerfully echo it. pint is chosen over
# sympy.physics.units for the curated, disambiguating registry: it keeps
# ``ton`` (US short) distinct from ``metric_ton``/``long_ton``, US
# ``gallon`` from ``imperial_gallon``, mass ``oz`` from ``fluid_ounce``,
# and *raises* on an unknown unit rather than silently inventing a
# symbol: which is exactly the "unambiguous" property we want.


# ``->`` is unambiguous; for the word separators we take the RIGHTMOST
# ``to``/``in`` (greedy ``.+``) so ``3 ft + 2 in to cm`` splits at
# `` to ``, leaving the inch in the source expression intact. ``to`` is
# tried before ``in`` because ``in`` collides with the inch unit.
_TO_RE = re.compile(r"^(?P<src>.+)\s+to\s+(?P<dst>\S.*)$", re.IGNORECASE)
_UNIT_SIDE_RE = re.compile(r"^[^\W\d_°µΩ]?[\w°µΩ/*^ .\-]*$")
_IN_RE = re.compile(r"^(?P<src>.+)\s+in\s+(?P<dst>\S.*)$", re.IGNORECASE)

# Split ``"100 degC"`` → magnitude ``100`` + unit ``degC`` for the offset-
# unit (temperature) path, where the magnitude and unit must be handed to
# pint's Quantity() separately (see _parse_quantity).
_MAGNITUDE_UNIT_RE = re.compile(
    r"^\s*(?P<mag>[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s+(?P<unit>.+?)\s*$"
)

# Unit tokens for the "you named a unit but didn't ask to convert it"
# near-miss nudge (``3 feet``, ``hogshead``). Only ≥2-char, low-collision
# abbreviations + full names: bare ``m``/``g``/``l``/``in`` are omitted
# because they clash with ordinary symbolic variables and the English word
# "in". A number glued to one of these (``\d\s*<unit>``) is the strong
# signal; a few unambiguous nouns (``hogshead``, ``gallon``) also fire on
# their own. See _is_unit_ish: this only ever runs on already-degenerate
# input (parse-fail / bare-symbol echo), never on valid math.
_UNIT_TOKENS = (
    "cm|mm|km|nm|um|ft|yd|inch|inches|foot|feet|meter|meters|metre|metres|"
    "kilometer|kilometers|mile|miles|yard|yards|micron|microns|furlong|furlongs|"
    "kg|mg|lb|lbs|oz|gram|grams|kilogram|kilograms|pound|pounds|ounce|ounces|"
    "ton|tons|tonne|tonnes|stone|"
    "ml|cl|dl|gal|liter|liters|litre|litres|gallon|gallons|pint|pints|"
    "quart|quarts|cup|cups|hogshead|hogsheads|barrel|barrels|acre|acres|"
    "celsius|fahrenheit|kelvin|degC|degF|degK|"
    "joule|joules|calorie|calories|cal|kwh|watt|watts|psi|bar|atm|mph|kph|knot|knots"
)
_NUM_UNIT_RE = re.compile(rf"\d\s*(?:{_UNIT_TOKENS})\b", re.IGNORECASE)
_STANDALONE_UNIT_RE = re.compile(
    r"\b(?:hogshead|gallon|fahrenheit|celsius|kelvin|ounce|furlong|acre|"
    r"tonne|litre|liter|kilometer|kilogram|fluid_ounce)s?\b",
    re.IGNORECASE,
)

# A single UnitRegistry is expensive to build (parses the full
# definitions file) and safe to share: it's an immutable lookup table
# once constructed. Cache it for the life of the process.
_UREG: Any = None


def _split_conversion(expr_str: str) -> tuple[str, str] | None:
    """Split ``"3 ft to m"`` → ``("3 ft", "m")`` when the query is a
    conversion, else ``None`` so ordinary math falls through to sympy."""
    if "->" in expr_str:
        src, _, dst = expr_str.partition("->")
        src, dst = src.strip(), dst.strip()
        return (src, dst) if src and dst else None
    for pattern in (_TO_RE, _IN_RE):
        m = pattern.match(expr_str)
        if m:
            src, dst = m.group("src").strip(), m.group("dst").strip()
            # "x in [x]" and "for i in range(3)" are no conversions
            if src and dst and (pattern is _TO_RE or _UNIT_SIDE_RE.match(dst)):
                return src, dst
    return None


def _is_unit_ish(expr_str: str) -> bool:
    """True when the expression names a physical unit but *isn't* a
    conversion: the ``3 feet`` / ``hogshead`` near-miss where an agent
    reached for calc with a unit in hand but didn't use a ``to`` clause.

    Returns False for a real conversion (already routed to pint) so we
    never double-nudge. Callers gate this behind an already-degenerate
    result (parse failure or a bare-symbol echo), so it never fires on
    valid math: ``3 kg`` there is far more likely a unit than a stray
    ``kg`` symbol worth echoing.
    """
    if _split_conversion(expr_str) is not None:
        return False
    return bool(_NUM_UNIT_RE.search(expr_str) or _STANDALONE_UNIT_RE.search(expr_str))


def _unit_registry(pint: Any) -> Any:
    global _UREG
    if _UREG is None:
        _UREG = pint.UnitRegistry()
    return _UREG


def _parse_quantity(pint: Any, ureg: Any, text: str) -> Any:
    """Parse the source side into a pint Quantity.

    ``parse_expression`` handles unit arithmetic (``3 ft + 2 in``) but
    rejects offset units (temperature) with ``OffsetUnitCalculusError``:
    ``100 degC`` parses as ``100 * degC`` and multiplying a scalar by an
    offset unit is ambiguous. The string form ``Quantity("100 degC")``
    hits the same wall: the *only* form that works is magnitude and unit
    passed **separately** (``Quantity(100.0, "degC")``), which reads
    ``100 degC`` as a point on the scale, not a multiplication. So on the
    offset error we split the leading numeric magnitude from the unit and
    rebuild that way.

    A bare unit with no magnitude (``ft`` in ``ft to m``) can come back
    as a :class:`pint.Unit` rather than a Quantity on some pint versions;
    normalise it to ``1 <unit>`` so the caller always gets a Quantity
    with ``.magnitude`` / ``.to``.
    """
    try:
        parsed = ureg.parse_expression(text)
    except pint.OffsetUnitCalculusError:
        m = _MAGNITUDE_UNIT_RE.match(text)
        if m is None:
            raise
        parsed = ureg.Quantity(float(m.group("mag")), m.group("unit"))
    if isinstance(parsed, pint.Unit):
        return ureg.Quantity(1, parsed)
    return parsed


def _format_quantity(qty: Any) -> str:
    """Compact, low-token rendering: magnitude at 6 significant figures +
    the abbreviated unit symbol: ``0.9144 m``, ``96.52 cm``,
    ``907.185 kg``."""
    return f"{qty.magnitude:.6g} {qty.units:~}"


def _try_unit_conversion(expr_str: str) -> str | None:
    """The converted quantity as text, or ``None`` when the query is no
    conversion (so the expression goes on to sympy)."""
    split = _split_conversion(expr_str)
    if split is None:
        return None
    src, dst = split
    ureg = _unit_registry(pint)
    try:
        converted = _parse_quantity(pint, ureg, src).to(dst)
    except pint.UndefinedUnitError as e:
        raise BadInput(
            f"unknown unit in {expr_str!r}: {e}. Use a full, explicit unit "
            "name to disambiguate: metric_ton / long_ton, imperial_gallon, "
            "fluid_ounce.",
            next=EVAL % "1 ton to kg",
        ) from e
    except pint.DimensionalityError as e:
        raise BadInput(
            f"incompatible units in {expr_str!r}: {e}",
            next=EVAL % "3 ft to m",
        ) from e
    except (
        pint.PintError,
        ValueError,
        TypeError,
        AssertionError,
        SyntaxError,
        tokenize.TokenError,
    ) as e:
        # Everything else pint can throw (bad offset arithmetic, parse
        # gaps): keep the agent-facing message short + structural.
        raise BadInput(
            f"could not convert {expr_str!r}: {str(e) or type(e).__name__}",
            next=EVAL % "3 ft to m",
        ) from e

    return f"{src} = {_format_quantity(converted)}"
