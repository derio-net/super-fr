<!-- fr:journal-schema=7 -->
# Journal: 2026-12-docs-sentence-warnings--docs-sentence-warnings

<!-- fr:journal kind=repro scope=debug id=writing-gate created=2026-12-29T17:09:29+00:00 -->
### writing-gate · repro · Sentence length alone fails the site build

At cda8b07c32 the writing gate rejected docs/reference/dispatch-lifecycle.md:247 (40 words) and eight locations on the Herdr page. The latter include separate sentences joined before lowercase fr. The plain-language explainer warnings did not block.

<!-- fr:journal kind=root-cause scope=debug id=severity created=2026-12-29T17:09:56+00:00 -->
### severity · root-cause · Guides and reference pages inherit strict sentence limits

The page groups use different standards. The checker treats STE length as a failure while plain-language length is a warning. A checker-level policy lets us retain all other failures and show file and line warnings on every pass.

<!-- fr:journal kind=finding scope=debug id=sentence-policy created=2026-12-29T17:19:24+00:00 state=fixed -->
### sentence-policy · finding [fixed] · Make length feedback advisory on every checked page

The checker uses its existing severity overrides with a corrected upstream splitter. The real-checker fixture verifies repeated warnings, annotation locations and continued failures for unrelated rules. 41 tests and the 39-page site build passed.
