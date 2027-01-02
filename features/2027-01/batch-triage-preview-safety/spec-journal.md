<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-triage-preview-safety

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-02T12:45:15+00:00 input=true -->
### brief · discovery · Operator brief, batch triage-preview-safety (super-fr#2417)

batch triage-preview-safety. Batch title: Keep copied triage previews off the live state branch.

super-fr#2417. Triage: rendering from a copied state directory can silently publish to the live state branch.
A copied scope with Git metadata can displace real history. triage_cmd._sync_with_ref accepts the copy as a writer; overview_command stores a snapshot and _push_if_changed publishes it. Observed on the live branch; repaired by 2ea7ad5a9.
Note: Wave 40: protect preview and sync at the shared boundary. Keep intentional custom scopes and driver publication working. Reproduce only against a disposable local remote.

Why these belong together: Urgent wave 40 incident #2417. Protect state sync from copied preview directories, not only one page. No host session scan. Preserve real custom writers, lease, privacy and compare-and-swap behavior. All experiments, walks and renders must use synthetic fixtures isolated from the real home, with disposable local remotes and no access to live scopes. Do not copy real scope data or run live triage commands. Use scoped checks; full suite in CI. Draft at deliver only; do not approve or merge.

Issue body, Expected:
- Previewing a copy must not silently sync with or publish to the live scope, even when the copy includes all metadata and matches the current remote tip. A render should be usable locally without modifying the original state. Give an actionable explanation if an operation needs explicit authorization.
- Protect the shared state-sync boundary, not just one HTML page. Distinguish an intentionally configured writer (including supported custom directories, relocated state and cloud operation) from a copied directory. A copied marker alone cannot prove intent. Do not rely on scanning other sessions or a driver happening to hold the lease.
- Preserve normal sync, retention, privacy checks, lease and compare-and-swap protections. Document a safe way to render disposable previews.
- Prove with a disposable local remote and real CLI that rendering from a full copy with changed inputs leaves the original and remote byte-for-byte unchanged, including the snapshot about to age out. Cover a matching tip, a live driver lease, a moved tip, and a legitimate writer that must still publish. Do not test against a real triage scope, remote or running driver.

<!-- fr:journal kind=decision scope=spec id=q1-authorise created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q1-authorise · decision · A custom --dir becomes a writer by one remembered command

Question 1. `fr triage state writer --dir X --yes`, once per directory and after moving it. Until then the directory stays local. An existing custom directory needs it once after the upgrade. Rejected: a flag on every command.

<!-- fr:journal kind=decision scope=spec id=q2-acts created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q2-acts · decision · An unconfirmed copy refuses to act on the forge or runners

Question 2. Reads, renders and local edits work with one notice; drive, dispatch, merge, cancel, lease and queue refuse with exit 2 before acting. Rejected: blocking only the state sync.

<!-- fr:journal kind=decision scope=spec id=q3-publish created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q3-publish · decision · A copy also skips the publish and alert commands

Question 3. A custom directory that publishes needs the same one-time command, even with no state repo.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q4-verification · decision · Verified by the candidate strategy, no post-merge gate

Question 4. The installed build runs a scenario with the real CLI against a local bare remote and synthetic scopes. Nothing to walk after the merge.
