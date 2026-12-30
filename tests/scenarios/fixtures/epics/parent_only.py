"""The forge half of epic-parent-only: the chart at argv[1] has no sub-feature. Preview, decline,
create the parent alone, refuse it once a child exists, then publish the child to that parent."""

import subprocess
import sys
from pathlib import Path

from fr.cli import app
from fr.epic.index import find_index
from fr.issue_relations import QualifiedIssue
from recording_forge import RecordingForge
from typer.testing import CliRunner

REPO = "example-org/widgets"
forge = RecordingForge(REPO).install()
chart = Path(sys.argv[1])


def run(*args, code=0):
    result = CliRunner().invoke(app, list(args))
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == code, (args, result.exit_code, result.output)
    return result.output


preview = run("epic", "publish", "roadmap", "--parent-only")
assert "create parent issue" in preview and "initialize parent index" in preview, preview
assert "run again with --yes" in preview and forge.writes() == []

# The operator keeps the chart unpublished: the skill records the choice, and nothing is filed.
run(
    "journal", "add", "--scope", "epic", "--slug", "roadmap", "--kind", "discovery",
    "--id", "parent-unpublished", "--title", "Keep roadmap unpublished",
    "--body", "The operator keeps the chart unpublished until it is split.",
)  # fmt: skip
assert forge.writes() == [] and not forge.issues

# Later the operator asks for the parent after all.
run("epic", "publish", "roadmap", "--parent-only", "--yes")
assert [event for event, _ in forge.writes()] == ["create", "edit"], forge.writes()
parent = max(forge.issues)
block = find_index(forge.issues[parent]["body"], "roadmap")
assert block and block.data.sub_features == (), forge.issues[parent]["body"]
assert f"issue: {REPO}#{parent}" in chart.read_text()
run("epic", "check", "roadmap")
assert "awaiting design" in run("epic", "status", "roadmap", "--offline")

head = "|----|------|-------|-------|--------|\n"
chart.write_text(chart.read_text().replace(head, head + "| S1 | roadmap-one | | | The plan. |\n"))
subprocess.run(["git", "commit", "-qam", "chore(s): split"], check=True)
before = forge.writes()
refused = run("epic", "publish", "roadmap", "--parent-only", "--yes", code=2)
assert "--parent-only refuses roadmap" in refused and "S1" in refused, refused
assert forge.writes() == before

preview = run("epic", "publish", "roadmap")
assert "create S1 issue" in preview and "create parent issue" not in preview, preview
run("epic", "publish", "roadmap", "--yes")
child = max(forge.issues)
assert [n for n, row in forge.issues.items() if row["title"] == "Roadmap"] == [parent]
assert forge.parents[QualifiedIssue(REPO, child)] == QualifiedIssue(REPO, parent)
assert find_index(forge.issues[parent]["body"], "roadmap").data.sub_features[0].issue == f"#{child}"
run("epic", "check", "roadmap")
print("ok: epic-parent-only forge half", forge.writes())
