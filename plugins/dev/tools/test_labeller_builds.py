"""Tests for labeller_builds — `track_build.py`'s summary, and the CI Builds a wait gets of it.

The summaries are invented, in the shape of the real one before and after DI-42 (the times under
each row and each Application).

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_builds.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_builds  # noqa: E402
import labeller_tools  # noqa: E402
from testkit_labeller_tools import BG_RESULT, SUMMARY_DI42, T1, _bash, _ctx  # noqa: E402

# -- track_build.py's summary ---------------------------------------------------

SUMMARY_OLD_TRIGGERED = """\
=== Build tracking summary ===
Orchard/Images  #3105  SUCCESS     2m34s  https://jenkins.example/job/Orchard/job/Images/3105/
Infra/Charts    #7710  SUCCESS     1m31s  https://jenkins.example/job/Infra/job/Charts/7710/

Events:
  - #3104 superseded by #3105

Result: all 2 tracked build(s) succeeded.
exit=0
"""

SUMMARY_FAILED = """\
=== Build tracking summary ===
Orchard/Build-Main  #213  FAILURE     3m31s  https://jenkins.example/job/Orchard/job/Build-Main/213/
                          ↳ queued 2026-11-15T11:00:00Z  started ?  ended ?
                          ↳ full log: /tmp/track_build/Orchard_Build-Main_213.log

Result: 1 of 1 tracked build(s) did NOT succeed.

=== Failure tail: Orchard/Build-Main #213 (FAILURE) ===
FAILED tests/test_a.py::test_b - assert 1 == 2
"""

SUMMARY_NOTHING_PUSHED = """\
=== Build tracking summary ===
Orchard/Build-Main  #214  SUCCESS     8m02s  https://jenkins.example/job/Orchard/job/Build-Main/214/
                          ↳ queued 2026-11-15T12:00:00Z  started 2026-11-15T12:00:05Z\
  ended 2026-11-15T12:08:07Z

Result: all 1 tracked build(s) succeeded.

=== Argo CD follow ===
OrchardDeploy already carries these pins, nothing pushed; main is at 9f8e7d6\
 (Orchard/Build-Main #214)
  orchard-dev  current  Synced at 9f8e7d6, health Healthy (at the commit)

Result: nothing to wait for — no handoff pushed a commit an Application follows.
"""


def test_a_foreground_wait_with_di42_times_and_a_rolled_deploy():
    out = _bash("timeout 3600 track_build.py Orchard/Build-Main --hash 1a2b3c4", SUMMARY_DI42)
    assert out["command_class"] == "ci_wait"
    assert out["ci_wait"] == {"job": "Orchard/Build-Main", "background": False,
                              "named": [{"job": "Orchard/Build-Main", "commit": "1a2b3c4"}]}
    assert out["ci_builds"] == [{
        "job": "Orchard/Build-Main", "number": 212, "result": "SUCCESS",
        "queued_at": "2026-11-15T10:00:40Z", "started_at": "2026-11-15T10:00:52Z",
        "ended_at": "2026-11-15T10:09:22Z", "commit": "1a2b3c4", "deployed_at": T1}]
    (summary,) = out["ci_summaries"]
    (app,) = summary["follow"]["handoffs"][0]["apps"]
    assert app == {"app": "orchard-dev", "state": "rolled",
                   "sync_started_at": "2026-11-15T10:09:30Z",
                   "sync_ended_at": "2026-11-15T10:09:51Z",
                   "roll_ended_at": "2026-11-15T10:10:14Z"}         # parsed, unused (O5)


def test_an_older_summary_has_no_times_and_a_triggered_pipeline_is_a_build_of_its_own():
    out = _bash("track_build.py Orchard/Images --hash cafe123 --appear-timeout 900 "
                "> /tmp/t.log 2>&1; echo exit=$?; tail -40 /tmp/t.log", SUMMARY_OLD_TRIGGERED)
    assert [(b["job"], b["number"], b["commit"], b["queued_at"], b["deployed_at"])
            for b in out["ci_builds"]] == [("Orchard/Images", 3105, "cafe123", None, None),
                                           ("Infra/Charts", 7710, None, None, None)]
    assert out["ci_summaries"][0]["superseded"] == [{"job": None, "old": 3104, "new": 3105}]


def test_a_failed_build_and_a_question_mark_give_no_time():
    out = _bash("track_build.py Orchard/Build-Main --buildnr 213 --diagnose", SUMMARY_FAILED,
                is_error=True)
    (b,) = out["ci_builds"]
    assert (b["result"], b["commit"], b["queued_at"], b["started_at"], b["ended_at"]) == (
        "FAILURE", None, "2026-11-15T11:00:00Z", None, None)
    assert b["deployed_at"] is None
    assert out["events"] == []                    # a red build is no gate


def test_a_handoff_that_pushed_nothing_deploys_nothing():
    out = _bash("track_build.py Orchard/Build-Main --hash 5e6f7a8", SUMMARY_NOTHING_PUSHED)
    (b,) = out["ci_builds"]
    assert b["deployed_at"] is None and b["started_at"] == "2026-11-15T12:00:05Z"


def test_a_wait_whose_summary_never_came_keeps_its_class_and_makes_no_build():
    interrupted = "[10:01:02] Resolving Orchard/Build-Main build for commit 1a2b3c4…\n" \
                  "[10:31:02] Orchard/Build-Main #212 building…\nExit code 124"
    out = _bash("timeout 1800 track_build.py Orchard/Build-Main --hash 1a2b3c4", interrupted,
                is_error=True)
    assert out["command_class"] == "ci_wait" and out["ci_builds"] == []
    assert out["ci_wait"]["named"] == [{"job": "Orchard/Build-Main", "commit": "1a2b3c4"}]
    out = _bash("track_build.py --help", "usage: track_build.py [-h] [--hash SHA] …")
    assert out["command_class"] == "ci_wait" and out["ci_builds"] == []


def test_a_deploy_wait_names_no_job_and_no_commit():
    out = _bash("track_build.py --deploy OrchardDeploy main " + "a" * 40,
                "\n=== Argo CD follow ===\nOrchardDeploy aaaaaaa pushed to main (--deploy)\n")
    assert out["ci_wait"]["named"] == [{"job": None, "commit": None}]
    assert out["ci_builds"] == [] and out["ci_summaries"] == []


def test_a_hash_the_shell_computes_is_no_commit():
    out = _bash('track_build.py Orchard --hash "$(git rev-parse HEAD)"', "")
    assert out["ci_wait"]["named"] == [{"job": "Orchard", "commit": None}]
    out = _bash("SHA=1a2b3c4; track_build.py Orchard --hash=$SHA", "")
    assert out["ci_wait"]["named"] == [{"job": "Orchard", "commit": "1a2b3c4"}]


def test_a_background_wait_makes_its_builds_where_its_summary_is_read():
    wait = _bash("timeout 5400 track_build.py Orchard/Build-Main --hash 1a2b3c4", BG_RESULT,
                 background=True)
    assert wait["ci_wait"]["background"] and wait["ci_builds"] == []
    assert wait["background"]["task_id"] == "b7q2x9k"
    read = _bash(f"cat {wait['background']['output_file']}", SUMMARY_DI42)
    assert read["command_class"] is None and read["ci_builds"] == []
    assert read["reads"]["paths"] == [wait["background"]["output_file"]]
    (summary,) = read["ci_summaries"]
    assert summary["job"] == "Orchard/Build-Main"
    notified = "2026-11-15T10:10:20.000Z"
    (b,) = labeller_tools.ci_builds(wait["ci_wait"], summary, notified)
    assert (b["commit"], b["deployed_at"]) == ("1a2b3c4", notified)


def test_a_summary_read_through_the_read_tool_loses_its_line_numbers():
    numbered = "\n".join(f"{n:>6}\t{ln}" for n, ln in enumerate(SUMMARY_DI42.splitlines(), 1))
    out = labeller_tools.tool_labels("Read", {"file_path": "/tmp/x.output"}, numbered, _ctx())
    (summary,) = out["ci_summaries"]
    assert summary["builds"][0]["ended_at"] == "2026-11-15T10:09:22Z"
    assert summary["follow"]["rolled"]
    arrow = "\n".join(f"{n:>6}→{ln}" for n, ln in enumerate(SUMMARY_DI42.splitlines(), 1))
    assert labeller_builds.parse_track_summary(arrow)[0]["builds"][0]["number"] == 212


def test_the_source_of_track_build_is_no_summary():
    code = ('    print("=== Build tracking summary ===")\n'
            "    for name, build, logfile in rows:\n")
    assert labeller_builds.parse_track_summary(code) == []


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
