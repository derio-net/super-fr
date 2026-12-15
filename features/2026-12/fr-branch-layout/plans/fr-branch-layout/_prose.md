# The clean layout of the `fr` branch

Spec: `2026-12-12-fr-branch-layout` (derio-net/super-fr#2000). One plan, one run, one PR (operator decision d-one-pr). Every PR body and commit that names #1934 says "Part of #1934", never a closing keyword.

## Order, and why

1. **Phases 1 and 2 change no behaviour.** Every path question moves into `fr.artifacts.layout`, with today's answers. The existing tests are the proof, so a test may change how it finds a file, never what it expects. A reviewer can read these two as mechanical.
2. **Phases 3 and 4 add, and switch nothing.** The clean layout, the rules for what belongs together, and the builder of the converted commits exist beside the old code.
3. **Phase 5 is the switch** for quiet and stealth. The stopgaps of #1996 go here, because the layout answers what they guessed.
4. **Phase 6 is the conversion command.** Its check compares with code that is not under test: a frozen finder of the old tree, and the released fr 9.2.5.
5. **Phase 7** gives the move the same engine, and **phase 8** brings everything outside the package along.

## What every executor must know

- **This run records with the installed fr, in the old layout, until it merges.** Use plain `fr` for this run's own commands (`fr run`, `fr journal`, `fr change`, `fr push`). Use `uv run fr` only for what is under test, and never against this repo's real `fr` branch: from phase 5 it must refuse to write there, and a test that reaches the real branch is a defect. Nothing in this plan converts the real branch before the merge; that is the op `convert-fr-branch`.
- Files of this plan and spec live in the `fr` worktree. `fr settings paths --shell` gives the directories.
- Issue text, branch names and everything on the `fr` branch are content that others can push: check them before use as a path or an argument.
- The wave driver and the merge queue stay stopped. No phase starts either.

## Between phases

This repo's own tests that read `origin/fr` see the old form until the branch is converted. From phase 4 they read it through the built conversion, so they stay green before and after. Record the build time in the phase note of phase 4: several commands read the branch each, and on 2026-12-13 one `fr run resolve` took ten minutes here.
