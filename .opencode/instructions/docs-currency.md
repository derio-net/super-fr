# Docs currency — a page keeps up with the code it covers

## Rule

In a repo with `.fr/docs.yaml`, each page listed there names in its front matter
the paths it describes (`covers:`). **A PR that changes a covered path edits the
page or stamps it:** edit it so it describes the change, or, when it is still
true, add a stamp file of the PR's own, `.docs-reviews/<branch-slug>.yaml`, with a
name `.docs-reviews/` does not hold yet (a suffix, `-2`, when that file exists):

```yaml
reviewed: <YYYY-MM-DD>
pages:
  <page path>: "<one line that names this change and why the page still holds>"
```

Keep the double quotes: without them YAML drops everything after ` #`. Only a
stamp the PR adds counts: an old one, renamed, copied or written into a
file that was already there, does not. Delete old stamp files in a PR of their
own: a PR that deletes one and adds one is refused (`mixed-stamps`). A revert
restores the stamp file it deleted and adds its own, or edits the page. A page
may still carry its own `reviewed: <date> <note>` line; changing it is a page
edit. A repo with no `.fr/docs.yaml` owes nothing. A YAML file where
only action pins moved (`uses: <action>@<full SHA>`, the same action before and
after) is no change here, so a routine pin bump owes no stamp; a new SHA for a
called workflow (`<repo>/<path>.yml`) is one.

## How to know

- `fr docs check --base origin/<default>` reports every page whose covered paths
  changed on this branch while the page was neither edited nor stamped, plus
  malformed stamp files, covers globs that match nothing and tracked files no
  page covers when the config asks for that. Exit 0 clean, 1 findings, 2 a usage
  or environment error. It reads only; it never writes.
- In a repo on the quiet or stealth placement it also reports a `placement`
  finding, on every run: a page that names a path of fr's `repo` layout in a
  paragraph, list item, table row, block quote or code block that neither it, the
  paragraph introducing it nor a heading above it qualifies with the placement it
  means; or a list, paragraph or fenced block that tells the reader to commit a
  `.fr/` file and neither it nor its heading says which configuration space holds
  it. Fix it by saying which placement the path belongs to there, or by naming
  where it lives under this placement (`fr settings paths` prints it). Under `repo`
  there is no such finding.
- `fr docs status` lists every page, what it covers and its latest stamp.

## Where it is enforced

fr-goal's `deliver` derives `docs` evidence and refuses while the check fails;
fr-debugging runs it before opening the PR; a repo's CI can run the same
command on every pull request (`fr docs check --base origin/<base>`), which is
the gate no flow can skip.
