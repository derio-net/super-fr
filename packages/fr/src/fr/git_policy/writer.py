"""The remote-write gate (spec 2026-11-30-push-settings-gate R1, R2, Design §A).

Operator-typed commands that push a product branch or open a PR outside any run have no
run journal to record an approval in, so `fr.git_policy.ask.require_approval` cannot
serve them. They build one `RemoteWriteGate` per invocation from the effective settings
and call `approve` immediately before each write:

- a write whose setting (`git.push` for a push or a remote branch's deletion, `git.pr` for
  opening or closing a PR) is `auto` passes;
- the first write that asks asks the operator once, on the terminal, naming every asking
  write the invocation will or may make; a yes covers the rest of the invocation;
- a declined question, or no terminal to ask on, raises `RemoteWriteRefused` (or, under
  `on_no_terminal="skip"`, returns a `Skipped` the caller reports); every later `approve`
  of the invocation raises the same refusal (or returns the same skip) without asking.

A library module: no typer and no `fr.commands` import; each command turns the refusal
into its own exit-2 message.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from fr.settings.model import Settings

WriteKind = Literal["push", "pr", "delete", "close"]
NoTerminal = Literal["refuse", "skip"]

_SETTING: dict[str, str] = {
    "push": "git.push",
    "pr": "git.pr",
    "delete": "git.push",
    "close": "git.pr",
}
"""Each write's setting: deleting a remote branch is a push, closing a PR a PR write."""
_MODE_KEY: dict[str, str] = {"git.push": "push", "git.pr": "pr"}
"""The key of `RemoteWriteGate.modes` that holds a setting's mode."""


class Prompt(Protocol):
    """The shape of `fr.ops.apply.Prompt`: production passes `TtyPrompt()`."""

    def has_terminal(self) -> bool: ...
    def confirm(self, text: str) -> bool: ...


@dataclass(frozen=True)
class RemoteWrite:
    """One write to the product repo's remote: a push of *target*, a PR from it, the deletion
    of the remote branch *target*, or the closing of the PR *target* (`#<number>`)."""

    kind: WriteKind
    target: str

    @property
    def setting(self) -> str:
        return _SETTING[self.kind]

    def describe(self) -> str:
        if self.kind == "push":
            return f"push branch {self.target} to origin"
        if self.kind == "delete":
            return f"delete branch {self.target} on origin"
        if self.kind == "close":
            return f"close PR {self.target}"
        return f"open a PR from {self.target}"


class RemoteWriteRefused(Exception):  # noqa: N818
    """A write that asks was declined, or there was no terminal to ask on (exit 2)."""


@dataclass(frozen=True)
class Skipped:
    """`on_no_terminal="skip"`: the writes were not made; *reason* says why."""

    reason: str


class RemoteWriteGate:
    """One per command invocation; see the module docstring."""

    def __init__(
        self,
        push: str,
        pr: str,
        prompt: Prompt,
        *,
        on_no_terminal: NoTerminal = "refuse",
    ) -> None:
        self._modes = {"push": push, "pr": pr}
        self.prompt = prompt
        self.on_no_terminal = on_no_terminal
        self.approved = False
        self._skipped: Skipped | None = None
        self._refused: RemoteWriteRefused | None = None

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        prompt: Prompt,
        *,
        force_ask: bool = False,
        on_no_terminal: NoTerminal = "refuse",
    ) -> RemoteWriteGate:
        """*force_ask* treats both settings as `ask` (a placement move touching stealth)."""
        if force_ask:
            return cls("ask", "ask", prompt, on_no_terminal=on_no_terminal)
        return cls(settings.git.push, settings.git.pr, prompt, on_no_terminal=on_no_terminal)

    @property
    def modes(self) -> dict[str, str]:
        """`{"push": ..., "pr": ...}` as this gate decides them, for a caller that must
        keep them across a resumed invocation (a placement move, review p1-r1)."""
        return dict(self._modes)

    def mode(self, write: RemoteWrite) -> str:
        """*write*'s mode, looked up by its setting."""
        return self._modes[_MODE_KEY[write.setting]]

    def asks(self, write: RemoteWrite) -> bool:
        return self.mode(write) == "ask"

    def approve(
        self, writes: Iterable[RemoteWrite], *, may: Iterable[RemoteWrite] = ()
    ) -> Skipped | None:
        """Call immediately before *writes*; *may* names the invocation's later writes."""
        now = [w for w in writes if self.asks(w)]
        if not now or self.approved:
            return None
        if self._skipped is not None:
            return self._skipped
        if self._refused is not None:
            # one question per invocation: a no (or no terminal) never becomes a yes
            raise self._refused
        named: list[RemoteWrite] = []
        for write in [*now, *may]:
            if self.asks(write) and write not in named:
                named.append(write)
        settings = ", ".join(dict.fromkeys(f"{w.setting}: {self.mode(w)}" for w in named))
        what = "; ".join(w.describe() for w in named)
        if not self.prompt.has_terminal():
            reason = (
                f"fr asks before it writes to the remote ({settings}) and there is no "
                f"terminal to ask on: {what}; the operator runs the same command at a "
                "terminal to approve it"
            )
            if self.on_no_terminal == "skip":
                self._skipped = Skipped(reason)
                return self._skipped
            self._refused = RemoteWriteRefused(reason)
            raise self._refused
        if not self.prompt.confirm(f"fr asks before it writes to the remote ({settings}): {what}"):
            self._refused = RemoteWriteRefused(f"the operator declined ({settings}): {what}")
            raise self._refused
        self.approved = True
        return None


def gate_for(
    root: Path,
    *,
    force_ask: bool = False,
    on_no_terminal: NoTerminal = "refuse",
    prompt: Prompt | None = None,
) -> RemoteWriteGate:
    """The gate for an invocation in *root*: its effective settings, read once, and the
    operator's terminal unless a *prompt* is given. Raises `SettingsError` as the loader
    does."""
    from fr.ops.apply import TtyPrompt
    from fr.settings import load_settings

    settings = load_settings(root).settings
    return RemoteWriteGate.from_settings(
        settings,
        prompt if prompt is not None else TtyPrompt(),
        force_ask=force_ask,
        on_no_terminal=on_no_terminal,
    )


def refuse_unattended_under_ask(root: Path) -> str | None:
    """Why the unattended triage driver pushes no queue slot and lands nothing in the repo
    checked out at *root* (spec 2026-11-30-push-settings-gate R8, Design §F), None when it may.

    The driver cannot answer a question, so a repo whose effective settings say `ask` for
    `git.push` or `git.pr` gets no slot push and no landing from it. Settings
    fr cannot read may say `ask` too, so they hold the repo as well (fail closed)."""
    from fr.settings import SettingsError, load_settings

    try:
        found = load_settings(root)
    except SettingsError as exc:
        return (
            f"fr cannot read this repo's settings ({exc}), so it cannot tell whether git.push "
            "or git.pr asks: the unattended driver pushes no branch and opens no PR there"
        )
    git = found.settings.git
    asking = [f"{_SETTING[k]}: ask" for k, mode in (("push", git.push), ("pr", git.pr))
              if mode == "ask"]  # fmt: skip
    if not asking:
        return None
    # stealth sets both keys to ask itself and refuses any other value (`STEALTH_GIT`)
    other = "" if found.source == "stealth" else ", or set both settings to auto"
    return (
        f"{', '.join(asking)}: the unattended driver cannot answer, so it pushes no queue slot, "
        f"lands nothing and opens no PR in this repo; land its PRs at a terminal{other}"
    )
