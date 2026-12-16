"""Triage state models, schema refusal and the state directory (spec §3.B, §3.D).

Plan 2026-09-21-fr-triage, P2.T1. Every test that needs a HOME sandboxes it to
tmp_path, so nothing here reads or writes the real cache.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr.triage.errors import TriageError
from fr.triage.model import (
    Judgements,
    Scope,
    issue_key,
    legacy_state_dir,
    load_facts,
    load_judgements,
    normalize_key,
    state_dir,
)

JUDGEMENTS_YAML = """\
schema: 1
ranked_at: 2026-09-21
tiers:
  - {n: 1, title: Data loss, description: Work destroyed with no prompt or salvage.}
  - {n: 2, title: Silent wrongness, description: The failure looks like success.}
issues:
  "super-fr#435":
    tier: 1
    theme: isolation
    cx: S
    verified: true
    detail: "`gc()` trusts `pr_state == MERGED` and calls `down(force=False)`"
    note: ""
  "super-fr#1":  {tier: 2, cx: XS}
  "super-fr#2":  {tier: 2, cx: S-M}
  "super-fr#3":  {tier: 2, cx: M}
  "super-fr#4":  {tier: 2, cx: L}
  "super-fr#5":  {tier: 2, cx: "-"}
patterns:
  - title: A fact about remote state used to justify local destruction
    ids: ["super-fr#435"]
    body: "x"
"""


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_a_judgements_file_shaped_like_the_spec_loads(tmp_path: Path) -> None:
    j = load_judgements(_write(tmp_path / "judgements.yaml", JUDGEMENTS_YAML))

    assert isinstance(j, Judgements)
    assert [t.n for t in j.tiers] == [1, 2]
    assert j.issues["super-fr#435"].verified is True
    assert j.issues["super-fr#435"].theme == "isolation"
    assert {j.issues[f"super-fr#{n}"].cx for n in range(1, 6)} == {"XS", "S-M", "M", "L", "-"}
    assert j.issues["super-fr#435"].cx == "S"
    assert j.issues["super-fr#435"].delivery is None
    assert j.patterns[0].ids == ["super-fr#435"]


@pytest.mark.parametrize("delivery", ["delivers", "partial", "drift", "unanchored"])
def test_a_pr_delivery_verdict_and_reason_load(delivery: str) -> None:
    judgement = Judgements.model_validate(
        {
            "schema": 1,
            "tiers": [{"n": 1, "title": "Data loss"}],
            "issues": {
                "super-fr#558": {
                    "tier": 1,
                    "delivery": delivery,
                    "delivery_note": "compared against its intent anchor",
                }
            },
        }
    ).issues["super-fr#558"]

    assert judgement.delivery == delivery
    assert judgement.delivery_note == "compared against its intent anchor"


def test_an_unknown_delivery_verdict_is_refused() -> None:
    with pytest.raises(ValueError, match="delivery"):
        Judgements.model_validate(
            {
                "schema": 1,
                "tiers": [{"n": 1, "title": "Data loss"}],
                "issues": {"super-fr#558": {"tier": 1, "delivery": "reviewed"}},
            }
        )


@pytest.mark.parametrize("key", ["derio-net/super-fr#435", "super-fr 435", "super-fr#", "#435"])
def test_a_judgement_key_must_be_repo_name_hash_number(tmp_path: Path, key: str) -> None:
    text = JUDGEMENTS_YAML.replace('"super-fr#1"', json.dumps(key))
    path = _write(tmp_path / "judgements.yaml", text)

    with pytest.raises(TriageError, match=str(path)):
        load_judgements(path)


def test_an_unknown_cx_is_refused(tmp_path: Path) -> None:
    path = _write(tmp_path / "judgements.yaml", JUDGEMENTS_YAML.replace("cx: XS", "cx: XL"))

    with pytest.raises(TriageError, match=str(path)):
        load_judgements(path)


def test_schema_18_in_judgements_is_refused_naming_the_file(tmp_path: Path) -> None:
    """Schemas 2 to 17 load (batches to gates-and-queue's one entry kind); the next is
    refused."""
    path = _write(tmp_path / "judgements.yaml", JUDGEMENTS_YAML.replace("schema: 1", "schema: 18"))

    with pytest.raises(TriageError, match=str(path)) as exc:
        load_judgements(path)
    assert "schema" in str(exc.value)


def test_schema_1_in_facts_is_refused_naming_the_file(tmp_path: Path) -> None:
    facts = {
        "schema": 1,
        "scope": "derio-net--super-fr",
        "kind": "repo",
        "collected_at": "2026-09-21T00:00:00+00:00",
        "repos": ["derio-net/super-fr"],
        "issues": [],
        "skipped": [],
        "warnings": [],
    }
    path = _write(tmp_path / "facts.json", json.dumps(facts))

    with pytest.raises(TriageError, match=str(path)) as exc:
        load_facts(path)
    assert "schema" in str(exc.value)
    assert "re-run collect" in str(exc.value)


def test_unreadable_yaml_is_refused_naming_the_file(tmp_path: Path) -> None:
    path = _write(tmp_path / "judgements.yaml", "schema: [1\n")

    with pytest.raises(TriageError, match=str(path)):
        load_judgements(path)


def test_the_legacy_state_dir_for_a_repo_is_under_home_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where state lived before R4 moved it into the workspace; imported from there."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-must-be-ignored"))

    got = legacy_state_dir(Scope(kind="repo", target="derio-net/super-fr"))

    assert got == tmp_path / ".cache" / "fr" / "triage" / "derio-net--super-fr"


def test_the_legacy_state_dir_for_an_org_is_under_home_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    got = legacy_state_dir(Scope(kind="org", target="derio-net"))

    assert got == tmp_path / ".cache" / "fr" / "triage" / "derio-net"


@pytest.mark.parametrize(
    "scope",
    [Scope(kind="repo", target="derio-net/super-fr"), Scope(kind="org", target="derio-net")],
)
def test_dir_overrides_the_default_for_both_scopes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scope: Scope
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    override = tmp_path / "elsewhere"

    assert state_dir(scope, override) == override


# ------------------------------------------------ review r-p2-case


def test_normalize_key_lowercases_a_judgement_key() -> None:
    assert normalize_key("Super-FR#435") == "super-fr#435"
    assert normalize_key("super-fr#435") == "super-fr#435"


def test_issue_key_is_constructed_lowercase() -> None:
    assert issue_key("Derio-Net/Super-FR", 5) == "super-fr#5"


def test_scope_name_is_lowercase_so_typed_case_names_one_state_dir() -> None:
    assert Scope(kind="repo", target="Derio-Net/Super-FR").name == "derio-net--super-fr"
    assert Scope(kind="org", target="Derio-Net").name == "derio-net"


def test_judgement_keys_are_lowercased_on_load(tmp_path: Path) -> None:
    text = JUDGEMENTS_YAML.replace('"super-fr#435"', '"Super-FR#435"')
    j = load_judgements(_write(tmp_path / "judgements.yaml", text))

    assert "super-fr#435" in j.issues
    assert "Super-FR#435" not in j.issues


def test_two_judgement_keys_differing_only_by_case_are_a_conflict(tmp_path: Path) -> None:
    text = JUDGEMENTS_YAML.replace('"super-fr#1":  {tier: 2, cx: XS}', '"Super-FR#435": {tier: 2}')
    path = _write(tmp_path / "judgements.yaml", text)

    with pytest.raises(TriageError, match=str(path)) as exc:
        load_judgements(path)
    assert "conflict" in str(exc.value)
    assert "Super-FR#435" in str(exc.value)


# ------------------------------------------------ review r-p2-pattern-ids


@pytest.mark.parametrize("bad", ["super-fr 435", "derio-net/super-fr#435", "super-fr#", "435"])
def test_a_typod_pattern_id_is_refused_naming_the_file(tmp_path: Path, bad: str) -> None:
    text = JUDGEMENTS_YAML.replace('ids: ["super-fr#435"]', f"ids: [{json.dumps(bad)}]")
    path = _write(tmp_path / "judgements.yaml", text)

    with pytest.raises(TriageError, match=str(path)) as exc:
        load_judgements(path)
    assert bad in str(exc.value)


def test_pattern_ids_go_through_the_same_normaliser_as_keys(tmp_path: Path) -> None:
    text = JUDGEMENTS_YAML.replace('ids: ["super-fr#435"]', 'ids: ["Super-FR#435"]')
    j = load_judgements(_write(tmp_path / "judgements.yaml", text))

    assert j.patterns[0].ids == ["super-fr#435"]


# ------------------------------------------------ review r-p2-schema-strict


def _facts_doc(**over: object) -> dict[str, object]:
    doc: dict[str, object] = {
        "schema": 3,
        "scope": "example-org",
        "kind": "org",
        "collected_at": "2026-09-21T00:00:00+00:00",
        "repos": ["example-org/alpha", "example-org/beta"],
        "issues": [],
        "skipped": [{"repo": "example-org/beta", "reason": "HTTP 403"}],
        "warnings": [],
    }
    doc.update(over)
    return doc


@pytest.mark.parametrize("value", ["true", "1.0"])
def test_a_schema_equal_to_1_but_not_the_int_1_is_refused_in_judgements(
    tmp_path: Path, value: str
) -> None:
    path = _write(
        tmp_path / "judgements.yaml", JUDGEMENTS_YAML.replace("schema: 1", f"schema: {value}")
    )

    with pytest.raises(TriageError, match=str(path)) as exc:
        load_judgements(path)
    assert "schema" in str(exc.value)


@pytest.mark.parametrize("value", [True, 1.0])
def test_a_schema_equal_to_1_but_not_the_int_1_is_refused_in_facts(
    tmp_path: Path, value: object
) -> None:
    path = _write(tmp_path / "facts.json", json.dumps(_facts_doc(schema=value)))

    with pytest.raises(TriageError, match=str(path)) as exc:
        load_facts(path)
    assert "schema" in str(exc.value)


# ------------------------------------------------ review r-p2-repos-doc


def test_collected_is_the_scope_minus_the_skipped_repos(tmp_path: Path) -> None:
    facts = load_facts(_write(tmp_path / "facts.json", json.dumps(_facts_doc())))

    assert facts.repos == ["example-org/alpha", "example-org/beta"]
    assert facts.collected == ["example-org/alpha"]


# ------------------------------------------------ duplicate_of / distinct_from (R3)


def _dupe_doc(schema: int = 3, **issues: str) -> str:
    rows = "\n".join(f'  "{k}": {{tier: 1, {v}}}' for k, v in issues.items())
    return f"schema: {schema}\ntiers:\n  - {{n: 1, title: T}}\nissues:\n{rows}\n"


def _refused(tmp_path: Path, text: str) -> str:
    path = _write(tmp_path / "judgements.yaml", text)
    with pytest.raises(TriageError, match=str(path)) as exc:
        load_judgements(path)
    return str(exc.value)


@pytest.mark.parametrize("schema", [1, 2, 3])
def test_duplicate_of_loads_normalised_on_every_schema(tmp_path: Path, schema: int) -> None:
    text = _dupe_doc(schema, **{"x#1": 'duplicate_of: "Super-FR#7"'})
    j = load_judgements(_write(tmp_path / "judgements.yaml", text))

    assert j.issues["x#1"].duplicate_of == "super-fr#7"
    assert j.duplicate_targets() == {"super-fr#7"}


def test_distinct_from_loads_normalised(tmp_path: Path) -> None:
    text = _dupe_doc(**{"x#1": 'distinct_from: ["A#1", "b#2"]'})
    j = load_judgements(_write(tmp_path / "judgements.yaml", text))

    assert j.issues["x#1"].distinct_from == ["a#1", "b#2"]
    assert j.duplicate_targets() == set()


def test_distinct_from_listing_a_key_twice_is_refused(tmp_path: Path) -> None:
    msg = _refused(tmp_path, _dupe_doc(**{"x#1": 'distinct_from: ["a#1", "A#1"]'}))
    assert "a#1" in msg


@pytest.mark.parametrize("field", ["duplicate_of", "distinct_from"])
def test_a_bad_key_in_either_duplicate_field_is_refused(tmp_path: Path, field: str) -> None:
    value = '"7"' if field == "duplicate_of" else '["7"]'
    msg = _refused(tmp_path, _dupe_doc(**{"x#1": f"{field}: {value}"}))
    assert "7" in msg


def test_a_judgement_may_not_be_a_duplicate_of_itself(tmp_path: Path) -> None:
    msg = _refused(tmp_path, _dupe_doc(**{"x#1": 'duplicate_of: "X#1"'}))
    assert "x#1" in msg


def test_a_judgement_may_not_be_distinct_from_itself(tmp_path: Path) -> None:
    msg = _refused(tmp_path, _dupe_doc(**{"x#1": 'distinct_from: ["x#1"]'}))
    assert "x#1" in msg


def test_a_duplicate_chain_loads_so_check_can_report_it(tmp_path: Path) -> None:
    """A chain is `check`'s `duplicate_chained` set (triage-pages-goal), never a load refusal."""
    text = _dupe_doc(**{"x#1": 'duplicate_of: "x#2"', "x#2": 'duplicate_of: "x#3"'})
    loaded = load_judgements(_write(tmp_path / "j.yaml", text))
    assert loaded.issues["x#1"].duplicate_of == "x#2"


def test_an_original_that_is_not_itself_judged_is_not_a_chain(tmp_path: Path) -> None:
    text = _dupe_doc(**{"x#1": 'duplicate_of: "x#2"', "x#2": "cx: S"})
    assert load_judgements(_write(tmp_path / "j.yaml", text)).issues["x#1"].duplicate_of == "x#2"


def test_one_key_in_both_duplicate_fields_is_refused(tmp_path: Path) -> None:
    text = _dupe_doc(**{"x#1": 'duplicate_of: "x#2", distinct_from: ["x#2"]'})
    msg = _refused(tmp_path, text)
    assert "x#2" in msg


# --------------------------------------- triage-claims §3.H (facts 6, judgements 6)


def test_the_facts_schema_is_pinned_here_once_and_read_back_to_3() -> None:
    """gh#1300: the ONE pin of the facts stamp. Every other test names `FACTS_SCHEMA`;
    a bump edits this line, the constant and its comment in `model.py`, nothing else."""
    from fr.triage.model import FACTS_READS, FACTS_SCHEMA, Facts

    assert FACTS_SCHEMA == 24
    assert FACTS_READS == tuple(range(3, FACTS_SCHEMA + 1))
    assert Facts.model_fields["schema_"].default == FACTS_SCHEMA


@pytest.mark.parametrize("schema", [2, 25])
def test_a_facts_stamp_outside_the_reads_is_refused(schema: int) -> None:
    from fr.triage.model import Facts

    with pytest.raises(ValueError):
        Facts.model_validate(
            {
                "schema": schema,
                "scope": "s",
                "kind": "repo",
                "collected_at": "t",
                "repos": [],
                "issues": [],
            }  # fmt: skip
        )


@pytest.mark.parametrize("schema", [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16])
def test_older_facts_schemas_load(tmp_path: Path, schema: int) -> None:
    from fr.triage.model import load_facts

    path = tmp_path / "facts.json"
    doc = {
        "schema": schema,
        "scope": "derio-net--super-fr",
        "kind": "repo",
        "collected_at": "2026-10-06T00:00:00Z",
        "repos": ["derio-net/super-fr"],
        "issues": [],
    }
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert load_facts(path).schema_ == schema


# --------------------------------------- ci-economy R8, R14 (facts 18)


def test_the_triage_config_takes_generated_globs_defaulting_to_none() -> None:
    from fr.triage.model import TriageConfig

    assert TriageConfig().generated == []
    got = TriageConfig.model_validate({"generated": [".opencode/skills/**", "a/*.md"]})
    assert got.generated == [".opencode/skills/**", "a/*.md"]


@pytest.mark.parametrize("bad", ["a/*.md", [["a"]], [1]])
def test_a_generated_that_is_not_a_list_of_globs_is_refused(bad: object) -> None:
    from fr.triage.model import TriageConfig

    with pytest.raises(ValueError):
        TriageConfig.model_validate({"generated": bad})


@pytest.mark.parametrize("schema", [16, 17])
def test_a_schema_16_facts_file_loads_with_no_generated_globs(tmp_path: Path, schema: int) -> None:
    """A facts file below 18 (17 is triage-hardening's) reads `generated` as `[]`."""
    from fr.triage.model import load_facts

    path = tmp_path / "facts.json"
    doc = {
        "schema": schema,
        "scope": "derio-net--super-fr",
        "kind": "repo",
        "collected_at": "2026-11-20T00:00:00Z",
        "repos": ["derio-net/super-fr"],
        "issues": [],
        "config": {"derio-net/super-fr": {"mirrors": [["uv", "run", "x.py"]]}},
    }
    path.write_text(json.dumps(doc), encoding="utf-8")
    facts = load_facts(path)
    assert facts.config_for("derio-net/super-fr").generated == []


def _released_batch(schema: int) -> dict[str, object]:
    return {
        "schema": schema,
        "issues": {"super-fr#1": {"tier": 1}},
        "tiers": [{"n": 1, "title": "now"}],
        "batches": [
            {
                "id": "b",
                "title": "b",
                "ids": ["super-fr#1"],
                "events": [
                    {
                        "kind": "claims_released",
                        "at": "2026-10-06T00:00:00Z",
                        "keys": ["super-fr#1"],
                    }
                ],
            }
        ],
    }


def test_a_claims_released_event_loads_in_schema_6() -> None:
    from fr.triage.model import JUDGEMENTS_READS, JUDGEMENTS_SCHEMA, Judgements

    assert JUDGEMENTS_SCHEMA == 17 and JUDGEMENTS_READS == tuple(range(1, 18))
    j = Judgements.model_validate(_released_batch(6))
    assert j.batches[0].events[0].kind == "claims_released"


def test_a_claims_released_event_is_refused_in_schema_5() -> None:
    from fr.triage.model import Judgements

    with pytest.raises(ValueError, match="claims_released.*schema 6"):
        Judgements.model_validate(_released_batch(5))
