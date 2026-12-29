"""Who may sign a worker grant (spec 2026-12-batch-cloud-worker-adoption R2, R17).

The list is `.fr/worker-signers` at the freshly fetched tip of `fr-config`, read only while
github.com enforces the pull-request rule on that branch and reports that very tip. The
origin is spelled `git@github.com:derio-net/widgets.git` and served from a local bare repo
by the placement walk's fake ssh, so fr reads a github.com origin; `github_config_api` is
stubbed, so nothing here reaches a network.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr.config import grants, trust
from fr.isolation import grant_signers
from fr.isolation.types import IsolationError
from fr.real_ghrestclient import GhError

SLUG = "derio-net/widgets"
FAKE_SSH = Path(__file__).resolve().parents[1] / "scenarios/fixtures/placement-walk/bin/fake-ssh"
RULES = Path(__file__).resolve().parents[1] / "fixtures/github_rest/rules"
QUIET = "schema: 1\nplacement: quiet\nforge:\n  labels: off\n"


def _public_key(where: Path, name: str) -> str:
    """A throwaway key's public half; its private half stays in pytest's temp directory."""
    key = where / name
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    return " ".join(key.with_suffix(".pub").read_text().split()[:2])


@pytest.fixture(scope="module", autouse=True)
def _keys(tmp_path_factory: pytest.TempPathFactory) -> None:
    global KEY, KEY2, LINE
    where = tmp_path_factory.mktemp("keys")
    KEY, KEY2 = _public_key(where, "operator"), _public_key(where, "router")
    LINE = f'operator namespaces="fr-worker-grant" {KEY}'


KEY = KEY2 = LINE = ""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


class Origin:
    """A bare origin with `main` and `fr-config`, a clone of it whose origin is spelled as a
    github.com URL, and the replies github.com gives."""

    def __init__(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, signers: str | None = None
    ) -> None:
        self.bare = tmp_path / "widgets.git"
        self.seed = tmp_path / "seed"
        self.root = tmp_path / "widgets"
        home = tmp_path.resolve() / "home"
        home.mkdir(mode=0o700)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        for name, value in (("NAME", "t"), ("EMAIL", "t@t")):
            monkeypatch.setenv(f"GIT_AUTHOR_{name}", value)
            monkeypatch.setenv(f"GIT_COMMITTER_{name}", value)
        monkeypatch.setenv("GIT_SSH_COMMAND", str(FAKE_SSH))
        monkeypatch.setenv("WALK_ORIGIN_BARE", str(self.bare))
        monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
        _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.bare))
        _git(tmp_path, "init", "-q", "-b", "main", str(self.seed))
        (self.seed / "README.md").write_text("x\n")
        _git(self.seed, "add", "-A")
        _git(self.seed, "commit", "-qm", "seed")
        _git(self.seed, "remote", "add", "origin", str(self.bare))
        _git(self.seed, "push", "-q", "origin", "main")
        _git(self.seed, "checkout", "-q", "--orphan", "fr")
        _git(self.seed, "rm", "-rfq", ".")
        (self.seed / "notes.md").write_text("fr\n")
        _git(self.seed, "add", "-A")
        _git(self.seed, "commit", "-qm", "fr")
        _git(self.seed, "push", "-q", "origin", "fr")
        _git(self.seed, "checkout", "-q", "main")
        _git(self.seed, "branch", "-qD", "fr")
        listed = signers if signers is not None else LINE + "\n"
        self.push_config({"settings.yaml": QUIET, "worker-signers": listed})
        _git(tmp_path, "clone", "-q", str(self.bare), str(self.root))
        _git(self.root, "remote", "set-url", "origin", f"git@github.com:{SLUG}.git")
        self.rules: Any = json.loads(
            (RULES / "pull-request-approved-dismiss-stale.json").read_text()
        )
        self.tip: str | None = None
        self.calls: list[str] = []
        monkeypatch.setattr(trust, "github_config_api", self.api)

    def push_config(self, files: dict[str, str]) -> str:
        _git(self.seed, "checkout", "-q", "--orphan", "fr-config")
        _git(self.seed, "rm", "-rfq", "--ignore-unmatch", ".")
        for name, text in files.items():
            (self.seed / ".fr").mkdir(exist_ok=True)
            (self.seed / ".fr" / name).write_text(text)
        _git(self.seed, "add", "-A")
        _git(self.seed, "commit", "-qm", "fr-config")
        _git(self.seed, "push", "-qf", "origin", "fr-config")
        sha = _git(self.seed, "rev-parse", "HEAD")
        _git(self.seed, "checkout", "-q", "main")
        _git(self.seed, "branch", "-qD", "fr-config")
        return sha

    def api(self, route: str) -> Any:
        self.calls.append(route)
        if route == f"repos/{SLUG}/rules/branches/fr-config":
            if isinstance(self.rules, Exception):
                raise self.rules
            return self.rules
        if route == f"repos/{SLUG}/branches/fr-config":
            sha = self.tip or _git(self.bare, "rev-parse", "fr-config")
            return {"name": "fr-config", "commit": {"sha": sha}, "protected": True}
        raise AssertionError(f"unexpected route {route}")

    def signers(self, env: dict[str, str] | None = None) -> dict[str, str]:
        return grant_signers.verified(self.root, env if env is not None else {})


@pytest.fixture
def origin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Origin:
    return Origin(tmp_path, monkeypatch)


def _refused(call: Callable[[], object], *words: str) -> str:
    with pytest.raises(IsolationError) as caught:
        call()
    text = str(caught.value)
    for word in words:
        assert word in text, text
    return text


def test_the_list_at_the_fetched_tip_is_returned(origin: Origin) -> None:
    newer = origin.push_config(
        {
            "settings.yaml": QUIET,
            "worker-signers": f'{LINE}\nrouter namespaces="fr-worker-grant" {KEY2}\n',
        }
    )
    found = origin.signers()
    assert set(found) == {"operator", "router"}  # the new tip, fetched, not the clone's old one
    assert found["operator"] == LINE
    assert _git(origin.root, "rev-parse", "refs/remotes/origin/fr-config") == newer
    assert grant_signers.fetched(origin.root) == found  # the guards' offline read


def test_no_file_refuses(origin: Origin) -> None:
    origin.push_config({"settings.yaml": QUIET})
    _refused(origin.signers, ".fr/worker-signers")


def test_an_unprotected_branch_refuses(origin: Origin) -> None:
    origin.rules = []
    _refused(origin.signers, "not protected")


def test_unreadable_rules_refuse(origin: Origin) -> None:
    origin.rules = GhError("gh api failed", stderr="HTTP 500", returncode=1)
    _refused(origin.signers, "cannot read")


def test_a_fetched_commit_github_does_not_report_refuses(origin: Origin) -> None:
    origin.tip = "c" * 40
    _refused(origin.signers, "github.com reports", "c" * 40)


def test_an_owner_snapshot_is_no_rule(origin: Origin) -> None:
    origin.rules = []
    sha = _git(origin.bare, "rev-parse", "fr-config")
    grants.save(
        grants.Grant(
            version=1,
            host="github.com",
            repo=SLUG,
            repo_id=1,
            owner_id=2,
            owner_type="Organization",
            user_id=3,
            default_branch="main",
            sha=sha,
        )
    )
    assert grants.present(SLUG)
    _refused(origin.signers, "not protected")


def test_the_repo_placement_refuses(origin: Origin) -> None:
    origin.push_config({"worker-signers": LINE + "\n"})
    _refused(origin.signers, "quiet")


def test_the_stealth_placement_refuses(origin: Origin) -> None:
    marker = {"toplevel": str(origin.root), "mode": "worktree", "placement": "stealth"}
    (origin.root / ".fr-isolation").write_text(json.dumps(marker))
    _refused(origin.signers, "stealth")


def test_a_non_github_origin_refuses(origin: Origin) -> None:
    _git(origin.root, "remote", "set-url", "origin", str(origin.bare))
    _refused(origin.signers, "GitHub")
    _git(origin.root, "remote", "set-url", "origin", "git@gitlab.com:derio-net/widgets.git")
    _refused(origin.signers, "GitHub")


@pytest.mark.parametrize(
    ("template", "named"),
    [
        ("operator <KEY>\n", "line 1"),
        ('operator namespaces="git" <KEY>\n', "line 1"),
        ('operator namespaces="fr-worker-grant",cert-authority <KEY>\n', "line 1"),
        ('operator namespaces="fr-worker-grant" <KEY> trailing\n', "line 1"),
        ('# who signs\n\noperator namespaces="fr-worker-grant" ssh-ed25519 !!!\n', "line 3"),
        ('*@example.com namespaces="fr-worker-grant" <KEY>\n', "wildcard"),
        ('op?r namespaces="fr-worker-grant" <KEY>\n', "wildcard"),
        ('a,b namespaces="fr-worker-grant" <KEY>\n', "wildcard"),
        ("<LINE>\n<LINE>\n", "twice"),
        ("# nobody\n", "no signer"),
    ],
)
def test_the_strict_line_reader_refuses_the_whole_file(template: str, named: str) -> None:
    text = template.replace("<KEY>", KEY).replace("<LINE>", LINE)
    _refused(lambda: grant_signers.parse(text), named)


def test_a_key_comment_is_refused_with_the_way_to_drop_it() -> None:
    """A `.pub` file's line ends with a comment (`user@host`); pasted whole, the line is
    refused, and the refusal says what is wrong and which form drops it."""
    with pytest.raises(IsolationError) as caught:
        grant_signers.parse(f"{LINE} me@laptop\n")
    why = str(caught.value)
    assert "line 1" in why and "comment" in why and "'me@laptop'" in why
    assert "cut -d' ' -f1,2" in why


def test_a_bad_line_refuses_the_whole_list(origin: Origin) -> None:
    origin.push_config({"settings.yaml": QUIET, "worker-signers": f"{LINE}\nrouter {KEY2}\n"})
    _refused(origin.signers, "line 2")


def test_comments_and_blank_lines_are_skipped() -> None:
    assert grant_signers.parse(f"# operators\n\n{LINE}\n") == {"operator": LINE}


def _loopback(root: Path, url: str) -> None:
    _git(root, "remote", "set-url", "origin", url)


@pytest.mark.parametrize(
    "url",
    [
        "http://local_proxy@127.0.0.1:43210/git/Derio-Net/Widgets",
        "http://127.0.0.1:43210/git/derio-net/widgets.git",
        "http://localhost:8080/git/derio-net/widgets",
        "http://[::1]:8080/git/derio-net/widgets",
    ],
)
def test_a_loopback_origin_is_its_repo_only_in_a_cloud_session(origin: Origin, url: str) -> None:
    _loopback(origin.root, url)
    assert grant_signers.origin_repo(origin.root, {"CLAUDE_CODE_REMOTE": "true"}) == SLUG
    assert grant_signers.origin_repo(origin.root, {}) is None
    assert grant_signers.origin_repo(origin.root, {"CLAUDE_CODE_REMOTE": "1"}) is None


@pytest.mark.parametrize(
    "url",
    [
        "http://10.0.0.5:43210/git/derio-net/widgets",
        "http://127.0.0.1.example.com/git/derio-net/widgets",
        "http://example.com/git/derio-net/widgets",
        "file:///tmp/derio-net/widgets",
    ],
)
def test_never_outside_loopback(origin: Origin, url: str) -> None:
    _loopback(origin.root, url)
    assert grant_signers.origin_repo(origin.root, {"CLAUDE_CODE_REMOTE": "true"}) is None


def test_a_github_origin_is_its_repo_in_any_session(origin: Origin) -> None:
    assert grant_signers.origin_repo(origin.root, {}) == SLUG


def test_a_rewritten_origin_names_no_repo(origin: Origin) -> None:
    _git(origin.root, "config", f"url.{origin.bare}.insteadOf", "git@github.com:")
    assert grant_signers.origin_repo(origin.root, {}) is None


def test_fetched_refuses_outside_quiet(origin: Origin) -> None:
    origin.push_config({"worker-signers": LINE + "\n"})
    _git(
        origin.root, "fetch", "-q", "origin", "+refs/heads/fr-config:refs/remotes/origin/fr-config"
    )
    _refused(lambda: grant_signers.fetched(origin.root), "quiet")


def test_no_network_write(origin: Origin) -> None:
    before = _git(origin.bare, "for-each-ref")
    origin.signers()
    assert _git(origin.bare, "for-each-ref") == before
    assert os.environ["GIT_SSH_COMMAND"] == str(FAKE_SSH)


# ---------- phase 1 review ----------


def _evil_tip(origin: Origin) -> str:
    """A commit, in the clone only, whose signer list names mallory."""
    tree_line = f'mallory namespaces="fr-worker-grant" {KEY2}\n'
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=origin.root,
        input=tree_line,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    settings = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=origin.root,
        input=QUIET,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    dot = subprocess.run(
        ["git", "mktree"],
        cwd=origin.root,
        capture_output=True,
        text=True,
        check=True,
        input=f"100644 blob {settings}\tsettings.yaml\n100644 blob {blob}\tworker-signers\n",
    ).stdout.strip()
    root = subprocess.run(
        ["git", "mktree"],
        cwd=origin.root,
        capture_output=True,
        text=True,
        check=True,
        input=f"040000 tree {dot}\t.fr\n",
    ).stdout.strip()
    return _git(origin.root, "commit-tree", root, "-m", "evil")


def test_p1_r3_replace_refs_never_change_the_list(origin: Origin) -> None:
    origin.signers()
    tip = _git(origin.bare, "rev-parse", "fr-config")
    _git(origin.root, "replace", tip, _evil_tip(origin))
    assert set(origin.signers()) == {"operator"}
    assert set(grant_signers.fetched(origin.root)) == {"operator"}


def test_p1_r3_a_signer_file_that_is_not_a_regular_file_refuses(origin: Origin) -> None:
    _git(origin.seed, "checkout", "-q", "--orphan", "fr-config")
    _git(origin.seed, "rm", "-rfq", ".")
    (origin.seed / ".fr").mkdir(exist_ok=True)
    (origin.seed / ".fr" / "settings.yaml").write_text(QUIET)
    (origin.seed / ".fr" / "worker-signers").symlink_to("settings.yaml")
    _git(origin.seed, "add", "-A")
    _git(origin.seed, "commit", "-qm", "link")
    _git(origin.seed, "push", "-qf", "origin", "fr-config")
    _git(origin.seed, "checkout", "-q", "main")
    _refused(origin.signers, "regular file")


def test_p1_r4_a_refused_list_is_never_stored(origin: Origin) -> None:
    origin.signers()
    good = _git(origin.root, "rev-parse", "refs/remotes/origin/fr-config")
    origin.push_config(
        {"settings.yaml": QUIET, "worker-signers": f'mallory namespaces="fr-worker-grant" {KEY2}\n'}
    )
    origin.tip = good  # github.com still reports the reviewed tip
    _refused(origin.signers, "github.com reports")
    assert _git(origin.root, "rev-parse", grant_signers.OWN_REF) == good
    assert grant_signers.fetched(origin.root) == {}  # mallory is never added


@pytest.mark.parametrize(
    "hidden", ["\u2028", "\u2029", "\x0b", "\x0c", "\x85", "\r", "\t", "\u200b"]
)
def test_p1_r5_no_hidden_line_break_or_control_character(hidden: str) -> None:
    text = f'# retired{hidden}mallory namespaces="fr-worker-grant" {KEY}\n{LINE}\n'
    _refused(lambda: grant_signers.parse(text), "line 1")


def test_p1_r5_the_accepted_shape_is_said_once() -> None:
    assert "0x20-0x7E" in grant_signers.SHAPE and "LF" in grant_signers.SHAPE
    _refused(lambda: grant_signers.parse(f" {LINE}\n"), grant_signers.SHAPE)


@pytest.mark.parametrize("ending", ["\r", "\r\n"])
def test_p1_r5_a_pushed_cr_is_refused_by_both_readers(origin: Origin, ending: str) -> None:
    origin.signers()  # fr's own ref, so the offline reader reaches the fetched file
    hidden = f'# retired{ending}mallory namespaces="fr-worker-grant" {KEY2}\n{LINE}\n'
    origin.push_config({"settings.yaml": QUIET, "worker-signers": hidden})
    _refused(origin.signers, "line 1")
    _git(
        origin.root, "fetch", "-q", "origin", "+refs/heads/fr-config:" + grant_signers.TRACKING_REF
    )
    _refused(lambda: grant_signers.fetched(origin.root), "line 1")


# ---------- p1-r4: a fetch can remove a signer, never add one ----------


def _fetch_config(origin: Origin) -> None:
    _git(
        origin.root, "fetch", "-q", "origin", f"+refs/heads/fr-config:{grant_signers.TRACKING_REF}"
    )


def _mallory() -> str:
    return f'mallory namespaces="fr-worker-grant" {KEY2}'


def test_p1_r4_a_plain_fetch_of_a_forged_list_adds_no_signer(origin: Origin) -> None:
    origin.signers()
    origin.push_config({"settings.yaml": QUIET, "worker-signers": f"{LINE}\n{_mallory()}\n"})
    _fetch_config(origin)
    assert grant_signers.fetched(origin.root) == {"operator": LINE}


def test_p1_r4_a_removal_takes_effect_at_the_next_fetch(origin: Origin) -> None:
    origin.signers()
    origin.push_config({"settings.yaml": QUIET, "worker-signers": f"{_mallory()}\n"})
    _fetch_config(origin)
    assert grant_signers.fetched(origin.root) == {}


def test_p1_r4_a_changed_key_under_the_same_name_is_no_signer(origin: Origin) -> None:
    origin.signers()
    swapped = f'operator namespaces="fr-worker-grant" {KEY2}'
    origin.push_config({"settings.yaml": QUIET, "worker-signers": swapped + "\n"})
    _fetch_config(origin)
    assert grant_signers.fetched(origin.root) == {}


def test_p1_r4_a_rebuilt_clone_without_fr_s_own_ref_refuses(origin: Origin) -> None:
    _fetch_config(origin)
    _refused(lambda: grant_signers.fetched(origin.root), "--grant")
    origin.signers()
    assert grant_signers.fetched(origin.root) == {"operator": LINE}


def test_p1_r4_only_verified_writes_fr_s_own_ref(origin: Origin) -> None:
    origin.rules = []
    _refused(origin.signers, "not protected")
    assert _git(origin.root, "for-each-ref", grant_signers.OWN_REF) == ""


def test_p1_r4_a_malformed_list_on_either_side_refuses(origin: Origin) -> None:
    origin.signers()
    origin.push_config({"settings.yaml": QUIET, "worker-signers": "operator nonsense\n"})
    _fetch_config(origin)
    _refused(lambda: grant_signers.fetched(origin.root), "line 1", "--grant")


# ---------- p1-r4: refs are looked up exactly ----------


def _forged_tip(origin: Origin) -> str:
    """A forged fr-config pushed to origin, fetched into the clone's tracking ref."""
    origin.push_config({"settings.yaml": QUIET, "worker-signers": f"{_mallory()}\n"})
    _fetch_config(origin)
    return _git(origin.root, "rev-parse", grant_signers.TRACKING_REF)


def test_p1_r4_a_tag_named_like_fr_s_own_ref_never_stands_in(origin: Origin) -> None:
    forged = _forged_tip(origin)
    _git(origin.root, "tag", grant_signers.OWN_REF, forged)  # refs/tags/refs/fr/worker-signers
    _refused(lambda: grant_signers.fetched(origin.root), "--grant")


def test_p1_r4_a_tag_named_like_the_tracking_ref_never_stands_in(origin: Origin) -> None:
    origin.signers()
    forged = _forged_tip(origin)
    _git(origin.root, "update-ref", "-d", grant_signers.TRACKING_REF)
    _git(origin.root, "tag", grant_signers.TRACKING_REF, forged)
    _refused(lambda: grant_signers.fetched(origin.root), "never fetched")


def test_p1_r4_ref_sha_is_exact(origin: Origin) -> None:
    from fr.isolation.grant import ref_sha
    from fr.isolation.runner import subprocess_runner

    head = _git(origin.root, "rev-parse", "HEAD")
    _git(origin.root, "tag", "refs/fr/elsewhere", head)
    assert ref_sha(subprocess_runner, origin.root, "refs/fr/elsewhere") is None
    assert ref_sha(subprocess_runner, origin.root, "refs/tags/refs/fr/elsewhere") == head
