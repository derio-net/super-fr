// The fr-binary pin's decision half — super-fr#746 (spec 2026-12-15-omp-harness R4, R8).
//
// A harness shell can reach a different `fr` than the one the plugin resolves (zsh re-reads
// ~/.zshenv and may rebuild PATH), so each adapter puts the plugin's `fr --identity` into the
// environment of every shell command as FR_HARNESS_FR, and `fr` refuses at CLI entry when a
// PATH-reached `fr` disagrees (fr/binary_identity.py). This module holds what every adapter
// shares: the two variable names, the identity, asked once, and the two forms of the pin. How
// the value reaches the shell is the adapter's:
//   - OpenCode merges FR_HARNESS_FR into each shell's `env` object.
//   - omp has no such object (super-fr#2390). Its extension writes `pinEnv` into its own
//     process.env during session_start, and omp builds every later shell's environment from it
//     (measured in omp 19.9.1). A call whose shell, per omp's own shell config, does not hold
//     that value gets the fixed command prefix instead, `export FR_HARNESS_FR='<identity>'
//     FR_HARNESS=omp; ` (fr-omp-extension/src/shell-pin.ts decides which).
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

/** The pin as environment variables: FR_HARNESS_FR=<identity> and FR_HARNESS=<harness>, or
 * FR_HARNESS alone when no identity is known. `harness` is one of fr's harness names. */
export function pinEnv(identity: string | undefined, harness: string): Record<string, string> {
  if (!HARNESS_NAME.test(harness)) throw new Error(`not a harness name: ${JSON.stringify(harness)}`);
  return identity ? { [PIN_ENV_KEY]: identity, [HARNESS_ENV_KEY]: harness } : { [HARNESS_ENV_KEY]: harness };
}

/** The fixed prefix that pins a shell command: `export FR_HARNESS_FR='<identity>'
 * FR_HARNESS=<harness>; `, or `export FR_HARNESS=<harness>; ` when no identity is known. The
 * harness name needs no quoting; the identity is always quoted, so the form stays fixed. */
export function pinPrefix(identity: string | undefined, harness: string): string {
  const words = Object.entries(pinEnv(identity, harness)).map(([key, value]) =>
    key === PIN_ENV_KEY ? `${key}=${shellQuote(value)}` : `${key}=${value}`
  );
  return `export ${words.join(" ")}; `;
}

/** Either variable as a whole word: what a command or a direnv file that may change the pin
 * mentions. Reading it counts too, which only costs a prefix. */
const NAMES_PIN = new RegExp(`(?<![A-Za-z0-9_])(?:${PIN_ENV_KEY}|${HARNESS_ENV_KEY})(?![A-Za-z0-9_])`);

/** Whether `text` names FR_HARNESS_FR or FR_HARNESS. */
export function namesPin(text: string): boolean {
  return NAMES_PIN.test(text);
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
