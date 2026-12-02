<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-consumer-ci-pin

<!-- fr:journal kind=discovery scope=spec id=brief-1910 created=2026-12-02T12:22:20+00:00 input=true -->
### brief-1910 · discovery · Operator brief: batch consumer-ci-pin (super-fr#1910)

Batch `consumer-ci-pin` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Consumer CI pins the latest stable fr and existing pipelines migrate to it.

super-fr#1910 — Consumer CI installs fr from main (an RC): pin to the latest stable
release and migrate existing pipelines. Consumer pipelines scaffolded before the pin still
install `fr` from `@main` (an RC today), and `acceptance/pin.py` `tag_for_version` pins the
scaffolding fr's own version, RCs included (`9.1.0rc12` -> `v9.1.0-rc.12`). A rule
tightened on main turned consumer gates red for ten days. Fix: pin to the latest stable
tag, migrate existing pipelines (GitHub, Gitea, GitLab), and let `fr acceptance check`
report an unpinned or RC pin. Wave 29, its own batch; super-fr's own CI stays on main.

Issue body (summary): pipelines scaffolded before #1308 still carry
`uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"`
and no `fetch-depth: 0`; observed 2026-12-02 in at least six consumer repos running fr
9.1.0rc12 while the latest stable tag was v9.0.0 (consumer repos unnamed here). Expected:
consumer CI installs the latest stable fr, never an RC, never main; the fix reaches existing
consumers through a migration; super-fr's own CI stays on main. Suggested scope: stable pin
even when the running fr is an RC; an `fr migrate artifacts` migration for GitHub, Gitea and
GitLab that also brings `fetch-depth: 0`; `fr acceptance check` reports an unpinned or RC
pin; a stable release that tightens a rule ships its migration. Not in scope: the three
content rules themselves.

<!-- fr:journal kind=decision scope=spec id=q1-pin-follows-writer created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q1-pin-follows-writer · decision · Pin target: follow the writer (RC included)

Question 1. Operator asked what happens when an RC fr installed on the host writes a
consumer repo's artifacts while CI pins an older stable: an older fr refuses an artifact
stamped newer than it knows (spec 1 -> 3 and acceptance-fragment 2 -> 3 since v9.0.0), so a
stable pin below an RC writer turns CI red. Answer: "Follow the writer" — pin the release of
the fr that last scaffolded or migrated the repo, an RC tag when that fr is an RC; a newer
fr moves the pin forward, never backward; `@main` is always migrated away. This overrides
the issue's "never an RC".

<!-- fr:journal kind=decision scope=spec id=q2-targeted-rewrite created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q2-targeted-rewrite · decision · Migration: targeted line rewrite, all three CI types

Question 2. Answer: a content-stamped artifact kind over the three scaffold paths; replace
only the fr install line and add `fetch-depth: 0` / `GIT_DEPTH: "0"` when missing; works on
GitLab's shared .gitlab-ci.yml; other bytes kept. Not a full re-render via --refresh-ci.

<!-- fr:journal kind=decision scope=spec id=q3-check-error created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q3-check-error · decision · `fr acceptance check`: an unpinned pipeline is an error; super-fr's own CI stays as is

Question 3. Answer: error, naming the file and `fr migrate artifacts --yes`; a pin merely
older than the running fr stays the R10 warning. The operator added: "what about super-fr's
ci? It's reasonable to stay at @main, isn't it?" — answered: super-fr's pipelines install
`./packages/fr` (the checkout), not a super-fr git URL, so they are never of the kind and
keep running the code under test; the spec states it as R8.

<!-- fr:journal kind=decision scope=spec id=q4-offline-refuses created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q4-offline-refuses · decision · A failed tag read refuses like any migration

Question 4. Answer: "Refuse like any migration" — when the migration or the pin repair
cannot read the release commit (offline, tag not pushed), the file stays byte-identical and
the gate refuses the command with its usual lines, naming FR_SKIP_MIGRATION=1.

<!-- fr:journal kind=decision scope=spec id=q5-candidate-plus-live created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q5-candidate-plus-live · decision · Verification: candidate walk pre-merge, post-merge live walk, gate tester

Question 5. Answer: CI tests plus a `candidate` walk scenario (fixture consumer with an old
@main pipeline, a local bare repo for super-fr's tags, migrate then check); one post-merge
Test Plan row walking a real consumer repo after the next release; run gate tester.
