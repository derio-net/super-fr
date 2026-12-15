"""The live probe: does the provider still serve this model? (spec
2026-10-06-model-binding-churn §A, R2, R3)

A verdict is ``live``, ``dead`` or ``unknown`` (``unprobed`` is the health
layer's word for a harness that has no prober at all). ``dead`` needs POSITIVE
provider evidence — model-not-found or not-supported. Every other failure (a
timeout, a missing CLI, an auth error, a server error) is ``unknown``: warn and
carry on, never substitute on a guess.

Every subprocess call goes through ``run_opencode``, so a test (or a scenario's
stub ``opencode`` on PATH) replaces exactly one thing.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Literal, Protocol

from fr.bindings.catalogue import (
    CatalogueEntry,
    models_cache_dir,
    parse_catalogue,
    write_json_atomic,
)
from fr.bindings.ids import valid_model_id, valid_provider

Verdict = Literal["live", "dead", "unknown", "unprobed"]

PROBE_TIMEOUT_SECONDS = 60
PROBE_PROMPT = "Reply with exactly: OK"
CACHE_TTL_SECONDS = 6 * 3600

# The two phrasings a provider uses to say "I do not serve this model":
# OpenCode's own ProviderModelNotFoundError (the model left the catalogue) and
# the provider's "not supported" (it stayed listed, `"status": "active"`, and
# stopped answering — #591). Pinned by the captured fixtures in
# tests/fixtures/bindings/; if a provider rewords either, a dead model reads as
# `unknown` (a warning), never as a silent dispatch.
DEAD_PHRASES = ("providermodelnotfounderror", "model is not supported")

_HINT = re.compile(r"Did you mean:\s*([^\s?\"\\]+)")
_NOT_FOUND = re.compile(r"ProviderModelNotFoundError:[^\"\\\n]*")


@dataclass(frozen=True)
class ProbeResult:
    """``hint`` is the provider's own ``Did you mean: <id>`` (bare id, no
    provider prefix), when it gave one. ``at`` is the epoch the verdict was
    reached, which the cache ages against."""

    verdict: Verdict
    detail: str
    hint: str | None
    at: float


class Prober(Protocol):
    def probe(self, model: str) -> ProbeResult: ...

    def catalogue(self, provider: str) -> list[CatalogueEntry]: ...


def run_opencode(argv: list[str], *, cwd: Path, timeout: float) -> subprocess.CompletedProcess[str]:
    """THE subprocess seam. Stdin is closed: with it left open `opencode run`
    waits on it forever (observed capturing the fixtures)."""
    return subprocess.run(  # noqa: S603
        argv,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
        check=False,
    )


def _has_text_event(stdout: str) -> bool:
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "text":
            return True
    return False


def _trim_wrapper(reason: str) -> str:
    """Drop the closers of the wrapper OpenCode prints around the message
    (`Cause([Fail(<message>)])`), which the regex runs on into. Only an
    UNBALANCED closer is the wrapper's: a `)` that closes the message's own
    `(` stays (gh#1057)."""
    reason = reason.rstrip()
    while reason and reason[-1] in ")]":
        opener = "(" if reason[-1] == ")" else "["
        if reason.count(reason[-1]) <= reason.count(opener):
            break
        reason = reason[:-1].rstrip()
    return reason


def classify(stdout: str, stderr: str, returncode: int) -> ProbeResult:
    """Read one `opencode run` outcome. ``returncode`` is not evidence either
    way: OpenCode has exited 0 on a failed model and 1 on a missing one. The
    catalogue's ``status`` is not an input."""
    if _has_text_event(stdout):
        return ProbeResult("live", "", None, 0.0)
    for line in (stderr + "\n" + stdout).splitlines():
        if any(phrase in line.lower() for phrase in DEAD_PHRASES):
            found = _NOT_FOUND.search(line)
            hint = _HINT.search(line)
            return ProbeResult(
                "dead",
                (_trim_wrapper(found.group(0)) if found else line.strip()),
                hint.group(1) if hint else None,
                0.0,
            )
    detail = (stderr.strip().splitlines() or stdout.strip().splitlines() or [""])[-1][:200]
    return ProbeResult("unknown", detail or f"no answer (exit {returncode})", None, 0.0)


class OpenCodeProber:
    """Probe and catalogue through the `opencode` CLI. ``run_opencode`` is the
    only thing a test replaces."""

    def __init__(
        self,
        run_opencode: Callable[..., subprocess.CompletedProcess[str]] = run_opencode,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._run = run_opencode
        self._clock = clock

    def probe(self, model: str) -> ProbeResult:
        if not valid_model_id(model):
            return ProbeResult(
                "unknown", f"{model} is not a provider/model id", None, self._clock()
            )
        # One token, `--model=<id>`: a validated id still cannot become its own flag.
        argv = [
            "opencode", "run", "--pure", "--print-logs", "--log-level", "ERROR",
            "--format", "json", f"--model={model}", PROBE_PROMPT,
        ]  # fmt: skip
        # A fresh cwd, so `fr usage` never attributes the probe session to a run.
        with tempfile.TemporaryDirectory(prefix="fr-probe-") as tmp:
            try:
                done = self._run(argv, cwd=Path(tmp), timeout=PROBE_TIMEOUT_SECONDS)
            except FileNotFoundError:
                return ProbeResult("unknown", "opencode is not on PATH", None, self._clock())
            except subprocess.TimeoutExpired:
                return ProbeResult(
                    "unknown", f"no answer within {PROBE_TIMEOUT_SECONDS}s", None, self._clock()
                )
            except (OSError, UnicodeDecodeError) as exc:
                # PermissionError, a bad executable, output that is not text: never a crash.
                return ProbeResult("unknown", f"could not run opencode: {exc}", None, self._clock())
        return replace(
            classify(done.stdout or "", done.stderr or "", done.returncode), at=self._clock()
        )

    def catalogue(self, provider: str) -> list[CatalogueEntry]:
        """The provider's catalogue, or ``[]`` when it cannot be read (or the
        provider is not a plain name, which is never spawned)."""
        if not valid_provider(provider):
            return []
        with tempfile.TemporaryDirectory(prefix="fr-probe-") as tmp:
            try:
                done = self._run(
                    ["opencode", "models", provider, "--verbose"], cwd=Path(tmp), timeout=30
                )
            except OSError, subprocess.TimeoutExpired, UnicodeDecodeError:
                return []
        entries, _skipped = parse_catalogue(done.stdout or "")
        return entries


# --- omp ----------------------------------------------------------------------

OMP_PROBE_PROMPT = "reply ok"

OMP_DEAD_MARKERS = re.compile(r"\b404\b|not_found_error|model_not_found")
"""An explicit provider error: an HTTP 404 status or a provider's own error type.
Transcribed from the providers' documented error wording, not captured from omp: omp
refuses an unknown model locally, before any provider call, and a retired-model error
could not be reproduced (plan journal omp-h8), so a live walk owes the capture. Free
wording ("is not supported", "is deprecated") is never evidence: omp prints it for
unrelated settings. A line counts only when it also names the model as a whole token."""

_OMP_LOCAL_REFUSAL = "omp models find"
"""omp's own catalogue refusal (`Model "<id>" not found`, the "omp models find" hint,
exit 1, captured): a fact about omp's catalogue, never provider evidence."""


def classify_omp(stdout: str, stderr: str, returncode: int, model: str) -> ProbeResult:
    """Read one `omp -p` probe. `live` only on exit 0 with an answer; `dead` only on a
    stderr line that names the model as a whole token beside an explicit provider-error
    marker (404, `not_found_error`); everything else, omp's local refusal included, is
    `unknown`."""
    if returncode == 0 and stdout.strip():
        return ProbeResult("live", "", None, 0.0)
    if _OMP_LOCAL_REFUSAL not in stderr:
        bare = re.compile(
            r"(?<![\w.\-])" + re.escape(model.split("/", 1)[-1].lower()) + r"(?![\w.\-])"
        )
        for line in stderr.splitlines():
            lowered = line.lower()
            if bare.search(lowered) and OMP_DEAD_MARKERS.search(lowered):
                return ProbeResult("dead", line.strip()[:200], None, 0.0)
    detail = (stderr.strip().splitlines() or stdout.strip().splitlines() or [""])[-1][:200]
    return ProbeResult("unknown", detail or f"no answer (exit {returncode})", None, 0.0)


def run_omp(argv: list[str], *, cwd: Path, timeout: float) -> subprocess.CompletedProcess[str]:
    """THE subprocess seam of the omp prober; stdin closed."""
    return run_opencode(argv, cwd=cwd, timeout=timeout)


class OmpProber:
    """Probe through one real `omp -p --no-session --no-tools` call. ``run`` is the only
    thing a test replaces. omp's model catalogue output was never captured, so
    `catalogue` answers nothing rather than a guess."""

    def __init__(
        self,
        run: Callable[..., subprocess.CompletedProcess[str]] = run_omp,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._run = run
        self._clock = clock

    def probe(self, model: str) -> ProbeResult:
        if not valid_model_id(model):
            return ProbeResult(
                "unknown", f"{model} is not a provider/model id", None, self._clock()
            )
        argv = [
            "omp", "-p", "--no-session", "--no-tools", "--model", model,
            "--max-time", str(PROBE_TIMEOUT_SECONDS), OMP_PROBE_PROMPT,
        ]  # fmt: skip
        with tempfile.TemporaryDirectory(prefix="fr-probe-") as tmp:
            try:
                done = self._run(argv, cwd=Path(tmp), timeout=PROBE_TIMEOUT_SECONDS + 15)
            except FileNotFoundError:
                return ProbeResult("unknown", "omp is not on PATH", None, self._clock())
            except subprocess.TimeoutExpired:
                return ProbeResult(
                    "unknown", f"no answer within {PROBE_TIMEOUT_SECONDS}s", None, self._clock()
                )
            except (OSError, UnicodeDecodeError) as exc:
                return ProbeResult("unknown", f"could not run omp: {exc}", None, self._clock())
        return replace(
            classify_omp(done.stdout or "", done.stderr or "", done.returncode, model),
            at=self._clock(),
        )

    def catalogue(self, provider: str) -> list[CatalogueEntry]:
        return []


class ProbeCache:
    """Verdicts per (harness, model) for 6 hours, in one JSON file. The clock is
    passed in. ``unknown`` is never stored: a timeout is no reason to stop
    asking for six hours."""

    def __init__(
        self,
        path: Path,
        *,
        clock: Callable[[], float] = time.time,
        ttl: float = CACHE_TTL_SECONDS,
    ) -> None:
        self.path = path
        self._clock = clock
        self._ttl = ttl

    def _load(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text())
        except OSError, ValueError:
            return {}
        return raw if isinstance(raw, dict) else {}

    @staticmethod
    def _valid(raw: object) -> ProbeResult | None:
        """A stored entry, or ``None`` for anything malformed — a miss, never a crash."""
        if not isinstance(raw, dict) or set(raw) != {"verdict", "detail", "hint", "at"}:
            return None
        at = raw["at"]
        if (
            raw["verdict"] not in ("live", "dead")
            or not isinstance(raw["detail"], str)
            or not (raw["hint"] is None or isinstance(raw["hint"], str))
            or isinstance(at, bool)
            or not isinstance(at, int | float)
        ):
            return None
        return ProbeResult(raw["verdict"], raw["detail"], raw["hint"], float(at))

    def probe(
        self, prober: Prober, harness: str, model: str, *, fresh: bool = False
    ) -> ProbeResult:
        key = f"{harness}::{model}"
        data = self._load()
        if not fresh:
            cached = self._valid(data.get(key))
            if cached is not None and 0 <= self._clock() - cached.at < self._ttl:
                return cached
        result = prober.probe(model)
        if result.verdict in ("live", "dead"):
            data[key] = asdict(replace(result, at=self._clock()))
            write_json_atomic(self.path, data)
        return result


def default_probe_cache() -> ProbeCache:
    return ProbeCache(models_cache_dir() / "probes.json")
