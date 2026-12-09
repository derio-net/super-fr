"""What a `fr placement move` waits for in the triage state (spec 2026-12-09-quiet-cutover
R44; plan 2026-12-07-cutover phase 4, task 3).

`busy(repo)` is the queue port `fr.placement.move.blockers` reads, filled by
`fr placement move` (`fr.commands.placement_cmd`): one line per queue entry of *repo* that is
building, testing or green (`wave_queue.queue_view`'s states) and per batch of *repo* whose
close-out is under way (`batch.closeout_state`), and per collected close-out whose start
marker has not ended (`batch_drive.collected_under_way`). It reads every scope's `judgements.yaml`
in this host's triage cache (`~/.cache/fr/triage/<scope>/`, spec 2026-11-19 R17), with no
sync and no write: a scope whose state cannot be read is a line of its own, since fr cannot
tell that nothing of the repo is in flight there.
"""

from __future__ import annotations

from pathlib import Path

from fr.triage.batch import closeout_state
from fr.triage.batch_drive import collected_under_way
from fr.triage.errors import TriageError
from fr.triage.model import Judgements, Scope, legacy_state_dir, load_judgements
from fr.triage.wave_queue import QueuePlan, queue_view, replay

IN_FLIGHT = frozenset({"building", "testing", "green"})
"""The entry states of R25 that mean the queue is building or landing (R44)."""


def _cache_dirs(repo: str) -> list[Path]:
    """Every scope directory of this host's triage cache, sorted."""
    top = legacy_state_dir(Scope(kind="repo", target=repo)).parent
    return sorted(p for p in top.iterdir() if p.is_dir()) if top.is_dir() else []


def judged(judgements: Judgements, repo: str) -> list[str]:
    """*judgements*' lines for *repo* (`owner/repo`, case-insensitive). A batch is matched
    by its repo's name (`<repo-name>#<n>` keys, spec 2026-09-25 §3.D)."""
    want = repo.lower()
    name = want.rpartition("/")[2]  # a batch's keys name the repo, not its owner
    out: list[str] = []
    records = [r for r in judgements.queues if r.repo.lower() == want]
    if records:
        record = records[-1]
        rep = replay(record)
        entries = tuple(k for k in rep.order if k not in rep.landed and k not in rep.ejected)
        plan = QueuePlan(repo, "open", record.wave, (), entries=entries)
        for key, state in queue_view(plan, record).entries:
            if state in IN_FLIGHT:
                out.append(f"queue entry {key} of {repo} is {state} (wave {record.wave})")
    for batch in judgements.batches:
        if batch.repo_name == name and closeout_state(batch) == "started":
            out.append(f"batch {batch.id}'s close-out is under way")
    for marker in judgements.closeouts:  # a collected close-out (review p4-r4)
        if marker.repo.lower() == want and collected_under_way(marker.repo, [marker]):
            out.append(f"collected close-out {marker.branch} of {repo} is under way")
    return out


def busy(repo: str) -> list[str]:
    """Every line of every cached scope for *repo*."""
    out: list[str] = []
    for scope_dir in _cache_dirs(repo):
        path = scope_dir / "judgements.yaml"
        if not path.is_file():
            continue
        try:
            out += judged(load_judgements(path), repo)
        except TriageError as e:
            out.append(f"the triage state {path} could not be read ({e})")
    return out
