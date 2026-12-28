# Say why a run has tokens but no dollars

One phase. The reason starts in the Claude Code reader, is stored in the usage file, and is read by
every report. Splitting it would leave a stored code that nothing shows, or a report with nothing to
show.

What must hold:

- An unknown amount is never zero and never a guess. No list price enters the code.
- Nothing from a transcript reaches the usage file or the pull request except the fixed reason words.
- A session is looked up by its exact id, never as "the current session".
- Nothing claims to know why the pilot run has no price.
- `fr usage compare`, the close-out output and the other three readers' price rules do not change.

The pull request stays a draft.
