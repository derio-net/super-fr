---
fr_schema: 4
---
# Stations, host bindings and `fr hosts check` (S4-A)

Every step of the shipped workflows names a station (`product-owner`, `architect`,
`developer`, `reviewer`, `engine`), but nothing says what a station needs or who staffs it on
a given machine. This feature adds the two declarations and the check between them: the repo
says which stations it has and which access each needs, a file on the host says which runner,
harness and model staffs them, and `fr hosts check` names every binding and every fallback that
cannot work before anything starts.

It is part A of #1656 (S4), whose operator decisions of 2026-12-22 hold here. Nothing is
dispatched by this change: the Router (S4-D) and the capacity ledger (S4-C) read what it
declares. `fr/isolation`, `fr/triage` and the merge queue are not edited.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A repo declares its stations in `.fr/stations.yaml` in its configuration space: `schema_version: 1` and `stations:`, a mapping from a station name to `requires:` (capabilities of the closed set in `fr.capabilities`, default none), `profile:` (the name of an isolation profile, optional) and `limit:` (the most sessions of that station at once in one space, a whole number of at least 1, optional: no limit of its own). An unknown key, a repeated key, an unknown capability, a malformed name or a wrong type is an error that names the file and the field. |
| R2 | fr ships the five stations its workflows use. A repo's entry replaces the shipped station of the same name whole, a new name adds a station, and a shipped station the file does not name stays. The shipped `requires:` are `git` for `product-owner` and `architect`, `git, tests, scm` for `developer`, and `git, tests` for `reviewer` and `engine`; none has a `limit:` or a `profile:`, because profile names belong to a repo. |
| R2a | A repo's profiles are the ones `fr isolation up` can enter (its `.devcontainer/<profile>/` directories). A station without `profile:` uses the profile `fr isolation up` would pick with none named: `default:` of the profile declarations when it is one of them, else the only one. In a repo with no profiles such a station needs none. |
| R3 | `.fr/stations.yaml` selects access, so it is guarded. Under quiet and stealth fr reads it from the fetched tip of the configuration branch, and only while the forge enforces the pull-request rule on that branch, or under an owner's grant for that exact commit. On a branch that is not protected fr uses the shipped stations and says once, on stderr, that it ignored the file and why. When fr cannot tell (the tip cannot be fetched, the protection cannot be read) it refuses; it never reads that as "no file". A configuration branch known not to exist yet declares nothing, so the shipped stations apply, as the profile reader already answers. A checkout with no configuration worktree (a fresh clone, CI) gets the same answer as any other. Under `repo` the checkout's file is read, as workflow shapes are, and a clone that may lack the branch holding it refuses (#2010). |
| R4 | A host declares who staffs the stations in `hosts.yaml` beside fr's other host files (`~/.config/fr/hosts.yaml`, `$XDG_CONFIG_HOME` honoured as for `models.yaml`), never in a repo: `schema_version: 1`; `bindings:`, a mapping from a station name to an ordered list of bindings, of which the first is used and the rest are its fallbacks in order; `profiles:`, the profiles this host can enter; `slots:`, the most agent sessions on the host at once, a whole number of at least 1, optional; `spaces:`, the spaces it serves, each `<owner>/<repo>` or, for a stealth tracking branch, `<owner>/<repo>@<branch>`. A binding is `runner:`, `harness:` (an id of `fr.harness.HARNESSES`, so `claude-code`), `model:`, and optionally `provides:` and `spaces:` (some of the host's spaces: the binding is for those only, and the check in another repo skips it and says so). `model:` is the model of the station's own session; `fr models` still picks the model of each agent that session starts, and neither file overrides the other. The file is closed-world like R1. |
| R5 | What a binding provides is its `provides:` list (capabilities of the same closed set), or, when it has none, what its runner declares. |
| R6 | `fr hosts check` refuses, for the first binding and for every fallback that applies to this repo's space alike: a station the repo does not have; any binding of `engine`, whose steps fr runs itself; a runner that is not installed or cannot be loaded; a runner without `SessionMessenger`; a harness the runner says it cannot start; a capability the station requires and the binding does not provide; a station whose profile the repo does not have or this host does not list, or whose default profile cannot be told, or whose profile has a malformed `reach:`; and a model its provider no longer serves. It reports every problem of every binding in one run, each naming the station, the binding's place in the list and what to change. |
| R7 | A model is probed through the existing binding probe and its cache (`--fresh` bypasses the cache). A model that could not be probed, because the harness has no probe or the probe gave no verdict, is reported as `unprobed` with the reason, is never called ok, and is not by itself a refusal. |
| R8 | A profile in `.fr/profiles.yaml` may declare `reach:`, the network endpoints work in it needs, as a list of `<host>:<port>`: a DNS name, an IPv4 address or a bracketed IPv6 address, and a port from 1 to 65535, with no scheme, path or wildcard. An empty list says it needs none. `fr validate artifacts` reports a malformed one in every profile and every version of the file; `fr hosts check` refuses the bindings of a station whose profile has one (exit 1). Both name the profile and the entry. On an unprotected configuration branch the profile reader drops `reach:` with the other keys and says so, so there only `fr validate artifacts` sees it. Nothing connects to it: the bounded live probe belongs to the Router. |
| R9 | `fr hosts check` prints one line per binding with its verdict, the stations nobody staffs on this host (never `engine`), and whether this repo's space is one the host serves; the last two are information, not refusals. It exits 0 when no binding is refused, 1 when one is, and 2 when a file is malformed or cannot be read safely. With no host file it says so, naming the path, and exits 0. `--json` prints the same report as data. It writes no repo file and starts no session, so it runs on a repo whose artifacts are stale. |
| R10 | The answer about a runner is read from its registered class without building it, so the check works outside the runner's own environment. |
| R11 | An operator page explains both files, the check and the `reach:` key, with where `.fr/stations.yaml` lives under each placement and that it is guarded, and the generated command tables list the command. |

## Design

### Declarations (R1, R2, R4, R8)

A new package `packages/fr/src/fr/stations/`, pure but for its two readers:

- `model.py`: `Station`, `StationsFile`, `Binding`, `HostFile` (frozen, `extra="forbid"`),
  `RunnerFacts` (what `fr_dispatch` answers about a runner: `fr` never imports it from there),
  `StationsError`, and the parsers over `fr.yamlio.StrictLoader`. Station names use
  `fr.workflow.model.Station`'s pattern, model names `fr.bindings.valid_model_name`, so a value
  can never become an option on a probe's command line.
- `reach.py`: `reach_problem(entry)`, one profile entry in, the reason or None, the shape of
  `fr.ops.profile.gates_problem`. `fr.artifacts.structure.validate_profiles` calls it for a
  version-1 and a version-2 file. An unknown profile key is already tolerated by every released fr, so the `profiles`
  kind keeps its version.
- `resolve.py`: `load_stations(root)` (shipped, then the repo's entries over them) and
  `load_host(path)`; `default_host_path()` uses `fr.models.xdg_config_home`.
- `check.py`: the check itself, over values: stations, host file, the repo's profiles
  (`discover_profiles` and `profiles_config` of `fr.isolation.types`), its space, a
  `runner name -> RunnerFacts | reason` lookup and a model prober. It returns a `Report`.

The shipped file is `plugins/super-fr/defaults/stations/stations.yaml`, a fourth kind of the one
defaults tree. `fr._shipped`'s list of kinds stops being the list of legacy variables: the new
kind has no per-kind variable. `scripts/sync-defaults-data.py` copies it to the wheel.

### The guarded read (R3)

`fr.config.degraded` gains `usable_text(space, name, what)`, for one guarded file whose fallback
is a shipped one, beside `usable_bytes` for a file of a repo directory. In order: `repo` reads
the checkout; an owner's grant reads the granted commit; a branch known to be absent
(`_origin_lacks_branch`, as `read_profiles` asks) answers None; a protection answer of "not enforced"
says the ignored line when the file is there and answers None; an enforced one fetches the tip
and reads it there. It never asks whether the configuration worktree exists, which is where
`usable_bytes` would read a fresh clone as "no file". `ConfigSpace.text` (the #2010 fix, PR
#2196) is the read under `repo` and the presence test on an unprotected branch. This branch merges
`main` once that PR has landed and uses it then; it does not carry that PR's commits.

`SPACE_FILES` gains `stations`. Profiles are read through `fr.isolation.types.profiles_config`,
unchanged: on an unprotected branch it drops every profile key but `purpose`, `reach:` included,
and says so.

### Runner facts (R5, R6, R10)

`fr_dispatch.registry` gains `runner_facts(name)`: loads the entry point's class, never builds
it, and returns `fr.stations.model.RunnerFacts`: whether it satisfies `SessionMessenger`, its
declared `capabilities` and its declared `harnesses`. `harnesses` is a new optional class
attribute holding fr harness ids only. The runners' own tables say `claude` where fr says
`claude-code`: `fr_herdr.runner` translates its `HARNESSES` once, for both herdr runners, and
the cloud runner names `claude-code`. A runner without the attribute is not refused for its harness.

`fr` reaches it from one soft import in the new `commands/hosts_cmd.py`, the fourth entry of
`test_import_direction.py`'s `_SOFT_POINTS`; without `fr_dispatch` installed every runner is
"not installed". `cncd` has no `SessionMessenger`, so it is refused with no rule of its own.

### The command (R7, R9)

`hosts_cmd.py` holds the `hosts` group (S4-C adds `capacity` to it) and `check`, which gathers
the inputs, calls `fr.stations.check` and prints. `hosts` joins `READ_ONLY_COMMANDS`: a probe
writes only the model cache. The served-space line compares `spaces:` with the origin's
`<owner>/<repo>`, or under stealth with the tracking ref in the same form.

An unstaffed station is information because another host may staff it, and #1656 keeps `ops` and
`tester` unbound on purpose.

## Design shape

```diff
  packages/fr/src/fr/
+   stations/
+     model.py              # Station, StationsFile, Binding, HostFile and their parsers
+     reach.py              # reach_problem: the form of a profile's reach:
+     resolve.py            # shipped stations, the repo's over them; the host file
+     check.py              # pure: every binding and fallback -> Report
+   commands/hosts_cmd.py   # `fr hosts check`; the one soft import of fr_dispatch here
~   cli.py                  # registers the group
~   _shipped.py             # a fourth kind, without a legacy variable
~   config/degraded.py      # usable_text: one guarded file, else the shipped one
~   config/space.py         # SPACE_FILES: + stations
~   artifacts/structure.py  # validate_profiles calls reach_problem
~   artifacts/trigger.py    # hosts is read-only
+   defaults/stations/stations.yaml                       # generated wheel copy
+ plugins/super-fr/defaults/stations/stations.yaml        # the five shipped stations
~ packages/fr-dispatch/src/fr_dispatch/registry.py        # runner_facts(name), class only
~ packages/fr-herdr/src/fr_herdr/{runner,hc_runner}.py    # harnesses attribute
~ packages/fr-claude-cloud/src/fr_claude_cloud/runner.py  # harnesses attribute
~ scripts/sync-defaults-data.py                           # copies the fourth kind
~ .claude/rules/artifact-versioning.md                    # names hosts among the exempt commands
~ tests/unit/test_import_direction.py                     # the fourth soft point
~ tests/unit/test_tripwire_shipped_defaults.py            # four kinds, five stations
~ README.md, docs/reference/cli.md                        # generated command tables
+ docs/stations.md                                        # operator page
+ tests/scenarios/{hosts-check,stations-guarded}.sh
```

```text
fr hosts check
  load_stations(root)     shipped  <-  .fr/stations.yaml, only from a protected branch
  load_host(path)         ~/.config/fr/hosts.yaml
  for each station bound, for each binding (first, then fallbacks):
    station known?  runner loads?  messenger?  harness?  capabilities?  profile?  model?
  exit 1 if any answer is no; "unprobed" is said and is not a no
```

## Verification

strategy: candidate
gate: developer
- hosts-check-names-impossible-bindings: candidate — R4 to R7, R9, R10: `tests/scenarios/hosts-check.sh` runs the installed `fr hosts check` over a host file holding each refusal of R6 in a first binding and in a fallback, with a stub `opencode` for the live, dead and unanswered models.
- stations-repo-declares-access: candidate — R1, R2, R2a: the same scenario with no repo file, with a file that changes one station and adds one, and with a malformed one.
- profile-reach-form: candidate — R8: the same scenario, `fr validate artifacts` and `fr hosts check` over a well-formed and a malformed `reach:`.
- stations-guarded-configuration: candidate — R3: `tests/scenarios/stations-guarded.sh` uses a quiet fixture whose fake forge answers unprotected, protected and unreadable, with and without the configuration worktree, and one with no configuration branch yet.

R11 has no row: `fr docs check` in CI and at `deliver`, and the generated-table tripwire, hold it.

## Test Plan

None: every requirement is proven by CI and the candidate walk before merge; no row needs a released build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-station-bindings--stations | `derio-net/super-fr` | `2026-12-batch-station-bindings--stations` | — |
