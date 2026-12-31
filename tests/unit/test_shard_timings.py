"""`scripts/shard_timings.py`: a green queue run's sealed timings, whether `main` stores
them, and which file a plan splits by (spec 2026-12-batch-ci-reliability R1-R4).

The shard files are cut from a real queue run (`tests/fixtures/shard_timings/README.md`).
Nothing here reads this checkout's git state: the committed file's repo is under `tmp_path`.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import shard_timings  # noqa: E402

FIXTURE = REPO / "tests" / "fixtures" / "shard_timings"
RUN_DIR = FIXTURE / "run-52889289214"
RUN = 52889289214
SHA = "622cdfeb03d474521e17b5d8b5a697dc5e789dba"
NOW = datetime(2026, 12, 31, 3, 7, tzinfo=UTC)
ENV = {
    "GITHUB_RUN_ID": str(RUN),
    "GITHUB_RUN_ATTEMPT": "1",
    "GITHUB_SHA": SHA,
    "GITHUB_EVENT_NAME": "push",
    "GITHUB_REF": "refs/heads/fr-queue/s-f7ea4061/slot-1",
}


def _shards(*numbers: int) -> dict[str, dict[str, float]]:
    paths = [RUN_DIR / f"durations-shard-{n}" / "shard-durations.json" for n in numbers]
    return {str(p): json.loads(p.read_text()) for p in paths}


# ── Task 1: seal (R1) ─────────────────────────────────────────────────────


def test_seal_wraps_two_shards_in_the_envelope() -> None:
    shards = _shards(1, 2)
    sealed = shard_timings.seal(shards, ENV, NOW)
    assert set(sealed) == {
        "schema",
        "run",
        "attempt",
        "sha",
        "event",
        "ref",
        "measured_at",
        "tests",
        "durations",
    }
    assert sealed["schema"] == 1
    assert (sealed["run"], sealed["attempt"], sealed["sha"]) == (RUN, 1, SHA)
    assert (sealed["event"], sealed["ref"]) == ("push", ENV["GITHUB_REF"])
    assert datetime.fromisoformat(sealed["measured_at"]) == NOW
    merged = {k: v for d in shards.values() for k, v in d.items()}
    assert sealed["durations"] == merged
    assert sealed["tests"] == len(sealed["durations"]) == 6


# ── Task 2: accept (R2, R3) ───────────────────────────────────────────────


def _sealed(
    *, run: int = RUN, sha: str = SHA, at: datetime = NOW, attempt: int = 1
) -> dict[str, object]:
    env = {**ENV, "GITHUB_RUN_ID": str(run), "GITHUB_SHA": sha, "GITHUB_RUN_ATTEMPT": str(attempt)}
    return shard_timings.seal(_shards(*range(1, 11)), env, at)


def _text(doc: object) -> str:
    return json.dumps(doc)


LATER = NOW.replace(hour=4)
OLDER_RUN = 52843162631


# What store-timings' restore and cache listing say (captures: the fixture README). A
# stored file came from a matched key; with none, the listing says nothing is stored.
LISTED_NONE = (FIXTURE / "caches_none.json").read_text()
LISTED_SOME = (FIXTURE / "caches_listed.json").read_text()
LISTING_ERROR = (FIXTURE / "caches_error.json").read_text()
MATCHED = f"suite-timings-v1-{OLDER_RUN}-1"


_UNSET = object()


def _accept(
    incoming: str | None,
    stored: str | None,
    *,
    matched_key: str | None = None,
    listing: object = _UNSET,
) -> tuple[object, str]:
    """`accept` as store-timings calls it: by default a stored file came from a matched key,
    and with none the listing says nothing is stored."""
    if matched_key is None:
        matched_key = MATCHED if stored is not None else ""
    if listing is _UNSET:
        listing = None if matched_key else LISTED_NONE
    assert listing is None or isinstance(listing, str)
    return shard_timings.accept(
        incoming,
        stored,
        run=str(RUN),
        sha=SHA,
        now=LATER,
        matched_key=matched_key,
        listing=listing,
    )


def test_accept_replaces_older_stored_timings() -> None:
    older = _sealed(run=OLDER_RUN, at=NOW.replace(hour=1))
    new = _sealed()
    doc, message = _accept(_text(new), _text(older))
    assert doc == new
    assert str(RUN) in message and str(OLDER_RUN) in message


def test_accept_stores_when_nothing_is_stored() -> None:
    doc, message = _accept(_text(_sealed()), None)
    assert doc == _sealed()
    assert "no stored timings" in message


def test_accept_says_accepted_to_be_stored_not_stored() -> None:
    """l-errors-r4: the save comes after `accept`, and the pinned action swallows its errors;
    only the listing after it can say "stored"."""
    _, message = _accept(_text(_sealed(attempt=2)), None)
    assert message.startswith(
        f"accepted run {RUN} attempt 2, commit {SHA}, {_sealed()['tests']} tests,"
        f" to be stored as suite-timings-v1-{RUN}-2; "
    ), message
    assert "stored run" not in message


SAVED_KEY = f"suite-timings-v1-{RUN}-1"


def _listed(*keys: str) -> str:
    return json.dumps(
        {
            "total_count": len(keys),
            "actions_caches": [{"ref": "refs/heads/main", "key": k} for k in keys],
        }  # fmt: skip
    )


@pytest.mark.parametrize(
    ("listing", "command", "says"),
    [
        (_listed(SAVED_KEY), "notice", f"stored {SAVED_KEY} in main's caches"),
        (_listed(f"{SAVED_KEY}0"), "warning",
         f"not stored: {SAVED_KEY} is not among main's caches after the save"),
        (_listed(), "warning",
         f"not stored: {SAVED_KEY} is not among main's caches after the save"),
        (LISTING_ERROR, "warning",
         f"not stored, as far as is known: main's caches could not be listed after the save,"
         f" so whether {SAVED_KEY} was saved is unknown"),
        (None, "warning",
         f"not stored, as far as is known: main's caches could not be listed after the save,"
         f" so whether {SAVED_KEY} was saved is unknown"),
    ],
    ids=["listed", "another key", "none", "error body", "no listing"],
)  # fmt: skip
def test_stored_says_what_the_listing_after_the_save_shows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], listing: str | None, command: str,
    says: str,
) -> None:  # fmt: skip
    lst = tmp_path / "saved-listing.json"
    if listing is not None:
        lst.write_text(listing)
    rc = shard_timings.main(["stored", "--key", SAVED_KEY, "--listing", str(lst)], env={})
    assert rc == 0
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith(f"::{command} "), line
    assert line.endswith(says), line


def test_accept_replaces_invalid_stored_timings() -> None:
    doc, message = _accept(_text(_sealed()), "{not json")
    assert doc == _sealed()
    assert "not JSON" in message


# Deeper than json.loads can recurse on some platforms (a RecursionError, "not JSON"), parsed as
# a list on others ("not a JSON object"): refused with a reason on both.
NESTED = "[" * 100_000 + "]" * 100_000


def _tampered(**changes: object) -> str:
    doc = _sealed()
    doc.update(changes)
    return _text(doc)


def _with_duration(value: str) -> str:
    """A sealed file whose first duration is the raw JSON *value* (NaN, Infinity, ...)."""
    doc = _sealed()
    first = next(iter(doc["durations"]))  # type: ignore[call-overload]
    text = _text(doc)
    old = f"{json.dumps(first)}: {json.dumps(doc['durations'][first])}"  # type: ignore[index]
    assert old in text
    return text.replace(old, f"{json.dumps(first)}: {value}")


@pytest.mark.parametrize(
    ("incoming", "reason"),
    [
        (None, "no file"),
        ("{not json", "not JSON"),
        ("[1, 2]", "not a JSON object"),
        (_tampered(schema=2), "schema"),
        (_tampered(run=OLDER_RUN), f"run {OLDER_RUN}, expected {RUN}"),
        (_tampered(sha="0" * 40), "expected " + SHA),
        (_tampered(tests=31), "tests says 31"),
        (_tampered(tests=0, durations={}), "no durations"),
        (_with_duration("-1.5"), "duration of"),
        (_with_duration("Infinity"), "duration of"),
        (_with_duration("NaN"), "duration of"),
        (_with_duration("true"), "duration of"),
        (_with_duration('"7"'), "duration of"),
        (_tampered(measured_at="2026-12-31T03:07:00"), "no time zone"),
        (_tampered(measured_at="2026-12-31T05:00:00+00:00"), "in the future"),
        (_tampered(measured_at="yesterday"), "not a time"),
        (_with_duration("1" + "0" * 400), "duration of"),
        (NESTED, "JSON"),
    ],
    ids=[
        "missing",
        "not JSON",
        "not an object",
        "another schema",
        "another run",
        "another commit",
        "tests miscounted",
        "no entries",
        "negative",
        "infinite",
        "NaN",
        "boolean",
        "non-numeric",
        "naive time",
        "future time",
        "no time",
        "huge integer",
        "deeply nested",
    ],
)
def test_accept_refuses_with_its_reason(incoming: str | None, reason: str) -> None:
    stored = _text(_sealed(run=OLDER_RUN, at=NOW.replace(hour=1)))
    doc, message = _accept(incoming, stored)
    assert doc is None
    assert reason in message


def test_accept_refuses_a_file_not_newer_than_the_stored_one() -> None:
    same = _text(_sealed())
    doc, message = _accept(same, same)
    assert doc is None
    assert "not newer" in message
    newer_stored = _text(_sealed(run=OLDER_RUN, at=NOW.replace(hour=3, minute=30)))
    doc, message = _accept(same, newer_stored)
    assert doc is None
    assert "not newer" in message and str(OLDER_RUN) in message


# R3: the pinned cache restore logs a cache fault and ends in success with no key, as a
# miss does. So with no matched key the stored timings are known only from a listing that
# succeeded and lists none; a key that matched must have left its file.
@pytest.mark.parametrize(
    ("matched_key", "stored", "listing", "reason"),
    [
        (MATCHED, None, None, "restored no file"),
        ("", None, LISTED_SOME, "lists 77"),
        ("", None, None, "could not be listed"),
        ("", None, "{not json", "not a cache listing"),
        ("", None, LISTING_ERROR, "not a cache listing"),
        ("", None, '{"total_count": true, "actions_caches": []}', "not a cache listing"),
    ],
    ids=[
        "matched, no file",
        "a fault: entries listed",
        "no listing",
        "not JSON",
        "an error",
        "bool",
    ],
)
def test_accept_stores_nothing_while_the_stored_timings_are_unknown(
    matched_key: str, stored: str | None, listing: str | None, reason: str
) -> None:
    doc, message = _accept(_text(_sealed()), stored, matched_key=matched_key, listing=listing)
    assert doc is None
    assert message.startswith("not stored:") and reason in message


def test_accept_stores_on_a_miss_the_listing_confirms() -> None:
    doc, message = _accept(_text(_sealed()), None, matched_key="", listing=LISTED_NONE)
    assert doc == _sealed()
    assert "no stored timings" in message


def _accept_cli(
    tmp_path: Path,
    incoming: str | None,
    stored: str | None,
    *,
    listing: str | None = LISTED_NONE,
) -> tuple[int, Path]:
    inc, sto, out, gh_out = (tmp_path / n for n in ("in.json", "stored.json", "o.json", "gho"))
    lst = tmp_path / "cache-listing.json"
    if incoming is not None:
        inc.write_text(incoming)
    if stored is not None:
        sto.write_text(stored)
    if listing is not None:
        lst.write_text(listing)
    argv = ["accept", "--incoming", str(inc), "--stored", str(sto), "-o", str(out)]
    argv += ["--matched-key", MATCHED if stored is not None else "", "--listing", str(lst)]
    argv += ["--run", str(RUN), "--sha", SHA]
    rc = shard_timings.main(argv, env={"GITHUB_OUTPUT": str(gh_out)}, now=LATER)
    return rc, out


def test_accept_writes_the_file_and_names_its_cache_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out = _accept_cli(tmp_path, _text(_sealed(attempt=2)), None)
    assert rc == 0
    assert json.loads(out.read_text()) == _sealed(attempt=2)
    assert (tmp_path / "gho").read_text() == f"key=suite-timings-v1-{RUN}-2\n"
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("::notice ")


@pytest.mark.parametrize(
    ("incoming", "listing"),
    [
        (None, LISTED_NONE),
        ("{not json", LISTED_NONE),
        (_tampered(run=OLDER_RUN), LISTED_NONE),
        (_text(_sealed()), LISTED_SOME),
        (_text(_sealed()), None),
    ],
    ids=["missing", "not JSON", "another run", "a swallowed cache fault", "no listing"],
)
def test_a_refusal_is_a_warning_exit_zero_and_no_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], incoming: str | None, listing: str | None
) -> None:
    rc, out = _accept_cli(tmp_path, incoming, None, listing=listing)
    assert rc == 0
    assert not out.exists()
    assert not (tmp_path / "gho").exists() or (tmp_path / "gho").read_text() == ""
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("::warning ") and "not stored" in line


# ── Task 2: choose (R4) ───────────────────────────────────────────────────

COMMITTED = json.loads((FIXTURE / "test_durations.json").read_text())
COMMITTED_AT = datetime(2026, 12, 24, 21, 15, 26, tzinfo=UTC)
COMMIT = ("a" * 40, COMMITTED_AT)


def test_choose_takes_valid_stored_timings() -> None:
    stored = _sealed(at=NOW.replace(hour=1, minute=2))
    durations, line = shard_timings.choose(_text(stored), COMMITTED, COMMIT, NOW)
    assert durations == stored["durations"]
    assert "source stored timings" in line
    assert f"run {RUN}" in line and f"commit {SHA}" in line
    assert "age 2 h 5 min" in line and "30 tests" in line


@pytest.mark.parametrize(
    ("stored", "reason"),
    [
        (None, "no file"),
        ("{not json", "not JSON"),
        (_tampered(tests=3), "tests says 3"),
        (_with_duration("1" + "0" * 400), "duration of"),
        (NESTED, "JSON"),
    ],
    ids=["missing", "not JSON", "tests miscounted", "huge integer", "deeply nested"],
)
def test_choose_falls_back_to_the_committed_file_and_says_why(
    stored: str | None, reason: str
) -> None:
    durations, line = shard_timings.choose(stored, COMMITTED, COMMIT, NOW)
    assert durations == COMMITTED
    assert "source .test_durations" in line and reason in line
    assert "run none" in line and f"commit {'a' * 40}" in line
    assert "age 6 d 5 h" in line and f"{len(COMMITTED)} tests" in line


def test_choose_says_so_when_the_committed_files_age_is_unknown() -> None:
    _, line = shard_timings.choose(None, COMMITTED, None, NOW)
    assert "commit unknown" in line and "age unknown" in line


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    import os
    import subprocess

    full = {**os.environ, **(env or {})}
    for var in subprocess.run(
        ["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True
    ).stdout.split():
        full.pop(var, None)
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=full
    ).stdout.strip()


def _choose_cli(tmp_path: Path, stored: str | None) -> tuple[int, Path, Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / ".test_durations").write_text(json.dumps(COMMITTED))
    _git(repo, "add", ".test_durations")
    when = {"GIT_COMMITTER_DATE": COMMITTED_AT.isoformat(), "GIT_AUTHOR_DATE": "2020-01-01T00:00Z"}
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@e.invalid", "commit", "-qm", "d", env=when)
    head = _git(repo, "rev-parse", "HEAD")
    sto, out, summary = repo / "stored.json", tmp_path / "plan" / "plan.json", tmp_path / "sum"
    if stored is not None:
        sto.write_text(stored)
    argv = ["choose", "--stored", str(sto), "--committed", str(repo / ".test_durations")]
    rc = shard_timings.main(
        [*argv, "-o", str(out)], env={"GITHUB_STEP_SUMMARY": str(summary)}, now=NOW
    )
    return rc, out, summary, head


def test_choose_writes_a_plain_file_one_notice_and_one_summary_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out, summary, head = _choose_cli(tmp_path, None)
    assert rc == 0
    assert json.loads(out.read_text()) == COMMITTED
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("::notice ") and "source .test_durations" in line
    assert f"commit {head}" in line and "age 6 d 5 h" in line  # the commit, not the author
    (row,) = summary.read_text().splitlines()
    assert "source .test_durations" in row and f"commit {head}" in row


def test_choose_cli_takes_stored_timings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stored = _sealed(at=NOW.replace(hour=1))
    rc, out, _, _ = _choose_cli(tmp_path, _text(stored))
    assert rc == 0
    assert json.loads(out.read_text()) == stored["durations"]
    assert "source stored timings" in capsys.readouterr().out


@pytest.mark.parametrize(
    "stored",
    [
        _tampered(sha="abc\n::error::injected"),
        _tampered(schema="1\r\n::error::injected"),
        _tampered(durations={"t\n::error::injected": -1}, tests=1),
        _tampered(measured_at="x\n::warning::injected"),
    ],
    ids=["sha", "schema", "test id", "measured_at"],
)
def test_a_field_of_the_stored_file_cannot_start_a_workflow_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], stored: str
) -> None:
    rc, _, summary, _ = _choose_cli(tmp_path, stored)
    assert rc == 0
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("::notice ")
    assert line.count("::") == 2  # the notice's own two: `::notice ...::`
    (row,) = summary.read_text().splitlines()
    assert "::" not in row


def test_the_script_parses_on_the_runners_older_python() -> None:
    """`plan` and `store-timings` run it on ubuntu-latest's own python3."""
    import ast

    for name in ("shard_timings.py", "split_check.py"):
        ast.parse((REPO / "scripts" / name).read_text(), feature_version=(3, 10))


# ── p1-r4: no value the validator has not checked is formatted, compared or dumped ─────


def _too_deep_to_show() -> list[object]:
    """A value `repr` cannot format on any Python: far deeper than any interpreter's limit.
    Built directly, so the test does not hang on the depth at which `json.loads` gives up."""
    value: list[object] = []
    for _ in range(500_000):
        value = [value]
    return value


@pytest.mark.parametrize(
    "field",
    ["schema", "run", "attempt", "sha", "event", "ref", "measured_at", "tests", "durations"],
)
def test_the_validator_names_a_nested_field_by_its_type(field: str) -> None:
    doc = _sealed()
    doc[field] = _too_deep_to_show()
    checked, why = shard_timings.checked(doc, LATER)
    assert checked is None
    assert why is not None and len(why) < 200


def test_the_validator_names_a_nested_duration_by_its_type() -> None:
    doc = _sealed()
    first = next(iter(doc["durations"]))  # type: ignore[call-overload]
    doc["durations"][first] = _too_deep_to_show()  # type: ignore[index]
    checked, why = shard_timings.checked(doc, LATER)
    assert checked is None
    assert why is not None
    assert why.startswith("duration of ") and why.endswith(" is a list")


def test_the_validator_keeps_only_the_envelope() -> None:
    """A field the envelope does not name is never stored, so never dumped."""
    doc = _sealed()
    doc["extra"] = _too_deep_to_show()
    checked, why = shard_timings.checked(doc, LATER)
    assert why is None
    assert checked == _sealed()
