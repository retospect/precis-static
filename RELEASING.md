# Releasing precis-static

The current CI workflow checks the default suite and plugin discovery. Run the full calculator enumeration with `uv run pytest -o addopts= -q`. Run `uv run mcp-dispatch check package --base REV` against the real development base. Review skipped comparisons and store the JSON outside the checkout.

Before tagging, use the release worker to check the selected wheel at the verified revision. Read `uv run mcp-dispatch guide testing` and `uv run mcp-dispatch check release --help`. For an existing release the worker supplies the verified previous inventory in `MCP_DISPATCH_BASELINE` and its digest in `MCP_DISPATCH_BASELINE_SHA256`. Keep the evidence outside Git. Verify that the files to publish match the approved digests. The current publishing workflow rebuilds artifacts and does not perform that comparison.

The first migration from 0.1.2 needs special attention. Its package root lacks a literal `__all__`, so dispatch 1.0.0 skips the prior public API comparison and cannot certify a release. Resolve that comparison before tagging. Preserve the previous tag and its history. The `--initial-release` option applies only to a first release.

## Rule

1. Cut every release on a `release/<version>` branch; never tag `main` directly.
2. Set the release version on `release/<version>`.
3. Require green checks on the exact head of `release/<version>` before tagging.
4. Tag that green branch head (`v<version>`) to trigger publishing.
5. Merge `release/<version>` back to `main` with a real merge commit (`--no-ff`).

## Steps

1. **Cut the release branch** from `main` (`next` is a work branch, not a release branch):
   ```sh
   git checkout main
   git checkout -b release/<version>
   ```

2. **Set the version** on `release/<version>`:
   - Bump `version` in `pyproject.toml` and `__version__` in `src/precis_static/__init__.py`.
   - Refresh `uv.lock` (`uv lock`; `check.yml` runs `uv sync --locked`).
   - Add the `<version>` section to `CHANGELOG.md`.
   - Commit the version bump on `release/<version>` and push the branch:
     ```sh
     git push -u origin release/<version>
     ```

3. **Wait for green checks on the branch head**:
   - Confirm the `push` run of `.github/workflows/check.yml` (`Check`: `uv sync --locked`, ruff check/format, mypy, pytest, `mcp-dispatch check`, wheel build, and isolated built-wheel plugin/skill check) succeeded on `release/<version>`, and record its verified `headSha` (from the GitHub Actions run page or via `gh`):
     ```sh
     gh run list --workflow check.yml --branch release/<version> --event push --limit 1 --json headSha,status,conclusion,url
     ```
   - To run the exact same checks locally before pushing:
     ```bash
     uv sync --locked
     uv run ruff check .
     uv run ruff format --check .
     uv run mypy
     uv run pytest -v -rs
     uv run mcp-dispatch check
     rm -rf dist
     uv build
     said="$(uv run --isolated --no-project --with dist/*.whl mcp-dispatch check)"
     echo "${said}"
     grep -q '^ok: 5 packages, 8 published methods, 3 skills\.' <<< "${said}"
     ```

4. **Tag the verified SHA**:
   - From the `release/<version>` checkout, fetch the remote branch, verify that local `HEAD`, `origin/release/<version>`, and `SHA` (the `headSha` from the green `check.yml` push run) all match, and chain `git tag` and `git push` with `&&` so any mismatch aborts before tagging:
     ```sh
     SHA=<green-ci-head-sha>
     git fetch origin release/<version> \
       && HEAD_SHA="$(git rev-parse HEAD)" \
       && REMOTE_SHA="$(git rev-parse origin/release/<version>)" \
       && test "$HEAD_SHA" = "$REMOTE_SHA" \
       && test "$HEAD_SHA" = "$SHA" \
       && git tag -a v<version> -m "v<version>" "$SHA" \
       && git push origin v<version>
     ```
   - `.github/workflows/workflow.yml` re-runs `check.yml`, checks that the tag matches `pyproject.toml`, builds the wheel and sdist, and publishes to PyPI via trusted publishing (`pypi` environment).

5. **Merge back to `main` with a real merge commit**:
   ```sh
   git checkout main
   git merge --no-ff release/<version>
   git push origin main
   ```
