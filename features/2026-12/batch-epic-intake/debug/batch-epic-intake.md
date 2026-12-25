<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-intake--batch-epic-intake

<!-- fr:journal kind=repro scope=debug id=repro-status-date created=2026-12-25T00:21:02+00:00 -->
### repro-status-date · repro · An impossible date in one run cursor escapes the epic status handler

yaml.safe_load("created: 2026-13-45") raises a plain ValueError (month must be in 1..12). epic/status.py _run_specs catches yaml.YAMLError, OSError and UnicodeError only.

<!-- fr:journal kind=repro scope=debug id=repro-status-owner created=2026-12-25T00:21:16+00:00 -->
### repro-status-owner · repro · A run whose spec another feature owns hides every row

On main at bbf7c89b, `fr epic status event-driven-a-la-carte --offline` in this repo exits 2 and prints no table: the run of 2026-11-acceptance-fragments recorded a spec that 2026-11-repo-feature-settings owns.

<!-- fr:journal kind=ruled-out scope=debug id=one-shared-cause created=2026-12-25T00:21:29+00:00 -->
### one-shared-cause · ruled-out · The three members do not share one root cause

They share the epic area, not a cause: an identity never resolved at intake (#2170), a supported setup never written or tested (#2171), and reads in epic status that do not contain their own failures (#2172, two sites).

<!-- fr:journal kind=root-cause scope=debug id=root-causes created=2026-12-25T00:21:40+00:00 -->
### root-causes · root-cause · Three independent root causes, one with two sites

#2170: nothing maps an issue number to a chart row. fr-goal and fr-brainstorming run `fr epic check <slug> --ready S<n>` only when the request already names the slug and S id, and `fr run start --issue` (epic/guards.py run_issue_refusal) refuses a parent issue but never looks for the issue among the charts sub-features. So a blocked child starts as an ordinary feature.

#2171: epic/ready.py is right to answer unknown for an issue it cannot read, but neither docs/epics.md nor fr-wayfinding says which chart setup works under stealth or how to recover, and only a unit rule covers it.

#2172: _run_specs in epic/status.py (a) does not catch the plain ValueError PyYAML raises for an impossible date, and (b) resolves a run spec with layout.emitted(spec, feature=<the runs feature>), which refuses a spec another feature owns; nothing catches that refusal, so one run hides every row.

<!-- fr:journal kind=decision scope=debug id=scope-and-intake created=2026-12-25T00:41:17+00:00 decided_by=operator -->
### scope-and-intake · decision · All three causes in one PR; #2170 gets a lookup command and a refusal in fr run start --issue

Asked once, at the batch stop for more than one root cause, in a three-question form. The operator chose:
1. Scope: All three in this one PR.
2. How #2170 recognises an epic child: Lookup command plus refusal in fr run start --issue.
3. Manual steps: Nothing before merge or after landing.

<!-- fr:journal kind=discovery scope=debug id=old-root-spec created=2026-12-25T00:58:54+00:00 -->
### old-root-spec · discovery · A spec recorded under the old artifact root resolved to a path below spec.md

Found by running the fix on this repo. CleanLayout.emitted reads an old-root name (docs/superpowers/...) through id_of_rel but stripped the prefix of the new root from it, so it returned `spec.md/docs/superpowers/...`. Such a run could never match a row, and it is the form #2172's second case names. Fixed where it is made, in clean_layout.py, one line; the status test covers the old root, the new root and a `features/...` path.

<!-- fr:journal kind=discovery scope=debug id=fix-2170 created=2026-12-25T00:58:54+00:00 -->
### fix-2170 · discovery · Fix for #2170: fr epic child, and fr run start --issue refuses a child that is not ready

epic/intake.py looks an issue up in every live chart as it landed (default branch under repo, placement branch under quiet and stealth). It answers a child, no child, or refuses: two rows, an unreadable chart, a parent issue, another repository. fr run start --issue makes the same lookup before a workspace is made and again inside it, since a stealth or freshly cut workspace may hold another chart. fr-goal, fr-brainstorming and fr-wayfinding run it before any question.
Tests, failing first: tests/unit/test_epic_intake.py (blocked child, ready child, plain issue, same number in another repo, ambiguous and unreadable charts, the printed line carried into a spec that epic status then finds).

<!-- fr:journal kind=discovery scope=debug id=fix-2171 created=2026-12-25T00:58:54+00:00 -->
### fix-2171 · discovery · Fix for #2171: two supported stealth setups and a way out, documented and tested

ready.py is unchanged: an issue it cannot read stays unknown. docs/epics.md gives two setups (local proof: the needed child's Issue cell empty; issue proof: no parent issue, checked online) and the recovery from `cannot read #n`. tests/unit/test_epic_root_verbs.py tests parent and child references separately, walks the recovery, and asserts the tracking location is never shown. These tests passed before the fix: the gap was the guide.

<!-- fr:journal kind=discovery scope=debug id=fix-2172 created=2026-12-25T00:58:54+00:00 -->
### fix-2172 · discovery · Fix for #2172: a run that cannot be read or resolved is named, every row is printed

status.py reports whatever reading or parsing one cursor raises, and resolves a recorded spec through the feature that owns it. A spec no feature holds is named in the same list. The same impossible date in a spec's or a chart's front matter no longer gives a traceback. On this repo `fr epic status event-driven-a-la-carte --offline` went from exit 2 with no table to four rows and no unreadable run.

<!-- fr:journal kind=discovery scope=debug id=clean-index-flake created=2026-12-25T00:58:54+00:00 -->
### clean-index-flake · discovery · An existing timing flake in test_clean_layout_index.py, not touched here

test_a_checkout_read_again_opens_only_the_files_that_changed failed 1 run in 5 in the container: it rewrites a file with the same size within the filesystem's mtime resolution. Unrelated to this change.
