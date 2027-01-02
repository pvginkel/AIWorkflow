---
name: plan-slice
description: The planning of a triaged slice, as a stage Pilot runs — a headless session that has the plan-preparer ground the slice and put its requirements asks, registers them, carries the answers into plan.md, launches ${CLAUDE_PLUGIN_ROOT}/tools/plan_loop.py detached and waits on it inside its turn, registers what the loop asks, and at its end promotes the plan. Started by a work item whose brief opens `/dev:plan-slice <slice>`; without Pilot, the operator starts it the same way and writes the answers into the documents.
argument-hint: <slice-number-or-path>, then the brief
---

# Plan Slice

The planning of one triaged slice, as a stage of Pilot. The contract every stage keeps — the
brief, the four ways a turn opens, the documents, the continuation, the clarification, the nudge
and the halt, the cards, the fallback without Pilot — is `${CLAUDE_PLUGIN_ROOT}/docs/pilot.md`.
This skill restates none of it: it says what planning does in each turn, and where the turn ends.

**Keep your context small: the stage may run for days.** The `dev:plan-preparer` grounds the
slice and writes its requirements asks. `plan_loop.py` drives the plan-writer and the
plan-reviewer (`${CLAUDE_PLUGIN_ROOT}/docs/plan-loop.md`), and the plan's shape is
`${CLAUDE_PLUGIN_ROOT}/docs/plan-template.md`. This session launches, waits, registers, carries
out and commits. Delegate a piece of work to a sub-agent when it is separable — an independent
read or search, a component with a clean interface — big enough to repay a fresh session's
reading, and able to hand back a compact result. Do the rest yourself. A read that is large goes
to a sub-agent pointed at the slice folder: the slice whole, a bail's logs. A small one is
yours: a document's answers, one doc, a few tracker calls. Nobody downstream reads a document,
and `slice.md` only for a requirement's words: what reaches the executors is `plan.md`.

Below, `<spec-repo>` is your `.aiworkflowrc`'s `spec_repo`, `<slice>` the path of the folder,
`<spec-repo>/slices/backlog/<NNN_slug>`, of the slice the brief's first line names, which every
tool takes, `<task>` the brief's plan task, and a tool is
`python3 ${CLAUDE_PLUGIN_ROOT}/tools/<tool>`. Run from the target code repo.

- **A sub-agent runs in the foreground**, `run_in_background: false`, its report the Agent
  tool's result (pilot.md § A turn's end is the run's end). Brief it with the slice folder, the
  paths it works on and the section of this skill it follows. It hands back a receipt: what it
  did, with the commits, if it made any, and the path of any store of asks it wrote.
- **An ask is written under `/dev:writing`**: whoever writes one, you or a sub-agent, loads it
  first.
- **The tracker** — the slice card, the cards routed to the slice, the cards a ruling asks for —
  speaks your host convention (`${CLAUDE_PLUGIN_ROOT}/docs/project-contract.md` §3). Load it
  before the first tracker call, yours or a sub-agent's. The slice card's id is `slice.md`'s
  `issue:`.
- **An ask is a document**: a store under `<slice>/asks/` made with `asks.py init … --step
  <task>`: the store records the step once, and `append` and `absorb` take no `--step`. It is
  rendered, registered and backed as pilot.md § The documents says. Commit every store, document
  and file of the folder you changed by name before the turn ends
  (`${CLAUDE_PLUGIN_ROOT}/docs/spec-tree.md`).
- **The spec repo is pushed with each commit** where the brief's grants pre-approve it (pilot.md
  § The brief): every launch of the loop, the first and every rerun, carries `--spec-push`, and
  the loop pushes after each commit. Without that grant, leave the flag off. Your push at the
  stage's end, after its last commit, is the backstop for your own commits: a refused push is
  named in the last message.

## The start

1. **Read the brief** (pilot.md § The brief): the slice from the first line, the ticket from its
   `Ticket:` line, `<task>` from "This work item serves plan task `<id>`". While
   `/work/.quota-limit-halt-requested` exists, do not start: end the turn saying so.
2. **Preflight**: `preflight.py --for plan --slice <slice> --json`. A failure is an `action`
   document: its heading the fix in a line, its body the `fact`, the `fix` and the `output`,
   `--check "preflight --for plan passes its <check> check"`. Register it and end the turn; its
   continuation starts again at this step. Fix nothing in the environment yourself. A failure
   with no slice folder to hold a document — no slice of that name, or no spec repo — ends the
   turn with its last message saying what failed and what fixes it. A pass's notes go into the
   turn's last message.
3. **Prepare**: `plan_loop.py progress <slice> --ground start`, which lists the work item's
   steps before the loop exists and starts the grounding, so that its time counts toward an
   estimate (pilot.md § The progress). Then dispatch `dev:plan-preparer`,
   `run_in_background: false`, with `<slice>`, `<task>` and the ticket.
   It leaves `grounding.md` and `plan.md`'s seeded header in the folder, gives its debrief into
   the folder, commits nothing (step 4 commits its files), and hands back the path of its store,
   `asks/<n>-requirements.json`, or `nothing to ask`.
4. **Put the requirements**: `plan_loop.py progress <slice> --ground done`, which ends the
   grounding and makes the preparer's entry in `plan_debrief.json`, where it waits for the
   loop's end, in this work item or a later one. Then `asks.py render <store>`, register the
   store's `.md` beside it, attach `grounding.md` and `slice.md` to it, commit `plan.md`,
   `grounding.md`, `plan_debrief.json` and `asks/` by name, and end the turn. With nothing to
   ask, commit `plan.md`, `grounding.md` and `plan_debrief.json` and go to
   [the loop](#the-loop).

## The loop

**Launch, detached**: `plan_loop.py run <slice> --detach --step <task> --spec-push`. It returns
once the loop holds the slice, its last lines the `next:` wait and its `timeout:`. A rerun is the
same command; the loop takes it up where it paused and always dispatches the writer's fix pass after
a review. Refused (exit 2) because another plan loop holds `plan.lock`, the loop is live: wait on
it, `plan_loop.py wait <slice>`. Refused because the slice's run loop holds `run.lock`, re-planning
would rewrite the queue it executes: that is an `action` document as in the start's step 2. Any other
launch that starts no loop, whatever its exit, wrote no `plan_bailout.json`: its reason is what it
printed, and [an error](#an-error) says what to do with it.

**The close-out report is the loop's.** The loop creates the slice's `close-out.json` and commits
it before its first dispatch, and at exit 0 it seeds the report's actions from the plan
(plan-loop.md). A slice that has not run yet already holds it: leave it alone.

**Wait**: run the `next:` line's `wait` in the foreground, the Bash call's `timeout` the one
the `timeout:` line under it names, the tool's maximum; `wait` returns a minute inside that cap, or within nine
minutes where the host sets none.

**Every wait is that long, the last like the first.** After one, Claude Code may remind you that a
command was slow and that slow commands are to finish sooner, or that the user has not heard from
you in a while. Neither is about this wait. It watches a loop that runs on its own, so a shorter
wait finishes nothing sooner, and each extra call reads your whole conversation again. Pilot shows
the loop's steps as `wait` sends them, so no status text is owed either. Run the `next:` line as it
stands, with no `--for` and no shorter `timeout`, however often a reminder comes.

`wait`'s exit code is a signal, and the lines it prints are all there is to read:

- **5, running** — run the new `next:` line again at once. Read nothing in between.
- **6, gone** — the loop died with no exit recorded: run the `next:` relaunch, with
  `--spec-push` added where the brief grants it, then wait again.
- **2, refused** — the wait took nothing: its `--for` was too short for a loop that still runs.
  Run the `next:` line the refusal prints, as it stands, under the `timeout:` it names.
- **0, ended** — act on `ended: exit <n>`:

| The loop's exit | The turn |
|---|---|
| **0**, plan complete | [the promotion](#the-promotion) |
| **4**, the writer's questions or the review's findings | register the `document:` line's file; attach `plan.md`, and for a review its prose, `plan_review_rN.md`; commit `asks/`; end the turn. With no `document:` line, put the hand-back file as a `question` document first: `plan_state.json`'s `pending_questions` names the writer's, and its `pending_review` the round of the review's `plan_review_r<N>.json`. |
| **3**, a bail, or **1** | [the diagnosis](#an-error) |
| **7**, halted | end the turn, its last message the `halted:` line |
| **130**, interrupted | someone stopped the loop: end the turn saying where; a nudge resumes it |

The loop goes on from a newer installed plugin by itself, and the `next:` line then names that
one's `tools/`. A `plugin_version` bail says why it could not: rerun from the installed `tools/` path
`plan_bailout.json` names, not from `${CLAUDE_PLUGIN_ROOT}`, since this session's copy is the stale
one. One that comes back at once is [an error](#an-error), its cause in the bail's details or at the
end of `plan_log.txt`.

## An error

Diagnose the bail by this section: yourself where `plan_bailout.json` and the files it names
are a small read, through a sub-agent where they are not. They are read before anything is
decided, `plan.md`'s requirements and rulings among them; the loop's message is a diagnosis from
a process that cannot see the plan, not an instruction. Then the root cause:

- **Mechanical or environmental, and the workflow's** — a stale checkout, a wrong path, the spec
  repo checked out off its base: fix it and say so, rerun the loop and wait.
- **An environment fact only the operator can change** — a tool, a service or a secret this
  environment does not have: an `action` document, its check the fact. Where the config already
  declares it, that action is [the restart](#the-restart).
- **Anything else** — a `decision` store: the diagnosis, and of retry, change the plan and stop
  here the options that are live, with a recommendation. Render and register it, attach
  `plan_bailout.json` and the files it names, commit and end the turn.

## The continuation

Read back the documents Pilot's message names and carry them out by this section and pilot.md
§ The continuation, each with `asks.py absorb <document>`. A ruling that takes the slice whole to
carry out — a split, an adjacent slice pulled in — is a sub-agent's. Every ruling lands in
`plan.md`'s `## Requirements / rulings` in the operator's words, a ruling that corrects an earlier
one replacing it in place, and is committed by name before anything is launched, with each
document Pilot wrote back and the store its `absorb` updated (`asks/<n>-<slug>.md` and `.json`)
in the same commit: the next writer reads the plan, not the document, and `plan_loop.py` refuses
a launch over any file of the slice folder left uncommitted. A reading of the preparer's in that
section that depends on the ruling ("if the decision rules …") is rewritten in the same commit to
the branch that was ruled, still marked the preparer's: every role after reads the header
verbatim, and a branch the ruling closed rides into every round.

**The project's change-discipline doc binds that commit**: the file `.aiworkflowrc`'s
`design_philosophy` names, relative to the repo root. Whoever carries the rulings in, you or the
sub-agent, reads it before writing them. What it says a ruling moves with it, such as a row of
another design document or a check to run over it, is done in the ruling's own commit, whatever
the ask said of who does it, and is never left to the plan-writer or the doc phase. A project that
names no doc has nothing to read here: only the run's preflight requires the key.

Two readings beside pilot.md's:

- **A hedged answer is not a ruling.** One that rules conditionally ("if X, then fine") has its
  condition checked; where it holds, the ruling stands as given, and where it does not, the ask
  goes again in a new document with what was found.
- **A note that asks back is answered**, under `/dev:writing` § A question back, in a new
  document that puts the ask again.

**A ruling that changes another slice** — sends it a card, or changes what it is to build — is
written where that slice still reads, whatever the document asked, in the same commit that lands
the ruling in `plan.md`. The roles of a run have no tracker access, so a move the tracker alone
records reaches none of them.

It quotes and cites as `/dev:triage` does (its step 7):

- **Quoted**: the operator's answer; the option or the proposal it took, where that is what the
  other slice is to build; and, of a card it sends, the card's ask and the operator's passages.
- **Cited**, by file and quoted line (`${CLAUDE_PLUGIN_ROOT}/docs/spec-tree.md` § Citing a line):
  the ruling in this slice's `plan.md`, the ask at its heading in this slice's
  `asks/<n>-<slug>.md`, and the rest of the card.
- **A card gets a file to be cited from**: `card_<ID>.md` in this slice's folder, in the same
  commit, the card as the tracker holds it: its `### <ID> — <title>` heading, then its marks,
  description and comments as one blockquote, `> ` on every line and `>` alone on a blank one.

By where that slice stands:

- **Being planned**: its folder holds a `plan_state.json` whose `phase` is not `done`, whatever
  its `plan.md` holds, or, before its loop's first run, a `plan.md` with the `## Requirements /
  rulings` section its preparer seeded and no phase: its requirements are put, and its
  `slice.md` is read. Its `plan.md` is its own stage's — the writer's, or the continuation's that
  carries its requirements in — and an edit there races it. Append to `incoming_rulings.md` in
  its folder, creating it, one bullet, `- Ruling (<date>), from slice <NNN>'s planning: <the
  ruling, in the operator's words>`, then the citations. What is quoted of a card goes under it as a
  blockquote indented two spaces, its first line `> **<ID> — <title>**`. No heading: the file's text
  joins that plan's rulings section as it stands, and its loop folds it in before its next writer
  pass, the first one included (plan-loop.md, *A ruling from a sibling slice*).
- **Still unplanned**: one `close_out.py fold` would fold into its `slice.md`, a `<number>_*`
  folder in `slices/` or `slices/backlog/` still to run, with no `plan.md` its preparer
  seeded. Append, at the end of its `slice.md`, a heading of its own, `## <ID>, from slice
  <NNN>'s planning` (`## From slice <NNN>'s planning` for a ruling with no card). Under it, the
  ruling with its date, what is quoted of a card, and the citations.
- **Planned, running or not filed yet**: a planned or running slice reads neither file again,
  and a slice not filed yet has no folder. The ruling is not carried out as ruled, and it comes
  back as an ask, as below.

**An environment change the run needs** — a secret, a tool, a service, a checkout, a port — is
committed in the repository whose environment runs the slice, once `kc env check` passes its
`config.yaml`, and pushed to its default branch now, before the loop runs, where the grants
pre-approve that push; where they do not, the push comes back as an ask, as below. Pilot makes the
run's environment from that branch (pilot.md § A turn's end is the run's end), so a change left
unpushed never reaches the run. One that brings a tool, a service, a secret or a checkout is
needed here too, so once it is pushed this turn ends on [the restart](#the-restart), not on the
loop's launch.

By what the document asked:

- **The requirements.** Besides the rulings:
  - a ruling that forbids pushing a repo needs its `- <repo> — <why>` bullet under
    `## Push holds`, one that has an app's tests run too its `- <app> — <why>` bullet under
    `## Apps that run too`, and one that waives a target's gate, accepts a red lint, build or test,
    or authorizes a promotion its `## Driver rulings` bullet (`gate`, `accept`, `prd`;
    plan-template.md). Without it the driver runs the rule the ruling bent. An in-phase push
    ruled lands as its ordering constraint too;
  - a repository to create, ruled so, is created now, as
    [below](#a-repository-the-slice-creates);
  - a card, a `card:` proposal agreed or `Card it` picked, is filed now, its parent as pilot.md
    § Cards has it, its text the ask's section as the document showed it;
  - a project picked for an urgent fault is started first of all, as pilot.md § An urgent fault
    outside the slice says;
  - a slice split, or an item kicked back, gets its folders from the allocator under
    `/dev:triage`'s conventions, and an adjacent slice pulled in is absorbed as the preparer
    absorbs a card;
  - an arch design first, or the slice cancelled: planning stops here, nothing is launched, and
    the turn ends saying so.
- **The loop's questions or review.** The rulings alone; the rerun's fix pass applies them to
  the phases and `verification.json` (plan-loop.md).
- **An action, done.** Nothing to write: the step that raised it runs again, a restart's
  [below](#the-restart).
- **The error's decision.** Retry reruns; change the plan lands as a ruling does. Stop here lands
  as a ruling too, and planning stays stopped where it stood, resumable by a later
  `/dev:plan-slice` of the slice; the turn ends.
- **An answer deferred** takes its subject out of the slice: a line under `## Not in scope`
  quoting its `to`. Where the plan cannot go on without it, planning stops as stop here leaves
  it.

Then launch the loop, or rerun it, and wait, unless this environment owes a restart. What could
not be carried out as ruled becomes a store of asks, rendered and registered, and the turn ends on
it instead, a restart owed being one more ask of that store.

### The restart

A config change reaches a running environment only at a restart, and the plan loop runs in this
one: its roles use what the change brings, and its check at GO bails on a tool, a service or a
secret the pod lacks, after the whole plan is written. A restart ends every session in the pod, so
you never run it. It is an `action` for the operator or Pilot, put before the loop is launched:

- **Its heading**: `Restart <repo>'s planning environment for <what the change brings>`.
- **Its body**: the environment, by the id `KUBECODER_ENVIRONMENT_ID` holds; how it is done, from
  outside or with `kc env restart` in a shell of it; that Done is given once the environment runs
  again and its setup has ended, since the planning goes on at that answer; what the pushed change
  adds and what planning needs it for; and that a restart ends every session there and keeps
  `/work` and this conversation.
- **Its check**: the facts the restart brings, one for each thing the change adds: `env <NAME>` for
  a secret, `kc env describe lists <name>` for a tool or a service, `<path> is cloned` for a
  checkout.

Commit everything the turn wrote before it ends. The continuation that reads the action done looks
at each fact of the check itself: a tool among `kc env describe`'s sections, a service among its
services, a checkout by its folder, and a secret by its variable's name (`compgen -e`) or
its file's path, never a value. With all of them there, prove a seed that waited for one
([below](#a-repository-the-slice-creates)) and launch the loop. With one missing, launch nothing:
the restart is asked again, in a new document that says what was found.

### A repository the slice creates

Created before the loop runs, with a manifest in it: the plan loop's dry run clones every
`github:` target, and one without a `.kubecoder/project.yaml` has no gate. Build its first commit
locally in `/work/scratch/<Repo>` (`git init -b main`): the README and a seed
`.kubecoder/project.yaml` whose `test` needs no file in the repo. For a deploy repo that is a read
of the pinned upstream chart, by the chart's `type`:

- **an application chart**: `helm template <name> <chart> --repo <url> --version <pin>`;
- **a library chart**, which helm refuses to template: `helm show chart <chart> --repo <url>
  --version <pin>`, which proves that the pinned version is there and reads as a chart.

Where helm stops on a repository its own config lists (`no cached repo found`), the statement
gives it an empty one: `env HELM_REPOSITORY_CONFIG=/tmp/seed-repos.yaml
HELM_REPOSITORY_CACHE=/tmp/seed-cache helm …`.

Prove the seed with `kc project test` from that directory, commit, and push with `gh repo create
<owner>/<repo> --private --source . --push`, not `--add-readme`, which writes a README-only first
commit on GitHub. A seed whose tool this environment does not run yet is pushed unproven, since
the restart that brings the tool also clones the repo where the config lists it. It is proved
after [the restart](#the-restart), before the loop is launched, and one that goes red then is
fixed and pushed first. Leave the clone clean, for the driver adopts it, and record the seed and
its commit in `## Requirements / rulings`: the phase that builds the repo replaces it with the
real manifest.

## The promotion

At exit 0, in this order:

1. An `incoming_rulings.md` in the folder came after the loop's last fold: relaunch the loop and
   wait, as [the loop](#the-loop) does. It folds the file and takes one writer pass, and its exit
   0 brings you back here.
2. `run_loop.py run <slice> --dry-run` — the plan parses, every `Target:` resolves, the gates
   print. A failure is [diagnosed](#an-error) as a bail is.
3. **Your debrief.** `debrief.py input <slice> --stage plan` prints the loop's ask of you, every
   debrief its agents gave, the preparer's first, in order, and the plan's figures: its rounds and
   its durations. Read it yourself, not through a sub-agent. Then give your own as it asks, on the
   stdin of `debrief.py give <slice> --stage plan`, which keeps it in the folder's debrief file
   beside theirs and hands the whole to Pilot where Pilot takes it, a line in `plan_log.txt` saying
   what came of it. Your debrief is the file's, never the turn's last message. Only the turn the
   loop completes in gives one, this one: a turn that hands back before the loop completes, on the
   requirements, a question, an error's diagnosis, a halt or a stop, gives none.
4. `git mv <spec-repo>/slices/backlog/<NNN_slug> <spec-repo>/slices/<NNN_slug>`, and commit the
   move with the loop's `plan_state.json`, `plan_debrief.json` and `plan_log.txt`, staged by
   name; drop a stale
   `plan_bailout.json` and the emptied `plan.lock`. The folder is clean after. No document of the
   slice is open at exit 0, so the move is safe (pilot.md § The documents).
5. Bring the tracker in line with the plan. The slice card goes from triaged to
   planned, its highlights matching the plan's scope where planning moved it. Each card
   `grounding.md` names as routed to the slice and still open is closed as the convention closes
   an absorbed task where the plan carries its ask, and is left open with a comment quoting the
   ruling where it does not. A card triage already closed as absorbed stays the slice's subtask
   either way: where the plan does not carry its ask, it flips to `Won't Do` with a comment
   quoting why — the ruling, or the premise the grounding found false — as the convention flips
   an absorbed task whose requirement planning rules out.
6. End the turn, its last message the plan's path and its phases, counted: one line, whole and on
   its own.

   **A planning that registered no document in any of its turns adds one paragraph**, so one whose
   `asks/` holds none: nothing else shows Pilot what the plan left out, and Pilot checks it against
   its plan notes. The paragraph stands under the line, after a blank one, and closes the message.
   It names each thing `plan.md`'s `## Not in scope` cuts, and each part of a requirement the plan
   took from another slice or gave to one, that slice by its number and what it builds; the
   `Grounding:` lines of `## Requirements / rulings` hold those moves. Each comes with its ground
   in a clause: the passage of the record or the operator's words that rule it. Read them off
   `plan.md` as it stands now, and write under `/dev:writing`. Where the plan cut nothing and moved
   nothing, the paragraph is one sentence saying so.

## The clarification

Answer each question from the slice folder — `grounding.md`, the asks, `slice.md`, `plan.md` —
under `/dev:writing` (pilot.md § The clarification): yourself where one document settles it,
through a fresh sub-agent pointed at the folder where the answer takes the slice whole. The
turn's last message is the answers, a sub-agent's as it gave them.

## The nudge

Carry on from where the session stood (pilot.md § The nudge and the halt): a loop still live is
waited on (`plan_loop.py wait <slice>`); one that exited 7 or 130 is rerun and waited on; a
document still unanswered is left as it is, and the turn ends; one answered in place is read back
as the continuation reads it. A start that ended before its document was registered takes the
step it stood at again.

## Bounds

- **Planning is not yours**: no grounding, no phases, and no plan text but the rulings this skill
  has you carry in. Never answer a pending question from your own judgment.
- **Notify nobody, and tell nothing outside a document.** Pilot puts what the operator needs in
  front of them. The turn's last message is one line, the one this skill names where the turn
  ends, else where the stage stands with the path of each document the turn registered or
  printed (pilot.md § The turns). Nothing comes before it in that message: no retelling of a
  document, no summary of the work, no finding, no offer and no question — an ask is a document,
  and a finding is the close-out's. The one paragraph that may follow it is
  [the promotion](#the-promotion)'s, step 6.
- **The loop outlives this session.** A later session meets the `plan.lock` refusal while the
  loop lives, and waits on it. `plan_loop.py stop <slice>` interrupts it as Ctrl-C would. A loop
  is dead only when `plan_log.txt` has gone quiet, never on `ps`, which sees only this pod.
- **Running is a separate work item.** Do not start `/dev:run-slice`.
