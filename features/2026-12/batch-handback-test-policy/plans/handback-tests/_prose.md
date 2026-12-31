# Recovery briefs follow the repo's test policy

One agentic phase: one ask (super-fr#2391), one review.

The phase brief's own policy reading becomes a function, `suite_policy`, that the wave driver calls
too. A small pure module words the result for the conflict, carry and red-CI briefs. The driver
holds a hand-back whose policy cannot be read, on the retries it already has.

What to watch:

- `fr/triage/batch_dispatch.py` is at 995 of 1,000 lines
  (`tests/unit/test_triage_driver_layering.py`), so the wording lives in the new module.
- Without `tests: ci` every brief stays byte-equal to today.
- Tests use disposable repositories. Nothing touches a live wave, and the full suite is CI's.
