# Files under 900 lines: a one-time refactor, and the checks that keep them there

Plan, 2026-12-12, for PilotApp and KubeCoder. Nothing is built yet. The plan is written to be
reviewed on its own: it carries the decisions taken, the alternatives rejected, the evidence,
and the cards to file.

## The plan

Five parts, in this order:

1. **The plugin keeps a project's files under its limit,** wherever a project's `.aiworkflowrc`
   has a `[refactor]` table. The table names the files in the code repo and in the spec repo.
   Without it, nothing changes. Three pieces:
   - **A run splits what it grew,** the preferred place. Once the plan's last phase has merged,
     the run loop appends a phase that splits any file over the limit, and the slice review reads
     it with the rest.
   - **Planning refuses** while any of those files is over the limit, as the catch-all for what
     grows outside slice work. The refusal lists them and names the skill that fixes them.
   - **`/dev:refactor` is an ad hoc refactoring run.** It writes a slice whose plan is the
     splits and runs it through the run loop, so it is gated, merged, reviewed once and closed
     out like any slice.
2. **Pilot does the workflow's chores.** This is one general rule, not a rule about refactoring.
   When a stage ends asking for a chore, Pilot runs the named command as an ad hoc work item, and
   starts the stage again once it is done. The refusal is the first chore.
3. **The data-modelling guide and skill are fixed.** They write a whole model down as one
   document, which is how PilotApp's data model reached 12,218 lines. The fix writes a large
   model down per subject area, and keeps its decisions to the current model.
4. **Each project runs a one-time refactor** as an ordinary slice that splits every file over 900
   lines. PilotApp's slice also splits three pages of its design record where they are, in
   PilotAppSpecs: the data model (in the fixed guide's form), the scope and feature list, and the
   UI conventions.
5. **Each refactor slice switches the checks on** in its last phase. The run step reads the
   table when it runs, so the run that adds the table checks itself.

What it costs:

- **The plugin's checks** take one or two sittings: the table, the refusal in preflight, the run
  step in the driver, the `/dev:refactor` skill, suites, and the contract docs.
- **Teaching Pilot** is a small PilotApp change: one general rule.
- **The guide fix** is a page of the guide and the skill's digest of it, plus their version
  bumps.
- **Each refactor is one large slice.** PilotApp has 106 files over the limit, plus 17,693 lines
  of design record to split; KubeCoder has 58 files.
- **Once switched on,** the run step costs a writer phase when it fires (about $10–15 on
  PilotApp), plus what the review spends reading it. An ad hoc refactoring run costs a small
  slice's run.

The work is six cards, whose text is in § Cards.

### Decided

The operator ruled these on 2026-12-12:

- **The limit** is 900 lines, for source, tests and Markdown alike. The one-time refactor covers
  "all 900+ line size files including the ones in the three categories".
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
- **This is one check.** A full qlty implementation comes later (§ Qlty).

### Open: headroom in the split brief

**I recommend the split brief aims for about two thirds of the limit, not just under it.** A
13,000-line test file cut into fifteen files of about 880 lines would cross again on its first
edit, and each crossing costs a split phase. 54 PilotApp files already sit between 700 and 900
lines. Since 1 November, 64 files crossed 900 lines across about 47 PilotApp slices, more than
one per slice. The alternative is the plain rule, no file over the limit, which leaves the
headroom to the writer.

Record: none.

## Why: what the research shows

**Writers' contexts doubled, and reading large files is most of the growth.**

- The median code-writer's peak context went from 99k in early September to 189k in late
  October (`session-size-read-2026-10-27.md`). It ran at 180k–220k through November, and 279k in
  the first week of December on a small sample (`epic16-first-slices-read-2026-12-12.md`).
- Phase size explains part of it, not all. At matched size (6–15 files edited) the peak still
  rose from 131k to 197k. The dispatch prompt added 11k and Opus 5.5's own output 22k; "the rest
  is the bigger phases". What inflated the largest sessions "was still orientation reading (whole
  700-line files, a large file in three chunks)" (`session-size-read-2026-10-27.md`).
- In the eight sessions Claude Code compacted in December, about 60 % of each writer's growth
  was tool output, most of it reads of large files. One writer, 079 P2, read PilotApp's
  session-start service six times, about 85k characters (`epic16-first-slices-read-2026-12-12.md`
  § Sessions running out of context).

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
of the whole model, in the guide's six parts:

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

Only the doc phases and the close-out fixes run inside a loop. The rest are chat and Pilot
sessions between runs, and the plan stage wrote at most two of the 168. A check that runs only
inside a run sees this growth late, after the next run's writers have read the grown pages. That
is why planning refuses, as the catch-all for what grows outside slice work (§ Part 1).

**Compaction did little harm, so this plan is about reading, not about the cut.** The December
compactions came from Claude Code's 400k auto-compact default. The eight sessions it cut showed
no real harm, and the default has been switched off (the epic16 read, same section).

**What isn't known.** No read measures a refactor. The session-size read ties a writer's peak
context to the phase's diff size and how many files it edits, not to file size. That smaller
files make smaller writer contexts is a bet; § What to read after says how to check it.

## The limit

The limit is 900 physical lines. 900 lines of Python is roughly 9k tokens, so a writer can read a
whole file for a few percent of its usual context.

Files over a given line count, migrations and generated files included:

| Over | 500 | 700 | 900 | 1,000 | 1,500 | 3,000 |
|---|---|---|---|---|---|---|
| PilotApp | 242 | 161 | 106 | 97 | 55 | 20 |
| KubeCoder | 144 | 92 | 59 | 54 | 27 | 9 |

- **900 against 1,000** adds 9 files in PilotApp and 5 in KubeCoder.
- **Every file over 3,000 lines in both repos is a test.**
- **Source tails off near 2,800 lines in both.**

With migrations and generated code left out, 106 PilotApp files and 58 KubeCoder files are over
the limit. The full histograms in 50-line buckets are `hist-PilotApp.txt` and
`hist-KubeCoder.txt`, and the full lists are `oversize-PilotApp.txt` and `oversize-KubeCoder.txt`
(§ Method and data).

## Part 1: the checks in the plugin

### The table

```toml
[refactor]
max_lines = 900
paths = ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.go", "**/*.md"]
exclude = ["backend/alembic/**"]
spec_paths = ["design/database/**/*.md", "design/features/**/*.md", "design/ui-conventions/**/*.md"]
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

### A run splits what it grew

- **When.** Once per run: after the plan's last phase has merged, before the loop-tail sweep.
- **What it counts.** What the table names, in each repo the slice touched (`state.json`'s
  `bases`) whose own `.aiworkflowrc` has the table, and in the spec repo through `spec_paths`.
- **It reads the table when it runs,** not when the run starts. A slice whose last phase adds the
  table is checked by its own run.
- **Every file, not only the slice's.** The doc phase, the review's fix phases and the wrap-up
  all write after the check, so a check of the slice's own diff would never see the files they
  grew. Once a project's refactor has landed, every file over the limit is a recent crossing, so
  the phase stays small.
- **What it appends.** For each repo with files over the limit, one phase at the end of the
  plan's phases: `### P<n> — Split the files over 900 lines in <Target>`. It carries a `Target:`
  line, the files with their line counts, and the brief. Like a review's fix phase, it is
  committed in the spec repo and spends no generation.
- **The brief.**
  - Behaviour does not change.
  - Split along the code's own seams, such as a class, a feature or a route group, and split the
    tests to mirror the code.
  - No `_part2` files, and no file left over the limit.
  - Every import, reference and link follows the move.
  - Nothing else changes.
- **How it runs.** Like any phase: the code-writer, the gate, the merge, the stamp. The gate's
  suites show behaviour is unchanged. The loop-tail sweep then covers it, and the slice review
  reads it with the rest.
- **A file that should stay whole**, such as a table that is one unit: the writer splits what it
  can and says why it left the file whole.
  - In a run's step, that becomes a close-out entry proposing an `exclude` for the file.
  - In an ad hoc refactoring run, the run ends on a question to the operator: add the
    `exclude`, or split the file.
  - Until the operator rules, planning keeps refusing, which keeps the decision in front of
    them.
- **Gap:** a review fix phase, the doc phase or the wrap-up can push a file over the limit after
  the check. The next planning refuses on it, or the next run's step splits it.

### Why it runs before the review

- **A split is a judgment the suites cannot make.** A suite passes on `test_x_part2.py` just as
  it does on a split along the code's seams. The reviewer is what judges it.
- **The ruling is one review, of the finished slice** (2026-12-11, `CLAUDE.md` § Settled
  rulings). A split after it would go unreviewed, or need a second review.
- **A split's usual failure is a known late find of the reviewer's**: "the thing a phase
  deleted or changed is still referred to somewhere outside its diff"
  (`risk-review-2026-08-27.md` § 5).
- **The review's fix phases then edit files where they will stay.**
- **Price:** the review also reads the moved code. Once the refactor has landed, that is a few
  hundred lines a slice.

### Why the code-writer and not a new role

- **Our own measurement.** The two-stage doc phase cost about twice as much per phase and was
  reverted: "a fresh session working from a hand-over brief re-orients regardless"
  (`doc-phase-read-2026-09-04.md` § 5–6, and the ruling in `CLAUDE.md`).
- **Anthropic's measurement.** Their harness article put mandatory delegation to a specialist at
  +55 %, on a toy benchmark (`unhobbling-read-2026-12-11.md`, R3).
- **A split is code work the writer already does.**

### Planning refuses: the catch-all

- **Where.** In `preflight --for plan`, which the plan stage runs before any planning is spent.
  It counts the files the primary repo's table names, in the repo and in the spec repo.
- **What it says.** It writes the files over the limit, each with its line count, to a report
  in the slice folder. It exits with a refusal of its own kind, so neither the stage nor Pilot
  mistakes it for an error. The plan stage ends its turn on the chore line of § Part 2:
  `chore: /dev:refactor — <N> files over <limit> lines (<report path>)`.
- **Without Pilot,** the operator reads the same line and runs the chore themselves.
- **The run stage does not refuse.** A planned slice waiting in the queue runs as planned, and
  the run step splits whatever is over the limit by its end.

### The ad hoc refactoring run: `/dev:refactor`

A stage skill, started by a work item whose brief opens `/dev:refactor`, like `/dev:plan-slice`
and `/dev:run-slice`.

- **It counts** what the table names, as the refusal did.
- **It writes a slice:** a `slice.md` saying what is over the limit, a `plan.md` whose phases
  are the splits, and a `verification.json` with two criteria. No file is over the limit, and
  every suite is green.
- **The driver writes the phases.** There is one phase per repo, with the brief of § A run
  splits what it grew. A repo with many files gets several phases, grouped by directory so that
  each stays a writer's size.
- **There is no plan loop:** the count is the plan.
- **It runs the slice through the run loop** as `/dev:run-slice` does: gated, merged, reviewed
  once and closed out.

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
- **Checking only the files the slice changed.** That misses everything written after the check.
  See § What it does.
- **A dedicated refactoring role.** See § Why the code-writer and not a new role.
- **Handing the list to the plan-writer** to place the splits in the feature's plan. The
  refusal keeps refactoring out of feature slices, and the plan-writer plans against files that
  are already split.
- **A line in the project's doc plan** telling the doc phase to split a design page it grows.
  It covers only the doc phase, a fifth of the pages' writers; `spec_paths` covers them all.

### The change

- **`project_config.py`.** The `[refactor]` table of § The table, with a suite.
- **`preflight.py`.** It checks the table. Under `--for plan` it refuses, as § Planning
  refuses: the catch-all says. Under `--for run` it warns with the number of files over the
  limit, so a project switched on before its refactor shows it.
- **`run_loop.py`.** The count and the append, with suites in `test_run_loop.py`, plus the
  phase's kind in the state, the debrief and Pilot's progress step. The count is one function
  that preflight and the skill share.
- **The `plan-slice` skill.** It ends on the chore line.
- **The `/dev:refactor` skill,** and whatever of `run-slice`'s procedure it shares.
- **Docs.** `docs/run-loop.md` (the overview and § After the last phase),
  `docs/project-contract.md` (the table), `docs/preflight.md` (the refusal), and
  `docs/pilot.md` (the chore line as a way a stage ends, and `/dev:refactor` as a stage).
- **The labeller.** If it tells phase kinds apart by title, the new kind needs a label and a
  labeller version bump. Check this when building.
- **The plugin's version and changelog.**

### Qlty

`qlty-plan-2026-10-02.md` puts qlty in two places: a delta at lint time ("the run loop itself
changes nowhere") and a scheduled sweep skill. This step is a third place, inside the run. The
table is called `[refactor]` rather than after the line count, so qlty's file-level smells can
feed the same phase when qlty comes; that is a decision for then.

## Part 2: Pilot does the workflow's chores

Pilot learns one general rule: when the workflow asks for a chore, Pilot does it. The operator
wants Pilot's part to stay light: "when AI workflow is asking for you to do a chore, please do
it".

- **The plugin's side.** `pilot.md` gains one way a stage ends: its turn's last line is
  `chore: <command> — <why, in a line>`. The stage has not failed and asks the operator
  nothing, but it cannot go on until the command has run.
- **Pilot's side.** Pilot runs the command as an ad hoc work item whose brief opens with it.
  Once that item is done, Pilot starts the stage that asked again, with its first brief. A chore
  that ends on a question or a halt is handled as any work item is.
- **Pilot learns nothing about refactoring.** The line names the command, so Pilot keeps no
  list of which chore fixes what. The refusal is the first chore, and a later check, such as a
  qlty smell, can ask for its own.
- **No loop.** A chore that cannot finish ends on a question to the operator, not on "done", so
  Pilot never runs the same chore twice for nothing (§ A run splits what it grew, on a file that
  should stay whole).

Pilot is PilotApp, so this is a PilotApp card (§ Cards).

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

Each project's refactor is one slice through triage, plan and run, so it is gated and reviewed.
The plan-writer phases it by area.

- **It runs after the plugin's checks and Pilot's change are released,** so its last phase can
  switch them on. PilotApp's also runs after the guide fix. Until its table is on, nothing
  refuses to plan it.
- **It runs with nothing else in flight in its project,** because it moves files every slice
  edits.
- **Backlog slices that cite an old path** are grounded again by the plan-preparer at plan time.

### PilotApp

**106 files over 900 lines in PilotApp:** 27 source, 76 test and 3 docs. The largest:

| Lines | Kind | File |
|---|---|---|
| 13,299 | test | `backend/tests/services/test_session_start_service.py` |
| 8,364 | test | `backend/tests/engine/test_record.py` |
| 7,390 | test | `backend/tests/services/test_relay_service.py` |
| 2,734 | source | `backend/app/services/session_start_service.py` |
| 2,550 | source | `backend/app/services/fake_controller.py` |
| 2,094 | source | `backend/app/services/brief_service.py` |
| 1,173 | doc | `docs/slice-test-plan.md` |
| 1,100 | doc | `docs/work.md` |

**Three pages split in place in PilotAppSpecs `design/`:**

| Part | File | Lines | Commits since 1 Nov |
|---|---|---|---|
| Data model | `database.md` | 12,218 | 99 |
| Scope and feature list | `features.md` | 4,522 | 106 |
| UI rulings | `ui-conventions.md` | 953 | 28 |

The interaction rulings, `feed-model.md`, are 693 lines and need nothing.

**How they are split.**

- **The data model** is split in the fixed guide's form (§ Part 3): a write-up per subject area,
  an overview, and decisions that state the current model. The dated history in today's part 6
  is not carried over. It stays in git, and in the proposals and slices that made each change.
- **The other two pages each become a folder of pages** under `design/`, split along their
  sections.
- **The old file stays as a short index** linking the new pages. Every citation of the old path
  then still lands: 67 of the 333 decision rows point at `design/` pages, and completed slices,
  plans and code comments cite these files.
- **Feature ids and section anchors stay as they are.**

**What follows the split:**

- **`design/tools/check_ledger.py`** parses `features.md`'s feature ids against
  `feature-ledger.md` and the implementation plan's §3. It reads the new feature pages.
- **The pages that point at them:** PilotApp's `CLAUDE.md`, `docs/change-discipline.md` and
  `docs/slice-doc-plan.md` (which names `features.md` and the ledger), PilotAppSpecs'
  `design/README.md` reading order, and the decision rows that cite a section.
- **`spec_paths` in PilotApp's table** watches the split pages from then on, whoever grows
  them (§ Part 5).

**Left as they are**, by the operator's choice of three parts: the other PilotAppSpecs files
over 900 lines.

- `design/mockup/README.md`, 3,664 lines
- `design/server-runtime.md`, 1,638 lines
- `design/the-brain.md`, 1,360 lines
- `design/implementation-plan.md`, 1,259 lines
- `design/data/notes-all.md`, 1,114 lines
- `design/engine-and-sync.md`, 1,006 lines
- `design/feature-ledger.md`, 961 lines

### KubeCoder

**58 files over 900 lines:** 16 source, 38 test and 4 docs. The generated
`worker/internal/contracts/contracts_gen.go` (1,045 lines) is left out. The largest:

| Lines | Kind | File |
|---|---|---|
| 7,530 | test | `bot/tests/test_dispatcher.py` |
| 6,246 | test | `controller/tests/test_podcomposer.py` |
| 5,530 | test | `vscode-desktop/test/extension.test.ts` |
| 2,862 | source | `controller/src/kubecoder_controller/podcomposer.py` |
| 2,287 | doc | `docs/api/controller-api.md` |
| 2,264 | source | `vscode-desktop/extension.ts` |
| 2,240 | source | `bot/src/kubecoder_bot/render.py` |
| 1,409 | doc | `manual/docs/reference/controller-yaml.md` |

The four docs are two wire contracts and two manual reference pages. Decision rows and code
comments cite them by path, and the manual's `mkdocs --strict` build catches a broken link. The
counts are from KubeCoder's last commit, 2026-12-06.

**Nothing in the design record needs work.**

- **KubeCoderSpecs holds little outside `slices/` and `archive/`:** its README, the decision
  index (each decision's rationale already lives in a KubeCoder doc), handovers, a flyer and
  scripts. None of its files is over 900 lines.
- **KubeCoder has no database** (`docs/conventions/no-database.md`).
- **Its wire contracts already moved in,** on 2026-09-01.

## Part 5: switching it on

The refactor slice's last phase adds the table to the project's `.aiworkflowrc`. The run step
runs after that phase and should find nothing; anything it does find is split in the same run.
From then on, planning refuses while a file is over the limit, and every run splits what it
grew.

PilotApp:

```toml
[refactor]
max_lines = 900
paths = ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.go", "**/*.md"]
exclude = ["backend/alembic/**"]
spec_paths = ["design/database/**/*.md", "design/features/**/*.md", "design/ui-conventions/**/*.md"]
```

KubeCoder has no spec-repo pages to watch:

```toml
[refactor]
max_lines = 900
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

Six cards, to be filed when the plan is approved, in this order:

- **Cards 1 and 3** can start at once.
- **Card 2** waits for card 1.
- **Card 4** waits for card 2.
- **Card 5** waits for cards 2, 3 and 4.
- **Card 6** waits for card 2, and for card 4 if Pilot runs KubeCoder.


### 1. AIWF: dev: a run splits the files it grew past a project's line limit, and planning refuses over it

> When a code repo's `.aiworkflowrc` has a `[refactor]` table, two checks hold the files it
> names to its limit. The table has `max_lines` and `paths`, with optional `exclude` and
> `spec_paths`, the last relative to the spec repo. The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 1.
>
> - **`preflight --for plan` refuses** while any named file is over the limit. It writes the
>   files and their line counts to a report in the slice folder and exits with a refusal of its
>   own kind. The plan-slice stage then ends its turn on the chore line `chore: /dev:refactor —
>   <N> files over <limit> lines (<report>)`, which `pilot.md` gains as a way a stage ends.
> - **The run loop splits what a run grew.** Once the plan's last phase has merged, and before
>   the loop-tail sweep, it counts the named files in each repo the slice touched and in the spec
>   repo, reading the table at that moment. For each repo with files over the limit it appends
>   one phase, `Split the files over <N> lines in <Target>`, listing them, with the plan's brief.
>   The phase is committed like a review's fix phase and spends no generation. It runs like any
>   phase, and the slice review reads it with the rest.
> - Files `[[file_classes]]` classes as generated are left out. `preflight --for run` warns
>   with the count. With no table, nothing changes.
>
> Done when:
>
> - both checks are built in `project_config.py`, `preflight.py` and `run_loop.py`, with
>   suites;
> - the plan-slice skill ends on the chore line;
> - `run-loop.md`, `project-contract.md`, `preflight.md` and `pilot.md` describe them;
> - the labeller has been checked for the new phase kind;
> - the version is bumped, the changelog written, and the version released.

### 2. AIWF: dev: /dev:refactor, an ad hoc run that splits the files over a project's line limit

> A stage skill, started by a work item whose brief opens `/dev:refactor`. It counts what the
> project's `[refactor]` table names, with card 1's count, and writes a slice:
>
> - a `slice.md`;
> - a `plan.md` whose phases are the splits: one per repo, or several for a repo with many
>   files, grouped by directory so each stays a writer's size, each with the split brief;
> - a `verification.json` with two criteria: no file over the limit, and every suite green.
>
> It runs the slice through the run loop as `/dev:run-slice` does: gated, merged, reviewed once
> and closed out. There is no plan loop. The settled ruling against a no-research plan variant
> says "if I need this again, I'll ask for it directly", and the operator asked for this one on
> 2026-12-12. The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 1, "The ad hoc refactoring run".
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

### 4. P: Pilot does the chores the workflow asks for

> A dev-plugin stage can now end its turn on `chore: <command> — <why, in a line>` (AIWorkflow
> `plugins/dev/docs/pilot.md`). The stage has not failed and asks the operator nothing, but it
> cannot go on until the command has run.
>
> - **Pilot runs the command** as an ad hoc work item whose brief opens with it.
> - **Once that item is done,** Pilot starts the stage that asked again, with its first brief.
> - **A chore that ends on a question or a halt** is handled as any work item is.
> - **Pilot learns nothing about any one chore.** The first is `/dev:refactor`, asked for by a
>   plan stage that refuses while files are over the project's line limit.
>
> The operator wants this light, one general rule: "when AI workflow is asking for you to do a
> chore, please do it". The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md`
> § Part 2.
>
> Done when: Pilot runs a chore on the line and starts the asking stage again after it, with
> tests.

### 5. P: Split every file over 900 lines, and the data model, feature list and UI conventions pages

> One slice, run with nothing else in flight in PilotApp, after AIWF cards 2 and 3 and P card 4.
> The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 4 and § Part 5.
>
> - Split every file in PilotApp over 900 lines (106 on 2026-12-12: 27 source, 76 test, 3 docs;
>   `oversize.py` beside the plan lists them), behaviour unchanged, along the code's own seams.
> - In PilotAppSpecs, rewrite `design/database.md` in the data-modelling guide's new form: a
>   write-up per subject area, an overview, and decisions that state the current model, each file
>   under 900 lines.
> - Split `design/features.md` and `design/ui-conventions.md` each into a folder of pages under
>   900 lines.
> - Leave each old file as an index, and keep feature ids and section anchors.
> - Make `design/tools/check_ledger.py` read the new feature pages.
> - Update what points at the split pages: PilotApp `CLAUDE.md`, `docs/change-discipline.md`,
>   `docs/slice-doc-plan.md`, `design/README.md`, and the decision rows that cite a section.
> - In the last phase, add the `[refactor]` table to PilotApp's `.aiworkflowrc`, with
>   `spec_paths` naming the three split pages' folders.
>
> Done when:
>
> - `oversize.py` reports nothing over 900 in PilotApp;
> - the three pages are split;
> - `check_ledger.py` is green;
> - the run step at the run's end appended no phase.

### 6. KC: Split every file over 900 lines

> One slice, run with nothing else in flight in KubeCoder, after AIWF card 2, and after P card 4
> if Pilot runs KubeCoder. The plan is `AIWorkflow/docs/research/file-size-plan-2026-12-12.md` § Part 4 and § Part 5.
>
> - Split every file in KubeCoder over 900 lines (58 on 2026-12-06: 16 source, 38 test, 4 docs;
>   the generated `contracts_gen.go` left out; `oversize.py` beside the plan lists them),
>   behaviour unchanged, along the code's own seams. The docs include two wire contracts;
>   decision rows and code comments that cite them follow the split.
> - In the last phase, add the `[refactor]` table to KubeCoder's `.aiworkflowrc`.
>
> Done when:
>
> - `oversize.py` reports nothing over 900 in KubeCoder;
> - the manual's `mkdocs --strict` build is green;
> - the run step at the run's end appended no phase.

## What to read after

- **Writers' peak context per project,** before and after its refactor: the weekly median, as
  in the epic16 read (`sweep.py`, `weekly.py`). This is the check on the bet.
- **How often the step fires,** how many files it splits, and what it costs.
- **What the review finds in split phases.**
- **How often planning refuses,** what an ad hoc refactoring run costs, and who grew the files
  it split.
- **Whether the data model keeps the guide's new form.**

## Method and data

Scripts and data are in `docs/research/archive/scripts/file-size-plan-2026-12-12/`.

- **The counts.** `oversize.py <repo> 900 --list` gives the inventory, with migrations and
  generated files left out. `hist.py <repo>` gives the histogram. They were run on PilotApp at
  `7f404468` and KubeCoder at `c5a9a204`, and their output is `oversize-*.txt` and `hist-*.txt`.
- **Growth.** Sizes at the last commit before 1 November.
- **The spec repos.** PilotAppSpecs outside `slices/` was read file by file on 2026-12-12: first
  lines, commits since 1 November, and what cites each file. KubeCoderSpecs was listed. The
  decision rows were counted by the doc each points at.
- **`database.md`'s parts** were sized by their `##` headings, and part 6's numbered rulings were
  counted. The guide page and the skill were read as they stand: the skill at KubeCoderConfig
  0.19.0, and the guide at DevGuidesPrivate's `main`.
- **The research cited.**
  - `epic16-first-slices-read-2026-12-12.md` § Sessions running out of context
  - `session-size-read-2026-10-27.md`
  - `risk-review-2026-08-27.md` § 5
  - `doc-phase-read-2026-09-04.md` § 5–6
  - `unhobbling-read-2026-12-11.md` (H4 and R3)
  - `qlty-plan-2026-10-02.md`
