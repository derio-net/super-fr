"""Inventory the named orgs, or finish selected quiet adoptions. See docs/merge-protection.md."""

from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

OWNER = r"[a-zA-Z0-9][a-zA-Z0-9-]*"
SLUG = OWNER + r"/(?!\.{1,2}$)[a-zA-Z0-9_.-]+"
SWITCH = ".fr/settings.yaml"
WORKFLOW = ".github/workflows/fr-config-change.yml"
REMOVE = "chore/fr-placement-move-to-quiet"
CONFIG_HEADS = ("fr-config-change/", "fr-config-proposal/")
PROFILE = re.compile(r"\.devcontainer/[^./][^/]*/devcontainer\.json")
SLOT = re.compile(r"fr-queue/(s-[0-9a-f]{8})/slot-([1-9][0-9]{0,3})")
QUEUE_TRAILER = "fr-queue-v1: "
# GitHub's exact answers, matched in full on the one route each belongs to (gh#2159).
# fr.real_ghrestclient.FREE_PLAN_RULESETS_NOTICE plus GitHub's ending; a test pins the two.
FREE_PLAN = "Upgrade to GitHub Pro or make this repository public to enable this feature."
EMPTY = "Git Repository is empty."
UNRELATED = re.compile(r"No common ancestor between \S.* and \S.*\.")
# The fixed codes an unreadable row may print; anything else prints `unreadable`.
UNREADABLE = frozenset(
    {"rate-limited", "sso", "forbidden", "not-found", "tree-missing", "default-missing"}
)


class RefusalError(Exception):
    """Only fixed reason codes cross the output boundary."""


def require(ok, reason="unreadable"):
    if not ok:
        raise RefusalError(reason)


READ_ERRORS = (
    RefusalError,
    KeyError,
    ValueError,
    TypeError,
    OSError,
    RecursionError,
    subprocess.TimeoutExpired,
)
SETUP = Path(__file__).resolve().with_name("setup-config-app.sh")
LOG = logging.Logger("fr-adopt-quiet")
LOG.addHandler(logging.NullHandler())  # preview has no output channel for private diagnostics


def oid(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value))
    return value


def text(value):
    require(isinstance(value, str) and value and value.isprintable())
    return value


def rows(value):
    require(isinstance(value, list) and all(isinstance(item, dict) for item in value))
    return value


def fr_python():
    # The same sibling interpreter as tests/scenarios/_common.sh's candidate_python.
    # It runs the installed readers, isolated from the checkout and without bytecode writes.
    fr = shutil.which("fr")
    require(fr, "install-fr")
    python = Path(fr).resolve().with_name("python")
    require(python.is_file() and os.access(python, os.X_OK), "reader")
    return str(python)


@contextmanager
def interpreter(log):
    reader = "from fr.commands.placement_cmd import read_inventory; read_inventory()"
    with subprocess.Popen(
        [fr_python(), "-I", "-B", "-c", reader],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=log if log is not None else subprocess.DEVNULL,
        text=True,
    ) as proc:

        def judge(repo, **data):
            print(json.dumps(dict(repo=repo, **data)), file=proc.stdin, flush=True)
            result = json.loads(proc.stdout.readline())
            require(isinstance(result, dict) and not result.get("unreadable"))
            return result

        try:
            try:
                roots = judge("", roots=True)["roots"]
            except READ_ERRORS as exc:
                raise RefusalError("reader") from exc
            judge.plans = tuple(
                f"{root}/{folder}/"
                for root in roots
                for folder in ("plans", "implemented/plans", "archived-plans")
            )
            yield judge
        finally:
            proc.stdin.close()


def environment():
    # Keep the installed toolchain and login. A parent git workspace, policy override
    # or different forge selected in the shell must not redirect a read or a write.
    return {
        k: os.environ[k]
        for k in (
            "PATH",
            "HOME",
            "XDG_STATE_HOME",
            "XDG_CONFIG_HOME",
            "GH_CONFIG_DIR",
            "TERM",
            "LANG",
        )
        if k in os.environ
    }


def get(path, *, paged=False, classic=False, listed=False):
    args = ["--paginate", "--slurp"] if paged else []
    done = subprocess.run(
        ["gh", "api", *args, path],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=120,
        check=False,
        env=environment(),
    )
    if classic and done.returncode and "HTTP 404" in done.stderr:
        return None
    if done.returncode:
        LOG.error("gh read %s: %s", path, done.stderr)
        raise RefusalError(failure(path, done))
    answer = json.loads(done.stdout)
    if paged:
        require(isinstance(answer, list) and answer)
    else:
        require(isinstance(answer, list if listed else dict))
    return answer


def failure(path, done):
    """A fixed code for a failed read. Only GitHub's exact answer on its own route is a
    fact; every other refusal stays a refusal (a 403 is never the plan's, a 404 never
    unrelated histories or emptiness, by its status alone)."""
    stderr = done.stderr or ""
    try:
        body = json.loads(done.stdout) if done.stdout else None
    except ValueError:
        body = None
    if isinstance(body, list) and len(body) == 1:
        body = body[0]  # `--paginate --slurp` writes even an error page inside an array
    message = body.get("message") if isinstance(body, dict) else None
    status = body.get("status") if isinstance(body, dict) else None
    said = stderr + " " + (message if isinstance(message, str) else "")
    if "(HTTP 429)" in stderr or "rate limit" in said.lower():
        return "rate-limited"
    if "(HTTP 403)" in stderr:
        if (
            status == "403"
            and message == FREE_PLAN
            and ("/rules/branches/" in path or path.endswith("/protection"))
        ):
            return "plan-notice"
        return "sso" if "SAML" in said or "SSO" in said else "forbidden"
    if "(HTTP 404)" in stderr:
        if (
            status == "404"
            and "/compare/" in path
            and isinstance(message, str)
            and UNRELATED.fullmatch(message)
        ):
            return "unrelated-history"
        return "not-found"
    if "(HTTP 409)" in stderr and status == "409" and message == EMPTY and "/commits?" in path:
        return "empty"
    return "unreadable"


def private_dotcom(meta):
    """GitHub's plan notice is a fact only for a private repository on GitHub.com."""
    return (
        meta.get("private") is True
        and meta.get("visibility") == "private"
        and meta.get("html_url") == "https://github.com/" + meta.get("full_name", "")
    )


def plan_notice(row, exc, code, branch):
    """Record that GitHub's plan offers no *code* policy here, or re-raise *exc*."""
    if str(exc) != "plan-notice":
        raise exc
    require(private_dotcom(row.meta), "forbidden")
    row.limits.append((code, branch))


def compare(repo, base, head):
    """GitHub's compare of *base*...*head*, or None for its exact no-common-ancestor answer."""
    try:
        return get(f"repos/{repo}/compare/{base}...{head}")
    except RefusalError as exc:
        if str(exc) == "unrelated-history":
            return None
        raise


def listing(path):
    endpoint = path + ("&" if "?" in path else "?") + "per_page=100"
    return [entry for page in get(endpoint, paged=True) for entry in rows(page)]


def branches(repo):
    found = {}
    for branch in listing(f"repos/{repo}/branches"):
        name = text(branch["name"])
        require(name not in found)
        found[name] = oid(branch["commit"]["sha"])
    return found


def tree(repo, tip):
    answer = get(f"repos/{repo}/git/trees/{tip}?recursive=1")
    require(answer["truncated"] is False)
    result = {}
    for item in rows(answer["tree"]):
        path = text(item["path"])
        require(path not in result and item["type"] in ("tree", "blob", "commit"))
        if item["type"] != "tree":
            result[path] = (text(item["mode"]), oid(item["sha"]))
    return result


def blob(repo, files, name):
    if name not in files:
        return None
    mode, sha = files[name]
    require(mode in ("100644", "100755"))
    reply = get(f"repos/{repo}/git/blobs/{sha}")
    require(reply["sha"] == sha and reply["encoding"] == "base64")
    require(isinstance(reply["content"], str))
    data = base64.b64decode(reply["content"].replace("\n", ""), validate=True)
    require(len(data) == reply["size"])
    return data.decode()


def rules(row, branch):
    try:
        result = listing(f"repos/{row.name}/rules/branches/{quote(branch, safe='')}")
    except RefusalError as exc:
        # GitHub enforces no ruleset on a private GitHub.com repository on this plan: no
        # rule applies, and none can be written. Never protection (gh#2159).
        plan_notice(row, exc, "rules-plan", branch)
        return []
    for rule in result:
        if text(rule["type"]) == "pull_request":
            params = rule["parameters"]
            require(
                isinstance(params, dict)
                and type(params["required_approving_review_count"]) is int
                and params["required_approving_review_count"] >= 0
            )
            for key in ("dismiss_stale_reviews_on_push", "require_last_push_approval"):
                require(type(params.get(key, False)) is bool)
    return result


def review_required(row, default):
    effective = rules(row, default)
    branch = f"repos/{row.name}/branches/{quote(default, safe='')}"
    try:
        classic = get(branch + "/protection", classic=True)
    except RefusalError as exc:
        # Classic protection is read and judged on its own: the plan's notice on its own
        # route, then the branch itself must say it is unprotected.
        plan_notice(row, exc, "protection-plan", default)
        classic = None
    if classic is None:
        details = get(branch)
        require(
            details["protected"] is False
            or (
                effective
                and isinstance(details["protection"], dict)
                and details["protection"]["enabled"] is False
            )
        )
        classic = {}
    params = [r["parameters"] for r in effective if r["type"] == "pull_request"]
    if classic.get("required_pull_request_reviews") is not None:
        require(isinstance(classic["required_pull_request_reviews"], dict))
        params.append(classic["required_pull_request_reviews"])
    return any(
        p.get("required_approving_review_count", 0) > 0
        or p.get("require_last_push_approval")
        or p.get("require_code_owner_review")
        or p.get("require_code_owner_reviews")
        or p.get("required_reviewers")
        for p in params
    )


def has_app_id(repo):
    pages = get(f"repos/{repo}/actions/variables?per_page=100", paged=True)
    variables = [item for page in rows(pages) for item in rows(page["variables"])]
    require(all(p["total_count"] == len(variables) for p in pages))
    ids = [text(v["value"]) for v in variables if text(v["name"]) == "FR_CONFIG_APP_ID"]
    require(not ids or (len(ids) == 1 and re.fullmatch("[1-9][0-9]*", ids[0])))
    return bool(ids)


@dataclass
class Snapshot:
    name: str
    state: str
    meta: dict = field(default_factory=dict)
    refs: dict = field(default_factory=dict)
    inputs: dict = field(default_factory=dict)
    pulls: list = field(default_factory=list)
    config: dict = field(default_factory=dict)
    switch: str | None = None
    expected_switch: str | None = None
    blocked: list = field(default_factory=list)
    quiet: bool = False
    protected: bool = False
    app: bool = False
    review: bool = False
    reason: str = ""
    limits: list = field(default_factory=list)

    def describe(self, redacted):
        parts = [self.state]
        if self.reason and self.reason != self.state:
            parts.append(self.reason)
        if self.refs:
            if self.state == "repo":
                parts.append("move" if self.inputs else "init")
            parts.append("app" if self.app else "without-app")
            if not self.protected:
                parts.append("missing-rule")
            if self.review:
                parts.append("review-required")
            if self.state != "quiet":
                parts.append("native-preflight")
            for code in dict.fromkeys(code for code, _ in self.limits):
                details = [detail for c, detail in self.limits if c == code]
                parts.append(code if redacted else f"{code}:{details!r}")
            if self.blocked:
                parts.append("blocked")
                parts.extend(
                    reason if redacted else f"{reason}:{detail!r}"
                    for reason, detail in self.blocked
                )
        return " ".join(parts)


def busy(row, judge, remote, refs):
    try:
        for branch, sha in (refs if refs is not None else branches(remote)).items():
            if not branch.startswith("fr-triage/"):
                continue
            state = blob(remote, tree(remote, sha), "judgements.yaml")
            require(state is not None)
            for reason in judge(row.name, state=state)["busy"]:
                add_busy(row, reason)
    except READ_ERRORS:
        row.blocked.append(("state-unknown", remote))


def add_busy(row, reason):
    code = "queue" if reason.startswith("queue entry ") else "state-unknown"
    if "close-out" in reason:
        code = "close-out"
    row.blocked.append((code, reason))


def landed_release(row, default_tip, landed, under):
    """The paths the release a train landed changed: one commit on its combination, held
    by the default branch. Empty when the forge does not say exactly that."""
    held = compare(row.name, landed, default_tip)
    diff = compare(row.name, under, landed)
    if held is None or diff is None or held["status"] not in ("identical", "ahead"):
        return set()
    commits = rows(diff["commits"])
    if not (
        diff["status"] == "ahead"
        and diff["ahead_by"] == 1
        and len(commits) == 1
        and commits[0]["sha"] == landed
        and [p["sha"] for p in rows(commits[0]["parents"])] == [under]
    ):
        return set()
    return changed_paths(diff)


def changed_paths(diff):
    files = rows(diff["files"])
    require(len(files) < 300)  # GitHub caps compare at 300 files
    return {text(f["filename"]) for f in files} | {
        text(f["previous_filename"]) for f in files if "previous_filename" in f
    }


def lone_release(diff, tip, claim, landed_paths):
    """The forge's own account of a retained slot (gh#2158): the default branch holds the
    recorded combination and lacks exactly one commit of the slot, the tip, which is the
    queue's release commit on that combination at the recorded version and changes only
    paths the train's landed release changed too. Anything else may be product work."""
    combo = oid(claim["combo"])
    commits = rows(diff["commits"])
    if not (
        diff["status"] == "diverged"
        and diff["ahead_by"] == 1
        and diff["total_commits"] == 1
        and len(commits) == 1
        and commits[0]["sha"] == tip
        and [p["sha"] for p in rows(commits[0]["parents"])] == [combo]
        and diff["merge_base_commit"]["sha"] == combo
    ):
        return False
    lines = commits[0]["commit"]["message"].rstrip("\n").split("\n")
    identity = json.dumps({"previous": combo, "only": False}, separators=(",", ":"))
    marks = [line for line in lines if line.strip().lower().startswith("fr-queue-v")]
    return (
        lines[0] == "release: v" + text(claim["version"])
        and marks == [QUEUE_TRAILER + identity]
        and lines[-1] == marks[0]
        and bool(landed_paths)
        and changed_paths(diff) <= landed_paths
    )


def settle_slots(row, judge, slots, state_repos):
    """Hold every divergent slot but those a completed train left behind, as the scope's
    every readable state copy claims and the forge corroborates (gh#2158)."""
    default_tip = row.refs[row.meta["default_branch"]]
    cleared = set()
    landed = {}
    scopes = {}
    for branch, (tip, _) in slots.items():
        if match := SLOT.fullmatch(branch):
            scopes.setdefault(match[1], {})[branch] = tip
    for scope, mine in scopes.items():
        claims = []
        for remote in dict.fromkeys([row.name, *state_repos]):
            try:
                require(re.fullmatch(SLUG, remote))
                refs = row.refs if remote.lower() == row.name.lower() else branches(remote)
                if "fr-triage/" + scope not in refs:
                    continue
                state = blob(remote, tree(remote, refs["fr-triage/" + scope]), "judgements.yaml")
                require(state is not None)
                claims.append(judge(row.name, state=state, scope=scope, slots=mine)["superseded"])
            except READ_ERRORS:
                claims.append({})  # an unreadable copy may say the slot is in use
        for branch, claim in (claims[0] if claims else {}).items():
            if branch not in mine or any(c.get(branch) != claim for c in claims):
                continue  # conflicting copies are no evidence
            try:
                key = (oid(claim["landed"]), oid(claim["landed_combo"]))
                if key not in landed:
                    landed[key] = landed_release(row, default_tip, *key)
                if lone_release(slots[branch][1], mine[branch], claim, landed[key]):
                    cleared.add(branch)
            except READ_ERRORS:
                continue
    row.blocked.extend(("queue", branch) for branch in slots if branch not in cleared)


def inspect(meta, judge):
    name = meta["full_name"]
    require(type(meta["archived"]) is bool and type(meta["id"]) is int)
    default = text(meta["default_branch"])
    refs = branches(name)
    if not refs:
        # Demonstrably empty only by GitHub's own answer that no commit exists; a size of
        # zero or a missing tree is not (gh#2159).
        try:
            get(f"repos/{name}/commits?per_page=1", listed=True)
        except RefusalError as exc:
            if str(exc) == "empty":
                return None
            raise
        raise RefusalError("default-missing")
    require(default not in ("fr", "fr-config", REMOVE))
    require(default in refs, "default-missing")
    try:
        main = tree(name, refs[default])
    except RefusalError as exc:
        raise RefusalError("tree-missing" if str(exc) == "not-found" else str(exc)) from exc
    enabled = any(PROFILE.fullmatch(p) or p.startswith(judge.plans) for p in main)
    if not enabled and not {"fr-config", "fr"}.intersection(refs):
        return None
    if enabled and meta["archived"]:
        return Snapshot(name, "archived")
    row = Snapshot(name, "repo", meta, refs)
    config = tree(name, refs["fr-config"]) if "fr-config" in refs else {}
    require(
        all(
            p.startswith(".fr/") and mode in ("100644", "100755") for p, (mode, _) in config.items()
        )
    )
    row.config = config
    if "fr" in refs:
        memory = tree(name, refs["fr"])
        require(
            all(
                p in ("README.md", "settings.yaml")
                or p.startswith(("features/", "epics/", "repo/", "ledger/"))
                for p in memory
            )
        )
    changed = {}
    slots = {}
    for branch, sha in refs.items():
        if branch in (default, "fr", "fr-config", REMOVE) or branch.startswith(
            ("fr-triage/", *CONFIG_HEADS)
        ):
            continue
        if sha == refs[default]:
            continue
        diff = compare(name, refs[default], sha)
        if diff is None:
            # Histories that share no commit: nothing can be said about pending work on it.
            row.blocked.append(("unrelated-history", branch))
            continue
        if branch.startswith("fr-queue/"):
            # A retained slot the default branch already holds is idle and reusable. Any
            # other slot is held unless a completed train provably left it (settle_slots).
            if diff.get("status") not in ("identical", "behind"):
                slots[branch] = (sha, diff)
            continue
        files = rows(diff["files"])
        require(len(files) < 300)  # GitHub caps compare at 300, even when commits paginate.
        changed[branch] = [text(f["filename"]) for f in files if text(f["status"]) != "removed"]
    row.pulls = listing(f"repos/{name}/pulls?state=open")
    heads = [text(pr["head"]["ref"]) for pr in row.pulls]
    config_rules = rules(row, "fr-config") if "fr-config" in refs else []
    row.switch = blob(name, config, SWITCH)
    answer = judge(
        name,
        switch=row.switch,
        product=blob(name, main, SWITCH),
        files=list(main),
        branches=changed,
        heads=heads,
        rules=config_rules,
        fragments={
            p: blob(name, main, p) for p in main if re.fullmatch(r"\.changes/[^/]+\.ya?ml", p)
        },
    )
    row.quiet = answer["quiet"]
    row.expected_switch = answer["expected_switch"]
    if row.quiet and row.expected_switch is not None and row.switch != row.expected_switch:
        row.blocked.append(("config-mismatch", SWITCH))
    if not enabled and not row.quiet and "fr" not in refs:
        return None
    if meta["archived"]:
        return Snapshot(name, "archived") if row.quiet else None
    if slots:
        settle_slots(row, judge, slots, answer["state_repos"])
    row.inputs = {p: main[p] for p in answer["inputs"]}
    require(all(mode in ("100644", "100755") for mode, _ in row.inputs.values()))
    # An unavailable policy is never protection, whatever any personal grant says.
    row.protected = answer["protected"] and not row.limits
    row.review = review_required(row, default)
    app_id = has_app_id(name)
    row.app = WORKFLOW in main and app_id
    if (WORKFLOW in main) != app_id or (not row.app and "fr-config-app-workflow" in refs):
        row.blocked.append(("app-incomplete", "setup"))
    if row.quiet and "fr" in refs and not row.inputs:
        if not memory:
            row.blocked.append(("ambiguous", "fr"))
        row.state = "quiet"
    elif row.quiet or "fr" in refs or REMOVE in refs:
        row.state = "interrupted"
    elif "fr-config" in refs and not row.inputs:
        row.blocked.append(("ambiguous", "fr-config"))
    for head in heads:
        if head.startswith(CONFIG_HEADS):
            row.blocked.append(("config-pr", head))
        if head == REMOVE:
            row.blocked.append(("removal-pr", head))
    if row.state != "quiet":
        for key, reason in (
            ("branches", "artifact-branch"),
            ("bookkeeping", "bookkeeping-pr"),
            ("fragments", "fragment"),
        ):
            row.blocked.extend((reason, item) for item in answer[key])
        for problem in answer["busy"]:
            add_busy(row, problem)
        busy(row, judge, name, refs)
        for remote in answer["state_repos"]:
            if remote.lower() != name.lower():
                require(re.fullmatch(SLUG, remote))
                busy(row, judge, remote, None)
    return row


def unreadable(exc):
    """The fixed code an operator acts on; never the forge's or a reader's own words."""
    code = str(exc) if isinstance(exc, RefusalError) else ""
    return code if code in UNREADABLE else "unreadable"


def inventory(orgs, judge):
    found = {}
    errors = 0
    for org in orgs:
        try:
            repos = listing(f"orgs/{org}/repos?type=all")
            names = [text(repo["full_name"]) for repo in repos]
            require(len(set(n.lower() for n in names)) == len(names))
            require(all(re.fullmatch(SLUG, n) and n.split("/")[0].lower() == org for n in names))
        except READ_ERRORS as exc:
            found[org] = Snapshot(org, "unreadable", reason=unreadable(exc))
            errors += 1
            continue
        for name, metadata in zip(names, repos):
            try:
                row = inspect(metadata, judge)
            except READ_ERRORS as exc:
                row = Snapshot(name, "unreadable", reason=unreadable(exc))
            if row:
                found[name.lower()] = row
    return found, errors


def label(name, salt):
    if salt is None:
        return name
    return "id-" + hashlib.sha256(salt + name.lower().encode()).hexdigest()[:16]


def private_directory(create):
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    target = root / "fr/adopt-quiet"
    require(target.is_absolute() and not target.is_symlink(), "state-directory")
    target = target.resolve()
    require(not any((p / ".git").exists() for p in (target, *target.parents)), "state-inside-repo")
    if create:
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not target.exists():
        return target
    require(target.is_dir(), "state-directory")
    require(
        target.stat().st_uid == os.getuid() and not target.stat().st_mode & 0o077,
        "state-permissions",
    )
    return target


@contextmanager
def private_log(directory):
    if directory is None:
        yield None
        return
    path = directory / "adoption.log"
    require(not path.is_symlink(), "state-directory")
    with path.open("a", encoding="utf-8") as log:
        try:
            fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RefusalError("locked") from exc
        info = os.fstat(log.fileno())
        require(
            info.st_uid == os.getuid() and info.st_nlink == 1 and info.st_mode & 0o777 == 0o600,
            "state-permissions",
        )
        handler = logging.StreamHandler(log)
        LOG.addHandler(handler)
        try:
            yield log
        finally:
            LOG.removeHandler(handler)


def private_salt(directory, create):
    path = directory / "salt"
    require(not path.is_symlink(), "state-directory")
    if not path.exists():
        salt = os.urandom(32)
        if create:
            require(not any(directory.glob("id-*/plan.json")), "state-directory")
            with path.open("xb") as stream:
                stream.write(salt)
        return salt
    info = path.stat()
    require(
        path.is_file()
        and info.st_uid == os.getuid()
        and info.st_mode & 0o777 == 0o600
        and info.st_size == 32,
        "state-permissions",
    )
    return path.read_bytes()


def check_url(meta):
    url = text(meta["clone_url"])
    name = re.escape(meta["full_name"])
    require(
        re.fullmatch(r"https://[A-Za-z0-9.-]+/" + name + r"\.git", url)
        and url == meta["html_url"] + ".git",
        "clone-url",
    )
    return url


def execute(args, cwd, terminal=False):
    env = environment()
    if not terminal:
        env.update(GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1")
    result = subprocess.run(
        args,
        cwd=cwd,
        text=True,
        env=env,
        check=False,
        stdin=None if terminal else subprocess.DEVNULL,
        capture_output=not terminal,
        # Native approval uses /dev/tty, not stdin. A redacted or piped invocation
        # must have no controlling terminal from which to ask for consent.
        start_new_session=not terminal,
        timeout=None if terminal else 600,
    )
    if result.returncode and not terminal:
        LOG.error(
            "%s exited %s: stdout=%r stderr=%r",
            args[0],
            result.returncode,
            result.stdout,
            result.stderr,
        )
    return result


def git(root, *args, reason="git-read"):
    try:
        done = execute(["git", *args], root)
    except (OSError, subprocess.TimeoutExpired) as exc:
        LOG.error("git %s: %r", args[0], exc)
        raise RefusalError(reason) from exc
    require(done.returncode == 0, reason)
    return done.stdout.rstrip("\n")


def checkout(path, row, new):
    url = check_url(row.meta)
    default = row.meta["default_branch"]
    require(not default.startswith("-") and not path.is_symlink(), "wrong-clone")
    if not path.exists():
        require(new, "missing-clone")
        require(git(path.parent, "ls-remote", "--get-url", url) == url, "clone-url")
        git(path.parent, "clone", "--quiet", "--", url, str(path), reason="clone-refused")
    dot = path / ".git"
    require(
        dot.is_dir()
        and not dot.is_symlink()
        and Path(git(path, "rev-parse", "--show-toplevel")).resolve() == path
        and git(path, "remote", "get-url", "--all", "origin") == url
        and git(path, "remote", "get-url", "--push", "--all", "origin") == url,
        "wrong-clone",
    )
    require(not git(path, "status", "--porcelain", "--untracked-files=all"), "dirty-clone")
    require(
        not any(
            (dot / name).exists()
            for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply")
        ),
        "dirty-clone",
    )
    require(
        git(path, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", reason="wrong-default")
        == "origin/" + default,
        "wrong-default",
    )
    git(path, "fetch", "--quiet", "--prune", "--no-tags", "origin", reason="fetch-refused")
    for branch in (default, "fr", "fr-config", REMOVE):
        if branch in row.refs:
            require(
                git(path, "rev-parse", "refs/remotes/origin/" + branch, reason="stale-clone")
                == row.refs[branch],
                "stale-clone",
            )
    current = git(path, "symbolic-ref", "--short", "HEAD", reason="wrong-head")
    if current == REMOVE and not new and REMOVE in row.refs:
        require(git(path, "rev-parse", "HEAD") == row.refs[REMOVE], "wrong-head")
        git(path, "switch", "--quiet", default, reason="wrong-head")
    else:
        require(current == default, "wrong-head")
    head = git(path, "rev-parse", "HEAD")
    if head != row.refs[default]:
        git(
            path, "merge-base", "--is-ancestor", head, row.refs[default], reason="default-rewritten"
        )
        git(path, "merge", "--ff-only", "--quiet", row.refs[default], reason="stale-clone")
        require(git(path, "rev-parse", "HEAD") == row.refs[default], "wrong-head")


def sync_copy(root, row, copy):
    require(contains(row, "fr", oid(copy)), "copy-mismatch")
    if git(root, "rev-parse", "refs/heads/fr", reason="copy-mismatch") != row.refs["fr"]:
        # fr owns this linked checkout and its writer lock. Never move the ref underneath it.
        sync = "from fr.placement.quiet import sync_adoption_copy; sync_adoption_copy()"
        require(
            not execute([fr_python(), "-I", "-B", "-c", sync], root).returncode, "copy-mismatch"
        )
        require(
            git(root, "rev-parse", "refs/heads/fr", reason="copy-mismatch") == row.refs["fr"],
            "copy-mismatch",
        )


def checkpoint(root, row, plan):
    path = root / ".git/fr-placement-move.json"
    require(not path.is_symlink(), "checkpoint")
    if not path.exists():
        return None
    state = json.loads(path.read_text())
    require(
        isinstance(state, dict)
        and state.get("from") == "repo"
        and state.get("to") == "quiet"
        and state.get("layout") == "clean"
        and state.get("tracking") is None
        and state.get("run") is None
        and not state.get("config_kept"),
        "checkpoint",
    )
    done = state["done"]
    require(
        done == ["copy", "verify", "switch", "remove"][: len(done)]
        and all(state["git"][k] in ("ask", "auto") for k in ("push", "pr")),
        "checkpoint",
    )
    if done:
        source = oid(state["source_sha"])
        git(
            root,
            "merge-base",
            "--is-ancestor",
            oid(plan["source"]),
            source,
            reason="foreign-checkpoint",
        )
        git(
            root,
            "merge-base",
            "--is-ancestor",
            source,
            row.refs[plan["default"]],
            reason="default-rewritten",
        )
        git(root, "cat-file", "-e", oid(state["copy"]) + "^{commit}", reason="foreign-checkpoint")
    if "fr" in row.refs:
        require("verify" in done and contains(row, "fr", state["copy"]), "checkpoint")
    if "published" in state or row.quiet:
        require(
            "verify" in done and state["published"] == state["copy"] and "fr" in row.refs,
            "checkpoint",
        )
    if "switch" in done:
        require(
            row.quiet
            and set(state["config_carried"]) == {p for p in row.inputs if p.startswith(".fr/")},
            "checkpoint",
        )
    if "remove" in done:
        require(REMOVE in row.refs, "checkpoint")
    local = git(root, "for-each-ref", "--format=%(objectname)", "refs/heads/" + REMOVE)
    if REMOVE in row.refs or local:
        require("switch" in done and local and local == row.refs.get(REMOVE, local), "checkpoint")
        verify_removal(root, row, plan, local=local)
    return state


def verify_removal(root, row, plan, *, local=None):
    branch = "refs/heads/" + REMOVE
    commit = oid(local or row.refs[REMOVE])
    parents = git(
        root, "rev-list", "--parents", "-n", "1", branch, reason="removal-mismatch"
    ).split()
    require(
        row.quiet
        and commit == git(root, "rev-parse", branch, reason="removal-mismatch")
        and len(parents) == 2
        and parents[0] == commit,
        "removal-mismatch",
    )
    source = oid(parents[1])
    git(root, "merge-base", "--is-ancestor", oid(plan["source"]), source, reason="removal-mismatch")
    git(
        root,
        "merge-base",
        "--is-ancestor",
        source,
        row.refs[plan["default"]],
        reason="default-rewritten",
    )
    changes = git(
        root,
        "diff",
        "--name-status",
        "-z",
        "--no-renames",
        source,
        branch,
        reason="removal-mismatch",
    ).split("\0")
    require(
        changes.pop() == ""
        and changes
        and len(changes) % 2 == 0
        and all(status == "D" for status in changes[::2])
        and sorted(changes[1::2]) == sorted(row.inputs),
        "removal-mismatch",
    )
    for name, file in row.inputs.items():
        if name.startswith(".fr/") and name != SWITCH:
            require(row.config.get(name) == file, "config-mismatch")


def verify_merge(row, plan, merge):
    """The actual change to the default branch, even for an updated or squashed draft."""
    commit = get(f"repos/{row.name}/git/commits/{merge}")
    parents = rows(commit["parents"])
    require(commit["sha"] == merge and len(parents) in (1, 2), "removal-mismatch")
    before = tree(row.name, oid(parents[0]["sha"]))
    after = tree(row.name, merge)
    for path, file in plan["inputs"].items():
        require(before.pop(path, None) == tuple(file), "removal-mismatch")
    require(before == after, "removal-mismatch")


def history(row, head, base):
    owner = row.name.split("/")[0]
    endpoint = f"repos/{row.name}/pulls?state=all&head={quote(owner + ':' + head, safe='')}"
    return [
        pr
        for pr in listing(endpoint)
        if pr["head"]["ref"] == head
        and pr["head"]["repo"]["full_name"] == row.name
        and pr["base"]["ref"] == base
    ]


def landed(pr):
    return pr["state"] == "closed" and bool(pr["merged_at"]) and oid(pr["merge_commit_sha"])


def contains(row, branch, commit):
    tip = row.refs[branch]
    return tip == commit or get(f"repos/{row.name}/compare/{commit}...{tip}")["status"] == "ahead"


def ask(question):
    return input(question + " [y/N] ").strip().lower() in ("y", "yes")


class Adoption:
    """One selected repository. The local plan pins identities and obligations, never success."""

    def __init__(self, directory, row, judge, terminal, trust, app):
        self.row = row
        self.judge = judge
        self.terminal = terminal
        self.trust = trust
        self.app = app
        self.changed = False
        self.chosen = False
        self.directory = directory
        # Native fr worktrees are keyed by the clone's basename, not its full path.
        self.root = self.directory / ("adopt-" + self.directory.name)
        self.path = self.directory / "plan.json"

    def save(self):
        temp = self.path.with_suffix(".new")
        require(not temp.is_symlink(), "state-directory")
        with temp.open("w") as stream:
            json.dump(self.plan, stream)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(self.path)

    def fresh(self):
        meta = get("repos/" + self.row.name)
        for key in ("full_name", "id", "default_branch", "clone_url"):
            require(meta[key] == self.row.meta[key], "identity-changed")
        result = inspect(meta, self.judge)
        require(result and result.refs, "unreadable")
        self.row = result
        return result

    def perform(self, step, *args):
        before = self.row
        try:
            result = execute(args, self.root if args[0] == "fr" else self.directory, self.terminal)
        except (OSError, subprocess.TimeoutExpired) as exc:
            LOG.error(
                "%s %s: %r stdout=%r stderr=%r",
                before.name,
                step,
                exc,
                getattr(exc, "stdout", None),
                getattr(exc, "stderr", None),
            )
            raise RefusalError(step + "-interrupted may-have-landed") from exc
        after = self.fresh()
        if (after.refs, after.pulls, after.protected, after.app) != (
            before.refs,
            before.pulls,
            before.protected,
            before.app,
        ):
            self.changed = True
        if step == "move":
            self.remember(after)
        if step == "removal-pr" and result.returncode:
            for reason in ("removal-pr-approval", "removal-pr-changed"):
                if reason in (result.stderr or ""):
                    raise RefusalError(reason)
        require(result.returncode == 0, step + "-refused")
        if after.blocked:
            raise RefusalError(after.blocked[0][0])
        return after

    def remember(self, row):
        for pr in row.pulls:
            head = pr["head"]["ref"]
            if head.startswith(CONFIG_HEADS) and pr["base"]["ref"] == "fr-config":
                self.plan["config_prs"][head] = oid(pr["head"]["sha"])
        if "fr" in row.refs:
            self.plan.setdefault("copy", row.refs["fr"])
        if REMOVE in row.refs:
            self.plan.setdefault("removal", row.refs[REMOVE])
        self.save()

    def check_config(self, row):
        expected = self.plan["expected_switch"]
        if row.quiet and expected is not None:
            require(row.switch == expected, "config-mismatch")
        for head, sha in self.plan["config_prs"].items():
            prs = history(row, head, "fr-config")
            require(any(pr["head"]["sha"] == sha and landed(pr) for pr in prs), "config-pr")
        original = self.plan["config"]
        if original and row.refs.get("fr-config") != original:
            prs = listing(f"repos/{row.name}/pulls?state=closed&base=fr-config")
            require(
                any(
                    pr["base"]["ref"] == "fr-config"
                    and pr["head"]["ref"].startswith(CONFIG_HEADS)
                    and pr["head"]["repo"]["full_name"] == row.name
                    and landed(pr) == row.refs.get("fr-config")
                    for pr in prs
                ),
                "config-pr",
            )

    def move(self, row, new):
        default = row.meta["default_branch"]
        self.check_config(row)
        if row.quiet and not row.inputs:
            require(self.plan.get("removal"), "removal-pr")
            merges = [
                merge
                for pr in history(row, REMOVE, default)
                if (merge := landed(pr)) and contains(row, default, merge)
            ]
            require(len(merges) == 1, "removal-pr")
            verify_merge(row, self.plan, merges[0])
            require(contains(row, "fr", oid(self.plan["copy"])), "copy-mismatch")
            for path, file in self.plan["inputs"].items():
                if path.startswith(".fr/") and path != SWITCH:
                    require(row.config.get(path) == tuple(file), "config-mismatch")
            # Retire only the move's evidence. Setup is always checked against the live repo.
            self.plan["action"] = "setup"
            for key in ("expected_switch", "inputs", "config_prs", "config", "copy", "removal"):
                del self.plan[key]
            self.save()
            return row
        require(row.inputs, "source-changed")
        checkout(self.root, row, new or row.state == "repo")
        resume = checkpoint(self.root, row, self.plan)
        git(
            self.root,
            "merge-base",
            "--is-ancestor",
            oid(self.plan["source"]),
            row.refs[default],
            reason="default-rewritten",
        )
        if resume and "published" in resume:
            # Until publication is checkpointed the native move may still need to
            # create the linked checkout, even if its push already reached origin.
            sync_copy(self.root, row, resume["published"])
        if resume or row.state == "repo":
            require(not new or not resume, "checkpoint")
            if not resume:
                require(
                    not git(
                        self.root,
                        "for-each-ref",
                        "--format=%(objectname)",
                        "refs/heads/" + REMOVE,
                        "refs/heads/fr",
                        "refs/heads/fr-config",
                    ),
                    "unexpected-branch",
                )
            self.plan.update(inputs=row.inputs, expected_switch=row.expected_switch)
            self.save()
            row = self.perform("move", "fr", "placement", "move", "--to", "quiet")
            require(not checkpoint(self.root, row, self.plan), "config-pr")
        require(
            row.quiet and REMOVE in row.refs,
            "move-incomplete",
        )
        self.check_config(row)
        sync_copy(self.root, row, self.plan.get("copy", row.refs["fr"]))
        verify_removal(self.root, row, self.plan)
        self.remember(row)
        require(self.plan["removal"] == row.refs[REMOVE], "removal-mismatch")
        require(not history(row, REMOVE, default), "removal-pr")
        self.perform(
            "removal-pr",
            "fr",
            "placement",
            "move",
            "--to",
            "quiet",
            "--open-removal-pr",
            f"{row.name}@{row.refs[REMOVE]}",
        )
        raise RefusalError("removal-pr")

    def setup(self, row):
        require(row.state == "quiet" and not row.inputs, "move-incomplete")
        command = ["bash", str(SETUP), row.name]
        if not row.protected:
            options = ["--rules-only"]
            if self.trust:
                require(self.trust == row.refs["fr-config"], "review-tip")
                options.extend(["--yes", "--trust-fr-config", self.trust])
            else:
                require(self.terminal, "review-tip")
            row = self.perform("rules", *command, *options)
        require(row.state == "quiet" and row.protected, "rules-incomplete")
        # Effective protection alone cannot prove an empty bypass list. A different or
        # unreadable ruleset is not permission to write a second one.
        try:
            checked = execute([*command, "--check", "--rules-only"], self.directory.parent)
        except (OSError, subprocess.TimeoutExpired) as exc:
            LOG.error("%s rule check: %r", row.name, exc)
            raise RefusalError("rule-unverified") from exc
        require(not checked.returncode, "rule-unverified")
        # A visible app is check-only, even with fresh consent. A failed read is not
        # evidence that the app is missing or that writing it again would repair it.
        if self.chosen:
            if not row.app and self.app:
                require(not row.review, "review-required")
                options = []
                if self.terminal:
                    try:
                        key = input(
                            "Optional app key path (empty: use existing environment key): "
                        ).strip()
                    except EOFError as exc:
                        raise RefusalError("app-incomplete") from exc
                    if key:
                        options = ["--key", str(Path(key).expanduser().resolve())]
                else:
                    options = ["--yes"]
                row = self.perform("app", *command, *options)
            require(
                row.state == "quiet"
                and row.protected
                and row.app
                and not execute([*command, "--check"], self.directory).returncode,
                "app-incomplete",
            )

    def apply(self):
        require(self.row.refs, self.row.state)
        row = self.row if self.row.blocked else self.fresh()
        # GitHub's plan offers no rule this rollout could write here: refuse before any
        # step, so an ineligible repository is never left half adopted (gh#2159).
        require(not row.limits, "rules-plan")
        new = not self.path.exists()
        require(
            not self.directory.is_symlink()
            and not self.path.is_symlink()
            and not (self.directory / ".git").exists(),
            "state-directory",
        )
        if self.directory.exists():
            require(
                self.directory.stat().st_uid == os.getuid()
                and not self.directory.stat().st_mode & 0o077,
                "state-permissions",
            )
        if new:
            if row.blocked:
                raise RefusalError(row.blocked[0][0])
            require(row.state != "interrupted", "unknown-move")
            if row.state == "quiet" and row.protected and not self.app:
                self.setup(row)
                return
            require(not self.root.exists(), "missing-plan")
            self.directory.mkdir(mode=0o700, exist_ok=True)
            self.plan = dict(
                repo=row.name,
                id=row.meta["id"],
                url=check_url(row.meta),
                default=row.meta["default_branch"],
                source=row.refs[row.meta["default_branch"]],
                config=row.refs.get("fr-config"),
                config_prs={},
                expected_switch=row.expected_switch,
                inputs=row.inputs,
                action="move" if row.inputs else "setup" if row.quiet else "init",
            )
            self.save()
        else:
            self.plan = json.loads(self.path.read_text())
            require(
                isinstance(self.plan, dict)
                and self.plan["id"] == row.meta["id"]
                and self.plan["repo"] == row.name
                and self.plan["url"] == check_url(row.meta)
                and self.plan["default"] == row.meta["default_branch"]
                and self.plan["action"] in ("move", "init", "setup")
                and (
                    self.plan["action"] != "move"
                    or (
                        isinstance(self.plan["config_prs"], dict)
                        and isinstance(self.plan["inputs"], dict)
                    )
                ),
                "wrong-plan",
            )
        self.chosen = self.plan.get("app", False)
        require(type(self.chosen) is bool, "wrong-plan")
        if row.blocked:
            raise RefusalError(row.blocked[0][0])
        if self.app is not None and self.app != self.chosen:
            self.plan["app"] = self.app
            self.save()
            self.chosen = self.app
        if self.plan["action"] == "move":
            row = self.move(row, new)
        elif self.plan["action"] == "init" and row.state == "repo":
            require(
                not row.inputs and row.refs[self.plan["default"]] == self.plan["source"],
                "source-changed",
            )
            checkout(self.root, row, new or not self.root.exists())
            require(not checkpoint(self.root, row, self.plan), "checkpoint")
            row = self.perform("init", "fr", "settings", "init")
        self.setup(row)


def apply_all(found, selected, apps, trust, judge, terminal, redacted, directory, salt):
    completed = unchanged = changed = chosen = unverified = 0
    for name in selected:
        row = found.get(name, Snapshot(name, "unknown"))
        key = label(name, salt)
        action = Adoption(directory / key, row, judge, terminal, trust.get(name), apps.get(name))
        try:
            action.apply()
        except RefusalError as exc:
            status = str(exc)
            unverified += int(status == "rule-unverified")
        except READ_ERRORS as exc:
            LOG.error("%s: %r", row.name, exc)
            status = "unreadable"
        else:
            completed += 1
            unchanged += int(not action.changed)
            status = "completed"
        changed += int(action.changed)
        chosen += int(action.chosen is True)
        print(key if redacted else name, status)
        LOG.warning("%s %s", row.name, status)
    pending = len(selected) - completed
    print(
        f"summary selected={len(selected)} completed={completed} unchanged={unchanged} "
        f"pending={pending} changed={changed} "
        f"app-yes={chosen} app-no={len(selected) - chosen} rule-unverified={unverified}"
    )
    return int(bool(pending))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments; use --help.\n")


def main():
    parser = Parser(prog="fr-adopt-quiet", description=__doc__, allow_abbrev=False)
    parser.add_argument("orgs", nargs="*")
    parser.add_argument(
        "--redacted", action="store_true", help="Print anonymous results and counts only"
    )
    parser.add_argument("--yes", action="store_true", help="Apply only the explicit selection")
    parser.add_argument("--only", action="append", default=[], metavar="OWNER/REPO,...")
    parser.add_argument(
        "--app",
        action="append",
        default=[],
        metavar="OWNER/REPO",
        help="Separately authorize app setup for this selection",
    )
    parser.add_argument(
        "--no-app",
        action="append",
        default=[],
        metavar="OWNER/REPO",
        help="Withdraw an app choice for this selection; never uninstall an app",
    )
    parser.add_argument(
        "--trust-fr-config",
        action="append",
        default=[],
        metavar="OWNER/REPO=SHA",
        help="Protect only a configuration tip that you already reviewed",
    )
    args = parser.parse_args()
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    terminal = tty and not args.redacted
    if args.only:
        args.only.extend(item for item in args.orgs if "/" in item)
        args.orgs = [item for item in args.orgs if "/" not in item]
    if not args.orgs and tty:
        args.orgs = input("Organizations (space-separated): ").split()
    if not args.orgs or not all(re.fullmatch(OWNER, o) for o in args.orgs):
        parser.error("orgs")
    selected = dict.fromkeys(n.lower() for item in args.only for n in item.split(","))
    apps = dict.fromkeys((name.lower() for name in args.app), True)
    for name in args.no_app:
        if name.lower() in apps:
            parser.error("app")
        apps[name.lower()] = False
    trust = {}
    for pair in args.trust_fr_config:
        repo, _, sha = pair.lower().partition("=")
        if repo in trust or not re.fullmatch("[a-f0-9]{40}", sha):
            parser.error("trust")
        trust[repo] = sha
    if (args.yes and not selected and not terminal) or (
        not args.yes and (selected or apps or trust)
    ):
        parser.error("selection")
    if (
        not all(re.fullmatch(SLUG, n) for n in selected)
        or not (apps.keys() | trust.keys()) <= selected.keys()
    ):
        parser.error("selection")
    if args.yes:
        os.umask(0o077)
    directory = private_directory(args.yes) if args.yes or args.redacted else None
    with private_log(directory if args.yes else None) as log, interpreter(log) as judge:
        found, errors = inventory(dict.fromkeys(o.lower() for o in args.orgs), judge)
        salt = private_salt(directory, args.yes) if directory is not None else None
        for row in found.values():
            print(label(row.name, salt if args.redacted else None), row.describe(args.redacted))
        if args.yes:
            if not selected:
                for name, row in found.items():
                    if row.refs and ask(f"Select {row.name}?"):
                        selected[name] = None
                        if not row.app and ask(f"Also authorize the optional app for {row.name}?"):
                            apps[name] = True
            if not selected:
                parser.error("selection")
            return apply_all(
                found, selected, apps, trust, judge, terminal, args.redacted, directory, salt
            ) or int(bool(errors))
    unreadable = sum(row.state == "unreadable" for row in found.values())
    blocked = sum(bool(row.blocked) for row in found.values())
    quiet = sum(row.state == "quiet" for row in found.values())
    print(
        f"summary listed={len(found) - errors} unreadable={unreadable} quiet={quiet} "
        f"blocked={blocked} selected=0 completed=0 unchanged=0 pending=0 changed=0"
    )
    return int(bool(unreadable or blocked))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RefusalError as exc:
        print(f"summary unreadable=1 reason={exc}")
        sys.exit(1)
    except (*READ_ERRORS, EOFError, KeyboardInterrupt):
        print("summary unreadable=1")
        sys.exit(1)
