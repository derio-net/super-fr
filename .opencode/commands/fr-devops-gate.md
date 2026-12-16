---
description: 'Use when a delivered run''s effective gates include ops-pre or ops-post
  (its plan carries manual operations, or its spec declares `gate: ops-post`), when
  `fr pickup --run` prints a DevOps brief, or when the operator asks to run the DevOps
  stage, apply a PR''s manual operations, or release to the merge queue a PR that
  gate:ops-pre holds.'
---
Use the `fr-devops-gate` skill to handle this request.

$ARGUMENTS
