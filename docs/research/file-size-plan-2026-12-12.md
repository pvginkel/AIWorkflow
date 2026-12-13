# Files under 1,000 lines: a one-time refactor, and the checks that keep them there

Plan, 2026-12-12, for PilotApp and KubeCoder, revised the same day after the operator's review,
and on 2026-12-13: the test batch is a plain work item and no slice, qlty comes in now, and
KubeCoder waits. Nothing is built yet. The plan is written to be reviewed on its own: it
carries the decisions taken, the alternatives rejected, the evidence, and the cards to file.

## The plan

Five parts, in this order:

1. **The plugin keeps a project's files under its limit,** wherever a project's `.aiworkflowrc`
   has a `[refactor]` table. The table names the files in the code repo and in the spec repo.
   Without it, nothing changes. One function finds what owes a refactor: the files over the
   limit, and from a card of its own qlty's two smells in the source, a function too complex and
   identical code (§ Qlty). Three pieces act on what it finds:
   - **A run splits what it grew,** the preferred place. Once the plan's last phase has merged,
     the run loop appends a phase that splits any file over the limit, and the slice review reads
     it with the rest.
   - **Planning refuses** while any of those files is over the limit, as the catch-all for what
     grows outside slice work. The refusal is an ordinary preflight failure whose fix is
     `/dev:refactor`.
   - **`/dev:refactor` is an ad hoc refactoring run.** It writes a slice with no phases of its
     own and runs it, and the run's own step appends the splits. It is gated, merged, reviewed
     once and closed out like any slice.

   The code-writer is also told the limit, so that a new file arrives under it.
2. **Pilot does the refusal's fix itself,** with what it already has. A preflight failure reaches
   Pilot as an action, and Pilot can claim an action and give it to a work item. Its part is one
   rule line, with nothing to build in its server.
3. **The data-modelling guide and skill are fixed.** They write a whole model down as one
   document, which is how PilotApp's data model reached 12,218 lines. The fix writes a large
   model down per subject area, and keeps its decisions to the current model.
4. **PilotApp runs a one-time refactor in three batches,** with all its other work paused:
   - **The source files and docs are a slice.** It splits them, then brings the functions and
     the identical code qlty reports under its bars, in phases of their own.
   - **The test files are a plain work item, outside the slice pipeline.** The split is
     mechanical, and every check the plan asks of it is deterministic.
   - **The design record is a slice** in PilotAppSpecs. It splits three pages where they are:
     the data model (in the fixed guide's form), the scope and feature list, and the UI
     conventions.
5. **A small work item switches the checks on,** once the batches have landed and the plugin's
   checks are released.

KubeCoder's refactor waits (§ Decided).

What it costs:

- **The plugin's checks** take one or two sittings: the count, the table, the refusal in
  preflight, the run step in the driver, the `/dev:refactor` skill, suites, and the contract
  docs.
- **Pilot's part** is one rule line in PilotProjects.
- **The guide fix** is a page of the guide and the skill's digest of it, plus their version
  bumps.
- **A qlty toolchain in KubeCoder's catalog,** and qlty's two kinds of finding inside the
  check, a card each.
- **PilotApp's one-time refactor is two slices and a work item, and no read prices a refactor.**
  PilotApp has 97 files over the limit, holding 225,710 lines, plus 17,693 lines of design
  record, and 37 functions over qlty's bar. Pilot's own extrapolation from its history of
  PilotApp slices, on 2026-12-13 (§ Method and data):
  - the source slice, about $250–500 and one and a half to three days from its go to its
    close-out;
  - the design record's slice, about a day of run, and two to five days in all, most of them
    the operator's read of the rewrite;
  - the test files' work item, under a day, a guess with no history behind it. As a slice it
    would have been about $600–1,200 and three to five days.
- **Once switched on, expect the run step to fire on most PilotApp runs.** Since 1 November, 60
  PilotApp files went over 1,000 lines across 45 slices. Each firing costs a writer phase (about
  $10–15 on PilotApp), plus a review that reads about the split file's length again. Telling
  the writer the limit should take out the 37 of those 60 that were over it when they arrived.
- **An ad hoc refactoring run costs a small slice's run,** with its test phase, doc phase and
  wrap-up. Expect one or two a week on PilotApp at first, nearly all for the design pages
  (§ What the refusal will cost).

The work is twelve cards, whose text is in § Cards. Two of them are KubeCoder's and wait.

### Decided

The operator ruled these on 2026-12-12:

- **The limit** is 1,000 lines, for source, tests and Markdown alike. The one-time refactor
  covers every file over it, "including the ones in the three categories". It was first ruled at
  900. On review the operator asked "Do we change the limit to 1000?", and the plan takes 1,000
  (§ The limit has the grounds).
- **The step runs after the writers and before the review.**
- **`.aiworkflowrc` switches it on**, per repo.
- **It is for PilotApp and KubeCoder.**
- **PilotApp's three parts of the design record stay in PilotAppSpecs.** They are split in place
  now, and moving them into PilotApp waits for version 2.0 (§ At 2.0).
- **The data-modelling skill is fixed first.** The operator: "it's a bug in the skill that we got
  to this place".
- **Markdown stays in the standing check** after the one-time refactor: "we need to auto check
  all files we care about". Left out, the large docs would regrow through the doc phase.
- **The spec repo's pages are checked too,** for the same reason. Most of their growth comes
  between runs (§ Who grows the design pages).
- **Runs split the files they grew, and that is the preferred place:** "Absolutely the runs
  should split files themselves. That's the preferred place. The plan thing is just a stop gap."
- **Planning refuses, as the catch-all,** while a file is over the limit, and an ad hoc
  refactoring run that Pilot schedules fixes it. It catches what grows between slices. The
  operator chose it over handing the list to the plan-writer: "I think I would greatly prefer
  this".
- **Pilot's part is one general rule:** "when AI workflow is asking for you to do a chore,
  please do it" (§ Part 2).
Ruled on the review of this plan, the same day:

- **One check.** "The code that does the check needs to be the same whether it refuses the plan
  start, or triggers the additional refactoring phase." What it is for: "if I later move to
  qlty, we have just one piece of logic checking for problems in a project (or set of
  projects?)" (§ One check).
- **This plan supersedes the qlty draft** wherever the two differ (§ Qlty).
- **The one-time refactor is not reviewed as a slice normally is, and it runs in batches:** "I do
  agree that it can't be reviewed normally. Test files tend to be easier to split. We could
  consider having separate batches for the test files and the main code files" (§ Part 4).
- **The review's other findings,** which the operator agreed with whole:
  - The refusal rides Pilot's existing claim of an action, in place of a new way for a stage to
    end.
  - The design record is a slice of its own.
  - A split aims for about two thirds of the limit.
  - The driver counts again after a split, and asks about a file left whole once.
  - `/dev:refactor` plans one phase per Target.
  - The index files left at the three pages' old paths are watched.
- **The code-writer is told the limit** wherever the table is on: a file it creates stays under
  it. The operator: "Yes" (§ The writer is told the limit).
- **Runs in flight when an ad hoc refactoring run starts are the operator's to arrange:** "I'll
  take care of that". The plan builds nothing for it. A run in flight would merge against files
  the refactoring run has moved, since Pilot gives each stage an environment of its own.

Ruled on 2026-12-13, when the plan was already a Pilot project with nothing of it filed. The
operator's "Agreed/yes on everything" answered the three asks this session put to them:

- **The test batch is a plain work item, outside the slice pipeline,** and the switch-on is a
  second one. The operator's worry: "It feels like this is a very mechanical fix (I mean,
  actually cutting up the files, especially the test ones) and I'm worried going through the
  complete workflow is going to create a lot of useless overhead." For these two pieces of work
  the ruling overrules PilotApp's `CLAUDE.md`, "Code changes go through the `dev` plugin's slice
  workflow", which Pilot's rules otherwise follow. § Part 4 has the grounds.
- **Qlty comes in now,** not later: "I'm leaning towards adding enabling qlty to it, because
  otherwise it'll just go to the back burner again, and we demonstratably have code quality
  issues". This overrules the first day's "A full qlty implementation comes later". As asked
  and agreed:
  - the rule set is § Qlty's two smells, on source only;
  - every kind of finding is treated alike: a run fixes what it finds and planning refuses on
    it;
  - the one-time fix goes into the source slice;
  - the standing check is a card of its own after the line limit's, so the limit does not wait
    on qlty.
- **Reading the first batch's cost gates nothing.** It is a look back after the source slice
  (§ What to read after).
- **All other PilotApp work pauses for the project:** "I have no problem pausing all other work
  while this project does its work." So the three batches need one quiet stretch, not a window
  each.
- **KubeCoder waits.** The operator took it out of the Pilot project on 2026-12-12: "PilotApp is
  already significantly larger and I'm really not done with it yet. The pressure on KubeCoder to
  fix the code quality is a lot less." Its two cards stay in § Cards, not filed.

## Why: what the research shows

**Writers' contexts doubled, and reading large files is most of the growth.**

- The median code-writer's peak context went from 99k in early September to 189k in late
  October (`session-size-read-2026-10-27.md`). It ran at 180k–220k through November
  (`epic16-first-slices-read-2026-12-12.md`).
- Phase size explains part of it, not all. At matched size (6–15 files edited) the peak still
  rose from 131k to 197k. Base context added 11k and the writer's own output 22k, most of that
  with the move to Opus 5.5. "The rest is the bigger phases" (`session-size-read-2026-10-27.md`).
- Reading whole files inflates sessions that are large for other reasons too. In six sessions
  with twelve or more test runs, what inflated them "was still orientation reading (whole
  700-line files, a large file in three chunks)" (the same read).
- "About 60 % of a writer's growth is tool output, most of it reads of large files"
  (`epic16-first-slices-read-2026-12-12.md` § Sessions running out of context).

**The files are large, and they grew fast.** Sizes on 1 November and on 12 December:

| File | 1 Nov | 12 Dec |
|---|---|---|
| PilotApp `backend/app/services/session_start_service.py` | 95 KB | 122 KB, 2,734 lines |
| its tests | 303 KB | 473 KB, 13,299 lines |
| PilotApp relay service tests | 175 KB | 276 KB, 7,390 lines |
| PilotAppSpecs `design/database.md` | 4,546 lines | 12,218 lines, 917 KB |
| PilotAppSpecs `design/features.md` | 1,345 lines | 4,522 lines, 469 KB |

`database.md` is about 230k tokens, so no agent can read it whole any more. It had 99 commits
between 1 November and 12 December, and `features.md` had 106.

**`database.md` is the data-modelling guide's form, followed to the letter.** It is one write-up
of the whole model, in the guide's six parts and a physical appendix:

| Part | Lines |
|---|---|
| 1. Scope | 13 |
| 2. Entities | 2,772 |
| 3. Diagram | 1,659 |
| 4. Assertions | 2,139 |
| 5. Sample instances | 1,583 |
| 6. Decisions and open questions | 3,693 |
| 7. Physical appendix | 340 |

- **The guide never splits the document.** Its "Writing a model down" page wants "Six parts, in
  order, each under its heading" (FORM-1) per model. FORM-2 splits only the diagram, "one per
  subject area once a model passes about fifteen entities". Nothing splits the write-up, so every
  new entity lands in the same file.
- **The decisions part keeps history.** Part 6 is "the choices the other parts cannot carry".
  Nothing says a standing model states them as they stand now. PilotApp's holds 98 dated
  rulings, at about 37 lines each, with what each replaced, for example "(operator, 2026-10-15,
  in place of the call of 2026-10-14 that minted it…)". That is 30 % of the file.
- The guide is `DevGuidesPrivate/data-modelling/pages/writing-a-model-down.md`, and
  KubeCoderConfig's `data-modelling` skill is its digest. Neither says where a model's write-up
  lives or how large it may grow.

### Who grows the design pages

From 1 November to 12 December, 168 commits touched `database.md`, `features.md` and
`ui-conventions.md`, classified by their subjects:

| Who wrote them | Commits |
|---|---|
| Proposal absorptions | 42 |
| Close-out and wrap-up fixes | 37 |
| Operator rulings written in | 37 |
| Doc phases | 31 |
| Corrections | 18 |
| Triage | 3 |

Only the doc phases and the close-out fixes run inside a loop, and both write after the run's
count (§ A run splits what it grew). The rest are chat and Pilot sessions between runs, and the
plan stage wrote at most two of the 168. So a run never counts what it added to these pages
itself. For them the refusal at planning is the main path, not only the catch-all (§ What the
refusal will cost).

**Compaction did little harm, so this plan is about reading, not about the cut.** The December
compactions came from Claude Code's 400k auto-compact default. The eight sessions it cut showed
no real harm, and the default has been switched off (the epic16 read, same section).

**What isn't known.** No read measures a refactor. The session-size read ties a writer's peak
context to the phase's diff size and how many files it edits, not to file size. That smaller
files make smaller writer contexts is a bet; § What to read after says how to check it.

## The limit

The limit is 1,000 physical lines. 1,000 lines of PilotApp's Python is about 45 KB, roughly 11k
tokens, so a writer can read a whole file for a few percent of its usual context. A design page
is denser: `database.md` runs 75 bytes a line and `features.md` 104, so 1,000 lines of either is
19k–26k tokens.

Files over a given line count, migrations and generated files included:

| Over | 500 | 700 | 900 | 1,000 | 1,500 | 3,000 |
|---|---|---|---|---|---|---|
| PilotApp | 242 | 161 | 106 | 97 | 55 | 20 |
| KubeCoder | 144 | 92 | 59 | 54 | 27 | 9 |

- **Every file over 3,000 lines in both repos is a test.**
- **Source tails off near 2,800 lines in both.**

With migrations and generated code left out, 97 PilotApp files and 53 KubeCoder files are over
the limit. The full histograms in 50-line buckets are `hist-PilotApp.txt` and
`hist-KubeCoder.txt`, and the full lists are `oversize-PilotApp.txt` and `oversize-KubeCoder.txt`
(§ Method and data).

**Why 1,000 and not 900.** The two differ little, and each difference favours 1,000:

- It leaves about 330 lines between a split's aim and the next crossing, where 900 leaves 300.
- It takes 9 files out of PilotApp's one-time refactor and 5 out of KubeCoder's.
- It costs about 1k tokens more for each whole read of a file at the limit.

**A split aims for about two thirds of the limit,** not just under it. A 13,000-line test file
cut into fourteen files of 950 lines would cross again on its first edit, and each crossing costs
a split phase. 64 PilotApp files already sit between 700 and 1,000 lines.

**How often files cross.** Since 1 November, 60 PilotApp files went over 1,000 lines across 45
slices: 23 grew past it, and 37 were over it when they arrived, new or moved. KubeCoder had 2
(`crossed.py`).

## Part 1: the checks in the plugin

### The table

```toml
[refactor]
max_lines = 1000
paths = ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.go", "**/*.md"]
exclude = ["backend/alembic/**"]
spec_paths = [
    "design/database.md", "design/database/**/*.md",
    "design/features.md", "design/features/**/*.md",
    "design/ui-conventions.md", "design/ui-conventions/**/*.md",
]
```

- **`max_lines`** is a positive whole number.
- **`paths` and `exclude`** are git glob pathspecs relative to the repo root, as
  `migrations.paths` are.
- **`spec_paths`** are relative to the spec repo, as `devlock.lease` is: the spec repo has no
  `.aiworkflowrc` of its own, so the code repo's table names its pages. Its own `spec_exclude`
  is left out until a project needs one.
- **What counts** is the physical lines of every tracked file that matches. Files that
  `[[file_classes]]` classes as `generated` are left out too.
- `max_lines` and `paths` are required; the rest are optional.
- **`qlty`** and qlty's bars come with its own card (§ Qlty).

### One check

**One function answers what in a repo owes a refactor, and nothing outside it knows how that is
measured.** The operator first asked that "the code that does the check needs to be the same
whether it refuses the plan start, or triggers the additional refactoring phase", and then said
what that is for: "if I later move to qlty, we have just one piece of logic checking for
problems in a project (or set of projects?)". So qlty goes inside this function and changes
none of its callers (§ Qlty).

- **It returns findings.** Each is a file, the kind of problem, the measured value and the bar
  it is over. The first card builds one kind, a file over the line limit: in the repo through
  `paths` and `exclude`, and in the spec repo through `spec_paths`. Qlty's two kinds follow in
  a card of their own.
- **A kind carries its brief.** The split brief of § A run splits what it grew belongs to the
  kind "file over the line limit", not to the run step. Each of qlty's kinds brings its own.
- **Every caller acts on findings:** preflight's refusal, preflight's warning before a run, the
  run step, and the run step's second check after a split. `/dev:refactor` checks through the
  run step. None of them counts lines for itself. The rest of this plan calls a call of the
  check "the count", and a file over the limit stands for any finding.
- **Its unit is one repo with its own config.** A project, or a set of projects, is the same
  function called once per repo. The logic is already one for every project: the plugin is
  installed once on the shared home, and a project brings only its table.
- **Today it is called for the repo the stage started in,** and that repo's spec pages. So the
  refusal and the run step cannot differ on which files they mean. A sibling repo a slice also
  touches is checked in its own project's stages. Checking every repo a slice touched, or the
  fleet on a timer, would be a loop over repos and not a second implementation.
- **It reads the config when it is called,** not when the run starts. A slice whose last phase
  adds the table is checked by its own run.
- **It is a module of its own** under `plugins/dev/tools/`, with its suite.

### A run splits what it grew

- **When.** Once per run: after the plan's last phase has merged, before the loop-tail sweep.
- **Every file, not only the slice's.** The doc phase, the review's fix phases and the wrap-up
  all write after the count, so a count of the slice's own diff would never see the files they
  grew. Once a project's refactor has landed, every file over the limit is a recent crossing, so
  the phase stays small.
- **What it appends.** One phase for each Target that holds a file over the limit, at the end of
  the plan's phases: `### P<n> — Split the files over 1,000 lines in <Target>`. The Target is
  the component that owns the file, or the spec repo. The phase carries a `Target:` line, the
  files with their line counts, and the brief. Like a review's fix phase, it is committed in the
  spec repo and spends no generation. How a file maps to its component is settled when
  building; the driver already maps a phase's diff through `component_paths`.
- **The brief.**
  - Behaviour does not change.
  - Split along the code's own seams, such as a class, a feature or a route group, and split the
    tests to mirror the code.
  - Each file comes out at about two thirds of the limit (§ The limit).
  - No `_part2` files, and no file left over the limit.
  - Text is moved with a tool, such as a script that cuts by line range or `git mv`, and never
    retyped.
  - A split test file keeps every test: the collected tests are the same before and after.
  - Every import, reference and link follows the move.
  - Nothing else changes.
- **How it runs.** Like any phase: the code-writer, the gate, the merge, the stamp. The gate's
  suites show behaviour is unchanged. The loop-tail sweep then covers it, and the slice review
  reads it with the rest.
- **The driver counts again** once the split phase has merged. Nothing else checks that the
  writer brought every file under the limit.
- **A file that should stay whole**, such as a table that is one unit: the writer splits what it
  can and says why it left the file whole.
  - The second count finds the file still over. The driver appends no second split phase for
    it. It writes one close-out entry, labelled so that it comes to the operator as a decision:
    add an `exclude` for the file, or split it.
  - The run's fixes pass carries out the answer.
  - So the question is asked once, in the run where it arose, and an ad hoc run asks it the same
    way.
  - One gap is left. A planning that starts before the operator has answered refuses on that
    file, and the ad hoc run it brings asks again.
- **Gap:** a review fix phase, the doc phase or the wrap-up can push a file over the limit after
  the count. The next planning refuses on it, or the next run's step splits it.

### The writer is told the limit

Wherever the table is on, the code-writer's dispatch carries one line: a file it creates stays
under the limit, with the number.

- **Why.** Of the 60 PilotApp files that went over 1,000 lines since 1 November, 37 were over it
  when they arrived, new or moved, and 23 grew past it (`crossed.py`). A writer that knows the
  limit writes two files where it would have written one of 1,500 lines, and the run spends no
  split phase on it.
- **It is guidance, not a gate.** Nothing fails a phase over it, so it is not the phase gate of
  § Rejected alternatives. A file that arrives over the limit anyway is split by the run step.
- **It speaks of new files only.** A file the phase grows past the limit is the run step's.

### Why it runs before the review

- **A split is a judgment the suites cannot make.** A suite passes on `test_x_part2.py` just as
  it does on a split along the code's seams. The reviewer is what judges it.
- **The ruling is one review, of the finished slice** (2026-12-11, `CLAUDE.md` § Settled
  rulings). A split after it would go unreviewed, or need a second review.
- **A split's usual failure is a known late find**: "the thing a phase deleted or changed is
  still referred to somewhere outside its diff" (`risk-review-2026-08-27.md` § 5). The read says
  the consult and the second test rounds found those. Both still run after the split, and so
  does the review.
- **The review's fix phases then edit files where they will stay.**
- **Price:** the review also reads the moved code. Git sees no rename in a split, so a file split
  in two shows as about its own length in diff lines.

### Why the code-writer and not a new role

- **Our own measurement.** The two-stage doc phase cost about twice as much per phase and was
  reverted: "a fresh session working from a hand-over brief re-orients regardless" (the ruling in
  `CLAUDE.md`, from `doc-phase-read-2026-09-04.md` § 6).
- **Anthropic's measurement.** Their harness article put mandatory delegation to a specialist at
  +55 %, on a toy benchmark (`unhobbling-read-2026-12-11.md`, R3).
- **A split is code work the writer already does.**

### Planning refuses: the catch-all

- **Where.** A check of `preflight --for plan`, named `refactor`, which the plan stage runs
  before any planning is spent. It runs after preflight's own sync, so it counts the tree as
  pulled. It calls the check of § One check.
- **What it is.** An ordinary preflight failure, the project's to fix. Its fact is the files
  over the limit, each with its line count. Its fix is to run `/dev:refactor`.
- **What the plan stage does with it** is what it does with any preflight failure today, so the
  skill does not change: "A failure is an `action` document: its heading the fix in a line, its
  body the `fact`, the `fix` and the `output`". It registers the action and ends its turn, and
  "its continuation starts again at this step" (the plan-slice skill, § The start).
- **What Pilot does with the action** is § Part 2.
- **Without Pilot,** the operator runs `/dev:refactor`, marks the action done and says
  "continue", as for any preflight action.
- **The run stage does not refuse.** `preflight --for run` gives the count as a warning. A
  planned slice waiting in the queue runs as planned, and the run step splits whatever is over
  the limit by its end.

### What the refusal will cost

**For the design pages, each crossing is likely to cost an ad hoc run, and on PilotApp that may
be one or two runs a week at first.** The estimate is rough:

- `database.md` and `features.md` together grew about 10,800 lines in the six weeks from 1
  November.
- A page split to two thirds of the limit crosses again after about 330 to 500 lines. At the
  same growth that is 20 to 30 crossings in six weeks.
- A run's step catches only what is over the limit when it counts. The run's own doc phase and
  wrap-up write later, and the sessions between runs later still, so most crossings wait for the
  next planning.
- One refusal covers every file over the limit at that moment, so there are fewer runs than
  crossings.

Two things should bring it down. The fixed guide stops the dated history going into the data
model, and that history is 30 % of the file today. And PilotApp's doc plan gains a line that
has the doc phase split a page it takes past the limit (§ Part 4). The real figure is the first
thing to read once the checks are on (§ What to read after).

### The ad hoc refactoring run: `/dev:refactor`

A stage skill, started by a work item whose brief opens `/dev:refactor`, like `/dev:plan-slice`
and `/dev:run-slice`.

- **It writes a slice:** a `slice.md` saying what is over the limit, a `plan.md` with no phases,
  and a `verification.json` with two criteria. No file is over the limit, and every suite is
  green.
- **The run's own step plans it.** Started on a plan with no phases, the run step counts at
  once and appends the split phases, one per Target, as in any run. So the ad hoc run has no
  planning code of its own. Whether the driver starts on a plan with no phases is to check when
  building. If it does not, the skill calls the same append before it starts the run.
- **There is no plan loop:** the count is the plan.
- **It runs the slice through the run loop** as `/dev:run-slice` does: gated, merged, reviewed
  once and closed out. In PilotApp and KubeCoder that includes the test phase, the doc phase and
  the wrap-up, which both projects run.

Record: `CLAUDE.md` § Settled rulings, "No lanes, literal-edit bundles or no-research plan
variant in the plugin … 'if I need this again, I'll ask for it directly'". A plan the driver
writes from a count is such a variant, and the operator asked for this one directly on
2026-12-12.

### Rejected alternatives

- **After the review.** The split would go unreviewed, or need a second review round. See
  § Why it runs before the review.
- **The limit as a phase gate,** as the migrations check is. Every phase that grows a file would
  have to refactor in the middle of its feature, and it would move files that later phases' plan
  text cites.
- **Checking only the files the slice changed.** That misses everything written after the count.
  See § A run splits what it grew.
- **A dedicated refactoring role.** See § Why the code-writer and not a new role.
- **Handing the list to the plan-writer** to place the splits in the feature's plan. The
  refusal keeps refactoring out of feature slices, and the plan-writer plans against files that
  are already split.
- **A line in the project's doc plan as the only mechanism,** telling the doc phase to split a
  design page it grows. It covers only the doc phase, a fifth of the pages' writers;
  `spec_paths` covers them all. PilotApp's doc plan gains the line as an addition.
- **A chore line as a new way for a stage to end,** which this plan's first draft had: the
  stage's last line names a command, and Pilot parses it and runs it. Pilot's claim of an action
  already does this, with the hold, the Done and the continuation built (§ Part 2).
- **Phases grouped by directory in an ad hoc run.** After the one-time refactor an ad hoc run
  meets a handful of files, so one phase per Target is enough.
- **Counting a sibling repo's own table in a run.** The refusal cannot know which repos a slice
  not yet planned will touch, so the run step would count files the refusal never does.

### The change

- **A new module** for the check of § One check, with its suite.
- **`project_config.py`.** The `[refactor]` table of § The table, with a suite.
- **`preflight.py`.** The `refactor` check: a failure under `--for plan`, and under `--for run` a
  warning with the number of files over the limit, so a project switched on before its refactor
  shows it.
- **`run_loop.py`.** The step, its second count and the close-out entry for a file left whole,
  with suites in `test_run_loop.py`, plus the phase's kind in the state, the debrief and Pilot's
  progress step. Also the line in the code-writer's dispatch, with `docs/agent-dispatch.md`.
- **The `/dev:refactor` skill,** and whatever of `run-slice`'s procedure it shares.
- **The `plan-slice` skill** does not change.
- **Docs.** `docs/run-loop.md` (the overview and § After the last phase),
  `docs/project-contract.md` (the table), `docs/preflight.md` (the check), and `docs/pilot.md`
  (`/dev:refactor` as a stage).
- **The labeller.** If it tells phase kinds apart by title, the new kind needs a label and a
  labeller version bump. Check this when building.
- **The plugin's version and changelog.**
- **Qlty's two kinds** are a second change, card 11: the check's call of qlty and its config,
  the two briefs, the table's keys, preflight's check of the toolchain, their suites and docs.

### Qlty

**Qlty goes inside the check of § One check, in a card of its own after the line limit's.** The
operator ruled it in on 2026-12-13 (§ Decided). This plan supersedes `qlty-plan-2026-10-02.md`
wherever the two differ. The operator: "The qlty plan is very much a draft. Assume our approach
supersedes whatever you've read there."

- **Qlty measures functions and duplicates; the line count stays the measure of every file.**
  The rule set, read on PilotApp on 2026-12-13 with qlty 0.680.0, is two smells:
  `function_complexity` at 35 (qlty's default is 18), and `identical_code`. Every other smell is
  off, and no linter plugin runs. The config of that read is `qlty.toml` beside the plan's
  scripts (§ Method and data).
  - `function_complexity` at 35: below it a refactor is pedantry (a keyboard handler with a
    nested ternary scores 30); above it are functions doing two jobs. PilotApp has 37 at 35.
    Qlty has no exception for one function or file: `[[ignore]]` and `[[triage]]` both leave a
    smell in place.
  - `file_complexity`: of its 106 files and the 97 over 1,000 lines, 28 are in both. 27 files
    were flagged only for the sum of moderate functions, and a split does not simplify those.
  - `similar_code` matches on shape alone. Of its 31 groups, 25 were thin route handlers and 4
    were same-shaped schemas or tuples; one was a real copy.
  - `nested_control_flow`: 10 of its 11 hits lie in functions already over 35.
    `return_statements` and `boolean_logic` flag early returns and flat condition chains that
    read fine. `function_parameters` at 12 had one real hit.
  - Bandit and Ruff's BLE001, through qlty, found only deliberate code.
- **It reads source only.** `qlty smells` leaves out the files its `test_patterns` name unless
  asked for them, and the rule set names the tests there. So the test batch of § Part 4 stays
  moved text. This is read from the config and from the October draft's check of the default on
  0.651.0; that the 37 functions are all source was not counted again.
- **Every kind is treated alike.** A run fixes a finding of either kind as it splits a file,
  and planning refuses on one: the bars are absolute, as the line limit is.
  - No caller changes, and nothing compares a run's findings with its base's. The October
    draft's delta is not built.
  - The run step's phase for a Target lists its findings by kind, each kind with its brief.
  - The brief for a function over the bar: behaviour does not change, the function is cut along
    the jobs it does, and no test changes but one that names a private helper.
  - The brief for identical code: one copy stays, and every caller uses it.
  - The slice review reads these phases as code. They rewrite, where a split moves.
- **A function the writer leaves whole** is asked about once, as a file left whole is (§ A run
  splits what it grew). Qlty has no exception for one function, so an allowance is the check's
  own filter over qlty's findings, keyed by file and function name. Its shape in the table is
  settled when building.
- **The plugin manages qlty, and a project keeps no `.qlty/`.** `qlty = true` in the
  `[refactor]` table switches the two kinds on. The defaults are the plugin's, and a project
  overrides one in the table (`function_complexity = 40`, say). Qlty will not run without
  `.qlty/qlty.toml` at the repo root and takes no path to one, so the check writes it before
  each run and keeps `.qlty/` out of git through `.git/info/exclude`, where qlty also puts its
  log and cache links. Its excludes come from `.aiworkflowrc`: the `generated` file class and
  the migrations' paths.
- **Qlty comes from a toolchain in KubeCoder's catalog,** which a project adds to its
  `.kubecoder/config.yaml`. `kc catalog` has none today, and no qlty binary is on the pod
  (both looked for on 2026-12-13, after that day's read). The check calls it through `cexec`.
  Where the table asks for qlty and the environment has no such toolchain, preflight fails, and
  its fix names the entry to add.
- **A qlty that cannot run is a preflight failure,** never a silent pass.
- **The October draft's scheduled sweep,** `/dev:refactor-sweep`, is `/dev:refactor`.
- **The table is called `[refactor]`** rather than after the line count, for this reason.

## Part 2: Pilot does the refusal's fix

**Pilot already has the mechanism, so its part is one rule line and nothing is built in its
server.** The operator's rule, "when AI workflow is asking for you to do a chore, please do it",
is what Pilot's claim of an action does.

- **What exists.**
  - A preflight failure already reaches Pilot as an action: "A preflight failure, either
    stage's: an `action`, its heading the fix, its `check` that preflight passes"
    (`PilotProjects/rules/stages.md` § What a stage registers).
  - Pilot can already do an action itself: "An action Pilot may run under the grants that a work
    item does is claimed" (`PilotProjects/rules/routing.md` § The claim). Pilot adds the work
    item, holds the action through that work's run, and writes its Done. The document then
    closes and the stage that asked is continued (PilotApp `docs/round-trip.md`, "A claimed
    action").
- **What Pilot learns.** One rule in `PilotProjects/rules/stages.md`: a preflight failure whose
  fix names a `/dev:` command is claimed, with a work item whose brief opens with that command.
  The fix names the command, so Pilot keeps no list of which command fixes what, and it learns
  nothing about refactoring. A later check, such as a qlty smell, can name its own.
- **No loop.** The plan stage's continuation runs preflight again, so a refusal that still holds
  is a new action, not a silent retry. A refactoring run that could not finish ends on a
  question to the operator (§ A run splits what it grew, on a file that should stay whole), and
  "an act the run leaves undone is the operator's again" (the same § The claim).

**To confirm on Pilot's side when the card is taken.** Both come from reading Pilot's docs, not
its server code:

- that the work item of a claim may be a stage's brief;
- that planning then waits on the refactoring run's close-out. Pilot holds a claimed action
  while "a question the run puts to the person" is open (`docs/round-trip.md` § Held through the
  run). So where the refactoring run's close-out asks the operator anything, the plan stage
  continues only once they have answered it.

## Part 3: the data-modelling guide and skill

The guide changes first and the skill's digest follows it, since the skill says "The guide is the
only source". There are two changes, and the guide's own page gets their exact wording:

- **A model past about fifteen entities is written down per subject area.** Each area gets a
  write-up of its own, in a file of its own, with its six parts. An overview names the areas and
  carries the relationships between them. This extends FORM-2 from the diagram to the whole
  write-up.
- **A standing model's decisions state the current model.** Each choice stands as it is now,
  with its reason. How it got there, and what it replaced, stays in the change's own write-up
  (the proposal or the slice) and in the project's decision record.

This does not reopen the ruling of 2026-12-11 that the skill's write-up and options rules are
not scoped down. Every area keeps all six parts, and a change still runs the options in order
(NEW-2). What changes is where the write-up lives, and that its decisions describe the present.

The guide's earlier work was tracked in AIWF (AIWF-81), so the card goes there. PilotApp's
`database.md` split follows the new form, and its next change keeps it.

## Part 4: the one-time refactor

**PilotApp's refactor is three batches: two slices and a plain work item.** The source files and
docs are a slice, and so is the design record. The test files are a work item outside the slice
pipeline. All other PilotApp work is paused while they run (§ Decided), so the order below is
the only wait between them.

The operator on the first day: "I do agree that it can't be reviewed normally. Test files tend
to be easier to split. We could consider having separate batches for the test files and the main
code files." And on 2026-12-13, of the cutting itself: "a very mechanical fix … especially the
test ones".

### Why the test batch is no slice

- **Everything the plan asks of it is deterministic.** No source file changes, the collected
  tests are the same set, the suites are green, and no test file is over the limit. A script
  checks each. Nothing is left for a stage of the pipeline to judge.
- **As a slice it is almost all overhead.** Pilot's read of it, 2026-12-13: 35 to 70 gated
  phases; a review that cannot read its diff, about 360,000 lines, since a split shows no
  rename and the reviewer runs under a two-hour timeout; and a test phase, a doc phase and a
  wrap-up with nothing to find. Its extrapolation is $600–1,200 and three to five days.
- **A writer that reads the files is the cost this plan is against, at its worst.** The largest
  test file is 13,299 lines, more than a writer's whole usual context. The work item cuts from
  an outline and never reads a file whole (§ The test files).
- **What a slice would have given, and what stands in for it:**
  - The review of seams and names: the test files mirror the modules the source slice left, so
    the seams are already judged there.
  - The doc phase: the brief has every citation of a moved test path follow the move.
  - The close-out: what the session finds outside its brief comes back in a document it
    registers with Pilot.
  - The debrief: none. The work item's span on Pilot's timeline is its record.

### Why the source batch stays a slice

- **Where a 2,700-line service is cut is a judgment,** and the slice review is what reads it.
- **Qlty's fixes rewrite code.** A function brought under the bar is new code, which a review
  has to read as such.
- **What checks the moved text** is a criterion in the slice's `verification.json`, so the test
  phase checks it and the reviewer reads it as the plan's: the test files change only where
  they name a moved module or a private helper, and the suites are green. The slice's plan says
  so, so the reviewer does not spend its two hours reading moved lines. Its diff is about
  90,000 lines.
- **The split phases come first and qlty's phases after them,** never mixed in one phase. In a
  diff that shows no rename, the reviewer cannot otherwise tell a rewritten line from a moved
  one. Pilot asked for this, and the plan takes it.
- **Not `/dev:refactor`.** It would need the table switched on first, which refuses every
  PilotApp planning until the batch lands.

### The order

1. **The source slice,** card 6. It waits for the qlty toolchain alone (card 10), which its
   done-when runs. PilotApp selects the toolchain before the slice is planned, since a stage's
   environment carries what the config held when it started.
2. **The test files' work item,** card 7, after the source slice has merged, so that the tests
   mirror the code as it then stands.
3. **The design record's slice,** card 5, once the guide is fixed (card 3). It touches
   PilotAppSpecs and a few pages that point into it, so it can run beside the other two.
4. **The switch-on,** card 12 (§ Part 5).

Backlog slices that cite an old path are grounded again by the plan-preparer at plan time.

### PilotApp

**The design record.** Three pages are split in place in PilotAppSpecs `design/`:

| Part | File | Lines | Commits since 1 Nov |
|---|---|---|---|
| Data model | `database.md` | 12,218 | 99 |
| Scope and feature list | `features.md` | 4,522 | 106 |
| UI rulings | `ui-conventions.md` | 953 | 28 |

`ui-conventions.md` is a few lines under the limit and still growing, so it is split with the
other two, as ruled. The interaction rulings, `feed-model.md`, are 693 lines and need nothing.
This slice waits for the guide fix (§ Part 3) and for nothing in the plugin.

How they are split:

- **The data model** is split in the fixed guide's form (§ Part 3): a write-up per subject area,
  an overview, and decisions that state the current model. The dated history in today's part 6
  is not carried over. It stays in git, and in the proposals and slices that made each change.
- **The other two pages each become a folder of pages** under `design/`, split along their
  sections.
- **The old file stays as a short index** linking the new pages. Every citation of the old path
  then still lands: 67 of the 333 decision rows point at `design/` pages, and completed slices,
  plans and code comments cite these files.
- **Feature ids and section anchors stay as they are.**

**The data model's rewrite is why this is a slice of its own.** It drops text, where every other
batch only moves it. 37 of the 168 commits were operator rulings written straight into the
pages, with no proposal or slice behind them. For those the page is the only write-up today,
and after the rewrite their history is in git alone. The slice's close-out is the operator's
review of that rewrite, apart from the code moves.

What follows the split:

- **`design/tools/check_ledger.py`** parses `features.md`'s feature ids against
  `feature-ledger.md` and the implementation plan's §3. It reads the new feature pages.
- **The pages that point at them:** PilotApp's `CLAUDE.md`, `docs/change-discipline.md` and
  `docs/slice-doc-plan.md` (which names `features.md` and the ledger), PilotAppSpecs'
  `design/README.md` reading order, and the decision rows that cite a section.
- **`spec_paths` in PilotApp's table** watches the split pages and the three index files from
  the switch-on, whoever grows them (§ Part 5).
- **PilotApp's `docs/slice-doc-plan.md` gains a line** that has the doc phase split a page it
  takes past the limit.

Left as they are, by the operator's choice of three parts: the other PilotAppSpecs files over
1,000 lines.

- `design/mockup/README.md`, 3,664 lines
- `design/server-runtime.md`, 1,638 lines
- `design/the-brain.md`, 1,360 lines
- `design/implementation-plan.md`, 1,259 lines
- `design/data/notes-all.md`, 1,114 lines
- `design/engine-and-sync.md`, 1,006 lines

**The source files and docs.** 26 source files and 2 docs, 44,551 lines. The largest:

| Lines | Kind | File |
|---|---|---|
| 2,734 | source | `backend/app/services/session_start_service.py` |
| 2,550 | source | `backend/app/services/fake_controller.py` |
| 2,094 | source | `backend/app/services/brief_service.py` |
| 1,173 | doc | `docs/slice-test-plan.md` |
| 1,100 | doc | `docs/work.md` |

After the splits, the same slice brings qlty's findings in the source under its bars: the 37
functions at 35 or over, and the identical code. How many groups of identical code there are
was not kept from the read; the slice's planning runs qlty for the list.

**The test files.** 69 test files, 181,159 lines: 66 Python in the backend and 3 TypeScript
specs in the frontend. The largest:

| Lines | File |
|---|---|
| 13,299 | `backend/tests/services/test_session_start_service.py` |
| 8,364 | `backend/tests/engine/test_record.py` |
| 7,390 | `backend/tests/services/test_relay_service.py` |

How the work item splits them:

- **Before the first cut** it lists each component's collected tests. PilotApp's backend lists
  them with `pytest --collect-only -q`, and the frontend's runner has its own listing.
- **One session orchestrates,** and a sub-agent takes each group of files that test one area.
- **A file is cut from its outline,** never read whole: its classes and functions with their
  line ranges, then a cut list that gives each range a new file, named for the module it tests.
- **A script moves the ranges,** each piece keeping the file's imports, and ruff then drops the
  imports a piece does not use. Nothing is retyped. The three TypeScript specs are cut the same
  way, with the frontend's own lint for the imports.
- **Fixtures and helpers several pieces share** move to a `conftest.py` or a helper module
  beside them.
- **Each piece comes out at about two thirds of the limit,** and no piece is a `_part2`.
- **One commit per file split.**
- **It ends on its checks:** the diff from its base names test paths alone, the before and
  after lists of collected tests are the same by name with the file left out, the suites are
  green, and `oversize.py` reports no test file. A file left whole is named with the reason.

The cutting script is the work item's own. If it earns its keep, it is the tool the run step's
split brief asks for, and it moves into the plugin then.

### KubeCoder

**KubeCoder waits** (§ Decided). What follows is the plan as first written. When it is taken up,
its test batch becomes a work item as PilotApp's is, and qlty is read on it first.

Two slices.

**1. The source files and docs.** 13 source files and 4 docs, 26,826 lines. The generated
`worker/internal/contracts/contracts_gen.go` (1,045 lines) is left out. The largest:

| Lines | Kind | File |
|---|---|---|
| 2,862 | source | `controller/src/kubecoder_controller/podcomposer.py` |
| 2,287 | doc | `docs/api/controller-api.md` |
| 2,264 | source | `vscode-desktop/extension.ts` |
| 2,240 | source | `bot/src/kubecoder_bot/render.py` |
| 1,409 | doc | `manual/docs/reference/controller-yaml.md` |

The four docs are two wire contracts and two manual reference pages. Decision rows and code
comments cite them by path, and the manual's `mkdocs --strict` build catches a broken link.

**2. The test files, and the switch-on.** 36 test files, 86,395 lines. The largest:

| Lines | File |
|---|---|
| 7,530 | `bot/tests/test_dispatcher.py` |
| 6,246 | `controller/tests/test_podcomposer.py` |
| 5,530 | `vscode-desktop/test/extension.test.ts` |

The counts are from KubeCoder's last commit, 2026-12-06.

**Nothing in the design record needs work.**

- **KubeCoderSpecs holds little outside `slices/` and `archive/`:** its README, the decision
  index (each decision's rationale already lives in a KubeCoder doc), handovers, a flyer and
  scripts. None of its files is over the limit.
- **KubeCoder has no database** (`docs/conventions/no-database.md`).
- **Its wire contracts already moved in,** on 2026-09-01.

## Part 5: switching it on

**A small work item adds the table to PilotApp's `.aiworkflowrc`,** under the same ruling as the
test batch (§ Decided). It waits for the three batches, for the plugin's checks with qlty's
kinds released and installed, for `/dev:refactor`, and for Pilot's rule.

- Its check is the plugin's own: `preflight --for plan` passes its `refactor` check with the
  table in. Anything it finds is split or fixed before the table is committed.
- From then on, planning refuses while a finding stands, and every run fixes what it grew.

PilotApp's table. Its `spec_paths` name the split pages' folders and the index files left at
the old paths, so a session that appends to an index out of habit is caught too:

```toml
[refactor]
max_lines = 1000
paths = ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.go", "**/*.md"]
exclude = ["backend/alembic/**"]
spec_paths = [
    "design/database.md", "design/database/**/*.md",
    "design/features.md", "design/features/**/*.md",
    "design/ui-conventions.md", "design/ui-conventions/**/*.md",
]
qlty = true
```

KubeCoder has no spec-repo pages to watch, and no `[[file_classes]]` rule for its generated
files, so its `exclude` names them:

```toml
[refactor]
max_lines = 1000
paths = ["**/*.py", "**/*.ts", "**/*.go", "**/*.md"]
exclude = ["**/*_gen.go", "**/contracts/contracts.d.ts"]
```

## At 2.0: moving the record into PilotApp

PilotApp's three parts of the design record move into PilotApp's `docs/` once version 2.0 is
out, not now.

- **Why later.** PilotApp's `CLAUDE.md` makes `design/` "the plan … for as long as version 1 is
  built". Once 2.0 ships, the record stops being the plan and becomes product documentation, and
  the move follows from that.
- **What it will take then:**
  - **A public-repo check.** PilotApp is public, and its `CLAUDE.md` says "no excerpt of a real
    project, chat or decision document goes into a commit here". Each moved page is checked for
    examples taken from real work.
  - **The rule change** in PilotApp's `CLAUDE.md`.
  - **The ledger checker reading across the two repos,** unless the ledger has retired by then.
- **Why it belongs with the code.** Asked what PilotApp would miss if the spec repo were deleted
  after 2.0, the read of PilotAppSpecs named three things PilotApp's 33 doc pages don't carry:
  the data model, the scope and feature list, and the binding UI and interaction rulings. It also
  named the mockup, which 13 PilotApp files cite as the styling reference. Everything else in the
  spec repo is process or history.
- **The decision index is already in good shape.** 227 of its 333 rows point at a PilotApp doc,
  as KubeCoder's index does, so deleting the spec repo would lose only the lookup table.
- **The precedent.** KubeCoder moved its wire contracts in from its spec repo on 2026-09-01, "so
  a contract edit now lands on the same phase branch as the code".

## Cards

Twelve cards. Ten are to be filed: 1 to 7 and 10 to 12. Cards 8 and 9 are KubeCoder's and wait
(§ Decided). The numbers of the first nine are the ones Pilot's project already uses.

- **Cards 1, 3 and 10** can start at once.
- **Card 2** waits for card 1.
- **Card 4** waits for card 2.
- **Card 5** waits for card 3.
- **Card 6** waits for card 10.
- **Card 7** waits for card 6.
- **Card 11** waits for cards 1 and 10.
- **Card 12** waits for cards 2, 4, 5, 6, 7 and 11.
- **Cards 5 and 6 are slices.** Cards 7 and 12 are plain work items in PilotApp, by the
  operator's ruling of 2026-12-13. The rest are work items in their own repositories.
- **All other PilotApp work is paused** while cards 5, 6, 7 and 12 run.

### 1. AIWF: dev: one count of the files over a project's line limit, which a run splits and planning refuses on

> When a code repo's `.aiworkflowrc` has a `[refactor]` table, the files it names are held to
> its limit. The table has `max_lines` and `paths`, with optional `exclude` and `spec_paths`, the
> last relative to the spec repo. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 1.
>
> - **One function checks,** in a module of its own, and returns findings: the file, the kind of
>   problem, the measured value and the bar. Today the one kind is a tracked file the table names
>   that is over the limit, in the repo or in the spec repo. Files `[[file_classes]]` classes as
>   generated are left out. Everything below acts on its findings and none counts lines for
>   itself, so that qlty can later go inside the function and change no caller.
> - **`preflight --for plan` fails its `refactor` check** while any file is over the limit, after
>   its sync. The fact is the files and their counts, and the fix is to run `/dev:refactor`. The
>   plan-slice skill registers it as an action, as it does any preflight failure, and does not
>   change. `preflight --for run` gives the count as a warning.
> - **The run loop splits what a run grew.** Once the plan's last phase has merged, and before
>   the loop-tail sweep, it counts, reading the table at that moment. For each Target holding a
>   file over the limit it appends one phase, `Split the files over <N> lines in <Target>`,
>   listing them, with the plan's brief. The phase is committed like a review's fix phase and
>   spends no generation. It runs like any phase, and the slice review reads it with the rest.
> - **The driver counts again** once the split phase has merged. For a file still over the limit
>   it appends no second phase. It writes one close-out entry that comes to the operator as a
>   decision: add an `exclude` for the file, or split it.
> - **The code-writer's dispatch says** a file it creates stays under the limit, with the
>   number. It is guidance, and nothing fails a phase over it.
> - With no table, nothing changes.
>
> Done when:
>
> - the count, the check and the step are built, with suites;
> - `run-loop.md`, `project-contract.md`, `preflight.md` and `agent-dispatch.md` describe them;
> - the labeller has been checked for the new phase kind;
> - the version is bumped, the changelog written, and the version released.

### 2. AIWF: dev: /dev:refactor, an ad hoc run that splits the files over a project's line limit

> A stage skill, started by a work item whose brief opens `/dev:refactor`. It writes a slice: a
> `slice.md` saying what is over the limit, a `plan.md` with no phases, and a `verification.json`
> with two criteria, no file over the limit and every suite green. It then runs the slice through
> the run loop as `/dev:run-slice` does: gated, merged, reviewed once and closed out.
>
> The run's own step appends the split phases, with card 1's count, so the skill has no planning
> code of its own. If the driver does not start on a plan with no phases, the skill calls the
> same append before it starts the run. There is no plan loop. The settled ruling against a
> no-research plan variant says "if I need this again, I'll ask for it directly", and the
> operator asked for this one on 2026-12-12. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 1, "The ad hoc refactoring run".
>
> Done when:
>
> - the skill exists, with suites for the slice it writes;
> - `pilot.md` names it as a stage;
> - the version is bumped, the changelog written, and the version released.

### 3. AIWF: data-modelling: a large model is written down per subject area, and its decisions state the current model

> The data-modelling guide (`DevGuidesPrivate/data-modelling/pages/writing-a-model-down.md`) has a
> model written down as one six-part write-up. Only the diagram splits per subject area (FORM-2),
> and the decisions part says nothing about history. Following it to the letter grew PilotApp's
> `design/database.md` to 12,218 lines, 30 % of them dated rulings with what each replaced. Change
> the guide so that a model past about fifteen entities is written down per subject area, each
> area a write-up of its own in a file of its own with its six parts, under an overview that names
> the areas and carries the relationships between them. Also make a standing model's decisions
> state each choice as it stands now, with its reason, while the history stays in the change's
> proposal or slice. Then bring KubeCoderConfig's `data-modelling` skill digest in line; the skill
> names the guide as "the only source". Evidence and the wider plan:
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Why and § Part 3.
>
> Done when: the guide page carries both rules with ids, the skill's digest names them, both are
> released, and the site is rebuilt.

### 4. P: Pilot claims a preflight action whose fix is a workflow command

> No slice: one rule in `PilotProjects/rules/stages.md`, made in a conversation.
>
> A stage's preflight failure already reaches Pilot as an action, and Pilot already claims an
> action a work item can do (`rules/routing.md` § The claim). Add the rule that a preflight
> failure whose fix names a `/dev:` command is claimed, with a work item whose brief opens with
> that command. The first is `/dev:refactor`, the fix of a plan stage that refuses while files
> are over the project's line limit. Pilot keeps no list of which command fixes what.
>
> The operator wants this light, one general rule: "when AI workflow is asking for you to do a
> chore, please do it". The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md`
> § Part 2.
>
> Confirm two things while there: that a claim's work item may be a stage's brief, and that the
> claim is held until the refactoring run's close-out is answered, so planning waits on it.
>
> Done when: the rule is in, and a plan stage refused on a file over the limit was continued
> after Pilot's own `/dev:refactor` work item.

### 5. P: Split the data model, feature list and UI conventions pages of the design record

> One slice in PilotAppSpecs, run with all other PilotApp work paused, after AIWF card 3.
> The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 4.
>
> - Rewrite `design/database.md` in the data-modelling guide's new form: a write-up per subject
>   area, an overview, and decisions that state the current model, each file under 1,000 lines
>   and near two thirds of that. The dated history in today's part 6 is not carried over.
> - Split `design/features.md` and `design/ui-conventions.md` each into a folder of pages of the
>   same size.
> - Leave each old file as an index, and keep feature ids and section anchors.
> - Make `design/tools/check_ledger.py` read the new feature pages.
> - Update what points at the split pages: PilotApp `CLAUDE.md`, `docs/change-discipline.md`,
>   `docs/slice-doc-plan.md`, `design/README.md`, and the decision rows that cite a section.
> - Add the line to PilotApp's `docs/slice-doc-plan.md` that has the doc phase split a page it
>   takes past the limit.
>
> Done when:
>
> - the three pages are split and no page of theirs is over 1,000 lines;
> - `check_ledger.py` is green;
> - the operator has read the data model's rewrite in the slice's close-out.

### 6. P: Split every source file and doc over 1,000 lines, and bring qlty's findings under its bars

> One slice, run with all other PilotApp work paused, after KC card 10. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 4 and § Qlty.
>
> - Split every source file and doc in PilotApp over 1,000 lines (26 source files and 2 docs on
>   2026-12-12, 44,551 lines; `oversize.py` beside the plan lists them), along the code's own
>   seams, each file coming out near two thirds of the limit.
> - Then, in phases of their own after every split phase, bring qlty's findings in the source
>   under its bars: every function at cognitive complexity 35 or over (37 on 2026-12-13, with
>   qlty 0.680.0) is cut along the jobs it does, and identical code keeps one copy that every
>   caller uses. The rule set is `qlty.toml` beside the plan's scripts. No split phase rewrites
>   a function, and no qlty phase moves a file.
> - PilotApp's `.kubecoder/config.yaml` selects the qlty toolchain before this slice is
>   planned, in a commit of its own, so that the stages' environments carry it. The slice runs
>   qlty with the plan's rule set as an untracked `.qlty/qlty.toml`: PilotApp keeps no `.qlty/`.
> - Behaviour does not change. Text is moved with a tool, never retyped.
> - The test files change only where they name a moved module or a private helper.
> - The plan states that the moved text is checked by these criteria, that the review judges
>   the seams and the names, and that it reads qlty's phases as code.
>
> Done when:
>
> - `oversize.py` reports no source file or doc over 1,000 in PilotApp;
> - qlty, with the plan's rule set, reports no smell in PilotApp;
> - the suites are green, and the slice's diff of the test files holds only lines that name a
>   moved module or a private helper.

### 7. P: Split every test file over 1,000 lines, as a work item outside the slice workflow

> A plain work item in PilotApp, not a slice, run with all other PilotApp work paused, after
> P card 6 has merged. The operator ruled it on 2026-12-13: "It feels like this is a very
> mechanical fix (I mean, actually cutting up the files, especially the test ones) and I'm
> worried going through the complete workflow is going to create a lot of useless overhead."
> For this work the ruling overrules PilotApp's `CLAUDE.md`, "Code changes go through the `dev`
> plugin's slice workflow". The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md`
> § Part 4.
>
> - Split every test file in PilotApp over 1,000 lines (69 on 2026-12-12, 181,159 lines: 66
>   Python, 3 TypeScript; `oversize.py` beside the plan lists them) to mirror the modules as
>   card 6 left them. Each piece comes out near two thirds of the limit, and none is a `_part2`.
> - Before the first cut, list each component's collected tests (the backend's with
>   `pytest --collect-only -q`).
> - The main session orchestrates, and a sub-agent takes each group of files that test one area.
> - Cut each file from an outline of its classes and functions with their line ranges, never
>   from a whole read: a cut list gives each range a new file, a script moves the ranges with
>   the file's imports, and the component's lint drops the imports a piece does not use. Nothing
>   is retyped.
> - Fixtures and helpers that several pieces share move to a `conftest.py` or a helper module
>   beside them.
> - No source file changes. Every citation of a moved test path, in docs and decision rows,
>   follows the move.
> - One commit per file split, pushed to `main`, the build followed.
> - What the session finds outside this brief goes into a document it registers with Pilot.
>
> Done when, each given in the session's last message with the commit range:
>
> - the diff from the base commit names test paths alone, and the citations that followed;
> - the before and after lists of collected tests are the same, compared by name with the file
>   left out;
> - the suites are green;
> - `oversize.py` reports no test file over 1,000 in PilotApp, or each file left whole is named
>   with the reason.

### 8. KC: Split every source file and doc over 1,000 lines

Not filed: KubeCoder waits. The text is the first day's.

> One slice, run with nothing else in flight in KubeCoder. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 4.
>
> - Split every source file and doc in KubeCoder over 1,000 lines (13 source files and 4 docs on
>   2026-12-06, 26,826 lines; the generated `contracts_gen.go` left out; `oversize.py` beside the
>   plan lists them), along the code's own seams, each file coming out near two thirds of the
>   limit.
> - Behaviour does not change. Text is moved with a tool, never retyped.
> - The test files change only where they name a moved module.
> - The docs include two wire contracts; decision rows and code comments that cite them follow
>   the split.
> - The plan states that the moved text is checked by these criteria, and that the review judges
>   the seams and the names.
>
> Done when:
>
> - `oversize.py` reports no source file or doc over 1,000 in KubeCoder;
> - the suites are green, and the slice's diff of the test files holds only lines that name a
>   moved module;
> - the manual's `mkdocs --strict` build is green.

### 9. KC: Split every test file over 1,000 lines, and switch the line limit on

Not filed: KubeCoder waits. The text is the first day's. When it is taken up, it takes the shape
of cards 7 and 12.

> One slice, run with nothing else in flight in KubeCoder, after AIWF card 2 and KC card 8, and
> after P card 4 if Pilot runs KubeCoder. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 4 and § Part 5.
>
> - Split every test file in KubeCoder over 1,000 lines (36 on 2026-12-06, 86,395 lines;
>   `oversize.py` beside the plan lists them) to mirror the code as card 8 left it, each file
>   coming out near two thirds of the limit.
> - No source file changes. Text is moved with a tool, never retyped.
> - Each component's collected tests are the same set before and after, compared by name with
>   the file left out.
> - The plan states that the moved text is checked by these criteria, and that the review judges
>   the seams and the names.
> - In the last phase, add the `[refactor]` table to KubeCoder's `.aiworkflowrc`.
>
> Done when:
>
> - `oversize.py` reports nothing over 1,000 in KubeCoder;
> - the collected tests match and the suites are green;
> - no file is over the limit at the run's end.

### 10. KC: a qlty toolchain in the catalog

> The dev workflow plugin is to run qlty (https://qlty.sh) for two code smells, a function too
> complex and identical code, in every project that switches them on. `kc catalog` has no
> toolchain that carries it. Add one: the `qlty` binary pinned to a version (0.680.0 was the one
> read on PilotApp on 2026-12-13), telemetry off (`QLTY_TELEMETRY=off`), mounting `/work` as the
> other toolchains do. `qlty smells` needs no linter runtime and downloads nothing. The installer
> takes `QLTY_VERSION` and `QLTY_INSTALL_BIN_PATH`, and needs `xz` and `curl`
> (`AIWorkflow/docs/research/qlty-plan-2026-10-02.md` § 2). The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Qlty.
>
> Done when: `kc catalog` lists the toolchain, and in an environment that selects it
> `cexec qlty qlty smells --all --json` runs on a repository that has a `.qlty/qlty.toml`.

### 11. AIWF: dev: qlty's two smells as kinds of finding inside the refactor check

> After card 1 and KC card 10. Card 1's check returns findings of one kind, a file over the
> line limit. Add qlty's two, on source only: a function at or over the `function_complexity`
> bar (35 by default), and `identical_code`. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Qlty.
>
> - **`qlty = true` in the `[refactor]` table switches them on.** The defaults are the plugin's,
>   the rule set of `qlty.toml` beside the plan's scripts, and a project overrides one in the
>   table (`function_complexity = 40`).
> - **The plugin manages qlty, and a project keeps no `.qlty/`.** The check writes
>   `.qlty/qlty.toml` before each run and keeps `.qlty/` out of git through
>   `.git/info/exclude`. Its excludes come from `.aiworkflowrc`: the `generated` file class and
>   the migrations' paths. It calls qlty through `cexec`.
> - **No caller changes.** A run fixes these findings and planning refuses on them, as for a
>   file over the limit. The bars are absolute, and nothing compares a run with its base.
> - **Each kind carries its brief,** and the run step's phase for a Target lists its findings by
>   kind. A function over the bar: behaviour does not change, the function is cut along the jobs
>   it does, and no test changes but one that names a private helper. Identical code: one copy
>   stays, and every caller uses it.
> - **A function left whole is asked about once,** as a file left whole is. Qlty has no
>   exception for one function, so the allowance is the check's own filter over qlty's findings,
>   keyed by file and function name.
> - **Preflight fails** where the table asks for qlty and the environment has no qlty toolchain,
>   its fix naming the entry to add, and where qlty cannot run.
>
> Done when:
>
> - the two kinds are built, with suites that fake qlty;
> - `run-loop.md`, `project-contract.md` and `preflight.md` describe them;
> - the version is bumped, the changelog written, and the version released.

### 12. P: Switch the refactor check on in PilotApp

> A plain work item in PilotApp, not a slice, under the operator's ruling of 2026-12-13 that
> card 7 quotes. After AIWF cards 2 and 11, and P cards 4, 5, 6 and 7. The plan is
> `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 5.
>
> - Add the `[refactor]` table of § Part 5 to PilotApp's `.aiworkflowrc`: the limit, the paths,
>   `spec_paths` naming the three split pages' folders and their index files, and `qlty = true`.
> - Split or fix whatever the check finds before the table is committed.
>
> Done when: `preflight --for plan` passes its `refactor` check in PilotApp with the table on
> `main`.

## What to read after

- **What the source slice cost,** as a look back that gates nothing: its run's spend, and what
  its review did with a diff it could not read whole. The plugin's debriefs carry no spend
  since AIWF-242 (Pilot, 2026-12-13), so the spend is read from Pilot's cost dashboard.
- **What the test files' work item took,** and whether its cutting script is worth moving into
  the plugin.
- **How often qlty's kinds fire,** and what a run's fix of a function costs.
- **How often planning refuses,** what an ad hoc refactoring run costs, who grew the files it
  split, and how long planning waited on its close-out.
- **Writers' peak context per project,** before and after its refactor: the weekly median, as
  in the epic16 read (`sweep.py`, `weekly.py`). This is the check on the bet.
- **How often the step fires,** how many files it splits, and what it costs.
- **What the review finds in split phases.**
- **Whether a file left whole was asked about twice.**
- **Whether the data model keeps the guide's new form.**

## Method and data

Scripts and data are in `docs/research/archive/scripts/file-size-plan-2026-12-12/`.

- **The counts.** `oversize.py <repo> 1000 --list` gives the inventory, with migrations and
  generated files left out. `hist.py <repo>` gives the histogram. They were run on PilotApp at
  `7f404468` and KubeCoder at `c5a9a204`, and their output is `oversize-*.txt` and `hist-*.txt`.
- **Crossings.** `crossed.py <repo> 1000 2026-11-01` counts the files over the limit now that
  were at or under it, or not there, at the last commit before 1 November. PilotApp's slices
  since then are the 45 folders under PilotAppSpecs `slices/completed/` that gained their
  close-out in that time.
- **Growth.** Sizes at the last commit before 1 November.
- **The spec repos.** PilotAppSpecs outside `slices/` was read file by file on 2026-12-12: first
  lines, commits since 1 November, and what cites each file. KubeCoderSpecs was listed. The
  decision rows were counted by the doc each points at.
- **`database.md`'s parts** were sized by their `##` headings, and part 6's numbered rulings were
  counted. The skill was read as it stands at KubeCoderConfig 0.19.0. The guide page was read at
  DevGuidesPrivate's `main` for the first draft; the review checked FORM-1, FORM-2 and NEW-2
  against the skill alone.
- **Pilot's side** was read from `PilotProjects/rules/` and PilotApp `docs/round-trip.md` on
  2026-12-12, not from the server's code.
- **The qlty read.** The operator's, on PilotApp on 2026-12-13 with qlty 0.680.0. Its config
  is kept as `qlty.toml`; its output was not kept.
- **Pilot's figures.** From a conversation with Pilot about its project for this plan, on
  2026-12-13 (the project's `chat.md` holds it). Its history is about 20 to 27 PilotApp feature
  slices: a planning's median is 1.0 h active and, over four, about $13; a run's is 7.6 h active
  and, over four, about $106; from the go to the close-out the median is 18 h. The figures for
  the refactor batches are its extrapolation from those, since each batch is larger than any
  slice in the history.
- **Dropped on review.** Two figures of the first draft had no source in the read they cited and
  are out: a 279k median peak for the first week of December, and one writer's six reads of
  PilotApp's session-start service.
- **The research cited.**
  - `epic16-first-slices-read-2026-12-12.md` § Sessions running out of context
  - `session-size-read-2026-10-27.md`
  - `risk-review-2026-08-27.md` § 5
  - `doc-phase-read-2026-09-04.md` § 6
  - `unhobbling-read-2026-12-11.md` (H4 and R3)
  - `qlty-plan-2026-10-02.md`
