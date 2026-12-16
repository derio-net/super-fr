<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-finalize-and-nested-ast-edit--omp-finalize-and-nested-ast-edit

<!-- fr:journal kind=repro scope=debug id=92f8961576b6 created=2026-12-16T07:42:36+00:00 -->
### 92f8961576b6 · repro · omp session jams after a staged ast_edit preview; nested ast_edit with any shell syntax is blocked

From #2041's client-live walk (omp 19.6.1). (1) A nested `ast_edit @<abs>/req.json` in bash staged a preview. omp then accepts only a next bash command that is exactly `resolve "<reason>"` or `reject "<reason>"`. The extension's tool_call handler rewrote it to `export FR_HARNESS_FR='<identity>' FR_HARNESS=omp; reject "discard walk measurement"`. omp refused it four times ('does not finalize the pending ast_edit preview ... with nothing before it') and aborted its retry loop. (2) A nested ast_edit whose parent bash command holds options, quotes, $, `time` or a pipe is blocked as 'unresolvable patch target' even when every path is absolute; only bare `ast_edit @/abs/req.json` passes.

<!-- fr:journal kind=root-cause scope=debug id=e20a81718489 created=2026-12-16T07:42:48+00:00 -->
### e20a81718489 · root-cause · pin prefix on omp's finalize commands; unknown parent directory blocks before any path is judged

(1) index.ts's bash branch writes pinPrefix() before EVERY command. omp 19.7.0 (tools/resolve.ts, session nextToolChoiceDirective) satisfies a pending preview only when the bash call's invoked command is `resolve` or `reject`; a pinned line is two commands, so it never satisfies, and omp's soft directive retries until it gives up. omp's other in-bash command that runs no program is `propose <slug>` (plan mode). (2) writeGate returns UNREADABLE_WRITE when `base === undefined` (index.ts:221), and base is undefined whenever scope.ts's changesDir() refuses the parent's shape (any quote, $, option, pipe, or a first word outside PLACED_PROGRAMS such as `time`). An absolute path does not depend on the parent's directory, so it can be judged; only relative targets need a base.
