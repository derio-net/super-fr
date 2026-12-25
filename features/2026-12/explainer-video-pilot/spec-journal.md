<!-- fr:journal-schema=6 -->
# Journal: 2026-12-explainer-video-pilot

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T19:50:59+00:00 input=true -->
### operator-brief · discovery · The operator's brief, verbatim

First message: "I want to create explainer videos for my explainer pages. They should be
embedded in github-pages but can they? If we have a lot of those, won't they exceed the
size limit for the pages? What are these limits?"

Second message, after the limits and a recommendation to keep the files as release
assets copied in at deploy: "Yes, let's pilot it with 01-fr-goal using the release
assets approach. How will the video itself be made?"

<!-- fr:journal kind=decision scope=spec id=d-telling created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-telling · decision · The film tells "While you were away"

Chosen by the operator from five tellings. You answer one question round and leave; the film follows the work until you return to a pull request.

<!-- fr:journal kind=decision scope=spec id=d-voice created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-voice · decision · The voice is Kokoro, on the author's machine

Chosen by the operator over HeyGen, their own recording and no voice. It is free, needs no account and can be repeated for later pages.

<!-- fr:journal kind=decision scope=spec id=d-length created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-length · decision · About 90 seconds

Chosen by the operator. It covers the promise, the loop and where the reader steps in.

<!-- fr:journal kind=decision scope=spec id=d-storyboard created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-storyboard · decision · The operator reviews the script and scene sketches before animation

Chosen by the operator, since later videos will copy the pilot.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-verification · decision · Local proof before merge, one live check after

Chosen by the operator. The site deploys only from main, so the published page is checked once after the merge.

<!-- fr:journal kind=decision scope=spec id=d-open-notes created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-open-notes · decision · No further constraints on the content

Asked for anything the film must say, show or avoid, the operator answered "not now. Dazzle me :)".

<!-- fr:journal kind=discovery scope=spec id=release-assets-not-embeddable created=2026-12-25T19:50:59+00:00 -->
### release-assets-not-embeddable · discovery · A release download is served as an attachment

A ranged request for a public release MP4 answered 206 with content-type application/octet-stream and content-disposition attachment, from a signed URL that expires. The site therefore copies the asset at deploy and never links to it.

<!-- fr:journal kind=discovery scope=spec id=renderer-passes-video created=2026-12-25T19:50:59+00:00 -->
### renderer-passes-video · discovery · The renderer passes a video element through unchanged

A local build of 01-fr-goal with a video, poster and captions track kept the markup as written. The player must sit above the illustration marker, which has to precede a heading directly.
