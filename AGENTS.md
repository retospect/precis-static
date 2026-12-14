# AGENTS.md: precis-static

This package ships five read-only plugins for mcp-dispatch. Start with `uv run mcp-dispatch guide package` after syncing the lock. Read `uv run mcp-dispatch guide spec` when planning a change, `uv run mcp-dispatch guide plugin` before editing a plugin and `uv run mcp-dispatch guide host` when reviewing a caller.

## Set up, test

Read requirements and the project version from `pyproject.toml` and resolved versions from `uv.lock`. Keep version numbers out of prose.

```
uv sync --locked
uv run pytest
uv run pytest -o addopts= -q
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run mcp-dispatch check
uv run mcp-dispatch check --group reticula.plugins
```

Default pytest omits the calculator enumeration. Clearing `addopts` includes it. Both plugin checks must print `ok`. Read `uv run mcp-dispatch guide testing` for the standard and test helpers. Keep scenarios and their fixture together in `tests/test_workflows.py`. Assert that every row returned by `check_scenarios` passed. A failed case can return normally.

Run `uv run mcp-dispatch check package --base REV` with the actual comparison revision. Look up a diagnostic with `uv run mcp-dispatch guide rule RULE_ID`. Keep the JSON outside this checkout. Commit declarations, tests and intentional fixtures. Do not commit generated catalogues, inventories or reports. See [RELEASING.md](RELEASING.md) for wheel and release checks.

## Layout

```
src/precis_static/
  __init__.py       public refusal types and package version
  py.typed          package marker for type checkers
  _refuse.py        BadInput and Unavailable as DispatchError
  calc/__init__.py  Calc: calc/eval and package imports
  calc/_evaluate.py  evaluate() and result text
  calc/_math_names.py  reviewed SymPy names available to expressions
  calc/_notation.py  decimal and factorial notation
  calc/interpreter.py  parse(), run(), and the rule that every value is mathematics
  calc/names.py      names, methods and options the interpreter and guard recognize
  calc/guard.py      the context flag and SymPy parser wrapper
  calc/units.py      Pint conversions and recognition of unit expressions
  calc/angles.py     angle units, trig wrappers and number formatting
  calc/_hints.py     the follow-up call template for refusals
  time/__init__.py  Time: time/at, time/window and package imports
  time/instant.py   parse_instant() and relative date arithmetic
  time/window.py    TimeWindow, is_window(), and resolve_window()
  time/zones.py     zone lookup, server-zone discovery, and zone labels
  time/render.py    timestamp, relative-time, and window formatting
  time/_hints.py    follow-up calls for refusals
  random/__init__.py  Random: random/slug
  chem/__init__.py  Chem: chem/mol, chem/rxn. canonical(), parse_reaction()
  words/__init__.py  Words: words/of, words/read and package imports
  words/spoken.py   to_words(), to_number(): a key's last bits as words and back
  words/lists.py    the three lists of 128 words; a word's place is its seven bits
  calc/skills/calculate-and-convert.md
  chem/skills/compare-molecules.md
  time/skills/read-a-time.md
tests/
  test_standard.py   static checks without a nested test run
  test_workflows.py  installed scenarios and host fixture
  test_assistant.py  public inventory, guide ranking, examples and hints
```

## Rules

- **Keep application state in the host.** Tools can use packaged data, the clock, the local zone and randomness. Database access, external services, credentials and persistent user data belong to the host.
- **One plugin per sub-package**, listed under both entry point groups in `pyproject.toml` (`mcp_dispatch.plugins`, `reticula.plugins`). An action ignores `call`: it is the host's, and these tools must work on any host.
- **A heavy or optional library is imported inside the function** and its absence is answered with `Unavailable`, so that a host starts without it (`chem`).
- **A refusal names the call to send**: `BadInput(message, next='get {"path": ..., ...}')`. The hint is a call as it is sent, and a test resolves every one.
- **calc never gives an expression to `eval`.** It walks the syntax tree (`_Run`) and holds every value to be mathematics (`_data`). A method, a name or an option word is added to its lists only when it is mathematics and leads to no string, no class and no Python object. A way to run Python or to reach text is a defect; add its test to `tests/test_calc_guard.py` first. A test forbids `eval`, `exec` and `compile` throughout the package.
- **Treat text as part of the interface.** Update signatures, docstrings, skills, refusal hints and README examples together. Check the host translators and saved calls before renaming a path or argument.
- Ruff uses 88 columns. Mypy checks `src` and `tests` with the test overrides in `pyproject.toml`.
- Do not push or tag unless asked.

## Known and open

- calc does not bound time or memory.
- The full interactive assistant trial remains open.
- `time` reads the server's zone once, when the plugin is made.
- The lists of `words` are a contract: an edit renames keys on every host that shows the names, and a test pins their hash. Reticula and precis-mcp still carry their own copies of the lists; Reticula's word handles read them another way (the top seven of an address's last 28 bits first), so a note's words there are not its words here.
- The reaction classifier and the composition estimates of precis-mcp would fit here and were not moved (README, "What stayed").
