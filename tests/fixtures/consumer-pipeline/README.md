Consumer acceptance pipelines as fr scaffolded them before the pin (spec
2026-12-02-consumer-ci-pin R4), copied from the templates in git history with every
`@@…@@` placeholder emptied:

- `*-2026-shallow.yml`: `git show 6981145dc^:packages/fr/src/fr/acceptance/scaffold.py`
  (no `fetch-depth: 0`, no `GIT_DEPTH: "0"`, install from `@main`).
- `github-2026-main.yml`: `git show 66e02916d^:…` (full history, install from `@main`).
