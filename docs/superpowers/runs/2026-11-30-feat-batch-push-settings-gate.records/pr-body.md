<!-- rendered by fr for run 2026-11-30-feat-batch-push-settings-gate; edit above this line only -->

## Findings

- `s-r1-1` (spec) — R7's per-site posture can't describe push_product_branch, which three kinds of caller share — **fixed**
- `s-r1-2` (spec) — fr placement migrate-branch pushes product branches outside a run and the spec never names it — **fixed**
- `s-r1-3` (spec) — fr tester gate pushes the ops branch and opens the housekeeping PR, but R6/R8 name only fr ops gate — **fixed**
- `s-r1-4` (spec) — The ops gate pushes once per stage from stage 3 on; R6 and §E don't say when the question is asked — **fixed**
- `s-r1-5` (spec) — The configuration-change PR already reads git.pr through require_approval, but the spec calls it exempt and says only two writers read the settings — **fixed**
- `s-r1-6` (spec) — The exemption reason for the queue and close-out sites is false, so stealth can still land on its target unattended (d0) — **fixed**
- `s-r1-7` (spec) — R8's docs target doesn't exist; the pages that describe git.push/git.pr are not named — **fixed**
- `s-r1-8` (spec) — Background says 'Five other writers' but its table lists four — **fixed**
- `s-r1-9` (spec) — R8 has no acceptance row and no Verification line — **fixed**
- `s-r1-10` (spec) — Citation slips: move.py:885/:1335 call _push_branch, not _push_product; require_approval is at push_cmd.py:238 and pr_cmd.py:164 — **fixed**
- `p1-resumed-move-reads-quiet-settings` (plan, phase 1) — a repo-to-quiet move refused under git.push: ask resumes without asking: the re-run reads quiet's settings — **fixed**
- `p1-r1` (plan, phase 1) — A resumed repo-to-quiet move rebuilds its gate from post-switch quiet settings, so a declined ask stops asking — **fixed**
- `p1-r2` (plan, phase 1) — migrate-branch asked about a product-branch push when only quiet's fr was pending — **fixed**
- `p1-r3` (plan, phase 1) — The move passed no may=, so the one question named only the first of several asking pushes — **fixed**
- `p1-r4` (plan, phase 1) — The scenario's resume step flipped to auto, so it proved nothing about ask surviving a re-run — **fixed**
- `p2-r1` (plan, phase 2) — ops gate refusal says nothing was pushed or opened even when a git.pr-only decline follows the ops-branch pushes — **fixed**
- `p2-r2` (plan, phase 2) — closeout asks before it knows a push will happen — **refuted**
- `p2-r3` (plan, phase 3) — help text and explainers say the driver holds a repo under ask before the driver code does — **refuted**
- `p3-r1` (plan, phase 3) — The tripwire never checks that a posture is true — **fixed**
- `p3-r2` (plan, phase 3) — The driver's first per-pass settings read preceded the fetch, so a flip to ask landed one pass late — **fixed**
- `p3-r3` (plan, phase 3) — Registry silent that Gate.publish/finish push the artifact branch ungated under quiet/stealth — **fixed**
- `p3-r4` (plan, phase 3) — QUEUE_LEASED_PUSH_CALLERS duplicated the registry — **fixed**
- `p3-r5` (plan, phase 3) — Help and docs said the driver pushes nothing; git.push help said configuration changes ask under it — **fixed**
- `p3-r6` (plan, phase 3) — No test for the per-batch close-out hold or the foreground batch merge end to end — **fixed**
- `p3-r7` (plan, phase 3) — fr settings check's driven-triage conflict keys only on git.push, silent for git.pr: ask alone — **fixed**
- `l-docs-accuracy-r1` (plan) — Pages said the ops/tester gate asks before its first push; under git.pr ask alone it asks at the PR, after the pushes — **fixed**
- `l-docs-accuracy-r2` (plan) — fr-debugging.md said all seven commands refuse with no terminal; debt archive-pr skips and exits 0 — **fixed**
- `l-docs-accuracy-r3` (plan) — git.pr help listed placement move and migrate-branch, which open no PR — **fixed**
- `l-docs-accuracy-r4` (plan) — fr settings check flagged only git.push ask with driven triage, though the driver holds under git.pr ask too — **fixed**
- `l-security-r1` (plan) — A resumed placement move trusted the git modes and from saved in the untracked move state file — **fixed**
- `l-tests-r1` (plan) — The posture tripwire passed a write-before-approve, a conditional approval and an attribute-only reference — **fixed**
- `l-tests-r2` (plan) — Command tests' settings fakes ignored the path they were given — **fixed**
- `l-tests-r3` (plan) — No test that an unreadable settings file refuses each typed command with nothing written — **fixed**
- `l-tests-r4` (plan) — The scenario header promised an auto completion the script does not run — **fixed**
- `l-tests-r5` (plan) — No adopt test with git.pr ask alone and a fresh publish — **fixed**
- `l-tests-r6` (plan) — RemoteWriteGate's remembered skip and a second approve after a decline were untested — **fixed**

## Out-of-scope findings

- `s-r1-11` (spec) — batch adopt's remote branch delete (and close/comment) on the product repo sits outside git.push/git.pr — **deferred** → https://github.com/derio-net/super-fr/issues/1898
- `p3-board-does-not-show-ask-hold` (plan, phase 3) — the board's readiness verdict does not know a repo is held under ask — **deferred** → https://github.com/derio-net/super-fr/issues/1900
- `p3-r8` (plan, phase 3) — batch_closeout.execute(gate=None) and Gate.remote=None default to no ask — **deferred** → https://github.com/derio-net/super-fr/issues/1899
- `l-security-r2` (plan) — Any process that supplies a pty can answer the terminal question — **deferred** → https://github.com/derio-net/super-fr/issues/1901
- `l-security-r3` (plan) — batch adopt --yes still deletes the old remote branch and supersedes PRs without asking under ask — **deferred** → https://github.com/derio-net/super-fr/issues/1898

## Shape of the change

```
packages/fr/src/fr/git_policy/
  writer.py         + RemoteWrite(kind, target), RemoteWriteRefused, Skipped
                    + RemoteWriteGate(push, pr, prompt, *, on_no_terminal)  .modes  .approve(writes, may=)
                        auto -> pass | ask + terminal -> one /dev/tty question per invocation
                        ask + no terminal -> refuse (exit 2) | Skipped (debt sweep, exit 0)
                    + gate_for(root, ...)                       settings read once
                    + refuse_unattended_under_ask(root)         reason | None (unreadable -> held)
  sites.py          + WRITE_SITES {(module, qualname): Posture}
                        run-ask | terminal-ask | unattended-refused | exempt(reason) | shared(callers)
packages/fr/src/fr/placement/
  move.py           ~ gate built once; modes kept in the move's state (a resume keeps them)
                    ~ stealth at either end -> ask; _push_product asks, naming every product push
                      (_push_fr_branch / tracking-repo commits: never gated)
  drift.py          ~ migrate-branch asks before a product push (never for an fr-only push)
packages/fr/src/fr/triage/
  batch_adopt.py    ~ one question before publish + create_pr; preview names the asks
  batch_closeout.py ~ execute(gate=) asks before push + pr_create (driver passes none)
  wave_driver_reach.py   + unattended_hold(repo): fetch once, then refuse_unattended_under_ask
  wave_driver_queue.py   ~ queue-held / close-out owed under ask (slot push, landing, merge)
  wave_driver_export.py  ~ export skipped with a warning under ask (before the visibility guard)
  wave_driver_ports.py   + DriverPorts.remote_gate
packages/fr/src/fr/commands/
  debt_cmd.py       ~ archive-pr asks push (+ PR if none); no terminal -> notice, exit 0
  ops_gate_cmd.py, tester_cmd.py  ~ one gate per invocation through the held TtyPrompt
  triage_batch_cmd.py             ~ closeout --yes asks before its first side effect
packages/fr/src/fr/ops/gate.py    ~ Gate.remote; publish / archive_and_publish ask once
                                    (quiet/stealth artifact-branch path: ungated)
packages/fr/src/fr/settings/
  model.py          ~ git.push / git.pr help: which commands ask, and how
  check.py          ~ DRIVEN_TRIAGE_KEYS + queue
tests/unit/test_tripwire_product_push.py  ~ push sites + PR callers == WRITE_SITES,
                                            each posture true in its body, shared callers match
tests/scenarios/push-settings-gate.sh     + move under ask, no terminal: refused, resume refused
```

## Review lenses

| Lens | Why | Files examined | Findings |
| --- | --- | --- | --- |
| docs-accuracy | rule `docs/explainers/*.md, docs/*.md, docs/reference/*.md` (docs/explainers/01-fr-goal.md) | 25 | l-docs-accuracy-r1 fixed, l-docs-accuracy-r2 fixed, l-docs-accuracy-r3 fixed, l-docs-accuracy-r4 fixed |
| security | spec-review: "The change exists to stop unapproved writes to a stealth target; its exemptions and shared pushers are where that guarantee could leak" | 21 | l-security-r1 fixed, l-security-r2 out of scope (https://github.com/derio-net/super-fr/issues/1901), l-security-r3 out of scope (https://github.com/derio-net/super-fr/issues/1898) |
| tests | spec-review: "The posture tripwire and fake-prompt unit tests are the main proof; they must fail on a mis-postured or bypassing caller" | 22 | l-tests-r1 fixed, l-tests-r2 fixed, l-tests-r3 fixed, l-tests-r4 fixed, l-tests-r5 fixed, l-tests-r6 fixed |

## Pre-merge verification owed

None.

## Post-merge verification owed

None.

## Manual operations

None.

## PR settle

- `git.settle.conflicts`: `fix` (default)
- `git.settle.ci`: `fix` (default)

The repo setting applies.

## Owed actions discharged

None.

## Tests

CI (`ci-ok`) green on `1da110ae0ad27520b65acc697d3e5711fe6db027` merged with `unknown`.

## Proportionality

```text
proportionality: merge-base b82ac97cc7018c0ac24890506bb0139c469d60fb

## Unreferenced new files

- .changes/feat-batch-push-settings-gate.yaml

## Out-of-plan touches

- docs/explainers/fr-devops-gate.md
- docs/explainers/fr-triage.md
- docs/explainers/fr-wave-driver.md
- docs/herdr-control-sessions.md
- docs/ops.md
- docs/tester-gate.md
- packages/fr/src/fr/ops/refresh.py

## Size

3555 lines changed (+3430 -125; fr artifacts excluded) against an estimate of 1800 (2.0×).

## Phases

3 agentic phases serve 10 of 10 requirements (R1, R2, R3, R4, R5, R6, R7, R8, R9, R10).
```

## Cost

| step | turns | cost | main turns | main cache-read / output | main cost | subagent turns | subagent cache-read / output | subagent cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| brainstorm | 38 | $0.16 | 38 | 7.0M / 29k | $0.16 | — | — | — |
| spec-review | 48 | $0.14 | 10 | 2.7M / 18k | $0.05 | 38 | 4.7M / 30k | $0.09 |
| plan | 11 | $0.06 | 11 | 3.4M / 22k | $0.06 | — | — | — |
| plan-review | — | — | — | — | — | — | — | — |
| implement | 521 | $1.55 | 76 | 28.5M / 49k | $0.37 | 445 | 73.5M / 295k | $1.17 |
| journal-check | — | — | — | — | — | — | — | — |
| lens-review | — | — | — | — | — | — | — | — |
| deliver | 159 | $0.53 | 16 | 7.1M / 15k | $0.10 | 143 | 24.9M / 99k | $0.43 |
| (outside run) | 37 | $0.22 | 37 | 15.8M / 13k | $0.22 | — | — | — |
| **total** | | $2.65 | | | | | | |

| phase | tier | bound | ran | executor turns | executor cache-read / output | executor cost | reviewer turns | reviewer cache-read / output | reviewer cost | orchestrator turns | orchestrator cache-read / output | orchestrator cost |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | standard | claude-sonnet-5 | claude-opus-5-5 ≠ | 82 | 12.0M / 47k | $0.24 | 13 | 1.1M / 9.7k | $0.00 | 34 | 11.8M / 22k | $0.16 |
| 2 | standard | claude-sonnet-5 | claude-opus-5-5 ≠ | 114 | 21.3M / 66k | $0.35 | 24 | 2.6M / 15k | $0.00 | 12 | 4.5M / 8.4k | $0.06 |
| 3 | standard | claude-sonnet-5 | claude-opus-5-5 ≠ | 97 | 16.7M / 68k | $0.33 | 29 | 3.7M / 32k | $0.00 | 30 | 12.2M / 19k | $0.16 |

_`ran` is shown only for an attempt that recorded its bound model; `≠` marks a phase that ran on a different model family._

Sessions: 1 read, 0 unavailable.
