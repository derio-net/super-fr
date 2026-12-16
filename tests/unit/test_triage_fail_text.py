"""The driver's failure text (`fr.triage.drive_errors`): the message an exit carries.

The close-out take-back tests that lived here went with the collected and per-batch close-out
(gates-and-queue R30, review p5-r5)."""

from fr.triage import drive_errors


def test_the_fail_message_attribute_is_unchanged() -> None:
    assert drive_errors.FAIL_MESSAGE == "fr_message"


def test_fail_text_reads_each_kind_of_exception() -> None:
    import typer
    from fr.triage.drive_errors import fail_exit, fail_text

    assert fail_text(fail_exit("boom")) == "boom"
    assert fail_text(ValueError("x")) == "x"
    bare = fail_text(typer.Exit(code=2))
    assert bare and "2" in bare
