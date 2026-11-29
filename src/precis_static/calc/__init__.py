"""``calc``: a calculator. sympy for the mathematics, pint for units.

Nothing is stored and nothing is fetched. ``calc/eval`` takes one expression:

- Arithmetic and selected SymPy operations: calculus, ``solve``, algebra, linear
  algebra, number theory.
- A ``to`` / ``in`` / ``->`` clause makes it a unit conversion
  (``3 ft to m``), which goes to pint before sympy sees it. pint keeps
  ``ton`` apart from ``metric_ton``, and refuses a unit it does not know
  where sympy would invent a symbol.
- A numeric angle carries its unit: ``sin(30 deg)``, ``sin(1.5 rad)``,
  ``sin(pi/6)``. A bare ``sin(30)`` has two readings and is refused with
  both. A symbolic argument (``sin(x)`` inside ``integrate``) is sympy's
  own. An inverse function answers in radians and adds both forms.

Three echoes that read as success are refused instead: a function sympy
does not know (it would return ``randint(1, 6) = randint(1, 6)``), an
expression that simplifies to itself (``one plus two``), and a unit with no
conversion asked for (``3 feet``).

Distilled from ``precis/handlers/calc.py`` of precis-mcp, with one change
that matters. There the expression went to ``sympy.sympify``, which is
Python's ``eval`` with every builtin function in reach: ``__import__('os')
.system(...)`` ran. Here an expression is never given to ``eval``. sympy's
tokenizer makes a syntax tree of it and a small interpreter walks the tree
(:class:`_Run`), calling only sympy's mathematical functions and holding
only mathematical values: a string, a class or any other object of Python
ends the evaluation where it appears. A symbol or a function cannot be
named after anything of Python, because sympy itself prints an expression
as Python source and runs it for some numeric work.

Not bounded: time and memory. ``9**9**9`` is mathematics and will keep a
process busy; a host that takes expressions from strangers runs calls under
a deadline of its own.
"""

from __future__ import annotations

import ast as ast
import builtins as builtins
import itertools as itertools
import keyword as keyword
import operator as operator
import re as re
import tokenize as tokenize
import types as types
import unicodedata as unicodedata
from contextvars import ContextVar as ContextVar
from functools import cache as cache
from typing import Any as Any

import mpmath as mpmath
import pint as pint
import sympy as sympy
from mcp_dispatch import GET as GET
from mcp_dispatch import Plugin as Plugin
from mcp_dispatch import action as action
from sympy.core.symbol import Str as Str
from sympy.parsing import sympy_parser as sympy_parser

from precis_static._refuse import BadInput as BadInput
from precis_static._refuse import format_angle_both as format_angle_both
from precis_static._refuse import format_number as format_number

# Re-export the names previously defined or imported in this module.
from ._evaluate import _SYMPY_HUMAN_NAMES as _SYMPY_HUMAN_NAMES
from ._evaluate import _answer as _answer
from ._evaluate import _humanise as _humanise
from ._evaluate import evaluate as evaluate
from ._hints import EVAL as EVAL
from .angles import _ANGLE_LIT_RE as _ANGLE_LIT_RE
from .angles import _DEG_MARK as _DEG_MARK
from .angles import _RAD_MARK as _RAD_MARK
from .angles import _angle_locals as _angle_locals
from .angles import _inverse_angle_note as _inverse_angle_note
from .angles import _mark_angle_units as _mark_angle_units
from .angles import _strip_angle_units as _strip_angle_units
from .angles import _strip_collection as _strip_collection
from .guard import _IDENT_RE as _IDENT_RE
from .guard import _IN_CALC as _IN_CALC
from .guard import _guard_sympy as _guard_sympy
from .interpreter import _BINARY as _BINARY
from .interpreter import _COMPARE as _COMPARE
from .interpreter import _DIGITS_RE as _DIGITS_RE
from .interpreter import _FUNCTION_RE as _FUNCTION_RE
from .interpreter import _MAX_ITEMS as _MAX_ITEMS
from .interpreter import _NOT_PYTHON as _NOT_PYTHON
from .interpreter import _SYMBOL_RE as _SYMBOL_RE
from .interpreter import _TRANSFORMS as _TRANSFORMS
from .interpreter import _UNARY as _UNARY
from .interpreter import _data as _data
from .interpreter import _names as _names
from .interpreter import _number_of as _number_of
from .interpreter import _plain_name as _plain_name
from .interpreter import _refuse as _refuse
from .interpreter import _Run as _Run
from .interpreter import _text as _text
from .interpreter import parse as parse
from .interpreter import run as run
from .names import _CORE_FUNCTIONS as _CORE_FUNCTIONS
from .names import _MATH_MODULES as _MATH_MODULES
from .names import _METHODS as _METHODS
from .names import _PLAIN_BUILTINS as _PLAIN_BUILTINS
from .names import _REFUSED_NAMES as _REFUSED_NAMES
from .names import _REFUSED_OPTIONS as _REFUSED_OPTIONS
from .names import _REFUSED_WORDS as _REFUSED_WORDS
from .names import _SPELLED as _SPELLED
from .names import _TAKE_CLASSES as _TAKE_CLASSES
from .names import _WORD_OPTIONS as _WORD_OPTIONS
from .names import _WORD_RE as _WORD_RE
from .names import _WRITTEN as _WRITTEN
from .units import _IN_RE as _IN_RE
from .units import _MAGNITUDE_UNIT_RE as _MAGNITUDE_UNIT_RE
from .units import _NUM_UNIT_RE as _NUM_UNIT_RE
from .units import _STANDALONE_UNIT_RE as _STANDALONE_UNIT_RE
from .units import _TO_RE as _TO_RE
from .units import _UNIT_SIDE_RE as _UNIT_SIDE_RE
from .units import _UNIT_TOKENS as _UNIT_TOKENS
from .units import _format_quantity as _format_quantity
from .units import _is_unit_ish as _is_unit_ish
from .units import _parse_quantity as _parse_quantity
from .units import _split_conversion as _split_conversion
from .units import _try_unit_conversion as _try_unit_conversion
from .units import _unit_registry as _unit_registry

_guard_sympy()


class Calc(Plugin):
    """A calculator: exact arithmetic, calculus, algebra and unit conversion."""

    @action(GET)
    def eval(self, call: Any, *, q: str) -> str:
        """Evaluate one expression, or convert a quantity to another unit.

        Exact where it can be: `1/3 + 1/6` is `1/2`. Calculus, `solve`,
        algebra and matrices are those of sympy. A `to` clause converts
        units. A numeric angle needs its unit; a symbol does not.

        Args:
            q: The expression, e.g. "integrate(sin(x), x)", "sin(30 deg)",
                "solve(Eq(x**2, 4), x)" or "3 ft to m".

        Returns:
            The expression and its value on one line, as `<q> = <value>`;
            for a conversion, the quantity and what it is in the other
            unit, as `3 ft = 0.9144 m`. For an inverse trigonometric
            function, the angle in degrees and radians on a second line.

        Example:
            get {"path": "calc/eval", "q": "3 ft to m"}
        """
        if not isinstance(q, str) or not q.strip():
            raise BadInput("calc needs an expression as `q`", next=EVAL % "2+3*4")
        return evaluate(q.strip())


def __getattr__(name: str) -> Any:
    # The registry is assigned lazily in units, so read its current value.
    if name == "_UREG":
        from .units import _UREG

        return _UREG
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
