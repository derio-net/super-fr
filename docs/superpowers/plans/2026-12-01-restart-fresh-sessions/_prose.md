# Plan: restart-fresh-sessions

Two agentic phases, one per member issue of batch `restart-fresh-sessions`.

**Phase 1 (#1843, R1–R9)** is the skeleton: its first task adds the shared grace constant
(`fr/session_age.py`) and the change fragment. Then the driver's exclude list (`fresh_handles`,
cutoff = min(pass start, now − grace)), the herdr engine's process-age skip and `--grace`, the
lost-name and age-unreadable reporting through `RestartSummary`, and the revived close-out
adoption/duplicate Need in a new pure leaf module `closeout_revive.py`. New logic lands in new
modules because `wave_driver_*.py` sit near the 1,000-line layering cap and `batch_drive.py`
near its 1,900 budget.

**Phase 2 (#1857, R10–R13)**: `Facts.collected_prs` / `find_pr`, every reader switched or
allowlisted per spec Design E, the AST tripwire, and the reworded PR-history truncation warning.

No member issue is a phase `tracking_issue`. Suite evidence follows `.fr/ci.yaml` (`tests: ci`):
each phase runs the fast tier last.
