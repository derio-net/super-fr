// The fr-binary pin — super-fr#746; the OpenCode half of fr-binary-pin.sh.
//
// OpenCode 2 (V2 plugin API): the transport is `ctx.shell.hook("create.before")`,
// whose event carries a mutable `env` merged into the spawned shell.
//
// OpenCode's shell tool (`bash` before 2.0) runs `/bin/zsh -c`, and zsh re-reads ~/.zshenv on
// every start: a PATH rebuild there can put a different `fr` first than the
// one this plugin's `fr` (spawned through ./spawn) resolves from
// OpenCode's own PATH. So this exports the plugin's `fr --identity` into every
// `bash` command as FR_HARNESS_FR — a non-PATH variable `.zshenv` leaves alone
// — and `fr` refuses at CLI entry when a PATH-reached `fr` disagrees
// (fr/binary_identity.py).
//
// The identity and the once-only ask are the core's (packages/fr-harness-core/src/pin.ts);
// this is the transport. NEVER THROWS. `fr` is asked ONCE per plugin load, lazily
// on the first `bash` call; a missing `fr`, one too old to know `--identity`,
// or a hang pins nothing, which is exactly the behaviour before the pin.
import {
  createIdentityOnce,
  DEFAULT_IDENTIFY_TIMEOUT_MS,
  frIdentify,
  PIN_ENV_KEY,
  type Identify,
} from "@derio-net/fr-harness-core/src/pin";

/** The `shell` hook's `create.before` event (OpenCode 2) — `env` is merged
 * into the spawned command. */
export type ShellCreateEvent = {
  command?: string;
  cwd?: string;
  env?: Record<string, string | undefined>;
};

export type PinHandlerOptions = {
  /** Test seam. Default: `fr --identity` from OpenCode's own PATH. */
  identify?: Identify;
  timeoutMs?: number;
};

/** The OpenCode half: the identity (the core's, asked once) into the event's `env`. */
export function createPinHandler(
  options: PinHandlerOptions = {}
): (event: ShellCreateEvent) => Promise<void> {
  const identity = createIdentityOnce(options.identify ?? frIdentify(options.timeoutMs ?? DEFAULT_IDENTIFY_TIMEOUT_MS));

  return async (event) => {
    try {
      const pinned = await identity();
      if (!pinned) return;
      event.env ??= {};
      event.env[PIN_ENV_KEY] = pinned;
    } catch {
      // Attribution, not a gate: a failure here must never fail the command.
    }
  };
}
