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
# Public names are opt-in. Upgrading SymPy cannot publish another entry point.
# fmt: off
_MATH_NAMES = frozenset({
    # sympy.algebras
    "Quaternion",
    # sympy.assumptions
    "ask", "refine",
    # sympy.calculus
    "AccumBounds", "apply_finite_diff", "differentiate_finite", "euler_equations",
    "finite_diff_weights", "is_convex", "is_decreasing", "is_increasing",
    "is_monotonic", "is_strictly_decreasing", "is_strictly_increasing", "maximum",
    "minimum", "not_empty_in", "periodicity", "singularities", "stationary_points",
    # sympy.concrete
    "Product", "Sum", "product", "summation",
    # sympy.core
    "Add", "Catalan", "Derivative", "Dict", "E", "Eq", "Equality", "EulerGamma",
    "Float", "Ge", "GoldenRatio", "GreaterThan", "Gt", "I", "Integer", "Lambda", "Le",
    "LessThan", "Lt", "Mod", "Mul", "N", "Ne", "Number", "Pow", "Rational",
    "RealNumber", "Rel", "StrictGreaterThan", "StrictLessThan", "Subs",
    "TribonacciConstant", "Tuple", "Unequality", "UnevaluatedExpr", "count_ops", "diff",
    "expand", "expand_complex", "expand_func", "expand_log", "expand_mul",
    "expand_multinomial", "expand_power_base", "expand_power_exp", "expand_trig",
    "factor_nc", "factor_terms", "gcd_terms", "igcd", "ilcm", "integer_log",
    "integer_nthroot", "mod_inverse", "nan", "nfloat", "num_digits", "oo", "pi", "prod",
    "trailing", "zoo",
    # sympy.discrete
    "convolution", "covering_product", "fft", "fwht", "ifft", "ifwht",
    "intersecting_product", "intt", "inverse_mobius_transform", "mobius_transform",
    "ntt",
    # sympy.functions
    "Abs", "Chi", "Ci", "DiracDelta", "E1", "Ei", "Eijk", "FallingFactorial",
    "Heaviside", "Id", "KroneckerDelta", "LambertW", "LeviCivita", "Li", "Max", "Min",
    "Piecewise", "Rem", "RisingFactorial", "Shi", "Si", "SingularityFunction", "Ynm",
    "Ynm_c", "Znm", "acos", "acosh", "acot", "acoth", "acsc", "acsch", "adjoint",
    "airyai", "airyaiprime", "airybi", "airybiprime", "andre", "appellf1", "arg",
    "asec", "asech", "asin", "asinh", "assoc_laguerre", "assoc_legendre", "atan",
    "atan2", "atanh", "bell", "bernoulli", "besseli", "besselj", "besselk", "bessely",
    "beta", "betainc", "betainc_regularized", "binomial", "bspline_basis",
    "bspline_basis_set", "carmichael", "catalan", "cbrt", "ceiling", "chebyshevt",
    "chebyshevt_root", "chebyshevu", "chebyshevu_root", "conjugate", "cos", "cosh",
    "cot", "coth", "csc", "csch", "digamma", "dirichlet_eta", "divisor_sigma",
    "elliptic_e", "elliptic_f", "elliptic_k", "elliptic_pi", "erf", "erf2", "erf2inv",
    "erfc", "erfcinv", "erfi", "erfinv", "euler", "exp", "exp_polar", "expint",
    "factorial", "factorial2", "ff", "fibonacci", "floor", "frac", "fresnelc",
    "fresnels", "gamma", "gegenbauer", "genocchi", "hankel1", "hankel2", "harmonic",
    "hermite", "hermite_prob", "hn1", "hn2", "hyper", "im", "interpolating_spline",
    "jacobi", "jacobi_normalized", "jacobi_symbol", "jn", "jn_zeros",
    "kronecker_symbol", "laguerre", "legendre", "legendre_symbol", "lerchphi", "li",
    "ln", "log", "loggamma", "lowergamma", "lucas", "marcumq", "mathieuc",
    "mathieucprime", "mathieus", "mathieusprime", "meijerg", "mobius", "motzkin",
    "multigamma", "partition", "periodic_argument", "piecewise_exclusive",
    "piecewise_fold", "polar_lift", "polarify", "polygamma", "polylog", "primenu",
    "primeomega", "primepi", "principal_branch", "re", "real_root", "reduced_totient",
    "rf", "riemann_xi", "root", "sec", "sech", "sign", "sin", "sinc", "sinh", "sqrt",
    "stieltjes", "subfactorial", "tan", "tanh", "totient", "transpose", "tribonacci",
    "trigamma", "unbranched_argument", "unpolarify", "uppergamma", "yn", "zeta",
    # sympy.geometry
    "Circle", "Curve", "Ellipse", "Line", "Line2D", "Line3D", "Parabola", "Plane",
    "Point", "Point2D", "Point3D", "Polygon", "Ray", "Ray2D", "Ray3D", "RegularPolygon",
    "Segment", "Segment2D", "Segment3D", "Triangle", "are_similar", "centroid",
    "closest_points", "convex_hull", "deg", "farthest_points", "idiff", "intersection",
    "rad",
    # sympy.integrals
    "CosineTransform", "FourierTransform", "HankelTransform", "Integral",
    "InverseCosineTransform", "InverseFourierTransform", "InverseHankelTransform",
    "InverseLaplaceTransform", "InverseMellinTransform", "InverseSineTransform",
    "LaplaceTransform", "MellinTransform", "SineTransform", "cosine_transform",
    "fourier_transform", "hankel_transform", "integrate", "inverse_cosine_transform",
    "inverse_fourier_transform", "inverse_hankel_transform",
    "inverse_laplace_transform", "inverse_mellin_transform", "inverse_sine_transform",
    "laplace_correspondence", "laplace_initial_conds", "laplace_transform",
    "line_integrate", "mellin_transform", "sine_transform", "singularityintegrate",
    # sympy.logic
    "And", "Equivalent", "ITE", "Implies", "Nand", "Nor", "Not", "Or", "POSform",
    "SOPform", "Xor", "bool_map", "false", "simplify_logic", "to_cnf", "to_dnf",
    "to_nnf", "true",
    # sympy.matrices
    "Adjoint", "BlockDiagMatrix", "BlockMatrix", "Determinant", "DiagMatrix",
    "DiagonalMatrix", "DiagonalOf", "DotProduct", "GramSchmidt", "HadamardPower",
    "HadamardProduct", "Identity", "ImmutableDenseMatrix", "ImmutableMatrix",
    "ImmutableSparseMatrix", "Inverse", "KroneckerProduct", "MatAdd", "MatMul",
    "MatPow", "Matrix", "MatrixPermute", "MatrixSlice", "MutableDenseMatrix",
    "MutableMatrix", "MutableSparseMatrix", "OneMatrix", "Permanent",
    "PermutationMatrix", "SparseMatrix", "Trace", "Transpose", "ZeroMatrix", "banded",
    "block_collapse", "blockcut", "casoratian", "det", "diag", "diagonalize_vector",
    "eye", "hadamard_product", "hessian", "jordan_cell", "kronecker_product",
    "matrix_multiply_elementwise", "ones", "per", "rot_axis1", "rot_axis2", "rot_axis3",
    "rot_ccw_axis1", "rot_ccw_axis2", "rot_ccw_axis3", "rot_givens", "trace",
    "wronskian", "zeros",
    # sympy.ntheory
    "abundance", "binomial_coefficients", "binomial_coefficients_list", "composite",
    "compositepi", "continued_fraction", "continued_fraction_convergents",
    "continued_fraction_iterator", "continued_fraction_periodic",
    "continued_fraction_reduce", "discrete_log", "divisor_count", "divisors",
    "egyptian_fraction", "factorint", "factorrat", "is_abundant", "is_amicable",
    "is_carmichael", "is_deficient", "is_mersenne_prime", "is_nthpow_residue",
    "is_perfect", "is_primitive_root", "is_quad_residue", "isprime",
    "mersenne_prime_exponent", "multinomial_coefficients", "multiplicity", "n_order",
    "nextprime", "nthroot_mod", "perfect_power", "prevprime", "prime", "primefactors",
    "primerange", "primitive_root", "primorial", "proper_divisor_count",
    "proper_divisors", "quadratic_congruence", "quadratic_residues", "sqrt_mod",
    "sqrt_mod_iter",
    # sympy.polys
    "CRootOf", "ComplexRootOf", "GroebnerBasis", "LC", "LM", "LT", "Poly", "PurePoly",
    "RootOf", "RootSum", "all_roots", "apart", "apart_list", "assemble_partfrac_list",
    "cancel", "chebyshevt_poly", "chebyshevu_poly", "cofactors", "compose", "content",
    "count_roots", "cyclotomic_poly", "decompose", "degree", "degree_list",
    "discriminant", "div", "exquo", "factor", "factor_list", "field_isomorphism", "gcd",
    "gcd_list", "gcdex", "gff", "gff_list", "groebner", "ground_roots", "half_gcdex",
    "hermite_poly", "hermite_prob_poly", "horner", "interpolate", "intervals", "invert",
    "is_zero_dimensional", "itermonomials", "jacobi_poly", "laguerre_poly", "lcm",
    "lcm_list", "legendre_poly", "minimal_polynomial", "minpoly", "monic", "nroots",
    "nth_power_roots_poly", "pdiv", "pexquo", "poly", "pquo", "prem", "primitive",
    "primitive_element", "quo", "rational_interpolate", "real_roots", "reduced",
    "refine_root", "rem", "resultant", "rootof", "roots", "sqf", "sqf_list", "sqf_norm",
    "sqf_part", "sturm", "subresultants", "swinnerton_dyer_poly", "symmetric_poly",
    "symmetrize", "terms_gcd", "together", "total_degree", "trunc", "viete",
    # sympy.series
    "EmptySequence", "Limit", "O", "Order", "SeqAdd", "SeqFormula", "SeqMul", "SeqPer",
    "approximants", "difference_delta", "fourier_series", "fps", "gruntz", "limit",
    "limit_seq", "residue", "sequence", "series",
    # sympy.sets
    "Complement", "ComplexRegion", "Complexes", "ConditionSet", "Contains",
    "DisjointUnion", "EmptySet", "FiniteSet", "ImageSet", "Integers", "Intersection",
    "Interval", "Naturals", "Naturals0", "OmegaPower", "Ordinal", "PowerSet",
    "ProductSet", "Range", "Rationals", "Reals", "SymmetricDifference", "Union",
    "UniversalSet", "imageset", "ord0",
    # sympy.simplify
    "besselsimp", "collect", "collect_const", "combsimp", "denom", "exptrigsimp",
    "fraction", "fu", "gammasimp", "hyperexpand", "hypersimilar", "hypersimp",
    "kroneckersimp", "logcombine", "nsimplify", "numer", "posify", "powdenest",
    "powsimp", "radsimp", "ratsimp", "ratsimpmodprime", "rcollect", "separatevars",
    "signsimp", "simplify", "sqrtdenest", "trigsimp",
    # sympy.solvers
    "checkodesol", "checkpdesol", "checksol", "decompogen", "det_quick", "diophantine",
    "dsolve", "factor_system", "homogeneous_order", "inv_quick", "linear_eq_to_matrix",
    "linsolve", "nonlinsolve", "nsolve", "ode_order", "pde_separate",
    "pde_separate_add", "pde_separate_mul", "pdsolve", "reduce_abs_inequalities",
    "reduce_abs_inequality", "reduce_inequalities", "rsolve", "rsolve_hyper",
    "rsolve_poly", "rsolve_ratio", "solve", "solve_linear", "solve_linear_system",
    "solve_linear_system_LU", "solve_poly_inequality", "solve_poly_system",
    "solve_rational_inequalities", "solve_triangulated", "solve_undetermined_coeffs",
    "solve_univariate_inequality", "solveset",
    # sympy.tensor
    "Array", "ImmutableDenseNDimArray", "ImmutableSparseNDimArray", "derive_by_array",
    "get_contraction_structure", "get_indices", "permutedims", "shape",
    "tensorcontraction", "tensordiagonal", "tensorproduct",
})
# fmt: on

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
