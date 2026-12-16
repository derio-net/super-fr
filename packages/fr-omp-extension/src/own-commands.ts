// omp's own in-bash commands that run no program, and that omp needs to receive exactly as the
// model wrote them (#2041's client-live walk; measured in omp 19.7.0's bundle):
//
//   resolve <reason>   apply the staged preview (tools/resolve.ts)
//   reject <reason>    discard it
//   propose <slug>     submit the plan for approval (plan mode)
//
// While a preview is pending, omp's session answers each turn with a soft tool-choice directive
// whose `satisfies` test is "the bash call's invoked command is `resolve` or `reject`". A line the
// extension has pinned (`export FR_HARNESS_FR=…; reject …`) is two commands, so it never
// satisfies; omp refuses it, retries, and gives up, and the session cannot recover. None of
// these commands starts `fr`, so the pin has nothing to protect in them.
//
// The recognizer is an ALLOWLIST of one shape: the command is, whole, one of those names
// followed by words that cannot start another command or expand into one: plain words, single-
// quoted strings, and double-quoted strings with no `$`, backtick or backslash. No `;`, `&`,
// `|`, redirection, parenthesis, brace, glob, `#`, `~`, `!` or newline. Any other line keeps
// its pin, so a line that runs anything else is pinned as before.

/** One word: plain characters and quoted strings, joined. */
const WORD = String.raw`(?:'[^'\n]*'|"[^"\\$\x60\n]*"|[^\s'"\\$\x60;&|<>(){}\[\]*?#~!])+`;

const OWN_COMMAND = new RegExp(String.raw`^[ \t]*(?:resolve|reject|propose)(?:[ \t]+${WORD})*[ \t]*$`);

/** Whether `command` is, whole, one of omp's own resolve / reject / propose commands. */
export function isOmpOwnCommand(command: string): boolean {
  return OWN_COMMAND.test(command);
}
