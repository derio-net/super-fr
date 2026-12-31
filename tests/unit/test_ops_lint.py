"""An `apply` that only prints acts on nothing (gh#1614): the predicate, self-review's
error and `fr ops apply`'s refusal to count it as applied."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.ops.lint import early_reader, print_only

from tests.unit.test_ops_apply import FakePrompt, World, op, run


@pytest.mark.parametrize(
    "command",
    [
        'echo "Build and push ghcr.io/example/img:v0.1.2, then make it public"',
        "printf '%s\\n' 'run: docker buildx build --push .'",
        "cat <<EOF\ndocker buildx build --push -t x .\nkubectl apply -f y\nEOF",
        "cat <<'EOF'\nrm -rf /srv/data\nEOF\necho done",
        # the frank shape: compute the tag, then print the command instead of running it
        'TAG="$(git rev-parse --short HEAD)"\necho "docker buildx build --push -t img:$TAG ."',
        "echo one; echo two && printf x || true",
        "echo hi >&2",
        "echo hi > /dev/stderr",
        ":",
        "# only a comment\necho note",
        # review: unquoted substitutions beside a separator, nested ones, value-only bodies
        'TAG=$(git rev-parse --short HEAD); echo "docker push img:$TAG"',
        'echo "tag: $(git describe --tags $(git rev-list -n1 HEAD))"',
        'for f in a b; do echo "$f"; done',
        "command echo hi",
        "/bin/echo hi",
        'echo "$((1 << 2))"',
    ],
)
def test_a_command_that_only_prints_is_print_only(command: str) -> None:
    assert print_only(command)


@pytest.mark.parametrize(
    "command",
    [
        "docker buildx build --push -t img .",
        'TAG="$(git rev-parse HEAD)"\ndocker push "img:$TAG"',
        "echo start && kubectl apply -f k8s/",
        "echo secret | gh secret set NAME",
        "cat manifest.yaml | kubectl apply -f -",
        "echo value > config/setting.txt",
        "printf x >> log.txt",
        "cat > out.yaml <<EOF\na: 1\nEOF",
        "bash scripts/deploy.sh",
        "./scripts/apply.sh --yes",
        "if true; then gh api -X PUT repos/x; fi",
        "sudo systemctl restart x",
        "echo a # a trailing comment\ndocker push img",  # the comment must not eat the newline
        # review (gh#1614): a substitution's body runs, so it is judged too
        "TAG=$(git rev-parse HEAD); docker push img:$TAG",
        "echo $(date); rm x",
        "echo $(date)|tee f",
        "echo $(date)>f",
        'OUT="$(kubectl apply -f m.yaml)"',
        "echo $(docker push x)",
        "echo `rm x`",
        "cat <(rm x)",
        ": ${X:=$(rm y)}",
        'echo "$(a $(rm b))"',
        "cat <<EOF\n$(docker push img)\nEOF",  # an unquoted heredoc body expands
        "git push origin HEAD",
        # review: a `<<` that opens no heredoc must not hide the next lines
        'echo "x <<EOF"\nrm x',
        "cat <<<EOF\nrm x",
        "# see <<EOF\nrm x",
        "echo $((1 << 2))\nrm x",
        # review: digits are a file after a plain `>`; `<>` opens a file for writing
        "echo x > 1",
        "cat <>f",
        "",
        "echo 'unterminated",  # unparseable: not judged, so never flagged
    ],
)
def test_a_command_that_can_act_is_not_print_only(command: str) -> None:
    assert not print_only(command)


def test_apply_does_not_count_a_print_only_apply_as_applied() -> None:
    """The false-DONE path: the echo exits 0 and the op must NOT be applied or
    recorded done; it is a manual step, and its text is shown."""
    w = World()
    o = op("img", apply='echo "docker buildx build --push"', mutating=True)
    res = run([o], w, FakePrompt(), yes=True, yes_mutating=True)
    assert w.ran == []
    assert w.written == []
    assert res.steps[-1].outcome == "manual"
    assert "only prints" in res.steps[-1].message
    assert "docker buildx build --push" in res.steps[-1].message


def _review_errors(plan_dir: Path) -> list[str]:
    from fr.parser import parse as parse_plan
    from fr.plan_ops import self_review

    return [i.message for i in self_review(parse_plan(plan_dir)) if i.severity == "error"]


def _with_ops(tmp_path: Path, monkeypatch, ops_yaml: str) -> Path:
    from tests.unit.test_ops_artifacts import _plan

    plan_dir = _plan(tmp_path, monkeypatch)
    (plan_dir / "ops.yaml").write_text(ops_yaml)
    return plan_dir


def test_self_review_errors_on_a_print_only_apply(tmp_path: Path, monkeypatch) -> None:
    plan_dir = _with_ops(
        tmp_path,
        monkeypatch,
        "schema_version: 2\nops:\n"
        "  - id: premerge-image\n    summary: build and push the image\n"
        "    phase: pre-merge\n    mutating: true\n"
        "    check: docker manifest inspect img:v1\n"
        '    apply: echo "docker buildx build --push -t img:v1 ."\n',
    )
    errors = [e for e in _review_errors(plan_dir) if "premerge-image" in e]
    assert len(errors) == 1, errors
    assert "only prints" in errors[0] and "commands:" in errors[0]


def test_self_review_accepts_an_apply_that_acts(tmp_path: Path, monkeypatch) -> None:
    plan_dir = _with_ops(
        tmp_path,
        monkeypatch,
        "schema_version: 2\nops:\n"
        "  - id: premerge-image\n    summary: build and push the image\n"
        "    phase: pre-merge\n    mutating: true\n"
        "    check: docker manifest inspect img:v1\n"
        "    apply: docker buildx build --push -t img:v1 .\n",
    )
    assert not [e for e in _review_errors(plan_dir) if "premerge-image" in e]


def test_a_done_entry_says_whether_the_apply_ran() -> None:
    """Audit finding (gh#1614): an op found already DONE and an op fr applied wrote the
    same `result: done` entry, so no journal could tell whether an apply acted. The
    entry now says which."""
    from fr.ops.apply import APPLIED_DONE, FOUND_DONE

    found, applied = World(done={"a"}), World()
    run([op("a")], found)
    run([op("b")], applied, FakePrompt(), yes=True)
    assert found.ran == [] and found.written[-1]["reason"] == FOUND_DONE
    assert applied.ran and applied.written[-1]["reason"] == APPLIED_DONE
    assert FOUND_DONE != APPLIED_DONE and "not run" in FOUND_DONE


# ------------------------------------------------ gh#2002: a reader that stops early


@pytest.mark.parametrize(
    ("command", "reader"),
    [
        ("gh api x --jq y | grep -q true", "grep -q true"),
        ("git ls-tree HEAD | head -1", "head -1"),
        ("a | sort | grep -Eq 'x|y'", "grep -Eq x|y"),
        ("a |\n  grep -m1 x", "grep -m1 x"),
        ("a | grep --max-count=1 x >/dev/null", "grep --max-count=1 x > /dev/null"),
        ('test -n "$(a | head -n 1)"', "head -n 1"),
        ("if a | grep -q x; then b; fi", "grep -q x"),
        ("(a)|LC_ALL=C grep -lq x", "LC_ALL=C grep -lq x"),
        ("a | (grep -q x)", "grep -q x"),
        ("a | timeout 5 grep -q x", "timeout 5 grep -q x"),
        ("a | env LC_ALL=C /opt/bin/grep -q x", "env LC_ALL=C /opt/bin/grep -q x"),
        ("a | rg -q x", "rg -q x"),
        ("a | 2>/dev/null grep -q x", "2 > /dev/null grep -q x"),
        ("a | \\\n  grep -q x", "grep -q x"),
        ("a | sed 1q", "sed 1q"),
        ("a | sed -n '/x/{p;q}'", "sed -n /x/{p;q}"),
        ("a | awk '{print; exit}'", "awk {print; exit}"),
    ],
)
def test_a_reader_that_may_stop_before_the_writer_ends_is_found(command: str, reader: str) -> None:
    assert early_reader(command) == reader


@pytest.mark.parametrize(
    "command",
    [
        "gh api x | grep -c true >/dev/null",
        "a | grep -v README.md",
        "a | grep -e q",
        "a | grep -eq x",  # the pattern `q`
        "a | sed -n 1p",
        "a | sed 's/ q/q/'",
        "a | awk '/x/{n=1} END{exit !n}'",
        "a | head -n -1",
        "set +o pipefail; a | grep -q x",
        "case $x in foo|head) b;; esac",
        "[[ $x =~ (a|head) ]]",
        "a || grep -q x file",
        "grep -q x file; head -1 file",
        "a | tee log; head -1 log",
        "echo 'a | grep -q b'",
        "a | grep 'unbalanced",
    ],
)
def test_a_reader_that_reads_everything_is_not(command: str) -> None:
    assert early_reader(command) is None


def test_self_review_warns_on_an_early_reader(tmp_path: Path, monkeypatch) -> None:
    from fr.parser import parse as parse_plan
    from fr.plan_ops import self_review

    plan_dir = _with_ops(
        tmp_path,
        monkeypatch,
        "schema_version: 2\nops:\n"
        "  - {id: protect, summary: s, phase: post-merge, check: a | grep -q true, apply: b}\n"
        "  - {id: fine, summary: s, phase: post-merge, check: a | grep -c true, apply: b}\n",
    )
    said = [i for i in self_review(parse_plan(plan_dir)) if "pipefail" in i.message]
    assert [i.severity for i in said] == ["warn"]
    assert "`protect`" in said[0].message and "`check:`" in said[0].message


# --- a scenario script that only prints (spec 2026-12-batch-premerge-ops-coverage R25) ------

PRINTS = """#!/usr/bin/env bash
set -euo pipefail
instructions() {
  cat <<'EOF2'
1. Start a session on the pre-release.
2. Run gh pr create --draft.
EOF2
}
instructions
if [ -t 0 ]; then read -r -p "Done? " answer; fi
exit 3
"""


def test_a_script_that_prints_a_heredoc_from_a_function_and_exits_is_print_only() -> None:
    from fr.ops.lint import script_print_only

    assert script_print_only(PRINTS)
    assert script_print_only("#!/bin/sh\necho 'walk it by hand'\nexit 2\n")


@pytest.mark.parametrize(
    "script",
    [
        PRINTS.replace("instructions\n", "instructions\nfr ops gate --run r --yes\n"),
        PRINTS.replace("instructions\n", "instructions\ngit push origin HEAD\n"),
        PRINTS.replace("  cat <<'EOF2'", "  touch /tmp/walked\n  cat <<'EOF2'"),
        PRINTS.replace("instructions\n", "instructions\n. ./lib.sh\n"),
        PRINTS.replace("instructions\n", "instructions\nsource ./lib.sh\n"),
        PRINTS.replace("EOF2\n}", "}"),  # an unclosed heredoc: unbalanced
        # p1-r8: a test that is not a terminal question checks something
        '#!/bin/sh\n[ "$(grep -c foo out.log)" -gt 0 ] || { echo FAIL; exit 1; }\necho ok\n',
        "#!/bin/sh\ntest -x ./bin/fr || { echo 'no fr'; exit 1; }\n",
        "#!/bin/bash\n[[ -s out.log ]] && echo ok\n",
        "#!/bin/sh\necho 'unclosed\n",
        "",
    ],
)
def test_a_script_that_acts_or_cannot_be_read_is_not(script: str) -> None:
    from fr.ops.lint import script_print_only

    assert not script_print_only(script)


# --- the reader of a command's chain (p1-r7, p1-r17, p1-r20, p1-r21) -------------------------

FR = ["fr", "ops"]
KX = ["kubectl", "x"]


@pytest.mark.parametrize(
    ("command", "heads"),
    [
        ("fr ops status && kubectl x", [FR, KX]),
        ("fr ops status; kubectl x", [FR, KX]),
        ("fr ops status | kubectl x", [FR, KX]),
        ("fr ops gate --run <id>; kubectl x", [FR, KX]),
        ("fr ops gate --run <id>&& kubectl x", [FR, KX]),
        ("fr ops gate --run <id>| kubectl x", [FR, KX]),
        ("(fr ops gate --run <id>); kubectl x", [FR, KX]),
        ("(fr ops gate --run <id>)&& kubectl x", [FR, KX]),
        ("fr ops gate --run <my id>| kubectl x", [FR, KX]),
        ("fr ops gate --run <my id>& kubectl x", [FR, KX]),
        ("fr ops done x < in >&2", [FR]),
        ("fr ops done x < in >| out", [FR]),
        ("fr ops status 2>&1", [FR]),
        ("fr ops status &>f", [FR]),
        ("fr ops status >>f", [FR]),
        ("fr ops apply $(kubectl x) --yes", [FR, KX]),
        ("fr ops apply `kubectl x` --yes", [FR, KX]),
        ("fr ops prove a --note 'done; kubectl x'", [FR]),
        ('fr ops prove a --note "done; kubectl x"', [FR]),
        ("fr ops status\nkubectl x", [FR, KX]),
        ("fr ops status;", [FR]),
        ("echo 'unclosed", None),
        # p1-r23: an input redirect with no space after `<` is no placeholder
        ("fr ops done x <in; kubectl delete ns x 2>/dev/null", [FR, ["kubectl", "delete"]]),
        ("fr ops done x <in; kubectl x>out", [FR, KX]),
        ("fr ops done x <in && kubectl x>out", [FR, KX]),
        ("fr ops done x <in | kubectl x>out", [FR, KX]),
        ("fr ops done x <in|kubectl>out", [FR, ["kubectl", ">"]]),
        ("fr ops done x <in $(kubectl x)>out", [FR, KX]),
        ("fr ops done x <in `kubectl x`>out", [FR, KX]),
        ("fr ops done x <in 2>&1", [FR]),
        ("fr ops done x <<EOF 2>&1\n<id>; kubectl x\nEOF", [FR]),
        ("fr ops done x <in 2>/dev/null", [FR]),
        ("fr ops done x <in >out", [FR]),
        # p1-r24: a placeholder may start with any character but a space or an operator
        ("fr ops gate --run <2026-id>| kubectl x", [FR, KX]),
        ("fr ops gate --run <2026-id>& kubectl x", [FR, KX]),
        ("fr ops gate --run <…>| kubectl x", [FR, KX]),
        ("fr ops gate --run <$ID>| kubectl x", [FR, KX]),
        ("fr ops gate --run <step 2>| kubectl x", [FR, KX]),
        ("fr ops gate --run r --gate <ops-pre|ops-post>", [FR]),
    ],
)
def test_the_chain_reader_splits_every_command_and_keeps_redirects(
    command: str, heads: list[list[str]] | None
) -> None:
    from fr.ops.lint import simple_commands

    found = simple_commands(command)
    assert (None if found is None else [argv[:2] for argv in found]) == heads
