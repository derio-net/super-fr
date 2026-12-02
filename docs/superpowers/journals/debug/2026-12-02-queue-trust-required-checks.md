<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-queue-trust-required-checks

<!-- fr:journal kind=repro scope=debug id=17768e6e9ab9 created=2026-12-02T06:13:55+00:00 -->
### 17768e6e9ab9 · repro · A trusted lone entry's push to main is refused (GH013 required ci-ok expected) and the queue halts for good

Drive log 2026-12-01T22:31Z: slot-1 6cd2d023d900 built on main 7f34b2386d5e; 22:35:16Z queue_trusted via merge ref 947cb6755593; 22:38:43Z the landing push is refused: `GH013 ... Required status check "ci-ok" is expected`; recorded as queue_halt (held). 22:39:37Z the combination's own ci-ok is green; every later pass says 'merge queue is held and lands nothing' because live_halt keeps a halt until queue.land changes or main moves.
