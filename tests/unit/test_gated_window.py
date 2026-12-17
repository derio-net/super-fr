"""The waiting list's merged PRs are those merged since the last final release (review t8-b1,
gates-and-queue R36a): the window `fr release status` counts, so a gate that holds no final
no longer parks the queue. A window that cannot be read fails closed, with its reason."""

from __future__ import annotations

from pathlib import Path

from fr.triage.wave_queue import GatedMerged, QueueConfig, plan_queue, states

from tests.unit.test_triage_collect import GATED_REPO, GATED_SCOPE, NOW, _gated_forge

TOKEN = "s3cr3t-t0ken"


def _facts(*prs: tuple[int, str | None, list[str]]) -> object:
    from fr.triage.collect import collect_facts
    from fr.triage.model import PullRequest

    facts = collect_facts(_gated_forge(), GATED_SCOPE, now=NOW)
    gated = [
        PullRequest(
            repo=GATED_REPO,
            number=n,
            title="t",
            state="MERGED",
            is_draft=False,
            merged_at=at,
            head_ref=f"feat/{n}",
            url=f"https://example.invalid/{n}",
            labels=labels,
            cross_repo=False,
        )  # fmt: skip
        for n, at, labels in prs
    ]
    return facts.model_copy(update={"gated_prs": gated})


def test_a_gate_merged_before_the_last_final_holds_no_wave() -> None:
    """The live case: #1915 merged before the last final still holds gate:tester; it is
    outside the window, so it parks no later wave. One merged after it, or with no merge
    date, still counts (fail closed)."""
    from fr.triage.gated_merged import gated_reads

    facts = _facts(
        (1915, "2026-12-03T10:00:00Z", ["gate:tester"]),
        (2001, "2026-12-12T10:00:00Z", ["gate:tester"]),
        (2002, None, ["gate:tester"]),
    )
    since = {GATED_REPO: "2026-12-10T00:00:00+00:00"}
    found, unread = gated_reads(facts, [], since=since)  # type: ignore[arg-type]
    assert unread == {}
    assert [m.pr for m in found[GATED_REPO]] == [2001, 2002]
    # no final yet: every merged PR counts, as `fr release status` reads it
    found, _ = gated_reads(facts, [], since={GATED_REPO: None})  # type: ignore[arg-type]
    assert [m.pr for m in found[GATED_REPO]] == [1915, 2001, 2002]


def test_an_unreadable_window_holds_every_gated_pr_with_its_reason() -> None:
    from fr.triage.gated_merged import gated_reads

    facts = _facts((1915, "2026-12-03T10:00:00Z", ["gate:tester"]))
    why = f"\x1b[31mfatal: https://user:{TOKEN}@git.example.invalid/o/r.git"
    found, unread = gated_reads(facts, [], since={}, since_unread={GATED_REPO: why})  # type: ignore[arg-type]
    assert GATED_REPO in unread and "last final release" in unread[GATED_REPO]
    assert TOKEN not in unread[GATED_REPO] and "\x1b" not in unread[GATED_REPO]
    # a repo the caller has no window for counts every merged PR (the board's other repos)
    found, unread = gated_reads(facts, [], since={})  # type: ignore[arg-type]
    assert unread == {} and [m.pr for m in found[GATED_REPO]] == [1915]


def test_the_stale_gate_of_a_finished_wave_does_not_park_a_later_gated_pr() -> None:
    """t8's probe, flipped: with #1915 outside the window, the wave-31 gated batch joins."""
    from fr.triage.gated_merged import gated_reads

    from tests.unit.test_wave_queue_planner import _approved, _batch, _live, _qs

    facts = _facts((1915, "2026-12-03T10:00:00Z", ["gate:tester"]))
    found, unread = gated_reads(facts, [], since={GATED_REPO: "2026-12-10T00:00:00+00:00"})  # type: ignore[arg-type]
    batches = [_batch("g31", 1, wave=31, events=[_approved(100, 10)])]
    live = {"g31": _live(100, "head-g31", labels=("gate:tester",))}
    qs = _qs(
        batches, {"g31": "pr-open"}, live=live, config=QueueConfig(depth=2),
        gated_merged=found.get(GATED_REPO, ()), gated_unread=unread.get(GATED_REPO, ""),
    )  # fmt: skip
    assert plan_queue(qs).waiting == ()
    assert not states(qs)["g31"].startswith("waiting")
    held = (GatedMerged(pr=1915, wave=30, gates=("tester",)),)
    assert plan_queue(_qs(batches, {"g31": "pr-open"}, live=live, config=QueueConfig(depth=2),
                          gated_merged=held)).waiting == ("g31",)  # fmt: skip


def test_the_driver_reads_each_repos_window_from_its_clone(tmp_path: Path) -> None:
    from fr.triage import wave_driver_reads
    from fr.triage.gitseam import GitError

    class Ok:
        def _fetched_reader(self, repo: str) -> object:
            return object()

    class Bad:
        def _fetched_reader(self, repo: str) -> object:
            raise GitError(f"fatal: https://user:{TOKEN}@git.example.invalid/o/r.git")

    import fr.triage.release_facts as rf

    original = rf.final_since
    try:
        rf.final_since = lambda checkout: "2026-12-10T00:00:00+00:00"  # type: ignore[assignment]
        since, unread = wave_driver_reads.ReadsMixin._final_since(Ok(), {"o/r"})  # type: ignore[arg-type]
        assert since == {"o/r": "2026-12-10T00:00:00+00:00"} and unread == {}
    finally:
        rf.final_since = original
    since, unread = wave_driver_reads.ReadsMixin._final_since(Bad(), {"o/r"})  # type: ignore[arg-type]
    assert since == {} and TOKEN not in unread["o/r"]
