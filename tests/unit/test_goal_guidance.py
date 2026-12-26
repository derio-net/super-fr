"""What fr and its skills say before a step fails (gh#2263, gh#2265, gh#2266)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest
import typer.main
import yaml
from fr.artifacts.paths import space_for
from fr.cli import app
from fr.journal.leftovers import leftover_lines
from fr.journal.model import JournalEntry

from tests.unit.settings_repo import feature_id_of
from tests.unit.test_solo_publication import workspace

pytestmark = pytest.mark.own_artifacts

SKILLS = Path(__file__).resolve().parents[2] / "plugins/super-fr/skills"


@pytest.mark.parametrize("skill", ["fr-goal", "fr-debugging"])
def test_the_draft_pr_example_passes_every_option_a_ticketed_delivery_needs(skill: str) -> None:
    text = (SKILLS / skill / "SKILL.md").read_text()
    command = re.search(r"`fr pr create (--title [^`]*)`", text)
    assert command is not None
    shown = set(re.findall(r"--[a-z-]+", command.group(1)))
    create = typer.main.get_command(app).commands["pr"].commands["create"]
    accepted = {o for p in create.params for o in p.opts}
    assert {"--title", "--body-file", "--ticket", "--revision"} <= shown <= accepted


def test_the_deliver_refusal_names_the_ticket_options_of_a_ticketed_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.glab

    from tests.unit.test_deliver_pr_body_forges import MR, _checkout, _deliver

    def run_glab(args: list[str], *, host: str | None = None, cwd: Path | None = None) -> str:
        raise fr.glab.GlabError("no merge request found")

    root = _checkout(tmp_path, "gitlab")
    monkeypatch.setattr(fr.glab, "_run_glab", run_glab)
    out = _deliver(root, MR)
    assert out.exit_code == 2, out.output
    assert "--ticket <ticket> --revision <revision>" in " ".join(out.output.split())


def _phase(n: int) -> dict[str, object]:
    step = {"id": f"P{n}.T1.S1", "text": "x"}
    return {"number": n, "title": f"p{n}", "tag": "agentic", "tier": "hard", "skeleton": n == 1,
            "tasks": [{"number": 1, "title": "t", "steps": [step]}]}  # fmt: skip


def test_the_printed_plan_id_is_the_one_a_quiet_decision_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wt, run = workspace(tmp_path, "quiet")
    monkeypatch.chdir(wt)
    fid = feature_id_of("book")
    feature = space_for(wt).root / "features" / fid[:7] / fid[8:]
    (feature / "spec.md").write_text(
        "# Book\n\n## Requirements\n\nR1. A.\nR2. B.\n\n## Implementation Plans\n\n"
        "| Plan | Repo | File | Depends on |\n|---|---|---|---|\n"
    )
    phases, prose = tmp_path / "phases.yaml", tmp_path / "prose.md"
    phases.write_text(yaml.safe_dump([_phase(1), _phase(2)]))
    prose.write_text("# pages\n")
    made = run(
        "plan", "create", "--slug", "2026-12-26-pages", "--target-repo", "o/r",
        "--spec", str(feature / "spec.md"), "--phases-file", str(phases),
        "--prose-file", str(prose),
    )  # fmt: skip
    assert made.exit_code == 0, (made.exception, made.output)
    printed = re.search(r"^plan id: (\S+)$", made.output, re.M)
    assert printed is not None, made.output

    def decide(prefix: str, plan: str, title: str) -> None:
        out = run(
            "journal", "add", "--scope", "spec", "--slug", fid, "--kind", "decision",
            "--id", f"{prefix}-{plan}-p2", "--title", title,
        )  # fmt: skip
        assert out.exit_code == 0, (out.exception, out.output)

    def review() -> str:
        return " ".join(run("plan", "self-review", str(feature / "plans/pages")).output.split())

    # The slug the author typed is not the plan's id, and self-review says which one is.
    decide("phase-split", "2026-12-26-pages", "ask: its own")
    decide("tier", "2026-12-26-pages", "a gate every caller relies on")
    said = review()
    for prefix in ("phase-split", "tier"):
        wrong = f"{prefix}-2026-12-26-pages-p2"
        assert f"{wrong} does not count: this plan's id is {printed[1]}." in said
    decide("phase-split", printed[1], "ask: its own")
    decide("tier", printed[1], "a gate every caller relies on")
    said = review()
    assert "phase 2 is agentic phase #2" not in said
    assert "phase 2 declares tier: hard" not in said


def test_letting_a_leftover_stand_says_what_it_still_needs() -> None:
    now = datetime(2026, 12, 26).isoformat()
    made = [
        JournalEntry(kind="finding", scope="spec", id="n1", created=now, title="t", state="open"),
        JournalEntry(kind="finding", scope="spec", id="n1-out", created=now, title="t",
                     state="open", out_of_scope=True, resolves="n1"),
    ]  # fmt: skip
    said = "\n".join(leftover_lines("spec", "s", made))
    assert "tracking issue" in said and "--tracked-by" in said
    assert "does not approve a new issue" in said
    assert leftover_lines("spec", "s", []) == []
