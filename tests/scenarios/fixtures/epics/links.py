"""The forge half of epic-links: publish `triage`, a part of the unpublished overview `ops`, on a
recording issue store; then publish `ops`, and `triage`'s index is behind until refreshed."""

import base64
import json
import subprocess

from fr.cli import app
from fr.epic.index import find_index
from recording_forge import RecordingForge
from typer.testing import CliRunner

forge = RecordingForge("example-org/widgets").install()
forge.seed(11, 12)  # triage's children were filed before the chart was published


def run(*args, code=0):
    result = CliRunner().invoke(app, ["epic", *args])
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == code, (args, result.exit_code, result.output)
    return result.output


def git(*args):
    subprocess.run(["git", *args], check=True)


def index(number):
    """The index in issue *number*: its text and its decoded machine line."""
    block = find_index(forge.issues[number]["body"], "triage")
    assert block, f"no index in #{number}"
    *text, data, _ = block.body.split("\n")
    encoded = data.removeprefix("<!-- fr-epic-data: ").removesuffix(" -->")
    return "\n".join(text), json.loads(base64.b64decode(encoded))


run("publish", "triage", "--yes")
parent = max(forge.issues)
text, data = index(parent)
assert "- 3 relationships to charts with no issue, 2 of them prerequisites" in text, text
for name in ("ops", "Operations", "observe", "legacy", "The overview explains the split"):
    assert name not in text and name not in json.dumps(data), name
assert data["links"][0] == {
    "id": "L1", "kind": "part-of", "from": None, "binding": False,
    "epic": None, "child": None, "issue": None,
}  # fmt: skip
assert [(link["id"], link["binding"]) for link in data["links"]] == [
    ("L1", False),
    ("L2", True),
    ("L3", True),
]
run("check", "triage")

run("publish", "ops", "--yes")
overview = max(issue for issue, row in forge.issues.items() if row["title"] == "Operations")
before = forge.writes()
# The default branch still publishes the index as it is, so it stays current until ops's
# number lands there.
run("check", "triage")
git("push", "-q", "origin", "HEAD:main")
git("fetch", "-q", "origin")
stale = run("check", "triage", code=1)
assert "index-behind" in stale and "related chart" in stale and "reconcile" not in stale, stale
assert "update parent index" in run("publish", "triage") and forge.writes() == before

run("publish", "triage", "--yes")
assert forge.writes() == [*before, ("edit", parent)]
text, data = index(parent)
assert f"- L1 · part-of #{overview}: The overview explains the split." in text, text
assert data["links"][0]["epic"] == f"#{overview}"
assert "- 2 relationships to charts with no issue, 2 of them prerequisites" in text, text
run("check", "triage")
assert "nothing to change" in run("publish", "triage")
print("ok: epic-links forge half", forge.writes())
