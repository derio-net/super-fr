```diff
+ scripts/check-fr-history.py     # offline JSON proposal or read-only GitHub history audit
+ tests/unit/test_fr_history.py   # API evidence and two-clone quiet pushes against protected Git refs
+ docs/fr-writer-trust.md         # operator rollout, rollback and proposed reviewed-fragment pin
```

No change to the push path or S4. The audit checks history protection, not approval of file contents.
