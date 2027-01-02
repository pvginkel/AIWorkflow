#!/usr/bin/env python3
"""The run loop's text: the prompt of every dispatch and nudge, most of the
lines and blocks a prompt is filled with, and what the driver writes into a
review's file and the wrap-up's event in the close-out report.

It stands in three files. Here is what a dispatch of any role carries, a
phase's own dispatches, the slice review's, and what the driver says to a
session that ended short of what it owed or is taken up again. In
sweep_prompts.py is the full test run's: its report, and the dispatches on a
red of it, of Delivery's gate and of a build. In tail_prompts.py is that of the
steps after the slice review: the wrap-up, the docs, Delivery as Acceptance is
told of it, Acceptance, and the fixes pass.

Role contracts live in the agent definitions; prompts carry only instance
data.

The classes that `RunLoop` is made of (run_loop.py) fill most of these, and a
step in a module that takes the loop (red_run.py) takes its own from here. A
name in a comment of the three that none of them defines is the driver's: the
method that fills the line, a function that words it, or the cap it states. The
plan loop's prompts are its own (planning_prompts.py). What stands beside the
code it is about: in review_funding.py, the sentences the review's funding rule
is told in (`review_call`); in gate_commands.py, the hints that fill `{gate_hint}`
(NOTHING_RAN_HINT, SELECTION_HINT, SPEC_CHECK_HINT); in kc_session.py, the line
on waiting that opens every fresh session's prompt (HEADLESS_WAIT_LINE) and the
two on its time limit (TIMEOUT_LINE, RESUMED_TIMEOUT_LINE). Each of the three
is a leaf: stdlib only, and it imports nothing of the plugin's.
"""

from pathlib import Path

EXECUTOR_PROMPT = """\
Execute phase P{phase_id} of slice {slice_name}: implement exactly that
phase. Its Target is {target}; work on branch {branch}, which is checked
out{where}. The repo is truth for current state, the plan for intent.

The plan is digested below — your phase whole and everything settled
around it, from the plan as it stands. The plan itself is {plan_path}: edit
it there (your done-record, later phases your work changes) and open it for
what the digest points at — an attachment, a later phase's text — rather
than re-reading it whole.

Run the tests your phase's change touches; the driver gates the phase
after you hand back{gate_hint}.

When done:
- Write the handover into your verdict: each behaviour you changed on
  purpose, with the plan line that asks for it, and each existing test you
  expect that change to break.
- Append the phase's done-record in the plan, under the phase's own heading
  (never a new `###` heading), in the plan template's two-part shape: the
  `**Done (P{phase_id}).**` paragraph and its `Later phases:` list first,
  then the record. Edit later phases your work changes, in place.
- Commit everything: code on the branch; the plan edit in the specs repo,
  staged by name (shared working tree).
- Write your verdict to {verdict_path}.
{pointers}"""

# Carried by every dispatch to the code-writer and the code-reviewer, by the
# plan loop's, and by those whose commits a review reads late or never: the
# wrap-up's, the fixes pass's, Acceptance's and both test-fixers'
# (GATE_FIXER_PROMPT, SWEEP_FIXER_PROMPT). The project's change-discipline doc
# lives at a path only the config knows, and code-writer's "delete, don't
# tombstone" rule defers to it by name.
PHILOSOPHY_LINE = """
This project's change-discipline doc is {philosophy} — its rules bind this
work.
"""

# Carried by every code-writer dispatch while the stage repo's `.aiworkflowrc`
# sets a `[refactor]` table, read at the dispatch (`_limit_line`). Guidance
# for the files the writer creates: nothing fails a phase over it, and a file
# that lands over the limit anyway is Refactoring's (`_split_step`).
LIMIT_LINE = """
A file you create stays within {max_lines:,} lines, this project's line limit
(`.aiworkflowrc`'s `[refactor]` table): where one would run longer, write it
as two or more along its seams.
"""

# Carried by every dispatch: where the slice's close-out report is and that
# close_out.py is the only way to write to it (close_out.dispatch_line — one
# sentence, shared with the plan loop). The agent registers hold the rule
# (out-of-scope observations go there, append only), the tool mints the
# shape — the prompt carries the path and the tool, once.
CLOSE_OUT_LINE = """
{dispatch_line}
"""

# Carried by a dispatch whose plan text names a skill (resolve_skills): the
# role has no Skill tool, so it is pointed at the installed file — the
# version an interactive session would load, never a search of the cache.
# The plan loop's dispatches carry it for the slice, the run loop's for the
# phase — its executor and fix rounds — and for the phases a slice review
# reads.
SKILL_LINE = """
Skills {whose} names. This session has no Skill tool: each skill is the
file named here — read it before the work it governs.
{rows}
"""


def skill_line(skills: list[tuple[str, Path | None]], whose: str) -> str:
    """SKILL_LINE over resolve_skills' answer — empty when it named none, so
    a dispatch with no skill is the prompt it always was."""
    if not skills:
        return ""
    rows = [f"- `{name}`: {path}" if path else
            f"- `{name}`: the installed {name.split(':', 1)[0]} plugin has "
            "no such skill — work without it, and do not search for it."
            for name, path in skills]
    return SKILL_LINE.format(whose=whose, rows="\n".join(rows))


def skills_named(skills: list[tuple[str, Path | None]]) -> str:
    """The driver's log line for the skills a dispatch was pointed at."""
    return "skills named — " + ", ".join(
        name if path else f"{name} (not installed)" for name, path in skills)


# Carried by every executor dispatch whose target a gate ruling covers: the
# driver runs no gate there, and the writer's own `kc project test` may be
# red for the reason the operator ruled on.
GATE_WAIVED_NOTE = """
The driver's test gate for {target} is waived by the operator's ruling in
plan.md's `## Driver rulings` (substitute: {substitute} — {why}): a red
`kc project test` there is not this phase's to fix. Cite the substitute's
result in your done-record where you can reach it; where it needs a push,
the test phase cites it.
"""

# Carried by a phase's first code-writer dispatch after a resume set a dead
# round's uncommitted work aside (`_set_aside`, AIWF-58), one sentence per
# record. The round may have written its done-record and died before its
# commit, so the plan can describe work the tree no longer holds.
SET_ASIDE_LINE = """
{records} Take what you can use from what was set aside; none of it is in
the tree's tracked files now. A dead round's done-record in plan.md, if it
wrote one, may describe the patch rather than the tree.
"""


def set_aside_line(records: list[dict]) -> str:
    """SET_ASIDE_LINE over a phase's `set_aside` records."""
    sentences = []
    for rec in records:
        n = rec["files"]
        untracked = (f", and `{rec['untracked']}` holds copies of its {n} "
                     f"untracked file{'' if n == 1 else 's'} — those files "
                     "are still in the tree" if rec["untracked"] else "")
        who = (f"The test-fixer of gate-fix round {rec['round']}"
               if rec.get("by") == "test-fixer"
               else f"Code-writer round {rec['round']}")
        sentences.append(
            f"{who} of this phase died with "
            "uncommitted work, and the resume set it aside before resetting "
            f"the branch to its last commit: `{rec['patch']}` is its `git "
            f"diff HEAD`{untracked}.")
    return SET_ASIDE_LINE.format(records=" ".join(sentences))


# Carried by every code-writer dispatch of a phase whose target's
# `origin/<base>` holds commits the local base lacks once the driver has
# fetched it and, on a fresh phase, taken what it could (`_sync_base`): the
# bases diverged and the driver did not take origin (`_take_origin` says
# why), the fast-forward was skipped, or a resume finds origin moved since
# the cut. The writer is told.
ORIGIN_AHEAD_LINE = """
origin/{base} is {ahead} commit(s) ahead of the local {base} this phase's
branch was cut from{own}; {touches}. The driver has neither merged nor
rebased.
"""

# Carried by every code-writer dispatch of a phase whose fresh start took a
# diverged origin into the base before the branch was cut (`_take_origin`,
# AIWF-140): the gate now runs the slice's earlier phases over origin's
# commits, a tree no gate has seen.
ORIGIN_TAKEN_LINE = """
At this phase's start origin/{base} held {behind} commit(s) the local {base}
lacked, and {base} held {own} of its own that origin lacked: the driver
{how}, and cut this phase's branch from the result. A red in code this phase
did not touch may come from that.
"""

# ORIGIN_TAKEN_LINE's `{how}`, by how `_take_origin` took origin.
ORIGIN_TAKEN_HOW = {"rebased": "rebased {base} onto origin/{base}",
                    "merged": "merged origin/{base} into {base}"}

# Closes ORIGIN_TAKEN_LINE where origin came in over migrations the slice
# added (`_slice_migrations`): the phase's gate owes the project's migration
# check whatever its own diff adds. `{migrations}` is the slice's, ticked.
ORIGIN_TAKEN_MIGRATIONS = """\
Origin's commits came in alongside the slice's own migrations
({migrations}), so this phase's gate closes with the project's migration
check even if this phase adds none, and a red there is this phase's to make
green.
"""

# `{red_cmds}` is every gate command that went red, each in backticks: a
# component Target's gate also runs each component its diff touches (AIWF-91),
# and the red may be one of those rather than the Target's own.
# `{measurement}` is the driver's measurement of the red (GATE_MEASUREMENT_LINE)
# and `{fixer}` the test-fixer's hand-back (GATE_FIXER_LINE), empty where no
# fixer ran: a round reattached over a phase begun on an older plugin.
# `{copied}` is GATE_COPIED_LINE over the measurement's `copied`, empty where
# nothing was copied or the round has no measurement recording it.
EXECUTOR_GATE_FIX_PROMPT = """\
The gate for phase P{phase_id} of slice {slice_name} went red (branch
{branch}). This is gate-fix round {round} of {cap}: a gate still red after
round {cap} stops the run. The plan: {plan_path}, digested below.

The gate went red on {red_cmds}; its output is in {gate_log}. Each command is
fail-fast and terse, so its output ends at its first failing statement — there
may be more behind it. The phase's work so far is git diff
{merge_base}..HEAD{where}.
{measurement}{fixer}{copied}
Make the gate green without weakening what it checks. Run the failing tests
and the tests your fix touches; the driver gates again after you hand
back{gate_hint}. Commit your fixes, update the phase's done-record if what
landed changed, then write your verdict, with its handover, to {verdict_path}.
{pointers}"""

# EXECUTOR_GATE_FIX_PROMPT's `{measurement}`: the measurement's sentences
# (`measurement_told`).
GATE_MEASUREMENT_LINE = "The driver's measurement: {text}\n"

# EXECUTOR_GATE_FIX_PROMPT's `{fixer}`: what the test-fixer handed back, which
# took the red first.
GATE_FIXER_LINE = ("The test-fixer took this red first and handed it back as "
                   "issues: {summary}. Its verdict is {verdict}.\n")

# What both gate-fix prompts' measurement ends on where the run was stopped
# before the red was fixed, and the gate of the resume is green on the tree that
# was measured (`measurement_told`, AIWF-448). `{log}` is that gate's output.
GATE_RESUMED_LINE = (" The run was then stopped before this red was fixed. As it "
                     "was resumed, the gate came to GREEN on the same tree "
                     "(its output: {log}): the red comes and goes there, a "
                     "flake that was found, and the phase does not merge "
                     "before it is dealt with. That green is no fix: take the "
                     "red as it was measured.")

# The gate-fix prompts' line naming what the red gate's suites left in their
# `test-results/` (AIWF-238), copied by the driver before anything ran them
# again: every later run — the measurement's own, the test-fixer's — empties
# that folder. `{paths}` is the measurement's `copied`, comma-joined.
GATE_COPIED_LINE = ("What the red suites left in their test-results/ folders "
                    "was copied before anything ran them again: {paths}. "
                    "Every later run empties test-results/; the copies stay.")

# The bullet of both of the driver's test-fixer dispatches
# (GATE_FIXER_PROMPT, SWEEP_FIXER_PROMPT) that says how to
# run a list of tests, where the driver ran one of the red command itself and
# it measured (`rerun_list_line`), so that the fixer's repeats are the
# project's own and not the whole suite. `{runs}` is each such command with
# the variable, `{verb}` `runs` or `each run`, `{cwd}` the directory they run
# from and `{lists}` the driver's file, or files, each with its command.
RERUN_LIST_LINE = """
- {runs}, run from {cwd}, {verb} only the tests named in `<file>`, repeated on
  one process. The driver's own list is {lists}. A list of yours is written the
  same way: one name a line, as that file has them."""

# The test-fixer's dispatch on a red phase gate, before any executor round:
# it takes the red the driver measured (`_measure_red`), the phase's own
# section and the code-writer's handovers (`handover_text`), so that a test
# the phase's change broke on purpose is told from one it broke by mistake.
# `{measurement}` is the measurement's sentences (`measurement_told`),
# `{listing}` RERUN_LIST_LINE over the round's own runs of a list,
# `{phase_text}` the phase's section and `{handover}` the handovers, both
# indented under their bullet, and `{secrets}` the Secret and never-print
# paragraphs where the phase's diff calls for them (`_review_secrets`),
# indented the same way.
# `{services}` is the executor round's services hint (`_unrun_services_hint`)
# as a bullet of its own, empty where the tree declares none the pod lacks, and
# `{copied}` GATE_COPIED_LINE over the measurement's `copied` the same way,
# empty where nothing was copied. `{measured_base}` is the commit before
# `{before}`, the phase's work or, in a red phase, the slice (`_red_base`).
# The rules it cites are the test-fixer's own.
GATE_FIXER_PROMPT = """\
The gate for phase P{phase_id} of slice {slice_name} went red, and you take
it first (branch {branch}{where}). This is gate-fix round {round} of {cap}:
a gate still red after round {cap} stops the run. The plan: {plan_path}.

- The gate went red on {red_cmds}; its output is in {gate_log}. Each command
  is fail-fast and terse, so its output ends at its first failing statement.{services}{copied}
- The driver's measurement: {measurement}{listing}
- The phase's section of the plan:
{phase_text}
- The code-writer's handover — each behaviour it changed on purpose, with
  the plan line that asks for it, and the existing tests it expected that to
  break:
{handover}
- The phase's work is git diff {merge_base}..HEAD{where}.{secrets}
- The commit before {before} is {measured_base}: the base your rule 4
  measures against.

Commit on {branch}, and nowhere else. The driver gates again after you hand
back, so do not run {red_cmds} whole yourself: the failing tests repeated
green is your fix holding, and a red lint or check run over what it flagged.
An existing test's expectation changes only on a plan line (rule 5); a
behaviour the handover names with its plan line is that line,
which you quote. Write your verdict to {verdict_path}.
{philosophy_line}
Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you. The verdict is JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "summary": "<what you measured, what you fixed and committed, or the escalation>",
    "commits": [{{"repo": "{root}",
                 "sha": "<the full sha of each commit you made, oldest first>"}}],
    "debrief": "<your debrief>"}}
`clean` only with your fix committed on {branch}; `issues` hands the red to
the code-writer, with your summary as its brief. `commits` is `[]` where you
committed nothing, and lists one you leave behind an `issues` too: the driver
takes that back as yours, and keeps any other as somebody else's.
"""

# Where a phase has no handover on record from a code-writer round, the
# test-fixer reads this in its place (`handover_text`).
NO_HANDOVER = "(the code-writer gave no handover)"

# The writer's dispatch in a fix phase the driver appended for a slice
# review's funded findings, one phase per Target (`_append_fix_phases`): the
# phase's first round, gated and merged like any phase's. `{resolves}` names
# the findings it is funded for (`writer_resolves`) and `{round_line}` the
# cap it runs under (`writer_round_line`).
EXECUTOR_REVIEW_FIX_PROMPT = """\
Execute phase P{phase_id} of slice {slice_name}: the driver appended it for
the findings of slice review {review} that land in {target}. {round_line}
The plan: {plan_path}, digested below. Work on branch {branch}{where}, cut
from the base the slice's phases merged into.

Read {review_path} and resolve {resolves}.{raised_line} The reviewer describes problems;
the fix design is yours. Resolve each finding failure-first. If its anchor
is executable — a failing test, a repro trace, analyzer output — witness the
failure before changing code: write the failing test or run the claimed
repro. Witnessed, fix it; the witnessing test rides your commit as the
regression test. If you cannot make it fail, the finding is refuted: change
no code for it and report it in your verdict's `refuted` list — its id plus
one line of evidence, what you ran or wrote and why it cannot fail. The loop
records the refutation; do not argue it in prose. Findings anchored by
inspection — a requirement contradiction, a coverage gap — have no failure
to witness: check the cited requirement and resolve them directly.
Findings tagged advisory are not yours to fix: they stay in the review file
and the close-out report. An advisory fixed here widens the next review to
everything the fix touched and breeds its own findings — comment fixes
especially. Leave them. The
plan's phases carry the slice's intent; earlier reviews sit next to this
one — check them before re-deciding anything. For a finding about prose the
default fix is deleting or narrowing the claim, not rewording it — a fix
that grows the text is suspect. Run the tests your fixes touch; the driver
gates after you hand back{gate_hint}. Commit your fixes, append this phase's
done-record, then write your verdict, with its handover, to {verdict_path}.
{pointers}"""

# Appended by the driver to a review's file when the fix phases after it
# refuted findings, so the next review reads the refutation where it reads
# the findings — one record, never relitigated.
REFUTATION_TAG = """

## Refuted findings (fix phase P{phase_id} after review {review})

The fix phase witnessed each of these findings' claimed failures and could
not make them fail. They are refuted — settled by that evidence and
recorded in the close-out report with the refutation attached; they fund no
further work:

{entries}
"""

# The same, after the driver itself stopped the run on this review
# (`review_call`'s `ask`) and the operator funded one further fix round.
REVIEW_QUESTION_TAG = """

## Operator ruling (post-review-{review} question)

The run stopped after this review to ask the operator: {why}

The operator funded one further fix round. Their ruling is in the plan doc's
requirements/rulings section — living text, authoritative. Read it there and
implement it as part of resolving this review.
"""

# The slice review's dispatch (`_slice_review`): round 1 of a cycle reads
# every phase no review has read yet — the whole slice the first time —
# from the diff files the driver wrote (`_write_review_diffs`). `{context}`
# says what an earlier review already read, empty at the slice's first.
REVIEWER_PROMPT = """\
Review what slice {slice_name}'s phases shipped: {subject}.{context}

{round_line}

The requirements are {plan_path} — each phase's section for its outcome and
constraints, and its requirements/rulings section, authoritative on intent —
plus the slice's acceptance criteria in {verification_path} and each repo's
conventions. Judge outcomes, not approach. The test phase verifies the
slice end to end and the doc phase brings prose docs up to date from the
shipped diff, both after you, so their absence is not a finding; a doc
change that is a phase's outcome is reviewed like any other.

{diff_block}{sweep_block}

{target_line}
{philosophy_line}{skill_line}{close_out_line}
Write your review to {review_path} and your verdict to {verdict_path}.
"""

# A later round of the cycle: the fix phases landed since the review before
# it are its subject, the rest of the slice its context.
REVIEWER_DELTA_PROMPT = """\
Re-review slice {slice_name}: review {prev} found issues ({prev_review}),
and the driver appended fix phases for them. What they shipped — {subject}
— is this round's subject; the rest of the slice was reviewed already and
is context, not re-review scope.

{round_line}

Verify that {verify} actually resolved — re-open the code, do not take the
fix phase's word — and review the fix commits themselves for new problems,
including interactions with the code they touch. Advisory findings left
unfixed are the protocol working, not a gap — they are in the review file
and the close-out report; do not re-report them.{unfunded_line}
A finding a fix phase refuted — witnessed as unable to fail, per the
refutation record appended to the prior review — is settled by that
evidence: do not re-raise it unless a fix commit invalidates the
refutation. Ground the prior review already proved stays proved: re-derive
a premise (live system state, another repo's behavior) only where a fix
commit touches it. The requirements are unchanged: {plan_path} and the
acceptance criteria in {verification_path}.

{diff_block}{sweep_block}

{target_line}
{philosophy_line}{skill_line}{close_out_line}
Write your review to {review_path} and your verdict to {verdict_path}.
"""

# REVIEWER_PROMPT's `{context}` from the slice's second review on: what the
# reviews before this one read.
REVIEW_CONTEXT_LINE = (" The slice's other phases ({reviewed}) were reviewed "
                       "already; they are context, not review scope.")

# The diff a slice review reads, as the driver wrote it (AIWF-51: a range
# handed over as a bare `git diff` printed every removed CA key and password
# into the reviewer's transcript before it knew what the diff held). `{rows}`
# is one line per repo file, then a line per phase, commit outside a Target or
# commit of the run's own rounds the driver could not diff, `{held_out}` the
# never-print
# clause where a phase of the subject, or one that landed in a repo whose file
# has the closing section, has a `Never print:` line, and `{own_commits}`
# REVIEW_OWN_COMMITS, empty where the review is handed no such commit.
REVIEW_DIFF_BLOCK = """\
The driver wrote the diff out, one file per repo and a section per phase —
`git diff --stat`, then the phase's own diff over the range it landed, and
one per commit it made outside its Target, in the file of the repo it is in —
with every line
inside a `kind: Secret`'s `data:` or `stringData:` replaced by a
`[Secret <name>: N data lines]` stub{held_out}:

{rows}
{own_commits}
Read the diff from those files rather than running `git diff` over the
ranges, and do not open a Secret's block in the files themselves (`cat`,
`sed -n`, `git show`): its values never reach a transcript. A hunk's wider
context comes through the redactor:
`git -C <repo> diff -U<n> <range> -- <path> | python3 {tool} --root <repo> <range>`.
A row naming a commit of a phase's, or a `Review:` line, the driver could not
diff is yours to settle: find the phase's commit (`git -C <repo> log`), review
it, and say in your review which you took. A commit outside a phase's Target
that a done-record names and no section holds is settled the same way.

"""

# REVIEW_DIFF_BLOCK's `{held_out}`: the paths the subject's phases mark never
# to print, held out of the files.
REVIEW_HELD_OUT = """, and these paths, which plan.md marks never to print,
held out of it: {paths}. What the review needs of those comes from commands
that print none of their content — the stat, counts, names — and the context
command below holds them out too, with `-- . {excludes}` in place of
`-- <path>` in their repo"""

# REVIEW_DIFF_BLOCK's `{own_commits}`, with no placeholder of its own: what the
# section that closes a repo's file holds (`_own_commits_section`), and the row
# of such a commit the driver could not diff. No phase's range carries these
# commits, the test-fixer's on a sweep's red before the first review among
# them, which changes what a test asserts.
REVIEW_OWN_COMMITS = """
A repo's file may close with a section of the run's own commits: those a
round outside every phase made on the base branch, named in its row as
`acceptance r<n>`, `test-fixer r<n>` or `wrap-up`, each block headed by
the commit and its maker. No review has read them, and they are this review's
to judge as the phases' work is. A test-fixer's commit changes what an
existing test asserts: hold each such change against the plan line it rests
on.
"""

# A row of the review's files and of the doc phase's for a section that comes
# out empty because everything it changed is held out of it.
HELD_WHOLE_ROW = ("- {repo} — {what}: git diff {base}..{head} changes nothing "
                  "but paths that plan.md marks never to print, so no file "
                  "above has it")

# A row of REVIEW_DIFF_BLOCK for a phase that changed nothing, in its Target
# or outside it: either its work is elsewhere or it delivered
# nothing (an Ansible phase's work once sat in 13 scratch clones while its
# Target's range was empty). A fix phase that refuted every finding it was
# funded for changes nothing by design and gets no such row.
REVIEW_EMPTY_ROW = ("- P{phase_id}: changed nothing in {target} and has no "
                    "commit outside it on record — report it: either its work "
                    "is somewhere else (find it and name where) or it "
                    "delivered nothing toward its outcome")

# That row for a red phase (red_run.py), which changes nothing by design where
# its red did not come for its writer: no review runs before the full test run
# after it, which may have passed, or be red still and noted or accepted.
REVIEW_RED_EMPTY_ROW = ("- P{phase_id}: changed nothing — the red of the full "
                        "test run it was appended for did not come for its "
                        "writer. Its command's row in the full test run's "
                        "report below is from a run made after it")

# Closes the sweep block where the subject has commits in repos the sweep
# did not run in — a `Review:` file's clones (AIWF-37: slice 036's reviewer
# was told GREEN about a suite its phase never touched, and nothing about
# the thirteen clones it had committed into).
REVIEW_UNSWEPT_LINE = """\
The sweep ran in the slice's Target repos alone: the driver ran no suite in
{clones}, so their test state is unverified by the driver — say so in your
review where it bears on a finding, and probe it with targeted runs.\
"""

# The nudge to a slice reviewer whose funded findings name no Target the
# driver can route (`_settle_targets`).
REVIEW_TARGET_NUDGE = """\
Your verdict's findings {ids} name no Target of the phases you reviewed,
so the driver cannot append the fix phase for them. Set each one's `target`
to the `Target:` of the phase whose work it is about — one of {targets},
as the plan writes it — and write the verdict again to {verdict_path}.
Change nothing else.\
"""

# What a slice review's finding names, for the driver to route it to a fix
# phase (`_route`).
REVIEW_TARGET_LINE = """\
Name each finding's Target in the verdict's `target`: the `Target:` of the
phase whose work it is about, as the plan writes it — here {targets}. The
driver appends one fix phase per Target for the findings it funds.\
"""

# The test-fixer on a red phase gate reads the phase's diff, and on a sweep's
# red the slice's in that repo; it is handed either redacted, with the
# phases' never-print paths held out (`_review_secrets`, AIWF-51).
REVIEW_SECRETS_NOTE = """\
This range changes `kind: Secret` data, so the driver wrote it out with
that data stubbed: {path} holds `git diff --stat` and then the diff for
{ranges}, every line inside a Secret's `data:` or `stringData:` replaced by
a `[Secret <name>: N data lines]` stub{held_out}. Read the diff from that
file instead of running `git diff`, and do not open those Secrets' blocks
in the files themselves (`cat`, `sed -n`, `git show`): their values never
reach a transcript. A hunk's wider context comes through the redactor:
`git -C {root} diff -U<n> <range> -- <path> | python3 {tool} --root {root} <range>`.

"""

# A phase's `Never print:` line (AIWF-51): paths the plan says never reach a
# transcript, and the diff commands' safe shape over them.
NEVER_PRINT_NOTE = """\
plan.md marks {paths} never to print. Run
`git -C {root} diff --stat <range>` first; then read the diff only filtered,
those paths held out and the rest piped through the redactor:
`git -C {root} diff <range> -- . {excludes} | python3 {tool} --root {root} <range>`,
where `<range>` is {ranges}. What you need of those paths comes from
commands that print none of their content: the stat, counts, names.

"""

PLAN_DOC_NUDGE_PROMPT = """\
Your session's edit left the plan doc unparseable for the driver. Fix the
plan doc now — {plan_path} — and commit the fix (specs repo, staged by
name). Do not start other work. The problems:

{problems}

The rules: phases are `### P<id> — <title>` headings (id [A-Za-z0-9]+,
unique; every other heading level is fine, but `###` is reserved for
phases); every unfinished phase opens with a `Target:` line naming a
`kc project list` component, a sibling repo path or `github:<owner>/<repo>`;
done-records go under the phase's own heading without new `###`s; only the
driver writes `✅ DONE` stamps.
"""

VERDICT_NUDGE_PROMPT = """\
Your session ended without writing a valid verdict file. Do not start new
work: if any of your work is uncommitted, commit it, then write your verdict
now to {verdict_path} as JSON ({{"outcome": "...", "summary": "..."}}{outcomes}).
"""

LOST_WAIT_PROMPT = """\
Your session ended while it was waiting on background work — a sub-agent or
a backgrounded command — and that work's report was lost with the process:
the harness reports the task stopped with no completion record. The task ran
to its end or near it, and its transcript is saved. Recover its result rather
than guessing at it: resume the sub-agent with SendMessage and ask for its
report, read a command's output file, check the tree for what already landed;
re-dispatch only what cannot be recovered. None of that is new work. Then
finish from where you were — complete the phase, commit, and write your
verdict to {verdict_path} as JSON ({{"outcome": "...", "summary": "..."}}{outcomes}).
"""

COMMIT_NUDGE_PROMPT = """\
Your session ended leaving uncommitted changes in the working tree {root}.
Commit the work that belongs to this phase now (stage deliberately; drop
anything that should not be kept). Do not start new work. Where the `commits` of
your verdict file take a commit on this branch, add this one.
"""

REATTACH_PROMPT = """\
Your session was interrupted mid-run (the driver process died — host
restart, quota stop, or similar). The interruption came from outside and
is not an outcome of your work: what your transcript and the working tree
already hold stands — carry on from it, and never report `blocked` for
having been stopped. {tree} Reassess
where you were (git status, git log, the plan), finish your work, commit
it, then write your verdict to {verdict_path}.
"""

# Its `{tree}`: as the driver finds it, or without what it put aside, since a
# driver that was killed could not tell the session's own from somebody's edit.
REATTACH_TREE = "The working tree is exactly as you left it."
REATTACH_ASIDE = """\
What was uncommitted in the working tree is out of it now, since nobody could
tell whether it was your own half-done work or an edit that somebody made while
you were stopped:{rows}
Bring back what your transcript shows to be yours, and leave the rest where it
is: it is another's.
"""

# Behind it where the plan holds phases it did not when the session was
# dispatched: a test agent that is not told finds the same gap and appends it
# once more.
REATTACH_GAINED = """
The plan holds phases it did not hold when you were dispatched: {phases}.
But for what you appended yourself, they were added while you were stopped.
The driver runs each of them: append none of it again.
"""
