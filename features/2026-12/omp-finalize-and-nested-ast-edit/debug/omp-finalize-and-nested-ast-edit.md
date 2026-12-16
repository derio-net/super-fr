<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-finalize-and-nested-ast-edit--omp-finalize-and-nested-ast-edit

<!-- fr:journal kind=repro scope=debug id=92f8961576b6 created=2026-12-16T07:42:36+00:00 -->
### 92f8961576b6 · repro · omp session jams after a staged ast_edit preview; nested ast_edit with any shell syntax is blocked

From #2041's client-live walk (omp 19.6.1). (1) A nested `ast_edit @<abs>/req.json` in bash staged a preview. omp then accepts only a next bash command that is exactly `resolve "<reason>"` or `reject "<reason>"`. The extension's tool_call handler rewrote it to `export FR_HARNESS_FR='<identity>' FR_HARNESS=omp; reject "discard walk measurement"`. omp refused it four times ('does not finalize the pending ast_edit preview ... with nothing before it') and aborted its retry loop. (2) A nested ast_edit whose parent bash command holds options, quotes, $, `time` or a pipe is blocked as 'unresolvable patch target' even when every path is absolute; only bare `ast_edit @/abs/req.json` passes.
