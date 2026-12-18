---
fr_schema: 4
---
# Illustrated documentation and section navigation

## Requirements

| ID | Requirement |
| --- | --- |
| R1 | Give the landing page the articles' typography and colours, a panorama and linked thumbnails for illustrated articles. Keep the existing navigation and terminal. |
| R2 | Pair the operator's presentation art with all 15 explainers and 12 guides. Artwork is decorative, never required for comprehension. Leave the eight references unillustrated. |
| R3 | Keep the 720px desktop reading measure. Hold the portrait in the right margin after the introduction, hand off at the next picture and clear wide diagrams. Use sharp, locally served standard and high-density WebPs. Respect reduced motion. |
| R4 | Provide a sticky left list of sibling articles in each of the three sections, in directory order with the current page marked. No outline above the art. |
| R5 | On resize, shrink and fade the companion without jumping the text column. Below 1060px hide both rails, avoid portrait downloads and retain the section links on top. Wide tables scroll independently on small screens. |
| R6 | Preserve the Markdown authoring and pinned blog-craft build and Pages workflows. A clean checkout needs no source deck, image tool or third-party font service. Keep standalone rendering and code examples intact. |

## Design

Package the already approved local preview. The site builder reads optional illustration comments before section headings after Markdown rendering. It groups sections for CSS sticky positioning, uses relative URLs from each route, checks asset availability and copies only requested variants. The landing directory and section navigation share page groups. Keep semantic data tables in keyboard-scrollable containers. Use the existing article theme and pinned font files. Keep wide diagrams readable outside the text column without covering the sidebar. Only optimized derivatives belong in the site; no generated HTML, local comparisons, or private presentation files. Document this convention and regenerate the repo instruction mirror.

## Design shape

```text
Markdown + pinned blog-craft + local WebPs
  scripts/build-site.py
    landing: panorama, directory thumbnails and local fonts
    articles: section links | prose and scrollable tables | optional portrait
    narrow screens: top links and prose only
```

## Verification

- illustrated-site-reading: none — CI site build and builder tests plus pre-merge browser screenshots of the generated site, not a CLI installation.
- illustrated-site-navigation: none — exercise the directory, sibling links and mobile table in the browser before merge, with CI builder tests.

gate: developer

Before merge, load a guide at phone width with a fresh browser context and confirm no portrait request. Move a wide table with the keyboard while the document remains horizontally stationary. Emulate reduced motion and verify that the portrait is static. Render an illustrated Markdown page directly with the pinned standalone renderer and check that its heading and article content survive without site assets. Verify these separately from the screenshots.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-illustrated-explainers--site | `derio-net/super-fr` | `2026-12-illustrated-explainers--site` | — |
