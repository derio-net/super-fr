```
packages/fr/src/fr/
├── ci_env.py                + CI_ENV_VARS, _truthy, in_ci  (leaf, stdlib only; R9)
├── artifacts/trigger.py     ~ re-exports CI_ENV_VARS, in_ci, _truthy/_FALSY from fr.ci_env
├── git.py                   + _ci_default_branch(root)  CI only →
│                                (CI_DEFAULT_BRANCH, CI_PROJECT_DIR) then
│                                (event repository.default_branch, GITHUB_WORKSPACE), read lazily;
│                                dir must be root's toplevel; no leading '-';
│                                check-ref-format --branch prints back exactly the name
│                            ~ remote_default_ref: one memoised CI-name lookup per question
│                            ~ _default_ref_of: <remote>/HEAD → CI name → main|master|trunk|develop
│                            ~ _through_cache: watched += CI name (R7)
└── acceptance/
    ├── scaffold.py          ~ WORKFLOW_TEMPLATE_GITEA: − Build report, − Upload report artifact,
    │                          header + module comment; ACTION_PINS − (upload-artifact, gitea-actions);
    │                          _FR_STEP += "fr acceptance check" (R10)
    └── amend.py             ~ no-default-ref refusal names CI_DEFAULT_BRANCH / the event (R8)
tests/
├── conftest.py              ~ scrub CI_DEFAULT_BRANCH, CI_PROJECT_DIR, GITHUB_EVENT_PATH, GITHUB_WORKSPACE
├── fixtures/acceptance_scaffold/gitea-actions{,.published}.golden   ~ no build/upload step
└── unit/                    + test_git_ci_default_branch.py, test_ci_env.py
                             ~ scaffold pins / init / refresh-ci / stale-base / git_cache tests
docs/  docs-currency.md (the base's three sources), fr-acceptance.md, acceptance-matrix.md (stamps)
.changes/feat-batch-gitea-ci.yaml  (patch)
```
