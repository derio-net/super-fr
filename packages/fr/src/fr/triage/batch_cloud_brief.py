"""A Cloud worker's first step in its batch brief (spec 2026-10-07-cloud-triage R19, §H;
spec 2026-12-batch-cloud-worker-adoption R14, R15): `batch_dispatch.render_brief` puts it
right after the command line for a runner in `CLOUD_PREFLIGHT_RUNNERS`. Pure text, like
the rest of the brief; nothing here imports `fr.commands`, `fr_dispatch` or `typer`, or
runs a process.
"""

from __future__ import annotations

CLOUD_FR = 'PATH="$HOME/.local/bin:$PATH" fr'
"""How a Cloud worker's brief writes `fr`: a Bash call's `export` is gone by the next call,
so each command names ~/.local/bin, where the setup script installs fr, inline."""


def _cloud_preflight(
    branch: str, remedy: str | None, *, repo: str, skill: str = "fr-goal"
) -> list[str]:
    """The worker's first step (R19, §H): a current fr, the batch's skill, both agents
    dispatchable, isolation entered through the CLI. A missing agent or skill ends the
    turn BLOCKED, never re-homed. fr is installed, or updated when `fr cloud doctor` finds
    it older than the latest release (a pre-warmed spare's, gh#1098), by the cloud setup
    script itself, embedded whole (p7-r6): one install recipe, idempotent over an existing
    clone, never a second one-liner. The skill's sentinel arms the shell guard first, so
    every command here is one it already allows: `fr --version`, `fr isolation up`, or a
    command led by `cd /tmp` (spec 2026-12-batch-cloud-worker-adoption R14, R15). Each
    command stands alone: a Bash call's `export` is gone by the next one, so every `fr`
    carries `PATH="$HOME/.local/bin:$PATH"` inline (an fr off PATH is found there)."""
    from fr import cloud

    installed = (
        f"~/.claude/plugins/marketplaces/derio-net--super-fr/plugins/super-fr/skills/"
        f"{skill}/SKILL.md"
    )
    fr = CLOUD_FR
    doctor = f"`cd /tmp && {fr} cloud doctor --repo <checkout>`"
    lines = [
        "",
        "## Before anything else (this is a cloud session)",
        "Until isolation is entered, fr's shell guard refuses a command run in this checkout, "
        "and nothing one command sets (an `export`, a `cd`) reaches the next: run each "
        "command below exactly as written, each on its own. Each is an `fr` command the guard "
        "allows or leads with `cd /tmp`, and each `fr` carries the PATH assignment shown, so "
        "it is found in ~/.local/bin, where the setup script installs it; `<checkout>` is this "
        "session's working directory, the checkout's absolute path.",
        f"1. Run `{fr} --version`, then {doctor}, and read the doctor's `fr` line: this "
        "session may be a pre-warmed spare whose fr is older than the latest release. When "
        "fr is missing, or that line FAILs, save this script (the cloud environment's setup "
        "script) to `/tmp/fr-cloud-setup.sh`, run `cd /tmp && bash fr-cloud-setup.sh` (it "
        "installs super-fr, or updates the clone it finds and reinstalls), then run "
        f"{doctor} again.",
        "   If its `fr` line still FAILs, do nothing else and end your turn BLOCKED with "
        "needs_action: fr could not be updated to the latest release, and the doctor's "
        "`fr` line.",
        "",
        "```bash",
        *cloud.setup_script(repo).rstrip("\n").splitlines(),
        "```",
        "",
        f"2. This batch runs through `/{skill}`, and only through it. If the skill is not "
        f"loaded in this session, read its installed copy, `{installed}` (the setup script "
        "puts it there), and follow it exactly. Never do the work without it: a change "
        "committed directly ships a PR with no run, a success that is false and that the "
        "close-out cannot archive. If you can run it neither way, do nothing else and end "
        "your turn BLOCKED with this needs_action:",
        f"   needs_action: the `{skill}` skill is not available in this session (not "
        f"loaded, and not at {installed}); rerun the setup script or fix the environment, "
        "then dispatch this batch again.",
        "3. Confirm that `fr-spec-reviewer` and `fr-phase-executor` are agent types your "
        "harness lists as dispatchable in this session. A file under `.claude/agents/` is "
        "not proof: agent types load when a session starts. If either is not dispatchable, "
        "the repo lacks a current `agents` artifact: do nothing else, and end your turn "
        "BLOCKED with this needs_action:",
        "   needs_action: this repo's `agents` artifact (.claude/agents/fr-spec-reviewer.md, "
        ".claude/agents/fr-phase-executor.md) is missing or stale. Run `fr init agents` "
        "(or `fr migrate artifacts --yes`) on the default branch, merge it, then dispatch "
        "this batch again.",
    ]
    if remedy:
        lines += ["   " + line if line else "" for line in remedy.splitlines()]
    lines += [
        "   Do not ask to be re-homed: a new session from the same commit would start the "
        "same way.",
        "4. Say in your first reply which of these held, and whether the super-fr hooks "
        "are live in this session (its SessionStart hook prints the acceptance-debt line "
        "when it ran).",
        f"5. Enter isolation with `{fr} isolation up --branch {branch}` before any edit; "
        "never edit outside it.",
        "   When the branch is already checked out in this session's only checkout, `up` "
        "refuses and prints a request for a worker grant, which only the operator can sign: "
        "do nothing else, and end your turn BLOCKED with needs_action: the whole text "
        "`fr isolation up` printed.",
        f"   The operator answers with one line; run `{fr} isolation up --branch {branch} "
        "--grant <grant>` with it, and go on in this checkout.",
    ]
    return lines
