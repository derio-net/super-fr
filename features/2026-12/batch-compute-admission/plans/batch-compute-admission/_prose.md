# Compute admission for local tests and builds

Phase 1 builds the count, the command and the guards around it, and proves them with real
processes in one scenario. Nothing uses it until someone types the command. Phase 2 lets fr's own
walk and this repo's own suite take from the budget and writes the pages.

Order inside phase 1: the pure rules first (budget, queue, nested grants, command lines), then what
the kernel says about a reservation, then the file adapter that joins them, then the commands. The
guards are in the same phase because a command that runs other commands must never exist without them.

The session ledger is only moved onto the shared store: its tests stay unedited and green.
