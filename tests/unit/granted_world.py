"""Build one `granted` case of tests/fixtures/isolation-decision-cases.json on disk.

The baseline is a Cloud worker's primary checkout adopted with a valid grant, offline: no
origin is contacted, every ref the guards read is written with plumbing. Keys are throwaway
ed25519 keys made in a temporary directory; signatures are made at test time.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fr.isolation import grant as g

BRANCH = "feat/x"
SESSION = "cse_worker1"
ORIGIN = "https://github.com/Derio-Net/Widgets.git"
SLUG = "derio-net/widgets"
QUIET = "schema: 1\nplacement: quiet\nforge:\n  labels: off\n"
OWN_REF = "refs/fr/worker-signers"
FETCHED_REF = "refs/remotes/origin/fr-config"
BASE_ENV = {"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_REMOTE_SESSION_ID": SESSION}
CASES: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "isolation-decision-cases.json").read_text()
)
GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def git(cwd: Path, *args: str, stdin: str | bytes | None = None) -> str:
    data = stdin.encode() if isinstance(stdin, str) else stdin
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        input=data,
        capture_output=True,
        check=True,
        env={**os.environ, **GIT_ENV},
    )
    return done.stdout.decode().strip()


@dataclass(frozen=True)
class Keys:
    """Two throwaway keys: `operator` (listed) and `stranger` (listed only as `other`)."""

    dir: Path

    @classmethod
    def make(cls, where: Path) -> Keys:
        where.mkdir(parents=True, exist_ok=True)
        for name in ("operator", "stranger"):
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(where / name)],
                check=True,
            )
        return cls(where)

    def key(self, name: str) -> Path:
        return self.dir / name

    def public(self, name: str) -> str:
        kind, blob = (self.dir / f"{name}.pub").read_text().split()[:2]
        return f"{kind} {blob}"

    def line(self, signer: str, key: str) -> str:
        return f'{signer} namespaces="{g.NAMESPACE}" {self.public(key)}'


def list_bytes(text: str, keys: Keys) -> bytes:
    for name, value in (
        ("{operator}", keys.line("operator", "operator")),
        ("{other}", keys.line("other", "stranger")),
        ("{operator-other-key}", keys.line("operator", "stranger")),
        ("{operator-key}", keys.public("operator")),
        ("{other-key}", keys.public("stranger")),
    ):
        text = text.replace(name, value)
    return text.encode().replace(b"{bad-utf8}", b"\xff\xfe")


def _commit(repo: Path, files: dict[str, bytes], *, symlink: str | None = None) -> str:
    """An orphan commit whose `.fr/` holds *files* (and *symlink*, a link to settings.yaml)."""
    rows = []
    for name, data in files.items():
        blob = git(repo, "hash-object", "-w", "--stdin", stdin=data)
        rows.append(f"100644 blob {blob}\t{name}\n")
    if symlink is not None:
        blob = git(repo, "hash-object", "-w", "--stdin", stdin="settings.yaml")
        rows.append(f"120000 blob {blob}\t{symlink}\n")
    inner = git(repo, "mktree", stdin="".join(rows))
    tree = git(repo, "mktree", stdin=f"040000 tree {inner}\t.fr\n")
    return git(repo, "commit-tree", tree, "-m", "fr-config")


def _list_ref(repo: Path, ref: str, spec: Any, keys: Keys, extra: dict[str, bytes]) -> None:
    if spec is None:
        return
    if isinstance(spec, str):
        git(
            repo,
            "update-ref",
            ref,
            _commit(repo, {**extra, "worker-signers": list_bytes(spec, keys)}),
        )
    elif "tag" in spec:
        files = {**extra, "worker-signers": list_bytes(spec["tag"], keys)}
        git(repo, "update-ref", f"refs/tags/{ref}", _commit(repo, files))
    elif spec.get("symlink"):
        git(repo, "update-ref", ref, _commit(repo, dict(extra), symlink="worker-signers"))
    else:
        git(repo, "update-ref", ref, _commit(repo, {**extra, "notes.md": b"x\n"}))


def _sign(text: str, key: Path, namespace: str) -> str:
    done = subprocess.run(
        ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", namespace],
        input=text,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


@dataclass(frozen=True)
class Built:
    root: Path
    """The checkout the marker sits in (the primary one, or a linked worktree)."""
    env: dict[str, str]
    """The case's environment: Cloud variables, GIT_* variables and the like."""
    lazy_mark: Path | None = None
    """For a `lazy` case: the file the promisor's transport writes when git calls it."""
    keygen: Path | None = None
    """For a `keygen` case: the ssh-keygen both engines run in place of the real one."""


def _drop_object(repo: Path, sha: str) -> None:
    (repo / ".git" / "objects" / sha[:2] / sha[2:]).unlink()


def _lazy(repo: Path, where: Path, blob: str) -> Path:
    """A partial clone whose promisor remote `lazy` is reached only by an ssh that leaves a
    mark; the verified list's blob is missing, so reading it would fetch it lazily."""
    mark = where / "lazy-fetched"
    ssh = where / "lazy-ssh"
    ssh.write_text(f'#!/bin/sh\necho "$*" >> "{mark}"\nexit 1\n')
    ssh.chmod(0o755)
    for key, value in (
        ("core.repositoryformatversion", "1"),
        ("extensions.partialClone", "lazy"),
        ("remote.lazy.url", "ssh://lazyhost/widgets.git"),
        ("remote.lazy.promisor", "true"),
        ("remote.lazy.partialclonefilter", "blob:none"),
        ("core.sshCommand", str(ssh)),
    ):
        git(repo, "config", key, value)
    _drop_object(repo, blob)
    return mark


def build(case: dict[str, Any], keys: Keys, where: Path) -> Built:
    where = where.resolve()
    repo = where / "widgets"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("x\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed")
    if case.get("origin", ORIGIN) is not None:
        git(repo, "remote", "add", "origin", case.get("origin", ORIGIN))
    extra = case.get("origin_extra")
    if extra == "rewrite":
        git(repo, "config", "url.https://example.com/.insteadOf", "https://github.com/")
    elif extra == "second-url":
        git(repo, "remote", "set-url", "--add", "origin", "https://github.com/derio-net/other.git")
    git(repo, "checkout", "-q", "-b", BRANCH)
    (repo / "work.txt").write_text("w\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "assigned")
    revision = git(repo, "rev-parse", "HEAD")
    switch = {"settings.yaml": case.get("switch", QUIET).encode()}
    _list_ref(repo, FETCHED_REF, case.get("fetched", "{operator}\n"), keys, switch)
    _list_ref(repo, OWN_REF, case.get("own", "{operator}\n"), keys, switch)
    if "replace_own" in case:
        files = {**switch, "worker-signers": list_bytes(case["replace_own"], keys)}
        git(repo, "replace", git(repo, "rev-parse", OWN_REF), _commit(repo, files))
    own_blob = git(repo, "rev-parse", f"{OWN_REF}:.fr/worker-signers") if "own" not in case else ""
    lazy_mark = None
    if case.get("lazy"):
        lazy_mark = _lazy(repo, where, own_blob)
    elif case.get("drop_own_blob"):
        _drop_object(repo, own_blob)

    root = repo
    if case.get("checkout") == "linked":
        git(repo, "checkout", "-q", "main")
        root = where / "linked"
        git(repo, "worktree", "add", "-q", str(root), BRANCH)
    head = case.get("head", "assigned")
    if head == "child":
        (root / "more.txt").write_text("m\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "more")
    elif head == "other-branch":
        git(root, "checkout", "-q", "-b", "feat/other")
    elif head == "detached":
        git(root, "checkout", "-q", "--detach")
    elif head == "unrelated":
        unrelated = git(root, "commit-tree", git(root, "mktree", stdin=""), "-m", "unrelated")
        git(root, "reset", "-q", "--hard", unrelated)
        if case.get("replace_head"):
            # A local replacement that gives HEAD the assigned revision as its parent: only a
            # read that honours replace refs sees HEAD descend from it.
            fake = git(root, "commit-tree", f"{unrelated}^{{tree}}", "-p", revision, "-m", "fake")
            git(root, "replace", unrelated, fake)

    now = int(time.time())
    issued, expires = (now + d for d in case.get("life", [0, 24 * 3600]))
    fields = {
        "session": SESSION.removeprefix("cse_"),
        "repo": SLUG,
        "checkout": str(root),
        "revision": revision,
        "branch": BRANCH,
        **case.get("grant", {}),
    }
    text = g.Grant(**fields, id="0123456789abcdef", issued=issued, expires=expires).text
    if case.get("extra_field") or case.get("text_form"):
        data = {**json.loads(text), **case.get("extra_field", {})}
        if case.get("text_form") == "spaced":
            text = json.dumps(data, sort_keys=True, ensure_ascii=False)  # ", " and ": "
        else:
            text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    signature = _sign(
        text, keys.key(case.get("key", "operator")), case.get("namespace", g.NAMESPACE)
    )
    if case.get("tamper"):
        text = text.replace("0123456789abcdef", "fedcba9876543210")
    signed = {"text": text, "signer": case.get("signer", "operator"), "signature": signature}
    if case.get("marker", {}) is not None:
        marker: dict[str, Any] = {
            "toplevel": str(root),
            "branch": BRANCH,
            "mode": "granted",
            "created_at": "2026-12-28T00:00:00+00:00",
            "placement": "quiet",
            "grant": signed,
        }
        for key, value in case.get("marker", {}).items():
            if value is None:
                marker.pop(key, None)
            else:
                marker[key] = (
                    value.replace("{root}", str(root)) if isinstance(value, str) else value
                )
        (root / ".fr-isolation").write_text(json.dumps(marker, indent=2) + "\n")
    env = dict(BASE_ENV)
    for key, value in case.get("env", {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    if case.get("git_env"):
        # Another checkout, valid as the baseline, that a repository-selecting variable names.
        other = build({}, keys, where / "other").root
        config = where / "origin.gitconfig"
        config.write_text(f'[remote "origin"]\n\turl = {ORIGIN}\n')
        for key, value in case["git_env"].items():
            env[key] = value.replace("{other}", str(other)).replace("{origin-config}", str(config))
    keygen = None
    if case.get("keygen") == "silent":
        # Exits 0 and says nothing: only a run that reads the "Good ... signature" line refuses.
        keygen = where / "keygen" / "ssh-keygen"
        keygen.parent.mkdir()
        keygen.write_text("#!/bin/sh\nexit 0\n")
        keygen.chmod(0o755)
        env["FR_SSH_KEYGEN_CANDIDATES"] = str(keygen)
    return Built(root=root, env=env, lazy_mark=lazy_mark, keygen=keygen)
