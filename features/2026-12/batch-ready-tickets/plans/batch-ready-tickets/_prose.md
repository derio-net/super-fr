# Ready tickets of every live run

One phase: the listing, the source the decision reads from and the shared live rule are one ask,
and none of them is reviewable without the others.

Order inside the phase: the decision learns to read from a source with no change in any answer
(that step is proven by the existing solo tests staying green), then the published source, then the
live rule moves out of quiet plan discovery (proven by its existing tests), then the listing joins
them, then the command and `RunSource`, then the scenario and the pages.

Four places deserve the reviewer's attention:

- A published source must never reach a caller that mutates.
- A run whose published cursor is newer than this host's must not read "here: yes".
- Every failure names the run. "Cannot tell whether it merged" is neither live nor merged.
- The temporary copy of a feature is gone after each read, because a Router will poll for days.

`fr/triage` and `fr/isolation` are not edited; `isolation.types.list_states` is only called.
