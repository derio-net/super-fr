"""CI as test evidence — spec 2026-10-07-cloud-triage R22, §I.

A phase unit or `deliver` may offer `evidence: {tests: ci}`: the forge's CI on
the pushed head instead of a local suite log. `verify_ci` decides whether that
claim holds and returns the witness `ci:<ci sha>+<base sha>;tree=<code tree>`,
or raises: `CiPending` (exit `CI_PENDING_EXIT`, the cursor unmoved — resolve
again when CI finishes) or `CiEvidenceRefused` (exit 2). Every refusal fires
before any write; the only writes are the caller's, after a witness.

What a green gate proves is narrower than a local log: a `pull_request`
workflow tests the synthetic merge of the head into the base, so the witness
names both shas. `;tree=` is HEAD's code tree, which is what `tests: reuse`
reads (`fr.run.evidence.suite.latest_tests_witness`).

Two rules bind a schema-2 proof to its base (spec 2026-12-batch-queue-delivery-evidence).
The current-base rule: the base CI tested is the target's tip now (`proof_base`). The queue
rule, for a batch branch whose repo's forge enforces the merge queue's proof
(`fr.queue_enforcement`, asked once per `verify_ci`): the base CI tested is read from the
merge commit it tested (`_tested_merge`) and must still be in the target's history
(`queue_base`); the queue proves the combination that lands. Its witness says
`;landing=queue` (`fr.run.witness`), and a recheck follows the rule the witness recorded.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml

from fr.checkstate import is_superseded
from fr.config.space import ConfigSpace, config_space, rel
from fr.git import GitRefusal, GitUnavailableError, git_answer, remote_default_ref
from fr.run.witness import FULL_ID, Witness, parse_witness

if TYPE_CHECKING:
    from fr.triage.model import QueueBlock

CI_PENDING_EXIT = 75
"""`fr run resolve`'s exit while a gate check has not finished (EX_TEMPFAIL):
not idle, not refused — the unit stays held until CI ends."""

CI_CONFIG = rel("ci")
"""The repo's gate-check declaration, `gate_checks: [<name>, ...]`, read at the
PR's base (`origin/<base>`) and at HEAD (§I gate checks). Under quiet and stealth
both sides are the configuration branch's tip (spec 2026-11-19-event-driven-a-la-carte
R3, `fr.config.space`)."""

WALK_LIMIT = 50
"""How many first-parent ancestors of HEAD (HEAD included) may stand in as the
CI sha while their code tree equals HEAD's (§I step 3)."""

UNKNOWN_BASE = "unknown"
"""The witness's base sha when no PR listed on the gate's run has the CI sha as
its head (§I step 6, p2-r3)."""

NO_CI_WAIT_SECONDS = 15 * 60
"""How long after HEAD was committed a walk with no check at all stays pending;
after that `verify_ci` refuses "no CI ran" (§I step 5, p2-r5)."""


ADVISORY_LINE = "fr-scope: advisory — not deliver evidence"
"""The line a pytest session that is not the whole configured suite prints on a
line of its own (this repo's `tests/conftest.py`, spec 2026-11-19-local-suite-cost
R7). `fr.run.evidence.suite.read_suite_log` refuses a `tests` log holding it as a whole line."""


def is_advisory_log(data: bytes) -> bool:
    """True when some line of `data`, stripped, is exactly `ADVISORY_LINE`. A log
    that only quotes the string inside other output is not advisory."""
    text = data.decode("utf-8", errors="replace")
    return any(line.strip() == ADVISORY_LINE for line in text.splitlines())


class CiEvidenceRefused(Exception):  # noqa: N818 — the name the plan (P2.T2) fixes
    """`tests: ci` cannot be accepted; the message says why (exit 2)."""


class CiPending(Exception):  # noqa: N818 — the name the plan (P2.T2) fixes
    """A gate check on the CI sha has not finished (exit `CI_PENDING_EXIT`)."""

    def __init__(self, sha: str, detail: str = "") -> None:
        self.sha = sha
        more = f" ({detail})" if detail else ""
        super().__init__(f"CI has not finished for {sha}{more}; resolve again when it does")


class EnforcementUnread(CiPending):
    """Whether the forge enforces the merge queue could not be read now (spec
    2026-12-batch-queue-delivery-evidence R1): pending like a running gate (exit
    `CI_PENDING_EXIT`, nothing recorded), never the current-base rule, which would send a
    worker to merge its target over a failed read."""

    def __init__(self, detail: str) -> None:
        self.sha = ""
        Exception.__init__(self, f"cannot tell now whether the merge queue is enforced: {detail}")


TESTED_MERGE_TITLE = "fr-tested-merge"
"""The title of the notice a gate check's job prints, naming the merge commit its run tested
(`scripts/ci_lane.py record`; R3, R11)."""


def _git(repo_root: Path, *args: str) -> str:
    try:
        res = git_answer(repo_root, *args)
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not answer: {e}") from e
    if res.returncode != 0:
        raise CiEvidenceRefused(
            f"tests: ci — `git {' '.join(args)}` failed: {res.stderr.strip() or res.returncode}"
        )
    return res.stdout


def _pinned(repo_root: Path) -> ConfigSpace | None:
    """The configuration space when a feature branch cannot change it (quiet, stealth:
    R3), else None (`repo`, where the branch's own commits are read)."""
    from fr.settings import SettingsError

    try:
        space = config_space(repo_root)
    except SettingsError as e:
        raise CiEvidenceRefused(f"cannot tell where {CI_CONFIG} lives: {e}") from e
    return None if space.ref is None else space


GUARDED_CI_KEYS = ("gate_checks", "tests", "fast_tier")
"""The `ci.yaml` keys that are trust or executable configuration (spec R7, review p3-r1):
`gate_checks` chooses what CI must prove, `tests` relaxes `deliver`'s suite evidence to CI,
`fast_tier` is a command fr puts into an executor's brief."""

_IGNORED_SAID: set[tuple[str, str]] = set()
"""`(product checkout, reason)` pairs whose ignored `ci.yaml` keys this process has named."""


def _at_tip(space: ConfigSpace) -> str | None:
    """`ci.yaml` at the configuration branch's tip (both sides of every pair, R3), read only
    when the forge enforces protection on that branch (R7, review p3-r1). When it does not,
    the file is ignored, as though absent (every key fr reads from it is guarded), and the
    reason is said once: no `tests: ci`, so a local full-suite log is owed at `deliver`, no
    `fast_tier` in any brief, and the gate set falls back to the base's required checks. A
    failed protection read refuses, and so does a failed fetch of the tip, or an origin that
    is not the repository whose rules are read (`fetch_tip`)."""
    from fr.config import trust
    from fr.settings import SettingsError

    try:
        grant = trust.snapshot(space)
        if grant is not None:
            return trust.read(space, grant.sha, CI_CONFIG)
        text = space.at_default(CI_CONFIG)
    except SettingsError as e:
        raise CiEvidenceRefused(f"git could not read {CI_CONFIG}: {e}") from e
    if text is None:
        return None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return text  # every reader refuses it as not YAML; nothing is trusted from it
    keys = [k for k in GUARDED_CI_KEYS if isinstance(data, dict) and k in data]
    if not keys:
        return text
    from fr.config.protection import (
        NotEnforced,
        ProtectionReadError,
        fetch_tip,
        ignored_line,
        protection_of,
    )

    try:
        answer = protection_of(space)
    except ProtectionReadError as e:
        raise CiEvidenceRefused(f"fr will not read {', '.join(keys)} in {CI_CONFIG}: {e}") from e
    if not isinstance(answer, NotEnforced):
        # Enforced: the keys are trusted only at the tip fetched from the repository whose
        # rules were read (lens review l-security-r3, like `read_checked`); a
        # remote-tracking ref moved locally, or fetched from another origin, proves no review.
        try:
            fetch_tip(space, f"read {', '.join(keys)} in {CI_CONFIG}")
            return space.at_default(CI_CONFIG)
        except SettingsError as e:
            raise CiEvidenceRefused(str(e)) from e
    said = (str(space.product), answer.reason)
    if said not in _IGNORED_SAID:
        _IGNORED_SAID.add(said)
        line = ignored_line(keys, answer, f"{CI_CONFIG} on {space.default_ref}")
        print(
            f"fr: {line}. Until it is protected, a local full-suite log is owed at deliver, "
            "no fast_tier reaches a brief, and the base's required checks are the gate set",
            file=sys.stderr,
        )
    return None


def _gate_checks_of(text: str, rev: str) -> list[str]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise CiEvidenceRefused(f"{CI_CONFIG} at {rev} is not YAML: {e}") from e
    names = data.get("gate_checks") if isinstance(data, dict) else None
    if (
        not isinstance(names, list)
        or not names
        or not all(isinstance(n, str) and n.strip() for n in names)
    ):
        raise CiEvidenceRefused(
            f"{CI_CONFIG} at {rev} must be `gate_checks: [<check name>, ...]` "
            "with at least one name"
        )
    return [n.strip() for n in names]


def load_gate_checks(repo_root: Path, rev: str = "HEAD") -> list[str] | None:
    """The gate-check names `.fr/ci.yaml` declares at *rev*; None when *rev*
    has no such file (or *rev* does not resolve, as an `origin/<base>` never
    fetched does not). A file that is not `gate_checks:` with a non-empty list
    of names is refused, never read as "no gates". Under quiet and stealth *rev*
    is the configuration branch's tip, whatever it is given (R3)."""
    space = _pinned(repo_root)
    if space is not None:
        text = _at_tip(space)
        return None if text is None else _gate_checks_of(text, str(space.default_ref))
    try:
        res = git_answer(repo_root, "show", f"{rev}:{CI_CONFIG}")
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not read {CI_CONFIG}: {e}") from e
    if res.returncode != 0:
        return None
    return _gate_checks_of(res.stdout, rev)


_ABSENT_AT_HEAD = (
    f"path '{CI_CONFIG}' does not exist in 'HEAD'",
    f"path '{CI_CONFIG}' exists on disk, but not in 'HEAD'",
)
"""git's own words (C locale, `git_answer`) for "HEAD has no such path": the only
failure of `git show HEAD:<path>` that means the file is absent."""


def _ci_yaml_at_head(repo_root: Path) -> dict[str, Any] | None:
    """`.fr/ci.yaml` at HEAD as a mapping; None when HEAD has no such path or the
    file is empty. Every other failure (an unborn HEAD, an unreadable object) is
    refused, never read as "absent", and so is a file that is not a YAML mapping
    (l-errors-r4). Under quiet and stealth it is the configuration branch's tip (R3)."""
    space = _pinned(repo_root)
    if space is not None:
        return _ci_mapping(_at_tip(space))
    try:
        res = git_answer(repo_root, "show", f"HEAD:{CI_CONFIG}")
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"git could not read {CI_CONFIG}: {e}") from e
    if res.returncode != 0:
        if any(words in res.stderr for words in _ABSENT_AT_HEAD):
            return None
        raise CiEvidenceRefused(
            f"git could not read {CI_CONFIG} at HEAD: "
            f"{res.stderr.strip() or f'exit {res.returncode}'}"
        )
    return _ci_mapping(res.stdout)


def _ci_mapping(text: str | None) -> dict[str, Any] | None:
    if text is None:
        return None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise CiEvidenceRefused(f"{CI_CONFIG} at HEAD is not YAML: {e}") from e
    if data is None:
        return None
    if not isinstance(data, dict):
        raise CiEvidenceRefused(
            f"{CI_CONFIG} at HEAD must be a mapping (`gate_checks:`, `tests:`, ...); "
            f"it is a {type(data).__name__}"
        )
    return data


def declared_tests_mode(repo_root: Path) -> Literal["ci"] | None:
    """`"ci"` when `.fr/ci.yaml` at HEAD declares `tests: ci`, else None (spec
    2026-11-19-local-suite-cost R8, §3.F). The repo's default suite evidence for
    `deliver` and its phases: CI, with the repo's own fast tier (`fast_tier`,
    when it names one) as a phase's last local act.

    Read at HEAD alone, unlike `declared_gates`: the key relaxes no gate (a local
    full-suite log stays accepted), so a branch may declare it for its own runs.
    Any other value of `tests` is refused, and so is `tests: ci` in a file whose
    `gate_checks` `load_gate_checks` refuses: `deliver` reads those checks to
    accept CI, so a declaration with none could never be met. Other unknown keys
    stay ignored, as `load_gate_checks` ignores them."""
    data = _ci_yaml_at_head(repo_root)
    if data is None or "tests" not in data:
        return None
    if data["tests"] != "ci":
        raise CiEvidenceRefused(
            f"{CI_CONFIG} at HEAD declares tests: {data['tests']!r}; the only value is "
            "`tests: ci` (or leave the key out)"
        )
    try:
        load_gate_checks(repo_root, "HEAD")
    except CiEvidenceRefused as e:
        raise CiEvidenceRefused(
            f"{CI_CONFIG} at HEAD declares tests: ci without valid gate_checks: CI is "
            f"accepted only once the named gate checks are green, so name them ({e})"
        ) from e
    return "ci"


def request_label_of(data: object) -> str | None:
    """`request_label` of a parsed `.fr/ci.yaml`, stripped; None when it is not a non-empty
    string of one printable line, because fr prints it inside its own instructions. The one
    parser: `declared_request_label` and the R6 agreement pin read it."""
    value = data.get("request_label") if isinstance(data, dict) else None
    if not isinstance(value, str) or not value.strip() or not value.strip().isprintable():
        return None
    return value.strip()


_FETCHED_DEFAULT: set[tuple[str, str]] = set()
"""`(checkout, default ref)` pairs this process fetched for `request_label` (l-errors-r4)."""


def fresh_default_ref(repo_root: Path) -> str | None:
    """The default ref (`origin/<default>`), fetched once per process so the label fr reads
    is the one `ci.yml`'s merge commit holds (review l-errors-r4); None when there is none. A
    failed fetch refuses: a stale read is how a renamed label reads as a mismatch."""
    from fr.acceptance.amend import fetch_default
    from fr.settings import SettingsError

    try:
        rev = config_space(repo_root).default_ref
    except SettingsError as e:
        raise CiEvidenceRefused(f"cannot tell where {CI_CONFIG} lives: {e}") from e
    if rev is None:
        return None
    key = (str(repo_root.resolve()), rev)
    if key not in _FETCHED_DEFAULT:
        why = fetch_default(repo_root, rev)
        if why is not None:
            raise CiEvidenceRefused(
                f"fr could not fetch {rev} to read request_label in {CI_CONFIG}: {why}"
            )
        _FETCHED_DEFAULT.add(key)
    return rev


def declared_request_label(repo_root: Path) -> str | None:
    """The label that lifts a draft's deferred CI, `.fr/ci.yaml`'s `request_label` (spec
    2026-11-29-run-state-ci-cost R6), as the DEFAULT BRANCH (`origin/<default>`, freshly
    fetched: `fresh_default_ref`) declares it, or under quiet the configuration branch
    (`_quiet_request_label`); None when that ref, the file or the key is missing, or its
    value is not a non-empty string.

    Read at the default branch, never at HEAD: fr itself writes this label onto the PR, so a
    branch that set it to one of fr's own labels (`approved-fr`, a `gate:*`) would have fr
    approve its own PR. A branch's change takes effect once it has merged (security review
    of phase 3; `fr.ci_request` also refuses a reserved label). It is not one of
    `GUARDED_CI_KEYS`: an unprotected `fr-config` still names the label for a person, and
    `fr.ci_request` writes it only while that branch is protected (gh#2016). None under
    stealth, whose target fr never writes.
    `scripts/ci_lane.py` reads the same line from the checkout with the stdlib (it only
    decides whether the PR's own run defers, and writes nothing); a test pins that the two
    parse it alike."""
    space = _pinned(repo_root)
    if space is not None:
        return _quiet_request_label(space) if space.placement == "quiet" else None
    rev = fresh_default_ref(repo_root)
    if rev is None:
        return None
    try:
        res = git_answer(repo_root, "show", f"{rev}:{CI_CONFIG}")
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"git could not read {CI_CONFIG}: {e}") from e
    if res.returncode != 0:
        return None  # no such file (or ref) on the default branch: nothing is declared
    try:
        return request_label_of(yaml.safe_load(res.stdout))
    except yaml.YAMLError:
        return None


def _quiet_request_label(space: ConfigSpace) -> str | None:
    """`request_label` as the quiet configuration branch's tip declares it, fetched first
    when its origin is a forge repository (`fetch_tip`): the file `ci.yml` defers on. A
    failed fetch refuses, as it does for the default branch; so does a file that is not YAML."""
    from fr.config.protection import config_target, fetch_tip
    from fr.settings import SettingsError

    try:
        if config_target(space) is not None:
            fetch_tip(space, f"read request_label in {CI_CONFIG}")
        text = space.at_default(CI_CONFIG)
    except SettingsError as e:
        raise CiEvidenceRefused(str(e)) from e
    try:
        return None if text is None else request_label_of(yaml.safe_load(text))
    except yaml.YAMLError as e:
        raise CiEvidenceRefused(f"{CI_CONFIG} on {space.default_ref} is not valid YAML") from e


def branch_request_label(repo_root: Path, rev: str = "HEAD") -> str | None:
    """`request_label` as the branch's own `.fr/ci.yaml` declares it at *rev* (HEAD, or the
    PR's head: review l-security-r3), the file `ci.yml`'s `classify` reads, merged with the
    base, to decide whether this PR's runs defer (review p3-r1). Never a label fr writes
    (that is `declared_request_label`'s); read only to tell when the two differ. None under
    quiet and stealth, and when *rev* has no file, no key or an unreadable one."""
    if _pinned(repo_root) is not None:
        return None
    return _label_at(repo_root, rev)


def _label_at(repo_root: Path, rev: str) -> str | None:
    try:
        res = git_answer(repo_root, "show", f"{rev}:{CI_CONFIG}")
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"git could not read {CI_CONFIG}: {e}") from e
    if res.returncode != 0:
        return None
    try:
        return request_label_of(yaml.safe_load(res.stdout))
    except yaml.YAMLError:
        return None


def branch_changed_request_label(repo_root: Path, rev: str, label: str) -> bool:
    """Whether the branch at *rev* changed `request_label` to *label* since its merge base
    with the default branch (review l-errors-r4). `ci.yml` reads the PR's merge result, which
    keeps the default branch's label unless the branch changed it; when it did not, the
    branch's older value is not what CI sees. True when the merge base cannot be read: the
    branch's own value is then the one to judge."""
    try:
        rev_default = fresh_default_ref(repo_root)
    except CiEvidenceRefused:
        return True
    if rev_default is None:
        return True
    try:
        res = git_answer(repo_root, "merge-base", rev, rev_default)
    except GitUnavailableError:
        return True
    base = res.stdout.strip()
    if res.returncode != 0 or not base:
        return True
    try:
        before = _label_at(repo_root, base)
    except CiEvidenceRefused:
        return True
    return before is None or before.casefold() != label.casefold()


FAST_TIER_PLACEHOLDER = "base"
"""The placeholder a declared `fast_tier` may carry anywhere: the run's default ref."""
FAST_TIER_CPUS = "cpus"
"""The placeholder a declared `fast_tier` may carry behind `fr hosts run --cpus`, which fills
it in; the brief keeps it as it is (spec 2027-01-batch-custom-compute-budget R4)."""


def declared_fast_tier(repo_root: Path) -> str | None:
    """The repo's own fast-tier command, `.fr/ci.yaml`'s `fast_tier` at HEAD, with
    `{base}` and `{cpus}` unsubstituted; None when the file names none (spec
    2026-11-19-local-suite-cost R8, §3.F). fr ships no fast tier: the command is
    the repo's. A value that is not a non-empty string, that names a placeholder
    other than `{base}` and `{cpus}` or either with a conversion or a format spec, that
    holds a `{cpus}` no `fr hosts run` with `--cpus` fills in, or that sits in a file not
    declaring `tests: ci`, is refused."""
    from string import Formatter

    from fr.capacity.parallel import CPUS_WORD, cpus_filled

    data = _ci_yaml_at_head(repo_root)
    if data is None or "fast_tier" not in data:
        return None
    value = data["fast_tier"]
    shape = (
        f"{CI_CONFIG} at HEAD: fast_tier must be a command string whose placeholders are "
        f"{{{FAST_TIER_PLACEHOLDER}}} and, behind `fr hosts run --cpus MIN-MAX --`, "
        f"{{{FAST_TIER_CPUS}}}, with no conversion or format spec"
    )
    if not isinstance(value, str) or not value.strip():
        raise CiEvidenceRefused(f"{shape}; it is {value!r}")
    try:
        fields = [(f, conv, spec) for _, f, spec, conv in Formatter().parse(value) if f is not None]
    except ValueError as e:
        raise CiEvidenceRefused(f"{shape}; {value!r} does not parse: {e}") from e
    bad = [
        f
        for f, conv, spec in fields
        if f not in (FAST_TIER_PLACEHOLDER, FAST_TIER_CPUS) or conv or spec
    ]
    if bad:
        raise CiEvidenceRefused(
            f"{shape}; {value!r} names {', '.join(repr(b) for b in bad)}. Fix: remove it, or "
            "double a brace that is meant as itself ({{ or }})"
        )
    mark = "\0cpus\0"  # where a real `{cpus}` stands; an escaped `{{cpus}}` is only text
    if any(f == FAST_TIER_CPUS for f, _, _ in fields) and not cpus_filled(
        value.format(base="", cpus=mark), mark
    ):
        raise CiEvidenceRefused(
            f"{shape}; in {value!r} no `fr hosts run` with --cpus fills in {CPUS_WORD}. Fix: "
            f"start the command that takes it as `fr hosts run --cpus MIN-MAX -- <command with "
            f"'{CPUS_WORD}'>`"
        )
    if declared_tests_mode(repo_root) != "ci":
        raise CiEvidenceRefused(
            f"{CI_CONFIG} at HEAD declares fast_tier without tests: ci; the fast tier "
            "is a phase's last act only under the declared CI default"
        )
    return value


@dataclass(frozen=True)
class SuitePolicy:
    """A repo's declared suite evidence (`tests: ci`), and its fast tier as one command line
    with `{base}` filled in, or None when it names none."""

    mode: Literal["ci"]
    fast_tier: str | None


class FastTierBaseError(CiEvidenceRefused):
    """A declared `fast_tier` needs `{base}`, the default ref, and git cannot name it:
    *reason* is git's (never a blank base, l-errors-r1). The message carries the fix, for the
    phase brief and the wave driver alike."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(
            f".fr/ci.yaml's fast_tier needs {{{FAST_TIER_PLACEHOLDER}}}, the run's default "
            f"ref, and git cannot name it: {reason}. Fix: "
            "`git remote set-head <remote> --auto` (a remote with no HEAD), or "
            "`git config checkout.defaultRemote <remote>` (several remotes)."
        )


def suite_policy(repo_root: Path) -> SuitePolicy | None:
    """The repo's test policy, the one reader of `tests` and `fast_tier` (spec
    2026-12-batch-handback-test-policy R1): None when `.fr/ci.yaml` does not declare
    `tests: ci` (or declares it on an unprotected configuration branch, `_at_tip`), else
    the mode and the fast tier with `{base}` made the default ref, `{cpus}` kept for the
    `fr hosts run` it stands behind and its whitespace joined to one line.
    A policy fr refuses raises `CiEvidenceRefused`, never read as "not
    declared", and a tier whose base git cannot name raises `FastTierBaseError`."""
    from fr.capacity.parallel import CPUS_WORD

    mode = declared_tests_mode(repo_root)
    if mode is None:
        return None
    template = declared_fast_tier(repo_root)
    if template is None:
        return SuitePolicy(mode, None)
    if f"{{{FAST_TIER_PLACEHOLDER}}}" not in template:  # it asks for no base: owes none
        return SuitePolicy(mode, " ".join(template.format(cpus=CPUS_WORD).split()))
    try:
        base = remote_default_ref(repo_root)
    except GitUnavailableError as e:  # a timeout on a loaded host is a reason, not a crash
        raise FastTierBaseError(str(e)) from e
    if not isinstance(base, str) or not base:
        raise FastTierBaseError(
            base.reason if isinstance(base, GitRefusal) else "no remote default ref"
        )
    return SuitePolicy(mode, " ".join(template.format(base=base, cpus=CPUS_WORD).split()))


def declared_gates(repo_root: Path, base: str | None) -> list[str] | None:
    """The UNION of `.fr/ci.yaml` at `origin/<base>` and at HEAD, the base's
    names first (§I gate checks, p2-r2): a branch can add a gate but never drop
    one its base declares. *base* None reads `origin/HEAD` (the default branch).
    None when neither declares any."""
    base_rev = f"origin/{base}" if base else "origin/HEAD"
    space = _pinned(repo_root)
    if space is not None:  # both sides are the configuration branch's tip (R3)
        text = _at_tip(space)
        found = [None if text is None else _gate_checks_of(text, str(space.default_ref))]
    else:
        found = [load_gate_checks(repo_root, base_rev), load_gate_checks(repo_root, "HEAD")]
    if all(f is None for f in found):
        return None
    return list(dict.fromkeys(n for f in found for n in f or []))


def _check_services(repo_root: Path) -> None:
    """§I step 1: the forge is GitHub and `fr services` CI is not `none`."""
    from fr.services.model import ServicesError
    from fr.services.resolve import resolve_services

    try:
        services = resolve_services(repo_root)
    except ServicesError as e:
        raise CiEvidenceRefused(f"tests: ci — fr services cannot be resolved: {e}") from e
    if services.forge.type != "github":
        raise CiEvidenceRefused(
            f"tests: ci — the forge is {services.forge.type}; CI evidence is read from "
            "GitHub only. Run the full suite into a log and name it."
        )
    if services.ci.type == "none":
        raise CiEvidenceRefused(
            "tests: ci — `fr services` says this repo's CI is none, so no CI run can "
            "vouch for it. Run the full suite into a log and name it."
        )


def _check_pushed(repo_root: Path, *, recovery: bool = False) -> tuple[str, str]:
    """§I step 2: `(branch, head)` when HEAD is the remote branch's head and no
    code path is uncommitted."""
    from fr.run.code_tree import dirty_code_paths

    branch = _git(repo_root, "symbolic-ref", "--quiet", "--short", "HEAD").strip()
    head = _git(repo_root, "rev-parse", "HEAD").strip()
    try:
        dirty = dirty_code_paths(repo_root)
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not answer: {e}") from e
    if dirty:
        n = len(dirty)
        raise CiEvidenceRefused(
            f"tests: ci — {n} code path{'' if n == 1 else 's'} uncommitted "
            f"({', '.join(dirty[:5])}); CI tested none of it. Commit and push, then resolve."
        )
    listed = _git(repo_root, "ls-remote", "origin", f"refs/heads/{branch}").split()
    remote = listed[0] if listed else ""
    # A rejected repo publication has one more local commit: the receipt itself.
    # Check the PR at its still-pushed parent, never a different product revision.
    if (
        recovery
        and remote
        and remote != head
        and _git(repo_root, "rev-parse", "HEAD^").strip() == remote
    ):
        from fr.run.code_tree import code_tree

        try:
            if code_tree(repo_root, remote) == code_tree(repo_root):
                return branch, remote
        except GitUnavailableError as exc:
            raise CiEvidenceRefused(f"cannot compare the published product tree: {exc}") from exc
    if remote != head:
        where = f"origin/{branch} is {remote[:12]}" if remote else f"origin has no {branch}"
        raise CiEvidenceRefused(
            f"tests: ci — HEAD {head[:12]} is not pushed ({where}); "
            f"push it (`git push origin {branch}`), wait for CI, then resolve."
        )
    return branch, head


def _open_pr(
    client: Any, repo: str, branch: str, *, head: str | None = None
) -> tuple[int, str, str]:
    """§I step 4: `(number, checks page URL, base branch)` of the branch's open
    PR, refused when none or conflicting. Only a PR whose head
    is in this repo: a fork's PR on the same branch name is not the branch's (l-security-r2)."""
    from fr.ghclient import open_pr_identity
    from fr.hostclient import PrIdentityError

    try:
        found = (
            open_pr_identity(client, repo, branch)
            if head is not None
            else client.open_pr_in_repo(repo, branch)
        )
    except PrIdentityError as exc:
        raise CiEvidenceRefused(str(exc)) from exc
    if not found:
        raise CiEvidenceRefused(
            f"tests: ci — no open pull request for {branch} in {repo}; CI runs on a pull "
            "request, so open one (a draft is enough)."
        )
    number = int(found["number"])
    view = found if head is not None else client.pr_view(repo, number)
    if head is not None:
        if view.get("head_oid") != head:
            raise CiEvidenceRefused(f"PR #{number} does not have the pushed head {branch}@{head}")
        if not view.get("sole_head"):
            raise CiEvidenceRefused(f"PR #{number} does not uniquely own CI for head {branch}")
    mergeable = str(view.get("mergeable") or "UNKNOWN")
    if mergeable == "CONFLICTING":
        raise CiEvidenceRefused(
            f"tests: ci — PR #{number} conflicts with its base; GitHub runs no "
            "pull_request workflow for a conflicting PR. Resolve the conflict and push."
        )
    url = str(found.get("url") or f"https://github.com/{repo}/pull/{number}")
    return number, f"{url.rstrip('/')}/checks", str(view.get("base_ref") or "")


def _gate_names(repo_root: Path, client: Any, repo: str, base: str) -> list[str]:
    """The gate set (§I gate checks): `.fr/ci.yaml` at base ∪ HEAD, else the
    NAMES *base* requires, read whether or not they have reported (p2-r1)."""
    declared = declared_gates(repo_root, base or None)
    if declared is not None:
        return declared
    required = list(client.required_check_names(repo, base)) if base else []
    if not required:
        raise CiEvidenceRefused(
            f"tests: ci — no gate checks: neither HEAD nor origin/{base or '<base>'} has "
            f"{CI_CONFIG} and the base branch requires no status check. Declare them in "
            f"{CI_CONFIG} (`gate_checks: [<check name>]`) or as required checks on the "
            "base branch."
        )
    return required


def _ci_sha(
    repo_root: Path, client: Any, repo: str, gates: list[str], head: str, *, bound: bool
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], bool]:
    """§I step 3: `(ci sha, its checks, every check on the walked commits, pending)` —
    the first of HEAD's first-parent ancestors (HEAD first, at most `WALK_LIMIT`) whose
    code tree is HEAD's and on which CI reported a gate check. `ci sha` is "" when none is.

    A same-tree commit that has checks but no gate check yet, and at least one
    unfinished check run (a workflow job; a commit status does not count), stops the
    walk with `pending` true: its CI is still running, and a gate on an older commit says
    nothing about it (batch-ci-evidence-truth R1). `ci sha` is then that commit and its
    checks are the ones that report."""
    from fr.run.code_tree import code_tree

    walked: list[dict[str, Any]] = []
    try:
        tree = code_tree(repo_root)
        # The live merge ref only proves the current head, never a similar ancestor.
        revs = (
            [head]
            if bound
            else _git(
                repo_root, "rev-list", "--first-parent", f"--max-count={WALK_LIMIT}", head
            ).split()
        )
        for rev in revs:
            if code_tree(repo_root, rev) != tree:
                break
            checks = client.commit_checks(repo, rev)
            walked += checks
            if any(c.get("name") in gates for c in checks):
                return rev, checks, walked, False
            # Only an unfinished check RUN (a workflow job) says CI is going: a commit
            # status a third-party integration leaves pending for good would hold the
            # walk forever (review p1-r3).
            if any(
                (not _finished(c) or (bound and _run_going(c))) and c.get("workflow")
                for c in checks
            ):
                return rev, checks, walked, True
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not answer: {e}") from e
    return "", [], walked, False


def _finished(check: dict[str, Any]) -> bool:
    return check.get("status") == "completed"


def _superseded(check: dict[str, Any]) -> bool:
    """A finished check that was cancelled, or that did not succeed inside an Actions run
    GitHub cancelled (`run_conclusion`): superseded, so still owed a run, never a failure
    (spec 2026-11-24-ci-economy R3, `fr.checkstate`; batch-ci-evidence-truth R2)."""
    if not _finished(check):
        return False
    conclusion = str(check.get("conclusion") or "")
    if is_superseded(conclusion):
        return True
    return conclusion != "success" and is_superseded(str(check.get("run_conclusion") or ""))


def _run_going(check: dict[str, Any]) -> bool:
    """The check's Actions run has not completed (`run_status` known and not
    `completed`): its conclusion, cancelled or not, is still to come."""
    status = str(check.get("run_status") or "")
    return bool(status) and status != "completed"


def _unreplaced(checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*checks* judged by the latest per (workflow, name): a cancelled check another
    check of its workflow and name replaces is dropped (review #1647), as
    `fr.triage.queue_exec._unreplaced` reads a combination. A same-named check of
    another workflow replaces nothing."""

    def key(c: dict[str, Any]) -> tuple[str, str]:
        return str(c.get("workflow") or ""), str(c.get("name"))

    live = {key(c) for c in checks if not _superseded(c)}
    return [c for c in checks if not (_superseded(c) and key(c) in live)]


def _where(unfinished: list[dict[str, Any]], checks_page: str) -> str:
    """§I step 5 (p2-r6): each unfinished check's URL, or the PR's checks page
    when none has reported, so the orchestrator can say where to look."""
    if not unfinished:
        return f"no check reported yet: {checks_page}"
    return "unfinished: " + "; ".join(
        f"{c.get('name')} {c.get('url') or checks_page}" for c in unfinished
    )


def _committed_at(repo_root: Path) -> float:
    return float(_git(repo_root, "log", "-1", "--format=%ct", "HEAD").strip())


def _request_or_refuse(
    repo_root: Path,
    client: Any,
    pr: int,
    ci_sha: str,
    gates: list[str],
    plain: str,
    request: Callable[..., Any] | None,
    what: str = "were cancelled",
) -> None:
    """Spec 2026-11-29-run-state-ci-cost R9, at the stranded branch: with a declared request
    label, request CI (`fr.ci_request.request_ci`) and wait (`CiPending`) only when that
    started a re-run (a label alone starts no run, review p3-r2); otherwise refuse naming the
    label and `fr pr request-ci`, because a plain re-run of a deferred draft defers again.
    When the branch's own `.fr/ci.yaml` defers on a label the default branch does not
    declare, refuse naming it (review p3-r1). With no label anywhere, *plain*. *what* says
    what happened to the gates: cancelled, or absent from a cancelled deferred run."""
    from fr.ci_request import CiRequestError, CiRequestMismatchError, deferral_mismatch, request_ci

    cancelled = f"tests: ci — gate check(s) {', '.join(gates)} on {ci_sha[:12]} {what}"
    label = declared_request_label(repo_root)
    if label is None:
        mismatch = deferral_mismatch(repo_root, None)
        if mismatch is None:
            raise CiEvidenceRefused(plain)
        raise CiEvidenceRefused(f"{cancelled}: {mismatch}, then resolve again.")
    ask = request if request is not None else request_ci
    why = ""
    try:
        report = ask(repo_root, pr, client, sha=ci_sha)
    except CiRequestMismatchError as e:
        raise CiEvidenceRefused(f"{cancelled}: {e}, then resolve again.") from e
    except CiRequestError as e:
        why = f" (the request failed: {e})"
    else:
        if report.changed:
            raise CiPending(
                ci_sha,
                f"requested CI on PR #{pr} ({report.summary()}); waiting on {', '.join(gates)}",
            )
        if report.manual_lines:  # `fr pr request-ci` would write nothing either
            steps = "".join(f"\n  {line}" for line in report.manual_lines)
            raise CiEvidenceRefused(f"{cancelled}, then resolve again after these steps:{steps}")
        why = f" ({report.summary()})"
    raise CiEvidenceRefused(
        f"{cancelled} and fr's request started no run{why}: a plain re-run of a deferred "
        f"draft defers again, so add the label {label} and re-run it with `fr pr request-ci`, "
        "then resolve again."
    )


def _failed_deferral(repo_root: Path, checks: list[dict[str, Any]]) -> str:
    """`: <why>` when a `ci.yml` pull-request run's `defer` job failed, so its `ci-ok` failed
    (review l-errors-r5): a deferral, not red code. "" otherwise. An unreadable label is
    named generically rather than refused: the refusal is already on its way."""
    from fr.ci_request import deferral_failed_line, failed_deferral

    run = failed_deferral(checks)
    if run is None:
        return ""
    try:
        label = declared_request_label(repo_root)
    except CiEvidenceRefused:
        label = None
    return f": {deferral_failed_line(label, run)}, then resolve again."


def _proof_target(root: Path, expected: str, actual: str | None) -> tuple[str, str] | None:
    """`(remote, target branch)` a schema-2 proof is bound to, after the remote and
    target-name checks; None for a checkout with no remote and no PR (`local`)."""
    from fr.git import GitRefusal, remote_default_ref, remote_name

    remote = remote_name(root)
    if remote is None and actual is None:
        return None
    if isinstance(remote, GitRefusal):
        raise CiEvidenceRefused(remote.reason)
    if not remote or (actual is not None and remote != "origin"):
        raise CiEvidenceRefused("cannot verify the product base against origin")
    if not expected:
        ref = remote_default_ref(root)
        if not isinstance(ref, str):
            raise CiEvidenceRefused(f"cannot identify {remote}'s default base; fetch it first")
        expected = ref.removeprefix(f"{remote}/")
    if actual is not None and actual != expected:
        raise CiEvidenceRefused(f"PR base {actual!r} is not the run's base {expected!r}")
    return remote, expected


def queue_base(root: Path, expected: str, *, actual: str | None = None) -> str:
    """The target's tip under the queue rule (R2): `proof_base`'s remote and target-name
    checks, then the tip fetched now, where `proof_base` refuses a stale fetch. It is only
    what the tested base must lead to: never compared for equality, never written to a
    witness."""
    target = _proof_target(root, expected, actual)
    if target is None:
        raise CiEvidenceRefused("cannot verify the product base against origin")
    return _fetched_tip(root, *target)


def _fetched_tip(root: Path, remote: str, branch: str) -> str:
    """*branch*'s tip on *remote* now, fetched into its remote-tracking ref."""
    ref = f"refs/remotes/{remote}/{branch}"
    _git(root, "fetch", "--quiet", "--no-tags", remote, f"+refs/heads/{branch}:{ref}")
    return _git(root, "rev-parse", "--verify", ref).strip()


def base_stands(root: Path, recorded: Witness, live: str) -> str | None:
    """Why *recorded*'s base no longer stands against the target's tip *live*, None when it
    does, under the rule the witness recorded (§C). The current-base rule: it is *live*.
    The queue rule: it is the base that was tested (the recorded merge commit's first parent;
    for a log, the newest target commit HEAD contains) and still in the target's history."""
    if not recorded.queue:
        return None if recorded.base == live else f"base changed: {recorded.base} -> {live}"
    base = recorded.base or ""
    if recorded.kind == "ci":
        _, parents = _commit_of(root, recorded.merge)
        if parents[:1] != [base]:
            return f"base {base[:12]} is not the first parent of its merge {recorded.merge[:12]}"
    if not _is_ancestor(root, base, live):
        return f"base {base[:12]} is no longer in the target's history at {live[:12]}"
    if recorded.kind == "log" and (newest := _merge_base(root, "HEAD", live)) != base:
        return (
            f"base changed: {base[:12]} is not the newest target commit HEAD holds ({newest[:12]})"
        )
    return None


def _merge_base(root: Path, a: str, b: str) -> str:
    return _git(root, "merge-base", a, b).strip()


def _is_ancestor(root: Path, a: str, b: str) -> bool:
    try:
        res = git_answer(root, "merge-base", "--is-ancestor", a, b)
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not answer: {e}") from e
    if res.returncode not in (0, 1):  # 1 is git's "no"; anything else is no answer
        raise CiEvidenceRefused(
            f"tests: ci — git could not tell whether {a[:12]} is in the history of {b[:12]}: "
            f"{res.stderr.strip() or res.returncode}"
        )
    return res.returncode == 0


def _commit_of(root: Path, sha: str) -> tuple[datetime | None, list[str]]:
    """`(committer date, parents)` of commit *sha*, fetched by sha from origin when this clone
    lacks it (GitHub serves any commit of the repository by sha). One that cannot be fetched
    is refused, and so, before any git call, is a value that is no full object id: git would
    take it for a refspec or an option."""
    from fr.triage.timestamps import parse_aware

    if not FULL_ID.fullmatch(sha):
        raise CiEvidenceRefused(f"tests: ci — the merge commit {sha!r} is not a full object id")
    try:
        held = git_answer(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0
        if not held:
            fetched = git_answer(root, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
                                 "origin", sha)  # fmt: skip
            if fetched.returncode != 0:
                raise CiEvidenceRefused(
                    f"tests: ci — the merge commit {sha[:12]} cannot be fetched from origin: "
                    f"{fetched.stderr.strip() or fetched.returncode}"
                )
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not answer: {e}") from e
    date, *parents = _git(root, "show", "-s", "--format=%cI %P", sha).split()
    return parse_aware(date), parents


def queue_rule(
    root: Path,
    client: Any,
    repo: str,
    branch: str,
    base: str,
    gates_of: Callable[[], Sequence[str]],
) -> str | None:
    """None when queue-verified delivery applies to *branch*'s PR onto *base* (R1), else why
    not: "" for a branch that is not a batch branch, for which nothing is read; otherwise
    the fact, read in order: the branch, the `queue:` block at the reviewed tip of the
    configuration space, then the forge (the gate set *gates_of* gives, its rules). Under
    `repo` that tip and the gate set are the target branch's, so it is fetched first; a caller
    that may fall back to the current-base rule asks `_present_base` before this. A read
    that failed for now raises `EnforcementUnread`."""
    from fr.ghclient import HostRefusedError
    from fr.hostclient import FORGE_ERRORS
    from fr.queue_enforcement import (
        MALFORMED_RULES,
        configuration_refusal,
        failed_for_now,
        unenforced,
    )
    from fr.settle.managed import is_batch_branch

    if not is_batch_branch(branch):
        return ""
    if (forge := _forge_refusal(root)) is not None:
        return forge
    default = _live_default(root)
    if base == default:
        try:
            _fetched_tip(root, "origin", default)
        except CiEvidenceRefused as e:
            raise EnforcementUnread(_bare(e)) from e
    found = _queue_config(root, client)
    if isinstance(found, str):
        return found
    block, versioned = found
    if (why := configuration_refusal(base, block, versioned, default)) is not None:
        return why
    try:
        return unenforced(client, repo, base, block, versioned, gates_of(), default)
    except CiEvidenceRefused as e:  # the gate set: unread, malformed, or none is named
        if failed_for_now(e):
            raise EnforcementUnread(_bare(e)) from e
        return _bare(e)
    except ValueError:  # the gate set is the base's required checks, and the reply is not JSON
        return MALFORMED_RULES
    except HostRefusedError:
        raise
    except FORGE_ERRORS as e:
        stderr = str(getattr(e, "stderr", "") or "")
        raise EnforcementUnread(" ".join(f"a forge read failed: {e} {stderr}".split())) from e


def _bare(refused: CiEvidenceRefused) -> str:
    """*refused*'s text for a line that says itself which evidence it speaks of (a log's too)."""
    return str(refused).removeprefix("tests: ci — ")


def _forge_refusal(root: Path) -> str | None:
    """Why this repo's forge cannot prove R1's facts, read from `fr services` with no forge
    read: only GitHub's rulesets are read."""
    from fr.services.model import ServicesError
    from fr.services.resolve import resolve_services

    try:
        forge = resolve_services(root).forge.type
    except ServicesError as e:
        return f"fr services cannot be resolved: {e}"
    return None if forge == "github" else f"the forge is {forge}, whose rules fr does not read"


def log_base(
    root: Path, client: Any, branch: str, base: str, *, recorded: Witness | None = None
) -> tuple[str, bool]:
    """`(base, whether the queue rule applies)` a local full-suite log on *branch* is bound
    to (R10), or for a *recorded* log witness, the target's tip its base is rechecked
    against. Under the queue rule a fresh log's base is the newest target commit HEAD holds
    (the merge base with the tip fetched now), never the tip. The rule is a fresh log's by
    R1, asked as `verify_ci` asks it; a recorded witness's is the one it recorded, and one
    that relied on the queue is refused once R1 no longer holds. *base* "" is the remote's
    default branch, as `proof_base` reads it. *client* None is built only when the forge is
    asked."""
    from fr._hosts import origin_slug
    from fr.settle.managed import is_batch_branch

    wanted = recorded.queue if recorded is not None else is_batch_branch(branch)
    repo = origin_slug(root) if wanted else None
    relies = recorded is not None and recorded.queue
    present = "" if relies else _present_base(root, base)
    why: str | None = ""
    if repo:
        if not base and (target := _proof_target(root, base, None)) is not None:
            _, base = target
        if client is None:
            from fr.hostclient import client_for

            client = client_for(root)

        why = queue_rule(
            root, client, repo, branch, base, lambda: _gate_names(root, client, repo, base)
        )
    if relies and why is not None:
        raise CiEvidenceRefused(
            "the recorded suite proof relies on the merge queue, and "
            + (why or f"{branch} is not a batch branch")
        )
    if why is None:
        live = queue_base(root, base)
        return (live if recorded is not None else _merge_base(root, "HEAD", live)), True
    return _current_base(present, why), False


def _queue_config(root: Path, client: Any) -> tuple[QueueBlock | None, bool] | str:
    """`(queue block, versioned)` of `.fr/triage.yaml` at its configuration space's reviewed
    tip, or why it cannot be trusted or read (a reason: the current-base rule stays). A
    git read, a protection read or a fetch of the tip that failed is `EnforcementUnread`."""
    from fr.config import protection
    from fr.queue_enforcement import failed_for_now
    from fr.settings import SettingsError
    from fr.triage.model import parse_triage_config

    triage = rel("triage")
    try:
        text = protection.read_checked(
            config_space(root), client, "triage", "trust the merge queue to prove the landing"
        )
    except SettingsError as e:
        if failed_for_now(e):
            raise EnforcementUnread(str(e)) from e
        return f"{triage} cannot be trusted: {e}"
    if text is None:
        return f"no {triage} on the default branch"
    try:
        config, _ = parse_triage_config(yaml.safe_load(text) or {})
    except (yaml.YAMLError, ValueError) as e:
        return f"{triage} cannot be read: {str(e).splitlines()[0]}"
    return config.queue, config.version is not None


def _live_default(root: Path) -> str:
    """origin's default branch as origin says it now ("" when it names none). A git read
    that failed is `EnforcementUnread`."""
    try:
        res = git_answer(root, "ls-remote", "--symref", "origin", "HEAD")
    except GitUnavailableError as e:
        raise EnforcementUnread(f"git could not ask origin for its default branch: {e}") from e
    if res.returncode != 0:
        raise EnforcementUnread(
            f"`git ls-remote --symref origin HEAD` failed: {res.stderr.strip() or res.returncode}"
        )
    for line in res.stdout.splitlines():
        ref, _, name = line.partition("\t")
        if name == "HEAD" and ref.startswith("ref: refs/heads/"):
            return ref.removeprefix("ref: refs/heads/")
    return ""


def proof_base(root: Path, expected: str, *, actual: str | None = None) -> str:
    """Bind schema-2 proof to the base whose gates we read. Never accept a stale fetch."""
    target = _proof_target(root, expected, actual)
    if target is None:
        return "local"
    remote, expected = target
    fetched = _git(root, "rev-parse", "--verify", f"refs/remotes/{remote}/{expected}").strip()
    live = _git(root, "ls-remote", remote, f"refs/heads/{expected}").split()
    if not live or live[0] != fetched:
        raise CiEvidenceRefused(
            f"base {remote}/{expected} changed or disappeared; fetch and recheck"
        )
    return fetched


def _present_base(
    root: Path, expected: str, *, actual: str | None = None
) -> str | CiEvidenceRefused:
    """`proof_base`'s answer, or its refusal, held until `queue_rule` has said which rule
    applies: `queue_rule` fetches the target, after which a stale fetch would no longer show."""
    try:
        return proof_base(root, expected, actual=actual)
    except CiEvidenceRefused as e:
        return e


def _current_base(present: str | CiEvidenceRefused, why: str) -> str:
    """The base `_present_base` held, or its refusal raised (`_lapsed`)."""
    if isinstance(present, str):
        return present
    raise _lapsed(present, why)


def _lapsed(refused: CiEvidenceRefused, why: str) -> CiEvidenceRefused:
    """The current-base rule's refusal, naming *why* the queue rule did not apply ("" for a
    branch it is never asked for)."""
    if not why:
        return refused
    return CiEvidenceRefused(f"{refused} (queue-verified delivery does not apply: {why})")


def delivery_pr(
    root: Path,
    client: Any,
    expected: str,
    branch: str,
    *,
    recovery: bool = False,
    witness: str | None = None,
) -> dict[str, Any]:
    """The actual pushed PR and its body, independently of CI and conflict policy. Its base
    is checked by the rule of *witness*, the `tests` evidence just verified (or, in recovery,
    the recorded one `proof_recovery` verifies): `queue_base` for one relying on the queue,
    else `proof_base`. No enforcement read: a failed one cannot surface here as a PR that
    could not be read (§C)."""
    from fr._hosts import origin_slug
    from fr.ghclient import open_pr_identity

    repo = origin_slug(root)
    current, head = _check_pushed(root, recovery=recovery)
    if not repo or current != branch:
        raise CiEvidenceRefused(f"cannot identify the pushed PR for {branch}")
    found = open_pr_identity(client, repo, branch)
    if not found or found.get("head_oid") != head:
        raise CiEvidenceRefused(f"no open PR with the pushed head {branch}@{head}")
    parsed = parse_witness(witness) if witness else None
    bind = queue_base if parsed is not None and parsed.queue else proof_base
    bind(root, expected, actual=found.get("base_ref") or "")
    return found


def _gate_proof(
    root: Path,
    number: int,
    head: str,
    base: str,
    pinned: str,
    by_gate: dict[str, list[dict[str, Any]]],
) -> str:
    """Bind the gate to GitHub's immutable merge commit, not the PR's live base.

    As for the queue merge-ref proof, only the sole PR for this branch qualifies.
    The original run creation time (not a rerun's) must postdate the merge ref
    whose exact parents we checked. A base push or retarget rebuilds that ref.
    """
    from fr.run.ticket_inputs import digest
    from fr.triage.queue_trust import _ran_on_the_parent
    from fr.triage.timestamps import parse_aware

    ref = f"refs/pull/{number}/merge"
    listing = _git(root, "ls-remote", "origin", ref).split()
    if not listing:
        raise CiEvidenceRefused(f"PR #{number} has no merge ref proving the tested base")
    merge = listing[0]
    _git(root, "fetch", "--no-tags", "--no-write-fetch-head", "origin", ref)
    fields = _git(root, "show", "-s", "--format=%cI %P", merge).split()
    if fields[1:] != [pinned, head] or (created := parse_aware(fields[0])) is None:
        raise CiEvidenceRefused(f"PR #{number} merge does not prove base {pinned} and head {head}")
    runs = []
    for name, results in by_gate.items():
        for result in results:
            if (
                result.get("base_sha") != pinned
                or not _ran_on_the_parent(result, created, number, base)
                or not result.get("run_attempt")
            ):
                raise CiEvidenceRefused(
                    f"tests: ci — {name} did not verify PR #{number} against base {pinned}"
                )
            runs.append((name, result["run_id"], result["run_attempt"]))
    return f"{merge}.{digest((number, sorted(runs)))}"


def _tested_merge(
    root: Path,
    client: Any,
    repo: str,
    number: int,
    head: str,
    base: str,
    live: str,
    by_gate: dict[str, list[dict[str, Any]]],
    recorded: str = "",
) -> tuple[str, str, str]:
    """`(merge commit, tested base, gate-run digest)` under the queue rule (R2, R3, R5).

    Each gate run's merge commit is its `fr-tested-merge` notice; without one, the merge
    commit *recorded* for this return, then the live merge ref, each only when the run was
    created at or after that commit was written. Every gate must name the same one, whose
    parents are exactly the tested base and *head*, and the tested base must be in the
    target's history at *live*. A notice that is malformed or repeated, or a commit that
    fails this, is refused, never skipped."""
    from fr.run.ticket_inputs import digest

    merges: dict[str, list[str]] = {}
    runs = []
    live_ref: str | None = None
    for name, results in by_gate.items():
        for result in results:
            merge = _notice_of(client, repo, name, result)
            if merge is not None:
                created, _ = _commit_of(root, merge)
                if (why := _unbound(result, created, number, base)) is not None:
                    raise CiEvidenceRefused(
                        f"tests: ci — {name}'s run cannot have tested the merge commit "
                        f"{merge[:12]} its notice names: {why}; {NEW_RUN}"
                    )
            else:
                if live_ref is None:
                    listing = _git(root, "ls-remote", "origin", f"refs/pull/{number}/merge").split()
                    live_ref = listing[0] if listing else ""
                whys: list[str] = []
                for known in dict.fromkeys(c for c in (recorded, live_ref) if c):
                    why = _not_run_on(root, known, head, result, number, base)
                    if why is None:
                        merge = known
                        break
                    whys.append(why)
                if merge is None:
                    if not live_ref:
                        whys.append(f"origin has no merge ref for PR #{number}")
                    raise CiEvidenceRefused(
                        f"tests: ci — {name}'s run carries no {TESTED_MERGE_TITLE} notice, and the "
                        f"base it tested cannot be told: {'; '.join(dict.fromkeys(whys))}. Print "
                        "the notice from the gate's job (docs/reference/workflow-shapes.md), or "
                        f"{NEW_RUN}"
                    )
            merges.setdefault(merge, []).append(name)
            runs.append((name, result["run_id"], result["run_attempt"]))
    if len(merges) != 1:
        named = "; ".join(f"{', '.join(n)}: {m[:12]}" for m, n in merges.items())
        raise CiEvidenceRefused(
            f"tests: ci — the gate checks name different merge commits ({named})"
        )
    (merge,) = merges
    _, parents = _commit_of(root, merge)
    if len(parents) != 2 or parents[1] != head:
        raise CiEvidenceRefused(
            f"tests: ci — the merge commit {merge[:12]} has parents "
            f"{', '.join(p[:12] for p in parents) or 'none'}, not a base and the head {head[:12]}"
        )
    tested = parents[0]
    if not _is_ancestor(root, tested, live):
        raise CiEvidenceRefused(
            f"tests: ci — the tested base {tested[:12]} is not in {base}'s history at {live[:12]}: "
            "the target was rewritten, or the merge is not onto it"
        )
    return merge, tested, digest((number, sorted(runs)))


def _notice_of(client: Any, repo: str, name: str, result: dict[str, Any]) -> str | None:
    """The merge commit gate *name*'s check run names in its one `fr-tested-merge` notice,
    None when it carries none (or is a commit status, which has no check run)."""
    check_run = result.get("check_run_id")
    if not isinstance(check_run, int) or isinstance(check_run, bool) or check_run <= 0:
        return None
    try:
        annotations = client.check_annotations(repo, check_run)
    except ValueError as exc:  # a reply that is not JSON: no proof, and not "no notice"
        raise CiEvidenceRefused(
            f"tests: ci — the forge's list of notices on {name}'s check run is malformed "
            f"({exc}); resolve again"
        ) from exc
    notes = [
        a.get("message")
        for a in annotations
        if isinstance(a, dict)
        and a.get("annotation_level") == "notice"
        and a.get("title") == TESTED_MERGE_TITLE
    ]
    if not notes:
        return None
    if len(notes) > 1:
        raise CiEvidenceRefused(
            f"tests: ci — {name}'s check run carries {len(notes)} {TESTED_MERGE_TITLE} notices; "
            "its job prints one, naming the merge commit it tested"
        )
    if not isinstance(notes[0], str) or not FULL_ID.fullmatch(notes[0]):
        raise CiEvidenceRefused(
            f"tests: ci — {name}'s {TESTED_MERGE_TITLE} notice is malformed ({notes[0]!r}): it "
            "is the full sha of the merge commit its run tested"
        )
    return notes[0]


NEW_RUN = "start a new pull-request run (a re-run keeps its old creation time)"
"""The way out of a gate run that cannot be bound to a merge commit."""


def _unbound(
    result: dict[str, Any], created: datetime | None, number: int, base: str
) -> str | None:
    """Why *result*'s run was not made for PR *number*'s merge commit onto *base* written at
    *created*, None when it was. `_ran_on_the_parent` decides; the rest names its condition."""
    from fr.triage.queue_trust import _ran_on_the_parent

    if not result.get("workflow") or not result.get("run_id") or not result.get("run_attempt"):
        return "the gate names no Actions run (a commit status has none)"
    if created is not None and _ran_on_the_parent(result, created, number, base):
        return None
    if (event := result.get("run_event")) != "pull_request":
        return f"it is a {event or 'nameless'} run, not a pull_request run"
    if (prs := result.get("run_prs")) != [number]:
        listed = ", ".join(f"#{n}" for n in prs or ()) or "none"
        return f"it is not for PR #{number} alone (its PRs: {listed})"
    if (result.get("run_pr_bases") or {}).get(number) != base:
        return f"its PR is not against {base}"
    return (
        f"it was created before that merge commit was written "
        f"({result.get('run_created_at') or 'no time'}, {created})"
    )


def _not_run_on(
    root: Path, merge: str, head: str, result: dict[str, Any], number: int, base: str
) -> str | None:
    """Why *result*'s run did not test *merge*, None when *merge* merges *head* and the run was
    made for it: after it was written."""
    created, parents = _commit_of(root, merge)
    if len(parents) != 2 or parents[1] != head:
        return f"the merge commit {merge[:12]} does not merge the head {head[:12]}"
    return _unbound(result, created, number, base)


def _confirmed_proof(
    root: Path,
    client: Any,
    repo: str,
    pr: int,
    gates: list[str],
    original: str,
    head: str,
    pinned: str,
) -> None:
    """A lost acknowledgement put the receipt on the PR already. Its own gates
    passed, but the committed proof on its parent must still stand as issued, its base by
    the rule it recorded (`base_stands`)."""
    from fr.run.code_tree import code_tree
    from fr.run.ticket_inputs import digest

    recorded = parse_witness(original)
    expected = recorded.digest if recorded is not None and recorded.kind == "ci" else ""
    if recorded is None or not expected:
        raise CiEvidenceRefused("the returned CI proof names no gate runs")
    tested = recorded.tested
    if (why := base_stands(root, recorded, pinned)) is not None:
        raise CiEvidenceRefused(f"the returned CI proof's {why}")
    parent = _git(root, "rev-parse", "HEAD^").strip()
    if tested != parent:
        raise CiEvidenceRefused(
            f"the returned CI proof tested {tested[:12]}, not the receipt's parent {parent[:12]}"
        )
    now = _git(root, "rev-parse", "HEAD").strip()
    if head != now:
        raise CiEvidenceRefused(f"the returned CI head changed: {head[:12]} -> {now[:12]}")
    if code_tree(root, tested) != code_tree(root, head):
        raise CiEvidenceRefused(
            f"the receipt commit {head[:12]} changes product code over the tested {tested[:12]}"
        )
    runs = []
    for check in client.commit_checks(repo, tested):
        if check.get("name") not in gates:
            continue
        if not _finished(check) or _run_going(check):
            raise CiPending(tested, "waiting for the returned proof's workflow")
        if (
            check.get("conclusion") != "success"
            or check.get("run_status") != "completed"
            or check.get("run_conclusion") != "success"
        ):
            raise CiEvidenceRefused("the returned CI proof no longer passed")
        runs.append((check["name"], check.get("run_id"), check.get("run_attempt")))
    if (now_proof := digest((pr, sorted(runs)))) != expected:
        raise CiEvidenceRefused(
            f"the returned CI proof was replaced: its gate runs now give {now_proof[:12]}, "
            f"the recorded proof is {expected[:12]} (runs: "
            f"{', '.join(f'{n} {i}/{a}' for n, i, a in sorted(runs)) or 'none'})"
        )


def verify_ci(
    repo_root: Path,
    client: Any = None,
    *,
    now: Callable[[], float] = time.time,
    request: Callable[..., Any] | None = None,
    expected_base: str | None = None,
    recovery: str | None = None,
    recheck: str | None = None,
) -> str:
    """The `tests: ci` witness for a `done` resolve, or raise (§I steps 1-6).

    *client* is the repo's `GhClient` (`fr.hostclient.client_for` when None,
    resolved only after the checks that need no forge); *now* the clock the
    no-CI wait reads (p2-r5); *request* the CI request a stranded cancelled gate makes
    (run-state-ci-cost R9; `fr.ci_request.request_ci` when None). *recovery* is the
    witness a publication recovery rechecks, *recheck* the one a reuse does: either
    chooses the rule (§C) and offers its merge commit to `_tested_merge`."""
    from fr._hosts import origin_slug
    from fr.run.code_tree import code_tree

    _check_services(repo_root)
    branch, head = _check_pushed(repo_root, recovery=recovery is not None)
    repo = origin_slug(repo_root)
    if not repo:
        raise CiEvidenceRefused("tests: ci — cannot tell the GitHub repo (no `origin` remote)")
    if client is None:
        from fr.hostclient import client_for

        client = client_for(repo_root)
    pr, checks_page, base = _open_pr(
        client, repo, branch, head=head if expected_base is not None else None
    )
    gates: list[str] = []

    def gate_set() -> list[str]:
        if not gates:
            gates.extend(_gate_names(repo_root, client, repo, base))
        return gates

    recorded = parse_witness(recovery or recheck or "") if recovery or recheck else None
    if (recovery or recheck) and (recorded is None or recorded.kind != "ci"):
        raise CiEvidenceRefused("the returned CI proof is malformed")
    queue, why = False, ""
    pinned: str | None = None
    if expected_base is not None:
        relies = recorded is not None and recorded.queue
        present = "" if relies else _present_base(repo_root, expected_base, actual=base)
        if recorded is None or relies:
            # R1, asked once; a recorded proof is rechecked by the rule it recorded (R9)
            unproven = queue_rule(repo_root, client, repo, branch, base, gate_set)
            if relies and unproven is not None:
                raise CiEvidenceRefused(
                    "the returned CI proof relies on the merge queue, and "
                    + (unproven or f"{branch} is not a batch branch")
                )
            queue, why = unproven is None, unproven or ""
        if queue:
            pinned = queue_base(repo_root, expected_base, actual=base)
        else:
            pinned = _current_base(present, why)
    if recorded is not None and pinned is not None:
        if (stands := base_stands(repo_root, recorded, pinned)) is not None:
            raise CiEvidenceRefused(f"the returned CI proof's {stands}")
    gate_set()
    ci_sha, checks, walked, ci_running = _ci_sha(
        repo_root, client, repo, gates, head, bound=pinned is not None
    )
    if ci_running:
        raise CiPending(
            ci_sha,
            f"waiting on {', '.join(gates)}; "
            + _where([c for c in checks if not _finished(c)], checks_page),
        )
    if not ci_sha:
        # No same-tree commit carries a gate yet. While CI is still running a
        # gate whose job waits on others has no check run yet: pending, not
        # absent. With no check at all, wait only while the head is fresh.
        if not walked:
            age = now() - _committed_at(repo_root)
            if age < NO_CI_WAIT_SECONDS:
                raise CiPending(head, f"waiting on {', '.join(gates)}; {_where([], checks_page)}")
            raise CiEvidenceRefused(
                f"tests: ci — no CI ran for {head[:12]}: no check on it (or on any commit "
                f"with its code tree) {int(age // 60)} minutes after it was committed, so no "
                f"workflow is going to answer. See {checks_page}; run the full suite into a "
                "log and name it instead."
            )
        # Live only for an unfinished commit status (a check run stops the walk above):
        # with no gate anywhere, a pending status may still be the gate's precursor.
        unfinished = [c for c in walked if not _finished(c)]
        if unfinished:
            raise CiPending(
                head, f"waiting on {', '.join(gates)}; {_where(unfinished, checks_page)}"
            )
        absent_line = (
            f"tests: ci — gate check{'' if len(gates) == 1 else 's'} "
            f"{', '.join(gates)} absent on {head[:12]}: CI finished without "
            f"reporting {'it' if len(gates) == 1 else 'them'}."
        )
        # A deferred run force-cancels itself before its gate starts: the gate is absent,
        # not cancelled, and it is stranded all the same (p3-absent-ci-ok-not-requested).
        from fr.ci_request import deferred_runs

        head_checks = client.commit_checks(repo, head)
        if deferred_runs(head_checks, gates):
            if recovery:
                raise CiEvidenceRefused(absent_line)
            _request_or_refuse(
                repo_root, client, pr, head, gates, absent_line, request,
                what="never reported: a deferred ci.yml run was cancelled before they ran",
            )  # fmt: skip
        if any(_superseded(c) and not c.get("run_event") and not c.get("run_path")
               for c in head_checks):  # fmt: skip
            # l-errors-r8: the run join missed, so fr cannot prove a deferral; say it may be.
            raise CiEvidenceRefused(
                f"{absent_line} A check on it was cancelled in a run fr cannot name: "
                "possibly a deferred draft: `fr pr request-ci`, then resolve again."
            )
        raise CiEvidenceRefused(absent_line)
    checks = _unreplaced(checks)
    by_gate = {g: [c for c in checks if c.get("name") == g] for g in gates}
    unfinished = [c for c in checks if not _finished(c)]
    # A failed gate whose own workflow is still running is a re-run in flight:
    # the new gate check appears only when the jobs it needs finish (p2-r4).
    busy = {str(c.get("workflow")) for c in unfinished if c.get("workflow")}
    failed: list[str] = []
    rerunning: list[str] = []
    # Each red gate held for its run, named with its URL (lens l-errors-r1): without
    # it the pending line read "no check reported yet" over a gate that reported.
    held: list[str] = []
    for g, cs in by_gate.items():
        for c in cs:
            if _finished(c) and not _superseded(c) and c.get("conclusion") != "success":
                # Its Actions run not concluded yet (review p1-r2): a push may be cancelling
                # it, and `ci-ok` (`if: always()`) reports before the run says `cancelled`.
                if (c.get("workflow") and c.get("workflow") in busy) or _run_going(c):
                    rerunning.append(g)
                    held.append(
                        f"{g} {c.get('conclusion') or 'failure'} ({c.get('url') or 'no url'}): "
                        "waiting for its run to conclude (a push may be cancelling it)"
                    )
                else:
                    failed.append(
                        f"{g} {c.get('conclusion') or 'failure'} ({c.get('url') or 'no url'})"
                    )
    if failed:
        raise CiEvidenceRefused(
            f"tests: ci — on {ci_sha[:12]}, gate check(s) did not succeed: {'; '.join(failed)}"
            + _failed_deferral(repo_root, checks)
        )
    # A cancelled gate is owed a run, not failed (spec 2026-11-24-ci-economy R3). While
    # anything on the sha still runs, a replacement may be on its way: wait. Once nothing
    # runs, nothing will replace it: refuse, naming it, rather than wait forever (p1-r1).
    # A gate holding any unreplaced cancelled check is stranded, not only an all-cancelled
    # one: beside a green check of another workflow it would otherwise wait on nothing.
    stranded = [g for g, cs in by_gate.items() if any(_superseded(c) for c in cs)]
    if stranded and not unfinished and not rerunning:
        if recovery:
            raise CiEvidenceRefused("tests: ci — the returned gates were superseded")
        if ci_sha != head and now() - _committed_at(repo_root) < NO_CI_WAIT_SECONDS:
            # HEAD's own CI has not reported yet: the cancelled gate belongs to an older
            # commit of this tree, and HEAD's run may still replace it (R3).
            raise CiPending(
                head,
                f"waiting on {', '.join(stranded)}; {_where([], checks_page)}",
            )
        urls = sorted(
            {
                str(c.get("url"))
                for g in stranded
                for c in by_gate[g]
                if _superseded(c) and c.get("url")
            }
        )
        _request_or_refuse(
            repo_root,
            client,
            pr,
            ci_sha,
            stranded,
            f"tests: ci — gate check(s) {', '.join(stranded)} on {ci_sha[:12]} were cancelled "
            "and no run replaced them: re-run the workflow"
            f"{' (' + ', '.join(urls) + ')' if urls else ''}, then resolve again.",
            request,
        )
    waiting = unfinished + [c for c in checks if c.get("name") in gates and _superseded(c)]
    running = [
        g for g, cs in by_gate.items() if any(not _finished(c) or _superseded(c) for c in cs)
    ]
    absent = [g for g, cs in by_gate.items() if not cs]
    if running or rerunning or (absent and unfinished):
        where = "; ".join(held) if held and not waiting else _where(waiting, checks_page)
        if held and waiting:
            where += "; " + "; ".join(held)
        raise CiPending(
            ci_sha,
            f"waiting on {', '.join(running + rerunning + absent)}; {where}",
        )
    if absent:
        raise CiEvidenceRefused(
            f"tests: ci — gate check(s) {', '.join(absent)} absent on {ci_sha[:12]}: "
            "CI finished without reporting them."
        )
    # A lost acknowledgement put the receipt commit on the PR: the proof is its parent's.
    receipt = recovery if recorded is not None and recorded.tested != ci_sha else None
    proof = ""
    tested = ""
    if pinned is not None:
        for name, results in by_gate.items():
            for result in results:
                if _run_going(result):
                    raise CiPending(ci_sha, f"waiting for {name}'s workflow to complete")
                if is_superseded(str(result.get("run_conclusion") or "")):
                    raise CiEvidenceRefused(f"tests: ci — {name} belongs to a superseded run")
                if (
                    result.get("run_status") != "completed"
                    or result.get("run_conclusion") != "success"
                ):
                    raise CiEvidenceRefused(f"tests: ci — {name} has no successful workflow")
        if not queue:
            try:
                proof = _gate_proof(repo_root, pr, head, base, pinned, by_gate)
            except CiEvidenceRefused as e:  # a base that moved is refused here once fetched
                raise _lapsed(e, why) from None
        elif receipt is None:  # a receipt's own merge proves nothing `_confirmed_proof` needs
            merge, tested, runs = _tested_merge(
                repo_root, client, repo, pr, head, base, pinned, by_gate,
                recorded.merge if recorded is not None else "",
            )  # fmt: skip
            proof = f"{merge}.{runs}"
        if _check_pushed(repo_root, recovery=recovery is not None) != (branch, head):
            raise CiEvidenceRefused("tests: ci — product head changed while reading checks")
        if not queue and proof_base(repo_root, expected_base or "", actual=base) != pinned:
            raise CiEvidenceRefused("tests: ci — base changed while reading checks")
    base_sha = next((c.get("base_sha") for g in gates for c in by_gate[g] if c.get("base_sha")), "")
    try:
        tree = code_tree(repo_root)
    except GitUnavailableError as e:
        raise CiEvidenceRefused(f"tests: ci — git could not answer: {e}") from e
    if receipt is not None and pinned is not None:
        try:
            _confirmed_proof(repo_root, client, repo, pr, gates, receipt, head, pinned)
        except GitUnavailableError as exc:
            raise CiEvidenceRefused(f"cannot compare the published product tree: {exc}") from exc
        return receipt
    named = tested if queue else base_sha or UNKNOWN_BASE
    return Witness("ci", tested=ci_sha, base=named, proof=proof, queue=queue, tree=tree).text()
