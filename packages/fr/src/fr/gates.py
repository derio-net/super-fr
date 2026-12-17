"""The gate vocabulary — spec 2026-10-14 exit-gates R2.

A run's exit names who must act on it. Gates are a closed set; only the
post-merge gates (`tester`, `ops-post`) hold a merge's close-out. `ops-pre` holds the
merge itself (spec 2026-12-09-gates-and-queue R29a, `PRE_MERGE_HOLD_GATES`): it comes
from the plan's pre-merge ops alone, takes no environment and is never a gate instance.
The other four are recorded but never hold anything. A workflow step's `gate: operator`
is a different thing (a step gate) and is not in this vocabulary.

The one devops gate of before became these two (R29b): `read_old_gate` is the one reader
of its old name, for every carrier, and nothing writes it.

A post-merge gate exists as one or more gate instances (spec 2026-11-29-tester-gate-walker
R1-R3): the unscoped `<gate>` and `<gate>@<env>` for each environment a spec's
`## Verification` declares. This module owns the instance grammar (`GateInstance.parse`
and `str`; `gate_of` and `env_of` for an instance already read), the environment grammar
(`ENV_RE`, `parse_envs`) and the one instance order (`instance_order`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal, cast, get_args

Gate = Literal["developer", "reviewer", "tester", "ops-pre", "ops-post", "owner", "security"]

GATES: frozenset[str] = frozenset(get_args(Gate))
PostMergeGate = Literal["tester", "ops-post"]

POST_MERGE_GATES: frozenset[str] = frozenset(get_args(PostMergeGate))
"""Gates that hold a merge's close-out; their labels and pass rules (`fr gate pass`)."""
TAG_ALTERNATION = "|".join(get_args(PostMergeGate))
"""The regex alternation of the post-merge gate names: a step tag's `[<gate>]`."""
PRE_MERGE_HOLD_GATES: frozenset[str] = frozenset({"ops-pre"})
"""Gates that hold the merge: the triage merge path refuses a PR carrying `gate:<g>`
without `gate:<g>-passed` (fr-ops R14, gates-and-queue R29a). A forge-UI merge is not
blocked. Such a gate takes no environment."""
PRE_MERGE_GATE = "ops-pre"
POST_MERGE_OPS_GATE = "ops-post"
PRE_MERGE_NOT_WRITTEN = (
    f"{PRE_MERGE_GATE}, which no spec or config declares: it comes from the plan's ops alone, "
    "from an op of `phase: pre-merge`"
)
"""Why `ops-pre` is refused where a gate is written by hand (spec 2026-12-09-gates-and-queue
R29b): a spec's `gate:` line and a triage `exit:` remap."""

OLD_GATE_NAMES: Mapping[str, str] = {"devops": POST_MERGE_OPS_GATE}
"""The old gate names and the gate each reads as (R29b). Nothing writes a key of it."""
READ_TAG_ALTERNATION = "|".join((*get_args(PostMergeGate), *OLD_GATE_NAMES))
"""The post-merge gate names and the old ones, as a regex alternation: what a reader of a
step tag accepts, each then read through `read_old_gate` (R29b)."""


def read_old_gate(text: str) -> str:
    """The one reader of an old gate name (R29b): *text* is a gate or a gate instance
    (`devops`, `devops@prod`) and comes back under its new name (`ops-post`,
    `ops-post@prod`); any other text comes back unchanged. Which old label on a PR also
    means `ops-pre` is `fr.labels`' to say: it needs the plan."""
    gate, sep, env = text.partition("@")
    new = OLD_GATE_NAMES.get(gate)
    return text if new is None else f"{new}{sep}{env}"


ENV_MAX = 29
ENV_READ_MAX = 31
ENV_RE = re.compile(rf"[a-z][a-z0-9-]{{0,{ENV_READ_MAX - 1}}}")
ENV_LIMIT = (
    f"at most {ENV_MAX} characters, so that `gate:ops-post@<env>-passed` fits the forge's "
    "label limit of 50"
)
"""An environment name is written with at most 29 characters, so `gate:ops-post@<env>-passed`
fits GitHub's 50-character label limit (R1; gates-and-queue R29a), for every gate: fr refuses
a longer one where it is written (`env_fits`; the plan's self-review, `fr gate pass`). It
READS up to 31 (`ENV_RE`, `is_env`), the limit fr wrote before R29a, so a merged spec or
ops.yaml and an old `gate:devops@<env>` label still read (p1-r5). A name ending in
`-passed` is refused too (`is_env`): `gate:tester@x-passed` would read as `tester@x`'s
passed label."""


def env_fits(name: str) -> bool:
    """Whether environment *name* may be written (R29a): at most `ENV_MAX` characters."""
    return len(name) <= ENV_MAX


def is_env(name: str) -> bool:
    """Whether `name` is an environment name (R1): `ENV_RE`, and not ending in `-passed`."""
    return ENV_RE.fullmatch(name) is not None and not name.endswith("-passed")


@dataclass(frozen=True)
class GateInstance:
    """A post-merge gate, unscoped (`env` None) or scoped to one environment (R2)."""

    gate: PostMergeGate
    env: str | None = None

    @classmethod
    def parse(cls, text: str) -> GateInstance:
        """`tester` or `ops-post@prod`; ValueError naming `text` for anything else."""
        gate, sep, env = text.partition("@")
        if gate not in POST_MERGE_GATES or (sep and not is_env(env)):
            raise ValueError(
                f"{text!r} is not a gate instance: expected `<gate>` or `<gate>@<env>` with a "
                f"gate of {sorted(POST_MERGE_GATES)} and an env matching `{ENV_RE.pattern}` "
                f"({ENV_LIMIT}), not ending in `-passed`"
            )
        return cls(cast(PostMergeGate, gate), env if sep else None)

    def __str__(self) -> str:
        return self.gate if self.env is None else f"{self.gate}@{self.env}"


def gate_of(instance: str) -> str:
    """The gate an instance's text names (`ops-post@prod` -> `ops-post`, `tester` -> `tester`),
    by the instance grammar's separator; never raises, so a caller holding an instance it
    read before (a walk, a state file) needs no second parse."""
    return instance.partition("@")[0]


def env_of(instance: str | None) -> str | None:
    """The environment an instance's text names (`ops-post@prod` -> `prod`), or None for an
    unscoped instance or no instance at all."""
    if instance is None:
        return None
    _, sep, env = instance.partition("@")
    return env if sep else None


def is_instance(text: str) -> bool:
    """Whether *text* parses as a post-merge gate instance (`tester`, `ops-post@prod`)."""
    try:
        GateInstance.parse(text)
    except ValueError:
        return False
    return True


def parse_envs(value: str) -> tuple[str, ...]:
    """The comma-separated environment names of an `environments:` line, in order;
    ValueError for an empty list, a malformed name or a repeated one (R1)."""
    names = [part.strip() for part in value.split(",")]
    seen: list[str] = []
    for name in names:
        if not is_env(name):
            raise ValueError(
                f"{name!r} is not an environment name (`{ENV_RE.pattern}`, {ENV_LIMIT}; not "
                "ending in `-passed`)"
            )
        if name in seen:
            raise ValueError(f"environment {name!r} is named more than once")
        seen.append(name)
    return tuple(seen)


def instance_order(envs: tuple[str, ...]) -> tuple[GateInstance, ...]:
    """The one instance order (R3): unscoped ops-post, unscoped tester, then per declared
    environment in order its ops-post and then its tester instance."""
    out = [GateInstance("ops-post"), GateInstance("tester")]
    for env in envs:
        out += [GateInstance("ops-post", env), GateInstance("tester", env)]
    return tuple(out)


def ordered_instances(gates: Iterable[str], envs: tuple[str, ...]) -> tuple[str, ...]:
    """The post-merge gate instances among *gates*, in R3's order for *envs*; any other
    name (a pre-merge gate, `none`) is dropped. An instance whose environment *envs* does
    not declare (a spec read without its section) follows the ordered ones, sorted."""
    names: set[str] = set()
    for g in gates:
        try:
            names.add(str(GateInstance.parse(g)))
        except ValueError:
            continue
    order = [str(i) for i in instance_order(envs)]
    return (*(i for i in order if i in names), *sorted(names - set(order)))


FinalEnvs = Mapping[str, bool] | None
"""A repo's environments, each with whether its gate instances hold a final (spec
2026-12-09-gates-and-queue R36b: `environments:` in `.fr/settings.yaml`); None while the repo
lists none."""


def holds_final(instance: str, envs: FinalEnvs) -> bool:
    """R36b's one rule: whether a held post-merge gate *instance* holds a final release. The
    unscoped instances (`tester`, `ops-post`) always do; one at an environment does when the
    repo lists that environment with `holds_final: true`, and every one does while the repo
    lists none. An environment the list does not name holds it (fail closed: a spec may name
    only listed ones, so such an instance was written before the list)."""
    env = env_of(instance)
    if env is None or envs is None:
        return True
    return envs.get(env, True)
