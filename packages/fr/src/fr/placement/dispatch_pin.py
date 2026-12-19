"""Quiet dispatch is pinned to the applied plan and spec (spec
2026-12-quiet-cleanup-and-default R42, decision D28).

Under quiet a plan and its spec live on `origin/fr`, a branch fr pushes without review. A
runner must not execute whatever that branch says at the moment it ticks, so `fr apply
--to <runner> --yes` proposes a **pin** on the protected configuration branch `fr-config`
(`.fr/dispatch-pins/<feature>--<plan>.yaml`, named by `fr.config.space.dispatch_pin`), as a
pull request through `fr.config.change.open_change`. The pin names the product repo, the
feature, the plan, the runner, the unit (`phase` and the phase numbers), the `origin/fr`
commit applied, each phase's tracker at that commit, the login whose issues may track a
phase untracked then, and a digest of the spec and of each phase's execution inputs.
Nothing is queued, tracked or created until it merges.

`verified` is the one check apply, discovery and every tick run, fresh each time (no answer
is kept across calls): `fr-config` is enforced (`fr.config.protection.branch_protection`,
read again), the pin there parses strictly, names exactly this repo, feature, plan, runner
and unit, its commit is on `origin/fr`, the bytes there hash to its digest and hold its
trackers, the bytes on `origin/fr`'s tip still have that digest, and every phase's tracker
is the one the pin binds (`_routing`). Anything else refuses with a `PinError` naming why;
nothing falls back to the tip, an issue marker or an earlier pin. A runner is handed the
bytes at the pinned commit (`runner_plan`), never the tip's.

The digest leaves out only fr's own progress: a phase's `tracking_issue` and its `state`
block (step states, tick times, notes, completion). So a tick, a tracking write or a
completion on `origin/fr` keeps the pin valid, and any other change to the folder or the
spec needs a fresh apply, which proposes a new pin. A tracker is routing, not progress: a
phase tracked at the pinned commit keeps that tracker; one untracked then takes the first
tracker written after it on `origin/fr`, and only an issue in the plan's reviewed target
repo, authored by the pin's login and carrying fr's marker for the phase. Any later change
of a tracker holds the plan until a fresh apply pins the new one.

Enforcement proves a rule, not who reviewed a tip: the operator keeps a trusted
`fr-config` baseline, no bypass actor, a configuration app that only opens pull requests,
and a human approving each pin (docs/explainers/fr-dispatch.md).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

import yaml

from fr.parser import DispatchSnapshot, Plan, PlanSchemaError, parse_folder
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.config.change import Opened
    from fr.ghclient import GhClient
    from fr.placement.dispatch import QuietPlans

PIN_SCHEMA: Final = 1
UNIT: Final = "phase"
_STRINGS: Final = (
    "repo",
    "feature",
    "plan",
    "runner",
    "unit",
    "commit",
    "directory",
    "spec",
    "digest",
    "author",
)
_KEYS: Final = frozenset({"fr_dispatch_pin", "phases", "trackers", *_STRINGS})
_COMMIT: Final = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
_PHASE_FILE: Final = re.compile(r"(\d{2})\.yaml")
_WALK_LIMIT: Final = 500
"""How far back `introduced` looks for the first commit holding today's inputs."""

Trackers = tuple[tuple[int, str | None], ...]
"""Each phase and its tracking issue URL (None: untracked), by phase number."""


class PinError(SettingsError):
    """The plan's dispatch is not authorized by a verified pin; the message says why."""


class PinHoldError(PinError):
    """`fr-config`'s protection is not verified (unprotected, unknown or unreadable): no pin
    there is authority, so none is proposed either."""


def _reapply(plan: str, runner: str) -> str:
    return (
        f"run `fr apply {plan} --to {runner} --yes` and merge the pin pull request it opens "
        "after review"
    )


@dataclass(frozen=True)
class Pin:
    """One dispatch pin, as `fr-config` holds it."""

    repo: str
    feature: str
    plan: str
    runner: str
    unit: str
    phases: tuple[int, ...]
    commit: str
    directory: str
    spec: str
    digest: str
    author: str
    trackers: Trackers

    def text(self) -> str:
        """The file fr proposes: a comment saying what approving it authorizes, then the
        fields."""
        body = {
            "fr_dispatch_pin": PIN_SCHEMA,
            "repo": self.repo,
            "feature": self.feature,
            "plan": self.plan,
            "runner": self.runner,
            "unit": self.unit,
            "phases": list(self.phases),
            "commit": self.commit,
            "directory": self.directory,
            "spec": self.spec,
            "digest": self.digest,
            "author": self.author,
            "trackers": dict(self.trackers),
        }
        phases = ", ".join(str(n) for n in self.phases)
        head = (
            f"# Approving this pin lets runner `{self.runner}` take phases {phases} of plan\n"
            f"# `{self.plan}` ({self.repo}, feature {self.feature}) with exactly the plan folder\n"
            f"# and spec at origin/fr {self.commit}, tracked by the issues under `trackers`;\n"
            f"# a phase untracked there takes only an issue `{self.author}` creates under\n"
            "# this pin.\n"
            "# Review those bytes before approving; any later change to them, other than fr's\n"
            "# own progress fields, or of a tracker needs a new pin.\n"
        )
        return head + yaml.safe_dump(body, sort_keys=False)


def _strict(value: object, kind: type) -> bool:
    """*value* is exactly of *kind* (a `bool` is no `int`)."""
    return type(value) is kind


def parse_pin(text: str) -> Pin:
    """*text* as a pin, strictly: YAML with no repeated key, every key and nothing else,
    each of its exact type (a `bool` or a float is never a number). Anything else (an older
    or unknown format included) is a `PinError`."""
    from fr.yamlio import StrictLoader

    try:
        doc = yaml.load(text, Loader=StrictLoader)  # noqa: S506 — a safe loader
    except yaml.YAMLError as e:
        raise PinError(f"unreadable dispatch pin: {e}") from e
    if (
        not isinstance(doc, dict)
        or not _strict(doc.get("fr_dispatch_pin"), int)
        or doc["fr_dispatch_pin"] != PIN_SCHEMA
    ):
        raise PinError("the dispatch pin is in no format this fr reads (legacy or unknown)")
    if set(doc) != _KEYS:
        raise PinError(f"unreadable dispatch pin: keys {sorted(map(str, doc))}")
    if not all(_strict(doc[k], str) and doc[k] for k in _STRINGS):
        raise PinError("unreadable dispatch pin: a field is not a non-empty string")
    phases = doc["phases"]
    if (
        not _strict(phases, list)
        or not phases
        or not all(_strict(n, int) and n >= 1 for n in phases)
        or phases != sorted(set(phases))
    ):
        raise PinError("unreadable dispatch pin: phases must be ascending phase numbers")
    trackers = doc["trackers"]
    if not _strict(trackers, dict) or not all(
        _strict(n, int) and (url is None or (_strict(url, str) and url))
        for n, url in trackers.items()
    ):
        raise PinError("unreadable dispatch pin: trackers must map phase numbers to issue URLs")
    if not _COMMIT.fullmatch(doc["commit"]) or not _DIGEST.fullmatch(doc["digest"]):
        raise PinError("unreadable dispatch pin: commit or digest malformed")
    return Pin(
        **{k: doc[k] for k in _STRINGS},
        phases=tuple(phases),
        trackers=tuple(sorted(trackers.items())),
    )


def _phase_doc(name: str, text: str) -> Any:
    from fr.types import PhaseDoc

    try:
        return PhaseDoc.model_validate(yaml.safe_load(text))
    except Exception as e:  # noqa: BLE001 — any parse failure is an unreadable input
        raise PinError(f"{name}: unreadable phase: {e}") from e


def _phase_inputs(name: str, text: str) -> dict[str, Any]:
    """A phase's execution inputs: the parsed document without fr's progress fields."""
    doc = _phase_doc(name, text)
    inputs: dict[str, Any] = doc.model_dump(
        mode="json", exclude={"phase": {"tracking_issue"}, "state": True}
    )
    return inputs


def execution_digest(source: DispatchSnapshot) -> str:
    """The digest a pin carries: the spec's bytes, every non-phase file of the folder byte
    for byte, and each phase's execution inputs (`_phase_inputs`)."""
    files: dict[str, str] = {}
    phases: dict[str, Any] = {}
    for name, text in sorted(source.files.items()):
        if _PHASE_FILE.fullmatch(name):
            phases[name] = _phase_inputs(name, text)
        else:
            files[name] = text
    doc = {
        "directory": source.directory,
        "spec": {"path": source.spec, "text": source.spec_text},
        "files": files,
        "phases": phases,
    }
    canon = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canon.encode("utf-8", "surrogateescape")).hexdigest()


def phase_numbers(source: DispatchSnapshot) -> tuple[int, ...]:
    """The phases the folder of *source* holds, by file name."""
    return tuple(sorted(int(m.group(1)) for n in source.files if (m := _PHASE_FILE.fullmatch(n))))


def trackers_of(source: DispatchSnapshot) -> Trackers:
    """Each phase of *source* and its `tracking_issue`."""
    return tuple(
        (n, _phase_doc(name, source.files[name]).phase.tracking_issue or None)
        for n in phase_numbers(source)
        for name in (f"{n:02d}.yaml",)
    )


def _at(pushed: QuietPlans, source: DispatchSnapshot, commit: str) -> DispatchSnapshot:
    """*source*'s folder and spec as *commit* of origin/fr holds them."""
    from fr.artifacts.view import ViewUnreachable

    directory, spec = source.directory, source.spec
    try:
        texts = pushed.view.dispatch_files([directory, spec], commit=commit)
    except (ViewUnreachable, SettingsError) as e:
        raise PinError(f"cannot read the pinned inputs at {commit[:12]}: {e}") from e
    if spec not in texts:
        raise PinError(f"the pinned commit {commit[:12]} holds no {spec}")
    spec_text = texts.pop(spec)
    files = {p.removeprefix(directory + "/"): t for p, t in texts.items()}
    if not files:
        raise PinError(f"the pinned commit {commit[:12]} holds no {directory}")
    return DispatchSnapshot(
        commit, directory, MappingProxyType(files), spec, spec_text, source.product
    )


def _git(repo: Path, *args: str) -> tuple[int, str]:
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(repo, *args)
    except GitUnavailableError as e:
        raise PinError(f"git: {e}") from e
    return done.returncode, done.stdout


def introduced(pushed: QuietPlans, source: DispatchSnapshot) -> str:
    """The oldest commit of origin/fr's first-parent line, back from the tip (at most
    `_WALK_LIMIT` commits), whose inputs still have today's digest and trackers: the commit
    a pin names. Commits that changed only progress do not move it; a pending proposal
    past the walk is reused by `_reusable`, not proposed again."""
    want = (execution_digest(source), trackers_of(source))
    code, out = _git(
        pushed.repo,
        "rev-list",
        "--first-parent",
        f"--max-count={_WALK_LIMIT}",
        source.commit,
        "--",
        source.directory,
        source.spec,
    )
    if code != 0:
        raise PinError(f"cannot read origin/fr history of {source.directory}")
    found = source.commit
    for commit in out.split():
        try:
            at = _at(pushed, source, commit)
            if (execution_digest(at), trackers_of(at)) != want:
                break
        except PinError:
            break
        found = commit
    return found


def _feature(pushed: QuietPlans, source: DispatchSnapshot) -> str:
    home = pushed.layout.home_of(source.directory)
    if home is None:
        raise PinError(f"origin/fr: {source.directory} is no live plan folder")
    return home.feature


def expected(pushed: QuietPlans, plan: Plan, runner: str, author: str) -> Pin:
    """The pin `fr apply --to <runner>`, run as *author*, would propose for *plan* as
    origin/fr holds it."""
    source = plan.snapshot
    if source is None:
        raise PinError("only a plan read from origin/fr is pinned")
    commit = introduced(pushed, source)
    return Pin(
        repo=source.product,
        feature=_feature(pushed, source),
        plan=plan.meta.plan,
        runner=runner,
        unit=UNIT,
        phases=phase_numbers(source),
        commit=commit,
        directory=source.directory,
        spec=source.spec,
        digest=execution_digest(source),
        author=author,
        trackers=trackers_of(source),
    )


def pin_path(feature: str, plan: str) -> str:
    """The pin's path in `fr-config`'s tree."""
    from fr.config.space import dispatch_pin, rel

    try:
        return rel(dispatch_pin(feature, plan))
    except ValueError as e:
        raise PinError(str(e)) from e


def read_pin(repo: Path, feature: str, plan: str) -> Pin | None:
    """The pin of *plan* at `origin/fr-config` as last fetched; None when there is none."""
    from fr.artifacts import paths
    from fr.settings.load import show_at_commit

    code, sha = _git(repo, "rev-parse", "--verify", "--quiet", f"{paths.SWITCH_REF}^{{commit}}")
    if code != 0 or not sha.strip():
        raise PinError("origin/fr-config cannot be read; fetch it and retry")
    try:
        text = show_at_commit(repo, sha.strip(), pin_path(feature, plan))
    except SettingsError as e:
        raise PinError(f"unreadable dispatch pin: {e}") from e
    return None if text is None else parse_pin(text)


def require_enforced(repo: Path, gh: GhClient) -> str:
    """`fr-config` is enforced on the forge, asked again now (`PinHoldError` otherwise); the
    `owner/repo` whose `fr-config` that is."""
    from fr.config import protection
    from fr.config.space import quiet_config_space

    protection.forget()  # nothing kept across ticks: a lifted rule stops the next one
    target = protection.config_target(quiet_config_space(repo))
    if target is None:
        raise PinHoldError(
            "fr-config is not protected: origin is not a forge repository fr can ask"
        )
    slug, branch = target
    try:
        answer = protection.branch_protection(gh, slug, branch)
    except protection.ProtectionError as e:
        raise PinHoldError(f"fr-config protection is unknown: {e}") from e
    if not isinstance(answer, protection.Enforced):
        raise PinHoldError(
            f"{branch} on {slug} is not protected ({answer.reason}); {protection.fix_text(branch)}"
        )
    return slug


def _bind(
    pin: Pin, repo: str, feature: str, plan: str, runner: str, source: DispatchSnapshot
) -> None:
    """The pin names exactly this repo, feature, plan, runner, unit and inputs' paths."""
    want = {
        "repo": repo,
        "feature": feature,
        "plan": plan,
        "runner": runner,
        "unit": UNIT,
        "directory": source.directory,
        "spec": source.spec,
    }
    for field, value in want.items():
        if getattr(pin, field) != value:
            raise PinError(f"the dispatch pin names {field} {getattr(pin, field)!r}, not {value!r}")


def _tracking(text: str | None) -> str | None:
    """A phase file's `tracking_issue`; None when the file or the field is not there or
    the file does not read (which a reference value then counts as a change)."""
    if text is None:
        return None
    try:
        doc = yaml.safe_load(text)
        value = doc["phase"].get("tracking_issue")
    except yaml.YAMLError, TypeError, KeyError, AttributeError:
        return None
    return value if isinstance(value, str) and value else None


def _history(
    pushed: QuietPlans, source: DispatchSnapshot, since: str, phases: tuple[int, ...]
) -> list[dict[int, str | None]]:
    """Each phase's tracker at every commit of origin/fr's first-parent line after *since*
    up to the tip read, oldest first: one `rev-list` and one `cat-file --batch`."""
    from fr.artifacts.view import ViewUnreachable, _cat_each

    code, out = _git(
        pushed.repo,
        "rev-list",
        "--first-parent",
        "--reverse",
        f"{since}..{source.commit}",
        "--",
        source.directory,
    )
    if code != 0:
        raise PinError(f"cannot read origin/fr history of {source.directory}")
    commits = out.split()
    names = {n: f"{source.directory}/{n:02d}.yaml" for n in phases}
    try:
        texts = _cat_each(pushed.repo, [(c, name) for c in commits for name in names.values()])
    except ViewUnreachable as e:
        raise PinError(f"cannot read origin/fr history of {source.directory}: {e}") from e
    return [{n: _tracking(texts.get((c, name))) for n, name in names.items()} for c in commits]


def _prove(
    gh: GhClient,
    pin: Pin,
    plan: Plan,
    pinned: DispatchSnapshot,
    number: int,
    url: str,
    target: str,
) -> None:
    """The tracker *url*, first written for phase *number* after the pinned commit, is one
    fr created under this pin: in the plan's reviewed target repo, authored by the pin's
    login, and its body opening with the header `fr apply` renders for this phase under
    this pin (`fr.render.tracking_header`: the plan line `fr@<pinned commit>:<folder>` and
    fr's marker for the phase, each in place), the issue line naming *url* or still
    "(assigned on create)". A marker or plan line anywhere else, or a header written for
    another pin's commit, proves nothing."""
    from fr._urls import parse_issue_url
    from fr.render import tracking_header

    try:
        repo, issue = parse_issue_url(url)
    except ValueError as e:
        raise PinError(f"phase {number}'s tracker {url} is no issue URL") from e
    if repo.lower() != target.lower():
        raise PinError(
            f"phase {number}'s tracker {url} is not in {target}, the plan's reviewed target repo"
        )
    record = gh.view_issue_record(repo, issue)
    login = str((record.get("author") or {}).get("login", ""))
    if login != pin.author:
        raise PinError(
            f"phase {number}'s tracker {url} is authored by {login or 'nobody'}, not "
            f"{pin.author}, whom the pin names"
        )
    try:
        same = parse_issue_url(str(record.get("url", ""))) == (repo, issue)
    except ValueError:
        same = False
    body = str(record.get("body", ""))
    under_pin = replace(plan, pinned=pinned)
    phase = next(doc for doc in plan.phases if doc.phase.number == number)
    created = phase.model_copy(
        update={"phase": phase.phase.model_copy(update={"tracking_issue": None})}
    )
    headers = (tracking_header(under_pin, phase), tracking_header(under_pin, created))
    if not same or not body.startswith(headers) or body.count("<!-- fr-dispatch ") != 1:
        raise PinError(
            f"phase {number}'s tracker {url} does not open with the header and marker fr "
            f"writes for this phase under the pin (fr@{pin.commit}:{pin.directory}); it was "
            "not made by this pin's apply"
        )


def _routing(
    pushed: QuietPlans, gh: GhClient | None, pin: Pin, plan: Plan, pinned: DispatchSnapshot,
    target: str,
) -> None:  # fmt: skip
    """Every phase's tracker on origin/fr's tip is the one the pin binds: the tracker at the
    pinned commit, or, for a phase untracked there, the first one written after it, which
    `_prove` checks (skipped without *gh*: only the preview). A tracker that changed after
    either, cleared included, or that two phases share, refuses."""
    source = plan.snapshot
    assert source is not None
    reviewed = dict(trackers_of(pinned))
    if dict(pin.trackers) != reviewed:
        raise PinError(
            f"the dispatch pin's trackers are not those at {pin.commit[:12]} (the pin was edited)"
        )
    tip = dict(trackers_of(source))
    states = [*_history(pushed, source, pin.commit, pin.phases), tip]
    owner: dict[str, int] = {}
    for n in pin.phases:
        bound, first = reviewed.get(n), None
        for state in states:
            value = state.get(n)
            if bound is None:
                bound = first = value
            elif value != bound:
                raise PinError(
                    f"phase {n}'s tracker changed from {bound} to {value or 'none'} after the "
                    "pin was approved; a fresh apply pins the new one"
                )
        if bound is None:
            continue
        if bound in owner:
            raise PinError(f"phases {owner[bound]} and {n} share the tracker {bound}")
        owner[bound] = n
        if first is not None and gh is not None:
            _prove(gh, pin, plan, pinned, n, first, target)


def _verify(
    pushed: QuietPlans, gh: GhClient | None, plan: Plan, runner: str | None, *, protected: bool
) -> tuple[Plan, Pin]:
    from fr.placement.dispatch import require_current

    source = plan.snapshot
    if source is None:
        raise PinError("only a plan read from origin/fr is pinned")
    if not runner:
        raise PinError("quiet dispatch needs the runner its pin names")
    origin: str | None = None
    if protected:
        assert gh is not None
        require_current(pushed.repo)
        origin = require_enforced(pushed.repo, gh)
    feature = _feature(pushed, source)
    reapply = _reapply(plan.meta.plan, runner)
    pin = read_pin(pushed.repo, feature, plan.meta.plan)
    if pin is None:
        raise PinError(f"{plan.meta.plan} has no dispatch pin on fr-config; {reapply}")
    try:
        _bind(pin, source.product, feature, plan.meta.plan, runner, source)
        if origin is not None and pin.repo.lower() != origin.lower():
            # the pin must name the repository whose protected fr-config holds it
            raise PinError(f"the dispatch pin names repo {pin.repo!r}, not {origin!r}")
        code, _ = _git(pushed.repo, "merge-base", "--is-ancestor", pin.commit, source.commit)
        if code != 0:
            raise PinError(f"the pinned commit {pin.commit[:12]} is not on origin/fr")
        pinned = _at(pushed, source, pin.commit)
        if execution_digest(pinned) != pin.digest:
            raise PinError(
                f"the inputs at {pin.commit[:12]} do not hash to the pin's digest (the pin was "
                "edited)"
            )
        if phase_numbers(pinned) != pin.phases:
            raise PinError(
                f"the dispatch pin names unit phases {list(pin.phases)}, not "
                f"{list(phase_numbers(pinned))}"
            )
        try:
            parsed = parse_folder(Path(pushed.repo) / source.directory, files=pinned.files)
        except PlanSchemaError as e:
            raise PinError(f"the pinned plan does not parse: {e}") from e
        if parsed.meta.plan != pin.plan:
            raise PinError(f"the pinned folder holds plan {parsed.meta.plan}, not {pin.plan}")
        if execution_digest(source) != pin.digest:
            raise PinError(
                f"execution inputs changed on origin/fr since {pin.commit[:12]} was applied"
            )
        _routing(pushed, gh, pin, plan, pinned, parsed.meta.target_repo)
    except PinError as e:
        raise PinError(f"{plan.meta.plan}: {e}; {reapply}") from e
    return replace(plan, pinned=pinned), pin


def verified(
    pushed: QuietPlans,
    gh: GhClient | None,
    plan: Plan,
    runner: str | None,
    *,
    protected: bool = True,
) -> Plan:
    """*plan* (read from origin/fr's tip) with `pinned` set to the bytes its merged pin
    authorizes, or `PinError` naming why not. *protected* False skips the forge reads (only
    `fr apply`'s preview, which authorizes nothing)."""
    return _verify(pushed, gh, plan, runner, protected=protected)[0]


def runner_plan(plan: Plan) -> Plan:
    """The plan a runner is given: *plan* (verified, so `pinned` is set) with its metadata,
    phases, prose and phase texts read from the pinned bytes, and its snapshot those bytes.
    Progress on origin/fr's tip drives eligibility and the tracker, never a runner."""
    pinned = plan.pinned
    if pinned is None:
        raise PinError(f"{plan.meta.plan}: no verified dispatch pin")
    try:
        parsed = parse_folder(plan.dir, files=pinned.files)
    except PlanSchemaError as e:
        raise PinError(f"{plan.meta.plan}: the pinned plan does not parse: {e}") from e
    return replace(
        plan,
        meta=parsed.meta,
        phases=parsed.phases,
        prose=parsed.prose,
        phase_texts=parsed.phase_texts,
        snapshot=pinned,
    )


def pinned_changes(
    pushed: QuietPlans, pinned: DispatchSnapshot, current: DispatchSnapshot
) -> list[str]:
    """What changed in the execution inputs of the pinned bytes on origin/fr's tip read as
    *current*: the folder, the spec, or both. Progress changes nothing; a pinned commit no
    longer on origin/fr changes both."""
    code, _ = _git(pushed.repo, "merge-base", "--is-ancestor", pinned.commit, current.commit)
    if code != 0:
        return [pinned.directory, pinned.spec]
    changed = []
    folder = replace(current, spec=pinned.spec, spec_text=pinned.spec_text)
    if execution_digest(folder) != execution_digest(pinned):
        changed.append(pinned.directory)
    if (current.spec, current.spec_text) != (pinned.spec, pinned.spec_text):
        changed.append(pinned.spec)
    return changed


@dataclass(frozen=True)
class Proposal:
    """A pin fr proposed: nothing is queued until it merges and the apply is run again."""

    pin: Pin
    path: str
    opened: Opened


def _head(pin: Pin, path: str) -> str:
    """The change branch of *pin*: named by every field but the commit, so progress that
    moves the commit `introduced` finds keeps the one pull request."""
    from fr.config.change import change_branch

    return change_branch(path, replace(pin, commit="").text())


def _reusable(
    pushed: QuietPlans, source: DispatchSnapshot, pin: Pin, path: str, remote: str, head: str
) -> tuple[Pin, str] | None:
    """The open proposal on *head* to reuse instead of proposing *pin*: exactly one change
    of *path* on fr-config (`proven_change`), a pin equal to *pin* but for its commit, and
    that commit proven the same inputs: on origin/fr with today's digest and trackers."""
    from fr.artifacts import paths
    from fr.config import change
    from fr.config.space import CONFIG_BRANCH

    opened = [
        pr
        for pr in change.prs_for_head(remote, head)
        if pr.get("same_repo") is True
        and str(pr.get("base", "")) == CONFIG_BRANCH
        and str(pr.get("state", "")).upper() == "OPEN"
    ]
    if not opened:
        return None
    tip = change._remote_tip(pushed.repo, head)
    code, base = _git(pushed.repo, "rev-parse", "--verify", f"{paths.SWITCH_REF}^{{commit}}")
    if tip is None or code != 0:
        return None
    text = change.proven_change(pushed.repo, tip, base.strip(), path)
    if text is None:
        return None
    try:
        held = parse_pin(text)
    except PinError:
        return None
    if replace(held, commit=pin.commit) != pin:
        return None
    if held.commit != pin.commit:
        code, _ = _git(pushed.repo, "merge-base", "--is-ancestor", held.commit, source.commit)
        if code != 0:
            return None
        at = _at(pushed, source, held.commit)
        if (execution_digest(at), trackers_of(at)) != (pin.digest, pin.trackers):
            return None
    return held, str(opened[0].get("url", ""))


def propose(pushed: QuietPlans, plan: Plan, runner: str, author: str) -> Proposal:
    """Propose *plan*'s pin on `fr-config` as a pull request (`open_change`: honours
    `git.pr`), reusing an open proposal of the same pin (`_reusable`)."""
    from fr.artifacts import paths
    from fr.config import change
    from fr.config.space import CONFIG_BRANCH
    from fr.placement import quiet

    source = plan.snapshot
    assert source is not None
    pin = expected(pushed, plan, runner, author)
    path = pin_path(pin.feature, pin.plan)
    quiet._check_config_refs(pushed.repo)
    code, remote = _git(pushed.repo, "config", "--get", "remote.origin.url")
    if code != 0 or not remote.strip():
        raise PinError("origin has no URL to propose the dispatch pin to")
    head = _head(pin, path)
    reused = _reusable(pushed, source, pin, path, remote.strip(), head)
    if reused is not None:
        return Proposal(reused[0], path, reused[1])
    merged = any(
        str(pr.get("state", "")).upper() == "MERGED"
        for pr in change.prs_for_head(remote.strip(), head)
    )
    opened = change.open_change(
        pushed.repo,
        product=pushed.repo,
        remote=remote.strip(),
        base_branch=CONFIG_BRANCH,
        base_ref=paths.SWITCH_REF,
        rel=path,
        text=pin.text(),
        message=f"chore(fr): pin dispatch of {pin.plan} to {runner}",
        # a pin of these inputs merged once and no longer holds (revoked, or its commit
        # gone): propose it afresh under its own name, never onto the merged branch
        head=None if merged else head,
    )
    return Proposal(pin, path, opened)


def authorize(pushed: QuietPlans, gh: GhClient, plan: Plan, runner: str) -> Plan | Proposal:
    """`fr apply --to --yes`: the plan with its verified pin, or the pin proposed when none
    matches. A pin whose login is not the applying one is proposed again before this login
    creates a tracker the pin would not take. An unverified `fr-config` refuses
    (`PinHoldError`) and proposes nothing."""
    login = gh.authenticated_login()
    try:
        current, pin = _verify(pushed, gh, plan, runner, protected=True)
    except PinHoldError:
        raise
    except PinError:
        return propose(pushed, plan, runner, login)
    assert plan.snapshot is not None
    untracked = any(url is None for _, url in trackers_of(plan.snapshot))
    if untracked and pin.author != login:
        return propose(pushed, plan, runner, login)
    return current


def preview(
    pushed: QuietPlans, plan: Plan, runner: str, author: str
) -> tuple[list[str], dict[str, Any]]:
    """What `fr apply --to <runner>` without `--yes` shows about the pin: what a reviewer
    would authorize, and the state of the merged pin as last fetched (no forge read)."""
    pin = expected(pushed, plan, runner, author)
    try:
        verified(pushed, None, plan, runner, protected=False)
        state = "merged; matches (fr-config protection and trackers are checked at --yes)"
    except PinError as e:
        state = f"not authorized: {e}"
    path = pin_path(pin.feature, pin.plan)
    trackers = {n: url for n, url in pin.trackers}
    lines = [
        f"dispatch pin (fr-config:{path}): {state}",
        f"  authorizes runner {pin.runner} for phases {list(pin.phases)} of {pin.plan} "
        f"({pin.repo}, feature {pin.feature})",
        f"  with {pin.directory} and {pin.spec} at origin/fr {pin.commit}",
        f"  trackers {trackers}; untracked phases take issues by {pin.author}",
        f"  digest {pin.digest}",
    ]
    doc: dict[str, Any] = {
        "path": path,
        "state": state,
        "repo": pin.repo,
        "feature": pin.feature,
        "plan": pin.plan,
        "runner": pin.runner,
        "unit": pin.unit,
        "phases": list(pin.phases),
        "commit": pin.commit,
        "directory": pin.directory,
        "spec": pin.spec,
        "digest": pin.digest,
        "author": pin.author,
        "trackers": {str(n): url for n, url in pin.trackers},
    }
    return lines, doc
