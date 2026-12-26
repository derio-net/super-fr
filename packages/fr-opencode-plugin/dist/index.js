// fr-opencode-plugin sha256:74a00a19f9d0bb95e900192bf7eaf2d91af8e123f86c6191213365564107e96a body:f5e809cfc122b7f02c07b975f6b70b7282c8e526c824991948bfc1f707c8c4e2
// @bun
// packages/fr-opencode-plugin/src/index.ts
import { dirname as dirname5, isAbsolute as isAbsolute7, join as join12 } from "path";
import { fileURLToPath as fileURLToPath2 } from "url";

// packages/fr-harness-core/src/git.ts
import { isAbsolute as isAbsolute2 } from "path";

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
function runSync(cmd, args, options) {
  try {
    const out = spawnSync(cmd, args, {
      cwd: options.cwd,
      env: options.env,
      timeout: options.timeoutMs,
      killSignal: "SIGKILL",
      windowsHide: true,
      stdio: ["ignore", "pipe", "ignore"],
      encoding: "utf-8"
    });
    if (out.error || out.signal)
      return { code: null, stdout: "" };
    return { code: out.status, stdout: String(out.stdout ?? "") };
  } catch {
    return { code: null, stdout: "" };
  }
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

// packages/fr-harness-core/src/git.ts
var GIT_TIMEOUT_MS = 5000;
var DEFAULT_GIT_CANDIDATES = [
  "git",
  "/usr/bin/git",
  "/usr/local/bin/git",
  "/bin/git",
  "/opt/homebrew/bin/git"
];
function candidates(env) {
  const raw = env.FR_GIT_CANDIDATES;
  const words = raw ? raw.trim().split(/\s+/).filter(Boolean) : [];
  return words.length > 0 ? words : [...DEFAULT_GIT_CANDIDATES];
}
var cached;
function resolveGit(env = process.env) {
  const key = `${env.FR_GIT_CANDIDATES ?? ""}\x00${env.PATH ?? ""}`;
  if (cached?.key === key)
    return cached.bin;
  let bin = null;
  for (const candidate of candidates(env)) {
    if (isAbsolute2(candidate)) {
      if (executable(candidate)) {
        bin = candidate;
        break;
      }
      continue;
    }
    const found = onPath(candidate, env);
    if (found !== undefined) {
      bin = found;
      break;
    }
  }
  cached = { key, bin };
  return bin;
}
function git(dir, ...args) {
  const bin = resolveGit();
  if (bin === null)
    return;
  const out = runSync(bin, ["-C", dir, ...args], { timeoutMs: GIT_TIMEOUT_MS });
  if (out.code !== 0)
    return;
  const text = out.stdout.trim();
  return text === "" ? undefined : text;
}

// packages/fr-harness-core/src/guard.ts
import { existsSync as existsSync3, readFileSync as readFileSync3, realpathSync as realpathSync3, rmSync as rmSync2, statSync as statSync5, utimesSync } from "fs";
import { isAbsolute as isAbsolute5, join as join5, resolve as resolve2 } from "path";

// packages/fr-harness-core/src/sentinel.ts
import { existsSync, mkdirSync, opendirSync, readdirSync, readFileSync, renameSync, rmSync, statSync as statSync2, writeFileSync } from "fs";
import { homedir } from "os";
import { join as join2 } from "path";
var PIPELINE_SKILLS = new Set(["fr-goal", "fr-brainstorming", "fr-execute"]);
var GC_AGE_MS = 48 * 3600 * 1000;
var OWNERLESS_LOCK_AGE_MS = 60 * 1000;
function frHome() {
  return process.env.HOME || homedir();
}
function sentinelDir() {
  return process.env.FR_SENTINEL_DIR || join2(frHome(), ".cache", "fr", "sentinels");
}
function sentinelPath(sessionID) {
  return join2(sentinelDir(), `${sessionID}.json`);
}
function isFile(path) {
  try {
    return statSync2(path).isFile();
  } catch {
    return false;
  }
}
function armedSession(id, ancestors) {
  if (isFile(sentinelPath(id)))
    return id;
  return ancestors.find((ancestor) => isFile(sentinelPath(ancestor)));
}
function anySentinel() {
  let dir;
  try {
    dir = opendirSync(sentinelDir());
    for (let entry = dir.readSync();entry !== null; entry = dir.readSync()) {
      if (entry.name.endsWith(".json"))
        return true;
    }
    return false;
  } catch {
    return false;
  } finally {
    try {
      dir?.closeSync();
    } catch {}
  }
}
async function gatingSession(id, ancestry, harness) {
  try {
    if (isFile(sentinelPath(id)) || !anySentinel())
      return id;
    const walked = await ancestry(id);
    const armed = armedSession(id, walked.ancestors);
    if (armed)
      return armed;
    if (!walked.complete) {
      announceWalkStop(harness, id, walked.stopped ?? "lookup", "its shell and push calls are judged without an ancestor's pipeline sentinel");
    }
    return id;
  } catch {
    return id;
  }
}
var SHARED_ANNOUNCED = Symbol.for("super-fr.fr-opencode-plugin.sentinel.announced");
function sharedAnnounced() {
  const slot = globalThis;
  return slot[SHARED_ANNOUNCED] ??= new Set;
}
var STOP_TEXT = {
  lookup: "a session lookup failed, timed out or answered about another session",
  cycle: "its parent links form a cycle",
  cap: "its parent chain is longer than 16 sessions"
};
function announceWalkStop(harness, id, stopped, consequence) {
  try {
    const key = `${id}\x00${consequence}`;
    const announced = sharedAnnounced();
    if (announced.has(key))
      return;
    announced.add(key);
    console.error(`super-fr: could not read the parent chain of ${harness} session ${id} (${stopped}: ${STOP_TEXT[stopped]}); ` + `${consequence} \u2014 the guards FAIL OPEN for it. See spec 2026-12-01-opencode-child-guard.`);
  } catch {}
}
function readWorkspaces(sentinel) {
  try {
    const data = JSON.parse(readFileSync(sentinel, "utf-8"));
    if (!Array.isArray(data.workspaces))
      return [];
    return data.workspaces.filter((w) => typeof w === "string" && w !== "");
  } catch {
    return [];
  }
}
function readRepoRoot(sentinel) {
  try {
    const data = JSON.parse(readFileSync(sentinel, "utf-8"));
    return typeof data.repo_root === "string" ? data.repo_root : "";
  } catch {
    return "";
  }
}
function sleepSync(ms) {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}
function pidAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return error.code === "EPERM";
  }
}
function lockAbandoned(lock) {
  let owner = "";
  try {
    owner = readFileSync(join2(lock, "owner"), "utf-8").trim();
  } catch {
    owner = "";
  }
  if (/^[0-9]+$/.test(owner))
    return !pidAlive(Number(owner));
  try {
    return Date.now() - statSync2(lock).mtimeMs > OWNERLESS_LOCK_AGE_MS;
  } catch {
    return false;
  }
}
function sentinelLock(sentinel, maxAttempts) {
  const lock = `${sentinel}.lock`;
  for (let tries = 0;; ) {
    try {
      mkdirSync(lock);
      try {
        writeFileSync(join2(lock, "owner"), `${process.pid}
`);
      } catch {}
      return true;
    } catch {}
    if (!existsSync(lock))
      return false;
    if (lockAbandoned(lock)) {
      rmSync(join2(lock, "owner"), { force: true });
      try {
        rmSync(lock, { recursive: false, force: true });
      } catch {}
      continue;
    }
    tries += 1;
    if (tries >= maxAttempts)
      return false;
    sleepSync(50);
  }
}
function sentinelOwns(sentinel) {
  try {
    return readFileSync(join2(`${sentinel}.lock`, "owner"), "utf-8").trim() === String(process.pid);
  } catch {
    return false;
  }
}
function sentinelUnlock(sentinel) {
  if (!sentinelOwns(sentinel))
    return;
  try {
    rmSync(join2(`${sentinel}.lock`, "owner"), { force: true });
    rmSync(`${sentinel}.lock`, { recursive: true, force: true });
  } catch {}
}
function isPipelineSkill(skill) {
  const bare = skill.includes(":") ? skill.slice(skill.lastIndexOf(":") + 1) : skill;
  return PIPELINE_SKILLS.has(bare);
}
function isDir(path) {
  try {
    return statSync2(path).isDirectory();
  } catch {
    return false;
  }
}
function gc(dir) {
  const now = Date.now();
  let names = [];
  try {
    names = readdirSync(dir);
  } catch {
    return;
  }
  for (const name of names) {
    const path = join2(dir, name);
    let stat;
    try {
      stat = statSync2(path);
    } catch {
      continue;
    }
    if (now - stat.mtimeMs <= GC_AGE_MS)
      continue;
    if (name.endsWith(".json") && stat.isFile()) {
      const keep = readWorkspaces(path).some((ws) => isDir(join2(frHome(), ".cache", "fr", ws)));
      if (!keep)
        rmSync(path, { force: true });
    } else if (name.endsWith(".json.lock") && stat.isDirectory()) {
      rmSync(path, { recursive: true, force: true });
    }
  }
}
function writePipelineSentinel(sessionID, skill, cwd, key) {
  try {
    if (typeof skill !== "string" || !isPipelineSkill(skill))
      return;
    if (typeof sessionID !== "string" || sessionID === "" || !cwd)
      return;
    const repoRoot = git(cwd, "rev-parse", "--show-toplevel") ?? "";
    if (!repoRoot)
      return;
    if (!isDir(join2(repoRoot, ".git")))
      return;
    const dir = sentinelDir();
    mkdirSync(dir, { recursive: true });
    gc(dir);
    const sentinel = join2(dir, `${key || sessionID}.json`);
    sentinelLock(sentinel, 20);
    try {
      const carried = existsSync(sentinel) && readRepoRoot(sentinel) === repoRoot ? readWorkspaces(sentinel).filter((ws) => isDir(join2(frHome(), ".cache", "fr", ws))) : [];
      const body = {
        repo_root: repoRoot,
        skill,
        started_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z")
      };
      if (carried.length > 0)
        body.workspaces = carried;
      const tmp = `${sentinel}.tmp.${process.pid}`;
      try {
        writeFileSync(tmp, `${JSON.stringify(body)}
`);
        renameSync(tmp, sentinel);
      } catch {
        rmSync(tmp, { force: true });
      }
    } finally {
      sentinelUnlock(sentinel);
    }
  } catch {}
}

// packages/fr-harness-core/src/marker.ts
import { existsSync as existsSync2, readFileSync as readFileSync2, readdirSync as readdirSync2, realpathSync as realpathSync2, statSync as statSync4 } from "fs";
import { homedir as homedir2 } from "os";
import { basename, dirname, isAbsolute as isAbsolute4, join as join4, relative, resolve } from "path";

// packages/fr-harness-core/src/fr.ts
import { accessSync as accessSync2, constants as constants2, realpathSync, statSync as statSync3 } from "fs";
import { delimiter as delimiter2, isAbsolute as isAbsolute3, join as join3 } from "path";
function executableFile(path) {
  try {
    if (!statSync3(path).isFile())
      return null;
    accessSync2(path, constants2.X_OK);
    return realpathSync(path);
  } catch {
    return null;
  }
}
function resolveFr(env = process.env) {
  const pin = env.FR_HARNESS_FR;
  if (pin && isAbsolute3(pin)) {
    const pinned = executableFile(pin);
    if (pinned !== null)
      return pinned;
  }
  for (const dir of (env.PATH ?? "").split(delimiter2)) {
    if (!dir || !isAbsolute3(dir))
      continue;
    const found = executableFile(join3(dir, "fr"));
    if (found !== null)
      return found;
  }
  return null;
}
var NO_FR = { code: null, stdout: "" };
async function runFr(args, options) {
  const fr = resolveFr();
  return fr === null ? NO_FR : run(fr, args, options);
}

// packages/fr-harness-core/src/marker.ts
function realpath(path) {
  try {
    return realpathSync2(path);
  } catch {
    return path;
  }
}
function nearestExistingAncestor(path) {
  let dir = dirname(path);
  while (!existsSync2(dir) && dir !== "/" && dir !== ".") {
    dir = dirname(dir);
  }
  return existsSync2(dir) ? dir : null;
}
function gitToplevel(dir) {
  const out = git(dir, "rev-parse", "--show-toplevel");
  return out ? realpath(out) : null;
}
var FR_PATHS_TIMEOUT_MS = 5000;
var pathsCache = new Map;
function stringKey(doc, key) {
  const value = doc[key];
  return typeof value === "string" && value !== "" ? value : undefined;
}
function frPaths(toplevel) {
  if (pathsCache.has(toplevel))
    return pathsCache.get(toplevel) ?? null;
  let result = null;
  const fr = resolveFr();
  const out = fr === null ? { code: null, stdout: "" } : runSync(fr, ["settings", "paths", "--json", "--no-create"], {
    cwd: toplevel,
    timeoutMs: FR_PATHS_TIMEOUT_MS,
    env: { ...process.env, FR_REPO_ROOT: toplevel }
  });
  if (out.code === 0) {
    try {
      const doc = JSON.parse(out.stdout);
      if (doc !== null && typeof doc === "object" && !Array.isArray(doc)) {
        const d = doc;
        result = {
          placement: stringKey(d, "FR_PLACEMENT"),
          plansDir: stringKey(d, "FR_PLANS_DIR")
        };
      }
    } catch {
      result = null;
    }
  }
  pathsCache.set(toplevel, result);
  return result;
}
var announcedMissingFr = false;
function warnIfFrUnresolved() {
  if (announcedMissingFr)
    return false;
  if (resolveFr() !== null)
    return false;
  announcedMissingFr = true;
  console.error("super-fr: no `fr` found on PATH (an fr reached only through a relative or empty PATH " + "entry is never run, super-fr#1429); fr-enabled detection falls back to the plans dir, a " + "devcontainer profile, the quiet switch on origin/fr and the workspace marker's placement, " + "and session binding, phase claims, the idle nudge, the fr pin and the acceptance nag are off. " + "Put fr's directory on PATH as an absolute path.");
  return true;
}
function isDir2(path) {
  try {
    return statSync4(path).isDirectory();
  } catch {
    return false;
  }
}
function isFile2(path) {
  try {
    return statSync4(path).isFile();
  } catch {
    return false;
  }
}
function commonDirOf(toplevel) {
  const dot = join4(toplevel, ".git");
  let gitDir;
  try {
    if (statSync4(dot).isDirectory()) {
      gitDir = dot;
    } else {
      const line = readFileSync2(dot, "utf-8").split(`
`)[0] ?? "";
      if (!line.startsWith("gitdir: "))
        return null;
      gitDir = resolve(toplevel, line.slice("gitdir: ".length).trim());
    }
  } catch {
    return null;
  }
  try {
    return resolve(gitDir, readFileSync2(join4(gitDir, "commondir"), "utf-8").split(`
`)[0]?.trim() ?? "");
  } catch {
    return gitDir;
  }
}
var REFUSE_FROM = [9, 2];
var releaseSource = () => {
  return;
};
function setReleaseSource(source) {
  releaseSource = source;
}
function majorMinor(version) {
  const m = typeof version === "string" ? /^\s*(\d+)\.(\d+)/.exec(version) : null;
  return m ? [Number(m[1]), Number(m[2])] : undefined;
}
function transitionEnded() {
  if (process.env.FR_OLD_PATHS === "refuse")
    return true;
  let line;
  try {
    line = majorMinor(releaseSource());
  } catch {
    line = undefined;
  }
  if (!line)
    return true;
  return line[0] > REFUSE_FROM[0] || line[0] === REFUSE_FROM[0] && line[1] >= REFUSE_FROM[1];
}
var SWITCH_LOCATIONS = [
  "refs/remotes/origin/fr-config:.fr/settings.yaml",
  "refs/remotes/origin/fr:settings.yaml"
];
var DIFFERING_SWITCHES = "placement: two switches that differ";
var OLD_SWITCH_ONLY = "placement: only the old switch";
var SWITCH_DIFFER_NOTE = "The two quiet switches (origin/fr-config:.fr/settings.yaml and origin/fr:settings.yaml) differ, " + "so this repo is gated: preview the move with `fr settings sync` (first), then bring the old copy " + "in step with `fr settings sync --yes --expect <tip>`, or, if neither matches, make the two " + "identical by hand.";
function switchDifferNote(toplevel) {
  if (transitionEnded() || !switchRefMaybe(toplevel))
    return "";
  return readSwitch(toplevel) === DIFFERING_SWITCHES ? ` ${SWITCH_DIFFER_NOTE}` : "";
}
function readSwitch(toplevel) {
  const [fresh, old] = SWITCH_LOCATIONS.map((at) => git(toplevel, "rev-parse", "--verify", "--quiet", at));
  if (transitionEnded()) {
    if (fresh === undefined) {
      if (old === undefined)
        return;
      const text = git(toplevel, "cat-file", "-p", old);
      return text !== undefined && switchEnabled(text) ? OLD_SWITCH_ONLY : text;
    }
    return git(toplevel, "cat-file", "-p", fresh);
  }
  if (fresh !== undefined && old !== undefined && fresh !== old)
    return DIFFERING_SWITCHES;
  const blob = fresh ?? old;
  return blob === undefined ? undefined : git(toplevel, "cat-file", "-p", blob);
}
function switchRefMaybe(toplevel) {
  const common = commonDirOf(toplevel);
  if (common === null || !isDir2(common))
    return true;
  if (existsSync2(join4(common, "refs", "remotes", "origin", "fr")))
    return true;
  if (existsSync2(join4(common, "refs", "remotes", "origin", "fr-config")))
    return true;
  if (isDir2(join4(common, "reftable")))
    return true;
  try {
    return readFileSync2(join4(common, "packed-refs"), "utf-8").split(`
`).map((line) => line.replace(/\r$/, "")).some((line) => line.endsWith(" refs/remotes/origin/fr") || line.endsWith(" refs/remotes/origin/fr-config"));
  } catch {
    return false;
  }
}
function switchEnabled(text) {
  let live = 0;
  let canonical = "";
  for (const raw of text.split(`
`)) {
    const line = raw.replace(/\r$/, "");
    if (!line.includes("placement"))
      continue;
    if (line.replace(/^\s+/, "").startsWith("#"))
      continue;
    live += 1;
    if (line === "placement: quiet" || line === "placement: repo")
      canonical = line;
  }
  if (live === 0)
    return false;
  return !(live === 1 && canonical === "placement: repo");
}
function placementEnabled(toplevel) {
  const marker = readMarker(toplevel);
  if (marker && (marker.placement === "quiet" || marker.placement === "stealth"))
    return true;
  if (!switchRefMaybe(toplevel))
    return false;
  if (git(toplevel, "config", "--get", "remote.origin.url") === undefined)
    return false;
  const text = readSwitch(toplevel);
  return text !== undefined && switchEnabled(text);
}
function frEnabled(toplevel) {
  try {
    for (const entry of readdirSync2(`${toplevel}/.devcontainer`)) {
      if (existsSync2(`${toplevel}/.devcontainer/${entry}/devcontainer.json`))
        return true;
    }
  } catch {}
  if (isDir2(`${toplevel}/docs/fr/plans`))
    return true;
  if (isDir2(`${toplevel}/docs/fr/implemented/plans`))
    return true;
  if (isDir2(`${toplevel}/docs/fr/archived-plans`))
    return true;
  if (isDir2(`${toplevel}/docs/superpowers/plans`))
    return true;
  if (isDir2(`${toplevel}/docs/superpowers/implemented/plans`))
    return true;
  if (isDir2(`${toplevel}/docs/superpowers/archived-plans`))
    return true;
  if (placementEnabled(toplevel))
    return true;
  if (!switchRefMaybe(toplevel))
    return false;
  const paths = frPaths(toplevel);
  if (paths === null)
    return false;
  if (paths.placement === "quiet" || paths.placement === "stealth")
    return true;
  return paths.plansDir !== undefined && isAbsolute4(paths.plansDir) && isDir2(paths.plansDir);
}
function gitDirsDiffer(toplevel) {
  const common = git(toplevel, "rev-parse", "--git-common-dir");
  const gitdir = git(toplevel, "rev-parse", "--git-dir");
  if (common === undefined || gitdir === undefined)
    return false;
  const rcommon = realpath(isAbsolute4(common) ? common : `${toplevel}/${common}`);
  const rgitdir = realpath(isAbsolute4(gitdir) ? gitdir : `${toplevel}/${gitdir}`);
  return rcommon !== rgitdir;
}
function hasContainerEvidence() {
  return existsSync2("/.dockerenv") || existsSync2("/run/.containerenv") || !!process.env.KUBERNETES_SERVICE_HOST;
}
function branchDrift(toplevel, markerBranch) {
  if (!markerBranch)
    return;
  const head = git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD");
  if (head === undefined)
    return;
  return head !== markerBranch ? { marker: markerBranch, head } : undefined;
}
function readMarker(toplevel) {
  try {
    return JSON.parse(readFileSync2(`${toplevel}/.fr-isolation`, "utf-8"));
  } catch {
    return null;
  }
}
function hasValidIsolationMarker(toplevel) {
  const markerPath = `${toplevel}/.fr-isolation`;
  if (!existsSync2(markerPath))
    return false;
  try {
    const marker = JSON.parse(readFileSync2(markerPath, "utf-8"));
    const mode = marker.mode ?? "worktree";
    const recorded = marker.toplevel ? realpath(marker.toplevel) : "";
    if (recorded !== toplevel)
      return false;
    switch (mode) {
      case "worktree":
        return gitDirsDiffer(toplevel) && !branchDrift(toplevel, marker.branch);
      case "external":
        return hasContainerEvidence();
      default:
        return false;
    }
  } catch {
    return false;
  }
}
function globMatch(pattern, value) {
  const escaped = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*");
  return new RegExp(`^${escaped}$`).test(value);
}
var PROTECTED_FILES = [".fr/isolation-allow", ".fr-isolation-allow", ".fr-isolation"];
function sameFile(a, b) {
  try {
    const sa = statSync4(a);
    const sb = statSync4(b);
    return sa.dev === sb.dev && sa.ino === sb.ino;
  } catch {
    return false;
  }
}
function allowlistProtected(toplevel, file, rel) {
  const lc = rel.replace(/[A-Z]/g, (c) => c.toLowerCase());
  if (/\/\/|\/\.\.?\//.test(`/${lc}/`))
    return true;
  if (PROTECTED_FILES.includes(lc))
    return true;
  if (existsSync2(file) && PROTECTED_FILES.some((p) => sameFile(file, join4(toplevel, p))))
    return true;
  const name = lc.slice(lc.lastIndexOf("/") + 1);
  if (!/[^\x20-\x7e]/.test(name))
    return false;
  const segments = lc.split("/");
  if (segments.length === 1 || segments.length === 2 && segments[0] === ".fr")
    return true;
  const parent = dirname(file);
  return sameFile(parent, toplevel) || sameFile(parent, join4(toplevel, ".fr"));
}
function matchesAllowlist(toplevel, file) {
  const fresh = `${toplevel}/.fr/isolation-allow`;
  const allowPath = isFile2(fresh) || transitionEnded() ? fresh : `${toplevel}/.fr-isolation-allow`;
  if (!isFile2(allowPath))
    return false;
  const dir = nearestExistingAncestor(file);
  const rdir = dir ? realpath(dir) : dirname(file);
  const tail = dir ? file.slice(dir.length) : "";
  const rfile = `${rdir}${tail}`;
  const rel = relative(toplevel, rfile);
  if (rel.startsWith(".."))
    return false;
  if (allowlistProtected(toplevel, rfile, rel))
    return false;
  const lines = readFileSync2(allowPath, "utf-8").split(`
`);
  for (const raw of lines) {
    const pattern = raw.trim();
    if (!pattern || pattern.startsWith("#"))
      continue;
    if (globMatch(pattern, rel))
      return true;
  }
  return false;
}
function resolvedDir(path) {
  return isDir2(path) ? realpath(path) : null;
}
function quietWorktreePath(common) {
  if (basename(common) !== ".git")
    return null;
  const home = process.env.HOME || homedir2();
  if (!home)
    return null;
  return join4(home, ".cache", "fr", "worktrees", basename(dirname(common)), "fr");
}
function configTreeOk(depth, names) {
  return names.filter((n) => n !== "").every((n) => {
    if (depth === 0)
      return n.startsWith(".fr/") && n.length > 4;
    const at = n.indexOf("/.fr/");
    return at > 0 && !n.slice(0, at).includes("/") && n.length > at + 5;
  });
}
function configCheckoutOk(toplevel, depth) {
  const tree = git(toplevel, "ls-tree", "-r", "--name-only", "HEAD");
  return tree !== undefined && configTreeOk(depth, tree.split(`
`));
}
function isQuietFrWorktree(toplevel) {
  try {
    if (!statSync4(join4(toplevel, ".git")).isFile())
      return false;
  } catch {
    return false;
  }
  const rawCommon = commonDirOf(toplevel);
  const common = rawCommon === null ? null : resolvedDir(rawCommon);
  if (common === null)
    return false;
  const rawWant = quietWorktreePath(common);
  if (rawWant === null)
    return false;
  const branch = ["fr", "fr-config"].find((name) => resolvedDir(join4(dirname(rawWant), name)) === toplevel);
  if (branch === undefined)
    return false;
  if (git(toplevel, "symbolic-ref", "--quiet", "HEAD") !== `refs/heads/${branch}`)
    return false;
  if (branch === "fr-config" && !configCheckoutOk(toplevel, 0))
    return false;
  if (git(toplevel, "config", "--get", "remote.origin.url") === undefined)
    return false;
  const text = readSwitch(toplevel);
  return text !== undefined && switchIsQuiet(text);
}
function switchIsQuiet(text) {
  const live = text.split(`
`).map((raw) => raw.replace(/\r$/, "")).filter((line) => line.includes("placement") && !line.replace(/^\s+/, "").startsWith("#"));
  return live.length === 1 && live[0] === "placement: quiet";
}
function localRepo(repo) {
  if (/^(\/|\.\/|\.\.\/|~|file:\/\/)/.test(repo))
    return true;
  return !repo.includes(":");
}
function repoDir(repo) {
  let p = repo.startsWith("file://") ? repo.slice("file://".length) : repo;
  if (p.startsWith("~/"))
    p = join4(process.env.HOME || homedir2(), p.slice(2));
  return isAbsolute4(p) ? resolvedDir(p) : null;
}
function sameRepo(a, b) {
  if (localRepo(a) && localRepo(b)) {
    const ra = repoDir(a);
    return ra !== null && ra === repoDir(b);
  }
  return a.replace(/\/$/, "") === b.replace(/\/$/, "");
}
function stealthHeadMatches(name, branch, head) {
  if (!/^stealth--./.test(name))
    return false;
  if (branch === head)
    return true;
  return head === `${branch}-config` && /^stealth--.+-config$/.test(name);
}
function isStealthClone(toplevel) {
  if (!isDir2(join4(toplevel, ".git")))
    return false;
  if (!/^stealth--./.test(basename(toplevel)))
    return false;
  const url = git(toplevel, "config", "--get", "remote.origin.url");
  const head = git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD");
  if (url === undefined || head === undefined)
    return false;
  const parent = dirname(toplevel);
  let entries;
  try {
    entries = readdirSync2(parent);
  } catch {
    return false;
  }
  for (const entry of entries.sort()) {
    const ws = join4(parent, entry);
    if (!existsSync2(join4(ws, ".fr-isolation")))
      continue;
    const marker = readMarker(ws);
    if (!marker || marker.placement !== "stealth")
      continue;
    const ref = marker.tracking?.ref;
    if (typeof ref !== "string")
      continue;
    const at = ref.lastIndexOf("@");
    if (at <= 0 || at === ref.length - 1)
      continue;
    const branch = ref.slice(at + 1);
    if (branch.includes(":") || branch.startsWith("-"))
      continue;
    if (!stealthHeadMatches(basename(toplevel), branch, head))
      continue;
    if (branch !== head && !configCheckoutOk(toplevel, 1))
      continue;
    if (!sameRepo(ref.slice(0, at), url))
      continue;
    const wsTop = resolvedDir(ws);
    if (wsTop !== null && hasValidIsolationMarker(wsTop))
      return true;
  }
  return false;
}
function placementWriteTarget(toplevel) {
  return isQuietFrWorktree(toplevel) || isStealthClone(toplevel);
}
function resolveMarker(file) {
  const dir = nearestExistingAncestor(file);
  if (!dir)
    return { toplevel: null, frEnabled: false, hasValidMarker: false };
  const toplevel = gitToplevel(dir);
  if (!toplevel)
    return { toplevel: null, frEnabled: false, hasValidMarker: false };
  const enabled = frEnabled(toplevel);
  if (!enabled)
    return { toplevel, frEnabled: false, hasValidMarker: false };
  const hasValidMarker = hasValidIsolationMarker(toplevel);
  if (hasValidMarker)
    return { toplevel, frEnabled: true, hasValidMarker };
  if (placementWriteTarget(toplevel))
    return { toplevel, frEnabled: true, hasValidMarker, placementTarget: true };
  const marker = existsSync2(`${toplevel}/.fr-isolation`) ? readMarker(toplevel) : null;
  const drift = marker && (marker.mode ?? "worktree") === "worktree" ? branchDrift(toplevel, marker.branch) : undefined;
  return { toplevel, frEnabled: true, hasValidMarker, drift };
}

// packages/fr-harness-core/src/pin.ts
var PIN_ENV_KEY = "FR_HARNESS_FR";
var HARNESS_ENV_KEY = "FR_HARNESS";
var DEFAULT_IDENTIFY_TIMEOUT_MS = 1e4;
function frIdentify(timeoutMs = DEFAULT_IDENTIFY_TIMEOUT_MS) {
  return async () => {
    const answer = await runFr(["--identity"], { timeoutMs });
    return answer.code === 0 ? answer.stdout : undefined;
  };
}
function createIdentityOnce(identify) {
  let pinned;
  return () => pinned ??= identify().then((raw) => (raw ?? "").split(`
`)[0]?.trim() || undefined, () => {
    return;
  });
}
var PIN_PREFIX = new RegExp(`^export (?:${PIN_ENV_KEY}='(?:[^']|'\\\\'')*' )?${HARNESS_ENV_KEY}=[a-z][a-z0-9-]*; `);
function stripPinPrefix(command) {
  return command.replace(PIN_PREFIX, "");
}

// packages/fr-harness-core/src/guard.ts
var S = "[ \\t\\n\\v\\f\\r]";
var NS = "[^ \\t\\n\\v\\f\\r]";
var CD_TARGET = new RegExp(`^${S}*cd${S}+("([^"]+)"|'([^']+)'|([^ \\t\\n\\v\\f\\r;&|]+))`);
var CD_STRIP = new RegExp(`^${S}*cd${S}+("[^"]+"|'[^']+'|[^ \\t\\n\\v\\f\\r;&|]+)${S}*(&&|;)${S}*`);
var ENV_PREFIX = new RegExp(`^${S}*(env${S}+)?([A-Za-z_][A-Za-z0-9_]*=${NS}*${S}+)+`);
var UV_RUN = new RegExp(`^${S}*uv${S}+run${S}+`);
var FR_INFO = new RegExp(`^${S}*fr${S}+(init(${S}|$)|skills(${S}|$)|--version(${S}|$))`);
var FR_RUN_START = new RegExp(`^${S}*fr${S}+run${S}+start(${S}|$)`);
var FR_ISOLATION = new RegExp(`^${S}*fr${S}+isolation(${S}|$)`);
function realDir(path) {
  try {
    if (!statSync5(path).isDirectory())
      return;
    return realpathSync3(path);
  } catch {
    return;
  }
}
function under(path, root) {
  return `${path}/`.startsWith(`${root}/`);
}
function toplevelOf(dir) {
  const top = git(dir, "rev-parse", "--show-toplevel");
  return top === undefined ? undefined : realDir(top);
}
function resolveFrom(base, path) {
  return realDir(isAbsolute5(path) ? path : join5(base, path)) ?? path;
}
function markerValid(dir) {
  if (realDir(dir) === undefined)
    return false;
  const top = toplevelOf(dir);
  if (!top)
    return false;
  const markerPath = join5(top, ".fr-isolation");
  if (!existsSync3(markerPath))
    return false;
  let marker;
  try {
    marker = JSON.parse(readFileSync3(markerPath, "utf-8"));
  } catch {
    return false;
  }
  if (!marker || typeof marker !== "object" || Array.isArray(marker))
    return false;
  const fields = marker;
  const recorded = typeof fields.toplevel === "string" ? fields.toplevel : "";
  const mode = typeof fields.mode === "string" && fields.mode !== "" ? fields.mode : "worktree";
  const rrecorded = recorded === "" ? "" : realDir(recorded) ?? recorded;
  if (rrecorded !== top)
    return false;
  if (mode === "worktree") {
    const common = git(top, "rev-parse", "--git-common-dir") ?? "";
    const gitdir = git(top, "rev-parse", "--git-dir") ?? "";
    return resolveFrom(top, common) !== resolveFrom(top, gitdir);
  }
  if (mode === "external") {
    return existsSync3("/.dockerenv") || existsSync3("/run/.containerenv") || !!process.env.KUBERNETES_SERVICE_HOST;
  }
  return false;
}
function stripCommandPrefix(line) {
  return line.replace(ENV_PREFIX, "").replace(UV_RUN, "");
}
function shellGateFailed(error) {
  return `fr-isolation: the shell gate failed while judging this command (${String(error)}), so it is ` + "refused (fail closed). Retry it; if it keeps failing, run it from the isolation worktree. " + "See plugins/super-fr/rules/fr-isolation-required.md.";
}
function commandFirstLine(command, options = {}) {
  const first = command.split(`
`)[0] ?? "";
  return options.pinPrefixed ? stripPinPrefix(first) : first;
}
function healOrphaned(sentinel, rroot) {
  if (readWorkspaces(sentinel).length === 0)
    return false;
  if (!sentinelLock(sentinel, 20))
    return false;
  try {
    const workspaces = readWorkspaces(sentinel);
    let live = true;
    const listing = workspaces.length > 0 ? git(rroot, "worktree", "list", "--porcelain") : undefined;
    if (listing !== undefined) {
      const listed = new Set;
      for (const line of listing.split(`
`)) {
        if (!line.startsWith("worktree "))
          continue;
        const real = realDir(line.slice("worktree ".length));
        if (real)
          listed.add(real);
      }
      live = false;
      for (const ws of workspaces) {
        const real = realDir(join5(process.env.HOME ?? "", ".cache", "fr", ws));
        if (real && listed.has(real)) {
          live = true;
          break;
        }
      }
    }
    if (!live && sentinelOwns(sentinel)) {
      rmSync2(sentinel, { force: true });
      return true;
    }
    return false;
  } finally {
    sentinelUnlock(sentinel);
  }
}
var STANDARD = "fr pipeline active \u2014 ALL base-repo commands are gated (not just git/gh), so work runs in the isolation worktree. Where is this session's workspace? `fr isolation status`. No workspace yet? `fr isolation up --branch <name>` (prefix `FR_ISOLATION_TARGET=worktree` if this repo has no devcontainer profile). Then run via `fr isolation exec -- \u2026`, or lead with `cd <worktree> && \u2026` to work from the worktree cwd. Working in a DIFFERENT repo? `cd <other-repo> && fr isolation up --branch <name>` is allowed from here \u2014 enter that repo's isolation and work from its worktree. LAST RESORT, and rarely right: `fr isolation down --all` acts on EVERY workspace in this repo, including other sessions' \u2014 a workspace with no PR yet is torn down with whatever was uncommitted in it. `fr isolation down --all --dry-run` shows its blast radius first (what it would tear down or keep, and whose sessions are bound), and tearing down another session's workspace needs `--yes`. See plugins/super-fr/skills/fr-isolation (exec-bridge discipline, #265/#279/#329/#421/#432).";
function gone(target) {
  return `fr-isolation: \`${target}\` no longer exists, so this \`cd\` cannot succeed \u2014 an fr workspace is removed once its branch merges, and unused ones are GC'd after 48h. Where are this session's live workspaces? \`fr isolation status\`. Start a fresh one with \`fr isolation up --branch <name>\` (prefix \`FR_ISOLATION_TARGET=worktree\` if this repo has no devcontainer profile) and work from the path it reports; \`fr isolation exec -- \u2026\` runs a one-off there. A live pipeline still gates base-repo commands \u2014 that part is unchanged. See plugins/super-fr/rules/fr-isolation-required.md (#432).`;
}
function sameRepoWorktree(path) {
  return `fr-isolation: \`${path}\` is a linked worktree of THIS repo, but it carries no valid \`.fr-isolation\` marker, so it is not an isolation workspace. Run \`fr isolation up --branch <branch>\` (allowed from here) and work from the workspace it reports, or add this path to FR_CD_ALLOW_PREFIXES if it is a worktree you manage yourself. See plugins/super-fr/rules/fr-isolation-required.md.`;
}
function otherFrRepo(repo) {
  return `fr-isolation: \`${repo}\` is not an fr isolation workspace (no valid \`.fr-isolation\` marker), so a live pipeline elsewhere does not open it for general work \u2014 reaching another repo is for entering ITS isolation, not for running anything there. Do: \`cd ${repo} && fr isolation up --branch <branch>\` (allowed from here; prefix \`FR_ISOLATION_TARGET=worktree\` if that repo has no devcontainer profile), then run the command from the worktree it reports. See plugins/super-fr/rules/fr-isolation-required.md (#421).`;
}
function otherPlainRepo(repo, rroot) {
  return `fr-isolation: \`${repo}\` is not fr-managed, so there is no isolation to enter and this hook has no opinion about that repo's own tooling \u2014 the deny is only about a live pipeline in \`${rroot}\` reaching sideways mid-run. Finish or end this pipeline (\`fr isolation down\`), or run the command from a session that holds no pipeline. FR_BASE_OK=1 also disables the gate, but the hook reads it from its OWN environment: an inline \`FR_BASE_OK=1 <cmd>\` is not parsed, so it has to be set where the harness is launched. See plugins/super-fr/rules/fr-isolation-required.md (#421).`;
}
function decideShell(command, cwd, sessionID, options = {}) {
  try {
    return decide(command, cwd, sessionID, options);
  } catch (error) {
    return options.failClosed ? shellGateFailed(error) : undefined;
  }
}
function decide(command, cwd, sessionID, options) {
  if (!sessionID)
    return;
  const sentinel = sentinelPath(sessionID);
  try {
    if (!statSync5(sentinel).isFile())
      return;
  } catch {
    return;
  }
  try {
    const now = new Date;
    utimesSync(sentinel, now, now);
  } catch {}
  const repoRoot = readRepoRoot(sentinel);
  if (!repoRoot || !cwd)
    return;
  const rcwd = realDir(cwd);
  const rroot = realDir(repoRoot);
  if (!rcwd || !rroot)
    return;
  if (!under(rcwd, rroot))
    return;
  if (markerValid(rroot))
    return;
  const first = commandFirstLine(command, options);
  const home = process.env.HOME ?? "";
  let cdTarget = "";
  let cdStrip = false;
  let cdOtherRepo = "";
  let cdSameRepoWorktree = false;
  let rtarget;
  const match = CD_TARGET.exec(first);
  if (match)
    cdTarget = (match[2] ?? "") + (match[3] ?? "") + (match[4] ?? "");
  if (cdTarget) {
    if (cdTarget.startsWith("~"))
      cdTarget = home + cdTarget.slice(1);
    if (!cdTarget.startsWith("/"))
      cdTarget = `${rcwd}/${cdTarget}`;
    rtarget = realDir(cdTarget);
    if (rtarget) {
      if (under(rtarget, rroot)) {
        cdStrip = true;
      } else {
        const rtop = toplevelOf(rtarget);
        if (rtop) {
          if (rtop === rtarget)
            cdStrip = true;
          const tcommon = git(rtarget, "rev-parse", "--git-common-dir");
          const rcommon = git(rroot, "rev-parse", "--git-common-dir");
          if (tcommon !== undefined && rcommon !== undefined) {
            const t = realDir(isAbsolute5(tcommon) ? tcommon : resolve2(rtarget, tcommon));
            const r = realDir(isAbsolute5(rcommon) ? rcommon : resolve2(rroot, rcommon));
            if (t && r && t === r)
              cdSameRepoWorktree = true;
          }
          if (!under(rtop, rroot)) {
            cdOtherRepo = rtop;
            if (process.env.FR_BASE_OK === "1" || markerValid(rtarget))
              return;
          }
        }
        const prefixes = process.env.FR_CD_ALLOW_PREFIXES || `${home}/.cache/fr/worktrees:/tmp:${process.env.TMPDIR ?? ""}`;
        for (const prefix of prefixes.split(":")) {
          if (!prefix)
            continue;
          const rprefix = realDir(prefix);
          if (rprefix && under(rtarget, rprefix))
            return;
        }
      }
    }
  }
  let rest = first;
  if (cdStrip)
    rest = rest.replace(CD_STRIP, "");
  rest = stripCommandPrefix(rest);
  if (FR_INFO.test(rest))
    return;
  if (FR_RUN_START.test(rest))
    return;
  if (FR_ISOLATION.test(rest))
    return;
  if (healOrphaned(sentinel, rroot))
    return;
  if (cdTarget && realDir(cdTarget) === undefined)
    return gone(cdTarget);
  if (cdSameRepoWorktree)
    return sameRepoWorktree(cdOtherRepo || rtarget || "");
  if (cdOtherRepo)
    return frEnabled(cdOtherRepo) ? otherFrRepo(cdOtherRepo) : otherPlainRepo(cdOtherRepo, rroot);
  return STANDARD;
}

// packages/fr-harness-core/src/edit.ts
import { lstatSync, readlinkSync } from "fs";
import { homedir as homedir3 } from "os";
import { dirname as dirname2, join as join6, resolve as resolve3 } from "path";
function expandHome(target) {
  const home = process.env.HOME || homedir3();
  if (target === "~")
    return home;
  if (target.startsWith("~/"))
    return join6(home, target.slice(2));
  return target;
}
function normalizeTarget(directory, target) {
  let resolved = resolve3(directory, expandHome(target));
  for (let hops = 0;hops < 40; hops += 1) {
    let stat;
    try {
      stat = lstatSync(resolved);
    } catch (error) {
      if (error.code === "ENOENT")
        return resolved;
      throw new Error(`fr-isolation: cannot inspect target symlink: ${resolved}`);
    }
    if (!stat.isSymbolicLink())
      return resolved;
    resolved = resolve3(dirname2(resolved), readlinkSync(resolved));
  }
  throw new Error("fr-isolation: target symlink chain exceeds 40 hops");
}
function decideEditPath(directory, target, resolve4 = resolveMarker) {
  let file;
  try {
    file = normalizeTarget(directory, target);
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
  const resolution = resolve4(file);
  if (!resolution.toplevel || !resolution.frEnabled)
    return;
  if (resolution.hasValidMarker)
    return;
  if (resolution.placementTarget)
    return;
  if (matchesAllowlist(resolution.toplevel, file))
    return;
  if (resolution.drift) {
    const { marker, head } = resolution.drift;
    return `fr-isolation: edit to \`${target}\` blocked \u2014 this workspace was registered for ` + `${marker} but has ${head} checked out, so fr's state no longer describes it. ` + `Switch back with \`git switch ${marker}\`; to keep working on ${head}, then give ` + `it its own workspace with \`fr isolation up --branch ${head}\` (#553).`;
  }
  return `fr-isolation: edit to \`${target}\` blocked \u2014 not inside an fr-isolation ` + "workspace." + switchDifferNote(resolution.toplevel) + " Enter isolation (`fr isolation up --branch <branch>` / fr-goal) and edit in the " + "worktree; or add the path to `.fr/isolation-allow`; or set FR_BASE_OK=1 for " + "a deliberate base-clone edit. See ~/.claude/rules/fr-isolation-required.md (#328).";
}
function decideUnresolvableTarget(directory) {
  let resolution;
  try {
    resolution = resolveMarker(normalizeTarget(directory, ".fr-unresolvable-patch-target"));
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
  if (!resolution.toplevel || !resolution.frEnabled)
    return;
  if (!resolution.hasValidMarker) {
    return "fr-isolation: edit with an unresolvable patch target blocked \u2014 not inside an fr-isolation " + "workspace. Enter isolation (`fr isolation up --branch <branch>` / fr-goal) and edit in the worktree; " + "or add the path to `.fr/isolation-allow`; or set FR_BASE_OK=1 for a deliberate " + "base-clone edit. See ~/.claude/rules/fr-isolation-required.md (#328).";
  }
  return "fr-isolation: edit with an unresolvable patch target blocked";
}

// packages/fr-harness-core/src/approval.ts
import { existsSync as existsSync4, statSync as statSync7 } from "fs";
import { join as join8 } from "path";

// packages/fr-harness-core/src/binding.ts
import { readFileSync as readFileSync4, statSync as statSync6 } from "fs";
import { join as join7 } from "path";
function sessionsDir(env = process.env) {
  const override = env.FR_SESSIONS_DIR;
  if (typeof override === "string" && override !== "")
    return override;
  const home = env.HOME;
  return typeof home === "string" && home !== "" ? join7(home, ".cache", "fr", "sessions") : undefined;
}
function indexableSession(sessionID) {
  return sessionID !== "" && !sessionID.includes("/") && sessionID !== "." && sessionID !== "..";
}
function boundWorktree(sessionID, env = process.env) {
  try {
    if (!indexableSession(sessionID))
      return;
    const dir = sessionsDir(env);
    if (!dir)
      return;
    const index = JSON.parse(readFileSync4(join7(dir, `${sessionID}.json`), "utf8"));
    if (typeof index !== "object" || index === null || Array.isArray(index))
      return;
    const worktree = index.worktree;
    if (typeof worktree !== "string" || worktree === "")
      return;
    return statSync6(worktree).isDirectory() ? worktree : undefined;
  } catch {
    return;
  }
}

// packages/fr-harness-core/src/approval.ts
var SHELLS = new Set(["sh", "bash", "zsh", "dash", "ksh"]);
var RESERVED = new Set(["if", "then", "elif", "else", "do", "while", "until", "!", "{"]);
var WRAPPERS = {
  env: new Set(["-u", "-C", "-S", "-P"]),
  command: new Set,
  builtin: new Set,
  exec: new Set(["-a"]),
  nohup: new Set,
  time: new Set,
  xargs: new Set(["-I", "-L", "-n", "-P", "-s", "-d", "-E", "-a", "-J", "-R", "-S"]),
  sudo: new Set(["-u", "-g", "-h", "-p", "-C", "-D", "-U", "-r", "-t"]),
  doas: new Set(["-u", "-C"]),
  nice: new Set(["-n"]),
  timeout: new Set(["-s", "-k", "--signal", "--kill-after"]),
  stdbuf: new Set(["-i", "-o", "-e"]),
  caffeinate: new Set(["-t", "-w"])
};
var UV_RUN_VALUES = new Set(["--with", "--project", "--directory", "--python", "--package", "--extra", "--group", "--env-file", "-p"]);
var API_VALUES = new Set(["-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache", "-p", "--preview"]);
var API_FIELDS = new Set(["-f", "-F", "--field", "--raw-field"]);
var ALWAYS_MUTATIONS = [
  "mergePullRequest",
  "enqueuePullRequest",
  "enablePullRequestAutoMerge",
  "markPullRequestReadyForReview",
  "addLabelsToLabelable",
  "removeLabelsFromLabelable",
  "clearLabelsFromLabelable"
];
var LABEL_MUTATIONS = ["updatePullRequest", "updateIssue"];
var APPROVAL_LABELS = new Set(["approved-fr", "preapproved-fr", "fr-queue:release"]);
var MAX_DEPTH = 4;
function addProtected(label) {
  return APPROVAL_LABELS.has(label) || label.startsWith("gate:") && label.endsWith("-passed");
}
function removeProtected(label) {
  return label.startsWith("gate:") && !label.endsWith("-passed");
}
function defProtected(label) {
  return APPROVAL_LABELS.has(label) || label.startsWith("gate:");
}
function namesProtected(text) {
  return text.includes("approved-fr") || text.includes("fr-queue:release") || /gate:[a-z0-9@._-]*-passed/.test(text);
}
function lex(s) {
  const cmds = [{ words: [], sep: "", bodies: [] }];
  const pending = [];
  let w = "";
  let inWord = false;
  let redirect = false;
  let heredoc = 0;
  const n = s.length;
  const endWord = () => {
    if (inWord) {
      if (heredoc)
        pending.push({ cmd: cmds.length - 1, delim: w, strip: heredoc === 2 });
      else if (!redirect)
        cmds[cmds.length - 1].words.push(w);
      heredoc = 0;
      redirect = false;
    }
    w = "";
    inWord = false;
  };
  const endCmd = (sep) => {
    endWord();
    cmds[cmds.length - 1].sep = sep;
    cmds.push({ words: [], sep: "", bodies: [] });
  };
  let i = 0;
  while (i < n) {
    const c = s[i];
    if (c === " " || c === "\t") {
      endWord();
      i += 1;
    } else if (c === `
`) {
      endCmd(`
`);
      i += 1;
      for (const doc of pending.splice(0)) {
        let body = "";
        while (i < n) {
          let end = s.indexOf(`
`, i);
          if (end < 0)
            end = n;
          let line = s.slice(i, end);
          i = end + 1;
          if (doc.strip)
            line = line.replace(/^\t+/, "");
          if (line === doc.delim)
            break;
          body += `${line}
`;
        }
        cmds[doc.cmd].bodies.push(body);
      }
    } else if (c === "\\") {
      if (s[i + 1] === `
`) {
        i += 2;
      } else {
        if (i + 1 < n)
          w += s[i + 1];
        inWord = true;
        i += 2;
      }
    } else if (c === "'") {
      let end = s.indexOf("'", i + 1);
      if (end < 0)
        end = n;
      w += s.slice(i + 1, end);
      inWord = true;
      i = end + 1;
    } else if (c === '"') {
      i += 1;
      while (i < n && s[i] !== '"') {
        if (s[i] === "\\" && i + 1 < n && '$`"\\\n'.includes(s[i + 1])) {
          if (s[i + 1] !== `
`)
            w += s[i + 1];
          i += 2;
        } else {
          w += s[i];
          i += 1;
        }
      }
      inWord = true;
      i += 1;
    } else if (c === "$" && s[i + 1] === "'") {
      i += 2;
      while (i < n && s[i] !== "'") {
        if (s[i] === "\\" && i + 1 < n) {
          w += s[i + 1];
          i += 2;
        } else {
          w += s[i];
          i += 1;
        }
      }
      inWord = true;
      i += 1;
    } else if (c === "$" && s[i + 1] === "(") {
      endCmd("$(");
      i += 2;
    } else if (c === "#" && !inWord) {
      while (i < n && s[i] !== `
`)
        i += 1;
    } else if (c === ";") {
      endCmd(";");
      i += s[i + 1] === ";" || s[i + 1] === "&" ? 2 : 1;
    } else if (c === "&") {
      if (s[i + 1] === "&") {
        endCmd("&&");
        i += 2;
      } else if (s[i + 1] === ">") {
        endWord();
        redirect = true;
        i += 2;
        if (s[i] === ">")
          i += 1;
      } else {
        endCmd("&");
        i += 1;
      }
    } else if (c === "|") {
      if (s[i + 1] === "|") {
        endCmd("||");
        i += 2;
      } else {
        endCmd("|");
        i += s[i + 1] === "&" ? 2 : 1;
      }
    } else if (c === "(" || c === ")" || c === "`") {
      endCmd(c);
      i += 1;
    } else if (c === "<" || c === ">") {
      if (inWord && /^[0-9]+$/.test(w)) {
        w = "";
        inWord = false;
      } else {
        endWord();
      }
      if (s[i + 1] === "(") {
        endCmd("(");
        i += 2;
      } else if (s.startsWith("<<<", i)) {
        redirect = true;
        i += 3;
      } else if (s.startsWith("<<-", i)) {
        heredoc = 2;
        i += 3;
      } else if (s.startsWith("<<", i)) {
        heredoc = 1;
        i += 2;
      } else {
        i += 1;
        while (i < n && "<>&|".includes(s[i]))
          i += 1;
        redirect = true;
      }
    } else {
      w += c;
      inWord = true;
      i += 1;
    }
  }
  endCmd("");
  return cmds;
}
function basename2(word) {
  return word.slice(word.lastIndexOf("/") + 1);
}
var ASSIGNMENT = /^[A-Za-z_][A-Za-z0-9_]*\+?=/;
function head(words, from) {
  let i = from;
  const n = words.length;
  for (;; ) {
    while (i < n && (ASSIGNMENT.test(words[i]) || RESERVED.has(words[i])))
      i += 1;
    if (i >= n)
      return -1;
    const b = basename2(words[i]);
    if (Object.hasOwn(WRAPPERS, b)) {
      if (b === "command" && i + 1 < n && /^-[vV]/.test(words[i + 1]))
        return -1;
      const values = WRAPPERS[b];
      i += 1;
      while (i < n && words[i].startsWith("-") && words[i] !== "-") {
        if (words[i] === "--") {
          i += 1;
          break;
        }
        i += values.has(words[i]) ? 2 : 1;
      }
      if (b === "timeout" && i < n && /^[0-9.]+[smhd]?$/.test(words[i]))
        i += 1;
      continue;
    }
    if (b === "uv" && words[i + 1] === "run") {
      i += 2;
      while (i < n && words[i].startsWith("-"))
        i += UV_RUN_VALUES.has(words[i]) ? 2 : 1;
      continue;
    }
    return i;
  }
}
function shellReader(words) {
  const i = head(words, 0);
  if (i < 0 || !SHELLS.has(basename2(words[i])))
    return false;
  return words.slice(i + 1).every((x) => x.startsWith("-") && !/^-[A-Za-z]*c[A-Za-z]*$/.test(x));
}
function flagValues(args, names) {
  const out = [];
  for (let j = 0;j < args.length; j += 1) {
    for (const name of names) {
      if (args[j] === name && j + 1 < args.length)
        out.push(args[j + 1]);
      else if (args[j].startsWith(`${name}=`))
        out.push(args[j].slice(name.length + 1));
    }
  }
  return out;
}
function labelsOf(values) {
  return values.flatMap((v) => v.split(",")).map((l) => l.trim().toLowerCase());
}
function judgeApi(args) {
  let method = "";
  let route = "";
  let input = false;
  const fields = [];
  for (let j = 0;j < args.length; ) {
    const a = args[j];
    if (a === "-X" || a === "--method") {
      method = args[j + 1] ?? "";
      j += 2;
    } else if (a.startsWith("--method=")) {
      method = a.slice(9);
      j += 1;
    } else if (a.startsWith("-X")) {
      method = a.slice(2);
      j += 1;
    } else if (API_FIELDS.has(a)) {
      fields.push(args[j + 1] ?? "");
      j += 2;
    } else if (a.startsWith("--field=") || a.startsWith("--raw-field=")) {
      fields.push(a.slice(a.indexOf("=") + 1));
      j += 1;
    } else if (/^-[fF]./.test(a)) {
      fields.push(a.slice(2));
      j += 1;
    } else if (a === "--input") {
      input = true;
      j += 2;
    } else if (API_VALUES.has(a)) {
      j += 2;
    } else {
      if (!a.startsWith("-") && route === "")
        route = a;
      j += 1;
    }
  }
  method = method.toUpperCase() || (fields.length > 0 || input ? "POST" : "GET");
  route = route.replace(/^[a-z]+:\/\/[^/]*/i, "").replace(/^\/+/, "").replace(/\?.*$/, "").toLowerCase().replace(/%3a/g, ":");
  if (route === "graphql") {
    const text = args.join(" ");
    const hit = ALWAYS_MUTATIONS.find((m) => text.includes(m)) ?? (text.includes("labelIds") ? LABEL_MUTATIONS.find((m) => text.includes(m)) : undefined);
    return hit ? `gh api graphql ${hit}` : undefined;
  }
  if (method === "GET" || method === "HEAD")
    return;
  const matched = `gh api ${method} ${route}`;
  if (/(^|\/)pulls\/[^/]+\/merge$/.test(route))
    return matched;
  const issueLabels = /(^|\/)issues\/[^/]+\/labels(\/(.*))?$/.exec(route);
  if (issueLabels) {
    const name = issueLabels[3];
    if (name)
      return method === "DELETE" && removeProtected(name) ? matched : undefined;
    if (method === "PUT" || method === "DELETE")
      return matched;
    return fields.some((f) => namesProtected(f.toLowerCase())) ? matched : undefined;
  }
  const definition = /(^|\/)repos\/[^/]+\/[^/]+\/labels\/(.+)$/.exec(route);
  if (definition)
    return (method === "PATCH" || method === "DELETE") && defProtected(definition[2]) ? matched : undefined;
  if (/(^|\/)(issues|pulls)\/[^/]+$/.test(route) && fields.some((f) => f.startsWith("labels")))
    return matched;
  return;
}
function judgeGh(args) {
  if (args.includes("--help") || args.includes("-h"))
    return;
  const pos = [];
  for (let j = 0;j < args.length && pos.length < 2; ) {
    if (args[j] === "-R" || args[j] === "--repo")
      j += 2;
    else {
      if (!args[j].startsWith("-"))
        pos.push(args[j]);
      j += 1;
    }
  }
  const [sub, verb] = pos;
  if (sub === "pr" && verb === "merge")
    return "gh pr merge";
  if (sub === "pr" && verb === "ready")
    return args.some((a) => a === "--undo" || a.startsWith("--undo=")) ? undefined : "gh pr ready";
  if ((sub === "pr" || sub === "issue") && verb === "edit") {
    const added = labelsOf(flagValues(args, ["--add-label"])).find(addProtected);
    if (added !== undefined)
      return `gh ${sub} edit --add-label ${added}`;
    const removed = labelsOf(flagValues(args, ["--remove-label"])).find(removeProtected);
    if (removed !== undefined)
      return `gh ${sub} edit --remove-label ${removed}`;
    return;
  }
  if ((sub === "pr" || sub === "issue") && verb === "create") {
    const added = labelsOf(flagValues(args, ["--label", "-l"])).find(addProtected);
    return added === undefined ? undefined : `gh ${sub} create --label ${added}`;
  }
  if (sub === "label" && (verb === "delete" || verb === "edit")) {
    const at = args.indexOf(verb);
    const named = args.slice(at + 1).map((a) => a.toLowerCase()).find(defProtected);
    return named === undefined ? undefined : `gh label ${verb} ${named}`;
  }
  if (sub === "api")
    return judgeApi(args.slice(args.indexOf("api") + 1));
  return;
}
function judgeWords(words, from, depth) {
  const i = head(words, from);
  if (i < 0)
    return;
  const b = basename2(words[i]);
  if (b === "gh")
    return judgeGh(words.slice(i + 1));
  if (SHELLS.has(b)) {
    for (let j = i + 1;j < words.length && words[j].startsWith("-") && words[j] !== "--"; j += 1) {
      if (/^-[A-Za-z]*c[A-Za-z]*$/.test(words[j]))
        return j + 1 < words.length ? judge(words[j + 1], depth + 1) : undefined;
    }
    return;
  }
  if (b === "fr" && words[i + 1] === "isolation" && words[i + 2] === "exec") {
    const k2 = words.indexOf("--", i + 3);
    if (k2 < 0)
      return;
    return words.length - k2 - 1 === 1 ? judge(words[k2 + 1], depth + 1) : judgeWords(words, k2 + 1, depth);
  }
  const k = words.indexOf("--", i + 1);
  return k < 0 ? undefined : judgeWords(words, k + 1, depth);
}
function judge(s, depth) {
  if (depth > MAX_DEPTH)
    return;
  const cmds = lex(s);
  const pipeline = [];
  let id = 0;
  cmds.forEach((cmd, k) => {
    pipeline[k] = id;
    if (cmd.sep !== "|")
      id += 1;
  });
  for (let k = 0;k < cmds.length; k += 1) {
    const matched = judgeWords(cmds[k].words, 0, depth);
    if (matched)
      return matched;
    if (cmds[k].bodies.length === 0)
      continue;
    if (!cmds.some((other, m) => pipeline[m] === pipeline[k] && shellReader(other.words)))
      continue;
    for (const body of cmds[k].bodies) {
      const inBody = judge(body, depth + 1);
      if (inBody)
        return inBody;
    }
  }
  return;
}
function matchApprovalCommand(command) {
  try {
    if (!command.includes("gh") || !/merge|ready|label|enqueue|approved|passed|fr-queue/i.test(command))
      return;
    return judge(command, 0);
  } catch {
    return;
  }
}
function isDir3(path) {
  try {
    return statSync7(path).isDirectory();
  } catch {
    return false;
  }
}
function runWorkspace(sessionIDs) {
  try {
    for (const id of sessionIDs) {
      const bound = boundWorktree(id);
      if (bound)
        return `workspace ${bound}`;
    }
    for (const id of sessionIDs) {
      if (!id || id.includes("/"))
        continue;
      const sentinel = sentinelPath(id);
      if (!existsSync4(sentinel))
        continue;
      const repoRoot = readRepoRoot(sentinel);
      if (!repoRoot)
        continue;
      const ws = readWorkspaces(sentinel).map((entry) => join8(frHome(), ".cache", "fr", entry)).find(isDir3);
      return ws ? `workspace ${ws}` : `its fr pipeline in ${repoRoot}`;
    }
  } catch {}
  return;
}
function approvalRefusal(matched, where) {
  return `fr-approval-guard: this session works on an fr run (${where}), so it may not run \`${matched}\`. ` + "Merging a PR, marking one ready, adding approved-fr, preapproved-fr or a gate's pass label, and " + "removing a gate's label are the operator's, or a session's outside the run: ask the operator.";
}
async function decideApproval(command, sessionIDs) {
  try {
    const matched = matchApprovalCommand(command);
    if (!matched)
      return;
    const where = runWorkspace(await sessionIDs());
    return where ? approvalRefusal(matched, where) : undefined;
  } catch {
    return;
  }
}

// packages/fr-harness-core/src/push.ts
import { statSync as statSync8 } from "fs";
var SP = "[ \\t\\n\\v\\f\\r]";
var NSP = "[^ \\t\\n\\v\\f\\r]";
var GIT_PUSH = new RegExp(`(^|[^A-Za-z0-9_])git(${SP}+-${NSP}+(${SP}+[^ \\t\\n\\v\\f\\r-]${NSP}*)?)*${SP}+push($|[^A-Za-z0-9_-])`);
var GH_TIMEOUT_MS = 20000;
function readPrState(cwd, resolve4 = () => resolveTool("gh"), runner = run) {
  const gh = resolve4();
  if (gh === null)
    return Promise.resolve({ code: null, stdout: "" });
  return runner(gh, ["pr", "view", "--json", "state"], { cwd, timeoutMs: GH_TIMEOUT_MS });
}
var defaultReader = (cwd) => readPrState(cwd);
function isGitPush(command) {
  return command.split(`
`).some((line) => GIT_PUSH.test(line));
}
async function decidePush(command, cwd, sessionID, readState = defaultReader) {
  try {
    if (!sessionID)
      return;
    try {
      if (!statSync8(sentinelPath(sessionID)).isFile())
        return;
    } catch {
      return;
    }
    if (!isGitPush(command))
      return;
    if (!cwd)
      return;
    const answer = await readState(cwd);
    if (answer.code !== 0 || !answer.stdout.trim())
      return;
    const state = JSON.parse(answer.stdout).state;
    if (state !== "MERGED" && state !== "CLOSED")
      return;
    return `Pre-push guard: this branch's PR is ${state}. Pushing here orphans the commit from ` + "`main` (#320 merge-race). Stop \u2014 cherry-pick the commit onto `main` (or open a fresh " + "branch/PR) instead. See plugins/super-fr/skills/fr-isolation (pre-push guard).";
  } catch {
    return;
  }
}

// packages/fr-opencode-plugin/src/sentinel.ts
var HARNESS_LABEL = "OpenCode";
function skillName(input) {
  if (!input || typeof input !== "object")
    return "";
  const args = input;
  for (const key of ["id", "name", "skill", "skill_name"]) {
    if (typeof args[key] === "string")
      return args[key];
  }
  return "";
}
function isPipelineSkillCall(event) {
  return !!event && event.tool === "skill" && event.status === "completed" && isPipelineSkill(skillName(event.input));
}
function writeSkillSentinel(event, cwd, key) {
  try {
    if (!isPipelineSkillCall(event) || !event)
      return;
    const sessionID = event.sessionID;
    if (typeof sessionID !== "string")
      return;
    writePipelineSentinel(sessionID, skillName(event.input), cwd, key);
  } catch {}
}

// packages/fr-opencode-plugin/src/bind.ts
import { resolve as resolve5 } from "path";

// packages/fr-harness-core/src/bind.ts
import { realpathSync as realpathSync4, statSync as statSync9 } from "fs";
import { isAbsolute as isAbsolute6, resolve as resolve4 } from "path";
var DEFAULT_BIND_TIMEOUT_MS = 20000;
var S2 = "[ \\t\\n\\v\\f\\r]";
var CD = new RegExp(`^${S2}*cd${S2}+("([^"]+)"|'([^']+)'|([^ \\t\\n\\v\\f\\r;&|]+))${S2}*(&&|;)${S2}*(.*)$`);
var ISOLATION_VERB = new RegExp(`^${S2}*fr${S2}+isolation${S2}+(up|exec)(${S2}|$)`);
var RUN_START = new RegExp(`^${S2}*fr${S2}+run${S2}+start(${S2}|$)`);
var BRANCH = new RegExp(`.*--branch(=|${S2}+)("([^"]+)"|'([^']+)'|([^ \\t\\n\\v\\f\\r]+))`);
function bindRunner(timeoutMs = DEFAULT_BIND_TIMEOUT_MS) {
  return (args, cwd) => runFr(args, { cwd, timeoutMs });
}
function realDir2(path) {
  try {
    return statSync9(path).isDirectory() ? realpathSync4(path) : undefined;
  } catch {
    return;
  }
}
function canBind(command, options = {}) {
  let first = commandFirstLine(command, options);
  const cd = CD.exec(first);
  if (cd)
    first = cd[6] ?? "";
  first = stripCommandPrefix(first);
  return ISOLATION_VERB.test(first) || RUN_START.test(first);
}
function bindArgs(command, cwd, sessionID, harness, home = process.env.HOME ?? "", options = {}) {
  let first = commandFirstLine(command, options);
  let repo = cwd;
  const cd = CD.exec(first);
  if (cd) {
    let target = (cd[2] ?? "") + (cd[3] ?? "") + (cd[4] ?? "");
    if (target.startsWith("~"))
      target = home + target.slice(1);
    const landed = realDir2(isAbsolute6(target) ? target : resolve4(cwd, target));
    if (!landed || realDir2(cwd) === undefined)
      return;
    repo = landed;
    first = cd[6] ?? "";
  }
  first = stripCommandPrefix(first);
  let verb = ISOLATION_VERB.exec(first)?.[1];
  if (!verb && RUN_START.test(first))
    verb = "up";
  if (!verb)
    return;
  const b = BRANCH.exec(first);
  const branch = b ? (b[3] ?? "") + (b[4] ?? "") + (b[5] ?? "") : "";
  return [
    "isolation",
    "attach",
    "--session",
    sessionID,
    "--repo",
    repo,
    ...branch ? ["--branch", branch] : [],
    "--harness",
    harness
  ];
}
function unbindArgs(sessionID) {
  return ["isolation", "detach", "--session", sessionID];
}

// packages/fr-harness-core/src/session-dir.ts
function sessionDirectory(info, fallback) {
  const directory = info.location?.directory;
  return typeof directory === "string" && directory !== "" ? directory : fallback;
}

// packages/fr-opencode-plugin/src/bind.ts
async function parentInfo(session, id) {
  try {
    const get = session?.get;
    if (typeof get !== "function")
      return { child: false };
    const info = await get.call(session, { sessionID: id });
    if (!info || typeof info !== "object")
      return { child: false };
    if (info.id !== id)
      return { child: false };
    if (typeof info.parentID === "string" && info.parentID !== "")
      return { child: true };
    return { child: false, info };
  } catch {
    return { child: false };
  }
}
function createBindHandler(options) {
  const runFr2 = options.runFr ?? bindRunner(options.timeoutMs ?? DEFAULT_BIND_TIMEOUT_MS);
  return async (event) => {
    try {
      if (!event || event.tool !== "shell" || event.status !== "completed")
        return;
      const sessionID = event.sessionID;
      if (typeof sessionID !== "string" || sessionID === "")
        return;
      const input = event.input ?? {};
      if (typeof input.command !== "string" || input.command === "")
        return;
      if (!canBind(input.command))
        return;
      const { child, info } = await parentInfo(options.session, sessionID);
      if (child)
        return;
      const sessionDir = info ? sessionDirectory(info, options.directory) : options.directory;
      const cwd = shellCwd(sessionDir, input.workdir);
      const args = bindArgs(input.command, cwd, sessionID, "opencode");
      if (!args)
        return;
      await runFr2(args, cwd);
    } catch {}
  };
}
function createUnbindHandler(options) {
  const runFr2 = options.runFr ?? bindRunner(options.timeoutMs ?? DEFAULT_BIND_TIMEOUT_MS);
  return async (event) => {
    try {
      if (!event || event.type !== "session.deleted")
        return;
      const sessionID = event.data?.sessionID;
      if (typeof sessionID !== "string" || sessionID === "")
        return;
      runFr2(unbindArgs(sessionID), options.directory).catch(() => {
        return;
      });
    } catch {}
  };
}
function shellCwd(directory, workdir) {
  return typeof workdir === "string" && workdir !== "" ? resolve5(directory, workdir) : directory;
}

// packages/fr-opencode-plugin/src/claim.ts
var SHARED_CLAIMED = Symbol.for("super-fr.fr-opencode-plugin.claim.claimed");
function sharedClaimed() {
  const slot = globalThis;
  return slot[SHARED_CLAIMED] ??= new Set;
}
var DEFAULT_TIMEOUT_MS = 20000;
function defaultRunFr(timeoutMs) {
  return async (cwd, args) => ({ code: (await runFr(args, { cwd, timeoutMs })).code });
}
async function childOf(session, id) {
  const get = session?.get;
  if (typeof get !== "function")
    return;
  const data = await get.call(session, { sessionID: id });
  if (!data || typeof data !== "object")
    return;
  if (typeof data.parentID !== "string" || data.parentID === "")
    return;
  if (typeof data.agent !== "string" || data.agent === "")
    return;
  const model = data.model;
  const named = model && typeof model.providerID === "string" && typeof model.id === "string" ? `${model.providerID}/${model.id}` : undefined;
  return { agent: data.agent, model: named, directory: sessionDirectory(data, "") || undefined };
}
function createClaimHandler(options) {
  const runFr2 = options.runFr ?? defaultRunFr(options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const claimed = options.claimed ?? new Set;
  return async (input) => {
    try {
      const sessionID = input?.sessionID;
      if (typeof sessionID !== "string" || sessionID === "")
        return;
      if (claimed.has(sessionID))
        return;
      claimed.add(sessionID);
      const child = await childOf(options.session, sessionID);
      if (!child)
        return;
      const args = ["run", "claim", "--open-unit", "--agent", sessionID, "--agent-type", child.agent];
      args.push("--harness", "opencode");
      if (child.model)
        args.push("--model", child.model);
      await runFr2(child.directory ?? options.directory, args);
    } catch {}
  };
}

// packages/fr-harness-core/src/idle.ts
var DEFAULT_IDLE_TIMEOUT_MS = 20000;
function idleCheck(timeoutMs = DEFAULT_IDLE_TIMEOUT_MS) {
  return async (cwd) => {
    const { code, stdout } = await runFr(["run", "check", "--idle", "--format", "json"], { cwd, timeoutMs });
    return { code, stdout };
  };
}
function parseIdleVerdict(answer) {
  if (answer.code !== 3)
    return;
  let body;
  try {
    body = JSON.parse(answer.stdout);
  } catch {
    return;
  }
  if (typeof body !== "object" || body === null || Array.isArray(body))
    return;
  const fields = body;
  if (fields.idle !== true)
    return;
  const { position, next_command: nextCommand } = fields;
  if (typeof position !== "string" || position === "")
    return;
  if (typeof nextCommand !== "string" || nextCommand === "")
    return;
  return {
    position,
    nextCommand,
    run: typeof fields.run === "string" ? fields.run : "this run",
    detail: typeof fields.detail === "string" ? fields.detail : ""
  };
}
function firstAtPosition(actedOn, sessionID, position) {
  if (actedOn.get(sessionID) === position)
    return false;
  actedOn.set(sessionID, position);
  return true;
}
function idleNudge(verdict, where) {
  const place = where ? `, in ${where},` : "";
  return `fr run ${verdict.run} is idle \u2014 ${verdict.detail} (gh#518). Nothing is ` + `blocking it: run \`${verdict.nextCommand}\` now${place} and act on what it prints \u2014 ` + "a dispatch brief means dispatch that unit, then report. If you stopped on " + "purpose (the operator asked, or you are waiting on something fr cannot " + "see), say so and stop: this nudge is sent once per run position.";
}
async function idleNudgeFor(check, cwd, actedOn, sessionID, nameDirectory = false) {
  const verdict = parseIdleVerdict(await check(cwd));
  if (!verdict || !firstAtPosition(actedOn, sessionID, verdict.position))
    return;
  return idleNudge(verdict, nameDirectory ? cwd : undefined);
}

// packages/fr-opencode-plugin/src/idle.ts
var TURN_END_EVENTS = new Set(["session.idle", "session.execution.succeeded"]);
var SHARED_ACTED_ON = Symbol.for("super-fr.fr-opencode-plugin.idle.actedOn");
function sharedActedOn() {
  const slot = globalThis;
  return slot[SHARED_ACTED_ON] ??= new Map;
}
function sessionApi(session) {
  const api = session;
  if (!api || typeof api.get !== "function" || typeof api.prompt !== "function")
    return;
  return api;
}
async function topLevelInfo(api, id) {
  const info = await api.get({ sessionID: id });
  if (!info || typeof info !== "object" || info.id !== id)
    return;
  return info.parentID === undefined || info.parentID === null ? info : undefined;
}
function createIdleHandler(options) {
  const check = options.runFr ?? idleCheck(options.timeoutMs ?? DEFAULT_IDLE_TIMEOUT_MS);
  const actedOn = options.actedOn ?? new Map;
  return async (event) => {
    try {
      if (!event || typeof event.type !== "string" || !TURN_END_EVENTS.has(event.type))
        return;
      const sessionID = event.data?.sessionID;
      if (typeof sessionID !== "string" || sessionID === "")
        return;
      const api = sessionApi(options.session);
      if (!api)
        return;
      const info = await topLevelInfo(api, sessionID);
      if (!info)
        return;
      const text = await idleNudgeFor(check, sessionDirectory(info, options.directory), actedOn, sessionID);
      if (text === undefined)
        return;
      await api.prompt({ sessionID, text });
    } catch {}
  };
}
async function runIdleLoop(events, handle, signal) {
  try {
    const source = events;
    if (!source || typeof source.subscribe !== "function")
      return;
    for await (const event of source.subscribe({ signal })) {
      if (signal.aborted)
        return;
      await handle(event);
    }
  } catch {}
}

// packages/fr-harness-core/src/nag.ts
import { existsSync as existsSync5, readdirSync as readdirSync4 } from "fs";
import { dirname as dirname3, join as join9, resolve as resolve6 } from "path";
var DEFAULT_NAG_TIMEOUT_MS = 1e4;
function nagRunner(timeoutMs = DEFAULT_NAG_TIMEOUT_MS) {
  return (cwd, args) => runFr(args, { cwd, timeoutMs });
}
function checkoutAcceptanceDir(root) {
  return join9(root, "docs", "acceptance");
}
function hasAcceptance(root) {
  try {
    if ((existsSync5(join9(root, ".fr-isolation")) || switchRefMaybe(root)) && placementEnabled(root)) {
      return true;
    }
    const dir = checkoutAcceptanceDir(root);
    const features = join9(dir, "features");
    if (existsSync5(features) && readdirSync4(features).some((name) => name.endsWith(".yaml"))) {
      return true;
    }
    return existsSync5(join9(dir, "matrix.yaml"));
  } catch {
    return false;
  }
}
function repoRootOf(directory) {
  let dir = resolve6(directory);
  for (;; ) {
    if (existsSync5(join9(dir, ".git")))
      return dir;
    const parent = dirname3(dir);
    if (parent === dir)
      return;
    dir = parent;
  }
}
var COMMIT_NOTICE = "fr: migrated and committed";
var STALE_SKIPPED = "acceptance nag skipped: artifacts stale \u2014 in an fr-isolation workspace (`fr isolation up --branch <branch>`) " + "the next fr command migrates and commits them; elsewhere run `fr migrate artifacts --yes` on a branch\n";
function nagText(answer) {
  let text;
  const err = answer.stderr ?? "";
  if (answer.code !== 0) {
    if (err.includes("must be migrated") || err.includes("migrate artifacts")) {
      text = STALE_SKIPPED;
    }
  } else {
    const out = answer.stdout.replace(/\n+$/, "");
    if (out.includes("disabled by repo setting")) {
      text = `acceptance disabled by repo setting
`;
    } else if (out !== "" && !out.includes("no acceptance debt")) {
      text = `Acceptance debt in this repo (backfill owed \u2014 details: fr acceptance status):
${out}
`;
    }
  }
  const notice = err.split(`
`).find((line) => line.startsWith(COMMIT_NOTICE));
  if (notice)
    text = `${notice}
${text ?? ""}`;
  return text;
}
async function nagFor(directory, runFr2) {
  const root = repoRootOf(directory);
  if (!root || !hasAcceptance(root))
    return;
  return nagText(await runFr2(root, ["acceptance", "status", "--brief"]));
}
function firstServe(served, sessionID) {
  if (typeof sessionID !== "string" || sessionID === "" || served.has(sessionID))
    return false;
  served.add(sessionID);
  return true;
}

// packages/fr-opencode-plugin/src/nag.ts
var SHARED_SERVED = Symbol.for("super-fr.fr-opencode-plugin.nag.served");
function sharedServed() {
  const slot = globalThis;
  return slot[SHARED_SERVED] ??= new Set;
}
async function topLevelInfo2(session, id) {
  const get = session?.get;
  if (typeof get !== "function")
    return;
  const info = await get.call(session, { sessionID: id });
  if (!info || typeof info !== "object" || info.id !== id)
    return;
  return info.parentID === undefined || info.parentID === null ? info : undefined;
}
function createNagHandler(options) {
  const runFr2 = options.runFr ?? nagRunner(options.timeoutMs ?? DEFAULT_NAG_TIMEOUT_MS);
  const served = options.served ?? new Set;
  return async (event) => {
    try {
      if (!event || !Array.isArray(event.system))
        return;
      const sessionID = event.sessionID;
      if (!firstServe(served, sessionID))
        return;
      const info = await topLevelInfo2(options.session, sessionID);
      if (!info)
        return;
      const text = await nagFor(sessionDirectory(info, options.directory), runFr2);
      if (text)
        event.system.push({ type: "text", text });
    } catch {}
  };
}

// packages/fr-opencode-plugin/src/pin.ts
function createPinHandler(options = {}) {
  const identity = createIdentityOnce(options.identify ?? frIdentify(options.timeoutMs ?? DEFAULT_IDENTIFY_TIMEOUT_MS));
  return async (event) => {
    try {
      const pinned = await identity();
      if (!pinned)
        return;
      event.env ??= {};
      event.env[PIN_ENV_KEY] = pinned;
    } catch {}
  };
}

// packages/fr-opencode-plugin/src/release.ts
import { readFileSync as readFileSync5 } from "fs";
import { dirname as dirname4, join as join10 } from "path";
import { fileURLToPath } from "url";
var PACKAGE_NAME = "@derio-net/fr-opencode-plugin";
var MODULE_DIR = dirname4(fileURLToPath(import.meta.url));
function readRelease(dir) {
  try {
    const version = readFileSync5(join10(dir, "VERSION"), "utf-8");
    if (majorMinor(version))
      return version;
  } catch {}
  try {
    const pkg = JSON.parse(readFileSync5(join10(dir, "..", "package.json"), "utf-8"));
    return pkg?.name === PACKAGE_NAME && typeof pkg.version === "string" ? pkg.version : undefined;
  } catch {
    return;
  }
}
function setVersionDir(dir) {
  const from = dir ?? MODULE_DIR;
  setReleaseSource(() => readRelease(from));
}
setVersionDir(undefined);

// packages/fr-opencode-plugin/src/rules.ts
import { readdirSync as readdirSync5, readFileSync as readFileSync6 } from "fs";

// packages/fr-harness-core/src/rules.ts
import { join as join11 } from "path";
function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
function errCode(err) {
  return err?.code;
}
function errText(err) {
  const code = errCode(err);
  if (typeof code === "string")
    return code;
  return err instanceof Error ? err.message : String(err);
}
function loadRules(dir, readdir, readFile, warn) {
  let names;
  try {
    names = readdir(dir).filter((n) => n.endsWith(".md")).sort();
  } catch (err) {
    if (errCode(err) === "ENOENT")
      return { rules: [], complete: true };
    warn(`super-fr: cannot list the rules dir ${dir} (${errText(err)}); no shipped rule is injected.`);
    return { rules: [], complete: false };
  }
  const rules = [];
  let complete = true;
  for (const name of names) {
    const path = join11(dir, name);
    try {
      const text = readFile(path);
      const header = new RegExp(`Instructions from: \\S*[/\\\\]${escapeRe(name)}(?:\\s|$)`);
      if (text.trim() !== "")
        rules.push({ text, compare: text.trim(), header });
    } catch (err) {
      complete = false;
      warn(`super-fr: cannot read the rule file ${path} (${errText(err)}); that rule is not injected.`);
    }
  }
  return { rules, complete };
}
function partText(part) {
  if (typeof part === "string")
    return part;
  const text = part?.text;
  return typeof text === "string" ? text : undefined;
}
function missingRules(rules, system) {
  return rules.filter((rule) => !system.some((part) => {
    const t = partText(part);
    return t !== undefined && (t.includes(rule.compare) || rule.header.test(t));
  }));
}

// packages/fr-opencode-plugin/src/rules.ts
function createRulesHandler(options) {
  let cached2;
  const readdir = options.readdir ?? ((d) => readdirSync5(d));
  const readFile = options.readFile ?? ((p) => readFileSync6(p, "utf8"));
  const warn = options.warn ?? ((line) => console.error(line));
  return async (event) => {
    try {
      if (!event || !Array.isArray(event.system))
        return;
      let rules = cached2;
      if (rules === undefined) {
        const loaded = loadRules(options.rulesDir, readdir, readFile, warn);
        rules = loaded.rules;
        if (loaded.complete)
          cached2 = rules;
      }
      const system = event.system;
      for (const rule of rules) {
        if (missingRules([rule], system).length > 0)
          system.push({ type: "text", text: rule.text });
      }
    } catch {}
  };
}

// packages/fr-opencode-plugin/src/session.ts
var SHARED_SESSION_DIRECTORIES = Symbol.for("super-fr.fr-opencode-plugin.session.directories");
function sharedSessionDirectories() {
  const slot = globalThis;
  return slot[SHARED_SESSION_DIRECTORIES] ??= new Map;
}
var SHARED_SESSION_PARENTS = Symbol.for("super-fr.fr-opencode-plugin.session.parents");
function sharedSessionParents() {
  const slot = globalThis;
  return slot[SHARED_SESSION_PARENTS] ??= new Map;
}
var DEFAULT_LOOKUP_TIMEOUT_MS = 2000;
async function boundedLookup(session, sessionID, timeoutMs) {
  let timer;
  try {
    const get = session?.get;
    if (typeof get !== "function")
      return;
    const timeout = new Promise((resolve7) => {
      timer = setTimeout(() => resolve7(undefined), timeoutMs);
    });
    const lookup = Promise.resolve().then(() => get.call(session, { sessionID }));
    lookup.catch(() => {
      return;
    });
    const info = await Promise.race([lookup, timeout]);
    if (!info || typeof info !== "object" || info.id !== sessionID)
      return;
    return info;
  } catch {
    return;
  } finally {
    if (timer !== undefined)
      clearTimeout(timer);
  }
}
function parentOf(info) {
  return typeof info.parentID === "string" ? info.parentID : "";
}
var MAX_HOPS = 16;
function createSessionAncestry(options) {
  const { session } = options;
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOOKUP_TIMEOUT_MS;
  const cache = options.cache ?? sharedSessionParents();
  return async (sessionID) => {
    const ancestors = [];
    try {
      if (typeof sessionID !== "string" || sessionID === "")
        return { ancestors, complete: false, stopped: "lookup" };
      const seen = new Set([sessionID]);
      let current = sessionID;
      for (let hop = 0;hop < MAX_HOPS; hop += 1) {
        let parent = cache.get(current);
        if (parent === undefined) {
          const info = await boundedLookup(session, current, timeoutMs);
          if (!info)
            return { ancestors, complete: false, stopped: "lookup" };
          parent = parentOf(info);
          cache.set(current, parent);
        }
        if (parent === "")
          return { ancestors, complete: true };
        if (seen.has(parent))
          return { ancestors, complete: false, stopped: "cycle" };
        seen.add(parent);
        ancestors.push(parent);
        current = parent;
      }
      let last = cache.get(current);
      if (last === undefined) {
        const info = await boundedLookup(session, current, timeoutMs);
        if (!info)
          return { ancestors, complete: false, stopped: "lookup" };
        last = parentOf(info);
        cache.set(current, last);
      }
      return last === "" ? { ancestors, complete: true } : { ancestors, complete: false, stopped: "cap" };
    } catch {
      return { ancestors, complete: false, stopped: "lookup" };
    }
  };
}
function createSessionDirectoryResolver(options) {
  const { session, fallback, parents } = options;
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOOKUP_TIMEOUT_MS;
  const cache = options.cache ?? new Map;
  return async (sessionID) => {
    if (typeof sessionID !== "string" || sessionID === "")
      return fallback;
    const known = cache.get(sessionID);
    if (known !== undefined)
      return known;
    try {
      const info = await boundedLookup(session, sessionID, timeoutMs);
      if (!info)
        return fallback;
      parents?.set(sessionID, parentOf(info));
      const directory = sessionDirectory(info, "");
      if (directory === "")
        return fallback;
      cache.set(sessionID, directory);
      return directory;
    } catch {
      return fallback;
    }
  };
}

// packages/fr-opencode-plugin/src/index.ts
var NON_WRITING_TOOLS = new Set(["bash", "shell", "glob", "grep", "list", "read"]);
var PATH_KEYS = new Set([
  "filePath",
  "path",
  "file",
  "filename",
  "file_path",
  "paths",
  "files",
  "source",
  "source_path",
  "destination",
  "destination_path",
  "target",
  "target_path",
  "oldPath",
  "newPath",
  "old_path",
  "new_path"
]);
var PATCH_KEYS = new Set(["patchText", "patch", "diff"]);
var PATCH_PREFIXES = ["*** Add File:", "*** Update File:", "*** Delete File:", "*** Move to:"];
var MAX_PATH_BYTES = 4096;
function looksLikePath(value) {
  return !value.includes(`
`) && value.length <= MAX_PATH_BYTES;
}
function collectPathValues(value, key, targets) {
  if (typeof value === "string") {
    if (key !== undefined && PATH_KEYS.has(key) || looksLikePath(value) && isAbsolute7(value)) {
      targets.add(value);
    }
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value)
      collectPathValues(item, key, targets);
    return;
  }
  if (value && typeof value === "object") {
    for (const [childKey, childValue] of Object.entries(value)) {
      collectPathValues(childValue, childKey, targets);
    }
  }
}
function extractTargets(input) {
  if (!input || typeof input !== "object")
    return { paths: [], unresolvablePatch: false };
  const args = input;
  const targets = new Set;
  collectPathValues(args, undefined, targets);
  let unresolvablePatch = false;
  for (const [key, value] of Object.entries(args)) {
    if (!PATCH_KEYS.has(key) || typeof value !== "string")
      continue;
    let found = false;
    for (const line of value.split(`
`)) {
      const prefix = PATCH_PREFIXES.find((candidate) => line.startsWith(candidate));
      if (!prefix)
        continue;
      targets.add(line.slice(prefix.length).trim());
      found = true;
    }
    if (!found)
      unresolvablePatch = true;
  }
  return { paths: [...targets].filter(Boolean), unresolvablePatch };
}
function gateSkips(event) {
  if (typeof event.tool === "string" && NON_WRITING_TOOLS.has(event.tool))
    return true;
  return process.env.FR_BASE_OK === "1";
}
async function gate(directory, event) {
  if (gateSkips(event))
    return;
  const targets = extractTargets(event.input);
  if (targets.unresolvablePatch) {
    const refusal = decideUnresolvableTarget(directory);
    if (refusal)
      throw new Error(refusal);
  }
  for (const target of targets.paths) {
    const refusal = decideEditPath(directory, target);
    if (refusal)
      throw new Error(refusal);
  }
}
var announcedMissingGit = false;
function warnIfGitUnresolved() {
  if (announcedMissingGit || resolveGit() !== null)
    return;
  announcedMissingGit = true;
  console.error("super-fr: no executable git found (PATH and FR_GIT_CANDIDATES); the isolation " + "gates will FAIL OPEN (allow every edit and shell command). Install git or set " + "FR_GIT_CANDIDATES=/abs/path/to/git. See gh#1221.");
}
var plugin = {
  id: "super-fr",
  async setup(ctx) {
    warnIfGitUnresolved();
    warnIfFrUnresolved();
    const directory = ctx.location.directory;
    const claimChild = createClaimHandler({
      session: ctx.session,
      directory,
      claimed: sharedClaimed()
    });
    const exportPin = createPinHandler();
    const idle = createIdleHandler({ session: ctx.session, directory, actedOn: sharedActedOn() });
    const bind = createBindHandler({ session: ctx.session, directory });
    const unbind = createUnbindHandler({ directory });
    const rules = createRulesHandler({ rulesDir: join12(dirname5(fileURLToPath2(import.meta.url)), "rules") });
    const nag = createNagHandler({ session: ctx.session, directory, served: sharedServed() });
    const sessionDir = createSessionDirectoryResolver({
      session: ctx.session,
      fallback: directory,
      cache: sharedSessionDirectories(),
      parents: sharedSessionParents()
    });
    const ancestry = createSessionAncestry({ session: ctx.session, cache: sharedSessionParents() });
    await ctx.tool.hook("execute.before", async (event) => {
      await claimChild(event);
      const judged = event.tool === "shell" || !gateSkips(event);
      const here = judged ? await sessionDir(event.sessionID) : directory;
      if (event.tool === "shell") {
        const input = event.input ?? {};
        const command = typeof input.command === "string" ? input.command : "";
        const cwd = shellCwd(here, input.workdir);
        const gateID = await gatingSession(event.sessionID, ancestry, HARNESS_LABEL);
        const refusal = decideShell(command, cwd, gateID);
        if (refusal)
          throw new Error(refusal);
        const pushRefusal = await decidePush(command, cwd, gateID);
        if (pushRefusal)
          throw new Error(pushRefusal);
        const approvalRefusal2 = await decideApproval(command, async () => [
          event.sessionID,
          ...(await ancestry(event.sessionID)).ancestors
        ]);
        if (approvalRefusal2)
          throw new Error(approvalRefusal2);
      }
      await gate(here, event);
    });
    await ctx.tool.hook("execute.after", async (event) => {
      if (event.tool === "skill" && event.status === "completed") {
        const cwd = await sessionDir(event.sessionID);
        const walked = isPipelineSkillCall(event) ? await ancestry(event.sessionID) : { ancestors: [], complete: false };
        const key = walked.complete && walked.ancestors.length > 0 ? walked.ancestors[walked.ancestors.length - 1] : undefined;
        if (isPipelineSkillCall(event) && !walked.complete && typeof event.sessionID === "string") {
          announceWalkStop(HARNESS_LABEL, event.sessionID, walked.stopped ?? "lookup", "a pipeline skill it completes arms only itself, not its top-level session");
        }
        writeSkillSentinel(event, cwd, key);
      }
      await bind(event);
    });
    await ctx.session.hook("context", async (event) => {
      await rules(event);
      await nag(event);
    });
    await ctx.shell.hook("create.before", async (event) => {
      await exportPin(event);
    });
    const controller = new AbortController;
    runIdleLoop(ctx.event, async (event) => {
      await unbind(event);
      await idle(event);
    }, controller.signal);
    return () => controller.abort();
  }
};
var src_default = plugin;
export {
  src_default as default
};
