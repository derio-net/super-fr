<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-finalize-and-nested-ast-edit--omp-finalize-and-nested-ast-edit

<!-- fr:journal kind=repro scope=debug id=92f8961576b6 created=2026-12-16T07:42:36+00:00 -->
### 92f8961576b6 · repro · omp session jams after a staged ast_edit preview; nested ast_edit with any shell syntax is blocked

From #2041's client-live walk (omp 19.6.1). (1) A nested `ast_edit @<abs>/req.json` in bash staged a preview. omp then accepts only a next bash command that is exactly `resolve "<reason>"` or `reject "<reason>"`. The extension's tool_call handler rewrote it to `export FR_HARNESS_FR='<identity>' FR_HARNESS=omp; reject "discard walk measurement"`. omp refused it four times ('does not finalize the pending ast_edit preview ... with nothing before it') and aborted its retry loop. (2) A nested ast_edit whose parent bash command holds options, quotes, $, `time` or a pipe is blocked as 'unresolvable patch target' even when every path is absolute; only bare `ast_edit @/abs/req.json` passes.

<!-- fr:journal kind=root-cause scope=debug id=e20a81718489 created=2026-12-16T07:42:48+00:00 -->
### e20a81718489 · root-cause · pin prefix on omp's finalize commands; unknown parent directory blocks before any path is judged

(1) index.ts's bash branch writes pinPrefix() before EVERY command. omp 19.7.0 (tools/resolve.ts, session nextToolChoiceDirective) satisfies a pending preview only when the bash call's invoked command is `resolve` or `reject`; a pinned line is two commands, so it never satisfies, and omp's soft directive retries until it gives up. omp's other in-bash command that runs no program is `propose <slug>` (plan mode). (2) writeGate returns UNREADABLE_WRITE when `base === undefined` (index.ts:221), and base is undefined whenever scope.ts's changesDir() refuses the parent's shape (any quote, $, option, pipe, or a first word outside PLACED_PROGRAMS such as `time`). An absolute path does not depend on the parent's directory, so it can be judged; only relative targets need a base.

<!-- fr:journal kind=finding scope=debug id=omp-finalize-unpinned created=2026-12-16T07:52:33+00:00 state=fixed -->
### omp-finalize-unpinned · finding [fixed] · omp's own resolve/reject/propose go unpinned; a nested ast_edit's absolute targets are judged without a placed parent

Source: packages/fr-omp-extension/src/own-commands.ts (new: isOmpOwnCommand, an allowlist of one shape: the whole command is resolve|reject|propose followed by plain or quoted words, no operator, expansion or newline); index.ts's bash branch returns such a command unchanged (pin taken off if present) after the shell and push gates judged it; writeGate judges absolute targets when base is undefined and blocks any relative or ~/ one (UNREADABLE_WRITE); paths.ts lists resolve/reject/propose in NOT_WRITERS so their reason text is never a target. Failing tests first: test/shell.test.ts 'omp's own finalize and plan commands are never pinned' (the walk's line `reject "discard walk measurement"` and its pinned form), test/gate.test.ts 'a nested call whose parent cannot be placed: absolute targets are judged (#2041)' (the walk's parent lines: --ops/--paths with quotes and $, time, a quoted @path piped to cat, @$TMPDIR) and 'omp's finalize and plan tools are not writers'. 17 red before, 256/256 green after; bundle rebuilt (build-ts.sh omp --check clean).

<!-- fr:journal kind=decision scope=debug id=omp-finalize-shell-gate-kept created=2026-12-16T07:53:00+00:00 -->
### omp-finalize-shell-gate-kept · decision · The shell gate still judges omp's resolve/reject/propose; only the pin is skipped

The fix removes the pin from a command that is, whole, omp's own resolve, reject or
propose, and stops reading their reason text as a write target. It does NOT exempt them
from the shell gate: in an fr-enabled base clone with an armed pipeline, `reject "x"` is
still refused like any base-repo command (pinned by shell.test.ts 'the shell gate still
judges a finalize command'). A preview staged by a top-level ast_edit of workspace files
from a base-clone session, or before the pipeline armed, could therefore still leave that
session unable to finalize. Exempting them would let a PATH program named `resolve` run in
the base clone when omp's tool commands are inactive (omp then routes finalize through its
own `reject` tool, not bash), so the narrower change was taken and the choice is left to
the independent adversarial review (t8) of this guard change.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T07:57:04+00:00 -->
### review-1 · review · Independent code review of the omp finalize and nested ast_edit fix: no findings

One reviewer (read-only, separate context) read own-commands.ts, the bash branch and
writeGate in index.ts, paths.ts, both test files, docs/omp.md and parity.yaml. It returned
`none`. It found the allowlist regex deterministic: it accepts no line that bash would read
as another command, and Unicode spaces, CR and NUL fail the match. Skipping shells.remember
for finalize commands breaks nothing. The "/" placeholder base cannot change an absolute
target, and `~/` is blocked. The NOT_WRITERS addition is sound, because resolve applies only
what was judged at staging. It agreed with keeping the shell gate on finalize commands. It
listed test gaps (CR/CRLF, NBSP, tab, `!`, `~`, `#`, a pinned non-finalize line, an absolute
`..` or symlink into the base clone). All are now pinned in be36395d2, and the 265 omp tests
pass.
