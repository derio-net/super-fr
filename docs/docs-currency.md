---
title: "Docs currency: keep pages true to the code"
tldr: |
  A page names the paths it describes, and a check fails any pull request that changes
  one of those paths without editing the page or stamping it as still true. This guide
  covers the config, the front matter, the stamp file, the placement finding, wiring the
  check into CI, and how this repo turns its pages into a website.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/docs/**
  - packages/fr/src/fr/commands/docs_cmd.py
  - plugins/super-fr/rules/docs-currency.md
  - .claude/rules/explainers-currency.md
  - scripts/build-site.py
  - scripts/site_media.py
  - scripts/site/**
  - .github/workflows/pages.yml
---

# Docs currency: keep pages true to the code

Documentation goes stale in one specific way. Someone changes behaviour, and the page that
described it is not in the diff. Nobody sees this, and the page quietly starts to lie. A
reviewer cannot find this in the diff, because the page is not in it.

`fr docs check` closes that gap mechanically. Each page declares the paths it describes. When a
pull request changes one of those paths and does not change the page, the check fails and names
both. You then either update the page, or, when it is still true, add a stamp file that says
you looked. Either way the diff shows it, so a reviewer sees it.

A repo with no `.fr/docs.yaml` owes nothing, and `fr docs check` says so and exits 0. A shallow
or one-branch clone may lack `origin/fr-config`. There the check cannot tell whether the file is
missing, so it exits 2.

<!-- site:illustration up-paperwork -->

## Adopt it in your repo

The pages are files of the product branch under every placement. Where `.fr/docs.yaml` lives
depends on the repo's placement (`fr settings show` names it):

- **Quiet.** The file is `.fr/docs.yaml` on the `fr-config` branch, never on the product
  branch: under quiet fr ignores a product copy and says so. A change reaches `fr-config` by
  a pull request into that branch. Cut a branch from `origin/fr-config`, add the file below
  its `.fr/`, push it, and open a pull request whose base is `fr-config`. If the default
  branch already holds the file, `fr migrate artifacts --yes` proposes it to `fr-config` in
  such a pull request. Run it again after that pull request merges, and it removes the
  product copy.
- **Stealth.** The file is `<target-dir>/.fr/docs.yaml` on the tracking repo's
  `<branch>-config` branch. A change reaches it by a pull request into that branch.
- **`repo`.** The file is `.fr/docs.yaml` in the repo itself, committed with the pages.

Then:

1. Write `.fr/docs.yaml` with a `pages` list (next section), where your placement keeps it.
2. Give one page front matter with `covers` (the section after).
3. Commit the page on the product branch with `git add`. The check reads tracked files only.
   A new page or covered file does not exist for it until you add it. With a base it compares
   commits, so commit before you run it. Under `repo`, add
   `.fr/docs.yaml` in the same commit. Under quiet and stealth, it reaches the configuration
   branch by its own pull request (above).
4. Run `fr docs check --base origin/<default branch>`, as CI does on a pull request; fix what
   it names.
5. Add the CI job from "Where it runs", so the check runs on every pull request.

## The config

`.fr/docs.yaml` sits in the repo's configuration space. That is the `fr-config` branch under
quiet, the tracking repo's `<branch>-config` branch under stealth, and the repo itself under
`repo`. CI has only the fetched branch, and the check reads the file from there. It takes two
keys, both lists of path globs relative to the repo root:

```yaml
pages:
  - docs/explainers/*.md
  - docs/*.md
  - docs/reference/*.md
must_cover:
  - plugins/*/skills/*/SKILL.md
```

- **`pages`** selects the Markdown files that are pages. A config whose globs select no tracked
  file is a usage error (exit 2), never a clean pass: a typo would otherwise disable the gate.
- **`must_cover`** names files that some page must cover. The check lists each file that matches
  and that no page covers. So a new skill without a page fails. It is optional.

Globs are segment-aware: `*` and `?` stay inside one path segment, and `**` spans segments. So
`docs/*.md` does not reach `docs/guides/x.md`, and `packages/fr/src/fr/docs/**` reaches
everything below that directory.

## The front matter

A page opens with a YAML block. The check reads two keys; the rest is for the site build:

```yaml
---
title: "fr-isolation: the sandbox an agent can't walk out of"
tldr: |
  One or two sentences. The index page shows the first.
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-isolation/SKILL.md
  - packages/fr/src/fr/isolation/**
---
```

- **`covers`** is a list of globs that name the skill and the code the page describes. Choose them as
  a reader would: if a change here could make the page wrong, it belongs. A glob that matches no
  tracked file fails the check (a `dead-glob`), which is how a renamed directory gets noticed.
- **`reviewed`** is optional: an ISO date and a one-line note, the page's own stamp. A page
  that has it is read as before, but a stamp file (below) is the stamp that never conflicts.

A page with no front matter, unreadable YAML, no `covers`, or a `reviewed` line that is not
`<ISO date> <note>` is a `bad-page` finding.

## What the check reports

```bash
fr docs check                              # against the remote's default branch
fr docs check --base origin/main           # against a ref you name: one pull request's diff
fr docs status [--json]                    # every page, what it covers, its latest stamp
```

`fr docs status` prints each page's latest stamp by date. It reads the stamp files and the page's
own line. A page with neither shows `(none)` (JSON `null`). On one date the later file name wins,
and a file wins over the line.

Exit 0 is clean, 1 is findings, 2 is a usage or environment error. It never writes. The findings:

| Finding | Meaning |
|---|---|
| `stale` | a covered path changed in the diff, and the page was neither edited nor given a new stamp |
| `dead-glob` | a `covers` glob matches no tracked file |
| `bad-page` | the front matter is missing or unusable |
| `bad-stamp` | a stamp file is unreadable or breaks its shape; or, with `--base`, a new stamp names a path that is no page |
| `mixed-stamps` | with `--base`, the change deletes or renames a stamp file that was at the merge base and also adds one (see the stamp section) |
| `uncovered` | a `must_cover` file that no page covers |
| `placement` | in a quiet or stealth repo, a page gives the `repo` layout without saying which placement it means (next section) |

A YAML file where only action pins moved does not make a page stale. A pin is a line
`uses: <action>@<full commit SHA>`, and its comment can change only in a version. The action must
be the same before and after, and nothing else in the file can change. So a Dependabot pull
request that bumps pins needs no stamp. Two changes still count: from a tag to a SHA, or back, and
a new SHA for a workflow that this one calls (`uses: <repo>/<path>.yml@<SHA>`).

The diff is from the merge base to HEAD. With no `--base`, the base is the remote's default
branch. fr reads it locally, without a network call. It reads `origin/HEAD`. In CI, if there
is none, it reads the default branch that the CI names for this checkout, when that branch
exists as `origin/<name>`. Else it reads the first of `origin/main`, `master`, `trunk` or
`develop` that exists. Sometimes there is no diff to
judge: with no `--base` on the default branch itself, or when HEAD is the merge base. Then
only the structural checks (`bad-page`, `bad-stamp`, `dead-glob`, `uncovered`, and
`placement`) run.

## Placement advice in a quiet or stealth repo

Under quiet and stealth, fr's artifacts are not where the `repo` layout puts them. They are on
the `fr` branch or in the tracking repo, and the configuration is on the configuration branch.
A page that gives the `repo` layout as the only truth misleads a reader of such a repo. So under
those two placements `fr docs check` reads the text of every page. It does so in both modes,
against a base and structure only. It reports a `placement` finding (exit 1) for:

- a path below `docs/fr/`, `docs/superpowers/` or `docs/acceptance/` in a unit that does not
  say which placement it means. A unit is a paragraph, one list item with its continuation
  lines, one table row, or a block quote. The root is followed by `/` or ends the path, so
  `docs/fr-writer-trust.md`, `docs/acceptance.md` and `mydocs/fr/x` are other paths;
- a list, paragraph or fenced block that tells the reader to `git add` or commit a `.fr/`
  file. It is reported when neither the block nor a heading above it says which configuration
  space holds the file.

A unit is qualified when it, the paragraph that introduces its list or table, or a heading
above it names one of these:

- a placement: `repo` in backticks or as "repo placement", quiet or stealth;
- the word placement, the configuration space or the configuration branch;
- `fr-config`, `fr settings paths`, or a variable that command prints (`FR_PLANS_DIR`,
  `FR_RUNS_DIR`, ...).

A fenced block is qualified by the unit that introduces it. A comment line in it (`#`, `//`
or `<!-- -->`) that carries a qualifier also qualifies it. A command line in it, such as
`fr settings init --quiet`, never does. Front matter and HTML comments outside fences are not
read. A root under which the product tracks files is the repo's own content (a French-language
`docs/fr/`, say), so it is not reported. Under `repo` the check reports no `placement`
finding: that layout is the truth there.

Each finding names the page and line, the path, and the two fixes:

- say which placement the path belongs to, in that unit or a heading above it ("Under the
  `repo` placement, plans live in ..."); or
- name where it lives under this repo's placement. `fr settings paths` prints the directories
  (`--shell` for the variables).

There is no allowlist, baseline or per-line exemption. An unreadable placement is an
environment error (exit 2), never a pass.

**After an upgrade.** An existing quiet or stealth repo may have pages that give `repo`-layout
advice unqualified. Once it runs an fr with this finding, `fr docs check` fails on any pull
request, in CI and in `deliver`. It fails until those pages are qualified. Run `fr docs check`
once after upgrading and fix what it names.

## The stamp: when the page is still true

Say you refactor a module a page covers and nothing the page says has changed. Do not invent an edit.
Add a stamp file of your own to the pull request, `.docs-reviews/feat-split-module.yaml`:

```yaml
reviewed: 2026-11-12
pages:
  docs/explainers/fr-isolation.md: "module split into two files (#1234); the page still holds"
```

- The file sits in `.docs-reviews/` at the root of the product repo, under every placement. It
  speaks about a product page, and the reviewer must see it in the pull request's diff.
- Name it for your branch: `feat/split-module` gives `feat-split-module.yaml`. Use a name that
  `.docs-reviews/` does not hold yet. If the file exists, add a suffix: `feat-split-module-2.yaml`.
- Commit the file, then run the check. With a base the check reads the commit at `HEAD`. So a
  stamp that is only staged does not count yet. `fr docs status` already shows it.
- It has exactly two keys. `reviewed` is an ISO date. `pages` maps each page's repo-relative path
  to a one-line note. One file can stamp several pages.
- Name the change in the note, and put the note in double quotes, as above. Without quotes YAML
  drops everything after ` #`, and refuses a `: `. The check refuses both, so no part of a note
  is lost.

**Why a file of its own.** A page's own `reviewed:` line is one line that every pull request
writes. So two open pull requests that touch what one page covers conflict on it, and resolving
the conflict voids both approvals. Two pull requests that add two different files never conflict.

**What counts.** Only a stamp this pull request adds counts. It is in a file that is not at the
merge base, and no stamp file there held the same page, date and note. So:

- an old stamp never counts, whether it is untouched, its file is renamed or copied, or only its
  YAML quoting changed;
- a stamp written into a file that was already there does not count, since two pull requests
  that edit one old file would conflict again;
- the same note for the same page on the same day as a merged stamp does not count. A note that
  names its change does not repeat.

The `stale` finding says which of these applies and names the file. When this pull request wrote
no stamp for the page, it names the page's latest old one.
Any edit of the page file still counts, its own `reviewed:` line included.

**Old stamps.** A merged stamp is inert: it never satisfies a later change. Nothing deletes old
stamp files for you, and `fr docs` writes nothing. To clear them, delete old files in a pull
request of their own. A pull request that both deletes or renames a stamp file that was at the
merge base and adds one fails with `mixed-stamps`. Git reads the pair as a rename, so two such
pull requests can conflict. The finding judges one pull request: `fr docs check --base <ref>` and
`deliver`. Without `--base` it is not reported. That is how the check runs on a merge queue's
combination, where one pull request may delete files and another add one.

**A revert.** A revert of a merged pull request deletes that one's stamp file. If the revert
needs a stamp, it is a mix. Restore the deleted file
(`git checkout <merged commit> -- .docs-reviews/<name>.yaml`) and add a stamp of the revert's
own, or edit the page.

The note is the part that matters. The next person reads it to know that someone checked. A stamp
written by someone who did not read the page is the one way to defeat this gate, and no tool can
stop it.

**After an upgrade.** Before this change every page needed its `reviewed:` line. Now it is
optional, so a repo that uses it migrates nothing. The check reads it as before, `fr docs status`
shows it, and a change to it is a page edit. To move to stamp files, first upgrade the fr that CI and
every author run. An older fr does not know stamp files, and it reports a page without the line
as `bad-page`. Then delete the line from every page in one pull request. That edits every page,
so the check passes. From then on, stamp in `.docs-reviews/`.

<!-- site:illustration night-scan -->

## Where it runs

- **fr-goal's `deliver`** derives a `docs` witness itself (it is never passed). It does not
  finish while `fr docs check` fails, and it prints the check's own output.
- **fr-debugging** runs it before it opens the fix PR.
- **A shipped rule**, `docs-currency`, states the obligation for every harness.
- **CI is the gate no flow can skip.** In a GitHub Actions job:

        docs-check:
          runs-on: ubuntu-latest
          steps:
            - uses: actions/checkout@v4
              with:
                fetch-depth: 0          # the diff needs the merge base
            # install fr however your repo does, then:
            - name: Pages covering a changed path edited or stamped
              if: github.event_name == 'pull_request'
              run: fr docs check --base "origin/${{ github.base_ref }}"
            - name: Pages are well formed and cover what they claim
              if: github.event_name != 'pull_request'
              run: fr docs check

  Fetch the checkout's full history (`fetch-depth: 0`). A shallow clone cannot compute the merge
  base, and the check then says so; it does not pass. In a quiet repo the checkout must also hold
  `origin/fr-config`. `actions/checkout` brings it with `fetch-depth: 0`. A `git clone` of one
  branch does not have it, and the check then stops with exit 2, because it cannot tell. A job
  that runs `git init` and fetches one branch with its full history does not have it either.
  There the check finds no config and passes. In both cases, run
  `git fetch origin fr-config:refs/remotes/origin/fr-config` first. Add the job to any aggregate check that your
  repo needs.

`fr docs` never writes and runs even when the repo's artifacts are stale, so it works as the very
first step of a job.

## How this repo builds its site

The pages you read are Markdown sources only. No rendered HTML is committed. A push to the
default branch can touch a page, the build scripts, the renderer pin or the acceptance code. On
each such push, `.github/workflows/pages.yml` runs `scripts/build-site.py`. A change to
`.fr/docs.yaml` deploys nothing by itself, because the file is on `fr-config` and not on the
default branch. The site picks it up at the next such push, at the workflow's daily run, or when
you start the workflow by hand. The script:

1. reads `.fr/docs.yaml` from `origin/fr-config`, since this repo is quiet. The script shares
   no code with `fr`, so the deploy needs no `fr` to build pages;
2. renders each page with the `blog-craft` renderer, in the broadsheet style with embedded fonts.
   The build uses the renderer at the one commit named in `.github/blog-craft.ref`.
   The front page is the one exception: `docs/explainers/index.md` carries `layout: landing`.
   The front page uses the same Fraunces and Newsreader fonts, served locally rather than
   embedded. Its dark palette follows the articles, with a light version for readers who prefer it.
   Acts, a card grid and a terminal of `hero.terminal` lines are kinds of that source.
   The explainers-currency rule gives the rules to write it;
3. writes each page to its route: `docs/explainers/x.md` at the site root, `docs/x.md` under
   `guides/`, `docs/reference/x.md` under `reference/`;
4. rewrites relative links. A link to another page's source becomes that page's route.
   A link to any other tracked file becomes a GitHub link at the built commit.
   A link to a path that git does not track **fails the build**.
   A path into `acceptance/` or `media/` is a route of the site itself, and stays as written;
5. fills a `<!-- site:pages -->` marker that stands alone on its line with a list of every page,
   grouped by section. The marker inside running text, inline code or a fenced block is left as written.
   Each entry comes from the page's `title` and the first sentence of its `tldr`.
   On the front page, these are the Explainers, Guides and Reference lists that the top bar links to;
6. places each figure (below), then gives every page the same top bar.
   The bar has a link home, links to the three lists and a link to GitHub.
   The build does not write a page that it cannot put the bar on;
7. puts the video files and their captions into the site's `media/` (see "Video" below).
   Only then does it write the first page.

CI runs the same build on every pull request (the `site-build` job). So a page that does not
render, or that links to nothing, fails before merge.

### Article navigation and illustrations

On wide screens, the left sidebar lists the pages in the current section: Explainers,
Guides or Reference. The order matches the front page. Each link uses the part of the
title before the first colon. In a narrow window, use the section link in the top bar.

Only explainers and guides have margin pictures. To add one, put a marker before a
`##` or `###` title.
Leave a blank line between them. For example:

```markdown
<!-- site:illustration badge-gate -->

## Why can't a faked marker get past the gate?
```

The picture stays in view until the next picture, a wide diagram or the end of the
article. Readers who prefer reduced motion see it beside the heading instead.
As the window narrows, the picture shrinks and fades. Below 1060 px it disappears,
so never rely on it to explain a step.

Put two sizes in `scripts/site/illustrations/`: `badge-gate.webp` (540 × 720) and
`badge-gate@2x.webp` (1086 × 1448) for high-density screens. The first picture on a
page also needs `badge-gate-small.webp` (168 × 224) for the front page list. The front page
uses a separate panorama, `factory-line.webp`. The build fails if it cannot find a file.

On a phone, swipe a wide table sideways to read the other columns.
The rest of the page stays in place.

### Figures

A diagram is an SVG file in `scripts/site/figures/`. A line of its own in a page's Markdown,
`<!-- site:figure <name> -->`, places it. This also works in the front page's sections.
`<name>` is `[a-z0-9-]+`, and the build leaves a marker inside a fenced block alone.

The build inlines the file as a `<figure class="site-figure">` before the renderer runs. It
fails the page if the renderer changes the SVG, or if the file is not there. Each file:

- carries `role="img"` and a non-empty `<title>` as its first child;
- runs no script, and refers to nothing outside the page;
- takes every colour from a class in `scripts/site/figures.css`, never a literal colour.

The classes are `fig-ink`, `fig-muted`, `fig-line`, `fig-panel`, `fig-panel-fill`, `fig-accent`,
`fig-accent-line`, `fig-you`, `fig-you-line`, `fig-ok`, `fig-ok-line`, `fig-flow`, `fig-text`,
`fig-small` and `fig-big`. Every `id` starts with the file's name and two hyphens
(`gate-ledger--arrow`).

The text of a figure can fall below about 11 px on a phone. Such a figure has a second file,
`<name>.narrow.svg`, whose ids start with `<name>-narrow--`. The stylesheet shows the narrow file
up to 860 px wide, or up to 1079 px inside an article page. Only a page with a figure gets
`figures.css`.

### Video

Git does not hold a video or its poster. They are assets of one GitHub release, `site-media`,
and the build copies them into the site's `media/` directory. A page plays that copy, because
GitHub serves a release asset as a download and not as a video. The release is a prerelease, so
GitHub never gives it as the latest release of the product.

A published Pages site can have a size of 1 GB at most. So the build stops when the media files
total more than 700 MB. That leaves space for the pages.

The manifest, `scripts/site/media.sha256`, names each file and its hash, one
`<sha256>  <name>` line for each file. A name holds only letters, digits, `.`, `_` and `-`, and does
not start with a dot. Captions are text, so git holds them, as `scripts/site/captions/<name>.vtt`.
They are not in the manifest.

A film of our own has its sources in `scripts/site/videos/<film>/`: the script, the scenes and the
timings. `scripts/site/videos/make.py` makes the video, the poster and the captions from them. The
`README.md` beside it gives the steps and the inputs.

To add a video:

1. Upload the video and its poster. This needs `gh`, logged in with write access:

        uv run --no-project python scripts/site_media.py publish 01-fr-goal.mp4 01-fr-goal.jpg

   The command makes the release if it is not there. It gives each asset a name that starts with its
   hash. It never replaces or deletes an asset, so an older commit still builds with its own video.
2. Put the lines that the command prints into the manifest. For a new cut, replace the old lines.
3. Commit the captions in `scripts/site/captions/`.
4. Put the player in the page. If the page has a margin picture near it, put the player above the
   `<!-- site:illustration ... -->` marker. The marker must stay directly above its heading. A
   player below that heading becomes part of the section with the picture.

```html
<figure class="explainer-video">
<video controls preload="none" playsinline poster="./media/01-fr-goal.jpg">
<source src="./media/01-fr-goal.mp4" type="video/mp4">
<track kind="captions" src="./media/01-fr-goal.vtt" srclang="en" label="English">
</video>
<figcaption>What the video shows, and how long it is.</figcaption>
</figure>
```

Leave no blank line inside the figure. With `preload="none"`, the browser gets the video only
when the reader starts it. From a guide or a reference page the path is `../media/<name>`.

Upload the files before you push the manifest, because CI downloads them. An upload stays in the
release, so look at the page first. In the directory of the files, `shasum -a 256 <file>...` prints
the manifest lines and uploads nothing. Then give the build that directory:
`--media-from <directory>`. The build checks the hashes there too, and gets each file that is not in
the directory from the release. It keeps a file that is already in the output with the correct hash,
so a second preview downloads nothing.

The build fails, and writes no page, when:

- the manifest has a line that is not correct, or names a file two times;
- a file is not in the release or the directory, or its hash is not the one in the manifest;
- the files total more than 700 MB;
- a page gives a media name that is not in the manifest or the captions directory. This applies to
  `src`, `poster` and links, but not to code samples;
- a media path does not lead to the site's `media/` from the page's own route;
- a player takes a file from any other place, such as an absolute URL or the release itself;
- `--media-from` names the output's own `media/` directory.

### Write a page that builds

- Use inline Markdown links. A relative image, a reference-style link definition and a raw HTML
  `href`, `src` or `poster` fail the build. Absolute URLs are fine, except in a player, which takes
  only `media/<name>`. The site routes are fine too:
  `./acceptance/` and `./media/<name>` (`../` from a guide or a reference page).
- Fence all code at the top level, and name the language. Inside a list item the renderer does
  not read a fence: it shows the code as plain text. Write it there as a code block indented 8
  spaces, with a blank line before and after. The build refuses a fence that does not render as
  a code block, and names the page and line. Link to sibling pages with relative `.md` paths.
- The build drops a `# H1` that opens the body of an article page, because the renderer prints the title
  itself. Keep it in the source, so that the file reads well on GitHub.
- To preview, build into a directory outside the repo:

        uv run --isolated --no-project --with markdown --with pyyaml python \
          scripts/build-site.py /tmp/site --blog-craft /path/to/blog-craft-checkout

  `--isolated` matters: without it a pygments install elsewhere on the machine changes how code
  blocks render. Add `--media-from <directory>` to use video files that are not published yet.

## Limits

- The check proves that someone edited the page or stamped it as still true, not that it is
  *right*. It puts the edit or the stamp in the diff. A human must still judge the prose.
- Coverage is only as good as the `covers` globs. A page that covers too little goes stale quietly;
  one that covers too much trains people to stamp a page that they did not read.
- Cover the code and the schema a page describes, never a data file that changes in routine work
  (a registry, a ledger, a lockfile). Such a file makes the page stale in every pull request that
  touches it, whatever the page says.
- When you rename or move a covered file, every page that covered it gets a `stale` finding. If the
  glob named the old path, the page also gets a `dead-glob`. That is the point.

## Where to go next

- [The front page](explainers/index.md) shows a finished front-page source; [why fr](explainers/why-fr.md) is the long essay it links to.
- [fr-isolation](explainers/fr-isolation.md) is a good example of a page with a long `covers` list.
- [fr-debugging](explainers/fr-debugging.md) shows where the check runs before a fix is delivered.
