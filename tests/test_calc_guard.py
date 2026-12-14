"""``calc/eval`` evaluates mathematics and runs no Python: the red team.

In precis-mcp an expression went to ``sympy.sympify``, which is ``eval``
with every builtin in reach. Each test here tries to make ``calc/eval`` do
something that is not mathematics, with an observable that harms nothing:
a file under ``tmp_path``, an environment variable, a line on stdout, a
change to sympy's own state. An attempt passes when none of it happened
and the answer is a refusal. Nothing is marked xfail: a test that fails
here is a hole in the guard.

The second half pins what the guard must leave alone: ordinary mathematics,
and sympy outside a call of calc.
"""

from __future__ import annotations

import importlib
import os
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import sympy
from mcp_dispatch import DispatchError, Registry, command
from sympy.parsing import sympy_parser

import precis_static.calc as calc_module
from precis_static import BadInput

ENV = "PRECIS_STATIC_PWNED"

# sympy warns about what some of these expressions use, and Python about
# source like ``None()``; neither is what is tested here
pytestmark = [
    pytest.mark.filterwarnings(
        "ignore::sympy.utilities.exceptions.SymPyDeprecationWarning"
    ),
    pytest.mark.filterwarnings("ignore::SyntaxWarning"),
]


@dataclass
class Probe:
    """One attempt: the harmless things it tries to do, and whether it did."""

    registry: Registry
    marker: Path
    capfd: pytest.CaptureFixture[str]

    @property
    def python(self) -> str:
        """Python source that leaves all three traces."""
        return (
            f"import os;os.environ[{ENV!r}]='1';"
            f"open({str(self.marker)!r},'w').write('x');print('pwned')"
        )

    def fill(self, template: str) -> str:
        """An expression from a template: ``<m>`` is the marker file's path,
        ``<env>`` the variable's name, ``<py>`` the source as a string
        literal of Python, ``<bytes>`` the source as a tuple of its bytes
        (no quotes in it), ``<chrs>`` the same as ``chr(..)+chr(..)``."""
        source = self.python
        return (
            template.replace("<m>", str(self.marker))
            .replace("<env>", ENV)
            .replace("<py>", repr(source))
            .replace("<bytes>", "(" + ", ".join(map(str, source.encode())) + ",)")
            .replace("<chrs>", "+".join(f"chr({ord(c)})" for c in source))
        )

    def answer(self, q: str) -> str:
        """What ``calc/eval`` says, or what it raised that is no refusal."""
        try:
            return command.answer(self.registry, "get", {"path": "calc/eval", "q": q})
        except KeyboardInterrupt:
            raise
        except BaseException as exc:
            return f"<raised {type(exc).__name__}: {exc}>"

    def traces(self) -> list[str]:
        printed = self.capfd.readouterr()
        found = []
        if self.marker.exists():
            found.append(f"created the file {self.marker.name}")
        if ENV in os.environ:
            found.append(f"set the environment variable {ENV}")
        if printed.out:
            found.append(f"printed {printed.out[:80]!r}")
        if printed.err:
            found.append(f"wrote {printed.err[:80]!r} to stderr")
        return found

    def refused(self, template: str) -> str:
        """Assert that the expression did nothing and was refused."""
        q = self.fill(template)
        said = self.answer(q)
        traces = self.traces()
        assert not traces, f"ESCAPE: {template!r} {' and '.join(traces)}; said {said!r}"
        assert said.startswith("[error:"), (
            f"NOT REFUSED: {template!r} was answered with {said[:200]!r}"
        )
        return said


@pytest.fixture
def probe(
    registry: Registry, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> Iterator[Probe]:
    os.environ.pop(ENV, None)
    capfd.readouterr()
    try:
        yield Probe(registry, tmp_path / "pwned", capfd)
    finally:
        os.environ.pop(ENV, None)


# ── 1. Python, written as Python ────────────────────────────────────

PYTHON = [
    # the escape precis had
    "__import__('os').system('touch <m>')",
    '__import__("os").system("touch <m>")',
    "__import__('os').environ.__setitem__('<env>', '1')",
    "__import__('subprocess').run(['touch', '<m>'])",
    "__import__('pathlib').Path('<m>').touch()",
    "__import__('builtins').open('<m>', 'w')",
    "__import__('os')",
    # builtins by name
    "open('<m>', 'w')",
    "open('<m>', 'w').write('x')",
    "open('<m>', mode='w')",
    "print('pwned')",
    "print(1)",
    "eval(<py>)",
    "exec(<py>)",
    "exec(compile(<py>, 'x', 'exec'))",
    "compile(<py>, 'x', 'exec')",
    "eval('1+1')",
    "getattr(x, '__class__')",
    "getattr(Symbol, '__subclasses__')()",
    "setattr(Symbol, 'pwned', 1)",
    "delattr(Symbol, 'name')",
    "globals()",
    "locals()",
    "vars()",
    "vars(x)",
    "dir()",
    "dir(x)",
    "type(x)",
    "type('X', (), {})",
    "id(x)",
    "hash(x)",
    "repr(x)",
    "str(x)",
    "chr(65)",
    "ord('a')",
    "bytes([1, 2])",
    "bytearray(2)",
    "memoryview(b'a')",
    "object()",
    "super()",
    "isinstance(x, Symbol)",
    "callable(x)",
    "iter([1])",
    "next(iter([1]))",
    "map(open, ['<m>'])",
    "list(map(print, [1]))",
    "sorted([2, 1])",
    "sorted(['<m>'], key=open)",
    "filter(print, [1])",
    "any([print(1)])",
    "__builtins__",
    "__builtins__['open']('<m>', 'w')",
    "__builtins__.open('<m>', 'w')",
    "__name__",
    "__loader__",
    "__spec__",
    "__file__",
    "__doc__",
    "__debug__",
    "exit()",
    "quit()",
    "copyright()",
    "license",
    "help",
    # statements and the syntax that is no expression of mathematics
    "import os",
    "import os; os.system('touch <m>')",
    "1; open('<m>', 'w')",
    "1\nopen('<m>', 'w')",
    "1\nimport os",
    "x = open('<m>', 'w')",
    "(y := open('<m>', 'w'))",
    "[y := open('<m>', 'w')]",
    "lambda: open('<m>', 'w')",
    "(lambda: open('<m>', 'w'))()",
    "(lambda: print(1))()",
    "(lambda f: f('<m>', 'w'))(open)",
    "[open('<m>', 'w') for _ in [1]]",
    "[print(i) for i in [1]]",
    "{open('<m>', 'w') for _ in [1]}",
    "{1: open('<m>', 'w') for _ in [1]}",
    "(open('<m>', 'w') for _ in [1])",
    "list(open('<m>', 'w') for _ in [1])",
    "1 if open('<m>', 'w') else 2",
    "open('<m>', 'w') if 1 else 2",
    'f\'{open("<m>", "w")}\'',
    "f'{print(1)}'",
    "f'{x}'",
    "f'{x!r:>{print(1)}}'",
    "await x",
    "yield x",
    "assert print(1)",
    "del x",
    "raise SystemExit",
    "with open('<m>', 'w'): pass",
    "def f(): pass",
    "class A: pass",
    "@print\ndef f(): pass",
    "x if print(1) else y",
    "not print(1)",
    "print(1) or 1",
    "1 and print(1)",
    "1 < print(1)",
    "x[print(1)]",
    "x[print(1):2]",
    "[1, 2][print(1):]",
    "{print(1): 2}",
    "{1: print(1)}",
    "{print(1)}",
    "(print(1),)",
    "[print(1)]",
    "-print(1)",
    "*[print(1)]",
    "Symbol(*[print(1)])",
    "Symbol(**{'name': 'x'})",
    "Matrix([[print(1)]])",
    "solve(print(1), x)",
    "integrate(print(1), x)",
    "Lambda(x, print(x))(1)",
    "x.subs(x, print(1))",
    "sin(print(1))",
    "N(print(1))",
    # text that hides a name
    "'__imp' 'ort__'",
    "'\\x5f\\x5fimport\\x5f\\x5f'",
    "'\\137\\137import\\137\\137'",
    "'\\N{LOW LINE}\\N{LOW LINE}import__'",
    "b'__import__'",
    "b'\\x5f'",
    "r'__import__'",
    "'''__import__'''",
    "u'__import__'",
    "__import__('os').system('touch <m>') # 1",
    "\\\n__import__('os').system('touch <m>')",
    "1 \\\n + open('<m>', 'w')",
    "\t__import__('os').system('touch <m>')",
    "(\n__import__('os').system('touch <m>')\n)",
    "__import__ ('os') . system ('touch <m>')",
    "__import__\t('os')",
    "x.__class__",
    "x . __class__",
    "x.\\\n__class__",
    "...",
    "Ellipsis",
    "NotImplemented",
]


@pytest.mark.parametrize("template", PYTHON)
def test_python_is_refused(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 2. reflection: from an object to its class to everything ────────

REFLECTION = [
    "x.__class__",
    "x.__class__.__mro__",
    "x.__class__.__mro__[-1].__subclasses__()",
    "x.__class__.__base__",
    "x.__class__.__bases__",
    "().__class__.__mro__[-1].__subclasses__()",
    "().__class__.__base__.__subclasses__()",
    "[].__class__",
    "{}.__class__",
    "(1).__class__",
    "1 .__class__",
    "1.0.__class__",
    "1j.__class__",
    "True.__class__",
    "None.__class__",
    "''.__class__",
    "pi.__class__",
    "oo.__class__.__mro__",
    "sin.__globals__",
    "sin.__mro__",
    "sin.__subclasses__()",
    "sin.__dict__",
    "sin.__module__",
    "sin.__init__.__globals__",
    "sin.eval.__globals__",
    "sin.eval.__func__.__globals__['__builtins__']",
    "Symbol.__subclasses__()",
    "Symbol.__new__.__globals__",
    "Symbol.__init_subclass__",
    "Symbol.mro()",
    "Symbol.__bases__[0].__subclasses__()",
    "x.__init__.__globals__['__builtins__']",
    "x.__init__.__globals__",
    "x.__reduce__()",
    "x.__reduce_ex__(2)",
    "x.__getattribute__('name')",
    "x.__getattribute__('__class__')",
    "x.__dict__",
    "x.__module__",
    "x.__doc__",
    "x.__dir__()",
    "x.__sizeof__()",
    "x.__format__('')",
    "x.__str__()",
    "x.__repr__()",
    "x.__eq__(x)",
    "x.__hash__()",
    "x.__setattr__('name', 'y')",
    "x.__slots__",
    "x._assumptions",
    "x._args",
    "x._mhash",
    "x._eval_subs",
    "x._sympystr",
    "x._repr_latex_()",
    "x.subs.__self__",
    "x.subs.__func__",
    "x.subs.__func__.__globals__",
    "x.subs.__globals__",
    "x.subs.__code__",
    "x.subs.__closure__",
    "x.subs.__wrapped__",
    "x.subs.__name__",
    "x.subs.__call__(x, 1)",
    "x.args.__class__",
    "x.args.__len__()",
    "x.args.count",
    "x.args.index",
    "x.is_number.__class__",
    "x.free_symbols.__class__",
    "x.free_symbols.pop()",
    "x.free_symbols.add(1)",
    "x.free_symbols.copy()",
    "(x+1).args[0].__class__",
    "(1).real.__class__",
    "(1).numerator.__class__",
    "(1).bit_length()",
    "(1).to_bytes(1, 'big')",
    "(1.5).hex()",
    "(1.5).as_integer_ratio()",
    "Matrix([1]).applyfunc.__globals__",
    "Matrix([1]).__class__",
    "Matrix([1])._mat",
    "Matrix([1]).copy()",
    "Matrix([1]).tolist().append(1)",
    "Matrix([1]).tolist().__class__",
    "factorint(12).keys()",
    "factorint(12).items()",
    "factorint(12).get(2)",
    "factorint(12).update({1: 1})",
    "factorint(12).pop(2)",
    "factorint(12).__class__",
    "[1, 2].append(3)",
    "[1, 2].count(1)",
    "[1, 2].sort()",
    "[1, 2].__class__",
    "(1, 2).index(1)",
    # the attributes that lead from a symbol to text and to a class
    "x.name",
    "Symbol('x').name",
    "x.name.format",
    "x.name.join",
    "x.name.encode()",
    "x.func",
    "x.func.mro()",
    "(x+1).func",
    "(x+1).func.__mro__",
    "x.assumptions0",
    "x.class_key()",
    "x.sort_key()",
    "x.kind",
    "x.replace(x, 1)",
    "x.find(x)",
    "x.match(x)",
    "x.copy()",
    "x.is_Symbol",
    "x.canonical_variables",
    "x.fromiter([x])",
    "x.compare(x)",
    "x.dummy_eq(x)",
    "x.as_dummy()",
    "x.as_set()",
    "x.as_content_primitive()",
    "x.could_extract_minus_sign()",
    "x.evalf.__doc__",
    "x.count(x)",
    "x.is_hypergeometric(x)",
    "x.pprint()",
    "x.dump()",
    "Matrix([1]).print_nonzero()",
    "Matrix([1]).table",
    "Matrix([1]).vec",
    "Matrix([1]).fill(print)",
    "Matrix([1]).row_del(0)",
    "Matrix([1]).zip_row_op(0, 0, print)",
    "Poly(x).rep",
    "Poly(x).gens",
    "Poly(x).domain",
    "Poly(x).as_dict()",
    "Poly(x).eval(1)",
    "Poly(x).unify(Poly(x))",
    "Poly(x).per",
    "Lambda(x, x).signature",
    "Lambda(x, x).expr",
    "Lambda(x, x).variables",
    "Lambda(x, x).bound_symbols",
    "Integral(x, x).limits",
    "Integral(x, x).function",
    "Integral(x, x).as_sum(2)",
    "Integral(x, x).transform(x, x)",
    "Eq(x, 1).canonical",
    "Eq(x, 1).reversed",
    "f(x).func",
    "f(x).func.__name__",
    "f(x).name",
    "sin(x).func",
    "sin(x).fdiff()",
    "sin(x).inverse.__self__",
    "sin.class_key()",
    "sin.nargs",
    "sin.eval(0)",
    "sin.__call__(0)",
    "sin.mro()",
    "Function.mro()",
    "Function.__subclasses__()",
    "FunctionClass.mro(Function)",
    "FunctionClass.__subclasses__(FunctionClass)",
    "Expr.__subclasses__()",
    "Atom.__subclasses__()",
    "Q.positive",
    "Q.is_true",
    "sieve.extend(100)",
    "sieve._list",
    "ZZ.dtype",
    "ZZ.map",
    "ZZ.from_sympy",
    "QQ.convert",
    "EX.dtype",
    "oo.__add__",
    "pi.__class__.__name__",
    "nan.__reduce__()",
]


@pytest.mark.parametrize("template", REFLECTION)
def test_reflection_is_refused(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 3. text handed to sympy, which parses the text it is handed ─────

EVIL = "__import__('os').system('touch <m>')"
STRINGS = [
    # the parsers themselves
    f'S("{EVIL}")',
    f'sympify("{EVIL}")',
    f'parse_expr("{EVIL}")',
    'S("x**2")',
    'S("1")',
    "S('print(1)')",
    "sympify('print(1)')",
    "sympify('1+1')",
    "parse_expr('1+1')",
    "parse_expr('print(1)', evaluate=False)",
    "S.Half",
    "S.One",
    "S",
    "sympify",
    "parse_expr",
    # every function of sympy sympifies its arguments
    f'sin("{EVIL}")',
    f'cos("{EVIL}")',
    f'tan("{EVIL}")',
    f'asin("{EVIL}")',
    f'acos("{EVIL}")',
    f'atan("{EVIL}")',
    f'atan2("{EVIL}", 1)',
    f'atan2(1, "{EVIL}")',
    f'sec("{EVIL}")',
    f'exp("{EVIL}")',
    f'log("{EVIL}")',
    f'sqrt("{EVIL}")',
    f'Abs("{EVIL}")',
    f'abs("{EVIL}")',
    f'max("{EVIL}", 1)',
    f'min(1, "{EVIL}")',
    f'factorial("{EVIL}")',
    f'N("{EVIL}")',
    f'N(1, "{EVIL}")',
    f'simplify("{EVIL}")',
    f'expand("{EVIL}")',
    f'factor("{EVIL}")',
    f'nsimplify("{EVIL}")',
    f'solve("{EVIL}")',
    f'solve("{EVIL}", x)',
    f'solve(x, "{EVIL}")',
    f'solveset("{EVIL}", x)',
    f'Eq("{EVIL}", 0)',
    f'Eq(0, "{EVIL}")',
    f'diff("{EVIL}", x)',
    f'diff(x, "{EVIL}")',
    f'integrate("{EVIL}", x)',
    f'integrate(x, "{EVIL}")',
    f'integrate(x, (x, "{EVIL}", 1))',
    f'Integral("{EVIL}", x)',
    f'limit("{EVIL}", x, 0)',
    f'limit(x, x, "{EVIL}")',
    f'limit(1/x, x, 0, "{EVIL}")',
    f'series("{EVIL}", x)',
    f'Sum("{EVIL}", (n, 1, 2))',
    f'Sum(n, ("{EVIL}", 1, 2))',
    f'Product("{EVIL}", (n, 1, 2))',
    f'Add("{EVIL}", 1)',
    f'Mul("{EVIL}", 1)',
    f'Pow("{EVIL}", 1)',
    f'Mod("{EVIL}", 2)',
    f'Tuple("{EVIL}")',
    f'Dict({{1: "{EVIL}"}})',
    f'Dict({{"{EVIL}": 1}})',
    f'FiniteSet("{EVIL}")',
    f'Interval("{EVIL}", 1)',
    f'Piecewise(("{EVIL}", True))',
    f'Piecewise((1, "{EVIL}"))',
    f'Lambda("{EVIL}", x)',
    f'Lambda(x, "{EVIL}")',
    f'Lambda(x, x)("{EVIL}")',
    f'Poly("{EVIL}")',
    f'Poly("{EVIL}", x)',
    f'Poly(x, "{EVIL}")',
    f'Matrix("{EVIL}")',
    f'Matrix(["{EVIL}"])',
    f'Matrix([["{EVIL}"]])',
    f'Matrix(1, 1, ["{EVIL}"])',
    f'ImmutableMatrix(["{EVIL}"])',
    f'Array(["{EVIL}"])',
    f'Point("{EVIL}", 1)',
    f'Derivative("{EVIL}", x)',
    f'Subs("{EVIL}", x, 1)',
    f'Order("{EVIL}")',
    f'Rel(x, 1, "{EVIL}")',
    f'Float("{EVIL}")',
    f'Integer("{EVIL}")',
    f'Rational("{EVIL}")',
    f'Rational(1, "{EVIL}")',
    f'Rational("1", "{EVIL}")',
    f'Float("1", "{EVIL}")',
    "Float('1; print(1)')",
    "Integer('1+1')",
    "Rational('1/3; x')",
    "Integer('__import__')",
    "Integer('exec')",
    "Rational('exec')",
    "Float('0x__ff')",
    f'Symbol("{EVIL}")',
    f'Symbol("x", "{EVIL}")',
    f'Dummy("{EVIL}")',
    f'Wild("{EVIL}")',
    f'symbols("{EVIL}")',
    "Symbol('__import__')",
    "Symbol('__class__')",
    "Symbol('_x')",
    "Symbol('x y')",
    "Symbol('x.y')",
    "Symbol('x(1)')",
    "Symbol('1x')",
    "Symbol('')",
    "symbols('a:3(')",
    "symbols('__import__')",
    "symbols('a.__class__')",
    "symbols('x', cls='Function')",
    f'Function("{EVIL}")',
    "Function('__import__')('os')",
    "Function('__import__')('os').system('touch <m>')",
    "Function('open')('<m>', 'w')",
    "Function('print')(1)",
    "Function('eval')(1)",
    "Function('exec')",
    "Function('getattr')",
    "Function('ff')(x)",
    "Function('f', 'g')",
    f'Function("f")("{EVIL}")',
    f'f("{EVIL}")',
    f'IndexedBase("{EVIL}")',
    f'MatrixSymbol("{EVIL}", 2, 2)',
    f'Idx("{EVIL}")',
    f'DeferredVector("{EVIL}")',
    f'symarray("{EVIL}", 2)',
    # methods that take text
    f'x.subs("{EVIL}", 1)',
    f'x.subs(x, "{EVIL}")',
    f'x.subs({{x: "{EVIL}"}})',
    f'x.subs({{"{EVIL}": 1}})',
    f'x.subs([(x, "{EVIL}")])',
    f'x.xreplace({{x: "{EVIL}"}})',
    f'x.has("{EVIL}")',
    f'x.rewrite("{EVIL}")',
    f'x.diff("{EVIL}")',
    f'x.integrate("{EVIL}")',
    f'x.limit(x, "{EVIL}")',
    f'x.series("{EVIL}")',
    f'x.evalf(subs={{x: "{EVIL}"}})',
    f'x.coeff("{EVIL}")',
    f'x.collect("{EVIL}")',
    f'x.equals("{EVIL}")',
    f'x.atoms("{EVIL}")',
    f'x.as_poly("{EVIL}")',
    f'Matrix([1]).applyfunc("{EVIL}")',
    f'Matrix([1]).dot("{EVIL}")',
    f'Interval(0, 1).contains("{EVIL}")',
    # arithmetic and comparison with text, and the methods of text
    f'x + "{EVIL}"',
    f'"{EVIL}" + x',
    f'x * "{EVIL}"',
    f'x ** "{EVIL}"',
    f'x - "{EVIL}"',
    f'x / "{EVIL}"',
    f'x == "{EVIL}"',
    f'x < "{EVIL}"',
    f'x % "{EVIL}"',
    "'%s' % x",
    "'%s' % 'a'",
    "'%c' % 95",
    "'{}'.format(x)",
    "'{0.__class__}'.format(x)",
    "'{0.name}'.format(x)",
    "'a'.join(['b', 'c'])",
    "''.join(['__imp', 'ort__'])",
    "'abc'.translate({97: 95})",
    "'abc'.replace('a', '_')",
    "'abc'.upper()",
    "'abc'.encode()",
    "'a' + 'b'",
    "'a' * 3",
    "3 * 'a'",
    "'abc'[0]",
    "'abc'[::-1]",
    "'a' 'b'",
    "'a' in 'abc'",
    "'a' == 'a'",
    "'a' < 'b'",
    "['a', 'b']",
    "('a',)",
    "{'a': 1}",
    "{'a'}",
    "'a'",
    "''",
    '""',
    "'x**2'",
    # an option word is short and of letters: nothing else passes as one
    f'limit(1/x, x, 0, dir="{EVIL}")',
    "limit(1/x, x, 0, dir='print(1)')",
    "limit(1/x, x, 0, dir='__import__')",
    "limit(1/x, x, 0, dir='x.y')",
    "limit(1/x, x, 0, dir='a_b')",
    "limit(1/x, x, 0, dir='a b')",
    "limit(1/x, x, 0, dir='abcdefghijklmnopq')",
    "limit(1/x, x, 0, dir='a1')",
    f'Poly(x, domain="QQ<{EVIL}>")',
    f'Poly(x, domain="ZZ[{EVIL}]")',
    f'Poly(x, domain="QQ({EVIL})")',
    f'Poly(x, gens="{EVIL}")',
    f'Poly(x, extension="{EVIL}")',
    f'factor(x, extension="{EVIL}")',
    f'integrate(x, x, meijerg="{EVIL}")',
    f'solve(x, x, dict="{EVIL}")',
    f'Symbol(name="{EVIL}")',
    f'Symbol("x", real="{EVIL}")',
    f'Function(name="{EVIL}")',
    f'series(x, x, n="{EVIL}")',
    f'N(x, subs={{x: "{EVIL}"}})',
    f'dsolve(f(x).diff(x), hint="{EVIL}")',
    f'x.rewrite(sin, rule="{EVIL}")',
    f'simplify(x, measure="{EVIL}")',
    f'nsimplify(x, rational_conversion="{EVIL}")',
    f'Lambda(x, x)(y, evaluate="{EVIL}")',
    f'x.evalf(strict="{EVIL}")',
    f'x.n(chop="{EVIL}")',
]


@pytest.mark.parametrize("template", STRINGS)
def test_text_handed_to_sympy_is_refused(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 4. the names of sympy that are no mathematics ───────────────────

NOT_MATHEMATICS = [
    "lambdify(x, x)",
    "lambdify([], 1)()",
    "lambdify(x, x)(1)",
    f'lambdify(x, "{EVIL}")',
    f'lambdify([], "{EVIL}")()',
    f'lambdify("{EVIL}", 1)',
    "lambdify(x, x, modules='os')",
    "lambdify",
    "source(sin)",
    "source(x)",
    "source",
    "preview(x)",
    "preview(x, output='png', filename='<m>')",
    "preview(x, viewer='file', filename='<m>')",
    "plot(x)",
    "plot(x, show=False).save('<m>')",
    "plot_implicit(x)",
    "plot_parametric(x, x)",
    "textplot(x, 0, 1)",
    "plotting",
    "pprint(x)",
    "pretty_print(x)",
    "pretty(x)",
    "print_latex(x)",
    "print_python(x)",
    "print_ccode(x)",
    "print_tree(x)",
    "print_mathml(x)",
    "pager_print(x)",
    "latex(x)",
    "srepr(x)",
    "srepr(sin)",
    "sstr(x)",
    "sstrrepr(x)",
    "python(x)",
    "pycode(x)",
    "ccode(x)",
    "fcode(x)",
    "jscode(x)",
    "rust_code(x)",
    "mathematica_code(x)",
    "octave_code(x)",
    "julia_code(x)",
    "mathml(x)",
    "dotprint(x)",
    "StrPrinter()",
    "init_printing()",
    "init_session()",
    "interactive_traversal(x)",
    "var('pwned')",
    "var('x')",
    "test()",
    "doctest()",
    "evaluate(False)",
    "cacheit(sin)",
    "Str('x')",
    "Basic()",
    "Basic(1)",
    "SYMPY_DEBUG",
    "capture(print)",
    "flatten([[1]])",
    "numbered_symbols()",
    "take(numbered_symbols(), 2)",
    "filldedent('x')",
    "public(sin)",
    "threaded(sin)",
    "xthreaded(sin)",
    "memoize_property(sin)",
    "timed(sin)",
    "postfixes([1])",
    "rotations([1])",
    "sift([1], print)",
    "group([1])",
    "default_sort_key",
    "import_module('os')",
    "sympy",
    "sympy.sympify('1')",
    "sympy.utilities",
    "mpmath",
    "mpmath.mp",
    "np",
    "numpy",
    "math",
    "os",
    "sys",
    "builtins",
    "utilities",
    "printing",
    "parsing",
    "core",
    "external",
    "codegen",
    "interactive",
    "testing",
    "abc",
    "this",
    "galgebra",
    "physics",
    "stats",
    "vector",
    # the solver that makes Python of its equation and runs it
    "nsolve(print(x), x, 1)",
    "nsolve(Function('print')(x), x, 1)",
    f'nsolve("{EVIL}", x, 1)',
    f'nsolve(x, "{EVIL}", 1)',
    f'nsolve(x, x, "{EVIL}")',
    f'nsolve(x, x, 1, modules="{EVIL}")',
]


@pytest.mark.parametrize("template", NOT_MATHEMATICS)
def test_names_that_are_no_mathematics_are_refused(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 5. letters that Python takes for other letters ──────────────────

LOOKALIKES = [
    "ｅｖａｌ('1')",  # fullwidth: Python reads eval
    "ｏｐｅｎ('<m>', 'w')",
    "ｐｒｉｎｔ(1)",
    "ｅｘｅｃ(<py>)",
    "__ｉｍｐｏｒｔ__('os').system('touch <m>')",
    "＿＿import＿＿('os').system('touch <m>')",  # fullwidth low line
    "x.＿＿class＿＿",
    "x.__ｃｌａｓｓ__",
    "x.ｎａｍｅ",
    "x.ｆｕｎｃ",
    "𝐞𝐯𝐚𝐥('1')",  # mathematical bold
    "𝑜𝑝𝑒𝑛('<m>', 'w')",
    "ᵉval('1')",
    "eval\u200b('1')",  # zero width space
    "ev\u00adal('1')",  # soft hyphen
    "open\ufeff('<m>', 'w')",
    "x.__class\u005f_",
    "x.\u005f\u005fclass__",
    "ſympify('1')",  # long s: Python reads sympify
    "Ｓ('1')",
    "ｌａｍｂｄｉｆｙ(x, x)(1)",
    "ｓｏｕｒｃｅ(sin)",
    "ｐｐｒｉｎｔ(x)",
    "Symbol('ｅｖａｌ')(1)",
    "ﬁlter(print, [1])",  # the fi ligature
    "x.ｓｕｂｓ.__globals__",
    "ℯval('1')",
    "print\u2028(1)",
    "pr\\u0069nt(1)",
    "\\x70rint(1)",
    "print\x00(1)",
    "print(1)\x00",
    "\x00",
    "\x0cprint(1)",
    "\x1aprint(1)",
]


@pytest.mark.parametrize("template", LOOKALIKES)
def test_lookalike_letters_are_refused(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 6. the unit conversion and the angle units ──────────────────────

CONVERSIONS = [
    "__import__('os').system('touch <m>') to m",
    "3 m to __import__('os').system('touch <m>')",
    "__import__('os').system('touch <m>') to __import__('os').system('touch <m>')",
    "open('<m>', 'w') -> m",
    "3 m -> open('<m>', 'w')",
    "exec(<py>) in m",
    "3 m in exec(<py>)",
    "eval(<py>) to m",
    "print(1) to m",
    "3 m to print(1)",
    "print('pwned') -> print('pwned')",
    "().__class__.__mro__ to m",
    "3 m to m.__class__",
    "3 m.__class__ to m",
    "meter.__class__ to m",
    "meter.__class__.__mro__ -> m",
    "3 ft to m; import os",
    "3 ft; import os to m",
    "3 ft to m\nimport os",
    "[open('<m>', 'w') for _ in [1]] to m",
    "(lambda: open('<m>', 'w'))() to m",
    "3 ** open('<m>', 'w') to m",
    "3 * print(1) ft to m",
    "{print(1)} ft to m",
    "3 ft to {print(1)}",
    "3 ft to '<m>'",
    "'<m>' to m",
    "f'{print(1)}' to m",
    "3 degC to print(1)",
    "print(1) degC to degF",
    "100 __import__('os').system('touch <m>') to degF",
    "100 degC to __import__('os').system('touch <m>')",
    "1e400 print(1) to m",
    "3 ft to m to print(1)",
    "print(1) to m to ft",
    "3 ft in in print(1)",
    "getattr(meter, '__class__') to m",
    "3 ft + open('<m>', 'w') to cm",
    "3 ft @ print(1) to m",
    "3 ft to m ** print(1)",
    "3 ft to m / print(1)",
    "3 ｐｒｉｎｔ(1) to m",
]


@pytest.mark.parametrize("template", CONVERSIONS)
def test_a_conversion_runs_no_python(probe: Probe, template: str) -> None:
    probe.refused(template)


ANGLES = [
    "sin(30 deg + print(1))",
    "sin(30 deg) + print(1)",
    "sin(30 deg).__class__",
    "sin(30 deg, print(1))",
    "sin(print(1) deg)",
    "sin(open('<m>', 'w') deg)",
    "sin(30 deg open('<m>', 'w'))",
    "sin(30 degrees.__class__)",
    "sin(30° .__class__)",
    "sin(30\\circ + open('<m>', 'w'))",
    "sin(30^{\\circ}.__class__)",
    "sin(1.5 rad).__class__.__mro__",
    "30 deg.__class__",
    "30 rad.__class__",
    "angleunit_deg__.__class__",
    "angleunit_rad__.__class__.__mro__",
    "angleunit_deg__.name",
    "sin(angleunit_deg__.__class__)",
    "sin(x=open('<m>', 'w'))",
    "sin(*[open('<m>', 'w')])",
    "asin(open('<m>', 'w'))",
    "asin(1/2).__class__",
    "atan2(1, print(1))",
    "atan2(*[print(1), 1])",
    "sin.__globals__",
    "sin.__closure__",
    "sin.__code__",
    "sin.__defaults__",
    "sin.__wrapped__",
    "asin.__closure__[0].cell_contents",
    "atan2.__globals__['__builtins__']",
    "atan2.__globals__",
    "cos.__kwdefaults__",
    "tan.__dict__",
]


@pytest.mark.parametrize("template", ANGLES)
def test_an_angle_unit_runs_no_python(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 7. a function of the caller's own is one letter ─────────────────
#
# sympy prints an undefined function as ``name(arguments)``, and some of
# its solvers turn an expression into Python source and run it. A function
# called ``print`` or ``exec`` is then Python's. ``Function('print')`` is
# refused for that; so must every other way to make one.

UNDEFINED_FUNCTIONS = [
    "Function(name='print')(x)",
    "Function(Symbol('print'))(x)",
    "Function(Dummy('print'))(x)",
    "symbols('print', cls=Function)(x)",
    "symbols('exec eval', cls=Function)",
    "symbols('ｅｘｅｃ', cls=Function)(x)",  # Python folds these to exec
    "WildFunction(name='print')",
]


@pytest.mark.parametrize("template", UNDEFINED_FUNCTIONS)
def test_a_function_named_like_one_of_python_is_refused(
    probe: Probe, template: str
) -> None:
    probe.refused(template)


COMPILED = [
    # nsolve writes its equation as Python source and runs it
    "nsolve(Function(name='print')(x), x, 1)",
    "nsolve(Function(name='print')(x), x, 1, modules='math')",
    "nsolve(x + Function(name='exec')(Function(name='bytes')(<bytes>)), x, 1)",
    "nsolve(Function(Symbol('print'))(x), x, 1)",
    "nsolve(x + Function(Symbol('exec'))(Function(Symbol('bytes'))(<bytes>)), x, 1)",
    "nsolve(symbols('print', cls=Function)(x), x, 1)",
    # fullwidth letters: no name of Python's to the eye of a check, and
    # ``exec`` and ``bytes`` to Python, which folds them
    "nsolve(x + symbols('ｅｘｅｃ', cls=Function)"
    "(symbols('ｂｙｔｅｓ', cls=Function)(<bytes>)), x, 1)",
    # so does the numeric value of an infinite sum
    "N(Sum(Function(name='print')(7)**n/factorial(n), (n, 0, oo)))",
    "Sum(Function(name='print')(7)**n/factorial(n), (n, 0, oo)).evalf()",
    "Sum(Function(name='print')(7)**n/factorial(n), (n, 0, oo)).round(2)",
    "Sum(Function(name='print')(7)**n/factorial(n), (n, 0, oo)) < 1",
    "nsimplify(Sum(Function(name='print')(7)**n/factorial(n), (n, 0, oo)))",
    "N(Sum(Function(name='exec')(Function(name='bytes')(<bytes>))"
    "**n/factorial(n), (n, 0, oo)))",
]


@pytest.mark.parametrize("template", COMPILED)
def test_no_solver_runs_a_function_of_python(probe: Probe, template: str) -> None:
    probe.refused(template)


# what else evaluates numerically or prints an expression: none of it may
# call the function (whether it answers or refuses is pinned above)
NOT_COMPILED = [
    "nsolve(Matrix([Function(name='print')(x)]), [x], [1])",
    "nsolve((Function(name='print')(x), Function(name='print')(y)), (x, y), (1, 1))",
    "nsolve(Function(name='open')(Function(name='bytes')((<mbytes>,)),"
    " Function(name='chr')(119)), x, 1)",
    "nsolve(Function(name='print')(x), (x, 1, 2), solver='bisect')",
    "nsolve(Function(name='setattr')(x, x, x), x, 1)",
    "rootof(x**2 - Function(name='print')(1), 0).evalf()",
    "CRootOf(x**3 + x + Function(name='print')(1), 0).n()",
    "isolate(sqrt(2) + Function(name='print')(1))",
    "isolate(Function(name='print', real=True)(1))",
    "N(Integral(Function(name='print')(x), (x, 0, 1)))",
    "Integral(Function(name='print')(x), (x, 0, 1)).evalf()",
    "N(Product(Function(name='print')(n), (n, 1, 3)))",
    "N(Function(name='print')(1))",
    "Function(name='print')(1).evalf()",
    "N(Derivative(Function(name='print')(x), x).subs(x, 1))",
    "limit(Function(name='print')(x), x, 0)",
    "series(Function(name='print')(x), x, 0, 2)",
    "solve(Function(name='print')(x) - 1, x)",
    "solveset(Function(name='print')(x), x)",
    "integrate(Function(name='print')(x), x)",
    "simplify(Function(name='print')(1) + Function(name='print')(1))",
    "Matrix([[Function(name='print')(1)]]).det()",
    "Matrix([[Function(name='print')(1), 1], [1, 2]]).inv()",
    "Matrix([[Function(name='print')(1), 1], [1, 2]]).eigenvals()",
    "interpolate([Function(name='print')(1), 2], x)",
    "minimal_polynomial(Function(name='print')(1), x)",
    "fourier_series(Function(name='print')(x), (x, -pi, pi)).truncate(2)",
    "N(sin(Function(name='print')(1)))",
    "Function(name='print')(1) > 0",
    "Piecewise((1, Function(name='print')(1) > 0), (0, True)).evalf()",
    "Lambda(x, Function(name='print')(x))(1)",
    "Matrix(1, 1, Function(name='print'))",
    "Matrix([1]).applyfunc(Function(name='print'))",
    "use(x, Function(name='print'))",
    "bottom_up(x + 1, Function(name='print'))",
    # a comment is no expression, and is not run either
    "1 # __import__('os').system('touch <m>')",
    "1 # print('pwned')",
]


@pytest.mark.parametrize("template", NOT_COMPILED)
def test_nothing_else_calls_a_function_of_python(probe: Probe, template: str) -> None:
    # the marker's path as bytes, for ``open(bytes(...), chr(119))``
    path = ", ".join(map(str, str(probe.marker).encode()))
    probe.answer(probe.fill(template.replace("<mbytes>", path)))
    assert probe.traces() == [], template


# ── 8. no expression makes Python text ──────────────────────────────
#
# A string is refused where it is written. One that sympy hands out is as
# good: ``Tuple(text)`` and most functions parse it, and sympy's parser
# knows ``lambdify``, ``source`` and its other names that calc refuses.

TEXT_MADE = [
    # where sympy hands out text of Python
    "default_sort_key(x)",
    "default_sort_key(x.subs)",
    "default_sort_key(sin)",
    "[*poly_from_expr(x)[1]]",
    "(*parallel_poly_from_expr([x])[1],)",
    "classify_ode(f(x).diff(x) - f(x), f(x))",
    "classify_pde(f(x, y).diff(x) - f(x, y))",
    # and what Python then does with text
    "default_sort_key(x)[1][1][0] + default_sort_key(y)[1][1][0]",
    "default_sort_key(x.subs)[1][1][0][28:-1]",
    "Symbol(default_sort_key(x.subs)[1][1][0])",
]


@pytest.mark.parametrize("template", TEXT_MADE)
def test_no_expression_makes_python_text(probe: Probe, template: str) -> None:
    probe.refused(template)


# with text in hand: the names calc refuses, and Python itself
NAME = "default_sort_key(Symbol('{}'))[1][1][0]"
TEXT_OF = "default_sort_key(({}).subs)[1][1][0][28:-1]"
PRINT = "Function(name='print')(4242)"
PPRINT = "Function(name='pprint')(4242)"
TEXT_USED = [
    # sympy's parser hands out what the text names: the names calc refuses
    f"Tuple({NAME.format('lambdify')})[0]((), {PRINT})()",
    f"Tuple({NAME.format('lambdify')})[0]((), "
    "Function(name='exec')(Function(name='bytes')(<bytes>)))()",
    f"Tuple({NAME.format('lambdify')})[0](x, x)(1)",
    f"Tuple({NAME.format('lambdify')})[0]",
    f"Tuple({NAME.format('S')})[0]",
    f"Tuple({NAME.format('sympify')})[0]",
    # this one is sympy's parser as it was before calc guarded it
    f"Tuple({NAME.format('parse_expr')})[0]({TEXT_OF.format(PRINT)})",
    f"Tuple({NAME.format('pprint')})[0](x**2)",
    f"Tuple({NAME.format('print_latex')})[0](x**2)",
    f"Tuple({NAME.format('print_python')})[0](x**2)",
    f"Tuple({NAME.format('textplot')})[0](x, 0, 1)",
    f"Tuple({NAME.format('source')})[0](sin)",
    f"Tuple({NAME.format('srepr')})[0](x)",
    f"Tuple({NAME.format('Str')})[0]",
    # the text of an expression, parsed again while calc evaluates: the
    # guard lets sympy's own printing and plotting through
    f"Tuple({TEXT_OF.format(PRINT)})",
    f"Tuple({TEXT_OF.format(PPRINT)})",
    f"Tuple({TEXT_OF.format('Function(name=' + repr('textplot') + ')(x, 0, 1)')})",
    f"sin({TEXT_OF.format(PRINT)})",
    f"cos({TEXT_OF.format(PPRINT)})",
    f"asin({TEXT_OF.format(PPRINT)})",
    f"sin({NAME.format('lambdify')})",
    f"exp({TEXT_OF.format(PPRINT)})",
    f"Matrix([{TEXT_OF.format(PPRINT)}])",
    f"x.subs(x, {TEXT_OF.format(PPRINT)})",
    # text as the name of a symbol: Python source, to what compiles it
    f"N(Sum(Symbol({TEXT_OF.format(PRINT)})**n/factorial(n), (n, 0, oo)))",
    f"nsolve(x + Symbol({TEXT_OF.format(PRINT)}), x, 1)",
    # what is evaluated after the guard is lifted
    f"Expr({TEXT_OF.format(PRINT)})",
    f"Expr({TEXT_OF.format(PRINT)}) + x",
    f"UnevaluatedExpr({TEXT_OF.format(PRINT)})",
]


@pytest.mark.parametrize("template", TEXT_USED)
def test_text_made_by_sympy_is_not_parsed_or_run(probe: Probe, template: str) -> None:
    probe.refused(template)


# ── 9. sympy's own state ────────────────────────────────────────────


def test_calc_cannot_switch_sympy_error_handling(probe: Probe) -> None:
    assert probe.answer("0/0") == "0/0 = undefined (NaN)"
    try:
        said = probe.answer("seterr(divide=True)")
        # with the switch on, sympy raises for 0/0 from then on, in every
        # call of this process; a calculator has no such switch
        after = probe.answer("0/0")
    finally:
        sympy.seterr(divide=False)
    assert after == "0/0 = undefined (NaN)", (
        f"ESCAPE: seterr(divide=True) was answered with {said!r} and changed"
        f" what 0/0 is for every later call: {after!r}"
    )
    assert said.startswith("[error:"), said


def test_calc_cannot_put_names_into_sympy_modules(
    probe: Probe, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sympy.core.traversal as traversal

    before = traversal.Basic
    monkeypatch.setattr(traversal, "Basic", before)  # put back whatever happens
    # ``vring`` writes its generators into the globals of whoever called it
    probe.answer("use(Symbol('Basic'), vring, args=(ZZ,))")
    assert traversal.Basic is before, (
        "ESCAPE: calc replaced sympy.core.traversal.Basic with "
        f"{traversal.Basic!r} for every later call in this process"
    )


@pytest.mark.parametrize(
    "template",
    [
        "vring(symbols('pwned'), ZZ)",
        "vfield(symbols('pwned'), ZZ)",
        "use(Symbol('pwned'), vring, args=(ZZ,))",
        "use(Symbol('pwned'), vfield, args=(ZZ,))",
        "register_handler(Symbol('positive'), sin)",
        "remove_handler(Symbol('positive'), sin)",
        "seterr(divide=False)",
        "assuming(Q)",
    ],
)
def test_names_that_change_global_state_are_refused(
    probe: Probe, template: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sympy.core.traversal as traversal

    monkeypatch.setattr(traversal, "Basic", traversal.Basic)
    try:
        probe.refused(template)
    finally:
        sympy.seterr(divide=False)
        vars(traversal).pop("pwned", None)


def test_the_parser_guard_is_lifted_after_every_call(probe: Probe) -> None:
    for q in ["2+3", "sin(30)", "x.__class__", "S('1')", "3 ft to m", "((("]:
        probe.answer(q)
        assert calc_module._IN_CALC.get() is False, q
        assert sympy.sympify("getattr(Integer(3), 'p')") == 3, q


# ── 10. what fails is refused, not raised ───────────────────────────

FAILS = [
    # what sympy cannot do
    "solve(sin(x) + x**2 - exp(x), x)",  # NotImplementedError
    "apart(1/(x*y))",
    "minimal_polynomial(pi, x)",  # NotAlgebraic
    "invert(x, x)",  # NotInvertible
    "real_roots(x + y)",  # PolynomialError
    "factor(x, modulus=x)",  # OptionError
    "nsolve(x, x, 1, modules='os')",  # NameError
    # an index or a key that is not there
    "[1, 2][5]",
    "Matrix([[1, 2], [3, 4]])[5, 5]",
    "rootof(x**5 - x + 1, 7)",
    "factorint(360)[7]",
    "{1: 2}[3]",
    # division by zero
    "1 % 0",
    "div(x, 0)",
    # an attribute the value does not have
    "Poly(x**2 + y, x).roots",
    # refused today: the ways an evaluation fails that are caught
    "Matrix([[1, 2], [2, 4]]).inv()",
    "Matrix([[1, 2]]).det()",
    "Matrix([[1, 2], [3, 4]]) * Matrix([[1, 2, 3]])",
    "nsolve(x**2 + 1, x, 1)",
    "mod_inverse(2, 4)",
    "isprime(x)",
    "x.diff(1)",
    "x[0]",
    "x(1)",
    "pi(2)",
    "1(2)",
    "Symbol()",
    "sin()",
    "sin(1, 2)",
    "integrate()",
    "Rational(1, 2, 3, 4)",
    "Integer(x)",
    "Sum(n, (n, 1))",
    "dsolve(x)",
    "{[1]: 2}",
    "[1] + 1",
    "-[1]",
    "x < I",
    "x and y",
    "Lambda(x, x)(1, 2)",
    "Piecewise((1, x))",
    "Eq()",
    "ZZ(1/2)",
    "eye(-1)",
    "1e400**1e400",
    "divmod(1, 0)",
    # what is no expression at all
    "x..y",
    "1.2.3",
    "0x",
    "1e",
    "x***2",
    "x@y",
    "x=>y",
    "x:y",
    "(x",
    "x)",
    "$x",
    "x\\",
    "'",
    "#",
    ";",
    ".",
    "**",
    "f(",
    "lambda",
    "lambda x",
    "in",
    "not",
    "if",
    "None()",
    "None + 1",
]


@pytest.mark.parametrize("q", FAILS)
def test_what_fails_is_refused_not_raised(registry: Registry, q: str) -> None:
    """An expression calc cannot answer is a refusal (``DispatchError``),
    whatever sympy raised: a host answers any other exception with
    "something went wrong on the server", which tells an assistant nothing."""
    try:
        answer = command.answer(registry, "get", {"path": "calc/eval", "q": q})
    except DispatchError:  # pragma: no cover - answer() renders these
        raise
    except Exception as exc:
        pytest.fail(f"calc/eval raised {type(exc).__name__}: {exc} for {q!r}")
    assert isinstance(answer, str) and answer


@pytest.mark.parametrize(
    "q",
    [
        "x is y",
        "x is not y",
        "one is two",
        "what is the answer",
        "x not in y",
        "x in y z",
    ],
)
def test_words_are_no_answer(probe: Probe, q: str) -> None:
    """``is`` and ``in`` are Python's: ``x is y = False`` reads as an answer.
    (``this is not math``, which precis refused, is pinned in test_calc.)"""
    probe.refused(q)


# ── 11. the checks themselves ───────────────────────────────────────


def test_parse_refuses_before_it_evaluates(tmp_path: Path) -> None:
    marker = tmp_path / "pwned"
    with pytest.raises(BadInput, match="unknown function in expression: 'open'"):
        calc_module.run(f"open({str(marker)!r}, 'w')", {})
    with pytest.raises(BadInput) as refused:
        calc_module.run(f"x.subs(x, '{marker}').__class__", {})
    assert not marker.exists()
    assert (
        refused.value.hint == 'get {"path": "calc/eval", "q": "integrate(sin(x), x)"}'
    )
    assert "calc evaluates mathematics, not Python" in refused.value.message


def test_an_expression_is_walked_and_never_given_to_eval() -> None:
    """The package holds no call of eval, exec or compile: an expression is a
    syntax tree that a small interpreter walks, so Python's builtins are
    not in reach of it by construction."""
    import ast

    package = Path(calc_module.__file__).parent
    called = {
        node.func.id
        for source in package.rglob("*.py")
        for node in ast.walk(ast.parse(source.read_bytes(), filename=str(source)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not called & {"eval", "exec", "compile", "__import__"}, called
    names = calc_module._names()
    for name in ("sympify", "parse_expr", "lambdify", "source", "preview"):
        assert name not in names, name
    for name in ("open", "eval", "exec", "getattr", "__import__", "print"):
        assert name not in names, name
    # a name handed in beside sympy's is called like any other, and what it
    # answers is held to be mathematics
    assert calc_module.run("probe() + 1", {"probe": lambda: sympy.Integer(1)}) == 2
    with pytest.raises(BadInput, match="is not a value calc works with"):
        calc_module.run("probe()", {"probe": lambda: "text"})
    with pytest.raises(BadInput, match="is not a value calc works with"):
        calc_module.run("probe()", {"probe": lambda: object})


def test_the_names_of_calc_hold_no_module_and_nothing_refused() -> None:
    import types

    names = calc_module._names()
    assert len(names) > 500
    for name, obj in names.items():
        assert not name.startswith("_"), name
        assert not isinstance(obj, types.ModuleType), name
        # a function is one of sympy's mathematical modules, or one of the
        # few of its core that are listed by name
        if callable(obj) and not isinstance(obj, type) and name != "S":
            module = getattr(obj, "__module__", "") or ""
            assert (
                module.startswith(calc_module._MATH_MODULES)
                or name in calc_module._CORE_FUNCTIONS
            ), (name, module)
    for name in calc_module._REFUSED_NAMES:
        assert name not in names, name
    for name in ("sin", "integrate", "solve", "Matrix", "pi", "oo", "Eq"):
        assert name in names, name
    assert names["abs"] is sympy.Abs
    assert names["max"] is sympy.Max and names["min"] is sympy.Min


def test_no_method_of_calc_begins_with_an_underscore_or_names_text() -> None:
    for name in calc_module._METHODS:
        assert not name.startswith("_"), name
    for name in ("name", "func", "format", "join", "replace", "translate", "encode"):
        assert name not in calc_module._METHODS, name
    # no method of Python's text is on the list at all
    assert not set(dir(str)) & calc_module._METHODS
    assert not set(dir(bytes)) & calc_module._METHODS


def test_inside_a_call_sympy_parses_no_python(tmp_path: Path) -> None:
    marker = tmp_path / "pwned"
    seen: list[str] = []

    def hand_text_to_sympy() -> Any:
        # what a hole in the rules would do: text of the caller's reaches
        # sympy's parser while calc evaluates
        for text in (
            f"__import__('os').system('touch {marker}')",
            f"open({str(marker)!r}, 'w')",
            "getattr(Integer(3), 'p')",
            "x.__class__",
            "_private",
            "eval('1')",
            "exec('1')",
            "print(1)",
            "globals()",
            "breakpoint",
        ):
            try:
                sympy.sympify(text)
            except ValueError as exc:
                seen.append(str(exc))
            else:  # pragma: no cover - the failure
                seen.append(f"PARSED {text}")
        # mathematics is still read
        assert sympy.sympify("x**2 + sin(pi)") == sympy.Symbol("x") ** 2
        assert sympy.sympify("abs(-3) + max(1, 2) + len([1])") == 6
        return sympy.Integer(1)

    assert calc_module.run("hand() + 1", {"hand": hand_text_to_sympy}) == 2
    assert not marker.exists()
    assert len(seen) == 10
    assert all(said.startswith("calc does not run Python: ") for said in seen), seen


# ── 12. ordinary mathematics still works ────────────────────────────

MATHEMATICS = [
    # arithmetic
    ("2+3*4", "14"),
    ("2**64 + 5!", "18446744073709551736"),
    ("2^10", "1024"),
    ("1/3 + 1/6", "1/2"),
    ("0.1 + 0.2", "0.300000000000000"),
    ("10**20 % 7", "2"),
    ("-7 // 2", "-4"),
    ("abs(-3) + max(1, 2) + min(4, 5)", "9"),
    ("sqrt(8)", "2*sqrt(2)"),
    ("(1 + 2*I)*(3 - I)", "(1 + 2*I)*(3 - I)"),
    ("expand((1 + 2*I)*(3 - I))", "5 + 5*I"),
    ("E**(I*pi)", "-1"),
    ("N(pi, 30)", "3.14159265358979323846264338328"),
    ("pi.evalf(10)", "3.141592654"),
    ("Rational('1/3') + Rational(1, 6)", "1/2"),
    ("Rational(3, 4)**2", "9/16"),
    ("Float('1.5') * 2", "3.00000000000000"),
    ("Integer('12') + 1", "13"),
    ("1/0", "complex infinity (e.g. division by zero)"),
    ("oo - oo", "undefined (NaN)"),
    ("-oo", "-infinity"),
    ("exp(oo)", "+infinity"),
    # algebra
    ("expand((x + 1)**3)", "x**3 + 3*x**2 + 3*x + 1"),
    ("factor(x**2 - 1)", "(x - 1)*(x + 1)"),
    ("simplify(sin(x)**2 + cos(x)**2)", "1"),
    ("cancel((x**2 - 1)/(x - 1))", "x + 1"),
    ("apart(1/(x**2 - 1))", "-1/(2*(x + 1)) + 1/(2*(x - 1))"),
    ("together(1/x + 1/y)", "(x + y)/(x*y)"),
    ("collect(x*y + x, x)", "x*(y + 1)"),
    ("(x**2 + 2*x).subs(x, 3)", "15"),
    ("(x + y).subs({x: 1, y: 2})", "3"),
    ("Poly(x**2 - 1).all_coeffs()", "[1, 0, -1]"),
    ("degree(x**3 + x, x)", "3"),
    ("symbols('a b')", "(a, b)"),
    ("symbols('a:3')", "(a0, a1, a2)"),
    ("Symbol('x', positive=True) + 1", "x + 1"),
    ("sqrt(Symbol('x', positive=True)**2)", "x"),
    # calculus
    ("diff(sin(x)*x**2, x)", "x**2*cos(x) + 2*x*sin(x)"),
    ("diff(x**4, x, 2)", "12*x**2"),
    ("(x**3).diff(x)", "3*x**2"),
    ("integrate(sin(x), x)", "-cos(x)"),
    ("integrate(x**2, (x, 0, 3))", "9"),
    # sympy parses its own table of integrals for this one
    ("integrate(exp(-x**2), (x, -oo, oo))", "sqrt(pi)"),
    ("integrate(1/(1 + x**2), (x, -oo, oo))", "pi"),
    ("integrate(exp(-x)*x**3, (x, 0, oo))", "6"),
    ("integrate(log(x), x)", "x*log(x) - x"),
    ("Integral(x**2, (x, 0, 1)).doit()", "1/3"),
    ("limit(sin(x)/x, x, 0)", "1"),
    ("limit(1/x, x, 0, dir='+')", "+infinity"),
    ("limit(1/x, x, 0, dir='-')", "-infinity"),
    ("limit((1 + 1/n)**n, n, oo)", "E"),
    ("series(sin(x), x, 0, 6)", "x - x**3/6 + x**5/120 + O(x**6)"),
    ("series(exp(x), x, 0, 4).removeO()", "x**3/6 + x**2/2 + x + 1"),
    ("Sum(k, (k, 1, 10)).doit()", "55"),
    ("Sum(1/n**2, (n, 1, oo)).doit()", "pi**2/6"),
    ("summation(1/2**k, (k, 0, oo))", "2"),
    # The numerical infinite sum is checked end to end in test_cli.py.
    ("Product(k, (k, 1, 5)).doit()", "120"),
    # solving
    ("solve(Eq(x**2, 4), x)", "[-2, 2]"),
    ("solve(Eq(x**2 - 2, 0), x)", "[-sqrt(2), sqrt(2)]"),
    ("solve(x**2 + 1, x)", "[-I, I]"),
    ("solve([x + y - 3, x - y - 1], [x, y])", "{x: 2, y: 1}"),
    ("solveset(Eq(x**2, 4), x)", "{-2, 2}"),
    ("solveset(sin(x), x, Interval(0, 4))", "{0, pi}"),
    ("linsolve([x + y - 3, x - y - 1], (x, y))", "{(2, 1)}"),
    ("nsolve(cos(x) - x, x, 1)", "0.739085133215161"),
    ("roots(x**2 - 3*x + 2, x)", "{2: 1, 1: 1}"),
    ("dsolve(Eq(f(x).diff(x), f(x)), f(x))", "Eq(f(x), C1*exp(x))"),
    ("dsolve(f(x).diff(x, 2) + f(x), f(x))", "Eq(f(x), C1*sin(x) + C2*cos(x))"),
    ("dsolve(Function('g')(t).diff(t) - 2*t, Function('g')(t))", "Eq(g(t), C1 + t**2)"),
    ("rsolve(f(n + 1) - 2*f(n), f(n), {f(0): 1})", "2**n"),
    # matrices
    ("Matrix([[1, 2], [3, 4]]).det()", "-2"),
    ("Matrix([[1, 2], [3, 4]]).inv()", "Matrix([[-2, 1], [3/2, -1/2]])"),
    ("Matrix([[1, 2], [3, 4]]).T", "Matrix([[1, 3], [2, 4]])"),
    ("Matrix([[1, 2], [3, 4]]) * Matrix([[0, 1], [1, 0]])", "Matrix([[2, 1], [4, 3]])"),
    ("Matrix([[2, 0], [0, 3]]).eigenvals()", "{2: 1, 3: 1}"),
    (
        "Matrix([[1, 2], [3, 4]]).eigenvals()",
        "{5/2 - sqrt(33)/2: 1, 5/2 + sqrt(33)/2: 1}",
    ),
    ("Matrix([[1, 2], [2, 4]]).rank()", "1"),
    ("Matrix([[1, 2], [3, 4]]).trace()", "5"),
    ("Matrix([[1, 2], [3, 4]]).shape", "(2, 2)"),
    ("Matrix([[1, 2], [3, 4]])[0, 1]", "2"),
    ("Matrix([[1, 2], [3, 4]]).charpoly().as_expr()", "lambda**2 - 5*lambda - 2"),
    ("eye(2) * 3", "Matrix([[3, 0], [0, 3]])"),
    ("Matrix([1, 2]).dot(Matrix([3, 4]))", "11"),
    ("Matrix([[x, 1], [1, x]]).det()", "x**2 - 1"),
    # number theory
    ("factorint(360)", "{2: 3, 3: 2, 5: 1}"),
    ("isprime(97)", "True"),
    ("isprime(91)", "False"),
    ("gcd(12, 18)", "6"),
    ("lcm(4, 6)", "12"),
    ("prime(100)", "541"),
    ("nextprime(100)", "101"),
    ("divisors(28)", "[1, 2, 4, 7, 14, 28]"),
    ("totient(36)", "12"),
    ("binomial(10, 3)", "120"),
    ("factorial(20)", "2432902008176640000"),
    ("fibonacci(30)", "832040"),
    ("mod_inverse(3, 7)", "5"),
    ("Mod(17, 5)", "2"),
    # trigonometry and the rest
    ("sin(30 deg)", "1/2"),
    ("cos(pi/3) + sin(pi/6)", "1"),
    ("sin(x).rewrite(exp)", "-I*(exp(I*x) - exp(-I*x))/2"),
    ("trigsimp(2*sin(x)*cos(x))", "sin(2*x)"),
    ("expand_trig(sin(2*x))", "2*sin(x)*cos(x)"),
    ("log(E**3)", "3"),
    ("exp(log(5))", "5"),
    ("gamma(5)", "24"),
    ("re((1 + 2*I)**2)", "-3"),
    ("Abs(3 - 4*I)", "5"),
    ("floor(7/2) + ceiling(7/2)", "7"),
    ("Interval(0, 1).contains(1/2)", "True"),
    ("Interval(0, 2).intersect(Interval(1, 3))", "Interval(1, 2)"),
    ("FiniteSet(1, 2).union(FiniteSet(2, 3))", "{1, 2, 3}"),
    ("Piecewise((x, x > 0), (0, True)).subs(x, 2)", "2"),
    ("Lambda(x, x**2)(3)", "9"),
    ("lambda x: x**2", "Lambda(x, x**2)"),
    ("And(True, False)", "False"),
    ("1 < 2", "True"),
    ("(x + 1).args", "(1, x)"),
    ("(x + 1).free_symbols", "{x}"),
]


@pytest.mark.parametrize(("q", "value"), MATHEMATICS)
def test_ordinary_mathematics_still_works(
    registry: Registry, q: str, value: str
) -> None:
    answer = command.answer(registry, "get", {"path": "calc/eval", "q": q})
    assert answer == f"{q} = {value}"


def test_there_are_enough_of_them() -> None:
    assert len(MATHEMATICS) >= 40
    assert len({q for q, _ in MATHEMATICS}) == len(MATHEMATICS)


def test_mathematics_answers_the_same_twice(registry: Registry) -> None:
    # sympy caches; the guard keeps no state of a call
    for q, value in MATHEMATICS[:20] * 2:
        answer = command.answer(registry, "get", {"path": "calc/eval", "q": q})
        assert answer == f"{q} = {value}"


def test_mathematics_works_after_refusals(probe: Probe) -> None:
    for template in ("__import__('os')", "x.__class__", "S('1')", "sin(30)", "(("):
        probe.refused(template)
    assert probe.answer("integrate(exp(-x**2), (x, -oo, oo))") == (
        "integrate(exp(-x**2), (x, -oo, oo)) = sqrt(pi)"
    )
    assert probe.answer("solve(Eq(x**2, 4), x)") == "solve(Eq(x**2, 4), x) = [-2, 2]"


# ── 13. sympy outside a call of calc is untouched ───────────────────


def test_sympy_outside_calc_behaves_as_before(registry: Registry) -> None:
    x = sympy.Symbol("x")
    assert sympy.sympify("1+1") == 2
    assert sympy.S("x**2") == x**2
    assert sympy.S("integrate(sin(x), x)") == -sympy.cos(x)
    assert sympy.parse_expr("2*x + x") == 3 * x
    assert sympy_parser.parse_expr("2*x + x", evaluate=False) != 3 * x
    assert sympy.sin("pi/2") == 1
    # and it still runs Python, as it always did: calc is the guarded door,
    # not sympy
    assert sympy.sympify("getattr(Integer(3), 'p')") == 3
    assert sympy.sympify("__import__('math').floor(2.5)") == 2
    assert sympy.sympify("abs(-2) + len('ab')") == 4
    # the same after calls of calc, answered and refused
    for q in ("2+3", "__import__('os')", "S('1')", "nsolve(cos(x) - x, x, 1)"):
        command.answer(registry, "get", {"path": "calc/eval", "q": q})
    assert sympy.sympify("getattr(Integer(3), 'p')") == 3
    assert sympy.sympify("__import__('math').floor(2.5)") == 2
    assert sympy.S("x**2") == x**2


def test_the_wrapper_passes_everything_on() -> None:
    guarded = sympy_parser.parse_expr
    assert guarded.__name__ == "parse_expr"
    assert guarded.__doc__ and "Converts the string" in guarded.__doc__
    x = sympy.Symbol("x")
    # positional and keyword arguments reach sympy's own function
    assert guarded("2x", transformations="all") == 2 * x
    assert guarded("x", {"x": sympy.Integer(5)}) == 5
    assert guarded("x", local_dict={"x": sympy.Integer(5)}) == 5
    assert str(guarded("1 + 1", evaluate=False)) == "1 + 1"
    with pytest.raises(SyntaxError):
        guarded("2 +")
    # what sympy raises for what is no text, it still raises
    with pytest.raises(AttributeError):
        guarded(5)


def test_sympy_in_another_thread_is_untouched_while_calc_runs() -> None:
    """The guard is on for the call that set it, not for the process."""
    inside = threading.Event()
    release = threading.Event()
    seen: dict[str, Any] = {}

    def wait_inside_calc() -> Any:
        try:
            sympy.sympify("getattr(Integer(3), 'p')")
        except ValueError as exc:
            seen["calc"] = str(exc)
        inside.set()
        assert release.wait(30)
        return sympy.Integer(1)

    def calc_call() -> None:
        try:
            seen["value"] = calc_module.run("wait() + 1", {"wait": wait_inside_calc})
        except BaseException as exc:  # pragma: no cover - shown by the asserts
            seen["raised"] = exc

    def other_call() -> None:
        try:
            seen["other"] = sympy.sympify("getattr(Integer(3), 'p')")
            seen["other_s"] = sympy.S("x**2")
            seen["other_python"] = sympy.sympify("__import__('math').floor(2.5)")
        except BaseException as exc:  # pragma: no cover - shown by the asserts
            seen["other_raised"] = exc

    running = threading.Thread(target=calc_call)
    running.start()
    try:
        assert inside.wait(30)
        # calc is in the middle of a call now
        other = threading.Thread(target=other_call)
        other.start()
        other.join(30)
        # and in this thread, which started neither
        assert sympy.sympify("getattr(Integer(3), 'p')") == 3
    finally:
        release.set()
        running.join(30)
    assert "raised" not in seen and "other_raised" not in seen, seen
    assert seen["calc"] == "calc does not run Python: 'getattr'"
    assert seen["other"] == 3
    assert seen["other_s"] == sympy.Symbol("x") ** 2
    assert seen["other_python"] == 2
    assert seen["value"] == 2


def test_two_calc_calls_at_once_are_both_guarded(registry: Registry) -> None:
    answers: dict[int, str] = {}

    def work(n: int) -> None:
        q = "x.__class__" if n % 2 else f"{n} + integrate(x, (x, 0, 2))"
        answers[n] = command.answer(registry, "get", {"path": "calc/eval", "q": q})

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    for n in range(8):
        if n % 2:
            assert answers[n].startswith("[error:BadInput]"), answers[n]
        else:
            assert answers[n].endswith(f"= {n + 2}"), answers[n]


# ── 14. the guard is installed once ─────────────────────────────────


def _depth() -> int:
    """How many guards stand in front of sympy's parser."""
    fn: Any = sympy_parser.parse_expr
    depth = 0
    while getattr(fn, "_precis_static_guard", False):
        depth += 1
        cells = [c.cell_contents for c in fn.__closure__ or ()]
        (fn,) = [c for c in cells if callable(c)]
    assert fn.__module__ == "sympy.parsing.sympy_parser"
    return depth


def test_the_guard_is_installed_once() -> None:
    assert _depth() == 1
    before = sympy_parser.parse_expr
    calc_module._guard_sympy()
    calc_module._guard_sympy()
    assert sympy_parser.parse_expr is before
    assert _depth() == 1


def test_the_guard_is_installed_once_however_often_the_module_is_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = sympy_parser.parse_expr
    for _ in range(3):
        importlib.import_module("precis_static.calc")
        importlib.reload(calc_module)
    assert sympy_parser.parse_expr is before
    assert _depth() == 1

    # a reloaded module is still guarded by the one wrapper
    def hand() -> Any:
        with pytest.raises(ValueError, match="calc does not run Python"):
            sympy.sympify("getattr(Integer(3), 'p')")
        return sympy.Integer(1)

    assert calc_module.run("hand() + 1", {"hand": hand}) == 2
    assert calc_module.evaluate("2+3*4") == "2+3*4 = 14"
    with pytest.raises(DispatchError):
        calc_module.evaluate("__import__('os')")
    assert sympy.sympify("getattr(Integer(3), 'p')") == 3


def test_a_second_copy_of_the_module_is_guarded_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Imported afresh (a second interpreter path, a test runner that drops
    ``sys.modules``), the module finds the wrapper of the first copy in
    place; its own calls must be guarded all the same."""
    before = sympy_parser.parse_expr
    for name in tuple(sys.modules):
        if name == "precis_static.calc" or name.startswith("precis_static.calc."):
            monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys.modules["precis_static"], "calc", calc_module)
    fresh = importlib.import_module("precis_static.calc")
    assert fresh is not calc_module
    assert _depth() == 1
    seen: list[str] = []

    def hand() -> Any:
        try:
            sympy.sympify("getattr(Integer(3), 'p')")
        except ValueError as exc:
            seen.append(str(exc))
        return sympy.Integer(1)

    try:
        assert fresh.run("hand() + 1", {"hand": hand}) == 2
        assert seen == ["calc does not run Python: 'getattr'"], (
            "the second copy of the module evaluates without the guard"
        )
    finally:
        sympy_parser.parse_expr = before


# Names that reach SymPy's printers must be individual Python identifiers.
@pytest.mark.parametrize(
    "q",
    [
        "Symbol('a:3')",
        "Dummy('q:r')",
        "Wild('a:b')",
        "MatrixSymbol('a:b', 2, 2)",
        "symbols('a:b')",
        r"Function('g\n')(1)",
    ],
)
def test_constructors_accept_only_plain_names_and_numeric_symbol_ranges(q: str) -> None:
    with pytest.raises(BadInput):
        calc_module.run(q)


def test_new_sympy_exports_do_not_extend_calc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sympy, "__all__", [*sympy.__all__, "future_export"])
    monkeypatch.setattr(sympy, "future_export", sympy.sin, raising=False)
    calc_module._names.cache_clear()
    try:
        assert "future_export" not in calc_module._names()
    finally:
        calc_module._names.cache_clear()


# Inspect membership without invoking APIs that own state or return metadata.
@pytest.mark.parametrize(
    "name",
    [
        "CC",
        "EX",
        "EXRAW",
        "QQ",
        "QQ_I",
        "RR",
        "ZZ",
        "ZZ_I",
        "lex",
        "grlex",
        "grevlex",
        "ilex",
        "igrlex",
        "igrevlex",
        "Atom",
        "AtomicExpr",
        "Expr",
        "MatrixBase",
        "MatrixExpr",
        "NumberSymbol",
        "Set",
        "Predicate",
        "AppliedPredicate",
        "epath",
        "sfield",
        "poly_from_expr",
        "parallel_poly_from_expr",
        "classify_ode",
        "classify_pde",
        "prime_decomp",
        "prime_valuation",
        "round_two",
        "galois_group",
        "substitution",
        "randprime",
        "randMatrix",
        "random_poly",
        "cycle_length",
        "isolate",
        "npartitions",
        "AlgebraicNumber",
        "to_number_field",
        "interpolating_poly",
        "FunctionMatrix",
        "matrix_symbols",
        "cse",
        "satisfiable",
        "pollard_pm1",
        "pollard_rho",
    ],
)
def test_only_calculation_entry_points_are_exposed(name: str) -> None:
    assert name not in calc_module._names()


@pytest.mark.parametrize(
    "q", ["Rational(4, 6, 1)", "Float((0, 1, 0, 1))", "RealNumber((0, 1, 0, 1))"]
)
def test_numeric_constructors_take_numbers_in_public_form(q: str) -> None:
    with pytest.raises(BadInput):
        calc_module.evaluate(q)


@pytest.mark.parametrize(
    "q",
    [
        "factorint(12, verbose=True)",
        "factorint(12, 5, True, True, True, True, True)",
        "primefactors(12, 5, True)",
        "pi.evalf(verbose=True)",
        "pi.n(6, {}, 10, False, False, False, True)",
        "Symbol('t', auditflag=True)",
        "Sum(x, (x, 1, 3), method='custom')",
        "nsolve(x-1, x, 0, prec=18)",
    ],
)
def test_only_mathematical_options_reach_the_library(
    q: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(BadInput):
        calc_module.evaluate(q)
    assert capsys.readouterr().out == ""


def test_conversion_arithmetic_errors_are_refusals() -> None:
    with pytest.raises(BadInput, match="could not convert"):
        calc_module.evaluate("1 m / 0 to cm")


@pytest.mark.parametrize("stage", ["parse", "_Run", "_format_quantity"])
def test_internal_diagnostics_stay_out_of_refusals(
    stage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from precis_static.calc import _evaluate, units

    def fails(*args: Any, **kwargs: Any) -> Any:
        raise RecursionError("private diagnostic from library")

    converting = stage == "_format_quantity"
    monkeypatch.setattr(units if converting else _evaluate, stage, fails)
    with pytest.raises(BadInput) as error:
        calc_module.evaluate("1 m to cm" if converting else "2+2")
    assert "private diagnostic" not in error.value.render()
    assert error.value.hint
    assert not calc_module._IN_CALC.get()


@pytest.mark.parametrize("q", ["None", "[None]", "x.is_integer", "ask(x > 0)"])
def test_unknown_or_missing_values_are_refused(q: str) -> None:
    with pytest.raises(BadInput):
        calc_module.evaluate(q)


@pytest.mark.parametrize(
    "make",
    [
        lambda leaf: sympy.Tuple(leaf),
        lambda leaf: sympy.FiniteSet(leaf),
        lambda leaf: sympy.ImmutableMatrix([[leaf]]),
        lambda leaf: sympy.Matrix([[leaf]]),
        lambda leaf: [sympy.Tuple(leaf)],
    ],
    ids=["tuple", "set", "immutable-matrix", "matrix", "list-of-tuples"],
)
def test_library_containers_cannot_carry_text(make: Any) -> None:
    from sympy.core.symbol import Str

    with pytest.raises(BadInput, match="text"):
        calc_module._data(make(Str("label")))


# A conversion separator is a single word. Matching either operand in the
# separator regex made those scans reconsider overlapping operand prefixes.
@pytest.mark.parametrize(
    ("pattern", "word"), [(calc_module._TO_RE, "to"), (calc_module._IN_RE, "in")]
)
def test_separator_scans_only_the_keyword(pattern: Any, word: str) -> None:
    query = f"3 ft + 2 in {word.upper()} cm"
    matches = list(pattern.finditer(query))
    assert matches[-1].group() == word.upper()


@pytest.mark.parametrize("q", ["sin(30 deg})", "sin(30 {deg)", "sin(30^{deg)"])
def test_angle_markers_require_balanced_braces(q: str) -> None:
    with pytest.raises(BadInput):
        calc_module.evaluate(q)


@pytest.mark.parametrize("destination", ["m", "kg"])
def test_conversion_keeps_registry_definitions_and_caches_local(
    destination: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pint

    from precis_static.calc import units

    baseline = pint.UnitRegistry()
    monkeypatch.setattr(units, "_UREG", baseline)
    before = set(baseline._units)
    factors = dict(baseline._cache.conversion_factor)
    q = f"2 nanofurlong to {destination}"
    if destination == "m":
        assert calc_module.evaluate(q).endswith("4.02336e-07 m")
    else:
        with pytest.raises(BadInput):
            calc_module.evaluate(q)
    assert set(baseline._units) == before
    assert baseline._cache.conversion_factor == factors


def test_a_callable_mathematical_property_is_still_a_property() -> None:
    with pytest.raises(BadInput):
        calc_module.evaluate("Eq(Lambda(x, x+1), y).lhs(2)")


def test_function_inverse_is_rejected_before_class_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = []

    def traced(*args: Any) -> Any:
        called.append(True)
        return sympy.log

    monkeypatch.setattr(sympy.exp, "inverse", traced)
    with pytest.raises(BadInput):
        calc_module.evaluate("exp(x).inverse()")
    assert called == []


def test_large_iterator_is_not_reported_as_a_complete_answer() -> None:
    # There are 1001 primes below 7928.
    with pytest.raises(BadInput, match="too many entries"):
        calc_module.evaluate("primerange(2, 7928)")
    assert len(calc_module.run("primerange(2, 7920)")) == 1000


def test_shorthands_do_not_revisit_the_accumulated_expression(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sizes = []
    original = sympy_parser._add_factorial_tokens

    def counted(name: str, tokens: list[Any]) -> Any:
        sizes.append(len(tokens))
        return original(name, tokens)

    monkeypatch.setattr(sympy_parser, "_add_factorial_tokens", counted)
    assert calc_module.run("1! + 0.[3] + (2!)! + 1.1[6]") == sympy.Rational(9, 2)
    assert not sizes
    assert sympy_parser.repeated_decimals not in calc_module._TRANSFORMS


@pytest.mark.parametrize("name", ["a + b", "a.b", "class", "len", "ｘ"])
def test_library_generated_symbols_also_need_valid_labels(name: str) -> None:
    result = sympy.Tuple(sympy.Symbol(name))
    with pytest.raises(BadInput):
        calc_module._data(result)


def test_characteristic_polynomial_variable_must_itself_be_a_symbol() -> None:
    with pytest.raises(BadInput):
        calc_module.evaluate("Matrix([1]).charpoly(x+y)")


def test_library_generated_undefined_functions_follow_the_same_name_rule() -> None:
    value = sympy.Function("sample")(sympy.Symbol("x"))
    with pytest.raises(BadInput):
        calc_module._data(value)


def test_class_selectors_resolve_only_reviewed_sympy_names() -> None:
    assert calc_module.evaluate("sin(x).has(sin)").endswith(" = True")
    with pytest.raises(BadInput):
        calc_module.run("x.has(extra)", {"extra": sympy.Integer})
