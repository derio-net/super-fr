```diff
  packages/fr-dispatch/src/fr_dispatch/protocols.py   # optional runner protocols
+   SessionView, SessionPresenter.show_sessions
  packages/fr-herdr/src/fr_herdr/
+   _app.py          # the one herdr-app seam: window(), name_tab(), WindowError
+   hc_visible.py    # driver_space(), dispatch_space(), show(), hidden_notes()
    hc_runner.py     # run_args adds herdr.space; session_notes says a blocked worker is hidden
+     HerdrCoreRunner.show_sessions
  packages/fr/src/fr/triage/
+   session_tabs.py         # batch_sessions(), show_pass(), show_batch(), tab names
    wave_driver_ports.py    # PresenterLike, the presenter session kind
    wave_driver_execute.py  # run_pass shows workers after a return or an error, not after a stop
    wave_driver_reads.py    # the close step reads batch_sessions() too
    batch_dispatch.py       # shows the worker once its event is saved, --repair --handle included
    batch_adopt.py          # the same, on both adopt paths
  packages/fr/src/fr/commands/triage_batch_cmd.py     # session_supports; replace and recover
  tests/scenarios/
+   herdr-core-visible.sh   # stub hc and stub herdr-app, run in CI
+   herdr-visible-live.sh   # real hc core, window and omp workers, all disposable
```

```text
show(items):  read the window once  →  find each item's live terminal by its fr_item label
  two or more: change nothing, name both
  no pane and no label: set herdr.space, clear fr_tab
  wait up to 10 s in total  →  in a pane?  keep --off  →  read again  →  name an unnamed tab
  not in a pane: reason + `hc attach <address>`
```
