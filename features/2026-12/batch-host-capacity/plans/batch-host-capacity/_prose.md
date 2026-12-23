# One capacity ledger per host

One phase: the ledger, the rule that gives out slots, and the two commands that show and free
them are one ask and only make sense together.

Order inside the phase: the pure rule first, then the two readers it depends on (the host and
the runners), then the file adapter that joins them under the lock, then the commands. Each
module takes its clock, its processes and its runners as arguments, so only the race test needs
real processes.

Three places deserve the reviewer's attention:

- Runners are asked outside the lock, so an answer can be out of date when it is applied. The
  token and `launched_at` decide whether it still counts.
- "Absent" is trusted only from the terminal server the slot was reserved from.
- Every failure grants nothing, except an unreadable sample, which by the issue's rule limits
  nothing and is named.

`station-bindings` (S4-A) adds the same `hosts` group. The second PR to land merges the two
registrations.
