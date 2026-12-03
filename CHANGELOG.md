# Changelog

## 0.1.0.dev1 (not released)

The first release meant for PyPI. Pre-alpha: the plugins and their texts may change with any release.

- **mcp-dispatch 0.3.** The requirement is `mcp-dispatch>=0.3.0.dev1,<0.4`; a host on 0.2 does not get this release. No plugin's code changed for it.
- **Nothing is generated.** A host reads the skills from their files; the `skills/index.json` files of `calc`, `chem` and `time` are gone, and so is `mcp-dispatch update` from the README.
- **Published from a tag.** `.github/workflows/workflow.yml` runs the checks of `check.yml` on the tagged commit, builds the wheel and the sdist, refuses a tag that is not the version, and publishes through PyPI's trusted publishing in the environment `pypi`. The checks include `mcp-dispatch check` against the built wheel outside the project.
- **The zones of `time` do not depend on the host.** `tzdata` is a dependency, and `zoneinfo` falls back to it for a name the system's database lacks. Found by the first run of the checks on Linux, where the system database had no `CET`.
- Five plugins, as on the branch `next` before: `calc`, `time`, `random`, `chem` (rdkit is the extra `chem`), `words`.
