---
name: run-slice
description: The run of a planned slice, as a stage Pilot runs — a headless session that launches ${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py detached and waits on it inside its turn, registers what the run asks as documents, carries the answers back into the run, and at the run's end registers the close-out and carries out its answers. Started by a work item whose brief opens `/dev:run-slice <slice>`; without Pilot, the operator starts it the same way and writes the answers into the documents.
argument-hint: <slice-number-or-path>, then the brief
---

# Run Slice

The run of one planned slice, as a stage of Pilot. The contract every stage keeps — the brief,
the four ways a turn opens, the documents, the continuation, the clarification, the nudge and the
halt, the cards, the fallback without Pilot — is `${CLAUDE_PLUGIN_ROOT}/docs/pilot.md`. This skill
restates none of it: it says what the run does in each turn, and where the turn ends.

**The loop drives the slice, not you.** `run_loop.py` owns every phase's round and every step after
the last phase, its pushes among them, on the brief's grants or the operator's word at the start's
step 3 (`${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md`). What it records is
`${CLAUDE_PLUGIN_ROOT}/docs/runner-state.md`, and the close-out report is
`${CLAUDE_PLUGIN_ROOT}/docs/close-out.md`. This session launches, waits, registers, carries out
and commits, and keeps its context small over a run that may last days. Delegate a piece of work
to a sub-agent when it is separable — an independent read or search, a component with a clean
interface — big enough to repay a fresh session's reading, and able to hand back a compact
result. Do the rest yourself. A read that is large goes to a sub-agent pointed at the slice
folder: a bail's logs, the slice whole. A small one is yours: a document's answers, one doc, a
few tracker calls.

Below, `<spec-repo>` is your `.aiworkflowrc`'s `spec_repo`, `<slice>` the path of the folder,
`<spec-repo>/slices/<NNN_slug>`, of the slice the brief's first line names, which every tool
takes, `<task>` the brief's plan task, and a tool is
`python3 ${CLAUDE_PLUGIN_ROOT}/tools/<tool>`. Run from the target code repo.

- **A sub-agent runs in the foreground**, `run_in_background: false`, its report the Agent
  tool's result: a turn never ends to wait for one. Brief it with the slice folder, the paths it
  works on and the section of this skill it follows; it hands back a receipt — what it did, with
  the commits, and the path of any store of asks it wrote.
- **The tracker** — the slice card, the cards an entry or a ruling asks for — speaks your host convention
  (`${CLAUDE_PLUGIN_ROOT}/docs/project-contract.md` §3). Load it before the first tracker call,
  yours or a sub-agent's: nothing in the pipeline loads it for you. The slice card's id is
  `slice.md`'s `issue:`.
- **An ask is a document**: a store under `<slice>/asks/` through `asks.py` (`init`, `append`,
  `render`), its words under `/dev:writing`, which whoever writes it loads first, `--step
  <task>`, registered and backed as pilot.md
  § The documents says. Commit every store and document by name before the turn ends
  (`${CLAUDE_PLUGIN_ROOT}/docs/spec-tree.md`).
- **The spec repo is pushed with each commit** where the brief's grants pre-approve it (pilot.md
  § The brief): every launch of the loop below, the start's and every resume, carries
  `--spec-push`, and the loop pushes after each commit. Without that grant, leave the flag off.
  Your push at the stage's end, after its last commit, is the backstop for your own commits: a
  refused push is named in the last message.
- **A push that deploys needs the grant or the operator's word.** Where the brief carries grants that
  do not pre-approve one, every launch, the start's, every resume and the fixes pass's, ends on
  `--ask-push` and behind it the repos they agreed to, each named as a phase names its `Target:`: those
  of the start's push ask, and each one agreed to since. With none agreed to it stands alone. The driver
  then asks before the first push of any other. A launch whose brief pre-approves it by now carries
  `--no-ask-push` in its place.
- **You push no commit of a code repo to a topic branch**, though the brief's grants allow it and ask
  that no work stays committed here alone. What stands here unpushed has not passed the project's checks,
  and a check may have held it or the driver put it aside, while a topic branch is as public as the base.
  Before each turn that ends with none of your documents open, a halt's and a stop's among them, keep
  those commits in a bundle instead, in the brief's folder for files between sessions, as pilot.md
  § Commits that are not out says. The turn's last line names the file.

## The start

1. **Read the brief** (pilot.md § The brief): the slice from the first line, the ticket from its
   `Ticket:` line, `<task>` from "This work item serves plan task `<id>`". While
   `/work/.quota-limit-halt-requested` exists, do not start: end the turn saying so.
2. **Preflight**: `preflight.py --for run --slice <slice> --json`. A failure is an `action`
   document: its heading the fix in a line, its body the `fact`, the `fix` and the `output`,
   `--check "preflight --for run passes its <check> check"`. Register it and end the turn; its
   continuation starts again at this step. Fix nothing in the environment yourself: a dirty tree,
   a refused pull or a clone not made is the action's, and a restart ends this session. A failure
   with no slice folder to hold a document — no slice of that name in the spec repo, or no spec
   repo — ends the turn with its last message saying what failed and what fixes it.
3. **A push that deploys asks first.** Where the brief carries grants that do not pre-approve a
   push that deploys — Pilot's text while auto pilot is off — and preflight's pass says `push`
   is `enabled` and `deploys`, the run's pushes go to the operator before anything moves. The
   repos are the code repos `run_loop.py run <slice> --dry-run` names as `target=` and the one the
   run starts from, whose docs the run writes, less any `## Push holds` already holds; the spec
   repo's push is pre-approved and is not asked.
   `asks.py init <slice> push --title "Slice <NNN>'s pushes" --step <task>`, then one
   `decision`: its headline the pushes in a line; its body the repos, why a push of theirs
   counts as deploying — `.aiworkflowrc` says so, or it says nothing and the default takes a
   push not known to be harmless as one that deploys (preflight's `deploys_stated`) — and what
   a push of each is known to reach, read from the project's procedure doc (`.aiworkflowrc`'s
   `[test_phase] strategy`): the pipeline or the stage it starts, or plainly that the doc names
   none; and its `--proposal` the line Agree pushes on ("Push this run's commits to `<repos>` once
   it is built and reviewed, and deploy them"). Render it, register it, commit `asks/`, and end the
   turn. It is asked once a run: a start that finds it answered goes on as the continuation says,
   and with every such repo held there is nothing to ask.
4. **Move the slice card** from planned to in progress, unless an earlier run moved it.
5. **Launch, detached.** First look for commits that an earlier turn of this slice kept, and take them
   in (pilot.md § Commits that are not out): the loop does not see that they are missing, and delivers
   without them. Then `run_loop.py run <slice> --detach --step <task> --spec-push`, with
   `--resume` where `<slice>/state.json` exists. Where that run was stopped on what the slice owes
   (`bailout.json`'s `reason: owed_hold`), what is settled since is struck first, as
   [the continuation](#the-continuation) says. The launch returns once the run holds the slice, its
   last lines the `next:` wait and its `timeout:`. Refused (exit 2) because another driver holds the
   slice, or because the driver `state.json` records still runs, the run is live: wait on it,
   `run_loop.py wait <slice>`. One that exits 3 wrote `bailout.json` and is [an error](#an-error).
   Any other refusal — no plan, an agent definition missing — is an `action` document as in step 2.
6. **Wait**, as below.

## The wait, and the run's end

Run the `next:` line's `wait` in the foreground, the Bash call's `timeout` the one the
`timeout:` line under it names, the tool's maximum; `wait` returns a minute inside that cap, at
most 55 minutes, or within nine minutes where the host sets none.

**Every wait is that long, the last like the first.** After one, Claude Code may remind you that a
command was slow and that slow commands are to finish sooner, or that the user has not heard from
you in a while. Neither is about this wait. It watches a loop that runs on its own, so a shorter
wait finishes nothing sooner, and each extra call reads your whole conversation again. Pilot shows
the run's steps as `wait` sends them, so no status text is owed either. Run the `next:` line as it
stands, with no `--for` and no shorter `timeout`, however often a reminder comes.

`wait`'s exit code is a signal, and the lines it prints are all there is to read:

- **5, running** — run the new `next:` line again at once. Read nothing in between: no log, no
  state, no word to anyone.
- **6, gone** — the driver died with no exit recorded (a host restart, a kill): run the `next:`
  relaunch, with `--spec-push` added where the brief grants it, then wait again.
- **2, refused** — the wait took nothing: its `--for` was too short for a loop that still runs.
  Run the `next:` line the refusal prints, as it stands, under the `timeout:` it names.
- **0, ended** — act on `ended: exit <n>`:

| The run's exit | The turn |
|---|---|
| **0**, complete | [the close-out](#the-close-out) |
| **4**, a question | `reason: prerun_action` goes to [the actions owed before the run](#the-actions-owed-before-the-run) first. Otherwise, register the `document:` line's file; attach `plan.md` and every file an `attach:` line names; commit `asks/` and those files; end the turn. With no `document:` line, put `bailout.json`'s details as a `question` document first. |
| **3**, an error, or **1** | [the diagnosis](#an-error) |
| **7**, halted | keep what is not out (pilot.md § Commits that are not out); end the turn, its last message the `halted:` line and the file kept |
| **130**, interrupted | someone stopped the driver: keep what is not out, as at 7; end the turn saying where, and the file kept; a nudge resumes it |

The driver goes on from a newer installed plugin by itself, and the `next:` line then names that
one's `tools/`. A `plugin_version` bail says why it could not: relaunch from the installed `tools/`
path `bailout.json` names, not from `${CLAUDE_PLUGIN_ROOT}`, since this session's copy is the stale
one. One that comes back at once is [an error](#an-error), its cause in the bail's details or at the
end of `log.txt`.

## The actions owed before the run

A `prerun_action` bail stops on actions the run needs done before it starts, and an earlier
task may have done one already. Check, by this section, each open one whose check is `manual` or
that has none. One with a check the driver can run is left as it is: the driver has evaluated
that check, and a strike does not make a failing one hold.

- **An action is shown done by reading only**: the tracker, a file or a version in a tool
  container through `cexec`, the registry, a fetched origin. The action itself is never done
  here: a push, a merge, a publish or a restart stays the operator's, as at the start's step 2.
  The environment read is this one, the one that runs the slice, whatever environment the
  action names.
- **What is shown done is struck**:
  `close_out.py strike <slice> <id> --reason "checked: <what it read, and what that showed>" --by
  run-slice`, then the store committed by name. A fact that cannot be read, or one that falls
  short of what the action's body says done means, leaves the action open.

With one struck or more, commit `asks/` and resume the run (`run_loop.py run <slice> --resume
--detach --spec-push`), then wait: the driver evaluates again and, with any left open, bails once
more on a document holding only those. That bail, following a resume this section made, is
registered as the exit-4 row says, without a second check. With none struck, register the
bail's document as that row says.

## An error

Diagnose the bail by this section: yourself where `bailout.json` and the files it names are a
small read, through a sub-agent where they are not, a phase's logs or its transcripts. They are
read before anything is decided, `plan.md`'s requirements and rulings among them. The driver's
message
is a diagnosis from a process that cannot see the plan, not an instruction: "push it, then
resume" over a repo the plan holds is a ruling losing to a state check, and what a working tree
says is never on its own evidence of the right move. When the plan and the driver disagree, the
plan wins and the operator decides. Then the root cause:

- **Mechanical or environmental, and the workflow's** — a stale checkout, a dead service, a wrong
  path in a `Target:`, the spec repo checked out off its base: fix it and say so, resume
  (`run_loop.py run <slice> --resume --detach --spec-push`) and wait.
- **A spec-repo merge the plan resolves** — the `blocked` bail on a branch that "does not merge
  cleanly" into the spec repo's base, where `plan.md` says how every hunk of every conflicted
  file resolves: a done-record's `Record.` or a ruling that foresaw the other edit. In the shared
  tree and in one sitting, since another run may commit to that base meanwhile: merge the
  branch as the bail names it, resolve each hunk as the plan words it, stage only the conflicted
  files, and commit, the message naming the plan line that resolved each hunk. Then resume and
  wait, as above. A hunk the plan does not resolve aborts the merge
  (`git merge --abort`), and the bail is the next case's.
- **A run whose tail an older plugin began** — the `protocol_failure` whose details open "this run
  was past its coding phases when it stopped": an `action` document, the operator's, its body the
  details, which name the two ways to finish it. Neither is yours, and neither a resume nor a fresh
  run takes it on.
- **Anything else** — a `decision` store: the diagnosis, and of retry (the resume, once what the
  diagnosis names is done), change the plan and stop here the options that are live, with a
  recommendation. Render and register it, attach `bailout.json` and the files it names, commit
  and end the turn.

Never by telling an agent to work around it, never by patching application code, never by
re-running suites or re-deriving an agent's work.

## The continuation

Read back the documents Pilot's message names and carry them out by this section and pilot.md
§ The continuation; the close-out's, and a document its continuation registered, by
[its own](#the-close-out-answered). A run's ask is read back with `asks.py absorb <document>`, and
its ruling lands by what it answers. `Stop the slice`, wherever it is offered, is stop here, below.

- **A question or a plan problem** — the ruling into `plan.md`'s requirements and rulings section
  in the operator's words, committed by name before the resume: the next writer reads the plan,
  not the document. A ruling that corrects an earlier one replaces it in place. One that forbids
  pushing a repo needs its `- <repo> — <why>` bullet under `## Push holds`; one that waives a
  target's gate, accepts a red lint, build or test or authorizes a promotion needs its `## Driver
  rulings` bullet (`gate`, `accept`, `prd`; `${CLAUDE_PLUGIN_ROOT}/docs/plan-template.md`). Without
  it the driver bails over the ruling again. One that has an app's tests run too needs its `- <app> —
  <why>` bullet under `## Apps that run too`, or the full test run leaves that app out. A plan problem
  or a follow-up cap is corrected in `plan.md` as the ruling says.
- **The driver's review question** (`reason: review_question`) — whatever they chose, their words
  go into `plan.md`'s requirements and rulings section, as a question's ruling does. The driver
  reads the bullet beside them, under `## Driver rulings`, `R<n>` the review the question's headline
  names:
  - `Fix once more`: no bullet. The resume appends the further fix phases.
  - `Go on`: `- proceed R<n> — <their words>`. Without it the resume spends a fix round and asks
    again.
  - `Take it out`: first [out of the commit](#out-of-a-commit), then `- rewrite R<n> <the ids so
    settled> — <their words>`. Every other finding of the question gets its fix phase.
  - Some taken out and on with the rest: both bullets, for the same `R<n>`.
- **The driver's question on a red** (`reason: red_question`), one decision per red command —
  their words into the same section, and:
  - `Fix once more`, or `Fix it in a phase` for a red no phase was made for yet: the resume appends
    the phase. The answer holds for the tree the question was asked on, so commit nothing in a code
    repo first.
  - `Go on`: the bullet `bailout.json`'s details give for that command, `- accept <target> <verb> —
    <their words>`, under `## Driver rulings`. Without it the resume spends a phase and asks again.
- **A check that holds the push** (`reason: delivery_hold`) — the resume runs the check again:
  - `Clear it`: what it names has to be put right first. What kept the check from running, you put
    right as the answer says. What has to come [out of a commit](#out-of-a-commit) is the operator's
    to take out, unless their words hand it to you: then exactly what they name. Words that the
    check asks for in its output, the ids of hits that are none say, it reads as it does `Accept it`.
  - `Accept it`, or `Retire it` on a check that `.aiworkflowrc` no longer names: nothing to write.
    The check reads the first in the document itself, and the driver the second. Commit the document
    as Pilot wrote it back, and change neither it nor the check.
- **What another run left where this one pushes** (`reason: another_run`):
  - `Let them out`: nothing to write. The driver reads it in the document itself, from a person alone.
    Commit the document as Pilot wrote it back.
  - `Keep them back`: stop here, below. The slice the question names is another work item's.
- **A push nobody was asked about** (`reason: push_ask`) — `Agree`: the resume's `--ask-push` names that
  repo beside the others. Any other answer holds it, as the run's pushes below have it.
- **A red build nobody settled** (`reason: delivery_red`):
  - `Build it again`: resume, and start no build yourself. The driver starts it, under the devlock
    and with the project's checks round the push, and one started by hand has neither.
  - `Fix it in this slice`: a phase at the end of `plan.md`, under `plan-template.md`'s rules, its
    `Target:` where the document's evidence puts the fault, its section that evidence, the logs by
    path, and the operator's words.
  - Which repo goes first, where the fix waits in another one: `Push <repo> first`, resume, and the
    driver does it; `I push the fix alone`, resume once that commit is on the repo's origin, and push
    nothing else of it.
- **What the slice owes before it goes out** (`reason: owed_hold`), one ask per close-out entry,
  under the entry's id. The answer is written where the driver reads it, on the entry, and
  committed by name before the resume; an entry left as it was is asked again.
  - `Go on`: `close_out.py note <slice> <id> --by run-slice --clears push --text "the operator:
    '<their words>'"`, and the same with `--clears test` for an entry owed before Acceptance;
    one owed before both takes both notes. Their words go in as they gave them, whatever stands in
    them. An answer `by: agent` goes in as `chosen by Pilot: '<its words>'; the operator did not
    decide this`.
  - `Fix it first`: a phase at the end of `plan.md`, under `plan-template.md`'s rules, its
    `Target:` where the entry says the fix lives, its section the entry, by its id and as it
    stands in the report, and the operator's words. Its writer strikes the entry.
  - `Reword it`: the criterion in `verification.json` reworded to what the plan and its rulings
    require and no further, their words above both, then the entry struck, the reason naming the
    criterion and quoting them.
  - An answer that names one of a decision's own options: `Fix it first`, or `Reword it` where
    that is what the ask offers, with the option written as the operator's choice; the option in
    effect is `Go on`.
  - An action, done: as a pre-run action is, below. One they go on without: the note of `Go on`.
  - `Stop the slice`: the entry is owed still when the slice is started again. Read then what became
    of it, printing nothing of a secret, and where it is settled strike it before the resume:
    `close_out.py strike <slice> <id> --reason "checked: <what you read>" --by run-slice`. It is
    settled where the code no longer has what it describes, and, for a secret or a text that must not
    go out, no commit its repo has not pushed holds it either; a criterion, where it reads as the plan
    and its rulings require. One left as it is, the run asks about again.
- **A run's action, done** — what was pasted back with its Done, the block's `note`, into
  `plan.md`'s requirements and rulings section, under the action's headline, as a question's
  ruling lands and committed the same way before the resume: the role the run resumes reads it
  there.
- **The run's pushes** — `Agree`: the start goes on at its step 4. Any other answer holds every
  repo the ask named: a `- <repo> — <their words, quoted>` bullet each under `## Push holds`,
  committed by name, and then the start's step 4. The run pushes none of them, and the close-out
  carries each held push as an action. Deferred, the run is not started, as stop here leaves it.
- **A pre-run action, done** — one whose check is `manual`, or that has none, is struck in the
  close-out store, `close_out.py strike <slice> <id> --reason "done: '<their note>'" --by
  run-slice`, and committed; one with a check is the run's to evaluate when it resumes.
- **An environment or preflight action, done** — nothing to write: the start, or the run when it
  resumes, checks it again.
- **The error's decision** — retry resumes; change the plan lands as a ruling does above, then
  the resume. **Stop here** lands as a ruling too, and the run stays stopped where it bailed,
  resumable by a later `/dev:run-slice` of the slice; the turn ends. Nothing is registered for the
  close-out of a run that has not ended.
- **An ask the run waits on, deferred** — the run stays stopped, as stop here leaves it.

Then resume the run (`run_loop.py run <slice> --resume --detach --spec-push`) and wait. What
could not be carried out as ruled becomes a store of asks, rendered and registered, and the turn
ends on it instead.

### Out of a commit

What a commit must not carry comes out of the commit that has it, its message included, in each repo
where it stands: no later commit takes it out. Print nothing of it: a check that it is gone counts
matches.

- **Fetch first, and rewrite only commits that origin does not have**, and none of a repo `kc env
  describe` calls shared, whose commits other sessions stand on. Where one of either has it, rewrite
  nothing and put what stands where to the operator as a new document.
- **Amend and rebase**, which keep each commit's author and date: the driver finds the slice's
  commits again by those. A rebase alone takes nothing out, and the driver reads the commits.

## The close-out

At exit 0, in this order:

1. **Your debrief.** `debrief.py input <slice> --stage run` prints the loop's ask of you, every
   debrief its agents gave, in order, and the loop's figures. Read it yourself, not through a
   sub-agent. Then give your own as it asks, on the stdin of `debrief.py give <slice> --stage run`,
   which keeps it in `debrief.json` beside theirs and hands the whole to Pilot where Pilot takes
   it, a line in `log.txt` saying what came of it.
   Your debrief is the file's, never the turn's last message. Only the turn the run completes
   in gives one, this one, whether or not it ends on the report's document (step 7): a turn that
   hands back before the run completes, on a question, an error's diagnosis, a halt or a stop,
   gives none.
2. `close_slice.py <slice>` — the README entry to Completed, the folder `git mv`ed to
   `slices/completed/`, `run.lock` deleted, all staged by name. Below, `<slice>` is the folder at
   its new path. No document of the slice is open at exit 0, so the move is safe (pilot.md § The
   documents).
3. **Look each card asked for up in the tracker.** The wrap-up has none, so a request can be for a
   fault that a card holds already, or for what one ruled out, and the operator reads it next.
   - **Which entries**: `close_out.py show <slice> | grep -E '^##|^\*\*(Proposal|Route):'` lists the
     live ones by the place they come to. Take each under `## Card requests`, and each other that
     comes to the operator and whose proposal files a card, an action's work after its act included.
     With none, go on. More than a few are a sub-agent's, briefed with this step.
   - **Search for its subject**, in the words another author would have used, over the open and the
     closed cards of every project, and read a card before you name it.
   - **The section says what you found** (`restate`, its heading and the rest of its body as they
     stand, under `/dev:writing`): the card, by its id and what it says, its state, and its words that
     you go by, quoted with today's date; or that the tracker has none.
     - An open card that holds the fault: the proposal becomes `Comment on <id>, no new card: <what
       this adds to it>`.
     - One that ruled the other way, open or closed: the section opens on that, and the proposal
       becomes to close the entry, or says what outweighs the ruling.
     - One closed otherwise: the request stays where the entry shows the fault after that, and its
       section names that card. Where the card's work settled it, the proposal becomes to close the
       entry.
   - **The project a proposal names is one the tracker has**: for a repository without one, the
     project that the host's convention gives it. Where it gives none, the section says so and the
     proposal names this project.
   - **An entry stays in the place it had.** Under `## Card requests` a changed proposal is written
     with `propose --card`: a plain one closes an entry that only its `card:` line kept open. In any
     other place it is the plain `propose`, since `--card` takes off what the place says, that nobody
     looked at the entry or that it is held for a slice. Sign both verbs `--by run-slice`, and list
     again at the end.
   - **An urgent fault outside the slice and its repositories is offered as a Pilot project too**, as
     pilot.md § An urgent fault outside the slice says, where it is still urgent as you read it now.
     Once its section stands: `close_out.py relabel <slice> <id> --by run-slice --kind decision --note
     "<why it is urgent>"`, then `close_out.py amend <slice> <id> --amended-by run-slice --note
     "<the same>" --proposal "" --option "<label>" "<its line>" … --recommend "<label>"`. A decision
     comes to the operator by itself, so it needs no `--card`. Where nobody had looked at the entry,
     its section has to say so in words.
   - **Without the tracker**, or where it fails, leave the look-up out, and have the next step say so.
     An urgent fault is offered as a project all the same.
4. `close_out.py render <slice> --step <task>` — the report once more, its title the plan's
   one-liner, which says the slice as it was planned. A `--context` says what holds for the cards the
   report asks for: with no ticket in the brief, that those pilot.md § Cards gives a parent are filed
   without one; where step 3 had no tracker, that none was looked up, and why.
5. Commit the folder by name — `state.json`, `debrief.json`, `log.txt`, `close-out.json`,
   `close-out.md`,
   `close-out-record.md`, `asks/` — dropping only a stale `bailout.json`.
6. Move the slice card to delivered.
7. Register `close-out.md`, attach `close-out-record.md`, `plan.md` and `verification.json` to
   it, and end the turn. A report with no ask renders no `close-out.md`: then its end runs at once,
   `close_out.py close`, `render`, the commit and the slice card to done, and the turn ends.

## The close-out answered

This work item's steps are the close-out's own, never the run's: `close-out`, and `fixes` where a
pass runs (pilot.md § The progress). First `run_loop.py progress <slice> --close-out start`,
which lists the step and starts it.

1. Read the answers in and mark the fixes, as close-out.md § The continuation says:
   `close_out.py absorb`, then `fix-now` on each ruling that is a `fix now`, and nothing else
   carried out yet but a project picked for an urgent fault, which is started and recorded before
   the pass. A document the close-out's continuation registered is read back with
   `asks.py absorb <document>` instead, and a `fix now` answered there, by the operator or by Pilot,
   is marked on each entry it rules (`fix-now --word`).
2. With any marked, launch the fixes pass, `run_loop.py fixes <slice> --detach --spec-push`, and
   wait on it as on the run, at the `timeout:` the wait prints. Exit 0's lines say what landed,
   what was carded and what `asks:` for the operator. Exit 4 is [a stop of the
   pass](#a-stop-of-the-fixes-pass). Any other exit is handled as the run's is, its `next:` line the
   relaunch, but for two things:
   - a refusal at its start (exit 2 or 3) writes no `bailout.json`: its reason is in the launch's
     output and `log.txt`;
   - an error's decision offers `Leave the fixes out` where a run's offers stop here, but on a
     `fixes_setup`: the pass cannot end before what that names is put right.
3. Carry out every other ruling and record it (`rule --did`), the pass's card requests among
   them, each filed as a `card` ruling is, then run `close` and `render`. Commit the store,
   `close-out.md` as Pilot wrote it back, the record, and the `state.json`, `log.txt` and
   `debrief.json` the pass wrote, by name. A report with many rulings to carry out is a
   sub-agent's, briefed with this section.

   An entry that an `asks:` line names is the pass's own, and nobody has ruled on it. It goes to the
   operator with what could not be carried out, an ask under its id as `close_out.py show` has it,
   and `close` waits for that document's continuation. That marks a `fix now` for another pass, as
   step 1 has it; any other answer it carries out, and strikes the entry, their words the reason.

Then run `run_loop.py progress <slice> --close-out done` and commit the `state.json` it wrote by
name, so that the spec repo is left clean, move the slice card to done (pilot.md § Cards) and end
the turn. What could not be carried out as ruled becomes a store of asks: render and register
it, run `--close-out done` and commit `state.json` all the same, since the step's time ends with
this turn, and end the turn; the card waits for that document's continuation.

### A stop of the fixes pass

Nothing of step 3 is done while the pass is open: what it still cards comes with its end. Register its
`document:`, attach what an `attach:` line names, run `--close-out done`, commit `asks/`, `state.json`,
`log.txt` and the store by name, and end the turn.

Its answer opens a turn of the close-out: `--close-out start`, `asks.py absorb <document>`, and then the
pass's own command again, `run_loop.py fixes <slice> --detach --spec-push`, with what the answer adds.
Go on from step 2's wait.

- `Build it again`, `Look again`: nothing. The driver does it, and you start no build and no rollout.
- `Clear it`, `Accept it`, `Retire it`: as on a run's check that holds the push ([the
  continuation](#the-continuation)). What has to come out of a commit comes out on the branch the
  document names, where the fixes stand. Leave the repo on its base again.
- `Push them`: `--ask-push` names that repo beside the others.
- `Go on` over a red build or a failed rollout: `--go-on "<their words>"`. For a red build, file the red
  as a card first, as a `card` ruling is: its title says which repo's build is red and on what, and its
  body is the facts of the document's section, the commit, the tests and the logs, with neither the
  question nor its recommendation.
- `Go on` with an entry that is owed: the note `--clears push`, as the continuation has it. An action,
  done, is struck as a pre-run action is; one on a container's memory needs nothing.
- `Leave the fixes out`: `--leave-out "<their words>"`. What is on origin the pass still follows to its
  end, so it can stop once more, on a red build or a failed rollout.
- An answer that asks for more than these: the pass takes no new work, so it is `Go on` or `Leave the
  fixes out`, whichever their words fit, and the work they ask for a card.

Where they gave no word beside an option, its label stands for their words, in `--go-on` and in
`--leave-out`.

## The clarification

Answer each question from the slice folder under `/dev:writing` (pilot.md § The clarification):
yourself where one document settles it, through a fresh sub-agent pointed at the folder where
the answer takes the slice whole; one about a close-out entry is answered as close-out.md says.
The turn's last message is the answers, a sub-agent's as it gave them.

## The nudge

Carry on from where the session stood (pilot.md § The nudge and the halt): a run still live is
waited on (`run_loop.py wait <slice>`); one that exited 7 or 130 is resumed and waited on, a
fixes pass launched again with its own command; a
document still unanswered is left as it is, and the turn ends; one answered in place is read back
as the continuation reads it.

## Bounds

- **Nothing else is yours**: no test running, no pre-exploration, no re-derivation of an agent's
  result, no suite re-run, no doc work. Escalate, don't absorb: work that dispatches dev agents or
  changes code belongs in a phase the loop executes, or in the fixes pass a close-out's
  `fix now` is made in.
- **Notify nobody, and tell nothing outside a document.** Pilot puts what the operator needs in
  front of them. The turn's last message is one line, the one this skill names where the turn
  ends, else where the stage stands with the path of each document the turn registered or
  printed (pilot.md § The turns), and behind either each file of commits it kept. Nothing comes
  before it in that message: no retelling of a document, no summary of the work, no finding, no
  offer and no question — an ask is a document, and a finding is the close-out's.
- **The loop outlives this session.** A later session meets the `run.lock` refusal while the run
  lives, and waits on it. `run_loop.py stop <slice>` interrupts the run as Ctrl-C would —
  `state.json` current, the in-flight session left for `--resume` to reattach. A loop is dead
  only when its log has gone quiet, never on `ps`, which sees only this pod: the run may live in
  another environment of the project, which `run.lock`'s note and `run_loop.py status` name.
- **The shared spec tree**: commits from other sessions that carry your slice's files mean a
  parallel session swept them into its commit — accepted, not a defect; build on the latest
  state. No run moves the shared tree: a phase targeting it works in a worktree under
  `/work/scratch/worktrees/`, which a bail leaves for the resume. A bail leaves every code repo
  the run touched on its base branch; a tree still on a `phase/…` branch afterwards either had
  uncommitted work on it or is another run's branch, and the log says which.
- **The suite is green before every slice** — preflight does not run it. A failure during the run
  is the slice's regression until a measurement, the driver's or the test-fixer's, places it before
  the slice; never accept "flaky" or "pre-existing" on anyone's word.
- **Promotion is the operator's; pushing is not.** The brief's grants, or the operator's word on
  a push ask, authorize the pushes the slice needs — for dev verification, and to
  production where the project deploys on a push — and the devlock hold serialises them.
  Running a promotion pipeline is the operator's separate decision: assume a project has one
  wherever it has more than one stage, unless its deploy-operations doc says the stages are
  separate environments with nothing promoted between them.
