#!/usr/bin/env python3
"""The release guard (spec 2026-11-29-release-app-hardening-2 R7-R9).

`release.yml`'s `guard` job runs this before `prepare`, so a run that would reach the
`release` environment's key does so only when the environment exists and is protected as
`scripts/setup-release-app.sh` (step `env`) makes it. A job that names an environment
GitHub has not created creates it, with no protection, on first use; the guard is what
turns that into a refusal.

It exits 0 only for ref `refs/heads/main` and an environment with custom branch policies
(`protected_branches` false), admins unable to bypass, and exactly one policy,
`{name: main, type: branch}`. Otherwise it prints one `refusing:` line naming the cause
and the fix, and exits 1. The ref is judged first and reads nothing. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from typing import Any

ENV_NAME = "release"
FIX = "run scripts/setup-release-app.sh (step env) to create and protect it"

Reader = Callable[[str], "tuple[int, Any]"]


def gh_read(path: str) -> tuple[int, Any]:
    """GET *path* through `gh api --include`: (HTTP status, JSON body)."""
    proc = subprocess.run(
        ["gh", "api", "--include", path],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    head, sep, body = proc.stdout.replace("\r\n", "\n").partition("\n\n")
    first = head.split("\n", 1)[0].split()
    if len(first) < 2 or not first[1].isdigit():
        raise RuntimeError(f"no HTTP status from gh api {path}: {proc.stderr.strip()[:200]}")
    status = int(first[1])
    return status, (json.loads(body) if sep and body.strip() else None)


def _read(read: Reader, path: str) -> tuple[int, Any] | str:
    try:
        return read(path)
    except Exception as exc:  # noqa: BLE001 - any failure to read is a refusal
        return f"could not read {path}: {exc}"


def decide(ref: str, repo: str, read: Reader) -> str | None:
    """None to allow, else the one refusal line (without its `refusing:` prefix)."""
    if ref != "refs/heads/main":
        return (
            f"ref {ref} is not refs/heads/main; the {ENV_NAME} environment admits main "
            "alone, so a run on any other ref gets no key"
        )
    env_path = f"repos/{repo}/environments/{ENV_NAME}"
    got = _read(read, env_path)
    if isinstance(got, str):
        return got
    status, env = got
    if status == 404:
        return (
            f"the {ENV_NAME} environment does not exist; a job naming a missing environment "
            f"would create it unprotected: {FIX}"
        )
    if status != 200 or not isinstance(env, dict):
        return f"could not read {env_path}: HTTP {status}"
    policy = env.get("deployment_branch_policy")
    if not isinstance(policy, dict) or policy.get("custom_branch_policies") is not True:
        return f"the {ENV_NAME} environment does not limit deployment to custom branches: {FIX}"
    if policy.get("protected_branches") is not False:
        return f"the {ENV_NAME} environment deploys from protected branches, not main alone: {FIX}"
    if env.get("can_admins_bypass") is not False:
        return f"admins can bypass the {ENV_NAME} environment's protection: {FIX}"
    pol_path = f"{env_path}/deployment-branch-policies"
    got = _read(read, pol_path)
    if isinstance(got, str):
        return got
    status, body = got
    if status != 200 or not isinstance(body, dict):
        return f"could not read {pol_path}: HTTP {status}"
    policies = [(p.get("name"), p.get("type")) for p in body.get("branch_policies") or []]
    if policies != [("main", "branch")]:
        return (
            f"the {ENV_NAME} environment's branch policies are {policies!r}, "
            f"not exactly main: {FIX}"
        )
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args(argv)
    verdict = decide(args.ref, args.repo, gh_read)
    if verdict is None:
        print(f"release guard: {ENV_NAME} environment and ref {args.ref} ok")
        return 0
    print(f"refusing: {verdict}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
