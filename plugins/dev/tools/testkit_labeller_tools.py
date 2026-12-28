"""What the suites over the labeller's rules of one Tool Call share: a call in the invented project
`Orchard`, and the results that more than one of them reads, one of which the driver's suites read
too. Stdlib only.

Every fixture is invented: the project, its deploy repo, its jobs and its tests exist nowhere. Their
shapes are the real ones.
"""

import labeller_commands
import labeller_tools

REPO = "/work/Orchard"
T0, T1 = "2026-11-15T10:00:00.000Z", "2026-11-15T10:04:30.000Z"


def _ctx(**kw):
    return labeller_tools.ToolCtx(**{"cwd": REPO, "requested_at": T0, "result_at": T1, **kw})


def _bash(cmd, result="", **kw):
    inp = {"command": cmd}
    if kw.pop("background", False):
        inp["run_in_background"] = True
    return labeller_tools.tool_labels("Bash", inp, result, _ctx(**kw))


def _cls(cmd):
    return labeller_commands.command_class(cmd, REPO)


BG_RESULT = ("Command running in background with ID: b7q2x9k. Output is being written to: "
             "/tmp/claude-1000/-work-Orchard/s1/tasks/b7q2x9k.output. You will be notified when "
             "it completes.")

SUMMARY_DI42 = """\
[10:01:02] Resolving Orchard/Build-Main build for commit 1a2b3c4…
[10:01:09] Orchard/Build-Main #212 SUCCESS (8m30s)
=== Build tracking summary ===
Orchard/Build-Main  #212  SUCCESS     8m30s  https://jenkins.example/job/Orchard/job/Build-Main/212/
                          ↳ queued 2026-11-15T10:00:40Z  started 2026-11-15T10:00:52Z\
  ended 2026-11-15T10:09:22Z

Result: all 1 tracked build(s) succeeded.

=== Argo CD follow ===
OrchardDeploy 9f8e7d6 pushed to main, pins config/dev/values.yaml, config/prd/values.yaml\
 (Orchard/Build-Main #212)
  orchard-dev  rolled  Synced at 9f8e7d6, health Healthy
               ↳ sync 2026-11-15T10:09:30Z–2026-11-15T10:09:51Z, roll ended 2026-11-15T10:10:14Z

Result: rolled — Argo CD runs the handed-off commit, or a later one, on orchard-dev.
"""

PYTEST_PASS = """\
........................................................................ [ 59%]
.................................................                        [100%]
121 passed in 4.11s
"""

PYTEST_FAIL = """\
=================================== FAILURES ===================================
____________________________ test_a_pear_is_ripe _____________________________
tests/test_fruit.py:12: in test_a_pear_is_ripe
    assert pear.ripe
E   assert False
=========================== short test summary info ============================
FAILED tests/test_fruit.py::test_a_pear_is_ripe - assert False
ERROR tests/test_basket.py::test_weight - fixture 'scale' not found
============ 1 failed, 40 passed, 2 skipped, 1 error, 3 warnings in 1.90s ============
"""

KC_TWO = """\
backend: cexec toolbox uv run pytest -n 8    [  OK  ]
    ........................................................................ [ 96%]
    ...                                                                      [100%]
    =============== 75 passed, 2 warnings in 12.31s (0:00:12) ================
frontend: cexec toolbox pnpm test    [FAILED]

> orchard@0.0.0 test /work/Orchard/frontend
> playwright test

  1 failed
    [chromium] › tests/orchard/trees.spec.ts:44:5 › Trees › a felled tree goes
  40 passed (1.2m)
 ELIFECYCLE  Command failed with exit code 1.
sidecar: cexec go go test ./...    [  OK  ]
    ok  \texample.org/orchard/sync\t0.210s
    ok  \texample.org/orchard/store\t0.034s
full output: /tmp/kc/project/test-20261115T100000Z-4242.log
"""

# What kc printed for a made-up repository, by its components: a library at the top level and two of
# one app, every test of each passed and the coverage of the last one under its bar.
_KC_APPS_FULL = "full output: /tmp/kc/project/test-20261228T070217Z-1088832.log\n"
_KC_APPS_OWN = {
    "rows": """\
rows: cexec python uv run -q --with pytest pytest -q    [  OK  ]
    ..                                                                       [100%]
    2 passed in 0.01s
""",
    "core:backend": """\
core:backend: cexec python uv run -q --with pytest pytest -q    [  OK  ]
    ............                                                             [100%]
    12 passed in 0.01s
""",
    "core:web": """\
core:web: cexec python uv run -q --with pytest --with pytest-cov pytest -q --cov=web\
 --cov-fail-under=80    [FAILED]
...............
ERROR: Coverage failure: total of 33 is less than fail-under=80
                                                                         [100%]
================================ tests coverage ================================
_______________ coverage: platform linux, python 3.13.7-final-0 ________________

Name     Stmts   Miss  Cover
----------------------------
web.py       6      4    33%
----------------------------
TOTAL        6      4    33%
FAIL Required test coverage of 80% not reached. Total coverage: 33.33%
15 passed in 0.04s
"""}


def kc_apps(*components):
    """What kc printed for that repository: for `components`, or for every one of it."""
    own = [_KC_APPS_OWN[c] for c in components or _KC_APPS_OWN]
    return "".join([_KC_APPS_FULL, *own, _KC_APPS_FULL])
