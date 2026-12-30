"""Run the installed app against a recording issue store, never an external forge."""

import sys
from pathlib import Path

from fr.apply import apply
from fr.cli import app
from fr.diff import Diff, IssueStateChange
from fr.epic.guards import admission_refusal
from fr.issue_relations import QualifiedIssue
from fr.run.deliver import refuse_parent_closes
from fr.run.verdict import RunRefusal
from fr.triage.model import TriageConfig
from recording_forge import RecordingForge
from typer.testing import CliRunner

REPO = "example/payments"


def run(*args, code=0):
    result = CliRunner().invoke(app, ["epic", *args])
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == code, (args, result.exit_code, result.output)
    return result.output


# The remote in quiet is a disposable bare repo on disk; only its web identity is simulated.
forge = RecordingForge(REPO).install()
if sys.argv[1:] == ["quiet"]:
    run("publish", "publication", "--yes")
    run("publish", "publication", "--yes")
    assert forge.writes() == [("create", 1), ("edit", 1)]
    assert "/blob/fr/epics/publication/epic.md" in forge.issues[1]["body"]
    run("check", "publication")

    def save(old, new):
        copy = Path(run("edit", "publication").split()[-1])
        text = copy.read_text()
        assert old in text
        copy.write_text(text.replace(old, new))
        run("save", "publication")

    # A saved edit leaves the issue at an earlier saved chart: a refresh, not drift.
    issue = forge.issues[1]
    issue["body"] = "Note above.\n\n" + issue["body"] + "\nNote below."
    save("## Brief\n", "## Brief\nA second brief.\n")
    assert "index-behind" in run("check", "publication", code=1)
    before = forge.writes()
    assert "holds the saved chart of" in run("publish", "publication")
    assert before == forge.writes()
    run("publish", "publication", "--yes")
    assert forge.writes() == [*before, ("edit", 1)] and "A second brief." in issue["body"]
    assert issue["body"].startswith("Note above.\n\n") and issue["body"].endswith("\nNote below.")
    run("check", "publication")

    # An outside edit is still refused after the next save, and nothing is written.
    issue["body"] = issue["body"].replace("A second brief.", "Edited online.")
    save("A second brief.", "A third brief.")
    before = forge.writes()
    assert "reconcile" in run("publish", "publication", "--yes", code=2)
    assert before == forge.writes() and "Edited online." in issue["body"]
    sys.exit(0)

publish = ("publish", "demo", "--yes")
assert "--yes" in run("publish", "demo") and not forge.writes()
hook = Path(".git/hooks/pre-commit")
with hook.open("x") as f:
    f.write("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
try:
    assert f"{REPO}#1" in run(*publish, code=2)
finally:
    hook.unlink()
assert forge.writes() == [("create", 1)]
forge.issues[1]["body"] += "\nAuthor note."
forge.edit_issue_state(REPO, 1, state="CLOSED", reason="completed")
run(*publish)
first = forge.writes()
run(*publish)
assert first == forge.writes()
assert [n for op, n in first if op == "create"] == [1, 2, 3]
assert [n for op, n in first if op == "attach"] == [2, 3]
assert [n for op, n in first if op == "edit"] == [1]
assert {"children", "parent"} <= {op for op, _ in forge.events}
run("check", "demo")
parent = forge.issues[1]
assert "Author note." in parent["body"] and parent["state"] == "CLOSED"
child = QualifiedIssue(REPO, 2)
del forge.parents[child]
assert str(child) in run("check", code=1)
run(*publish)
assert forge.parents[child] == QualifiedIssue(REPO, 1)


# An explicit close on an ordinary child is allowed; its parent is never closed by it.
def close(number):
    return apply(Diff((IssueStateChange(REPO, number, "CLOSED"),)), forge)


parent["state"] = "OPEN"
policy = TriageConfig()
saved = forge.issues[2]
forge.issues[2] = {**saved, "body": parent["body"]}
assert "index" in admission_refusal(forge, REPO, 2, config=policy, viewer="operator")
forge.issues[2]["author"] = {"login": "outside"}
assert not admission_refusal(forge, REPO, 2, config=policy, viewer="operator")
forge.issues[2] = saved
before = forge.writes()
assert close(1).failures and before == forge.writes()
try:
    refuse_parent_closes(Path.cwd(), f"Closes {REPO}#1", forge)
except RunRefusal as exc:
    assert "Refs example/payments#1" in exc.lines[0].text
    assert all(f"#{n}" in exc.lines[0].text for n in (2, 3))
else:
    raise AssertionError("live PR would close the parent")
refuse_parent_closes(Path.cwd(), f"Refs {REPO}#1\nCloses #2", forge)
assert not close(2).failures and close(1).failures
assert not close(3).failures and parent["state"] == "OPEN"
assert "select a child" in admission_refusal(forge, REPO, 1)
refuse_parent_closes(Path.cwd(), f"Closes {REPO}#1", forge)
assert not close(1).failures and parent["state"] == "CLOSED"
print("ok: epic-close-invariant")

parent["body"] = parent["body"].replace("One brief paragraph.", "Edited online.")
before = forge.writes()
assert "reconcile" in run("check", "demo", code=1)
assert "reconcile" in run(*publish, code=2)
assert before == forge.writes()
run("check", "demo", "--offline")
print("ok: epic publication, interruption, recovery, links and drift", forge.writes())
