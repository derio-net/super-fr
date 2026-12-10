# Shape of the change — 2026-11-30-feat-history-page-ux

```
packages/fr/src/fr/triage/
  kanban.py           ~ Board.finished (defaulted); + scope_queues() — one scope filter, both pages
  kanban_render.py    ~ Merge queue + Time per wave skip finished waves; newest between-waves per repo
                      + report_table, wave_block (public), newest_between_waves, older_between_waves
  dwell.py            ~ wave_time(ledger, waves: Mapping[str, int | None], now)   (was: board)
  history_waves.py    + End, batch_end (every terminal stage), batch_wall, WaveRow, wave_rows   (pure)
  replay.py           + Span, batch_spans: §C rebuild marks → spans → ledger overlay; replay_data (pure)
  fragments.py        ~ resolve_manifest(..., renamed=) + renamed_notes (timeline → replay, in place)
  history.py          ~ sections: sticky nav, replay, finished-waves table, archive
                      + escaped JSON block, REPLAY_SCRIPT (one innerHTML: the server panel),
                        latestSnapshot(); − snapshot timeline tabs
packages/fr/src/fr/commands/
  triage_history_cmd.py ~ dwell.load note, host-id fallback note, queue reports, archive listing
docs/triage/derio-net--super-fr/
  history/archive/2026-10-02.html   + the frozen 2026-10-02 record (three fragments, claude.ai link dropped)
  history/*.html, architecture/{closing-order,origins-2026-10-02,history-2026-10-02}.html   − removed
  history/manifest.yaml             ~ replay, finished-waves, archive
  authored-src/build.py             ~ runs pipeline.py only; old/, extracted/ link scrubbed
docs/explainers/fr-triage.md         + History section; ~ Time per wave
tests/scenarios/history-page-ux.sh   + candidate scenario (Batches, waves row, replay JSON, archive)
```

```
time ─────────────────────────────────────────────────────────▶ render time
       [ rebuilt from events (≈)            ][ dwell ledger (exact) ]
proposed/waiting ─dispatch▶ running ─PR▶ pr-open ─merge▶ closing-out ─archived▶ done|partial
                     ▲ re-dispatch      └ cancel ▶ done (cancelled, kept through close-out)
                                           abandoned / left-scope ≈ ▶ done · obsolete ≈ ▶ obsolete
panel at t = latest snapshot ≤ t
```
