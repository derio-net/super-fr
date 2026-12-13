"""Moving a repo between placements (spec 2026-11-04-repo-feature-settings R27; plan
2026-11-12-placement-resolver phase 7).

`fr placement move --to repo|quiet|stealth [--tracking <repo>@<branch>]` moves a whole
repo's artifacts, archived features included; `--run <id>` moves one stealth run out of
its tracking repo. Four steps, as data (`STEP_FUNCS`), always in this order:

- **copy** writes every feature into the destination. From `repo` it reads the default
  ref's tree and groups each artifact into a feature (`_owner`), synthesising the
  feature's `OWNER`, `BASE`, `HEADS` and `merged:` record from the default ref's
  history (R27): the feature's head is the newest first-parent commit that touched its
  files, its base that commit's first parent. Into quiet each feature is one commit on
  `fr` (R23: one feature path per commit), dated at that head so the fold freezes the
  feature's fragments there (`fr.placement.merged.frozen_commit`), pushed plainly; into
  stealth the same commits go through the stealth push seam (privacy guard, CAS push).
  Out of quiet only MERGED features are copied, frozen at their merge: an unmerged one is
  a live branch's, and `fr placement migrate-branch` moves it. Into `repo` the copy is a
  branch off the default ref, which lands through a PR.
- **verify** re-reads the destination and refuses unless its files, its fold and its
  `fr validate artifacts` report equal the source's.
- **switch** makes the destination the placement: the quiet switch commit on `fr`, or
  `placement: repo` written there by a NEW commit (never a force push). Into `repo` it
  waits, paused, until the copy has landed on the default ref.
- **remove**: out of `repo`, a branch deleting the files from the default branch,
  pushed, with the `fr pr create` command printed and the reminder that git history
  still holds them; nothing is pushed to the default branch and no PR is opened.

Every step is idempotent and the state file `<git common dir>/fr-placement-move.json`
records the ones done, so a move killed anywhere completes when re-run, and a different
move refuses while one is in progress. A move refuses while any workspace of the repo
has uncommitted work.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final

import yaml

from fr.artifacts import paths
from fr.artifacts.layout import (
    feature_for_branch,
    layout_of,
    layout_over,
    repo_rel,
    shown_name,
    tree_of,
)
from fr.debt import sweep as _debt_sweep
from fr.placement import move_paths
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.config.change import Opened
    from fr.git_policy.writer import Prompt, RemoteWriteGate

STEPS: Final = ("copy", "verify", "switch", "remove")
STATE_NAME: Final = "fr-placement-move.json"
BODY_NAME: Final = "fr-placement-move-pr.md"
MOVED: Final = "moved"
"""Owner prefix of a feature synthesised from repo artifacts no run names: `moved/<key>`
(feature id `moved__<key>`)."""
MERGED_FILE: Final = "merged.yaml"
META: Final = frozenset({paths.FEATURE_OWNER, paths.FEATURE_BASE, paths.FEATURE_HEADS, MERGED_FILE})
"""fr's own bookkeeping in a feature root, never a repo-layout artifact."""
TARGETS: Final = (paths.REPO, paths.QUIET, paths.STEALTH)
_ZERO: Final = "0" * 40
_FR_REF: Final = "refs/heads/fr"


class MoveError(SettingsError):
    """A move refused (exit 2); the state file keeps what was done."""


class _PausedError(Exception):
    """A step waits on the operator (the copy into `repo` is not merged yet)."""


class _SourceMovedError(Exception):
    """The source changed after the copy (a feature merged meanwhile): the move copies
    again rather than switch on a stale copy (review p7-r1)."""


MAX_RECOPIES: Final = 3
"""How many times one invocation re-copies a source that keeps moving before it refuses
and asks for a re-run."""


# --- git, in bytes ---------------------------------------------------------------------


def _git(
    root: Path,
    *args: str,
    data: bytes | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
) -> bytes:
    from fr.git import git_argv

    done = subprocess.run(
        git_argv(root, *args),
        cwd=root,
        input=data,
        capture_output=True,
        timeout=120,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", **(env or {})},
        check=False,
    )
    if check and done.returncode != 0:
        why = done.stderr.decode(errors="replace").strip()
        raise MoveError(f"fr placement move: `git {' '.join(args)}` failed: {why}")
    return done.stdout


def _ok(root: Path, *args: str) -> bool:
    from fr.git import git_argv

    return (
        subprocess.run(git_argv(root, *args), cwd=root, capture_output=True, check=False)
    ).returncode == 0


def _sha(root: Path, rev: str) -> str | None:
    out = _git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
    return out.decode().strip() or None


def _tree(root: Path, commit: str, prefix: str = "") -> dict[str, tuple[str, str]]:
    """path -> (mode, blob) of every file at *commit*, below *prefix* when given."""
    argv = ["ls-tree", "-r", "-z", "--full-tree", commit]
    if prefix:
        argv += ["--", prefix]
    out: dict[str, tuple[str, str]] = {}
    for entry in _git(root, *argv).split(b"\0"):
        if not entry:
            continue
        meta, _, name = entry.partition(b"\t")
        mode, kind, sha = meta.decode().split()
        if kind in ("blob", "commit"):
            out[name.decode()] = (mode, sha)
    return out


LINK_MODES: Final = {"120000": "a symlink", "160000": "a submodule (gitlink)"}
"""Tree entries a move never copies: a symlink's target could be anything on the host
(`~/.ssh/...`), and a gitlink is another repository. Refused, naming the path."""


def refuse_links(entries: Mapping[str, tuple[str, str]], where: str) -> None:
    for path, (mode, _) in sorted(entries.items()):
        if mode in LINK_MODES:
            raise MoveError(
                f"fr placement move: refused: {path} in {where} is {LINK_MODES[mode]}; fr "
                "copies only regular files (a link could read or write outside the repo)"
            )


_HFS_IGNORABLE: Final = frozenset(
    [*range(0x200C, 0x2010), *range(0x202A, 0x202F), *range(0x206A, 0x2070), 0xFEFF]
)
"""Codepoints HFS+ ignores in a name (git's `is_hfs_dotgit` list): `.g\u200cit` IS `.git`."""
_GIT_NAMES: Final = frozenset({".git", ".gitmodules", ".gitattributes", ".gitignore"})
"""The names git itself acts on in a tree: the repository, its submodules, its
attributes (filters and diff drivers), its ignore rules. `.gitkeep` is a plain file,
and fr's acceptance tree carries one (`docs/acceptance/features/.gitkeep`), so it stays."""
_NTFS_SHORT: Final = re.compile(r"(?:git|gitmod|gitatt|gitign)~\d+|gi[0-9a-f]{4}~\d+")
"""NTFS 8.3 short names git refuses for those (`git~1`, `gitmod~1`, and the hashed
`gi7eba~1` forms)."""


def git_like(component: str) -> bool:
    """Is one path component `.git`, `.gitmodules` or `.gitattributes` on SOME
    filesystem? Read as git's `verify_path` reads it (review p7-r5, security
    follow-up): NFC-normalised, HFS-ignorable codepoints removed, trailing dots and
    spaces stripped (NTFS), casefolded (APFS, HFS+, NTFS); and the NTFS short names.
    A component holding `:` is refused outright: on NTFS `.git::$INDEX_ALLOCATION` and
    `.gitattributes:s` are alternate streams of the real names, and no fr artifact name
    needs a colon."""
    import unicodedata

    if ":" in component:
        return True
    name = unicodedata.normalize("NFC", component)
    name = "".join(ch for ch in name if ord(ch) not in _HFS_IGNORABLE)
    name = name.rstrip(". ").casefold()
    return name in _GIT_NAMES or bool(_NTFS_SHORT.fullmatch(name))


def foreign(rel: str) -> bool:
    """Is *rel* (a repo-layout path) something other than an fr artifact? An allowlist
    first: only paths `paths.placement_bound` names, matched exactly and case-sensitively,
    are fr's to copy. Then, on top of it, never one with a `.git`-like component in any
    spelling a filesystem would honour (`git_like`): `.gitattributes`, `.GIT/hooks/`,
    `git~1/`, which configure git rather than holding fr state."""
    parts = PurePosixPath(rel).parts
    return not paths.placement_bound(rel) or any(git_like(p) for p in parts)


def refuse_foreign(rels: Iterable[str], where: str) -> None:
    """Refuse (exit 2, before anything is written) when *where* holds a path that is not an
    fr artifact (review p7-r5): whoever can push to `fr` or a tracking repo must not be able
    to plant `.github/workflows/x.yml` or `.gitattributes` in the product checkout."""
    bad = sorted({r for r in rels if foreign(r)})
    if bad:
        listed = ", ".join(bad[:5]) + (" ..." if len(bad) > 5 else "")
        raise MoveError(
            f"fr placement move: refused: {where} holds {listed}, which "
            f"{'is not an fr artifact' if len(bad) == 1 else 'are not fr artifacts'} (fr "
            "copies only its own placement-bound artifacts, never a file git acts on); "
            "nothing was written"
        )


def _blobs(root: Path, shas: Sequence[str]) -> dict[str, bytes]:
    """sha -> bytes, in one `git cat-file --batch`."""
    wanted = list(dict.fromkeys(shas))
    if not wanted:
        return {}
    raw = _git(root, "cat-file", "--batch", data="".join(f"{s}\n" for s in wanted).encode())
    out: dict[str, bytes] = {}
    pos = 0
    for sha in wanted:
        end = raw.index(b"\n", pos)
        header = raw[pos:end].decode().split()
        size = int(header[2])
        out[sha] = raw[end + 1 : end + 1 + size]
        pos = end + 1 + size + 1
    return out


def _files(
    root: Path, commit: str, prefix: str = "", keep: Callable[[str], bool] | None = None
) -> dict[str, tuple[str, bytes]]:
    """Every file (*keep*-filtered) at *commit*, read from git, never the working tree; a
    symlink or gitlink among them refuses (`refuse_links`)."""
    tree = {p: v for p, v in _tree(root, commit, prefix).items() if keep is None or keep(p)}
    refuse_links(tree, f"{root} at {commit[:12]}")
    data = _blobs(root, [b for _, b in tree.values()])
    return {p: (mode, data[b]) for p, (mode, b) in tree.items()}


def _hash(root: Path, data: bytes) -> str:
    return _git(root, "hash-object", "-w", "--stdin", data=data).decode().strip()


def _commit_tree(
    root: Path,
    parent: str | None,
    removals: Sequence[str],
    additions: Mapping[str, tuple[str, bytes]],
    message: str,
    date: str | None,
) -> str:
    """A commit of *parent*'s tree with *removals* dropped and *additions* written, built
    in a private index (no checkout is touched)."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        if parent:
            _git(root, "read-tree", parent, env=env)
        else:
            _git(root, "read-tree", "--empty", env=env)
        lines = [f"0 {_ZERO}\t{p}" for p in removals]
        lines += [f"{mode} {_hash(root, data)}\t{p}" for p, (mode, data) in additions.items()]
        if lines:
            _git(root, "update-index", "--index-info", data=("\n".join(lines) + "\n").encode(),
                 env=env)  # fmt: skip
        tree = _git(root, "write-tree", env=env).decode().strip()
    dated = {"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}
    argv = ["commit-tree", tree, *(["-p", parent] if parent else []), "-F", "-"]
    return _git(root, *argv, data=message.encode(), env=dated).decode().strip()


_QUIET_BRANCHES: Final = ("fr", "fr-config")
"""Quiet's own branches, the memory and the configuration branch (S1 R5)."""


def _push_fr_branch(root: Path, branch: str = "fr") -> None:
    """A plain push of quiet's `fr` (or `fr-config`) branch to origin (never forced), then
    its tracking ref. The branches this module pushes itself: a product branch goes
    through `fr.git_policy.product.push_product_branch` (`_push_product`, review
    pr1431-r1)."""
    _git(root, "push", "--quiet", "origin", f"refs/heads/{branch}:refs/heads/{branch}")
    _git(root, "fetch", "--quiet", "--no-tags", "origin",
         f"+refs/heads/{branch}:refs/remotes/origin/{branch}")  # fmt: skip


def _push_branch(root: Path, branch: str, ctx: Ctx | None = None) -> None:
    """Every push this module makes: quiet's `fr` and `fr-config` themselves (never
    gated), any other branch through the one product pusher, behind the move's
    remote-write gate (spec 2026-11-30-push-settings-gate R3)."""
    if branch in _QUIET_BRANCHES:
        _push_fr_branch(root, branch)
    else:
        if ctx is None:
            raise MoveError(f"fr placement move: no move context to gate the push of {branch}")
        _push_product(root, branch, ctx)


def _prompt() -> Prompt:
    """The operator's terminal; tests replace this factory."""
    from fr.ops.apply import TtyPrompt

    return TtyPrompt()


_GIT_MODES: Final = ("auto", "ask")


def _move_gate(ctx: Ctx) -> RemoteWriteGate:
    """The move's gate, from the effective settings read when the MOVE started (R3): a
    move whose source or destination is stealth asks for both `git.push` and `git.pr`,
    whatever the file says. The modes are kept in the move's state, so a re-run after a
    refusal keeps them: by then the switch may have moved the repo to a placement whose
    settings say something else (review p1-r1: a repo-to-quiet move refused at its
    removal push would otherwise read quiet's `auto` and push unasked). A state file an
    older fr wrote holds none, and the settings are read now. Raises `SettingsError` as
    the loader does, on a move's start.

    The state file is untracked and editable, so a resume never trusts it alone
    (l-security-r1): it takes the stricter of the kept and the current modes (`ask` wins
    per key), and asks for both when the kept `from`, the current placement or `--to` is
    stealth. Current settings it cannot read leave the kept modes as they are."""
    from fr.git_policy.writer import RemoteWriteGate, gate_for

    stealthy = paths.STEALTH in (ctx.source, ctx.to)
    kept = ctx.state.get("git")
    if isinstance(kept, dict) and kept.get("push") in _GIT_MODES and kept.get("pr") in _GIT_MODES:
        modes = _stricter(kept, _modes_now(ctx.root))
        if stealthy or _placement_now(ctx.root) == paths.STEALTH:
            modes = {"push": "ask", "pr": "ask"}
        ctx.state["git"] = modes
        return RemoteWriteGate(modes["push"], modes["pr"], _prompt())
    gate = gate_for(ctx.root, force_ask=stealthy, prompt=_prompt())
    ctx.state["git"] = gate.modes
    return gate


def _modes_now(root: Path) -> dict[str, str] | None:
    """The current effective `git.push` / `git.pr`, or None when fr cannot read them."""
    from fr.settings import SettingsError, load_settings

    try:
        git = load_settings(root).settings.git
    except SettingsError:
        return None
    return {"push": git.push, "pr": git.pr}


def _stricter(kept: dict[str, Any], now: dict[str, str] | None) -> dict[str, str]:
    """Per key, `ask` when either side says `ask`."""
    return {
        key: "ask" if "ask" in (kept[key], (now or {}).get(key)) else "auto"
        for key in ("push", "pr")
    }


def _placement_now(root: Path) -> str:
    """The repo's placement now; one fr cannot read counts as stealth (fail closed: the
    gate then asks, which a terminal answers)."""
    try:
        return _current(root)
    except Exception:  # noqa: BLE001 — unknown placement asks
        return paths.STEALTH


def _product_pushes(ctx: Ctx) -> list[str]:
    """Every product-side branch this move may push, so the one question names them all
    (review p1-r3): the copy-back branch of a move to repo, and the removal branch of a
    repo-wide move out of a placement other than quiet."""
    out: list[str] = []
    if ctx.to == paths.REPO and ctx.run is None:
        out.append(COPY_BRANCH)
    if ctx.source != paths.QUIET and ctx.run is None:
        out.append(f"chore/fr-placement-move-to-{ctx.to}")
    return out


def _push_product(root: Path, branch: str, ctx: Ctx) -> None:
    """A side branch this move opened on the product repo (the copy back, the removal),
    pushed through the one product pusher, so stealth's guard holds on it too. The gate
    asks first under `git.push: ask` (or stealth at either end); a refusal leaves the move
    resumable."""
    from fr.git_policy.product import push_product_branch
    from fr.git_policy.push import PushRefusedError
    from fr.git_policy.writer import RemoteWrite, RemoteWriteRefused

    if ctx.gate is None:
        ctx.gate = _move_gate(ctx)
    try:
        ctx.gate.approve(
            [RemoteWrite("push", branch)],
            may=[RemoteWrite("push", b) for b in _product_pushes(ctx) if b != branch],
        )
    except RemoteWriteRefused as e:
        raise MoveError(
            f"fr placement move: stopped before pushing {branch}: {e}; re-run "
            f"`fr placement move --to {ctx.to}` at a terminal to continue"
        ) from e
    try:
        push_product_branch(root, "origin", branch, rev=f"refs/heads/{branch}")
    except PushRefusedError as e:
        raise MoveError(f"fr placement move: {e}") from e


def _fr_message(root: Path, text: str) -> str:
    from fr.git_policy.templates import fr_message

    try:
        return fr_message(root, text)
    except SettingsError:
        return text


# --- the source: which feature each repo artifact belongs to ----------------------------


def _under(rel: str, kind: str) -> str | None:
    rest = rel.removeprefix(repo_rel(kind))
    return rest[1:] if rest != rel and rest.startswith("/") else None


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0]


def _spec_slug(name: str) -> str:
    from fr.archive import spec_slug_of

    return spec_slug_of(Path(name))


EPIC_ROOT: Final = "<epic root>"
"""`_owner`'s answer for an epic or an epic journal, live or archived: the shared epic
root (spec 2026-12-09-epics-off-repo R11), which belongs to no feature. Not a branch name
(`git check-ref-format` refuses it), so no feature can own it."""


def _epic_path(rel: str) -> bool:
    return any(_under(rel, kind) is not None for kind in paths.EPIC_KINDS)


def _owner(
    rel: str,
    plan_spec: Mapping[str, str],
    run_branch: Mapping[str, str],
    plan_branch: Mapping[str, str] | None = None,
) -> str:
    """The branch that owns *rel*'s feature root: `EPIC_ROOT` for an epic and its
    journal; a run's own branch for its cursor, records and usage, and for the live plan
    and plan journal that run names (*plan_branch*: plan slug -> branch), so every reader
    that finds a run's plan beside its cursor finds it (the cut-over gate did not,
    2026-12-11); `moved/<spec slug>` for a spec, its other plans, journals and fragment;
    `moved/debug-<slug>` for a debug journal; `moved/repo` for anything else."""
    plan_branch = plan_branch or {}

    def moved(key: str) -> str:
        return f"{MOVED}/{key}"

    if _epic_path(rel):
        return EPIC_ROOT

    rest = _under(rel, "acceptance-fragment")
    if rest is not None and "/" not in rest and rest.endswith(".yaml"):
        return moved(_stem(rest))
    for kind in ("journal-archived-specs", "journal-specs"):
        rest = _under(rel, kind)
        if rest is not None and "/" not in rest:
            return moved(_stem(rest))
    rest = _under(rel, "journal-plans")
    if rest is not None and "/" not in rest and _stem(rest) in plan_branch:
        return plan_branch[_stem(rest)]
    for kind in ("journal-archived-plans", "journal-plans"):
        rest = _under(rel, kind)
        if rest is not None and "/" not in rest:
            return moved(plan_spec.get(_stem(rest), _stem(rest)))
    for kind in ("journal-archived-debug", "journal-debug"):
        rest = _under(rel, kind)
        if rest is not None and "/" not in rest:
            return moved(f"debug-{_stem(rest)}")
    for kind in ("run-archived", "run", "usage-archived", "usage"):
        rest = _under(rel, kind)
        if rest is not None:
            rid = rest.split("/", 1)[0].partition(".")[0]
            return run_branch.get(rid) or moved(f"run-{rid}")
    rest = _under(rel, "plan")
    if rest is not None and "/" in rest and rest.split("/", 1)[0] in plan_branch:
        return plan_branch[rest.split("/", 1)[0]]
    for kind in ("plan-archived", "plan-legacy-archived", "plan"):
        rest = _under(rel, kind)
        if rest is not None and "/" in rest:
            plan = rest.split("/", 1)[0]
            return moved(plan_spec.get(plan, plan))
    for kind in ("spec-archived", "spec-legacy-archived", "spec"):
        rest = _under(rel, kind)
        if rest is not None and "/" not in rest:
            return moved(_spec_slug(rest))
    return moved("repo")


def _yaml_key(data: bytes, key: str) -> str | None:
    try:
        doc = yaml.safe_load(data.decode())
    except yaml.YAMLError, UnicodeDecodeError:
        return None
    value = doc.get(key) if isinstance(doc, dict) else None
    return value if isinstance(value, str) and value else None


def _named_plans(data: bytes) -> set[str]:
    """The slugs of the live plans a run cursor's steps emitted (`emitted.plan`, below
    either root's name, a trailing slash allowed); an archived plan is never named here."""
    try:
        doc = yaml.safe_load(data.decode())
    except yaml.YAMLError, UnicodeDecodeError:
        return set()
    steps = doc.get("steps") if isinstance(doc, dict) else None
    out: set[str] = set()
    for record in steps.values() if isinstance(steps, dict) else ():
        emitted = record.get("emitted") if isinstance(record, dict) else None
        plan = emitted.get("plan") if isinstance(emitted, dict) else None
        if not isinstance(plan, str) or not plan:
            continue
        rel = plan.rstrip("/")
        rel = paths.from_old_root(rel) or rel
        rest = _under(rel, "plan")
        if rest is not None and rest and "/" not in rest:
            out.add(rest)
    return out


@dataclass
class Group:
    """One feature's files (relative to its feature root, bookkeeping included), the date
    its fr commit carries, and, for each file the move remapped (an archived artifact
    written at its live path, spec 2026-12-09-epics-off-repo R12), the source path it
    came from (`sources`; a file not in it came from its own path)."""

    fid: str
    owner: str
    files: dict[str, tuple[str, bytes]]
    date: str | None = None
    sources: dict[str, str] = field(default_factory=dict)

    def content(self) -> dict[str, bytes]:
        return {rel: data for rel, (_, data) in self.files.items() if rel not in META}

    def source_paths(self) -> list[str]:
        """Where each of the group's artifacts lives in the source: what the remove step
        deletes."""
        return [self.sources.get(rel, rel) for rel in self.content()]

    def closed_out(self) -> bool:
        """Whether the group's `merged.yaml` holds a `closeout: true` record (R13: a frozen
        root, skipped by validation)."""
        return MERGED_FILE in self.files and _closed_out_text(self.files[MERGED_FILE][1])


def _closed_out_text(data: bytes) -> bool:
    from fr.placement.merged import parse_cache

    try:
        records, notice = parse_cache(data.decode())
    except UnicodeDecodeError:
        return False
    return notice is None and any(r.closeout for r in records)


@dataclass
class EpicGroup:
    """The epic root a move writes (R11): every epic and epic journal of the source at its
    live path, relative to the epic root, `closed.yaml` among them when an epic was
    archived; `sources` as `Group.sources`. No `OWNER`, `BASE`, `HEADS` or `merged.yaml`:
    the epic root belongs to no feature (R2)."""

    files: dict[str, tuple[str, bytes]]
    sources: dict[str, str] = field(default_factory=dict)

    def content(self) -> dict[str, bytes]:
        from fr.epic.root import CLOSED_FILE

        return {rel: data for rel, (_, data) in self.files.items() if rel != CLOSED_FILE}

    def source_paths(self) -> list[str]:
        return [self.sources.get(rel, rel) for rel in self.content()]


def checked_owner(root: Path, owner: str) -> str:
    """*owner*'s feature id, refused unless the branch is a valid ref name (`git
    check-ref-format --branch`) and its id one safe path segment
    (`paths.checked_feature_id`): a run cursor's `branch:` is repo content, untrusted."""
    try:
        fid = feature_for_branch(owner)
    except SettingsError as e:
        raise MoveError(f"fr placement move: refused: {e}") from e
    if not _ok(root, "check-ref-format", "--branch", owner):
        raise MoveError(
            f"fr placement move: refused: branch {owner!r} is not a valid branch name "
            "(`git check-ref-format --branch`), so it cannot name a feature root"
        )
    return fid


def inside(base: Path, rel: str) -> Path:
    """`base / rel`, refused unless it stays inside *base*: a relative path with no `..`,
    no component from *base* down to it a symlink (lstat), and resolving below *base*.
    The ONE check every write and unlink of a move or `fr placement migrate-branch` takes
    (defence in depth: each lands in its one feature root, or the workspace)."""
    path = base / rel
    if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise MoveError(f"fr placement move: refused: {rel!r} is not a path inside {base}")
    walk = Path(base)
    for part in Path(rel).parts:
        walk = walk / part
        if walk.is_symlink():
            raise MoveError(
                f"fr placement move: refused: {walk} is a symlink; fr writes nothing through "
                "a link (it could land outside the repo)"
            )
    real, top = path.resolve(), base.resolve()
    if real != top and not real.is_relative_to(top):
        raise MoveError(f"fr placement move: refused: {rel!r} leaves {base}")
    return path


def _renamed(
    files: Mapping[str, tuple[str, bytes]],
) -> tuple[dict[str, tuple[str, bytes]], dict[str, str]]:
    """*files* keyed at the live root's name (`paths.from_old_root`, spec
    2026-12-09-quiet-cutover R47, R48), and the source path of each one renamed, so a repo
    still on the old root moves below `docs/fr/` too. Two that land on one path refuse,
    naming both, before anything is written."""
    out: dict[str, tuple[str, bytes]] = {}
    old_of: dict[str, str] = {}
    for rel in sorted(files):
        new = paths.from_old_root(rel) or rel
        if new in out:
            raise MoveError(
                f"fr placement move: refused: {old_of.get(new, new)} and {rel} both name "
                f"{new} below the artifact root; keep one of them and retry (nothing was "
                "written)"
            )
        out[new] = files[rel]
        if new != rel:
            old_of[new] = rel
    return out, old_of


def _composed(
    body: Mapping[str, Any], sources: Mapping[str, str], old_of: Mapping[str, str]
) -> dict[str, str]:
    """`Group.sources` for *body*: each file's path in the source tree, through the live
    path map (*sources*) and then the old root's name (*old_of*)."""
    out: dict[str, str] = {}
    for dest in body:
        mid = sources.get(dest, dest)
        src = old_of.get(mid, mid)
        if src != dest:
            out[dest] = src
    return out


def _repo_groups(root: Path, ref: str, emit: Callable[[str], None] | None = None) -> list[Group]:
    """Every placement-bound artifact at *ref* (the default ref), grouped by feature, with
    the bookkeeping a feature root carries synthesised from the default ref's history.
    Below either root's name: the groups key every file at the live root's name. Each
    artifact is migrated to this fr's version (`_migrate_groups`): a merged root is frozen
    from here on, and an archived artifact was never migrated under `repo`."""
    from fr.placement.merged import record_text

    files, old_of = _renamed(_files(root, ref, keep=lambda p: not foreign(p)))
    plan_spec: dict[str, str] = {}
    run_branch: dict[str, str] = {}
    named: dict[str, set[str]] = {}
    default = ref.rsplit("/", 1)[-1]
    for rel, (_, data) in files.items():
        for kind in ("plan-archived", "plan-legacy-archived", "plan"):
            rest = _under(rel, kind)
            if rest is not None and rest.count("/") == 1 and rest.endswith("/_meta.yaml"):
                spec = _yaml_key(data, "spec")
                if spec:
                    plan_spec[rest.split("/", 1)[0]] = _spec_slug(Path(spec).name)
        for kind in ("run-archived", "run"):
            rest = _under(rel, kind)
            if rest is not None and "/" not in rest and rest.endswith(".yaml"):
                branch = _yaml_key(data, "branch")
                if branch and branch not in (default, "fr"):
                    run_branch[_stem(rest)] = branch
                    for plan in _named_plans(data):
                        named.setdefault(plan, set()).add(branch)
    # a live plan joins the feature root of the one branch whose runs name it; a plan two
    # branches name keeps its spec's root, since fr cannot tell which owns it
    plan_branch = {plan: next(iter(bs)) for plan, bs in named.items() if len(bs) == 1}
    owned: dict[str, list[str]] = {}
    for rel in sorted(files):
        owned.setdefault(_owner(rel, plan_spec, run_branch, plan_branch), []).append(rel)
    owned.pop(EPIC_ROOT, None)  # the epic root is no feature's: `_repo_epics`
    groups: list[Group] = []
    seen: dict[str, str] = {}
    amended = _amendment_heads(root, ref)
    for owner, rels in sorted(owned.items()):
        fid = checked_owner(root, owner)
        if fid in seen:
            raise MoveError(
                f"fr placement move: {owner!r} and {seen[fid]!r} share the feature id {fid!r}; "
                "rename one of the branches the runs name and retry"
            )
        seen[fid] = owner
        body, live = _remapped(files, rels)
        sources = _composed(body, live, old_of)
        done = move_paths.closed_out(rels)
        real = [old_of.get(r, r) for r in rels]
        dated = [amended[r] for r in real if r in amended]
        head_sha = max(dated)[1] if dated else _content_head(root, ref, real)
        base = _sha(root, f"{head_sha}^1") if head_sha else None
        meta: dict[str, tuple[str, bytes]] = {
            paths.FEATURE_OWNER: ("100644", f"{owner}\n".encode())
        }
        date = None
        if head_sha:
            ct = _git(root, "log", "-1", "--format=%ct", head_sha).decode().strip()
            date = f"{ct} +0000"
            meta[paths.FEATURE_HEADS] = ("100644", f"{head_sha}\n".encode())
            if base:
                meta[paths.FEATURE_BASE] = ("100644", f"{base}\n".encode())
                text = record_text(
                    head_sha,
                    (head_sha,),
                    closeout=done,
                    moved=not done,
                    archived=() if done else move_paths.archived_plans(rels),
                )
                meta[MERGED_FILE] = ("100644", text.encode())
        groups.append(Group(fid, owner, {**body, **meta}, date, sources))
    _migrate_groups(groups, emit or print)
    return groups


def _migrate_groups(groups: Sequence[Group], emit: Callable[[str], None]) -> None:
    """Migrate every group's artifacts to this fr's version, in place (operator decision,
    2026-12-10: the move migrates archived artifacts as it copies them). Under `repo` an
    archived artifact is frozen and never migrated; once moved it is a merged feature's
    root, frozen too, so a read across features would migrate it in memory on every read,
    and a hop that writes a companion (the run's usage file) cannot run there at all.

    One temporary tree lays out every group's files at their repo paths (`flat` already
    refuses two features writing one path) and the disk runner migrates it once. A file
    the runner cannot migrate is copied as it is, and named. A companion a hop wrote goes
    to the group holding the file of the same stem; one no group claims refuses."""
    from fr.artifacts import run_migrations

    owner: dict[str, Group] = {}
    for g in groups:
        for rel in g.files:
            if rel not in META:
                owner[rel] = g
    if not owner:
        return
    with tempfile.TemporaryDirectory(prefix="fr-move-migrate-") as tmp:
        top = Path(tmp)
        _git(top, "init", "-q")
        for rel, g in owner.items():
            dest = inside(top, rel)  # the one check every write of a move takes
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(g.files[rel][1])
        report = run_migrations(top, dry_run=False)
        for failed in report.failed:
            emit(
                f"copied as it is: {failed.path.relative_to(top)} could not be migrated "
                f"({failed.summary}): {failed.error}"
            )
        written = {
            p.relative_to(top).as_posix()
            for p in top.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(top).parts
        }
        stems = {PurePosixPath(rel).stem: g for rel, g in owner.items()}
        for rel in sorted(written - set(owner)):
            claimed = stems.get(PurePosixPath(rel).stem)
            if claimed is None:
                raise MoveError(
                    f"fr placement move: migrating the copy wrote {rel}, which no feature "
                    "holds a file for; nothing was written"
                )
            owner[rel] = claimed
            claimed.files[rel] = ("100644", inside(top, rel).read_bytes())
        for rel, g in owner.items():
            if rel not in written:
                del g.files[rel]  # a retiring hop removed it
            elif rel in g.files:
                g.files[rel] = (g.files[rel][0], inside(top, rel).read_bytes())
    if report.applied:
        emit(f"migrated {len({a.path for a in report.applied})} artifact(s) to this fr's version")


def _amendment_heads(root: Path, ref: str) -> dict[str, tuple[int, str]]:
    """Fragment path -> the commit that introduced its newest amendment (`fr.acceptance.fold
    .amendment_heads`). A feature whose fragments carry amendments is dated by the newest
    of these, never by `_content_head`: the quiet fold orders a moved feature's amendments
    by its head, and the source fold orders each by the commit that introduced it, so an
    unrelated later edit of the feature's spec must not move them (rehearse-cutover,
    2026-12-11: a spec heading fix put one feature's base-0 amendment after another's
    base 1)."""
    from fr.acceptance.fold import amendment_heads

    return amendment_heads(root, ref)


def _content_head(root: Path, ref: str, rels: Sequence[str]) -> str:
    """The newest first-parent commit of *ref* that changed one of *rels*, "" when none did.
    A commit whose only changes to them are pure renames from the old artifact root
    (`paths.to_old_root`, R48) is skipped: renaming the old root to `docs/fr` changed
    no feature, and taking it as every renamed feature's head reorders the amendments the
    quiet fold applies by head (rehearse-cutover). A rename that also edits a file counts."""
    olds = {r: old for r in rels if (old := paths.to_old_root(r)) is not None}
    out = _git(root, "log", "--first-parent", "-m", "-M", "--format=%x01%H", "--name-status",
               ref, "--", *rels, *olds.values())  # fmt: skip
    for block in out.decode().split("\x01")[1:]:
        sha, *entries = [line for line in block.splitlines() if line.strip()]
        for entry in entries:
            status, *names = entry.split("\t")
            pure = status == "R100" and len(names) == 2 and olds.get(names[1]) == names[0]
            if not pure:
                return sha.strip()
    return ""


def _repo_epics(root: Path, ref: str) -> EpicGroup:
    """The epic root a move from `repo` writes (R11): every epic and epic journal at *ref*,
    live or archived, at its live path, and `closed.yaml` with one record for each archived
    epic, dated by the newest first-parent commit of *ref* that touched it."""
    from fr.epic.root import CLOSED_FILE, closed_record

    named, old_of = _renamed(_files(root, ref, keep=lambda p: not foreign(p)))
    files = {p: v for p, v in named.items() if _epic_path(p)}
    body, live = _remapped(files, sorted(files))
    sources = _composed(body, live, old_of)
    records: list[str] = []
    for src in sorted(live.values()):
        rest = _under(src, "epic-archived")
        if rest is None or "/" in rest or not rest.endswith(".md"):
            continue
        real = old_of.get(src, src)
        head = _content_head(root, ref, [real])
        when = _git(root, "log", "-1", "--format=%cI", head) if head else b""
        records.append(closed_record(_stem(rest), when.decode().strip()))
    if records:
        body[CLOSED_FILE] = ("100644", "".join(records).encode())
    return EpicGroup(body, sources)


def _remapped(
    files: Mapping[str, tuple[str, bytes]], rels: Sequence[str]
) -> tuple[dict[str, tuple[str, bytes]], dict[str, str]]:
    """One feature's *rels*, each at its live path (`move_paths.live_path`, R12), and the
    source of every remapped one; two that land on one path refuse, naming both, before
    anything is written."""
    body: dict[str, tuple[str, bytes]] = {}
    sources: dict[str, str] = {}
    for rel in rels:
        dest = move_paths.live_path(rel)
        if dest in body:
            raise MoveError(
                f"fr placement move: refused: {sources.get(dest, dest)} and {rel} both map to "
                f"{dest} at its live path; keep one of them and retry (nothing was written)"
            )
        body[dest] = files[rel]
        if dest != rel:
            sources[dest] = rel
    return body, sources


def _outside_groups(ctx: Ctx, space: paths.ArtifactSpace) -> list[Group]:
    """The MERGED features below a quiet or stealth *space*, each at the fr commit its
    fragments are frozen at; an unmerged feature is a live branch's and stays."""
    from fr.placement.merged import frozen_commit, merged_features, pushed_ref

    view = merged_features(space, ctx.root)
    for fid in view.unmerged:
        ctx.emit(
            f"left in place: {fid} is not merged; its branch moves with "
            "`fr placement migrate-branch` (R28)"
        )
    _refuse_ledgers(space, view.features, ctx.to)
    _refuse_epic_root(ctx, space)
    groups: list[Group] = []
    for feature in view.features:
        commit, why = frozen_commit(feature, space.placement, ctx.root)
        found = pushed_ref(feature.root, space.placement)
        if commit is None or found is None:
            raise MoveError(f"fr placement move: {why or feature.feature}: nothing to copy")
        top = found[0]
        rel = feature.root.resolve().relative_to(top.resolve()).as_posix()
        got = _files(top, commit, f"{rel}/")
        ct = _git(ctx.root, "log", "-1", "--format=%ct", feature.sha).decode().strip()
        group = Group(
            feature.feature,
            feature.branch or feature.feature,
            {p.removeprefix(f"{rel}/"): v for p, v in got.items()},
            f"{ct} +0000",
        )
        refuse_foreign(group.content(), f"{rel}/ on {space.placement}")
        groups.append(group)
    return groups


def _refuse_ledgers(space: paths.ArtifactSpace, features: Iterable[Any], to: str) -> None:
    """Refuse a move away from quiet while any merged feature has a ledger root on `fr`
    (R6/R7: amendments and gate passes recorded after its merge). The repo placement has
    no ledger and is to be retired, and a move back was never agreed, so the ledger is
    neither carried nor dropped (operator, 2026-12-08; review p4-r7)."""
    from fr.placement.merged import pushed_ref

    held: list[str] = []
    for feature in features:
        found = pushed_ref(feature.root, space.placement)
        if found is None:
            continue
        top, ref = found
        rel = layout_of(space).record_dir(feature.feature).resolve().relative_to(top.resolve())
        if _files(top, ref, f"{rel.as_posix()}/"):
            held.append(feature.feature)
    if held:
        raise MoveError(
            f"fr placement move: refused: {', '.join(held)} "
            f"{'has' if len(held) == 1 else 'have'} a ledger on {space.placement}'s fr branch "
            f"({shown_name('<feature>', recorded=True)}/); moving back to the repo "
            f"placement is not supported once a ledger exists, and the {to} placement would drop it"
        )


def _refuse_epic_root(ctx: Ctx, space: paths.ArtifactSpace) -> None:
    """Refuse a move out of quiet while the `fr` branch holds an epic root (review p2-r1).
    A move out of quiet copies feature roots only, so the epics, their journals and
    `closed.yaml` would be left behind on `fr` and read by no placement; as with a ledger,
    they are neither carried nor dropped."""
    root = ctx.root
    prefix = f"{tree_of(space.placement).epics}/"
    held: set[str] = set()
    for ref in (paths.MEMORY_REF, _FR_REF):
        if _sha(root, ref) is not None:
            held |= set(_tree(root, ref, prefix))
    if held:
        raise MoveError(
            f"fr placement move: refused: {space.placement}'s fr branch holds an epic root "
            f"({prefix}: {len(held)} file(s), the epics, their journals and their closed "
            f"records); a move out of {space.placement} copies feature roots only and does "
            f"not carry it, so the {ctx.to} placement would drop it (nothing was written)"
        )


# --- the move's context and state ---------------------------------------------------------


def state_path(root: Path) -> Path:
    common = paths._common_dir(Path(root))
    if common is None:
        raise MoveError(f"fr placement move: {root} is not a git checkout")
    return common / STATE_NAME


@dataclass
class Ctx:
    root: Path
    to: str
    source: str
    state: dict[str, Any]
    emit: Callable[[str], None]
    tracking: Any = None  # StealthRef
    run: str | None = None
    _groups: list[Group] | None = field(default=None, repr=False)
    _epics: EpicGroup | None = field(default=None, repr=False)
    gate: RemoteWriteGate | None = field(default=None, repr=False)
    """The remote-write gate, built once per `move()` invocation (R3)."""
    keep_config: str | None = None
    """`--keep-config-from-branch <sha>`: the `fr-config` tip whose files beyond the
    product's the operator reviewed; the move keeps exactly those (l-security-r2)."""

    def save(self) -> None:
        path = state_path(self.root)
        path.write_text(json.dumps(self.state, indent=2, sort_keys=True) + "\n")

    def default_ref(self) -> str:
        from fr.placement.merged import default_ref

        ref, why = default_ref(self.root)
        if ref is None:
            raise MoveError(f"fr placement move: {why}")
        return ref

    def groups(self) -> list[Group]:
        if self._groups is None:
            self._groups = self._read_groups()
        return self._groups

    def epics(self) -> EpicGroup | None:
        """The epic root this move writes: a move out of `repo` carries the repo's epics
        (R11); None for any other move, which has no epic root to write."""
        if self.run is not None or self.source != paths.REPO:
            return None
        if self._epics is None:
            self.groups()  # pins `source_sha`
            self._epics = _repo_epics(self.root, self.state["source_sha"])
        return self._epics

    def _read_groups(self) -> list[Group]:
        if self.run is not None:
            return [_run_group(self)]
        if self.source == paths.REPO:
            sha = self.state.get("source_sha")
            if not sha:
                sha = _sha(self.root, self.default_ref())
                if sha is None:
                    raise MoveError("fr placement move: the default ref names no commit")
                self.state["source_sha"] = sha
            return _repo_groups(self.root, sha, self.emit)
        from fr.placement import quiet

        wt = quiet.ensure_worktree(self.root)
        quiet.fast_forward(self.root)
        return _outside_groups(self, paths.ArtifactSpace(paths.QUIET, wt, None))

    def flat(self) -> dict[str, bytes]:
        """Every copied artifact at its repo-layout path; two features writing one path
        differently refuse."""
        out: dict[str, bytes] = {}
        owner: dict[str, str] = {}
        for g in self.groups():
            for rel, data in g.content().items():
                if rel in out and out[rel] != data:
                    raise MoveError(
                        f"fr placement move: {rel} differs between features {owner[rel]} and "
                        f"{g.fid}; the repo layout holds one file there"
                    )
                out[rel], owner[rel] = data, g.fid
        epics = self.epics()
        for rel, data in (epics.content() if epics is not None else {}).items():
            if rel in out and out[rel] != data:
                raise MoveError(
                    f"fr placement move: {rel} differs between feature {owner[rel]} and the "
                    "epic root; the repo layout holds one file there"
                )
            out[rel], owner[rel] = data, "the epic root"
        return out

    # The source's digest (review p7-r1): taken at copy, compared at verify and at switch,
    # so a move never switches on a copy the source has moved past.

    def copied_print(self) -> str | None:
        """The digest of the source this move's copy was made from (None for `--run`)."""
        if self.run is not None:
            return None
        if self.source == paths.REPO:
            return _tree_print(self.root, self.state["source_sha"])
        return _flat_print(self.flat())

    def current_print(self) -> str | None:
        """The digest of the source as it stands now, freshly fetched."""
        if self.run is not None:
            return None
        if self.source == paths.REPO:
            _git(self.root, "fetch", "--quiet", "--no-tags", "origin", check=False)
            sha = _sha(self.root, self.default_ref())
            if sha is None:
                raise MoveError("fr placement move: the default ref names no commit")
            return _tree_print(self.root, sha)
        from fr.placement import quiet

        _git(self.root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC,
             check=False)  # fmt: skip
        fresh = Ctx(self.root, self.to, self.source, {}, lambda _line: None, self.tracking)
        return _flat_print(fresh.flat())

    def check_source(self, step: str) -> None:
        """Raise `_SourceMovedError` when the source moved since the copy."""
        copied = self.state.get("source_print")
        now = self.current_print()
        if now is not None and copied != now:
            raise _SourceMovedError(
                f"the source (placement {self.source}) changed since the copy (a feature "
                f"merged or changed meanwhile): copying again before {step}"
            )


def _tree_print(root: Path, commit: str) -> str:
    """A digest of every placement-bound path (mode and blob) at *commit*."""
    entries = sorted(
        (p, mode, blob) for p, (mode, blob) in _tree(root, commit).items() if not foreign(p)
    )
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def _flat_print(flat: Mapping[str, bytes]) -> str:
    digest = hashlib.sha256()
    for rel in sorted(flat):
        digest.update(rel.encode() + b"\0" + hashlib.sha256(flat[rel]).digest())
    return digest.hexdigest()


# --- workspaces: the precondition, and the placement a workspace records ------------------


def dirty_workspaces(root: Path) -> list[str]:
    """Every workspace of the repo (and the checkout fr runs in) with uncommitted work,
    and fr's own clones a move writes through (review pr1431-n2): quiet's `fr` worktree,
    whose index the copy resets, and every stealth tracking clone of this repo."""
    from fr.isolation.types import list_states
    from fr.placement import quiet, stealth

    seen: set[Path] = set()
    out: list[str] = []
    places: list[tuple[Path, str | None]] = [
        (Path(root), None),
        *((s.worktree, s.branch) for s in list_states(Path(root))),
    ]
    frwt = quiet.worktree_path(root)
    places.append((frwt, quiet.QUIET_BRANCH))
    if frwt.parent.is_dir():
        places += [
            (p, "tracking clone") for p in sorted(frwt.parent.glob(f"{stealth.WORKTREE_PREFIX}*"))
        ]
    for where, branch in places:
        if not where.is_dir() or not (where / ".git").exists():
            continue
        real = where.resolve()
        if real in seen:
            continue
        seen.add(real)
        status = _git(where, "status", "--porcelain", check=False).decode().strip()
        if status:
            first = status.splitlines()[0][3:]
            out.append(f"{where}{f' ({branch})' if branch else ''}: {first}")
    return out


# --- what is in flight: the move waits for it (spec 2026-12-09-quiet-cutover R44) -------

OpenHeads = Callable[[str], list[str]]
"""The forge port: the head branch of every open PR of the repo `owner/repo`; raises when
the forge cannot be read."""
QueueBusy = Callable[[Path], list[str]]
"""The triage port the command fills (`fr.triage.move_blockers.busy`): one line per queue
entry building, testing or green and per close-out under way. `fr.placement` imports no
`fr.triage`."""
BOOKKEEPING_HEADS: Final = (
    "chore/archive-",
    "chore/closeout-",
    "chore/triage-state-",
    _debt_sweep.BRANCH,
)
"""The head prefixes of fr's archive, close-out, state-export and debt-sweep archive PRs:
one open means work the move would strand (R44). The sweep's branch is read from its owner
(review p4-r5); the triage prefixes are `fr.triage`'s, which `fr.placement` does not
import."""
CHANGES_DIR: Final = ".changes"


def _origin_slug(root: Path) -> str | None:
    """`owner/repo` of origin, or None when its URL names no forge (a local bare remote, as
    `fr.config.change` reads it): then there is no PR to read."""
    from fr._hosts import slug_from_url

    url = _git(root, "config", "--get", "remote.origin.url", check=False).decode().strip()
    if not url or not ("://" in url or "@" in url) or url.startswith("file://"):
        return None
    slug = slug_from_url(url)
    return slug.removesuffix(".git") if slug else None


OPEN_PR_LIMIT: Final = 1000
"""The most open PRs the move reads; a repo with more refuses rather than read a cut list."""


def _forge_open_heads(root: Path, slug: str) -> list[str]:
    """The default `OpenHeads`: the forge client for origin's URL. Asks for one more than
    `OPEN_PR_LIMIT` and raises when it gets it: a truncated list is not every open PR
    (review p4-r9)."""
    from fr.hostclient import client_for_url

    url = _git(root, "config", "--get", "remote.origin.url").decode().strip()
    client = client_for_url(url)
    prs = client.list_open_prs(slug, OPEN_PR_LIMIT + 1)
    if len(prs) > OPEN_PR_LIMIT:
        raise RuntimeError(f"{slug} has more than {OPEN_PR_LIMIT} open PRs; fr reads no more")
    return [str(pr.get("headRefName") or "") for pr in prs]


FRAGMENT_KEYS: Final = frozenset({"bump", "summary"})
"""A change fragment's keys, as `scripts/changes.py` defines them: exactly these two."""


def _is_fragment(rel: str, data: bytes) -> bool:
    """Whether *rel* (below `.changes/`) is one of fr's change fragments: a YAML file
    directly in `.changes/` whose mapping has exactly `bump` and `summary` (review p4-r2).
    Another tool's files there (changie's, a changelog) are not."""
    import yaml

    name = rel.removeprefix(f"{CHANGES_DIR}/")
    if "/" in name or not name.endswith((".yaml", ".yml")):
        return False
    try:
        doc = yaml.safe_load(data.decode())
    except UnicodeDecodeError, yaml.YAMLError:
        return False
    return isinstance(doc, dict) and set(doc) == FRAGMENT_KEYS


def _unreleased_fragments(root: Path) -> list[str]:
    """Every change fragment of fr's shape (`_is_fragment`) on the default ref: one no
    release consumed yet. Raises `MoveError` when the default ref cannot be read (review
    p4-r9): fr cannot tell then that none is pending."""
    from fr.placement.merged import default_ref

    ref, why = default_ref(root)
    if ref is None or _sha(root, ref) is None:
        raise MoveError(
            f"the default branch could not be read ({why or f'{ref} names no commit'}); fr "
            "will not move while it cannot tell whether a change fragment is unreleased"
        )
    found = _files(root, ref, f"{CHANGES_DIR}/")
    return sorted(p for p, (_, data) in found.items() if _is_fragment(p, data))


def blockers(
    root: Path,
    *,
    forge: OpenHeads | None,
    queue: QueueBusy | None,
    emit: Callable[[str], None] = print,
) -> list[str]:
    """Why a move must wait, one line per blocker (R44): a queue entry in flight and a
    close-out under way (*queue*, when given), an open archive, close-out or triage-state PR
    (*forge*, or the forge client when None; skipped, saying so, for an origin that names no
    forge), and each unreleased change fragment on the default branch. A forge that cannot be
    read is a blocker: fr cannot tell that no such PR is open."""
    out = list(queue(Path(root)) if queue is not None else [])
    slug = _origin_slug(Path(root))
    if slug is None:
        emit("open PRs not read: origin is no forge URL, so there is no PR to read")
    else:
        try:
            heads = forge(slug) if forge is not None else _forge_open_heads(Path(root), slug)
        except Exception as e:  # noqa: BLE001 — any failure is "cannot tell", a blocker
            out.append(
                f"the open PRs of {slug} could not be read ({str(e).strip() or type(e).__name__}); "
                "fr will not move while it cannot tell whether an archive, close-out or "
                "triage-state PR is open"
            )
        else:
            out += [
                f"open PR from {head}: an archive, close-out or triage-state PR; merge or close it"
                for head in sorted(heads)
                if head.startswith(BOOKKEEPING_HEADS)
            ]
    try:
        fragments = _unreleased_fragments(Path(root))
    except MoveError as e:
        out.append(str(e))
    else:
        out += [
            f"{rel} is an unreleased change fragment on the default branch; cut the release first"
            for rel in fragments
        ]
    return out


def record_placement(root: Path, placement: str, tracking: str | None = None) -> None:
    """Rewrite the placement a workspace recorded (its `.fr-isolation` marker and its
    isolation state): the one place a live workspace changes placement, used by a run's
    move and by `fr placement migrate-branch` (R28)."""
    from fr.isolation.marker import MARKER
    from fr.isolation.types import load_state, save_state
    from fr.placement.quiet import branch_of

    marker = Path(root) / MARKER
    if marker.is_file():
        data = json.loads(marker.read_text())
        data["placement"] = placement
        if tracking is None:
            data.pop("tracking", None)
        marker.write_text(json.dumps(data, indent=2) + "\n")
    branch = branch_of(Path(root))
    if branch is None:
        return
    state = load_state(Path(root), branch)
    if state is not None:
        save_state(state.model_copy(update={"placement": placement, "tracking": tracking}))
    paths_cache_reset()


def paths_cache_reset() -> None:
    from fr.acceptance.fold import clear_fold_cache
    from fr.placement import stealth

    stealth.reset_caches()
    clear_fold_cache()


# --- copy ---------------------------------------------------------------------------------


def _commit_files(
    root: Path,
    parent: str | None,
    prefix: str,
    files: Mapping[str, tuple[str, bytes]],
    message: str,
    date: str | None,
    extra: Mapping[str, tuple[str, bytes]] | None = None,
) -> str:
    """*parent* with `<prefix>/` holding exactly *files* (keyed below it) and each path of
    *extra* (a path of the branch's tree, such as the top-level README) set to its
    content, as one commit; *parent* itself when it already is (the copy is idempotent by
    content). The ONE tree writer for `features/<id>/`, `epics/` and the README."""
    have = _tree(root, parent, f"{prefix}/") if parent else {}
    fake = Path("/") / prefix
    for rel in files:
        inside(fake, rel)
    extra = dict(extra or {})
    for rel in extra:
        inside(Path("/"), rel)
    want = {f"{prefix}/{rel}": (mode, data) for rel, (mode, data) in files.items()}
    hashed = {p: (mode, _hash(root, data)) for p, (mode, data) in {**want, **extra}.items()}
    current = dict(have)
    for rel in extra:
        current.update({p: v for p, v in (_tree(root, parent, rel) if parent else {}).items()
                        if p == rel})  # fmt: skip
    if current == hashed:
        return parent or ""
    removals = [p for p in have if p not in want]
    return _commit_tree(root, parent, removals, {**want, **extra}, message, date)


def _commit_feature(root: Path, parent: str | None, prefix: str, group: Group, message: str) -> str:
    """*parent* with `<prefix>/` holding exactly *group*'s files, as one commit."""
    return _commit_files(root, parent, prefix, group.files, message, group.date)


def _readme() -> dict[str, tuple[str, bytes]]:
    """The placement branch's README (R15), at the top of the placement's tree."""
    from fr.placement.readme import README_TEXT

    return {paths.README_FILE: ("100644", README_TEXT.encode())}


EPICS_MESSAGE: Final = "chore(fr): move epics"


def _remote_branch(root: Path, branch: str) -> str | None:
    out = _git(root, "ls-remote", "--heads", "origin", f"refs/heads/{branch}").decode().split()
    return out[0] if out else None


def _copy_quiet(ctx: Ctx) -> None:
    from fr.placement import quiet

    root = ctx.root
    remote = _remote_branch(root, "fr")
    if remote is not None:
        _git(root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC)
    local = _sha(root, _FR_REF)
    if local and remote and not _ok(root, "merge-base", "--is-ancestor", remote, local):
        raise MoveError(
            "fr placement move: the local `fr` branch is not a descendant of origin/fr; "
            "rename it (`git branch -m fr fr-old`) and retry"
        )
    parent = local or (_sha(root, paths.MEMORY_REF) if remote else None)
    at = local  # what refs/heads/fr holds now: absent until the first commit creates it
    source = ctx.source
    for g in sorted(ctx.groups(), key=lambda g: (g.date or "", g.fid)):
        message = _fr_message(root, f"chore(fr): move {g.fid} from placement {source}")
        new = _commit_feature(root, parent, tree_of(paths.QUIET).feature(g.fid), g, message)
        if new and new != parent:
            _git(root, "update-ref", _FR_REF, new, at or _ZERO)
            parent = at = new
    epics = ctx.epics()
    if parent is None and not (epics is not None and epics.files):
        raise MoveError("fr placement move: nothing to copy (no fr artifact found)")
    if epics is not None:  # after every feature: the epic root and the README (R11, R15)
        message = _fr_message(root, EPICS_MESSAGE)
        new = _commit_files(root, parent, tree_of(paths.QUIET).epics, epics.files, message, None,
                            _readme())  # fmt: skip
        if new and new != parent:
            _git(root, "update-ref", _FR_REF, new, at or _ZERO)
            parent = at = new
    _push_branch(root, "fr")
    wt = quiet.worktree_path(root)
    if (wt / ".git").exists():
        _git(wt, "read-tree", "-u", "--reset", "HEAD")
    quiet.ensure_worktree(root)
    quiet.fast_forward(root)


@contextmanager
def _dated(date: str | None) -> Iterator[None]:
    keys = ("GIT_COMMITTER_DATE", "GIT_AUTHOR_DATE")
    saved = {k: os.environ.get(k) for k in keys}
    if date:
        for k in keys:
            os.environ[k] = date
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _tracking(ctx: Ctx) -> tuple[Any, Path, str]:
    """(the tracking ref, its synced worktree, this target's directory), checked
    reachable and no more visible than the target before anything is written (R24)."""
    from fr.placement import stealth
    from fr.placement.quiet import fr_worktree_lock

    ref = ctx.tracking
    stealth.check_reachable(ref, ctx.root)
    stealth.check_privacy(ref, stealth.origin_url(ctx.root), target_root=ctx.root)
    wt = stealth.ensure_worktree(ctx.root, ref)
    with fr_worktree_lock(wt):
        stealth.sync(wt, ref)
    return ref, wt, stealth.target_dir(ctx.root)


def _stealth_commit(
    ctx: Ctx,
    ref: Any,
    wt: Path,
    base: str,
    prefix: str,
    files: Mapping[str, tuple[str, bytes]],
    message: str,
    date: str | None,
    extra: Mapping[str, tuple[str, bytes]] | None = None,
) -> None:
    """`_commit_files` for a stealth tracking worktree: `<base>/<prefix>/` holding exactly
    *files*, each path of *extra* (below *base*) set, committed and pushed through the
    stealth push seam (privacy guard, CAS push); nothing when it already holds them."""
    from fr.placement import stealth

    full = f"{base}/{prefix}"
    extra = dict(extra or {})
    have = _tree(wt, "HEAD", f"{full}/")
    want = {f"{full}/{rel}": (mode, _hash(wt, data)) for rel, (mode, data) in files.items()}
    want_extra = {f"{base}/{rel}": (mode, _hash(wt, d)) for rel, (mode, d) in extra.items()}
    have_extra = {p: v for q in want_extra for p, v in _tree(wt, "HEAD", q).items() if p == q}
    if have == want and have_extra == want_extra:
        return
    top = wt / base
    written: list[Path] = []
    entries = [*((f"{prefix}/{rel}", v) for rel, v in files.items()), *extra.items()]
    for rel, (mode, data) in entries:
        path = inside(top, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if mode == "100755":
            path.chmod(0o755)
        written.append(path)
    for stale in (p for p in have if p not in want):
        if not stale.startswith(f"{full}/"):
            continue  # the stale pass is limited to exactly this root
        gone = inside(top, stale.removeprefix(f"{base}/"))
        gone.unlink(missing_ok=True)
        written.append(gone)
    with _dated(date):
        outcome = stealth.commit_and_push(
            ref,
            wt,
            written,
            message,
            stealth.plain_commit,
            target_remote=stealth.origin_url(ctx.root),
            target_root=ctx.root,
        )
    if not (outcome.committed or outcome.unchanged):
        raise MoveError(f"fr placement move: {outcome.reason}")


def _copy_stealth(ctx: Ctx) -> None:
    ref, wt, target = _tracking(ctx)
    for g in sorted(ctx.groups(), key=lambda g: (g.date or "", g.fid)):
        message = _fr_message(ctx.root, f"chore(fr): move {g.fid} from placement {ctx.source}")
        prefix = tree_of(paths.STEALTH).feature(g.fid)
        _stealth_commit(ctx, ref, wt, target, prefix, g.files, message, g.date)
    epics = ctx.epics()
    if epics is not None:  # after every feature: the epic root and the README (R11, R15)
        message = _fr_message(ctx.root, EPICS_MESSAGE)
        epic_dir = tree_of(paths.STEALTH).epics
        _stealth_commit(ctx, ref, wt, target, epic_dir, epics.files, message, None, _readme())
    ctx.emit(f"copied {len(ctx.groups())} feature(s) into {ref.text} ({target}/)")


COPY_BRANCH: Final = "chore/fr-placement-move-to-repo"


def _pr_command(ctx: Ctx, branch: str, title: str, body: str) -> None:
    path = state_path(ctx.root).parent / BODY_NAME
    path.write_text(body)
    ctx.emit(f"open its PR:  git switch {branch} && fr pr create --title {json.dumps(title)} "
             f"--body-file {path}")  # fmt: skip


def _copy_repo(ctx: Ctx) -> None:
    root = ctx.root
    _git(root, "fetch", "--quiet", "--no-tags", "origin")
    flat = ctx.flat()
    tip = _sha(root, ctx.default_ref())
    if tip is None:
        raise MoveError("fr placement move: the default ref names no commit")
    refuse_foreign(flat, "the copy")
    existing = _sha(root, f"refs/heads/{COPY_BRANCH}")
    message = _fr_message(root, "chore(fr): move fr artifacts to the repo placement")
    if existing is None:
        additions = {rel: ("100644", data) for rel, data in flat.items()}
        new = _commit_tree(root, tip, [], additions, message, None)
        _git(root, "update-ref", f"refs/heads/{COPY_BRANCH}", new, _ZERO)
        existing = new
    else:
        got = {p: d for p, (_, d) in _files(root, existing, keep=flat.__contains__).items()}
        if got != flat:
            ours = ctx.state.get("copy_sha")
            if not ours or not _ok(root, "merge-base", "--is-ancestor", ours, existing):
                raise MoveError(
                    f"fr placement move: the branch {COPY_BRANCH} already exists and does not "
                    "hold this copy; delete it and retry"
                )
            # The source moved after this move's own copy (p7-r1): one more commit on the
            # same branch brings it level, dropping what the source no longer holds.
            at_tip = _tree(root, tip)
            stale = [
                p for p in _tree(root, existing) if not foreign(p) and p not in flat
                and p not in at_tip
            ]  # fmt: skip
            changed = {rel: ("100644", d) for rel, d in flat.items() if got.get(rel) != d}
            new = _commit_tree(root, existing, stale, changed, message, None)
            _git(root, "update-ref", f"refs/heads/{COPY_BRANCH}", new, existing)
            existing = new
    _push_branch(root, COPY_BRANCH, ctx)
    ctx.state["copy_sha"] = existing
    ctx.emit(f"opened branch {COPY_BRANCH} (pushed to origin): it adds {len(flat)} fr file(s)")
    _pr_command(
        ctx,
        COPY_BRANCH,
        "chore(placement): bring fr's artifacts back to the repo placement",
        "Moves fr's artifacts back into the repository (`fr placement move --to repo`). "
        "Once this merges, re-run the move to switch the placement.\n",
    )


def _run_group(ctx: Ctx) -> Group:
    """The stealth run's feature root, as the tracking repo holds it."""
    from fr.placement import stealth

    space = stealth.stealth_space(ctx.root)
    layout = layout_of(space)
    froot = layout.emitted("")
    cursor = layout.path("run", ctx.run or "")
    if not cursor.is_file():
        raise MoveError(f"fr placement move: run {ctx.run} is not in this workspace's feature")
    wt = stealth.tracking_root(space)
    rel = froot.resolve().relative_to(wt.resolve()).as_posix()
    got = _files(wt, "HEAD", f"{rel}/")
    ctx.state.setdefault("run_prefix", rel)
    branch = space.feature or ""
    group = Group(
        space.feature or "", branch, {p.removeprefix(f"{rel}/"): v for p, v in got.items()}
    )
    refuse_foreign(group.content(), f"{rel}/ in the tracking repo")
    return group


def _copy_run(ctx: Ctx) -> None:
    root = ctx.root
    group = ctx.groups()[0]
    if ctx.to == paths.QUIET:
        _copy_quiet(ctx)
        return
    content = group.content()
    refuse_foreign(content, f"run {ctx.run}'s feature root")
    written: list[str] = []
    for rel, data in content.items():
        path = inside(root, rel)
        if path.is_file() and path.read_bytes() == data:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(rel)
    if written:
        _git(root, "add", "--", *written)
        _git(root, "commit", "--quiet", "--no-verify", "-m",
             f"chore(fr): move run {ctx.run} out of stealth", "--", *written)  # fmt: skip


# --- verify -------------------------------------------------------------------------------


def _fold_key(eff: Any) -> Any:
    return (
        eff.matrix.model_dump(),
        eff.revisions,
        sorted(eff.contested),
        sorted(r.id for r in eff.retired),
        eff.owners,
    )


def _validation(files: Mapping[str, bytes]) -> Any:
    """`fr validate artifacts`'s report over *files* laid out at their repo paths."""
    from fr.artifacts.validate import validate_repo

    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        for rel, data in files.items():
            (top / rel).parent.mkdir(parents=True, exist_ok=True)
            (top / rel).write_bytes(data)
        report = validate_repo(top)
        prefixes = sorted({str(top), str(top.resolve())}, key=len, reverse=True)

        def norm(text: str) -> str:
            for p in prefixes:
                text = text.replace(p, "<root>")
            return text

        issues = sorted((i.kind, norm(str(i.path)), norm(i.message)) for i in report.issues)
        return report.checked, issues


_SHA_LINE: Final = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def bookkeeping_problems(fid: str, files: Mapping[str, bytes]) -> list[str]:
    """What is wrong with the bookkeeping a feature root *fid* carries (its `OWNER`,
    `BASE`, `HEADS` and `merged.yaml`, keyed relative to the root), as its readers
    (`fr.placement.quiet.owner_of`, `fr.placement.merged`) need it (review p7-r4)."""
    problems: list[str] = []

    def lines(name: str) -> list[str] | None:
        if name not in files:
            return None
        try:
            text = files[name].decode()
        except UnicodeDecodeError:
            problems.append(f"{fid}/{name} is not text")
            return []
        return [line.strip() for line in text.splitlines() if line.strip()]

    owner = lines(paths.FEATURE_OWNER)
    if not owner or len(owner) != 1:
        problems.append(f"{fid}/{paths.FEATURE_OWNER} must hold one branch name")
    else:
        try:
            named = feature_for_branch(owner[0])
        except SettingsError as e:
            problems.append(f"{fid}/{paths.FEATURE_OWNER}: {e}")
        else:
            if named != fid:
                problems.append(
                    f"{fid}/{paths.FEATURE_OWNER} names {owner[0]!r}, whose feature id is {named!r}"
                )
    for name, single in ((paths.FEATURE_BASE, True), (paths.FEATURE_HEADS, False)):
        found = lines(name)
        if found is None:
            continue
        if not found or (single and len(found) != 1):
            problems.append(f"{fid}/{name} must hold {'one commit' if single else 'commits'}")
        problems += [f"{fid}/{name}: {x!r} is not a commit" for x in found
                     if not _SHA_LINE.fullmatch(x)]  # fmt: skip
    if MERGED_FILE in files:
        try:
            doc = yaml.safe_load(files[MERGED_FILE].decode())
        except (yaml.YAMLError, UnicodeDecodeError) as e:
            problems.append(f"{fid}/{MERGED_FILE} does not parse: {e}")
        else:
            entries = doc if isinstance(doc, list) else None
            ok = entries is not None and all(
                isinstance(x, dict)
                and isinstance(x.get("merged"), str)
                and _SHA_LINE.fullmatch(x["merged"].strip())
                and (
                    x.get("head") is None
                    or (isinstance(x["head"], str) and _SHA_LINE.fullmatch(x["head"].strip()))
                )  # fmt: skip
                for x in entries
            )
            if not ok:
                problems.append(f"{fid}/{MERGED_FILE} is not a list of `merged:` records")
    return problems


def _dest_roots(ctx: Ctx) -> dict[str, dict[str, bytes]] | None:
    """The destination's feature roots for this move's features, every file of each
    (bookkeeping included), as the destination holds them; None for a repo destination."""
    root = ctx.root
    fids = {g.fid for g in ctx.groups()}
    if ctx.to == paths.QUIET:
        reader, ref, base = root, paths.MEMORY_REF, ""
    elif ctx.to == paths.STEALTH:
        from fr.placement import stealth

        reader = stealth.worktree_path(root, ctx.tracking)
        ref, base = stealth._remote_ref(ctx.tracking), f"{stealth.target_dir(root)}/"
    else:
        return None
    names = tree_of(ctx.to, base.rstrip("/"))
    prefix = f"{names.features}/"
    out: dict[str, dict[str, bytes]] = {}
    for p, (_, data) in _files(reader, ref, prefix).items():
        fid, _, rel = p.removeprefix(prefix).partition("/")
        if fid in fids:
            out.setdefault(fid, {})[rel] = data
    if ctx.epics() is not None:  # the epic root this move wrote (R11), keyed `EPIC_ROOT`
        prefix = f"{names.epics}/"
        got = _files(reader, ref, prefix)
        out[EPIC_ROOT] = {p.removeprefix(prefix): d for p, (_, d) in got.items()}
    return out


def _dest_files(ctx: Ctx) -> dict[str, bytes]:
    from fr.epic.root import CLOSED_FILE

    roots = _dest_roots(ctx)
    if roots is not None:
        return {
            rel: d
            for key, files in roots.items()
            for rel, d in files.items()
            if rel not in (META if key != EPIC_ROOT else {CLOSED_FILE})
        }
    head = ctx.state.get("copy_sha") or "HEAD"
    return {
        p: d
        for p, (_, d) in _files(ctx.root, head, keep=paths.placement_bound).items()
        if (ctx.run is None or p in ctx.groups()[0].content())
    }


def _space_validation(roots: Mapping[str, Mapping[str, bytes]]) -> tuple[int, list[Any]]:
    """`fr validate artifacts`'s report over a quiet or stealth space laid out as its
    readers see it: every feature root below `features/`, each validated the way
    `fr.artifacts.registry.iter_paths_of` reaches it under that placement (every kind's
    locator below each root), paths reported repo-relative."""
    from fr.artifacts.validate import validate_repo

    checked, issues = 0, []
    with tempfile.TemporaryDirectory() as tmp:
        for fid, files in sorted(roots.items()):
            if MERGED_FILE in files and _closed_out_text(files[MERGED_FILE]):
                continue  # frozen history (R13), as `fr validate artifacts` skips it
            layout = layout_over(Path(tmp), paths.QUIET)
            top = layout.epic_root if fid == EPIC_ROOT else inside(layout.features_dir, fid)
            for rel, data in files.items():
                path = inside(top, rel)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            top.mkdir(parents=True, exist_ok=True)
            report = validate_repo(top)
            checked += report.checked
            prefixes = sorted({str(top), str(top.resolve())}, key=len, reverse=True)

            def norm(text: str, prefixes: list[str] = prefixes) -> str:
                for p in prefixes:
                    text = text.replace(p, "<root>")
                return text

            issues += [(i.kind, norm(str(i.path)), norm(i.message)) for i in report.issues]
    return checked, sorted(issues)


def _validate_destination(ctx: Ctx, source: Mapping[str, bytes]) -> list[str]:
    """Why the destination, AS LAID OUT, fails validation where the source does not
    (review p7-r4): its feature roots with their synthesised bookkeeping under quiet and
    stealth, the copy branch's tree under repo."""
    roots = _dest_roots(ctx)
    if roots is not None:
        # A closed-out root is frozen history (R13): neither side validates it.
        frozen = {g.fid for g in ctx.groups() if g.closed_out()}
        source = {
            rel: d for g in ctx.groups() if g.fid not in frozen for rel, d in g.content().items()
        }
        epics = ctx.epics()
        source.update(epics.content() if epics is not None else {})
    want_checked, want = _validation(source)
    problems: list[str] = []
    if roots is None:
        head = ctx.state.get("copy_sha") or "HEAD"
        laid = {
            p: d
            for p, (_, d) in _files(ctx.root, head, keep=paths.placement_bound).items()
            if ctx.run is None or p in source
        }
        checked, got = _validation(laid)
    else:
        for g in ctx.groups():
            have = roots.get(g.fid, {})
            problems += bookkeeping_problems(g.fid, have)
            for name in sorted(META & (set(have) | set(g.files))):
                if have.get(name) != (g.files[name][1] if name in g.files else None):
                    problems.append(f"{g.fid}/{name} differs from the bookkeeping fr synthesised")
        problems += _epic_root_problems(ctx.epics(), roots.get(EPIC_ROOT, {}))
        checked, got = _space_validation(roots)
    if checked < want_checked:
        problems.append(f"{checked} artifact(s) validated, the source has {want_checked}")
    problems += [f"{kind}: {path}: {message}" for kind, path, message in got
                 if (kind, path, message) not in want]  # fmt: skip
    return problems


def _epic_root_problems(epics: EpicGroup | None, have: Mapping[str, bytes]) -> list[str]:
    """What is wrong with the destination's epic root: a feature's bookkeeping in it, or
    a `closed.yaml` other than the one fr synthesised (R11)."""
    from fr.epic.root import CLOSED_FILE

    if epics is None:
        return []
    epic_dir = tree_of(paths.QUIET).epics
    problems = [f"{epic_dir}/{name} is a feature's bookkeeping" for name in
                sorted(META & set(have))]  # fmt: skip
    want = epics.files[CLOSED_FILE][1] if CLOSED_FILE in epics.files else None
    if have.get(CLOSED_FILE) != want:
        problems.append(f"{epic_dir}/{CLOSED_FILE} differs from the one fr synthesised")
    return problems


def _space_fold(ctx: Ctx, placement: str) -> Any:
    from fr.acceptance.fold import clear_fold_cache, fold, fold_of_space

    clear_fold_cache()
    root = ctx.root
    if placement == paths.REPO:
        sha = ctx.state["source_sha"] if ctx.source == paths.REPO else ctx.state["copy_sha"]
        return fold(root, ref=sha, include_pending=False)
    if placement == paths.QUIET:
        from fr.placement import quiet

        wt = quiet.ensure_worktree(root)
        quiet.fast_forward(root)
        return fold_of_space(root, paths.ArtifactSpace(paths.QUIET, wt, None))
    from fr.placement import stealth

    wt = stealth.worktree_path(root, ctx.tracking)
    space = paths.ArtifactSpace(paths.STEALTH, wt / stealth.target_dir(root), None)
    return fold_of_space(root, space)


def _verify(ctx: Ctx) -> None:
    ctx.check_source("verify")
    source = ctx.flat()
    dest = _dest_files(ctx)
    if dest != source:
        missing = sorted(set(source) - set(dest))
        extra = sorted(set(dest) - set(source))
        changed = sorted(p for p in set(source) & set(dest) if source[p] != dest[p])
        raise MoveError(
            "fr placement move: verify refused: the destination's files differ from the "
            f"source's (missing {missing[:3]}, extra {extra[:3]}, changed {changed[:3]}); "
            "nothing was switched"
        )
    if ctx.run is None and _fold_key(_space_fold(ctx, ctx.source)) != _fold_key(
        _space_fold(ctx, ctx.to)
    ):
        raise MoveError(
            "fr placement move: verify refused: the destination's acceptance fold differs "
            "from the source's (an amendment would apply in another order); nothing was "
            "switched"
        )
    problems = _validate_destination(ctx, source)
    if problems:
        listed = "; ".join(problems[:3]) + (" ..." if len(problems) > 3 else "")
        raise MoveError(
            "fr placement move: verify refused: `fr validate artifacts` fails on the "
            f"destination as laid out where the source passes ({listed}); nothing was "
            "switched"
        )
    ctx.emit(f"verified: {len(source)} file(s), the fold and the validation report agree")


# --- switch -------------------------------------------------------------------------------

_QUIET_LINE: Final = re.compile(r"(?m)^placement: quiet$")


def _switch_text(root: Path, ref: str, rel: str) -> str | None:
    out = _git(root, "show", f"{ref}:{rel}", check=False)
    return out.decode() if out else None


def _settle_switch(
    root: Path, rewrite: Callable[[str | None], str | None], subject: str, to: str
) -> None:
    """Make the switch say what *rewrite* wants, on `fr-config` and in step on `fr` (S1 R5,
    R6), then push both. Idempotent mid-step (review p7-r2): the decision reads the LOCAL
    branches (`fr-config` first, then `fr`, each fast-forwarded to origin first), so a
    switch commit made by a run killed before its push is found and pushed, never
    committed a second time, and a run killed between the two writes finishes the second."""
    from fr.placement import quiet

    for spec in (quiet.CONFIG_FETCH_REFSPEC, quiet.FETCH_REFSPEC):
        _git(root, "fetch", "--quiet", "--no-tags", "origin", spec, check=False)
    quiet.ensure_worktree(root)
    quiet.fast_forward(root)
    quiet.ensure_config_worktree(root)
    current = _switch_text(root, f"refs/heads/{quiet.CONFIG_BRANCH}", paths.SWITCH_SETTINGS)
    if current is None:
        current = _switch_text(root, _FR_REF, paths.LEGACY_SWITCH_SETTINGS)
    text = rewrite(current)
    if text is None:
        text = current
    url = None
    if text is not None:
        url = quiet.write_switch(
            root, text, _fr_message(root, subject), push=lambda r, b: _push_branch(r, b)
        )
    paths_cache_reset()
    if url is not None:
        from fr.config.change import describe

        # spec §B, decision p2-config-changes-by-pr: an existing fr-config changes by review
        raise _PausedError(
            f"paused: {describe(url)} to change the switch on `{quiet.CONFIG_BRANCH}`; merge it, "
            f"then re-run `fr placement move --to {to}` to finish"
        )


def _to_quiet(text: str | None) -> str | None:
    """The switch saying quiet: *text* with its placement line set to quiet and every other
    key kept (review p4-r1), the commented defaults when there is none, or None when *text*
    already says quiet."""
    from fr.settings.render import render_init

    if text is not None and _QUIET_LINE.search(text):
        return None
    return render_init("quiet") if text is None else _with_quiet(text)


_LIVE_PLACEMENT: Final = re.compile(r"(?m)^placement:.*$")
_COMMENTED_PLACEMENT: Final = re.compile(r"(?m)^#placement: repo$")


def _with_quiet(text: str) -> str:
    """*text* naming `placement: quiet` in place of its live (or commented-default) placement
    line, or with the line appended when it names none."""
    for pattern in (_LIVE_PLACEMENT, _COMMENTED_PLACEMENT):
        if pattern.search(text):
            return pattern.sub("placement: quiet", text, count=1)
    return f"{text}{'' if not text or text.endswith(chr(10)) else chr(10)}placement: quiet\n"


def _carried_switch(text: str | None) -> str:
    """The switch the move creates `fr-config` with: the product's `.fr/settings.yaml`
    *text* with placement quiet and every other key kept (R43a, review p4-r1), checked as
    every switch reader checks it. Raises `MoveError` when it is no valid quiet switch."""
    from fr.placement import quiet
    from fr.settings import SettingsError

    switch = _to_quiet(text) or text
    assert switch is not None
    try:
        parsed = quiet.parse_switch_text(switch, source=f"{SETTINGS_REL} (carried)")
    except SettingsError as e:
        parsed, problem = None, str(e)
    else:
        problem = "it names no quiet placement"
    if parsed is not None and parsed[0].forge.report_comment == "on":
        parsed, problem = None, "forge.report_comment: on is refused under quiet (R22)"
    if parsed is None:
        raise MoveError(
            f"fr placement move: refused: the product's {SETTINGS_REL} cannot become the quiet "
            f"switch ({problem}); fix it on the default branch first (nothing was switched)"
        )
    return switch


def _to_repo(text: str | None) -> str | None:
    return _QUIET_LINE.sub("placement: repo", text) if text and _QUIET_LINE.search(text) else None


def live_quiet_features(root: Path) -> list[str]:
    """The quiet features that are not merged: each is a live branch's (review p7-r6)."""
    from fr.placement import quiet
    from fr.placement.merged import merged_features

    wt = quiet.ensure_worktree(root)
    quiet.fast_forward(root)
    return sorted(merged_features(paths.ArtifactSpace(paths.QUIET, wt, None), root).unmerged)


def refuse_live_quiet(root: Path) -> None:
    """A quiet-to-stealth move refuses while any quiet feature is unmerged (review p7-r6):
    once the switch says repo, `fr placement migrate-branch` would carry that live branch's
    artifacts into its product branch, and R24 lets no fr file reach a stealth target."""
    live = live_quiet_features(root)
    if live:
        raise MoveError(
            "fr placement move --to stealth: refused while a quiet feature is not merged "
            f"({', '.join(live)}): a live branch cannot follow the repo into stealth (R24). "
            "Merge or abandon each, then run the move again"
        )


CARRIED: Final = "config_carried"
"""The state key holding the product's `.fr/` files the move carried to `fr-config` (R43a):
what the remove step deletes from the product besides the artifact trees."""


def _config_files(ctx: Ctx) -> dict[str, tuple[str, bytes]]:
    """Every configuration file of the product at the copied commit that quiet keeps on
    `fr-config` (`fr.config.migrate.quiet_carries`), keyed by its repo path `.fr/<name>`."""
    from fr.config.migrate import quiet_carries
    from fr.config.space import SPACE_DIR

    ctx.groups()  # pins `source_sha`
    top = f"{SPACE_DIR}/"
    got = _files(ctx.root, ctx.state["source_sha"], top)
    return {p: v for p, v in got.items() if quiet_carries(p.removeprefix(top))}


SETTINGS_REL: Final = paths.SWITCH_SETTINGS
"""The product's settings file: the move carries it to `fr-config` as the switch (R43a)."""


def _product_settings(ctx: Ctx) -> str | None:
    """The product's `.fr/settings.yaml` at the copied commit, or None when it has none."""
    got = _files(ctx.root, ctx.state["source_sha"], keep=SETTINGS_REL.__eq__)
    if SETTINGS_REL not in got:
        return None
    try:
        return got[SETTINGS_REL][1].decode()
    except UnicodeDecodeError:
        raise MoveError(
            f"fr placement move: refused: {SETTINGS_REL} is not UTF-8 text (nothing was switched)"
        ) from None


KEEP_CONFIG_FLAG: Final = "--keep-config-from-branch"


KEPT_CONFIG: Final = "config_kept"
"""The state key holding the reviewed tip and the foreign files kept at it (l-security-r2)."""


def _foreign_config(ctx: Ctx) -> tuple[str | None, dict[str, str]]:
    """An existing `fr-config`'s tip and the files on it the move does not carry there,
    path -> `<mode> <blob>` (l-security-r2); `(None, {})` when the branch does not exist.
    The move compares only what it carries, so these would stay on the branch unreviewed,
    and protecting the branch afterwards would make them trusted configuration. The
    branch's `.fr/settings.yaml` counts as carried only when the move writes the switch
    and the branch's copy says the same, its placement aside."""
    from fr.config.migrate import QuietWriter
    from fr.config.space import _commit

    writer = QuietWriter(ctx.root)
    writer.fetch()
    tip = _commit(ctx.root, paths.SWITCH_REF) if writer.exists() else None
    if tip is None:
        return None, {}
    carried = set(_config_files(ctx))
    product_settings = _product_settings(ctx)
    if product_settings is not None:
        branch = writer.tip(SETTINGS_REL)
        if branch is not None and (_to_quiet(branch) or branch) == _carried_switch(
            product_settings
        ):
            carried.add(SETTINGS_REL)
    tree = _tree(ctx.root, tip)
    return tip, {p: f"{mode} {blob}" for p, (mode, blob) in tree.items() if p not in carried}


def _check_foreign_config(ctx: Ctx) -> None:
    """Refuse, naming each file, while an existing `fr-config` holds files the move does not
    carry, unless the operator reviewed them: `--keep-config-from-branch <sha>` names the tip
    reviewed, and the files at it are recorded. A later check (the carry step, a resumed
    move) accepts only the same files with the same bytes; anything else refuses, naming
    the reviewed tip and the current one (l-security-r2)."""
    tip, foreign = _foreign_config(ctx)
    if not foreign:
        return
    listed = "\n  ".join(sorted(foreign))
    recorded = ctx.state.get(KEPT_CONFIG)
    if isinstance(recorded, dict) and recorded.get("files") == foreign:
        ctx.emit(
            f"kept on fr-config, reviewed by the operator at {recorded.get('tip')}:\n  {listed}"
        )
        return
    if ctx.keep_config != tip:
        reviewed = ctx.keep_config or (recorded.get("tip") if isinstance(recorded, dict) else None)
        if reviewed is None:
            raise MoveError(
                "fr placement move: refused: fr-config already exists and holds files the "
                "product does not. The move would keep them unreviewed, and protecting "
                "fr-config would then trust them. Review each one on origin/fr-config at "
                f"{tip}, then delete it there or re-run with {KEEP_CONFIG_FLAG} {tip} to keep "
                f"it. Nothing was switched:\n  {listed}"
            )
        raise MoveError(
            f"fr placement move: refused: you reviewed fr-config at {reviewed}, and it is now "
            f"at {tip} with other files beyond the product's. Review them again, then re-run "
            f"with {KEEP_CONFIG_FLAG} {tip}. Nothing was switched:\n  {listed}"
        )
    ctx.state[KEPT_CONFIG] = {"tip": tip, "files": foreign}
    ctx.emit(f"kept on fr-config, reviewed by the operator at {tip}:\n  {listed}")


def _carry_config(ctx: Ctx) -> None:
    """Create `fr-config` holding the switch and every configuration file in one orphan
    commit (spec 2026-12-09-quiet-cutover R43a): no pull request, since the branch has no
    rule yet. When it exists, a file it lacks or holds with other bytes goes through a
    change PR (R21) and the move pauses before the switch. Records what it carried."""
    from fr.config import migrate
    from fr.config.space import SPACE_DIR, quiet_config_space

    root = ctx.root
    found = _config_files(ctx)
    top = f"{SPACE_DIR}/"
    texts: dict[str, str] = {}
    for rel, (_, data) in found.items():
        try:
            texts[rel.removeprefix(top)] = data.decode()
        except UnicodeDecodeError:
            raise MoveError(
                f"fr placement move: refused: {rel} is not UTF-8 text, and fr carries "
                "configuration to `fr-config` as text (nothing was switched)"
            ) from None
    executable = {rel.removeprefix(top) for rel, (mode, _) in found.items() if mode == "100755"}
    writer = migrate.QuietWriter(root)
    product_settings = _product_settings(ctx)
    switch = _carried_switch(product_settings)
    created = migrate.create_quiet_space(
        writer,
        quiet_config_space(root),
        switch,
        texts,
        message=_fr_message(root, f"chore(fr): create {top} ({len(texts) + 1} files)"),
        executable=executable,
    )
    ctx.state[CARRIED] = sorted({*found, *([SETTINGS_REL] if product_settings else [])})
    if created:
        ctx.emit(f"created fr-config: the switch and {len(texts)} configuration file(s)")
        return
    _check_foreign_config(ctx)  # again: the branch may have moved since the move started
    urls: list[Opened] = []
    tip = writer.tip(SETTINGS_REL)
    # A switch that differs only in its placement is the switch step's to change.
    if product_settings is not None and (None if tip is None else _to_quiet(tip) or tip) != switch:
        message = _fr_message(root, f"chore(fr): carry {SETTINGS_REL} to fr-config")
        urls.append(writer.propose(SETTINGS_REL, switch, message))
    for name, text in sorted(texts.items()):
        rel = f"{top}{name}"
        if writer.tip(rel) != text:
            message = _fr_message(root, f"chore(fr): carry {rel} to fr-config")
            urls.append(writer.propose(rel, text, message, executable=name in executable))
    if urls:
        from fr.config.change import describe

        raise _PausedError(
            f"paused: {', '.join(describe(u) for u in urls)} to change `fr-config`; merge "
            f"{'it' if len(urls) == 1 else 'them'}, then re-run `fr placement move --to "
            f"{ctx.to}` to finish"
        )


def _switch(ctx: Ctx) -> None:
    root = ctx.root
    if ctx.run is not None:
        tracking = None
        record_placement(root, ctx.to, tracking)
        ctx.emit(f"this workspace's run {ctx.run} is now under placement {ctx.to}")
        return
    ctx.check_source("switch")
    if ctx.to == paths.QUIET:
        if ctx.source == paths.REPO:
            _carry_config(ctx)
        _settle_switch(
            root, _to_quiet, "chore(fr): switch this repo to the quiet placement", ctx.to
        )
        ctx.emit("switched: origin/fr says placement: quiet")
        return
    if ctx.to == paths.REPO:
        _git(root, "fetch", "--quiet", "--no-tags", "origin")
        flat = ctx.flat()
        landed = {
            p: d for p, (_, d) in _files(root, ctx.default_ref(), keep=flat.__contains__).items()
        }
        if landed != flat:
            raise _PausedError(
                f"paused: {COPY_BRANCH} has not landed on the default branch yet; merge its PR, "
                "then re-run `fr placement move --to repo` to switch"
            )
    if ctx.source == paths.QUIET:
        if ctx.to == paths.STEALTH:
            refuse_live_quiet(root)
        _settle_switch(
            root, _to_repo, "chore(fr): switch this repo back to the repo placement", ctx.to
        )
        ctx.emit("switched: origin/fr says placement: repo (a new commit; nothing forced)")
    if ctx.to == paths.STEALTH:
        ctx.emit(
            f"stealth is chosen per run (R24): start each run with "
            f"`fr isolation up --stealth {ctx.tracking.text} --branch <branch>`"
        )


# --- remove -------------------------------------------------------------------------------


def _remove(ctx: Ctx) -> None:
    root = ctx.root
    if ctx.run is not None:
        _remove_run(ctx)
        return
    if ctx.source == paths.QUIET:
        ctx.emit(
            "nothing removed: origin/fr is append-only (R23), and git history still holds "
            "the moved files there"
        )
        return
    ctx.flat()  # refuses two features writing one path differently, as the copy did
    epics = ctx.epics()
    gone = sorted(
        {p for g in ctx.groups() for p in g.source_paths()}
        | set(epics.source_paths() if epics is not None else [])
        | set(ctx.state.get(CARRIED, []))
    )
    branch = f"chore/fr-placement-move-to-{ctx.to}"
    ref = ctx.default_ref()
    tip = _sha(root, ref)
    if tip is None:
        raise MoveError("fr placement move: the default ref names no commit")
    existing = _sha(root, f"refs/heads/{branch}")
    if existing is None:
        at_tip = _tree(root, tip)
        present = [p for p in gone if p in at_tip]
        subject = f"chore(placement): remove fr's artifacts (moved to placement {ctx.to})"
        new = _commit_tree(root, tip, present, {}, subject, None)
        _git(root, "update-ref", f"refs/heads/{branch}", new, _ZERO)
        existing = new
    elif set(gone) & set(_tree(root, existing)):
        raise MoveError(
            f"fr placement move: the branch {branch} already exists and still holds fr files; "
            "delete it and retry"
        )
    _push_branch(root, branch, ctx)
    default = ref.rsplit("/", 1)[-1]
    ctx.emit(
        f"opened branch {branch} (pushed to origin): it deletes {len(gone)} fr file(s) from "
        f"{default}. Nothing was pushed to {default}, and no PR was opened."
    )
    ctx.emit(
        "git history still holds the removed files: they stay readable in every earlier "
        f"commit of {default}"
    )
    _pr_command(
        ctx,
        branch,
        f"chore(placement): remove fr's artifacts (moved to placement {ctx.to})",
        f"Removes fr's artifacts from the default branch: they now live under placement "
        f"{ctx.to} (`fr placement move`). Git history still holds them.\n",
    )


def _remove_run(ctx: Ctx) -> None:
    from fr.placement import stealth

    ref = stealth.parse_ref(ctx.state["tracking"])
    wt = stealth.worktree_path(ctx.root, ref)
    prefix = ctx.state.get("run_prefix")
    if not prefix:
        return
    present = list(_tree(wt, "HEAD", f"{prefix}/"))
    if not present:
        return
    files = [inside(wt, p) for p in present if p.startswith(f"{prefix}/")]
    for f in files:
        f.unlink(missing_ok=True)
    outcome = stealth.commit_and_push(
        ref,
        wt,
        files,
        _fr_message(ctx.root, f"chore(fr): run {ctx.run} moved out of stealth"),
        stealth.plain_commit,
        target_remote=stealth.origin_url(ctx.root),
        target_root=ctx.root,
    )
    if not (outcome.committed or outcome.unchanged):
        raise MoveError(f"fr placement move: {outcome.reason}")
    ctx.emit(f"removed {prefix}/ from {ref.text}; its history still holds the run")


# --- the steps, as data ---------------------------------------------------------------------


def _copy(ctx: Ctx) -> None:
    if ctx.run is None:
        # Every refusal of the source (two files on one live path, a feature's or the epic
        # root's) fires before anything is written (R12, review p2-r3).
        ctx.groups()
        ctx.epics()
    if ctx.run is not None:
        _copy_run(ctx)
    elif ctx.to == paths.QUIET:
        _copy_quiet(ctx)
    elif ctx.to == paths.STEALTH:
        _copy_stealth(ctx)
    else:
        _copy_repo(ctx)
    if ctx.run is None:
        ctx.state["source_print"] = ctx.copied_print()  # what verify and switch compare
    if ctx.run is None and ctx.source == paths.REPO:
        for name in carrying_branches(ctx.root, ctx.default_ref()):
            ctx.emit(
                f"carry {name}: it changes fr artifacts; run `fr placement migrate-branch` in "
                "its workspace once the move is done (R28)"
            )


def carrying_branches(root: Path, ref: str) -> list[str]:
    """Every branch of origin (as last fetched) whose diff against the default ref *ref*
    adds or changes a path below an artifact tree, under either root name (spec
    2026-12-09-quiet-cutover R46): the branches `fr placement migrate-branch` must carry.
    fr's own branches (`fr`, `fr-config`, its change and move branches) are not listed."""
    default = ref.rsplit("/", 1)[-1]
    own = {"HEAD", default, *_QUIET_BRANCHES, COPY_BRANCH}
    found: list[str] = []
    listed = _git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/origin/")
    for full in sorted(listed.decode().split()):
        name = full.removeprefix("refs/remotes/origin/")
        if name in own or name.startswith(
            ("fr-config-change/", "fr-config-proposal/", "chore/fr-placement-move-")
        ):
            continue
        out = _git(root, "diff", "--name-only", "--no-renames", "--diff-filter=d",
                   f"{ref}...{full}", check=False)  # fmt: skip
        if any(paths.placement_bound(n) for n in out.decode().splitlines()):
            found.append(name)
    return found


STEP_FUNCS: dict[str, Callable[[Ctx], None]] = {
    "copy": _copy,
    "verify": _verify,
    "switch": _switch,
    "remove": _remove,
}


def _current(root: Path) -> str:
    from fr.artifacts.paths import _marker_placement
    from fr.placement.quiet import read_switch

    if _marker_placement(root) == paths.STEALTH:
        return paths.STEALTH
    return paths.QUIET if read_switch(root) is not None else paths.REPO


def _refuse_foreign_fr_branch(root: Path) -> None:
    """Review pr1431-r8: a move to quiet adopts an existing `origin/fr` as the parent of
    its commits, so one that is not fr's own (`quiet.fr_branch_problem`: by its tree and its
    history, not by a root `settings.yaml`) refuses, naming why."""
    from fr.placement import quiet

    remote = _remote_branch(root, "fr")
    if remote is None:
        return
    _git(root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC)
    quiet._CACHE.clear()
    if (problem := quiet.fr_branch_problem(root)) is not None:
        raise MoveError(
            f"fr placement move --to quiet: origin/fr ({remote[:12]}) exists and is not an fr "
            f"switch branch ({problem}), and quiet keeps its artifacts on a branch named "
            "`fr`. Rename or remove that branch on origin first; nothing was written"
        )


def _start(
    root: Path, to: str, tracking: str | None, run: str | None, emit: Callable[[str], None]
) -> Ctx | None:
    """A fresh move's context, or None when there is nothing to move."""
    from fr.placement import stealth

    current = _current(root)
    if run is not None:
        if current != paths.STEALTH:
            raise MoveError(
                "fr placement move --run: run it in the stealth workspace whose run it moves"
            )
        if to not in (paths.REPO, paths.QUIET):
            raise MoveError(
                "fr placement move --run moves a stealth run to repo or quiet (moving a run "
                "between tracking repos is a non-goal)"
            )
        from fr.placement.quiet import read_switch

        repo_now = paths.QUIET if read_switch(root) is not None else paths.REPO
        if repo_now != to:
            raise MoveError(
                f"fr placement move --run: this repo's placement is {repo_now}, so its run "
                f"moves to {repo_now}, not {to}"
            )
        found = stealth.marker_tracking(root)
        assert found is not None
        state: dict[str, Any] = {
            "to": to,
            "from": paths.STEALTH,
            "run": run,
            "tracking": found[0].text,
            "done": [],
            "started": datetime.now(UTC).isoformat(),
        }
        return Ctx(root, to, paths.STEALTH, state, emit, found[0], run)
    if current == paths.STEALTH:
        raise MoveError(
            "fr placement move: this is a stealth workspace; move its run with --run <id>"
        )
    if current == to:
        emit(f"already at placement {to}: nothing to move")
        return None
    if to == paths.STEALTH and not tracking:
        raise MoveError("fr placement move --to stealth needs --tracking <repo>@<branch>")
    if to != paths.STEALTH and tracking:
        raise MoveError("--tracking names the stealth tracking repo; it goes with --to stealth")
    ref = stealth.parse_ref(tracking) if tracking else None
    if to == paths.STEALTH and current == paths.QUIET:
        refuse_live_quiet(root)  # before any state is written: nothing is in progress
    if to == paths.QUIET and current == paths.REPO:
        from fr.placement.quiet import _has_origin

        if not _has_origin(root):
            raise MoveError("fr placement move --to quiet: this repository has no `origin`")
        _refuse_foreign_fr_branch(root)
    state = {
        "to": to,
        "from": current,
        "run": None,
        "tracking": tracking,
        "done": [],
        "started": datetime.now(UTC).isoformat(),
    }
    return Ctx(root, to, current, state, emit, ref, None)


def _steps(ctx: Ctx) -> str:
    """Run every step not yet done, in order; `done` or `paused`."""
    for step in STEPS:
        if step in ctx.state["done"]:
            continue
        try:
            STEP_FUNCS[step](ctx)
        except _PausedError as e:
            ctx.save()
            ctx.emit(str(e))
            return "paused"
        except _SourceMovedError:
            raise
        except BaseException:
            if not ctx.state["done"]:
                # Nothing verified yet: a re-run reads the default ref afresh, so a fixed
                # source (a crafted cursor removed) is what it copies.
                ctx.state.pop("source_sha", None)
                ctx.state.pop("source_print", None)
            ctx.save()
            raise
        ctx.state["done"].append(step)
        ctx.save()
    return "done"


def move(
    root: Path,
    to: str,
    *,
    tracking: str | None = None,
    run: str | None = None,
    emit: Callable[[str], None] = print,
    forge: OpenHeads | None = None,
    queue: QueueBusy | None = None,
    keep_config_from_branch: str | None = None,
) -> str:
    """Move the repo (or, with *run*, one stealth run) to placement *to*. Returns `done`,
    `paused` (the copy into `repo` waits for its PR) or `noop`. A repo-wide move first
    refuses while work is in flight (`blockers`: *forge* and *queue* are its ports), and a
    move from `repo` to quiet while an existing `fr-config` holds files the product does not,
    unless *keep_config_from_branch* names the `fr-config` tip the operator reviewed
    (l-security-r2)."""
    from fr.placement import stealth

    root = Path(root)
    if to not in TARGETS:
        raise MoveError(f"fr placement move: --to is one of {', '.join(TARGETS)}, not {to!r}")
    dirty = dirty_workspaces(root)
    if dirty:
        raise MoveError(
            "fr placement move: refused while a workspace has uncommitted work (R27); commit "
            "or discard it first:\n  " + "\n  ".join(dirty)
        )
    if run is None:
        busy = blockers(root, forge=forge, queue=queue, emit=emit)
        if busy:
            raise MoveError(
                "fr placement move: refused while work is in flight (R44); nothing was "
                "written:\n  " + "\n  ".join(busy)
            )
    path = state_path(root)
    if path.is_file():
        state = json.loads(path.read_text())
        asked = (to, tracking if run is None else state.get("tracking"), run)
        if (state.get("to"), state.get("tracking"), state.get("run")) != asked:
            raise MoveError(
                f"fr placement move: a move to {state.get('to')} is in progress ({path}, steps "
                f"done: {', '.join(state.get('done', [])) or 'none'}); re-run "
                f"`fr placement move --to {state.get('to')}` to finish it"
            )
        ref = stealth.parse_ref(state["tracking"]) if state.get("tracking") else None
        ctx = Ctx(root, to, state["from"], state, emit, ref, run)
        ctx.keep_config = keep_config_from_branch
        ctx.gate = _move_gate(ctx)  # the settings, read once when the move starts (R3)
        emit(f"resuming the move to {to} (done: {', '.join(state['done']) or 'nothing'})")
    else:
        fresh = _start(root, to, tracking, run, emit)
        if fresh is None:
            return "noop"
        ctx = fresh
        ctx.keep_config = keep_config_from_branch
        ctx.gate = _move_gate(ctx)
        if ctx.to == paths.QUIET and ctx.source == paths.REPO and ctx.run is None:
            _check_foreign_config(ctx)  # before any state is recorded: nothing to undo
        if ctx.source == paths.QUIET and ctx.run is None:
            ctx.groups()  # a ledger on fr refuses here, before any state is recorded
        ctx.save()
    for attempt in range(MAX_RECOPIES + 1):
        try:
            outcome = _steps(ctx)
        except _SourceMovedError as e:
            # Never switch on a stale copy (review p7-r1): forget the copy's source and
            # copy again. Every copy is idempotent by content, so what already landed in
            # the destination is kept and only what the source gained is added.
            ctx.state["done"] = []
            ctx.state.pop("source_sha", None)
            ctx.state.pop("source_print", None)
            ctx._groups = None
            ctx.save()
            if attempt == MAX_RECOPIES:
                raise MoveError(
                    f"fr placement move: {e}, {MAX_RECOPIES + 1} times in a row; nothing was "
                    f"switched. Re-run `fr placement move --to {to}` once the source is quiet"
                ) from None
            emit(str(e))
            continue
        if outcome != "done":
            return outcome
        break
    path.unlink(missing_ok=True)
    emit(f"moved to placement {to}")
    return "done"
