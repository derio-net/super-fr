// fr-opencode-plugin sha256:4f281c239c85cc57ccf4e3736959077ad9b35ebeeebe449da75bfde2f578036b body:327c64ab10c13a2389588bff4c5823e38834bf15c9a9d1e189095307e2dee2c1
// @bun
// packages/fr-harness-core/src/segment.ts
import { existsSync } from "fs";
import { dirname, join as join2, resolve } from "path";

// packages/fr-harness-core/src/spawn.ts
import { execFile, spawnSync } from "child_process";
function run(cmd, args, options) {
  return new Promise((resolve) => {
    try {
      execFile(cmd, args, {
        cwd: options.cwd,
        env: options.env,
        timeout: options.timeoutMs,
        killSignal: "SIGKILL",
        windowsHide: true
      }, (error, stdout, stderr) => {
        const raw = error ? error.code : 0;
        resolve({
          code: typeof raw === "number" ? raw : null,
          stdout: String(stdout ?? ""),
          stderr: String(stderr ?? "")
        });
      });
    } catch {
      resolve({ code: null, stdout: "" });
    }
  });
}

// packages/fr-harness-core/src/tools.ts
import { accessSync, constants, statSync } from "fs";
import { delimiter, isAbsolute, join } from "path";
var DEFAULT_TOOL_DIRS = ["/usr/local/bin", "/usr/bin", "/bin", "/opt/homebrew/bin"];
function executable(path) {
  try {
    if (!statSync(path).isFile())
      return false;
    accessSync(path, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}
function onPath(name, env) {
  for (const dir of (env.PATH ?? "").split(delimiter)) {
    if (!dir || !isAbsolute(dir))
      continue;
    const full = join(dir, name);
    if (executable(full))
      return full;
  }
  return;
}
function resolveTool(name, env = process.env, fallbacks = DEFAULT_TOOL_DIRS) {
  const found = onPath(name, env);
  if (found !== undefined)
    return found;
  for (const dir of fallbacks) {
    const full = join(dir, name);
    if (executable(full))
      return full;
  }
  return null;
}

// packages/fr-harness-core/src/segment.ts
var MISSING = "\u2014";
var SEGMENT_TIMEOUT_MS = 2000;
function inGitRepo(cwd, exists = existsSync) {
  if (!cwd)
    return false;
  let dir = resolve(cwd);
  for (;; ) {
    if (exists(join2(dir, ".git")))
      return true;
    const parent = dirname(dir);
    if (parent === dir)
      return false;
    dir = parent;
  }
}
function formatSegment(plain) {
  const [state, branchRow, worktreeRow] = plain.replace(/\r/g, "").split(`
`);
  const branch = branchRow?.startsWith("branch: ") ? branchRow.slice(8).trim() || MISSING : MISSING;
  if (state === "fr" && worktreeRow?.startsWith("worktree: "))
    return `fr \u2387 ${branch}`;
  if (state === "none")
    return `${branch} \xB7 no fr-isolation`;
  return `${MISSING} \xB7 ${MISSING}`;
}
async function readSegment(cwd, script, deps = {}) {
  if (!inGitRepo(cwd, deps.exists))
    return "";
  const bash = (deps.resolve ?? (() => resolveTool("bash")))();
  if (bash === null)
    return `${MISSING} \xB7 ${MISSING}`;
  const answer = await (deps.run ?? run)(bash, [script, "--format", "plain", "--cwd", cwd], {
    cwd,
    timeoutMs: SEGMENT_TIMEOUT_MS
  });
  if (answer.code !== 0)
    return `${MISSING} \xB7 ${MISSING}`;
  return formatSegment(answer.stdout);
}

// packages/fr-opencode-plugin/src/tui/segment.ts
function createRefresher(read, delayMs) {
  let timer;
  let running = false;
  let again = false;
  const fire = async () => {
    timer = undefined;
    if (running) {
      again = true;
      return;
    }
    running = true;
    try {
      await read();
    } catch {} finally {
      running = false;
      if (again) {
        again = false;
        schedule();
      }
    }
  };
  const schedule = () => {
    if (timer !== undefined)
      return;
    timer = setTimeout(fire, delayMs);
  };
  return {
    schedule,
    now: () => fire(),
    cancel: () => {
      if (timer !== undefined)
        clearTimeout(timer);
      timer = undefined;
      again = false;
    }
  };
}
var REFRESH_EVENTS = [
  "session.execution.started",
  "session.execution.succeeded",
  "session.execution.failed",
  "session.execution.interrupted",
  "session.idle"
];
function sessionDirectory(sessions, sessionID, fallback) {
  if (!sessionID || !sessions)
    return fallback;
  try {
    return sessions.get(sessionID)?.location?.directory || fallback;
  } catch {
    return fallback;
  }
}
function createSegmentCache(resolveDir, read, onChange, delayMs) {
  const entries = new Map;
  const entry = (key) => {
    let e = entries.get(key);
    if (e)
      return e;
    const created = {
      text: "",
      dir: resolveDir(key),
      refresher: createRefresher(async () => {
        created.dir = resolveDir(key);
        const next = await read(created.dir);
        if (next !== created.text) {
          created.text = next;
          onChange();
        }
      }, delayMs)
    };
    entries.set(key, created);
    created.refresher.schedule();
    return created;
  };
  return {
    text(key) {
      const e = entry(key);
      if (resolveDir(key) !== e.dir)
        e.refresher.schedule();
      return e.text;
    },
    refresh(key) {
      if (key !== undefined && entries.has(key))
        entries.get(key).refresher.schedule();
      else
        for (const e of entries.values())
          e.refresher.schedule();
    },
    cancel() {
      for (const e of entries.values())
        e.refresher.cancel();
    }
  };
}
export {
  sessionDirectory,
  readSegment,
  inGitRepo,
  formatSegment,
  createSegmentCache,
  createRefresher,
  SEGMENT_TIMEOUT_MS,
  REFRESH_EVENTS,
  MISSING
};
