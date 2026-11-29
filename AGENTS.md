# AGENTS.md: precis-static

Stateless tools as plugins of mcp-dispatch: `calc`, `time`, `random`, `chem`, `words`. Before you write or change a plugin, read `uv run mcp-dispatch guide`; before you finish, `uv run mcp-dispatch check` must print ok.

## Set up, test

```
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run mcp-dispatch check
```

## Layout

```
src/precis_static/
  _refuse.py        BadInput(message, next), Unavailable: refusals as DispatchError; two number formats
  calc/__init__.py  Calc: calc/eval and package imports
  calc/_evaluate.py  evaluate() and result text
  calc/interpreter.py  parse(), run(), and the rule that every value is mathematics
  calc/names.py      names, methods and options the interpreter and guard recognize
  calc/guard.py      the context flag and SymPy parser wrapper
  calc/units.py      Pint conversions and recognition of unit expressions
  calc/angles.py     explicit angle units and trig wrappers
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
  <plugin>/skills/  the how-to guides of a plugin and their generated index.json
tests/
```

## Rules

- **What belongs here**: a tool whose answer depends on its arguments alone and that needs a library and nothing else. No database, no network, no key, no file, no state between calls. A tool that needs one of these stays with its host.
- **One plugin per sub-package**, listed under both entry point groups in `pyproject.toml` (`mcp_dispatch.plugins`, `reticula.plugins`). An action ignores `call`: it is the host's, and these tools must work on any host.
- **A heavy or optional library is imported inside the function** and its absence is answered with `Unavailable`, so that a host starts without it (`chem`).
- **A refusal names the call to send**: `BadInput(message, next='get {"path": ..., ...}')`. The hint is a call as it is sent, and a test resolves every one.
- **calc never gives an expression to `eval`.** It walks the syntax tree (`_Run`) and holds every value to be mathematics (`_data`). A method, a name or an option word is added to its lists only when it is mathematics and leads to no string, no class and no Python object. A way to run Python or to reach text is a defect; add its test to `tests/test_calc_guard.py` first. A test forbids `eval`, `exec` and `compile` throughout the package.
- **Texts are the interface**: docstrings, skills and refusals are read by an assistant that acts on them. None has been tried with assistants here; the words of calc's and time's refusals were carried over from precis-mcp, where they were shaped by its call log.
- Code style: ruff (line length 88), mypy strict on `src`.
- Do not push or tag unless asked.

## Known and open

- calc does not bound time or memory.
- The guides have not been through a trial.
- `time` reads the server's zone once, when the plugin is made.
- The lists of `words` are a contract: an edit renames keys on every host that shows the names, and a test pins their hash. Reticula and precis-mcp still carry their own copies of the lists; Reticula's word handles read them another way (the top seven of an address's last 28 bits first), so a note's words there are not its words here.
- The reaction classifier and the composition estimates of precis-mcp would fit here and were not moved (README, "What stayed").
