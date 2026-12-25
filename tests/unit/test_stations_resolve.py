"""The guarded read of `.fr/stations.yaml` and the merge over the shipped stations (spec
2026-12-batch-station-bindings R2, R3, R4).

Real git repos with local bare origins, built as tests/unit/test_config_degraded.py builds
them: a local origin is no forge repository, so under quiet it is not enforced by itself; an
enforced answer is a fake forge client serving the captured approved-ruleset reply.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import fr.git as fr_git
import pytest
from fr.config import degraded, protection, space, trust
from fr.config.degraded import usable_text
from fr.config.space import ConfigSpace, quiet_checkout
from fr.settings import SettingsError
from fr.stations.model import StationsError
from fr.stations.resolve import default_host_path, load_host, load_stations, space_name

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_config_protection_executors import SLUG, _quiet_with_config, _Rules

pytestmark = pytest.mark.own_artifacts

MINE = (
    "schema_version: 1\nstations:\n  developer:\n    requires: [git]\n"
    "  ops:\n    requires: [network]\n"
)
OTHER = "schema_version: 1\nstations:\n  developer:\n    requires: [git, browser]\n"
WHAT = "read the stations"


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    protection.forget()
    protection._CACHE.clear()
    space._OLD_NOTICED.clear()
    degraded._SAID.clear()


def _enforce(monkeypatch: pytest.MonkeyPatch) -> _Rules:
    client = _Rules()
    monkeypatch.setattr(protection, "_origin_slug", lambda _r: SLUG)
    monkeypatch.setattr(protection, "_default_client", lambda _s: client)
    return client


def _quiet(tmp_path: Path, text: str | None = MINE) -> Path:
    return _quiet_with_config(tmp_path, {} if text is None else {".fr/stations.yaml": text})


def _requires(root: Path, name: str = "developer") -> set[str]:
    return set(load_stations(root)[name].requires)


def _drop_worktree(root: Path) -> None:
    git(root, "worktree", "remove", "--force", str(quiet_checkout(root)))


def _push_to_origin(tmp_path: Path, text: str) -> None:
    """Move origin's fr-config on, from another clone: this checkout's copy is now behind."""
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr-config", str(tmp_path / "origin.git"), str(other))
    (other / ".fr" / "stations.yaml").write_text(text)
    git(other, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "on")
    git(other, "push", "-q", "origin", "fr-config")


# --- quiet ------------------------------------------------------------------------------


@pytest.mark.parametrize("worktree", [True, False], ids=["worktree", "no-worktree"])
def test_an_unprotected_branch_gives_the_shipped_stations_and_says_so_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], worktree: bool
) -> None:
    root = _quiet(tmp_path)
    if not worktree:
        _drop_worktree(root)
    assert _requires(root) == {"git", "tests", "scm"}
    assert "ops" not in load_stations(root)
    err = capsys.readouterr().err
    assert err.count("ignoring stations.yaml") == 1, err
    assert "not protected" in err and "the shipped one is used" in err


def test_an_unprotected_branch_is_asked_not_the_worktree_behind_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _quiet(tmp_path, None)
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr-config", str(tmp_path / "origin.git"), str(other))
    (other / ".fr" / "stations.yaml").write_text(MINE)
    git(other, "add", "-A")
    git(other, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "on")
    git(other, "push", "-q", "origin", "fr-config")
    git(root, "fetch", "-q", "origin", "fr-config:refs/remotes/origin/fr-config")
    assert "ops" not in load_stations(root)
    assert "ignoring stations.yaml in stations.yaml on origin/fr-config" in capsys.readouterr().err


def test_an_unprotected_branch_without_the_file_names_the_worktrees_copy_as_unreviewed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _quiet(tmp_path, None)
    (quiet_checkout(root) / ".fr" / "stations.yaml").write_text(MINE)
    assert "ops" not in load_stations(root)
    assert "is not on the fetched tip" in capsys.readouterr().err


@pytest.mark.parametrize("worktree", [True, False], ids=["worktree", "no-worktree"])
def test_a_protected_branch_is_read_at_the_fetched_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worktree: bool
) -> None:
    root = _quiet(tmp_path)
    client = _enforce(monkeypatch)
    if worktree:
        (quiet_checkout(root) / ".fr" / "stations.yaml").write_text(OTHER)  # uncommitted
    else:
        _drop_worktree(root)
    assert _requires(root) == {"git"} and "ops" in load_stations(root)
    assert client.asked == [(SLUG, "fr-config")]


def test_a_checkout_behind_origin_reads_what_origin_has_now(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _quiet(tmp_path)
    _enforce(monkeypatch)
    _push_to_origin(tmp_path, OTHER)
    assert _requires(root) == {"git", "browser"}


def test_a_failed_fetch_refuses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _quiet(tmp_path)
    _enforce(monkeypatch)
    git(root, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    monkeypatch.setattr(degraded, "_origin_lacks_branch", lambda _s: False)
    with pytest.raises(protection.UncheckedTipError):
        load_stations(root)


def test_an_unreadable_protection_answer_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Down:
        def branch_rules(self, repo: str, branch: str) -> object:
            raise RuntimeError("connection reset")

    root = _quiet(tmp_path)
    monkeypatch.setattr(protection, "_origin_slug", lambda _r: SLUG)
    monkeypatch.setattr(protection, "_default_client", lambda _s: _Down())
    with pytest.raises(
        protection.ProtectionReadError, match="fr will not read the repo.s stations"
    ):
        load_stations(root)


@pytest.mark.s1_open  # a quiet repo with no fetched fr-config: the transition window (R10)
def test_a_branch_never_fetched_whose_origin_cannot_answer_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not fetched, and `ls-remote` fails: unknown is not absent."""
    root = _quiet(tmp_path)
    _enforce(monkeypatch)
    git(root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    git(root, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    with pytest.raises(protection.UncheckedTipError):
        load_stations(root)


@pytest.mark.s1_open  # a quiet repo with no fr-config yet: the transition window (R10)
def test_a_branch_known_absent_gives_the_shipped_stations_silently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _quiet(tmp_path)
    _enforce(monkeypatch)
    git(root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    git(tmp_path / "origin.git", "update-ref", "-d", "refs/heads/fr-config")
    assert _requires(root) == {"git", "tests", "scm"}
    assert "ignoring" not in capsys.readouterr().err


def test_an_owner_grant_reads_the_granted_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _quiet(tmp_path)
    where = quiet_checkout(root)
    (where / ".fr" / "stations.yaml").write_text(OTHER)
    git(where, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "g")
    sha = git(where, "rev-parse", "HEAD").strip()
    (where / ".fr" / "stations.yaml").write_text(MINE)  # the worktree moved on: not granted
    monkeypatch.setattr(trust, "snapshot", lambda _s, **_k: SimpleNamespace(sha=sha))
    assert _requires(root) == {"git", "browser"}


def test_an_owner_grant_without_the_file_names_the_worktrees_copy_as_unreviewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _quiet(tmp_path, None)
    where = quiet_checkout(root)
    sha = git(where, "rev-parse", "HEAD").strip()
    (where / ".fr" / "stations.yaml").write_text(MINE)
    monkeypatch.setattr(trust, "snapshot", lambda _s, **_k: SimpleNamespace(sha=sha))
    assert "ops" not in load_stations(root)
    assert "is not on the fetched tip" in capsys.readouterr().err


def test_a_tip_without_the_file_gives_the_shipped_stations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _quiet(tmp_path, None)
    _enforce(monkeypatch)
    (quiet_checkout(root) / ".fr" / "stations.yaml").write_text(MINE)  # never committed
    assert _requires(root) == {"git", "tests", "scm"}
    assert "not on the fetched tip" in capsys.readouterr().err


def test_a_malformed_file_on_a_protected_tip_names_the_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _quiet(tmp_path, "schema_version: 1\nstations:\n  developer: {limit: 0}\n")
    _enforce(monkeypatch)
    with pytest.raises(StationsError, match=r"stations\.yaml on origin/fr-config: `stations"):
        load_stations(root)


# --- stealth ----------------------------------------------------------------------------


def _stealth(tmp_path: Path) -> ConfigSpace:
    track = tmp_path / "track.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main-config", str(track))
    seed = tmp_path / "seed"
    git(tmp_path, "init", "-q", "-b", "main-config", str(seed))
    (seed / "local--work" / ".fr").mkdir(parents=True)
    (seed / "local--work" / ".fr" / "stations.yaml").write_text(MINE)
    git(seed, "add", "-A")
    git(seed, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "seed")
    git(seed, "remote", "add", "origin", str(track))
    git(seed, "push", "-q", "origin", "main-config")
    clone = tmp_path / "stealth--track--main-config"
    git(tmp_path, "clone", "-q", "-b", "main-config", str(track), str(clone))
    return ConfigSpace(
        "stealth", clone / "local--work" / ".fr", clone, tmp_path, "origin/main-config",
        "local--work/.fr", f"{track}@main",
    )  # fmt: skip


def test_under_stealth_an_unprotected_branch_gives_none_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert usable_text(_stealth(tmp_path), "stations", WHAT) is None
    assert "ignoring stations.yaml" in capsys.readouterr().err


def test_under_stealth_a_protected_branch_is_read_at_the_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _stealth(tmp_path)
    monkeypatch.setattr(protection, "_target", lambda s: ("example-org/track", "main-config"))
    monkeypatch.setattr(protection, "_default_client", lambda s: _Rules())
    (found.dir / "stations.yaml").write_text(OTHER)  # uncommitted: never read
    assert usable_text(found, "stations", WHAT) == MINE


def test_under_stealth_a_missing_clone_is_not_a_missing_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _stealth(tmp_path)
    monkeypatch.setattr(protection, "_target", lambda s: ("example-org/track", "main-config"))
    monkeypatch.setattr(protection, "_default_client", lambda s: _Rules())
    shutil.rmtree(found.checkout)
    with pytest.raises(SettingsError, match="does not exist"):
        usable_text(found, "stations", WHAT)


def test_under_stealth_an_unprotected_branch_with_no_clone_says_it_cannot_tell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    found = _stealth(tmp_path)
    shutil.rmtree(found.checkout)
    assert usable_text(found, "stations", WHAT) is None
    said = capsys.readouterr().err
    assert "cannot tell whether origin/main-config holds stations.yaml" in said
    assert "ignoring" not in said


def test_every_configuration_file_moves_to_the_configuration_branch() -> None:
    """A file `SPACE_FILES` names and the mover does not carry is lost by a move to quiet."""
    from fr.config.migrate import quiet_carries

    left = {f for f in space.SPACE_FILES.values() if not quiet_carries(f)}
    assert left == {"settings.yaml"}, "the switch, which the move carries itself"


def test_under_stealth_a_branch_the_tracking_repo_lacks_declares_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    found = _stealth(tmp_path)
    shutil.rmtree(found.checkout)
    git(tmp_path / "track.git", "update-ref", "-d", "refs/heads/main-config")
    assert usable_text(found, "stations", WHAT) is None
    assert capsys.readouterr().err == ""


def test_under_stealth_a_tracking_repo_that_cannot_answer_is_not_a_missing_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    found = _stealth(tmp_path)
    shutil.rmtree(found.checkout)
    shutil.rmtree(tmp_path / "track.git")
    assert usable_text(found, "stations", WHAT) is None
    assert "cannot tell whether origin/main-config holds" in capsys.readouterr().err
    monkeypatch.setattr(protection, "_target", lambda s: ("example-org/track", "main-config"))
    monkeypatch.setattr(protection, "_default_client", lambda s: _Rules())
    with pytest.raises(SettingsError, match="does not exist"):
        usable_text(found, "stations", WHAT)


def test_under_stealth_a_missing_clone_is_not_a_profile_file_that_declares_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.config.degraded import read_profiles

    found = _stealth(tmp_path)
    shutil.rmtree(found.checkout)
    cfg = found.file("profiles.yaml")
    with pytest.raises(SettingsError, match="does not exist"):
        read_profiles(found, cfg)
    assert read_profiles(found, cfg, unknown_ok=True) == {}
    assert "reading no profile declarations" in capsys.readouterr().err
    git(tmp_path / "track.git", "update-ref", "-d", "refs/heads/main-config")
    protection.forget()  # the tracking repo is asked once per command
    assert read_profiles(found, cfg) == {}


def test_under_stealth_the_space_is_the_tracking_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def under(tracking: str) -> str | None:
        found = ConfigSpace("stealth", tmp_path, tmp_path, tmp_path, "origin/x", ".fr", tracking)
        monkeypatch.setattr(space, "config_space", lambda _root: found)
        return space_name(tmp_path)

    assert under("git@example.com:example-org/track.git@main") == "example-org/track@main"
    assert under("https://example.com/example-org/track@feat/x") == "example-org/track@feat/x"
    assert under(f"{tmp_path}/track.git@main") is None


# --- repo -------------------------------------------------------------------------------


def test_under_repo_the_checkouts_file_is_read_and_merged_over_the_shipped(
    tmp_path: Path,
) -> None:
    root = make_repo(tmp_path)
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "stations.yaml").write_text(MINE)
    stations = load_stations(root)
    assert set(stations["developer"].requires) == {"git"}  # replaced whole
    assert set(stations["ops"].requires) == {"network"}  # added
    assert set(stations["reviewer"].requires) == {"git", "tests"}  # kept
    assert {"product-owner", "architect", "engine"} <= set(stations)


@pytest.mark.parametrize("present", [False, True], ids=["no-file", "product-file"])
@pytest.mark.parametrize("how", [["--single-branch"], ["--depth", "1"]], ids=["single", "shallow"])
def test_under_repo_a_clone_that_may_lack_the_branch_refuses(
    tmp_path: Path, how: list[str], present: bool
) -> None:
    make_repo(tmp_path)
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", *how, f"file://{tmp_path / 'origin.git'}", str(clone))
    if present:
        (clone / ".fr").mkdir()
        (clone / ".fr" / "stations.yaml").write_text(MINE)
    with pytest.raises(SettingsError, match="may lack the branch"):
        load_stations(clone)


@pytest.mark.parametrize("setting", [None, "prune", "fetch"])
def test_a_quiet_repo_cloned_under_another_remote_name_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str | None
) -> None:
    """A user-level `remote.origin.*` setting makes `git remote` list an origin with no URL."""
    _quiet(tmp_path)
    if setting is not None:
        value = {"prune": "true", "fetch": "+refs/pull/*/head:refs/remotes/origin/pr/*"}[setting]
        config = tmp_path / "gitconfig"
        config.write_text(f'[remote "origin"]\n\t{setting} = {value}\n')
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "-o", "upstream", str(tmp_path / "origin.git"), str(clone))
    (clone / ".fr").mkdir(exist_ok=True)
    (clone / ".fr" / "stations.yaml").write_text(MINE)
    with pytest.raises(SettingsError, match="git remote rename upstream origin"):
        load_stations(clone)


def test_with_several_remotes_the_fix_names_none_of_them_as_the_one(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    git(root, "remote", "rename", "origin", "upstream")
    git(root, "remote", "add", "fork", str(tmp_path / "fork.git"))
    with pytest.raises(SettingsError, match="there is fork, upstream") as err:
        load_stations(root)
    assert "rename <the remote that holds this repo> origin" in str(err.value)


def _failing_git(monkeypatch: pytest.MonkeyPatch, *args: str) -> None:
    """`git <args> …` exits 128; every other call is git's own."""
    from subprocess import CompletedProcess

    real = fr_git.git_answer

    def answer(root: Path, *asked: str, **kw: object) -> CompletedProcess[str]:
        if asked[: len(args)] == args:
            return CompletedProcess(asked, 128, "", "fatal: bad config line 3")
        return real(root, *asked, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(fr_git, "git_answer", answer)


def test_a_remote_list_git_cannot_read_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    _failing_git(monkeypatch, "config", "--get-regexp")
    with pytest.raises(SettingsError, match="cannot say whether this clone may lack"):
        load_stations(root)


def test_an_origin_git_cannot_read_is_not_a_repo_without_a_forge_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    _failing_git(monkeypatch, "remote", "get-url")
    with pytest.raises(StationsError, match="cannot read this repo's origin.*bad config line"):
        space_name(root)
    monkeypatch.undo()
    git(root, "remote", "remove", "origin")
    assert space_name(root) is None


def test_a_markers_tracking_repo_never_becomes_a_git_option(tmp_path: Path) -> None:
    """The ref comes from the checkout's own `.fr-isolation`: `--upload-pack=` runs a command."""
    ran = tmp_path / "ran"
    found = ConfigSpace(
        "stealth", tmp_path / "gone" / ".fr", tmp_path / "gone", tmp_path, "origin/main-config",
        ".fr", f"--upload-pack=touch {ran};false@main",
    )  # fmt: skip
    with pytest.raises(SettingsError, match="name the tracking repo"):
        usable_text(found, "stations", WHAT)
    assert not ran.exists()


def test_a_relative_tracking_path_never_becomes_a_clone_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`./--x` passes `parse_ref` and loses its `./` on the way to git."""
    from fr.placement import stealth

    # With the repo read as an option, git takes this path for the repo, and a `:` in it (as
    # in the real path, which holds the ref's text) is what makes it run the program.
    monkeypatch.setattr(stealth, "worktree_path", lambda root, ref: tmp_path / "x" / "a:b")
    ran = tmp_path / "ran"
    ref = stealth.parse_ref(f"./--upload-pack=touch {ran};:@main")
    with pytest.raises(SettingsError, match="cannot clone"):
        stealth.ensure_worktree(tmp_path, ref)
    assert not ran.exists()


def test_gits_own_error_never_prints_a_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from subprocess import CompletedProcess

    from fr.placement import stealth

    text = "fatal: could not read Password for 'https://ghp_FAKE@example.com': prompts disabled"
    monkeypatch.setattr(stealth, "network", lambda argv, cwd: CompletedProcess(argv, 128, "", text))
    with pytest.raises(SettingsError, match="could not read Password") as err:
        stealth._remote_has(
            stealth.StealthRef("https://ghp_FAKE@example.com/a/b", "main"), tmp_path
        )
    assert "ghp_FAKE" not in str(err.value)


def test_no_message_prints_the_tracking_repos_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    found = ConfigSpace(
        "stealth", tmp_path / "gone" / ".fr", tmp_path / "gone", tmp_path, "origin/main-config",
        ".fr", "https://me:ghp_FAKE@127.0.0.1:9/me/track.git@main",
    )  # fmt: skip
    monkeypatch.setattr(protection, "protection_of", lambda _s, *_a: object())
    with pytest.raises(SettingsError) as err:
        usable_text(found, "stations", WHAT)
    said = str(err.value) + capsys.readouterr().err
    assert "`tracking.ref` in the workspace's `.fr-isolation`" in said and "unreachable" in said
    assert "ghp_FAKE" not in said


def test_a_repo_with_no_remote_reads_its_own_file(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    git(root, "remote", "remove", "origin")
    (root / ".fr").mkdir()
    (root / ".fr" / "stations.yaml").write_text(MINE)
    assert "ops" in load_stations(root)


def test_under_repo_an_undecodable_file_refuses(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "stations.yaml").write_bytes(b"\xff\xfe")
    with pytest.raises(SettingsError, match="unusable"):
        load_stations(root)


def test_under_repo_no_file_is_the_shipped_five(tmp_path: Path) -> None:
    stations = load_stations(make_repo(tmp_path))
    assert set(stations) == {"product-owner", "architect", "developer", "reviewer", "engine"}


# --- the host file and the space ---------------------------------------------------------


def test_the_host_file_lives_beside_fr_s_other_host_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert default_host_path() == tmp_path / "xdg" / "fr" / "hosts.yaml"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert default_host_path() == tmp_path / "home" / ".config" / "fr" / "hosts.yaml"


def test_no_host_file_is_none_and_an_unreadable_one_refuses(tmp_path: Path) -> None:
    assert load_host(tmp_path / "absent.yaml") is None
    (tmp_path / "dir.yaml").mkdir()
    with pytest.raises(StationsError, match="cannot be read"):
        load_host(tmp_path / "dir.yaml")


def test_the_space_is_the_origin_slug(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    git(root, "remote", "set-url", "origin", "git@github.com:example-org/demo.git")
    assert space_name(root) == "example-org/demo"


@pytest.mark.parametrize(
    ("base", "short", "url"),
    [
        ("git@github.com:example-org/", "work:", "work:demo"),
        ("https://github.com/", "gh/", "gh/example-org/demo"),
    ],
)
def test_the_space_is_the_origin_git_uses(tmp_path: Path, base: str, short: str, url: str) -> None:
    root = make_repo(tmp_path)
    git(root, "config", f"url.{base}.insteadOf", short)
    git(root, "remote", "set-url", "origin", url)
    assert space_name(root) == "example-org/demo"


@pytest.mark.parametrize(
    "url", ["../example-org/demo.git", "file:///srv/example-org/demo.git", "/srv/example-org/demo"]
)
def test_a_local_origin_has_no_space(tmp_path: Path, url: str) -> None:
    root = make_repo(tmp_path)
    git(root, "remote", "set-url", "origin", url)
    assert space_name(root) is None
