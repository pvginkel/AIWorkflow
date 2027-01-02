#!/usr/bin/env python3
"""The run loop's text for the steps after the slice review: Acceptance and its
generation bar, the docs, what was delivered as Acceptance is told of it, the
wrap-up, the fixes pass, and the nudges of Acceptance's session.

run_prompts.py says what the run loop's text is and where the rest of it stands.
"""

# The generation bar: what a finding of Acceptance has to be to become a
# phase. That session alone appends work here, and the slice is reviewed,
# documented and delivered by then, all of which a phase has made again.
# `{cap}` is GENERATION_CAP, and the last bar is for every round past it
# (`_generation_bar`).
GENERATION_BARS = {
    1: """\
What you append now is the first of at most {cap} follow-up generations, and
work appended past the last one stops the run for the operator. Append a phase
only for work the plan owes and no phase delivered — a requirement or
ruling nothing carried out, an acceptance criterion with no implementing
work to point at.
Price it: a phase costs an executor round, a review of its work, the docs and
the delivery again, and another round of this session's; a close-out entry
costs the operator one word.
Everything else — out of scope, advisory, in scope but not owed — goes in
the close-out report, never a phase.\
""",
    2: """\
What you append now is the second follow-up generation of at most {cap}:
append blocking work only — work without which the slice's acceptance criteria
are not met or the product is harmed. Everything else goes in the close-out
report. A generation after this one bails to the operator, so append
nothing you would not stop the slice over.\
""",
    3: """\
The {cap} follow-up generations are spent: a phase you append now stops the
run for the operator. Append blocking work only — work without which the
slice's acceptance criteria are not met or the product is harmed. Everything
else goes in the close-out report.\
""",
}

# What counts as mechanical residue, for the two sessions that fix it on the
# spot: the wrap-up, and an acceptance round that pushes the slice itself. The
# wording fixes are the operator's ruling (AIWF-322): three sessions had each
# fixed one after deliberating whether it counted, and nothing went wrong.
MECHANICAL_RESIDUE = """\
comment or formatting fixes with no behaviour change, and, where no test reads
the words, wording fixes in docs, in a description string a user reads and in
an example value, all in files this slice's diff already touched\
"""

# The rider on the bar, at every generation, where the session pushes the slice:
# run-created mechanical residue is fixed on the spot, since a fix is not a
# report and the session's own push carries it.
GENERATION_RIDER = f"""\
Exception, at every generation: mechanical residue —
{MECHANICAL_RESIDUE} —
is neither reported nor appended. Fix it in this session: make the edit, keep
gofmt honest where the change is Go, and commit to the checked-out branch.
The driver's full test run does not run again for that commit, and a push your
own procedure doc orders may carry it, so run what the edit touches and keep
the tree green as you commit.\
"""

# And where it does not: the delivery is over, and a commit behind it starts
# another (`delivery_rounds.owes`).
GENERATION_RIDER_DELIVERED = f"""\
Mechanical residue, at every generation —
{MECHANICAL_RESIDUE} —
is neither appended nor fixed here: the wrap-up, whose job it was, is over, and
a commit behind the delivery costs more than it mends. Leave it as it is, and
out of the report too, but for words that would mislead whoever reads them, an
operator, a developer or an agent as well as a user: a comment that is wrong
about what the code guards against, a stale line in a runbook. Those are entries
of the report.\
"""

# Acceptance: one session, on what was delivered.
# `{opening}` is TEST_OPENING where the project has `test_phase` on, else
# TEST_OPENING_BARE. `{stage_block}` says what the session may do on dev, and is
# empty for the second, which touches no stage.
TEST_PHASE_PROMPT = """\
{opening}

Deterministic facts from the driver:
{stage_block}- The slice folder is {slice_dir}; the plan is {plan_path}. Check off
  {verification_path} as you verify (verdict + evidence per item).
- {close_out_line}
{starts_line}{met_block}{origin_line}{rebase_block}{hold_block}{push_line}{delivered_block}{rulings_block}
{sweep_block}
{philosophy_line}
Findings route through a generation bar, stated for this pass:

{generation_bar}

A finding that clears the bar becomes a new phase appended to the plan
(`### P<id> — <title>` + `Target:` line); report `findings` so the loop
re-enters. A finding that does not clear it goes in the close-out report. A
criterion the slice falls short of clears it in every generation, whether or
not a phase delivered its work: the driver takes no clean pass over a
criterion ruled `fail`. A clean pass reports `clean`. Commit what you write
(specs files staged by name), then write your verdict to {verdict_path}.
"""
TEST_OPENING = """\
The phases of slice {slice_name} are all merged on {base_branch}. Run the
slice's test phase: read {test_plan_doc} and execute it for this slice — the
procedure and the gate semantics live in that doc, not in this prompt.\
"""
TEST_OPENING_BARE = """\
The phases of slice {slice_name} are all merged on {base_branch}. This project
runs no test phase and has no procedure doc for one, so rule the slice's
acceptance criteria from the code and the suites. Evidence is a path with the
line quoted, or a command and what it printed, the full test run below among
them. Run what a criterion needs run in this environment, and no more: push,
deploy and promote nothing.\
"""

# `{stage_block}`: `{lease}` TEST_LEASE where the project has a devlock, and
# `{prd_line}` PRD_LINE or PRD_RULINGS_LINE. The first where the session pushes,
# the second where the driver delivered.
TEST_STAGE_PUSHES = """\
- {lease}Pushing and rolling dev for this slice's verification is pre-authorized —
  do not ask for permission. Pushing is this phase's, production included,
  wherever the project's deploy path is a push.
{prd_line}
"""
TEST_STAGE_DELIVERED = """\
- {lease}What your procedure doc has you do on dev for this slice's verification
  is pre-authorized — do not ask for permission.
{prd_line}
"""
TEST_LEASE = ("The driver holds the devlock, and dev is this slice's meanwhile."
              "\n  ")

# `{met_block}`, from the second acceptance round on (owed.py, `met`): what the
# operator set up for the first, which that round may have used up. `{rows}` is
# a TEST_MET_ROW each, `{how}` who said it was met, and `{check}` what its check
# shows now, where it has one.
TEST_MET_BLOCK = """\
- An earlier test round of this slice ran on what the operator had set up for
  it, and may have used it up. Read whether each still holds before you rely on
  it; where one does not, and a criterion needs it, answer `action`:
{rows}
"""
TEST_MET_ROW = "  - {id} — {headline}. {how}{check}"

DOC_PHASE_PROMPT = """\
{opening} Run the slice's doc phase: read {doc_plan_doc}
and execute it for this slice — the procedure lives in that doc, not in this
prompt.

Deterministic facts from the driver:
{again}- The slice's shipped work is on disk, one file per repo, a section per
  merged phase and one per commit a phase made outside
  its Target — `git diff --stat` at the top of each, then that phase's or
  that commit's own diff — and, closing the file, a section for the
  slice's own commits after its phases: each commit the full test run's
  test-fixer, the wrap-up or a test-agent round made, a rebase's and a
  fix's among them, headed by the commit and its maker. The files carry
  exactly what this slice merged and committed:
  nothing another slice or session put on the base branch meanwhile,
  nothing under the spec repo's `slices/` tree, and never your own doc
  commits. Write
  docs from that diff with the whole shipped behavior in view; read its
  hunks by path from the file (`grep -n`, `sed -n`) rather than re-running
  `git diff` — a diff past the tool's output limit round-trips through a
  persisted-output file and back, and this file already is that. Every
  line inside a `kind: Secret`'s `data:` or `stringData:` is a
  `[Secret <name>: N data lines]` stub there: a doc needs no more of it,
  so never read it back from git or the files themselves.
{diff_rows}
- The plan is {plan_path}, digested below: the rulings and every phase's
  done-record, which is all the doc steering the plan holds. Open the plan
  only for what the digest points at (an attachment a record names) — never
  read it whole. slice.md is not your input: the diff and the rulings are
  the steering.
- The slice folder is {slice_dir}.
- {close_out_line}
{starts_line}- Work on branch {branch}, which is checked out in {root} — the one repo
  that branch exists in. A doc edit in another code repo this slice touched
  (a diff row above names it, and does not say nothing pushes a doc edit
  there) is committed on the base branch checked out there, never on a new
  branch.
  Never push — any repo, any branch. After your hand-back the driver merges
  the branch into {base_branch}, and it goes out with the slice's own push,
  behind the driver's gate over what the slice committed since its full test
  run. A red there costs a fix round, so a doc that a build or a test reads is
  yours to check.
{origin_lines}- A doc edit in the spec repo, {spec_root}, is checked with the plugin's
  spec check over the files you changed there and no others: other runs'
  files and this run's own record share that tree.
  `python3 {spec_check} --base {spec_base} {spec_root} --paths <each file you changed there>`

Run the doc gates the doc names yourself, commit, then write
your verdict to {verdict_path}. Its `commits` lists every commit you made, in
any repo: a later run of this phase credits you with these commits and no
other.
"""

# DOC_PHASE_PROMPT's `{opening}`, in the slice's first run of the doc phase and
# in a later one.
DOC_OPENING = """\
The phases of slice {slice_name} are merged and reviewed, and nothing of it
has been pushed yet."""
DOC_OPENING_AGAIN = """\
Phases of slice {slice_name} merged after its docs were written, and are
reviewed."""

# DOC_PHASE_PROMPT's `{again}` in a later run of the doc phase for the slice
# (`_doc_again`): `{phases}` what merged since the run before it, `{rows}` a
# line per commit the earlier runs made. Empty in the first run.
DOC_AGAIN_BLOCK = """\
- The slice's docs were written before: this run is for {phases}, merged
  since. The files below carry that work, and the slice's own commits since
  the docs were last written. What an earlier run of this phase wrote stands,
  but where the new work changed what it says, and you may bring it up to date
  in every repo it committed in, as in one a diff row names. It committed:
{rows}
"""

# DOC_PHASE_PROMPT's `{origin_lines}`, one per repo where origin holds commits
# that `{line}`, the branch its docs are written on, lacks (run_doc_origin.py):
# `{behind}` of them, up to origin's commit `{origin}`. `{why}` is the reason the
# driver left them out for, as its log has it or one of those below, and
# `{docs}` DOC_ORIGIN_DOCS or DOC_ORIGIN_NO_DOCS.
DOC_ORIGIN_LINE = """\
- {root}: origin/{base} holds {behind} commit(s) that {line} lacks, up to
  `{origin}`, and the driver left them out: {why}. {docs}
"""
# Closes the reason of a try that commits have come in behind.
DOC_ORIGIN_SINCE_LEFT = ". Of them, {later} came in after it tried"
DOC_ORIGIN_SINCE = ("it last {took} origin in at `{origin}`, and they have come "
                    "in since")
DOC_ORIGIN_OFF = ("`[devlock] take_origin` is off, so it takes origin in only as "
                  "a phase starts")
DOC_ORIGIN_NOTHING_OWN = ("{base} has no commit of its own to push, and the driver "
                          "passes such a repo over")
DOC_ORIGIN_UNTRIED = ("it takes origin in before a full test run and before a "
                      "push, and no try to take these in is on record")
DOC_ORIGIN_DOCS = "They changed {count} doc(s): {named}."
DOC_ORIGIN_PLAN = ", which you execute"
DOC_ORIGIN_NO_DOCS = ("None of the files they changed is a page of Markdown, "
                      "reStructuredText or AsciiDoc.")

# The header, after its repo, of the section that closes each doc diff file
# and a slice review's (`_own_commits_section`): a block per commit the
# slice's own rounds reported after its phases (AIWF-285).
OWN_COMMITS_HEADER = ("after the phases: the slice's own commits, each "
                      "credited by the sha its maker reported")

# A doc diff row's clause for a repo whose phases name `Never print:` paths
# (`_doc_never_print`): held out of the file, stat and hunks alike.
DOC_HELD_OUT = (" — held out of it, because plan.md marks them never to "
                "print: {paths}. A doc needs nothing of their content, so "
                "never print them from git or the tree")

# Acceptance's `{origin_line}` where its session pushes (AIWF-319): a
# sentence per repo of the slice whose origin had moved when the driver looked,
# before it took the devlock, while it waited for it or once it had it
# (`_take_test_origin`); empty where none had, and where `[devlock]
# take_origin` is off. The project's procedure orders a rebase, and this says
# where it is owed, with the gate after it (REBASE_GATE_BLOCK). `{origin}` is
# origin's commit, `{behind}` the commits the base lacked.
#
# Where the driver took origin: `{how}` is ORIGIN_TAKEN_HOW's, `{swept}` one
# of the three below, by what the full test run covers of the repo.
TEST_ORIGIN_TAKEN = """\
- {root}: origin/{base} had moved on by {behind} commit(s), and before this
  session the driver {how} at `{origin}`{swept}.
"""
TEST_ORIGIN_SWEPT = """ and
  ran the gate sweep below on the result, so the rebase there that your
  procedure doc orders is owed only where origin has moved since, and after it
  the gate that the command given for that repo names\
"""
# The same of a repo that has an app which that run left as an earlier one had it.
TEST_ORIGIN_SWEPT_IN_PART = """ and
  made the gate sweep below again on the result, but for the apps it marks NOT
  TESTED there, so the rebase there that your procedure doc orders is owed only
  where origin has moved since, and after it the gate that the command given for
  that repo names\
"""
TEST_ORIGIN_UNSWEPT = """, so
  the rebase there that your procedure doc orders is owed only where origin
  has moved since, and after it the gate that the command given for that repo
  names. No gate sweep covers that repo, so what else your procedure doc
  has you check there is still yours\
"""
# Where it left origin's commits out: `{why}` as its log says it.
TEST_ORIGIN_LEFT = """\
- {root}: origin/{base} holds {behind} commit(s) the local {base} lacks, up to
  `{origin}`, and the driver left them out: {why}. The rebase there that your
  procedure doc orders is yours, and so is the gate after it, which the command
  given for that repo names.
"""

# Acceptance's `{rebase_block}` where its session pushes (run_rebase_gate.py):
# a REBASE_GATE_ROW per repo it may push, with the `{command}` that names what
# it gates after a rebase of its own (rebase_gate.py), which test-agent.md has
# the rule on. `{tested}` is REBASE_GATE_TESTED in a repo with several apps,
# else empty.
REBASE_GATE_BLOCK = """\
- After a rebase of yours the push rests on the gate that this command names for
  that repo. Ask it on the head you push, and run that gate there yourself. Any
  other app that it names is not tested there:
{rows}
"""
REBASE_GATE_ROW = "  - {root}: `{command}`{tested}"
REBASE_GATE_TESTED = ". Tested last: {runs}"

# Acceptance's `{delivered_block}` where the driver delivered the slice
# (delivery_told.py): `{first}` DELIVERED_FAILED where a rollout failed, else empty,
# and `{rows}` a DELIVERED_ROW per repo pushed, a DELIVERED_BEFORE under it per
# earlier push of that repo, a DELIVERED_WAITS per repo still to be, a
# DELIVERED_UNFOLLOWED per one that is out with its end not known or red, a
# DELIVERED_HELD per one the plan holds back. It stands in the place of
# the push check's line, of the held repos' and of origin's, which are about
# pushes the session makes.
DELIVERED_BLOCK = """\
{first}- The driver delivers this slice, so make no push of your own, and no rebase
  before one. What your procedure doc orders of those is done as told here, and
  so is each wait for a build or a rollout, but where a line leaves it to you:
{rows}
"""
# The same where the project has `test_phase` off: the session waits for
# nothing.
DELIVERED_BARE_BLOCK = """\
{first}- The driver delivers this slice:
{rows}
"""
# And where the session delivers: `{why}` it does, and `{order}` DELIVERY_ORDER
# where the plan gives one. Not where a project names no `follow` command and
# the plan says nothing of the pushes, where nothing is out of the ordinary.
DELIVERY_YOURS = """\
- This slice's pushes, and the waits for what they start, are yours: {why}.{order}
"""
DELIVERY_ORDER = """
  plan.md's `## Push order` gives the order they go out in: {order}."""
# Beside those lines, a DELIVERED_ROW per repo with nothing left to push.
DELIVERED_PART_BLOCK = """\
- These are out already, and no push of theirs is left to you:
{rows}
"""
# Closes those rows where a build among them is red.
DELIVERED_RED_LEFT = """\
  Nothing you push has {repos} built again. The driver follows that build again
  once you have handed back, with a test round after it, and a criterion that
  needs it is `owed` to that."""
# And one per push that is out of a repo the session pushes the rest of.
DELIVERED_SO_FAR_BLOCK = """\
- These went out of repos you push more of:
{rows}
"""
# `{finding}` is one of the three below: whether something still to go out can
# cure it, whether it was looked at again once nothing was, or neither.
# `{entry}` is DELIVERED_FAILED_ENTRY, empty where the entry could not be
# written.
DELIVERED_FAILED = """\
- First: the rollout of {repos} did not come through, as told below. Find out
  what the stage runs now, and why, before you check anything on it.
  {finding}
  What the slice caused clears the bar below and becomes a phase. Where another
  cause keeps you from ruling the criteria, answer `action` where a step of a
  person's mends it, and else `blocked`.
{entry}"""
DELIVERED_FAILED_TO_COME = """\
It is a finding unless what the driver pushes or follows next, once you have
  handed back, cures it: the driver looks at that rollout again behind it."""
DELIVERED_FAILED_AGAIN = """\
It is a finding: the driver looked at it again once everything else was out,
  and it had still not come through."""
DELIVERED_FAILED_ONCE = "It is a finding."
DELIVERED_FAILED_ENTRY = """\
  The operator reads of it in {entries} of the close-out report, as an action of
  theirs, and no `note` on that reaches them. So where the cause is no phase's,
  `amend` it to what you found: its body what the stage runs and why, its
  proposal what puts it right. Where the stage runs what was pushed after all,
  `strike` it with what shows that.
"""
DELIVERED_ROW = "  - {root}: `{commit}`{had} is on origin/{base}, {ended}{facts}"
# `{had}` is DELIVERED_HAD where an acceptance round that ended was handed that
# push.
DELIVERED_BEFORE = "    - before it, `{commit}`{had}: {ended}{facts}"
DELIVERED_HAD = " (an earlier test round ruled on it)"
# Closes the rows where one of them is a DELIVERED_BEFORE.
DELIVERED_EARLIER = """\
  What the stage runs came with all of a repo's pushes. A log that says its push
  rolled nothing, or that no deployed check is owed, speaks of that push alone."""
DELIVERED_WAITS = ("  - {root}: NOT PUSHED YET. Its commits go out once you have "
                   "handed back, with a test round\n    after them. A criterion "
                   "that needs them is `owed` here, its rationale naming\n    "
                   "the push it waits for; that round rules it")
DELIVERED_UNFOLLOWED = (
    "  - {root}: NOT DELIVERED YET, though `{commit}` is on origin/{base}: "
    "nobody has seen\n    its build come out green. The driver follows it once "
    "you have handed back, with a\n    test round after it, and a criterion "
    "that needs it is `owed` to that")
DELIVERED_HELD = "  - {root}: held by the plan, not pushed — {why}"
DELIVERED_NOTHING = "  - nothing was left to push"
# And where the project pushes nothing (`push.enabled`), whoever delivers.
DELIVERY_KEPT = """\
- This project does not push (`push.enabled`), and no push is yours: what origin
  does not have of the slice stays local, and no stage carries it.
"""
# What the project's checks before a push wrote (`[delivery] before`), a row
# per check and push, under both kinds of delivery. Where the session pushes, a
# DELIVERY_UNREAD_ROW per repo it has to push that none of them reads; of the
# driver's own pushes each one's row says it.
DELIVERY_CHECKS_BLOCK = """\
- What the project's checks before the push wrote:
{rows}
"""
# The gate before the push, a row per repo, for the session of a project with
# `test_phase` off: it rules from the suites.
DELIVERY_GATES_BLOCK = """\
- The driver's gate before the push ran `kc project lint` + `build` + `test` on
  what went out, over what changed since the full test run below:
{rows}
"""
DELIVERY_GATE_ROW = "  - {root}: {outcome}, its output in {log}"
# Behind it, the apps the gate left out as the full test run had.
DELIVERY_GATE_LEFT_OUT = ("; not run, and no green: {apps}, of which the "
                          "slice changed nothing")
# The same of the commands whose last result is from before a merge that left
# their app as it was: `{cmds}` is each component with its verbs.
DELIVERY_GATE_KEPT = ("; not tested on the merged tree, so no green of it, the "
                      "last result from before it: {cmds}")
DELIVERY_CHECK_ROW = ("  - `{cmd}` in {root}, over what goes out up to "
                      "`{commit}`: {log}, and its files in {dir}")
DELIVERY_UNREAD_ROW = ("  - {root}: NO CHECK of the project's reads what you "
                       "push of it: {why}")

# The test and doc phases' `{starts_line}`: each repo's commit before the
# slice (`_slice_starts`), which a test-fixer the phase's session dispatches
# measures a red against (test-fixer.md rule 4); empty where no phase
# landed with a range on record. `{rows}` is STARTS_ROW per repo.
STARTS_LINE = """\
- Before this slice, the repos it landed in stood at:
{rows}
  A `dev:test-fixer` you dispatch on a red is given its repo's commit: it
  measures the red against that commit before it edits anything.
"""
STARTS_ROW = "  - {root}: `{sha}`"

HOLD_BLOCK = """\
- The plan holds these repos — pushing them is not part of this phase, and
  the driver's push check reports them held rather than asking you for them:
{rows}
  Everything else this slice committed is yours to push, per your procedure
  doc.
"""

# Acceptance's `{push_line}` where the project pushes (`_push_on`): the
# push check its report meets (`_assert_pushed`), which runs when the round
# appended no phase, and its cap (PUSH_NUDGE_CAP). Empty where the project
# never pushes: no check runs there.
PUSH_CHECK_LINE = """\
- When you report and have appended no phase, the driver checks that every
  repo this slice committed to has its base branch on origin. A repo that
  does not is nudged back to this session, at most {cap} times; still
  unpushed after the last nudge, the run stops.
"""

WRAP_UP_PROMPT = """\
Slice {slice_name} is built: its phases are merged and reviewed, and nothing
of it has been pushed yet. Reconcile the slice's close-out report and work
through what it holds for you, so that what goes out next is finished.

Deterministic facts from the driver:
- {close_out_line}
  The other verbs the wrap-up uses, with their arguments:
{close_out_verbs}
- What waits for you, as `worklist` prints it now, what is owed before the
  push and the test phase under it. `list` prints the whole report, which is
  yours to reconcile:
{worklist}
- The repositories this slice touched, the branch your commits go on in
  each, and what you check a fix with there. A repository that is not in
  this list is not yours to change:
{repo_rows}
{diff_block}- Mechanical residue is {residue}.
- The spec repo is {spec_root}. What you commit there — the report's store,
  a criterion you reword, a fold into another slice{spec_prose} — goes on the
  branch that is checked out, staged by name: other sessions share that tree.
{hold_block}- The plan is {plan_path}; the slice folder is {slice_dir}.
- The slice's acceptance criteria are in {verification_path}. They are ruled
  after you, each as it is worded.
- Never push — any repo, any branch. After your hand-back the driver gates
  what you committed, on your branches, and takes it into each repo's base,
  or leaves all of it out. Then the docs are written from it, and the slice
  goes out, unless an entry owed before that is still open.
{philosophy_line}
Write your verdict to {verdict_path}.
"""

# WRAP_UP_PROMPT's `{diff_block}`: the driver hands the wrap-up no diff, and it
# reads those it needs itself, which prints whatever they hold into its
# transcript (REVIEW_DIFF_BLOCK, AIWF-51). `{tool}` is redact_secrets.py.
WRAP_UP_DIFF_BLOCK = """\
- Read a diff through the redactor, which stubs a `kind: Secret`'s data:
  `git -C <repo> diff <range> -- <path> | python3 {tool} --root <repo> <range>`.
  Do not open such a Secret's block in the files themselves (`cat`, `sed -n`,
  `git show`): its values never reach a transcript.
"""
# Follows it where a phase of the slice has a `Never print:` line, with a row
# per repo such a phase landed in.
WRAP_UP_NEVER_PRINT_BLOCK = """\
- plan.md marks these paths never to print, and they are in no list above.
  Hold them out of any diff there, with `-- . <the excludes named here>` in
  place of `-- <path>`. What you need of them comes from commands that print
  none of their content: the stat, counts, names:
{rows}
"""
WRAP_UP_NEVER_PRINT_ROW = "  - {root}: {paths} — `-- . {excludes}`"

# The held repos as the wrap-up's dispatch names them — the rows HOLD_BLOCK
# carries, not its words: those tell the acceptance session that everything
# else is its to push, and the wrap-up pushes nothing.
WRAP_UP_HOLD_BLOCK = """\
- The plan holds these repos (`## Push holds`): they are not yours to
  change, and the driver cut no branch in them:
{rows}
"""

# The event a soft failure of the wrap-up enters. It is labelled without an
# impact, so it sits in the record — never on the wrap-up's own work list, whose
# entries the close-out document then brings the operator as not reached.
WRAP_UP_LEFT_OUT_HEADLINE = "The wrap-up was left out of the landing: {reason}"
WRAP_UP_LEFT_OUT_CONSEQUENCE = (
    "none in this run — what the table gave the wrap-up comes to the operator "
    "in the close-out, said as not reached")
# What the Consequence opens with instead of "none in this run" where an entry
# is still owed before the push or Acceptance (`{ids}`): the run stops on it.
WRAP_UP_LEFT_OUT_OWED = (
    "the run stops on {ids} before anything goes out, owed before that and "
    "unsettled without the wrap-up; ")
# The same event where the wrap-up left commits on its branches:
# it asks to land them, and Agree is a `fix now` the fixes pass makes — the
# commits cherry-picked onto its branch, gated once over them, landed, and
# what the wrap-up wrote to the store brought back. Its Consequence does not
# open with "none": the event comes to the operator (close_out_routes's
# LANDING_ROUTE, on its `left_out` record).
WRAP_UP_LANDING_PROPOSAL = (
    "fix now: land the wrap-up's branches — {branches} — gated once over them")
WRAP_UP_LANDING_CONSEQUENCE = (
    "the wrap-up's fixes stay on branches nobody merges, off the slice's bases, "
    "until they land; what the table gave it comes to you said as reached, not "
    "landed")
WRAP_UP_LANDING_BODY = (
    "Agree lands them in the run's fixes pass: each branch's commits picked "
    "onto a branch of the pass's own, gated once over them with whatever else "
    "was ruled `fix now`, landed and pushed, and what the wrap-up wrote to the "
    "close-out store brought back — over no ruling of yours. A commit that "
    "does not pick cleanly makes this a card request instead.")

# The wrap-up's second dispatch, the fixes pass (`run_loop.py fixes`):
# the first dispatch's facts, with an opening of its own. Every
# entry was ruled `fix now`, so nothing is labelled, vetted or left; the
# record is the driver's, written once the fixes landed.
FIXES_PROMPT = """\
Slice {slice_name} is built and its close-out answered. This is the fixes
pass, the wrap-up's second dispatch (§ The fixes pass): every entry below
was ruled `fix now`, and the ruling decided what to change. Make each fix.

Deterministic facts from the driver:
- {close_out_line}
  The verbs the fixes pass uses, with their arguments:
{close_out_verbs}
- What was ruled `fix now`, as `worklist --fixes` prints it now, the ruled
  change with each:
{worklist}
- The repositories this slice touched, the branch your commits go on in
  each, and what you check a fix with there. A repository that is not in
  this list is not yours to change:
{repo_rows}
{diff_block}- The spec repo is {spec_root}. A fix there — a decision record, a page —
  and the report's store go on the branch that is checked out, staged by
  name: other sessions share that tree.
{made_block}{hold_block}- The plan is {plan_path}; the slice folder is {slice_dir}.
- Strike nothing, and never push — any repo, any branch. After your
  hand-back the driver gates what you committed once over the stack,
  pushes it, follows its build and records each fix with its commit as the
  upstream holds it, or leaves it out and asks a card for every entry.
{philosophy_line}
Write your verdict to {verdict_path}: `fixed`, the entries you committed a
fix for, `cards`, those you took back, and `commits`, every commit you made, in
any repo, oldest first, each as {{"repo": "<its path>", "sha": "<its full sha>"}}.
In a tree that other sessions share nothing else tells your commits from
theirs: one that is not on the list is no fix there, and its entry comes back
as a card.
"""

# FIXES_PROMPT's `{made_block}`: what may be of a session of the pass that a
# stop ended, in a repo other sessions share, where nothing takes it back. Its
# subject is all the driver goes by, so whose it is is for the session to say.
# `{rows}` is a commit each.
FIXES_MADE_BLOCK = """\
- These came into a tree that other sessions share since this pass first began,
  and each names an entry of yours. A session of this pass that a stop ended may
  have made it, or a session of another slice, whose entries have the same ids.
  Read each. Where it is the ruled change, it stands: add what it lacks, and
  list it in `commits` beside your own and its entry in `fixed`. Leave any other
  as it is, and off the list.
{rows}
"""

# A shared code repo's row in FIXES_PROMPT's `{repo_rows}`.
FIXES_SHARED_ROW = ("  - {root} — {base}, the branch that is checked out there, "
                    "staged by name: other sessions share that tree — check: "
                    "{check}")

# The acceptance dispatch's prd line: fixed, unless plan.md's `## Driver
# rulings` authorize prd for named targets.
PRD_LINE = """\
  Running a promotion pipeline is operator-gated — assume one wherever the
  project has more than one stage, unless its deploy-operations doc says
  the stages are separate environments with nothing promoted between them;
  nothing here runs it.\
"""
PRD_RULINGS_LINE = """\
  Running a promotion pipeline is operator-gated — assume one wherever the
  project has more than one stage, unless its deploy-operations doc says
  the stages are separate environments with nothing promoted between them —
  except for these targets, which plan.md's `## Driver rulings` authorize:
  running their promotion pipeline is part of this test phase:
{rows}\
"""

# `{push}` is RULINGS_PUSH where the session pushes, else empty.
RULINGS_BLOCK = """\
- plan.md's `## Driver rulings` waive the driver's test gate for these
  targets — the substitute named is the evidence to cite for each{push}:
{rows}
"""
RULINGS_PUSH = """, and
  where it needs a push, that push is this phase's\
"""

PUSH_NUDGE_PROMPT = """\
The test phase is not done: work this slice committed is not on origin —

{repos}

This is push nudge {nudge} of {cap}: work still unpushed after the last one
stops the run. A reviewed-but-unpushed commit never reaches the deploy it
was meant for.
Push what is owed, in whatever order these repos need,
per your procedure doc's push step — wait for the CI build it names, and redo
any live check the push invalidates. Do not start other work. A commit this
makes — a rebase's, a fix's — goes into `commits` in your verdict file,
{verdict_path}, as well.
"""

# The verdict check's one nudge (`_assert_verdicts`), to the test agent's
# session, whose answer goes on to the push check.
VERDICTS_NUDGE_PROMPT = """\
These acceptance criteria in {verification_path} have no verdict the driver
accepts:

{gaps}

A criterion's `verdict` is `pass` or `fail`, with a `rationale` and at least
one `evidence` entry, or `owed`, with a `rationale`, for a criterion marked
`owed_after` or one that waits for a push your dispatch says is still to come.
Record the verdict your work shows for each, and commit the
file, staged by name. Do not start other work. This is the one nudge: a
criterion still without its verdict after it stops the run.
"""

# The one nudge to a test agent whose clean pass left a criterion `fail`
# (`_settle_failed`). A finding becomes a phase, and a phase needs a Target
# and an outcome, so the session that ruled the criterion makes it: the
# driver could only guess both.
FAILED_CRITERIA_NUDGE_PROMPT = """\
Your round goes on as a clean pass, and {verification_path} rules these
acceptance criteria `fail`:

{failed}

The driver takes no clean pass over a failed criterion: each is a finding,
or its verdict is wrong. Correct one or the other, for each:

- The slice falls short of it: that is a finding, and it clears the
  generation bar whatever else the bar holds back. Append a phase for it to
  {plan_path} (`### P<id> — <title>` + `Target:` line) that names the
  criterion, and answer `findings`. A close-out entry does not stand in for
  the phase: where one describes the gap, `note` the phase on it.
- What fails is outside the slice's work, and no phase could earn it: answer
  `action` where an act outside the run settles it, `blocked` where the
  environment is broken.
- Your work shows it met: its verdict is `pass`, or `owed` where only its
  `owed_after` half is left.
- What it lacks is in a repo your dispatch lists as not pushed yet: its verdict
  is `owed`.
- A ruling in the plan already accepts what it fails on: reword the
  criterion to what the ruling requires and no further, since a reword never
  asks less than the plan does, and rule on that wording, its rationale
  quoting the ruling. Enter the reword in the close-out report.

Commit what you change, staged by name, and write your verdict again to
{verdict_path}. Do not start other work. This is the one nudge: a clean pass
still over a failed criterion after it stops the run.
"""
