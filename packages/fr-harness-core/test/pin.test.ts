// The fr-binary pin's decision half (super-fr#746; spec 2026-12-15-omp-harness R4, R8): the
// identity asked once, and the fixed prefix a harness without an env object writes onto a
// shell command, which every gate reader then removes exactly.
import { describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";

import { commandFirstLine, stripCommandPrefix } from "../src/guard";
import { createIdentityOnce, namesPin, pinEnv, pinPrefix, shellQuote, stripPinPrefix } from "../src/pin";

const ID = "5.5.0 /opt/fr/site-packages/fr";

/** What a POSIX shell exports for `prefix`, read back by running it. */
function exported(prefix: string): { pin?: string; harness?: string } {
  const out = execFileSync("/bin/sh", ["-c", `${prefix}printf '%s\\n%s' "$FR_HARNESS_FR" "$FR_HARNESS"`], {
    env: { PATH: process.env.PATH },
  }).toString();
  const [pin, harness] = out.split("\n");
  return { pin, harness };
}

describe("the identity, asked once", () => {
  test("first line, trimmed, asked once however often it is read", async () => {
    let calls = 0;
    const identity = createIdentityOnce(async () => {
      calls += 1;
      return `  ${ID}  \nnoise\n`;
    });
    expect(await identity()).toBe(ID);
    expect(await identity()).toBe(ID);
    expect(calls).toBe(1);
  });

  test("nothing usable is undefined", async () => {
    for (const identify of [async () => undefined, async () => "", async () => { throw new Error("x"); }]) {
      expect(await createIdentityOnce(identify)()).toBeUndefined();
    }
  });
});

describe("the quoted command prefix", () => {
  test("an identity holding a space stays one word", () => {
    const identity = "9.2.8 /Users/a b/site-packages/fr";
    const prefix = pinPrefix(identity, "omp");
    expect(prefix).toBe(`export FR_HARNESS_FR='9.2.8 /Users/a b/site-packages/fr' FR_HARNESS=omp; `);
    expect(exported(prefix)).toEqual({ pin: identity, harness: "omp" });
  });

  test("an identity holding ' is written '\\''", () => {
    const identity = "9.2.8 /tmp/it's/fr";
    const prefix = pinPrefix(identity, "omp");
    expect(prefix).toBe(`export FR_HARNESS_FR='9.2.8 /tmp/it'\\''s/fr' FR_HARNESS=omp; `);
    expect(exported(prefix)).toEqual({ pin: identity, harness: "omp" });
  });

  test("no identity still names the harness", () => {
    expect(pinPrefix(undefined, "omp")).toBe("export FR_HARNESS=omp; ");
    expect(exported(pinPrefix(undefined, "omp")).harness).toBe("omp");
  });

  test("shellQuote quotes a bare word too", () => {
    expect(shellQuote("abc")).toBe("'abc'");
    expect(shellQuote("")).toBe("''");
  });

  test("only a harness name is accepted", () => {
    expect(() => pinPrefix(ID, "omp; rm -rf /")).toThrow();
  });
});

describe("a pinPrefixed first line loses exactly the pin prefix", () => {
  const commands = ["fr isolation status", "git push origin x", "echo 'a b'; ls"];
  for (const identity of [ID, "9.2.8 /Users/a b/fr", "9.2.8 /tmp/it's/fr", undefined]) {
    for (const command of commands) {
      test(`${JSON.stringify(identity)} + ${JSON.stringify(command)}`, () => {
        const pinned = pinPrefix(identity, "omp") + command;
        expect(stripPinPrefix(pinned)).toBe(command);
        expect(commandFirstLine(pinned, { pinPrefixed: true })).toBe(command);
        // Without the option (OpenCode) the line is judged whole, as the bash guard does.
        expect(commandFirstLine(pinned)).toBe(pinned);
        expect(stripCommandPrefix(pinned)).toBe(pinned);
      });
    }
  }

  test("nothing looser is taken away", () => {
    for (const other of [
      "export FOO=1; fr isolation status",
      "export FR_HARNESS_FR=x FR_HARNESS=omp; ls",
      "export FR_HARNESS=OMP; ls",
      "export FR_HARNESS=omp;ls",
      " export FR_HARNESS=omp; ls",
      "echo export FR_HARNESS=omp; ls",
    ]) {
      expect(stripPinPrefix(other)).toBe(other);
    }
  });

  test("the prefix is removed once, at the start only", () => {
    const prefix = pinPrefix(ID, "omp");
    expect(stripPinPrefix(`${prefix}${prefix}ls`)).toBe(`${prefix}ls`);
  });
});

// super-fr#2390: on omp the pin reaches the shell through omp's environment, as an object.
describe("the pin as environment variables", () => {
  test("both variables with an identity, the harness alone without one", () => {
    expect(pinEnv(ID, "omp")).toEqual({ FR_HARNESS_FR: ID, FR_HARNESS: "omp" });
    expect(pinEnv(undefined, "omp")).toEqual({ FR_HARNESS: "omp" });
  });

  test("only a harness name is accepted", () => {
    expect(() => pinEnv(ID, "omp; rm -rf /")).toThrow();
    expect(() => pinEnv(undefined, "OMP")).toThrow();
  });
});

describe("a command that names a pin variable", () => {
  for (const command of ["unset FR_HARNESS_FR", "export FR_HARNESS=x", "FR_HARNESS_FR=x fr status", "grep FR_HARNESS_FR src", 'echo "$FR_HARNESS"']) {
    test(`${JSON.stringify(command)} names one`, () => {
      expect(namesPin(command)).toBe(true);
    });
  }
  for (const command of ["git status", "FR_HARNESSES=1", "echo MY_FR_HARNESS", "FR_HARNESS_FRX=1 ls", ""]) {
    test(`${JSON.stringify(command)} names none`, () => {
      expect(namesPin(command)).toBe(false);
    });
  }
});
