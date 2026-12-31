<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-compute-admission

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-31T07:17:41+00:00 input=true -->
### brief · discovery · S4-G: Host-wide compute admission for tests, builds and other resource-intensive commands (#2366)

Batch `compute-admission` of derio-net/super-fr: 1 issue, delivered as one pull request.
Batch note: one wave 40 run for #2366, native child of #1656. S4-C (#2187) is landed; extend
the existing HostCapacity service with separate weighted compute reservations and actual local
test and build integration. No dependency on S4-D, S4-E or #2352. Keep remote CI #2354 and
driver policy out of scope. Use disposable fixtures, not a live wave. Leave the PR draft; do
not approve or merge.

Issue #2366, as written:

Part of #1656 (stations and the Router). Needs S4-C #2187 (landed). Independently deliverable: do not wait for the Local Router #2188 or wave-driver integration #2189. One feature, separate from the active worker and outstanding PR limits in #2352 and the hosted CI work in #2354.

**Outcome.** Simultaneous local runs share a bounded compute budget across sessions, worktrees, drivers and repositories on the same host. An admitted session does not get to allocate the entire machine each time it runs a heavy command.

**Observed in wave 40.** On a 12-CPU host, #2351 launched eight pytest workers across 272 test targets while the #2322/#2325 batch ran four workers and #2307 ran additional verification. CPU was 97% busy, load above the admission threshold, memory 50% available. The session ledger reported zero reservations. Counting sessions alone cannot bound work started inside them.

- Extend the existing `HostCapacity` service and shared ledger, not a separate per-repository semaphore. Account for short-lived weighted compute reservations separately from long-lived agent slots. Work must be able to request compute even before Router/session reservation adoption. Define the host budget, defaults and overrides, headroom and container constraints. Preserve existing session admission, identity and recovery guarantees.
- Provide an actual command execution path and integrate it into local fr-run verification, including parallel pytest and build workloads. Negotiate worker counts against the remaining budget (including explicit counts and auto-parallelism); never multiply an allocation through nested invocations. Explain how repos opt in and what is not covered, including unmanaged commands. No requirement for GitHub Actions runners to coordinate through a developer host.
- When the budget is exhausted, queue fairly and report why. Prevent starvation or indefinite waits for oversized requests. Release compute when the workload finishes, fails or is cancelled, without ending its agent session. Recover abandoned reservations safely after crashes and restarts; a dead launcher with live workers, a reused PID or uncertain ownership must not create free capacity. Do not kill unrelated jobs.
- Show total, reserved and available compute, holders, requested and granted weights, waiters and reasons in `fr hosts capacity` and structured output. Distinguish compute pressure from a session limit, host load, driver policy or outstanding PRs.

**Acceptance.** Exercise simultaneous callers from different worktrees and repos, including the 8 + 4 + additional work example under a controlled budget. Verify the total granted never exceeds it, actual commands respect their grants, and waiting work progresses when capacity frees. Cover explicit and automatic parallelism, a non-pytest build, nested commands, races for the last unit, oversized requests, failure, cancellation, crash with surviving children and restart. Demonstrate compatibility with the deployed S4-C ledger, with and without a reserved session. Use disposable fixtures, not a production wave. No lost test coverage or weakened verification gates.

<!-- fr:journal kind=decision scope=spec id=q1-budget created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q1-budget · decision · Default CPU budget: three quarters of the host's CPUs (operator, round 1 question 1)

9 of 12 here, leaving 3 for agents, editors and the container VM. Rejected: half, as session slots; all but one.

<!-- fr:journal kind=decision scope=spec id=q2-share created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q2-share · decision · One command gets at most half the budget, rounded up (operator, round 1 question 2)

5 of 9 here, also when the host is otherwise idle. Rejected: the whole budget; the whole budget when nobody else holds or waits.

<!-- fr:journal kind=decision scope=spec id=q3-adoption created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q3-adoption · decision · The verification walk and super-fr's own parallel pytest reserve by themselves; briefs tell agents to use the command (operator, round 1 question 3)

Another repo opts in by putting the command in its own fast_tier. CI is untouched. Rejected: the walk and briefs only; the command only.

<!-- fr:journal kind=decision scope=spec id=q4-pressure created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q4-pressure · decision · Low memory holds a new command back while another managed one runs; load never does (operator, round 1 question 4)

Managed work raises the load itself. The memory floor is the session ledger's 15%. Rejected: neither; both.

<!-- fr:journal kind=decision scope=spec id=q5-ledger created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q5-ledger · decision · CPU reservations are in compute.json beside capacity.json, under the same lock and service (operator, round 1 question 5)

The session ledger's model is closed, so an older fr on the host would refuse new keys. Rejected: version 2 of capacity.json.

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q6-verification · decision · Verified by the candidate walk before the merge, gate developer (operator, round 1 question 6)

Real processes, a scratch ledger and a small fixed budget. Nothing is owed after the merge. Rejected: gate tester.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-31T07:17:41+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · a wrong answer about a crashed or unreadable reservation either frees CPUs that are in use or blocks the host

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-31T07:17:41+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · the claims are about races, signals and surviving processes, where a test can pass without proving anything

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · `compute:` in hosts.yaml breaks every older fr on the host, which R1 says keeps working

check: codebase
target: spec
evidence: R1, R2, Design "Where the count lives" (HostFile gains `compute:`); packages/fr/src/fr/stations/model.py:108-111 (_Closed, extra="forbid"), :140-149 (HostFile); packages/fr/src/fr/stations/resolve.py:56 (load_host raises on a file it cannot use); decision q5-ledger
scope: in scope. This change adds the key, and the spec's own reason for using compute.json (q5) applies to it as well
HostFile is closed, so an fr from before this feature refuses a hosts.yaml that has `compute:`. It then loses `slots:`, bindings and `isolation:` too, and session admission on that host stops. That breaks R1's promise that "an fr from before this feature keeps counting sessions on the same host". q5 rejected new keys in capacity.json for this exact reason. The fix: put the compute keys where an older fr never reads them (a file of their own beside hosts.yaml, say), or have R1/R2 say that setting `compute:` needs every fr on the host upgraded, and add that case to the host-compute-shown row.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The liveness check opens a hold's lock file with `open_lock_file`, which creates a missing one, so a missing lock reads as free

check: codebase
target: spec
evidence: R9 ("the lock file is missing" → stays, unknown); Design "How a reservation ends" ("opened by `open_lock_file`"); packages/fr/src/fr/file_lock.py:102-113 (O_CREAT, 0o600)
scope: in scope. R9's unknown-when-missing rule depends on this, and the spec names only this helper
`open_lock_file` makes the file when it is missing. A checker that tests "is the lock free" through it would recreate a deleted lock file, take its flock and free the hold. R9 says that case must stay unknown. The Design should say that the caller creates with `open_lock_file` and that the checker opens without O_CREAT, treating ENOENT as unknown. R9's scenario row should also delete a live hold's lock file.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A background process that inherits FR_COMPUTE_HOLD keeps a reservation forever, and R12 refuses to free it

check: consistency
target: spec
evidence: R9 (ends only when no process of the user carries its id), R12 (refuses one whose processes still run), R17 ("background processes a command leaves behind" listed as not covered), R9 "fr never ends a process"
scope: in scope. This outcome follows directly from the liveness rule the change introduces
Every long-lived child started inside a hold carries its id until it exits. Examples: an ssh ControlPersist master behind git, a tmux or herdr server, an sccache, gradle or bazel daemon, a server a test fixture leaks. R9 then keeps the CPUs held indefinitely. R12 refuses release while those processes run, and fr never kills, so the operator's only remedy is to find and kill them by hand. R17 calls such processes "not covered", but their real effect is lost budget, not missed counting. The spec should choose an outcome: R11 shows them as the holder's live processes and R17 states the leak and its remedy, or R12 `--yes` may free a hold whose lock is free when only env carriers remain, naming them. The scenario row should cover the chosen outcome.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The process-environment reading does not say what one unreadable own process means, and one scan of the process list can miss a process

check: consistency
target: spec
evidence: R9 ("the process list cannot be read" → unknown); Design "How a reservation ends" (`/proc/<pid>/environ`, `ps -Eww -axo pid=,command=`); lens-errors-1
scope: in scope. The spec defines this reader; unsure whether a reading of "list" settles it, so tagged in
On Linux, /proc/<pid>/environ fails with EACCES for the user's own non-dumpable processes (ssh-agent, gpg-agent, anything after PR_SET_DUMPABLE 0 or a setuid). If one such process makes every free-lock hold `unknown`, no hold on a normal desktop ever ends. If it is skipped, a live worker could be missed. The spec must say which. Also, one pass over /proc, or one `ps`, is not atomic: a carrier that forks and exits during the pass can be missed, and that frees CPUs that are in use. Require two passes that agree, or a recheck under the ledger lock. Lastly, a nested `fr hosts run` overwrites FR_COMPUTE_HOLD, so workers of an inner hold in another ledger no longer carry the outer id. Carrying the chain of ids closes that gap.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The Design says R17 names the macOS gap, but R17's list does not

check: consistency
target: spec
evidence: Design "How a reservation ends" ("macOS hides the environment of its own programs (/bin, /usr/bin) … R17 names what is left"); R17's not-covered list
scope: in scope. The two sections of this spec disagree
R17 lists "workers that both close inherited files and clear their environment". The Design's actual gap is different: on macOS, a Python or Node child (closes inherited files) runs /bin/bash, /bin/sh or /usr/bin/make, whose environment ps cannot show. After the launcher dies, nothing of that tree is seen, and the CPUs are freed while it runs. R17, and the operator page it governs, should name this case.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R8's "at least 1" contradicts "never hold more than it together", and R5's rules inside a grant are unspecified

check: consistency
target: spec
evidence: R8 ("Its count is lowered to what is free there, at least 1" vs "never hold more than it together, at every depth"); R5 (half rule; fixed `--cpus N` gets exactly N or waits); Design "Nested commands" ("Requests in one grant queue among themselves")
scope: in scope. This is the nested-grant rule the change defines
Take an outer grant of 4, fully held by nested A. If nested B is still granted "at least 1", the nested holds total 5. If B waits, "at least 1" is wrong, and R8 conflicts with the Design's queue. R8 should say that a nested request waits, in its grant's queue, when nothing there is free. It should also say whether R5's half rule and its fixed-count rule apply inside a grant, and that a least above the outer grant is refused at once, as R5 says for the host.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · A nested pool ignores the outer command's own parallel work, so live work under one grant can reach about twice the grant

check: consistency
target: spec
evidence: Design "compute.py" ("The pool of a request is the host's budget or its parent's grant, less what is held there"); Design shape example (make -j4 granted 4; "pytest inside it asks 8 → at most 4, from make's grant"); brief ("never multiply an allocation through nested invocations")
scope: in scope. Unsure whether the operator accepts this trade-off, so tagged in
With make granted 4 and running 4 jobs, a pytest in one job takes all 4 CPUs of the grant while make's other 3 jobs keep running: 7 busy CPUs under a 4-CPU grant. That is the multiplication the brief forbids, bounded but not prevented. One fix is to count the outer command's own jobs against its pool: inner requests get the grant less what is held, less the outer's count minus 1. The other is to state the bound in R8 and R17 and get the operator's sign-off.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · In-process claims (walk, conftest) never say they hand FR_COMPUTE_HOLD and the grant variables to their children

check: codebase
target: spec
evidence: Design flow ("in-process: the walk and pytest keep the descriptor until they end"); packages/fr/src/fr/verification/walk.py:331-340 (scenarios run with an explicit `env=dict(env)`); xdist workers start via execnet popen, which closes inherited fds
scope: in scope. R8, R9 and R14's no-double-count claim depend on it
Only `fr hosts run` is said to set FR_COMPUTE_HOLD. The walk passes its own env mapping to each scenario, and xdist workers lose the descriptor. Without the variable, three things go wrong. A pytest started inside the walk or the suite reserves from the host a second time. A killed pytest controller's workers are invisible to R9. On a small host (budget 1) the walk holds 1 CPU while an inner request waits for the host until `--wait` runs out: the outer-waits-for-inner case R8 is meant to prevent. The Design should say that every claim, in-process ones included, puts FR_COMPUTE_HOLD, FR_COMPUTE_CPUS and R4's tool variables into the environment its children start with, walk.py's env mapping included.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The scenario and the unit tests inherit the outer hold, so R8 caps their scratch-ledger grants at the walk's or the suite's grant

check: consistency
target: spec
evidence: R8 last sentence; R13 (walk holds up to 2); Design "Nested commands" (sandboxed ledger keeps a test's pytest within the outer grant); Verification host-compute-one-budget (budget 9; the 8 + 4 example expects grants 5 and 4); tests/conftest.py:857 (sets only FR_HOST_CACHE_DIR)
scope: in scope. As written, the Verification rows cannot pass
host-compute.sh runs inside the walk's hold (once s8 is fixed, FR_COMPUTE_HOLD is in its environment). Every `fr hosts run` it makes against its scratch ledger is then nested in an outer hold that ledger does not know, so it is capped at the walk's 1-2 CPUs. Grants of 5 and 4 never appear. Unit tests under the suite's own hold get grants that depend on the host. The spec should say that the scenario, and an autouse fixture in tests/conftest.py, remove FR_COMPUTE_HOLD, FR_COMPUTE_CPUS and R4's tool variables wherever a test builds its own ledger. Tests that check R8's cap set those variables themselves.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The xdist hook order is stated, not specified: xdist's pytest_cmdline_main is tryfirst and resolves `-n auto` and `tx` itself

check: codebase
target: spec
evidence: Design "fr's own runs" ("a pytest_cmdline_main hook that runs before xdist's"); .venv/lib/python3.14/site-packages/xdist/plugin.py:304-324 (@hookimpl(tryfirst=True); auto → pytest_xdist_auto_num_workers; maxprocesses; tx = ["popen"] * n), :310-312 (--pdb → 0); tests/conftest.py:1033-1039 (pytest_xdist_auto_num_workers override)
scope: in scope. R14 depends on this ordering
To run first, the conftest hook must also be `tryfirst=True` and rely on pluggy calling the later-registered conftest first, or be a hookwrapper. It must also return None, because pytest_cmdline_main is firstresult. The spec should state this. The claim should also apply `--maxprocesses` and `--pdb` the way xdist does, so pytest neither reserves more than it starts nor reserves for a run that starts no workers. It should set `config.option.numprocesses` to the grant, so xdist builds `tx` from the grant, and say that it runs only for initial conftests (tests/ is in testpaths, so any run of this repo loads it).

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · The R14 CI proof runs where CI=true, and R14 says such a run reserves nothing

check: consistency
target: spec
evidence: R14 ("A run in CI … reserve[s] nothing"); Verification host-compute-own-runs ("CI runs … a real parallel pytest of a small tree with this repo's conftest hook, against a scratch ledger")
scope: in scope. The row cannot show what it claims unless the inner run clears CI
In GitHub Actions CI is true, so the inner pytest reserves nothing and the row proves nothing about R14's reservation. The row should say that the inner run has CI removed and FR_HOST_CACHE_DIR set to the scratch ledger, and that a second inner run with CI=true proves the opt-out.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · `--container` keeps fr as the parent, so R3's same process, signals and exit status do not hold, and `docker run -d` frees CPUs at once

check: consistency
target: spec
evidence: R3 ("becomes the command: the same process, … signals … and the command's own exit status"); R10; Design flow ("--container: run CMD as a child, then record that it returned"); packages/fr/src/fr/harness/long_commands.py:31-35 (DETACHED_FORM kills the pid in log.pid)
scope: in scope. R3 and R10 contradict each other inside this spec
In container mode fr does not exec. R3 should say what it does instead: forward SIGINT, SIGTERM and SIGHUP to the child, pass through stdin, exit with the child's status (128+N for a signal). Otherwise `kill "$(cat log.pid)"` stops fr and leaves the container client running. A detached `docker run -d`, or a `docker compose up -d`, returns at once and frees CPUs while the container works; R17 should name that. R10's reason ("the kernel of the host does not see the processes") is true for Docker Desktop's VM, not for native Linux Docker, where the processes are visible but carry neither the lock nor the variable. The rule stands either way, but the reason should be stated correctly.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Before the exec only SIGPIPE is reset; Python also ignores SIGXFSZ

check: codebase
target: spec
evidence: Design ("SIGPIPE is set back to its default before the `exec`"); R3 ("the same … signals"); CPython ignores SIGPIPE and SIGXFSZ at start (subprocess's restore_signals resets both)
scope: in scope. R3 promises signal behaviour that this step defines
A command exec'd from fr would inherit SIG_IGN for SIGXFSZ (and SIGXFZ where it exists), so a write past RLIMIT_FSIZE fails with EFBIG instead of the default kill. The Design should reset every signal CPython ignores, the set `subprocess.restore_signals` resets, not SIGPIPE alone.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · ninja without -j cannot be bounded: R4 asks every CPU but forbids adding a count, and ninja has no jobs variable

check: consistency
target: spec
evidence: R4 ("ninja and cargo (-j, and every CPU when it is absent)"; "Nothing else on the command line changes"; variables for pytest-xdist, cargo, uv and Go only)
scope: in scope. R4's promise that the command runs with its grant fails for one of the tools it names
cargo is bounded by CARGO_BUILD_JOBS, but ninja reads no jobs variable and runs CPUs+2 jobs by default. When fr may not add `-j <grant>`, the grant is not respected. R4 should allow inserting `-j <grant>` when a recognised tool has no count. It should also say what happens when a caller's MAKEFLAGS already carries `-jN`: fr reads it, or lowers it.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · Agents on harnesses with short call limits lose their queue place on every retry and can starve

check: consistency
target: spec
evidence: R6 (oldest waiter first; a waiter whose process is gone leaves at once; default --wait 30 min); R15 ("the wait counts toward its call's limit"); packages/fr/src/fr/harness/long_commands.py:58-72 (OpenCode kills a call at 2 min by default, omp at 300 s)
scope: in scope. Starvation is part of the brief's acceptance, and this queue design causes it
An OpenCode or omp agent that runs `fr hosts run -- pytest -n 8` in the foreground is killed by its harness after 2-5 minutes. It leaves the queue, and its retry starts again at the back with a new `since`. Callers on longer limits, or in the background, keep passing it: FIFO order does not protect a caller that cannot stay in the queue. Either R15's sentence tells every harness to start the command in its detached or background form, so the wait does not count toward the call, or a re-ask keeps its place, keyed by something stable such as session and directory.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · Waiters polling the shared capacity.lock can make session reservations time out; the poll rate is unspecified

check: codebase
target: spec
evidence: R1 (same verified lock; "every rule about sessions stay as they are"); Design claim loop (two ledger-lock sections per round); packages/fr/src/fr/file_lock.py:157-185 (lock held through a `python -P` probe subprocess); packages/fr/src/fr/capacity/ledger.py:41 (LOCK_WAIT = 10.0), :207-219 (CapacityError after 10 s)
scope: in scope. The polling load is new with this change and lands on the existing session path
Each acquisition of capacity.lock spawns a Python probe while holding the lock (tens of ms). Each claim round takes the lock twice, and the spec sets no interval. A dozen waiters polling every second keep the lock busy most of the time. An older fr's `reserve` then fails with "locked by another fr for more than 10 s", so session admission regresses. The spec should set a poll interval with jitter, or back off on lock contention, and keep one claim round to as few lock acquisitions as possible.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · The Verification rows miss several acceptance cases from the brief, and R7 has no way to force low memory

check: consistency
target: spec
evidence: brief "Acceptance" (races for the last unit, explicit and automatic parallelism, crash with surviving children and restart, a reused PID, compatibility with the deployed S4-C ledger); Verification rows host-compute-one-budget, -fits-command, -ends-with-its-processes, -shown; R7; lens-tests-1
scope: in scope. The brief makes these acceptance items, and the rows are the proof
No row names: a race of several callers for the last CPU, `-n auto` or `-n logical`, a restart (holds surviving a new fr, or a reboot clearing lock holders), a reused process id, or an older released fr running sessions beside compute.json (s1). R7 is listed under host-compute-one-budget, but an installed fr on a real host cannot be driven below 15% memory without a sampling seam. The spec should name the seam (a test-only memory override) or move R7 to unit tests. R9 has two code paths, /proc on Linux and `ps -E` on macOS, and the candidate walk runs on one developer host. Say which OS the real-process scenario covers, and how the other path is proven.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · In-process claims have no stated wait limit or progress output

check: consistency
target: spec
evidence: R6 (`--wait`, 30 min default, exit 75, reports at least every minute); R13 ("A wait that runs out is a WalkError"); R14 (conftest claim); packages/fr/src/fr/verification/walk.py:59 (STEP_TIMEOUT_SECONDS = 1800)
scope: in scope. The brief requires no indefinite waits for these callers too
`--wait` is a CLI flag, and neither the walk nor the conftest hook has one. The spec should state each one's limit, where it is set (a variable, say), and that both report on stderr why they wait, as R6 requires. A pytest that waits 30 minutes silently looks hung to an agent.

<!-- fr:journal kind=finding scope=spec id=s19 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s19 · finding [open] (reviewer: in scope) · Design shape omits commands/hosts_cmd.py, where `run` must be registered, and tests/fixtures/approval-commands.json

check: consistency
target: spec
evidence: Design shape; packages/fr/src/fr/commands/hosts_cmd.py:7-8, :26, :41-42 (capacity and release are registered on hosts_app here); Design "Guards and evidence" (tests/fixtures/approval-commands.json gains cases)
scope: in scope. The picture is less than the Design describes
`fr hosts run` needs `hosts_app.command("run")` in hosts_cmd.py, and that module's docstring names its subcommands. The approval fixture changes too. Both belong in the diff.

<!-- fr:journal kind=finding scope=spec id=s20 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s20 · finding [open] (reviewer: in scope) · `fr hosts release <id>` now takes two kinds of id without saying how they are told apart

check: codebase
target: spec
evidence: R12; packages/fr/src/fr/commands/hosts_capacity_cmd.py:282-300 (`item`: "The work item id of the session", with --runner)
scope: in scope. The overload is introduced by this change
The argument is a work item id today. The spec should give hold ids a form that cannot collide with work item ids, or add a flag. It should also say what happens when an id matches both, and how R12's "refuses one that holds reservations nested in it" orders releases of unknown nested holds.

<!-- fr:journal kind=finding scope=spec id=s21 created=2026-12-31T07:50:06+00:00 state=open review_scope=in -->
### s21 · finding [open] (reviewer: in scope) · R15's brief sentence must not tell agents to wrap `fr verification walk`: its witness accepts no prefix

check: codebase
target: spec
evidence: R15 ("start a parallel suite or a build with `fr hosts run --`"); R13 ("without a change to how it is called or witnessed"); packages/fr/src/fr/run/observed.py:1049-1075 (walks_run accepts only `fr …` or `uv run fr …`, optionally after `cd`)
scope: in scope. The sentence is new, and it would break an existing witness
An agent that follows the new sentence and runs `fr hosts run -- fr verification walk --run X` loses the walk witness, so the walk gate fails. The sentence should exclude the walk, which reserves by itself, and the test that holds the sentence should hold that exception too.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-31T07:50:06+00:00 -->
### spec-review · review · independent spec review: 21 findings

verified:
- fr/features/2026-12/batch-compute-admission/spec-journal.md — q1-budget (3/4, R2 ✓), q2-share (half rounded up, R2 ✓), q3-adoption (R13–R15 ✓), q4-pressure (15%, load never, R7 ✓), q5-ledger (compute.json, R1 ✓, but see s1), q6-verification (candidate, gate developer ✓)
- spec `## Test Plan` heading exact; no rollout, after-merge or deploy section
- packages/fr/src/fr/capacity/ledger.py:41 — LOCK_WAIT; :56 ledger_dir (FR_HOST_CACHE_DIR); :184 FileHostCapacity (capacity.json, capacity.lock, strict _read, atomic _write)
- packages/fr/src/fr/capacity/model.py:11 — LEDGER_VERSION 1; :30-31 _Frozen extra="forbid"; :75 Ledger
- packages/fr/src/fr/capacity/admission.py:29 — MEMORY_FLOOR = 0.15; :71 _walk shared by :113 queue and :124 decide
- packages/fr/src/fr/capacity/host.py:31 — host_slots via load_host; :112 read_memory; :155 read_container (Container | Unread)
- packages/fr/src/fr/file_lock.py:102 — open_lock_file (O_CLOEXEC at :42, O_CREAT at :113); :157 exclusive_file_lock (verified by a probe)
- packages/fr/src/fr/stations/model.py:140 — HostFile, `slots:` at :149
- packages/fr/src/fr/stations/resolve.py:48 — default_host_path; :56 load_host
- packages/fr/src/fr/commands/hosts_capacity_cmd.py:270 — capacity_cmd (--json); :282 release_cmd (--yes)
- packages/fr/src/fr/commands/hosts_cmd.py:41-42 — capacity and release registered on hosts_app
- packages/fr/src/fr/verification/walk.py:68 — WalkError; :331 _run (explicit env)
- packages/fr/src/fr/run/observed.py:1049 — walks_run
- packages/fr/src/fr/run/telemetry.py:1498 — _program steps over `fr isolation exec`
- packages/fr/src/fr/harness/long_commands.py — LONG_COMMAND_RULES, one shared rule per harness
- plugins/super-fr/hooks/lib/fr-approval-command.sh:22 and packages/fr-harness-core/src/approval.ts:19 — both step over `fr isolation exec`; tests/fixtures/approval-commands.json holds both matchers to the same cases
- plugins/super-fr/hooks/fr-isolation-guard.sh:4 — while a pipeline is live, every base-repo command except `fr isolation …` is gated, so `fr hosts …` is refused there
- plugins/super-fr/hooks/hermes/fr-isolation-guard.sh:90 — git mutations matched anywhere in the line, so also behind `fr hosts run --`
- packages/fr/src/fr/run/ci_evidence.py:461 — declared_fast_tier (`.fr/ci.yaml` `fast_tier`)
- tests/conftest.py:993 — FR_PYTEST_WORKERS; :1001 auto_workers; :1033 pytest_xdist_auto_num_workers; :857 FR_HOST_CACHE_DIR sandbox
- .venv/.../xdist/plugin.py:304 — pytest_cmdline_main tryfirst=True; :17 PYTEST_XDIST_AUTO_NUM_WORKERS
- pyproject.toml:55 — testpaths = ["tests"]
- docs/host-capacity.md, docs/stations.md, tests/scenarios/fixtures/ — exist

<!-- fr:journal kind=decision scope=spec id=compute-config-own-file created=2026-12-31T07:50:06+00:00 -->
### compute-config-own-file · decision · The CPU budget is set in ~/.config/fr/compute.yaml, not in hosts.yaml (driver, from finding s1)

An fr from before this feature refuses a hosts.yaml with an unknown key and would lose slots:, bindings and isolation: too. That is the reason the operator gave compute.json its own file (q5-ledger). Question 1 named hosts.yaml only as the place of an override; the budget he chose is unchanged.

<!-- fr:journal kind=decision scope=spec id=left-behind-processes-hold created=2026-12-31T07:50:06+00:00 -->
### left-behind-processes-hold · decision · A process a command leaves behind keeps the reservation, and release refuses it (driver, from finding s3)

The issue asks that live workers never become free capacity, and fr cannot tell a worker from a daemon. fr hosts capacity names the processes, and the page says how to find and end them.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-31T07:50:06+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · the spec reviewer asks whether nested grants, unknown outer caps, container mode and two process readers each earn their place

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: `compute:` in hosts.yaml breaks every older fr on the host, which R1 says keeps working

R2: the budget is in compute.yaml, a file of its own; hosts.yaml and fr.stations are not touched

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The liveness check opens a hold's lock file with `open_lock_file`, which creates a missing one, so a missing lock reads as free

Design: the caller creates the lock file, the checker opens it without creating it, and a missing file is unknown; the scenario deletes the lock file of a live hold

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A background process that inherits FR_COMPUTE_HOLD keeps a reservation forever, and R12 refuses to free it

outcome chosen: the reservation stays, R11 names its processes, R12 says how to find the others, R17 states it and the remedy

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The process-environment reading does not say what one unreadable own process means, and one scan of the process list can miss a process

R9 and Design: a process that hides its environment is passed over and named in R17; two readings in a row; the variable carries the chain of ids

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The Design says R17 names the macOS gap, but R17's list does not

R17 names the macOS and Linux gaps

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R8's "at least 1" contradicts "never hold more than it together", and R5's rules inside a grant are unspecified

R8: a nested request waits in the grant's own queue; lowerable counts need 1 free, fixed ones are whole or wait, impossible ones are refused at once

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: A nested pool ignores the outer command's own parallel work, so live work under one grant can reach about twice the grant

R8: the outer command's own workers count against what one inner command gets; the example gives 1 inside make -j4

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: In-process claims (walk, conftest) never say they hand FR_COMPUTE_HOLD and the grant variables to their children

Design: every claim gives its variables to what it starts, in-process ones included

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The scenario and the unit tests inherit the outer hold, so R8 caps their scratch-ledger grants at the walk's or the suite's grant

Design: an autouse fixture and the scenario remove the inherited variables where a test builds its own ledger

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The xdist hook order is stated, not specified: xdist's pytest_cmdline_main is tryfirst and resolves `-n auto` and `tx` itself

Design: the hook is tryfirst, registers later than xdist, returns None, resolves auto, --pdb and --maxprocesses as xdist does and sets numprocesses

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: The R14 CI proof runs where CI=true, and R14 says such a run reserves nothing

the row runs one inner pytest without CI and one with CI=true

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: `--container` keeps fr as the parent, so R3's same process, signals and exit status do not hold, and `docker run -d` frees CPUs at once

R3 excepts --container; R10 passes signals on, gives the exit status and states the reason correctly; R17 names docker run -d

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Before the exec only SIGPIPE is reset; Python also ignores SIGXFSZ

Design: SIGPIPE and SIGXFSZ are both set back

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: ninja without -j cannot be bounded: R4 asks every CPU but forbids adding a count, and ninja has no jobs variable

R4: ninja without a count gets -j with the grant; make's count is also read from MAKEFLAGS

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: Agents on harnesses with short call limits lose their queue place on every retry and can starve

R6: a waiter whose process is gone keeps its place for 10 minutes without blocking anyone; R15 asks for the detached form

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: Waiters polling the shared capacity.lock can make session reservations time out; the poll rate is unspecified

Design: 3 to 10 seconds between rounds with a random part, one lock per round, and a busy lock is no error for a waiter

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: The Verification rows miss several acceptance cases from the brief, and R7 has no way to force low memory

the rows name the race, -n auto, a new fr after a restart and both operating systems; a stub sysctl and injected readings prove R7; no process id is compared, which R9 says, and capacity.json is compared byte for byte

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: In-process claims have no stated wait limit or progress output

R13 and R14 wait as R6 says, with FR_COMPUTE_WAIT and the same lines

<!-- fr:journal kind=finding scope=spec id=s19-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s19 -->
### s19-resolved · finding [fixed] · resolves s19: Design shape omits commands/hosts_cmd.py, where `run` must be registered, and tests/fixtures/approval-commands.json

both files are in the design shape

<!-- fr:journal kind=finding scope=spec id=s20-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s20 -->
### s20-resolved · finding [fixed] · resolves s20: `fr hosts release <id>` now takes two kinds of id without saying how they are told apart

R12: a reservation id starts with cpu- and holds no /; nested ones are released first and named

<!-- fr:journal kind=finding scope=spec id=s21-resolved created=2026-12-31T07:50:06+00:00 state=fixed resolves=s21 -->
### s21-resolved · finding [fixed] · resolves s21: R15's brief sentence must not tell agents to wrap `fr verification walk`: its witness accepts no prefix

R15 leaves fr verification walk bare

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-31T07:50:43+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  host-compute-ends-with-its-processes: developer
  host-compute-fits-command: developer
  host-compute-guards: none
  host-compute-one-budget: developer
  host-compute-own-runs: none
  host-compute-queue: developer
  host-compute-shown: developer
row_kinds:
  host-compute-ends-with-its-processes: candidate
  host-compute-fits-command: candidate
  host-compute-guards: none
  host-compute-one-budget: candidate
  host-compute-own-runs: none
  host-compute-queue: candidate
  host-compute-shown: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-compute-admission--batch-compute-admission-p2 created=2026-12-31T07:55:15+00:00 -->
### phase-split-2026-12-batch-compute-admission--batch-compute-admission-p2 · decision · ask: fr's own runs and the operator pages are reviewable apart from the count and its command

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-31T17:41:16+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: every requirement is proven by CI and the candidate walk before the merge; none needs a released build.

Reason: the step declares nothing to walk (recorded at deliver, R10)
