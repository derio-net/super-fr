```text
packages/fr/src/fr/
├── ops/
│   ├── gap.py              ~ span_is_command / fenced_commands public (old private names kept as aliases)
│   └── prose.py            + SPEC_STEP_WORDS, PR_BODY_STEP_WORDS, names_step, ProseStep,
│                             post_merge_prose, prose_refusal, spec_prose_refusal        (R1, R2)
├── commands/run_cmd.py     ~ _refuse_spec_shape's condition: shape refusal or spec_prose_refusal (R2)
├── run/deliver.py          ~ + deliver_prose_gate, first in deliver_pr_gate;
│                             live body refused on handwritten_after_merge               (R3, R4)
├── record/pr_body.py       ~ + handwritten_after_merge, HEADING_TESTS (render uses it)  (R4, R5)
├── agents/                 ~ fr-spec-reviewer.md wheel copy; CANONICAL_SHA256, PINNED_AT_VERSION 9
├── artifacts/              ~ registry: agents kind 8 → 9; agents_kind: rerender hop 8 → 9
└── triage/
    ├── wave_driver_landed.py + landed_state_paths, LandedImportMixin._import_landed,
    │                           _back_up / _restore (all or nothing), scratch in a temp dir (R8–R11)
    └── wave_driver_queue.py  ~ QueueMixin(LandedImportMixin); _queue_landed ends with _import_landed
plugins/super-fr/agents/fr-spec-reviewer.md          ~ check 3: post-merge prose is an in-scope finding (R6)
plugins/super-fr/skills/{fr-goal,fr-debugging,fr-brainstorming}/SKILL.md ~ where a post-merge step goes (R7)
.claude/agents/*, .opencode/*, .hermes/*             ~ regenerated
docs/ops.md                                          ~ + "Where a post-merge step goes"      (R7)
docs/explainers/fr-wave-driver.md                    ~ + the landed import
docs/explainers/*, docs/reference/*                  ~ `reviewed` stamps moved
tests/unit/                                          + test_ops_prose, test_spec_post_merge_prose_gate,
                                                       test_pr_body_after_merge, test_post_merge_step_guidance,
                                                       test_triage_landed_import (incl. a real-git round trip);
                                                     ~ test_triage_driver_layering, test_agents_artifact,
                                                       test_forge_quiet_pr_body
```

```text
brainstorm / spec-review resolve ─► _refuse_spec_shape ─► shape refusal? or spec_prose_refusal? ─► exit 2
deliver ─► deliver_prose_gate (spec) ─► render ─► read live body ─► refuse_unclosed_owed
                                                         └─► handwritten_after_merge? ─► exit 2 (names ops.yaml)

queue landing ─► _queue_landed ─► _import_landed
                                   ├─ no export: config, or export entries only ─────────► nothing
                                   ├─ an entry's parent unknown ─────────────────────────► warn
                                   ├─ ∪ diff(entry.parent, entry.commit) → durable ∩ <path>/<scope>/
                                   ├─ exported-by at last commit names another scope ────► warn, skip
                                   └─ snapshot (temp dir) ─► back up ─► import_state(only=paths)
                                        ├─ ok ─► "imported … from the landing at <commit>"
                                        └─ fails ─► restore backup ─► warn "the state is unchanged"
              └─► post_merge, close-out, export (unchanged)
```
