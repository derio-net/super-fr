"""Authored fragments, one shared implementation for all four pages (spec
2026-10-05-triage-pages-goal, R9, §C).

A page's `<state>/<page>/manifest.yaml` lists, in order, the generated sections the page
has and the fragment files beside it; `resolve_manifest` reads it and `splice` renders it,
a fragment exactly at its manifest position, between generated sections if that is where it
is listed. An entry is a string, a mapping `{fragment: <file>, title: <text>,
collapsed: true, authored: YYYY-MM-DD}` that renders the fragment as a closed section, or a
fold group `{fold: <title>, entries: [<file>, ...]}` that renders its fragments, in order, in
one closed fold (triage-pages-ux R9). A group member is a file name or
`{fragment: <file>, authored: YYYY-MM-DD}`, and every page accepts a group. `authored:` is the
date its author gives a fragment (2026-12-batch-origins-freshness R16): the page shows it
above the fragment, and fr never infers it from a file time.

This module knows no page: each page passes its own generated section names (and the names
that moved to another page) in.

What `validate_fragment` checks, and all it checks: the fragment is well-formed
(every tag closed in order; a self-closing tag only on a void element or inside `<svg>`)
and it carries none of: `<script>`, `<style>`, `<link>`, `<iframe>`, `<object>`,
`<embed>`, `<meta>`, `<base>`, `<form>`, `<html>`, `<head>`, `<body>`, a page-level
`<title>` (a `<title>` inside `<svg>` is allowed), an event-handler attribute (`on*`),
or a `javascript:` / `data:text/html` URL in `href`, `src` or `xlink:href`. It is not a
sanitiser: a fragment must not carry untrusted text, and whoever writes one must
HTML-escape anything that came from an issue title or any other outside source.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

import yaml

from fr.triage.components import fold, page
from fr.triage.errors import TriageError

MANIFEST_FILE = "manifest.yaml"

_VOID = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split()
)  # fmt: skip
_FORBIDDEN = frozenset(
    "script style link iframe object embed meta base form html head body".split()
)  # fmt: skip
_URL_ATTRS = frozenset({"href", "src", "xlink:href"})
_BAD_URL = ("javascript:", "vbscript:", "data:text/html")


def _bad_url(value: str) -> bool:
    squeezed = "".join(c for c in value if c.isprintable() and not c.isspace()).lower()
    return squeezed.startswith(_BAD_URL)


class _Checker(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int]] = []
        self.error: str | None = None

    def _fail(self, message: str) -> None:
        if self.error is None:
            self.error = f"{message} (line {self.getpos()[0]})"

    def _in_svg(self) -> bool:
        return any(t == "svg" for t, _ in self.stack)

    def _inspect(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _FORBIDDEN:
            self._fail(f"<{tag}> is not allowed in a fragment")
        elif tag == "title" and not self._in_svg():
            self._fail("<title> is only allowed inside <svg> in a fragment")
        for name, value in attrs:
            if name.startswith("on"):
                self._fail(f"the event-handler attribute {name} is not allowed on <{tag}>")
            elif name in _URL_ATTRS and value is not None and _bad_url(value):
                self._fail(f"a script or html URL in {name} on <{tag}> is not allowed")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inspect(tag, attrs)
        if tag not in _VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inspect(tag, attrs)
        if tag not in _VOID and tag != "svg" and not self._in_svg():
            self._fail(f"<{tag}/> is self-closing, which HTML ignores for a non-void tag")

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID:
            return
        if not self.stack:
            self._fail(f"</{tag}> closes nothing")
        elif self.stack[-1][0] != tag:
            opened, line = self.stack[-1]
            self._fail(f"</{tag}> where <{opened}> (opened on line {line}) is still open")
        else:
            self.stack.pop()


def validate_fragment(name: str, text: str) -> None:
    """Refuse a fragment that is not well-formed, naming it and the line."""
    checker = _Checker()
    checker.feed(text)
    checker.close()
    if checker.error is None and checker.stack:
        tag, line = checker.stack[-1]
        checker.error = f"<{tag}> opened on line {line} is never closed"
    if checker.error is not None:
        raise TriageError(f"fragment {name} is malformed: {checker.error}")


@dataclass(frozen=True)
class Entry:
    """One manifest entry: a generated-section name or a fragment file name; *title* and
    *collapsed* belong to mapping entries only, *authored* to a fragment (a mapping entry or a
    group member), *group* to a fold group."""

    name: str
    title: str | None = None
    collapsed: bool = False
    group: tuple[Entry, ...] = ()
    """The fragment entries of a fold group, in order; empty for any other entry. The group's
    own *name* is `fold:<title>` and its *title* the heading."""
    authored: date | None = None


@dataclass(frozen=True)
class Resolved:
    """The manifest, resolved: *order* is its entries, *fragments* the files that exist
    (validated), *missing* the entries with no file, *appended* the generated sections the
    manifest omits, *moved* the entries naming a section another page now owns, *renamed* the
    entries that named a section of this page by its old name (old name to new)."""

    order: list[Entry]
    fragments: dict[str, str] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    appended: list[str] = field(default_factory=list)
    moved: dict[str, str] = field(default_factory=dict)
    renamed: dict[str, str] = field(default_factory=dict)


_MAPPING_KEYS = frozenset({"fragment", "title", "collapsed", "authored"})
_MEMBER_KEYS = frozenset({"fragment", "authored"})
_GROUP_KEYS = frozenset({"fold", "entries"})
FOLD_PREFIX = "fold:"
_DAY = re.compile(r"\d{4}-\d\d-\d\d")


def _authored(path: Path, name: str, raw: object) -> date | None:
    """An entry's `authored:` value: a `YYYY-MM-DD` date (YAML reads one unquoted as a date,
    quoted as text), or None when absent; anything else is refused by name."""
    if raw is None:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and _DAY.fullmatch(raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    raise TriageError(f"{path}: `authored:` of {name} must be a date, YYYY-MM-DD")


def _dated(path: Path, raw: dict[object, object], allowed: frozenset[str], where: str) -> Entry:
    """A `{fragment: <file>, …}` mapping, as a manifest entry or a group member: its keys are
    checked against *allowed*, its file name and its `authored:` date read (R16). *where*
    names it in a refusal."""
    unknown = sorted(str(k) for k in raw if k not in allowed)
    if unknown:
        raise TriageError(
            f"{path}: unknown key {', '.join(unknown)} in {where} "
            f"(allowed: {', '.join(sorted(allowed))})"
        )
    name = raw.get("fragment")
    if not isinstance(name, str) or not name:
        raise TriageError(f"{path}: {where} needs a `fragment:` file name")
    return Entry(name, authored=_authored(path, name, raw.get("authored")))


def _group(path: Path, raw: dict[object, object]) -> Entry:
    unknown = sorted(str(k) for k in raw if k not in _GROUP_KEYS)
    if unknown:
        raise TriageError(
            f"{path}: unknown key {', '.join(unknown)} in a fold group "
            f"(allowed: {', '.join(sorted(_GROUP_KEYS))})"
        )
    title, items = raw.get("fold"), raw.get("entries")
    if not isinstance(title, str) or not title:
        raise TriageError(f"{path}: a fold group needs a `fold:` heading")
    if not isinstance(items, list) or not items:
        raise TriageError(f"{path}: the fold group {title!r} needs an `entries:` list of files")
    members = []
    for item in items:
        if isinstance(item, dict):
            members.append(
                _dated(path, item, _MEMBER_KEYS, f"a member of the fold group {title!r}")
            )
        elif isinstance(item, str) and item:
            members.append(Entry(item))
        else:
            raise TriageError(
                f"{path}: the fold group {title!r} lists fragment file names or "
                "`{fragment: <file>, authored: <date>}` only"
            )
    return Entry(f"{FOLD_PREFIX}{title}", title, True, tuple(members))


def _entry(path: Path, raw: object) -> Entry:
    if isinstance(raw, str) and raw:
        return Entry(raw)
    if isinstance(raw, dict) and "fold" in raw:
        return _group(path, raw)
    if isinstance(raw, dict):
        dated = _dated(path, raw, _MAPPING_KEYS, "a manifest entry")
        name, title, fold = dated.name, raw.get("title"), raw.get("collapsed", False)
        if title is not None and not isinstance(title, str):
            raise TriageError(f"{path}: `title:` of {name} must be text")
        if not isinstance(fold, bool):
            raise TriageError(f"{path}: `collapsed:` of {name} must be true or false")
        return Entry(name, title, fold, authored=dated.authored)
    raise TriageError(
        f"{path}: `sections:` must be a list of section names, file names or "
        "`{fragment: <file>}` mappings"
    )


def resolve_manifest(
    page_dir: Path,
    generated: Sequence[str],
    moved: Mapping[str, str] | None = None,
    renamed: Mapping[str, str] | None = None,
) -> Resolved:
    """`<page_dir>/manifest.yaml` and the fragments it names. No manifest means every
    *generated* section in the default order and no fragments. A generated section the
    manifest does not name is appended after its entries in the default order, never
    dropped; `appended` names them so the page can say so. A name in *moved* (section name
    to the page that now owns it) lands in `Resolved.moved`, never in `missing`. A name in
    *renamed* (an old section name to its new one on this page) takes the new name in the
    same position and lands in `Resolved.renamed`; `moved` is checked first, and a name may
    not be in both."""
    moved = moved or {}
    renamed = renamed or {}
    both = sorted(set(moved) & set(renamed))
    if both:
        raise TriageError(f"{', '.join(both)} is in both moved and renamed; name it in one")
    path = page_dir / MANIFEST_FILE
    if not path.exists():
        return Resolved(order=[Entry(g) for g in generated])
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        entries = raw["sections"] if isinstance(raw, dict) else None
    except (yaml.YAMLError, KeyError, OSError, UnicodeDecodeError, ValueError) as exc:
        # ValueError: YAML reads an unquoted `2026-13-40` as a date, and refuses it
        raise TriageError(f"{path}: not a valid manifest (a `sections:` list): {exc}") from exc
    if not isinstance(entries, list):
        raise TriageError(f"{path}: `sections:` must be a list of section names or file names")
    order: list[Entry] = []
    seen: set[str] = set()
    fragments: dict[str, str] = {}
    missing: list[str] = []
    moved_here: dict[str, str] = {}
    renamed_here: dict[str, str] = {}

    def load(name: str) -> None:
        """Validate fragment file *name* and keep its text, or list it as missing."""
        if "/" in name or "\\" in name or name.startswith("."):
            raise TriageError(
                f"{path}: entry {name!r} must be a generated section "
                f"({', '.join(generated)}) or a file directly inside the {page_dir.name}/ "
                "directory"
            )
        file = page_dir / name
        if not file.is_file():
            missing.append(name)
            return
        try:
            text = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise TriageError(f"fragment {name} cannot be read: {exc}") from exc
        validate_fragment(name, text)
        fragments[name] = text

    for item in entries:
        entry = _entry(path, item)
        if entry.name in seen:
            continue
        seen.add(entry.name)
        is_mapping = isinstance(item, dict)
        if entry.group:
            members = []
            for member in entry.group:
                if member.name in moved or member.name in generated:
                    raise TriageError(
                        f"{path}: {member.name!r} is a section, not a fragment file, so it "
                        f"cannot be in the fold group {entry.title!r}"
                    )
                if member.name in seen:
                    continue
                seen.add(member.name)
                members.append(member)
                load(member.name)
            order.append(Entry(entry.name, entry.title, True, tuple(members)))
            continue
        if entry.name in moved:
            if is_mapping:
                raise TriageError(f"{path}: {entry.name!r} is a section, not a fragment file")
            moved_here[entry.name] = moved[entry.name]
            continue
        if entry.name in renamed:
            if is_mapping:
                raise TriageError(f"{path}: {entry.name!r} is a section, not a fragment file")
            renamed_here[entry.name] = renamed[entry.name]
            if renamed[entry.name] not in seen:
                seen.add(renamed[entry.name])
                order.append(Entry(renamed[entry.name]))
            continue
        if entry.name in generated:
            if is_mapping:
                raise TriageError(
                    f"{path}: {entry.name!r} is a generated section, not a fragment file"
                )
            order.append(entry)
            continue
        order.append(entry)
        load(entry.name)
    appended = [name for name in generated if name not in seen]
    return Resolved(
        order=[*order, *(Entry(a) for a in appended)],
        fragments=fragments,
        missing=missing,
        appended=appended,
        moved=moved_here,
        renamed=renamed_here,
    )


def moved_notes(resolved: Resolved) -> list[str]:
    """One note per manifest entry naming a section another page owns now, naming that
    page by its registry title (triage-pages-ux R4)."""
    return [
        f"manifest names `{name}`, which is now on the {page(key).title} page; skipped"
        for name, key in resolved.moved.items()
    ]


def renamed_notes(resolved: Resolved) -> list[str]:
    """One note per manifest entry that used a section's old name."""
    return [f"manifest names `{old}`, now `{new}`" for old, new in resolved.renamed.items()]


def appended_notes(resolved: Resolved) -> list[str]:
    """One note naming every generated section the manifest does not name; none when it names
    them all."""
    if not resolved.appended:
        return []
    return [
        f"the manifest does not name {', '.join(resolved.appended)}; they are shown after "
        "the entries it lists, in the default order"
    ]


def _fragment(entry: Entry, text: str, undated: str | None) -> str:
    """A fragment in its wrapper, its authored date (or *undated*, when given) above it."""
    if entry.authored is not None:
        day = entry.authored.isoformat()
        dated = f'<p class="meta authored">Authored <time datetime="{day}">{day}</time></p>'
    elif undated is not None:
        dated = f'<p class="meta authored" data-undated>{html.escape(undated)}</p>'
    else:
        dated = ""
    return (
        f'<section class="fragment" data-fragment="{html.escape(entry.name, quote=True)}">'
        f'{dated}<div class="scroll">{text}</div></section>'
    )


def _anchor(name: str, used_ids: set[str]) -> str:
    """A unique, linkable id for a collapsed fragment or fold group named *name*. Two names
    can slug alike (`a_b.html`, `a-b.html`): the later one is numbered (review p1-r2)."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    base, n = f"fragment-{slug}", 2
    anchor = base
    while anchor in used_ids:
        anchor, n = f"{base}-{n}", n + 1
    used_ids.add(anchor)
    return anchor


def splice(
    resolved: Resolved,
    generated: Mapping[str, Callable[[], str]],
    *,
    undated: str | None = None,
) -> list[str]:
    """Walk `order` once: a generated entry becomes its builder's HTML, a fragment entry its
    wrapped file (in a closed fold, when the entry asks), a fold group one closed fold of its
    fragments in order. An entry with no builder and no file (a missing fragment) renders
    nothing. Each fragment shows its `authored:` date above it; one without shows *undated*,
    or nothing when that is None (R16)."""
    out: list[str] = []
    used_ids: set[str] = set()
    for entry in resolved.order:
        if entry.name in generated:
            out.append(generated[entry.name]())
        elif entry.group:
            parts = [
                _fragment(m, resolved.fragments[m.name], undated)
                for m in entry.group
                if m.name in resolved.fragments
            ]
            if parts:
                out.append(
                    fold(
                        _anchor(entry.title or entry.name, used_ids),
                        entry.title or "",
                        len(parts),
                        "".join(parts),
                        heading="h2",
                    )
                )
        elif entry.name in resolved.fragments:
            section = _fragment(entry, resolved.fragments[entry.name], undated)
            if entry.collapsed:
                section = fold(
                    _anchor(entry.name, used_ids),
                    entry.title or entry.name,
                    None,
                    section,
                    heading="h2",
                )
            out.append(section)
    return out
