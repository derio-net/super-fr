"""Run the actual script with only the external effects intercepted. No forge or clone."""

import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

HOME = Path.home()
SOURCE = HOME / "forge.json"
PROFILE = ".devcontainer/dev/devcontainer.json"
SWITCH = ".fr/settings.yaml"
WORKFLOW = ".github/workflows/fr-config-change.yml"
REMOVE = "chore/fr-placement-move-to-quiet"
CONFIG = "fr-config-change/settings-0"
RULES = [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {
        "type": "pull_request",
        "parameters": {"required_approving_review_count": 1, "dismiss_stale_reviews_on_push": True},
    },
]


FREE_PLAN = "Upgrade to GitHub Pro or make this repository public to enable this feature."
# GitHub's failed answers as `gh api` reports them: its stderr line and the body on stdout.
FAILS = {
    "plan": (FREE_PLAN, "403"),
    "plan-variant": ("Upgrade to GitHub Pro or make this repository public", "403"),
    "forbidden": ("Resource not accessible by integration", "403"),
    "sso": ("Resource protected by organization SAML enforcement.", "403"),
    "rate": ("API rate limit exceeded for user ID 1.", "403"),
    "secondary": ("You have exceeded a secondary limit.", "429"),
    "unrelated": ("No common ancestor between main and feature/private.", "404"),
    "notfound": ("Not Found", "404"),
    "empty": ("Git Repository is empty.", "409"),
}


class GhFailError(Exception):
    def __init__(self, kind):
        message, status = FAILS[kind]
        self.stdout = json.dumps({"message": message, "status": status})
        self.stderr = f"gh: {message} (HTTP {status}) {HOME}/private-branch"


def oid(text):
    return hashlib.sha256(text.encode()).hexdigest()[:40]


def meta(name, row):
    host = "github.com" if row.get("dotcom") else "example.invalid"
    return dict(
        full_name=name,
        archived=row.get("archived", False),
        default_branch="main",
        html_url=f"https://{host}/{name}",
        clone_url=f"https://{host}/{name}.git",
        id=int(oid(name)[:8], 16),
        private=not row.get("public", False),
        visibility="public" if row.get("public") else "private",
        size=row.get("size", 1),
    )


def files(row):
    main = row.get("main", {PROFILE: "{}"}).copy()
    if row.get("app"):
        main[WORKFLOW] = "workflow"
    trees = {"main": main, **row.get("branches", {})}
    if row.get("quiet"):
        trees["fr-config"] = {SWITCH: row.get("switch", "placement: quiet\n")}
        if row.get("carried"):
            trees["fr-config"][".fr/ci.yaml"] = "tests: ci"
        trees.setdefault("fr", {"README.md": "memory"})
    return trees


def heads(row):
    return {b: oid(b + json.dumps(tree, sort_keys=True)) for b, tree in files(row).items()}


def pages(rows):
    return [rows[:1], rows[1:]] if len(rows) > 1 else [rows]


def api(world, path):
    path, _, query = path.partition("?")
    if path.startswith("orgs/"):
        org = path.split("/")[1]
        if org == "example-broken":
            raise OSError("private-org-error")
        return pages([meta(n, r) for n, r in world.items() if n.startswith(org + "/")])
    _, owner, leaf, *rest = path.split("/")
    name = owner + "/" + leaf
    row = world[name]
    path = "/".join(rest)
    if row.get("unreadable"):
        raise OSError("private-read-error")
    key = path
    if path.startswith("compare/"):
        if path.removeprefix("compare/") in row.get("compares", {}):
            return row["compares"][path.removeprefix("compare/")]
        key = "compare:" + next(b for b, sha in heads(row).items() if path.endswith(sha))
    elif path.startswith("git/trees/"):
        found = [b for b, sha in heads(row).items() if path.endswith(sha)]
        key = "tree:" + found[0] if found else path
    if key in row.get("fail", {}):
        raise GhFailError(row["fail"][key])
    if not path:
        return meta(name, row)
    if path == "branches":
        if row.get("empty"):
            return [[]]
        return pages(
            [dict(name=b, protected=False, commit={"sha": sha}) for b, sha in heads(row).items()]
        )
    if path == "commits":
        return [{"sha": heads(row)["main"]}]
    if path == "branches/main":
        protected = row.get("main_protected", False)
        return {"name": "main", "protected": protected, "protection": {"enabled": protected}}
    if path.startswith("git/commits/"):
        return {"sha": path.split("/")[-1], "parents": [{"sha": row["parent"]}]}
    if path.startswith("git/trees/"):
        sha = path.split("/")[-1]
        if sha == row.get("parent"):
            found = row["before_removal"]
        elif sha == row.get("merge_tip"):
            found = row["removed"]
        else:
            b = next(b for b, head in heads(row).items() if head == sha)
            found = files(row)[b]
        tree = [
            dict(path=p, sha=oid(text), mode="100644", type="blob") for p, text in found.items()
        ]
        return dict(truncated=row.get("truncated", False), tree=tree)
    if path.startswith("git/blobs/"):
        sha = path.split("/")[-1]
        text = next(t for tree in files(row).values() for t in tree.values() if oid(t) == sha)
        return dict(
            sha=sha,
            size=len(text.encode()),
            encoding="base64",
            content=base64.b64encode(text.encode()).decode(),
        )
    if path.startswith("compare/"):
        b = next(b for b, sha in heads(row).items() if path.endswith(sha))
        # A branch listed under "idle" is one the default branch already holds.
        status = "behind" if b in row.get("idle", ()) else "ahead"
        if b == "main" and "ancestry" in row:
            status = row["ancestry"]
        if b == "fr":
            status = row["memory_status"]
        return {
            "status": status,
            "files": [{"filename": p, "status": "added"} for p in files(row)[b]],
        }
    if path == "pulls":
        return pages(
            [
                dict(
                    head=dict(ref=b, sha=head, repo={"full_name": name}),
                    base=dict(ref=base),
                    merged_at=merged,
                    state="closed" if merged else "open",
                    merge_commit_sha=row.get("merge_tip", heads(row)[base]) if merged else None,
                )
                for b, base, head, merged in row.get("pulls", [])
                if not merged or "state=all" in query or "state=closed" in query
            ]
        )
    if path == "rules/branches/main":
        return pages(RULES if row.get("reviews") else [])
    if path == "rules/branches/fr-config":
        return pages(row.get("rules", RULES))
    if path == "branches/main/protection":
        count = row.get("classic_reviews", 0)
        return {"required_pull_request_reviews": {"required_approving_review_count": count}}
    if path == "actions/variables":
        variables = [{"name": "FR_CONFIG_APP_ID", "value": "123"}] if row.get("app") else []
        return [{"total_count": len(variables), "variables": variables}]
    raise AssertionError(path)


def command(world, cmd, cwd):
    def effect(step):
        with (HOME / "effects").open("a") as log:
            print(name, step, file=log)

    def save():
        SOURCE.write_text(json.dumps(world))

    if cmd[1:4] == ["-I", "-B", "-c"]:
        name = (cwd / ".git/repo").read_text()
        row = world[name]
        assert row["memory_status"] == "ahead"
        row.pop("local_fr")
        effect("ff-fr")
        save()
        return ""
    if cmd[:3] == ["git", "ls-remote", "--get-url"]:
        return cmd[-1]
    if cmd[:2] == ["git", "clone"]:
        root = Path(cmd[-1])
        assert root.name.startswith("adopt-id-")
        name = next(n for n, r in world.items() if meta(n, r)["clone_url"] == cmd[-2])
        effect("clone")
        (root / ".git").mkdir(parents=True)
        (root / ".git/repo").write_text(name)
        return ""
    if cmd[0] == "bash":
        name = cmd[2]
        row = world[name]
        if "--check" in cmd:
            # A rule or app the forge shows but whose full check still fails (an unseen
            # bypass actor, a missing environment).
            if ("rules" if "--rules-only" in cmd else "app") in row.get("check_fails", ()):
                return None
            return (
                ""
                if row.get("rules", RULES) and ("--rules-only" in cmd or row.get("app"))
                else None
            )
        if "--rules-only" in cmd:
            if cmd[3:] == ["--rules-only"]:
                assert sys.stdin.isatty() and input("Review the configuration tip? ") == "yes"
            else:
                assert cmd[3:] == [
                    "--rules-only",
                    "--yes",
                    "--trust-fr-config",
                    heads(row)["fr-config"],
                ]
            effect("rules")
            if row.get("refuse_rules"):
                return None
            row["rules"] = RULES
        else:
            assert "--accept-single-approver" not in cmd
            effect("app")
            row["app"] = True
        save()
        return ""
    dot = cwd / ".git"
    name = (dot / "repo").read_text()
    row = world[name]
    branch = dot / "branch"
    current = branch.read_text() if branch.exists() else "main"
    checkpoint = dot / "fr-placement-move.json"
    if cmd[0] == "git":
        args = cmd[1:]
        if args == ["rev-parse", "--show-toplevel"]:
            return str(cwd)
        if args[0] == "remote":
            if row.get("wrong") and "--push" in args:
                return "https://example.invalid/example-two/other.git"
            return meta(name, row)["clone_url"]
        if args[0] == "status":
            return " M private-file" if row.get("dirty") else ""
        if args[0] == "symbolic-ref":
            return "origin/main" if args[-1] == "refs/remotes/origin/HEAD" else current
        if args[0] == "fetch":
            return ""
        if args[0] == "switch":
            branch.write_text(args[-1])
            return ""
        if args[0] == "for-each-ref":
            return heads(row).get(REMOVE, "")
        if args[0] == "rev-list":
            return heads(row)[REMOVE] + " " + row.get("parent", heads(row)["main"])
        if args[0] == "rev-parse":
            ref = args[-1].removeprefix("refs/remotes/origin/").removeprefix("refs/heads/")
            if ref == "HEAD":
                return (
                    row.get("local_main", heads(row)[current])
                    if current == "main"
                    else heads(row)[current]
                )
            if args[-1] == "refs/heads/fr" and row.get("before_checkout"):
                return None
            if args[-1] == "refs/heads/fr" and "local_fr" in row:
                return row["local_fr"]
            return heads(row).get(ref)
        if args[0] == "cat-file":
            return None if row.get("missing_copy") else ""
        if args[0] == "diff":
            if "--quiet" in args:
                return ""
            if row.get("extra"):
                return "D\0README\0"
            return "".join(f"D\0{p}\0" for p in row["main"] if p not in row["branches"][REMOVE])
        if args[0] == "merge-base":
            return None if row.get("diverged") else ""
        if args[0] == "merge":
            assert "--ff-only" in args and args[-1] == heads(row)["main"]
            assert not row.get("diverged")
            row.pop("local_main")
            save()
            effect("ff-main")
            return ""
    if cmd == ["fr", "settings", "init"]:
        effect("init")
        if row.get("refuse"):
            return None
        row.update(quiet=True, rules=[])
        save()
        if row.get("interrupt") == "timeout":
            raise subprocess.TimeoutExpired(cmd, 600, stderr=b"private-operation-timeout")
        if row.get("interrupt") == "os":
            raise OSError("private-operation-os")
        return ""
    if cmd == ["fr", "placement", "move", "--to", "quiet"]:
        effect("resume" if checkpoint.exists() else "move")
        phase = row.pop("pause", "")
        row.setdefault("branches", {}).setdefault("fr", {"README.md": "memory"})
        previous = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
        copy = previous.get("copy", heads(row)["fr"])
        done = ["copy", "verify"]
        state = {
            "from": "repo",
            "to": "quiet",
            "run": None,
            "tracking": None,
            "layout": "clean",
            "git": {"push": "auto", "pr": "auto"},
            "done": done,
            "source_sha": previous.get("source_sha", heads(row)["main"]),
            "copy": copy,
            "published": copy,
        }
        if phase == "copy" and row.get("before_checkout"):
            del state["published"]
        else:
            row.pop("before_checkout", None)
        if phase == "config":
            row["pulls"] = [[CONFIG, "fr-config", oid("config"), None]]
        if phase not in ("copy", "config"):
            row.update(quiet=True, carried=True)
            done.append("switch")
            state["config_carried"] = [p for p in row["main"] if p.startswith(".fr/")]
            if phase != "switch":
                row["branches"][REMOVE] = {
                    p: v for p, v in row["main"].items() if not p.startswith(".fr/")
                }
                row["parent"] = heads(row)["main"]
                row["before_removal"] = row["main"].copy()
                row["removed"] = row["branches"][REMOVE].copy()
        checkpoint.write_text(json.dumps(state))
        save()
        if phase in ("copy", "switch", "push"):
            return None
        if phase == "config":
            return "paused: configuration"
        checkpoint.unlink()
        return ""
    if cmd[:6] == ["fr", "placement", "move", "--to", "quiet", "--open-removal-pr"]:
        assert cmd[6:] == [name + "@" + heads(row)[REMOVE]]
        assert current == "main"
        row["draft_for"] = name
        effect("pr")
        if row.pop("before_pr", False):
            save()
            return None
        row.setdefault("pulls", []).append([REMOVE, "main", heads(row)[REMOVE], None])
        save()
        return None if row.get("lost_pr") else ""
    raise AssertionError(cmd)


def run(cmd, **kwargs):
    cmd = list(map(str, cmd))
    world = json.loads(SOURCE.read_text())
    if cmd[:2] == ["gh", "api"]:
        assert set(cmd[2:-1]) <= {"--paginate", "--slurp"}, cmd
        try:
            out = json.dumps(api(world, cmd[-1]))
        except OSError as exc:
            return subprocess.CompletedProcess(cmd, 1, "", f"{exc} {HOME}/private-branch")
        except GhFailError as exc:
            # `--slurp` writes every page, the error page too, inside one JSON array.
            body = f"[{exc.stdout}]" if "--slurp" in cmd else exc.stdout
            return subprocess.CompletedProcess(cmd, 1, body, exc.stderr)
        return subprocess.CompletedProcess(cmd, 0, out, "")
    if cmd[0] == "bash" and cmd[3:] == ["--check"] and world[cmd[2]].get("app_unreadable"):
        return subprocess.CompletedProcess(cmd, 1, "", "could not check: a read failed")
    if "--open-removal-pr" in cmd and world[cmd[-1].split("@")[0]].get("ask_pr"):
        if kwargs.get("start_new_session") or not sys.stdin.isatty():
            return subprocess.CompletedProcess(cmd, 2, "", "removal-pr-approval: terminal required")
    output = command(world, cmd, Path(kwargs.get("cwd") or HOME))
    return subprocess.CompletedProcess(
        cmd, int(output is None), output or "", "private-operation-error"
    )


if __name__ == "__main__":
    sys.argv.pop(0)
    tty = (HOME / "tty").exists()
    with (
        patch.object(subprocess, "run", run),
        patch.object(sys.stdin, "isatty", return_value=tty),
        patch.object(sys.stdout, "isatty", return_value=tty),
    ):
        run_path(sys.argv[0], run_name="__main__")
