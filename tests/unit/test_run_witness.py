"""The one parser and formatter of a `tests` witness (spec
2026-12-batch-queue-delivery-evidence §C, P1.T3.S1)."""

from __future__ import annotations

import pytest
from fr.run.witness import Witness, parse_witness

HEAD, BASE, MERGE, TREE = "a" * 40, "b" * 40, "c" * 40, "d" * 64
DIGEST = "e" * 64
LOG = "suite.log@0123456789ab"


@pytest.mark.parametrize(
    "text",
    [
        f"ci:{HEAD}+{BASE};tree={TREE}",  # schema 1
        f"ci:{HEAD}+unknown;tree={TREE}",
        f"ci:{HEAD}+{BASE};proof={MERGE}.{DIGEST};tree={TREE}",  # schema 2, current base
        LOG,  # a fresh log
        f"{LOG};tree={TREE}",  # a phase's log
        f"{LOG};base={BASE};tree={TREE}",  # schema 2
        f"{LOG};base=local;tree={TREE}",  # schema 2 with no remote
        f"reused:phase/1:{LOG};base={BASE};tree={TREE}",
        f"reused:phase/2:ci:{HEAD}+{BASE};proof={MERGE}.{DIGEST};tree={TREE}",
        # the two forms of queue-verified delivery
        f"ci:{HEAD}+{BASE};landing=queue;proof={MERGE}.{DIGEST};tree={TREE}",
        f"{LOG};base={BASE};landing=queue;tree={TREE}",
        f"reused:phase/1:{LOG};base={BASE};landing=queue;tree={TREE}",
    ],
)
def test_every_form_round_trips(text: str) -> None:
    parsed = parse_witness(text)
    assert parsed is not None
    assert parsed.text() == text


def test_a_queue_ci_witness_names_the_tested_head_base_merge_and_runs() -> None:
    w = parse_witness(f"ci:{HEAD}+{BASE};landing=queue;proof={MERGE}.{DIGEST};tree={TREE}")
    assert w == Witness("ci", tested=HEAD, base=BASE, proof=f"{MERGE}.{DIGEST}", queue=True,
                        tree=TREE)  # fmt: skip
    assert (w.merge, w.digest) == (MERGE, DIGEST)


def test_a_reuse_names_its_unit_and_reads_through_to_the_witness() -> None:
    w = parse_witness(f"reused:phase/1:{LOG};base={BASE};landing=queue;tree={TREE}")
    assert w is not None and w.reused_from == "phase/1" and w.kind == "log"
    assert (w.log, w.base, w.queue, w.tree) == (LOG, BASE, True, TREE)
    assert w.inner().text() == f"{LOG};base={BASE};landing=queue;tree={TREE}"


def test_a_current_base_witness_does_not_rely_on_the_queue() -> None:
    w = parse_witness(f"ci:{HEAD}+{BASE};proof={MERGE}.{DIGEST};tree={TREE}")
    assert w is not None and not w.queue


@pytest.mark.parametrize(
    "text",
    [
        "",
        "ci:",
        f"ci:{HEAD};tree={TREE}",  # no base
        f"ci:{HEAD}+{BASE};tree={TREE};landing=queue",  # out of order
        f"ci:{HEAD}+{BASE};landing=merge;tree={TREE}",
        f"ci:{HEAD}+{BASE};proof={MERGE}.{DIGEST};proof={MERGE}.{DIGEST};tree={TREE}",
        f"{LOG};color=red;tree={TREE}",
        f";base={BASE};tree={TREE}",
        "reused:phase/1",
        # relying on the queue, whose recheck hands these to git (l-security-r1)
        f"ci:--prune+{BASE};landing=queue;proof={MERGE}.{DIGEST};tree={TREE}",
        f"ci:{HEAD}+unknown;landing=queue;proof={MERGE}.{DIGEST};tree={TREE}",
        f"ci:{HEAD}+{BASE};landing=queue;proof=--prune.{DIGEST};tree={TREE}",
        f"ci:{HEAD}+{BASE};landing=queue;proof={MERGE[:12]}.{DIGEST};tree={TREE}",
        f"ci:{HEAD}+{BASE};landing=queue;tree={TREE}",
        f"{LOG};base=refs/heads/main;landing=queue;tree={TREE}",
        f"{LOG};landing=queue;tree={TREE}",
        f"reused:phase/1:{LOG};base=HEAD;landing=queue;tree={TREE}",
    ],
)
def test_anything_else_is_no_witness(text: str) -> None:
    assert parse_witness(text) is None
