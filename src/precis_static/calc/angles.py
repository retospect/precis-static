"""Read explicit angle units and handle trigonometric arguments and results."""

from __future__ import annotations

import math
import re
from typing import Any

from precis_static import BadInput


def format_number(x: float) -> str:
    """A bare number at the precision it needs to be read back exactly,
    with no trailing ``.0``."""
    if not math.isfinite(x):
        raise BadInput(f"cannot format a non-finite number: {x!r}")
    if x == 0:
        return "0"
    if x == int(x) and abs(x) < 1e16:
        return str(int(x))
    text = repr(float(x))
    return text[:-2] if text.endswith(".0") else text


def format_angle_both(radians: float) -> str:
    """An angle in both forms, for a caller who named no unit:
    ``"90° (1.5708 rad)"``."""
    if not math.isfinite(radians):
        raise BadInput(f"cannot format a non-finite angle: {radians!r}")
    return f"{math.degrees(radians):.3g}° ({radians:.5g} rad)"


_ANGLE_LIT_RE = re.compile(
    r"(?<![\w.])(?P<number>(?:\d++(?:\.\d*+)?|\.\d++)(?:[eE][+-]?\d++)?)"
    r"\s*+(?:\^\s*+)?(?P<brace>\{)?"
    r"(?P<unit>\\circ|°|degrees|degree|deg|radians|radian|rad)"
    r"(?(brace)\})(?![A-Za-z0-9_(])"
)

_DEG_MARK = "angleunit_deg__"
_RAD_MARK = "angleunit_rad__"


def _mark_angle_units(expr_str: str) -> str:
    """Rewrite ``30 deg`` / ``30°`` / ``30\\circ`` / ``1.5 rad`` literals
    to ``(30*angleunit_deg__)`` / ``(1.5*angleunit_rad__)`` marker products
    the trig wrappers resolve: so a bare numeric argument is
    distinguishable from a unit-tagged one."""

    def sub(m: re.Match[str]) -> str:
        mark = _RAD_MARK if m["unit"].startswith("rad") else _DEG_MARK
        return f"({m['number']}*{mark})"

    return _ANGLE_LIT_RE.sub(sub, expr_str)


def _strip_angle_units(sympy: Any, expr: Any) -> Any:
    """Resolve the unit markers: deg → pi/180, rad → 1."""
    atoms = getattr(expr, "free_symbols", None)
    if not atoms:
        return expr
    subs = {}
    for sym in atoms:
        if sym.name == _DEG_MARK:
            subs[sym] = sympy.pi / 180
        elif sym.name == _RAD_MARK:
            subs[sym] = 1
    return expr.subs(subs) if subs else expr


def _strip_collection(sympy: Any, obj: Any) -> Any:
    """Resolve unit markers inside list/tuple/set/dict results."""
    if isinstance(obj, dict):
        return {
            _strip_collection(sympy, k): _strip_collection(sympy, v)
            for k, v in obj.items()
        }
    if isinstance(obj, (list, tuple, set, frozenset)):
        return type(obj)(_strip_collection(sympy, v) for v in obj)
    return _strip_angle_units(sympy, obj)


def _inverse_angle_note(sympy: Any, result: Any, used: dict[str, Any]) -> str:
    """Both forms of a numeric inverse-trig result (the caller named no
    unit, so respond with both: ``30° (0.5236 rad)``)."""
    if used.get("inv_value") is None or result != used["inv_value"]:
        return ""
    if not getattr(result, "is_number", False):
        return ""
    try:
        radians = float(result)
    except (TypeError, ValueError):
        return ""
    return f"\n(angle: {format_angle_both(radians)})"


def _forward(sympy: Any, markers: set[Any], name: str, fn: Any) -> Any:
    def f(a: Any) -> Any:
        arg = sympy.sympify(a)
        syms = set(getattr(arg, "free_symbols", set()))
        if syms - markers:
            return fn(arg)  # symbolic → sympy-native
        if syms or arg.has(sympy.pi) or arg == 0:
            return fn(_strip_angle_units(sympy, arg))
        shown = str(arg) if not arg.is_finite else format_number(float(arg))
        raise BadInput(
            f"{name}({shown}): an angle argument needs an explicit unit",
            next=(
                f"{name}({shown} deg)? {name}({shown} rad)? "
                f"(or build from pi: {name}(pi/6))"
            ),
        )

    return f


def _angle_locals(sympy: Any, used: dict[str, Any]) -> dict[str, Any]:
    """Trig builtins with explicit angle units on **numeric** arguments.

    A forward function's numeric argument must carry a unit
    (``30 deg`` / ``1.5 rad`` markers) or be built from ``pi``
    (``pi/6`` is unambiguous radians); a bare numeric (``sin(30)``) is
    rejected with the shared two-reading hint. A *symbolic* argument
    (``sin(x)`` inside ``integrate``) passes to sympy untouched: the
    symbol is unitless, so there is no ambiguity and calculus stays
    clean. Inverse functions return sympy-native radians;
    ``used['inv_value']`` records the result so the answer gains the both-forms note.
    """
    deg_sym, rad_sym = sympy.Symbol(_DEG_MARK), sympy.Symbol(_RAD_MARK)
    out: dict[str, Any] = {_DEG_MARK: deg_sym, _RAD_MARK: rad_sym}
    markers = {deg_sym, rad_sym}

    def inv(fn: Any) -> Any:
        def f(a: Any) -> Any:
            out_val = fn(a)
            if not getattr(sympy.sympify(a), "free_symbols", set()):
                used["inv_value"] = out_val
            return out_val

        return f

    for name in ("sin", "cos", "tan", "sec", "csc", "cot"):
        out[name] = _forward(sympy, markers, name, getattr(sympy, name))
    for name in ("asin", "acos", "atan", "acot", "asec", "acsc"):
        out[name] = inv(getattr(sympy, name))

    def _atan2(y: Any, x: Any) -> Any:
        if not (
            getattr(sympy.sympify(y), "free_symbols", set())
            or getattr(sympy.sympify(x), "free_symbols", set())
        ):
            used["inv_value"] = sympy.atan2(y, x)
        return sympy.atan2(y, x)

    out["atan2"] = _atan2
    return out
