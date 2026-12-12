"""Whether a YAML file changed only in which commit of an action it runs (gh#1974).

A page says what a workflow does, not which release of an action does it, so moving a pin
makes no page stale. Only that: the same action, pinned by a full commit SHA before and
after, whose comment differs at most in a version. Two neighbours do count as changes. A tag
that becomes a SHA (or back) changes how the workflow is pinned. And a called workflow
(`uses: <repo>/<path>.yml@<SHA>`) is what the caller does, not a tool it uses.
"""

from __future__ import annotations

import re

_PIN = re.compile(
    r"""(?P<head>\s*(?:-[ ]+)?uses:[ ]+(?P<quote>["']?)(?P<target>[\w.-]+/[\w./-]+)@)"""
    r"""[0-9a-f]{40}(?P=quote)(?:[ \t]+\#(?P<note>.*))?\s*"""
)
_VERSION = re.compile(r"(?<!\w)v?\d+(?:\.\d+)*(?:-[\w.]+)?(?!\w)")
_CALLED_WORKFLOW = (".yml", ".yaml")  # an action's target is a directory


def pins_only(before: str, after: str) -> bool:
    """Every line that differs is a `uses:` of the same action at another commit, and one does."""
    old, new = before.split("\n"), after.split("\n")
    if len(old) != len(new):
        return False
    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    return bool(changed) and all(_same_action(a, b) for a, b in changed)


def _same_action(before: str, after: str) -> bool:
    a, b = _PIN.fullmatch(before), _PIN.fullmatch(after)
    if a is None or b is None or a["target"].endswith(_CALLED_WORKFLOW):
        return False
    return a["head"] == b["head"] and _unversioned(a["note"]) == _unversioned(b["note"])


def _unversioned(note: str | None) -> str:
    """A pin's comment with each version masked; empty for none and for a bare version."""
    masked = _VERSION.sub("<version>", note or "").strip()
    return "" if masked == "<version>" else masked
