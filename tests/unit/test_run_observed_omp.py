"""The omp backend of `fr.run.observed` and `fr.run.omp_store` (spec
2026-12-15-omp-harness R14, §F; Test Plan 9), over omp 19.6.1's CAPTURED session
files (`tests/fixtures/omp/sessions/`, laid out by `tests.unit.omp_fixture`).
"""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

from fr.run import observed
from fr.run import omp_store as omp
from fr.run.observed import walks_run
from fr.run.telemetry import (
    answered_rounds_since,
    operator_answered_since,
    orchestrator_ran_since,
    orchestrator_wrote_since,
    run_session,
)

from tests.unit.omp_fixture import AGENT, MAIN_ID, SUB_ID, lay_out, tool_calls

BEFORE = "2026-12-15T06:50:00+00:00"
"""Before the capture's first record (06:53:42Z)."""
AFTER_OPENING = "2026-12-15T06:53:44+00:00"
"""After the capture's one user message (06:53:42.860Z)."""
PIN = "export FR_HARNESS_FR='/opt/fr bin/it'\\''s' FR_HARNESS=omp; "
"""What the omp extension's `pinPrefix` writes for an identity with a space and a quote."""


def _t(text: str) -> _dt.datetime:
    return _dt.datetime.fromisoformat(text)


# --- finding the session ---------------------------------------------------------


def test_the_store_finds_a_session_by_its_file_name_in_the_environment(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    found = omp.find_session_file(layout.env(SUB_ID, PI_SESSION_FILE=str(layout.sub)), SUB_ID)

    assert found == layout.sub


def test_the_store_finds_a_main_session_by_id_under_the_sessions_directory(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert omp.find_session_file(layout.env(), MAIN_ID) == layout.main


def test_the_store_finds_a_subagent_by_the_id_in_its_header(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert omp.find_session_file(layout.env(), SUB_ID) == layout.sub


def test_a_subagent_walks_to_the_root_session_by_its_parent_session_header(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert omp.root_file(layout.sub, layout.root) == layout.main
    assert omp.root_session_id(layout.env(), SUB_ID) == MAIN_ID


def test_a_subagent_walks_to_the_root_beside_its_directory_when_the_header_path_is_gone(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    records = omp.read_records(layout.sub)
    assert records is not None
    records[1]["parentSession"] = "/home/user/.omp/agent/sessions/moved-away.jsonl"
    layout.sub.write_text("".join(__import__("json").dumps(r) + "\n" for r in records))

    assert omp.root_file(layout.sub, layout.root) == layout.main


def test_the_view_of_a_subagents_command_is_the_root_sessions(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    view = observed.observed_session(layout.env(SUB_ID, PI_SESSION_FILE=str(layout.sub)))

    assert isinstance(view, observed.OmpSession)
    assert view.path == layout.main
    assert view.session == MAIN_ID
    assert run_session(layout.env(SUB_ID)) == MAIN_ID


def test_no_session_file_is_no_view(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert observed.observed_session(layout.env("00000000-0000-0000-0000-000000000000")) is None
    assert observed.observed_session({"FR_HARNESS": "omp"}) is None


# --- an operator answer after a gate opened --------------------------------------


def test_an_operator_message_after_the_gate_opened_is_an_answered_round(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, at_home=True)

    rounds = answered_rounds_since(layout.env(), BEFORE)

    assert rounds is not None and len(rounds) == 1
    assert "task tool with exactly one item" in rounds[0].answer_texts[0]
    assert operator_answered_since(layout.env(), BEFORE) is True


def test_an_operator_message_before_the_gate_opened_is_not_an_answer(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, at_home=True)

    assert operator_answered_since(layout.env(), AFTER_OPENING) is False
    assert answered_rounds_since(layout.env(), AFTER_OPENING) == []


def test_a_message_the_agent_wrote_to_a_subagent_is_never_an_operator_answer(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    sub = observed.OmpSession(layout.sub, SUB_ID)

    assert sub.answered_rounds(_t(BEFORE)) == []


# --- a command that wrote a log, the pin prefix taken off ------------------------


def _log_writer(log: Path) -> object:
    def edit(records: list[dict]) -> None:
        # The capture's bash command is `export FR_REWRITE=1; echo ...`: the extension's
        # rewrite, stored as the agent's command (omp-h4). Re-point it at the pin prefix
        # the shipped extension writes and a redirect to `log`.
        command = PIN + f"pytest -q > {log} 2>&1"
        for call in tool_calls(records, "bash"):
            call["arguments"]["command"] = command
        for record in records:
            data = record.get("data")
            if record.get("customType") == "tool_execution_start" and data["toolName"] == "bash":
                data["args"]["command"] = command

    return edit


def test_the_pin_prefix_is_taken_off_exactly() -> None:
    assert omp.strip_pin(PIN + "echo hi") == "echo hi"
    assert omp.strip_pin("export FR_HARNESS=omp; echo hi") == "echo hi"
    assert omp.strip_pin("export FR_OTHER=1; echo hi") == "export FR_OTHER=1; echo hi"
    assert omp.strip_pin("echo " + PIN) == "echo " + PIN


def _two_bash_calls(first: str, second: str) -> object:
    """The capture's one bash call carrying `first`, and a copy of it after it carrying
    `second`: since super-fr#2390 one session file holds commands with the pin prefix (the
    fallback) and commands as the model wrote them."""

    def edit(records: list[dict]) -> None:
        call_id = tool_calls(records, "bash")[0]["id"]

        def own(record: dict) -> bool:
            message = record.get("message") or {}
            data = record.get("data") or {}
            return (
                any(block["id"] == call_id for block in tool_calls([record], "bash"))
                or message.get("toolCallId") == call_id
                or (record.get("customType") == "tool_execution_start" and data.get("toolCallId") == call_id)
            )

        mine = [r for r in records if own(r)]
        copies = json.loads(json.dumps(mine).replace(call_id, call_id + "-2"))
        for record, command in [(r, first) for r in mine] + [(r, second) for r in copies]:
            for block in tool_calls([record], "bash"):
                block["arguments"]["command"] = command
            if record.get("customType") == "tool_execution_start":
                record["data"]["args"]["command"] = command
        for copy in copies:
            copy["id"] = copy["id"] + "-2"
        at = records.index(mine[-1]) + 1
        records[at:at] = copies

    return edit


def test_a_walk_is_witnessed_with_the_pin_prefix_and_without_it(tmp_path: Path) -> None:
    walk = "fr verification walk --run r1"
    layout = lay_out(tmp_path, edit_main=_two_bash_calls(PIN + walk, walk))  # type: ignore[arg-type]
    seen: list[str] = []

    def matches(command: str) -> bool:
        seen.append(command)
        return walks_run(command, "r1")

    windows = orchestrator_ran_since(layout.env(), matches, BEFORE)

    assert seen == [walk, walk]
    assert windows is not None and len(windows) == 2


def test_a_command_with_the_pin_prefix_that_wrote_a_log_is_found(tmp_path: Path) -> None:
    log = tmp_path / "full.log"
    layout = lay_out(tmp_path, edit_main=_log_writer(log))  # type: ignore[arg-type]

    windows = orchestrator_wrote_since(layout.env(), log, BEFORE)

    assert windows is not None and len(windows) == 1
    began, ended = windows[0]
    assert began < ended


def test_a_log_nobody_wrote_is_an_empty_answer_not_unobserved(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert orchestrator_wrote_since(layout.env(), tmp_path / "other.log", BEFORE) == []


def test_a_command_the_orchestrator_ran_is_found_by_its_match(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    windows = orchestrator_ran_since(layout.env(), lambda c: "MAIN_SID" in c, BEFORE)

    assert windows is not None and len(windows) == 1


def test_a_subagents_command_is_not_the_orchestrators(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    windows = orchestrator_ran_since(layout.env(), lambda c: "SUB_SID" in c, BEFORE)

    assert windows == []


def test_a_failed_command_is_not_a_window(tmp_path: Path) -> None:
    def fail(records: list[dict]) -> None:
        for record in records:
            message = record.get("message") or {}
            if message.get("role") == "toolResult" and message.get("toolName") == "bash":
                message["isError"] = True
                message["details"]["trace"]["status"] = 2

    layout = lay_out(tmp_path, edit_main=fail)

    assert orchestrator_ran_since(layout.env(), lambda c: "MAIN_SID" in c, BEFORE) == []


# --- who held a dispatch ---------------------------------------------------------


def _view(layout) -> observed.OmpSession:
    view = observed.observed_session(layout.env())
    assert isinstance(view, observed.OmpSession)
    return view


def test_the_dispatch_holder_is_named_with_its_agent_type_and_return(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    found = _view(layout).dispatches(_t(BEFORE))

    assert found is not None and len(found) == 1
    assert found[0].agent_id == AGENT
    assert found[0].agent_type == "task"
    assert found[0].started is not None
    assert found[0].returned is not None and "Task Complete" in found[0].returned


def test_a_child_not_yet_reported_complete_has_not_returned(tmp_path: Path) -> None:
    def running(records: list[dict]) -> None:
        records[:] = [r for r in records if r.get("customType") != "job_result"]

    layout = lay_out(tmp_path, edit_main=running)

    found = _view(layout).dispatches(_t(BEFORE))

    assert found is not None and found[0].returned is None


def test_the_spec_reviewer_dispatch_is_found_by_its_agent_name(tmp_path: Path) -> None:
    def reviewer(records: list[dict]) -> None:
        # the task item's `agent` field, as the extension's agents/ discovery names it
        for call in tool_calls(records, "task"):
            call["arguments"]["tasks"][0]["agent"] = "fr-spec-reviewer"
        # and the child's own progress entries, which must agree (l-security-r4)
        for record in records:
            message = record.get("message") or {}
            if message.get("role") == "toolResult":
                details = message.get("details") or {}
            elif record.get("customType") == "job_result":
                details = record["data"]["result"]["details"]
            else:
                continue
            for entry in details.get("progress") or []:
                entry["agent"] = "fr-spec-reviewer"

    layout = lay_out(tmp_path, edit_main=reviewer)

    found = _view(layout).dispatches(_t(BEFORE))

    assert found is not None
    assert observed.agent_name(found[0].agent_type or "") == "fr-spec-reviewer"


def test_a_dispatch_before_the_unit_opened_is_not_this_units(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert _view(layout).dispatches(_t("2026-12-15T07:00:00+00:00")) == []


def test_the_child_view_reads_the_subagents_own_file_and_a_stranger_is_false(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    view = _view(layout)

    child = view.child(AGENT)

    assert isinstance(child, observed.OmpSession)
    assert child.path == layout.sub
    assert view.child("SomeoneElse") is False


# --- screenshot opens ------------------------------------------------------------


def test_a_read_of_a_screenshot_is_found_by_its_absolute_path(tmp_path: Path) -> None:
    shot = tmp_path / "shots" / "a.png"

    def read_shot(records: list[dict]) -> None:
        # The capture holds no image read: turn the subagent's `write` call into a `read`
        # whose input is the shape of tests/fixtures/omp/tool_call/read-skill.json.
        for call in tool_calls(records, "write"):
            call["name"], call["arguments"] = "read", {"path": str(shot)}

    layout = lay_out(tmp_path, edit_sub=read_shot)
    child = _view(layout).child(AGENT)
    assert isinstance(child, observed.OmpSession)

    assert child.first_read(shot, _t(BEFORE)) is not None
    assert child.first_read(tmp_path / "shots" / "b.png", _t(BEFORE)) is False


def test_a_script_run_in_a_shell_is_found(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert _view(layout).first_shell_executing(Path("/work/none.sh"), _t(BEFORE)) is False


# --- a store fr cannot read ------------------------------------------------------


def test_an_unreadable_session_file_is_unobserved_everywhere(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, at_home=True)
    layout.main.write_text("not json at all\n")

    assert operator_answered_since(layout.env(), BEFORE) is None
    assert orchestrator_wrote_since(layout.env(), tmp_path / "x.log", BEFORE) is None
    view = observed.OmpSession(layout.main, MAIN_ID)
    assert view.dispatches(_t(BEFORE)) is None
    assert view.first_read(tmp_path / "x", _t(BEFORE)) is None


def test_a_missing_store_says_why(tmp_path: Path) -> None:
    env = {"FR_HARNESS": "omp", "PI_SESSION_ID": MAIN_ID}

    assert operator_answered_since(env, BEFORE) is None
    why = observed.why_unobservable("omp", env, "questions")
    assert "no omp session file" in why and MAIN_ID in why
    assert "omp's own sessions directory" in why and "FR_OMP_SESSIONS_DIR" not in why
    moved = {**env, "FR_OMP_SESSIONS_DIR": str(tmp_path / "n")}
    assert "FR_OMP_SESSIONS_DIR" in observed.why_unobservable("omp", moved, "commands")

    assert "exported no session id" in observed.why_unobservable(
        "omp", {"FR_HARNESS": "omp"}, "questions"
    )


# --- security review: nothing is inferred, nothing outside the store is followed ---------


def _edit_header(path: Path, **changes: object) -> None:
    import json

    records = omp.read_records(path)
    assert records is not None
    records[1].update(changes)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def test_sec_12_a_bash_result_with_no_integer_status_is_not_a_passing_window(
    tmp_path: Path,
) -> None:
    for label, status in (("absent", ...), ("a string", "0"), ("a bool", False)):

        def edit(records: list[dict], status: object = status) -> None:
            for record in records:
                message = record.get("message") or {}
                if message.get("role") == "toolResult" and message.get("toolName") == "bash":
                    if status is ...:
                        del message["details"]["trace"]["status"]
                    else:
                        message["details"]["trace"]["status"] = status

        layout = lay_out(tmp_path / label.replace(" ", "-"), edit_main=edit)
        item = next(i for i in omp.load(layout.main).tool_items() if i.tool == "bash")  # type: ignore[union-attr]

        assert item.exit_code is None, label
        assert orchestrator_ran_since(layout.env(), lambda c: "MAIN_SID" in c, BEFORE) == [], label


def test_sec_12_an_explicit_zero_still_passes(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    item = next(i for i in omp.load(layout.main).tool_items() if i.tool == "bash")  # type: ignore[union-attr]

    assert item.exit_code == 0


def test_sec_13_pi_session_file_naming_another_sessions_file_is_not_trusted(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    env = layout.env(MAIN_ID, PI_SESSION_FILE=str(layout.sub))

    assert omp.find_session_file(env, MAIN_ID) == layout.main
    assert omp.find_session_file({"PI_SESSION_FILE": str(layout.sub)}, MAIN_ID) is None


def test_sec_13_a_parent_session_outside_the_sessions_directory_is_not_followed(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    outside = tmp_path / "elsewhere" / layout.main.name
    outside.parent.mkdir()
    outside.write_text(layout.main.read_text())
    layout.main.rename(layout.main.with_name("moved.jsonl"))
    _edit_header(layout.sub, parentSession=str(outside))
    # the directory-beside fallback has no `<stem>.jsonl` any more either
    assert omp.root_file(layout.sub, layout.root) == layout.sub


def test_sec_13_a_parent_session_whose_header_is_not_the_expected_session_is_not_followed(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    _edit_header(layout.main, id="00000000-0000-0000-0000-000000000000")

    assert omp.root_file(layout.sub, layout.root) == layout.sub


def test_sec_14_an_id_with_glob_syntax_matches_nothing(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    for hostile in (
        "01a2787a-7b4f-7057-9ca5-e87b17fd9fe?",
        "[0]1a2787a-7b4f-7057-9ca5-e87b17fd9fe3",
        "*",
        "[ab]",
    ):
        assert omp.find_session_file(layout.env(), hostile) is None, hostile


def test_sec_14_a_near_match_that_sorts_first_is_not_returned(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    twin = layout.main.with_name(f"2026-12-14T00-00-00-000Z_{MAIN_ID}.jsonl")
    twin.write_text(layout.main.read_text())
    _edit_header(twin, id="ffffffff-0000-0000-0000-000000000000")

    assert twin.name < layout.main.name
    assert omp.find_session_file(layout.env(), MAIN_ID) == layout.main


# --- review round p4: finished only on an explicit `completed`; child identity; bounded header ---


def _set_status(records: list[dict], status: object) -> None:
    for record in records:
        if record.get("customType") != "job_result":
            continue
        for entry in record["data"]["result"]["details"]["progress"]:
            if status is None:
                entry.pop("status", None)
            else:
                entry["status"] = status


def test_p4_r1_only_an_explicit_completed_child_has_returned(tmp_path: Path) -> None:
    layout = lay_out(tmp_path / "ok", edit_main=lambda r: _set_status(r, "completed"))
    found = _view(layout).dispatches(_t(BEFORE))
    assert found is not None and found[0].returned is not None


def test_p4_r1_a_failed_cancelled_aborted_unknown_or_unstated_child_has_not_returned(
    tmp_path: Path,
) -> None:
    for n, status in enumerate(["failed", "cancelled", "aborted", "whatever", "", None]):
        layout = lay_out(tmp_path / str(n), edit_main=lambda r, s=status: _set_status(r, s))

        found = _view(layout).dispatches(_t(BEFORE))

        assert found is not None and found[0].returned is None, status


def _child_header(layout, **changes: object) -> None:
    import json

    records = omp.read_records(layout.sub)
    assert records is not None
    session = next(r for r in records if r.get("type") == "session")
    for key, value in changes.items():
        if value is None:
            session.pop(key, None)
        else:
            session[key] = value
    layout.sub.write_text("".join(json.dumps(r) + "\n" for r in records))


def test_p4_r2_a_child_file_naming_its_parent_is_this_sessions_child(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    file = omp.load(layout.main)
    assert file is not None
    assert file.child_file(AGENT) == layout.sub
    assert isinstance(_view(layout).child(AGENT), observed.OmpSession)


def test_p4_r2_a_child_file_with_no_header_id_is_refused(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    _child_header(layout, id=None)
    file = omp.load(layout.main)
    assert file is not None and file.child_file(AGENT) is None
    assert _view(layout).child(AGENT) is None


def test_p4_r2_a_child_file_with_no_parent_session_is_refused(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    _child_header(layout, parentSession=None)
    file = omp.load(layout.main)
    assert file is not None and file.child_file(AGENT) is None
    assert _view(layout).child(AGENT) is None


def test_a_child_with_a_nul_in_its_parent_path_is_unobservable(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    _child_header(layout, parentSession=f"{layout.main}\0other")
    assert _view(layout).child(AGENT) is None


def test_p4_r2_a_child_file_whose_parent_session_is_another_file_is_refused(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    _child_header(layout, parentSession=str(layout.root / "elsewhere.jsonl"))
    file = omp.load(layout.main)
    assert file is not None and file.child_file(AGENT) is None
    assert _view(layout).child(AGENT) is None


def test_p4_r2_a_child_file_whose_id_is_its_parents_is_refused(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    _child_header(layout, id=MAIN_ID)
    file = omp.load(layout.main)
    assert file is not None and file.child_file(AGENT) is None


def test_p4_r4_a_header_lookup_does_not_parse_past_the_header(tmp_path: Path, monkeypatch) -> None:
    layout = lay_out(tmp_path)

    def whole_file(path: Path):
        raise AssertionError("a header lookup parsed the whole file")

    monkeypatch.setattr(omp, "read_records", whole_file)
    with layout.main.open("a") as handle:
        handle.write("{not json\n" * 3 + "x" * 2_000_000 + "\n")

    header = omp.header_of(layout.main)

    assert header is not None and header["id"] == MAIN_ID
    assert omp.find_session_file(layout.env(), MAIN_ID) == layout.main
    assert omp.root_file(layout.sub, layout.root) == layout.main


# --- lens review: PI_SESSION_FILE confined; a dispatch labelled by its own progress entry ---


def test_l_security_r2_pi_session_file_outside_the_sessions_directory_is_refused(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path / "store")
    # a file with a valid header for SUB_ID, outside the sessions directory
    stray = tmp_path / "scratch" / "planted.jsonl"
    stray.parent.mkdir()
    stray.write_text(layout.sub.read_text())

    env = layout.env(SUB_ID, PI_SESSION_FILE=str(stray))

    assert omp.find_session_file(env, SUB_ID) == layout.sub
    layout.sub.unlink()
    assert omp.find_session_file(env, SUB_ID) is None


def _batch(
    tasks: list[dict],
    spawned: list[str],
    progress: list[dict],
):
    """Turn the capture's one-task dispatch into a batch: the task input's `tasks`, the
    result text's `Spawned agent` lines, and the `progress` of its result and `job_result`."""

    def edit(records: list[dict]) -> None:
        for call in tool_calls(records, "task"):
            call["arguments"]["tasks"] = tasks
        for record in records:
            message = record.get("message") or {}
            if message.get("role") == "toolResult" and message.get("toolName") == "task":
                message["content"][0]["text"] = "\n".join(
                    f"Spawned agent `{child}` (job `{child}`)." for child in spawned
                )
                message["details"]["progress"] = [{**p, "status": "pending"} for p in progress]
            if record.get("customType") == "job_result":
                record["data"]["result"]["details"]["progress"] = progress

    return edit


def test_l_security_r4_children_take_their_agent_from_their_own_progress_entry(
    tmp_path: Path,
) -> None:
    tasks = [
        {"agent": "fr-spec-reviewer", "task": "review"},
        {"agent": "fr-phase-executor", "task": "execute"},
    ]
    # omp reports the children out of the tasks' order
    progress = [
        {"index": 1, "id": "Second", "agent": "fr-phase-executor", "status": "completed"},
        {"index": 0, "id": "First", "agent": "fr-spec-reviewer", "status": "completed"},
    ]
    layout = lay_out(tmp_path, edit_main=_batch(tasks, ["Second", "First"], progress))

    file = omp.load(layout.main)
    assert file is not None
    found = {d.child: (d.agent, d.prompt) for d in file.dispatches()}

    assert found == {
        "Second": ("fr-phase-executor", "execute"),
        "First": ("fr-spec-reviewer", "review"),
    }


def test_l_security_r4_a_task_that_failed_to_spawn_shifts_no_label(tmp_path: Path) -> None:
    tasks = [
        {"agent": "fr-spec-reviewer", "task": "review"},
        {"agent": "fr-phase-executor", "task": "execute"},
    ]
    # task 0 never spawned: only task 1's child exists
    progress = [{"index": 1, "id": "Only", "agent": "fr-phase-executor", "status": "completed"}]
    layout = lay_out(tmp_path, edit_main=_batch(tasks, ["Only"], progress))

    file = omp.load(layout.main)
    assert file is not None
    found = file.dispatches()

    assert [(d.child, d.agent, d.prompt) for d in found] == [
        ("Only", "fr-phase-executor", "execute")
    ]


def test_l_security_r4_a_progress_agent_that_disagrees_with_the_input_is_unlabelled(
    tmp_path: Path,
) -> None:
    tasks = [{"agent": "fr-phase-executor", "task": "execute"}]
    progress = [{"index": 0, "id": "Odd", "agent": "task", "status": "completed"}]
    layout = lay_out(tmp_path, edit_main=_batch(tasks, ["Odd"], progress))

    file = omp.load(layout.main)
    assert file is not None
    found = file.dispatches()

    assert len(found) == 1 and found[0].agent is None


def test_l_security_r4_a_child_with_no_progress_entry_is_unlabelled(tmp_path: Path) -> None:
    tasks = [{"agent": "fr-phase-executor", "task": "execute"}]
    layout = lay_out(tmp_path, edit_main=_batch(tasks, ["Nobody"], []))

    file = omp.load(layout.main)
    assert file is not None
    found = file.dispatches()

    assert len(found) == 1 and found[0].agent is None


def test_a_task_omp_could_not_schedule_is_no_child(tmp_path: Path) -> None:
    """Review d-r3: omp lists it as `failed` in the call's own result; nor is a child whatever a
    returned text quotes."""
    tasks = [{"agent": "fr-phase-executor", "task": t} for t in ("one", "two")]
    progress = [
        {"index": 0, "id": "A", "agent": "fr-phase-executor", "status": "completed"},
        {"index": 1, "id": "B", "agent": "fr-phase-executor", "status": "completed"},
    ]
    batch = _batch(tasks, ["A", "Quoted"], progress)

    def edit(records: list[dict]) -> None:
        batch(records)
        for record in records:
            message = record.get("message") or {}
            if message.get("role") == "toolResult" and message.get("toolName") == "task":
                message["details"]["progress"][1]["status"] = "failed"

    file = omp.load(lay_out(tmp_path, edit_main=edit).main)
    assert file is not None
    assert [d.child for d in file.dispatches()] == ["A"]


def test_children_started_together_by_one_task_call_are_all_observed(tmp_path: Path) -> None:
    """gh#2207: omp words the result of a call that starts more than one child differently."""
    names = ["LensDocs", "LensErrors", "LensSecurity"]
    tasks = [{"agent": "reviewer", "task": f"lens {n}"} for n in names]
    progress = [
        {"index": i, "id": n, "agent": "reviewer", "status": "completed"}
        for i, n in enumerate(names)
    ]
    together = _batch(tasks, names, progress)

    def edit(records: list[dict]) -> None:
        together(records)
        for record in records:
            message = record.get("message") or {}
            if message.get("role") == "toolResult" and message.get("toolName") == "task":
                message["content"][0]["text"] = (
                    "Spawned 3 background agents using reviewer.\n"
                    + "\n".join(f"- `{n}` (job `{n}`)" for n in names)
                    + '\n3 of them share one wave (`wake: "all"`): results that land close '
                    "together deliver as one batch.\n3 siblings run together. Overlapping "
                    "files? Give each file one owner via `write agent://<id>`."
                )

    file = omp.load(lay_out(tmp_path, edit_main=edit).main)
    assert file is not None

    assert [(d.child, d.agent, d.prompt, d.finished) for d in file.dispatches()] == [
        (n, "reviewer", f"lens {n}", True) for n in names
    ]
