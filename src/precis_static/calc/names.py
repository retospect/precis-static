"""Names, methods and options allowed or refused by the calculator."""

from __future__ import annotations

import builtins
import re

import sympy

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
