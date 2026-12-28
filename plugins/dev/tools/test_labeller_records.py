"""Tests for labeller_records — the groups and the adoption rules, the stamp's record inputs, and
what other parts read of the run records.

Every data folder is a temp dir built from small invented records: state files, `slice.json`,
gate and sweep records and a groups file, in the places `runner-state.md` § The run records
gives. Nothing reads or writes the real home.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_records.py` or via pytest.
"""

import copy
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_labeller import (  # noqa: E402
    GROUPS,
    RUN_HISTORY,
    SLICE_JSON,
    SPEC,
    K,
    build,
    run_state,
    slice_dir,
    ts,
    write,
)
from testkit_labeller_records import MAIN, conv, ctx, data_folder, load, stamp_of  # noqa: E402


def test_the_spec_repos_and_the_projects_rules():
    with data_folder() as data:
        write(data / "groups" / "BarSpecs.toml", 'spec_repo = "BarSpecs"\n')
        write(data / "projects" / "Foo.json",
              {"repo": "Foo", "file_classes": [{"class": "docs", "paths": ["notes/**"]}]})
        records, _ = load(data)
        assert records.spec_repos == {SPEC, "BarSpecs"}
        assert records.project_rules == {"Foo": [{"class": "docs", "paths": ["notes/**"]}]}


# ---------------------------------------------------------------- the groups and adoption

def test_the_groups_and_their_keys():
    with data_folder() as data:
        for slug in ("002_two", "005_five"):
            build(data, slug, run=run_state([]), facts={"title": f"{slug} title"})
        records, _ = load(data)
        groups = records.groups()
        assert [(g["key"], g["name"], g["slices"]) for g in groups] == [
            (f"{SPEC}/001_one", "First", [f"{SPEC}/002_two", f"{SPEC}/001_one"]),
            (f"{SPEC}/005_five", "005_five title", [f"{SPEC}/005_five"])]
        assert groups[0]["summary"] == "the first group" and groups[0]["spec_repo"] == SPEC
        write(data / "groups" / f"{SPEC}.toml", GROUPS.replace('"First"', '"Renamed"')
              .replace('"001_one"]', '"001_one", "005_five"]'))
        records, _ = load(data)
        assert [(g["key"], g["name"]) for g in records.groups()] == [(f"{SPEC}/001_one",
                                                                      "Renamed")]


def test_a_slice_that_two_projects_list_is_in_the_first_ones_group_alone():
    with data_folder() as data:
        for slug in ("002_two", "003_three"):
            build(data, slug, run=run_state([]))
        write(data / "groups" / f"{SPEC}.toml", GROUPS + """
[[project]]
name = "Second"
slices = ["002_two", "003_three"]
""")
        records, _ = load(data)
        assert [(g["name"], g["slices"]) for g in records.groups()] == [
            ("First", [f"{SPEC}/002_two", f"{SPEC}/001_one"]),
            ("Second", [f"{SPEC}/003_three"])]
        assert records.group_of(f"{SPEC}/002_two") == f"{SPEC}/001_one"


def test_a_slice_pilot_ran_or_a_task_runner_ran_is_not_adopted():
    with data_folder() as data:
        records, _ = load(data)
        assert records.adopted(K)
        assert records.tie(conv("cw-1"), MAIN).adopted_group == K
        records.use_pilot({"conversations": ["orch-run"]})
        assert not records.adopted(K) and records.groups() == []
        tie = records.tie(conv("cw-1"), MAIN)
        assert tie.adopted_group is None and tie.pilot


def test_a_spec_repo_with_no_groups_file_adopts_nothing():
    with data_folder() as data:
        build(data, run=run_state(copy.deepcopy(RUN_HISTORY)), spec="BarSpecs")
        records, _ = load(data)
        assert not records.adopted("BarSpecs/001_one")


def facts(prompt=None, cmd=None, entry="cli", cwd="/work/Foo", loops=(), cmds=None):
    return {"cwd": cwd, "entrypoint": entry, "first_prompt": prompt, "first_cmd": cmd,
            "cmds": cmds if cmds is not None else ([cmd] if cmd else []), "loops": list(loops)}


def test_r2_by_its_command_or_its_loop():
    with data_folder() as data:
        records, _ = load(data)
        named = records.named_from_facts(facts("/dev:run-slice 001", ["dev:run-slice", "001"]))
        assert named == [f"{SPEC}/001@run"]
        tie = records.tie(conv("old"), {"agent_id": None, "named": named})
        assert tie.unit_for(None) == f"{K}|run" and tie.adopted_group == K
        named = records.named_from_facts(facts("go", loops=[
            ["plan_loop", "run", "/work/FooSpecs/slices/001_one"],
            ["run_loop", "wait", "/work/FooSpecs/slices/001_one"]]))
        assert named == [f"{SPEC}/001_one@run"]
        named = records.named_from_facts(facts("/dev:plan-slice 007", ["dev:plan-slice", "007"],
                                               loops=[["plan_loop", "run", "001_one"]]))
        assert named == [f"{SPEC}/007", f"{SPEC}/001_one@plan"]


def test_r4_and_r3():
    with data_folder() as data:
        records, _ = load(data)
        named = records.named_from_facts(facts("Close out slice 001 now"))
        assert named == [f"{SPEC}/001@close-out"]
        tie = records.tie(conv("old"), {"agent_id": None, "named": named})
        assert tie.unit_for(None) == f"{K}|close-out"
        assert records.unit_rows([f"{K}|close-out"])[-1]["title"] == "Close out"
        named = records.named_from_facts(facts(
            "Execute phase P2 of /work/FooSpecs/slices/001_one", entry="sdk-cli"))
        assert named == [f"{SPEC}/001_one@run.P2"]
        tie = records.tie(conv("old"), {"agent_id": None, "named": named})
        assert tie.unit_for(None) == f"{K}|run|P2" and tie.role is None
        assert records.named_from_facts(facts("Hello there", entry="sdk-cli")) == []


def test_adoption_reads_no_session_pilot_or_the_records_know():
    with data_folder() as data:
        records, _ = load(data)
        f = facts("/dev:run-slice 001", ["dev:run-slice", "001"])
        assert records.needs_facts(conv("old"), MAIN)
        assert not records.needs_facts(conv("cw-1"), MAIN)
        assert not records.needs_facts(conv("old"), {"agent_id": "a"})
        session = [{"id": "s", "kind": "work", "created_at": "2026-11-01T09:00:00Z",
                    "brief": "do", "repo": "Foo", "clarification": False}]
        assert records.tie(conv("old", session), {"agent_id": None, "facts": f}).units == ()
        records.use_pilot(["old"])
        assert records.tie(conv("old"), {"agent_id": None, "facts": f}).units == ()


def test_a_name_of_a_slice_not_adopted_ties_nothing_but_stays_named():
    with data_folder() as data:
        records, _ = load(data)
        named = records.named_from_facts(facts("/dev:run-slice 042", ["dev:run-slice", "042"]))
        assert named == [f"{SPEC}/042"]
        tie = records.tie(conv("old"), {"agent_id": None, "named": named})
        assert tie.units == () and tie.named == (f"{SPEC}/042",)


FILED = "Triage: file slices 001 and 002 of the orchard"


def filing(subject=FILED, at="2026-10-01T09:00:00+00:00"):
    return {"hash": "c0ffee", "subject": subject, "authored_at": at}


def with_filings(data):
    """001_one and 002_two filed in one commit, both of the group First; 003_three alone."""
    build(data, facts=dict(SLICE_JSON, filing_commit=filing()))
    build(data, "002_two", facts={"slice": "002_two", "title": "Two",
                                  "filing_commit": filing()})
    build(data, "003_three", facts={"slice": "003_three", "title": "Three",
                                    "filing_commit": filing("Triage: file slice 003, pruning",
                                                            "2026-10-03T09:00:00Z")})


def committing(*commits):
    return dict(facts("Let us triage the backlog"), commits=[list(c) for c in commits])


def test_r5_ties_the_session_whose_commit_filed_the_slices():
    """D8: the commit text holds the subject's first 50 normalised characters, within two days;
    the session is tied to the lowest slice of the group holding most of what it filed."""
    with data_folder() as data:
        with_filings(data)
        records, _ = load(data)
        text = f'-m "{FILED.upper()}" -- slices/backlog/001_one slices/backlog/002_two'
        named = records.named_from_facts(committing(("2026-10-01T09:00:05Z", text)))
        assert named == [f"{SPEC}/001_one@triage", f"{SPEC}/002_two"]
        tie = records.tie(conv("old"), {"agent_id": None, "named": named})
        assert tie.unit_for(None) == f"{K}|triage" and tie.adopted_group == K
        assert records.unit_rows([f"{K}|triage"])[-1]["title"] == "Triage"
        # the group that holds most of what it filed, not the lowest slice it filed
        both = committing(("2026-10-01T10:00:00Z", text),
                          ("2026-10-03T09:01:00Z", "-m 'Triage: file slice 003, pruning'"))
        assert records.named_from_facts(both)[0] == f"{SPEC}/001_one@triage"
        alone = committing(("2026-10-03T09:01:00Z", "-m 'Triage: file slice 003, pruning'"))
        named = records.named_from_facts(alone)
        assert named == [f"{SPEC}/003_three@triage"]
        assert records.tie(conv("old"), {"agent_id": None, "named": named}).adopted_group == \
            f"{SPEC}/003_three"
        # outside the two days, another subject, or an earlier rule: no R5
        assert records.named_from_facts(committing(("2026-10-03T10:00:00Z", text))) == []
        assert records.named_from_facts(committing(("2026-10-01T09:00:05Z", "-m 'Other'"))) == []
        first = dict(facts("/dev:run-slice 001", ["dev:run-slice", "001"]),
                     commits=[["2026-10-01T09:00:05Z", text]])
        assert records.named_from_facts(first) == [f"{SPEC}/001@run"]
        headless = dict(committing(("2026-10-01T09:00:05Z", text)), entrypoint="sdk-cli")
        assert records.named_from_facts(headless) == []


def test_r5_reaches_stamps_through_the_named_slices_and_the_filings():
    with data_folder() as data:
        records, _ = load(data)
        before = {s: stamp_of(records, s) for s in ("old", "cw-1")}
        with_filings(data)
        records, _ = load(data)
        # the seed's filing commits re-stamp every transcript R5 could tie, and no other
        assert stamp_of(records, "old") != before["old"]
        assert stamp_of(records, "cw-1") == before["cw-1"]
        text = f'-m "{FILED}"'
        c = conv("old")
        by_file = records.tie(c, {"agent_id": None,
                                  "facts": committing(("2026-10-01T09:00:05Z", text))})
        stamp = records.stamp(by_file, ctx(c, MAIN))
        assert stamp.endswith(f":{SPEC}/001_one@triage,{SPEC}/002_two")
        held = records.tie(c, {"agent_id": None, "held": stamp, "named": None})
        assert records.stamp(held, ctx(c, MAIN)) == stamp
        assert held.unit_for(None) == f"{K}|triage"


# ---------------------------------------------------------------- the stamp

def test_a_rewrite_that_changes_no_derived_fact_changes_no_stamp():
    with data_folder() as data:
        records, blob = load(data)
        before = {s: stamp_of(records, s) for s in ("cw-1", "orch-run", "cr-1")}
        run = run_state(copy.deepcopy(RUN_HISTORY), updated_at=ts(59, 30),
                        driver={"pid": 4242, "host": "elsewhere"},
                        gate_greens=[{"repo": "Foo", "verb": "test"}])
        for h in run["history"]:
            h["summary"] = "reworded"
        path = slice_dir(data) / "state.json"
        write(path, run)
        os.utime(path, ns=(2, 2))
        records, again = load(data, blob)
        assert again != blob
        assert {s: stamp_of(records, s) for s in before} == before


def test_a_changed_unit_changes_the_stamp_of_every_transcript_naming_it():
    with data_folder() as data:
        records, _ = load(data)
        before = {s: stamp_of(records, s) for s in ("cw-1", "cw-5", "orch-run", "orch-plan")}
        sub = stamp_of(records, "cw-1", {"agent_id": "a1", "agent_type": "Explore"})
        run = run_state(copy.deepcopy(RUN_HISTORY))
        run["history"][0]["outcome"] = "blocked"      # P1's code-writer 1
        write(slice_dir(data) / "state.json", run)
        records, _ = load(data)
        after = {s: stamp_of(records, s) for s in before}
        assert after["cw-1"] != before["cw-1"]           # its own unit
        assert after["orch-run"] != before["orch-run"]   # the anchor: its whole stage
        assert after["cw-5"] == before["cw-5"]           # P2's: nothing above it changed
        assert after["orch-plan"] == before["orch-plan"]
        assert stamp_of(records, "cw-1", {"agent_id": "a1", "agent_type": "Explore"}) == sub


def test_the_stamp_follows_the_pilot_header_and_retakes_the_tie():
    with data_folder() as data:
        records, _ = load(data)
        c = conv("cw-1")
        tie = records.tie(c, MAIN)
        quiet = records.stamp_inputs(tie, ctx(c, MAIN))
        assert quiet["group"] == K and quiet["pilot"] is False
        tie = records.tie(c, MAIN)
        loud = records.stamp_inputs(tie, ctx(c, MAIN, frozenset({"orch-run"})))
        assert loud["group"] is None and loud["pilot"] is True
        assert tie.adopted_group is None and tie.pilot      # the caller's tie agrees


def test_a_named_tie_stamps_alike_from_the_file_and_from_the_held_stamp():
    with data_folder() as data:
        records, _ = load(data)
        f = facts("/dev:run-slice 001", ["dev:run-slice", "001"])
        c = conv("old")
        by_file = records.tie(c, {"agent_id": None, "facts": f})
        stamp = records.stamp(by_file, ctx(c, MAIN))
        assert stamp.endswith(f":{SPEC}/001@run")
        held = records.tie(c, {"agent_id": None, "held": stamp, "named": None})
        assert records.stamp(held, ctx(c, MAIN)) == stamp
        assert held.unit_for(None) == by_file.unit_for(None) == f"{K}|run"
        before = stamp
        build(data, facts=dict(SLICE_JSON, card="FOO-8"))
        records, _ = load(data)
        held = records.tie(c, {"agent_id": None, "named": [f"{SPEC}/001@run"]})
        assert records.stamp(held, ctx(c, MAIN)) != before


def test_a_new_spec_repo_changes_every_stamp():
    """D10 reads the spec repos for any transcript's `git add -A`, so every stamp covers them."""
    with data_folder() as data:
        records, _ = load(data)
        before = {s: stamp_of(records, s) for s in ("cw-1", "orch-run", "nobody")}
        build(data, "001_two", run=run_state([]), spec="BarSpecs")
        records, _ = load(data)
        after = {s: stamp_of(records, s) for s in before}
        assert all(after[s] != before[s] for s in before)


def test_stamp_inputs_are_json_and_small():
    with data_folder() as data:
        records, _ = load(data)
        for sid in ("cw-1", "orch-run", "nobody"):
            c = conv(sid)
            inputs = records.stamp_inputs(records.tie(c, MAIN), ctx(c, MAIN))
            assert len(json.dumps(inputs)) < 400


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
