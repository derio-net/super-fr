// The core package exists and its helpers are importable (spec 2026-12-15-omp-harness R4).
import { expect, test } from "bun:test";

import { executable, onPath } from "../src/tools";

test("the core exports the tool helpers", () => {
  expect(typeof executable).toBe("function");
  expect(typeof onPath).toBe("function");
});
