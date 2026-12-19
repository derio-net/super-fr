"""Quiet dispatch is pinned to the applied plan and spec (spec
2026-12-quiet-cleanup-and-default R42, decision D28).

Under quiet a plan and its spec live on `origin/fr`, a branch fr pushes without review. A
runner must not execute whatever that branch says at the moment it ticks, so `fr apply
--to <runner> --yes` proposes a **pin** on the protected configuration branch `fr-config`
(`.fr/dispatch-pins/<feature>--<plan>.yaml`, named by `fr.config.space.dispatch_pin`), as a
pull request through `fr.config.change.open_change`. The pin names the product repo, the
feature, the plan, the runner, the unit (`phase` and the phase numbers), the `origin/fr`
commit applied, and a digest of the spec and of each phase's execution inputs. Nothing is
queued or tracked until it merges.

`verified` is the one check apply, discovery and every tick run, fresh each time (no answer
is kept across calls): `fr-config` is enforced (`fr.config.protection.branch_protection`,
read again), the pin there parses, names exactly this repo, feature, plan, runner and unit,
its commit is on `origin/fr` and the bytes there hash to its digest, and the bytes on
`origin/fr`'s tip still have that digest. Anything else refuses with a `PinError` naming
why; nothing falls back to the tip, an issue marker or an earlier pin. A runner is handed
the bytes at the pinned commit (`Plan.pinned`), never the tip's.

The digest leaves out only fr's own progress: a phase's `tracking_issue` and its `state`
block (step states, tick times, notes, completion). So a tick, a tracking write or a
completion on `origin/fr` keeps the pin valid, and any other change to the folder or the
spec needs a fresh apply, which proposes a new pin.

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
    from collections.abc import Mapping

    from fr.config.change import Opened
    from fr.ghclient import GhClient
    from fr.placement.dispatch import QuietPlans

PIN_SCHEMA: Final = 1
UNIT: Final = "phase"
_KEYS: Final = (
    "fr_dispatch_pin",
    "repo",
    "feature",
    "plan",
    "runner",
    "unit",
    "phases",
    "commit",
    "directory",
    "spec",
    "digest",
)
_COMMIT: Final = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
_PHASE_FILE: Final = re.compile(r"(\d{2})\.yaml")
_WALK_LIMIT: Final = 500
"""How far back `introduced` looks for the first commit holding today's inputs."""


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
        }
        phases = ", ".join(str(n) for n in self.phases)
        head = (
            f"# Approving this pin lets runner `{self.runner}` take phases {phases} of plan\n"
            f"# `{self.plan}` ({self.repo}, feature {self.feature}) with exactly the plan folder\n"
            f"# and spec at origin/fr {self.commit}. Review those bytes before approving;\n"
            "# any later change to them, other than fr's own progress fields, needs a new pin.\n"
        )
        return head + yaml.safe_dump(body, sort_keys=False)


def parse_pin(text: str) -> Pin:
    """*text* as a pin, strictly: every key, nothing else, each of its type. Anything else
    (an older or unknown format included) is a `PinError`."""
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise PinError(f"unreadable dispatch pin: {e}") from e
    if not isinstance(doc, dict) or doc.get("fr_dispatch_pin") != PIN_SCHEMA:
        raise PinError("the dispatch pin is in no format this fr reads (legacy or unknown)")
    if set(doc) != set(_KEYS):
        raise PinError(f"unreadable dispatch pin: keys {sorted(map(str, doc))}")
    strings = [k for k in _KEYS[1:] if k != "phases"]
    if not all(isinstance(doc[k], str) and doc[k] for k in strings):
        raise PinError("unreadable dispatch pin: a field is not a non-empty string")
    phases = doc["phases"]
    if (
        not isinstance(phases, list)
        or not phases
        or not all(type(n) is int and n >= 1 for n in phases)
        or phases != sorted(set(phases))
    ):
        raise PinError("unreadable dispatch pin: phases must be ascending phase numbers")
    if not _COMMIT.fullmatch(doc["commit"]) or not _DIGEST.fullmatch(doc["digest"]):
        raise PinError("unreadable dispatch pin: commit or digest malformed")
    return Pin(**{k: doc[k] for k in strings}, phases=tuple(phases))


def _phase_inputs(name: str, text: str) -> dict[str, Any]:
    """A phase's execution inputs: the parsed document without fr's progress fields."""
    from fr.types import PhaseDoc

    try:
        doc = PhaseDoc.model_validate(yaml.safe_load(text))
    except Exception as e:  # noqa: BLE001 — any parse failure is an unreadable input
        raise PinError(f"{name}: unreadable phase: {e}") from e
    return doc.model_dump(mode="json", exclude={"phase": {"tracking_issue"}, "state": True})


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
    """The oldest commit of origin/fr's first-parent line, back from the tip, whose inputs
    still have today's digest: the commit a pin names. Commits that changed only progress
    do not move it, so a pending proposal stays the same pull request across them."""
    want = execution_digest(source)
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
            if execution_digest(_at(pushed, source, commit)) != want:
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


def expected(pushed: QuietPlans, plan: Plan, runner: str) -> Pin:
    """The pin `fr apply --to <runner>` would propose for *plan* as origin/fr holds it."""
    source = plan.snapshot
    if source is None:
        raise PinError("only a plan read from origin/fr is pinned")
    return Pin(
        repo=source.product,
        feature=_feature(pushed, source),
        plan=plan.meta.plan,
        runner=runner,
        unit=UNIT,
        phases=phase_numbers(source),
        commit=introduced(pushed, source),
        directory=source.directory,
        spec=source.spec,
        digest=execution_digest(source),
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


def verified(
    pushed: QuietPlans,
    gh: GhClient | None,
    plan: Plan,
    runner: str | None,
    *,
    protected: bool = True,
) -> Plan:
    """*plan* (read from origin/fr's tip) with `pinned` set to the bytes its merged pin
    authorizes, or `PinError` naming why not. *protected* False skips the forge read (only
    `fr apply`'s preview, which authorizes nothing)."""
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
    except PinError as e:
        raise PinError(f"{plan.meta.plan}: {e}; {reapply}") from e
    return replace(plan, pinned=pinned)


@dataclass(frozen=True)
class Proposal:
    """A pin fr proposed: nothing is queued until it merges and the apply is run again."""

    pin: Pin
    path: str
    opened: Opened


def propose(pushed: QuietPlans, plan: Plan, runner: str) -> Proposal:
    """Propose *plan*'s pin on `fr-config` as a pull request (`open_change`: honours
    `git.pr`, and reuses an identical open proposal)."""
    from fr.artifacts import paths
    from fr.config.change import open_change
    from fr.config.space import CONFIG_BRANCH
    from fr.placement import quiet

    pin = expected(pushed, plan, runner)
    path = pin_path(pin.feature, pin.plan)
    quiet._check_config_refs(pushed.repo)
    code, remote = _git(pushed.repo, "config", "--get", "remote.origin.url")
    if code != 0 or not remote.strip():
        raise PinError("origin has no URL to propose the dispatch pin to")
    opened = open_change(
        pushed.repo,
        product=pushed.repo,
        remote=remote.strip(),
        base_branch=CONFIG_BRANCH,
        base_ref=paths.SWITCH_REF,
        rel=path,
        text=pin.text(),
        message=f"chore(fr): pin dispatch of {pin.plan} to {runner}",
    )
    return Proposal(pin, path, opened)


def authorize(pushed: QuietPlans, gh: GhClient, plan: Plan, runner: str) -> Plan | Proposal:
    """`fr apply --to --yes`: the plan with its verified pin, or the pin proposed when none
    matches. An unverified `fr-config` refuses (`PinHoldError`) and proposes nothing."""
    try:
        return verified(pushed, gh, plan, runner)
    except PinHoldError:
        raise
    except PinError:
        return propose(pushed, plan, runner)


def preview(pushed: QuietPlans, plan: Plan, runner: str) -> tuple[list[str], dict[str, Any]]:
    """What `fr apply --to <runner>` without `--yes` shows about the pin: what a reviewer
    would authorize, and the state of the merged pin as last fetched (no forge read)."""
    pin = expected(pushed, plan, runner)
    try:
        verified(pushed, None, plan, runner, protected=False)
        state = "merged; matches (fr-config protection is checked at --yes)"
    except PinError as e:
        state = f"not authorized: {e}"
    path = pin_path(pin.feature, pin.plan)
    lines = [
        f"dispatch pin (fr-config:{path}): {state}",
        f"  authorizes runner {pin.runner} for phases {list(pin.phases)} of {pin.plan} "
        f"({pin.repo}, feature {pin.feature})",
        f"  with {pin.directory} and {pin.spec} at origin/fr {pin.commit}",
        f"  digest {pin.digest}",
    ]
    doc: Mapping[str, Any] = {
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
    }
    return lines, dict(doc)
