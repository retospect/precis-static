"""``calc/eval``: the tests of precis-mcp's calc kind, with the new call.

Ported from ``tests/test_calc.py`` of precis-mcp. A call goes through the
registry (``get {"path": "calc/eval", "q": ...}``); a refusal is a
``DispatchError`` whose ``hint`` is the call to send instead.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from mcp_dispatch import Bound, DispatchError, Registry

from precis_static._refuse import BadInput
from precis_static.calc import Calc, evaluate
from precis_static.calc.names import _OTHER_NAMES

Eval = Callable[[str], str]

HINT_ARITHMETIC = 'get {"path": "calc/eval", "q": "2+3*4"}'
HINT_CONVERT = 'get {"path": "calc/eval", "q": "3 ft to m"}'
HINT_TON = 'get {"path": "calc/eval", "q": "1 ton to kg"}'
HINT_SOLVE = 'get {"path": "calc/eval", "q": "solve(Eq(x+1, 3), x)"}'
HINT_INTEGRATE = 'get {"path": "calc/eval", "q": "integrate(sin(x), x)"}'


def test_basic_arithmetic(calc: Eval) -> None:
    assert calc("2+3*4") == "2+3*4 = 14"


def test_the_answer_is_the_expression_and_its_value(calc: Eval) -> None:
    assert calc("1+1") == "1+1 = 2"
    assert calc("  1/3 + 1/6  ") == "1/3 + 1/6 = 1/2"


def test_a_number_alone_is_its_own_value(calc: Eval) -> None:
    # precis took ``id=255`` as an integer; here ``q`` is text
    assert calc("255") == "255 = 255"


def test_q_is_the_one_argument(registry: Registry) -> None:
    # precis read the expression from ``id=`` or ``q=``; here there is one name
    with pytest.raises(DispatchError) as refused:
        registry.resolve("get", {"path": "calc/eval", "id": "2+3"})
    assert refused.value.code == "BadInput"
    assert refused.value.message == "calc/eval: unknown argument `id`; `q` is missing"
    with pytest.raises(DispatchError, match="Input should be a valid string"):
        registry.resolve("get", {"path": "calc/eval", "q": 255})


def test_integration(calc: Eval) -> None:
    assert calc("integrate(sin(x), x)") == "integrate(sin(x), x) = -cos(x)"


def test_matrix_determinant(calc: Eval) -> None:
    assert calc("Matrix([[1,2],[3,4]]).det()").endswith("= -2")


def test_unparseable(calc: Eval) -> None:
    # words are no mathematics: in precis this was a refusal, and an answer
    # (``this is not math = True``) would read as success
    with pytest.raises(DispatchError) as refused:
        calc("this is not math")
    assert refused.value.hint is not None


def test_missing_expr_raises(registry: Registry, calc: Eval) -> None:
    with pytest.raises(DispatchError) as missing:
        registry.resolve("get", {"path": "calc/eval"})
    assert missing.value.message == "calc/eval: `q` is missing"
    for empty in ("", "   ", "\n"):
        with pytest.raises(BadInput) as refused:
            calc(empty)
        assert refused.value.render() == (
            f"[error:BadInput] calc needs an expression as `q`\nhint: {HINT_ARITHMETIC}"
        )


def test_a_plugin_made_by_hand_answers_the_same() -> None:
    assert Calc().eval(None, q="2+3*4") == "2+3*4 = 14"
    assert evaluate("2+3*4") == "2+3*4 = 14"


# ── trigonometry: explicit angle units ─────────────────────────────


class TestTrig:
    """Numeric trig arguments carry an explicit unit (``sin(30 deg)``,
    ``sin(1.5 rad)``, ``sin(pi/6)``); bare numerics are refused with both
    readings; symbolic arguments stay sympy's own; inverse functions answer
    in both forms."""

    def test_deg_literal(self, calc: Eval) -> None:
        assert calc("sin(30 deg)") == "sin(30 deg) = 1/2"

    @pytest.mark.parametrize("spelling", ["30°", "30 °", "30\\circ", "30 degrees"])
    def test_deg_spellings(self, calc: Eval, spelling: str) -> None:
        assert "= 1/2" in calc(f"sin({spelling})")

    def test_rad_literal(self, calc: Eval) -> None:
        assert "0.997" in calc("N(sin(1.5 rad))")

    def test_tan_45_deg(self, calc: Eval) -> None:
        assert "= 1" in calc("tan(45 deg)")

    def test_pi_argument_is_unambiguous(self, calc: Eval) -> None:
        assert "= 1/2" in calc("sin(pi/6)")

    def test_bare_numeric_rejected_with_two_readings(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("sin(30)")
        assert refused.value.render() == (
            "[error:BadInput] sin(30): an angle argument needs an explicit unit\n"
            "hint: sin(30 deg)? sin(30 rad)? (or build from pi: sin(pi/6))"
        )

    @pytest.mark.parametrize("fn", ["sin", "cos", "tan", "sec", "csc", "cot"])
    def test_every_forward_function_wants_the_unit(self, calc: Eval, fn: str) -> None:
        with pytest.raises(BadInput) as refused:
            calc(f"{fn}(2.5)")
        assert f"{fn}(2.5 deg)" in str(refused.value.hint)
        assert f"{fn}(2.5 rad)" in str(refused.value.hint)

    def test_inverse_answers_in_both_forms(self, calc: Eval) -> None:
        assert calc("asin(1/2)") == "asin(1/2) = pi/6\n(angle: 30° (0.5236 rad))"

    def test_atan2_both_forms(self, calc: Eval) -> None:
        answer = calc("atan2(1, 1)")
        assert "45°" in answer and "0.7854 rad" in answer

    def test_no_angle_note_without_inverse_trig(self, calc: Eval) -> None:
        assert "angle:" not in calc("2+3*4")

    def test_symbolic_calculus_clean(self, calc: Eval) -> None:
        answer = calc("integrate(sin(x)**2, x)")
        assert "180" not in answer and "pi" not in answer
        assert "x/2" in answer

    def test_symbolic_diff_clean(self, calc: Eval) -> None:
        answer = calc("diff(sin(x), x)")
        assert "cos(x)" in answer and "180" not in answer

    def test_mixed_numeric_unit_and_symbolic(self, calc: Eval) -> None:
        answer = calc("sin(30 deg) + diff(cos(x), x)")
        assert "1/2" in answer and "sin(x)" in answer and "180" not in answer

    def test_collection_results_strip_unit_markers(self, calc: Eval) -> None:
        answer = calc("solve(x - 30 deg, x)")
        assert "angleunit" not in answer and "pi/6" in answer

    def test_angle_note_only_when_result_is_the_inverse_value(self, calc: Eval) -> None:
        assert "angle:" not in calc("asin(1/2)*180/pi")
        assert "angle:" not in calc("cos(asin(1/2))")

    def test_sin_zero_and_oo(self, calc: Eval) -> None:
        assert "= 0" in calc("sin(0)")
        with pytest.raises(BadInput) as refused:
            calc("sin(oo)")
        assert "non-finite" not in refused.value.render()

    def test_sqrt_and_power(self, calc: Eval) -> None:
        assert calc("sqrt(4)") == "sqrt(4) = 2"
        assert calc("2**10") == "2**10 = 1024"


# ── solve / factor_list (plain containers of Python) ───────────────


class TestSympyContainerReturns:
    """``solve`` and ``factor_list`` answer with a plain list or tuple, which
    has no ``.is_number`` and no ``.doit()``: it is rendered as it is, so
    every call a hint names works."""

    def test_solve_linear(self, calc: Eval) -> None:
        assert calc("solve(Eq(x+1, 3), x)") == "solve(Eq(x+1, 3), x) = [2]"

    def test_solve_quadratic_two_roots(self, calc: Eval) -> None:
        assert calc("solve(Eq(x**2 - 1, 0), x)").endswith("= [-1, 1]")

    def test_factor_list_returns_tuple(self, calc: Eval) -> None:
        answer = calc("factor_list(x**4 - 1)")
        assert "(x - 1" in answer
        assert "(x + 1" in answer

    def test_solve_no_solutions_renders_empty_list(self, calc: Eval) -> None:
        assert calc("solve(Eq(x+1, x+2), x)").endswith("= []")

    def test_finiteset_still_uses_fast_path(self, calc: Eval) -> None:
        answer = calc("solveset(Eq(x**2 - 1, 0), x)")
        assert "{-1, 1}" in answer or "{1, -1}" in answer


# ── the shape of a refusal ─────────────────────────────────────────


class TestErrorEnvelopeShape:
    """Every refusal of calc has a message and one call to send instead:
    ``get {"path": "calc/eval", "q": "..."}``, which itself answers."""

    def _assert_envelope(self, registry: Registry, exc: DispatchError) -> None:
        assert exc.code == "BadInput"
        assert isinstance(exc.message, str) and exc.message.strip()
        assert isinstance(exc.hint, str)
        assert exc.hint.startswith('get {"path": "calc/eval", "q": "'), exc.hint
        assert exc.hint.endswith('"}'), exc.hint
        (example,) = list(registry.example_calls(exc.hint))
        tool, arguments = example
        found = registry.resolve(tool, arguments)
        assert isinstance(found, Bound)
        assert not found.run(None).startswith("[error:")

    @pytest.mark.parametrize("q", ["2 +", "binomial(5, 2", "x = 3", "3 +* 4"])
    def test_parse_error_envelope(self, registry: Registry, calc: Eval, q: str) -> None:
        with pytest.raises(BadInput) as refused:
            calc(q)
        assert refused.value.render() == (
            f"[error:BadInput] could not parse expression: {q!r}\n"
            f"hint: {HINT_ARITHMETIC}"
        )
        self._assert_envelope(registry, refused.value)

    def test_unsupported_expression_envelope(
        self, registry: Registry, calc: Eval
    ) -> None:
        # parses, and cannot be evaluated
        with pytest.raises(BadInput) as refused:
            calc("Derivative(log).doit()")
        self._assert_envelope(registry, refused.value)

    def test_simplifies_to_itself_envelope(
        self, registry: Registry, calc: Eval
    ) -> None:
        with pytest.raises(BadInput) as refused:
            calc("one plus two")
        self._assert_envelope(registry, refused.value)
        with pytest.raises(BadInput) as echoed:
            calc("x")
        assert echoed.value.render() == (
            "[error:BadInput] expression simplifies to itself: 'x'. calc "
            "evaluates expressions with operators; give a bare symbolic "
            "identity more structure, e.g. solve(Eq(lhs, rhs), var).\n"
            f"hint: {HINT_SOLVE}"
        )
        self._assert_envelope(registry, echoed.value)

    def test_missing_expr_envelope(self, registry: Registry, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc(" ")
        self._assert_envelope(registry, refused.value)

    def test_unknown_function_envelope(self, registry: Registry, calc: Eval) -> None:
        # sympy would answer ``randint(1, 6) = randint(1, 6)``
        with pytest.raises(BadInput) as refused:
            calc("randint(1, 6)")
        assert refused.value.render() == (
            "[error:BadInput] unknown function in expression: 'randint'. calc "
            "is sympy: integrate, diff, solve, simplify, factor, expand, limit, "
            "Sum, Product and the like. Python's randint() or random() are not "
            "part of it. A function of your own is named by one letter, as in "
            "dsolve(Eq(f(x).diff(x), f(x)), f(x)).\n"
            f"hint: {HINT_SOLVE}"
        )
        self._assert_envelope(registry, refused.value)

    @pytest.mark.parametrize("name", sorted(_OTHER_NAMES))
    def test_a_function_calc_has_under_another_name(
        self, registry: Registry, calc: Eval, name: str
    ) -> None:
        # the refusal says how calc writes it, and its call shows that
        written, example = _OTHER_NAMES[name]
        with pytest.raises(BadInput) as refused:
            calc(f"{name}(3)")
        assert refused.value.render() == (
            f"[error:BadInput] unknown function in expression: {name!r}. In "
            f"calc that is {written}.\n"
            f'hint: get {{"path": "calc/eval", "q": "{example}"}}'
        )
        self._assert_envelope(registry, refused.value)

    @pytest.mark.parametrize(
        ("q", "written", "example"),
        [
            # what an assistant sent in a trial of precis-mcp
            ("round(2**200/7919, 3)", "N(x, digits)", "N(2/3, 4)"),
            ("mod(2^200, 7919)", "Mod(a, b), or a % b", "Mod(17, 5)"),
            # the name is read without regard to case
            ("Ceil(7/2)", "ceiling(x)", "ceiling(7/2)"),
            ("nCr(5, 2)", "binomial(n, k)", "binomial(5, 2)"),
        ],
    )
    def test_another_name_as_it_is_sent(
        self, registry: Registry, calc: Eval, q: str, written: str, example: str
    ) -> None:
        with pytest.raises(BadInput) as refused:
            calc(q)
        assert f"In calc that is {written}" in refused.value.message
        assert refused.value.hint == f'get {{"path": "calc/eval", "q": "{example}"}}'
        self._assert_envelope(registry, refused.value)

    @pytest.mark.parametrize(
        ("q", "word", "written", "example"),
        [
            ("7 mod 3", "mod", "Mod(a, b), or a % b", "Mod(17, 5)"),
            # the word is read without regard to case, and shown as sent
            ("2^200 MOD 7919 + 1", "MOD", "Mod(a, b), or a % b", "Mod(17, 5)"),
            ("(x + 1) mod (x - 1)", "mod", "Mod(a, b), or a % b", "Mod(17, 5)"),
            ("5 choose 2", "choose", "binomial(n, k)", "binomial(5, 2)"),
            ("2 pow 10", "pow", "a**b", "2**10"),
        ],
    )
    def test_a_function_written_as_an_operator(
        self,
        registry: Registry,
        calc: Eval,
        q: str,
        word: str,
        written: str,
        example: str,
    ) -> None:
        with pytest.raises(BadInput) as refused:
            calc(q)
        assert refused.value.message == (
            f"could not parse expression: {q!r}. calc has no operator {word!r}: "
            f"write {written}."
        )
        assert refused.value.hint == f'get {{"path": "calc/eval", "q": "{example}"}}'
        self._assert_envelope(registry, refused.value)

    @pytest.mark.parametrize("q", ["7 xor 3", "7 round 3", "mod 3", "7 mod"])
    def test_another_word_between_two_values_is_a_plain_parse_error(
        self, registry: Registry, calc: Eval, q: str
    ) -> None:
        """Only a word calc can rewrite gets the note, and only between two
        values."""
        with pytest.raises(BadInput) as refused:
            calc(q)
        assert refused.value.render() == (
            f"[error:BadInput] could not parse expression: {q!r}\n"
            f"hint: {HINT_ARITHMETIC}"
        )

    def test_not_python_envelope(self, registry: Registry, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("x.name")
        assert refused.value.render() == (
            "[error:BadInput] `.name` is not a method calc knows. calc evaluates "
            "mathematics, not Python: arithmetic, calculus, solve, simplify, "
            "matrices and the like\n"
            f"hint: {HINT_INTEGRATE}"
        )
        self._assert_envelope(registry, refused.value)


# ── a unit without a conversion ────────────────────────────────────


class TestUnitNearMissNudge:
    """``3 feet`` / ``hogshead``: point at the ``to`` clause and not at a
    parse error or an echo ``3*feet``."""

    def test_number_space_unit_raises_with_nudge(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("5 miles")
        assert refused.value.render() == (
            "[error:BadInput] could not parse expression: '5 miles'. That looks "
            "like a unit conversion: calc converts units when you give it a "
            "'to' clause.\n"
            f"hint: {HINT_CONVERT}"
        )

    def test_feet_raises_with_nudge(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("3 feet")
        assert refused.value.hint == HINT_CONVERT

    def test_abbrev_unit_raises_with_nudge(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("2 kg")
        assert refused.value.hint == HINT_CONVERT

    def test_bare_unit_word_raises_with_conversion_next(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("hogshead")
        assert refused.value.render() == (
            "[error:BadInput] 'hogshead' names a unit but isn't a conversion. "
            "calc converts units when you give it a 'to' clause.\n"
            f"hint: {HINT_CONVERT}"
        )

    def test_free_symbol_echo_gets_note(self, calc: Eval) -> None:
        assert calc("gallon*2 + 3") == (
            "gallon*2 + 3 = 2*gallon + 3\n"
            "(names a unit: for a conversion use 'to', e.g. \"3 ft to m\")"
        )

    def test_valid_math_is_never_nudged(self, calc: Eval) -> None:
        answer = calc("2+3*4")
        assert "14" in answer
        assert "unit" not in answer.lower()

    def test_trig_is_never_nudged(self, calc: Eval) -> None:
        answer = calc("sin(30 deg)")
        assert "1/2" in answer
        assert "names a unit" not in answer

    def test_symbolic_calculus_not_nudged(self, calc: Eval) -> None:
        answer = calc("integrate(sin(x), x)")
        assert "cos" in answer
        assert "names a unit" not in answer


# ── unit conversion (pint) ─────────────────────────────────────────


class TestUnitConversion:
    """``3 ft to m`` and its kind: local, offline, exact."""

    def test_length_to(self, calc: Eval) -> None:
        assert calc("3 ft to m") == "3 ft = 0.9144 m"

    def test_arrow_form(self, calc: Eval) -> None:
        assert calc("100 km -> mi") == "100 km = 62.1371 mi"

    def test_in_separator(self, calc: Eval) -> None:
        assert calc("5 km in miles") == "5 km = 3.10686 mi"

    def test_unit_only_factor(self, calc: Eval) -> None:
        assert calc("ft to m") == "ft = 0.3048 m"

    def test_unit_arithmetic_keeps_inch(self, calc: Eval) -> None:
        # the rightmost `` to `` splits: the inch stays in the source
        assert calc("3 ft + 2 in to cm") == "3 ft + 2 in = 96.52 cm"


class TestUnitDisambiguation:
    """pint keeps unit names apart that collide, and a bare name is one of
    them by a documented default."""

    def test_ton_is_us_short_ton(self, calc: Eval) -> None:
        assert calc("1 ton to kg") == "1 ton = 907.185 kg"

    def test_metric_ton(self, calc: Eval) -> None:
        assert "1000" in calc("1 metric_ton to kg")
        assert "1000" in calc("1 tonne to kg")

    def test_long_ton(self, calc: Eval) -> None:
        assert "1016" in calc("1 long_ton to kg")

    def test_us_vs_imperial_gallon(self, calc: Eval) -> None:
        assert "3.785" in calc("1 gallon to L")
        assert "4.546" in calc("1 imperial_gallon to L")

    def test_mass_vs_fluid_ounce(self, calc: Eval) -> None:
        assert "28.3" in calc("1 oz to g")
        assert "29.57" in calc("1 fluid_ounce to mL")


class TestTemperatureConversion:
    """Offset units are read as a point on the scale, not a product."""

    def test_celsius_to_fahrenheit(self, calc: Eval) -> None:
        assert "212" in calc("100 degC to degF")

    def test_fahrenheit_to_celsius(self, calc: Eval) -> None:
        assert "37.7" in calc("100 degF to degC")


class TestConversionErrors:
    """Ambiguity and nonsense are refused with a call to send instead."""

    def test_incompatible_dimensions(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("3 ft to kg")
        assert refused.value.render() == (
            "[error:BadInput] incompatible units in '3 ft to kg': Cannot convert "
            "from 'foot' ([length]) to 'kilogram' ([mass])\n"
            f"hint: {HINT_CONVERT}"
        )

    def test_unknown_unit(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("3 blorp to m")
        assert refused.value.render() == (
            "[error:BadInput] unknown unit in '3 blorp to m': 'blorp' is not "
            "defined in the unit registry. Use a full, explicit unit name to "
            "disambiguate: metric_ton / long_ton, imperial_gallon, fluid_ounce.\n"
            f"hint: {HINT_TON}"
        )

    def test_offset_arithmetic(self, calc: Eval) -> None:
        with pytest.raises(BadInput) as refused:
            calc("100 degC + 5 degC to degF")
        assert refused.value.message.startswith(
            "could not convert '100 degC + 5 degC to degF': "
        )
        assert refused.value.hint == HINT_CONVERT


class TestConversionDetectorDoesNotStealMath:
    """Only a real ``to`` / ``in`` / ``->`` clause is a conversion."""

    def test_plain_arithmetic_still_sympy(self, calc: Eval) -> None:
        assert "14" in calc("2+3*4")

    def test_trig_still_sympy(self, calc: Eval) -> None:
        # the "in" of "sin" has no spaces around it
        assert "1/2" in calc("sin(30 deg)")

    def test_integrate_still_sympy(self, calc: Eval) -> None:
        assert "cos" in calc("integrate(sin(x), x)")


# ── what read wrong to the pass that wrote these tests ────────────────


def test_a_sum_of_numbers_is_worked_out_and_not_echoed() -> None:
    from precis_static.calc import evaluate

    assert evaluate("Sum(n, (n, 1, 10))") == "Sum(n, (n, 1, 10)) = 55"
    assert evaluate("Product(n, (n, 1, 5))") == "Product(n, (n, 1, 5)) = 120"


def test_an_identity_shows_what_it_simplifies_to() -> None:
    from precis_static.calc import evaluate

    assert evaluate("sin(x)**2 + cos(x)**2") == "sin(x)**2 + cos(x)**2 = 1"
    # what is already as simple as it gets stays as written
    assert evaluate("sqrt(2)") == "sqrt(2) = sqrt(2)"


def test_equals_between_expressions_is_an_equation() -> None:
    from precis_static.calc import evaluate

    # Python's `==` asks whether two objects are the same and said False
    assert evaluate("x == 3") == "x == 3 = Eq(x, 3)"
    assert evaluate("x != 3") == "x != 3 = Ne(x, 3)"
    assert evaluate("2 == 2") == "2 == 2 = True"
    assert evaluate("solve(x**2 == 4, x)") == "solve(x**2 == 4, x) = [-2, 2]"


@pytest.mark.parametrize("q", ["x is y", "x is not y", "this is not math", "x in [x]"])
def test_words_of_python_are_refused_and_say_so(q: str) -> None:
    from precis_static._refuse import BadInput
    from precis_static.calc import evaluate

    with pytest.raises(BadInput, match="words of Python"):
        evaluate(q)
