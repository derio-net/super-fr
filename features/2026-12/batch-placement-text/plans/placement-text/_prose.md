# Plan: messages and pages name the right place

One phase, one task per group of modules, in an order where each task stands alone. The wording
goes first. The refusals of a fix with no plan (task 3) sit on lines that super-fr#2248 changes: if
it has landed, merge `main` before that task and use its wording; if not, write the same wording in
one function.

`gate_cmd.py`, `status_cmd.py` and `acceptance_cmd.py` are not under a line budget; `run_cmd.py` is,
and this change does not touch it.

The conversion check runs over a real branch once, before a repo is converted: a false difference
stops a conversion, so what a pure move explains is listed as expected.

In the container, run pytest with `-n 2` at most and one run at a time. CI is the suite evidence.
