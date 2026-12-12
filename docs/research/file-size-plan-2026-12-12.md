# Files under 900 lines: a one-time refactor, and a step that keeps them there

Plan, 2026-12-12, for PilotApp and KubeCoder. Nothing is built yet.

## The plan

Three parts, in this order:

1. **The plugin gets a refactor step.** When a project's `.aiworkflowrc` has a `[refactor]`
   table, the run loop counts the lines of the configured files once the plan's last phase has
   merged. For each repo that holds a file over the limit, it appends one phase that splits those
   files. The code-writer runs that phase, which is gated and merged like any other, and the one
   slice review reads it with the rest of the slice. Without the table, nothing changes.
2. **Each project runs a one-time refactor** as an ordinary slice that splits every file over 900
   lines. In PilotApp the same slice also moves three parts of the design record from
   PilotAppSpecs into PilotApp's `docs/`, split the same way: the data model, the scope and
   feature list, and the binding UI and interaction rulings.
3. **Each project switches the table on** once its refactor has landed. Switched on earlier, the
   next slice would get a phase splitting about a hundred files.

What it costs:

- **The plugin change** takes one sitting: a driver change with tests, the config schema,
  preflight, and two contract docs.
- **Each refactor is one large slice.** PilotApp has 106 files over the limit, plus 18,386
  lines of design record to move; KubeCoder has 58 files.
- **Once switched on,** the step costs a writer phase when it fires (about $10–15 on PilotApp),
  plus what the review spends reading it.

The operator decided the frame on 2026-12-12:

- the limit is 900 lines;
- the step runs after the writers and before the review;
- `.aiworkflowrc` switches it on;
- it is for PilotApp and KubeCoder;
- PilotApp's data model, scope and feature list, and UI and interaction rulings move into the
  app repo.

This is one check. A full qlty implementation comes later (§ Qlty).

### What is yours to rule

1. **PilotApp's rule on where the design record lives changes for the moved pages: I recommend
   the location changes and the proposal rule still binds.** PilotApp's `CLAUDE.md` says
   "Version 1 is built from the design record in `../PilotAppSpecs/design/`" and "A change to the
   plan starts as a proposal, for as long as version 1 is built." I'd change the first to name
   PilotApp's `docs/` for the data model, the feature list and the UI and interaction rulings. A
   change to any of them would still start as a proposal in the spec repo, and only where the
   page lives would change. The alternative is to drop the proposal rule for these pages too, so
   that a slice edits them as it edits any doc. That is a bigger change to how version 1 is
   governed, and nothing here needs it.

   Record: PilotApp `CLAUDE.md`, "Version 1 is built from the design record in
   `../PilotAppSpecs/design/` (start at its README)". The recommendation overrules its location
   for the three moved parts. The alternative also overrules "A change to the plan starts as a
   proposal, for as long as version 1 is built".

2. **What may leave the private repo: I recommend the refactor slice checks every moved page and
   replaces anything taken from real work with invented examples.** PilotApp is public, and its
   `CLAUDE.md` says "no excerpt of a real project, chat or decision document goes into a commit
   here". Nobody has checked the four pages for such excerpts. A page that cannot be cleaned
   stays in the spec repo, and the slice says so in its close-out. Both KubeCoder repos are
   private, so this does not arise there.

   Record: none; the recommendation applies PilotApp's rule as written.

3. **Markdown stays under the limit after the refactor too: I recommend the switched-on tables
   include `**/*.md`.** You put the docs in scope for the one-time refactor. Left out of the
   standing check, the data-model pages would regrow, and the doc phase writes to them on nearly
   every slice. The cost is the occasional doc split in a code-writer's phase.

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

**Compaction did little harm, so this plan is about reading, not about the cut.** The December
compactions came from Claude Code's 400k auto-compact default, and the eight sessions it cut
showed no real harm. The default has been switched off (the epic16 read, same section).

**What isn't known.** No read measures a refactor. The session-size read ties a writer's peak
context to the phase's diff size and how many files it edits, not to file size. That smaller
files make smaller writer contexts is a bet; § What to read after says how to check it.

## The limit

The limit is 900 physical lines for every kind of file in scope: source, tests and Markdown. 900
lines of Python is roughly 9k tokens, so a writer can read a whole file for a few percent of its
usual context.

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
`hist-KubeCoder.txt` (§ Method and data).

## Part 1: the refactor step

### What it does

- **When.** Once per run: after the plan's last phase has merged, before the loop-tail sweep.
- **What it counts.** The physical lines of every tracked file that matches the table's `paths`
  and not its `exclude`, in each repo the slice touched (`state.json`'s `bases`) whose own
  `.aiworkflowrc` has the table. Files that `[[file_classes]]` classes as `generated` are left out
  too.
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
  can and writes a close-out entry proposing an `exclude` for that file. Until the operator adds
  it, every slice's check appends the file again, which keeps the decision in front of the
  operator.

### Why it runs before the review

- **A split is a judgment the suites cannot make.** A suite passes on `test_x_part2.py` just as
  it does on a split along the code's seams. The reviewer is what judges it.
- **The ruling is one review, of the finished slice** (2026-12-11). A split after it would go
  unreviewed, or need a second review.
- **A split's usual failure is a known late find of the reviewer's**: "the thing a phase
  deleted or changed is still referred to somewhere outside its diff"
  (`risk-review-2026-08-27.md` § 5).
- **The review's fix phases then edit files where they will stay.**
- **Price:** the review also reads the moved code. Once the refactor has landed, that is a few
  hundred lines a slice.
- **Gap:** a fix phase, the doc phase or the wrap-up can push a file over the limit after the
  check. The next slice's check catches it.

### Why the code-writer and not a new role

- **Our own measurement.** The two-stage doc phase cost about twice as much per phase and was
  reverted: "a fresh session working from a hand-over brief re-orients regardless"
  (`doc-phase-read-2026-09-04.md` § 5–6, and the ruling in `CLAUDE.md`).
- **Anthropic's measurement.** Their harness article put mandatory delegation to a specialist at
  +55 %, on a toy benchmark (`unhobbling-read-2026-12-11.md`, R3).
- **A split is code work the writer already does.**

### Not chosen: the limit as a phase gate

A red gate, as with the migrations check, would make every phase that grows a file refactor in
the middle of its feature. It would also move files that later phases' plan text cites.

### The change

- **`project_config.py`.** The `[refactor]` table:
  - `max_lines`, a positive whole number;
  - `paths` and `exclude`, git glob pathspecs relative to the repo root, as `migrations.paths`
    are;
  - `max_lines` and `paths` are required, `exclude` is optional.
- **`preflight.py`.** It checks the table, and with the table on it warns with the number of
  files over the limit. A project switched on before its refactor shows it.
- **`run_loop.py`.** The count and the append, with suites in `test_run_loop.py`, plus the
  phase's kind in the state, the debrief and Pilot's progress step.
- **Docs.** `docs/run-loop.md` (the overview and § After the last phase),
  `docs/project-contract.md` (the table) and `docs/preflight.md`.
- **The labeller.** If it tells phase kinds apart by title, the new kind needs a label and a
  labeller version bump. Check this when building.
- **The plugin's version and changelog.**

### Qlty

`qlty-plan-2026-10-02.md` puts qlty in two places: a delta at lint time ("the run loop itself
changes nowhere") and a scheduled sweep skill. This step is a third place, inside the run. The
table is called `[refactor]` rather than after the line count, so qlty's file-level smells can
feed the same phase when qlty comes; that is a decision for then.

## Part 2: the one-time refactor

Each project's refactor is one slice through triage, plan and run, so it is gated and reviewed.
The plan-writer phases it by area.

It moves files that every slice edits, so it runs with nothing else in flight in its project.
Backlog slices whose `slice.md` cites an old path are grounded again by the plan-preparer at
plan time.

### PilotApp

**106 files over 900 lines:** 27 source, 76 test and 3 docs. The largest:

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

**The design record that moves,** from PilotAppSpecs `design/` into PilotApp `docs/`, each
split under the limit:

| Part | File | Lines | Commits since 1 Nov |
|---|---|---|---|
| Data model | `database.md` | 12,218 | 99 |
| Scope and feature list | `features.md` | 4,522 | 106 |
| UI rulings | `ui-conventions.md` | 953 | 28 |
| Interaction rulings | `feed-model.md` | 693 | 12 |

The new layout under `docs/` is the plan-writer's call, for example `docs/data-model/`,
`docs/features/` and `docs/ui/`.

**What follows the move:**

- **The pages that point at them:** PilotApp's `CLAUDE.md`, `docs/change-discipline.md` and
  `docs/slice-doc-plan.md` (which names `features.md` and the ledger as surfaces), PilotAppSpecs'
  `design/README.md` reading order, and the decision rows that point at sections.
- **`design/tools/check_ledger.py`.** It parses `features.md`'s feature ids against
  `feature-ledger.md` and the implementation plan's §3. The ledger and the plan stay in the spec
  repo, so the checker reads the feature pages across the two repos.
- **Feature ids and section anchors.** Slices, code and decisions cite them, so they are kept
  stable. Each old file leaves a one-line stub in the spec repo naming where it went, for the
  completed slices that cite it.
- **The public-repo check** in ask 2.

The mockup and the other design documents stay where they are; they are outside this plan.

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

**Nothing moves.**

- **KubeCoderSpecs holds little outside `slices/` and `archive/`:** its README, the decision
  index (each decision's rationale already lives in a KubeCoder doc), handovers, a flyer and
  scripts.
- **KubeCoder has no database** (`docs/conventions/no-database.md`).
- **Its wire contracts already moved in,** on 2026-09-01.

The four docs are two wire contracts and two manual reference pages. Decision rows and code
comments cite them by path, and the manual's `mkdocs --strict` build catches a broken link. The
counts are from KubeCoder's last commit, 2026-12-06.

## Part 3: switching it on

Each project adds its table once its refactor slice has landed. On the day, preflight's count
should read 0.

PilotApp:

```toml
[refactor]
max_lines = 900
paths = ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.go", "**/*.md"]
exclude = ["backend/alembic/**"]
```

KubeCoder:

```toml
[refactor]
max_lines = 900
paths = ["**/*.py", "**/*.ts", "**/*.go", "**/*.md"]
exclude = ["**/*_gen.go", "**/contracts/contracts.d.ts"]
```

## What to read after

- **Writers' peak context per project,** before and after its refactor: the weekly median, as
  in the epic16 read (`sweep.py`, `weekly.py`). This is the check on the bet.
- **How often the step fires,** how many files it splits, and what it costs.
- **What the review finds in split phases.**
- **Whether the moved pages regrow.** With Markdown in `paths`, the step splits them when they
  do.

## Method and data

Scripts and data are in `docs/research/archive/scripts/file-size-plan-2026-12-12/`.

- **The counts.** `oversize.py <repo> 900 --list` gives the inventory, with migrations and
  generated files left out. `hist.py <repo>` gives the histogram. They were run on PilotApp at
  `7f404468` and KubeCoder at `c5a9a204`, and their output is `oversize-*.txt` and `hist-*.txt`.
- **Growth.** Sizes at the last commit before 1 November.
- **The spec repos.** PilotAppSpecs outside `slices/` was read file by file on 2026-12-12:
  first lines, commits since 1 November, and what cites each file. KubeCoderSpecs was listed.
- **The research cited.**
  - `epic16-first-slices-read-2026-12-12.md` § Sessions running out of context
  - `session-size-read-2026-10-27.md`
  - `risk-review-2026-08-27.md` § 5
  - `doc-phase-read-2026-09-04.md` § 5–6
  - `unhobbling-read-2026-12-11.md` (H4 and R3)
  - `qlty-plan-2026-10-02.md`
