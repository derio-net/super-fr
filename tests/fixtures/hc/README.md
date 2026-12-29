# hc captures (phase 1 of herdr-core-runner)

Every file here is a LIVE capture, taken 2026-12-16 from `hc` 0.1.23 (herdr-core) on
macOS, from terminals the measuring run started itself (`frhc-m-<n>`) with real
`claude` 2.1.x (model haiku), `opencode` 2.x and `omp` 19.7.0 started from the
terminal's login shell. Nothing is constructed. Redactions: the operator's home
directory and user name are replaced by `/home/user`; `ls.json` keeps only the
measuring terminal's own entry and drops the machine list (other machines of the host).

`claude-working-subagent.json` is the one file whose raw bytes were not kept: it was edited and re-serialised
with Python's default JSON separators, and is stored here re-serialised in hc's own compact,
key-sorted form (`separators=(",",":")`, trailing newline) to match its siblings. Its values are
unchanged from the capture (the redaction above applies); only whitespace is not the raw output.

| File | What it is |
|---|---|
| `shell.json` | `hc get --json` of a terminal started with no program: login shell, no status, `reported: false` |
| `claude-blocked-trust.json` / `.txt` | Claude at the trust-folder dialog: status `blocked`, kind `permission`; its screen |
| `claude-ready.json` | Claude ready: status `idle` |
| `claude-working.json` | Claude working a shell command |
| `claude-done-or-idle.json` | Claude after a turn: status `done`, `turn: 1` |
| `claude-working-subagent.json` | Claude working with a live `records` entry (a background subagent) |
| `claude-idle-after-subagent.json` | the same terminal when the subagent ended |
| `claude-draft.txt` | Claude's screen with an unfinished draft (`xyz`) |
| `claude-resumed.json` | Claude relaunched with `--resume <id>`: the same id in the argv, one transcript |
| `opencode-ready.json` / `.txt` | OpenCode ready (status `idle`); its plain-text screen: empty input rows between `┃` bars |
| `opencode-draft.txt` | OpenCode with a draft typed: the text sits on a `┃` row |
| `opencode-working.json` | OpenCode working: `records` keyed by the OpenCode session id |
| `opencode-done.json` | OpenCode after a turn: status `idle` (OpenCode never reports `done`), `turn: 1` |
| `opencode-prompt-working.json` | OpenCode v2.4.4 launched with `--prompt <brief>` (taken 2026-12-16 for gh#2072, `frhc-m-prompt`): working at `turn: 0` within a second of the launch, its `records` working; `--prompt` runs the brief at launch, never only fills the box |
| `opencode-prompt-done.json` | the same terminal once that turn ended: status `idle`, `turn: 1`, the box empty |
| `omp-ready.json` / `.txt` | omp ready |
| `omp-working.json` | omp working (no `records`) |
| `omp-done.json` | omp after a turn: status `done` |
| `omp-draft.txt` | omp screen with a draft |
| `omp-blocked-question.json` | omp with its ask form open (taken 2026-12-29 for super-fr#2291 from a disposable hc core of its own, `frhc-q-1`, omp 19.8, model haiku): status `blocked`, kind `question`, `status_ms` the time the form opened; `status.msg` holds the question's text, which fr drops where it reads the answer |
| `omp-idle.txt`, `omp-done.txt`, `omp-working.txt`, `omp-draft-box.txt`, `omp-question.txt` | omp 19.8 screens (`hc read`, taken 2026-12-29 for super-fr#2292 from a disposable hc core of its own, model haiku): idle, done, working, with `my draft` typed, and with its ask form open. The input box is the line between the last two full-width rules: blank when empty in every one of these states, the form's included, so the status is read too |
| `omp-draft-second-row.txt` | the same kind of omp 19.8 screen, from another disposable core (taken 2026-12-29 for super-fr#2292): shift+enter, then `my draft`, so the box has two rows and the first is blank |
| `omp-fr-empty.txt`, `omp-fr-draft.txt`, `omp-fr-draft-second-row.txt`, `omp-fr-slash-menu.txt`, `omp-fr-fresh.txt`, `omp-fr-question.txt`, `omp-fr-workspace-working.txt` | omp 19.8 screens in a throwaway git repo with super-fr's omp extension active (taken 2026-12-29 for super-fr#2292 from a disposable hc core of its own, model haiku): empty after a turn, two drafts, the `/` menu, right after the start, the ask form open, and working in a workspace. The extension's footer (`main · no fr-isolation`, `fr ⎇ feat/short`) is a second line below omp's status line |
| `claude-empty-box.txt`, `claude-suggestion.txt` | Claude 2.1 screens from the same core: the box empty after a turn (`❯` alone), and right after the start, where it shows a suggestion that plain text cannot tell from a draft |
| `error-blocked.json` | the error envelope for `hc send` to a terminal with a form open (exit 9, `kind: blocked`): nothing typed, with or without `--if idle` |
| `error-status-mismatch.json` | the error envelope for `hc send --if idle` to a working terminal (exit 10, `kind: status_mismatch`): nothing typed |
| `send-multi-line-omp.json` | `hc send` of two lines to a done omp: `started: true`; one turn took both lines as one message |
| `send-plain-shell.json` | `hc send` reply to a never-reported shell: `started: null` |
| `send-started.json`, `send-started-opencode.json`, `send-started-omp.json` | `hc send` reply when a turn starts: `started: true` |
| `finished.json` | `hc get --json` of a finished terminal: `state: finished`, `exit_code`, `reason: exited` |
| `error-not-found.json` | the error envelope for an unknown terminal (exit 3) |
| `error-finished.json` | the error envelope for a send to a finished terminal (exit 11) |
| `error-name-taken.json` | the error envelope for an `hc run --name` that a live terminal already holds (exit 1); taken 2026-12-16 from a terminal the fix run started (`frhc-op-1`), stderr as hc printed it |
| `ls.json` | `hc ls --json` shape (one terminal) |

hc's `turn` is the terminal's count, not the harness's: a harness relaunched in the same
terminal carries it on (measured 2026-12-16 for gh#2072: `turn: 1`, exit, relaunch with
`--prompt`, working at `turn: 1`, idle at `turn: 2`).

`send-while-working.json` (the reply to a send while the harness works) was dropped: fr never
sends to a working session (R6), so no test read it. Every other file here is read by a unit
test or by the herdr-core scenario stub (`tests/scenarios/fixtures/herdr-core.py`).
