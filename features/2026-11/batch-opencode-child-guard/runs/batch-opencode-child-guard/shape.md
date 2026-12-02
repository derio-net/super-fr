```
packages/fr-opencode-plugin/
  src/session.ts   + boundedLookup(session, id, timeoutMs)   one 2 s-raced get, late rejection swallowed
                   + sharedSessionParents()                  Symbol.for slot: id -> parentID ("" = root)
                   + createSessionAncestry(...)              parent-first walk, ≤16 hops (+1 root check), cycle stop, never rejects;
                                                             an incomplete walk says why: stopped = lookup | cycle | cap
                   ~ createSessionDirectoryResolver          records each answered lookup's parentID (R6)
  src/sentinel.ts  + armedSession / anySentinel / gatingSession   own sentinel → nearest armed ancestor → own id
                   + isPipelineSkillCall(event)
                   + announceWalkStop(id, stopped, consequence)   one stderr line per session when a failed walk fails open
                   ~ writePipelineSentinel(event, cwd, key?) file named by key (root for a child)
  src/index.ts     ~ execute.before (shell): gateID = gatingSession(id, ancestry) → decideShell / decidePush
                   ~ execute.after (pipeline skill): key = root when walk complete, else own id
  src/guard.ts, src/push.ts   header comments only; decisions unchanged
  test/ancestry.test.ts       + walk, cap, cap root check, cycle, failures, cache
  test/child-gates.test.ts    + R1-R7b through the plugin, heal via child, no walk for non-pipeline skills
  test/session.test.ts, test/sentinel.test.ts   ~ resolver feeds parents; keyed writer
packages/fr/src/fr/harness/parity.yaml   ~ three OpenCode scope notes
docs/reference/install.md                ~ subagents gated through the dispatching session
.changes/feat-batch-opencode-child-guard.yaml   + patch
```

```
shell call (session S)
  S's sentinel? ── yes ─► guard(S)
     │ no
  any *.json in sentinel dir? ── no ─► guard(S) → allow
     │ yes
  ancestors(S) from parents cache / bounded get ─► first armed ancestor A? ── yes ─► guard(A)
                                                        │ no / lookup failed
                                                        ▼
                                                   guard(S) → allow  (walk failed: announced once)

pipeline skill completed (session S)
  walk complete and S has ancestors ─► write <root>.json   else ─► write <S>.json
```
