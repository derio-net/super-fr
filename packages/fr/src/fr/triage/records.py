"""What a page embeds of an issue (spec 2026-12-batch-triage-interactions R4, R5, R21, R22).

One issue's text, built once for the Issues row and for the inspector of every page:

- **`issue_record`** renders an issue of the forge facts with what the ranking holds of it,
  its patterns, duplicates, parent and batches, and the source it was read from. A value the
  sources do not hold is left out, never guessed; a withheld title or body stays withheld.
- **`pr_record`** renders what the Issues row of an open pull request holds.
- **`Records`** maps the key of each issue a page's sources hold to its record, built on
  demand, and writes the `<template data-record>` a page embeds after `main`. The same keys
  are what the page's `Linker` marks inspectable (`data-inspect`), never a pull request.
  Operations adds its batches, under `batch:<id>` (`batch_key`, spec
  2027-01-batch-wave-operations R16), a key no issue's can meet.
- The text helpers every renderer shares (`esc`, `inline`, `issue_title`, `safe_url`) live
  here, so any renderer can import this module.

Untrusted text is inert: every title, body, label, detail and URL is escaped, and only
`code` and **bold** survive in ranked prose. Same inputs, same bytes.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache
from typing import TYPE_CHECKING

from fr.issue_relations import QualifiedIssue
from fr.triage.components import NAV_BLOCK, Linker, batch_href, batch_key, page, stamp_text
from fr.triage.mergeability import conflicting
from fr.triage.model import normalize_key
from fr.triage.views import batch_stages

if TYPE_CHECKING:
    from fr.triage.model import Batch, Facts, Issue, Judgement, Judgements, PullRequest

_CODE = re.compile(r"`([^`\n]+)`")
# One pass over code OR bold, so two matches can never overlap and a code span is
# never rescanned for bold (review r-p3-inline-nesting).
_INLINE = re.compile(r"`([^`\n]+)`|\*\*([^*\n]+)\*\*")

EXCERPT = 600  # characters of an unranked issue's body shown on the page
TITLE_WITHHELD = '<span class="quiet">title withheld</span>'
FACTS_SOURCE = "forge facts"
"""The name of the source an open pull request and an unranked issue are read from."""


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def issue_title(title: str) -> str:
    """An issue's title for a page: escaped, or a quiet "title withheld" where collect
    withheld it, an ineligible issue's text (2026-11-22-triage-hardening R1)."""
    return esc(title) if title else TITLE_WITHHELD


def safe_url(url: str) -> str | None:
    """An issue or PR URL fit for an href: https only, escaped."""
    return esc(url) if url.startswith("https://") else None


def inline(text: str, linker: Linker | None = None) -> str:
    """Escape first, then allow exactly `code` and **bold** (spec §3.D), then, with a
    *linker*, link each PR or issue reference outside a code span (triage-pages-ux R11).

    A single left-to-right pass: code content is literal, and code inside bold
    nests validly (`<strong><code>x</code></strong>`) because only the bold
    span's own text is scanned for code. A link's href comes from the linker's inputs,
    never from the text, and the text it wraps is already escaped. Each piece between
    spans is linked with the text that reads before it, a span's content included, so a
    reference glued to a span is judged as in the whole text (review p3-r1).
    """

    def plain(escaped: str, before: str) -> str:
        return escaped if linker is None else linker.prose(escaped, before)

    def bold(escaped: str, before: str) -> str:
        out, last = [], 0
        for m in _CODE.finditer(escaped):
            piece = escaped[last : m.start()]
            out += [plain(piece, before), f"<code>{m.group(1)}</code>"]
            before, last = m.group(1), m.end()
        out.append(plain(escaped[last:], before))
        return "".join(out)

    escaped = esc(text)
    out, last, before = [], 0, ""
    for m in _INLINE.finditer(escaped):
        piece = escaped[last : m.start()]
        out.append(plain(piece, before))
        before = piece or before
        if m.group(1) is not None:
            out.append(f"<code>{m.group(1)}</code>")
            before = m.group(1)
        else:
            out.append(f"<strong>{bold(m.group(2), before)}</strong>")
            before = _CODE.sub(r"\1", m.group(2))
        last = m.end()
    out.append(plain(escaped[last:], before))
    return "".join(out)


@dataclass(frozen=True)
class Nested:
    """A judged duplicate rendered inside its original's record (R4, R8)."""

    issue: Issue
    command: str  # "" for a closed one: there is nothing left to close


def _duplicates_block(duplicates: Sequence[Nested], linker: Linker) -> str:
    lines = []
    for d in duplicates:
        link = linker.key_link(d.issue.key, url=d.issue.url)
        closed = ' <span class="tag">closed</span>' if d.issue.state == "closed" else ""
        cmd = f" <code>{esc(d.command)}</code>" if d.command else ""
        lines.append(f"<li>{link} {issue_title(d.issue.title)}{closed}{cmd}</li>")
    return (
        f'<p class="dupes"><strong>Duplicates</strong></p><ul class="dupes">{"".join(lines)}</ul>'
    )


def inspect_href(key: str) -> str:
    """The Issues page's address of issue *key* in its inspector (R8): `#` written `%23`."""
    return f"{page('issues').file}#inspect={urllib.parse.quote(normalize_key(key), safe='')}"


def source_id(sources: Sequence[tuple[str, str]]) -> str:
    """What a row's record names its source line by (`data-src`): the sources' names."""
    return "+".join(name for name, _ in sources)


def source_line(sources: Sequence[tuple[str, str]]) -> str:
    """The line naming which *sources* (name, time) a record was read from (R4); one with an
    empty time says it is undated."""
    read = " and ".join(
        f"the {esc(name)}" + (f" of {esc(stamp_text(at))}" if at else ", undated")
        for name, at in sources
    )
    return f'<p class="record-src">Read from {read}.</p>'


def record_values(rows: Sequence[tuple[str, str]], cls: str = "record-facts") -> str:
    """The named values *rows* (HTML) of a record; a value no source holds is not passed."""
    values = "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in rows)
    return f'<dl class="{cls}">{values}</dl>' if values else ""


def row_record(values: str, parts: Sequence[str], source: str) -> str:
    """The record a row holds: `record_values`' *values* and the HTML *parts*, without the
    heading its summary shows and the source line the page holds once (`Records.lines`), which
    it names by *source* (`source_id`); the inspector builds both back."""
    return f'<div class="detail record" data-src="{esc(source)}">{values}{"".join(parts)}</div>'


def record(
    key: str,
    title: str,
    url: str,
    *,
    rows: Sequence[tuple[str, str]],
    parts: Sequence[str],
    sources: Sequence[tuple[str, str]],
    issues_link: bool = False,
) -> str:
    """One record, of any page (R4, R5): a heading (*key* as a link to the forge at *url*,
    then *title*, withheld when empty), the named values *rows* (HTML; a value the sources do
    not hold is not passed), the HTML *parts*, which *sources* (name, time) it was read from,
    and, with *issues_link*, the link to the same issue on the Issues page."""
    href = safe_url(url)
    ref = f'<a href="{href}" rel="noopener noreferrer">{esc(key)}</a>' if href else esc(key)
    head = (
        f'<div class="record-head"><p class="record-key">{ref}</p>'
        f'<h2 class="record-title">{issue_title(title)}</h2></div>'
    )
    body = [head, record_values(rows), *parts, source_line(sources)]
    if issues_link:
        body.append(
            f'<p class="record-issues"><a href="{esc(inspect_href(key))}">'
            "Open on the Issues page</a></p>"
        )
    return f'<div class="detail record">{"".join(body)}</div>'


@dataclass(frozen=True)
class BatchOf:
    """A batch an issue belongs to, with its wave and the batch's own derived stage."""

    batch: Batch
    stage: str


def issue_record(
    issue: Issue,
    *,
    judgement: Judgement | None,
    linker: Linker,
    sources: Sequence[tuple[str, str]],
    patterns: Sequence[str] = (),
    batches: Sequence[BatchOf] = (),
    duplicates: Sequence[Nested] = (),
    parent: str | None = None,
    issues_link: bool = False,
    in_row: bool = False,
) -> str:
    """Issue *issue* as a page shows it (R4): a heading, its stage and the values the
    ranking *judgement* holds, its detail and note, *patterns* (titles), *duplicates*, the
    excerpt when it is unranked, labels, *parent*, pull requests with their state, *batches*
    with each batch's wave and stage, and the *sources* (name, time) it was read from.
    *issues_link* adds the link to the same issue on the Issues page (R5); *in_row*: as its
    row holds it (`row_record`)."""
    j = judgement
    rows: list[tuple[str, str]] = [("Stage", esc(issue.stage))]
    if j is not None:
        rows.append(("Tier", str(j.tier)))
        if j.kind:
            rows.append(("Kind", esc(j.kind)))
        if j.severity:
            rows.append(("Severity", esc(j.severity)))
        if j.cx != "-":
            rows.append(("Size", esc(j.cx)))
        if j.theme:
            rows.append(("Theme", esc(j.theme)))
        rows.append(("Verified in code", "yes" if j.verified else "no"))
    if issue.created_at:
        rows.append(("Filed", esc(issue.created_at[:10])))
    if issue.closed_at:
        rows.append(("Closed", esc(issue.closed_at[:10])))
    if parent:
        rows.append(("Parent issue", linker.prose(esc(parent))))
    body: list[str] = []
    if j and j.detail:
        body.append(f"<p>{inline(j.detail, linker)}</p>")
    if j and j.note:
        body.append(f'<p class="note"><strong>Note.</strong> {inline(j.note, linker)}</p>')
    body.extend(f'<p class="pattern">Pattern: {esc(p)}</p>' for p in patterns)
    if j and j.duplicate_of:
        body.append(f'<p class="dupe-of">Duplicate of {linker.key_link(j.duplicate_of)}</p>')
    if duplicates:
        body.append(_duplicates_block(duplicates, linker))
    if j is None and issue.body:
        excerpt = issue.body[:EXCERPT] + ("…" if len(issue.body) > EXCERPT else "")
        body.append(f'<div class="body">{esc(excerpt)}</div>')
    if issue.labels:
        body.append(f"<p>Labels: {', '.join(esc(label) for label in issue.labels)}</p>")
    if batches:
        items = "".join(
            f'<li>Batch <a href="{esc(batch_href(b.batch.id))}"{linker.batch_mark(b.batch.id)}>'
            f"{esc(b.batch.id)}</a>"
            f"{'' if b.batch.wave is None else f' · wave {b.batch.wave}'}"
            f" · the batch is {esc(b.stage)}</li>"
            for b in batches
        )
        body.append(f'<p>Batches</p><ul class="record-batches">{items}</ul>')
    links = []
    if (url := safe_url(issue.url)) is not None:
        links.append(f'<a href="{url}" rel="noopener noreferrer">issue #{issue.number}</a>')
    for pr in issue.prs:
        if (pr_url := safe_url(pr.url)) is not None:
            links.append(
                f'<a href="{pr_url}" rel="noopener noreferrer">PR #{pr.number}</a> '
                f'<span class="mono">{esc(pr.state.lower())}</span>'
            )
    if links:
        body.append(f"<p>{' · '.join(links)}</p>")
    if in_row:
        return row_record(record_values(rows), body, source_id(sources))
    return record(
        issue.key, issue.title, issue.url, rows=rows, parts=body, sources=sources,
        issues_link=issues_link,
    )  # fmt: skip


def ci_of(pr: PullRequest) -> tuple[str, str, str]:
    """An open PR's CI as its row shows it: class, symbol, label (never inferred)."""
    checks = pr.checks or {}
    if checks.get("fail", 0):
        return "fail", "✗", "fail"
    if checks.get("pending", 0):
        return "pending", "●", "pending"
    return "pass", "✓", "pass"


def pr_record(pr: PullRequest, judgement: Judgement | None, linker: Linker) -> str:
    """What the Issues row of open pull request *pr* holds (R4): CI, merge state, delivery
    verdict and note, implementation anchor, forge link, and the name of its source. The CSS
    hides the values inside the row: they are its summary's badges."""
    ci_class, ci_symbol, ci_label = ci_of(pr)
    merge = pr.merge_state or "UNKNOWN"
    delivery = judgement.delivery if judgement and judgement.delivery else "unranked"
    note = judgement.delivery_note if judgement else ""
    anchor = pr.anchor_path or pr.anchor_body or pr.anchor_reason or pr.anchor
    url = safe_url(pr.url)
    link = f'<a href="{url}" rel="noopener noreferrer">PR #{pr.number}</a>' if url else ""
    conflicts = "yes" if conflicting(pr.mergeable, merge) else "no"
    rows = [
        ("CI", f'<span class="badge {ci_class}">{ci_symbol} CI {ci_label}</span>'),
        ("Merge state", f'<span class="badge merge">{esc(merge)}</span>'),
        ("Conflicts", conflicts),
        ("Delivery", esc(delivery)),
    ]
    body = [f'<p class="anchor"><strong>Anchor:</strong> {esc(anchor)}</p>']
    if note:
        body.append(f"<p>{inline(note, linker)}</p>")
    if link:
        body.append(f"<p>{link}</p>")
    return row_record(record_values(rows, "record-facts in-summary"), body, FACTS_SOURCE)


@dataclass(frozen=True)
class Records:
    """The record of each issue a page's sources hold, and on Operations of each batch
    (`batch_key`), by its normalised key, built on demand from *builders* (called with
    `in_row`). Its keys are the page's inspectable ones (`Linker.inspecting`). *lines*: the
    sources whose line the page's rows name, written once after `main` as
    `template[data-record-src]`."""

    builders: Mapping[str, Callable[[bool], str]]
    lines: Sequence[Sequence[tuple[str, str]]] = ()

    def adding(self, builders: Mapping[str, Callable[[bool], str]]) -> Records:
        """These records and *builders*' (the batches of Operations, R16)."""
        return replace(self, builders={**self.builders, **builders})

    def record(self, key: str) -> str | None:
        """The record of *key*, or None for a key the sources do not hold."""
        build = self.builders.get(normalize_key(key))
        return None if build is None else build(False)

    def row(self, key: str) -> str:
        """The record row *key* holds (`row_record`); "" for a key the sources do not hold."""
        build = self.builders.get(normalize_key(key))
        return "" if build is None else build(True)

    def templates(self, keys: Iterable[str]) -> str:
        """One inert `<template data-record>` per key of *keys* the sources hold, in the
        order given, each once (R21: a template shows nothing with scripts off), then the
        source lines of *lines*."""
        out, seen = [], set()
        for key in keys:
            key = normalize_key(key)
            if key in seen or (record := self.record(key)) is None:
                continue
            seen.add(key)
            out.append(f'<template data-record="{esc(key)}">{record}</template>')
        out.extend(
            f'<template data-record-src="{esc(source_id(s))}">{source_line(s)}</template>'
            for s in self.lines
        )
        return "\n".join(out)

    def embed(self, body: str, keys: Iterable[str] | None = None) -> str:
        """What `page_shell` puts after `main`: the templates of *keys*, or, when None, of
        every key *body* marks, in order of first use. A template's own links add none."""
        return self.templates(marked(body) if keys is None else keys)


MARKER = re.compile(r' data-inspect="([^"]*)"')
"""The marker `Linker.key_link`, `Linker.prose` and the rows write: what `page_shell` reads
the record keys from, in order of first use, and `published_copy` strips."""


def marked(body: str) -> list[str]:
    """The keys *body* marks inspectable, in order of first use, each once."""
    return list(dict.fromkeys(html.unescape(m) for m in MARKER.findall(body)))


def parents_of(facts: Facts) -> dict[str, str]:
    """Each issue's parent (`owner/repo#n`), by the child's `owner/repo#n`, as the forge's
    native sub-issues name them; an issue no parent names is absent."""
    out: dict[str, str] = {}
    for parent, native in sorted(facts.native_parents().items()):
        for child in native.children:
            out.setdefault(child, parent)
    return out


def duplicates_of(facts: Facts, judgements: Judgements) -> dict[str, list[str]]:
    """The judged duplicates each original's record lists, open or closed, by the
    original's key: a duplicate or an original the facts do not hold is left out."""
    held = {i.key for i in facts.issues}
    out: dict[str, list[str]] = {}
    for key, j in judgements.issues.items():
        if key in held and j.duplicate_of in held:
            out.setdefault(j.duplicate_of, []).append(key)
    return out


def forge_records(
    facts: Facts,
    judgements: Judgements,
    *,
    issues_link: bool,
    commands: Mapping[str, str] | None = None,
    inspect_batches: bool = False,
) -> tuple[Linker, Records]:
    """The Linker and the records of a page drawn from the forge facts and the ranking
    (R5): every issue of the facts. *issues_link*: the page links each record to the same
    issue on Issues. *commands* are the duplicates' close commands by key (`classify`'s);
    None reads them from the classification when the first record needs them.
    *inspect_batches*: the page also shows each batch in the inspector (Operations, spec
    2027-01-batch-wave-operations R16), so the batch an issue's record names opens there."""
    by_key = {i.key: i for i in facts.issues}
    held = [batch_key(b.id) for b in judgements.batches] if inspect_batches else []
    linker = Linker.from_facts(facts).inspecting([*by_key, *held])
    sources, ranked = forge_sources(facts, judgements)
    patterns: dict[str, list[str]] = {}
    for p in judgements.patterns:
        for key in p.ids:
            patterns.setdefault(key, []).append(p.title)
    batches: dict[str, list[Batch]] = {}
    for b in judgements.batches:
        for key in b.ids:
            batches.setdefault(key, []).append(b)

    @cache
    def stages() -> dict[str, str]:
        return batch_stages(facts, judgements)

    @cache
    def nested() -> dict[str, list[Nested]]:
        known = commands
        if known is None:
            from fr.triage.check import classify

            known = {d.key: d.command for d in classify(facts, judgements).duplicates}
        return {
            original: [Nested(by_key[k], known.get(k, "")) for k in keys]
            for original, keys in duplicates_of(facts, judgements).items()
        }

    @cache
    def parents() -> dict[str, str]:
        return parents_of(facts)

    def build(issue: Issue) -> Callable[[bool], str]:
        def record(in_row: bool) -> str:
            j = judgements.issues.get(issue.key)
            return issue_record(
                issue,
                judgement=j,
                linker=linker,
                sources=ranked if j is not None else sources,
                patterns=patterns.get(issue.key, ()),
                batches=[BatchOf(b, stages()[b.id]) for b in batches.get(issue.key, ())],
                duplicates=nested().get(issue.key, ()),
                parent=parents().get(str(QualifiedIssue(issue.repo, issue.number))),
                issues_link=issues_link,
                in_row=in_row,
            )

        return record

    return linker, Records({key: build(issue) for key, issue in by_key.items()})


def forge_sources(
    facts: Facts, judgements: Judgements
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """The sources of a record drawn from the forge: the facts alone (an unranked issue, an
    open pull request), and the facts with the ranking (a ranked issue)."""
    sources = [(FACTS_SOURCE, facts.collected_at)]
    return sources, [*sources, ("ranking", str(judgements.ranked_at))]


def published_copy(page_html: str) -> str:
    """*page_html* as `--publish` hands it out (R22, shell R10): without the nav block, whose
    siblings are not published, and without inspector content (no template and no marker, so
    every issue key is a link to the forge as before). Operations' copy is rendered without
    the sessions first (spec 2027-01-batch-wave-operations R20)."""
    stripped = NAV_BLOCK.sub("", page_html)
    stripped = re.sub(r'\n?<template data-record="[^"]*">.*?</template>', "", stripped, flags=re.S)
    return MARKER.sub("", stripped)
