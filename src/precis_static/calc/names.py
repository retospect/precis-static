"""Names, methods and options allowed or refused by the calculator."""

from __future__ import annotations

import builtins
import re

import sympy

from ._math_names import _MATH_NAMES as _MATH_NAMES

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
#: A function written as Python or a pocket calculator names it, which calc
#: has under another name: how calc writes it, and an expression that shows
#: it. Keys are lower case. None of these is accepted as a name; the refusal
#: of an unknown function reads its spelling and its example from here.
_OTHER_NAMES: dict[str, tuple[str, str]] = {
    "round": (
        "N(x, digits), a decimal with that many significant digits",
        "N(2/3, 4)",
    ),
    "float": ("N(x), or N(x, digits)", "N(1/3)"),
    "evalf": ("N(x), or N(x, digits)", "N(1/3)"),
    "mod": ("Mod(a, b), or a % b", "Mod(17, 5)"),
    "ceil": ("ceiling(x)", "ceiling(7/2)"),
    "int": ("floor(x), or ceiling(x)", "floor(7/2)"),
    "truncate": ("floor(x), or ceiling(x)", "floor(7/2)"),
    "pow": ("a**b", "2**10"),
    "log10": ("log(x, 10)", "log(1000, 10)"),
    "log2": ("log(x, 2)", "log(8, 2)"),
    "arcsin": ("asin(x)", "asin(1)"),
    "arccos": ("acos(x)", "acos(1/2)"),
    "arctan": ("atan(x)", "atan(1)"),
    "sgn": ("sign(x)", "sign(-2)"),
    "fact": ("factorial(n)", "factorial(5)"),
    "choose": ("binomial(n, k)", "binomial(5, 2)"),
    "ncr": ("binomial(n, k)", "binomial(5, 2)"),
    "comb": ("binomial(n, k)", "binomial(5, 2)"),
    "degrees": ("deg(x)", "deg(pi)"),
    "radians": ("rad(x)", "rad(180)"),
    "hypot": ("sqrt(a**2 + b**2)", "sqrt(3**2 + 4**2)"),
    "sum": (
        "a + b, or Sum(f, (k, a, b)).doit() for a series",
        "Sum(k, (k, 1, 10)).doit()",
    ),
    "mean": ("the arithmetic itself, (a + b + c)/3", "(1 + 2 + 3)/3"),
    "average": ("the arithmetic itself, (a + b + c)/3", "(1 + 2 + 3)/3"),
}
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
# A name only grants options on that particular operation. Method names
# have a leading dot so an unrelated function never inherits the grant.
_ASSUMPTIONS = frozenset(
    [
        "algebraic",
        "antihermitian",
        "commutative",
        "complex",
        "composite",
        "even",
        "finite",
        "hermitian",
        "imaginary",
        "infinite",
        "integer",
        "irrational",
        "negative",
        "noninteger",
        "nonnegative",
        "nonpositive",
        "nonzero",
        "odd",
        "positive",
        "prime",
        "rational",
        "real",
        "transcendental",
        "zero",
    ]
)
_OPTIONS = {
    **dict.fromkeys(("Symbol", "Dummy", "Wild", "symbols"), _ASSUMPTIONS),
    **dict.fromkeys(("Float", "RealNumber"), frozenset({"dps", "precision"})),
    **dict.fromkeys(
        ("N", ".n", ".evalf"), frozenset({"subs", "chop", "strict", "maxn"})
    ),
    **dict.fromkeys(
        ("factor", "Poly", "factor_list"), frozenset({"modulus", "extension"})
    ),
    "solve": frozenset({"dict", "set", "real", "rational", "check"}),
    "solveset": frozenset({"domain"}),
    "dsolve": frozenset({"ics"}),
    "nsolve": frozenset({"maxsteps", "tol", "verify", "dict"}),
    "series": frozenset({"n", "x0"}),
    ".series": frozenset({"n", "x0"}),
    "integrate": frozenset({"meijerg", "risch", "heurisch", "manual"}),
    ".subs": frozenset({"simultaneous"}),
    "factorint": frozenset({"limit", "multiple", "visual"}),
    "factorrat": frozenset({"limit", "multiple", "visual"}),
}
_OPTION_WORDS = {
    **dict.fromkeys(
        ((f, "dir") for f in ("limit", "Limit", ".limit", "series", ".series")),
        frozenset({"+", "-", "+-"}),
    ),
    ("groebner", "order"): frozenset({"lex", "grlex", "grevlex"}),
    ("dsolve", "hint"): frozenset({"default", "separable", "1st_linear"}),
    ("nsolve", "solver"): frozenset({"bisect", "secant", "newton"}),
    (".det", "method"): frozenset({"bareiss", "berkowitz", "lu"}),
    (".inv", "method"): frozenset({"GE", "LU", "ADJ", "CH", "LDL", "QR"}),
}
_WORD_OPTIONS = frozenset(option for _, option in _OPTION_WORDS)
_WORD_RE = re.compile(r"^[A-Za-z0-9+\-][A-Za-z0-9_+\-]{0,39}$")

# Optional positional arguments that select diagnostics, callbacks, backends
# or private implementation details must be closed along with their keywords.
_POSITIONAL_LIMITS = {
    "factorint": 2,
    "factorrat": 2,
    "primefactors": 2,
    "jn_zeros": 2,
    ".evalf": 2,
    ".n": 2,
    "collect": 2,
    ".collect": 2,
    "fu": 1,
    "simplify": 2,
    ".simplify": 2,
    "powsimp": 1,
    ".powsimp": 1,
    "sqrt_mod_iter": 2,
    "ask": 2,
    "RootSum": 1,
}


_WRITTEN = (
    "Symbol", "Dummy", "Wild", "symbols", "MatrixSymbol", "Function", "Integer",
    "Float", "Rational",
)  # fmt: skip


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
