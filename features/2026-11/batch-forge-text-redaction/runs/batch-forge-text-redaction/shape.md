```
packages/fr/src/fr/
  debt/render.py          ~ redact: + Authorization (any form, any scheme, Digest to its quote),
                            *_token params (= or :, YAML continuation), `token <40hex>`;
                            URL credentials stripped first; bare SHAs kept               (R1, #1766)
  forge_body.py           - CONTROL
                          + hidden(ch, keep), replace_hidden(text, repl, keep)  by category (R2, #1765)
  commands/debt_cmd.py    ~ _clean -> replace_hidden(redact(..), "?")                     (R2)
  ghclient.py             ~ list_issue_comments docstring: records carry is_bot            (R4)
  real_ghclient.py        ~ list_issue_comments: paged GraphQL, -f strings, is_bot,
                            refuses a next page without a cursor
                          + issue_association(repo, n)                                     (R4, R8)
  real_ghrestclient.py    ~ _comment_record + is_bot;  + issue_association                 (R4, R8)
  gh.py                   ~ ORIGINS_ISSUE_LIST_FIELDS + author, authorAssociation          (R5)
  triage/
    logins.py             + Account, account, listed, matches, record_is_bot               (R3, #1788)
    admit.py, claims.py, intake.py, debt.py, batch.py, batch_adopt.py,
    operator_entries.py, collect.py
                          ~ every login trust check -> logins.matches                      (R3)
    collect.py            ~ association read takes state and limit                         (R5)
    origins.py            ~ withhold outsiders' PR and issue titles; facts schema 2;
                            schema-1 load clears titles; page shows "title withheld"       (R5, #1786)
    privacy.py            ~ guard_state(..., target_kind): destination-worded refusals    (R6)
    export_remotes.py     + remote_slug: a remote URL -> github.com owner/repo or refusal  (R6)
    gitseam.py            + remote_urls(remote): fetch + push URLs                         (R6)
    wave_driver_ports.py  ~ DriverPorts + visibility_client                                (R6)
    wave_driver_export.py ~ guard the exported repo, then origin's fetch/push == that repo,
                            before add_worktree; client/read errors are refusals           (R6, #1787)
    batch_dispatch.py     ~ UNTRUSTED_RULE, THREAD_RULE reworded; _hidden -> forge_body    (R2, R7, #1758)
    issue_show.py         + render_issue: header outside, outsiders' text withheld, fenced (R8)
  commands/
    triage_state_cmd.py   ~ export: checkout of <to>/<scope>, every remote's fetch and
                            push URL guarded; C locale; no remote -> not-checked line      (R6)
    triage_issue_cmd.py   + fr triage issue show <ref> [--repo]: strict owner/repo,
                            one-issue association read, any failed read exits 2           (R8)
    triage_cmd.py         ~ registers the issue group                                      (R8)
    triage_admit_cmd.py, triage_queue_cmd.py ~ -> logins.matches                           (R3)
    triage_batch_cmd.py   ~ command_ports(): visibility_client                             (R6)
plugins/super-fr/skills/{fr-goal,fr-debugging,fr-triage}/SKILL.md
                          ~ read GitHub issues through `fr triage issue show`              (R9)
.opencode/, .hermes/, README.md, docs/reference/cli.md   ~ regenerated
docs/*.md, docs/explainers/*.md  ~ issue show, withheld titles, export guard, stamps
.changes/feat-batch-forge-text-redaction.yaml            + minor
```
