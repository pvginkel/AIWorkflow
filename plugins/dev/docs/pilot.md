# Pilot — a stage of the workflow as a work item

Pilot, the project manager, runs the workflow's stages, `/dev:plan-slice`, `/dev:run-slice` and
`/dev:refactor`, each as a work item of a Pilot project. `/dev:refactor` is the ad hoc refactoring
run, the fix preflight names when it refuses planning on more over a project's refactor bars than a
plain commit fixes ([preflight.md](preflight.md) § Notes on the refactor check): it writes a slice
of its own, with no plan loop, and runs it as `/dev:run-slice` does. Pilot starts a headless
session with a brief whose first line is the stage's command. The skill does the stage's work, puts
every ask it has into a document it registers with Pilot, and ends its turn. Pilot's pass
pre-rules what it can, the operator answers the rest in the app, Pilot writes the answers back into
the files, and the session is continued with a message naming them. Triage is no stage: in Pilot it
is the project's definition chat, and `/dev:triage` stays the operator's own chat skill, as
`/dev:arch-design` and `/dev:onboard` do.

This page is the one home of that contract. Every stage skill follows it and cites it rather than
restating it. Pilot's side is PilotApp's `docs/round-trip.md` (the read at the turn's end, the
write-back, the continuation, the clarification run) and `docs/mcp.md` (the tools); where this
page and those differ, Pilot's docs are right and this page is the defect.

## The turns

Only Pilot speaks to a stage's session, and every turn opens in one of four ways:

| The turn opens with | It is | The skill |
|---|---|---|
| `/dev:<stage> <slice>`, or `/dev:refactor` | the start, the brief its arguments | works the stage up to its first documents, its end or a halt |
| "Your documents were answered and written back in place: …" | the continuation | reads the answers back, acts on them, goes on |
| "Pilot asks about <path>:" | a clarification | answers the questions; registers nothing, starts nothing |
| anything else | a nudge | carries on from where the session stood |

Every turn ends with no tool call pending and nothing left running that the session waits for.
Its last message is one line saying where the stage stands — the documents it waits on, by path,
or planned, delivered, done, halted, stopped — except a clarification's, which is the answers
alone. That line is the whole message: it retells no document, sums up no work, reports no
finding, and offers and asks nothing, since what the operator needs from a turn is in its
documents. A planning that ends with no document registered in any of its turns has none to hold
what its plan cut or moved, so it adds one paragraph under that line, which stays whole and on its
own ([plan-slice](../skills/plan-slice/SKILL.md) § The promotion).

## A turn's end is the run's end

To Pilot, the `result` that ends a turn makes the work item done. Pilot then reads every document
the turn registered, runs its pre-ruling pass, and once every one of them is closed writes the
answers back and places the continuation: a new work item that resumes the same conversation in
the same environment, the tree as the turn left it. Between turns the session's Pilot tools
refuse it: "Cannot call pilot-work because session <id> has no turn running".

So a stage ends its turn only when the turn's work is done: its documents registered, the stage
over, or a halt. It never ends a turn to wait for work of its own. A loop it launched is waited
on inside the turn, in the foreground, and so is a sub-agent it dispatches: the Agent tool's
`run_in_background: false`, whose report is the tool's result.

A turn that ends with a background task still running is not over to Pilot. KubeCoder's worker
holds it open and asks the session once, after a minute of quiet, whether it still needs the task.
The task's end starts the session again inside the same turn, where its Pilot tools answer as
before, so a document registered then is registered. A stage keeps its wait in the foreground all
the same. A turn that ends with nothing left running is the work item's end: a background wait
that failed at once, or one the session stopped, ends the stage with nothing registered, and a
foreground wait cannot fail that way. A work item that is no stage may wait either way.

**Each stage runs in an environment Pilot makes for it** from the repository's default branch: a
fresh clone, or an environment reset to that branch. The stage's later turns come back to it as
the last turn left it, as above; the next stage has one made the same way. KubeCoder reads
`.kubecoder/config.yaml` from that checkout as the environment starts. So an environment change
the run needs — a secret, a tool, a port — reaches the run only from the default branch, and is
pushed there before the run starts. The planning runs in an environment made before that push, and
its loop needs the tools, services, secrets and checkouts the change brings, so it asks for a
restart of its own environment before it launches the loop.

**A stage asks for a restart, and never runs one**, since a restart ends every session in the
environment, its own among them. The ask is an `action` its turn ends on
([plan-slice](../skills/plan-slice/SKILL.md) § The restart). The operator or Pilot restarts the
environment once that turn has ended, and gives the action's Done once the environment runs again
and its setup has ended. `/work` and the conversation outlast a restart, and nothing of the stage
was left running, so the continuation comes back in the same conversation to the tree the turn
left.

## The progress

A work item's tile shows the steps its run goes through on a donut, and a stage's steps are its
loop's: the plan and run loops keep the list in their state file ([run-loop.md](run-loop.md)
§ The steps Pilot shows) and publish it from the session's own processes, the launcher and
`wait`, never from the driver, and the skill never calls `set_progress` itself. `wait` is a
process of the waiting session, so its `PILOT_TOKEN` is the live one, where the detached loop
outlives the session that launched it and a continuation is a work item of its own: that work
item's list starts empty, and its first publication carries the whole list.

**What a step carries.** Beside its code, label and state, every step goes with its `kind`, the
kind of work it is, which Pilot's estimate goes by; its `conversations`, the Claude Code
sessions that did its work; and `marked`, whether the workflow holds it to be in trouble. A step
the call leaves `done` also carries its `duration`, the seconds its work took by the run's own
measure, which Pilot keeps once as the step's timing. Pilot's own stamps on a step are the
progress shown and not the history: a continuation's done steps are stamped at its first
publication, and a step that spans a halt includes the halt.

- **The kind** is named to be read, since the work item's line shows it, and two steps have one
  kind when their lengths are comparable, so the plan's review and the run's are apart. One map
  in `pilot_steps.py` gives it from the step's code, for the live publications and the seed
  alike (the operator, 2026-11-20): the run's `code-writer`, `sweep`, `review`, `wrap-up`, `docs`,
  `delivery`, `acceptance`, `fixes` and `close-out`; the plan's `plan-grounding`,
  `plan-writer` and `plan-review`. A kind once published is history, so it is never renamed: an older
  run's `consult` and `test` stand as they are, and `acceptance` is a kind of its own beside `test`.
- **The conversations** are the sessions the loops spawn for the step's rounds, each added the
  moment the loop notes it, so a round's session is on its step from the round's start. A
  sub-agent's work is its session's. The first 100 are kept, a repeated one once, and an id past
  64 characters is left out, so a session Pilot was once given stays on its step.
- **The duration** counts what is folded into the step, the gate inside its code round among it,
  and a wait for the test-suite lock; it leaves out a usage halt, which pauses the step's clock,
  and a wait on the operator, which ends the driver. A round reattached after a stop counts
  whole: the time it ran before the stop is kept, up to the stopped driver's last line in the
  log. A step finished without running, a full test run the run passed over, carries none.
- **The mark** is set on a code round once the driver's gate runs inside it pass the project's
  `[progress] gate_mark_minutes`, 40 by default ([project-contract.md](project-contract.md)), the
  run still going counted as it goes, and stays set to the step's end, since Pilot records the
  mark its done publication carries.

**Listed before it starts.** Pilot notes whether a step stood on the list before it began; one a
work item's first list brings already begun has an unknown listing, and the estimate leaves its
timing out. So a step is published `pending` before it is published begun: a fresh run's launcher
publishes the seeded list with every step `pending` before it hands back, a resume's launcher the
list as it stood before the driver went on ([run-loop.md](run-loop.md) § The steps Pilot shows, the
launch's list), and a step the run adds is added `pending` where it
can be. A resumed round still going, a continuation's running step, is the one left unknown.

Planning's grounding is the one stretch with no loop to wait on: the preparer runs in the stage's
own session, before `plan_state.json` exists. So the plan-slice session runs `plan_loop.py
progress <slice> --ground start` before it dispatches the preparer, and `--ground done` before
it ends a turn on the requirements. `start` sends a fixed list twice, `ground` "Plan · ground"
`pending` and then begun, each time with `write` "Plan · write" and `review` "Plan · review"
`pending`; `done` sends it with the grounding's duration from its start. It is a process of the session as `wait` is, and sends as `wait` does, by the rules
below, its misses in `plan_log.txt`. The loop's own list starts with `ground` `done`, so its first
publication carries the three steps on.

The close-out's continuation publishes the close-out's steps alone, never the run's: `close-out`,
through `run_loop.py progress <slice> --close-out start`, which lists it and then starts it, and
`--close-out done`, and, where an
entry is ruled fix now, `fixes`, which the fixes pass's launcher adds `pending` and its `wait`
carries on. The close-out's clock stands still while the fixes pass runs, so that each kind keeps
lengths of its own (the operator, 2026-11-20: a close-out with a fixes pass publishes two steps).

`wait` sends the whole list through `pilot-work`'s `set_progress` at its first probe, at each
ten-second probe where the list differs from what this `wait` last sent, and once more as it
returns: one JSON-RPC `tools/call` POSTed to `$PILOT_MCP_URL` with no MCP client. The call is
PilotApp's `docs/mcp.md` § A tool called with no MCP client, the tool its § `set_progress(steps)`
and `set_progress_step(code, state)`. A call replaces every field of a step, so each step goes with
all of them every time. Pilot refuses the whole list over any one step past its limits, so the
list is held to them before it goes: a code past 64 characters or repeated is left out, a label or
a why past 120 is cut, a step's conversations as above, a duration only on a step sent `done`,
whole seconds within 2147483647, and past 100 steps the oldest go. A call waits three seconds at
most, so a slow Pilot never pushes a `wait` past the cap its Bash call runs under.

The kind, the duration, the mark and the conversations go to every Pilot, since both of its stages
take them (PilotApp's slice 049). A step's `why` goes only to a Pilot that takes it, since a Pilot
that does not refuses the whole list over a field it does not know. The sender learns that from the
Pilot itself, never from a version or a setting: where a step has a why to send, it first asks the
Pilot's `tools/list`, once per `wait`, and sends the whys only where `set_progress`'s steps list a
`why` field. Against a Pilot without one the list goes without them. The same answer says whether
the Pilot lists `register_debrief` (§ The debrief). A `tools/list` that gets no answer leaves the
whys out of that send and is asked again at the next; one refused is taken as a Pilot that takes
neither; each goes to the slice's log once per `wait`.

Publishing is best-effort and silent. No `PILOT_TOKEN` or `PILOT_MCP_URL` (a session started
outside Pilot, or one alive across the deploy that brought the variable), no answer, and a refusal
each go to the slice's log, `log.txt` or `plan_log.txt`, once per kind per `wait`. `wait`'s
output and exit code never change, `progress` prints nothing and exits 0 whatever Pilot answered,
a launch is never failed by its publication, and nothing in the stage reads the answer. A state file with no
list, from a loop started on a plugin before 0.10.29, publishes nothing.

**The past runs' timings.** `seed_timings.py [<repo-root>]` sends the timings of the runs a
repository finished before its steps were published with a kind, through Pilot's
`seed_step_timings`, so that its estimates start from its history. A work item placed in that
repository runs it once (PilotApp's P-323); Pilot files the timings under the work item's
repository. It reads the completed slices of the repository's spec repo, the run's and the plan's
state files, and passes over a slice whose steps carry a kind, since that run's timings went live.
Every run it reads took the older order of the tail, so its rounds go under the older kinds.
Each round of a step gives one timing, keyed by the spec repo, the slice, the loop and the step's
code, so that a second run replaces rather than doubles. Its duration is the sum of the round's
recorded parts, the session, the gate runs and the fixer's rounds (the operator, 2026-11-20); it
is listed ahead where the run would have listed it, the first sweep and the first consult included,
and not for an appended phase's steps or a repeat round's. `--dry-run` prints the timings and sends
nothing.

## The debrief

A stage's work item carries a debrief once its loop completes. Every role the loop dispatched
gives its own at its hand-back, kept as an entry each in the loop's debrief file
([runner-state.md](runner-state.md) § debrief.json), and the stage session gives the whole run's
in the turn its loop completes in: run-slice's close-out, whether or not it ends on its report's
document, and plan-slice's promotion. A turn that hands back before the loop completes — on the
plan's requirements, a question to the operator, an error's diagnosis, a halt or a stop — gives
none, so a run has one debrief, the turn it completes in carrying the whole of it, its hand-backs
included.

The session runs `debrief.py input <slice> --stage run|plan`. It prints the loop's ask of the
session, in the operator's words, then every entry in order and the loop's figures: a run's
phases, rounds and durations; the plan's rounds and its durations. The session reads
that itself, never through a sub-agent, and gives its own on the
stdin of `debrief.py give <slice> --stage run|plan`. That keeps it as the file's `debrief` and
hands the whole to Pilot. None of it goes into the turn's last message (§ The turns).

The hand-off is one `tools/call` of `pilot-work`'s `register_debrief` (PilotApp's `docs/mcp.md`)
with the session's words and every entry as the file has it, less its `step`. It goes only where
the Pilot's own `tools/list` names the tool, as a step's why does, and is held to its limits on
this side: a text past its limit cut with an ellipsis, and past 500 entries the first 500, the
file keeping them all. With them goes the slice as the debrief's `subject`, `Slice <number> ·
<title>` from the folder's number and `slice.md`'s `# ` title, cut to 120 characters, the same at
both stages since the folder keeps its name and `slice.md` from the planning to the run, and
`completes`, false at the planning and true at the run, so that Pilot carries a slice's debriefs in
one notice at its run's end. The two go only where the tool's input schema lists both, as a step's
why goes only where `set_progress` lists one; a Pilot that lists neither, or a folder that names no
subject, with no number opening its name or no title in its `slice.md`, gets the debrief without
them. The loop's figures go by the same rule as its `figures`: the text `input` printed after
"The loop's figures:", which `input` keeps in the file, cut to 8,000 characters, sent only where the
schema lists `figures`, for the pass Pilot runs after the work item's turn (PilotAppSpecs
`design/features.md` F92.15); a Pilot that does not list it, or a file that holds none, gets the
debrief without them. No field of the call carries a stage's time: Pilot takes it from its own
work items. It is best-effort. What came of it is one `[debrief]` line in the slice's
log, `log.txt` or `plan_log.txt`: the entries Pilot stored, or why none were handed — no
credentials, no answer, a Pilot that lists no `register_debrief`, a refusal, a second call's
among them. The debrief stays in the folder either way, committed with it, and the stage's
outcome and its last message are the same either way.

The plan preparer runs in the stage's session before the loop exists. The session's two
`progress` calls around the dispatch, `--ground start` and `--ground done`, note its start and
its end, and the preparer gives its words in between (`debrief.py ground <slice> --words`). Its entry stands first in `plan_debrief.json` and waits
there, across work items, until the loop completes.

Each half runs on its own too, over a slice folder, with the `PILOT_TOKEN` and `PILOT_MCP_URL`
of the environment it runs in, and prints what came of it: `debrief.py hand-off <slice> --stage
run|plan` hands the folder's debrief over, and `pilot_progress.py publish <slice> [--plan]` sends
its steps once, as `wait` does.

## The brief

The start's message is the work item's brief, which Pilot's brain writes and Pilot extends:

1. The stage's command and the slice as the first line, `/dev:run-slice 031`, so that the skill
   loads with the rest of the message as its arguments. `/dev:refactor` stands alone, since that
   stage writes its slice.
2. The brain's own text: the task in a line, the project's ticket on a line of its own as
   `Ticket: <id>`, and the grants text that Pilot's switch selects.
3. Pilot's `From Pilot:` lines: the plan task the work item serves, whose id every document
   registered carries as `step`; whether Auto pilot is on; the project's link, from which a
   document names a thing of the project (`/dev:document-format` § References); and the project's
   handbook, verbatim.

The skill reads the slice from the first line, the ticket and the step from the brief, and the
spec repo from the cwd's `.aiworkflowrc`, as everywhere else. A brief without a ticket files no
parented card, and the document whose answers would file a card that gets a parent (§ Cards) says
so; one without a plan task leaves `step` out.
The grants bind the session as they bind any work item, and the handbook's standing preferences
are applied in every ask.

**The spec repo is pushed with each commit**, where the grants pre-approve a push of the spec
repository, as both of Pilot's texts do. The session passes `--spec-push` to every launch of its
loop, the start's and every resume, and the loop pushes the spec repo after each commit of its own
and after each session it dispatched returns ([run-loop.md](run-loop.md) § Protocol invariants).
The session's own push is the backstop, for its own commits: once the stage is over — planned,
done, or stopped where it stood — and after its last commit, a plain `git push` of the spec repo's
branch, never forced. A refused push is named in the turn's last message and left as it is.
Without that grant the loop is launched without the flag, and nothing is pushed: the loop records
that it could not push, as it records a refused push.

## The documents

Every ask is a document in the slice's folder in the spec repo, rendered from a store by
`${CLAUDE_PLUGIN_ROOT}/tools/asks.py`; nobody writes a block by hand. The format is
`/dev:document-format`'s, which the renderer keeps, and the words are `/dev:writing`'s.

- **Where.** `asks/<n>-<slug>.md`, numbered from 1 in the order written over the slice's life,
  its store `asks/<n>-<slug>.json` beside it. The close-out is `close-out.md` at the folder's
  root, rendered from `close-out.json` ([close-out.md](close-out.md)).
- **Registered, then backed.** `register_document(path)`, the path absolute. Pilot reads the file
  at once and refuses one with faults, each with its line: the skill fixes the store, renders
  again and registers again in the same turn. Then `attach_file(path, to=<the id it answered>)`
  for what backs the asks: the material, the plan, the diffs, the record. A folder attaches every
  file under it, and an attachment is a copy taken at the call, never refreshed.
- **Then the turn ends.** Pilot publishes the text it reads at the turn's end, so nothing touches
  a registered file meanwhile.
- **Never edited again.** A registered file takes one write after its registration: Pilot's
  write-back, which overwrites it with the published text and the answers in it. A revised ask is
  a new document.
- **The folder stays put.** The write-back writes to the path the file was registered from, and
  creates it if it is gone. A stage moves its slice's folder, out of `slices/backlog/` or into
  `slices/completed/`, only while none of its documents is open.

## The continuation

Its first message is Pilot's, verbatim: "Your documents were answered and written back in place:
<path>, <path>. Read the answers and continue." Where a document's read failed, a second line
follows: "Could not be read: <path>, <path>."

The skill reads each answered document back into its store (`asks.py absorb`, the close-out's
through `close_out.py`), acts on every ruling as the stage says, into `plan.md`, a card, a Pilot
project, a fold, a fix, a strike or a slice folder, and goes on with the stage. Each answered
document is committed by name as Pilot wrote it back, in the commit that lands its rulings, beside
its store: it is the record of what the operator answered, and a stage's next launch finds the
slice folder clean. Three readings are fixed:

- **The operator's words travel verbatim.** `answer` and `note` are quoted wherever the ruling is
  restated, never paraphrased or completed.
- **An answer `by: agent` is Pilot's**, a ruling delegated to it, and everything it produces is
  marked so: "chosen by Pilot: '<note>'; the operator did not decide this".
- **`answer: deferred` is terminal.** With its `to`, the block is Pilot's to bring back. The entry
  closes as deferred, and the workflow keeps nothing to revive it.

A document that could not be read was put to no one: its asks go again, in a new document. A
ruling the skill cannot carry out as given is a new document too, its alternatives a decision,
never a quiet substitute.

## The clarification

A turn opening "Pilot asks about <path>:" is Pilot's pass asking the writer about blocks it could
not read: a line `- <local id>: <question>` per block, grouped by document, closing with "Answer
each under a heading per block id (`## D2`, `## D4`); register nothing, start nothing; then end
your turn." Each question is answered from what the slice's folder holds: by the session where
one document settles it, by a fresh sub-agent pointed at the folder where the answer takes the
slice whole, and never from what the session remembers. The operator reads the answers beside
their blocks, so whoever answers loads `/dev:writing` first: each answer opens
on the answer, in the operator's terms, with the words that support it quoted and not the file
or the section they sit in as the argument, and what it leaves open carries what its writer
would do about it. The turn's last message is the answers and nothing else, each under `## <local id>`,
or `## <path> <local id>` where two asked documents share an id: Pilot splits that message by its
headings and shows each part beside its block.

## The nudge and the halt

A turn that opens any other way is a nudge: `continue`, which a Resume sends after a Stop or a
failure, or Pilot's message once a usage halt or the project's pause lifts ("… This is a nudge to
allow you to complete any outstanding work, if any."). The skill carries on from where the
session stood. A loop that exited `halted` is resumed, and one still running is waited on again.
A document still unanswered is left as it is, and the turn ends. A document answered in place is
read back as the continuation reads it.

Pilot writes `/work/.quota-limit-halt-requested` into the environment while a usage halt or the
project's pause holds, and deletes it when neither does. Present, it means stop at the next safe
point: the loops check it at theirs and exit `halted`, code 7 ([run-loop.md](run-loop.md)
§ Protocol invariants has the safe points), and the skill ends its turn saying where the stage
stopped. Present at a stage's start, the stage does not start, and the turn says so.
The nudge after the halt lifts carries on.

A loop also exits `halted` with no such file, where the account's weekly limit, or another its loop
does not wait out, ended a session before Pilot's reading of the quota had come to a halt
([agent-dispatch.md](agent-dispatch.md) § Account usage limits are not an agent outcome). Its
`halted:` line names the limit and when it resets. The skill does as at any halt: it ends its turn on
that line, diagnoses nothing, and resumes the loop at the nudge.

## Commits that are not out

**A stage never pushes a code repo's commits to a topic branch.** Its pushes of code are those its
skill names, and no others. A topic branch is on origin as the base is, and whoever can read the
repository reads it there. The checks a project runs before a push
([project-contract.md](project-contract.md) § Delivery) run where the driver pushes, so nothing has
read a commit that stopped short of that. Some stopped because a check held them, or because the driver
put them aside as perhaps somebody else's.

Both of Pilot's grants texts ask that a turn which ends with none of the stage's documents open leaves
no work committed in its environment alone, since the environment may be reset after it, and they name
the topic branch for that. **A stage does what they ask with a git bundle** in the folder the same texts
name for files between sessions, `/home/ubuntu/.pilot-xfer/<project>/<task>/`. It lies in the home every
environment shares and in no repository. The grant allows the topic branch and does not require it, so
nothing is left to choose. The spec repo is not part of this: it is pushed as § The brief says.

**Kept, before each turn that ends with none of the stage's documents open**: a halt, a stop, a run given
up, the stage's end. In each code repo the stage worked in, for a run the paths in `state.json`'s `bases`
but the spec repo's:

```bash
mkdir -p <folder>
git -C <repo> bundle create <folder>/<NNN_slug>.<repo's name>.bundle <base> --branches='*/<NNN>-*' \
  --not origin/<base>
```

- It holds what origin's base lacks of the base here and of the slice's own branches, `phase/<NNN>-…` and
  `aside/<NNN>-…`, and takes the place of the file an earlier turn wrote. A commit that is on a topic branch
  alone, where an older plugin pushed it, is kept like any other.
- `Refusing to create empty bundle` says that everything is out. The slice's file for that repo is deleted
  then, in whichever task's folder it lies. The same holds where the one branch left is a landed
  wrap-up's whose commits went out under other hashes: `git cherry origin/<base> <branch>` prints no `+`.
- What a stopped session left uncommitted in the repo, new files among it, goes into a patch beside the file
  and is deleted with it.
- The slice's folder is committed by name and pushed with it, `state.json`, `log.txt` and `phases/` among
  it, since a resume goes by them.
- The turn's last line names each file and says how its commits come back in: the slice's next start takes
  them, or, where the stage is over, `git fetch <file> <branch>`. A card filed for such commits names the
  file too, since the branch it names may be gone with the environment.

**Taken back in, at a stage's start on a slice**, after preflight and before the loop is launched. **A
resume does not see that merged commits are missing: it goes on, and delivers without them.** So the start
looks, whatever its brief says, and by the slice's name, since another task has another folder:

```bash
ls /home/ubuntu/.pilot-xfer/*/*/<NNN_slug>.*
```

For each bundle, a `github:` clone that is gone cloned to its path first:

```bash
cd <repo> && git merge-base --is-ancestor <base> origin/<base> && git switch --detach &&
  git fetch <file> '+refs/heads/*:refs/heads/*' && git switch <base>
```

Every branch then stands as the turn left it, under the same hashes. An origin that moved meanwhile is the
driver's to take in, so nothing is merged or rebased here. Where `git merge-base` refuses, the base has
commits of its own and nothing was touched. With the file's among them, this is the environment that the
turn left, and the start goes on. With others alone, taking the file in would drop them: no loop is
launched, and the turn ends on a `question` that names both.

A patch goes back, uncommitted, onto the branch it was made on, since the driver tells the session it goes on
with that its tree is as it left it. Each file stays until a turn ends with its commits out.

## Cards

The tracker is spoken of in the workflow's vocabulary
([project-contract.md](project-contract.md) §3), which the host convention realises; the skill
loads that convention before its first tracker call. The slice card's moves are the
skills': planned at planning's end, in progress at the run's start, delivered once the run is
complete, and done by the run's continuation once it has carried out the close-out's answers, which are the
operator's review of the slice. `/dev:refactor` files its slice's card planned, since that slice
has no triage and no planning.

**The parent.** The slice card is parented to the brief's ticket, and so is a card for work that
belongs to the slice or lies in one of its repositories. A card for anything else the stage came
across, such as an infrastructure fault filed in another project, gets no parent: under the ticket
it would count as work of a project that it has nothing to do with.

- **Work belongs to the slice** where the slice asked for it or waits on it, wherever it is done: a
  requirement that its plan cut, an act that settles one of its criteria.
- **Its repositories** are those that [close-out.md](close-out.md#the-routes) counts as touched. In
  planning, which has no run record yet, they are the spec repo, those the requirements ask for work
  in and those a phase targets.

## An urgent fault outside the slice

A fault that is neither the slice's work nor in one of its repositories (§ Cards) is not solved here.
It is put as an ask of its own, which offers a card. **Where it is urgent, the ask also offers a new
Pilot project for it.** A card waits until its own project comes to it, and whoever filed it has no
say in when. A project keeps that say with the operator.

- **Urgent** is a fault that should not wait that long: something is down, or data is being lost or
  exposed. Priority decides, never the size of the fix. The section says in its first lines why it is
  urgent.
- **The block** is a `decision` with these options, each with its line:

  | option | its line says |
  |---|---|
  | `Start a project` | Pilot drafts it with the operator, and nothing runs until they create it |
  | `Start an unattended project` | Pilot creates it, does the work and finishes it, and asks them only what it needs to |
  | `Card it` | the project it is filed in, and that it waits for that project to come to it |
  | `No` | nothing |

  The unattended project is recommended where the fix is small and straightforward, else the one the
  operator defines with Pilot.
- **An open card that holds the fault makes it no less urgent.** `Comment on <id>` then stands in the
  place of `Card it`. Where `list_projects` shows a project that has the fault, the section names it,
  and no second one is offered.
- **Where no project can be started**, without Pilot (§ Without Pilot) or with no `start_project` of
  the `pilot-projects` server among the session's tools, the ask offers the card alone, and still says
  why the fault is urgent.

**The stage's continuation starts the project that was picked**, before it carries out any other
answer. Nobody else starts one, and no card is filed beside it. The continuation loads the skill
`kubecoder:pilot-usage` before the first call, and looks through `list_projects` again: a turn that
was cut off may have started the project already, and that one is then recorded. Otherwise it calls
`start_project` once:

- `title` is the ask's heading, and `unattended` what the option says. `autopilot` is left off, since
  nobody was asked about it.
- `for` is the person whose answer it was, the block's `by`. An answer `by: agent` is Pilot's and
  names nobody: then it is the first member that `get_project` lists of the brief's project.
- `brief` is written for a reader who has neither this session nor its environment. It holds the
  ask's section as the operator read it; their answer and its note verbatim, or Pilot's marked as
  Pilot's (§ The continuation); the card that holds the fault, where one does; and where the evidence
  stands, each file by its repository, its path and a commit that is on origin.

**The project's link is recorded**, the `url` the call answers, where a card's id would stand:
`started as the Pilot project <url>`.

**A start that is refused** because Pilot is updating is tried again in the same turn. Any other
refusal, or a tool that is gone by then, makes the answer one that cannot be carried out as given
(§ The continuation): the new document quotes the refusal and offers what is left, the card among it.

## Without Pilot

When `mcp__pilot__register_document` is not among the session's tools, the skill renders each
document as it would for Pilot, prints its path, and ends its turn. The operator writes the
answer lines into the file as Pilot would and says "continue", which the skill takes as a nudge:
the documents answered in place are read back as the continuation reads them. Nothing else is
kept for it: no walkthrough, no agree-or-comment, no ruling read from a chat line. A question the
operator asks in chat is answered as a clarification is.

## What a stage never does

- Put an ask in chat, or end a turn on a question.
- Offer a word that accepts everything.
- Read a ruling from prose.
- Edit a registered or rendered file, or ask anyone to. The fallback's answer lines are Pilot's
  write, taken by hand.
- Poll a loop: a wait it re-arms reads nothing in between.
- Tell "the operator" anything that is not in a document.
