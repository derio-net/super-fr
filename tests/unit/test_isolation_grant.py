"""The worker grant (spec 2026-12-batch-cloud-worker-adoption R1, R3, R7).

Every key here is a throwaway ed25519 key made by `ssh-keygen` in tmp_path: nothing signed
in these tests can authorize anything anywhere else.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from fr.isolation import grant
from fr.isolation.grant import Facts, Grant, GrantError, Request, SignedGrant

NOW = 1_800_000_000
REV = "a" * 40
CHECKOUT = Path("/home/user/widgets")


def _key(where: Path, name: str = "k") -> Path:
    key = where / name
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(key)], check=True
    )
    return key


def _line(name: str, key: Path) -> str:
    kind, blob = key.with_suffix(".pub").read_text().split()[:2]
    return f'{name} namespaces="fr-worker-grant" {kind} {blob}'


@pytest.fixture
def key(tmp_path: Path) -> Path:
    return _key(tmp_path)


@pytest.fixture
def signers(key: Path) -> dict[str, str]:
    return {"operator": _line("operator", key)}


def _request(**kw: str) -> Request:
    base = {
        "session": "cse_abc",
        "repo": "derio-net/widgets",
        "checkout": str(CHECKOUT),
        "revision": REV,
        "branch": "feat/x",
    }
    base.update(kw)
    return Request(**base)


def _facts(**kw: object) -> Facts:
    base: dict[str, object] = {
        "session": "abc",
        "repo": "derio-net/widgets",
        "checkout": CHECKOUT,
        "linked": False,
        "branch": "feat/x",
        "head": "b" * 40,
        "descends": lambda rev: rev == REV,
    }
    base.update(kw)
    return Facts(**base)  # type: ignore[arg-type]


def _signed(key: Path, *, hours: int = 24, issued: int = NOW, **kw: str) -> SignedGrant:
    g = Grant.issue(_request(**kw), hours=hours, now=issued)
    return grant.sign_text(g.text, key, "operator")


def _signed_text(key: Path, text: str, namespace: str = grant.NAMESPACE) -> SignedGrant:
    done = subprocess.run(
        ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", namespace],
        input=text,
        capture_output=True,
        text=True,
        check=True,
    )
    return SignedGrant(text=text, signer="operator", signature=done.stdout)


# ---------- the values and their two encodings ----------


def test_the_signed_text_is_sorted_compact_json(key: Path) -> None:
    g = Grant.issue(_request(), hours=24, now=NOW)
    assert g.text == json.dumps(json.loads(g.text), sort_keys=True, separators=(",", ":"))
    assert not g.text.endswith("\n")
    assert g.expires - g.issued == 24 * 3600
    assert (g.v, g.role) == (1, "worker")


def test_a_signed_grant_round_trips_through_the_word(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    word = grant.encode(signed)
    assert word.startswith("fr-worker-grant:") and " " not in word and "\n" not in word
    assert grant.decode(word) == signed
    assert grant.problem(grant.decode(word), _facts(), signers, NOW + 60) is None


def test_a_signed_grant_round_trips_through_the_marker(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    held = json.loads(json.dumps({"grant": signed.marker()}))["grant"]
    assert set(held) == {"text", "signer", "signature"}
    assert all(isinstance(v, str) for v in held.values())
    assert SignedGrant.from_marker(held) == signed


def test_a_request_round_trips_through_its_word() -> None:
    req = _request()
    assert Request.from_word(req.word()) == req
    readable = req.readable()
    for value in ("cse_abc", "derio-net/widgets", str(CHECKOUT), REV, "feat/x"):
        assert value in readable


@pytest.mark.parametrize("word", ["", "fr-worker-grant:", "fr-worker-grant:!!", "nope:abc"])
def test_a_word_that_does_not_decode_is_refused(word: str) -> None:
    with pytest.raises(GrantError):
        grant.decode(word)


# ---------- the text is verified as received ----------


def _reworded(signed: SignedGrant, text: str) -> SignedGrant:
    return replace(signed, text=text)


def test_reordered_json_of_the_same_fields_fails(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    fields = json.loads(signed.text)
    reordered = json.dumps(dict(reversed(list(fields.items()))), separators=(",", ":"))
    why = grant.problem(_reworded(signed, reordered), _facts(), signers, NOW)
    assert why is not None


def test_respaced_json_of_the_same_fields_fails(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    respaced = json.dumps(json.loads(signed.text), sort_keys=True)
    assert grant.problem(_reworded(signed, respaced), _facts(), signers, NOW) is not None


def test_a_non_canonical_text_is_refused_even_when_signed(
    key: Path, signers: dict[str, str]
) -> None:
    text = json.dumps(json.loads(_signed(key).text), sort_keys=True)  # spaces after separators
    why = grant.problem(_signed_text(key, text), _facts(), signers, NOW)
    assert why is not None and "canonical" in why


def test_a_changed_text_is_refused(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    changed = signed.text.replace("feat/x", "feat/y")
    why = grant.problem(_reworded(signed, changed), _facts(branch="feat/y"), signers, NOW)
    assert why is not None and "signature" in why


# ---------- each mismatch is named ----------


def test_an_unlisted_signer_is_named(key: Path, tmp_path: Path) -> None:
    other = _key(tmp_path, "other")
    signed = _signed(key)
    why = grant.problem(signed, _facts(), {"someone": _line("someone", other)}, NOW)
    assert why is not None and "operator" in why and "not listed" in why


def test_a_listed_name_with_another_key_fails_the_signature(key: Path, tmp_path: Path) -> None:
    other = _key(tmp_path, "other")
    why = grant.problem(_signed(key), _facts(), {"operator": _line("operator", other)}, NOW)
    assert why is not None and "signature" in why


def test_two_signers_both_work(key: Path, tmp_path: Path) -> None:
    router = _key(tmp_path, "router")
    listed = {"operator": _line("operator", key), "router": _line("router", router)}
    g = Grant.issue(_request(), hours=24, now=NOW)
    assert grant.problem(grant.sign_text(g.text, key, "operator"), _facts(), listed, NOW) is None
    assert grant.problem(grant.sign_text(g.text, router, "router"), _facts(), listed, NOW) is None


def test_a_signature_for_another_namespace_is_named(key: Path, signers: dict[str, str]) -> None:
    text = Grant.issue(_request(), hours=24, now=NOW).text
    why = grant.problem(_signed_text(key, text, "git"), _facts(), signers, NOW)
    assert why is not None and "namespace" in why and "git" in why


def _fields() -> dict[str, object]:
    return json.loads(Grant.issue(_request(), hours=24, now=NOW).text)


def _canonical(fields: dict[str, object]) -> str:
    return json.dumps(fields, sort_keys=True, separators=(",", ":"))


@pytest.mark.parametrize(
    ("change", "named"),
    [
        (lambda f: f.pop("branch"), "branch"),
        (lambda f: f.update(extra="x"), "extra"),
        (lambda f: f.update(issued=str(NOW)), "issued"),
        (lambda f: f.update(v=True), "v"),
        (lambda f: f.update(revision="HEAD"), "revision"),
        (lambda f: f.update(checkout="relative/path"), "checkout"),
        (lambda f: f.update(repo="not a repo"), "repo"),
        (lambda f: f.update(role="driver"), "role"),
        (lambda f: f.update(v=2), "v"),
    ],
)
def test_a_missing_unknown_or_mistyped_field_is_named(
    key: Path, signers: dict[str, str], change: object, named: str
) -> None:
    fields = _fields()
    change(fields)  # type: ignore[operator]
    why = grant.problem(_signed_text(key, _canonical(fields)), _facts(), signers, NOW)
    assert why is not None and named in why


def test_a_life_above_72_hours_is_refused(key: Path, signers: dict[str, str]) -> None:
    fields = _fields()
    fields["expires"] = NOW + 72 * 3600 + 1
    why = grant.problem(_signed_text(key, _canonical(fields)), _facts(), signers, NOW)
    assert why is not None and "72" in why


def test_issue_refuses_a_life_above_72_hours_or_none() -> None:
    for hours in (0, 73):
        with pytest.raises(GrantError):
            Grant.issue(_request(), hours=hours, now=NOW)


def test_an_expired_grant_is_refused(key: Path, signers: dict[str, str]) -> None:
    why = grant.problem(_signed(key), _facts(), signers, NOW + 24 * 3600)
    assert why is not None and "expired" in why


def test_a_grant_issued_more_than_5_minutes_ahead_is_refused(
    key: Path, signers: dict[str, str]
) -> None:
    assert grant.problem(_signed(key, issued=NOW + 300), _facts(), signers, NOW) is None
    why = grant.problem(_signed(key, issued=NOW + 301), _facts(), signers, NOW)
    assert why is not None and "future" in why


@pytest.mark.parametrize(
    ("facts", "named"),
    [
        ({"session": "other"}, "session"),
        ({"session": None}, "Cloud session"),
        ({"repo": "derio-net/other"}, "repo"),
        ({"repo": None}, "origin"),
        ({"checkout": Path("/elsewhere")}, "checkout"),
        ({"linked": True}, "linked worktree"),
    ],
)
def test_an_authority_mismatch_is_named(
    key: Path, signers: dict[str, str], facts: dict[str, object], named: str
) -> None:
    signed = _signed(key)
    assert grant.authority(signed, _facts(**facts), signers, NOW) is not None
    why = grant.problem(signed, _facts(**facts), signers, NOW)
    assert why is not None and named in why


def test_no_ssh_keygen_is_named(
    key: Path, signers: dict[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    signed = _signed(key)
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    why = grant.problem(signed, _facts(), signers, NOW)
    assert why is not None and "ssh-keygen" in why


def test_cse_and_session_prefixes_are_one_session(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key, session="cse_abc")
    for current in ("abc", "cse_abc", "session_abc"):
        assert grant.problem(signed, _facts(session=current), signers, NOW) is None
    assert grant.same_session("session_x", "cse_x")


# ---------- drift is answered apart from authority ----------


def test_another_branch_is_drift_not_authority(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    facts = _facts(branch="feat/other")
    assert grant.authority(signed, facts, signers, NOW) is None
    why = grant.drift(Grant.parse(signed.text), facts)
    assert why is not None and "feat/x" in why and "feat/other" in why
    assert grant.problem(signed, facts, signers, NOW) == why


def test_a_head_that_does_not_descend_is_drift(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    facts = _facts(descends=lambda rev: False)
    assert grant.authority(signed, facts, signers, NOW) is None
    assert "descend" in (grant.drift(Grant.parse(signed.text), facts) or "")


def test_an_ancestry_fr_cannot_tell_is_drift(key: Path, signers: dict[str, str]) -> None:
    signed = _signed(key)
    why = grant.drift(Grant.parse(signed.text), _facts(descends=lambda rev: None))
    assert why is not None and "cannot tell" in why


def test_a_detached_head_is_not_branch_drift(key: Path) -> None:
    g = Grant.parse(_signed(key).text)
    assert grant.drift(g, _facts(branch=None)) is None


# ---------- facts: what git and the environment say ----------


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _repo(tmp_path: Path, origin: str) -> Path:
    repo = tmp_path / "widgets"
    subprocess.run(["git", "init", "-q", "-b", "feat/x", str(repo)], check=True)
    _git(
        repo,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "a",
    )
    _git(repo, "remote", "add", "origin", origin)
    return repo


def test_facts_read_the_checkout(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "https://github.com/Derio-Net/Widgets.git")
    env = {"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_REMOTE_SESSION_ID": "session_abc"}
    f = grant.facts(repo, env)
    head = _git(repo, "rev-parse", "HEAD")
    assert (f.session, f.repo, f.checkout, f.linked, f.branch, f.head) == (
        "abc",
        "derio-net/widgets",
        repo.resolve(),
        False,
        "feat/x",
        head,
    )
    assert f.descends(head) is True
    assert f.descends("c" * 40) is None  # no such commit: fr cannot tell


def test_facts_outside_a_cloud_session_name_no_session(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "https://github.com/derio-net/widgets")
    assert grant.facts(repo, {"CLAUDE_CODE_REMOTE_SESSION_ID": "cse_abc"}).session is None
    assert grant.facts(repo, {"CLAUDE_CODE_REMOTE": "true"}).session is None


def test_facts_see_a_linked_worktree_and_a_detached_head(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "https://github.com/derio-net/widgets")
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "--detach", str(linked))
    f = grant.facts(linked, {})
    assert f.linked is True and f.branch is None


def test_a_proxied_origin_names_its_last_two_segments(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "http://local_proxy@127.0.0.1:43210/git/Derio-Net/Widgets")
    assert grant.facts(repo, {"CLAUDE_CODE_REMOTE": "true"}).repo == "derio-net/widgets"


# ---------- phase 1 review ----------


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/x/derio-net/widgets",
        "git@gitlab.com:derio-net/widgets.git",
        "http://local_proxy@127.0.0.1:43210/git/derio-net/widgets",  # outside a Cloud session
    ],
)
def test_p1_r7_facts_use_the_strict_origin_rule(tmp_path: Path, url: str) -> None:
    repo = _repo(tmp_path, url)
    env = {} if "127.0.0.1" in url else {"CLAUDE_CODE_REMOTE": "true"}
    assert grant.facts(repo, env).repo is None


def test_p1_r13_a_tag_named_like_the_branch_still_names_it(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "https://github.com/derio-net/widgets")
    _git(repo, "tag", "feat/x")
    assert grant.facts(repo, {}).branch == "feat/x"


def test_p1_r3_ancestry_ignores_replace_refs(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "https://github.com/derio-net/widgets")
    first = _git(repo, "rev-parse", "HEAD")
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    _git(repo, *ident, "commit", "-q", "--allow-empty", "-m", "b")
    head = _git(repo, "rev-parse", "HEAD")
    orphan = _git(repo, *ident, "commit-tree", f"{head}^{{tree}}", "-m", "fake")
    _git(repo, "replace", head, orphan)  # HEAD now "has no parent" through the replacement
    assert grant.facts(repo, {}).descends(first) is True


@pytest.mark.parametrize("body", ["[" * 100000 + "]" * 100000, "A" * 70000])
def test_p1_r14_a_hostile_word_is_a_grant_error(body: str) -> None:
    import base64

    word = grant.WORD_PREFIX + base64.urlsafe_b64encode(body.encode()).decode()
    with pytest.raises(GrantError):
        grant.decode(word)


@pytest.mark.parametrize(
    "checkout",
    [
        "/home/user/widgets" + " " * 60 + "revision: abc",
        "/home/user/widgets\u2028revision: abc".encode().decode("unicode_escape"),
        "/home/user/wid\u200bgets".encode().decode("unicode_escape"),
        "/home/user/../root",
        "/home/user/widgets/",
        "//home/user/widgets",
    ],
)
def test_p1_r15_a_checkout_that_could_imitate_other_fields_is_refused(checkout: str) -> None:
    with pytest.raises(GrantError, match="checkout"):
        _request(checkout=checkout)


def test_p1_r16_printed_commands_are_shell_quoted() -> None:
    import shlex

    req = _request(branch="x;id>$HOME", session="cse_a;b")
    text = grant.request_text(req)
    assert f"--branch {shlex.quote('x;id>$HOME')} --grant" in text  # the worker's own `up`
    assert "--branch x;id" not in text
    g = Grant.issue(req, hours=1, now=NOW)
    why = grant.drift(g, _facts(branch="main"))
    assert why is not None and shlex.quote("x;id>$HOME") in why


def _sign_line(text: str) -> str:
    return next(line.strip() for line in text.splitlines() if "grant sign" in line)


def test_l_security_r1_the_sign_command_leaves_session_and_branch_to_the_operator() -> None:
    """The operator names the session and branch from their own launch: a command filled in
    from the request would compare the request with itself (R5)."""
    req = _request(branch="main", session="cse_worker7")
    line = _sign_line(grant.request_text(req))
    assert f"--request {req.word()}" in line
    assert "--session '<the session you started>'" in line
    assert "--branch '<the branch you launched>'" in line
    assert "worker7" not in line and "main" not in line
    assert "from YOUR launch, not from this text" in grant.request_text(req)


def test_l_security_r1_the_printed_sign_command_is_harmless_pasted_unchanged(
    tmp_path: Path,
) -> None:
    """Each placeholder is quoted: no `<...>` is read as a redirection by a shell."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    seen = tmp_path / "argv"
    fake = bin_dir / "fr"
    fake.write_text(f'#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done > "{seen}"\n')
    fake.chmod(0o755)
    work = tmp_path / "work"
    work.mkdir()
    line = _sign_line(grant.request_text(_request()))
    done = subprocess.run(
        ["/bin/sh", "-c", line],
        cwd=work,
        env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert list(work.iterdir()) == []
    argv = seen.read_text().splitlines()
    assert "<the session you started>" in argv and "<the branch you launched>" in argv
