# Plan: the triage board tells the truth

One phase. The order puts the pieces with no dependants first (import cycle, issue references,
path comparison, report table, watch), then the board's live answers, then the two scenarios and
the pages.

Batch `docs-and-validator` also expects to change `triage/wave_queue.py`; the change here is one
field of `QueueConfig` and one line of `queue_held_reason`.
