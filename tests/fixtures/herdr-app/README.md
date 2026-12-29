# herdr-app captures (visible hc workers, super-fr#2290)

Every file here is a LIVE capture, taken 2026-12-29 from `herdr-app` 0.1.21 and `hc` 0.1.23
(herdr-core) on macOS. A disposable hc core (its own `HC_SESSION` and scratch `XDG_*` folders
under `/tmp`) and a disposable Herdr window (its own `HERDR_APP_HOME` under `/tmp`) were started
for the capture and stopped after it. The core already held a few terminals of an earlier
measuring run (`t1` to `t9`, spaces `ctl`, `other` and `tmp`); the capture started `t13`
(`frhv-shown`, labelled `herdr.space=<ctl's id>`) and its hidden child `t14` (`frhv-child`, no
`herdr.space`). Nothing is constructed. Redactions: a shell title that held the user and host
name reads `user@host`.

| File | What it is |
|---|---|
| `ls.json` | `herdr-app ls` once `t13` was labelled: a new tab `6` (its position) with one pane; `t14` is listed only as `t13`'s `sub_agents` entry |
| `ls-named.json` | the same after `herdr-app do tab.rename --id adopt:tb:t13 --name "batch-a #1"` |
| `ls-parked.json` | after `herdr-app do terminal.park --terminal t13`: the tab is gone |
| `ls-unknown-space.json` | after `hc label t14 herdr.space=nosuchspace`: Herdr made a space `nosuchspace` for it |
| `rename.json` | the answer to that `tab.rename` (exit 0) |
| `error-no-tab.json` | `tab.rename` of a tab id the window does not have (exit 1, on stdout) |
| `error-no-answer.json` | `herdr-app ls` after `herdr-app do window.close`: the app runs, its window does not answer (exit 1, on stdout) |
| `error-no-window.txt` | `herdr-app ls` with no app running (exit 2, on stderr) |
| `hc-get-shown.json` | `hc get t13 --json` once shown: Herdr turned `keep` on |
| `hc-keep-off.json` | `hc keep t13 --off --json`: the terminal's `hc get` answer, `keep: false` |
| `hc-get-child.json` | `hc get t14 --json`: a hidden helper, `parent: t13` |
| `hc-get-parked.json` | `hc get t13 --json` after the park: `herdr.space` is gone, `keep` stays off |

`hc label <t> herdr.space=<id> fr_tab=` (measured 2026-12-29 in a disposable core, hc 0.1.23)
sets the one label and removes the other: `key=` removes a label, as `hc label --help` says.

`hc` rewrites the `where` label as the tab is named (`ctl / batch-a #1`); fr never reads it to
find a worker. The tests read these files through fakes of `fr_herdr._app._run_app` and
`fr_herdr._hc._run_hc` (tests/unit/test_hc_visible.py), and the herdr-core-visible scenario's
stub `herdr-app` keeps the listing's shape.
