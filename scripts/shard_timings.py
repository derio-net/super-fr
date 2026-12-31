"""A green queue run's shard timings, sealed, stored on `main` and chosen by the next plan.

Spec 2026-12-batch-ci-reliability §A (R1-R4). Stdlib only, and it must parse on the
runner's own python3 (older than the repo's floor): `plan` and `store-timings` install no
Python.

  seal -o <out> <shard.json>...        split-check, after the check: one sealed file
                                       from the shards' files and $GITHUB_* of this run
  accept --incoming <f> --stored <f> --matched-key <key> --listing <f>
         --run <id> --sha <sha> -o <out>
                                       whether a sealed file replaces the stored one: on
                                       yes it writes <out> and `key=<cache key>` to
                                       $GITHUB_OUTPUT; on no a warning, exit 0, no file.
                                       The stored timings must be known: a matched key's
                                       file restored, or with no key a cache listing
                                       (`gh api .../actions/caches`) that lists none.
                                       It says "accepted, to be stored": the save is after it
  stored --key <key> --listing <f>     after the save, whose errors the pinned action
                                       swallows: a notice that main's caches list <key>, or
                                       a warning that it is not stored; exit 0 (`after_save`)
  choose --stored <f> --committed <f> -o <out>
                                       the plan's `{test: seconds}` file: the stored
                                       timings when valid, else the committed file; one
                                       notice and one $GITHUB_STEP_SUMMARY line

The sealed file:
`{schema: 1, run, attempt, sha, event, ref, measured_at, tests, durations: {<test>: <s>}}`.
Every text a file supplies is printed on one line with no `::`, so it cannot start a
workflow command. A value is formatted, compared or dumped only once its type is checked:
a list or an object is named by its type, never shown.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_check import merge  # noqa: E402

SCHEMA = 1
KEY_PREFIX = "suite-timings-v1-"
TITLE = "Shard timings"
# `datetime.UTC` is Python 3.11+, and the runner's python3 may be older.
_UTC = timezone.utc  # noqa: UP017
_SHA = re.compile(r"[0-9a-f]{40}")


def seal(
    shard_files: Mapping[str, Mapping[str, float]], env: Mapping[str, str], now: datetime
) -> dict[str, Any]:
    """The shards' files merged into the sealed form, naming the run *env* describes and
    the time *now* as the time of measurement."""
    durations = merge(dict(shard_files))
    return {
        "schema": SCHEMA,
        "run": int(env["GITHUB_RUN_ID"]),
        "attempt": int(env["GITHUB_RUN_ATTEMPT"]),
        "sha": env["GITHUB_SHA"],
        "event": env["GITHUB_EVENT_NAME"],
        "ref": env["GITHUB_REF"],
        "measured_at": now.isoformat(),
        "tests": len(durations),
        "durations": durations,
    }


FIELDS = ("schema", "run", "attempt", "sha", "event", "ref", "measured_at", "tests", "durations")


def _shown(value: object) -> str:
    """*value* for a reason: a list or an object by its type alone (`repr` of one nested
    deeper than the interpreter's stack raises), anything else shortened to 80 characters."""
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    try:
        text = repr(value)
    except ValueError:  # an integer longer than int's string limit
        return "an integer too long to show"
    return text if len(text) <= 80 else text[:77] + "..."


def _count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _seconds(value: object) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value) and value >= 0
    except OverflowError:  # an integer too large for a float
        return False


def _measured(doc: Mapping[str, Any]) -> datetime:
    return datetime.fromisoformat(doc["measured_at"])


def _parsed(text: str) -> tuple[object, str | None]:
    # One `except` per type: the runner's python3 cannot parse 3.14's unparenthesised form.
    try:
        return json.loads(text), None
    except ValueError:
        return None, "not JSON"
    except RecursionError:
        return None, "not JSON (nested too deep)"


def validated(text: str | None, now: datetime) -> tuple[dict[str, Any] | None, str | None]:
    """The one validator `accept` and `choose` share: *text* (None for no file) parsed as
    a sealed file measured no later than *now*, or None and why not."""
    if text is None:
        return None, "no file"
    doc, why = _parsed(text)
    if why is not None:
        return None, why
    return checked(doc, now)


def checked(doc: object, now: datetime) -> tuple[dict[str, Any] | None, str | None]:
    """*doc* as a sealed file holding only the envelope's fields, measured no later than
    *now*, or None and why not."""
    if not isinstance(doc, dict):
        return None, "not a JSON object"
    schema = doc.get("schema")
    if not isinstance(schema, int) or isinstance(schema, bool) or schema != SCHEMA:
        return None, f"schema {_shown(schema)}, expected {SCHEMA}"
    for field in ("run", "attempt"):
        if not _count(doc.get(field)):
            return None, f"{field} {_shown(doc.get(field))} is not a number"
    if not isinstance(doc.get("sha"), str) or not _SHA.fullmatch(doc["sha"]):
        return None, f"sha {_shown(doc.get('sha'))} is not a commit"
    for field in ("event", "ref"):
        if not isinstance(doc.get(field), str):
            return None, f"{field} {_shown(doc.get(field))} is not a text"
    not_a_time = f"measured_at {_shown(doc.get('measured_at'))} is not a time"
    if not isinstance(doc.get("measured_at"), str):
        return None, not_a_time
    try:
        measured = _measured(doc)
    except ValueError:
        return None, not_a_time
    if measured.tzinfo is None:
        return None, "measured_at has no time zone"
    if measured > now:
        return None, f"measured_at {measured.isoformat()} is in the future"
    durations = doc.get("durations")
    if not isinstance(durations, dict) or not durations:
        return None, "no durations"
    for test, seconds in durations.items():
        if not _seconds(seconds):
            return None, f"duration of {_shown(test)} is {_shown(seconds)}"
    tests = doc.get("tests")
    if not isinstance(tests, int) or isinstance(tests, bool) or tests != len(durations):
        return None, f"tests says {_shown(tests)}, the file holds {len(durations)}"
    return {field: doc[field] for field in FIELDS}, None


def unknown_store(matched_key: str, stored: str | None, listing: str | None) -> str | None:
    """Why the stored timings cannot be known, or None when they can. The pinned cache
    restore logs a cache fault and ends in success with no key, as a miss does: so a key it
    matched must have left its file, and with no key only a *listing* of main's caches
    under the prefix (None when the call failed) that lists none says nothing is stored."""
    if matched_key:
        return (
            None if stored is not None else f"the cache matched {matched_key} but restored no file"
        )
    if listing is None:
        return "the restore matched nothing and main's caches could not be listed"
    data, _ = _parsed(listing)
    count = data.get("total_count") if isinstance(data, dict) else None
    entries = data.get("actions_caches") if isinstance(data, dict) else None
    if not isinstance(count, int) or isinstance(count, bool) or not isinstance(entries, list):
        return "the restore matched nothing and the answer is not a cache listing"
    if count or entries:
        return (
            f"the restore matched nothing, yet main's cache lists {count} {KEY_PREFIX}* entries:"
            " a cache fault, so the stored timings are unknown"
        )
    return None


def accept(
    incoming: str | None,
    stored: str | None,
    *,
    run: str,
    sha: str,
    now: datetime,
    matched_key: str,
    listing: str | None,
) -> tuple[dict[str, Any] | None, str]:
    """Whether the sealed *incoming* text replaces the *stored* one: (the file to store,
    or None, and one line saying why). Only run *run* at commit *sha* is taken, only when
    the stored timings are known (`unknown_store`), and only when it was measured after
    them."""
    unknown = unknown_store(matched_key, stored, listing)
    if unknown is not None:
        return None, f"not stored: {unknown}"
    doc, why = validated(incoming, now)
    if doc is None:
        return None, f"not stored: incoming {why}"
    if str(doc["run"]) != run:
        return None, f"not stored: incoming run {doc['run']}, expected {run}"
    if doc["sha"] != sha:
        return None, f"not stored: incoming commit {doc['sha']}, expected {sha}"
    old, old_why = validated(stored, now)
    if old is not None and _measured(doc) <= _measured(old):
        return None, (
            f"not stored: incoming run {doc['run']} measured {doc['measured_at']} is not newer"
            f" than the stored timings of run {old['run']} (measured {old['measured_at']})"
        )
    if old is not None:
        before = f"replaced the stored timings of run {old['run']}"
    elif old_why == "no file":
        before = "no stored timings"
    else:
        before = f"replaced stored timings that were invalid: {old_why}"
    return doc, (
        f"accepted run {doc['run']} attempt {doc['attempt']}, commit {doc['sha']},"
        f" {doc['tests']} tests, to be stored as {cache_key(doc)}; {before}"
    )


def cache_key(doc: dict[str, Any]) -> str:
    """The key a sealed file *doc* (validated) is saved under in main's caches."""
    return f"{KEY_PREFIX}{doc['run']}-{doc['attempt']}"


def after_save(key: str, listing: str | None) -> tuple[str, str]:
    """(workflow command, line) for what main's caches show after the save of *key*: the
    pinned save logs its own failure and ends in success, so only this listing can say
    "stored". *listing*: the answer to a listing under *key* (None when the call failed).
    The listing's own text is never printed."""
    data, _ = _parsed(listing) if listing is not None else (None, None)
    entries = data.get("actions_caches") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return "warning", (
            "not stored, as far as is known: main's caches could not be listed after the save,"
            f" so whether {key} was saved is unknown"
        )
    if any(isinstance(e, dict) and e.get("key") == key for e in entries):
        return "notice", f"stored {key} in main's caches"
    return "warning", f"not stored: {key} is not among main's caches after the save"


def _age(seconds: float) -> str:
    minutes = max(0, int(seconds // 60))
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f"{days} d {hours} h"
    if hours:
        return f"{hours} h {minutes} min"
    return f"{minutes} min"


def choose(
    stored: str | None,
    committed: Mapping[str, float],
    commit: tuple[str, datetime] | None,
    now: datetime,
) -> tuple[dict[str, float], str]:
    """The plan's `{test: seconds}` and one line naming its source, run, commit, age and
    test count. The stored timings when valid; else *committed*, whose *commit* is its
    last commit and that commit's time (None when git cannot say)."""
    doc, why = validated(stored, now)
    if doc is not None:
        age = _age((now - _measured(doc)).total_seconds())
        return dict(doc["durations"]), (
            f"source stored timings ({KEY_PREFIX}*), run {doc['run']} attempt"
            f" {doc['attempt']}, commit {doc['sha']}, age {age}, {doc['tests']} tests"
        )
    name, age = "unknown", "unknown"
    if commit is not None:
        name, age = commit[0], _age((now - commit[1]).total_seconds())
    return dict(committed), (
        f"source .test_durations (stored timings: {why}), run none, commit {name},"
        f" age {age}, {len(committed)} tests"
    )


def _one_line(text: str) -> str:
    """*text* with no line break, no other control character and no `::`."""
    flat = "".join(c if c.isprintable() else " " for c in text)
    while "::" in flat:
        flat = flat.replace("::", ": :")
    return flat


def _command(kind: str, message: str) -> str:
    return f"::{kind} title={TITLE}::{_one_line(message).replace('%', '%25')}"


def _read(path: Path) -> str | None:
    """*path*'s text, None when there is none; bytes that are no UTF-8 read as not JSON."""
    try:
        return path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return None


def _last_commit(path: Path) -> tuple[str, datetime] | None:
    """*path*'s last commit and its committer time, or None when git cannot say."""
    done = subprocess.run(
        ["git", "-C", str(path.parent), "log", "-1", "--format=%H %ct", "--", path.name],
        capture_output=True,
        text=True,
        check=False,
    )
    parts = done.stdout.split()
    if done.returncode != 0 or len(parts) != 2 or not parts[1].isdigit():
        return None
    return parts[0], datetime.fromtimestamp(int(parts[1]), _UTC)


def _append(target: str | None, line: str) -> None:
    if target:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def _write_json(path: Path, doc: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=4) + "\n", encoding="utf-8")


def main(
    argv: list[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> int:
    environ = os.environ if env is None else env
    clock = now or datetime.now(_UTC)
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seal")
    s.add_argument("-o", "--output", required=True)
    s.add_argument("shards", nargs="+")
    a = sub.add_parser("accept")
    a.add_argument("--incoming", required=True)
    a.add_argument("--stored", required=True)
    a.add_argument("--matched-key", required=True)
    a.add_argument("--listing", required=True)
    a.add_argument("--run", required=True)
    a.add_argument("--sha", required=True)
    a.add_argument("-o", "--output", required=True)
    d = sub.add_parser("stored")
    d.add_argument("--key", required=True)
    d.add_argument("--listing", required=True)
    c = sub.add_parser("choose")
    c.add_argument("--stored", required=True)
    c.add_argument("--committed", required=True)
    c.add_argument("-o", "--output", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "seal":
        shards = {p: json.loads(Path(p).read_text(encoding="utf-8")) for p in args.shards}
        _write_json(Path(args.output), seal(shards, environ, clock))
        return 0
    if args.cmd == "accept":
        incoming, stored = _read(Path(args.incoming)), _read(Path(args.stored))
        doc, message = accept(
            incoming,
            stored,
            run=args.run,
            sha=args.sha,
            now=clock,
            matched_key=args.matched_key,
            listing=_read(Path(args.listing)),
        )
        if doc is None:
            print(_command("warning", message))
            return 0
        _write_json(Path(args.output), doc)
        _append(environ.get("GITHUB_OUTPUT"), f"key={cache_key(doc)}")
        print(_command("notice", message))
        return 0
    if args.cmd == "stored":
        command, line = after_save(args.key, _read(Path(args.listing)))
        print(_command(command, line))
        return 0
    committed_path = Path(args.committed)
    committed = json.loads(committed_path.read_text(encoding="utf-8"))
    durations, line = choose(
        _read(Path(args.stored)), committed, _last_commit(committed_path), clock
    )
    _write_json(Path(args.output), durations)
    print(_command("notice", line))
    _append(environ.get("GITHUB_STEP_SUMMARY"), f"{TITLE}: {_one_line(line)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
