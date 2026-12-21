"""A draft intent survives an uncertain forge write and a refused cursor commit.

The caller holds the placement lock. Like the decision, the intent lives outside
both commits: creating it must not change the ticket or the approved product head.
Only a fresh intent may call create_pr. A retry can only read the forge. Every refusal
names the intent file: once the operator has seen on the forge that no draft was made
(a create the forge refused, or one that never reached it), deleting that file releases it,
and the next `fr pr create` creates afresh.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fr.artifacts.atomic import write_text_atomic
from fr.ghclient import GhClient, UnsupportedForgeOperation, open_pr_identity
from fr.git_policy import ask
from fr.git_policy.push import PushRefusedError, _git
from fr.hostclient import FORGE_ERRORS
from fr.run.ticket_inputs import digest

_DRAFT_ERRORS = FORGE_ERRORS + (UnsupportedForgeOperation, OSError, ValidationError)


def _uncertain(path: Path, branch: str) -> str:
    return (
        f"draft creation uncertain (intent {path}); inspect the forge and retry the identical "
        f"fr pr create to reconcile, not create again; once the forge shows no PR for {branch} "
        f"was made, delete {path} to release the intent"
    )


class _Receipt(BaseModel):
    model_config = ConfigDict(strict=True)
    number: int = Field(gt=0)
    url: str = Field(min_length=1)


class _Intent(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    binding: str
    receipt: _Receipt | None

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(path, self.model_dump_json(), mode=0o600)


def open_draft(
    root: Path,
    git_dir: Path,
    client: GhClient,
    *,
    repo: str,
    run: str,
    ticket: str,
    revision: str,
    branch: str,
    head: str,
    target: str,
    title: str,
    body: str,
    approval: bool,
) -> tuple[dict[str, Any], Path]:
    """Return the proven draft and the intent to retire after recording it."""
    origin = _git(root, "remote", "get-url", "origin").strip()
    binding = digest(
        (run, ticket, revision, origin, repo, branch, head, target, title, body, approval)
    )
    path = git_dir / "fr" / "drafts" / f"{digest(branch)}.json"
    uncertain = _uncertain(path, branch)
    try:
        try:
            intent = _Intent.model_validate_json(path.read_bytes())
        except FileNotFoundError:
            intent = None
        except (OSError, ValidationError) as error:
            raise PushRefusedError(
                f"the draft intent {path} cannot be read ({error}); inspect the forge for a PR "
                f"from {branch}, then delete {path} and retry"
            ) from error
        if intent is None:
            if approval:
                ask.require_approval(
                    root,
                    kind="pr",
                    branch=branch,
                    head=head,
                    git_dir=git_dir,
                    journal=ask.ApprovalJournal("run", run),
                    still_current=True,
                    binding=binding,
                    targets=(target,),
                )
            try:
                if client.open_pr_in_repo(repo, branch):
                    raise PushRefusedError(
                        "an open PR already exists for this branch; inspect it before retrying"
                    )
                _Intent(binding=binding, receipt=None).save(path)
            except _DRAFT_ERRORS as error:
                raise PushRefusedError(f"cannot prepare draft creation: {error}") from error
            made = client.create_pr(
                repo, head=branch, base=target, title=title, body=body, draft=True
            )
            receipt = _Receipt.model_validate(made)
        else:
            if intent.binding != binding:
                raise PushRefusedError(f"pending draft ticket or payload differs; {uncertain}")
            if approval and not ask.decided(git_dir, run, "pr", branch, binding):
                raise PushRefusedError(f"no verified decision for the draft; {uncertain}")
            found = open_pr_identity(client, repo, branch)
            if not found:
                raise PushRefusedError(f"no matching open draft; {uncertain}")
            receipt = _Receipt.model_validate(found)
            # GitLab represents draft status with a prefix on the MR title.
            if (
                (intent.receipt and intent.receipt != receipt)
                or found.get("state") != "OPEN"
                or found.get("draft") is not True
                or found.get("head_ref") != branch
                or found.get("head_oid") != head
                or found.get("base_ref") != target
                or found.get("body") != body
                or not (
                    found.get("title") == title
                    or (
                        "/-/merge_requests/" in receipt.url
                        and found.get("title") == f"Draft: {title}"
                    )
                )
            ):
                raise PushRefusedError(f"open PR differs from the intended draft; {uncertain}")
        if not intent or not intent.receipt:
            _Intent(binding=binding, receipt=receipt).save(path)
        if approval:
            ask.consume(git_dir, "pr", branch)
        return receipt.model_dump(), path
    except _DRAFT_ERRORS as error:
        raise PushRefusedError(f"{uncertain}: {error}") from error
