#!/usr/bin/env python3
"""The run loop's text: the prompt of every dispatch and nudge, most of the
lines and blocks a prompt is filled with, and what the driver writes into a
review's file and the wrap-up's event in the close-out report.

Role contracts live in the agent definitions; prompts carry only instance
data.

run_loop.py fills most of these, and a step in a module of its own (red_run.py)
takes its own from here and never imports the driver. A name in a comment
below that this file does not define is run_loop.py's: the method that fills
the line, or the cap it states. The plan loop's prompts are its own
(plan_loop.py). What stands in run_loop.py, beside the code it is about: the
sentences the review's funding rule is told in (`review_call`), the line on
waiting that opens every fresh session's prompt (HEADLESS_WAIT_LINE), the two
on its time limit (TIMEOUT_LINE, RESUMED_TIMEOUT_LINE), and the hints that fill
`{gate_hint}` (NOTHING_RAN_HINT, SELECTION_HINT, SPEC_CHECK_HINT). A leaf:
stdlib only, and it imports nothing of the plugin's.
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
The gate for phase P{phase_id} of slice {slice_name} is red (branch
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
# (`measurement_text`).
GATE_MEASUREMENT_LINE = "The driver's measurement: {text}\n"

# EXECUTOR_GATE_FIX_PROMPT's `{fixer}`: what the test-fixer handed back, which
# took the red first.
GATE_FIXER_LINE = ("The test-fixer took this red first and handed it back as "
                   "issues: {summary}. Its verdict is {verdict}.\n")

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
# `{measurement}` is the measurement's sentences, `{listing}` RERUN_LIST_LINE
# over the round's own runs of a list, `{phase_text}` the phase's section and
# `{handover}` the handovers, both indented under their bullet,
# and `{secrets}` the Secret and never-print paragraphs where the phase's
# diff calls for them (`_review_secrets`), indented the same way.
# `{services}` is the executor round's services hint (`_unrun_services_hint`)
# as a bullet of its own, empty where the tree declares none the pod lacks, and
# `{copied}` GATE_COPIED_LINE over the measurement's `copied` the same way,
# empty where nothing was copied. `{measured_base}` is the commit before
# `{before}`, the phase's work or, in a red phase, the slice (`_red_base`).
# The rules it cites are the test-fixer's own.
GATE_FIXER_PROMPT = """\
The gate for phase P{phase_id} of slice {slice_name} is red, and you take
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
# another (`delivery.owes`).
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
finding, and the re-validation your procedure doc orders after a rebase
still applies: a rebase produces a tree nothing has run against. One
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
# claim narrows.
SWEEP_EVERY_ROW = "Every row that ran"
SWEEP_EVERY_UNRULED_ROW = "Every row that ran and no ruling covers"
SWEEP_EVERY_UNMARKED_ROW = ("Every row that ran, but those a ruling covers or "
                            "marked noted,")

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
The full test run of slice {slice_name}, the driver's run of every suite once
the plan's phases have merged, is red on one suite, and you take it first."""
FIXER_RUN_WENT = ("`{command}`, run in {root} on {base_branch}, went red, and "
                  "{again}. What the\n  runs left, copied before anything "
                  "else ran:")
FIXER_RUN_UNSETTLED = """\
A red you leave unsettled as `before_slice` goes into the slice's close-out
report as a card request, and the run goes on without it. One you leave
`unplaced` goes where the driver's own runs put it: a phase where that is in the
slice, the same card request where it is not or they do not say."""
FIXER_RUN_AFTER = ("The driver runs\neverything again on your commit, so do "
                   "not run `{command}` whole yourself")

# `{mine}`: what becomes of a red the round hands back as this slice's bug. A
# phase of the slice; but of Delivery's gate, the operator is asked first.
FIXER_MINE_PHASE = ("The driver appends a phase for it, with\n  your summary in "
                    "its brief.")
FIXER_MINE_ASKED = ("The operator is asked what becomes\n  of it, with your "
                    "summary in front of them.")

# In a red of Delivery's gate, the driver's run right before the push over what
# the slice committed since its full test run (delivery.py).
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
Once this phase has merged the driver runs every suite again, and a command of
the section still red there goes to the operator, not to a second phase."""
RED_FIX_AFTER_DELIVERY = """\
Once this phase has merged it is reviewed, and the driver gates, pushes and
builds the slice again. A command of the section still red then goes to the
operator, not to a second phase."""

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
{starts_line}{met_block}{origin_line}{hold_block}{push_line}{delivered_block}{rulings_block}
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
- A doc edit in the spec repo, {spec_root}, is checked with the plugin's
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
# take_origin` is off. The project's procedure orders a rebase and a gate after
# it, and this says where they are owed. `{origin}` is origin's commit,
# `{behind}` the commits the base lacked.
#
# Where the driver took origin: `{how}` is ORIGIN_TAKEN_HOW's, `{swept}` one
# of the two below, by whether the full test run covers the repo.
TEST_ORIGIN_TAKEN = """\
- {root}: origin/{base} had moved on by {behind} commit(s), and before this
  session the driver {how} at `{origin}`{swept}.
"""
TEST_ORIGIN_SWEPT = """ and
  ran the gate sweep below on the result, so the rebase there and the gate
  after it that your procedure doc orders are owed only where origin has moved
  since\
"""
TEST_ORIGIN_UNSWEPT = """, so
  the rebase there that your procedure doc orders is owed only where origin
  has moved since; no gate sweep covers that repo, so its gate is still
  yours\
"""
# Where it left origin's commits out: `{why}` as its log says it.
TEST_ORIGIN_LEFT = """\
- {root}: origin/{base} holds {behind} commit(s) the local {base} lacks, up to
  `{origin}`, and the driver left them out: {why}. The rebase there that your
  procedure doc orders is yours, and so is the gate after it.
"""

# Acceptance's `{delivered_block}` where the driver delivered the slice
# (delivery.py): `{first}` DELIVERED_FAILED where a rollout failed, else empty,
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
# open with "none": the event comes to the operator (close_out's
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
