"""``calc``: a calculator. sympy for the mathematics, pint for units.

Nothing is stored and nothing is fetched. ``calc/eval`` takes one expression:

- Arithmetic and the whole of sympy: calculus, ``solve``, algebra, linear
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

import ast
import builtins
import itertools
import keyword
import operator
import re
import tokenize
import types
import unicodedata
from contextvars import ContextVar
from functools import cache
from typing import Any

import mpmath
import pint
import sympy
from mcp_dispatch import GET, Plugin, action
from sympy.core.symbol import Str
from sympy.parsing import sympy_parser

from precis_static._refuse import BadInput, format_angle_both, format_number

EVAL = 'get {"path": "calc/eval", "q": "%s"}'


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
    local_dict = _angle_locals(sympy, used)
    try:
        tree = parse(_mark_angle_units(expr_str), local_dict)
    except (SyntaxError, tokenize.TokenError, ValueError, TypeError) as e:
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
    except (Exception, RecursionError) as e:
        # whatever sympy raises is an answer, not a crash of the host
        why = " ".join(str(e).split())[:160] or type(e).__name__
        raise BadInput(
            f"could not evaluate {expr_str!r}: {why}",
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
    result = result.doit()

    # sympy reads any identifier as a free symbol, so ``one plus two`` or a
    # mistyped name comes back as it went in. A result equal to the input
    # that still has free symbols is a slip, not mathematics.
    try:
        simplified = sympy.simplify(result) if not result.is_number else result
    except Exception:
        simplified = result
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


# ── evaluation: mathematics, not Python ─────────────────────────────
#
# sympy reads a string with Python's ``eval`` over every builtin; most of
# its functions parse a string they are handed; and some of it (``nsolve``,
# the numeric value of a sum) prints an expression as Python source and
# runs that. So an expression must not hold a string, must not come by one,
# and must not name a function or a symbol after anything of Python.
#
# A list of refused names cannot hold that: sympy has 900 public names and
# hands out strings and classes in many places. The expression is therefore
# not given to ``eval`` at all. sympy's tokenizer turns it into a syntax
# tree, and :class:`_Run` walks that tree. Every value it holds is checked
# to be mathematics (:func:`_data`): a sympy object, a matrix, a number, or
# a list, tuple, set or dict of those. A string, a class, a function or any
# other object of Python ends the evaluation where it appears.

#: where sympy's mathematical functions live; a function from elsewhere
#: (printing, plotting, code generation, parsing, utilities) is no name
_MATH_MODULES = (
    "sympy.functions", "sympy.simplify", "sympy.integrals", "sympy.calculus",
    "sympy.series", "sympy.solvers", "sympy.polys", "sympy.ntheory",
    "sympy.matrices", "sympy.concrete", "sympy.discrete", "sympy.geometry",
    "sympy.sets", "sympy.logic", "sympy.tensor",
)  # fmt: skip
_CORE_FUNCTIONS = frozenset(
    [
        "igcd",
        "ilcm",
        "mod_inverse",
        "integer_nthroot",
        "integer_log",
        "trailing",
        "prod",
        "diff",
        "expand",
        "count_ops",
        "expand_mul",
        "expand_log",
        "expand_func",
        "expand_trig",
        "expand_complex",
        "expand_multinomial",
        "nfloat",
        "expand_power_base",
        "expand_power_exp",
        "N",
        "gcd_terms",
        "factor_terms",
        "factor_nc",
        "num_digits",
        "ask",
        "refine",
    ]
)
#: of sympy, and no name here: they make names from text, build rings that
#: write into the caller's namespace, or are the root of every class
_REFUSED_NAMES = frozenset(
    [
        "Basic",
        "Str",
        "Function",
        "UndefinedFunction",
        "AppliedUndef",
        "WildFunction",
        "Symbol",
        "Dummy",
        "Wild",
        "symbols",
        "MatrixSymbol",
        "IndexedBase",
        "Idx",
        "Indexed",
        "ring",
        "field",
        "vring",
        "xring",
        "sring",
        "vfield",
        "xfield",
        "construct_domain",
        "symarray",
        "matrix2numpy",
        "list2numpy",
        "DeferredVector",
    ]
)
#: Python's spellings of three functions sympy has under a capital letter
_SPELLED = {"abs": "Abs", "max": "Max", "min": "Min"}
#: the methods and properties an expression may use on a value
_METHODS = frozenset(
    [
        "subs",
        "evalf",
        "n",
        "doit",
        "diff",
        "integrate",
        "limit",
        "series",
        "nseries",
        "lseries",
        "removeO",
        "simplify",
        "expand",
        "factor",
        "together",
        "apart",
        "cancel",
        "collect",
        "trigsimp",
        "powsimp",
        "radsimp",
        "ratsimp",
        "nsimplify",
        "rewrite",
        "as_numer_denom",
        "as_real_imag",
        "as_expr",
        "as_independent",
        "as_ordered_terms",
        "as_ordered_factors",
        "as_coefficients_dict",
        "coeff",
        "lhs",
        "rhs",
        "args",
        "free_symbols",
        "atoms",
        "has",
        "equals",
        "count_ops",
        "is_number",
        "is_integer",
        "is_real",
        "is_positive",
        "is_negative",
        "is_zero",
        "is_rational",
        "is_prime",
        "is_finite",
        "is_constant",
        "is_polynomial",
        "is_symmetric",
        "is_square",
        "conjugate",
        "transpose",
        "T",
        "H",
        "det",
        "inv",
        "rank",
        "trace",
        "rref",
        "nullspace",
        "columnspace",
        "eigenvals",
        "eigenvects",
        "diagonalize",
        "charpoly",
        "norm",
        "dot",
        "cross",
        "adjugate",
        "cofactor_matrix",
        "LUdecomposition",
        "QRdecomposition",
        "cholesky",
        "jacobian",
        "shape",
        "rows",
        "cols",
        "row",
        "col",
        "tolist",
        "gcd",
        "lcm",
        "p",
        "q",
        "numerator",
        "denominator",
        "real",
        "imag",
        "round",
        "xreplace",
        "compose",
        "inverse",
        "intersect",
        "union",
        "complement",
        "contains",
        "boundary",
        "measure",
        "inf",
        "sup",
        "start",
        "end",
        "is_subset",
        "is_superset",
        "as_poly",
        "all_coeffs",
        "coeffs",
        "degree",
        "nroots",
    ]
)
#: the methods that take a class of sympy: ``x.rewrite(exp)``, ``e.has(sin)``
_TAKE_CLASSES = frozenset({"rewrite", "atoms", "has"})
#: keyword arguments that hand sympy code, names or a place to write
_REFUSED_OPTIONS = frozenset(
    [
        "cls",
        "modules",
        "locals",
        "local_dict",
        "global_dict",
        "transformations",
        "printer",
        "use",
        "dummify",
        "backend",
        "show",
        "file",
        "filename",
        "output",
        "viewer",
        "preamble",
        "docstring_limit",
        "cse",
    ]
)
#: the keyword arguments that take a word, and what a word is
_WORD_OPTIONS = frozenset({"dir", "hint", "method", "solver", "order"})
_WORD_RE = re.compile(r"^[A-Za-z0-9+\-][A-Za-z0-9_+\-]{0,39}$")
_TRANSFORMS = (*sympy_parser.standard_transformations, sympy_parser.convert_xor)
_WRITTEN = (
    "Symbol", "Dummy", "Wild", "symbols", "MatrixSymbol", "Function", "Integer",
    "Float", "Rational",
)  # fmt: skip
_SYMBOL_RE = re.compile(r"^[^\W\d_]\w*$")
#: a function sympy does not know: one letter and digits, as an equation
#: for ``dsolve`` writes it. A longer name is a slip (``randint``) or the
#: name of something Python would call when sympy compiles the expression.
_FUNCTION_RE = re.compile(r"^[^\W\d_]\d*$")
_DIGITS_RE = re.compile(r"^[0-9a-fA-FxXoObBeE+\-._/ ]+$")
_BINARY: dict[type, Any] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.MatMult: operator.matmul,
    ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor,
}  # fmt: skip
_UNARY: dict[type, Any] = {
    ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Invert: operator.invert,
}  # fmt: skip
_COMPARE: dict[type, Any] = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}  # fmt: skip
_NOT_PYTHON = (
    "calc evaluates mathematics, not Python: arithmetic, calculus, solve, "
    "simplify, matrices and the like"
)
_MAX_ITEMS = 10_000
#: one flag for every copy of this module, kept where sympy keeps its parser
_IN_CALC: ContextVar[bool] = getattr(sympy_parser, "_precis_static_in_calc", None) or (
    ContextVar("precis_static_in_calc", default=False)
)
sympy_parser._precis_static_in_calc = _IN_CALC


def _refuse(what: str) -> BadInput:
    return BadInput(f"{what}. {_NOT_PYTHON}", next=EVAL % "integrate(sin(x), x)")


def _plain_name(text: str) -> bool:
    """Whether a text can be the name of a symbol: an identifier that is no
    word of Python, so that it stays a name wherever sympy prints it."""
    folded = unicodedata.normalize("NFKC", text)
    return bool(
        _SYMBOL_RE.match(text)
        and folded == text
        and "__" not in text
        and not keyword.iskeyword(text)
        and not hasattr(builtins, text)
    )


def _number_of(value: Any) -> Any:
    """``S(1)/2``: sympy's ``S`` for a number, which is all it is here."""
    return sympy.sympify(value)


@cache
def _names() -> dict[str, Any]:
    """What an expression may name: sympy's mathematical classes, the
    functions of its mathematical modules, and its constants."""
    found: dict[str, Any] = {"S": _number_of}
    for name in sympy.__all__:
        obj = getattr(sympy, name)
        if name.startswith("_") or name in _REFUSED_NAMES:
            continue
        home = getattr(obj, "__module__", "") or ""
        if isinstance(obj, type):
            if issubclass(obj, (sympy.Basic, sympy.MatrixBase)):
                found[name] = obj
        elif isinstance(obj, sympy.Basic):
            found[name] = obj  # pi, oo, I, Reals, true
        elif callable(obj) and not isinstance(obj, types.ModuleType):
            if home.startswith(_MATH_MODULES) or name in _CORE_FUNCTIONS:
                found[name] = obj
    found.update({ours: getattr(sympy, theirs) for ours, theirs in _SPELLED.items()})
    return found


def _data(value: Any, depth: int = 0) -> Any:
    """``value`` if it is mathematics, else a refusal. A generator is read
    into a list; a number of mpmath becomes sympy's."""
    if value is None or isinstance(value, (bool, int, float, complex)):
        return value
    if isinstance(value, (sympy.Basic, sympy.MatrixBase)):
        if isinstance(value, Str):
            raise _refuse("a text is not a value calc works with")
        return value
    if isinstance(value, (mpmath.mpf, mpmath.mpc)):
        return sympy.sympify(value)
    if depth > 20:
        raise _refuse("the value is nested too deeply")
    if isinstance(value, dict):
        if len(value) > _MAX_ITEMS:
            raise _refuse("the value has too many entries")
        return {_data(k, depth + 1): _data(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        if len(value) > _MAX_ITEMS:
            raise _refuse("the value has too many entries")
        return type(value)(_data(v, depth + 1) for v in value)
    if isinstance(value, (types.GeneratorType, range)) or (
        hasattr(value, "__next__") and hasattr(value, "__iter__")
    ):
        return [_data(v, depth + 1) for v in itertools.islice(value, 1000)]
    raise _refuse(f"a {type(value).__name__} is not a value calc works with")


def _text(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


class _Run:
    """Evaluates the syntax tree of one expression over :func:`_names`."""

    def __init__(self, local: dict[str, Any]) -> None:
        self.local = local
        self.names = _names()

    # --- values

    def value(self, node: ast.AST) -> Any:
        """The value of a node, which is always mathematics."""
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                raise _refuse(
                    f"the text {node.value[:40]!r} is not part of an "
                    "expression: write a symbol or an expression without quotes"
                )
            if isinstance(node.value, (bytes, type(...))):
                raise _refuse(f"{node.value!r} is not part of an expression")
            return node.value
        if isinstance(node, ast.Name):
            found = self.named(node.id)
            if isinstance(found, type) or callable(found):
                raise _refuse(f"{node.id!r} names a function or a class, not a value")
            return _data(found)
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.Attribute):
            found = self.attribute(node)
            if callable(found):
                raise _refuse(f"`.{node.attr}` is a method: call it")
            return _data(found)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return _data(
                _BINARY[type(node.op)](self.value(node.left), self.value(node.right))
            )
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _data(_UNARY[type(node.op)](self.value(node.operand)))
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1 or type(node.ops[0]) not in _COMPARE:
                raise _refuse(
                    "`is`, `in` and a chain of comparisons are words of Python,"
                    " not part of an expression; a comparison is one of"
                    " == != < <= > >= between two values"
                )
            left, right = self.value(node.left), self.value(node.comparators[0])
            # between expressions `==` is an equation, not "the same object"
            if isinstance(left, sympy.Expr) or isinstance(right, sympy.Expr):
                if isinstance(node.ops[0], ast.Eq):
                    return _data(sympy.Eq(left, right))
                if isinstance(node.ops[0], ast.NotEq):
                    return _data(sympy.Ne(left, right))
            return _data(_COMPARE[type(node.ops[0])](left, right))
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            kind = {ast.List: list, ast.Tuple: tuple, ast.Set: set}[type(node)]
            return kind(self.value(item) for item in node.elts)
        if isinstance(node, ast.Dict):
            if any(key is None for key in node.keys):
                raise _refuse("`**` is not part of an expression")
            return {
                self.value(k): self.value(v)
                for k, v in zip(node.keys, node.values, strict=True)
                if k is not None
            }
        if isinstance(node, ast.Subscript):
            base = self.value(node.value)
            if isinstance(base, (set, frozenset)) or not isinstance(
                base, (list, tuple, dict, sympy.Basic, sympy.MatrixBase)
            ):
                raise _refuse("only a list, a matrix or a dict has entries")
            return _data(base[self.index(node.slice)])
        raise _refuse(f"{type(node).__name__.lower()} is not part of an expression")

    def index(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Slice):
            return slice(
                *(None if part is None else self.value(part)
                  for part in (node.lower, node.upper, node.step))
            )  # fmt: skip
        if isinstance(node, ast.Tuple):
            return tuple(self.index(item) for item in node.elts)
        return self.value(node)

    def named(self, name: str) -> Any:
        if name in self.local:
            return self.local[name]
        if name in self.names:
            return self.names[name]
        raise _refuse(f"{name!r} is not a name calc knows")

    def attribute(self, node: ast.Attribute) -> Any:
        if node.attr not in _METHODS:
            raise _refuse(f"`.{node.attr}` is not a method calc knows")
        return getattr(self.value(node.value), node.attr)

    # --- calls

    def call(self, node: ast.Call) -> Any:
        func = node.func
        named = func.id if isinstance(func, ast.Name) else None
        if named in ("Symbol", "Dummy", "Wild", "symbols", "MatrixSymbol"):
            return self.symbol(named, node)
        if named in ("Integer", "Float", "Rational"):
            # the tokenizer writes a number's digits as text
            digits = [
                text if (text := _text(arg)) is not None and _DIGITS_RE.match(text)
                else self.value(arg)
                for arg in node.args
            ]  # fmt: skip
            return _data(getattr(sympy, named)(*digits, **self.options(node)))
        classes = False
        if named == "Function":
            raise _refuse("a function of your own is written f(x), with one letter")
        if named is not None:
            fn = self.named(named)
        elif isinstance(func, ast.Attribute):
            fn = self.attribute(func)
            classes = func.attr in _TAKE_CLASSES
        elif (
            isinstance(func, ast.Call)
            and isinstance(func.func, ast.Name)
            and func.func.id == "Function"
        ):
            fn = self.unknown_function(func)
        elif isinstance(func, ast.Call):
            # Lambda(x, x**2)(3): a function made in the expression
            fn = self.value(func)
            if not isinstance(fn, sympy.Lambda):
                raise _refuse("only a function or a method is called")
        else:
            raise _refuse("only a function or a method is called")
        if not callable(fn):
            raise _refuse("only a function or a method is called")
        args = [self.argument(arg, classes) for arg in node.args]
        return _data(fn(*args, **self.options(node)))

    def unknown_function(self, node: ast.Call) -> Any:
        """``f`` in ``f(x)``: the tokenizer writes a name sympy does not
        know and that is called as ``Function('f')``."""
        name = _text(node.args[0]) if len(node.args) == 1 else None
        if name is None or node.keywords:
            raise _refuse("a function of your own is written f(x), with one letter")
        if not _FUNCTION_RE.match(name) or name != unicodedata.normalize("NFKC", name):
            raise BadInput(
                f"unknown function in expression: {name!r}. calc is sympy: "
                "integrate, diff, solve, simplify, factor, expand, limit, Sum, "
                "Product and the like. Python's randint() or random() are not "
                "part of it. A function of your own is named by one letter, as "
                "in dsolve(Eq(f(x).diff(x), f(x)), f(x)).",
                next=EVAL % "solve(Eq(x+1, 3), x)",
            )
        return sympy.Function(name)

    def symbol(self, kind: str, node: ast.Call) -> Any:
        """A symbol by its name, which is the one text an expression holds."""
        name = _text(node.args[0]) if node.args else None
        if name is None:
            raise _refuse(f"{kind} takes a name in quotes")
        parts = re.split(r"[ ,]+", name.strip()) if kind == "symbols" else [name]
        for part in parts:
            if not _plain_name(part.split(":")[0]) or not re.fullmatch(r"[\w:]+", part):
                raise _refuse(f"{part!r} is not a name calc can use for a symbol")
        rest = [self.value(arg) for arg in node.args[1:]]
        if rest and kind != "MatrixSymbol":
            raise _refuse(f"{kind} takes one name")
        flags = self.options(node)
        if not all(isinstance(flag, bool) or flag is None for flag in flags.values()):
            raise _refuse(f"an assumption of {kind} is true or false")
        return _data(getattr(sympy, kind)(name, *rest, **flags))

    def argument(self, node: ast.AST, classes: bool) -> Any:
        if classes and isinstance(node, ast.Name):
            found = self.named(node.id)
            if isinstance(found, type) and issubclass(found, sympy.Basic):
                return found
        if isinstance(node, ast.Starred):
            raise _refuse("`*` before an argument is not part of an expression")
        return self.value(node)

    def options(self, node: ast.Call) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for option in node.keywords:
            name = option.arg
            if name is None or name.startswith("_") or name in _REFUSED_OPTIONS:
                raise _refuse(f"`{name or '**'}=` is not an option calc takes")
            word = _text(option.value)
            if word is not None:
                if name not in _WORD_OPTIONS or not _WORD_RE.match(word):
                    raise _refuse(f"`{name}={word[:40]!r}` is not an option calc takes")
                found[name] = word
            else:
                found[name] = self.value(option.value)
        return found


#: the words that sympy's own parser refuses while calc evaluates: Python's
#: builtins that are no arithmetic, and what of sympy is no mathematics
_PLAIN_BUILTINS = frozenset(
    [
        "abs",
        "max",
        "min",
        "int",
        "float",
        "complex",
        "bool",
        "True",
        "False",
        "None",
        "pow",
        "round",
        "sum",
        "len",
        "range",
        "divmod",
        "tuple",
        "list",
        "dict",
        "set",
        "frozenset",
        "str",
    ]
)
_REFUSED_WORDS = (frozenset(dir(builtins)) - _PLAIN_BUILTINS) | frozenset(
    name
    for name in sympy.__all__
    if (getattr(getattr(sympy, name), "__module__", "") or "").startswith(
        ("sympy.printing", "sympy.plotting", "sympy.interactive", "sympy.parsing",
         "sympy.utilities", "sympy.testing")
    )
) | {"sympify", "var", "seterr", "use", "cacheit", "evaluate", "test", "doctest"}  # fmt: skip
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


_guard_sympy()


def run(expr_str: str, local_dict: dict[str, Any] | None = None) -> Any:
    """The value of an expression: parsed, then evaluated by :class:`_Run`
    with sympy's own parser guarded. ``local_dict`` adds names."""
    local = dict(local_dict or {})
    tree = parse(expr_str, local)
    token = _IN_CALC.set(True)
    try:
        return _Run(local).value(tree.body)
    finally:
        _IN_CALC.reset(token)


def parse(expr_str: str, local_dict: dict[str, Any]) -> ast.Expression:
    """An expression as a syntax tree, for :class:`_Run`.

    sympy's tokenizer writes ``2^3`` as ``Integer(2)**Integer(3)``, a name
    it does not know as ``Symbol('name')`` and an unknown function as
    ``Function('name')(...)``. Nothing is evaluated here.
    """
    # the names the tokenizer must take for sympy's own, so that it writes
    # them as they are and not as symbols; _Run decides what each may do
    known = {**_names(), **{name: getattr(sympy, name) for name in _WRITTEN}}
    source = sympy_parser.stringify_expr(
        expr_str.replace("\n", " "), local_dict, known, _TRANSFORMS
    )
    tree = ast.parse(source.strip(), mode="eval")
    assert isinstance(tree, ast.Expression)
    return tree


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


_ANGLE_LIT_RE = re.compile(
    r"(?<![\w.])(\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+)\s*\^?\s*\{?"
    r"(\\circ|°|degrees|degree|deg|radians|radian|rad)\}?(?![A-Za-z0-9_(])"
)

_DEG_MARK = "angleunit_deg__"
_RAD_MARK = "angleunit_rad__"


def _mark_angle_units(expr_str: str) -> str:
    """Rewrite ``30 deg`` / ``30°`` / ``30\\circ`` / ``1.5 rad`` literals
    to ``(30*angleunit_deg__)`` / ``(1.5*angleunit_rad__)`` marker products
    the trig wrappers resolve: so a bare numeric argument is
    distinguishable from a unit-tagged one."""

    def sub(m: re.Match[str]) -> str:
        mark = _RAD_MARK if m.group(2).startswith("rad") else _DEG_MARK
        return f"({m.group(1)}*{mark})"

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

    def fwd(name: str, fn: Any) -> Any:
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

    def inv(fn: Any) -> Any:
        def f(a: Any) -> Any:
            out_val = fn(a)
            if not getattr(sympy.sympify(a), "free_symbols", set()):
                used["inv_value"] = out_val
            return out_val

        return f

    for name in ("sin", "cos", "tan", "sec", "csc", "cot"):
        out[name] = fwd(name, getattr(sympy, name))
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
