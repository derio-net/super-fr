"""The configuration space resolver (spec 2026-11-19-event-driven-a-la-carte S1, #1653, §A).

Repo configuration lives in one `.fr/` directory at the root of the run's
**configuration space** (R1). This module is the one place that decides where that is
(R2); every reader of repo configuration asks it, and the tripwire
`tests/unit/test_tripwire_config_space.py` refuses a `.fr` path built anywhere else.

| Placement | `dir` (working-tree reads) | `default_ref` (reads at a commit) |
|---|---|---|
| `repo` | `<product checkout>/.fr` | `origin/<default>` |
| `quiet` | `~/.cache/fr/worktrees/<main checkout>/fr-config/.fr` | `origin/fr-config` |
| `stealth` | `<config clone>/<target-dir>/.fr` | `origin/<branch>-config` in that clone |

The stealth configuration clone is `~/.cache/fr/worktrees/<repo>/stealth--<slug>-config`,
beside the tracking clone. Both paths are computed here and nowhere else. fr's memory does
not move (`fr.artifacts.paths.space_for` still answers it).

Four reads: `text(rel)` for one file as this checkout has it (the fetched branch when the
configuration checkout is missing), `ConfigSpace.dir` for working-tree
readers, `at_default(rel)` for readers at the default branch, and `at_pair(rel, base, head)`
for readers that compare a branch with its base. Under `quiet` and `stealth` a feature
branch cannot change configuration, so `at_pair` reads the configuration branch's tip for
both sides (R3).

Under `quiet` and `stealth` the product checkout's own `.fr/` is ignored, except
`isolation-allow` (R8), and the first resolution in a process for that checkout prints
one stderr line naming the ignored files (R4).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

    from fr.config.change import Opened
    from fr.settings import SettingsError

_REPO: Final = "repo"
_QUIET: Final = "quiet"
_STEALTH: Final = "stealth"
"""The placements (`fr.artifacts.paths.REPO`, `QUIET`, `STEALTH`), named here so that
importing this module pulls in nothing: settings and lens parsing import it."""

SPACE_DIR: Final = ".fr"
"""The configuration directory's name at the root of every configuration space."""
CONFIG_BRANCH: Final = "fr-config"
"""Under quiet, the configuration branch (and its worktree's name)."""
CONFIG_SUFFIX: Final = "-config"
"""Under stealth, the configuration branch is the tracking `<branch>` plus this suffix, and
the configuration clone is the tracking clone's name plus it."""
EVERY_BRANCH: Final = (
    "git config --replace-all remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*'"
)
"""Makes a clone fetch every branch. `git remote set-branches` cannot: it changes nothing where
no refspec is set (a worktree of a `git clone --bare`)."""
ALLOWLIST: Final = "isolation-allow"
"""The base-clone edit allowlist: read in the product checkout under every placement (R8)."""

SPACE_FILES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "settings": "settings.yaml",
        "ci": "ci.yaml",
        "docs": "docs.yaml",
        "lenses": "lenses.yaml",
        "triage": "triage.yaml",
        "ops": "ops.yaml",
        "debt": "debt.yaml",
        "candidate-install": "candidate-install",
        "stations": "stations.yaml",
    }
)
"""key -> file name below `.fr/`: the configuration files readers name by key."""

DISPATCH_PINS: Final = "dispatch-pins"
"""Under quiet, the directory below `.fr/` on `fr-config` holding one dispatch pin per
plan (spec 2026-12-quiet-cleanup-and-default R42, D28): the reviewed authority that lets a
runner take the plan's phases with exactly the bytes it names."""

_PIN_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def dispatch_pin(feature: str, plan: str) -> str:
    """The configuration file holding the dispatch pin of *plan* of *feature*, as a name
    `rel` and `ConfigSpace.tree_path` take: `dispatch-pins/<feature>--<plan>.yaml`. An id
    that is no plain file name component refuses (`ValueError`)."""
    for part in (feature, plan):
        if not _PIN_NAME.fullmatch(part) or ".." in part:
            raise ValueError(f"{part!r} cannot name a dispatch pin")
    return f"{DISPATCH_PINS}/{feature}--{plan}.yaml"


PRODUCT_TRIAGE_STATE: Final = f"{SPACE_DIR}/triage-state"
"""Triage's working state below a product clone (`fr.triage.model.state_dir`). It is state,
not configuration, and S1's triage phase moves it to the host cache (R17); until then the
path is named here so no other module builds a `.fr` path."""


def rel(name: str) -> str:
    """The configuration file *name* (`ci.yaml`, or a key of `SPACE_FILES`) as a path
    relative to its space's root: `.fr/ci.yaml`."""
    below = _below(name)
    return f"{SPACE_DIR}/{below}" if below else SPACE_DIR


def in_space(path: str) -> bool:
    """Whether the repo-relative *path* names a configuration file (`.fr/<file>`)."""
    return path.removeprefix("./").startswith(f"{SPACE_DIR}/")


FR_SEGMENT: Final = re.compile(rf"(^|[^a-z0-9_.-]){re.escape(SPACE_DIR)}(?=/|\s|[;&|<>(){{}},:]|$)")
"""A `.fr` path segment in a string already folded by `_fold` (lower case, no quotes or
backslashes): `.fr` ending in `/`, whitespace, a shell operator, `:`, `,`, `{`, `}` or the end,
after the start or a character a name cannot hold. `sh .fr/x`, `cd .fr && x`, `a;.fr/x`,
`--opt=.fr/x` and `<.fr/x`
match; `my.fr/x` and `.fr-isolation` do not. The one pattern the walk argv guard and the
`kind: cli` step guard share (spec 2026-11-28-s1-followups R11, R12)."""


def _fold(text: str) -> str:
    """*text* as a shell reads a path out of it: quotes and backslashes dropped, case folded
    (macOS volumes ignore case), so `".fr"/x`, `'.fr'/x`, `.\\fr/x` and `.FR/x` all say `.fr/x`."""
    return re.sub(r"['\"\\]", "", text).lower()


def holds_segment(text: str) -> bool:
    """Whether *text* holds a `.fr` path segment (`FR_SEGMENT`, after `_fold`)."""
    return FR_SEGMENT.search(_fold(text)) is not None


_WORD_STOPS: Final = ";&|<>(){},"


def segment_excerpt(text: str) -> str | None:
    """The part of *text*, as it was written, around the first `.fr` segment (`FR_SEGMENT`):
    from the start of the word that holds it to the end of that word, or the original
    spelling of what `_fold` read as `.fr/x` (`'.FR'/x`)."""
    keep = [i for i, ch in enumerate(text) if ch not in "'\"\\"]
    folded = "".join(text[i].lower() for i in keep)
    match = FR_SEGMENT.search(folded)
    if match is None or not keep:
        return None
    start = keep[match.end(1)]
    stop = keep[min(match.end() - 1, len(keep) - 1)] + 1
    while start > 0 and not text[start - 1].isspace() and text[start - 1] not in _WORD_STOPS:
        start -= 1
    while stop < len(text) and not text[stop].isspace() and text[stop] not in _WORD_STOPS:
        stop += 1
    return text[start:stop]


def cli_step_refusal(root: Path, step_id: str, command: str) -> str | None:
    """Why a `kind: cli` step's rendered *command* may not run, else None (spec
    2026-11-28-s1-followups R12): under quiet and stealth a shell command holding a `.fr/`
    path segment cannot be pointed at the reviewed tip, so it is refused before it runs.
    Under `repo` nothing is refused."""
    if not holds_segment(command) or config_space(root).placement == _REPO:
        return None
    excerpt = segment_excerpt(command) or f"{SPACE_DIR}/"
    return (
        f"{step_id}: the command holds `{excerpt}` (a `{SPACE_DIR}/` path), and a shell "
        "command cannot be "
        "pointed at the reviewed tip of the configuration branch, so fr will not run it "
        "under quiet or stealth; call a program that fr runs from the tip (a walk argv "
        "element) or move the file out of the configuration space"
    )


def config_relpath(element: str, root: Path) -> str | None:
    """*element* as a configuration-space path (`.fr/<file>`, or `.fr` for the directory
    itself), when it resolves into the configuration space: judged by where it resolves
    against *root* (symlinks followed, `..` folded), its first component's case folded, so
    `link/x` (link -> `.fr`), `a/../.fr/x`, `.FR/x` and an absolute path under *root* all
    count. None for any other element (including one that only holds a `.fr/` segment,
    `--opt=.fr/x`). The first component's case is always folded, on a case-sensitive
    filesystem too: that only ever sends more elements to the reviewed tip."""
    if not element:
        return None
    base = Path(root).resolve()
    path = Path(element)
    try:
        resolved = (path if path.is_absolute() else base / path).resolve(strict=False)
    except OSError, RuntimeError:
        return None
    # Where the configuration lives: the product's `.fr` under repo, and under quiet and
    # stealth also the configuration checkout's own (a link from the product into it reads
    # the unreviewed checkout, not the tip).
    for anchor in (base, config_space(root).dir.resolve().parent):
        try:
            parts = resolved.relative_to(anchor).parts
        except ValueError:
            continue
        if parts and parts[0].lower() == SPACE_DIR:
            return "/".join((SPACE_DIR, *parts[1:]))
    return None


def _below(name: str) -> str:
    """*name* (`ci.yaml`, a `SPACE_FILES` key, or `.fr/ci.yaml`) relative to `.fr/`."""
    name = name.removeprefix("./")
    if name == SPACE_DIR:
        return ""
    name = name.removeprefix(f"{SPACE_DIR}/")
    return SPACE_FILES.get(name, name)


SETTINGS_FILE: Final = "settings.yaml"


def _without_placement(text: str) -> str:
    """*text*, a `settings.yaml`, with its `placement` switch dropped: the copy of a space
    sits where `repo` keeps it, and `repo` refuses a file that says it is quiet."""
    import yaml

    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    if not isinstance(doc, dict) or "placement" not in doc:
        return text
    doc.pop("placement")
    return yaml.safe_dump(doc, sort_keys=False)


@dataclass(frozen=True)
class ConfigSpace:
    """Where one checkout's repo configuration lives (R1).

    `placement` is `repo`, `quiet` or `stealth`; `dir` is the `.fr/` directory working-tree
    readers read; `checkout` is the git checkout holding it (the product checkout, the
    `fr-config` worktree, or the stealth configuration clone); `product` is the product
    checkout the space was resolved for. `ref` is the configuration branch's
    remote-tracking name (None under `repo`, where the default branch is read live);
    `prefix` is `.fr`'s path inside the checkout's tree (`<target-dir>/.fr` under stealth)."""

    placement: str
    dir: Path
    checkout: Path
    product: Path
    ref: str | None = None
    prefix: str = SPACE_DIR
    tracking: str | None = None
    """Under stealth, the tracking ref (`<repo>@<branch>`) whose `<branch>-config` holds
    the space; None otherwise."""

    @property
    def default_ref(self) -> str | None:
        """The ref reads at a commit use: `origin/<default>` under `repo` (None when the
        repo has no default branch fr can name), the configuration branch otherwise."""
        if self.ref is not None:
            return self.ref
        qualified = _default_qualified(self.product)
        if qualified is None:
            return None
        return qualified.removeprefix("refs/remotes/").removeprefix("refs/heads/")

    @property
    def checked_out(self) -> bool:
        """Whether `dir` can be read at all: under `quiet` and `stealth` a fresh clone and CI
        have no configuration checkout, and a file missing there says nothing."""
        return self.ref is None or (self.checkout / ".git").exists()

    def file(self, name: str) -> Path:
        """The working-tree path of configuration file *name* (`ci.yaml`, a `SPACE_FILES`
        key, or `.fr/ci.yaml`)."""
        below = _below(name)
        return self.dir / below if below else self.dir

    def tree_path(self, name: str) -> str:
        """*name*'s path inside its checkout's tree: `.fr/<file>`, or under stealth
        `<target-dir>/.fr/<file>`."""
        below = _below(name)
        return f"{self.prefix}/{below}" if below else self.prefix

    def text(self, name: str) -> str | None:
        """*name* as this checkout has it: the working tree's file, or, under `quiet` and
        `stealth` with no configuration checkout (a fresh clone, CI), the fetched branch's
        (gh#1974, gh#2010). None: the configuration has no such file. Raises `SettingsError`
        when that cannot be told or the file cannot be read."""
        from fr.settings import SettingsError

        try:
            if not self.checked_out:
                return self.at_default(name)
            return self.file(name).read_text(encoding="utf-8")
        except FileNotFoundError, NotADirectoryError:
            if self.ref is None:
                self.require_whole_clone(name)
            return None
        except (OSError, UnicodeDecodeError) as exc:
            raise SettingsError(f"{rel(_below(name))} is unusable: {exc}") from exc

    def require_whole_clone(self, name: str, *, guarded: bool = False) -> None:
        """Refuse to answer for *name* under `repo` from a clone that may lack the
        configuration branch, for a quiet repo without `origin/fr-config` looks like a `repo`
        one: a shallow clone, and one whose fetches leave that branch out (`git clone
        --single-branch`, which `git fetch --unshallow` does not widen). With no `origin` there
        is no such branch. A one-branch `git fetch origin <branch>` under a refspec that names
        every branch cannot be told from a `repo` clone, and reads as absent.

        *guarded*: the file selects access, so a clone whose remotes are all called something
        else refuses too. fr reads the quiet switch from `origin` alone, so it would take a
        quiet repo cloned with `git clone -o upstream` for a `repo` one."""
        from fr.git import GitUnavailableError, git_answer
        from fr.settings import SettingsError

        what = rel(_below(name))
        root = Path(self.product).absolute()
        if not any((top / ".git").exists() for top in (root, *root.parents)):
            return  # no repository, so no branch to miss
        try:
            shallow = git_answer(root, "rev-parse", "--is-shallow-repository")
            remote = git_answer(root, "config", "--get-regexp", r"^remote\..*\.(url|fetch)$")
        except GitUnavailableError as exc:
            raise SettingsError(str(exc)) from exc
        for done in (shallow, remote):
            if done.returncode != 0 and not (done is remote and done.returncode == 1):
                raise SettingsError(
                    f"git cannot say whether this clone may lack {what}: {done.stderr.strip()}"
                )
        lines = [line.partition(" ") for line in remote.stdout.splitlines()]
        if not any(key == "remote.origin.url" for key, _, _ in lines):
            others = sorted(
                {
                    k.removeprefix("remote.").removesuffix(".url")
                    for k, _, _ in lines
                    if k[-4:] == ".url"
                }
            )
            if guarded and others:
                which = others[0] if len(others) == 1 else "<the remote that holds this repo>"
                raise SettingsError(
                    f"no remote here is called `origin` (there is {', '.join(others)}), so fr "
                    f"cannot tell whether a reviewed branch holds {what}; run `git remote rename "
                    f"{which} origin`, then `git fetch origin`"
                )
            return
        specs = [value for key, _, value in lines if key == "remote.origin.fetch"]
        head = f"refs/heads/{CONFIG_BRANCH}"
        fetched = any(
            _fetched_to(spec.removeprefix("+"), head) == f"refs/remotes/origin/{CONFIG_BRANCH}"
            for spec in specs
        ) and not any(
            _fetched_to(spec[1:], head) is not None for spec in specs if spec.startswith("^")
        )
        if shallow.stdout.strip() != "true" and fetched:
            return
        if _commit(root, f"refs/remotes/origin/{CONFIG_BRANCH}") is not None:
            return
        raise SettingsError(
            f"this clone may lack the branch that holds {what} (it is shallow "
            "or fetches some branches only); fetch every branch with its history: "
            f"`{EVERY_BRANCH}`, then `git fetch --unshallow origin` "
            "(`git fetch origin` when it is not shallow), or `fetch-depth: 0` in CI"
        )

    def at_default(self, name: str) -> str | None:
        """*name* as the default ref has it (None: absent from it). Raises `SettingsError`
        on a git failure, which never reads as absent, and under `quiet` and `stealth` when
        the configuration space does not exist yet (review p1-r3): a missing space is not
        "no configuration", or lens rules, `docs.yaml` and `gate_checks` would vanish."""
        from fr.settings.load import read_at_default, show_at_commit

        path = self.tree_path(name)
        if self.ref is None:
            return read_at_default(self.product, path)
        return show_at_commit(*self._tip(), path)

    def names_at_default(self, name: str) -> list[str]:
        """The files below the directory *name* on the configuration branch's fetched tip, each
        relative to it. Only under `quiet` and `stealth`; raises like `at_default`."""
        from fr.artifacts.view import _ls

        repo, sha = self._tip()
        top = self.tree_path(name)
        return [found.removeprefix(f"{top}/") for found in _ls(repo, sha, top)]

    def snapshot(self, dest: Path) -> None:
        """Copy the configuration branch's tip, `.fr/` and all below it, into *dest*`/.fr/`
        (a configuration space as under `repo`, for a reader that wants the exit a feature
        would have). Only under `quiet` and `stealth`; raises `SettingsError` when the branch
        cannot be read, which never reads as no configuration."""
        from fr.artifacts.view import _cat, _ls

        repo, sha = self._tip()
        try:
            names = _ls(repo, sha, self.prefix)
            texts = _cat(repo, sha, names)
        except SettingsError as exc:
            raise self._missing(str(exc)) from exc
        top = Path(dest).resolve()
        for name, text in texts.items():
            target = (top / SPACE_DIR / name.removeprefix(f"{self.prefix}/")).resolve()
            if not target.is_relative_to(top):
                raise SettingsError(f"{name!r} would land outside {dest}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if name.endswith(f"/{SETTINGS_FILE}"):
                text = _without_placement(text)
            target.write_bytes(text.encode("utf-8", "surrogateescape"))

    def _tip(self) -> tuple[Path, str]:
        """The repository holding the configuration branch and the branch's fetched commit, or
        the `SettingsError` that says it is not there."""
        repo = self._git_repo()
        if self.ref is None or repo is None:
            raise self._missing(f"its configuration clone {self.checkout} does not exist")
        sha = _commit(repo, f"refs/remotes/{self.ref}")
        if sha is None:
            raise self._missing(f"`{self.ref}` is not in {repo}")
        return repo, sha

    def _missing(self, why: str) -> SettingsError:
        from fr.settings import SettingsError

        branch = self.ref.removeprefix("origin/") if self.ref else CONFIG_BRANCH
        return SettingsError(
            f"the {self.placement} configuration space is not there yet: {why}, so fr "
            f"cannot read the repo's configuration and will not read it as none. Create it "
            f"with `fr migrate artifacts --yes` (it moves the switch and `{SPACE_DIR}/` to "
            f"`{branch}`) or `{_init_command(self.placement)}`; if another clone made it "
            f"already, fetch it: `git fetch origin {branch}` (or `fr isolation up`)"
        )

    def at_pair(self, name: str, base: str, head: str) -> tuple[str | None, str | None]:
        """*name* at *base* and at *head* (R3). Under `repo` those are the two commits;
        under `quiet` and `stealth` a feature branch cannot change configuration, so both
        sides are the configuration branch's tip, whatever *base* and *head* are."""
        from fr.settings.load import show_at_commit

        if self.ref is None:
            path = self.tree_path(name)
            return show_at_commit(self.product, base, path), show_at_commit(
                self.product, head, path
            )
        text = self.at_default(name)
        return text, text

    def _git_repo(self) -> Path | None:
        """Where reads at the configuration branch run: the product clone under quiet (the
        `fr-config` worktree is a worktree of it, so it shares the object store and the
        remote-tracking ref), the configuration clone under stealth (None until it exists)."""
        if self.placement == _QUIET:
            return self.product
        return self.checkout if (self.checkout / ".git").exists() else None


def _fetched_to(refspec: str, ref: str) -> str | None:
    """Where *refspec* (`<source>[:<destination>]`, no `+` or `^`) stores the remote's *ref*:
    empty when it stores it nowhere, None when its source does not match."""
    source, _, destination = refspec.partition(":")
    before, star, after = source.partition("*")
    if not star:
        return destination if source == ref else None
    if len(ref) < len(before + after) or not (ref.startswith(before) and ref.endswith(after)):
        return None
    return destination.replace("*", ref[len(before) : len(ref) - len(after)])


def _init_command(placement: str) -> str:
    """The `fr settings init` that creates *placement*'s configuration space."""
    if placement == _STEALTH:
        return "fr settings init --stealth <repo>@<branch>"
    return "fr settings init --quiet"


def _commit(root: Path, qualified: str) -> str | None:
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(root, "rev-parse", "--verify", "--quiet", f"{qualified}^{{commit}}")
    except GitUnavailableError:
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def _default_qualified(root: Path) -> str | None:
    """The fully qualified default ref `fr.settings.load` reads policy from, or None."""
    from fr.git import GitUnavailableError, git_answer
    from fr.settings import SettingsError
    from fr.settings.load import _resolve_source

    try:
        if git_answer(root, "rev-parse", "--git-dir").returncode != 0:
            return None
        qualified, _, _, _ = _resolve_source(root)
    except GitUnavailableError, SettingsError:
        return None
    return qualified


def quiet_checkout(root: Path) -> Path:
    """Under quiet, the `fr-config` worktree: `~/.cache/fr/worktrees/<main checkout>/fr-config`,
    beside the `fr` worktree (in a container that acts for a feature, the mounted one)."""
    from fr.placement.quiet import config_worktree_path

    return config_worktree_path(Path(root))


def stealth_checkout(root: Path, tracking: Path) -> Path:
    """Under stealth, the configuration clone: the tracking clone *tracking*'s path plus
    `-config` (`stealth--<slug>-config`)."""
    return tracking.with_name(f"{tracking.name}{CONFIG_SUFFIX}")


def repo_config_space(root: Path) -> ConfigSpace:
    """The `repo` configuration space of *root*: its own `.fr/`."""
    return ConfigSpace(_REPO, Path(root) / SPACE_DIR, Path(root), Path(root))


def quiet_config_space(root: Path) -> ConfigSpace:
    """The quiet configuration space of *root*, whatever the switch says now (a writer
    creating it, `fr settings init --quiet`, asks before the switch exists)."""
    checkout = quiet_checkout(root)
    return ConfigSpace(
        _QUIET, checkout / SPACE_DIR, checkout, Path(root), f"origin/{CONFIG_BRANCH}"
    )


def stealth_config_space(root: Path, tracking: str, target: str) -> ConfigSpace:
    """The stealth configuration space of *root* for the tracking ref *tracking*
    (`<repo>@<branch>`) and the target directory *target*."""
    from fr.placement.stealth import parse_ref, worktree_path

    ref = parse_ref(tracking)
    checkout = stealth_checkout(Path(root), worktree_path(Path(root), ref))
    return ConfigSpace(
        _STEALTH,
        checkout / target / SPACE_DIR,
        checkout,
        Path(root),
        f"origin/{ref.branch}{CONFIG_SUFFIX}",
        f"{target}/{SPACE_DIR}",
        ref.text,
    )


def write_settings(space: ConfigSpace, text: str, *, message: str) -> Opened | None:
    """The one writer of the settings file (spec 2026-11-19-event-driven-a-la-carte R6).

    Under `repo` it writes `.fr/settings.yaml` in the product working tree (committing is
    the operator's). Under `quiet` and `stealth` it commits and pushes the configuration
    branch's file first (`.fr/settings.yaml` on `fr-config`, `<target-dir>/.fr/settings.yaml`
    on `<branch>-config`), then, before fr 9.2 only, the same bytes at the old path (the
    root `settings.yaml` on `fr`, `<target-dir>/settings.yaml` on `<branch>`), so an fr
    below S1 and older hooks still read the placement. Past the end of S1's transition
    (`fr.config.transition.keeps_old_copy`) only the configuration branch's file is
    written, and the old copy is never rewritten or deleted (spec 2026-11-28-s1-followups
    R4).

    That is the creation (and a retry that only lands the legacy copy). A change to a
    configuration branch that already exists is reviewed (spec §B, plan decision
    p2-config-changes-by-pr): fr opens a pull request from `fr-config-change/<slug>` and
    returns its URL, None otherwise."""
    if space.placement == _QUIET:
        from fr.placement.quiet import write_switch

        return write_switch(space.product, text, message)
    if space.placement == _STEALTH:
        from fr.placement.stealth import parse_ref, write_target_settings

        assert space.tracking is not None
        target = space.prefix.removesuffix(f"/{SPACE_DIR}")
        return write_target_settings(
            space.product, parse_ref(space.tracking), target, text, message
        )
    path = space.file("settings")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return None


def config_space(root: Path) -> ConfigSpace:
    """The configuration space of the checkout at *root* (R1, R2).

    The placement is read as `fr.artifacts.paths.outside_repo` reads it (the marker, then
    the switch), never creating a worktree or asking a tracking repo: a configuration read
    must not have side effects."""
    from fr.artifacts.paths import outside_repo

    root = Path(root)
    placement = outside_repo(root) or _REPO
    if placement == _QUIET:
        space = quiet_config_space(root)
    elif placement == _STEALTH:
        from fr.placement.stealth import marker_tracking

        found = marker_tracking(root)
        assert found is not None
        ref, target = found
        space = stealth_config_space(root, ref.text, target)
    else:
        return repo_config_space(root)
    _notice_ignored(root, placement)
    return space


_NOTICED: set[str] = set()
"""Product checkouts whose ignored `.fr/` this process has already named (R4)."""


def ignored_product_files(root: Path) -> list[str]:
    """The product checkout's own `.fr/` files a quiet or stealth run ignores (R4): every
    file below it except `isolation-allow` (R8) and triage's working state."""
    base = Path(root) / SPACE_DIR
    if not base.is_dir():
        return []
    state = Path(root) / PRODUCT_TRIAGE_STATE
    found: list[str] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.name == ALLOWLIST or path.is_relative_to(state):
            continue
        found.append(path.relative_to(base).as_posix())
    return found


def _notice_ignored(root: Path, placement: str) -> None:
    key = str(Path(root).resolve())
    if key in _NOTICED:
        return
    _NOTICED.add(key)
    files = ignored_product_files(root)
    if files:
        print(
            f"fr: ignoring the product checkout's {SPACE_DIR}/ under {placement}: "
            f"{', '.join(files)}",
            file=sys.stderr,
        )


def forge_ref(client: object, repo: str) -> str | None:
    """The ref a forge-side reader reads *repo*'s `.fr/<file>` at (R1): `fr-config` when
    that branch's `.fr/settings.yaml` carries a quiet switch, else None (the default
    branch).

    Only "there is no switch there" reads as no switch: a not-found (no branch, no file),
    a forge that cannot read a file at a ref (no `read_file_at_ref`, or the backend raising
    `UnsupportedForgeOperation`, glab and tea today), or a file naming no placement. Any
    other forge error propagates, and the text is validated as the local switch reader
    validates it (`fr.placement.quiet.parse_switch_text`), so an unreadable or malformed
    switch refuses (`SettingsError`), never reads as absent (review p1-r2)."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.settings.remote import _not_found

    reader = getattr(client, "read_file_at_ref", None)
    if reader is None:
        return None
    path = rel("settings")
    try:
        text = reader(repo=repo, path=path, ref=CONFIG_BRANCH)
    except Exception as exc:  # noqa: BLE001 — every backend's error; only these mean "none"
        if isinstance(exc, UnsupportedForgeOperation) or isinstance(
            exc.__cause__, UnsupportedForgeOperation
        ):
            return None
        if _not_found(exc):
            return None
        raise
    from fr.placement.quiet import parse_switch_text

    found = parse_switch_text(
        str(text), source=f"{repo}:{CONFIG_BRANCH}:{path}", branch=CONFIG_BRANCH
    )
    return None if found is None else CONFIG_BRANCH


# --- the transition (R13): old paths read with a notice, refused from fr 9.2 ---------------

LEGACY_PROFILES: Final = ".devcontainer/fr-profiles.yaml"
"""Where `.fr/profiles.yaml` lived before S1 (R9)."""
PROFILES: Final = "profiles.yaml"

_OLD_NOTICED: set[str] = set()
"""Old paths this process has already named (R13: one notice per command)."""


def legacy(new: Path, old: Path, *, mover: bool = False) -> Path:
    """The path a reader reads: *new* when it exists or *old* does not. Otherwise, while
    S1's transition lasts (before fr 9.2, `fr.config.transition.refusing`), *old*, after one
    stderr notice per process naming `fr migrate artifacts --yes` (S1 R13); once it has
    ended, a reader is refused with `transition.old_path_refusal` (exit 2, spec
    2026-11-28-s1-followups R2). A *mover* (R3) gets *old* on both sides of the gate, with
    the notice only before it."""
    from fr.config import transition

    if new.exists() or not old.exists():
        return new
    if transition.refusing():
        if mover or transition.is_moving():
            return old
        raise transition.old_path_refusal(old, new)
    key = str(old)
    if key not in _OLD_NOTICED:
        _OLD_NOTICED.add(key)
        print(f"fr: {old} is at its old location; run fr migrate artifacts --yes", file=sys.stderr)
    return old


def located(root: Path, kind: str) -> Path:
    """Where configuration kind *kind* is read for the product checkout *root*: a
    `fr.artifacts.paths.CONFIG_KINDS` row or `profiles`, in the configuration space (R9),
    or at its old path in the product checkout while only that one exists (R13), which
    past the end of the transition is refused instead (`legacy`).

    Under quiet and stealth the old path is decided by the configuration branch's FETCHED
    tip, never by the worktree (review p4-r2, plan decision p4-legacy-by-tip): while that
    branch exists the product's old path is ignored, with one notice naming it (R4), so a
    feature branch cannot shadow the space; only while it does not may an old file be
    read, and only when its bytes are the product default branch's committed ones (an
    old directory's executable members are degraded by `fr.config.degraded`)."""
    return _locate(Path(root), kind, mover=False)


def old_path(root: Path, kind: str) -> Path | None:
    """The old file of *kind* a MOVER reads (`fr repos sync`, `fr repair`; spec
    2026-11-28-s1-followups R3): the path `located` would read or refuse at its old
    location, or None when the new one is read. It never refuses."""
    root = Path(root)
    found = _locate(root, kind, mover=True)
    return None if found == _new_path(root, kind, config_space(root)) else found


def _new_path(root: Path, kind: str, current: ConfigSpace) -> Path:
    from fr.artifacts.paths import config_kind_path

    return current.file(PROFILES) if kind == "profiles" else config_kind_path(root, kind)


def _locate(root: Path, kind: str, *, mover: bool) -> Path:
    from fr.artifacts.paths import LEGACY_CONFIG

    current = config_space(root)
    new = _new_path(root, kind, current)
    old = root / (LEGACY_PROFILES if kind == "profiles" else LEGACY_CONFIG[kind])
    if link_problem(root, old) is not None:
        if old.exists() or old.is_symlink():
            _old_ignored(old, f"{link_problem(root, old)}: fr never follows a link there")
        return new
    if current.placement == _REPO or not (old.exists() or old.is_symlink()):
        return legacy(new, old, mover=mover)
    if not _holds_anything(old):  # emptied by the migration: nothing to read or ignore
        return new
    if branch_fetched(current):
        _old_ignored(old, f"{current.ref} exists, so its {SPACE_DIR}/ is read (R4)")
        return new
    if old.is_dir():
        return legacy(new, old, mover=mover)
    if old.is_symlink() or not _committed_default(current, old):
        _old_ignored(
            old,
            f"under {current.placement} an old path is read only as the default branch has "
            "it committed",
        )
        return new
    return legacy(new, old, mover=mover)


def _holds_anything(old: Path) -> bool:
    """Whether the old path is there to read: a file or link, or a directory with any
    entry (the migration leaves an emptied old directory behind; it says nothing)."""
    if old.is_symlink() or old.is_file():
        return True
    return old.is_dir() and any(old.iterdir())


def link_problem(root: Path, path: Path) -> str | None:
    """Why fr must not read, write, move or delete *path* for the checkout *root*, or None
    (review p4-sec-symlink, security review of p4-r9): a symlink at *path* or at any
    directory between it and *root* (checked with `lstat`, so a linked parent is seen), or
    a path that is, or resolves, outside *root*. Resolved paths are compared, never
    literals. *path* need not exist."""
    root = Path(root)
    try:
        rel_path = Path(path).relative_to(root)
    except ValueError:
        return f"{path} is outside the checkout {root}"
    at = root
    for part in rel_path.parts:
        at = at / part
        if at.is_symlink():
            return f"{rel_path.as_posix()} is a symlink ({at} -> {at.readlink()})"
    if not Path(path).resolve().is_relative_to(root.resolve()):
        return f"{path} resolves outside the checkout {root}"
    return None


def branch_fetched(space: ConfigSpace) -> bool:
    """Whether *space*'s configuration branch has a fetched tip (False under `repo`)."""
    if space.ref is None:
        return False
    repo = space._git_repo()
    return repo is not None and _commit(repo, f"refs/remotes/{space.ref}") is not None


def _committed_default(space: ConfigSpace, old: Path) -> bool:
    """Whether *old* (a product-checkout file) holds exactly the bytes the product's
    default branch has committed at its path."""
    from fr.settings import SettingsError
    from fr.settings.load import read_at_default

    try:
        rel_path = old.relative_to(space.product).as_posix()
        committed = read_at_default(space.product, rel_path)
        return committed is not None and committed == old.read_text()
    except ValueError, OSError, UnicodeDecodeError, SettingsError:
        return False


def _old_ignored(old: Path, why: str) -> None:
    key = f"ignored:{old}"
    if key not in _OLD_NOTICED:
        _OLD_NOTICED.add(key)
        print(
            f"fr: ignoring {old}, the old location: {why}; run fr migrate artifacts --yes",
            file=sys.stderr,
        )
