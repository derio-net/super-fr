<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-scope-test-path--batch-scope-test-path

<!-- fr:journal kind=hypothesis scope=debug id=scope-positional created=2026-12-18T20:19:19+00:00 -->
### scope-positional · hypothesis · The optional base consumes the first pytest selector

pytest_addoption uses nargs="?". A separate path or node id becomes the value forwarded to git merge-base by _fr_scope instead of a collection argument. A throwaway repository with a valid default remote and two collectable tests should distinguish this from a missing default or a filter failure.

<!-- fr:journal kind=repro scope=debug id=red created=2026-12-18T20:21:29+00:00 -->
### red · repro · Following file and node reach git; a colliding branch widens collection

uv run pytest --fr-ended -q --no-cov tests/unit/test_fr_scope.py -k "scope_keeps_explicit_selectors or scope_ref_and_path_collision" — 4 failed, 3 passed. git merge-base got tests/unit/test_pair.py and tests/unit/test_pair.py::test_b. A branch named like the file silently collected an unrelated smoke test too.

<!-- fr:journal kind=root-cause scope=debug id=optional-value created=2026-12-18T20:21:43+00:00 -->
### optional-value · root-cause · argparse consumes the selector before pytest chooses its collection roots

nargs="?" assigns the next bare token to --fr-scope. pytest defaults to testpaths when no positional remains, and _fr_scope passes that token to git as a revision. The reverse order and explicit origin/main passed as controls.

<!-- fr:journal kind=finding scope=debug id=pytest-selector created=2026-12-18T20:25:27+00:00 state=fixed review_scope=in -->
### pytest-selector · finding [fixed] (reviewer: in scope) · Keep pytest file and node selectors distinct from the optional scope base

`pytest --fr-scope FILE[::NODE]` used to pass the selector to `git merge-base`. It now limits the default fast tier just like `pytest FILE[::NODE] --fr-scope`. Workers recover the same explicit selectors before collection, replacing implicit testpaths. `--fr-scope origin/main FILE` and `--fr-scope=HEAD FILE` keep their explicit bases. When a path is also a revision, use `--fr-scope=REF` for the base or `--fr-scope -- FILE` for the selector.

Regression tests landed first: four red cases, including unintended wider collection on a name collision. All 92 tests in `tests/unit/test_fr_scope.py` now pass, including two-worker node selection. Ruff passed for both changed files.
