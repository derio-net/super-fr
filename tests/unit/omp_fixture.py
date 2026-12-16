"""A fake omp sessions directory laid out from the CAPTURED session files
(`tests/fixtures/omp/sessions/`, omp 19.6.1) — never composed from a guess.

omp's layout (plan journal omp-h4): a main session is
`<sessions>/<cwd slug>/<timestamp>_<uuid>.jsonl`; a `task` subagent's file is
`<main file stem>/<AgentId>.jsonl`, its header naming the parent in `parentSession`.
The capture redacted every host path, so the layout re-points `parentSession` at the
copy; a test that needs another command, tool or agent edits the COPY through
`edit`, naming what it replaced.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "omp" / "sessions"

MAIN_ID = "01a2787a-7b4f-7057-9ca5-e87b17fd9fe3"
SUB_ID = "01a2787a-9303-7721-ae0c-16233cd2f2bf"
AGENT = "NecessaryRattlesnake"
MAIN_STEM = f"2026-12-15T06-53-42-607Z_{MAIN_ID}"

Edit = Callable[[list[dict[str, Any]]], None]


@dataclass(frozen=True)
class Layout:
    root: Path
    main: Path
    sub: Path

    def env(self, session: str = MAIN_ID, **more: str) -> dict[str, str]:
        return {
            "FR_HARNESS": "omp",
            "PI_SESSION_ID": session,
            "FR_OMP_SESSIONS_DIR": str(self.root),
            **more,
        }


def _read(name: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (FIXTURES / name).read_text().splitlines() if line]


def _write(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def lay_out(
    tmp_path: Path, *, edit_main: Edit | None = None, edit_sub: Edit | None = None
) -> Layout:
    root = tmp_path / "sessions"
    main = root / "--work-fixture-repo--" / f"{MAIN_STEM}.jsonl"
    sub = main.with_suffix("") / f"{AGENT}.jsonl"
    main_records, sub_records = _read("main.jsonl"), _read("subagent.jsonl")
    for record in sub_records:
        if record.get("type") == "session":
            record["parentSession"] = str(main)
    if edit_main:
        edit_main(main_records)
    if edit_sub:
        edit_sub(sub_records)
    _write(main, main_records)
    _write(sub, sub_records)
    return Layout(root, main, sub)


def tool_calls(records: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    """Every `toolCall` block named `name` of the assistant messages (editable in place)."""
    return [
        block
        for record in records
        for block in (record.get("message") or {}).get("content", [])
        if isinstance(block, dict) and block.get("type") == "toolCall" and block.get("name") == name
    ]
