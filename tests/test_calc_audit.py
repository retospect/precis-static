"""Public grammar contracts and the opt-in SymPy API enumeration."""

from __future__ import annotations

import ast
import builtins
import inspect
import keyword
import types
from collections.abc import Iterator
from typing import Any

import pytest
import sympy
from sympy.parsing import sympy_parser

import precis_static.calc as calc
from precis_static import BadInput
from precis_static.calc import angles, guard, interpreter
from precis_static.calc.names import (
    _METHODS,
    _OPTION_WORDS,
    _OPTIONS,
    _POSITIONAL_LIMITS,
    _REFUSED_OPTIONS,
    _WRITTEN,
)


# Exercise each admitted AST family with a mathematical result, independently
# of its printed representation. Subscripting covers both scalar and slice.
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("True", True),
        ("pi", sympy.pi),
        ("5//2", 2),
        ("~Integer(2)", -3),
        ("3 >= 2", True),
        ("(1,2)", (1, 2)),
        ("[1,2]", [1, 2]),
        ("{1,2}", {1, 2}),
        ("{1:2}", {1: 2}),
        ("Abs(-3)", 3),
        ("Rational(3,4).p", 3),
        ("(3,2,1)[1:]", (2, 1)),
        ("Matrix([[3,2]])[:,1]", sympy.Matrix([2])),
        ("(lambda x: x+1)", None),  # native nested Python Lambda is refused
    ],
)
def test_expression_node_contract(query: str, expected: Any) -> None:
    """Each supported expression node yields data or a public refusal."""
    if expected is None:
        with pytest.raises(BadInput):
            calc.evaluate(query)
    else:
        value = interpreter.run(query)
        assert interpreter._data(value) == expected


# These statements never enter a tree parsed in expression mode. Keep a
# representative of each statement family, including recent Python grammar.
@pytest.mark.parametrize(
    "query",
    [
        "def g(): pass",
        "async def g(): pass",
        "class C: pass",
        "return 2",
        "del x",
        "x = 2",
        "type Pair = tuple",
        "x += 1",
        "x: int = 2",
        "for x in y: pass",
        "async for x in y: pass",
        "while x: pass",
        "if x: pass",
        "with x: pass",
        "async with x: pass",
        "match x:\n case 1: pass",
        "raise x",
        "try: x\nexcept: y",
        "try: x\nexcept* E: y",
        "assert x",
        "import x",
        "from x import y",
        "global x",
        "nonlocal x",
        "pass",
        "break",
        "continue",
        "(yield from x)",
        "1 << 2",
        "4 >> 1",
        "{**{1:2}}",
        "1 < 2 <= 3",
    ],
)
def test_statement_and_operator_boundaries(query: str) -> None:
    with pytest.raises(BadInput):
        calc.evaluate(query)


# Fail closed for *every* AST node other than the handled value families.
# Some families (patterns, statement helpers and operators) cannot themselves
# appear at an expression root in Python's grammar.
def _node_name(cls: type[ast.AST]) -> str:
    return cls.__name__


def _descendants(root: type[ast.AST]) -> set[type[ast.AST]]:
    return {
        child for cls in root.__subclasses__() for child in (cls, *_descendants(cls))
    }


_VALUE_NODES = {
    ast.Name,
    ast.Constant,
    ast.Attribute,
    ast.Call,
    ast.BinOp,
    ast.UnaryOp,
    ast.Compare,
    ast.List,
    ast.Set,
    ast.Tuple,
    ast.Dict,
    ast.Subscript,
}


def _other_nodes() -> list[type[ast.AST]]:
    return sorted(
        (
            cls
            for cls in _descendants(ast.AST)
            if cls.__module__ == "ast"
            and not cls.__subclasses__()
            and not issubclass(cls, tuple(_VALUE_NODES))
        ),
        key=_node_name,
    )


@pytest.mark.parametrize("kind", _other_nodes())
def test_other_ast_nodes_are_never_values(kind: type[ast.AST]) -> None:
    """Statement and helper nodes cannot pass as mathematical values."""
    with pytest.raises(BadInput):
        interpreter._Run({}).value(ast.AST.__new__(kind))


@pytest.mark.parametrize("name", sorted(set(keyword.kwlist) | set(dir(builtins))))
def test_python_names_are_never_symbol_labels(name: str) -> None:
    """Reserve Python keywords and builtins even inside explicit symbols."""
    assert not interpreter._plain_name(name)


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("2 cm**2 to mm**2", "200 mm ** 2"),
        ("1 millikelvin to K", "0.001 K"),
        ("7!!", "105"),
        ("0.0[27]", "3/110"),
        ("1!+2!+3!", "9"),
        ("sin(30^{deg})", "1/2"),
        ("cos(0.0e2 rad)", "1"),
        ("limit(1/x**2,x,0,dir='+-')", "+infinity"),
    ],
)
def test_supported_notation_through_public_action(q: str, expected: str) -> None:
    assert calc.Calc().eval(None, q=q).endswith(" = " + expected)


@pytest.mark.parametrize("query", ["(1+" * 240 + "1" + ")" * 240, "x\ud800"])
def test_parser_limits_return_a_public_refusal(query: str) -> None:
    with pytest.raises(BadInput):
        calc.Calc().eval(None, q=query)


def test_long_plain_name_remains_one_symbol() -> None:
    """A long valid label survives the symbol constructor intact."""
    name = "z" * 2048
    assert interpreter.run(f"Symbol({name!r})").name == name


# The full enumeration uses inert operands. No backend is allowed to run
# with one. Test each fixed parameter by position and/or keyword, two vararg
# positions, arbitrary keyword capture, and options in the calculator schema.
def _entry_points() -> dict[str, Any]:
    return interpreter._names() | {name: getattr(sympy, name) for name in _WRITTEN}


def _slots(name: str, obj: Any) -> Iterator[int | str]:
    index = 0
    keys = set(_OPTIONS.get(name, ()))
    keys.update(key for op, key in _OPTION_WORDS if op == name)
    for p in inspect.signature(obj).parameters.values():
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
            yield index
            index += 1
        if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY):
            keys.add(p.name)
        if p.kind == p.VAR_POSITIONAL:
            yield from (index, index + 1)
        if p.kind == p.VAR_KEYWORD:
            keys.add("audit_option")
    if not index:
        yield 0
    yield from sorted(keys)


_OPERANDS = {
    "text": ast.Constant(value="a.label"),
    "bytes": ast.Constant(value=b"abc"),
    "class": ast.Name(id="class_operand"),
    "function": ast.Name(id="function_operand"),
    "module": ast.Name(id="module_operand"),
    "code": ast.Name(id="code_operand"),
}


# Collect the same method signatures even when the interpreter is broken.
# Building these through interpreter.run() would let a regression remove test cases.
_x = sympy.Symbol("x")
_RECEIVERS: dict[str, Any] = {
    "True": True,
    "3": sympy.Integer(3),
    "3.25": sympy.Float("3.25"),
    "I": sympy.I,
    "x": _x,
    "sin(x)": sympy.sin(_x),
    "x+1": _x + 1,
    "[1]": [sympy.Integer(1)],
    "(1,)": (sympy.Integer(1),),
    "{1}": {sympy.Integer(1)},
    "{1:2}": {sympy.Integer(1): sympy.Integer(2)},
    "Matrix([2])": sympy.Matrix([2]),
    "ImmutableMatrix([2])": sympy.ImmutableMatrix([2]),
    "MatrixSymbol('A',2,2)": sympy.MatrixSymbol("A", 2, 2),
    "Array([2])": sympy.Array([2]),
    "FiniteSet(2)": sympy.FiniteSet(2),
    "Interval(0,1)": sympy.Interval(0, 1),
    "Eq(x,2)": sympy.Eq(_x, 2),
    "Poly(x+1)": sympy.Poly(_x + 1),
    "Lambda(x,x+1)": sympy.Lambda(_x, _x + 1),
    "Quaternion(1,2,3,4)": sympy.Quaternion(1, 2, 3, 4),
}


@pytest.mark.parametrize("query", _RECEIVERS)
def test_audit_receiver_matches_its_expression(query: str) -> None:
    """Each independent method fixture represents the advertised expression."""
    actual = interpreter.run(query)
    assert type(actual) is type(_RECEIVERS[query])
    assert actual == _RECEIVERS[query]


def _unexpected_call(*args: Any, **kwargs: Any) -> Any:
    pytest.fail("a nonmathematical operand reached dispatch")


_LOCALS = {
    "class_operand": int,
    "function_operand": _unexpected_call,
    "module_operand": types,
    "code_operand": _unexpected_call.__code__,
}


def _application(func: ast.expr, slot: int | str, kind: str) -> ast.Call:
    entry = func.id if isinstance(func, ast.Name) else None
    args: list[ast.expr] = []
    keywords = []
    if isinstance(slot, int):
        args = [ast.Constant(value=1) for _ in range(slot)]
        if slot and entry in ("Symbol", "symbols", "Dummy", "Wild", "MatrixSymbol"):
            args[0] = ast.Constant(value="a")
        args.append(_OPERANDS[kind])
    else:
        if entry in ("Symbol", "symbols", "Dummy", "Wild", "MatrixSymbol"):
            args.append(ast.Constant(value="a"))
        keywords.append(ast.keyword(arg=slot, value=_OPERANDS[kind]))
    return ast.Call(func=func, args=args, keywords=keywords)


def _check_slots(
    runner: interpreter._Run, func: ast.expr, operation: str, target: Any
) -> None:
    for slot in dict.fromkeys(_slots(operation, target)):
        # Once the signature itself forbids a slot, its value is immaterial.
        # Check the reason so an unrelated refusal cannot hide a new grant.
        reason = None
        if isinstance(slot, str) and operation != "Function":
            if (
                slot not in _OPTIONS.get(operation, ())
                and (operation, slot) not in _OPTION_WORDS
            ):
                reason = "not an option calc takes"
        if isinstance(slot, int) and slot >= _POSITIONAL_LIMITS.get(
            operation, slot + 1
        ):
            reason = "too many positional arguments"
        for kind in ("text",) if reason else _OPERANDS:
            try:
                with pytest.raises(BadInput, match=reason):
                    runner.value(_application(func, slot, kind))
            except (Exception, pytest.fail.Exception) as exc:
                exc.add_note(f"{operation}, slot {slot!r}, operand {kind}")
                raise


@pytest.mark.calc_enumeration
@pytest.mark.parametrize(
    "entry", sorted(k for k, v in _entry_points().items() if callable(v))
)
def test_argument_boundary(entry: str) -> None:
    """Check each signature and reject inert operands before dispatch."""
    runner = interpreter._Run(_LOCALS.copy())
    runner.names = {**runner.names, entry: _unexpected_call}
    _check_slots(runner, ast.Name(id=entry), entry, _entry_points()[entry])


class _ObserveMethod(interpreter._Run):
    def attribute(self, node: ast.Attribute, *, method: bool = False) -> Any:
        found = super().attribute(node, method=method)
        return _unexpected_call if method else found


@pytest.mark.calc_enumeration
@pytest.mark.parametrize("method", sorted(_METHODS))
def test_method_argument_boundary(method: str) -> None:
    """Distinguish a missing method from one that rejects the text argument."""
    for query, value in _RECEIVERS.items():
        try:
            supported = inspect.isfunction(
                inspect.getattr_static(type(value), method, None)
            )
            if method == "inverse" and not isinstance(
                value, (sympy.MatrixExpr, sympy.Quaternion)
            ):
                reason = "inverse needs"
            elif not supported:
                reason = "not a mathematical method"
            else:
                reason = r"a\.label"
            with pytest.raises(BadInput, match=reason):
                calc.evaluate(f"({query}).{method}('a.label')")
            if supported:
                runner = _ObserveMethod({**_LOCALS, "fixture": lambda v=value: v})
                base = ast.Call(func=ast.Name(id="fixture"), args=[], keywords=[])
                _check_slots(
                    runner,
                    ast.Attribute(value=base, attr=method),
                    "." + method,
                    getattr(value, method),
                )
        except (Exception, pytest.fail.Exception) as exc:
            exc.add_note(f"Receiver: {query}")
            raise


@pytest.mark.parametrize(
    "query",
    [
        "Symbol('auditscalar', real=True) + 1",
        "Function('q7')(auditscalar) + 1",
        "integrate(auditscalar**2,auditscalar)",
        "MatrixSymbol('auditmatrix',2,2).T",
        "nsolve(auditscalar**2-2,auditscalar,1)",
        "2 nanofurlong to m",
    ],
)
def test_user_labels_stay_out_of_the_sympy_text_parser(
    query: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A label in an accepted expression never reaches the text parser."""
    parser = sympy_parser.parse_expr
    seen = []

    def record(source: str, *args: Any, **options: Any) -> Any:
        seen.append(source)
        return parser(source, *args, **options)

    monkeypatch.setattr(sympy_parser, "parse_expr", record)
    assert calc.Calc().eval(None, q=query)
    assert all(
        label not in text
        for text in seen
        for label in ("auditscalar", "auditmatrix", "q7", "nanofurlong")
    )


@pytest.mark.parametrize("query", ["nsolve(x-2,x,0)", "nsolve(x**2+1,x,1)"])
def test_numeric_success_and_failure_restore_caller_state(query: str) -> None:
    """Calls leave precision, assumptions and the parser as they found them."""
    import mpmath
    from sympy.assumptions import global_assumptions

    precision = mpmath.mp.prec
    assumptions = set(global_assumptions)
    parser = sympy_parser.parse_expr
    if query == "nsolve(x-2,x,0)":
        assert calc.evaluate(query).endswith(" = 2.00000000000000")
    else:
        with pytest.raises(BadInput):
            calc.evaluate(query)
    assert mpmath.mp.prec == precision
    assert set(global_assumptions) == assumptions
    assert sympy_parser.parse_expr is parser
    assert not guard._IN_CALC.get()


def test_concurrent_calls_keep_their_own_names_and_restore_the_flag() -> None:
    """Overlapping evaluations isolate bindings and restore each context."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)

    def calculate(n: int) -> tuple[Any, bool]:
        def value() -> Any:
            barrier.wait(3)
            assert guard._IN_CALC.get()
            if n == 2:
                raise ValueError("test calculation stopped")
            return sympy.Integer(n)

        if n == 2:
            with pytest.raises(ValueError):
                interpreter.run("fixture()+3", {"fixture": value})
            return None, guard._IN_CALC.get()
        return interpreter.run("fixture()+3", {"fixture": value}), guard._IN_CALC.get()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(calculate, (1, 2))) == [(4, False), (None, False)]
    assert interpreter.run("fixture+1").free_symbols == {sympy.Symbol("fixture")}


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("Matrix([[2]]) @ Matrix([[3]])", sympy.Matrix([[6]])),
        ("(x>2) & (x<4)", (sympy.Symbol("x") > 2) & (sympy.Symbol("x") < 4)),
        ("(x>2) | (x<4)", (sympy.Symbol("x") > 2) | (sympy.Symbol("x") < 4)),
        ("+[2,3][0]", 2),
        ("[2,3,4][::-1]", [4, 3, 2]),
    ],
)
def test_remaining_mathematical_operators(q: str, expected: Any) -> None:
    """Operator results cross the same data check as function results."""
    assert interpreter._data(interpreter.run(q)) == expected


@pytest.mark.parametrize(
    ("operation", "key", "word"),
    [
        (op, key, word)
        for (op, key), words in sorted(_OPTION_WORDS.items())
        for word in sorted(words)
    ],
)
def test_option_tokens_belong_to_their_operation(
    operation: str, key: str, word: str
) -> None:
    """An option word is valid only for its designated operation."""
    node = ast.Call(
        func=ast.Name(id="f"),
        args=[],
        keywords=[ast.keyword(arg=key, value=ast.Constant(value=word))],
    )
    runner = interpreter._Run({})
    assert runner.options(node, operation) == {key: word}
    with pytest.raises(BadInput):
        runner.options(node, "Tuple")


@pytest.mark.parametrize("key", sorted(_REFUSED_OPTIONS))
def test_external_options_have_no_grant(key: str) -> None:
    """No option table grants a refused keyword."""
    assert all(key not in keys for keys in _OPTIONS.values())
    assert all(key != option for op, option in _OPTION_WORDS)


@pytest.mark.parametrize(
    ("literal", "direct"),
    [
        ("30^{\\circ}", "(30*angleunit_deg__)"),
        ("1.5e+1 degrees", "(1.5e+1*angleunit_deg__)"),
        (".25 rad", "(.25*angleunit_rad__)"),
    ],
)
def test_angle_rewrite_has_the_direct_mathematical_meaning(
    literal: str, direct: str
) -> None:
    """Angle units and their explicit rewrites give the same answer."""
    assert angles._mark_angle_units(literal) == direct
    assert (
        calc.evaluate(literal).split(" = ")[1] == calc.evaluate(direct).split(" = ")[1]
    )
