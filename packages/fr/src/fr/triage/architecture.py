"""The architecture page, `fr triage architecture render` (spec 2026-10-05-triage-pages-goal,
R6, §E; wave-driver R11, R16; 2026-12-batch-origins-freshness R8-R16).

The page answers "What is the system, and where does it hurt?": a **summary** (source
lines then and now, the share of lines a subsystem covers, and the three subsystems with
the most open defects), the **subsystem cards** with **Other** (the open issues no subsystem
takes, by theme, and the files no subsystem matches, by directory), the **size table**, the
**definition changes**, and the authored fragments where the manifest places them
(`fr.triage.fragments`, shared by every page that takes them). It reads, from the scope's state
directory: `facts.json`, `judgements.yaml`, `subsystems.yaml` (optional), the definition
record (`fr.triage.definitions`), `architecture/manifest.yaml` (optional) and the fragments
it names.

Everything measured comes from a read: line counts from `git ls-tree` and `git grep` at
each commit (through `fr.triage.gitseam`, the one module that starts processes), each
measurement naming its commit. A figure that was not measured is an em dash, never a zero.
Lines are counted as `git grep -c ''` counts them (every `\\n`-terminated line, plus a
last unterminated one) over regular text files the subsystem's globs match; binary files,
symlinks and submodules are not counted.

A `Measurement` is taken under one set of definitions and is never shown under another:
the command measures again, or shows dashes. Every Definition-changes figure is the stored
entry's, never a new measurement.

The waves, the operator actions, filings per day, where the issues came from and the
snapshot timeline are not here: `MOVED` names the page that owns each now.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from fr.triage.components import REPORT_CSS, Linker, show_all, unique_id, when
from fr.triage.definitions import (
    OTHER,
    Definitions,
    Effect,
    Moved,
    Record,
    canonical,
    change,
    matched,
    theme_owners,
    unmatched,
)
from fr.triage.errors import TriageError
from fr.triage.fragments import Resolved, splice
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import Facts, Issue, Judgements
from fr.triage.records import esc, forge_records, issue_title
from fr.triage.render import plural, share
from fr.triage.shell import Source, page_shell

DASH = "—"
SUBSYSTEMS_FILE = "subsystems.yaml"
UNDATED = "Authorship date not recorded"
NOT_JUDGED = "not judged"
NO_THEME = "no theme"
ROOT_DIR = "(repo root)"
DIR_DEPTH = 5  # a file deeper than this is counted under its fifth-level directory
DIRS_SHOWN = 10

# The generated sections, in the default order; fragments interleave where the manifest says.
GENERATED = ("summary", "subsystems", "size-table", "definition-changes")

# Sections an older manifest may still name that another page owns now (R6).
MOVED = {
    "waves": "overview",
    "operator-actions": "overview",
    "filings-per-day": "origins",
    "origin-counts": "origins",
    "timeline": "history",
}


# ------------------------------------------------------------------ subsystems


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Subsystem(_Strict):
    name: str = Field(min_length=1)
    path: list[str] = Field(min_length=1)  # globs; `*` spans `/`
    then_ref: str = Field(min_length=1)  # the git ref "then" is measured at
    themes: list[str] = []  # judgement themes that place an open issue here


class Subsystems(_Strict):
    subsystems: list[Subsystem] = []


def load_subsystems(path: Path) -> Subsystems:
    """`subsystems.yaml`; absent is no subsystems, a bad one is refused with *path*: so are
    two subsystems with one name and one named `Other`."""
    if not path.exists():
        return Subsystems()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        loaded = Subsystems.model_validate(raw)
    except (yaml.YAMLError, OSError, ValueError) as exc:
        raise TriageError(f"{path}: not a valid subsystems.yaml: {exc}") from exc
    names = Counter(s.name for s in loaded.subsystems)
    twice = sorted(n for n, k in names.items() if k > 1)
    if twice:
        raise TriageError(f"{path}: two subsystems are named {', '.join(twice)}")
    if OTHER in names:
        raise TriageError(f"{path}: no subsystem may be named {OTHER}; the page uses it")
    return loaded


@dataclass(frozen=True)
class Measure:
    """One measurement: *lines* across *files* at the commit *ref* names."""

    ref: str
    commit: str
    files: int
    lines: int


@dataclass(frozen=True)
class Measured:
    """A subsystem's two measurements; None is a figure that could not be taken."""

    then: Measure | None
    now: Measure | None


@dataclass(frozen=True)
class Folder:
    """The files no subsystem matches in one directory (at most `DIR_DEPTH` levels)."""

    path: str
    files: int
    lines: int


@dataclass(frozen=True)
class Residual:
    """Other's files: *then* only when every subsystem has one `then_ref`; *folders* at
    the now commit, most lines first."""

    then: Measure | None
    now: Measure | None
    folders: tuple[Folder, ...]


@dataclass(frozen=True)
class Measurement:
    """One measurement of the code, taken at *taken_at* under *definitions* (canonical):
    each subsystem's two figures, the residual, every text file at the now commit (*total*)
    and that commit's line counts (*counts*), from which a definition change's effect is
    worked out without another git process. *failed* says, per ref git gave nothing for, why."""

    taken_at: datetime
    definitions: Definitions
    subsystems: Mapping[str, Measured]
    residual: Residual
    total: Measure | None  # None: git could not count the now commit
    counts: Mapping[str, int]
    failed: tuple[str, ...] = ()

    @property
    def dated(self) -> datetime | None:
        """When it was taken; None when git gave no figure at all."""
        figures = [m for ms in self.subsystems.values() for m in (ms.then, ms.now)]
        return self.taken_at if self.total or any(figures) else None


@dataclass(frozen=True)
class _Tree:
    """The text files of the commit *ref* named, with their line counts."""

    ref: str
    commit: str
    counts: Mapping[str, int]

    def sized(self, names: Collection[str]) -> Measure:
        lines = sum(self.counts[n] for n in names)
        return Measure(ref=self.ref, commit=self.commit, files=len(names), lines=lines)

    def held(self, globs: Sequence[str]) -> Measure | None:
        """What *globs* match; None when nothing does (a dash, not a zero)."""
        names = matched(self.counts, globs)
        return self.sized(names) if names else None


def _tree(checkout: Checkout, ref: str) -> _Tree | str:
    """*ref*'s tree, or why git could not give its figures exactly: a dash, never a guess."""
    commit = checkout.short_rev(ref)
    if commit is None:
        return f"{ref} names no commit in {checkout.path}"
    try:
        return _Tree(ref, commit, checkout.line_counts_at(commit))
    except (GitError, UnicodeError) as exc:
        return f"{ref}: {exc}"


def _shown(path: str) -> str:
    """A git path as text a page can hold: a byte that is not UTF-8 shows as `\\xNN`."""
    return os.fsencode(path).decode("utf-8", "backslashreplace")


def _folder(path: str) -> str:
    parts = path.split("/")[:-1]
    return "/".join(parts[:DIR_DEPTH]) if parts else ROOT_DIR


def _folders(tree: _Tree, names: Sequence[str]) -> tuple[Folder, ...]:
    files: Counter[str] = Counter()
    lines: Counter[str] = Counter()
    for name in names:
        files[_folder(name)] += 1
        lines[_folder(name)] += tree.counts[name]
    return tuple(
        Folder(path, files[path], lines[path])
        for path in sorted(files, key=lambda p: (-lines[p], p))
    )


def measure(
    checkout: Checkout, subsystems: Subsystems, *, now_ref: str, at: datetime
) -> Measurement:
    """Each subsystem at its own `then_ref` and at *now_ref*, the residual and the totals:
    each ref is resolved once and each commit counted once."""
    subs = subsystems.subsystems
    globs = [s.path for s in subs]
    then_refs = {s.then_ref for s in subs}
    read = {ref: _tree(checkout, ref) for ref in dict.fromkeys([*sorted(then_refs), now_ref])}
    trees = {ref: tree for ref, tree in read.items() if isinstance(tree, _Tree)}
    now = trees.get(now_ref)
    then = trees.get(next(iter(then_refs))) if len(then_refs) == 1 else None
    rest = unmatched(now.counts, globs) if now else []
    return Measurement(
        taken_at=at,
        definitions=canonical(subs),
        subsystems={
            s.name: Measured(
                then=trees[s.then_ref].held(s.path) if s.then_ref in trees else None,
                now=now.held(s.path) if now else None,
            )
            for s in subs
        },
        residual=Residual(
            then=then.sized(unmatched(then.counts, globs)) if then else None,
            now=now.sized(rest) if now else None,
            folders=_folders(now, rest) if now else (),
        ),
        total=now.sized(now.counts) if now else None,
        counts=now.counts if now else {},
        failed=tuple(tree for tree in read.values() if isinstance(tree, str)),
    )


# ------------------------------------------------------------------------- page

CSS = (
    REPORT_CSS
    + """
.figures { display: flex; flex-wrap: wrap; gap: 10px; }
.figure { flex: 1 1 150px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 8px; padding: 8px 12px; }
.figure b { display: block; font: 500 1.5rem var(--mono); }
.figure small { display: block; color: var(--muted); font-size: .75rem; }
.hurts { margin: 12px 0 0; padding-left: 20px; }
.hurts li { margin: 2px 0; }
.grid-cards { display: grid; gap: 12px;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); }
article.subsystem { background: var(--surface); border: 1px solid var(--line);
  border-radius: 8px; padding: 10px 14px; min-width: 0; overflow-wrap: anywhere; }
article.subsystem h3 { margin: 0 0 4px; }
article.subsystem ul { margin: 6px 0 0; padding-left: 18px; font-size: .85rem; }
article.subsystem.other { grid-column: 1 / -1; }
.other-parts { display: grid; gap: 4px 28px;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); }
.other-parts h4 { margin: 8px 0 4px; font-size: .9rem; }
details.theme { border-top: 1px solid var(--line); }
details.theme > summary { cursor: pointer; padding: 5px 0; font-size: .9rem; }
details.theme > summary .count { font: 500 .8rem var(--mono); color: var(--muted);
  margin-left: 6px; }
article.subsystem ul.cards { list-style: none; padding: 0; }
article.subsystem ul.cards li { display: flex; justify-content: space-between; gap: 12px;
  padding: 4px 0; border-bottom: 1px solid var(--line); }
article.subsystem ul.cards li .v { font-family: var(--mono); white-space: nowrap; }
.bar-row { display: grid; grid-template-columns: 7.5em 1fr 4em; gap: 8px; align-items: center;
  font-size: .8rem; margin: 3px 0; }
.bar-row .track { background: var(--ground); border-radius: 3px; height: 10px; }
.bar-row .fill { background: var(--accent); height: 10px; border-radius: 3px; }
.bar-row .fill.then { background: var(--sev-4); }
.bar-row .v { font-family: var(--mono); text-align: right; }
article.change { background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
  padding: 10px 14px; margin: 10px 0; overflow-wrap: anywhere; }
article.change h3 { margin: 0 0 4px; font: 500 .95rem var(--mono); }
article.change ul { margin: 4px 0 8px; padding-left: 18px; font-size: .88rem; }
article.change table { min-width: 0; }
#size-table td code { white-space: nowrap; }
article.change th, article.change td.n { white-space: nowrap; }
@media (max-width: 480px) {
  article.change { padding: 8px 10px; }
  article.change th, article.change td { padding: 5px 4px; }
}
"""
)


def _delta(a: int | None, b: int | None) -> str:
    return DASH if a is None or b is None else f"{b - a:+d}"


def _num(n: int | None) -> str:
    return DASH if n is None else str(int(n))


def _place(facts: Facts, judgements: Judgements, subsystems: Subsystems) -> dict[str, list[Issue]]:
    """Open issues by subsystem name; an issue whose theme maps to none (or that is not
    judged) is under `Other`. Never dropped."""
    by_theme = theme_owners(subsystems.subsystems)
    placed: dict[str, list[Issue]] = {s.name: [] for s in subsystems.subsystems}
    placed[OTHER] = []
    for issue in facts.issues:
        if issue.state != "open":
            continue
        judged = judgements.issues.get(issue.key)
        placed[by_theme.get(judged.theme if judged else "", OTHER)].append(issue)
    return placed


def _bar(label: str, m: Measure | None, scale: int) -> str:
    if m is None:
        return (
            f'<div class="bar-row"><span>{esc(label)}</span><div class="track"></div>'
            f'<span class="v">{DASH}</span></div>'
        )
    width = 100.0 * m.lines / scale if scale else 0.0
    cls = "fill then" if label == "then" else "fill"
    return (
        f'<div class="bar-row"><span>{esc(label)} <code>{esc(m.commit)}</code></span>'
        f'<div class="track"><div class="{cls}" data-lines="{m.lines}" '
        f'style="width:{width:.1f}%"></div></div><span class="v">{m.lines}</span></div>'
    )


def _items(issues: Sequence[Issue], linker: Linker) -> str:
    return "".join(
        f'<li data-issue="{esc(i.key)}">{linker.key_link(i.key, url=i.url)} '
        f"{issue_title(i.title)}</li>"
        for i in issues
    )


def _by_theme(issues: Sequence[Issue], judgements: Judgements) -> list[tuple[str, list[Issue]]]:
    """Other's issues by judgement theme, `not judged` and `no theme` apart: most issues
    first, ties by name."""
    groups: dict[str, list[Issue]] = {}
    for issue in issues:
        judged = judgements.issues.get(issue.key)
        label = NOT_JUDGED if judged is None else (judged.theme or NO_THEME)
        groups.setdefault(label, []).append(issue)
    return sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))


def _other_issues(issues: Sequence[Issue], judgements: Judgements, linker: Linker) -> str:
    if not issues:
        return '<p class="quiet">No open issue is under Other.</p>'
    used: set[str] = set()
    groups = []
    for label, members in _by_theme(issues, judgements):
        anchor = unique_id(f"other-theme-{_slug(label) or 'theme'}", used)
        groups.append(
            f'<details class="theme" id="{esc(anchor)}" data-theme="{esc(label)}" '
            f'data-remember><summary>{esc(label)}<span class="count">{len(members)}</span>'
            f"</summary><ul>{_items(members, linker)}</ul></details>"
        )
    return f'<p class="src">{plural(len(issues), "open issue")}, by theme</p>{"".join(groups)}'


def _other_files(measurement: Measurement | None) -> str:
    rest = measurement.residual.now if measurement else None
    if measurement is None or rest is None:
        return '<p class="quiet" data-other-files="not-measured">files not measured</p>'
    if not rest.files:
        return (
            f'<p class="quiet">Every text file at <code>{esc(rest.commit)}</code> is in a '
            "subsystem.</p>"
        )
    rows = [
        f'<li data-dir="{esc(_shown(f.path))}"><code>{esc(_shown(f.path))}</code>'
        f'<span class="v">{plural(f.files, "file")} · {plural(f.lines, "line")}</span></li>'
        for f in measurement.residual.folders
    ]
    return (
        f'<p class="src">{plural(rest.files, "file")}, {plural(rest.lines, "line")} at '
        f"<code>{esc(rest.ref)}@{esc(rest.commit)}</code>, by directory (at most "
        f"{DIR_DEPTH} levels), most lines first</p>"
        f"{show_all(rows, DIRS_SHOWN, 'other-dirs-all')}"
    )


def _other_card(
    issues: Sequence[Issue],
    judgements: Judgements,
    measurement: Measurement | None,
    linker: Linker,
) -> str:
    """Other across the grid's width: its open issues by theme and the files no subsystem
    matches by directory. Left out only when there is no Other issue and a measurement
    found no unmatched file."""
    rest = measurement.residual.now if measurement else None
    if not issues and rest is not None and not rest.files:
        return ""
    return (
        f'<article class="subsystem other" id="subsystem-other" data-subsystem="{OTHER}">'
        f'<h3>{OTHER}</h3><div class="other-parts">'
        f'<div class="other-issues"><h4>Open issues no subsystem takes</h4>'
        f"{_other_issues(issues, judgements, linker)}</div>"
        f'<div class="other-files"><h4>Files no subsystem matches</h4>'
        f"{_other_files(measurement)}</div></div></article>"
    )


def _subsystems(
    facts: Facts,
    judgements: Judgements,
    subsystems: Subsystems,
    measurement: Measurement | None,
    linker: Linker,
) -> str:
    placed = _place(facts, judgements, subsystems)
    measured = measurement.subsystems if measurement else {}
    lines = [m.lines for ms in measured.values() for m in (ms.then, ms.now) if m is not None]
    scale = max(lines, default=0)
    cards = []
    for sub in subsystems.subsystems:
        issues = placed[sub.name]
        ms = measured.get(sub.name)
        body = f'<p class="src">{esc(", ".join(sub.path))}</p>'
        body += _bar("then", ms.then if ms else None, scale)
        body += _bar("now", ms.now if ms else None, scale)
        cards.append(
            f'<article class="subsystem" id="subsystem-{esc(_slug(sub.name))}" '
            f'data-subsystem="{esc(sub.name)}"><h3>{esc(sub.name)}</h3>'
            f'{body}<p class="src">{plural(len(issues), "open issue")}</p>'
            f"<ul>{_items(issues, linker)}</ul></article>"
        )
    cards.append(_other_card(placed[OTHER], judgements, measurement, linker))
    lede = (
        ""
        if subsystems.subsystems
        else '<p class="lede">No subsystem is defined: every open issue is under Other.</p>'
    )
    return (
        f'<section id="subsystems"><h2>Subsystems</h2>{lede}'
        f'<div class="grid-cards">{"".join(cards)}</div></section>'
    )


def _commits(ms: Measured | None) -> str:
    if ms is None:
        return DASH
    then = f"{ms.then.ref}@{ms.then.commit}" if ms.then else DASH
    now = f"{ms.now.ref}@{ms.now.commit}" if ms.now else DASH
    return f"{then} → {now}"


def _row(name: str, ms: Measured | None) -> str:
    then = ms.then if ms else None
    now = ms.now if ms else None
    return (
        f'<tr data-subsystem="{esc(name)}"><td>{esc(name)}</td>'
        f'<td class="n">{_num(then.files if then else None)}</td>'
        f'<td class="n">{_num(now.files if now else None)}</td>'
        f'<td class="n">{_num(then.lines if then else None)}</td>'
        f'<td class="n">{_num(now.lines if now else None)}</td>'
        f'<td class="n">{_delta(then.lines if then else None, now.lines if now else None)}</td>'
        f"<td><code>{esc(_commits(ms))}</code></td></tr>"
    )


def _size_table(subsystems: Subsystems, measurement: Measurement | None) -> str:
    measured = measurement.subsystems if measurement else {}
    rows = [_row(s.name, measured.get(s.name)) for s in subsystems.subsystems]
    if subsystems.subsystems or measurement:
        residual = measurement.residual if measurement else None
        rows.append(_row(OTHER, Measured(residual.then, residual.now) if residual else None))
    cols = ("Subsystem", "Files then", "Files now", "Lines then", "Lines now", "Change", "Commits")
    head = "".join(
        f'<th class="n">{c}</th>' if 0 < i < 6 else f"<th>{c}</th>" for i, c in enumerate(cols)
    )
    body = "".join(rows) or f'<tr><td colspan="7">{DASH} no subsystem is defined</td></tr>'
    return (
        '<section id="size-table"><h2>Size</h2><p class="src">Lines: every line of every text file '
        "matched by the subsystem's globs; binary files, symlinks and submodules are not "
        "counted; a moved file moves its lines between subsystems. Counted with "
        "<code>git ls-tree</code> and <code>git grep</code> at the commits named; "
        f"{DASH} is a figure that could not be measured. Other is the files no subsystem "
        "matches; its then figures are measured only when every subsystem has the same "
        "then_ref.</p>"
        '<p class="src" data-growth>Change compares two commits under one set of definitions, '
        "today's, so a redefinition is never growth: what a redefinition moved is under "
        '<a href="#definition-changes">Definition changes</a>.</p>'
        f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
        "</div></section>"
    )


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _defects(issues: Sequence[Issue], judgements: Judgements) -> int:
    return sum(1 for i in issues if (j := judgements.issues.get(i.key)) and j.kind == "defect")


def _hurts(placed: Mapping[str, Sequence[Issue]], judgements: Judgements) -> list[str]:
    """The three subsystems with the most open `kind: defect` issues (ties: most open
    issues, then name); a subsystem with no open defect is not listed."""
    ranked = sorted(
        ((_defects(v, judgements), len(v), k) for k, v in placed.items()),
        key=lambda t: (-t[0], -t[1], t[2]),
    )
    return [k for n, _, k in ranked if n][:3]


def _coverage(measurement: Measurement | None) -> str:
    """The share of text lines at the now commit that a subsystem's globs match."""
    if measurement is None:
        return DASH
    total, rest = measurement.total, measurement.residual.now
    if total is None or rest is None:
        return DASH
    return share(total.lines - rest.lines, total.lines)


def _summary(
    facts: Facts,
    judgements: Judgements,
    subsystems: Subsystems,
    measurement: Measurement | None,
) -> str:
    measured = measurement.subsystems.values() if measurement else ()
    then = [m.then.lines for m in measured if m.then is not None]
    now = [m.now.lines for m in measured if m.now is not None]
    figures = [
        ("lines then", _num(sum(then) if then else None), "git, at each subsystem's then_ref"),
        ("lines now", _num(sum(now) if now else None), "git, at the now ref"),
        ("in a subsystem", _coverage(measurement), "of the text lines at the now ref"),
    ]
    cells = "".join(
        f'<div class="figure" data-figure="{esc(name)}"><b>{esc(value)}</b>'
        f"<span>{esc(name)}</span><small>{esc(src)}</small></div>"
        for name, value, src in figures
    )
    placed = _place(facts, judgements, subsystems)
    worst = _hurts(placed, judgements)
    if worst:
        items = "".join(
            f'<li><a href="#subsystem-{esc(_slug(name))}">{esc(name)}</a> '
            f"{plural(_defects(placed[name], judgements), 'open defect')}</li>"
            for name in worst
        )
        hurts = f'<h3>Where it hurts</h3><ol class="hurts">{items}</ol>'
    else:
        hurts = (
            '<h3>Where it hurts</h3><p class="quiet">No open defect is placed in a subsystem.</p>'
        )
    return (
        f'<section id="summary"><h2>Summary</h2><div class="figures">{cells}</div>{hurts}</section>'
    )


# ------------------------------------------------------------ definition changes


def definitions_source(record: Record, current: Definitions | None) -> datetime | str:
    """The `definitions` source (R14): when the *current* definitions were recorded; None is
    no subsystems.yaml."""
    if current is None:
        return "none"
    if record.unreadable:
        return "unreadable"
    latest = record.latest
    if latest is None or latest.definitions != current:
        return "not recorded yet"
    return latest.recorded_at


def _what(eff: Effect, definitions: Definitions) -> str:
    diff = change(eff.previous, definitions)
    items = [f"<li>added <b>{esc(n)}</b></li>" for n in diff.added]
    items += [f"<li>removed <b>{esc(n)}</b></li>" for n in diff.removed]
    items += [f"<li><b>{esc(n)}</b>: {esc('; '.join(what))}</li>" for n, what in diff.changed]
    return f'<ul class="what">{"".join(items)}</ul>'


def _moved(row: Moved) -> int:
    """The lines a redefinition alone moved into (+) or out of (−) *row*; a side that does
    not define it holds none."""
    return (row.after.lines if row.after else 0) - (row.before.lines if row.before else 0)


def _effect(eff: Effect) -> str:
    rows = "".join(
        f'<tr data-name="{esc(r.name)}"><td>{esc(r.name)}</td>'
        f'<td class="n">{_num(r.before.files if r.before else None)} → '
        f"{_num(r.after.files if r.after else None)}</td>"
        f'<td class="n">{_num(r.before.lines if r.before else None)} → '
        f"{_num(r.after.lines if r.after else None)}</td>"
        f'<td class="n">{_moved(r):+d}</td></tr>'
        for r in eff.rows
    )
    cols = ("Subsystem", "Files", "Lines", "Change")
    head = "".join(f'<th class="n">{c}</th>' if i else f"<th>{c}</th>" for i, c in enumerate(cols))
    return (
        f'<p class="src">At <code>{esc(eff.ref)}@{esc(eff.commit)}</code>, before → after the '
        f"change: what redefinition alone moved ({DASH}: not defined on that side).</p>"
        f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody>'
        "</table></div>"
    )


def _definition_changes(
    record: Record, current: Definitions | None, measurement: Measurement | None
) -> str:
    """The record as it stands (R13): every figure is the stored entry's. *current* is None
    without a subsystems.yaml, which hides no entry."""
    changes = [(e, e.effect) for e in reversed(record.entries) if e.effect is not None]
    says = [
        f'<p class="lede" data-unreadable="{esc(name)}">{esc(name)} cannot be read '
        f"({esc(why)}), so what it changed is not known. Nothing is recorded until the file is "
        "restored or removed.</p>"
        for name, why in record.unreadable
    ]
    if current is None:
        says.append('<p class="lede">No subsystems.yaml, so there are no definitions now.</p>')
    if record.entries:
        measured = (
            " Each change was measured once, when it was recorded, and is never measured again."
            if changes
            else ""
        )
        first = esc(when(record.entries[0].recorded_at))
        since = (
            f"The oldest entry that can be read is from {first}."
            if record.unreadable
            else f"Changes are recorded since {first}; earlier changes are not known."
        )
        says.append(f'<p class="lede">{since}{measured}</p>')
    elif not record.unreadable:
        says.append('<p class="lede">No definitions are recorded yet.</p>')
    latest = record.latest
    if current is not None and latest is not None and not record.unreadable:
        if latest.definitions != current:
            why = (
                "the change could not be written yet; the next render tries again"
                if measurement and measurement.total
                else "the effect is not measured yet. The next render that can measure the now "
                "commit records it"
            )
            says.append(
                '<p class="lede" data-pending>The definitions changed since the last record; '
                f"{why}.</p>"
            )
        elif not changes:
            says.append(
                '<p class="lede">No change since then: '
                f"{plural(len(latest.definitions), 'subsystem')} as first recorded.</p>"
            )
    cards = [
        f'<article class="change" data-entry="{esc(e.name)}"><h3>'
        f'<time datetime="{e.recorded_at.strftime("%Y-%m-%dT%H:%M:%SZ")}">'
        f"{esc(when(e.recorded_at))}</time></h3>{_what(eff, e.definitions)}{_effect(eff)}</article>"
        for e, eff in changes
    ]
    return (
        '<section id="definition-changes"><h2>Definition changes</h2>'
        f"{''.join(says)}{''.join(cards)}</section>"
    )


def render_architecture(
    facts: Facts,
    judgements: Judgements,
    *,
    subsystems: Subsystems,
    measurement: Measurement | None,
    resolved: Resolved,
    record: Record = Record(),  # noqa: B008 - frozen and empty
    defined: bool = True,
    notes: Sequence[str] = (),
    present: Sequence[str] = ("architecture",),
    rendered_at: datetime | None = None,
) -> str:
    """The page: same inputs, same bytes. The generated sections and the authored fragments
    in the order *resolved* (the manifest) gives, a fragment exactly where it is listed;
    *rendered_at* is the moment the masthead states (triage-pages-ux R5). *measurement* is
    None when nothing was measured; *defined* is whether there is a subsystems.yaml.
    Each open issue's key opens it in the inspector (spec 2026-12-batch-triage-interactions
    R2)."""
    linker, records = forge_records(facts, judgements, issues_link="issues" in present)
    current = canonical(subsystems.subsystems) if defined else None
    generated = {
        "summary": lambda: _summary(facts, judgements, subsystems, measurement),
        "subsystems": lambda: _subsystems(facts, judgements, subsystems, measurement, linker),
        "size-table": lambda: _size_table(subsystems, measurement),
        "definition-changes": lambda: _definition_changes(record, current, measurement),
    }
    return page_shell(
        "architecture",
        scope=facts.scope,
        present=present,
        sources=[
            Source("forge facts", facts.collected_at),
            Source("code measured", measurement.dated if measurement else None),
            Source("definitions", definitions_source(record, current)),
            Source("rendered", rendered_at),
        ],
        command="fr triage architecture render",
        body="\n".join(splice(resolved, generated, undated=UNDATED)),
        notes=notes,
        css=CSS,
        records=records,
    )
