"""A placement branch in the old quiet layout, with its product, written in one go by
`git fast-import` (spec 2026-12-12-fr-branch-layout, phase 4). Dates are given, so a merge and
what froze at it are facts of the fixture."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT as FR

ACC = "docs/acceptance"
T0 = 1_796_000_000
"""2026-11-30, seconds."""
DAY = 86_400
WHO = "someone <someone@example.com>"
Change = tuple[int, Mapping[str, str | None]]
"""(the commit's date, {path: text, or None to delete it})."""


def git(cwd: Path, *args: str, stdin: bytes | None = None) -> str:
    done = subprocess.run(
        ["git", "-C", str(cwd), *args], input=stdin, capture_output=True, check=True
    )
    return done.stdout.decode("utf-8", "surrogateescape").strip()


def _data(text: str) -> bytes:
    raw = text.encode("utf-8", "surrogateescape")
    return b"data %d\n%s\n" % (len(raw), raw)


def product(repo: Path, merges: Mapping[str, int]) -> dict[str, tuple[str, str, str]]:
    """A product whose `main` merged each branch of *merges* at the date given: branch ->
    (base, head, merge commit)."""
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    out = [f"commit refs/heads/main\nmark :1\ncommitter {WHO} {T0 - 90 * DAY} +0000\n".encode()]
    out += [_data("start"), b"M 100644 inline README.md\n", _data("product")]
    last, mark = 1, 1
    marks: dict[str, tuple[int, int, int]] = {}
    for branch, when in sorted(merges.items(), key=lambda m: m[1]):
        head, merge = mark + 1, mark + 2
        out += [f"commit refs/fixture/{head}\nmark :{head}\ncommitter {WHO} {when - 60} +0000\n"
                .encode(), _data(branch), f"from :{last}\n".encode(),
                f"M 100644 inline {head}.txt\n".encode(), _data(branch)]  # fmt: skip
        out += [f"commit refs/heads/main\nmark :{merge}\ncommitter {WHO} {when} +0000\n".encode(),
                _data(f"merge {branch}"), f"from :{last}\nmerge :{head}\n".encode(),
                f"M 100644 inline {head}.txt\n".encode(), _data(branch)]  # fmt: skip
        marks[branch] = (last, head, merge)
        last = mark = merge
    by_mark = _import(repo, out)
    git(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    for ref in git(repo, "for-each-ref", "--format=%(refname)", "refs/fixture").split():
        git(repo, "update-ref", "-d", ref)
    return {b: (by_mark[a], by_mark[h], by_mark[m]) for b, (a, h, m) in marks.items()}


def _import(repo: Path, script: Sequence[bytes]) -> dict[int, str]:
    marks = repo / ".git" / "marks"
    git(repo, "fast-import", "--quiet", "--force", f"--export-marks={marks}",
        stdin=b"".join(script))  # fmt: skip
    rows = (line.split() for line in marks.read_text().splitlines())
    return {int(mark[1:]): sha for mark, sha in rows}


def commits(repo: Path, ref: str, changes: Sequence[Change], *, parent: str | None = None) -> str:
    """*changes*, one commit each, on *ref* (from *parent*); the last commit."""
    out: list[bytes] = []
    for n, (when, files) in enumerate(changes):
        out.append(f"commit {ref}\nmark :{n + 1}\ncommitter {WHO} {when} +0000\n".encode())
        out.append(_data(f"fr {n}"))
        if n == 0 and parent is not None:
            out.append(f"from {parent}\n".encode())
        for path, text in files.items():
            name = path.encode("utf-8", "surrogateescape")
            if text is None:
                out.append(b'D "%s"\n' % name)
            else:
                out += [b'M 100644 inline "%s"\n' % name, _data(text)]
    _import(repo, out)
    return git(repo, "rev-parse", ref)


def entry(eid: str, when: str = "2026-12-01", scope: str = "plan") -> str:
    """One entry of a journal."""
    return (
        f"\n<!-- fr:journal kind=decision scope={scope} id={eid} created={when}T10:00:00+00:00 "
        f"global=true -->\n### {eid} · decision · {eid}\n\nWhy {eid}.\n"
    )


def journal(slug: str, *ids: str, scope: str = "plan") -> str:
    head = f"<!-- fr:journal-schema=5 -->\n# Journal: {slug}\n"
    return head + "".join(entry(i, scope=scope) for i in ids)


def cursor(branch: str, **emitted: str) -> str:
    gave = "".join(f"      {k}: {v}\n" for k, v in emitted.items())
    return f"run: x\nbranch: {branch}\nsteps:\n  s:\n    state: done\n    emitted:\n{gave}"


def rows(*ids: str, feature: str, changes: str = "") -> str:
    """An acceptance fragment of *feature* with the rows *ids* and the amendments *changes*."""
    each = "".join(
        f"  - id: {i}\n    capability: c {i}\n    acceptance: a {i}\n    origin: []\n"
        f"    levels: {{}}\n    status: walk-owed\n    notes: n\n"
        for i in ids
    )
    said = f"rows:\n{each}" if each else "rows: []\n"
    amended = f"amendments:\n{changes}" if changes else "amendments: []\n"
    return f"schema_version: 2\nfeature: {feature}\nrepo: o/p\n{said}{amended}"


def amendment(row: str, op: str, **fields: str) -> str:
    gave = "".join(f"    {k}: {v}\n" for k, v in fields.items())
    return f"  - row: {row}\n    base: 0\n    why: later\n    op: {op}\n{gave}"


def bookkeeping(
    top: str, branch: str, facts: tuple[str, str, str] | None, *, merged: bool = False
) -> dict[str, str]:
    """What fr kept in the directory *top* of a feature on *branch*."""
    out = {f"{top}/OWNER": f"{branch}\n"}
    if facts is not None:
        out |= {f"{top}/BASE": f"{facts[0]}\n", f"{top}/HEADS": f"{facts[1]}\n"}
        if merged:
            out[f"{top}/merged.yaml"] = record(facts)
    return out


def record(facts: tuple[str, str, str]) -> str:
    return f"- merged: {facts[2]}\n  head: {facts[1]}\n"


X, SPEC, PLAN, RUN = "features/feat__x", "2026-12-02-s", "2026-12-01-p", "2026-12-01-feat-x"
MOVED = f"features/moved__{SPEC}"
MERGES = {"feat/x": T0 + 5 * DAY, f"moved/{SPEC}": T0 + 9 * DAY, "moved/legacy": T0 + 3 * DAY}


def old_branch(
    repo: Path,
    without: Mapping[str, str | None] | None = None,
    copies: Callable[[Mapping[str, str | None]], Mapping[str, str | None]] = dict,
) -> tuple[str, dict[str, tuple[str, str, str]]]:
    """A branch with one of each hard thing: a run apart from its spec and its rows, a journal
    and a usage file that grew after the merge, what was recorded after it, an open feature with
    three versions of a plan, an epic, evidence, and legacy rows amended later. Each file of
    *without* was never as it is here: it always held the text given, or never was (None). *copies*
    makes more features of the files of one commit.
    (tip, facts)."""
    without = without or {}
    facts = product(repo, MERGES)
    plan = f"{FR}/plans/{PLAN}"
    changes: list[Change] = [
            (T0, {"README.md": "read me\n", **bookkeeping(X, "feat/x", facts["feat/x"]),
                  f"{X}/{FR}/runs/{RUN}.yaml": cursor("feat/x", spec=f"{FR}/specs/{SPEC}-design.md",
                                                      plan=plan),
                  f"{X}/{plan}/_meta.yaml": f"spec: {FR}/specs/{SPEC}-design.md\n",
                  f"{X}/{plan}/01.yaml": "draft\n"}),
            (T0 + DAY, {"features/moved__legacy/OWNER": "moved/legacy\n",
                        "features/moved__legacy/BASE": facts["moved/legacy"][0] + "\n",
                        "features/moved__legacy/HEADS": facts["moved/legacy"][1] + "\n",
                        f"features/moved__legacy/{ACC}/features/legacy.yaml":
                            rows("old-row", feature="legacy"),
                        f"features/moved__legacy/{ACC}/evidence/seen.md": "seen\n",
                        f"epics/{FR}/epics/big.md": "# big\n",
                        f"epics/{FR}/journals/epics/big.md": journal("big", "e1")}),
            (T0 + 2 * DAY, {f"{X}/{plan}/01.yaml": "done\n",
                            f"{X}/{FR}/usage/{RUN}.yaml": "usd: 1\n",
                            f"{X}/{FR}/journals/plans/{PLAN}.md": journal(PLAN, "a", "b")}),
            (T0 + 3 * DAY, {**bookkeeping(MOVED, f"moved/{SPEC}", facts[f"moved/{SPEC}"]),
                            f"{MOVED}/{FR}/specs/{SPEC}-design.md": "# the spec\n",
                            f"{MOVED}/{FR}/journals/specs/{SPEC}.md":
                                journal(SPEC, "s1", scope="spec"),
                            f"{MOVED}/{ACC}/features/{SPEC}.yaml": rows("r1", "r2", feature=SPEC)}),
            # feat/x merged on day 5, the spec's directory on day 9
            (T0 + 6 * DAY, {f"{X}/merged.yaml": record(facts["feat/x"]),
                            "features/moved__legacy/merged.yaml": record(facts["moved/legacy"]),
                            f"{X}/{FR}/usage/{RUN}.yaml": "usd: 2\n",
                            f"{X}/{FR}/journals/plans/{PLAN}.md": journal(PLAN, "a", "b", "c")}),
            (T0 + 7 * DAY, {f"ledger/feat__x/{FR}/journals/plans/{PLAN}.md": journal(PLAN, "d"),
                            "ledger/feat__x/gate-passes.yaml": "passes: []\n"}),
            (T0 + 10 * DAY, {f"{MOVED}/merged.yaml": record(facts[f"moved/{SPEC}"]),
                             f"ledger/moved__{SPEC}/{ACC}/features/{SPEC}.yaml":
                                 rows(feature=SPEC, changes=amendment(
                                     "r1", "set-status", status="unwired", notes="seen")),
                             "ledger/moved__legacy/" + f"{ACC}/features/legacy.yaml":
                                 rows(feature="legacy", changes=amendment(
                                     "old-row", "retire", notes="gone"))}),
            *((T0 + (11 + n) * DAY,
               {**bookkeeping("features/feat__open", "feat/open", None),
                f"features/feat__open/{FR}/runs/2026-12-11-feat-open.yaml": cursor("feat/open"),
                f"features/feat__open/{FR}/plans/2026-12-11-open/_meta.yaml":
                    f"spec: null\nn: {n}\n"})
              for n in range(3)),
    ]  # fmt: skip
    out: list[Change] = []
    for when, files in changes:
        given = {p: without.get(p, text) for p, text in files.items()}
        out.append((when, copies({p: text for p, text in given.items() if text is not None})))
    return commits(repo, "refs/heads/fr", out), facts
