"""The `fr triage` command tree, every module of it registered (super-fr#2184).

`triage_cmd` holds the app and the names its sibling modules share; each sibling
registers its commands on that app when it is imported. Importing them here, not
at the end of `triage_cmd`, keeps `triage_cmd` free of its siblings at import time,
so every module of `fr.commands` imports on its own. `fr.cli` takes `triage_app`
from this module.
"""

from __future__ import annotations

import fr.commands.triage_admit_cmd
import fr.commands.triage_architecture_cmd
import fr.commands.triage_batch_cmd
import fr.commands.triage_claim_cmd
import fr.commands.triage_drive_cmd
import fr.commands.triage_history_cmd
import fr.commands.triage_issue_cmd
import fr.commands.triage_kanban_cmd
import fr.commands.triage_origins_cmd
import fr.commands.triage_queue_cmd
import fr.commands.triage_state_cmd
import fr.commands.triage_waive_cmd  # noqa: F401
from fr.commands.triage_cmd import triage_app

__all__ = ["triage_app"]
