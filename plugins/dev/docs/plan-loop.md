# The plan loop — one structural write→review round

`${CLAUDE_PLUGIN_ROOT}/tools/plan_loop.py` is `/dev:plan-slice`'s mechanical half. The plan-slice
stage settles the slice's requirements and its plan-preparer seeds `plan.md`'s header; the loop then runs a
fresh **plan-writer** pass to complete the plan and **one** fresh **plan-reviewer** pass to
judge it. The review is structural, not optional: **exit 0 is refused without a reviewer
verdict on file**, and it is the only place anything checks the plan against `slice.md`.
Session mechanics and models are
[agent-dispatch.md](agent-dispatch.md); the loop that executes the result is
[run-loop.md](run-loop.md).

**There is no review loop.** A `go` verdict completes the plan. A finding that is a gap — a
blocking finding with a proposal and no options, whose fix needs no product choice — never goes
to the operator: it goes to the writer's fix pass, and a review of gaps alone goes on to that pass
at once, with no exit (slice 032's plan review raised one gap, "a sentence or two in P11", and
cost an exit, Pilot's pass and a document in front of the operator). A finding with options, or
an operator-decidable one, pauses the loop with those findings put to the operator as a document
(below). Their answers go into plan.md's rulings section, **edited in place** (a ruling
that corrects an earlier one replaces it; the round history lives in `plan_review_r*.md`), and the
rerun **always** dispatches one writer fix pass that reads the review plus the rulings and
resolves every blocking finding the rulings do not overrule, the gaps among them. Nothing suppresses the pass, and the
loop reads nothing off the plan to guess whether the fixes are in: recording the rulings is
required either way, and a reversed ruling routinely falsifies an ordering or not-in-scope
bullet, so plan maintenance and applied fixes look identical in the file. Nobody re-reviews the
result. Post-GO corrections are the same move without the loop: edit the plan in place,
sanity-check with `run_loop.py run <slice-dir> --dry-run`.

**Every ask is a document before the exit.** A writer's `questions` verdict hands back
`plan_questions_rN.json`, and a review that does not `go` hands back `plan_review_rN.json` beside
its prose review, each shaped as the role's contract says. The loop checks the hand-back as
`asks.py` will render it: one with faults goes back once to the session that wrote it, with the
faults, and then the loop bails `protocol_failure`. It renders the asks into the slice's
`asks/<n>-plan-questions.md` or `asks/<n>-plan-review.md` through `asks.py` and exits 4, the path on
stdout and in `plan_state.json`'s `exit`, for the stage to register with Pilot
([pilot.md](pilot.md) § The documents). A question with options is a decision with its
recommendation, one without them a question. A gap is not in the document; a blocking finding
with options is a decision on them, an operator-decidable one a decision on its options or a
question, and an advisory note stays in the review. The review's document opens on its first
ask; the writer's opens on a line saying which pass stopped and where the answers go. Either has
a summary only over more than one ask. `plan_state.json`'s `review_ruled` says whether the fix pass follows a ruling or a review of gaps
alone, and its prompt opens accordingly. The document carries `run --step`'s plan task as its `step`, kept in
`plan_state.json` for the reruns that do not give it. The loop commits none of it: the session
commits what it registers, as it commits the rulings before the rerun. A document that cannot be
written is logged, and the exit stands without it.

Exits: **0** plan complete (a reviewer verdict is on file, and the plan parses as a phase
queue and cites no scratch clone) · **4** operator input needed (the writer's questions or the review's findings, as the
document above; answer it, rerun — the loop resumes where it paused) · **3** bailed (`plan_bailout.json`:
`blocked`, `timeout`, `protocol_failure`, `plan_doc` — the plan does not parse as a phase queue
or cites a scratch clone (below), `missing_tools` — a plan Target's manifest calls a
`cexec` tool this environment does not run, `missing_services` — the host's own
`.kubecoder/config.yaml` declares a service this environment does not run (another Target repo's
are not read), both checked at GO as
the run loop checks them at start ([run-loop.md](run-loop.md) § Protocol invariants),
`missing_secrets` — that same config declares a secret this pod does not have, a variable of
`secrets:` that is not set or a file of `secretFiles:` that is not there: checked at GO alone, since
the run's environment is made from the branch that declares it, by name and never by value, and
held whatever the plan targets unless the rulings waive the host's gates whole,
`plugin_version` — the installed plugin is not the loop's own version, and the loop could not go on
from it by itself, checked with `verification.json`'s keys at startup, before every dispatch and,
for the keys, before exit 0; [run-loop.md](run-loop.md) § Protocol invariants) · **7** halted: Pilot's halt file was there
before a pass — the pass in flight finished, `plan_state.json` is current, and the rerun once the
file is gone takes the next pass under the round it would have had; there at the start, nothing
ran ([run-loop.md](run-loop.md) § Protocol invariants). Or the account's usage limit ended a pass's
session or its nudge, the session limit included, which this loop does not wait out: the pass gives
its round back, and the rerun once the limit has reset runs it again under that number
([agent-dispatch.md](agent-dispatch.md) § Account usage limits are not an agent outcome) · **2** refused before it reads or writes
anything: another plan loop holds the slice's `plan.lock`, or its run loop holds `run.lock`; the
slice has no `slice.md` or no `plan.md`; an agent definition is missing; or the slice folder has
uncommitted changes, other than those on the last exit's record as `left` ·
**130** interrupted: `plan_loop.py stop <slice-dir>` sends the loop SIGINT, as Ctrl-C, and waits
for `plan.lock` to go free, as the run loop's `stop` does ([runner-state.md](runner-state.md)).
Every exit past the refusals is on disk as `plan_state.json`'s `exit`: its code, and for an exit
4 its `reason` and `document`, for a bail its `reason`, for a halt `halted`, where it stopped and at a
usage limit its reset and notice. After a usage limit, and where a newer plugin's loop goes on, the
pass gives its round back, and `left` has the files of the slice folder that stand uncommitted, where
there are any. Every save of
`plan_state.json` is kept whole in the slice's run records too ([runner-state.md](runner-state.md)
§ The run records), and each `history` row records what the run loop's does: `started_at`,
`plugin_version`, `model` and `effort`, and a writer pass's `kind`, `first`, `review-fix` or
`fold` (the pass that folds in a sibling's ruling once the review is behind the plan; a pass
after the writer's own questions takes the kind of the pass that asked them). A plan-reviewer
row that did not `go` carries `findings`, each finding of its `plan_review_rN.json` as the
reviewer last wrote it, as `{class, headline, gap}`, `gap` whether it went to the fix pass
without a ruling; a `go` writes no file, and its row has none.

**Detached.** `run … --detach` puts the loop in a session of its own, as the run loop's does, and
returns once the loop is past its refusals, or with its refusal's code. `plan_loop.py wait
<slice-dir> [--for S]` is what the stage's session waits on inside its turn, the run loop's `wait`
on `plan.lock` and `plan_state.json` ([runner-state.md](runner-state.md) § bailout.json and exit
codes): **0** `ended: exit <n>`, then for an exit 4 its `reason:` and the `document:` to register,
for a bail its `reason:` and the `bailout:` file, for a halt where it stopped; **5** `running` and the pass
the loop is in with its time, `running: write r2, 3m`, with the `next:` wait to re-arm; **6** `gone`, with the `next:` relaunch, `run … --detach`.

**The steps Pilot shows.** `plan_state.json` keeps `progress` as the run loop's `state.json`
does, by the same rules ([run-loop.md](run-loop.md) § The steps Pilot shows): the clock, banked
at every exit and up to `plan_log.txt`'s last write after a kill, so that a stop's wait is no
step's time and a pass's done step carries its whole `duration`; the sessions on the active step
from the pass's start; and the launch's list. The launcher and `wait` publish it ([pilot.md](pilot.md) §
The progress). Its steps carry the plan's kinds, apart from the run's, so that Pilot never
estimates a plan's review as a code review: `ground` is `plan-grounding`, `write` `plan-writer` and
`review` `plan-review` (the operator, 2026-11-20). The first run seeds `ground`, "Plan ·
ground", `done`, for the grounding the stage's session ran before the loop, then `write`, "Plan ·
write", and `review`, "Plan · review", both `pending`; a reset re-plan, which enters at review,
seeds `ground` and `review`. Each writer pass is a step, `write`, then `write-2` and on, "Plan ·
write 2", and so is each review. A questions or review exit leaves its step active, its clock
banked, and the rerun's pass is a step of its own after it, which marks it done with the time it
ran. Exit 0 marks the active step done. A rerun keeps the list it finds. A pass past the first
carries its why, as a run's repeat round does ([run-loop.md](run-loop.md) § The steps Pilot
shows): after the writer's questions, "Follows the operator's answers to the writer's
questions"; after a review, the headlines of its findings that came to the fix pass, joined by
`;`; after a stop, "Resumed after the loop stopped: " and its reason. `plan_state.json` keeps it
in `why_next` until the pass's step takes it off.

**The launch's list.** `run … --detach` publishes the loop's list before it hands back, so that
a pass the loop starts after the launch stood on the work item's first list: a fresh launch the
seeded list with every step not done `pending`, whatever the loop has started meanwhile, the
grounding staying `done`; a rerun the list as it stood before the loop was spawned, a pass a stop
left active still active. A publication that fails is a `[launch]` line in `plan_log.txt` and
never fails the launch.

**The pass in flight.** From a pass's dispatch to its ruling, `plan_state.json`'s `in_flight`
holds it, as the run loop's does: its role, round, verdict file, when it began, what it runs on
and its kind, and its `session` from the moment the loop learns it, saved at once with the
session added to the active step. A pass is never reattached, so `in_flight` goes with the pass
however it ends; the row names the session from then on.

**The grounding's steps.** Before the loop exists, the plan-slice session publishes the
grounding itself, in two calls: `plan_loop.py progress <slice> --ground start` before it
dispatches the preparer, and `--ground done` once the preparer has returned. `start` publishes
twice, the grounding `pending` and then `active`, so that the grounding stands listed before it
starts: Pilot counts a step as listed ahead where it stood on the list when a later send began
it, and no wait between the two is needed. Each publication sends `ground` in its state and
`write` and `review` `pending`. `start` also notes the preparer's start in `plan_debrief.json`,
and `done` makes the preparer's entry there before it publishes (the debriefs, below); a `done` that
finds no start noted makes no entry and publishes all the same. `pending` and `active` are
still taken, one publication each. `start` notes the grounding's start in the slice's run
records, `grounding.json`
([runner-state.md](runner-state.md) § The run records), outside the spec repo so that the slice
folder stays clean; `done` sends the whole seconds from it as the grounding's duration, none
where no start is known, and clears it, as `pending` clears one an earlier grounding left. The
grounding names no conversation: the preparer runs in the stage's own session. `progress` reads
and writes no `plan_state.json`, takes no lock, prints nothing and exits 0 whatever Pilot
answered, what could not be published in `plan_log.txt`.

**The debrief.** The plan-writer and the plan-reviewer are asked at their hand-back for a debrief,
as the run's roles are, and the loop keeps each pass's in `plan_debrief.json` beside
`plan_state.json` by the run loop's rules ([runner-state.md](runner-state.md) § debrief.json):
an entry of its own in the order dispatched, `The plan` its section and the pass's step its
round, `Plan writer` or `Plan reviewer` its role, the why on the pass that opens with one, and
an entry with neither words nor a result for a pass that timed out or gave no debrief, an invalid
verdict keeping its debrief as a valid one does. The
plan preparer's entry stands first, `The grounding` its section and `Plan preparer` its role,
under the step `ground`, timed by the plan-slice session's `--ground start` and `--ground done`
around its dispatch: its start and its
words wait under the file's `ground` until its end makes them the entry. At the promotion the
plan-slice session gives its own as the file's `debrief`, and the whole goes to Pilot
([pilot.md](pilot.md) § The debrief). It is the loop's own file, which its cleanliness checks
pass by, and the promotion commits it.

**One plan loop per slice.** The loop holds a `flock` on `<slice>/plan.lock` for the whole run —
the run loop's lock, its note and heartbeat ([runner-state.md](runner-state.md) § Resume and crash
recovery) — and records the same holder in `plan_state.json`'s `driver`, which `status` prints
beside the lock's liveness. A second `plan_loop.py run` exits 2 with the holder's note, and so
does one started while the slice's run loop holds `run.lock`, which the plan loop only probes:
re-planning under a live run rewrites the queue it executes. Two loops on one slice edit one
`plan.md` and interleave one `plan_log.txt`; the environments that share the spec repo do not
share `ps`, so the lock is the only place a second loop can learn of the first. `plan.lock` is
the loop's own file, which its cleanliness checks pass by; a clean exit empties it, and it stays
in the folder until the promote drops it.

Every pass is a fresh context reading its inputs from the slice folder; rulings reach agents
through plan.md only — dispatch prompts carry pointers, never relayed content. Agents must leave
the slice folder committed (staged by name, [spec-tree.md](spec-tree.md)); the loop
nudges once, then bails. Round counts persist in `plan_state.json`, with `base` — the branch the
loop found the spec repo on at its first run, never a `phase/…` branch; before every dispatch and
every commit of its own the loop asserts the tree is still on it and bails `blocked` otherwise —
no run moves the shared tree ([run-loop.md](run-loop.md) § The plan is the queue), so that is a
hand checkout. A plan that already parses with phases (a reset re-plan) enters at review.

**A ruling from a sibling slice is folded in, never edited in.** Another slice's planning that
rules a change to this slice while this one is being planned writes it into
`incoming_rulings.md` in this folder, committed by name (`/dev:plan-slice`, *A ruling that
changes another slice*), and so does another slice's close-out folding an entry into it
(`close_out.py fold`, [close-out.md](close-out.md) § The routes): an edit of this `plan.md`
would race this loop's writer. Being planned starts when the preparer seeds `plan.md`, so the
file can land while the requirements are still open, before the loop's first run. Before every
writer pass, the first one included, and once more before exit 0, the loop moves the file's
text to the end of `plan.md`'s
`## Requirements / rulings` as it stands, deletes the file, commits the two paths alone and logs
what it took; `plan_state.json`'s `folded_rulings` keeps a row per fold, which `status` prints.
A fold at the end, after the review, is followed by one writer pass that takes the rulings in,
unreviewed, as the fix pass after a ruled review is (`fold_pass` while it is owed). Only a file
its sender committed is folded: one untracked or modified is a session still writing it, left
for the next fold, and the loop's checks that the slice folder is committed pass it by. An empty
file is deleted with nothing folded. A file that holds a heading would break the plan's
sections, and so does a plan without that section: each is a `protocol_failure` naming it. A file
that lands after the last fold is the promotion's to find (`/dev:plan-slice`).

**A plan cites no scratch clone.** After every writer pass that completes the plan, and again at
GO, the loop scans `plan.md` for a clone's path: `/work/scratch/` or `../scratch/` and a clone's
name, with or without a path in the clone after it. It skips the done phases, whose done-records
record the run's own scratch work. A scratch clone belongs to the environment that planned the
slice, and the run may start in another environment that does not have it. In AIWF-162, two
AnsibleSpecs slices' digests cited `/work/scratch/Notifications`, and the environment that ran
one of them had no such clone. Another repository is cited as `github:<owner>/<Repo>` instead
([plan-template.md](plan-template.md)). The scratch root named alone, or a `<placeholder>` or an
ellipsis where the clone's name goes, cites no clone, so a plan can quote a record line that
names the directory. In AIWF-252, a slice about that directory and a project rule written with
`/work/scratch/<Repo>` could not, while the scan was for the bare strings. A hit after a writer
pass goes back once to that writer's session, with the lines. A hit that survives the nudge,
and any hit at GO, bails `plan_doc` with the lines. The operator edits them in `plan.md` and
reruns, and the loop resumes after the pass that wrote them.

**An act the operator owes is worded by the writer.** After every writer pass that completes the
plan, a criterion marked `owed_after` without the `owed_act` and `owed_how` its action is seeded
from ([plan-template.md](plan-template.md) § verification.json), or with two acts for one, goes
back once to that writer's session with what is missing. What survives the nudge is logged and
never stops the plan.

**The spec repo is pushed after every commit**, as the run loop pushes it
([run-loop.md](run-loop.md) § Protocol invariants): after each of the loop's own commits — the
close-out report's creation, a fold of a sibling's rulings, the seeded actions — and after each
session it dispatched returns, a plain push, never forced. It is not permitted where `.aiworkflowrc`
sets `push.enabled = false` or where the loop was launched without `--spec-push`, the flag the
stage's session passes on the brief's grant to push the spec repo, given at every launch: the push
is skipped, and the run counts as one that cannot push. A push refused, without an upstream or
skipped is `plan_state.json`'s `spec_unpushed` — the unpushed `tip`, `ahead`, `environment`, `since`
and the `error`, which for a skipped push says push is disabled or not granted — logged to
`plan_log.txt`, tried again at the next commit, cleared by the push that lands, and printed by
`status`.

The loop is the first thing to run on a slice, so it creates the slice's **close-out report**
(its store `close-out.json`) and commits it before its first dispatch, and every dispatch names
the report and `close_out.py`, the only way to write to it; what the planning agents write there
is [close-out.md](close-out.md)'s. At exit 0 the loop seeds the report's actions from the plan:
one entry per push-hold repo, listing the criteria owed after that push and the project's checks
that will not have read it ([run-delivery.md](run-delivery.md) § Delivery), and one per other act a
criterion is owed after, in the words the plan-writer gave it
([plan-template.md](plan-template.md) § verification.json). Each holds the ids of the criteria it
settles, in its `settles` field. It commits them under the same branch check, and however often
the loop reruns, an act has one action: a rerun knows a push hold's by its headline and any other
by a criterion it settles. Where the plan changed since, it brings its own action to the plan's
words, unless somebody else wrote on it and it settles the same criteria; one struck is not
entered again. A seed that `close_out.py` refuses is logged and left out, never a failed plan.
The loop renders nothing: the report is the run's to render ([run-loop.md](run-loop.md)), so a stop leaves no
rendered file in the folder for the promotion to find untracked. Every dispatch also names the project's
**change-discipline doc** (`.aiworkflowrc`'s `design_philosophy`) — the same pointer the run
loop's dispatches carry, so the rules a plan's phases will be held to are in view while the plan
is written and reviewed, not discovered at execution.

## The plan doc

`plan.md` is **the one plan** — read by every executor, and by the operator (legibility is a
design goal). The concrete skeleton —
heading levels, the `Target:` line, done-record shape, the `verification.json` schema — is
[plan-template.md](plan-template.md); its shape:

- **Header** (seeded by the plan-slice stage's plan-preparer): the one-liner;
  **requirements/rulings** — `slice.md`'s requirements by reference, and what adds to them, every
  operator ruling included, in the operator's words; this section is authoritative on intent, keeps the operator's words verbatim (what else of the header the writer corrects is
  [plan-writer.md](../agents/plan-writer.md)'s), and is where `/dev:run-slice` records mid-run
  operator answers.
- **Ordering constraints**; **push holds**, the repos this slice must not push, **push order**, the
  order its repos go out in or that a session delivers it, **apps that run too**, those whose tests it
  owes though it changes nothing of them, and **driver rulings**, all four only where the slice needs
  them; **without a criterion**, a requirement a record other than a ruling lets go without one; and
  **not-in-scope**. Which `##` sections the run loop reads is [plan-template.md](plan-template.md)'s.
- **Phases** — `### P<id> — <title>` sections (format details:
  [plan-template.md](plan-template.md)), each opening with its `Target:` line, **self-sufficient by
  reference**: outcome, the few constraints the executor can't figure out, pointers to attachments.
  A phase is what the driver gates and merges together, roughly PR-sized, and its size is the
  writer's call; a section outgrowing ~a page overflows into an attachment. No testing phase and no auto-doc phase — the loop
  owns those — and **no auto-doc content anywhere in the plan**: the doc phase derives its updates
  from the slice's diff and the requirements/rulings; the rulings are the only steering it gets. A
  doc *task* a requirement names is a phase like any other (the doc phase carries no slice task).
- **Done-records** are appended under each phase's own heading (never a new `###`) in
  [plan-template.md](plan-template.md)'s two-part shape: the `**Done (P<id>).**` paragraph and its
  `Later phases:` list, then the record. Finds that affect later phases are edited into those
  phases, where their reader will trip over them.

**`attachments/`** — designs only where the executor genuinely cannot derive them, written at the
altitude a smart dev would want handed to them: a functional description of success, never class
names, pseudo-code, or a specced implementation. Read on demand, never inlined.

**`verification.json`** — outcome-level acceptance criteria, complete against slice.md's numbered
requirements 1:1 in the operator's wording, with evidence citations where a criterion rests on a
code fact. Coverage-preservation criteria allowed; doc-truth universals banned; a sentence about
behaviour that the planning adds says which cases it covers.
Checked off in the run loop's Acceptance; a criterion marked `owed_after` an action the run cannot take,
a held push above all, is settled after the run ([plan-template.md](plan-template.md)).

## The reviewer's charter

What the review checks is the reviewer's own ([plan-reviewer.md](../agents/plan-reviewer.md)).
What the loop adds: the reviewer's dispatch, alone of the loop's, lists the push holds the other
plans under `slices/` and `slices/backlog/` declare, for its check of another slice's held push.
One round, ever — a gap goes to the writer's fix pass, every other finding to the operator.
Verdicts: `go` / `issues` / `questions`.
