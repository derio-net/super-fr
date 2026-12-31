// Drive a BUILT omp bundle with one captured event through the fake host, and print its answer
// as one JSON line (`null` for none). tests/scenarios/omp-extension.sh runs it against the
// bundle omp installed, so the scenario judges the delivered file, not these sources.
//
//   bun run packages/fr-omp-extension/test/drive.ts [--session-start] <bundle> <event> <fixture> <cwd> <sid> [main|sub]
//
// With `--session-start` the bundle first sees the session's session_start, which writes the pin
// into process.env, and the fake host's shell environment is rebuilt from it, as omp does.
// <fixture> is a capture under tests/fixtures/omp/ (or any JSON file): a `{ev, agent, sid, event}`
// capture is replaced by its `event`, a redacted `systemPromptParts` becomes `systemPrompt`.
// The environment (HOME, PATH, FR_SENTINEL_DIR) is the caller's: the bundle spawns the `fr` it
// finds there.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { ctxFor, fakeHost, type Agent } from "./host";

const args = process.argv.slice(2);
const start = args[0] === "--session-start";
const [bundle, eventName, fixturePath, cwd, sid, kind = "main"] = start ? args.slice(1) : args;
if (!bundle || !eventName || !fixturePath || !cwd || !sid) {
  console.error("usage: drive.ts [--session-start] <bundle> <event> <fixture> <cwd> <sid> [main|sub]");
  process.exit(2);
}

const raw = JSON.parse(readFileSync(fixturePath, "utf-8")) as Record<string, unknown>;
let payload: Record<string, unknown> = raw;
if (typeof raw.ev === "string" && raw.event && typeof raw.event === "object") {
  payload = { ...(raw.event as Record<string, unknown>) };
  if (Array.isArray(payload.systemPromptParts)) {
    payload.systemPrompt = (payload.systemPromptParts as Array<{ head: string }>).map((p) => p.head);
    delete payload.systemPromptParts;
  }
}

const agent: Agent = kind === "sub" ? { kind: "sub", id: "Child", parentId: "Main" } : { kind: "main", id: "Main" };
const mod = (await import(pathToFileURL(resolve(bundle)).href)) as { default: (pi: unknown) => void };
const host = fakeHost();
mod.default(host.api);
if (start) await host.dispatch("session_start", { type: "session_start" }, ctxFor(cwd, sid, agent));
const answer = await host.answer(eventName, payload, ctxFor(cwd, sid, agent));
console.log(JSON.stringify(answer ?? null));
process.exit(0);
