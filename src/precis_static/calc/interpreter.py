"""Parse expressions into syntax trees and walk them as mathematics."""

from __future__ import annotations

import ast
import builtins
import inspect
import itertools
import keyword
import operator
import re
import types
import unicodedata
from functools import cache
from typing import Any

import mpmath
import sympy
from sympy.core.function import AppliedUndef
from sympy.core.symbol import Str
from sympy.parsing import sympy_parser

from precis_static import BadInput

from ._hints import EVAL
from ._math_names import _MATH_NAMES
from ._notation import _TRANSFORMS
from .angles import _DEG_MARK, _RAD_MARK
from .guard import _IN_CALC
from .names import (
    _METHODS,
    _OPTION_WORDS,
    _OPTIONS,
    _OTHER_NAMES,
    _POSITIONAL_LIMITS,
    _SPELLED,
    _TAKE_CLASSES,
    _WRITTEN,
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


def _refuse(what: str) -> BadInput:
    return BadInput(f"{what}. {_NOT_PYTHON}", next=EVAL % "integrate(sin(x), x)")


def _plain_name(text: str) -> bool:
    """Whether a text can be the name of a symbol: an identifier that is no
    word of Python, so that it stays a name wherever sympy prints it."""
    folded = unicodedata.normalize("NFKC", text)
    return bool(
        _SYMBOL_RE.fullmatch(text)
        and text.isidentifier()
        and folded == text
        and "__" not in text
        and not keyword.iskeyword(text)
        and not hasattr(builtins, text)
    )


def _function_name(name: str) -> bool:
    return bool(_FUNCTION_RE.fullmatch(name)) and _plain_name(name)


def _number_of(value: Any) -> Any:
    """``S(1)/2``: sympy's ``S`` for a number, which is all it is here."""
    # S accepts a single value. A caller cannot supply SymPy's locals mapping.
    return sympy.sympify(value, locals=None)


@cache
def _names() -> dict[str, Any]:
    """What an expression may name: sympy's mathematical classes, the
    functions of its mathematical modules, and its constants."""
    found = {name: getattr(sympy, name) for name in _MATH_NAMES}
    found["S"] = _number_of
    found.update({ours: getattr(sympy, theirs) for ours, theirs in _SPELLED.items()})
    return found


def _check_expression(root: Any) -> None:
    """Check each distinct subexpression once, including matrix entries."""
    pending = [root]
    seen: dict[int, Any] = {}
    while pending:
        value = pending.pop()
        if id(value) in seen:
            continue
        seen[id(value)] = value
        _check_part(value, pending)


def _check_part(value: Any, pending: list[Any]) -> None:
    if isinstance(value, Str):
        raise _refuse("a text is not a value calc works with")
    if isinstance(value, sympy.MatrixBase):
        pending.extend(value.iter_values())
    elif isinstance(value, sympy.MatrixSymbol):
        # The label is metadata in SymPy's representation. Reading .args
        # separately still subjects the Str itself to the ordinary check.
        if not _plain_name(value.name):
            raise _refuse("a matrix symbol needs a plain name")
        pending.extend(value.shape)
    elif isinstance(value, sympy.Symbol):
        # Internal labels for charpoly, Limit and the angle markers.
        # User-supplied symbols still require _plain_name.
        labels = {"lambda", "+", "-", "+-", _DEG_MARK, _RAD_MARK}
        if value.name not in labels and not _plain_name(value.name):
            raise _refuse("a symbol has a label that calc cannot use")
    elif isinstance(value, sympy.Basic):
        if isinstance(value, AppliedUndef) and not _function_name(value.func.__name__):
            raise _refuse("an undefined function needs a one-letter name")
        pending.extend(value.args)
    elif type(value) not in (bool, int, float, complex):
        raise _refuse(f"a {type(value).__name__} is not a value calc works with")


def _data(value: Any, depth: int = 0) -> Any:
    """``value`` if it is mathematics, else a refusal. A generator is read
    into a list; a number of mpmath becomes sympy's."""
    if type(value) in (bool, int, float, complex):
        return value
    if isinstance(value, (sympy.Basic, sympy.MatrixBase)):
        _check_expression(value)
        return value
    if isinstance(value, (mpmath.mpf, mpmath.mpc)):
        return sympy.sympify(value)
    if depth > 20:
        raise _refuse("the value is nested too deeply")
    if isinstance(value, (dict, list, tuple, set, frozenset)):
        if len(value) > _MAX_ITEMS:
            raise _refuse("the value has too many entries")
        if isinstance(value, dict):
            return {_data(k, depth + 1): _data(v, depth + 1) for k, v in value.items()}
        return type(value)(_data(v, depth + 1) for v in value)
    if isinstance(value, (types.GeneratorType, range)) or (
        hasattr(value, "__next__") and hasattr(value, "__iter__")
    ):
        items = list(itertools.islice(value, 1001))
        if len(items) > 1000:
            raise _refuse("the value has too many entries")
        return [_data(v, depth + 1) for v in items]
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
        if isinstance(node, (ast.Constant, ast.Name, ast.Attribute)):
            return self._atom(node)
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return _data(
                _BINARY[type(node.op)](self.value(node.left), self.value(node.right))
            )
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _data(_UNARY[type(node.op)](self.value(node.operand)))
        if isinstance(node, ast.Compare):
            return self._compare(node)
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
            return self._subscript(node)
        raise _refuse(f"{type(node).__name__.lower()} is not part of an expression")

    def _atom(self, node: ast.Constant | ast.Name | ast.Attribute) -> Any:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                raise _refuse(
                    f"the text {node.value[:40]!r} is not part of an "
                    "expression: write a symbol or an expression without quotes"
                )
            if isinstance(node.value, (bytes, type(...))):
                raise _refuse(f"{node.value!r} is not part of an expression")
            return _data(node.value)
        if isinstance(node, ast.Name):
            found = self.named(node.id)
            if isinstance(found, type) or callable(found):
                raise _refuse(f"{node.id!r} names a function or a class, not a value")
            return _data(found)
        found = self.attribute(node)
        if inspect.isroutine(found):
            raise _refuse(f"`.{node.attr}` is a method: call it")
        return _data(found)

    def _compare(self, node: ast.Compare) -> Any:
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

    def _subscript(self, node: ast.Subscript) -> Any:
        base = self.value(node.value)
        if isinstance(base, (set, frozenset)) or not isinstance(
            base, (list, tuple, dict, sympy.Basic, sympy.MatrixBase)
        ):
            raise _refuse("only a list, a matrix or a dict has entries")
        return _data(base[self.index(node.slice)])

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

    def attribute(self, node: ast.Attribute, *, method: bool = False) -> Any:
        if node.attr not in _METHODS:
            raise _refuse(f"`.{node.attr}` is not a method calc knows")
        base = self.value(node.value)
        if node.attr == "inverse" and not isinstance(
            base, (sympy.MatrixExpr, sympy.Quaternion)
        ):
            raise _refuse("inverse needs a matrix expression or a quaternion")
        if method and not (
            isinstance(base, (sympy.Basic, sympy.MatrixBase))
            and inspect.isfunction(inspect.getattr_static(type(base), node.attr, None))
        ):
            raise _refuse(f"`.{node.attr}` is not a mathematical method on this value")
        return getattr(base, node.attr)

    # --- calls

    def call(self, node: ast.Call) -> Any:
        func = node.func
        named = func.id if isinstance(func, ast.Name) else None
        if named in ("Symbol", "Dummy", "Wild", "symbols", "MatrixSymbol"):
            return self.symbol(named, node)
        if named in ("Integer", "Float", "RealNumber", "Rational"):
            return self._number(named, node)
        fn = self._callee(func)
        classes = isinstance(func, ast.Attribute) and func.attr in _TAKE_CLASSES
        if not callable(fn):
            raise _refuse("only a function or a method is called")
        operation = "." + func.attr if isinstance(func, ast.Attribute) else named or ""
        if len(node.args) > _POSITIONAL_LIMITS.get(operation, len(node.args)):
            raise _refuse(f"too many positional arguments for {operation}")
        options = self.options(node, operation)
        args = [self.argument(arg, classes) for arg in node.args]
        if operation == ".charpoly" and args and not isinstance(args[0], sympy.Symbol):
            raise _refuse("charpoly takes a symbol for its variable")
        return _data(fn(*args, **options))

    def _number(self, named: str, node: ast.Call) -> Any:
        # SymPy also accepts private constructor forms used for pickling.
        # Expose the numeric argument(s) and optional precision only.
        if len(node.args) > (1 if named == "Integer" else 2):
            raise _refuse(f"{named} takes numeric arguments")
        numbers: list[Any] = []
        for index, arg in enumerate(node.args):
            text = _text(arg)
            if (
                text is not None
                and (index == 0 or named == "Rational")
                and _DIGITS_RE.fullmatch(text)
            ):
                numbers.append(text)
                continue
            value = self.value(arg)
            if not isinstance(value, (int, float, complex, sympy.Expr)):
                raise _refuse(f"{named} takes numeric arguments")
            numbers.append(value)
        return _data(getattr(sympy, named)(*numbers, **self.options(node, named)))

    def _callee(self, func: ast.expr) -> Any:
        if isinstance(func, ast.Name):
            if func.id == "Function":
                raise _refuse("a function of your own is written f(x), with one letter")
            return self.named(func.id)
        if isinstance(func, ast.Attribute):
            return self.attribute(func, method=True)
        if isinstance(func, ast.Call):
            if isinstance(func.func, ast.Name) and func.func.id == "Function":
                return self.unknown_function(func)
            # Lambda(x, x**2)(3): a function made in the expression
            fn = self.value(func)
            if isinstance(fn, sympy.Lambda):
                return fn
        raise _refuse("only a function or a method is called")

    def unknown_function(self, node: ast.Call) -> Any:
        """``f`` in ``f(x)``: the tokenizer writes a name sympy does not
        know and that is called as ``Function('f')``."""
        name = _text(node.args[0]) if len(node.args) == 1 else None
        if name is None or node.keywords:
            raise _refuse("a function of your own is written f(x), with one letter")
        other = _OTHER_NAMES.get(name.lower())
        if other is not None:
            written, example = other
            raise BadInput(
                f"unknown function in expression: {name!r}. In calc that is {written}.",
                next=EVAL % example,
            )
        if not _function_name(name):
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
        parts = re.split(r"[ ,]+", name.strip(" ,")) if kind == "symbols" else [name]
        for part in parts:
            prefix, colon, stop = part.partition(":")
            if not _plain_name(prefix) or (
                colon and (kind != "symbols" or not re.fullmatch("[0-9]+", stop))
            ):
                raise _refuse(f"{part!r} is not a name calc can use for a symbol")
        rest = [self.value(arg) for arg in node.args[1:]]
        if rest and kind != "MatrixSymbol":
            raise _refuse(f"{kind} takes one name")
        flags = self.options(node, kind)
        if not all(isinstance(flag, bool) for flag in flags.values()):
            raise _refuse(f"an assumption of {kind} is true or false")
        return _data(getattr(sympy, kind)(name, *rest, **flags))

    def argument(self, node: ast.AST, classes: bool) -> Any:
        if classes and isinstance(node, ast.Name):
            found = self.names.get(node.id)
            if isinstance(found, type) and issubclass(found, sympy.Basic):
                return found
        if isinstance(node, ast.Starred):
            raise _refuse("`*` before an argument is not part of an expression")
        return self.value(node)

    def options(self, node: ast.Call, operation: str) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for option in node.keywords:
            name = option.arg
            if name is None or name in found:
                raise _refuse("options must have distinct names")
            words = _OPTION_WORDS.get((operation, name))
            if words is not None:
                word = _text(option.value)
                if word not in words:
                    raise _refuse(f"`{name}=` needs one of {', '.join(sorted(words))}")
                found[name] = word
            elif name in _OPTIONS.get(operation, ()):
                found[name] = self.value(option.value)
            else:
                raise _refuse(f"`{name}=` is not an option calc takes for {operation}")
        return found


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
