# Consumer CI pins the fr that wrote the repo

Spec: `docs/superpowers/specs/2026-12-02-consumer-ci-pin-design.md` (batch consumer-ci-pin, super-fr#1910).

## Shape

Two agentic phases.

1. **The kind** (hard). A new `consumer-pipeline` artifact kind over the three scaffold paths,
   with a content-read stamp (version 2 = every super-fr install line pinned in `PIN_RE` form
   and full history). Its 1 -> 2 migration pins `@main` lines and adds full history as a
   targeted text edit, and `fr acceptance check` reports a committed version-1 pipeline. This
   phase is the skeleton: its first task proves the kind registers and this repo owns none of
   it. It is tiered hard because it adds a migration the CLI-entry gate runs in every consumer
   repo.
2. **The pin follows the writer** (standard). `repin` moves older pins forward. `fr run start`
   calls it as the branch's first commit, and `fr acceptance repin` runs it on demand. This
   phase also adds the `fr push` hint for GitHub's workflow-permission refusal and the
   explainer.

## Notes for the implementer

- The suite and the scenarios run with `FR_SKIP_MIGRATION=1` (tests/conftest.py,
  tests/scenarios/_common.sh). Tests of the gate's interaction (R8) unset it on purpose.
- `fr.acceptance.pin.default_ls_remote` is stubbed in every test by an autouse fixture, so no
  test meets the network. A failure-path test replaces it again.
- `run_cmd.py` has a line budget: start's repin logic goes in `fr/run/repin.py`.
- Never hand-edit a version surface. The change fragment is
  `.changes/feat-batch-consumer-ci-pin.yaml`.
