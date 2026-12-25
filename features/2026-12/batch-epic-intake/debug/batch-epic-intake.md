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
