# Dependent batches start from their prerequisites' landings

Phase 1 is the worker's side and stands alone: a record of required commits on a branch, and `fr isolation up` and `fr run start` that refuse a checkout without them. Phase 2 is the driver's side: it proves the landings, writes that record and launches, or holds the batch and says why.

super-fr#2337 (PR #2342) is open on five of the shared triage modules. Keep edits there to calls into the new modules, so whichever lands second has little to resolve.

Never run a scenario or a command against the live triage scope of this repository, its wave 40 batches or its runners.
