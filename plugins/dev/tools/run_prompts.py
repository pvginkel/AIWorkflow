#!/usr/bin/env python3
"""The run loop's text: the prompt of every dispatch and nudge, the lines and
blocks a prompt is filled with, and what the driver writes into a review's
file and the wrap-up's event in the close-out report.

Role contracts live in the agent definitions; prompts carry only instance
data. Consults run bare, so their prompt is the protocol.

run_loop.py fills these and re-exports them, so that a step in a module of its
own takes its text from here and never imports the driver. A name in a comment
below that this file does not define is run_loop.py's: the method that fills
the line, or the cap it states. The plan loop's prompts are its own
(plan_loop.py), and the sentences the review's funding rule is told in stand
beside that rule in run_loop.py (`review_call`). A leaf: stdlib only, and it
imports nothing of the plugin's.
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

# Carried by every dispatch that writes or reviews code. The project's
# change-discipline doc lives at a path only the config knows, and
# code-writer's "delete, don't tombstone" rule defers to it by name.
PHILOSOPHY_LINE = """
This project's change-discipline doc is {philosophy} — its rules bind this
work.
"""

# Carried by every code-writer dispatch while the stage repo's `.aiworkflowrc`
# sets a `[refactor]` table, read at the dispatch (`_limit_line`). Guidance
# for the files the writer creates: nothing fails a phase over it, and a file
# that lands over the limit anyway is the split step's (`_split_step`).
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
the test phase owns it.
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

# The bullet of all three of the driver's test-fixer dispatches
# (GATE_FIXER_PROMPT, SWEEP_FIXER_PROMPT, FLAKE_FIX_PROMPT) that says how to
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
# empty where nothing was copied. The rules it cites are the test-fixer's own.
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
- The commit before the phase's work is {merge_base}: the base your rule 4
  measures against.

Commit on {branch}, and nowhere else. The driver gates again after you hand
back, so do not run {red_cmds} whole yourself: the failing tests repeated
green is your fix holding, and a red lint or check run over what it flagged.
An existing test's expectation changes only on a plan line (rule 5); a
behaviour the handover names with its plan line is that line,
which you quote. Write your verdict to {verdict_path}.

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you. The verdict is JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "summary": "<what you measured, what you fixed and committed, or the escalation>",
    "debrief": "<your debrief>"}}
`clean` only with your fix committed on {branch}; `issues` hands the red to
the code-writer, with your summary as its brief.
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
and the close-out report, and the residue rider mops up the mechanical ones.
An advisory fixed here widens the next review to everything the fix touched
and breeds its own findings — comment fixes especially. Leave them. The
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
# is one line per repo file, then a line per phase, ledger commit or commit of
# the run's own rounds the driver could not diff, `{held_out}` the never-print
# clause where a phase of the subject, or one that landed in a repo whose file
# has the closing section, has a `Never print:` line, and `{own_commits}`
# REVIEW_OWN_COMMITS, empty where the review is handed no such commit.
REVIEW_DIFF_BLOCK = """\
The driver wrote the diff out, one file per repo and a section per phase —
`git diff --stat`, then the phase's own diff over the range it landed, and
the commits its `Review:` file names outside its Target — with every line
inside a `kind: Secret`'s `data:` or `stringData:` replaced by a
`[Secret <name>: N data lines]` stub{held_out}:

{rows}
{own_commits}
Read the diff from those files rather than running `git diff` over the
ranges, and do not open a Secret's block in the files themselves (`cat`,
`sed -n`, `git show`): its values never reach a transcript. A hunk's wider
context comes through the redactor:
`git -C <repo> diff -U<n> <range> -- <path> | python3 {tool} --root <repo> <range>`.
A row naming a `Review:` line the driver could not diff is yours to settle:
find the phase's commit (`git -C <clone> log`), review it, and say in your
review which you took.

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
`consult <n>`, `test phase r<n>` or `test-fixer r<n>`, each block headed by
the commit and its maker. No review has read them, and they are this review's
to judge as the phases' work is. A test-fixer's commit changes what an
existing test asserts: hold each such change against the plan line it rests
on.
"""

# A row of REVIEW_DIFF_BLOCK for a phase that changed nothing, in its Target
# or through a `Review:` file: either its work is elsewhere or it delivered
# nothing (an Ansible phase's work once sat in 13 scratch clones while its
# Target's range was empty). A fix phase that refuted every finding it was
# funded for changes nothing by design and gets no such row.
REVIEW_EMPTY_ROW = ("- P{phase_id}: changed nothing in {target} and has no "
                    "commit in a `Review:` file — report it: either its work "
                    "is somewhere else (find it and name where) or it "
                    "delivered nothing toward its outcome")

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

# The generation bar on appended work (completion consult + test phase).
# `{cap}` is GENERATION_CAP (`_generation_bar`).
GENERATION_BARS = {
    1: """\
This is the loop's first follow-up generation of at most {cap}, and work
appended past the last one stops the run for the operator. Append a phase
only for work the plan owes and no phase delivered — a requirement or
ruling nothing carried out, an acceptance criterion with no implementing
work to point at.
Price it: a phase costs an executor round, a review of its work and the
consult this generation forces; a close-out entry costs the operator one word.
Everything else — out of scope, advisory, in scope but not owed — goes in
the close-out report, never a phase.\
""",
    2: """\
This is the loop's second follow-up generation of at most {cap}: append
blocking work only — work without which the slice's acceptance criteria are
not met or the product is harmed. Everything else goes in the close-out
report. A generation after this one bails to the operator, so append
nothing you would not stop the slice over.\
""",
}

# The rider holds at every generation: run-created mechanical residue is
# fixed on the spot — a fix is not a report.
GENERATION_RIDER = """\
Exception, at every generation: mechanical residue — comment or formatting
fixes with no behaviour change, in files this slice's diff already touched —
is neither reported nor appended. Fix it in this session: make the edit, keep
gofmt honest where the change is Go, and commit to the checked-out branch.
The driver's lint+build+test sweep re-runs on any commit it has not seen, so
the fix is gated before the loop closes — but never before a push your own
procedure doc orders, so keep the tree green as you commit.\
"""

COMPLETION_CONSULT_SITUATION = """\
Every phase of the plan is stamped done. Judge honestly, against both the
plan and the repo: does the plan describe outstanding work? Signals worth
checking: an acceptance criterion in {verification_path} whose implementing
work you cannot point at; a done-record that admits a leftover; a
requirement or ruling in the plan not delivered by any phase; a later phase
edited to depend on something nothing produced.

{sweep_block}

{push_owed_block}{test_owed_block}{generation_bar}

If outstanding work clears that bar, append new phases to {plan_path}
(`### P<id> — <title>` with a `Target:` line; a suffix like P3a inserts
between P3 and P4 — document order is authoritative) and answer `appended`.
An appended phase gets no plan review: where you offer it an approach — a
mechanism, an example of the change — first check the project's design
record for what constrains that mechanism, and cite the passage in the
phase; where you have not checked, state the outcome alone, with no
example.
Record everything that does not clear the bar as entries in the close-out
report — and you are the one pass that reconciles that report, through
close_out.py (its path and its verbs' arguments are in this prompt) and
never by editing the file: strike, `--by "consult <n>"`, what you absorbed
into an appended phase (`--reason "absorbed by P<x> (<commit>)"`),
duplicates you are sure of (`--reason "duplicate of B3"`), and what a phase
resolved (`--reason "resolved by P<x> (<commit>): <what was re-run>"`).
Mechanical residue that is already an entry, as the exception above defines
residue, is fixed in this session like any other, and its entry struck as
resolved by your commit (`--reason "resolved by <commit>: <what changed>"`).
Record any other observation about an entry with `note`. If nothing is
outstanding, answer `complete`.{verdicts_block}\
"""

# The close-out entries close_out.owed_before_push picks, as they ride the
# completion consult: the report is worked after the push, and nothing reads
# it before (DHCPApp slice 001's B3 — production IPs in public tests).
PUSH_OWED_BLOCK = """\
Owed before the push. The push that follows this consult — the test
phase's, or the driver's where the project runs none — publishes what this
slice committed, and nothing reads the close-out report before it. These
live entries may describe something that push must not carry:

{rows}

For each, judge what the push would carry. Where it carries what the entry
describes — a secret, production data, anything a push exposes — that is
outstanding work on this consult's table, as a RED row is: append a phase
that removes it, or answer `bail` with the question; where a phase already
removed it, strike the entry naming the commit. Where it carries none of it
— the content is on origin already, or nothing in it is exposed by a push —
say why in a `note` on the entry and leave it.\
"""

# The close-out entries close_out.owed_before_test picks, as they ride the
# completion consult where the project runs a test phase: that phase checks
# every criterion as worded, and the report is worked after it (AnsibleSpecs
# slice 058's P3 — V15 worded against ruling D2, reworded only because the
# consult happened to read the entry).
TEST_OWED_BLOCK = """\
Fix before the test phase. The test phase that follows this consult checks
every criterion in {verification_path} as it is worded and marks one the
slice has not earned `fail`, and nothing reads the close-out report before
it. These live entries say a criterion of this slice is worded wrong:

{rows}

For each, judge the criterion against the plan and its rulings. Where they
show the wording wrong, reword it to what they require and no further — a
reword never asks less than the plan does — commit it, and strike the entry
naming the commit. Where the wording is right and the slice falls short of
it, that is outstanding work on this consult's table: append a phase, or
answer `bail` with the question. Where neither holds, say why in a `note`
on the entry and leave it.\
"""

# The completion consult's `{verdicts_block}` where the project runs no test
# phase: the consult records the criteria's verdicts, which nothing else
# would, and the driver checks them on the answer that goes on
# (`_assert_verdicts`). Empty where the project runs one: the test agent
# records them, and the consult's prompt is unchanged.
COMPLETION_VERDICTS_BLOCK = """\


This project runs no test phase, so this consult records the acceptance
criteria's verdicts. Before you answer `complete`, or `flake` where it is
offered, give each criterion in {verification_path} its `verdict`,
`rationale` and `evidence`. A criterion you can show met is `pass`, with at
least one evidence entry: a path and the line quoted, or a command and what
it printed. A criterion you cannot show met is `fail`, with the evidence of
what you found, and it is outstanding work under the bar above. A criterion
marked `owed_after` is `owed` once you have shown what the run can prove of
it, its rationale saying what that was. Commit the file, staged by name. On
either answer the driver checks that every criterion has its verdict: one
without comes back to this session once, and still without one, the run
stops.\
"""

# The actions among those entries, as their own block beside TEST_OWED_BLOCK:
# an action due before the test phase is a precondition the operator sets up
# for it, not a criterion worded wrong (SonosController slice 002's A1, "Put
# the Garage at the first or last track of its queue, stopped", sent the
# consult hunting for a reword). The consult reads whether each holds and
# strikes none: the wrap-up strikes one a criterion records met (AIWF-244).
TEST_PRECONDITION_BLOCK = """\
Operator preconditions for the test phase. The test phase that follows
this consult runs on what these live actions ask the operator to set up,
and nothing reads the close-out report before it:

{rows}

For each, read whether it holds now — through its check where the row
names one, otherwise as its body says — reading only: what the action asks
is the operator's to do, never yours. Where it holds, say what you read in
a `note` on the entry and leave it; strike none, since the wrap-up strikes
it once a criterion records it met. Where it does not hold, answer `bail`
with the question: the action is the operator's.\
"""

# The loop-tail sweep's report, as it rides the completion-consult and
# test-phase dispatches. Same contract as _gate_line's green claim: stated
# only about the exact commits it ran on (the driver re-sweeps whenever a
# swept HEAD moves, so the report a dispatch carries always describes the
# tree that dispatch sees).
SWEEP_BLOCK = """\
Deterministic fact from the driver — the loop-tail gate sweep: `kc project
lint` + `build` + `test`, run per component so every red is visible, on
exactly these commits:

{rows}

{stance}\
"""

SWEEP_STANCE_CONSULT_GREEN = """\
{every_row} is GREEN: those commands pass on the merged tree — an
established input to your judgment, not something to re-derive or re-run.
A `nothing ran` row found nothing to run for its verb and proves nothing
about it.\
"""

SWEEP_STANCE_CONSULT_RED = """\
One principle, no special cases: a branch whose gates are red is not
pushed — and the test phase, which runs next, is where this slice is
pushed. A RED row above is therefore outstanding work on this consult's
table: append a phase that fixes it, or answer `bail` with the question.
Either is acceptable; what `complete` asserts is that the tree is pushable
exactly as it stands. A test older than this slice, which no phase names, is
no exception.\
"""

# Appended to the completion consult's sweep block, and `flake` offered, when
# every RED row is a `test` row and none is in a suite the test-fixer placed
# in the slice (AIWF-141, AIWF-294): PilotApp slice 027's consult diagnosed a
# test race and appended P9 for it — two writer and review rounds and a
# second sweep, 72 minutes, for what the test-fixer is for.
SWEEP_FLAKE_ROUTE = """\
A RED test row whose red is a flake or a test race — the tests' own timing,
order or shared state, not the product — owes no phase. Where every RED row
is one, answer `flake`: the driver hands each to the test-fixer, which
measures the red before it edits. A red it places before the slice it makes
deterministic, and the driver sweeps again and goes on as after `complete`;
one it cannot settle there, or cannot place, becomes a card request in the
close-out report. A red it places in this slice's work comes back to a fresh
consult as a red that owes a phase, its measurement under the row. A red the
product causes is no flake, however intermittent: it owes a phase.

A red that begins at a phase of this slice — tests that passed before it
and fail after it, at any rate — is that phase's bug until a measurement
shows otherwise. A re-run that passed, a pass on its own, a done-record or a
close-out entry that met the failure before: none of them is that
measurement, and a record or an entry a phase of this slice wrote dates
where the red began. The measurement is the failing tests' red rate before
the phase against after it — their reds counted in the slice folder's gate
logs phase by phase, or the tests run as often on the tree before the phase
as on this one — or a cause the failed run's own files show, those kept
under the row. A `flake`, and a red you put down to load, names that
evidence in your summary, which is also the fixer's brief: name the failing
tests and the race.\
"""

SWEEP_STANCE_TEST_GREEN = """\
{every_row} is GREEN: those suites pass, as an established input — do
not re-run them to confirm it. A `nothing ran` row found nothing to run and
proves nothing. Targeted runs remain yours where they buy a
finding, and the re-validation your procedure doc orders after a rebase
still applies: a rebase produces a tree nothing has run against. One
principle, no special cases: a branch whose gates are red is not pushed —
a red you find after the rebase routes as a finding, without pushing.\
"""

SWEEP_STANCE_TEST_RED = """\
One principle, no special cases: a branch whose gates are red is not
pushed. A RED row above means this tree does not leave the machine as it
stands: route the red as a finding (append the fixing phase — a red gate
is blocking by definition), and push nothing until every gate is green.
The same holds for any red you find after the rebase.\
"""

# The slice review's stances: the sweep it runs after is the gate paragraph
# it reads as fact (AIWF-290). A red that would block the push goes to the
# completion consult before any review, so a red row here is one the
# consult has already routed.
SWEEP_STANCE_REVIEW_GREEN = """\
{every_row} is GREEN: those commands pass on the slice's merged tree —
an established input, so do not re-run them to confirm it. A `nothing ran`
row found nothing to run and proves nothing. Targeted runs remain yours
where they buy a finding.\
"""

SWEEP_STANCE_REVIEW_RED = """\
A RED row above was the completion consult's to route — a fixing phase, a
flake or the operator's question — and is not a finding of yours. Every
other row stands as fact: a GREEN row passes on the slice's merged tree,
and needs no re-run to confirm it.\
"""

# The green stances' subject — which rows the GREEN claim covers. A row a
# ruling covers is not green (an accepted row ran red), so with any the
# claim narrows.
SWEEP_EVERY_ROW = "Every row that ran"
SWEEP_EVERY_UNRULED_ROW = "Every row that ran and no ruling covers"
SWEEP_EVERY_UNMARKED_ROW = ("Every row that ran, but those a ruling covers or "
                            "marked an unsettled flake,")

# Appended to the stance when a row renders WAIVED or accepted, so the
# consult and the test phase read those rows as rulings, not reds.
SWEEP_RULINGS_NOTE = """\
A WAIVED or accepted row is the operator's ruling in plan.md's `## Driver
rulings`, not a gate this tree failed: it does not block the push. A waived
test gate's substitute is the evidence the test phase cites for it — the
driver never verified those tests.\
"""

# Appended to the stance when a row is UNRUNNABLE, so the consult and the
# test phase neither read it as a red to fix nor try to add the tool.
SWEEP_UNRUNNABLE_NOTE = """\
An UNRUNNABLE row did not run: its statement calls a `cexec` tool container
this environment does not run. That gate is unverified, not red, and adding
the tool (a `.kubecoder/config.yaml` line and `kc env restart`, which ends
every session here) is the operator's — never this session's.\
"""

# Appended to the stance when a RED row names a container killed while it ran
# (AIWF-259), so the consult and the test phase read it as the environment's —
# no test result, so neither a phase's work nor a flake — and leave the memory
# to the operator. PilotApp slice 066's frontend row read `RED (reproduced)`
# when the modern-app tool container had died at its 8Gi limit.
SWEEP_KILLED_NOTE = """\
A RED row that names a container — `<name> OOMKilled at <limit>`, `<tool>
tool container lost mid-run` — is no test failure: a service the suite used
was killed for memory, or the tool container it ran in was lost while it
ran, so that run has no test result. It is neither a phase's work nor a
flake, and the driver did not re-run it: the same tree meets the same
memory limit. More memory for the container (`resources.limits.memory` on
its entry in `.kubecoder/config.yaml`, then `kc env restart`, which ends
every session here) is the operator's — never this session's.\
"""

# Appended to the red stance when a RED row carries its re-run (AIWF-94), so
# the consult and the test phase read the mark as information, never as a
# reason to drop the row, and know where the failure cause was kept.
SWEEP_RERUN_NOTE = """\
The driver re-ran each RED test row once: `reproduced` failed again, `flaky:
passed on re-run` passed. A flaky row is still RED and yours to judge — a
flake can be a real bug. Under a RED row are its re-run log and copies of
what each run left (`{results_name}`, Playwright's `{results_dir}/`), taken
before anything else ran: read the failure there.\
"""

# Appended after it where a row's failing tests ran alone (AIWF-314): what was
# re-run then, and what a red the tests alone do not show is.
SWEEP_LISTED_NOTE = """\
Where a mark says `the failing tests alone`, the driver ran the tests that
row's run listed as red again by themselves, each repeated on one process,
and the mark counts those that went red again. Where one did, that run was
the row's re-run. Where none did, the whole suite ran again as well, and the
mark first gives what that came to: how many of those tests it listed again,
and how many others, as `new`. A test red in both whole runs and green alone
fails only with other tests beside it. That is no flake.\
"""

# Appended to the stance when the driver's own runs placed every failing test
# of a RED row before the slice (`older_red`), so the consult neither looks
# for the phase that caused it nor measures it again.
SWEEP_OLDER_NOTE = """\
A RED row whose failing tests are all `older than the slice` was red before
this slice: the driver ran those tests alone on this tree and on the commit
before the slice, and each went red on that commit too. That is a
measurement, so no phase of this slice caused the red, and none is appended
to look for its cause. Where the tests themselves are at fault, by their
timing, their order or the state they share, `flake` has them made sound, and
this measurement is the evidence that answer names. It is a RED row all the
same.\
"""

# Appended to the stance when a row is a flake the test-fixer could not
# settle (AIWF-141), so the consult and the test phase read it as the noted
# flake it is — the card request is its route — never as a red owing a phase.
SWEEP_FLAKE_NOTE = """\
A RED row marked an unsettled flake ran red on tests the completion consult
judged flaky — their own timing, order or shared state, not the product —
and the test-fixer's round did not make them deterministic. The close-out
entry named beside it asks for its card. It does not block the push: those
tests failing again are that flake, not a finding and not a phase.\
"""

# Appended to the stance when a RED row is in a suite the test-fixer measured
# as the slice's own after a `flake` (AIWF-294), so the consult routes it as
# the product's red it is. PilotApp slice 039's consult ruled a product
# regression a flake, the fixer traced it to the product and handed back
# `issues`, and the red went to a card request that was never filed while
# the branch went out with the bug.
SWEEP_IN_SLICE_NOTE = """\
A RED row with the test-fixer's measurement under it is one the completion
consult judged a flake and the measurement put in this slice's work: its
tests fail on this tree and pass, or fail far less often, on the commit
before the slice. It is the slice's bug, not a flake, and owes a phase as
any red the product causes does; `flake` is no answer for it. The
measurement is that phase's brief.\
"""

# Appended to the stance when a RED row's suite had its test-fixer before the
# consult (SWEEP_FIXER_PROMPT, AIWF-318), whose hand-back is under the row.
SWEEP_FIXER_NOTE = """\
A RED row with a test-fixer's round under it had that round before this
consult: in a repo whose phase gates run a selection of its tests, the driver
gives a suite's red that its re-run reproduced to a test-fixer first, one
round a suite a run. Handed back as `issues`, the round left nothing
committed, and its summary is what it measured and why the fix was not its
own. After a `clean` the driver swept again on its commit, and the suite is
red on this sweep all the same. Either way the test-fixer takes this suite no
more: it is a RED row like any other, and the round's summary belongs in the
brief of a phase appended for it.\
"""

SWEEP_STANCE_NONE = """\
Nothing ran — no swept repo carries a kc manifest, or no swept component
defines a lint, build or test statement — so treat the tree's
lint/build/test state as unverified.\
"""

# The test-fixer's dispatch on a sweep row the completion consult answered
# `flake` on (AIWF-141): the driver's own, one round per suite per run. The
# consult's reasoning is no measurement: slice 039's consult ruled a product
# regression "a flake or a test race", and on that brief the fixer edited
# after 13 seconds, raised one spec's waits from 10 to 30 seconds and left
# the commit on the base branch when it handed back `issues`. Its verdict's
# `placed` routes the red (`_settle_flake`, AIWF-294). `{before}` is
# FLAKE_BEFORE_KNOWN or FLAKE_BEFORE_UNKNOWN, `{measurement}`
# SWEEP_MEASUREMENT_LINE and `{listing}` RERUN_LIST_LINE, both over the row's
# re-run and both empty where its failing tests never ran alone.
FLAKE_FIX_PROMPT = """\
The loop-tail gate sweep of slice {slice_name} is red on one test suite, and
the completion consult judged the red a flake or a test race in the tests,
not a fault of the product. Its reasoning follows. It is a diagnosis, not a
measurement, and a consult's has been wrong before:

{diagnosis}

The failing command is `{command}`, run in {root} on {base_branch}. What its
runs left, copied before anything else ran:
{evidence}{measurement}{listing}

Measure before you edit: the failing tests on {base_branch} as it stands,
and as often on {before}, in a worktree of your own. The measurement places
the red, and where it places it decides what happens to it:
- Red as often on {before}: the red is older than the slice, and making
  those tests deterministic is yours. Fix the race, the order dependence or
  the shared state in the tests, their fixtures or their helpers, without
  weakening what they assert. Repeat the failing tests until the fix holds,
  then run `{command}` once. A fix the product's code would need is not
  mechanical: hand it back with `issues`.
- Red only on {base_branch}, or far more often there: the red is this
  slice's bug. Edit nothing, and hand it back with `issues`, naming the
  tests, the two rates and the commits. A fresh completion consult is handed
  your measurement and appends a phase for it.
- A measurement you cannot make (tests that will not run in the worktree)
  places nothing: hand it back with `issues` or `blocked`, saying why.

Commit on {base_branch} in {root}, the branch the sweep ran on, staged by
name, and only once the fix holds; never branch, never push. The driver
sweeps again on your commit. A red you hand back unsettled leaves nothing
committed. One you placed before the slice, or could not place, goes into
the slice's close-out report as a card request, and the run goes on without
it.

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you.

Write your verdict to {verdict_path} as JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "placed": "before_slice" | "in_slice" | "unplaced",
    "summary": "<what you measured, and what you fixed and committed, or why not>",
    "commits": [{{"repo": "{root}",
                 "sha": "<the full sha of each commit you made, oldest first>"}}],
    "debrief": "<your debrief>"}}
`clean` only with your fix committed. `placed` is where your measurement put
the red: `before_slice`, `in_slice`, or `unplaced` where you could not
measure. `commits` is `[]` where you committed nothing; the doc phase
credits you with these commits and no other.
"""

# FLAKE_FIX_PROMPT's `placed` values; anything else, or none, reads as
# `unplaced`, today's card (`_settle_flake`).
FLAKE_PLACEMENTS = ("before_slice", "in_slice", "unplaced")

# FLAKE_FIX_PROMPT's `{before}`: the commit the base branch stood at before
# the slice's first phase landed in the row's repo (`_slice_starts`), or,
# with no landing on record there, how to find it.
FLAKE_BEFORE_KNOWN = ("`{sha}`, where {base_branch} stood before this "
                      "slice's first phase merged there")
FLAKE_BEFORE_UNKNOWN = ("the commit {base_branch} stood at before this "
                        "slice's first phase merged there, which no landing "
                        "on record names: find it in `git log`")

# The two sweep dispatches' `{measurement}`, the driver's own runs of the row's
# suite (`sweep_measurement_line`): `{text}` says what each failing test came
# to alone and in the whole suite's re-run. It closes on SWEEP_MEASURED where
# a run on the commit before the slice placed them; else on SWEEP_SUITE_ONLY,
# whose `{tests}` are those green alone and red in both whole runs, and on
# SWEEP_NOT_PLACED, whose `{tests}` are the others, or `them` for all.
SWEEP_MEASUREMENT_LINE = "\n- The driver's measurement: {text}"
SWEEP_MEASURED = ("That is the measurement of those tests asked for below: "
                  "take it, and do not repeat it.")
SWEEP_SUITE_ONLY = ("Passing alone and failing in the suite: {tests}. More "
                    "runs of those alone show nothing: look for the cause in "
                    "what runs beside them, from what the two whole runs "
                    "left.")
SWEEP_NOT_PLACED = ("No run on the commit before the slice places {tests}: "
                    "that is yours to measure.")

# The test-fixer's dispatch on a sweep `test` row its re-run reproduced, in a
# repo whose phase gates run a selection of its tests (AIWF-318), before any
# completion consult: one round per suite per run (`_fix_sweep_reds`). There a
# test that still pins what the slice changed on purpose first goes red at
# the sweep: seven of the eight real reds over 22 PilotApp slices, each a
# whole phase had the consult appended one. `{again}` is what went red again,
# the command (`it`) or its failing tests alone, `{evidence}` the row's
# logs and kept files (`_flake_evidence`), `{measurement}` and `{listing}` as
# in FLAKE_FIX_PROMPT, `{tests}` the tests its run listed, the first
# RERUN_TESTS_CAP and the file with the rest, or SWEEP_UNLISTED, `{gates}` the
# phase gates that ran that suite over a selection, or that none did,
# `{handovers}` every merged phase's (`handover_text`) and `{work}` each one's
# landed range in the row's repo (`_landed_here`), the evidence, the handovers
# and the work indented under their bullet; `{secrets}` as
# GATE_FIXER_PROMPT's, over those ranges, and `{before}` FLAKE_BEFORE_KNOWN or
# FLAKE_BEFORE_UNKNOWN. The rules it cites are the test-fixer's own.
SWEEP_FIXER_PROMPT = """\
The loop-tail gate sweep of slice {slice_name} is red on one test suite, and
you take it first, before the completion consult. The plan: {plan_path}.

- `{command}`, run in {root} on {base_branch}, went red in the sweep, and red
  again when the driver ran {again} once more on the same tree. What the two
  runs left, copied before anything else ran:
{evidence}{measurement}{listing}
- The tests the sweep's run listed as red: {tests}.
- This slice's phase gates ran a selection of the project's tests, never its
  whole suites: {gates}. So this sweep is most likely the first run of these
  tests on the slice's work.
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
- Red only on {base_branch}, in a test that still asserts what the slice
  changed on purpose: bringing the test along is yours (rules 2 and 5). An
  existing test's expectation changes only on a plan line; a behaviour a
  handover names with its plan line is that line, which you quote.
- Red only on {base_branch}, and no plan line asks for what the test now
  sees: the red is this slice's bug. Edit nothing, and hand it back with
  `issues`, naming the tests, what they see and the phase whose work it is.
  The completion consult reads your summary and appends a phase for it.
- Red as often on the base: the red is older than the slice. A fix in the
  tests, their fixtures or their helpers that weakens nothing they assert is
  yours; one the product's code would need is `issues`, and your summary
  says the base is red too.
- A measurement you cannot make (tests that will not run in the worktree)
  places nothing: hand it back with `issues` or `blocked`, saying why.

Commit on {base_branch} in {root}, the branch the sweep ran on, staged by
name, and only once the fix holds; never branch, never push. The driver
sweeps again on your commit, so do not run `{command}` whole yourself: the
failing tests repeated green is your fix holding. A hand-back that is not
`clean` leaves no commit: the driver takes back what you leave. This suite
gets one such round a run: a red you hand back, and one that is there again
after your fix, goes to the completion consult.

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you.

Write your verdict to {verdict_path} as JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "summary": "<what you measured, what you fixed and committed, or the escalation>",
    "commits": [{{"repo": "{root}",
                 "sha": "<the full sha of each commit you made, oldest first>"}}],
    "debrief": "<your debrief>"}}
`clean` only with your fix committed on {base_branch}; `issues` hands the red
to the completion consult, with your summary under it. `commits` is `[]`
where you committed nothing; the doc phase credits you with these commits and
no other.
"""

# SWEEP_FIXER_PROMPT's `{tests}` for a run that left no list.
SWEEP_UNLISTED = "it listed none, so read them in its output"

TEST_PHASE_PROMPT = """\
The phases of slice {slice_name} are all merged on {base_branch}. Run the
slice's test phase: read {test_plan_doc} and execute it for this slice — the
procedure, the gate semantics, and how findings route all live in that doc,
not in this prompt.

Deterministic facts from the driver:
- The driver holds the devlock. Under that hold, pushing and rolling dev for
  this slice's verification is pre-authorized — do not ask for permission.
{prd_line}
- The slice folder is {slice_dir}; the plan is {plan_path}. Check off
  {verification_path} as you verify (verdict + evidence per item).
- {close_out_line}
{starts_line}{origin_line}{hold_block}{push_line}{rulings_block}
{sweep_block}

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

DOC_PHASE_PROMPT = """\
The phases of slice {slice_name} are merged and the test phase is complete.
Run the slice's doc phase: read {doc_plan_doc} and execute it for this slice
— the procedure lives in that doc, not in this prompt.

Deterministic facts from the driver:
- The slice's shipped work is on disk, one file per repo, a section per
  merged phase and one per commit a phase's `Review:` ledger lists outside
  its Target — `git diff --stat` at the top of each, then that phase's or
  that commit's own diff — and, closing the file, a section for the
  slice's own commits after its phases: each commit the completion
  consult, a test-agent round or a sweep's test-fixer reported
  making, a rebase's and a fix's among them, headed by the commit and its
  maker. The files carry exactly what this slice merged and committed:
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
  (a diff row above names it, and does not say the driver pushes no doc
  edit there) is committed on the base branch checked out there,
  never on a new branch; the driver pushes it after the landing.
  Never push — any repo, any branch. After your hand-back the driver gates
  the components changed since the last sweep —
  `kc project lint` + `build` + `test` (a red comes back to this session) —
  rebase-merges the branch onto {base_branch} and pushes; the dev roll that
  push triggers is left to land on its own.
- A doc edit in the spec repo, {spec_root}, is checked with the plugin's
  spec check over the files you changed there and no others: other runs'
  files and this run's own record share that tree.
  `python3 {spec_check} --base {spec_base} {spec_root} --paths <each file you changed there>`

Run the doc gates the doc names yourself, commit, then write
your verdict to {verdict_path}.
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

DOC_GATE_NUDGE_PROMPT = """\
The driver's gate is red after your doc-phase commits:
`kc project lint` + `build` + `test` over the components changed since the
last sweep, output in {gate_log}. The gate is fail-fast, so the log ends at
the first failing command — there may be more behind it. Fix what broke on
branch {branch}
without weakening any gate — mechanical suite breakage may go to the
`dev:test-fixer` sub-agent — commit, and do not push. Do not start other work.
This is doc-gate fix round {round} of {cap}: a gate still red after round
{cap} stops the run.
{measurement}"""

# DOC_GATE_NUDGE_PROMPT's `{measurement}`, where the doc gate runs a selection
# and its red `test` was measured first (`_measure_doc_red`, AIWF-345); empty
# otherwise.
DOC_MEASUREMENT_LINE = "\nThe driver's measurement of the red: {text}\n"

# The test phase's `{origin_line}` (AIWF-319): a sentence per repo of the
# slice whose origin had moved when the driver looked, before it took the
# devlock or while it waited for it (`_take_test_origin`); empty where none
# had, on a findings re-entry, and where `[devlock] take_origin` is off. The
# project's procedure orders a rebase and a gate after it, and this says where
# they are owed. `{origin}` is origin's commit, `{behind}` the commits the base
# lacked.
#
# Where the driver took origin: `{how}` is ORIGIN_TAKEN_HOW's, `{swept}` one
# of the two below, by whether the gate sweep covers the repo.
TEST_ORIGIN_TAKEN = """\
- {root}: origin/{base} had moved on by {behind} commit(s), and before the
  devlock the driver {how} at `{origin}`{swept}.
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

# The test phase's `{push_line}` where the project pushes (`_push_on`): the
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
Slice {slice_name} is built: its phases are merged and tested, and what
is left of the run is its landing. Work through what the slice's close-out
report gives the wrap-up.

Deterministic facts from the driver:
- {close_out_line}
  The other verbs the wrap-up uses, with their arguments:
{close_out_verbs}
- What waits for you, as `worklist` prints it now:
{worklist}
- The repositories this slice touched, the branch your commits go on in
  each, and what you check a fix with there. A repository that is not in
  this list is not yours to change:
{repo_rows}
- The spec repo is {spec_root}. What you commit there — the report's store,
  a fold into another slice{spec_prose} — goes on the branch that is checked
  out, staged by name: other sessions share that tree.
{hold_block}- The plan is {plan_path}; the slice folder is {slice_dir}.
{verification_line}- Never push — any repo, any branch. After your hand-back the driver gates
  what you committed and lands it with the doc phase, or leaves all of it
  out.

Write your verdict to {verdict_path}.
"""

# Where the project runs a test phase, the wrap-up's dispatch names what it
# recorded: the evidence that strikes an action whose purpose a criterion
# records met (wrap-up.md § Vetting what comes to the operator; AIWF-244).
WRAP_UP_VERIFICATION_LINE = """\
- The test phase recorded a verdict and its evidence for each acceptance
  criterion in {verification_path}.
"""

# The held repos as the wrap-up's dispatch names them — the rows HOLD_BLOCK
# carries, not its words: those tell the test phase that everything else is
# its to push, and the wrap-up pushes nothing.
WRAP_UP_HOLD_BLOCK = """\
- The plan holds these repos (`## Push holds`): they are not yours to
  change, and the driver cut no branch in them:
{rows}
"""

# The event a soft failure of the wrap-up enters. Its Consequence opens with
# "none", so the tool labels it closed and it sits in the record — never on
# the wrap-up's own work list, whose entries the close-out document then
# brings the operator as not reached.
WRAP_UP_LEFT_OUT_HEADLINE = "The wrap-up was left out of the landing: {reason}"
WRAP_UP_LEFT_OUT_CONSEQUENCE = (
    "none in this run — what the table gave the wrap-up comes to the operator "
    "in the close-out, said as not reached")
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
- The spec repo is {spec_root}. A fix there — a decision record, a page —
  and the report's store go on the branch that is checked out, staged by
  name: other sessions share that tree.
{hold_block}- The plan is {plan_path}; the slice folder is {slice_dir}.
- Strike nothing, and never push — any repo, any branch. After your
  hand-back the driver gates what you committed once over the stack, then
  lands it and records each fix with its commit as the upstream holds it,
  or lands none of it and asks a card for every entry.

Write your verdict to {verdict_path}: `fixed`, the entries you committed a
fix for, and `cards`, those you took back.
"""

# The test-phase dispatch's prd line: fixed, unless plan.md's `## Driver
# rulings` authorize prd for named targets.
PRD_LINE = """\
  Pushing is this phase's, production included, wherever the project's
  deploy path is a push. Running a promotion pipeline is operator-gated —
  assume one wherever the project has more than one stage, unless its
  deploy-operations doc says the stages are separate environments with
  nothing promoted between them; nothing here runs it.\
"""
PRD_RULINGS_LINE = """\
  Pushing is this phase's, production included, wherever the project's
  deploy path is a push. Running a promotion pipeline is operator-gated —
  assume one wherever the project has more than one stage, unless its
  deploy-operations doc says the stages are separate environments with
  nothing promoted between them — except for these targets, which plan.md's
  `## Driver rulings` authorize: running their promotion pipeline is part
  of this test phase:
{rows}\
"""

RULINGS_BLOCK = """\
- plan.md's `## Driver rulings` waive the driver's test gate for these
  targets — the substitute named is the evidence to cite for each, and
  where it needs a push, that push is this phase's:
{rows}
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

# The verdict check's one nudge (`_assert_verdicts`), to the session whose
# answer goes on to the push and the doc phase: the test agent's, or the
# completion consult's where the project runs no test phase.
VERDICTS_NUDGE_PROMPT = """\
These acceptance criteria in {verification_path} have no verdict the driver
accepts:

{gaps}

A criterion's `verdict` is `pass` or `fail`, with a `rationale` and at least
one `evidence` entry, or `owed` for a criterion marked `owed_after`, with a
`rationale`. Record the verdict your work shows for each, and commit the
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
- A ruling in the plan already accepts what it fails on: reword the
  criterion to what the ruling requires and no further, since a reword never
  asks less than the plan does, and rule on that wording, its rationale
  quoting the ruling. Enter the reword in the close-out report.

Commit what you change, staged by name, and write your verdict again to
{verdict_path}. Do not start other work. This is the one nudge: a clean pass
still over a failed criterion after it stops the run.
"""

# The completion consult's prompt, the one consult the run dispatches. Its
# session works on the base branches, so the commits it reports in `commits`
# are the only ones the doc diff credits it with.
CONSULT_PROMPT = """\
You are the workflow consult for slice {slice_name}. The run loop hit a
decision point it does not decide itself.

Situation: {situation}
Slice folder: {slice_dir} (state.json holds the run history)
{close_out_line} Out-of-scope findings and sub-bar leftovers go there as
entries; `list` before you write, add if in doubt.

Investigate as needed — read the material below, the plan, git log/diff.
{material}

Choose exactly one action:
{actions}

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you.

Write {verdict_path} as JSON, with your debrief as its `debrief`:
  {{"outcome": "<action>", "summary": "<your reasoning, 1-5 sentences>",
    "why": "<one line>",
    "commits": [{{"repo": "<the repo's path>", "sha": "<its full sha>"}}],
    "debrief": "<your debrief>"}}
`commits` lists every commit this session made, in any repo, oldest first —
`[]` where you made none. The doc phase credits you with these commits and
no other: other sessions commit to the same trees, and nothing else tells
yours from theirs.
`why` is the line the round your ruling starts opens with on Pilot's
progress list — a fix round, the phases you appended, a sweep run again after
your commit: what of the situation that round must still settle, in at most
120 characters. Leave it out where your ruling starts no round.
Optionally write a longer write-up next to it as {consult_md_name}.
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
Your session ended leaving uncommitted changes in the working tree. Commit
the work that belongs to this phase now (stage deliberately; drop anything
that should not be kept). Do not start new work.
"""

REATTACH_PROMPT = """\
Your session was interrupted mid-run (the driver process died — host
restart, quota stop, or similar). The interruption came from outside and
is not an outcome of your work: what your transcript and the working tree
already hold stands — carry on from it, and never report `blocked` for
having been stopped. The working tree is exactly as you left it. Reassess
where you were (git status, git log, the plan), finish your work, commit
it, then write your verdict to {verdict_path}.
"""
