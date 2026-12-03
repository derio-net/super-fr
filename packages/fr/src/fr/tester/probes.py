"""Running a step's probes (spec 2026-11-29-tester-gate-walker R18-R20).

Every probe runs through `fr.ops.probe` (`run_probe_full`: `bash -euo pipefail -c`, stdin
closed, a bounded timeout, the minimal environment) in the walker's workspace, and its
output is masked and clipped by `fr.ops.mask`. A `since` probe gets `FR_STEP_SINCE`, the
step's saved start time; a `snapshot` runs when the step starts and its stdout is saved in
the host-side state; the `compare` command gets that file as `FR_SNAPSHOT`.

A probe is evidence shown to the operator, never the verdict (R20): exit 0 reads
"supports", anything else "does not confirm". Nothing here records an outcome.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from fr.ops import mask
from fr.ops import probe as ops_probe
from fr.tester.probes_model import Probe
from fr.tester.state import HostTesterState

SINCE_ENV = "FR_STEP_SINCE"
SNAPSHOT_ENV = "FR_SNAPSHOT"
JUDGED = "operator judged ran"
SNAPSHOT_MAX = 4 * 1024 * 1024
"""The most a saved snapshot may hold, in bytes."""
TOO_LARGE = ".toolarge"
"""The marker name beside a snapshot that went past `SNAPSHOT_MAX` and was not saved."""
FAILED = ".failed"
"""The marker name beside a snapshot whose command failed; it holds why. A marked snapshot
is not taken again on a later walk (the operator may have acted since), only after
`--reset-step <n>`."""
MARKERS = ("", TOO_LARGE, FAILED)


@dataclass(frozen=True)
class ProbeResult:
    """One probe's result for a step."""

    id: str
    supports: bool
    verdict: str  # "supports" or "does not confirm[: why]"
    shown: str  # the masked, clipped output the operator sees
    recorded: str  # the masked status lines that may be committed

    def line(self) -> str:
        return f"{self.id} {self.verdict}"

    def evidence(self) -> str:
        return f"{self.line()} ({self.recorded})" if self.recorded else self.line()


def _timeout(probe: Probe) -> float:
    return float(probe.timeout) if probe.timeout is not None else float(ops_probe.DEFAULT_TIMEOUT)


def _env(probe: Probe, started: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {SINCE_ENV: started} if probe.since else {}
    env.update(extra or {})
    return env


def _outcome(
    probe: Probe, command: str, cwd: Path, env: dict[str, str]
) -> tuple[bool, str, str, str]:
    """`(supports, why, shown, recorded)` for one command of *probe*."""
    code, out, err = ops_probe.run_probe_full(command, cwd, extra=env, timeout=_timeout(probe))
    text = out + ("\n" + err if err.strip() else "")
    shown = mask.clip_output(text, ())
    recorded = mask.evidence_lines(text, ())
    if code == ops_probe.TIMED_OUT:
        return False, f"timed out after {_timeout(probe):g} s", shown, recorded
    if code != 0:
        return False, f"exit {code}", shown, recorded
    return True, "", shown, recorded


def take_snapshots(
    probes: Sequence[Probe], cwd: Path, state: HostTesterState, n: int, started: str
) -> list[str]:
    """Run each probe's `snapshot` as step *n* starts and save its stdout (mode 0600). A
    snapshot taken on an earlier walk of the step is kept: the operator may already have
    acted. So is a failed or too-large one, by its marker: only `--reset-step <n>` takes it
    again. The lines say what could not be taken, with the command's masked, clipped
    stderr."""
    said: list[str] = []
    again = f"`--reset-step {n}` takes it again"
    for probe in probes:
        if probe.snapshot is None or any(
            state.snapshot(n, probe.id + m) is not None for m in MARKERS
        ):
            continue
        code, out, err = ops_probe.run_probe_full(
            probe.snapshot, cwd, extra=_env(probe, started), timeout=_timeout(probe)
        )
        if code != 0:
            why = "timed out" if code == ops_probe.TIMED_OUT else f"exit {code}"
            state.save_snapshot(n, probe.id + FAILED, why)
            said.append(f"  probe {probe.id}: its snapshot did not run ({why}); {again}")
            said += [f"    | {line}" for line in mask.clip_output(err, ()).splitlines()]
            continue
        if len(out.encode()) > SNAPSHOT_MAX:
            state.save_snapshot(n, probe.id + TOO_LARGE, "")
            said.append(f"  probe {probe.id}: its snapshot is too large to keep; {again}")
            continue
        state.save_snapshot(n, probe.id, out)
        said.append(f"  probe {probe.id}: snapshot saved")
    return said


def run_probes(
    probes: Sequence[Probe], cwd: Path, state: HostTesterState, n: int, started: str
) -> list[ProbeResult]:
    """Each probe's `run`, then its `compare` against the saved snapshot; it supports only
    when every command exits 0."""
    results: list[ProbeResult] = []
    for probe in probes:
        steps: list[tuple[str, dict[str, str]]] = []
        if probe.run is not None:
            steps.append((probe.run, _env(probe, started)))
        failed: ProbeResult | None = None
        if probe.compare is not None:
            saved = state.snapshot(n, probe.id)
            if saved is None:
                failed_at = state.snapshot(n, probe.id + FAILED)
                if state.snapshot(n, probe.id + TOO_LARGE) is not None:
                    why = "snapshot too large"
                elif failed_at is not None:
                    why = f"its snapshot did not run ({failed_at.read_text().strip()})"
                else:
                    why = "no snapshot was taken"
                failed = ProbeResult(probe.id, False, f"does not confirm: {why}", "", "")
            else:
                steps.append((probe.compare, _env(probe, started, {SNAPSHOT_ENV: str(saved)})))
        last = ("", "")
        for command, env in () if failed else steps:
            ok, why, shown, recorded = _outcome(probe, command, cwd, env)
            last = (shown, recorded)
            if not ok:
                failed = ProbeResult(probe.id, False, f"does not confirm: {why}", shown, recorded)
                break
        results.append(failed or ProbeResult(probe.id, True, "supports", *last))
    return results


def show(results: Sequence[ProbeResult], say: Callable[[str], None]) -> None:
    """Print each result and its masked, clipped output (R20)."""
    for r in results:
        say(f"  probe {r.line()}")
        for line in r.shown.splitlines():
            say(f"    | {line}")


def with_probes(answer: str, text: str, results: Sequence[ProbeResult]) -> str:
    """The evidence to record: the operator's own words, then each probe and its result;
    a `ran` over a probe that did not confirm adds "operator judged ran" (R20)."""
    if not results:
        return text
    parts = [text] if text else []
    parts.append("probes: " + "; ".join(r.evidence() for r in results))
    if answer == "ran" and any(not r.supports for r in results):
        parts.append(JUDGED)
    return " | ".join(parts)
