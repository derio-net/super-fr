"""The 2026-10-02 archive page replaces the three dated fragments.

Spec 2026-11-30-history-page-ux R11, design §E.

The archive under `docs/triage/derio-net--super-fr/history/archive/` is a frozen record: its
heading says so, it names no host outside derio-net, and no file under `docs/triage/` keeps the
private claude.ai artifact link.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
TRIAGE = ROOT / "docs" / "triage" / "derio-net--super-fr"
ARCHIVE = TRIAGE / "history" / "archive" / "2026-10-02.html"
MANIFEST = TRIAGE / "history" / "manifest.yaml"
HEADING = "Triage history, 2026-10-02 — a frozen record, not updated"
ALLOWED_HOSTS = frozenset({"fonts.googleapis.com", "fonts.gstatic.com"})


def test_the_2026_10_02_archive_has_its_frozen_heading() -> None:
    assert ARCHIVE.is_file(), f"missing {ARCHIVE}"
    match = re.search(r"<h1\b[^>]*>(.*?)</h1>", ARCHIVE.read_text(encoding="utf-8"), re.S)
    assert match is not None, "the archive has no <h1>"
    heading = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", match.group(1))).strip()
    assert heading == HEADING


def test_the_archive_names_no_third_party_host() -> None:
    text = ARCHIVE.read_text(encoding="utf-8")
    urls = re.findall(r"https?://[^\s\"'<>)]+", text)
    assert urls, "the archive names no URL at all; the scan would prove nothing"
    for url in urls:
        host, _, path = re.sub(r"^https?://", "", url).partition("/")
        if host == "github.com":
            assert path.startswith("derio-net/"), url
        else:
            assert host in ALLOWED_HOSTS, url


def test_no_file_under_docs_triage_holds_the_claude_ai_link() -> None:
    holders = []
    for path in TRIAGE.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if "claude.ai" in text:
            holders.append(str(path.relative_to(ROOT)))
    assert holders == []


def test_the_history_manifest_names_replay_waves_and_archive_only() -> None:
    assert yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) == {
        "sections": ["replay", "finished-waves", "archive"],
    }
