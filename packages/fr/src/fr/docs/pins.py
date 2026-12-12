"""Whether a YAML file changed only in which commit of an action it runs (gh#1974).

A page says what a workflow does, not which release of an action does it, so moving a pin
makes no page stale. Only that: the same action, pinned by a full commit SHA before and
after, with at most a version in the trailing comment. A tag that becomes a SHA (or a SHA
that becomes a tag) changes how the workflow is pinned, which a page can describe.
"""

from __future__ import annotations

import re

_PIN = re.compile(
    r"(?P<head>\s*(?:- +)?uses: +[\w.-]+/[\w./-]+@)[0-9a-f]{40}(?:[ \t]+#[ \t]*v?\d+(?:\.\d+)*)?\s*"
)


def pins_only(before: str, after: str) -> bool:
    """Every line that differs is a `uses:` of the same action at another commit, and one does."""
    old, new = before.split("\n"), after.split("\n")
    if len(old) != len(new):
        return False
    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    return bool(changed) and all(_same_action(a, b) for a, b in changed)


def _same_action(before: str, after: str) -> bool:
    a, b = _PIN.fullmatch(before), _PIN.fullmatch(after)
    return a is not None and b is not None and a["head"] == b["head"]
