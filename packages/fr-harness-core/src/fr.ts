// The `fr` binary this plugin spawns, resolved at CALL time (not at process start: a
// bare-name spawn can answer from the PATH the server started with) to one absolute
// file, the way ./git.ts resolves git. `null` when none is executable. The bash hooks
// resolve it the same way (lib/fr-isolation-decision.sh `fr_fr_resolve`, review p6-r2).
//
// On omp the pin lives in this process's environment (super-fr#2390, `writePin`), so every `fr`
// the plugin starts would inherit it. That `fr` is the harness's own, so there is nothing to
// compare: each one starts without FR_HARNESS_FR (`withoutPin`), and an `fr` that moved during
// the session cannot refuse fr's own hooks. They keep FR_HARNESS, which is true for them.
// (./pin.ts imports `runFr` from here: the two modules use each other only inside functions.)
import { accessSync, constants, realpathSync, statSync } from "node:fs";
import { delimiter, isAbsolute, join } from "node:path";

import { PIN_ENV_KEY, pinEnv } from "./pin";
import { run, type RunAnswer, type RunOptions } from "./spawn";

function executableFile(path: string): string | null {
  try {
    if (!statSync(path).isFile()) return null;
    accessSync(path, constants.X_OK);
    return realpathSync(path); // spawn exactly the file that was checked
  } catch {
    return null;
  }
}

export function resolveFr(
  // A string record, not `{ PATH?; FR_HARNESS_FR? }`: an all-optional object type is a
  // TypeScript "weak type", which `process.env` (index signature only) does not satisfy.
  env: Readonly<Record<string, string | undefined>> = process.env
): string | null {
  // A pin that is an absolute path to an executable file wins, also one `writePin` replaced
  // with the identity. The identity string fr-binary-pin.sh and ./pin.ts export
  // (`<version> <package dir>`) is not a path and falls through to PATH.
  const named = env[PIN_ENV_KEY];
  const pin = named && isAbsolute(named) ? named : pinnedFr;
  if (pin) {
    const pinned = executableFile(pin);
    if (pinned !== null) return pinned;
  }
  for (const dir of (env.PATH ?? "").split(delimiter)) {
    // A relative or empty entry is checked against THIS process's cwd but would be
    // executed from the repo toplevel: a different file, possibly one planted in the
    // repo being edited. Only absolute entries are trusted.
    if (!dir || !isAbsolute(dir)) continue;
    const found = executableFile(join(dir, "fr"));
    if (found !== null) return found;
  }
  return null;
}

/** An absolute path the inherited FR_HARNESS_FR named before `writePin` replaced it. */
let pinnedFr: string | undefined;

/** Test seam: forget the remembered path, as `resetFrPaths` forgets its cache. */
export function resetPinnedFr(): void {
  pinnedFr = undefined;
}

/** Write `pinEnv(identity, harness)` into this process's environment, and return it. An
 * inherited absolute path in FR_HARNESS_FR is remembered first, so `resolveFr` keeps starting
 * that file. With no identity only FR_HARNESS is written, and an inherited pin stays. */
export function writePin(identity: string | undefined, harness: string): Record<string, string> {
  const env = pinEnv(identity, harness);
  const inherited = process.env[PIN_ENV_KEY];
  if (inherited && isAbsolute(inherited) && env[PIN_ENV_KEY] !== undefined) pinnedFr = inherited;
  Object.assign(process.env, env);
  return env;
}

/** `env` without FR_HARNESS_FR: the environment of an `fr` the plugin starts itself. */
export function withoutPin(env: Readonly<Record<string, string | undefined>>): Record<string, string | undefined> {
  const { [PIN_ENV_KEY]: _pin, ...rest } = env;
  return rest;
}

/** The missing-fr answer: nothing ran, so there is no exit status and no output. */
export const NO_FR: RunAnswer = { code: null, stdout: "" };

/**
 * `fr <args…>` through the file `resolveFr()` names at CALL time, never a bare `fr` that a
 * relative PATH entry could answer from the repo's own directory, in the caller's environment
 * (default: this process's) without the pin. No trusted fr: `NO_FR`, with nothing spawned.
 * Bounded and never throwing, like `run`.
 */
export async function runFr(args: string[], options: RunOptions): Promise<RunAnswer> {
  const fr = resolveFr();
  return fr === null ? NO_FR : run(fr, args, { ...options, env: withoutPin(options.env ?? process.env) });
}
