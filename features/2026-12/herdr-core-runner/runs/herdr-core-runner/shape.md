# Shape of the change — herdr-core runner

```
packages/fr-herdr/src/fr_herdr/
  _hc.py            NEW  the one hc seam: _run_hc, HcError(kind) from the error envelope
  host.py           NEW  host_from_env(): HERDR_ENV=1 -> herdr, HC_TERMINAL_ID -> hc, else none
  hc_session.py     NEW  launch argv (brief on the launch line, `--`, control chars refused),
                         readiness, identity from foreground argv + session file,
                         typable(): `eval \`printf '\NNN…'\`` for hc keys
                         brief file (0600) + brief_line: `p=$(<file) && <harness> … -- "$p"`
  hc_runner.py      NEW  HerdrCoreRunner ("herdr-core"): dispatch, status, notes, activity,
                         message (--if idle), close, adopt, restart_idle -> drafts_unknown
  hc_restart.py     NEW  acknowledged restart in place: exit keys, shell check, typed relaunch,
                         checkpoints; no-key refusals leave it active; repair() for after a key
  hc_replacement.py NEW  in-place replacement, recovery into a new terminal,
                         CrossHostRecovery (classic descriptor tied to the current dispatch)
  managed.py        ~    Descriptor.host (omitted when herdr: classic bytes unchanged),
                         hc key sha256("hc:<core.id>\0<address>"), core id cached
  recovery.py       ~    host-keyed intents, keep_history shared, old discard_omp_draft key read
  runner.py / cli.py~    classic refusal names herdr-core on hc; `fr-herdr repair`; restart-idle --host,
                         --discard-drafts (alias --omp-discard-drafts)
  omp.py            ~    the draft refusal names --discard-drafts
  replacement.py    ~    ReplacementRequest.discard_draft (the classic replacement reads it)
  pyproject.toml    ~    entry point fr.runners: herdr-core
packages/fr-dispatch/src/fr_dispatch/protocols.py
                    ~    RestartSummary.drafts_unknown; ReplacementRequest.discard_draft
                         (+ dispatched_at, replaced_sessions, from_runner, source_gone)
packages/fr/src/fr/
  commands/triage_batch_cmd.py ~ replace on the batch's current runner, --discard-drafts,
                                  --recover --to/--source-gone, adopt --list by host
  triage/replace_runner.py     NEW runner choice, the move's events, move continuation
  triage/driver.py             ~ adopt_list_runner()
  triage/fresh_sessions.py, wave_driver_execute.py ~ the drafts-unknown line, once per runner
  triage/batch.py, handback_rules.py, batch_drive.py, replay.py ~
                               a move's dispatch continues the batch's dispatch
  commands/triage_cmd.py       ~ the batch's PR window starts at dispatch_start (a move keeps it)
docs/herdr-control-sessions.md, packages/fr-herdr/README.md ~ the herdr-core runner
docs/explainers/fr-dispatch.md ~ four runner adapters; fr-wave-driver.md ~ hc sessions are
  never restarted by the driver (drafts-unknown line); docs/omp.md ~ flag renames;
docs/reference/components.md ~ herdr-core; fr-triage.md, index.md, cli.md,
  dispatch-lifecycle.md ~ reviewed stamps and the renamed flags
tests/  unit tests per module, tests/fixtures/hc (live captures),
        scenarios herdr-core-{dispatch,sessions,restart,recover} on a stub hc
```

```
dispatch(item)                              restart / in-place replace (--discard-drafts)
  hc run --bg login shell, labels             re-read foreground (else repair, stop)
  descriptor prepared, submission-started     exit keys (drop draft) -> shell in front
  brief -> 0600 file; hc send "p=$(<f) && <harness> … -- \"$p\"" (fresh)    re-check shell; hc keys eval `printf '\NNN…'`
  OpenCode: wait box holds brief, enter       wait ready; argv + session file match
  wait working | turn > 0 -> active, tNN      descriptor: active, same tNN

recover --to herdr-core (batch on herdr)
  classic descriptor (item+pane, current dispatch) -> server, session
  socket gone | server_not_running   (none: default server down + --source-gone)
  hc intent -> new terminal -> ReplacementEvent + DispatchEvent(herdr-core) in one write
```
