---
name: refactor
description: The ad hoc refactoring run, as a stage Pilot runs — a headless session that writes a slice for what the refactor check finds over the bars of a project's `[refactor]` table, its plan.md with no phases, and runs it through ${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py as /dev:run-slice does, the run's split step appending the phases. Started by a work item whose brief opens `/dev:refactor`, the fix preflight names when it refuses planning on more than one or two functions over the complexity bar; without Pilot, the operator starts it the same way and writes the answers into the documents.
argument-hint: the brief
---

# Refactor

The ad hoc refactoring run, as a stage of Pilot. Preflight refuses to plan any slice while the
refactor check finds something over the bars of `.aiworkflowrc`'s `[refactor]` table, and names
this stage as the fix for what a plain commit does not settle
(`${CLAUDE_PLUGIN_ROOT}/docs/preflight.md` § Notes on the refactor check). The stage writes a
slice and runs it. The contract every stage keeps is `${CLAUDE_PLUGIN_ROOT}/docs/pilot.md`, and
the run is `/dev:run-slice`'s. This skill restates neither: it says how the slice is written, and
where the run takes over.

**The count is the plan.** The slice has no plan loop, and its `plan.md` has no phases. The run
loop starts on such a plan where the check finds something. Its split step counts, appends one
split phase per Target with its kind's brief, runs them like any phase, and counts again once
they have merged. What a writer left as its brief allows, such as a file that is one unit,
becomes a decision in the close-out (`${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md` § After the last
phase). Nothing in this stage counts,
plans or splits, and nothing edits the slice the tool writes: its words are the same for every
such run.

Below, `<slice>` is the folder the tool writes, `<spec-repo>/slices/<NNN>_refactor`, and a tool
is `python3 ${CLAUDE_PLUGIN_ROOT}/tools/<tool>`. Run from the target code repo.

## The start

1. **Read the brief** (pilot.md § The brief). Its first line is `/dev:refactor` alone: this
   stage writes its slice, so the line names none. Read the ticket from its `Ticket:` line. While
   `/work/.quota-limit-halt-requested` exists, do not start: end the turn saying so.
2. **Write the slice**: `refactor_slice.py write --json`. Where the refactor check finds
   something, the tool allocates the slice's number and writes `slice.md`, a `plan.md` with no
   phases, and a `verification.json` with the run's two criteria. It then adds the slice to the
   spec repo README's Pending list and commits all of it by name.
   - **`"slice": null`**: nothing is over the bars, as when another run split it first. There is
     nothing to run, and the turn ends, its last message saying so.
   - **Exit 2**: the check could not count, the config does not load, or the spec repo cannot
     take the slice. No slice folder holds a document, so the turn ends, its last message saying
     what failed and what fixes it.
3. **The slice card.** Load the host convention (`${CLAUDE_PLUGIN_ROOT}/docs/project-contract.md`
   §3) and file the slice's card in its planned state, parented to the brief's ticket where it
   has one. Its title is the tool's `card_title`, and its body the folder's name and the tool's
   `findings`. Then `refactor_slice.py issue <slice> <id>` writes the card's id into `slice.md`
   and commits it.
4. **The run.** Load `/dev:run-slice` with the Skill tool, its arguments `<NNN>` and the brief
   after its first line. Follow it from its start's step 2 in this turn.

## Every later turn

From step 4 on, the stage is `/dev:run-slice`'s for `<slice>`. Its sections govern every later
turn of this session, unchanged: the wait, the actions owed, an error, the continuation, the
close-out and its answers, the clarification and the nudge.

A nudge that finds the start stopped short of step 4 carries on at its first step not yet done.
It never writes a second slice: the spec repo's log holds the commit that wrote this session's.

## Bounds

- **The run does the work.** No phase is written into the plan here, no file counted and none
  split. Work the run leaves undone goes to the operator as run-slice's sections send it.
- **`/dev:run-slice`'s bounds hold**, in every turn.
