"""The fr artifacts of a repository in the `repo` placement, as the tree `fr.placement.join` asks
for (spec 2026-12-12-fr-branch-layout R22).

`join` says where a file of a placement branch belongs. It knows the old branch's form: a
directory for each branch, and for each piece of work that no branch owns, with the commit it
merged at. `read` gives it the default branch in that form, in memory: nothing of it is ever
written, and no directory of it is named in the branch that is made.

- What a run's cursor says of its branch gives that branch its cursor, its records and usage,
  and the live plan it built with the plan's journal. Everything else is grouped by its spec,
  or by itself. Which of these are one feature is `join`'s to say.
- Each part merged at the newest first-parent commit that touched its files (R27 of spec
  2026-11-04-repo-feature-settings), and its base is that commit's first parent.
- An archived artifact is at its live path (`move_paths`), one below the old artifact root at
  the new root's name, and each is migrated to this fr's version.

Pure of the CLI, and it writes nothing: it reads one commit, and migrates in a temporary
directory.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Final

import yaml

from fr.artifacts import paths
from fr.artifacts.layout import repo_rel
from fr.placement import move_paths
from fr.placement.join import Joined, OldDirectory, OldFile, OldTree, Version
from fr.placement.move_git import File, MoveError, _files, _git, _ok, _sha, foreign, inside
from fr.settings import SettingsError

_ID: Final = re.compile(r"[A-Za-z0-9._-]+")
_CLOSED: Final = f"{paths.EPIC_ROOT_DIR}/closed.yaml"


@dataclass
class Part:
    """The files of one branch's run, or of one piece of work no run names, and the commit of
    the default branch that brought them there."""

    id: str
    branch: str | None
    files: dict[str, File]
    """At the live path below the artifact root."""
    sources: dict[str, str]
    """That path -> where the file is in the product."""
    when: int
    """The date of its merge; of the commit that was read, when no commit is its own."""
    head: str | None = None
    base: str | None = None
    record: str | None = None


@dataclass
class Source:
    """What a move out of the `repo` placement carries."""

    parts: list[Part]
    epics: dict[str, File]
    """Every epic and its journal, at the live path."""
    epic_sources: dict[str, str]
    closed: str
    """One record for each archived epic; empty for none."""
    when: int
    default_branch: str | None
    renamed: dict[str, str] = field(default_factory=dict)
    """A path in `tree`'s answer -> the file of the product, for what is told of it."""
    dated: Callable[[Part], None] = lambda _part: None
    """Says of a part where its files merged, from the history that was read."""

    def source_paths(self) -> list[str]:
        """Every file of the product that is carried: what the remove step deletes."""
        out = {p for part in self.parts for p in part.sources.values()}
        return sorted(out | set(self.epic_sources.values()))

    def files(self) -> dict[str, bytes]:
        """Every artifact that is carried, at its live path."""
        every = [part.files for part in self.parts] + [self.epics]
        return {rel: data for files in every for rel, (_, data) in files.items()}

    def tree(self, blob: Callable[[bytes], str]) -> tuple[OldTree, dict[str, str]]:
        """What `join` is asked, and the mode of each of its files; *blob* names a content."""
        directories: list[OldDirectory] = []
        files: list[OldFile] = []
        modes: dict[str, str] = {}

        def add(
            path: str, when: int, content: File, source: str, archive: str | None = None
        ) -> str:
            mode, data = content
            name = blob(data)
            text = data.decode("utf-8", "surrogateescape")
            files.append(OldFile(path, (Version(when, name),), text, archive_path=archive))
            modes[path], self.renamed[path] = mode, source
            return name

        for part in self.parts:
            at = f"{paths.FEATURES_DIR}/{part.id}"
            held = {}
            for rel, content in sorted(part.files.items()):
                source = part.sources[rel]
                # A joined feature's last record can be another part's. Keep the
                # actual paths of zero-based archives for validation and move-back.
                archive = None
                if _under(rel, "plan") is not None and _today(source) != rel:
                    folder = rel.rpartition("/")[0]
                    if f"{folder}/00.yaml" in part.files:
                        archive = _today(source)
                held[rel] = add(f"{at}/{rel}", part.when, content, source, archive)
            self.renamed[at] = part.branch or part.id
            merged = part.record is not None
            directories.append(
                OldDirectory(
                    id=part.id,
                    branch=part.branch,
                    base=part.base,
                    heads=(part.head,) if part.head else (),
                    records=((part.when, part.record),) if part.record is not None else (),
                    merged=part.head if merged else None,
                    frozen_at=part.when if merged else None,
                    frozen=held if merged else {},
                    born=part.when,
                )
            )
        for rel, content in sorted(self.epics.items()):
            add(f"{paths.EPIC_ROOT_DIR}/{rel}", self.when, content, self.epic_sources[rel])
        if self.closed:
            add(_CLOSED, self.when, ("100644", self.closed.encode()), "the archived epics")
        return OldTree(tuple(directories), tuple(files), self.default_branch), modes

    def regroup(self, joined: Joined) -> bool:
        """Whose the files are was guessed file by file, before anyone knew the features; once
        `join` has said them, each feature merged where ITS files did, and is closed out when
        all of its files are. So a part that went into several is taken apart (a branch name
        used again, the debugging notes), and the pieces of one feature say one thing of its
        close-out. True when something changed: then `join` is asked again."""
        of = {
            placed.old: feature.id for feature in joined.features for placed in feature.files
        }  # fmt: skip
        before = [(p.id, p.head, p.record) for p in self.parts]
        taken = {p.id for p in self.parts}
        parts: list[Part] = []
        pieces: dict[str, list[Part]] = {}
        for part in self.parts:
            groups: dict[str, list[str]] = {}
            for rel in sorted(part.files):
                groups.setdefault(of.get(f"{paths.FEATURES_DIR}/{part.id}/{rel}", ""), []).append(
                    rel
                )
            made = [(fid, part if len(groups) == 1 else _piece(part, rels))
                    for fid, rels in groups.items()]  # fmt: skip
            if len(made) > 1:
                for _, piece in made:
                    self.dated(piece)
                # the old id stays with what is no feature's, else with what merged last
                kept = max(made, key=lambda m: (m[0] == "", m[1].when, m[0]))[1]
                for _, piece in made:
                    if piece is not kept:
                        piece.id = _free(piece, taken)
            for fid, piece in made:
                parts.append(piece)
                if fid:
                    pieces.setdefault(fid, []).append(piece)
        for mine in pieces.values():
            done = move_paths.closed_out(_today(s) for p in mine for s in p.sources.values())
            for piece in mine:
                piece.record = _record(piece, done)
        self.parts = parts
        return [(p.id, p.head, p.record) for p in parts] != before

    def said(self, text: str) -> str:
        """*text*, which `join` wrote of its tree, with each file named as the product has it."""
        for path in sorted(self.renamed, key=len, reverse=True):
            text = text.replace(path, self.renamed[path])
        return text


def _piece(part: Part, rels: Sequence[str]) -> Part:
    return Part(part.id, part.branch, {r: part.files[r] for r in rels},
                {r: part.sources[r] for r in rels}, part.when)  # fmt: skip


def _free(piece: Part, taken: set[str]) -> str:
    """An id for a piece of a part, after the run or the note it holds; no other has it."""
    stem = next((_stem(rest) for kind in ("run", "journal-debug") for rel in piece.files
                 if (rest := _under(rel, kind)) is not None and "/" not in rest), "")  # fmt: skip
    name = stem or _stem(PurePosixPath(min(piece.files)).name)
    name = name if _ID.fullmatch(name) and not name.startswith("-") else piece.id
    while name in taken:
        name += ".files"
    taken.add(name)
    return name


def _today(source: str) -> str:
    """The name of *source*, a file of the product, below the artifact root of today."""
    return paths.from_old_root(source) or source


def _record(part: Part, done: bool) -> str | None:
    """The merge record of *part*; None of one no commit is known of."""
    from fr.placement.merged import record_text

    if not part.head or not part.base:
        return None
    mine = [_today(s) for s in part.sources.values()]
    return record_text(
        part.head, head=part.head, closeout=done, moved=not done,
        archived=() if done else move_paths.archived_plans(mine),
    )  # fmt: skip


# --- whose each file is ------------------------------------------------------------------------


def _under(rel: str, kind: str) -> str | None:
    rest = rel.removeprefix(repo_rel(kind))
    return rest[1:] if rest != rel and rest.startswith("/") else None


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0]


def _spec_slug(name: str) -> str:
    from fr.archive import spec_slug_of

    return spec_slug_of(Path(name))


def _epic_path(rel: str) -> bool:
    return any(_under(rel, kind) is not None for kind in paths.EPIC_KINDS)


_Owner = tuple[str | None, str]
"""(the branch, "") of what a run's branch owns; (None, a name of its own) of the rest."""


@dataclass(frozen=True)
class _Named:
    """What the plans and the cursors say of each other."""

    plan_spec: Mapping[str, str]
    """Plan -> the spec it was written for."""
    run_branch: Mapping[str, str]
    plan_branch: Mapping[str, str]
    """A live plan -> the one branch whose runs name it. Of one that two branches name nobody
    can tell whose it is: it stays with its spec."""

    @classmethod
    def read(cls, files: Mapping[str, File], default_branch: str | None) -> _Named:
        plan_spec: dict[str, str] = {}
        run_branch: dict[str, str] = {}
        named: dict[str, set[str]] = {}
        unreadable: list[str] = []
        for rel, (_, data) in files.items():
            for kind in ("plan-archived", "plan-legacy-archived", "plan"):
                rest = _under(rel, kind)
                if rest is not None and rest.count("/") == 1 and rest.endswith("/_meta.yaml"):
                    spec = _yaml_key(rel, data, "spec", unreadable)
                    if spec:
                        plan_spec[rest.split("/", 1)[0]] = _spec_slug(Path(spec).name)
            for kind in ("run-archived", "run"):
                rest = _under(rel, kind)
                if rest is not None and "/" not in rest and rest.endswith(".yaml"):
                    branch = _yaml_key(rel, data, "branch", unreadable)
                    if branch and branch not in (default_branch, "fr"):
                        run_branch[_stem(rest)] = branch
                        for plan in _named_plans(rel, data, unreadable):
                            named.setdefault(plan, set()).add(branch)
        if unreadable:
            raise MoveError(
                f"fr placement move: refused: {', '.join(sorted(set(unreadable)))} cannot be read, "
                "and what it says decides which feature its files are in. Put it right on the "
                "default branch, then run the move again; nothing was written"
            )
        alone = {plan: next(iter(bs)) for plan, bs in named.items() if len(bs) == 1}
        return cls(plan_spec, run_branch, alone)

    def owner(self, rel: str) -> _Owner:
        """Whose the artifact *rel* is."""
        rest = _under(rel, "acceptance-fragment")
        if rest is not None and "/" not in rest and rest.endswith(".yaml"):
            return None, _stem(rest)
        for kind in ("journal-archived-specs", "journal-specs"):
            rest = _under(rel, kind)
            if rest is not None and "/" not in rest:
                return None, _stem(rest)
        rest = _under(rel, "journal-plans")
        if rest is not None and "/" not in rest and _stem(rest) in self.plan_branch:
            return self.plan_branch[_stem(rest)], ""
        for kind in ("journal-archived-plans", "journal-plans"):
            rest = _under(rel, kind)
            if rest is not None and "/" not in rest:
                return None, self.plan_spec.get(_stem(rest), _stem(rest))
        for kind in ("journal-archived-debug", "journal-debug"):
            rest = _under(rel, kind)
            if rest is not None and "/" not in rest:
                return None, f"debug-{_stem(rest)}"
        for kind in ("run-archived", "run", "usage-archived", "usage"):
            rest = _under(rel, kind)
            if rest is not None:
                rid = rest.split("/", 1)[0].partition(".")[0]
                branch = self.run_branch.get(rid)
                return (branch, "") if branch is not None else (None, f"run-{rid}")
        rest = _under(rel, "plan")
        if rest is not None and "/" in rest and rest.split("/", 1)[0] in self.plan_branch:
            return self.plan_branch[rest.split("/", 1)[0]], ""
        for kind in ("plan-archived", "plan-legacy-archived", "plan"):
            rest = _under(rel, kind)
            if rest is not None and "/" in rest:
                plan = rest.split("/", 1)[0]
                return None, self.plan_spec.get(plan, plan)
        for kind in ("spec-archived", "spec-legacy-archived", "spec"):
            rest = _under(rel, kind)
            if rest is not None and "/" not in rest:
                return None, _spec_slug(rest)
        return None, "repo"


def _load(rel: str, data: bytes, unreadable: list[str]) -> Any:
    """The YAML of *rel*; None, with *rel* added to *unreadable*, when it cannot be read."""
    try:
        return yaml.safe_load(data.decode())
    except yaml.YAMLError, UnicodeDecodeError:
        unreadable.append(rel)
        return None


def _yaml_key(rel: str, data: bytes, key: str, unreadable: list[str]) -> str | None:
    doc = _load(rel, data, unreadable)
    value = doc.get(key) if isinstance(doc, dict) else None
    return value if isinstance(value, str) and value else None


def _named_plans(rel: str, data: bytes, unreadable: list[str]) -> set[str]:
    """The slugs of the live plans a run cursor's steps emitted (`emitted.plan`, below
    either root's name, a trailing slash allowed); an archived plan is never named here."""
    doc = _load(rel, data, unreadable)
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


def checked_branch(root: Path, branch: str) -> str:
    """The id of *branch*, refused unless the branch is a valid ref name (`git
    check-ref-format --branch`) and its id one safe path segment
    (`paths.checked_feature_id`): a run cursor's `branch:` is repo content, untrusted."""
    try:
        fid = paths.checked_feature_id(branch)
    except SettingsError as e:
        raise MoveError(f"fr placement move: refused: {e}") from e
    if not _ok(root, "check-ref-format", "--branch", branch):
        raise MoveError(
            f"fr placement move: refused: branch {branch!r} is not a valid branch name "
            "(`git check-ref-format --branch`), so it cannot name a feature root"
        )
    return fid


def _ids(root: Path, owned: Mapping[_Owner, Sequence[str]]) -> dict[_Owner, str]:
    """An id for each owner, no two alike. A branch has its own; what is no branch's is called
    as it is, and otherwise where a branch is called so."""
    out: dict[_Owner, str] = {}
    branch_of: dict[str, str] = {}
    for branch in sorted(b for b, _ in owned if b is not None):
        fid = checked_branch(root, branch)
        if fid in branch_of:
            raise MoveError(
                f"fr placement move: {branch!r} and {branch_of[fid]!r} share the feature id "
                f"{fid!r}; rename one of the branches the runs name and retry"
            )
        branch_of[fid], out[branch, ""] = branch, fid
    for owner in sorted((o for o in owned if o[0] is None), key=lambda o: o[1]):
        name = owner[1]
        if not _ID.fullmatch(name) or name in (".", "..") or name.startswith("-"):
            raise MoveError(
                f"fr placement move: refused: {owned[owner][0]} has no name that a feature can "
                "keep (letters, digits, `.`, `_` and `-`); rename it and retry"
            )
        while name in branch_of:
            name += ".files"
        branch_of[name], out[owner] = owner[1], name
    return out


# --- where each file goes, and what it merged at -----------------------------------------------


def _renamed(files: Mapping[str, File]) -> tuple[dict[str, File], dict[str, str]]:
    """*files* keyed at the live root's name (`paths.from_old_root`, spec
    2026-12-09-quiet-cutover R47, R48), and the source path of each one renamed, so a repo
    still on the old root moves below `docs/fr/` too. Two that land on one path refuse,
    naming both, before anything is written."""
    out: dict[str, File] = {}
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


def _remapped(
    files: Mapping[str, File], rels: Sequence[str], old_of: Mapping[str, str]
) -> tuple[dict[str, File], dict[str, str]]:
    """*rels*, each at its live path (`move_paths.live_path`, R12), and where each is in the
    product; two that land on one path refuse, naming both, before anything is written."""
    body: dict[str, File] = {}
    sources: dict[str, str] = {}
    for rel in rels:
        dest = move_paths.live_path(rel)
        if dest in body:
            raise MoveError(
                f"fr placement move: refused: {sources[dest]} and {old_of.get(rel, rel)} both "
                f"map to {dest} at its live path; keep one of them and retry (nothing was "
                "written)"
            )
        body[dest], sources[dest] = files[rel], old_of.get(rel, rel)
    return body, sources


def _one_place(parts: Iterable[tuple[Mapping[str, File], Mapping[str, str]]]) -> None:
    """Two parts may not hold one live path: the repo layout has one file there."""
    held: dict[str, str] = {}
    for files, sources in parts:
        for rel in files:
            if rel in held:
                raise MoveError(
                    f"fr placement move: refused: {held[rel]} and {sources[rel]} both map to "
                    f"{rel} at its live path; keep one of them and retry (nothing was written)"
                )
            held[rel] = sources[rel]


def _amendment_heads(root: Path, ref: str) -> dict[str, tuple[int, str]]:
    """Fragment path -> the commit that introduced its newest amendment (`fr.acceptance.fold
    .amendment_heads`). A part whose fragments carry amendments is dated by the newest of
    these, never by `_content_head`: the quiet fold orders a moved feature's amendments by its
    head, and the source fold orders each by the commit that introduced it, so an unrelated
    later edit of the feature's spec must not move them (rehearse-cutover, 2026-12-11: a spec
    heading fix put one feature's base-0 amendment after another's base 1)."""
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
            pure = status == "R100" and len(names) == 2 and olds.get(names[1]) == names[0]  # noqa: PLR2004
            if not pure:
                return sha.strip()
    return ""


def _when(root: Path, commit: str) -> int:
    return int(_git(root, "log", "-1", "--format=%ct", commit).decode())


def read(
    root: Path, commit: str, default_branch: str | None, emit: Callable[[str], None] = print
) -> Source:
    """Every placement-bound artifact at *commit*, a commit of the default branch."""
    files, old_of = _renamed(_files(root, commit, keep=lambda p: not foreign(p)))
    tip = _when(root, commit)
    epics, epic_sources, closed = _epics(root, commit, files, old_of)
    said = _Named.read(files, default_branch)
    owned: dict[_Owner, list[str]] = {}
    for rel in sorted(files):
        if not _epic_path(rel):
            owned.setdefault(said.owner(rel), []).append(rel)
    amended = _amendment_heads(root, commit)

    def dated(part: Part) -> None:
        real = sorted(set(part.sources.values()))
        mine = [amended[r] for r in real if r in amended]
        part.head = (max(mine)[1] if mine else _content_head(root, commit, real)) or None
        part.base = _sha(root, f"{part.head}^1") if part.head else None
        part.when = _when(root, part.head) if part.head else tip
        part.record = _record(part, move_paths.closed_out(_today(s) for s in real))

    parts: list[Part] = []
    for owner, fid in _ids(root, owned).items():
        rels = owned[owner]
        body, sources = _remapped(files, rels, old_of)
        parts.append(Part(fid, owner[0], body, sources, tip))
        dated(parts[-1])
    _one_place([*((p.files, p.sources) for p in parts), (epics, epic_sources)])
    made = Source(parts, epics, epic_sources, closed, tip, default_branch, dated=dated)
    _migrate(made, emit)
    return made


def _epics(
    root: Path, commit: str, files: Mapping[str, File], old_of: Mapping[str, str]
) -> tuple[dict[str, File], dict[str, str], str]:
    """Every epic and epic journal, live or archived, at its live path, where each came from,
    and one closed record for each archived epic (R11 of spec 2026-12-09-epics-off-repo),
    dated by the newest first-parent commit that touched it."""
    from fr.epic.root import closed_record

    rels = sorted(p for p in files if _epic_path(p))
    body, sources = _remapped(files, rels, old_of)
    records: list[str] = []
    for src in rels:
        rest = _under(src, "epic-archived")
        if rest is None or "/" in rest or not rest.endswith(".md"):
            continue
        head = _content_head(root, commit, [old_of.get(src, src)])
        when = _git(root, "log", "-1", "--format=%cI", head) if head else b""
        records.append(closed_record(_stem(rest), when.decode().strip()))
    return body, sources, "".join(records)


def _migrate(source: Source, emit: Callable[[str], None]) -> None:
    """Migrate every artifact of *source* to this fr's version, in place (operator decision,
    2026-12-10: the move migrates archived artifacts as it copies them). Under `repo` an
    archived artifact is frozen and never migrated; once moved it is part of a merged feature,
    frozen too, so a read across features would migrate it in memory on every read, and a hop
    that writes a companion (the run's usage file) cannot run there at all.

    One temporary tree lays out every file at its repo path and the disk runner migrates it
    once. A file the runner cannot migrate is copied as it is, and named. A companion a hop
    wrote goes to the part that holds the file of the same stem; one that none does refuses."""
    from fr.artifacts import run_migrations

    holder: dict[str, dict[str, File]] = {rel: source.epics for rel in source.epics}
    holder |= {rel: part.files for part in source.parts for rel in part.files}
    if not holder:
        return
    stems = {PurePosixPath(rel).stem: part for part in source.parts for rel in part.files}
    with tempfile.TemporaryDirectory(prefix="fr-move-migrate-") as tmp:
        top = Path(tmp)
        _git(top, "init", "-q")
        for rel, files in holder.items():
            dest = inside(top, rel)  # the one check every write of a move takes
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(files[rel][1])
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
        for rel in sorted(written - set(holder)):
            part = stems.get(PurePosixPath(rel).stem)
            if part is None:
                raise MoveError(
                    f"fr placement move: migrating the copy wrote {rel}, which no feature "
                    "holds a file for; nothing was written"
                )
            part.files[rel] = ("100644", inside(top, rel).read_bytes())
            same = next(r for r in part.sources if PurePosixPath(r).stem == PurePosixPath(rel).stem)
            part.sources[rel] = part.sources[same]
        for rel, files in holder.items():
            if rel not in written:
                del files[rel]  # a retiring hop removed it; its source is still deleted
            else:
                files[rel] = (files[rel][0], inside(top, rel).read_bytes())
    if report.applied:
        emit(f"migrated {len({a.path for a in report.applied})} artifact(s) to this fr's version")


def digest(files: Mapping[str, Any]) -> str:
    """One value for what *files* holds, path and content."""
    import hashlib

    out = hashlib.sha256()
    for rel in sorted(files):
        out.update(rel.encode("utf-8", "surrogateescape") + b"\0")
        out.update(hashlib.sha256(repr(files[rel]).encode()).digest())
    return out.hexdigest()


__all__ = ["File", "Part", "Source", "checked_branch", "digest", "read"]
