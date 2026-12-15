# herdr omp fixtures

Captured live on 2026-12-15 with herdr 0.9.5 (protocol 22) driving omp 19.6.1, in a scratch herdr
session (`herdr --session <scratch>`, created and deleted for the probe; the operator's own session
was not running and was never touched). omp ran under a throwaway `HOME`; the model
was `apple/on-device` (no credentials needed) except in `agent-start-no-integration.json`.

Redaction: host paths became `/home/user/...`, the user name `user`. Shapes are unchanged.

herdr's own omp integration (`herdr integration install omp`, an extension file herdr writes into
`~/.omp/agent/extensions/`) is what makes omp's `working` state and session identity visible; without
it herdr falls back to `idle` for every moment of a run (`agent explain`: `default_known_agent_idle_fallback`).
`working` was observed only with it installed.

| file | omp version | date | command |
|---|---|---|---|
| `agent-start-no-integration.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> agent start fr-omp-probe --kind omp --pane w1:p1 -- --session-id <uuid> --model claude-haiku-4-5` (herdr 0.9.5, throwaway `HOME` WITHOUT herdr's omp integration): no `agent_session`; every status stays `idle` |
| `agent-list-ready.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> agent list` right after start, with herdr's omp integration installed into the throwaway `HOME` by `herdr integration install omp` (`agent_session` carries the session JSONL path) |
| `agent-list-working.json` | 19.6.1 | 2026-12-15 | same, while a turn ran (a `bash sleep 20` tool call, `--model apple/on-device`) |
| `agent-list-idle.json` | 19.6.1 | 2026-12-15 | same, after the turn |
| `tab-list-ready.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> tab list` at ready |
| `tab-list-working.json` | 19.6.1 | 2026-12-15 | same, while working |
| `tab-list-idle.json` | 19.6.1 | 2026-12-15 | same, after the turn |
| `send-keys-exit.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> agent send-keys fr-omp-probe C-c C-c`: the exit key sequence (one `C-c` only clears the prompt) |
| `agent-list-exited.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> agent list` after the exit: no agents |
| `process-info-exited.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> pane process-info --pane w1:p1` after the exit: the shell is the only foreground process |
| `agent-start-restore.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> agent start fr-omp-probe --kind omp --pane w1:p1 -- --restore <uuid> --model apple/on-device ...`: the same session JSONL again; omp printed `Restored: nothing was left unfinished.` |
| `process-info-restore.json` | 19.6.1 | 2026-12-15 | `herdr --session <scratch> pane process-info --pane w1:p1` after the restore: `argv` holds `--restore <uuid>` |
| `integration-status-not-installed.txt` | 19.6.1 | 2026-12-15 | `herdr integration status` (herdr 0.9.5) under a throwaway `HOME` with no herdr integration: plain text, one `<agent>: <state> (<path>)` line each, `omp: not installed`. No herdr session is read or started by this command, and omp (19.6.1 on the host) does not run |
| `integration-status-current.txt` | 19.6.1 | 2026-12-15 | same, after `mkdir -p ~/.omp/agent/extensions && herdr integration install omp` (herdr refuses the install until that directory exists): `omp: current (v10)` |
| `integration-status-outdated.txt` | 19.6.1 | 2026-12-15 | same, after editing the installed file's `HERDR_INTEGRATION_VERSION=10` line to 9: `omp: outdated (v9 < v10)`; `--outdated-only` then prints `run herdr integration install omp` |
