# Changelog

## 0.2.0 (14 Dec 2026)

- Group the optional calculator audit by operation. Check why unsupported argument slots and unavailable methods are refused.
- Update the dispatch dependency. Keep the eight read-only actions, their arguments, three skill names and both plugin registration groups. Dispatch now includes item decisions in refusal and batch output.
- Add package checks and installed workflow scenarios. Separate the calculator's mathematical names from its interpreter and simplify date parsing and window resolution.

## 0.1.2 (4 Dec 2026)

- **calc says how it writes a function that was sent as an operator.** `7 mod 3`, `5 choose 2` and `2 pow 10` were refused with "could not parse expression" and `2+3*4` as the call to send. For `mod`, `choose`, `ncr` and `pow` between two values the refusal now reads "calc has no operator 'mod': write Mod(a, b), or a % b." and the call to send is that function's example. No other answer or refusal changes.

## 0.1.1 (4 Dec 2026)

- **calc says how it writes a function it has under another name.** `round(x, 3)`, `mod(a, b)`, `ceil(x)` and about twenty more names from Python and pocket calculators (`int`, `float`, `pow`, `log10`, `arcsin`, `choose`, `mean`, ...) were refused with a list of sympy's functions and `solve(Eq(x+1, 3), x)` as the call to send. The refusal now reads "In calc that is N(x, digits), a decimal with that many significant digits." and its call shows that spelling. None of the names is accepted; any other unknown function is refused as before. Found in a trial of precis-mcp, where an assistant sent `round` and `mod`.
- The guide `calculate-and-convert` names the three most likely ones under "When it refuses".

## 0.1.0 (3 Dec 2026)

The first release meant for PyPI. Pre-alpha: the plugins and their texts may change with any release.

- **mcp-dispatch 0.3.** The requirement is `mcp-dispatch>=0.3.0,<0.4`; a host on 0.2 does not get this release. No plugin's code changed for it.
- **Nothing is generated.** A host reads the skills from their files; the `skills/index.json` files of `calc`, `chem` and `time` are gone, and so is `mcp-dispatch update` from the README.
- **Published from a tag.** `.github/workflows/workflow.yml` runs the checks of `check.yml` on the tagged commit, builds the wheel and the sdist, refuses a tag that is not the version, and publishes through PyPI's trusted publishing in the environment `pypi`. The checks include `mcp-dispatch check` against the built wheel outside the project.
- **The zones of `time` do not depend on the host.** `tzdata` is a dependency, and `zoneinfo` falls back to it for a name the system's database lacks. Found by the first run of the checks on Linux, where the system database had no `CET`.
- Five plugins, as on the branch `next` before: `calc`, `time`, `random`, `chem` (rdkit is the extra `chem`), `words`.
