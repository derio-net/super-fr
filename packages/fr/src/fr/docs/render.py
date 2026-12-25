"""Text and JSON output for `fr docs` (spec 2026-11-11-docs-currency R3, R7; spec
2026-12-batch-reviewed-note-conflicts R9, R11)."""

from __future__ import annotations

import datetime
import json
from collections.abc import Sequence

import yaml

from fr.docs.check import Finding
from fr.docs.model import Page, PageError
from fr.docs.stamps import STAMPS_DIR, Stamp, StampError, latest, shown

_FIXES = (
    "  fix it one of two ways:\n"
    "    - edit the page so it describes the change; or\n"
    f"    - if the page is still true, add a stamp file {STAMPS_DIR}/ does not hold yet:\n"
    f"      {STAMPS_DIR}/<branch-slug>.yaml, with a suffix (-2) when that file exists:\n"
    "        reviewed: {today}\n"
    "        pages:\n"
    '          {page}: "still true after <name what this change did>"\n'
    "    commit the file before you run the check again: the check reads commits.\n"
    "    a file of its own and a note that names the change keep two pull requests from\n"
    "    writing the same file or the same stamp, so they never conflict."
)


def _yaml_key(page: str) -> str:
    """`page` as a YAML mapping key: plain when YAML reads it back as it is, else quoted. A
    page no stamp can name (`parse_stamps` refuses its control character) is only shown."""
    if shown(page) != page:
        return shown(page)
    try:
        plain = yaml.safe_load(f"{page}: x") == {page: "x"}
    except yaml.YAMLError:
        plain = False
    return page if plain else json.dumps(page, ensure_ascii=False)


def findings_text(findings: Sequence[Finding]) -> str:
    """One block per finding; a stale page names the paths, why a stamp of this change does
    not count, and both fixes; every other finding's message carries its own."""
    blocks: list[str] = []
    today = datetime.date.today().isoformat()
    for f in findings:
        if f.kind == "stale":
            lines = [f"stale: {shown(f.page)} covers paths this change touched:"]
            lines += [f"    {shown(p)}" for p in f.paths]
            lines += [f"  {why}" for why in f.notes]
            lines.append(_FIXES.format(today=today, page=_yaml_key(f.page)))
            blocks.append("\n".join(lines))
        elif f.kind == "uncovered":
            blocks.append(f"uncovered: {f.message}")
        else:
            blocks.append(f"{f.kind}: {f.message}")
    return "\n".join(blocks)


def status_text(
    pages: Sequence[Page], errors: Sequence[PageError | StampError], stamps: Sequence[Stamp]
) -> str:
    lines: list[str] = []
    last = latest(pages, stamps)
    for p in pages:
        lines.append(shown(p.path))
        lines.append(f"  covers:   {', '.join(map(shown, p.covers)) if p.covers else '(none)'}")
        lines.append(f"  reviewed: {shown(_reviewed_text(last[p.path]))}")
    lines += [f"{shown(e.path)}: {shown(e.message)}" for e in errors]
    return "\n".join(lines) if lines else "no pages"


def _reviewed(stamp: Stamp | None) -> str | None:
    return None if stamp is None else f"{stamp.date} {stamp.note}"


def _reviewed_text(stamp: Stamp | None) -> str:
    if stamp is None:
        return "(none)"
    where = "" if stamp.file == stamp.page else f" ({stamp.file})"
    return f"{_reviewed(stamp)}{where}"


def status_json(
    pages: Sequence[Page], errors: Sequence[PageError | StampError], stamps: Sequence[Stamp]
) -> str:
    last = latest(pages, stamps)
    data = {
        "pages": [
            {
                "path": p.path,
                "covers": list(p.covers),
                "reviewed": _reviewed(s := last[p.path]),
                "reviewed_in": None if s is None else s.file,
            }
            for p in pages
        ],
        "errors": [{"path": e.path, "message": e.message} for e in errors],
    }
    return json.dumps(data, indent=2)


def stamps_json(stamps: Sequence[Stamp]) -> str:
    return json.dumps([[s.page, s.date, s.note, s.file] for s in stamps])
