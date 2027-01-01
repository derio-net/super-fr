# Recovery briefs as they were before super-fr#2391

Captured once from `conflict_brief` (base and slot form), `carry_brief` and `red_brief` at
v11.20.0, before the briefs read the repo's test policy, with the arguments
`tests/unit/test_recovery_tests.py` passes them. A repo with no `tests: ci` must still get
these texts byte for byte (spec 2026-12-batch-handback-test-policy R5). Never regenerate them
from the current code: that would pin whatever the code says now.
