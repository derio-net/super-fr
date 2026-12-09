# Triage state for this repo

`fr triage` keeps its state in the scope's state directory: the workspace's
`.fr/triage-state/<scope>/` (kept out of git through `info/exclude`), or
`~/.cache/fr/triage/<scope>/` when run outside a clone; a scope with a state repo also keeps
a durable copy on the orphan branch `refs/heads/fr-triage/<scope-id>`, which is the one durable
home of a scope's state (spec 2026-12-03-metadata-off-product-branch R16). The driver no longer
exports into this folder and opens no export pull request; this folder is a frozen copy, kept
until the cut-over moves its files to that branch and removes it: what is
needed to regenerate the triage pages (Backlog `backlog.html`, Issues `issues.html`, Batches
`batches.html`, Origins, Architecture and History), and the history that cannot be
regenerated.

## What is here

`derio-net--super-fr/` holds inputs and history only:

| Path | Written by | Why it is kept |
|---|---|---|
| `judgements.yaml` | the `fr-triage` skill, plus the `batch` verbs | tiers, themes, batches and their events; the board and the subsystem cards read it |
| `origins.yaml` | the `fr-origins` skill | one classification per issue since 2026-09-22; the 09-24 → 09-29 entries are the 2026-10-02 page's, imported |
| `subsystems.yaml` | by hand | the architecture page's 15 subsystem cards: globs, `then_ref`, themes |
| `<page>/manifest.yaml` | by hand | per page (`backlog/`, `issues/`, `origins/`, `architecture/`, `history/`; Backlog and Issues each read an older `board/` when their own directory is absent): the section order, generated sections and authored fragments interleaved |
| `<page>/*.html` | `authored-src/build.py` (`architecture/pipeline.html`), or by hand (`history/archive/`, the frozen 2026-10-02 page) | the authored fragments a manifest lists; they travel with the state |
| `drive-pages.json` | the driver | the unfinished waves and whether a snapshot is owed, so a restarted or re-homed driver carries on; no line counts. Travels in the state ref; not exported |
| `snapshots/` | `fr triage backlog`, and the driver | one per change the board shows when `fr triage backlog` runs by hand; from the driver, one on its first page-writing pass when it has no `drive-pages.json` (and the board differs from the latest) and one each time a wave finishes. The backlog page's "Since last report" and the history page's replay (its slider marks and snapshot panel). Not reproducible |
| `authored-src/` | by hand | the sources of the built fragments (below) |
| `exported-files` | `fr triage state export` | every durable file this folder held after the last export, each with its sha256; the next export refuses a file changed since. Not state: import never reads it |

Left out on purpose, because fr rebuilds them: `facts.json`, `origins-facts.json` and the
rendered pages (`backlog.html`, `issues.html`, `batches.html`, `origins.html`,
`architecture.html` and `history.html`). `fr triage state export|import` copies only the durable set
(`fr.triage.state_sync.DURABLE_FILES` and `DURABLE_DIRS`): the files `judgements.yaml`,
`origins.yaml` and `subsystems.yaml`, and the directories `board/`, `backlog/`, `issues/`,
`origins/`, `architecture/`, `history/`, `snapshots/` and `authored-src/`. The state ref
`refs/heads/fr-triage/<scope-id>` carries the same files and directories, and more: everything
else in the state directory stays out of the export, and `drive-pages.json` and `dwell.json`
(the Batches page's dwell ledger), for two, travel only in the state ref.

### authored-src/

- `pipeline.py` draws the pipeline-and-driver diagram with open issues pinned on steps, into
  `architecture/pipeline.html`. The pins are a table in the script, judged by hand; a pin whose
  issue has closed drops off the diagram and is named under it (and on stderr), so refresh the
  table when that list grows, but a stale table never stops the build.
- `build.py` runs `pipeline.py` and nothing else; it exits non-zero naming the failure if
  `pipeline.py` fails. The 2026-10-02 closing order with its outcome, the origins analysis and
  the history to 2026-10-02 are no longer built: they are the frozen page
  `history/archive/2026-10-02.html` (spec 2026-11-30-history-page-ux R11), kept by hand.
- `old/` are the three hand-built pages published on 2026-10-02, the only source of their
  diagrams and analysis. `extracted/` holds their sections with styles inlined, made by
  running `extract.js` in a browser on those pages; no build reads them now.

## Which way it flows

The state directory is the source; this folder is written only by a hand export. Do not edit a
file here and leave it: the next export, by hand, compares this folder with
`exported-files`, and refuses (writing nothing) when a file was changed, deleted or added
since. Take a direct edit into the state first, then export:

```bash
uv run fr triage state import --from docs/triage --repo derio-net/super-fr \
  --only architecture/manifest.yaml --only architecture/decomposition.html
```

`--only` moves just the named files or directories, even over a newer state copy, and removes
a named file this folder no longer has. To keep the state's version instead,
`fr triage state export --to docs/triage --repo derio-net/super-fr --force`. The driver never
forces. An older driver showed "Triage export drifted from the repo" under Needs you now; that row is gone with the export.

## Regenerating the pages

```bash
uv run fr triage state import --from docs/triage --repo derio-net/super-fr   # or --only <path>
fr triage collect --repo derio-net/super-fr --pr-limit 1000
fr triage origins collect --repo derio-net/super-fr --since 2026-09-22
fr triage check --repo derio-net/super-fr          # unranked: judge with the fr-triage skill
fr triage origins check --repo derio-net/super-fr  # unclassified: the fr-origins skill
python3 .fr/triage-state/derio-net--super-fr/authored-src/build.py   # the state directory
fr triage backlog --repo derio-net/super-fr
fr triage origins render --repo derio-net/super-fr
fr triage architecture render --repo derio-net/super-fr --now-ref origin/main
fr triage history render --repo derio-net/super-fr
uv run fr triage state export --to docs/triage --repo derio-net/super-fr
```

While `fr triage batch drive --yes` runs, each pass that collected re-renders the Backlog, Issues and
History pages after the Batches page (Origins when `origins-facts.json` exists, Architecture
when `subsystems.yaml` exists), so the commands above are for a state the driver is not
running on. Architecture re-measures only on the first such pass of a driver process and when a wave
finishes. The driver remembers what it did in `drive-pages.json`, for the host and the cloud
driver alike.

The state directory stays the working copy because `fr triage batch drive` writes `judgements.yaml`
on every pass. `.fr/triage.yaml` has no `export:` key now (it is refused, naming the state
branch), so the driver exports nothing: the architecture and origins pages render from the state
directory, and the state branch keeps the durable copy. `fr triage state export` and `import`
still copy by hand.

`derio-net--super-fr/exported-by` names the scope id that exports here. Every host's scope
of this repo shares the directory name, so an export from another scope id (a cloud driver,
another machine) is refused rather than replace this copy; `fr triage state export
--take-over` moves the directory to that scope on purpose. Import ignores the stamp, so
`fr triage state import` works from any host.
