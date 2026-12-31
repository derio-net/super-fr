// How the pin reaches an omp shell without showing in the command (super-fr#2390, spec
// 2026-12-batch-omp-command-visibility). omp puts PI_SHELL_PREFIX in front of each command when
// it runs it, after approval: the approval card, the `bash.patterns` rules and the session file
// have the command as the model wrote it, and every run exports the pin afresh, whatever the
// command before it did to the kept shell (measured on omp 19.9.1).
//
// omp reads the variable when it builds its shell config, which it does again once the main
// session's session_start handlers have ended. `holds` reads that config back for each call; when
// it does not hold our prefix (an omp without it, a session_start not yet ended), the caller
// writes the pin into the command, as before #2390.
import { stripPinPrefix } from "@derio-net/fr-harness-core/src/pin";

export const PREFIX_ENV = "PI_SHELL_PREFIX";
/** omp reads this one when PREFIX_ENV is unset or empty. */
const LEGACY_PREFIX_ENV = "CLAUDE_CODE_SHELL_PREFIX";

/** omp's cached shell config, `pi.pi.settings.getShellConfig()`. */
export type ShellConfig = { prefix?: unknown };

/** A `!cd <dir>` alone, which omp runs in its kept shell to move the session there. */
const LONE_CD = /^\s*cd(?:[ \t][^;&|<>\n]*)?$/;

export class ShellPrefix {
  #config: () => ShellConfig | undefined;
  #own: string | undefined; // the operator's own prefix
  #installed: string | undefined;
  #lifted = false;

  /** `config` may throw or answer undefined. */
  constructor(config: () => ShellConfig | undefined) {
    this.#config = config;
  }

  /** Put `pin` (core `pinPrefix`) before the operator's own prefix in omp's environment. A pin
   * that an outer omp session left there is replaced. */
  install(pin: string): void {
    const found = process.env[PREFIX_ENV] || process.env[LEGACY_PREFIX_ENV] || "";
    this.#own = stripPinPrefix(`${found} `).trim() || undefined;
    this.#installed = `${pin.trim()}${this.#own ? ` ${this.#own}` : ""}`;
    process.env[PREFIX_ENV] = this.#installed;
  }

  /** Whether omp will put the pin in front of the next command it runs. */
  holds(): boolean {
    if (this.#installed === undefined) return false;
    try {
      const config = this.#config();
      if (!config) return false;
      // Put back only what `beforeUserCommand` took off: any other value is not ours to change.
      if (this.#lifted && config.prefix === this.#own) config.prefix = this.#installed;
      this.#lifted = false;
      return this.#config()?.prefix === this.#installed;
    } catch {
      return false;
    }
  }

  /** Before an operator's `!` command: under a shell that is not bash, omp runs a prefixed
   * command in a shell of its own, so a lone `!cd` would no longer move the session. It starts no
   * `fr`, so it runs without the pin; the next command has it again. */
  beforeUserCommand(command: string): void {
    if (!this.holds() || !LONE_CD.test(command)) return;
    try {
      const config = this.#config();
      if (!config) return;
      config.prefix = this.#own;
      this.#lifted = true;
    } catch {
      // the `!cd` runs pinned
    }
  }
}
