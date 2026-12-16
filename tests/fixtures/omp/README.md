# omp fixtures

Captured live on 2026-12-15 from omp 19.6.1 (Homebrew), on the host, never composed.
Every omp run used either a throwaway `HOME` (plugin installs, discovery, herdr) or the
real one with `-p --no-session -e <capture extension>` and `--session-dir` pointing at a
scratch directory (model calls; nothing was installed into the operator's `~/.omp`).
The capture extension (scratch, never committed: `pi.on(<event>, ...)` appends `{ev, agent: ctx.agent, sid, event}` as one JSON line to `$OMP_CAPTURE_FILE`).

Redaction (`.claude/rules/third-party-privacy.md`): every host path became `/home/user/...`
(`/home/user/work/fixture-repo` is the scratch git repo each run started in), the user name
became `user`; thinking blocks and their signatures are dropped from the session JSONLs and
system prompts are summarised as part lengths and heads. Shapes are unchanged.

What these captures settle (plan journal entries `omp-h1`..`omp-h10`, spec 2026-12-15-omp-harness §H):
`edit` has five wire shapes and only some carry derived `path`/`paths`; omp re-emits a
nested `tool_call` for a tool command run inside `bash`; `task` returns at once (the model then
`wait`s) and `before_subagent_spawn` fires after it; `session_stop` never fires for a subagent but
`session_start`, `before_agent_start` and `session_shutdown` do; a subagent's `PI_SESSION_ID` is its
own and its JSONL names the parent in `parentSession`; the JSONL stores the command AFTER a
`tool_call` `{input}` rewrite; rule files without front matter (`~/.claude/rules`, a plugin's
`rules/`) reach no system prompt, while a part appended by `before_agent_start` reaches the main
session and each subagent; a Claude plugin's `hooks/pre/*.js` loads once as an extension whatever
its name.

| file | omp version | date | command |
|---|---|---|---|
| `tool_call/write.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo; prompt: write hello.txt; the `tool_call` event |
| `tool_call/edit-sloppy.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo, `PI_EDIT_VARIANT=sloppy`; the `edit` `tool_call` (no derived `path`/`paths`) |
| `tool_call/edit-hashline.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo, `PI_EDIT_VARIANT=hashline`; the `edit` `tool_call` (derived `path` and `paths` present) |
| `tool_call/edit-apply_patch.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo, `PI_EDIT_VARIANT=apply_patch`; the `edit` `tool_call` |
| `tool_call/edit-apply_patch-add-delete-move.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo, `PI_EDIT_VARIANT=apply_patch`, one patch that adds, deletes and moves a file |
| `tool_call/edit-replace.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo, `PI_EDIT_VARIANT=replace`; the `edit` `tool_call` |
| `tool_call/edit-patch.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo, `PI_EDIT_VARIANT=patch`; the `edit` `tool_call` (`edits[]` of `{op, diff}`) |
| `tool_call/bash.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo; the `bash` `tool_call` |
| `tool_call/eval-writes-a-file.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo; prompt: use the eval tool to write evalout.txt; the file was written and the `eval` input holds only `language` and `code`, no path |
| `tool_call/ast_edit-nested-in-bash.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo; the model ran `ast_edit --ops ...` inside `bash`; omp emitted a nested `tool_call` whose `toolCallId` ends `:cmd:0`, with `parentToolCallId` naming the `bash` call |
| `tool_call/task.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; the `task` `tool_call` (`context`, `tasks[]`) |
| `tool_call/task-isolated.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--config <overlay: task.isolation.enabled: true>`; the `task` `tool_call` whose item carries `isolated: true` |
| `tool_call/read-skill.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--plugin-dir plugins/super-fr`; prompt: load the fr-progress skill; a model-initiated skill load is a `read` of `skill://<name>` |
| `tool_call/bash-rewritten-seen-by-tool-result.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo plus a second extension that returns `{input}` with a `export FR_REWRITE=1; ` prefix; the `tool_result` shows the rewritten command |
| `events/user_bash.json` | 19.6.1 | 2026-12-15 | `omp --mode rpc --no-session -e <capture.ts>`, stdin `{"id":"1","type":"bash","command":"echo from-user-bash"}`; the `user_bash` event |
| `events/session_start-main.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; the main agent's `session_start` |
| `events/session_start-sub.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; a `task` subagent's `session_start` (`ctx.agent.kind` `sub`) |
| `events/session_stop-main.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; the main agent's `session_stop` (it never fires for the subagent) |
| `events/session_shutdown-sub.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; `session_shutdown` fires for the subagent too |
| `events/before_agent_start-main.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; the main agent's `before_agent_start` (system prompt shown as part lengths, hashes and heads) |
| `events/before_agent_start-sub.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; `before_agent_start` fires for a `task` subagent |
| `events/before_agent_start-skill-slash-command.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --plugin-dir plugins/super-fr "/skill:fr-progress"`; a slash-command skill invocation reaches the model as the prompt text `[IMPORTANT: User invoked the "fr-progress" skill ...`, with no `tool_call` |
| `events/before_subagent_spawn.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; `before_subagent_spawn` for the bundled `task` agent |
| `events/before_subagent_spawn-plugin-agent.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--plugin-dir plugins/super-fr` and a second extension that returns `{block: true}`; the plugin's `fr-phase-executor` agent is discovered by `task` |
| `events/task-run-ordering.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; projection of every event of one task run, in order: the `task` call returns (`Spawned agent ...`) BEFORE `before_subagent_spawn`, and the model needs `wait` |
| `sessions/main.jsonl` | 19.6.1 | 2026-12-15 | `--session-dir <scratch>` run of the task prompt above; the main session JSONL, thinking blocks dropped; the `bash` toolCall `arguments.command` holds the REWRITTEN command |
| `sessions/subagent.jsonl` | 19.6.1 | 2026-12-15 | same run; `<session dir>/<AgentId>.jsonl`; its header carries `parentSession` and `forkTrigger: task`, `session_init.systemPrompt` is shown as part lengths and heads |
| `sessions/changes.jsonl` | 19.6.1 | 2026-12-15 | same run; `<session dir>/changes.jsonl` beside the subagent: one `change` entry per file the subagent wrote |
| `probe/served-model.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session --no-tools --model claude-haiku-4-5 --max-time 60 "reply ok"` (exit 0; stdout is the model's answer) |
| `probe/unknown-model.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session --no-tools --model anthropic/claude-nonexistent-9 --max-time 60 "reply ok"` (exit 1: refused locally, before any provider call) |
| `probe/unknown-provider.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session --no-tools --model nonexistentprov/model-x --max-time 60 "reply ok"` (exit 1, the same local refusal) |
| `discovery/hooks-pre-load.jsonl` | 19.6.1 | 2026-12-15 | throwaway `HOME` with `omp plugin marketplace add <checkout>` and `omp plugin install super-fr@derio-net--super-fr`, then two `.js` files and one `.sh` dropped into the installed plugin's `hooks/pre/` (names `fr-omp.js`, `zz-other-name.js`, `x.sh`); `omp -p` once: each `.js` loaded once, whatever its name, the `.sh` never ran |
| `discovery/installed_plugins.json` | 19.6.1 | 2026-12-15 | same throwaway `HOME`: `~/.omp/plugins/installed_plugins.json` after the install |
| `discovery/marketplaces.json` | 19.6.1 | 2026-12-15 | same throwaway `HOME`: `~/.omp/marketplaces.json` after `omp plugin marketplace add` |
| `discovery/plugin-tree.txt` | 19.6.1 | 2026-12-15 | same throwaway `HOME`: `find agents hooks rules skills .claude-plugin -maxdepth 2` in the installed plugin directory |
| `discovery/system-prompt-parts-main-with-plugin-and-claude-rules.json` | 19.6.1 | 2026-12-15 | throwaway `HOME` with the plugin installed AND the five rules copied into its `~/.claude/rules`; `omp -p --no-session -e <capture.ts> --model apple/on-device`: the main system prompt's parts (same length with and without `~/.claude/rules`) |
| `discovery/system-prompt-parts-subagent.json` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo with `--session-dir`; the parts of a `task` subagent's system prompt |
| `discovery/system-prompt-fr-skill-lines.txt` | 19.6.1 | 2026-12-15 | same throwaway `HOME` run: the `- fr-<skill>:` lines of the main system prompt (skills are listed; rule text is not there) |
| `discovery/system-prompt-tool-inventory.txt` | 19.6.1 | 2026-12-15 | `omp -p --no-session -e <capture.ts> --model claude-haiku-4-5 --cwd <fixture repo> "<prompt>"` in a throwaway git repo; the `# Tool Inventory` section of the main system prompt (tools that also run inside `bash`: `ast_edit`, `debug`, `lsp`) |
| `discovery/built-in-tools.txt` | 19.6.1 | 2026-12-15 | `omp --help`, the `Built-in Tools` section |
| `discovery/rules-md-and-appended-marker.txt` | 19.6.1 | 2026-12-15 | project `.omp/RULES.md` holding a literal marker and an `@<path>` reference, plus an extension whose `before_agent_start` returns `{systemPrompt: [...prompt, "MARKER_APPENDED_BY_EXTENSION ..."]}`; the lines of the prompt the extension saw, and the model's answers for the main session and a `task` subagent (the literal reached both; the reference was not expanded; the appended part reached both) |
| `ask/ask-round.jsonl` | 19.7.0 | 2026-12-16 | the gh2041 `omp-live-gates` walk (an interactive omp session, not `-p`): three consecutive records of the session JSONL for one operator round asked with the `ask` tool and answered by the operator 53 minutes later: the assistant `message` holding the `ask` `toolCall` (`arguments: {i, html}`), its `tool_execution_start`, and the `toolResult` (`toolName: ask`, `isError: false`, `details.answers[]` of `{name, question, answer}`, where `question` is the form's `<legend>` text and `answer` the chosen `<label>` text). The thinking block is dropped; nothing else needed redacting (the round concerned a scratch fixture repo) |
| `ask/ask-cancel.jsonl` | 19.7.0 | 2026-12-16 | the gh2041 walk3 (an interactive omp session): three consecutive records of the session JSONL for an `ask` the operator cancelled with Esc twice, the form saying it was a capture only: the assistant `message` holding the `ask` `toolCall`, its `tool_execution_start`, and the `toolResult` (`toolName: ask`, `isError: true`, `details: {}`, text `Ask input was cancelled`). The thinking block is dropped; nothing else needed redacting (a scratch form) |
