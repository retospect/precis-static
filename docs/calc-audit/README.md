# Calc interpreter audit

This is a historical record of the audit that began at `04ca83e`. Counts, timings and inventories describe that run. Use the [current development checks](../../README.md#development) for today's code.

The default suite passed 2,069 cases in 5.21 s. The separate API enumeration passed 35,586 cases in 9.09 s. SymPy's process-wide caches grow during ordinary arithmetic. A passing suite therefore leaves the literal state-isolation invariant open.

The starting point was `calc-split` at `04ca83e`. Python was 3.13.5. The repository selects Python 3.13 and the lock permits Python 3.12 or later. The installed libraries matched the lock at SymPy 1.14.0, mpmath 1.3.0 and Pint 0.26.2.

## Findings and regression tests

The numbers in the second column refer to the six invariants in the brief. Test names are in `tests/test_calc_guard.py`. Some checks present an inert value directly to the interpreter so the test can observe the boundary without invoking a real backend.

| Commit | Rule | Harmless input or observation | Change | Regression test |
|---|---:|---|---|---|
| d0c7df6 | 2 | `Symbol('a:3')`, or a function label ending in a newline | Check the complete identifier. Reserve decimal range notation for `symbols`. | `test_constructors_accept_only_plain_names_and_numeric_symbol_ranges` |
| d58764d | 1, 3, 4 | A synthetic new SymPy export became a calc name. The resolver also exposed domain and strategy objects. | Freeze the names. Remove 49 entries. | `test_new_sympy_exports_do_not_extend_calc`, `test_only_calculation_entry_points_are_exposed` |
| bc1be9c | 2, 5 | `Rational(4, 6, 1)` accepted a caller-supplied normalization factor. Float constructors accepted internal tuples. | Admit numeric arguments and public precision syntax. | `test_numeric_constructors_take_numbers_in_public_form` |
| bd74a08 | 1, 3, 4 | `factorint(12, verbose=True)`, a positional diagnostics switch, or `Symbol('t', auditflag=True)` | Check options and literal choices per operation. Restrict optional positional controls as well. | `test_only_mathematical_options_reach_the_library` |
| 9704a05 | 5 | `1 m / 0 to cm` escaped. Synthetic library exceptions exposed their diagnostic text or escaped during parsing and formatting. | Cover all three stages. Generic errors disclose their category. | `test_conversion_arithmetic_errors_are_refusals`, `test_internal_diagnostics_stay_out_of_refusals` |
| 47063f5 | 2, 5 | `[None]`, `x.is_integer` | Refuse missing values and indeterminate predicates. | `test_unknown_or_missing_values_are_refused` |
| d80073d | 2 | A SymPy tuple, finite set or matrix with a `Str("label")` entry passed the type check. | Check distinct expression nodes and matrix entries, including results of final symbolic evaluation. | `test_library_containers_cannot_carry_text` |
| 39213f7 | 6 | The separator matcher consumed both operands in `3 ft + 2 in TO cm`. Whitespace could be reconsidered at overlapping split points. | Match the separator word and slice the operands once. Make magnitude scanning unambiguous. | `test_separator_scans_only_the_keyword` |
| a369e6b | 5, 6 | `sin(30 {deg)` | Require matching braces and consume whitespace without retries. | `test_angle_markers_require_balanced_braces` |
| 43b4ae5 | 4 | `2 nanofurlong to m` added a definition and populated the shared registry. A failed conversion also retained the definition. | Load the definitions at module initialization and copy the registry for each conversion. | `test_conversion_keeps_registry_definitions_and_caches_local` |
| 1ce194d | 1, 2 | A callable mathematical `.lhs` property could be called as a method. Some `.inverse()` implementations returned function classes. | Check the descriptor and receiver before calling. Admit inverse methods on matrix expressions and quaternions. | `test_a_callable_mathematical_property_is_still_a_property`, `test_function_inverse_is_rejected_before_class_lookup` |
| 57a73d8 | 5 | `primerange(2, 7928)` omitted the 1,001st prime and reported a complete result. | Check one extra entry and refuse a truncated answer. | `test_large_iterator_is_not_reported_as_a_complete_answer` |
| aa99625 | 6 | Multiple factorial and repeating-decimal literals repeatedly copied accumulated tokens. | Record factorial operand boundaries and expand once. Apply SymPy's decimal transform to disjoint slices. | `test_shorthands_do_not_revisit_the_accumulated_expression` |
| d0614bd | 2 | `Matrix([1]).charpoly(x+y)` let the library manufacture a label from an expression. | Validate calculated symbol and undefined-function labels. Require a symbol for the optional characteristic-polynomial variable. | `test_library_generated_symbols_also_need_valid_labels`, `test_characteristic_polynomial_variable_must_itself_be_a_symbol`, `test_library_generated_undefined_functions_follow_the_same_name_rule` |
| c84bae8 | 1, 2 | `sin(x).has(sin)` used the angle adapter in a class-selector position. An injected local type could serve as a selector. | Resolve these selectors in the reviewed SymPy namespace. | `test_class_selectors_resolve_only_reviewed_sympy_names` |

## Coverage

| Default group | Cases |
|---|---:|
| Existing guard suite and ordinary mathematics | 1,078 |
| Added defect regressions in the guard suite | 99 |
| Accepted expressions, statements and operators | 51 |
| Other concrete AST leaves at the interpreter boundary | 105 |
| Python builtins and keywords as symbol labels | 191 |
| Fixed option tokens and denied external options | 51 |
| Notation, parser depth, long labels and angle equivalence | 14 |
| Internal text parser, precision, assumptions and concurrent calls | 9 |
| Existing calculator action tests | 81 |
| Remaining repository tests | 390 |
| **Total** | **2,069** |

A top-level Python-style mathematical lambda is transformed into SymPy `Lambda`. Native AST lambdas, comprehension nodes, statement nodes, conditional expressions, joined strings, splats and assignment expressions get no evaluation branch. `Slice` is interpreted only in a subscript. The statement tests exercise the public parser. The AST-leaf tests also cover nodes that expression mode cannot emit at the root.

Run the full matrix with `uv run pytest -m calc_enumeration`.

| Marked group | Cases |
|---|---:|
| Callable names and special constructors × argument slots × six inert operand kinds | 18,684 |
| Implemented method slots on the 21 receiver examples × six operand kinds | 14,550 |
| All 112 method and property names × 21 receiver examples, through the public evaluator | 2,352 |
| **Total** | **35,586** |

The six operand kinds are text, bytes, a class, a function, a module and a code object. The tests exercise positional and keyword spellings, two representative variadic positions, arbitrary keyword capture and calc's explicit options. The slot tests stop at dispatch. This checks rejection before invoking library code. Separate public tests check working mathematics, property access and typed constructor exceptions.

## Source inventory and decisions

The name inventory has 720 rows. These are the 714 baseline resolver entries, including 692 callable entries, plus the six additional constructor spellings interpreted directly by calc. The final resolver has 665 entries. Rows include the locked signature, implementation location, direct source observations and disposition. The method inventory has 1,020 distinct inherited or overriding declarations across 531 loaded classes after the ordinary-mathematics corpus. It includes class data such as a known boolean, properties, native descriptors and methods. A class inherits the row for its nearest declaring base. [Names](names.tsv) and [methods](methods.tsv).

The observations describe direct implementation code. A dash means the inspection identified no listed operation in that body. Python's dynamic dispatch, inherited constructors, nested helpers, native code and transitive library calls limit what direct source inspection establishes. Signatures also expose callback positions and other controls passed along to deeper implementations. The input and result checks apply independently of those annotations.

- `replace` and `applyfunc` remain unreachable. `xreplace`, `subs`, `evalf(subs=...)` and `diff` receive checked mathematical operands. The same recursive check applies to substitution keys, values and results.
- `atoms`, `has` and `rewrite` can interpret a bare reviewed SymPy type as a selector. General expression positions refuse class values. A SymPy `Lambda` is a mathematical function and can be applied.
- The five word-valued keys are `dir`, `hint`, `method`, `solver` and `order`. Each operation has a finite vocabulary. The tests cover all 33 operation/key/word combinations. Every other permitted keyword is listed with its operation in the inventories. The closed schema also covers the 18 previously denied backend, parser, code-generation and destination keys.
- Numbers and symbol labels have dedicated literal syntax. The ordinary expression path refuses text. A matrix symbol stores a checked label as SymPy metadata. SymPy also uses fixed internal labels for limit directions and the default characteristic-polynomial variable `lambda`. Calc uses two fixed angle markers.
- Pint 0.26.2 calls `build_eval_tree(...).evaluate(...)` in `facets/plain/registry.py`. Its token callback resolves numbers and unit names and the tree uses an operator table. The offset-unit fallback supplies the magnitude and unit separately. Angle marking emits a captured numeric literal multiplied by one of two fixed names inside parentheses.

## Open coverage

**Literal process-state isolation remains open.** In a fresh interpreter, evaluating `Symbol("auditcacheterm")+1` increased the aggregate entry count across SymPy's registered caches from 29 to 2,172. Clearing or restoring process-global caches can erase another caller's work. Successful and failed numeric evaluations preserved mpmath precision, global assumptions, the installed parser wrapper and the context flag in the serial tests. mpmath's `findroot` temporarily changes the shared context precision, so those tests cannot certify isolation from an unrelated numeric thread.

Six parser-observation cases kept their distinctive caller labels out of SymPy's text parser. `nsolve` still invokes SymPy's numeric code generator on mathematical expressions. The per-name source inspection and inert-operand matrix do not prove the provenance of every internally generated string, every possible call made by a backend, or the absence of I/O on every execution path. The 21 dynamic receivers cover representative value families. The static inventory includes more implementations. Parser tests cover depth failures and the repaired superlinear transforms. End-to-end linear time in Python's tokenizer, Unicode normalization and parser has no formal proof here.

## Resource costs

These are ten bounded workloads. The measurement is the warm median of eleven local public action calls after one warm-up. The last column counts characters in the rendered value. A shortest-input resource-exhaustion ranking was outside these measurements.

| Input | Median µs | Value characters |
|---|---:|---:|
| `fibonacci(100)` | 28 | 21 |
| `partition(80)` | 29 | 8 |
| `factorial(40)` | 32 | 48 |
| `divisors(360)` | 35 | 91 |
| `binomial(80,40)` | 35 | 24 |
| `2**1000` | 36 | 302 |
| `N(pi,60)` | 39 | 61 |
| `primerange(2,100)` | 48 | 96 |
| `eye(6).det()` | 90 | 1 |
| `expand((x+1)**8)` | 5,042 | 73 |

An input-length cap is cheap and bounds front-end work, but short expressions can still represent large calculations. A host-owned worker with CPU, memory and wall-clock limits can contain computation and isolate library state. Its costs include startup, imports, serialization and recycling. A process alarm is cheaper to install. It shares signal handling with the host, is restricted to the main thread on Unix and can be delayed inside native code. This branch adds no mathematical resource limit.

## Compatibility and answer text

All 120 pinned ordinary-mathematics cases pass. The strict interface loses the 49 named entries marked removed, alphabetic symbol ranges, free-form solver and method words, unlisted keyword spellings, some optional positional arguments, callable properties, methods on native Python collections and partial iterator results. Callers can still request the supported underlying mathematics using reviewed spellings. A conversion now pays for a registry copy, about 14 ms in one local measurement.

The public action strips outer whitespace. Ordinary answers echo the remaining query verbatim, including interior newlines, quoting and comments. For example, `2+3 # label` answers `2+3 # label = 5`. Conversions echo the trimmed source side and render the destination as an abbreviated converted quantity. Many refusals include the query with Python string-literal escaping. Generic backend failures give the exception category. The four whole rendered results `zoo`, `oo`, `-oo` and `nan` receive English display names. The same symbols inside a collection retain SymPy's spelling. The echo policy remains Reto's decision.
