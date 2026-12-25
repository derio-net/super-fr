# Explainer videos on the site: the 01-fr-goal pilot

Two asks, two phases.

**Phase 1** gives the site build a way to carry large files that git does not hold: a manifest of
hashes, a fetch that fails closed, and a `./media/` route that pages can name. It is complete with an
empty manifest, so it can be reviewed and tested before any film exists.

**Phase 2** makes the film from the storyboard the operator approved, publishes it as a release asset
and puts the player on the page. Its design work is in the motion; the shots, the words, the voice and
the timings of the shots are settled.

The order matters in phase 2: the page and the manifest are pushed only once the assets are in the
release, because the `site-build` job downloads them.

After the merge, one check remains for a person: the published page plays the film (`explainer-video-live`).
