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
(:class:`interpreter._Run`), calling only sympy's mathematical functions and holding
only mathematical values: a string, a class or any other object of Python
ends the evaluation where it appears. A symbol or a function cannot be
named after anything of Python, because sympy itself prints an expression
as Python source and runs it for some numeric work.

Not bounded: time and memory. ``9**9**9`` is mathematics and will keep a
process busy; a host that takes expressions from strangers runs calls under
a deadline of its own.
"""

from __future__ import annotations

from typing import Any

from mcp_dispatch import GET, Plugin, action

from precis_static import BadInput

from ._evaluate import evaluate
from ._hints import EVAL
from .guard import _guard_sympy

__all__ = ["Calc", "evaluate"]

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
