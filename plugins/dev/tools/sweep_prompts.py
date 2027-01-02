#!/usr/bin/env python3
"""The run loop's text for the full test run: its report, as the slice review
and Acceptance read it, the test-fixer's dispatch on a red of it, of Delivery's
gate, of the build a push started and of the fixes pass's, and the writer's
dispatch in a red phase.

run_prompts.py says what the run loop's text is and where the rest of it stands.
"""

# The full test run's report, as it rides the slice review's and Acceptance's
# dispatches, both of which start on a run with no red left in it.
# Stated only about the exact commits it ran on: a green run stands for the
# rest of the run, and `{moved}` (SWEEP_MOVED_LINE) says where the tree has
# moved since.
SWEEP_BLOCK = """\
Deterministic fact from the driver — the loop-tail gate sweep: `kc project
lint` + `build` + `test`, run per component so every red is visible, on
exactly these commits:

{rows}

{moved}{stance}\
"""

# SWEEP_BLOCK's `{moved}`, empty while every swept repo stands where it was
# swept. `{repos}` is each that does not, by name.
SWEEP_MOVED_LINE = """\
{repos} moved since that run: each phase merged there since passed its own
gate, what the wrap-up fixed passed one of its own, and what was committed after
them, the docs with it, passes the driver's gate before the push. The suites
have not run whole on the tree as it stands.

"""

# Acceptance's stance where its session pushes. Where it does not, no rebase
# is its own, and it reads the slice review's.
SWEEP_STANCE_TEST_GREEN = """\
{every_row} is GREEN: those suites pass, as an established input — do
not re-run them to confirm it. A `nothing ran` row found nothing to run and
proves nothing. Targeted runs remain yours where they buy a
finding. A rebase produces a tree nothing has run against, so after one you run
the gate that the command given for that repo names, and no more of these suites
than your procedure doc orders beside it. One
principle, no special cases: a branch whose gates are red is not pushed —
a red you find after the rebase routes as a finding, without pushing.\
"""

# The slice review's stance: the full test run it starts on is the gate
# paragraph it reads as fact (AIWF-290). Acceptance's too, on a slice the
# driver delivered.
SWEEP_STANCE_REVIEW_GREEN = """\
{every_row} is GREEN: those commands pass on the slice's merged tree —
an established input, so do not re-run them to confirm it. A `nothing ran`
row found nothing to run and proves nothing. Targeted runs remain yours
where they buy a finding.\
"""

# The green stances' subject — which rows the GREEN claim covers. A row a
# ruling covers is not green (an accepted row ran red), so with any the
# claim narrows. `{here}` is SWEEP_HERE where an app was left as an earlier run
# had it, whose rows ran on other commits, else empty.
SWEEP_EVERY_ROW = "Every row that ran{here}"
SWEEP_EVERY_UNRULED_ROW = "Every row that ran{here} and no ruling covers"
SWEEP_EVERY_UNMARKED_ROW = ("Every row that ran{here}, but those a ruling "
                            "covers or marked noted,")
SWEEP_HERE = " on the commits above"

# Appended to the stance when a row renders WAIVED or accepted, so the
# review and Acceptance read those rows as rulings, not reds.
SWEEP_RULINGS_NOTE = """\
A WAIVED or accepted row is the operator's ruling in plan.md's `## Driver
rulings`, not a gate this tree failed: it does not block the push. A waived
test gate's substitute is the evidence the test phase cites for it — the
driver never verified those tests.\
"""

# Appended to the stance when a row is UNRUNNABLE, so the review and Acceptance
# neither read it as a red to fix nor try to add the tool.
SWEEP_UNRUNNABLE_NOTE = """\
An UNRUNNABLE row did not run: its statement calls a `cexec` tool container
this environment does not run. That gate is unverified, not red, and adding
the tool (a `.kubecoder/config.yaml` line and `kc env restart`, which ends
every session here) is the operator's — never this session's.\
"""

# Appended to the stance when a row is a red the driver noted (`red_run.note`),
# so the review and Acceptance read it as what it is, the card request its
# route, never as a red owing a phase.
SWEEP_NOTED_NOTE = """\
A RED row marked noted is a red nobody could show to be this slice's: the
test-fixer's measurement, or the driver's own, put it before the slice or
could not place it, and no fix of it held. The close-out entry named beside
it asks for its card. It does not block the push: those tests failing again
are that red, not a finding and not a phase.\
"""

# Appended to the stance where an app of a repo with several was left out, so
# that neither the review nor Acceptance takes it for green.
SWEEP_LEFT_OUT_NOTE = """\
An app marked left out was not run at all: the slice had changed nothing of it
and its plan does not name it. That is no green and no gap in the run: cite no
suite of it as passing, and do not run one to make up for it. Once the slice
changes something of an app after that run, the driver's gate before the push
runs it whole.\
"""

# An app that a merge left as an earlier run had it (`kept`), in the report under
# its repo, with its rows of that run under it.
SWEEP_KEPT_ROW = ("  - {app} → NOT TESTED on this commit. The last full test run "
                  "of it is r{run}, on {commit}:")

# Appended to the stance where there is one.
SWEEP_KEPT_NOTE = """\
An app marked NOT TESTED was not run again on the merged tree: what origin
brought since the run named beside it changed no file of that app and no library
it uses. The rows under it are that run's, on the commit beside it, and say
nothing of the merged tree: cite them with that commit, and none of them as
passing on what goes out. That is no gap in the run, so do not run a suite of it
to make up for it. What the slice itself changed of the app after that run, the
driver's gate before the push runs.\
"""

# Follows either of the two notes where the session pushes.
SWEEP_REBASE_NOTE = """\
What is said here of an app marked so is about the run above. After a rebase of
yours you run the gate that the command given for that repo names, also where
that is the gate of such an app or of a component of one.\
"""

# The stance of a run that has no row of its own since it left every app out, or
# as an earlier run had it.
SWEEP_STANCE_KEPT = """\
No command ran, and none was owed: what origin brought touches no app that this
slice's full test run is of.\
"""

# The stance of a run that left every app out, so that it has no row.
SWEEP_STANCE_LEFT_OUT = """\
No command ran, and none was owed: the slice had changed no app of these repos,
and its plan names none.\
"""

# The stance of a run in which no row passed though one was waived, accepted or
# noted.
SWEEP_STANCE_NO_GREEN = """\
No row above passed: each ran nothing or is covered by a note below — so treat
the tree's lint/build/test state as unverified.\
"""

SWEEP_STANCE_NONE = """\
Nothing ran — no swept repo carries a kc manifest, or no swept component
defines a lint, build or test statement — so treat the tree's
lint/build/test state as unverified.\
"""

# The values a test-fixer's verdict on a red of the full test run takes as
# `placed`: where its measurement put the red.
PLACEMENTS = ("before_slice", "in_slice", "unplaced")

# SWEEP_FIXER_PROMPT's words for the run its red is of. In a red of the full
# test run: `{opening}`, `{went}` (whose `{again}` is one of the four below),
# `{unsettled}`, what becomes of a red the round leaves, `{mine}`, of one it
# says is the slice's own, `{after}`, what runs on its commit, and `{per}`, what
# a suite gets one round a.
FIXER_RUN_OPENING = """\
The full test run of slice {slice_name}, the driver's run of {suites} once
the plan's phases have merged, is red on one suite, and you take it first."""
# Its `{suites}`: the second where the run left an app out.
FIXER_RUN_EVERY = "every suite"
FIXER_RUN_APPS = "every suite of each app that it owes"
FIXER_RUN_WENT = ("`{command}`, run in {root} on {base_branch}, went red, and "
                  "{again}. What the\n  runs left, copied before anything "
                  "else ran:")
FIXER_RUN_UNSETTLED = """\
A red you leave unsettled as `before_slice` goes into the slice's close-out
report as a card request, and the run goes on without it. One you leave
`unplaced` goes where the driver's own runs put it: a phase where that is in the
slice, the same card request where it is not or they do not say."""
FIXER_RUN_AFTER = ("The driver runs\n{again} on your commit, so do "
                   "not run `{command}` whole yourself")
# Its `{again}`, in the same two cases.
FIXER_AGAIN_EVERY = "everything again"
FIXER_AGAIN_APPS = "those suites again"

# `{mine}`: what becomes of a red the round hands back as this slice's bug. A
# phase of the slice; but of Delivery's gate, the operator is asked first.
FIXER_MINE_PHASE = ("The driver appends a phase for it, with\n  your summary in "
                    "its brief.")
FIXER_MINE_ASKED = ("The operator is asked what becomes\n  of it, with your "
                    "summary in front of them.")

# In a red of Delivery's gate, the driver's run right before the push over what
# the slice committed since its full test run (delivery_gate.py).
FIXER_GATE_OPENING = """\
The driver's gate right before slice {slice_name}'s push is red on one suite,
and you take it first. It runs what the slice committed since its full test
run: the review's fixes, the wrap-up's and the docs."""
FIXER_GATE_UNSETTLED = """\
A red you leave unsettled, wherever you place it, stops the run: the operator is
asked how the slice goes on, with your summary and your rates in front of
them."""
FIXER_GATE_AFTER = ("The driver runs\nthe gate again on your commit, so do "
                    "not run `{command}` whole yourself")

# In a red of the build the driver's push started. `{command}` runs the listed
# tests in this environment; `{again}` is one of the three after it.
FIXER_BUILD_OPENING = """\
The driver pushed slice {slice_name}, and the build of {repo} that push started,
of `{commit}`, is red. You take it first."""
FIXER_BUILD_WENT = ("The build, which runs the suites of {root} in CI on the "
                    "commit {base_branch} stands at,\n  went red, and {again}. "
                    "What it left, and the driver's own runs:")
FIXER_BUILD_AGAIN_RED = ("the tests named below went red again when the driver "
                         "ran those it listed\n  alone in this environment, "
                         "with `{command}`")
FIXER_BUILD_AGAIN_GREEN = ("every test it listed passed when the driver ran "
                           "them alone in this\n  environment. That pass is no "
                           "measurement: it may be a race, or something only "
                           "the\n  build has")
FIXER_BUILD_UNLISTED = ("the driver could run none of its failing tests here: "
                        "{why}. Read them in\n  the build's own output")
FIXER_BUILD_UNSETTLED = """\
A red you leave unsettled as `in_slice` becomes a phase of the slice. One you
leave `before_slice` or `unplaced` goes into the close-out report as a card
request, and the operator is asked about the build."""
FIXER_BUILD_PER = "red, however many builds this round of\nthe delivery makes"
FIXER_BUILD_AFTER = ("The driver gates\nyour commit, pushes it and follows "
                     "its build, so do not run a suite whole yourself")

# In a red of the fixes pass's gate, and of the build of what it pushed
# (fixes_delivery.py): the run is over, so no phase takes what the round leaves.
FIXER_FIXES_OPENING = """\
The close-out of slice {slice_name} is answered, and its fixes pass has made
what the operator ruled `fix now`. The driver's gate on those fixes, right
before their push, is red on one suite, and you take it first."""
FIXER_FIXES_UNSETTLED = """\
A red you leave unsettled leaves the fixes out, every one that is not pushed
yet: each comes back to the operator as a card, with your summary."""
FIXER_MINE_LEFT_OUT = ("The fixes are left out over it, and the\n  operator "
                       "reads your summary on the card.")
FIXER_FIXES_BUILD_OPENING = """\
The driver pushed the fixes pass of slice {slice_name}, what the operator ruled
`fix now` once its close-out was answered, and the build of {repo} that push
started, of `{commit}`, is red. You take it first."""
FIXER_FIXES_BUILD_UNSETTLED = """\
A red you leave unsettled, wherever you place it, is the operator's: they are
asked how the fixes go on, with your summary and your rates in front of them."""

# `{work}`'s line for the pass's own commits, beside the slice's phases'.
FIXES_WORK_LINE = """\
- the fixes pass, each commit with the id of the entry it was ruled for in its
  subject: git diff {base}..{head}. What each asks for is in
  `python3 {tool} show {slice_dir} <id>`, and a behaviour one changes is
  changed on purpose."""

# SWEEP_FIXER_PROMPT's `{before}`: the commit the base branch stood at before
# the slice's first phase landed in the row's repo (`_slice_starts`), or,
# with no landing on record there, how to find it.
BEFORE_KNOWN = ("`{sha}`, where {base_branch} stood before this "
                "slice's first phase merged there")
BEFORE_FIXES = "`{sha}`, the commit of {base_branch} that the fixes stand on"
BEFORE_UNKNOWN = ("the commit {base_branch} stood at before this "
                  "slice's first phase merged there, which no landing "
                  "on record names: find it in `git log`")

# SWEEP_FIXER_PROMPT's `{measurement}`, the driver's own runs of the row's
# suite (`sweep_measurement_line`): `{text}` says what each failing test came
# to alone and in the whole suite's re-run. It closes on SWEEP_MEASURED where
# a run on the commit before the slice placed them; else on SWEEP_SUITE_ONLY,
# whose `{tests}` are those green alone and red in both whole runs, and on
# SWEEP_NOT_PLACED, whose `{tests}` are the others, or `them` for all. A red
# phase's section takes the text with none of the three.
SWEEP_MEASUREMENT_LINE = "\n- The driver's measurement: {text}"
SWEEP_MEASURED = ("That is the measurement of those tests asked for below: "
                  "take it, and do not repeat it.")
SWEEP_SUITE_ONLY = ("Passing alone and failing in the suite: {tests}. More "
                    "runs of those alone show nothing: look for the cause in "
                    "what runs beside them, from what the two whole runs "
                    "left.")
SWEEP_NOT_PLACED = ("No run on the commit before the slice places {tests}: "
                    "that is yours to measure.")

# The test-fixer's dispatch on a red `test` row of the full test run, of
# Delivery's gate and of the build its push started, in every
# repo but a shared one: one round per suite per run (`_fix_sweep_red`). A
# test that still pins what the slice changed on purpose first goes red there
# where the phase gates run a selection: seven of the eight real reds over 22
# PilotApp slices, each a whole phase had one been appended. A red that passed
# on its re-run takes the same round, and the pass is no measurement: slice
# 039's product regression was ruled a flake on one, and went out with the
# branch. `{again}` says what the driver's re-run came to, `{evidence}` the
# row's logs and kept files (`_red_evidence`), `{measurement}` and `{listing}`
# (RERUN_LIST_LINE) are over that re-run, both empty where its failing tests
# never ran alone, but for a red of Delivery's gate, whose own measurement the
# first is, `{tests}` is the tests its run listed, the first
# RERUN_TESTS_CAP and the file with the rest, or SWEEP_UNLISTED, `{gates}`
# SWEEP_GATES_LINE where the repo's phase gates select, `{handovers}` every
# merged phase's (`handover_text`) and `{work}` each one's landed range in the
# row's repo (`_landed_here`), the evidence, the handovers and the work
# indented under their bullet; `{secrets}` as GATE_FIXER_PROMPT's, over those
# ranges, `{before}` BEFORE_KNOWN or BEFORE_UNKNOWN, and `{target}` the row's
# component as a plan names it. The rules it cites are the test-fixer's own.
SWEEP_FIXER_PROMPT = """\
{opening} The
plan: {plan_path}.

- {went}
{evidence}{measurement}{listing}
- The tests that run listed as red: {tests}.{gates}
- The code-writers' handovers, phase by phase — each behaviour a phase
  changed on purpose, with the plan line that asks for it, and the existing
  tests it expected that to break:
{handovers}
- The slice's work in {root}, each phase's own:
{work}{secrets}
- The base your rule 4 measures against is {before}.

Measure before you edit: the failing tests on {base_branch} as it stands, and
as often on that base, in a worktree of your own. Where the measurement
places the red decides what happens to it:
- Red only on {base_branch}, or far more often there, in a test that still
  asserts what the slice changed on purpose: `in_slice`, and bringing the test
  along is yours (rules 2 and 5). An existing test's expectation changes only
  on a plan line; a behaviour a handover names with its plan line is that
  line, which you quote.
- Red only on {base_branch}, or far more often there, and no plan line asks
  for what the test now sees: `in_slice`, this slice's bug. Edit nothing, and
  hand it back with `issues`, naming the tests, what they see, the two rates
  and the phase whose work it is. {mine}
- Red as often on the base: `before_slice`, older than the slice. A fix in the
  tests, their fixtures or their helpers that weakens nothing they assert is
  yours; one the product's code would need is `issues`.
- Some of the failing tests this slice's and others older: `in_slice`, and your
  summary says of each test which it is.
- A measurement you cannot make (tests that will not run in the worktree)
  places nothing: `unplaced`, handed back with `issues`, saying why.

{unsettled}

Commit on {base_branch} in {root}, the branch the run was on, staged by name,
and only once the fix holds; never branch, never push. {after}: the
failing tests repeated green is your fix holding. A hand-back that is not
`clean` leaves no commit: the driver takes back what you leave. This suite
gets one such round a {per}.
{philosophy_line}
Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you.

Write your verdict to {verdict_path} as JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "placed": "before_slice" | "in_slice" | "unplaced",
    "target": "<the Target the fix belongs in>",
    "summary": "<what you measured, what you fixed and committed, or the escalation>",
    "commits": [{{"repo": "{root}",
                 "sha": "<the full sha of each commit you made, oldest first>"}}],
    "debrief": "<your debrief>"}}
`clean` only with your fix committed on {base_branch}; `blocked` only on rule
7. `target` is where the fault is, as a phase's `Target:` line names it: a `kc
project list` component, or a sibling repo's path (`../Repo`). It is
`{target}` where the fault is in the suite's own component. `commits` is `[]`
where you committed nothing; the review and the doc phase credit you with
these commits and no other. That goes for one you leave behind an `issues`
too: the driver takes it back as yours, and keeps any other as somebody else's.
"""

# SWEEP_FIXER_PROMPT's `{again}`, by what the driver's re-run of the red suite
# came to: red again, on the failing tests alone or whole; green; or nothing
# that reads as either, `{mark}` saying what.
SWEEP_AGAIN_LISTED = ("red again when the driver ran its failing tests alone "
                      "once more on the same tree")
SWEEP_AGAIN_WHOLE = "red again when the driver ran it once more on the same tree"
SWEEP_AGAIN_PASSED = ("passed when the driver ran it once more on the same "
                      "tree. That pass is no measurement: it may be a race in "
                      "the tests, or a fault of the product that shows only at "
                      "times")
SWEEP_AGAIN_UNREAD = ("the driver's second run of it on the same tree says "
                      "nothing ({mark})")
# Delivery's gate has no re-run: what the driver measured of its red is said
# apart.
SWEEP_AGAIN_ONCE = "the driver goes by that run"

# SWEEP_FIXER_PROMPT's `{gates}`, in a repo whose phase gates run a selection
# of its tests: `{ran}` is the phase gates that ran part of this suite, or that
# none did.
SWEEP_GATES_LINE = """
- This slice's phase gates ran a selection of the project's tests, never its
  whole suites: {ran}. So this run is most likely the first of these tests on
  the slice's work."""

# SWEEP_FIXER_PROMPT's `{tests}` for a run that left no list.
SWEEP_UNLISTED = "it listed none, so read them in its output"

# The writer's dispatch in a red phase, the one the driver appends for a red of
# the full test run, or of Delivery's gate or build (red_run.py): the phase's
# first round, gated and merged like any phase's. `{red_of}` is the run, and
# `{after}` one of the two under it. The phase's own section, in the digest after it, carries
# the red rows, what their runs left, the measurement and the test-fixer's
# hand-back (`red_run.section`).
EXECUTOR_RED_FIX_PROMPT = """\
Execute phase P{phase_id} of slice {slice_name}: the driver appended it for a
red of {red_of}, to resolve in {target}. The plan: {plan_path},
digested below. Work on branch {branch}{where}, cut from the base the slice's
phases merged into.

The phase's section names each red command, what its runs left, what the
driver measured, and what the test-fixer handed back where one ran. Those are
your brief; the fix design is yours. Resolve each red failure-first: see it red
before you change code — the failing tests alone where it is a test, the
command itself where it is a lint or a build. Then fix what is at fault. The
failing test stays as the regression test: what it asserts changes only where
the slice's plan says that behaviour changed, and your done-record quotes the
line. Skip no test, add no retry, raise no timeout. Where a red does not come
for you, change no code for it, and say in your done-record and your summary
what you ran, and how often.

{after} So
before you hand back, repeat the failing tests green, and run each red lint or
build to green yourself: no phase gate runs a build. The driver gates after
you hand back{gate_hint}. Commit your fixes, append this phase's done-record,
then write your verdict, with its handover, to {verdict_path}.
{pointers}"""

RED_FIX_AFTER_RUN = """\
Once this phase has merged the driver runs {again}, and a command of
the section still red there goes to the operator, not to a second phase."""
# Its `{again}`: the second where the full test run left an app out.
RED_FIX_AGAIN_EVERY = "every suite again"
RED_FIX_AGAIN_APPS = "the full test run again"
RED_FIX_AFTER_DELIVERY = """\
Once this phase has merged it is reviewed, and the driver gates, pushes and
builds the slice again. A red of the section that comes back then goes to the
operator, not to a second phase."""
