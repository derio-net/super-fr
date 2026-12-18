<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-scope-test-path--batch-scope-test-path

<!-- fr:journal kind=hypothesis scope=debug id=scope-positional created=2026-12-18T20:19:19+00:00 -->
### scope-positional · hypothesis · The optional base consumes the first pytest selector

pytest_addoption uses nargs="?". A separate path or node id becomes the value forwarded to git merge-base by _fr_scope instead of a collection argument. A throwaway repository with a valid default remote and two collectable tests should distinguish this from a missing default or a filter failure.
