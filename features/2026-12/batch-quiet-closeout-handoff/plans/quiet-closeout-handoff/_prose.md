# The landed head in the merge record, and complete for a delivered run

One phase: both fixes meet in the same hand-off (pickup, then close-out, from a fresh clone) and one
installed-build scenario proves them together.

The spec's Design A lists why each condition on the landed head is there. Keep all of them: a
missing head is honest, a wrong one is the defect. `MergedFeature.sha`, `position` and merge
detection do not change.

For pickup, the only thing that changes is what counts as a blocker for a run that is finished and
whose cursor is the pushed one. Every other wait keeps its words.
