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

/** A `!cd <dir>` alone, which omp runs in its kept shell to move the session there: `cd` and
 * plain, escaped or quoted words. Nothing the shell would run or expand, as in omp's own rule. */
const LONE_CD = /^\s*cd(?:[ \t]+(?:'[^'\n]*'|"[^"\\$`\n]*"|\\[^\n]|[^\s'"\\$`;&|<>(){}*?[\]])+)*[ \t]*$/;

/** How long a lone `!cd` that omp has not read yet keeps the pin off. omp reads it at once. */
const LIFT_MS = 1000;

export class ShellPrefix {
  #config: () => ShellConfig | undefined;
  #own: string | undefined; // the operator's own prefix
  #installed: string | undefined;
  #lifted: ShellConfig | undefined; // the config a lone `!cd` has yet to read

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
      this.#restore();
      return this.#config()?.prefix === this.#installed;
    } catch {
      return false;
    }
  }

  /** Before an operator's `!` command: under a login shell that is not bash, omp runs a prefixed
   * command in a shell of its own, so a lone `!cd` would no longer move the session. It starts no
   * `fr`, so it runs without the pin. omp reads the prefix once per command: that one read
   * answers the operator's own prefix, and every later one the pin again. Should omp not read it
   * (another extension answered the command itself), the pin is back after LIFT_MS. */
  beforeUserCommand(command: string): void {
    if (!this.holds() || !LONE_CD.test(command)) return;
    try {
      const config = this.#config();
      if (!config) return;
      Object.defineProperty(config, "prefix", {
        configurable: true,
        enumerable: true,
        get: () => {
          this.#restore();
          return this.#own;
        },
      });
      this.#lifted = config;
      setTimeout(() => this.#restore(), LIFT_MS).unref?.();
    } catch {
      // the `!cd` runs pinned
    }
  }

  #restore(): void {
    const config = this.#lifted;
    this.#lifted = undefined;
    if (config) Object.defineProperty(config, "prefix", { configurable: true, enumerable: true, writable: true, value: this.#installed });
  }
}
