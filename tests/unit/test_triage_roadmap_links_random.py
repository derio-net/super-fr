"""Roadmap's links against a brute force of its own rules, over random scopes (spec
2027-01-batch-roadmap-lifecycle R9-R13): charts and published indexes mixed, charts that cannot be
read, issues shared by charts and groups, nested epics, cycles, rows from a whole chart or from
no child, targets that name nothing, issues not collected. Seeded: the same scopes each run.
`FR_LINKS_SCOPES=<n>` runs more."""

from __future__ import annotations

import html
import os
import random
import re
from collections import Counter
from collections.abc import Mapping
from itertools import count

import pytest
from fr.epic.links import charts_from, held, holds
from fr.triage.charts import NO_CLONE, RepoCharts
from fr.triage.epics import EpicRelationships, FactStates, issue_ref
from fr.triage.lifecycle import Lifecycle, workstreams
from fr.triage.model import EpicIndex, EpicLink, EpicSubFeature, Facts, Issue, Judgements
from fr.triage.roadmap import Initiative, initiatives
from fr.triage.roadmap_links import Dep, Links, dependencies, stream_key
from fr.triage.roadmap_render import render_roadmap

from tests.unit.epic_helpers import EPIC, charted

REPO = "team/product"
AT = "2027-01-01T10:00:00+00:00"
SCOPES = int(os.environ.get("FR_LINKS_SCOPES", "800"))

Sub = tuple[str, int | None, tuple[str, ...]]


def _text(issue: int | None, subs: list[Sub], rows: list[str], title: str) -> str:
    head = EPIC.replace("fr_schema: 1", f"fr_schema: 1\nissue: '#{issue}'") if issue else EPIC
    table = "".join(
        f"| {sid} | part-{sid.lower()} | {f'#{n}' if n else ''} | {', '.join(needs)} | x |\n"
        for sid, n, needs in subs
    )
    start, end = head.index("| S1 | first |"), head.index("\n## Open questions")
    text = (head[:start] + table + head[end:]).replace("# Demo epic", f"# {title}")
    return charted(text, "".join(rows)) if rows else text


class _Scope:
    """One random scope: its charts (some unreadable), their indexes, the issues' states."""

    def __init__(self, rnd: random.Random) -> None:
        self.rnd = rnd
        n = rnd.randint(2, 6)
        self.slugs = [f"c{i}" for i in range(n)]
        pool = list(range(1, 3 * n + 4))
        self.epic = {s: (100 + i if rnd.random() < 0.6 else None) for i, s in enumerate(self.slugs)}
        self.shared: list[str] = []
        if n > 2 and rnd.random() < 0.1:  # two charts that name one epic: an ambiguous join
            self.epic[self.slugs[1]] = self.epic[self.slugs[0]] = 100
            self.shared = self.slugs[:2]
        self.subs: dict[str, list[Sub]] = {}
        for slug in self.slugs:
            subs: list[Sub] = []
            for k in range(1, rnd.randint(1, 3) + 1):
                if rnd.random() < 0.15:
                    nested = [e for s, e in self.epic.items() if e and s != slug]
                    issue = rnd.choice(nested) if nested else None
                else:
                    issue = rnd.choice(pool) if rnd.random() < 0.8 else None
                if issue in {i for _, i, _ in subs}:
                    issue = None
                needs = tuple(f"S{m}" for m in range(1, k) if rnd.random() < 0.3)
                subs.append((f"S{k}", issue, needs))
            self.subs[slug] = subs
        self.rows: dict[str, list[tuple[str, str, str, bool]]] = {}
        for slug in self.slugs:
            rows = []
            for _ in range(rnd.randint(0, 4)):
                kind = rnd.choice(["needs", "needs", "needs", "part-of", "related"])
                source = rnd.choice(["S1", "S2", "S3", "S9", ""])
                other = rnd.choice(self.slugs + ["gone"])
                target = rnd.choice([
                    f"epic:{other}#S{rnd.randint(1, 3)}", f"epic:{other}",
                    "nonsense", f"#{rnd.choice(pool + [100, 101])}",
                ])  # fmt: skip
                if kind == "part-of":
                    source, target = "", f"epic:{other}"
                rows.append((kind, source, target, rnd.random() < 0.7 and kind == "needs"))
            self.rows[slug] = rows
        self.unreadable = {s for s in self.slugs if rnd.random() < 0.2}
        self.closed = frozenset(s for s in self.slugs if rnd.random() < 0.15)
        self.states = {
            i: rnd.choice(["open", "open", "closed"])
            for i in [*pool, *(e for e in self.epic.values() if e)]
            if rnd.random() < 0.9
        }
        self.groups = [
            rnd.sample(sorted(self.states), k=min(2, len(self.states)))
            for _ in range(rnd.randint(0, 2))
        ]
        self.no_clone = rnd.random() < 0.15

    def texts(self) -> dict[str, str]:
        out = {}
        for slug in self.slugs:
            if slug in self.unreadable:
                out[slug] = "no front matter\n"
                continue
            rows = [
                f"| L{n} | {kind} | {source} | {target} | why {n} | {'D1' if binds else ''} |\n"
                for n, (kind, source, target, binds) in enumerate(self.rows[slug], 1)
            ]
            out[slug] = _text(self.epic[slug], self.subs[slug], rows, f"Chart {slug}")
        return out

    def index(self, slug: str) -> EpicIndex:
        """What fr would publish for *slug*: each target with an issue disclosed."""
        subs = self.subs[slug]
        ids = {sid for sid, _, _ in subs}
        links = []
        for n, (kind, source, target, binds) in enumerate(self.rows[slug], 1):
            m = re.fullmatch(r"epic:([a-z0-9]+)(?:#(S\d+))?", target)
            other = m[1] if m else None
            epic = f"#{self.epic[other]}" if other in self.epic and self.epic[other] else None
            child = m[2] if m else None
            frm = source if source in ids else None
            issue = None
            if epic and child:
                found = [i for s, i, _ in self.subs[other] if s == child]  # type: ignore[index]
                issue = f"#{found[0]}" if found and found[0] else None
            if target.startswith("#"):
                epic, child, issue = None, None, target
            if kind == "part-of":
                child, issue = None, None
            if (binds and frm is None) or (kind == "needs" and binds and epic and not child):
                continue
            if kind != "related" and epic is None:
                child, issue = None, None
            links.append(EpicLink.model_validate(
                {"id": f"L{n}", "kind": kind, "from": frm, "binding": binds, "epic": epic,
                 "child": child if epic else None, "issue": issue}
            ))  # fmt: skip
        rows = [EpicSubFeature(id=s, issue=f"#{i}" if i else None, needs=list(nd))
                for s, i, nd in subs]  # fmt: skip
        return EpicIndex(slug=slug, sub_features=rows, links=links)

    def build(self) -> tuple[Facts, Judgements, dict[str, RepoCharts]]:
        issues = [
            Issue(repo=REPO, number=i, title=f"Work {i}", state=s,
                  url=f"https://github.com/{REPO}/issues/{i}")
            for i, s in sorted(self.states.items())
        ]  # fmt: skip
        epics = {}
        for slug in self.slugs:
            if self.epic[slug] and (slug in self.unreadable or self.rnd.random() < 0.5):
                try:
                    epics[f"{REPO}#{self.epic[slug]}"] = self.index(slug)
                except ValueError:
                    pass
        facts = Facts(scope=REPO, kind="repo", collected_at=AT, repos=[REPO], issues=issues,
                      epics=epics)  # fmt: skip
        judged = Judgements.model_validate(
            {"schema": 23, "tiers": [{"n": 1, "title": "Now"}],
             "features": [{"rank": 1, "title": f"Group {n}", "ids": [f"product#{i}" for i in g]}
                          for n, g in enumerate(self.groups)]}
        )  # fmt: skip
        if self.no_clone:
            return facts, judged, {REPO: RepoCharts(unread=NO_CLONE)}
        files = {s: (f"epic:{s}", t) for s, t in self.texts().items()}
        read = charts_from(files, closed=lambda: self.closed, specs=list)
        return facts, judged, {REPO: RepoCharts(read, "2026-12-30T09:00:00+00:00")}


def _reach(
    edges: list[tuple[str, str, bool]], starts: set[str], finished: set[str]
) -> tuple[dict[str, bool], dict[str, bool]]:
    """What waits on *starts*, by repeated passes to a fixed point: blocking edges first, then
    any edge from what they reached; directly, through a blocking edge from a start, or, for
    what waits only through an unknown one, through any edge from a start."""

    def close(seeds: set[str], known: bool) -> set[str]:
        got = set(seeds)
        while True:
            more = {d for p, d, b in edges if p in got and (b or not known) and d not in finished}
            if more <= got:
                return got - seeds
            got |= more

    waiting = close(starts, True) - starts
    unknown = close(starts | waiting, False) - starts - waiting
    known = {d for p, d, b in edges if p in starts and b}
    direct = {d for p, d, _ in edges if p in starts}
    return ({k: k in known for k in waiting}, {k: k in direct for k in unknown})


def _check(
    scope: _Scope,
    found: list[Initiative],
    links: Links,
    facts: Facts,
    charts: dict[str, RepoCharts],
    lifecycles: Mapping[str, Lifecycle],
) -> None:
    finished = {
        stream_key(ini, w)
        for ini in found
        for w in lifecycles[ini.anchor].workstreams
        if w.phase == "finished"
    }
    own_streams = {
        ini.anchor: {stream_key(ini, w) for w in lifecycles[ini.anchor].workstreams}
        for ini in found
    }
    # holds and held agree: each child is held by exactly the binding rows that are not
    # satisfied and whose From holds it
    read = charts[REPO].charts
    if read is not None:
        port = FactStates(EpicRelationships(facts, charts), REPO)
        for slug, chart in read.charts.items():
            rows = {d.link.split("#", 1)[1]: d for d in links.deps
                    if d.where == f"chart {slug}" and d.declared == "row"}  # fmt: skip
            for sub in chart.epic.sub_features:
                said = {r.split(":", 1)[0] for r in held(read, slug, sub.id, port)}
                want = {
                    row.id for row in chart.epic.relationships
                    if row.binding and sub.id in holds(chart, row.source)
                    and rows[row.id].state != "satisfied"
                }  # fmt: skip
                assert said == want, (slug, sub.id, said, want)
                key = str(issue_ref(sub.issue, REPO)) if sub.issue else f"{REPO}:{slug}#{sub.id}"
                for rid in want:
                    assert key in rows[rid].dependent.keys, (slug, rid, key)
            for row in chart.epic.relationships:
                if row.kind not in ("part-of", "related") and row.id in rows:
                    assert rows[row.id].group == ("waits" if row.binding else "suggested")
    # an end belongs to the card of the chart or index that names it, the key to all
    chart_card = {ini.chart[1]: ini.anchor for ini in found if ini.chart is not None}
    epic_card = {ini.issue.number: ini.anchor for ini in found if ini.issue is not None}
    for dep in links.deps:
        if dep.where.startswith("chart "):
            slug = dep.where.removeprefix("chart ")
            assert dep.dependent.owner == chart_card[slug], (dep.link, dep.dependent.owner)
            lid = dep.link.split("#", 1)[1]
            if ">" in lid:  # a Needs inside the chart
                assert dep.prerequisite.owner == chart_card[slug], dep.link
            elif m := re.fullmatch(
                r"epic:([a-z0-9]+)(#S\d+)?", scope.rows[slug][int(lid[1:]) - 1][2]
            ):
                assert dep.prerequisite.owner == chart_card.get(m[1]), (dep.link, m[1])
        else:
            epic = int(dep.where.rsplit("#", 1)[1])
            assert dep.dependent.owner == epic_card[epic], dep.link
        for end in (dep.dependent, dep.prerequisite):
            for k in end.keys:
                assert set(links.ends[k].cards) <= set(end.cards), (end, k)
    # a chart's overview and related rows are on its own card, related work on the card it
    # names too, and on no other
    shown: dict[str, set[str]] = {}
    for anchor, card in links.cards.items():
        for dep in (*card.overview, *card.related):
            shown.setdefault(dep.id, set()).add(anchor)
    for dep in links.deps:
        if dep.group == "overview":
            assert shown[dep.id] == {dep.dependent.owner}, dep.link
        elif dep.group == "related":
            assert dep.dependent.owner in shown[dep.id], dep.link
            assert shown[dep.id] <= {dep.dependent.owner, dep.prerequisite.owner}, dep.link
    # the impact of each card is the brute force's, over the links as placed
    edges = [
        (p, d, dep.state == "blocking")
        for dep in links.deps
        if dep.group == "waits" and dep.state in ("blocking", "unknown")
        for p in dep.prerequisite.keys
        for d in dep.dependent.keys
    ]
    held_by = {a: set(k) for a, k in own_streams.items()}
    for key, end in links.ends.items():
        for card in end.cards:
            held_by[card].add(key)
    named: dict[str, set[str]] = {a: set() for a in own_streams}
    for dep in links.deps:
        for end in (dep.dependent, dep.prerequisite):
            assert set(end.cards) == {c for k in end.keys for c in links.ends[k].cards}, end
            if end.owner is not None and not end.key.startswith("?"):
                named[end.owner] |= set(end.keys)
    epic_key = {ini.anchor: {str(ini.issue)} for ini in found if ini.issue is not None}
    for anchor, card in links.cards.items():
        starts = set(links.starts[anchor])
        assert starts == held_by[anchor], anchor
        waiting, unknown = _reach(edges, starts, finished)
        assert {r.end.key: r.direct for r in card.impact.waiting} == waiting, anchor
        assert {r.end.key: r.direct for r in card.impact.unknown} == unknown, anchor
        # every unsatisfied confirmed link this card holds the prerequisite of counts
        for dep in links.deps:
            if dep.group != "waits" or dep.state not in ("blocking", "unknown"):
                continue
            if anchor not in dep.prerequisite.cards:
                continue
            for d in dep.dependent.keys:
                if d not in finished and d not in starts:
                    assert d in waiting or d in unknown, (anchor, dep.link, d)
        for dep in card.waiting:
            if dep.state in ("blocking", "unknown"):
                assert any(d in waiting or d in unknown for d in dep.dependent.keys), dep.link
        # finished is asked of the keys this card holds of a link's dependent
        own = own_streams[anchor] | named[anchor] | epic_key.get(anchor, set())
        for row, dep in (*card.waits_on, *card.suggested, *card.finished):
            if not row:
                continue  # a suggestion of another card's work
            mine = [k for k in dep.dependent.keys if k in own]
            done = all(k in finished for k in (mine or dep.dependent.keys))
            assert ((row, dep) in card.finished) == done, (anchor, dep.link)

        # a card shows a link once for each side it is on, each judged by its own work: the
        # dependent side unless what it holds of it is finished, the prerequisite side when an
        # unfinished dependent is another card's work
        def open_side(dep: Dep, held: set[str] = starts) -> bool:
            mine = [k for k in dep.dependent.keys if k in held] or list(dep.dependent.keys)
            if anchor in dep.dependent.cards and not all(k in finished for k in mine):
                return True
            return anchor in dep.prerequisite.cards and any(
                k not in finished and k not in held for k in dep.dependent.keys
            )

        open_ids = [d.id for _, d in (*card.waits_on, *card.suggested)] + [
            d.id for d in card.waiting
        ]
        assert len(open_ids) == len(set(open_ids)), (anchor, "a link shown twice unfinished")
        for dep in links.deps:
            if dep.group in ("waits", "suggested"):
                assert (dep.id in open_ids) == open_side(dep), (anchor, dep.link)
            counted = (
                dep.group == "waits"
                and set(dep.prerequisite.keys) & starts
                and any(k in waiting or k in unknown for k in dep.dependent.keys if k not in starts)
            )
            if counted:  # a key counted through a link of its own: that link is shown, unfinished
                assert dep.id in open_ids, (anchor, dep.link)
        suggests = any(open_side(d) for d in links.deps if d.group == "suggested")
        assert ("suggested" in card.values()) == suggests, anchor
        # its own waiting on its own: through a blocking link, else only an unknown one
        waits = unknown_ = 0
        for k in starts - finished:
            on = [b for p, d, b in edges if d == k and p in starts and p != k]
            waits += any(on)
            unknown_ += bool(on) and not any(on)
        assert (card.impact.own, card.impact.own_unknown) == (waits, unknown_), anchor
        states = {dep.state for _, dep in card.waits_on}
        assert ("waiting" in card.values()) == ("blocking" in states)
        assert ("waited-on" in card.values()) == bool(card.impact.waiting)
    # a claim of none names every chart that was not read but the card's own chart file
    for ini in found:
        card = links.cards[ini.anchor]
        want = {"branch"} if scope.no_clone else {
            s for s in scope.unreadable if ini.chart != (REPO, s)
        }  # fmt: skip
        got = {"branch" if e.startswith("the charts of") else e.split()[1] for e in card.elsewhere}
        assert got == want, (ini.anchor, got, want)
    if not scope.no_clone and scope.shared and not scope.unreadable & set(scope.shared):
        if 100 in epic_card:
            assert links.cards[epic_card[100]].ambiguous, "two charts name one epic"


NONE = re.compile(
    r"(Nothing waits on it[^.]*|It waits on nothing that is recorded[^.]*"
    r"|No unfinished workstream of another initiative waits on its work[^.]*)\."
)


def _claims(page: str, links: Links) -> None:
    """Every claim of none a card makes is of the charts that were read when one that could hold
    the link was not, and plain when none was."""
    for anchor, card in links.cards.items():
        body = re.search(rf'<article class="init" id="{anchor}".*?</article>', page, re.S)
        assert body, anchor
        text = html.unescape(re.sub(r"<[^>]+>", " ", body[0]))
        for said in NONE.findall(" ".join(text.split())):
            limited = "in the charts that were read" in said
            assert limited == bool(card.elsewhere or card.ambiguous), (anchor, said)


def _dep_ids(deps: tuple[Dep, ...]) -> list[str]:
    return [d.id for d in deps]


@pytest.mark.parametrize("seed", range(4))
def test_links_agree_with_a_brute_force_over_random_scopes(seed: int) -> None:
    rnd = random.Random(seed)
    seen = Counter[str]()
    for n in count():
        if n >= SCOPES // 4:
            break
        scope = _Scope(rnd)
        try:
            facts, judged, charts = scope.build()
        except ValueError:
            seen["refused"] += 1
            continue
        found = initiatives(facts, judged, charts)
        lifecycles = workstreams(found, facts, charts)
        links = dependencies(found, facts, charts, lifecycles)
        _check(scope, found, links, facts, charts, lifecycles)
        seen["scopes"] += 1
        seen["links"] += len(links.deps)
        seen["index"] += sum(d.declared.startswith("index") for d in links.deps)
        seen["unknown"] += sum(d.state == "unknown" for d in links.deps)
        seen["finished"] += sum(len(c.finished) for c in links.cards.values())
        seen["impact"] += sum(len(c.impact.waiting) + len(c.impact.unknown)
                              for c in links.cards.values())  # fmt: skip
        assert len(set(_dep_ids(links.deps))) == len(links.deps)
        if n % 10 == 0:
            page = render_roadmap(facts, judged, found, charts, lifecycles=lifecycles,
                                  links=links)  # fmt: skip
            ids = re.findall(r'\sid="([^"]+)"', page)
            assert [i for i, c in Counter(ids).items() if c > 1] == [], seed
            _claims(page, links)
    assert seen["scopes"] > SCOPES // 8, seen
    for what in ("links", "index", "unknown", "finished", "impact"):
        assert seen[what], (what, seen)
