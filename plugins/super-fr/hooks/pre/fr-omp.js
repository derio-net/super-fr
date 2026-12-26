// fr-omp-extension sha256:0a3ebbafa1607adff8196b22850cc5e576a361fbf61e2a39f1421ac79dedc4f6 body:287576953f133594ec5248598c57bfebbda01218e33820cc86d6b72a84f678e6
// @bun
// packages/fr-harness-core/src/approval.ts
import { existsSync as existsSync2, statSync as statSync4 } from "fs";
import { join as join4 } from "path";

// packages/fr-harness-core/src/binding.ts
import { readFileSync, statSync } from "fs";
import { join } from "path";
function sessionsDir(env = process.env) {
  const override = env.FR_SESSIONS_DIR;
  if (typeof override === "string" && override !== "")
    return override;
  const home = env.HOME;
  return typeof home === "string" && home !== "" ? join(home, ".cache", "fr", "sessions") : undefined;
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
    const index = JSON.parse(readFileSync(join(dir, `${sessionID}.json`), "utf8"));
    if (typeof index !== "object" || index === null || Array.isArray(index))
      return;
    const worktree = index.worktree;
    if (typeof worktree !== "string" || worktree === "")
      return;
    return statSync(worktree).isDirectory() ? worktree : undefined;
  } catch {
    return;
  }
}

// packages/fr-harness-core/src/sentinel.ts
import { existsSync, mkdirSync, opendirSync, readdirSync, readFileSync as readFileSync2, renameSync, rmSync, statSync as statSync3, writeFileSync } from "fs";
import { homedir } from "os";
import { join as join3 } from "path";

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
import { accessSync, constants, statSync as statSync2 } from "fs";
import { delimiter, isAbsolute, join as join2 } from "path";
var DEFAULT_TOOL_DIRS = ["/usr/local/bin", "/usr/bin", "/bin", "/opt/homebrew/bin"];
function executable(path) {
  try {
    if (!statSync2(path).isFile())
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
    const full = join2(dir, name);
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
    const full = join2(dir, name);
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

// packages/fr-harness-core/src/sentinel.ts
var PIPELINE_SKILLS = new Set(["fr-goal", "fr-brainstorming", "fr-execute"]);
var GC_AGE_MS = 48 * 3600 * 1000;
var OWNERLESS_LOCK_AGE_MS = 60 * 1000;
function frHome() {
  return process.env.HOME || homedir();
}
function sentinelDir() {
  return process.env.FR_SENTINEL_DIR || join3(frHome(), ".cache", "fr", "sentinels");
}
function sentinelPath(sessionID) {
  return join3(sentinelDir(), `${sessionID}.json`);
}
function isFile(path) {
  try {
    return statSync3(path).isFile();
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
    const data = JSON.parse(readFileSync2(sentinel, "utf-8"));
    if (!Array.isArray(data.workspaces))
      return [];
    return data.workspaces.filter((w) => typeof w === "string" && w !== "");
  } catch {
    return [];
  }
}
function readRepoRoot(sentinel) {
  try {
    const data = JSON.parse(readFileSync2(sentinel, "utf-8"));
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
    owner = readFileSync2(join3(lock, "owner"), "utf-8").trim();
  } catch {
    owner = "";
  }
  if (/^[0-9]+$/.test(owner))
    return !pidAlive(Number(owner));
  try {
    return Date.now() - statSync3(lock).mtimeMs > OWNERLESS_LOCK_AGE_MS;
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
        writeFileSync(join3(lock, "owner"), `${process.pid}
`);
      } catch {}
      return true;
    } catch {}
    if (!existsSync(lock))
      return false;
    if (lockAbandoned(lock)) {
      rmSync(join3(lock, "owner"), { force: true });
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
    return readFileSync2(join3(`${sentinel}.lock`, "owner"), "utf-8").trim() === String(process.pid);
  } catch {
    return false;
  }
}
function sentinelUnlock(sentinel) {
  if (!sentinelOwns(sentinel))
    return;
  try {
    rmSync(join3(`${sentinel}.lock`, "owner"), { force: true });
    rmSync(`${sentinel}.lock`, { recursive: true, force: true });
  } catch {}
}
function isPipelineSkill(skill) {
  const bare = skill.includes(":") ? skill.slice(skill.lastIndexOf(":") + 1) : skill;
  return PIPELINE_SKILLS.has(bare);
}
function isDir(path) {
  try {
    return statSync3(path).isDirectory();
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
    const path = join3(dir, name);
    let stat;
    try {
      stat = statSync3(path);
    } catch {
      continue;
    }
    if (now - stat.mtimeMs <= GC_AGE_MS)
      continue;
    if (name.endsWith(".json") && stat.isFile()) {
      const keep = readWorkspaces(path).some((ws) => isDir(join3(frHome(), ".cache", "fr", ws)));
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
    if (!isDir(join3(repoRoot, ".git")))
      return;
    const dir = sentinelDir();
    mkdirSync(dir, { recursive: true });
    gc(dir);
    const sentinel = join3(dir, `${key || sessionID}.json`);
    sentinelLock(sentinel, 20);
    try {
      const carried = existsSync(sentinel) && readRepoRoot(sentinel) === repoRoot ? readWorkspaces(sentinel).filter((ws) => isDir(join3(frHome(), ".cache", "fr", ws))) : [];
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
function basename(word) {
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
    const b = basename(words[i]);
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
  if (i < 0 || !SHELLS.has(basename(words[i])))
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
  const b = basename(words[i]);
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
function isDir2(path) {
  try {
    return statSync4(path).isDirectory();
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
      if (!existsSync2(sentinel))
        continue;
      const repoRoot = readRepoRoot(sentinel);
      if (!repoRoot)
        continue;
      const ws = readWorkspaces(sentinel).map((entry) => join4(frHome(), ".cache", "fr", entry)).find(isDir2);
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

// packages/fr-harness-core/src/bind.ts
import { realpathSync as realpathSync4, statSync as statSync8 } from "fs";
import { isAbsolute as isAbsolute6, resolve as resolve3 } from "path";

// packages/fr-harness-core/src/guard.ts
import { existsSync as existsSync4, readFileSync as readFileSync4, realpathSync as realpathSync3, rmSync as rmSync2, statSync as statSync7, utimesSync } from "fs";
import { isAbsolute as isAbsolute5, join as join7, resolve as resolve2 } from "path";

// packages/fr-harness-core/src/marker.ts
import { existsSync as existsSync3, readFileSync as readFileSync3, readdirSync as readdirSync2, realpathSync as realpathSync2, statSync as statSync6 } from "fs";
import { homedir as homedir2 } from "os";
import { basename as basename2, dirname, isAbsolute as isAbsolute4, join as join6, relative, resolve } from "path";

// packages/fr-harness-core/src/fr.ts
import { accessSync as accessSync2, constants as constants2, realpathSync, statSync as statSync5 } from "fs";
import { delimiter as delimiter2, isAbsolute as isAbsolute3, join as join5 } from "path";
function executableFile(path) {
  try {
    if (!statSync5(path).isFile())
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
    const found = executableFile(join5(dir, "fr"));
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
  while (!existsSync3(dir) && dir !== "/" && dir !== ".") {
    dir = dirname(dir);
  }
  return existsSync3(dir) ? dir : null;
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
function isDir3(path) {
  try {
    return statSync6(path).isDirectory();
  } catch {
    return false;
  }
}
function isFile2(path) {
  try {
    return statSync6(path).isFile();
  } catch {
    return false;
  }
}
function commonDirOf(toplevel) {
  const dot = join6(toplevel, ".git");
  let gitDir;
  try {
    if (statSync6(dot).isDirectory()) {
      gitDir = dot;
    } else {
      const line = readFileSync3(dot, "utf-8").split(`
`)[0] ?? "";
      if (!line.startsWith("gitdir: "))
        return null;
      gitDir = resolve(toplevel, line.slice("gitdir: ".length).trim());
    }
  } catch {
    return null;
  }
  try {
    return resolve(gitDir, readFileSync3(join6(gitDir, "commondir"), "utf-8").split(`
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
  if (common === null || !isDir3(common))
    return true;
  if (existsSync3(join6(common, "refs", "remotes", "origin", "fr")))
    return true;
  if (existsSync3(join6(common, "refs", "remotes", "origin", "fr-config")))
    return true;
  if (isDir3(join6(common, "reftable")))
    return true;
  try {
    return readFileSync3(join6(common, "packed-refs"), "utf-8").split(`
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
      if (existsSync3(`${toplevel}/.devcontainer/${entry}/devcontainer.json`))
        return true;
    }
  } catch {}
  if (isDir3(`${toplevel}/docs/fr/plans`))
    return true;
  if (isDir3(`${toplevel}/docs/fr/implemented/plans`))
    return true;
  if (isDir3(`${toplevel}/docs/fr/archived-plans`))
    return true;
  if (isDir3(`${toplevel}/docs/superpowers/plans`))
    return true;
  if (isDir3(`${toplevel}/docs/superpowers/implemented/plans`))
    return true;
  if (isDir3(`${toplevel}/docs/superpowers/archived-plans`))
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
  return paths.plansDir !== undefined && isAbsolute4(paths.plansDir) && isDir3(paths.plansDir);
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
  return existsSync3("/.dockerenv") || existsSync3("/run/.containerenv") || !!process.env.KUBERNETES_SERVICE_HOST;
}
function branchDrift(toplevel, markerBranch) {
  if (!markerBranch)
    return;
  const head2 = git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD");
  if (head2 === undefined)
    return;
  return head2 !== markerBranch ? { marker: markerBranch, head: head2 } : undefined;
}
function readMarker(toplevel) {
  try {
    return JSON.parse(readFileSync3(`${toplevel}/.fr-isolation`, "utf-8"));
  } catch {
    return null;
  }
}
function hasValidIsolationMarker(toplevel) {
  const markerPath = `${toplevel}/.fr-isolation`;
  if (!existsSync3(markerPath))
    return false;
  try {
    const marker = JSON.parse(readFileSync3(markerPath, "utf-8"));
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
    const sa = statSync6(a);
    const sb = statSync6(b);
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
  if (existsSync3(file) && PROTECTED_FILES.some((p) => sameFile(file, join6(toplevel, p))))
    return true;
  const name = lc.slice(lc.lastIndexOf("/") + 1);
  if (!/[^\x20-\x7e]/.test(name))
    return false;
  const segments = lc.split("/");
  if (segments.length === 1 || segments.length === 2 && segments[0] === ".fr")
    return true;
  const parent = dirname(file);
  return sameFile(parent, toplevel) || sameFile(parent, join6(toplevel, ".fr"));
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
  const lines = readFileSync3(allowPath, "utf-8").split(`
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
  return isDir3(path) ? realpath(path) : null;
}
function quietWorktreePath(common) {
  if (basename2(common) !== ".git")
    return null;
  const home = process.env.HOME || homedir2();
  if (!home)
    return null;
  return join6(home, ".cache", "fr", "worktrees", basename2(dirname(common)), "fr");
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
    if (!statSync6(join6(toplevel, ".git")).isFile())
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
  const branch = ["fr", "fr-config"].find((name) => resolvedDir(join6(dirname(rawWant), name)) === toplevel);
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
    p = join6(process.env.HOME || homedir2(), p.slice(2));
  return isAbsolute4(p) ? resolvedDir(p) : null;
}
function sameRepo(a, b) {
  if (localRepo(a) && localRepo(b)) {
    const ra = repoDir(a);
    return ra !== null && ra === repoDir(b);
  }
  return a.replace(/\/$/, "") === b.replace(/\/$/, "");
}
function stealthHeadMatches(name, branch, head2) {
  if (!/^stealth--./.test(name))
    return false;
  if (branch === head2)
    return true;
  return head2 === `${branch}-config` && /^stealth--.+-config$/.test(name);
}
function isStealthClone(toplevel) {
  if (!isDir3(join6(toplevel, ".git")))
    return false;
  if (!/^stealth--./.test(basename2(toplevel)))
    return false;
  const url = git(toplevel, "config", "--get", "remote.origin.url");
  const head2 = git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD");
  if (url === undefined || head2 === undefined)
    return false;
  const parent = dirname(toplevel);
  let entries;
  try {
    entries = readdirSync2(parent);
  } catch {
    return false;
  }
  for (const entry of entries.sort()) {
    const ws = join6(parent, entry);
    if (!existsSync3(join6(ws, ".fr-isolation")))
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
    if (!stealthHeadMatches(basename2(toplevel), branch, head2))
      continue;
    if (branch !== head2 && !configCheckoutOk(toplevel, 1))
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
  const marker = existsSync3(`${toplevel}/.fr-isolation`) ? readMarker(toplevel) : null;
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
function shellQuote(value) {
  return `'${value.replace(/'/g, "'\\''")}'`;
}
var HARNESS_NAME = /^[a-z][a-z0-9-]*$/;
function pinPrefix(identity, harness) {
  if (!HARNESS_NAME.test(harness))
    throw new Error(`not a harness name: ${JSON.stringify(harness)}`);
  const pin = identity ? `${PIN_ENV_KEY}=${shellQuote(identity)} ` : "";
  return `export ${pin}${HARNESS_ENV_KEY}=${harness}; `;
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
    if (!statSync7(path).isDirectory())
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
  return realDir(isAbsolute5(path) ? path : join7(base, path)) ?? path;
}
function markerValid(dir) {
  if (realDir(dir) === undefined)
    return false;
  const top = toplevelOf(dir);
  if (!top)
    return false;
  const markerPath = join7(top, ".fr-isolation");
  if (!existsSync4(markerPath))
    return false;
  let marker;
  try {
    marker = JSON.parse(readFileSync4(markerPath, "utf-8"));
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
    return existsSync4("/.dockerenv") || existsSync4("/run/.containerenv") || !!process.env.KUBERNETES_SERVICE_HOST;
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
        const real = realDir(join7(process.env.HOME ?? "", ".cache", "fr", ws));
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
    if (!statSync7(sentinel).isFile())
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

// packages/fr-harness-core/src/bind.ts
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
    return statSync8(path).isDirectory() ? realpathSync4(path) : undefined;
  } catch {
    return;
  }
}
function bindArgs(command, cwd, sessionID, harness, home = process.env.HOME ?? "", options = {}) {
  let first = commandFirstLine(command, options);
  let repo = cwd;
  const cd = CD.exec(first);
  if (cd) {
    let target = (cd[2] ?? "") + (cd[3] ?? "") + (cd[4] ?? "");
    if (target.startsWith("~"))
      target = home + target.slice(1);
    const landed = realDir2(isAbsolute6(target) ? target : resolve3(cwd, target));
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

// packages/fr-harness-core/src/edit.ts
import { lstatSync, readlinkSync } from "fs";
import { homedir as homedir3 } from "os";
import { dirname as dirname2, join as join8, resolve as resolve4 } from "path";
function expandHome(target) {
  const home = process.env.HOME || homedir3();
  if (target === "~")
    return home;
  if (target.startsWith("~/"))
    return join8(home, target.slice(2));
  return target;
}
function normalizeTarget(directory, target) {
  let resolved = resolve4(directory, expandHome(target));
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
    resolved = resolve4(dirname2(resolved), readlinkSync(resolved));
  }
  throw new Error("fr-isolation: target symlink chain exceeds 40 hops");
}
function decideEditPath(directory, target, resolve5 = resolveMarker) {
  let file;
  try {
    file = normalizeTarget(directory, target);
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
  const resolution = resolve5(file);
  if (!resolution.toplevel || !resolution.frEnabled)
    return;
  if (resolution.hasValidMarker)
    return;
  if (resolution.placementTarget)
    return;
  if (matchesAllowlist(resolution.toplevel, file))
    return;
  if (resolution.drift) {
    const { marker, head: head2 } = resolution.drift;
    return `fr-isolation: edit to \`${target}\` blocked \u2014 this workspace was registered for ` + `${marker} but has ${head2} checked out, so fr's state no longer describes it. ` + `Switch back with \`git switch ${marker}\`; to keep working on ${head2}, then give ` + `it its own workspace with \`fr isolation up --branch ${head2}\` (#553).`;
  }
  return `fr-isolation: edit to \`${target}\` blocked \u2014 not inside an fr-isolation ` + "workspace." + switchDifferNote(resolution.toplevel) + " Enter isolation (`fr isolation up --branch <branch>` / fr-goal) and edit in the " + "worktree; or add the path to `.fr/isolation-allow`; or set FR_BASE_OK=1 for " + "a deliberate base-clone edit. See ~/.claude/rules/fr-isolation-required.md (#328).";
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

// packages/fr-harness-core/src/nag.ts
import { existsSync as existsSync5, readdirSync as readdirSync4 } from "fs";
import { dirname as dirname3, join as join9, resolve as resolve5 } from "path";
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
  let dir = resolve5(directory);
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

// packages/fr-harness-core/src/push.ts
import { statSync as statSync9 } from "fs";
var SP = "[ \\t\\n\\v\\f\\r]";
var NSP = "[^ \\t\\n\\v\\f\\r]";
var GIT_PUSH = new RegExp(`(^|[^A-Za-z0-9_])git(${SP}+-${NSP}+(${SP}+[^ \\t\\n\\v\\f\\r-]${NSP}*)?)*${SP}+push($|[^A-Za-z0-9_-])`);
var GH_TIMEOUT_MS = 20000;
function readPrState(cwd, resolve6 = () => resolveTool("gh"), runner = run) {
  const gh = resolve6();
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
      if (!statSync9(sentinelPath(sessionID)).isFile())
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

// packages/fr-harness-core/src/rules.ts
import { join as join10 } from "path";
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
    const path = join10(dir, name);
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

// packages/fr-harness-core/src/segment.ts
import { existsSync as existsSync6 } from "fs";
import { dirname as dirname4, join as join11, resolve as resolve6 } from "path";
var MISSING = "\u2014";
var SEGMENT_TIMEOUT_MS = 2000;
function inGitRepo(cwd, exists = existsSync6) {
  if (!cwd)
    return false;
  let dir = resolve6(cwd);
  for (;; ) {
    if (exists(join11(dir, ".git")))
      return true;
    const parent = dirname4(dir);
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

// packages/fr-omp-extension/src/index.ts
import { spawn } from "child_process";
import { readdirSync as readdirSync6, readFileSync as readFileSync6 } from "fs";
import { dirname as dirname6, isAbsolute as isAbsolute9, join as join14, resolve as resolve8 } from "path";
import { fileURLToPath as fileURLToPath3 } from "url";

// packages/fr-omp-extension/src/release.ts
import { readFileSync as readFileSync5 } from "fs";
import { dirname as dirname5, join as join12 } from "path";
import { fileURLToPath } from "url";
var PACKAGE_NAME = "@derio-net/fr-omp-extension";
var PLUGIN_NAME = "super-fr";
var MODULE_DIR = dirname5(fileURLToPath(import.meta.url));
function versionOf(path, name) {
  try {
    const manifest = JSON.parse(readFileSync5(path, "utf-8"));
    const version = manifest?.version;
    return manifest?.name === name && typeof version === "string" && majorMinor(version) ? version : undefined;
  } catch {
    return;
  }
}
function readRelease(dir) {
  return versionOf(join12(dir, "..", "..", ".claude-plugin", "plugin.json"), PLUGIN_NAME) ?? versionOf(join12(dir, "..", "package.json"), PACKAGE_NAME);
}
function setVersionDir(dir) {
  const from = dir ?? MODULE_DIR;
  setReleaseSource(() => readRelease(from));
}
setVersionDir(undefined);

// packages/fr-omp-extension/src/paths.ts
import { existsSync as existsSync7 } from "fs";
import { homedir as homedir4 } from "os";
import { isAbsolute as isAbsolute7, resolve as resolve7 } from "path";
import { fileURLToPath as fileURLToPath2 } from "url";
var NOT_WRITERS = new Set([
  "read",
  "grep",
  "glob",
  "find",
  "ast_grep",
  "wait",
  "todo",
  "ask",
  "web_search",
  "bash",
  "user_bash",
  "eval",
  "user_python",
  "task",
  "resolve",
  "reject",
  "propose"
]);
var PATH_KEYS = new Set([
  "path",
  "paths",
  "file",
  "files",
  "filePath",
  "file_path",
  "filename",
  "target",
  "target_path",
  "destination",
  "destination_path",
  "source",
  "source_path",
  "oldPath",
  "newPath",
  "old_path",
  "new_path",
  "rename"
]);
var MAX_PATH_BYTES = 4096;
function isPath(value) {
  return typeof value === "string" && value !== "" && !value.includes(`
`) && value.length <= MAX_PATH_BYTES;
}
var CONTENT_KEYS = new Set(["input", "content", "old_string", "new_string"]);
function keyedPaths(input) {
  const out = [];
  const visit = (value, key) => {
    if (key === "rename" && value === null)
      return true;
    if (key !== undefined && PATH_KEYS.has(key)) {
      const values = Array.isArray(value) ? value : [value];
      for (const item of values) {
        if (!isPath(item))
          return false;
        out.push(item);
      }
      return true;
    }
    if (typeof value === "string") {
      if (isPath(value) && (isAbsolute7(value) || value === "~" || value.startsWith("~/")))
        out.push(value);
      return true;
    }
    if (Array.isArray(value))
      return value.every((item) => visit(item, key));
    if (value && typeof value === "object") {
      return Object.entries(value).every(([k, v]) => key === undefined && CONTENT_KEYS.has(k) || visit(v, k));
    }
    return true;
  };
  return visit(input, undefined) ? out : undefined;
}
var PATCH_PREFIXES = ["*** Add File:", "*** Update File:", "*** Delete File:", "*** Move to:"];
var PATCH_FRAMES = new Set(["*** Begin Patch", "*** End Patch", "*** End of File"]);
var TEXT_SHAPES = [
  { name: "sloppy", path: (line) => /^@@:open (.+)$/.exec(line)?.[1].trim(), loose: /^\s*@@\s*:\s*open\b/i },
  { name: "hashline", path: (line) => /^\[(.+)#[^\]#]*\]$/.exec(line)?.[1].trim(), loose: /^\s*\[[^\]]*#[^\]]*\]\s*$/ },
  {
    name: "apply_patch",
    path: (line) => {
      if (PATCH_FRAMES.has(line))
        return "";
      const prefix = PATCH_PREFIXES.find((p) => line.startsWith(p));
      if (!prefix)
        return;
      return line.slice(prefix.length).trim() || undefined;
    },
    loose: /^\s*\*\*\*/
  }
];
function textPaths(text) {
  const out = [];
  let hashline = false;
  for (const raw of text.split(`
`)) {
    const line = raw.replace(/\r$/, "");
    const moved = hashline ? /^\s*MV\s+(?:"(.+)"|'(.+)'|(.*\S))\s*$/.exec(line) : null;
    if (moved) {
      out.push(moved[1] ?? moved[2] ?? moved[3]);
      continue;
    }
    for (const shape of TEXT_SHAPES) {
      const path = shape.path(line);
      if (path !== undefined) {
        hashline = shape.name === "hashline";
        if (path)
          out.push(path);
        break;
      }
      if (shape.loose.test(line))
        return;
    }
  }
  return out;
}
var SEGMENT = String.raw`(?!\.{1,2}(?:[/?]|$))[\w.-]+`;
var NO_FILE = new RegExp(String.raw`^(?:agent://${SEGMENT}(?:/${SEGMENT})*(?:\?[\w=&-]+)?|proc://${SEGMENT}/(?:kill|mode))$`);
function writePaths(input) {
  const found = keyedPaths(input);
  return found?.length && found.every((target) => NO_FILE.test(target)) ? "no-file" : found;
}
function editPaths(input) {
  const out = keyedPaths(input);
  if (out === undefined)
    return;
  const texts = [input.input];
  if (Array.isArray(input.edits))
    for (const item of input.edits)
      texts.push(item?.diff);
  for (const text of texts) {
    if (typeof text !== "string")
      continue;
    const found = textPaths(text);
    if (found === undefined)
      return;
    out.push(...found);
  }
  return out;
}
function astEditPaths(input) {
  return keyedPaths(input);
}
var WRITERS = {
  write: writePaths,
  edit: editPaths,
  ast_edit: astEditPaths
};
function scanned(value, key, out) {
  if (typeof value === "string") {
    const pathLike = isAbsolute7(value) || value === "~" || value.startsWith("~/");
    if (isPath(value) && (key !== undefined && PATH_KEYS.has(key) || pathLike))
      out.add(value);
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value)
      scanned(item, key, out);
    return;
  }
  if (value && typeof value === "object") {
    for (const [k, v] of Object.entries(value))
      scanned(v, k, out);
  }
}
var REWRITES = [
  (path) => path.trim(),
  (path) => path.replace(/^(["'])(.*)\1$/, "$2"),
  (path) => path.replace(/^\[(.+)#[0-9A-Fa-f]{4}\]$/, "$1"),
  (path) => path.replace(/^\[([^#]+)\]$/, "$1"),
  (path) => path.replace(/^:(?=[/\\~]|\.\.?[/\\])/, ""),
  (path) => path.replace(/^@(?=\/|~\/|~$)/, ""),
  (path) => path.replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " "),
  (path) => path.startsWith("~\\") ? (process.env.HOME || homedir4()) + path.slice(1) : path.replace(/^~(?=[^/])/, "~/"),
  (path) => {
    if (!/^file:\/\//i.test(path))
      return path;
    try {
      return fileURLToPath2(path);
    } catch {
      return path;
    }
  }
];
function everyReading(paths) {
  const out = new Set(paths);
  for (const path of out) {
    for (const rewrite of REWRITES)
      out.add(rewrite(path));
  }
  out.delete("");
  return [...out];
}
function isThere(path, base) {
  return everyReading([path]).some((reading) => [reading, reading.replace(/(?<=.):[^/]*$/, "")].some((name) => {
    const segments = name.split("/");
    const glob = segments.findIndex((segment) => /[*?[{]/.test(segment));
    const fixed = expandHome(glob < 0 ? name : segments.slice(0, glob).join("/") || (name.startsWith("/") ? "/" : "."));
    return isAbsolute7(fixed) ? existsSync7(fixed) : base === undefined || existsSync7(resolve7(base, fixed));
  }));
}
var bare = (text) => text.trim().replace(/^"(.*)"$/, "$1");
function listEntries(list, base) {
  const path = bare(list);
  if (!/[;,\s]/.test(path) || !/[*?[{]/.test(path) && isThere(path, base))
    return [];
  const cut = (separator) => path.split(separator).map(bare).filter(Boolean);
  const there = (entry) => isThere(entry, base);
  if (path.includes(";"))
    return cut(";");
  if (path.includes(",") && cut(",").some(there))
    return cut(",");
  return [cut(/\s+/), cut(/[,\s]+/)].find((entries) => entries.every(there)) ?? [];
}
function writeTargets(toolName, input, base) {
  if (typeof toolName !== "string" || NOT_WRITERS.has(toolName))
    return { kind: "skip" };
  const args = input && typeof input === "object" && !Array.isArray(input) ? input : undefined;
  const extract = WRITERS[toolName];
  if (extract) {
    const found2 = args ? extract(args) : undefined;
    if (found2 === "no-file")
      return { kind: "skip" };
    if (!found2?.length)
      return { kind: "unreadable" };
    const lists = toolName === "ast_edit" ? [args?.paths].flat().filter(isPath) : [];
    return { kind: "paths", paths: everyReading([...found2, ...lists.flatMap((list) => listEntries(list, base))]) };
  }
  const found = new Set;
  scanned(args, undefined, found);
  return found.size > 0 ? { kind: "paths", paths: everyReading(found) } : { kind: "skip" };
}

// packages/fr-omp-extension/src/own-commands.ts
var WORD = String.raw`(?:'[^'\n]*'|"[^"\\$\x60\n]*"|[^\s'"\\$\x60;&|<>(){}\[\]*?#~!])+`;
var OWN_COMMAND = new RegExp(String.raw`^[ \t]*(?:resolve|reject|propose)(?:[ \t]+${WORD})*[ \t]*$`);
function isOmpOwnCommand(command) {
  return OWN_COMMAND.test(command);
}

// packages/fr-omp-extension/src/scope.ts
import { lstatSync as lstatSync2, readdirSync as readdirSync5, realpathSync as realpathSync5, statSync as statSync10 } from "fs";
import { join as join13, relative as relative2, isAbsolute as isAbsolute8 } from "path";
var MAX_SHELLS = 256;
var PLAIN_WORD = /^[A-Za-z0-9_./=:@%+,*?-]+$/;
var PLACED_PROGRAMS = new Set([
  "ast_edit",
  "debug",
  "lsp",
  "echo",
  "printf",
  "true",
  "false",
  "test",
  "ls",
  "cat",
  "pwd",
  "head",
  "tail",
  "wc"
]);
var PLACED_OPTIONS = new Set;
var MOVING_OPTION = /^(-C|--chdir|--directory|--cwd)/;
var EXPANDS_TO_OPTION = /^[*?]|=[*?]/;
var MOVING_WORDS = new Set(["cd", "pushd", "popd", "chdir", "eval", "exec", "source", ".", "sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "tcsh"]);
function changesDir(command) {
  for (const piece of command.split(/&&|;/)) {
    const words = piece.split(/[ \t]+/).filter(Boolean);
    if (words.length === 0 || !PLACED_PROGRAMS.has(words[0]))
      return true;
    for (const word of words) {
      if (!PLAIN_WORD.test(word) || MOVING_WORDS.has(word) || EXPANDS_TO_OPTION.test(word))
        return true;
      if (word.startsWith("-") && (!PLACED_OPTIONS.has(word) || MOVING_OPTION.test(word)))
        return true;
    }
  }
  return false;
}

class Shells {
  places = new Map;
  remember(id, place) {
    this.places.delete(id);
    this.places.set(id, place);
    while (this.places.size > MAX_SHELLS) {
      const oldest = this.places.keys().next().value;
      if (oldest === undefined)
        break;
      this.places.delete(oldest);
    }
  }
  forget(id) {
    this.places.delete(id);
  }
  directoryFor(parentId) {
    const place = this.places.get(parentId);
    return place && !place.changesDir ? place.cwd : undefined;
  }
  get size() {
    return this.places.size;
  }
}
var GLOB = /[*?[{]/;
var MAX_WALK_ENTRIES = 20000;
function mayClimb(rest) {
  return !rest.split("/").every((segment) => /^[A-Za-z0-9_*?-]*(\.[A-Za-z0-9_*?-]+)*\.?$/.test(segment) && !segment.startsWith("."));
}
function inside(root, path) {
  const rel = relative2(root, path);
  return rel === "" || !rel.startsWith("..") && !isAbsolute8(rel);
}
function walkRefusal(root, toplevel, resolve8, left) {
  const own = join13(toplevel, ".git");
  const stack = [root];
  let seen = 0;
  while (stack.length > 0) {
    const dir = stack.pop();
    let names;
    try {
      names = readdirSync5(dir);
    } catch {
      return `\`${dir}\` cannot be listed`;
    }
    for (const name of names) {
      seen += 1;
      if (seen > MAX_WALK_ENTRIES)
        return `\`${root}\` holds more than ${MAX_WALK_ENTRIES} entries`;
      if (left() <= 0)
        return "the walk of its directory ran out of the call's budget";
      const path = join13(dir, name);
      let stat;
      try {
        stat = lstatSync2(path);
      } catch {
        return `\`${path}\` cannot be inspected`;
      }
      if (name === ".git") {
        if (path === own)
          continue;
        const nested = resolve8(join13(dir, ".fr-ast-edit-scope"));
        if (!nested.toplevel || nested.frEnabled && !nested.hasValidMarker) {
          return `\`${dir}\` is a nested git repository that is fr-enabled outside an fr-isolation workspace`;
        }
        continue;
      }
      if (stat.isSymbolicLink()) {
        let real;
        try {
          real = realpathSync5(path);
        } catch {
          continue;
        }
        if (!inside(root, real))
          return `\`${path}\` links outside it`;
        continue;
      }
      if (stat.isDirectory())
        stack.push(path);
    }
  }
  return;
}
function astEditScope(base, target, resolve8, left = () => Infinity) {
  const refusal = (why) => ({
    verdict: "block",
    reason: `fr-isolation: ast_edit over \`${target}\` blocked \u2014 ${why}, so it may reach files fr cannot ` + "judge; a directory or glob is allowed only inside an fr-isolation workspace or a git repo " + "that is not fr-enabled, with no fr-enabled repo nested under it. Narrow it, or set FR_BASE_OK=1 for a deliberate write."
  });
  let directory = target;
  const glob = GLOB.test(target);
  if (glob) {
    if (/[!()\\]/.test(target))
      return refusal("its glob negates, groups or escapes");
    const segments = target.split("/");
    const first = segments.findIndex((segment) => GLOB.test(segment));
    if (mayClimb(segments.slice(first).join("/")))
      return refusal("its glob may spell `..`");
    const prefix = segments.slice(0, first).join("/");
    directory = prefix !== "" ? prefix : target.startsWith("/") ? "/" : ".";
  }
  let resolved;
  try {
    resolved = normalizeTarget(base, directory);
  } catch (error) {
    return { verdict: "block", reason: error instanceof Error ? error.message : String(error) };
  }
  let isDir4 = false;
  try {
    isDir4 = statSync10(resolved).isDirectory();
  } catch {
    isDir4 = false;
  }
  if (!glob && !isDir4)
    return { verdict: "path" };
  const resolution = resolve8(join13(resolved, ".fr-ast-edit-scope"));
  if (!resolution.toplevel)
    return refusal(`\`${resolved}\` is inside no git repository`);
  if (resolution.frEnabled && !resolution.hasValidMarker) {
    return refusal(`\`${resolved}\` is inside an fr-enabled repo outside an fr-isolation workspace`);
  }
  if (!isDir4)
    return { verdict: "allow" };
  const walked = walkRefusal(resolved, resolution.toplevel, resolve8, left);
  return walked ? refusal(walked) : { verdict: "allow" };
}

// packages/fr-omp-extension/src/spawn-model.ts
var BOUND_AGENTS = new Set(["fr-phase-executor", "fr-spec-reviewer"]);
var DEFAULT_DISPATCH_MODEL_TIMEOUT_MS = 20000;
function dispatchModelEnv(env = process.env) {
  return { ...env, FR_NON_INTERACTIVE: "1" };
}
function dispatchModelRunner(timeoutMs = DEFAULT_DISPATCH_MODEL_TIMEOUT_MS, runner = runFr) {
  return (agent, cwd) => runner(["run", "dispatch-model", "--agent", agent, "--json"], { cwd, timeoutMs, env: dispatchModelEnv() });
}
function bareAgent(name) {
  if (typeof name !== "string")
    return "";
  return name.includes(":") ? name.slice(name.lastIndexOf(":") + 1) : name;
}
function parseDispatchModel(answer) {
  if (answer.code !== 0)
    return;
  try {
    const model = JSON.parse(answer.stdout)?.model;
    return typeof model === "string" && model.trim() !== "" ? model.trim() : undefined;
  } catch {
    return;
  }
}
async function spawnModelFor(agent, cwd, ask) {
  const name = bareAgent(agent);
  if (!BOUND_AGENTS.has(name))
    return;
  try {
    return parseDispatchModel(await ask(name, cwd));
  } catch {
    return;
  }
}

// packages/fr-omp-extension/src/index.ts
var HARNESS = "omp";
var DEFAULT_BUDGET_MS = 20000;
var STATUS_KEY = "super-fr";
var MODULE_DIR2 = dirname6(fileURLToPath3(import.meta.url));
var PLUGIN_ROOT = join14(MODULE_DIR2, "..", "..");
function frDetached(args, cwd) {
  const fr = resolveFr();
  if (fr === null)
    return;
  const child = spawn(fr, args, { cwd, detached: true, stdio: "ignore" });
  child.on("error", () => {});
  child.unref();
}
function cwdOf(ctx) {
  const cwd = ctx.cwd;
  return typeof cwd === "string" && cwd !== "" ? cwd : undefined;
}
function cwdOr(ctx) {
  return cwdOf(ctx) ?? process.cwd();
}
var NO_CWD = "fr-isolation: omp gave this call no readable working directory, so the gate cannot tell " + "where it runs; the call is refused (fail closed). See plugins/super-fr/rules/fr-isolation-required.md.";
function sessionOf(ctx) {
  try {
    const id = ctx.sessionManager?.getSessionId?.();
    if (typeof id === "string" && id !== "")
      return id;
  } catch {}
  return;
}
var NOT_ARMED_STATUS = "pipeline not armed: session id unreadable";
var NOT_ARMED = `fr-isolation: ${NOT_ARMED_STATUS} \u2014 a pipeline skill was loaded in this omp session, but omp ` + "gave no readable session id, so fr could not arm its pipeline sentinel. Shell and code calls " + "are refused for the rest of this session (fail closed). Restart omp and load the skill again. " + "See plugins/super-fr/rules/fr-isolation-required.md.";
var NO_SESSION = "fr-isolation: omp gave this call no readable session id while an fr pipeline sentinel is " + "armed on this host, so the gate cannot tell whether this session's pipeline applies; the " + "call is refused (fail closed). Run it from the isolation worktree, or end the pipeline " + "(`fr isolation down`). See plugins/super-fr/rules/fr-isolation-required.md.";
function isSub(ctx) {
  return ctx.agent?.kind === "sub";
}
function setStatus(ctx, text) {
  try {
    ctx.ui?.setStatus?.(STATUS_KEY, text || undefined);
  } catch {}
}
function block(reason) {
  return { block: true, reason };
}
function refusedRun(reason) {
  return { result: { output: reason, exitCode: 1, cancelled: false, truncated: false } };
}
function bounded(promise, ms, fallback) {
  let timer;
  const late = new Promise((done) => {
    timer = setTimeout(() => done(fallback), Math.max(0, ms));
  });
  return Promise.race([promise.catch(() => fallback), late]).finally(() => clearTimeout(timer));
}
function deadline(ms) {
  const end = Date.now() + ms;
  return () => end - Date.now();
}
var UNREADABLE_WRITE = "fr-isolation: edit with an unresolvable patch target blocked \u2014 fr cannot read every path this " + "omp write names, so it is refused wherever it runs (fail closed). Name each target plainly " + "(one strict header or path field per file), or set FR_BASE_OK=1 for a deliberate write. " + "See plugins/super-fr/rules/fr-isolation-required.md.";
var BUDGET_SPENT = "fr-isolation: the write gate spent its budget for this call before every target was judged " + "(git is slow or the call names many directories), so the call is blocked (fail closed). " + "Retry it, or split it into fewer targets.";
function cachedResolve() {
  const cache = new Map;
  return (file) => {
    const key = dirname6(file);
    let hit = cache.get(key);
    if (!hit) {
      hit = resolveMarker(file);
      cache.set(key, hit);
    }
    return hit;
  };
}
function writeGate(toolName, input, base, left) {
  if (process.env.FR_BASE_OK === "1")
    return;
  const targets = writeTargets(toolName, input, base);
  if (targets.kind === "skip")
    return;
  if (targets.kind === "unreadable")
    return block(UNREADABLE_WRITE);
  if (base === undefined && !targets.paths.every((target) => isAbsolute9(target)))
    return block(UNREADABLE_WRITE);
  const where = base ?? "/";
  const resolve9 = cachedResolve();
  for (const target of targets.paths) {
    if (left() <= 0)
      return block(BUDGET_SPENT);
    let refusal;
    let judged = false;
    if (toolName === "ast_edit") {
      const scope = astEditScope(where, target, resolve9, left);
      if (scope.verdict === "block")
        refusal = scope.reason;
      judged = scope.verdict !== "path";
    }
    if (!judged)
      refusal = decideEditPath(where, target, resolve9);
    if (left() <= 0)
      return block(BUDGET_SPENT);
    if (refusal)
      return block(refusal);
  }
  return;
}
var SHELL_OPTIONS = { pinPrefixed: true, failClosed: true };
function codeRefusal(tool, cwd, gateID, decide2) {
  const refusal = decide2(tool, cwd, gateID, SHELL_OPTIONS);
  if (!refusal)
    return;
  if (tool === "eval" && refusal.startsWith("fr pipeline active")) {
    return "fr pipeline active \u2014 `eval` is refused in the base checkout. fr cannot verify its writes, " + "even with `commit.draft(repo=\u2026)`. For a selective commit, find the existing worktree with " + "`fr isolation status --branch <branch>`. Keep it and start a new omp session there " + "(`omp --cwd <worktree>`, not `--resume`, which can restore the base directory). " + "Review prior edits and select only the intended changes. Keep recorded decisions; " + "settle open operator gates in their original session before switching. See fr-isolation.";
  }
  return `fr-isolation: an omp \`${tool}\` cell runs code whose writes fr cannot read from its input, ` + `so while this pipeline is armed it is judged as a base-repo shell command and refused. ${refusal}`;
}
function shellCwd(cwd, input) {
  return typeof input === "string" && input !== "" ? isAbsolute9(input) ? input : resolve8(cwd, input) : cwd;
}
var SKILL_URL = /^skill:\/\/([^/?#]+)/;
function isolatedTaskRefusal(agent) {
  if (agent === "fr-spec-reviewer") {
    return "fr-spec-reviewer must be dispatched WITHOUT `isolated: true` \u2014 it reviews the spec in fr's " + "isolation worktree, where the feature branch's spec and spec journal live. Isolated, it wakes " + "in a separate worktree where that spec is invisible: there is nothing for it to review. " + "Re-dispatch the same task with no `isolated` field. (See super-fr#420.)";
  }
  return "fr-phase-executor must be dispatched WITHOUT `isolated: true` \u2014 fr's isolation worktree already " + "IS this agent's working copy, so the two mechanisms are mutually exclusive, not composable. " + "Isolated, the agent wakes in a separate worktree where the spec and plan of the feature branch " + "are invisible and every write is denied by the isolation gates. Re-dispatch the same task " + "with no `isolated` field. (See super-fr#420.)";
}
function isolatedTask(input) {
  const tasks = Array.isArray(input.tasks) ? input.tasks : [];
  for (const item of tasks) {
    const fields = item && typeof item === "object" ? item : {};
    const agent = bareAgent(fields.agent);
    if (fields.isolated === true && (agent === "fr-phase-executor" || agent === "fr-spec-reviewer"))
      return agent;
  }
  return;
}
var SLASH_SKILL = /^\[IMPORTANT: User invoked the "([^"]+)" skill/;
function createExtension(options = {}) {
  const budgetMs = options.budgetMs ?? DEFAULT_BUDGET_MS;
  const rulesDir = options.rulesDir ?? join14(PLUGIN_ROOT, "rules");
  const statusScript = join14(PLUGIN_ROOT, "scripts", "fr-statusline-segment.sh");
  const readStatus = options.readStatus ?? ((cwd) => readSegment(cwd, statusScript));
  const bind = options.bindRunner ?? bindRunner();
  const detached = options.spawnDetached ?? frDetached;
  const checkIdle = options.idleCheck ?? idleCheck();
  const askNag = options.nagRunner ?? nagRunner();
  const askModel = options.dispatchModel ?? dispatchModelRunner();
  const decide2 = options.shellDecision ?? decideShell;
  return function frOmp(pi) {
    const identity = createIdentityOnce(options.identify ?? frIdentify());
    const served = new Set;
    const actedOn = new Map;
    let rules;
    const shells = new Shells;
    let unarmed = false;
    const agentSessions = new Map;
    const sessionParents = new Map;
    const note = (ctx) => {
      const sid = sessionOf(ctx);
      const agent = ctx.agent;
      if (sid && agent && typeof agent.id === "string") {
        agentSessions.set(agent.id, sid);
        sessionParents.set(sid, typeof agent.parentId === "string" ? agent.parentId : undefined);
      }
      return sid;
    };
    const ancestry = async (sid) => {
      const ancestors = [];
      let current = sid;
      for (let hops = 0;hops < 16; hops += 1) {
        if (!sessionParents.has(current))
          return { ancestors, complete: false, stopped: "lookup" };
        const parentAgent = sessionParents.get(current);
        if (parentAgent === undefined)
          return { ancestors, complete: true };
        const parent = agentSessions.get(parentAgent);
        if (!parent)
          return { ancestors, complete: false, stopped: "lookup" };
        if (parent === sid || ancestors.includes(parent))
          return { ancestors, complete: false, stopped: "cycle" };
        ancestors.push(parent);
        current = parent;
      }
      return { ancestors, complete: false, stopped: "cap" };
    };
    const gateFor = async (sid) => {
      if (unarmed)
        return { refusal: NOT_ARMED };
      if (sid)
        return { id: await gatingSession(sid, ancestry, HARNESS) };
      return anySentinel() ? { refusal: NO_SESSION } : { id: "" };
    };
    const armFor = async (ctx, sid, skill, cwd) => {
      if (!isPipelineSkill(skill))
        return;
      if (!sid) {
        unarmed = true;
        console.error(`super-fr: ${NOT_ARMED_STATUS} \u2014 ${skill} was loaded, but omp gave no session id; shell and code calls are refused for the rest of this session.`);
        setStatus(ctx, `fr: ${NOT_ARMED_STATUS}`);
        return;
      }
      const walked = await ancestry(sid);
      const root = walked.complete && walked.ancestors.length > 0 ? walked.ancestors[walked.ancestors.length - 1] : undefined;
      if (!walked.complete && sessionParents.get(sid) !== undefined) {
        announceWalkStop(HARNESS, sid, walked.stopped ?? "lookup", "a pipeline skill it loads arms only itself, not its top-level session");
      }
      writePipelineSentinel(sid, skill, cwd, root);
    };
    const spawnWorkspace = async (sid) => {
      const own = boundWorktree(sid);
      if (own)
        return own;
      for (const ancestor of (await ancestry(sid)).ancestors) {
        const bound = boundWorktree(ancestor);
        if (bound)
          return bound;
      }
      return;
    };
    const refreshStatus = (ctx, cwd) => {
      bounded(readStatus(cwd), budgetMs, "").then((text) => setStatus(ctx, text));
    };
    const loadedRules = () => {
      if (rules)
        return rules;
      const loaded = loadRules(rulesDir, (d) => readdirSync6(d), (p) => readFileSync6(p, "utf8"), (line) => console.error(line));
      if (loaded.complete)
        rules = loaded.rules;
      return loaded.rules;
    };
    pi.on("session_start", async (_event, ctx) => {
      try {
        const sid = note(ctx);
        if (isSub(ctx) || !sid)
          return;
        const cwd = cwdOr(ctx);
        refreshStatus(ctx, cwd);
        if (markerValid(cwd))
          bind(["isolation", "attach", "--session", sid, "--repo", cwd, "--harness", HARNESS], cwd).catch(() => {});
      } catch {}
      return;
    });
    pi.on("session_shutdown", async (_event, ctx) => {
      try {
        const sid = note(ctx);
        if (sid && !isSub(ctx))
          detached(unbindArgs(sid), cwdOr(ctx));
      } catch {}
      return;
    });
    pi.on("tool_result", async (event, ctx) => {
      try {
        if (event?.toolName === "bash" && typeof event.toolCallId === "string")
          shells.forget(event.toolCallId);
        const sid = note(ctx);
        if (event?.toolName !== "bash" || isSub(ctx) || !sid)
          return;
        const input = event.input && typeof event.input === "object" ? event.input : {};
        const command = typeof input.command === "string" ? input.command : "";
        const cwd = cwdOr(ctx);
        const args = bindArgs(command, cwd, sid, HARNESS, process.env.HOME ?? "", { pinPrefixed: true });
        if (args) {
          bind(args, cwd).catch(() => {});
          refreshStatus(ctx, cwdOr(ctx));
        }
      } catch {}
      return;
    });
    pi.on("tool_call", async (event, ctx) => {
      const left = deadline(budgetMs);
      const toolName = event?.toolName;
      try {
        const sid = note(ctx);
        const cwd = cwdOf(ctx);
        const input = event?.input && typeof event.input === "object" ? event.input : {};
        if (toolName === "read") {
          const skill = typeof input.path === "string" ? SKILL_URL.exec(input.path)?.[1] : undefined;
          if (skill)
            await armFor(ctx, sid, skill, cwdOr(ctx));
          return;
        }
        if (toolName === "task") {
          const agent = isolatedTask(input);
          return agent ? block(isolatedTaskRefusal(agent)) : undefined;
        }
        if (cwd === undefined) {
          const gated = toolName === "eval" || toolName === "bash" || writeTargets(toolName, input).kind !== "skip";
          return gated ? block(NO_CWD) : undefined;
        }
        if (toolName === "eval") {
          const gate = await gateFor(sid);
          if ("refusal" in gate)
            return block(gate.refusal);
          const refusal = codeRefusal("eval", cwd, gate.id, decide2);
          return refusal ? block(refusal) : undefined;
        }
        if (toolName === "bash") {
          const command = typeof input.command === "string" ? input.command : "";
          const here = cwd;
          const gate = await gateFor(sid);
          if ("refusal" in gate)
            return block(gate.refusal);
          const refusal = decide2(command, here, gate.id, SHELL_OPTIONS);
          if (refusal)
            return block(refusal);
          const pushRefusal = await bounded(decidePush(command, here, gate.id, options.prState), left(), undefined);
          if (pushRefusal)
            return block(pushRefusal);
          const approvalRefusal2 = await decideApproval(command, async () => sid ? [sid, ...(await ancestry(sid)).ancestors] : []);
          if (approvalRefusal2)
            return block(approvalRefusal2);
          const written = stripPinPrefix(command);
          if (isOmpOwnCommand(written))
            return written === command ? undefined : { input: { ...input, command: written } };
          const pinned = await bounded(identity(), left(), undefined);
          if (typeof event.toolCallId === "string")
            shells.remember(event.toolCallId, { cwd: here, changesDir: changesDir(command) });
          return { input: { ...input, command: pinPrefix(pinned, HARNESS) + stripPinPrefix(command) } };
        }
        const parent = event?.parentToolCallId;
        const base = typeof parent === "string" && parent !== "" ? shells.directoryFor(parent) : cwd;
        return writeGate(toolName, input, base, left);
      } catch (error) {
        if (toolName === "read")
          return;
        return block(`fr-isolation: the ${String(toolName)} gate failed, so the call is blocked: ${String(error)}`);
      }
    });
    pi.on("user_bash", async (event, ctx) => {
      try {
        const gate = await gateFor(note(ctx));
        if ("refusal" in gate)
          return refusedRun(gate.refusal);
        const cwd = cwdOf(ctx);
        if (cwd === undefined)
          return refusedRun(NO_CWD);
        const here = shellCwd(cwd, event?.cwd);
        const command = typeof event?.command === "string" ? event.command : "";
        const refusal = decide2(command, here, gate.id, SHELL_OPTIONS);
        return refusal ? refusedRun(refusal) : undefined;
      } catch (error) {
        return refusedRun(`fr-isolation: the shell gate failed, so the command is refused: ${String(error)}`);
      }
    });
    pi.on("user_python", async (event, ctx) => {
      try {
        const gate = await gateFor(note(ctx));
        if ("refusal" in gate)
          return refusedRun(gate.refusal);
        const cwd = cwdOf(ctx);
        if (cwd === undefined)
          return refusedRun(NO_CWD);
        const here = shellCwd(cwd, event?.cwd);
        const refusal = codeRefusal("user_python", here, gate.id, decide2);
        return refusal ? refusedRun(refusal) : undefined;
      } catch (error) {
        return refusedRun(`fr-isolation: the code gate failed, so the cell is refused: ${String(error)}`);
      }
    });
    pi.on("before_agent_start", async (event, ctx) => {
      const added = [];
      let system;
      try {
        const sid = note(ctx);
        const cwd = cwdOr(ctx);
        const skill = typeof event?.prompt === "string" ? SLASH_SKILL.exec(event.prompt)?.[1] : undefined;
        if (skill)
          await armFor(ctx, sid, skill, cwd);
        if (!Array.isArray(event?.systemPrompt))
          return;
        system = event.systemPrompt;
        for (const rule of loadedRules()) {
          if (missingRules([rule], [...system, ...added]).length > 0)
            added.push(rule.text);
        }
        if (!isSub(ctx) && firstServe(served, sid)) {
          const nag = await bounded(nagFor(cwd, askNag), budgetMs, undefined);
          if (nag)
            added.push(nag);
        }
      } catch {}
      return system && added.length > 0 ? { systemPrompt: [...system, ...added] } : undefined;
    });
    pi.on("session_stop", async (event, ctx) => {
      try {
        const sid = note(ctx);
        if (event?.stop_hook_active === true || isSub(ctx) || !sid)
          return;
        const where = boundWorktree(sid);
        if (!where)
          return;
        const nudge = await bounded(idleNudgeFor(checkIdle, where, actedOn, sid, true), budgetMs, undefined);
        return nudge ? { decision: "block", reason: nudge } : undefined;
      } catch {
        return;
      }
    });
    pi.on("before_subagent_spawn", async (event, ctx) => {
      try {
        const sid = note(ctx);
        const where = sid ? await spawnWorkspace(sid) : undefined;
        if (!where)
          return;
        const model = await bounded(spawnModelFor(event?.agent, where, askModel), budgetMs, undefined);
        return model ? { model } : undefined;
      } catch {
        return;
      }
    });
  };
}
var src_default = createExtension();
export {
  src_default as default,
  createExtension,
  UNREADABLE_WRITE,
  STATUS_KEY,
  NOT_ARMED_STATUS,
  HARNESS,
  DEFAULT_BUDGET_MS
};
