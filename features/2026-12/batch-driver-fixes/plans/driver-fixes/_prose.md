# Small wave driver fixes

One agentic phase. The eight fixes are independent of each other, so the order is only by size:
the small ones first, then the move's scopes, then the pacing.

What to watch:

- A session is closed only when its batch is finished and its runner reports it live and not busy.
- `cited_paths` must not lose a real path. A bare two-component token stays unless a rule names it.
- A state repo that answers 404 still refuses the move when its scope covers the product.
- Pacing: a queue change is spent only by a pass that read the repo and planned. A pass with no
  open train and no queue change sends the probes it sends today, no more.
- Stay in the driver's files. Other batches of this wave own the validator, the forge writes, the
  placement texts and the triage board.
- At most `pytest -n 2`, one run at a time. CI is the suite evidence.
