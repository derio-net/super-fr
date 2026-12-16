// The session-directory helper the adapters share (spec 2026-12-15-omp-harness R4).
import { expect, test } from "bun:test";

import { sessionDirectory } from "../src/session-dir";

test("a session's own directory wins", () => {
  expect(sessionDirectory({ location: { directory: "/w/a" } }, "/fallback")).toBe("/w/a");
});

test("no directory, an empty one or a non-string one falls back", () => {
  expect(sessionDirectory({}, "/fallback")).toBe("/fallback");
  expect(sessionDirectory({ location: null }, "/fallback")).toBe("/fallback");
  expect(sessionDirectory({ location: { directory: "" } }, "/fallback")).toBe("/fallback");
  expect(sessionDirectory({ location: { directory: 3 } }, "/fallback")).toBe("/fallback");
});
