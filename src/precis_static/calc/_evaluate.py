"""Answer calculator queries and render the results."""

from __future__ import annotations

import ast
import re
from typing import Any

import sympy

from precis_static._refuse import BadInput

from ._hints import EVAL
from .angles import (
    _angle_locals,
    _inverse_angle_note,
    _mark_angle_units,
    _strip_angle_units,
    _strip_collection,
)
from .guard import _IN_CALC
from .interpreter import _data, _Run, parse
from .names import _OTHER_NAMES
from .units import _is_unit_ish, _try_unit_conversion

#: Names of :data:`_OTHER_NAMES` that are also written between two values,
#: as an operator (``7 mod 3``, ``5 choose 2``). calc has no such operator.
_INFIX_WORDS = frozenset({"mod", "choose", "ncr", "pow"})
_INFIX_RE = re.compile(r"(?<=[\w)\]])\s+([A-Za-z]+)\s+(?=[\w(\[])")


def _infix_word(expr_str: str) -> str | None:
    """A word of :data:`_INFIX_WORDS` that stands between two values."""
    for found in _INFIX_RE.finditer(expr_str):
        if found.group(1).lower() in _INFIX_WORDS:
            return found.group(1)
    return None


def evaluate(expr_str: str) -> str:
    """The answer to one expression, as ``calc/eval`` gives it."""
    # A `to` / `in` / `->` clause means a unit conversion: hand it to pint
    # before sympy sees it (sympy would read "3 ft to m" as a product of
    # free symbols). None when the query is no conversion.
    converted = _try_unit_conversion(expr_str)
    if converted is not None:
        return converted
    # Angles are explicit: ``30 deg`` / ``1.5 rad`` literals become
    # unit-marker symbols, the trig wrappers resolve them and refuse a bare
    # numeric argument; symbolic arguments stay sympy's own.
    used: dict[str, Any] = {"inv_value": None}
    try:
        local_dict = _angle_locals(sympy, used)
        tree = parse(_mark_angle_units(expr_str), local_dict)
    except BadInput:
        raise
    except Exception as e:
        word = _infix_word(expr_str)
        if word is not None:
            written, example = _OTHER_NAMES[word.lower()]
            raise BadInput(
                f"could not parse expression: {expr_str!r}. calc has no "
                f"operator {word!r}: write {written}.",
                next=EVAL % example,
            ) from e
        if _is_unit_ish(expr_str):
            raise BadInput(
                f"could not parse expression: {expr_str!r}. That looks "
                "like a unit conversion: calc converts units when you "
                "give it a 'to' clause.",
                next=EVAL % "3 ft to m",
            ) from e
        raise BadInput(
            f"could not parse expression: {expr_str!r}", next=EVAL % "2+3*4"
        ) from e
    token = _IN_CALC.set(True)
    try:
        return _answer(expr_str, tree, local_dict, used)
    except BadInput:
        raise
    except Exception as e:
        # whatever sympy raises is an answer, not a crash of the host
        raise BadInput(
            f"could not evaluate {expr_str!r}: {type(e).__name__}",
            next=EVAL % "integrate(sin(x), x)",
        ) from e
    finally:
        _IN_CALC.reset(token)


def _answer(
    expr_str: str,
    tree: ast.Expression,
    local_dict: dict[str, Any],
    used: dict[str, Any],
) -> str:
    expr = _Run(local_dict).value(tree.body)
    # ``solve`` and its kind answer with plain lists, tuples and dicts
    if isinstance(expr, (list, tuple, dict, set, frozenset)):
        return f"{expr_str} = {_humanise(_strip_collection(sympy, expr))}"
    # a yes or no (``isprime(97)``), a matrix, a plain number of Python
    if isinstance(expr, sympy.MatrixBase):
        return f"{expr_str} = {_strip_angle_units(sympy, expr)}"
    if not isinstance(expr, sympy.Basic):
        return f"{expr_str} = {expr}"
    result = _strip_angle_units(sympy, expr)
    result = _data(result.doit())

    # sympy reads any identifier as a free symbol, so ``one plus two`` or a
    # mistyped name comes back as it went in. A result equal to the input
    # that still has free symbols is a slip, not mathematics.
    try:
        simplified = sympy.simplify(result) if not result.is_number else result
    except Exception:
        simplified = result
    _data(simplified)
    free_symbols: set[Any] = getattr(simplified, "free_symbols", set())
    if str(simplified).replace(" ", "") == expr_str.replace(" ", "") and free_symbols:
        if _is_unit_ish(expr_str):
            # a bare unit word (``hogshead``) or ``5 miles``
            raise BadInput(
                f"{expr_str!r} names a unit but isn't a conversion. "
                "calc converts units when you give it a 'to' clause.",
                next=EVAL % "3 ft to m",
            )
        raise BadInput(
            f"expression simplifies to itself: {expr_str!r}. calc evaluates "
            "expressions with operators; give a bare symbolic identity "
            "more structure, e.g. solve(Eq(lhs, rhs), var).",
            next=EVAL % "solve(Eq(x+1, 3), x)",
        )
    # ``sin(x)**2 + cos(x)**2`` comes back as written: show what it is
    if str(result).replace(" ", "") == expr_str.replace(" ", ""):
        result = simplified
    # ``3 feet`` comes back as ``3*feet``: the caller meant a quantity
    unit_note = ""
    if free_symbols and _is_unit_ish(expr_str):
        unit_note = "\n(names a unit: for a conversion use 'to', e.g. \"3 ft to m\")"
    return (
        f"{expr_str} = {_humanise(result)}"
        + _inverse_angle_note(sympy, result, used)
        + unit_note
    )


# Sympy's special constants render with cryptic names (``zoo``, ``oo``,
# ``nan``) that 7B callers misread as typos. Translate the trio into
# plain English in the response so the meaning is unambiguous.
_SYMPY_HUMAN_NAMES: dict[str, str] = {
    "zoo": "complex infinity (e.g. division by zero)",
    "oo": "+infinity",
    "-oo": "-infinity",
    "nan": "undefined (NaN)",
}


def _humanise(result: Any) -> str:
    """Render a sympy result, replacing opaque constants with English."""
    rendered = str(result)
    return _SYMPY_HUMAN_NAMES.get(rendered, rendered)
