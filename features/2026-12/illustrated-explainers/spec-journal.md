<!-- fr:journal-schema=6 -->
# Journal: 2026-12-illustrated-explainers

<!-- fr:journal kind=discovery scope=spec id=approved-preview created=2026-12-18T12:28:49+00:00 input=true -->
### approved-preview · discovery · Approved illustrated documentation preview

I'd like to integrate some images that I created for a presentation into the explainers page. I think the color scheme & fonts are suitable but I'm open to improvements if it helps integrate the images better. I also think that the landing page (https://derio-net.github.io/super-fr/) should harmonise itself with the rest of the pages, but I'm unsure how it should be done, as I think it was written by another skill than that for the explainers. The images are under ~/Docs/projects/images-super-fr

I agree for the references, but not the guides. If we have images that are appropriate, we might as well use them. Also, we could have the navigation sidebar on the guides and reference pages, too, I find it really useful

I like it. Let's take this to a PR.

<!-- fr:journal kind=decision scope=spec id=approved-layout created=2026-12-18T12:28:49+00:00 decided_by=operator -->
### approved-layout · decision · Use the operator-approved scrolling companion and left sidebar

Decorative right portraits for explainers and guides, unillustrated references, left navigation for all three. Smooth resizing and independently scrollable mobile tables. Preserve authoring and publication automation.

<!-- fr:journal kind=decision scope=spec id=site-verification created=2026-12-18T12:28:49+00:00 decided_by=operator -->
### site-verification · decision · Verify the generated site before merge

The operator selected CI and a fresh pre-merge browser pass, without a post-merge hold.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-18T12:34:13+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The verification contract misses responsive loading and accessibility requirements

check: consistency
target: spec
evidence: spec.md:12-15,19,31-36; acceptance.yaml:24-30,42-46; scripts/site/article.css:5-8,56-65
The pre-merge verification does not specify checking portrait requests on a fresh narrow load, reduced-motion behavior, keyboard table scrolling or standalone rendering. Screenshots alone cannot establish those properties.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-18T12:34:13+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The phase does not establish a failing regression before completing the preview

check: plan
target: plan
evidence: plans/site/01.yaml:25-33; tests/unit/test_build_site.py:760,839-883; scripts/build-site.py:1519-1531,1552-1571
S1 asks to exercise cases already covered by the preview's tests without identifying a failing assertion or running it before S2.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-18T12:34:13+00:00 -->
### spec-review · review · Independent spec and plan review: two findings

SiteContract checked R1–R6, the operator decision and developer gate, linked rows, plan structure, route and asset handling, stylesheet breakpoints, article markers, CI and Pages renderer pins, author rules and tests. The browser verification contract and initial regression case needed clarification (s1 and s2).

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-18T12:34:13+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The verification contract misses responsive loading and accessibility requirements

The spec now requires direct narrow request, keyboard, reduced-motion and standalone rendering checks before merge.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-18T12:34:13+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The phase does not establish a failing regression before completing the preview

The first step now identifies the mixed-section navigation regression, its pre-preview failure, and the second step its expected pass.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-18T12:34:32+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  illustrated-site-navigation: none
  illustrated-site-reading: none
row_kinds:
  illustrated-site-navigation: none
  illustrated-site-reading: none
run_gate: developer
run_kind: candidate
```
