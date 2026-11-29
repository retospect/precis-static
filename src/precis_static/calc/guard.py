"""The context-local guard on SymPy's parser during calculator calls."""

from __future__ import annotations

import re
import unicodedata
from contextvars import ContextVar
from typing import Any

from sympy.parsing import sympy_parser

from .names import _REFUSED_WORDS

#: one flag for every copy of this module, kept where sympy keeps its parser
_IN_CALC: ContextVar[bool] = getattr(sympy_parser, "_precis_static_in_calc", None) or (
    ContextVar("precis_static_in_calc", default=False)
)
sympy_parser._precis_static_in_calc = _IN_CALC


_IDENT_RE = re.compile(r"[^\W\d]\w*")


def _guard_sympy() -> None:
    """Make sympy's own parser refuse Python while calc evaluates.

    :class:`_Run` exists so that no text of the caller's reaches that
    parser; this is the answer for the way that was not thought of. sympy
    parses text of its own while it works (its table of integrals is
    written as strings), so the parser cannot simply be shut: text is
    refused when it holds a word of :data:`_REFUSED_WORDS` or a name that
    begins with an underscore. sympy looks the parser up in its module each
    time, so one wrapper there is seen by all of it. Outside a call of calc
    the wrapper passes everything on unchanged.
    """
    inner = sympy_parser.parse_expr
    if getattr(inner, "_precis_static_guard", False):
        return

    def parse_expr(s: Any, *args: Any, **kwargs: Any) -> Any:
        if _IN_CALC.get():
            for word in _IDENT_RE.findall(unicodedata.normalize("NFKC", str(s))):
                if word in _REFUSED_WORDS or word.startswith("_"):
                    raise ValueError(f"calc does not run Python: {word!r}")
        return inner(s, *args, **kwargs)

    parse_expr._precis_static_guard = True  # type: ignore[attr-defined]
    parse_expr.__doc__ = inner.__doc__
    sympy_parser.parse_expr = parse_expr
