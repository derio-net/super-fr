"""`fr.harness.TOOL_VOCABULARY` and `fr.harness.prose.scan_prose` —
2026-09-18 harness-parity-matrix spec §3.C, Phase 3.

Tool-name neutrality is enforced at the canonical source rather than
translated at sync time (§3.C): the mirrors stay byte-identical, so the
only lever left is a scan over the canonical prose (and its byte-identical
copies) that fails on a harness-specific tool name named OUTSIDE an
explicitly scoped `**Harness — <topic>:**` clause.

A scoped clause is not a free pass for any mention: it is only a pass when
it actually serves more than one harness's reader — the existing,
already-load-bearing shape is `fr-goal` §5's `**Harness — dispatch:**`
paragraph, which names Claude Code's `Agent` AND Hermes's `delegate_task`
and says which is which. A clause that ends up naming only one harness's
tool is "the bug wearing a clause's shape" (spec Phase 3 dispatch prompt)
and must still fail.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import pytest
from fr.harness import ARGUMENT_VOCABULARY, HARNESSES, TOOL_VOCABULARY
from fr.harness.model import HarnessError
from fr.harness.prose import Violation, require_every_harness, scan_prose

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]


# --- TOOL_VOCABULARY: no ambiguous tool name ---------------------------------


def test_tool_vocabulary_covers_the_three_harnesses_with_tools_of_their_own() -> None:
    assert TOOL_VOCABULARY["claude-code"] == frozenset(
        {
            "AskUserQuestion",
            "Agent",
            "Skill",
            "NotebookEdit",
            "WorktreeCreate",
            "WorktreeRemove",
            "MultiEdit",
        }
    )
    assert TOOL_VOCABULARY["hermes"] == frozenset({"delegate_task"})
    assert TOOL_VOCABULARY["opencode"] == frozenset({"tool.execute.before", "task tool"})


def test_opencodes_dispatch_tool_is_in_the_vocabulary() -> None:
    """fr-goal §5 now names OpenCode's dispatch tool (spec §3.D), so the
    vocabulary has to know it — otherwise the mention rides byte-for-byte into
    all three skill trees with nothing checking it stayed inside a scoped
    clause.

    Registered as the two-word prose form, NOT the bare tool id `task`. Spec
    §3.D asserted "no bare `task` token exists in any of the three skill
    trees today"; that is false and was false on `origin/main` — fr-execute
    §64 and fr-plan §§37/66/68 use `task` as fr's own plan noun (phase / task
    / step). Registering the bare id would fire on the repo's own domain
    vocabulary, in twelve places at once and in every future sentence about a
    plan task, which is a broken tripwire rather than a strict one. The
    trade is stated in `TOOL_VOCABULARY`'s comment: a mention written as a
    bare `task` outside a clause is NOT caught.

    Still lowercase, and `scan_prose` is case-sensitive (`re.escape`, no
    `IGNORECASE`), so this cannot collide with Claude Code's `Agent` nor with
    a capitalised `Task`; the neighbouring
    `test_no_tool_name_is_claimed_by_two_harnesses` guards the
    two-harnesses-one-name case for free."""
    assert "task tool" in TOOL_VOCABULARY["opencode"]
    assert "task" not in TOOL_VOCABULARY["opencode"], (
        "the bare tool id fires on fr's own plan noun — see the docstring"
    )


def test_no_tool_name_is_claimed_by_two_harnesses() -> None:
    for (harness_a, tools_a), (harness_b, tools_b) in combinations(TOOL_VOCABULARY.items(), 2):
        overlap = tools_a & tools_b
        assert not overlap, f"{harness_a!r} and {harness_b!r} both claim {overlap!r}"


# --- scan_prose ---------------------------------------------------------------


def test_a_bare_mention_is_a_violation_naming_the_tool_and_harness() -> None:
    text = "Collect every answer into ONE AskUserQuestion call, then STOP."
    violations = scan_prose(text)
    assert violations == [Violation(harness="claude-code", tool="AskUserQuestion", line=1)]


def test_the_same_mention_inside_a_clause_naming_every_supported_harness_is_excused() -> None:
    """The bar was two harnesses when this test was written, and this fixture
    named exactly two. Review r3-i1 raised it to every SUPPORTED harness,
    because at two a clause could excuse a Claude-only tool by name-dropping
    any second harness while telling its reader nothing — so the fixture now
    names the OpenCode arm it was missing, which is also what the real fr-goal
    §5 dispatch clause had to grow."""
    text = (
        "Some neutral lead-in text.\n"
        "\n"
        "**Harness — dispatch:** Claude Code uses the AskUserQuestion tool for the\n"
        "batched interview. Hermes instead routes the same batch through\n"
        "delegate_task(goal, context), serially. OpenCode and omp have neither — put the\n"
        "batch in your reply and end the turn.\n"
        "\n"
        "### Next section\n"
        "More neutral text.\n"
    )
    assert scan_prose(text) == []


def test_a_clause_naming_only_one_harness_is_still_a_violation() -> None:
    text = (
        "**Harness — questions:** Claude Code uses AskUserQuestion for the\n"
        "operator interview.\n"
        "\n"
        "### Next section\n"
    )
    violations = scan_prose(text)
    assert len(violations) == 1
    assert violations[0].tool == "AskUserQuestion"
    assert violations[0].harness == "claude-code"


def test_prose_naming_no_harness_tool_yields_nothing() -> None:
    text = "Put every question to the operator through your harness's question surface."
    assert scan_prose(text) == []


def test_the_real_fr_goal_dispatch_clause_passes() -> None:
    """The clause this whole rule is derived from — `fr-goal` §5's
    `**Harness — dispatch:**` paragraph — must pass. If it doesn't, the
    clause-recognition rule is wrong, not the prose."""
    text = (REPO_ROOT / "plugins" / "super-fr" / "skills" / "fr-goal" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    violations = [v for v in scan_prose(text) if v.tool in {"Agent", "delegate_task"}]
    assert violations == []


# --- Review r3-c1 / r3-i1: edges the scan must survive and must not excuse. --


def test_two_blank_lines_after_a_clause_do_not_crash_the_scan() -> None:
    """`""[0]` raised IndexError, so an ordinary blank-line PAIR after a clause
    made the neutrality scan unrunnable rather than merely wrong. An empty line
    is non-indented, so it ends the clause — which is what the module docstring
    already promised."""
    text = "**Harness — q:** Claude Code, OpenCode, Hermes and omp.\n\n\nBare: AskUserQuestion.\n"
    violations = scan_prose(text)
    assert [v.tool for v in violations] == ["AskUserQuestion"]


def test_a_clause_naming_only_two_harnesses_no_longer_excuses_a_tool() -> None:
    """The r3-i1 loophole. At the old bar of 2, a clause could excuse a
    Claude-only tool by name-dropping any second harness while telling its
    reader nothing."""
    assert scan_prose("**Harness — q:** Call AskUserQuestion. Hermes, Codex.\n"), (
        "a two-harness clause must no longer excuse a Claude-only tool"
    )


def test_a_clause_naming_every_supported_harness_excuses_its_tools() -> None:
    assert (
        scan_prose(
            "**Harness — q:** Claude Code calls `AskUserQuestion`; Hermes, omp and\n"
            "OpenCode have none — put the batch in your reply and end the turn.\n"
        )
        == []
    )


# --- `extra_tools` is gone: the flag is vocabulary now (spec §3.A) -----------


def test_the_isolation_flag_is_flagged_from_the_vocabulary_alone() -> None:
    """Was `test_extra_tools_flags_a_name_the_global_vocabulary_does_not_carry`
    (2026-09-21 agent-body spec §2.4). The flag is an `ARGUMENT_VOCABULARY`
    entry now, so no caller has to supply it — every tree sees it."""
    text = 'Dispatch it WITHOUT `isolation: "worktree"`.\n'
    assert scan_prose(text) == [
        Violation(harness="claude-code", tool='isolation: "worktree"', line=1)
    ]


def test_the_isolation_flag_is_excused_by_a_scoped_clause_like_any_tool() -> None:
    """Was `test_an_extra_tool_is_excused_by_a_scoped_clause_like_any_other`."""
    text = (
        '**Harness — dispatch isolation:** Claude Code can pass `isolation: "worktree"`;\n'
        "OpenCode, Hermes and omp have no such argument, so the case cannot arise.\n"
    )
    assert scan_prose(text) == []


def test_scanning_does_not_mutate_either_vocabulary() -> None:
    """Was `test_extra_tools_does_not_mutate_the_global_vocabulary`: a scan
    that leaked state into a vocabulary would change what every later scan
    reports."""
    tools_before = {harness: set(tools) for harness, tools in TOOL_VOCABULARY.items()}
    arguments_before = {harness: dict(args) for harness, args in ARGUMENT_VOCABULARY.items()}
    scan_prose('isolation: "worktree", run_in_background, AskUserQuestion\n')
    assert {harness: set(tools) for harness, tools in TOOL_VOCABULARY.items()} == tools_before
    assert {harness: dict(args) for harness, args in ARGUMENT_VOCABULARY.items()} == (
        arguments_before
    )


def test_scan_prose_rejects_an_extra_tools_keyword() -> None:
    """The per-call escape hatch is removed (spec §3.A): a name worth flagging
    belongs in a vocabulary every tree shares, not in one caller's argument."""
    with pytest.raises(TypeError, match="extra_tools"):
        scan_prose("text\n", extra_tools={"WhateverTool": "claude-code"})  # type: ignore[call-arg]


def test_an_unsupported_harness_label_does_not_count_toward_the_bar() -> None:
    """`codex`/`copilot-cli` have no reader to serve yet, so naming them cannot
    help a clause clear the bar."""
    assert scan_prose(
        "**Harness — q:** Claude Code calls AskUserQuestion. Codex, Copilot CLI.\n"
    ), "unsupported labels must not substitute for a supported harness"


# --- ARGUMENT_VOCABULARY: harness-specific arguments (spec §3.A) ------------


def test_argument_vocabulary_is_keyed_by_exactly_the_harnesses() -> None:
    """2026-09-22 harness-argument-neutrality spec §3.A. Same closed-world
    rule as `TOOL_VOCABULARY`: every member of `HARNESSES` gets a key, none
    extra — a harness with no arguments of its own maps to an empty dict
    rather than a missing key. Asserts the KEYS only; the populated values
    are pinned by the table test below."""
    assert set(ARGUMENT_VOCABULARY) == set(HARNESSES)


def test_argument_vocabulary_is_exactly_the_spec_table() -> None:
    """Spec §3.A's table, verbatim — name and pattern. OpenCode's `timeout`
    is deliberately absent (ordinary English; stated as a limit)."""
    patterns = {
        harness: {name: pattern.pattern for name, pattern in arguments.items()}
        for harness, arguments in ARGUMENT_VOCABULARY.items()
    }
    assert patterns == {
        "claude-code": {
            'isolation: "worktree"': r"""isolation["'`]?\s*[:=]\s*["'`]?worktree(?![\w-])""",
            "run_in_background": r"\brun_in_background\b",
        },
        "hermes": {
            "background=true": r"\bbackground\s*[:=]\s*(?:true|True)\b",
            "notify_on_complete": r"\bnotify_on_complete\b",
        },
        "opencode": {},
        "omp": {"isolated": r"\bisolated\b(?=\s*[:=]\s*[`\"']?true\b)"},
        "codex": {},
        "copilot-cli": {},
    }


def test_no_name_is_claimed_by_two_harnesses_across_both_vocabularies() -> None:
    """Review p1r-m2: the uniqueness guard spans tool names AND argument names,
    since `scan_prose` reports both through one `Violation.tool` field — a name
    claimed twice, in either vocabulary or across them, could not say which
    harness a mention serves."""
    names = {
        harness: set(TOOL_VOCABULARY[harness]) | set(ARGUMENT_VOCABULARY[harness])
        for harness in HARNESSES
    }
    for (harness_a, names_a), (harness_b, names_b) in combinations(names.items(), 2):
        overlap = names_a & names_b
        assert not overlap, f"{harness_a!r} and {harness_b!r} both claim {overlap!r}"
    for harness in HARNESSES:
        both = set(TOOL_VOCABULARY[harness]) & set(ARGUMENT_VOCABULARY[harness])
        assert not both, f"{harness!r} claims {both!r} as both a tool and an argument"


@pytest.mark.parametrize(
    "spelling",
    [
        'isolation:"worktree"',
        "isolation: 'worktree'",
        'isolation="worktree"',
        'isolation: "worktree"',
        "isolation=worktree",
        # Review p2r-2: the dispatch tool's own input shape, and a backticked value.
        '"isolation": "worktree"',
        "'isolation': 'worktree'",
        "isolation: `worktree`",
    ],
)
def test_every_spelling_of_the_isolation_flag_is_the_claude_code_argument(spelling: str) -> None:
    text = f"Dispatch it with {spelling} set.\n"
    assert scan_prose(text) == [
        Violation(harness="claude-code", tool='isolation: "worktree"', line=1)
    ]


@pytest.mark.parametrize(
    ("text", "harness", "name"),
    [
        ("Run the suite with run_in_background, then wait.", "claude-code", "run_in_background"),
        ("Call terminal with background=true and poll.", "hermes", "background=true"),
        ("Call terminal with background = true and poll.", "hermes", "background=true"),
        # Review p2r-3: Hermes is Python, and YAML/JSON-ish configs use a colon.
        ("Call terminal(cmd, background=True) and poll.", "hermes", "background=true"),
        ("Set background: true on the call.", "hermes", "background=true"),
        ("Pass notify_on_complete so you hear back.", "hermes", "notify_on_complete"),
    ],
)
def test_a_bare_argument_is_a_violation_naming_its_harness(
    text: str, harness: str, name: str
) -> None:
    assert scan_prose(text + "\n") == [Violation(harness=harness, tool=name, line=1)]


@pytest.mark.parametrize(
    "argument",
    ['isolation: "worktree"', "run_in_background", "background=true", "notify_on_complete"],
)
def test_an_argument_inside_a_valid_clause_is_excused(argument: str) -> None:
    text = (
        f"**Harness — long commands:** Claude Code, Hermes, omp and OpenCode differ; one of\n"
        f"them takes `{argument}`, and each reader is told what to do.\n"
    )
    assert scan_prose(text) == []


def test_an_argument_inside_a_one_harness_clause_is_still_a_violation() -> None:
    text = "**Harness — long commands:** Claude Code takes run_in_background.\n"
    assert [v.tool for v in scan_prose(text)] == ["run_in_background"]


def test_argument_patterns_are_case_sensitive_and_word_bounded() -> None:
    """A longer identifier that merely contains an argument name is not the
    argument, nor is a different value of the flag. (This test used to pin
    `background=True` as ordinary prose — review p2r-3: it is Hermes' Python
    spelling, and is now flagged above.)"""
    assert scan_prose("my_run_in_background_helper\n") == []
    assert scan_prose("background=TRUE is not a spelling anyone writes\n") == []
    # Review p2r-7: a hyphenated value is a different word, as for tool names.
    assert scan_prose('isolation: "worktree-mode"\n') == []


def test_the_import_time_key_check_names_the_mapping_it_rejects() -> None:
    """Review p1r-m2: `prose.py` checks every harness-keyed mapping it consumes
    at import, and the error names THAT mapping — the old message blamed
    `TOOL_VOCABULARY` while checking `_HARNESS_LABELS`."""
    require_every_harness("ARGUMENT_VOCABULARY", ARGUMENT_VOCABULARY)
    broken = {harness: {} for harness in HARNESSES if harness != "hermes"}
    with pytest.raises(
        HarnessError, match=r"^ARGUMENT_VOCABULARY disagrees with HARNESSES: \['hermes'\]$"
    ):
        require_every_harness("ARGUMENT_VOCABULARY", broken)


# --- Headings are not instructions (spec §3.B) --------------------------------


@pytest.mark.parametrize(
    "heading",
    [
        "## Plan Skill Override",
        "### 1. Agent sessions, pods and CI always land non-interactive",
        "# Skill",
        "###### MultiEdit",
    ],
)
def test_a_heading_is_not_flagged(heading: str) -> None:
    """A heading names a topic, never an instruction — `## Plan Skill Override`
    and `### 1. Agent sessions ...` are real headings in the rules family."""
    assert scan_prose(heading + "\n") == []


def test_the_same_word_in_a_body_line_is_still_flagged() -> None:
    text = "## Plan Skill Override\n\nInvoke the Skill tool to load it.\n"
    assert scan_prose(text) == [Violation(harness="claude-code", tool="Skill", line=3)]


def test_only_a_real_atx_heading_is_exempt() -> None:
    """`^#{1,6} ` — a hash run with no space, seven hashes, or an indented hash
    is not a heading, and does not escape the scan."""
    for line in ("#Skill", "####### Skill", "  ## Skill"):
        assert [v.tool for v in scan_prose(line + "\n")] == ["Skill"], line


# --- Review p2r-4 / p2r-5: what a heading is, and what it is not --------------


def test_a_hash_comment_inside_a_fenced_block_is_not_a_heading() -> None:
    """`# ...` inside a code fence is a shell/YAML comment a reader may copy,
    not a heading; only a heading OUTSIDE a fence is exempt."""
    text = "Run it:\n\n```bash\n# pass run_in_background here\n```\n"
    assert [v.tool for v in scan_prose(text)] == ["run_in_background"]


def test_a_real_heading_after_a_closed_fence_is_still_exempt() -> None:
    text = "```\ncode\n```\n\n## Plan Skill Override\n"
    assert scan_prose(text) == []


def test_a_heading_cannot_name_a_harness_for_a_clause() -> None:
    """A clause is valid only if its PROSE names every harness; a heading line
    inside its span names a topic, so it does not count."""
    text = "**Harness — x:** Claude Code and OpenCode.\n## Hermes\nAgent\n"
    assert [v.tool for v in scan_prose(text)] == ["Agent"]
