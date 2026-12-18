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

<!-- fr:journal kind=review scope=debug id=selector-review created=2026-12-18T20:35:48+00:00 -->
### selector-review · review · ScopeRecheck reviewed selector handling and raised interspersed option ordering

ScopeReview's initial report lacked a fenced block; its ordering finding was reproduced and fixed before redispatch. ScopeRecheck reviewed the two changed files through 8ccbb17cc6 and asked for the full parser on an interspersed prefix. The wave coordinator also found that a flag supplied by an argument file escaped detection.

<!-- fr:journal kind=finding scope=debug id=selector-order created=2026-12-18T20:35:48+00:00 state=open review_scope=in -->
### selector-order · finding [open] (reviewer: in scope) · Preserve selector order when pytest expands argument files

Matching raw tokens to selector strings reordered @nodes.txt --fr-scope B. The coordinator also showed that --ignore B --fr-scope A B collected B before A.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-18T20:35:48+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Preserve selectors interspersed with options

Check the insertion position for A -q B --fr-scope C, including when the prefix is supplied by an argument file.

<!-- fr:journal kind=finding scope=debug id=scope-argument-file created=2026-12-18T20:35:48+00:00 state=open review_scope=in -->
### scope-argument-file · finding [open] (reviewer: in scope) · Recognize the scope option in pytest argument files

At 8ccbb17cc6, @scope.txt B treated the first selector as a base, while @scope.txt --fr-scope=HEAD B silently dropped it. Both cases failed before the fix.

<!-- fr:journal kind=finding scope=debug id=selector-order-resolved created=2026-12-18T20:35:48+00:00 state=fixed resolves=selector-order -->
### selector-order-resolved · finding [fixed] · resolves selector-order: Preserve selector order when pytest expands argument files

Use pytest’s parser to count preceding positionals, including @file expansion and excluding option values. Added exact-order regression cases for both forms in 91907b8374.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-18T20:35:48+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Preserve selectors interspersed with options

Both direct and @prefix.txt controls already passed with pytest 9.0.3. Use the full pytest parser for the prefix so trailing positionals cannot be silently ignored and pin both orders.

<!-- fr:journal kind=finding scope=debug id=scope-argument-file-resolved created=2026-12-18T20:35:48+00:00 state=fixed resolves=scope-argument-file -->
### scope-argument-file-resolved · finding [fixed] · resolves scope-argument-file: Recognize the scope option in pytest argument files

Use pytest’s own argparse expansion before identifying the option and checking for duplicates. Added both regression cases in b06220c69f.
