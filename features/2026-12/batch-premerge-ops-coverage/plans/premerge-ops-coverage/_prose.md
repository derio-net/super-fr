# An acceptance row that a person must walk before the merge always has an op

Three phases. The first is the refusal: which rows need an op, where a run is stopped, and what the
PR body says. It is useful alone. The second changes what the DevOps stage trusts: the walk is
written with the op's evidence, and a proof is bound to the build and to the op's text. The third
gives late ops their command, and tells people and agents how to use all of it.

The order matters in two places. The digests are pinned in phase 1, before any code writes the new
key, because delivered runs already have a published digest and a trust grant. The publish command
comes after the binding, because it withdraws a pass by the same rules.

Two other batches are close. super-fr#2337 changes `deliver`'s CI evidence: this plan adds one
function to `run/deliver.py` and leaves `ci_evidence.py` alone. super-fr#2322 changes the epic
skills: this plan adds a short paragraph to five skills and leaves epic intake alone.

PR #2296 is read as the regression case. Nothing here writes to it.
