# Gitea CI scaffold blockers — plan

One agentic phase covers both asks of the batch (#1690, #1590). Both are small and touch
the same CI surface, so one executor and one review cover them.

1. Delete the Gitea template's report build and upload steps and the Gitea upload pin
   (R1, R2). Let `--refresh-ci` recognise a no-debt Gitea file (R10).
2. Move the "is this CI?" answer to the leaf `fr.ci_env` (R9). Give
   `fr.git.remote_default_ref` the CI's own default branch: each name is bound to the
   checkout the CI made, is a plain branch name, and is used only when its
   remote-tracking ref exists (R3-R7). The acceptance check's refusal names the new
   source (R8).
3. Docs currency and the change fragment.

The post-merge Gitea walk (row `gitea-ci-walk`) is a Test Plan line, not a phase.
