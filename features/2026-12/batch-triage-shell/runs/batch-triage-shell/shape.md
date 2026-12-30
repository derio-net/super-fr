```diff
  packages/fr/src/fr/
    triage/
+     shell.py            # page_shell: one document, sticky bar, masthead, source dates, embedded fonts
+     fonts/              # 5 IBM Plex Latin1 woff2 + LICENSE.txt
      components.py       # PAGES: backlog -> overview; Legacy lists; fold(items=); FOLD_SCRIPT remembers; show_all
-                         # BASE_CSS, CHROME_CSS, GUTTER_CSS, rendered_by, page_header, tabs()
      render.py           # render_backlog -> render_overview: grouped needs, wave blocks, closed folds
-                         # FONTS, own masthead and base CSS, wave tabs
      views.py            # split_unfinished_waves, page_now (render time when the collect time is unreadable)
-                         # preselected_wave
      kanban_render.py, history.py, origins.py, architecture.py   # through page_shell
      kanban.py           # the board's plan decides at page_now
      session_watch.py    # page_record passes page_now; the driver stays strict
      state_ref.py, state_sync.py   # + overview/
      wave_driver_ports.py, wave_driver_execute.py   # write_overview, overview_only
    commands/triage_cmd.py  # overview; backlog and render say the new name and run it
  plugins/super-fr/skills/{fr-triage,fr-audit}/SKILL.md   # + mirrors, guides, CLI reference, AGENTS.md
  tests/scenarios/triage-shell.sh   # new; the older scenarios read overview.html
```

```text
facts, judgements -> renderer (body, sources, notes) -> page_shell -> <page>.html -> refresh_navs on the others
in the browser: AGE_SCRIPT counts ages; FOLD_SCRIPT applies stored `open`, marks changed, then reveals the hash target
```
