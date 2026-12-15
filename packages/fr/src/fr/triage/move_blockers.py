"""What a `fr placement move` waits for in the triage state (spec 2026-12-09-quiet-cutover
R44; plan 2026-12-07-cutover phase 4, task 3).

`busy(repo)` is the queue port `fr.placement.move.blockers` reads, filled by
`fr placement move` (`fr.commands.placement_cmd`): one line per queue entry of *repo* that is
building, testing or green (`wave_queue.queue_view`'s states) and per batch of *repo* whose
close-out is under way (`batch.closeout_state`), and per collected close-out whose start
marker has not ended (`batch_drive.collected_under_way`). It reads every scope's `judgements.yaml`
in this host's triage cache (`~/.cache/fr/triage/<scope>/`, spec 2026-11-19 R17) and every
durable state branch `fr-triage/<scope-id>` on the product's origin and on each state repo
a scope names (review p4-r3: another host's driver), with no sync and no write to the
cache: what cannot be read is a line of its own, since fr cannot tell that nothing of the
repo is in flight there.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import yaml

from fr.triage import gitseam
from fr.triage.batch import closeout_state
from fr.triage.batch_drive import collected_under_way
from fr.triage.errors import TriageError
from fr.triage.model import (
    JUDGEMENTS_READS,
    Judgements,
    Scope,
    _check_schema,
    legacy_state_dir,
    load_judgements,
)
from fr.triage.scope_config import load_durable
from fr.triage.state_ref import REF_PREFIX
from fr.triage.wave_queue import (
    CLEAR_COMMAND,
    HOLD_REF,
    QueuePlan,
    parse_hold,
    queue_view,
    replay,
)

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


def held(product: Path) -> list[str]:
    """The line of the merge queue's hold on the product's origin while it is `open`: a wave is
    landing. However old it is: an old one is a queue that stopped half-way, and the line says
    how it is cleared. One that cannot be read is a line too; no hold, or no origin, is none."""
    try:
        if not gitseam.git_ok(["remote", "get-url", "origin"], product):
            return []
        sha = gitseam.remote_ref(product, "origin", HOLD_REF)
        if sha is None:
            return []
        if not gitseam.has_commit(product, sha):
            # no ref is written: this may run for a command that only looks
            gitseam.git(["fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=",
                         "origin", HOLD_REF], product)  # fmt: skip
        hold = parse_hold(gitseam.git(["show", "-s", "--format=%B", sha], product))
    except gitseam.GitError as e:
        return [f"the merge queue's hold on origin could not be read ({e}); fr does not go on "
                "while it cannot tell whether a wave is landing"]  # fmt: skip
    if hold is None:
        return [f"the merge queue's hold on origin ({HOLD_REF}) is no hold fr can read; when no "
                f"queue runs, clear it with `{CLEAR_COMMAND}`"]  # fmt: skip
    if hold.state != "open":
        return []
    wave = "a lone entry" if hold.wave is None else f"wave {hold.wave}"
    return [
        f"the merge queue is landing {wave} of scope {hold.scope} (its hold was last refreshed "
        f"{hold.refreshed}); let it drain, or, when no driver runs any more, clear the hold with "
        f"`{CLEAR_COMMAND}`"
    ]


FETCHED: str = "refs/fr/move-blockers/"
"""Where the state branches are fetched for one read, in the product clone; deleted after."""


def _state_repos(product: Path, dirs: list[Path]) -> tuple[list[str], list[str]]:
    """The state repos (`owner/repo`) a scope covering the product may keep its state in:
    the product's declared `triage.state_repo` and each cached scope's recorded one. Its
    second item names what could not be read."""
    from fr.settings import SettingsError
    from fr.settings.load import load_settings

    found: list[str] = []
    unread: list[str] = []
    try:
        declared = load_settings(product).settings.triage.state_repo
    except SettingsError as e:
        unread.append(f"the product's settings could not be read ({e})")
    else:
        found += [declared] if declared else []
    for scope_dir in dirs:
        try:
            recorded = load_durable(scope_dir).state_repo
        except TriageError as e:
            unread.append(f"the triage scope {scope_dir} could not be read ({e})")
        else:
            found += [recorded] if recorded else []
    return sorted(set(found)), unread


def _branch_lines(product: Path, remote: str, label: str, repo: str) -> list[str]:
    """*repo*'s lines in every state branch (`fr-triage/<scope-id>`, any host's) on
    *remote*, fetched into the product clone and read there; a remote that cannot be read
    is a line of its own (review p4-r3: fr cannot tell then that nothing is in flight)."""
    cannot = (
        "fr will not move while it cannot tell whether a queue entry or close-out of "
        f"{repo} is in flight there"
    )
    try:
        listed = gitseam.git(["ls-remote", remote, f"{REF_PREFIX}*"], product)
        refs = [line.split("\t", 1)[1] for line in listed.splitlines() if "\t" in line]
        if refs:
            gitseam.git(
                ["fetch", "--quiet", "--no-tags", remote,
                 *(f"+{r}:{FETCHED}{r.removeprefix(REF_PREFIX)}" for r in refs)],
                product,
            )  # fmt: skip
    except gitseam.GitError as e:
        return [f"the triage state branches on {label} could not be read ({e}); {cannot}"]
    out: list[str] = []
    try:
        for ref in refs:
            local = f"{FETCHED}{ref.removeprefix(REF_PREFIX)}"
            data = gitseam.show_bytes(product, local, "judgements.yaml")
            if data is None:
                continue
            where = Path(f"{label}:{ref}:judgements.yaml")
            try:
                doc = _check_schema(where, yaml.safe_load(data), JUDGEMENTS_READS)
                out += judged(Judgements.model_validate(doc), repo)
            except (TriageError, yaml.YAMLError, ValueError) as e:
                out.append(f"the triage state {where} could not be read ({e}); {cannot}")
    finally:
        for ref in refs:
            gitseam.git_ok(
                ["update-ref", "-d", f"{FETCHED}{ref.removeprefix(REF_PREFIX)}"], product
            )
    return out


def busy(
    repo: str,
    *,
    product: Path | None = None,
    state_remote: Callable[[str], str] | None = None,
) -> list[str]:
    """Every line for *repo*: each cached scope's, and, given the *product* clone and the
    *state_remote* factory (`owner/repo` -> git remote), every scope's durable state branch
    on the product's origin and on each state repo a scope may name (review p4-r3), so a
    driver on another host is seen too. Fails closed: whatever cannot be read is a line."""
    out: list[str] = []
    dirs = _cache_dirs(repo)
    for scope_dir in dirs:
        path = scope_dir / "judgements.yaml"
        if not path.is_file():
            continue
        try:
            out += judged(load_judgements(path), repo)
        except TriageError as e:
            out.append(f"the triage state {path} could not be read ({e})")
    if product is not None and state_remote is not None:
        repos, unread = _state_repos(product, dirs)
        out += unread
        out += _branch_lines(product, "origin", f"origin ({repo})", repo)
        for state_repo in repos:
            if state_repo.lower() != repo.lower():  # the product's own is origin, read above
                out += _branch_lines(product, state_remote(state_repo), state_repo, repo)
    return list(dict.fromkeys(out))
