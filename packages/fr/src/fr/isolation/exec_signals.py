"""Ending `fr isolation exec` ends its command in the container too (gh#1942).

`docker exec` starts the command under the docker daemon, so a signal that ends the host side
never reaches it: a stopped test suite ran on in the container, unseen. Each exec therefore
marks its command with an id, and a signal is passed on to the command that carries it. A
SIGKILL cannot be passed on: nothing on the host is left to do it.
"""

from __future__ import annotations

import signal
import sys
from collections.abc import Callable
from types import FrameType

EXEC_ID = "FR_EXEC_ID"
"""The environment variable that marks the command of one exec."""

_SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)

# The command `docker exec` started has no parent in the container (PPid 0) and leads its own
# process group. What it started inherits the id, so the parent tells the two apart. Written
# for BusyBox as well: its grep has no `-z`, and its `kill` reports `--` as an error.
_SIGNAL_GROUP = f"""
for env in /proc/[0-9]*/environ; do
  proc=${{env%/environ}}
  grep -qs '^PPid:[[:space:]]*0$' "$proc/status" || continue
  {{ tr '\\0' '\\n' < "$env"; }} 2>/dev/null | grep -qx "{EXEC_ID}=$1" || continue
  kill "-$2" "-${{proc#/proc/}}" && sent=1
done
[ -n "$sent" ]
"""


class _EndedError(Exception):
    """A signal arrived that the command could not be given."""


def signal_argv(exec_id: str, name: str) -> list[str]:
    """Sends signal `name` to the command marked `exec_id`; exits non-zero when none runs.

    Run it in the container as the command's own user: no other user, root included, may read
    the mark there."""
    return ["sh", "-c", _SIGNAL_GROUP, "sh", exec_id, name]


def run_passing_signals(run: Callable[[], int], send: Callable[[str], bool]) -> int:
    """`run()`'s status, or 128 + N once signal N came.

    The signal goes to the command through `send(name)`, and `run` goes on until the command
    has ended, so its last output still arrives. A signal to the whole process group of the
    host side ends `run` itself too: the command still gets it, but its last output is lost.
    When no command got the signal, or on a second one, `run` is given up, and stderr says so
    if the command may run on."""
    ended = 0

    def on_signal(signum: int, _frame: FrameType | None) -> None:
        nonlocal ended
        first, ended = not ended, signum
        if not (first and send(_name(signum))):
            raise _EndedError

    previous = {s: h for s in _SIGNALS if (h := signal.getsignal(s)) is not signal.SIG_IGN}
    try:
        for signum in previous:
            signal.signal(signum, on_signal)
        status = run()
    except _EndedError:
        for signum in previous:
            signal.signal(signum, signal.SIG_IGN)
        # It may have started since, or the first try was cut short.
        if not send(_name(ended)):
            print(
                "isolation: could not confirm that the command ended in the container; "
                "it may still be running there",
                file=sys.stderr,
            )
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
    return 128 + ended if ended else status


def _name(signum: int) -> str:
    return signal.Signals(signum).name.removeprefix("SIG")
