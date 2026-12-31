// The fr-binary pin's decision half — super-fr#746 (spec 2026-12-15-omp-harness R4, R8).
//
// A harness shell can reach a different `fr` than the one the plugin resolves (zsh re-reads
// ~/.zshenv and may rebuild PATH), so each adapter exports the plugin's `fr --identity` into
// every shell command as FR_HARNESS_FR, and `fr` refuses at CLI entry when a PATH-reached
// `fr` disagrees (fr/binary_identity.py). This module holds what every adapter shares: the
// identity, asked once, and the fixed command prefix an adapter writes when its harness has
// no env to merge into (omp: `export FR_HARNESS_FR='<identity>' FR_HARNESS=omp; `). How the
// value reaches the shell (an env object, a rewritten command) is the adapter's.
//
// The prefix is fixed so that a reader can remove it exactly: `stripPinPrefix` takes away
// what `pinPrefix` writes and nothing else, and guard.ts's `commandFirstLine` uses it for an
// adapter that says it pins (`ShellOptions.pinPrefixed`); OpenCode does not, so its lines are
// judged whole, as the bash guard judges them.
import { runFr } from "./fr";

export const PIN_ENV_KEY = "FR_HARNESS_FR";
export const HARNESS_ENV_KEY = "FR_HARNESS";

export const DEFAULT_IDENTIFY_TIMEOUT_MS = 10_000;

/** Ask for `fr --identity`; undefined when there is no usable answer. */
export type Identify = () => Promise<string | undefined>;

/** `fr --identity` from the plugin's own PATH (never a shell), bounded. */
export function frIdentify(timeoutMs: number = DEFAULT_IDENTIFY_TIMEOUT_MS): Identify {
  return async () => {
    const answer = await runFr(["--identity"], { timeoutMs });
    return answer.code === 0 ? answer.stdout : undefined;
  };
}

/** The identity to pin, asked ONCE however often it is read: the answer's first line,
 * trimmed, or undefined for a missing `fr`, one too old to know `--identity`, an empty
 * answer or a failure. A synchronous throw from `identify` is not remembered, so the
 * next read asks again (the caller's try/catch sees it). */
export function createIdentityOnce(identify: Identify): () => Promise<string | undefined> {
  let pinned: Promise<string | undefined> | undefined;
  return () =>
    (pinned ??= identify().then(
      (raw) => (raw ?? "").split("\n")[0]?.trim() || undefined,
      () => undefined
    ));
}

/** `value` as one POSIX single-quoted word: each `'` is written `'\''`. */
export function shellQuote(value: string): string {
  return `'${value.replace(/'/g, "'\\''")}'`;
}

const HARNESS_NAME = /^[a-z][a-z0-9-]*$/;

/** The fixed prefix that pins a shell command: `export FR_HARNESS_FR='<identity>'
 * FR_HARNESS=<harness>; `, or `export FR_HARNESS=<harness>; ` when no identity is known.
 * `harness` is one of fr's harness names. */
export function pinPrefix(identity: string | undefined, harness: string): string {
  if (!HARNESS_NAME.test(harness)) throw new Error(`not a harness name: ${JSON.stringify(harness)}`);
  const pin = identity ? `${PIN_ENV_KEY}=${shellQuote(identity)} ` : "";
  return `export ${pin}${HARNESS_ENV_KEY}=${harness}; `;
}

/** What `pinPrefix` writes, anchored at the start: a quoted word is runs of non-quote
 * characters or the `'\''` escape. */
const PIN_PREFIX = new RegExp(
  `^export (?:${PIN_ENV_KEY}='(?:[^']|'\\\\'')*' )?${HARNESS_ENV_KEY}=[a-z][a-z0-9-]*; `
);

/** `command` without a leading pin prefix; any other command unchanged. */
export function stripPinPrefix(command: string): string {
  return command.replace(PIN_PREFIX, "");
}
