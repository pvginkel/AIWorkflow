# What the source slice cost: a look back at PilotApp slice 084

Research read, 2026-12-18. This is the first of the plan's later reads
(`file-size-plan-2026-12-12.md` § What to read after): "What the source slice cost, as a look
back that gates nothing: its run's spend, and what its review did with a diff it could not read
whole." The slice is PilotApp's 084, `split_source_files_docs_and_qlty_findings`, the plan's
card 6. It split 26 source files and 2 docs over 1,000 lines in fifteen phases, then brought
qlty's findings under the bars in five more. Plugin 0.10.157 ran it in Pilot's project
`files-under-1000-lines`, planned under task t8 and run under t9.

## The finding

**The slice cost $152 and about 13 hours from the planning's start to its close-out.** The
plan's extrapolation was $250–500 and one and a half to three days.

- **The run was $133.00 and the planning $18.94.** That is 1.25 times Pilot's median PilotApp
  run, for a slice of 21 phases.
- **The split phases were cheap.** They cost $3.2 to $8.9 each, $4.5 at the median.

**The review read 2.7 % of its 88,033-line diff.** It still signed off in 13 minutes for $8.46,
about a ninth of its two-hour timeout, with one minor finding.

- **It read the three smallest qlty phases** (P16–P18) itself.
- **It gave the two largest** (P19 and P20) to two sub-agents, one of which found the finding.
- **It checked the fifteen split phases** by script and by the slice's criteria. Nobody opened
  their 81,569 lines.

This is the division of labour the plan designed. The one weak point is the review's account.
It says "I reviewed all twenty-one phases … nothing was retyped". The criterion behind "nothing
was retyped" was checked by sampling, after the review signed off.

## The spend

All figures are Pilot's cost dashboard's, in API-equivalent dollars, read on 2026-12-18. The
dashboard's clock is Europe/Amsterdam; times here are UTC.

### By stage

| Stage | Cost | Calls | Tokens | When (UTC) |
|---|---|---|---|---|
| Planning (t8), three sessions | $18.94 | 283 | 38.4M | 12-17 15:21–16:15 (54 min) |
| Run (t9), three sessions | $133.00 | 1,938 | 326.7M | 12-17 16:20 – 12-18 05:53 |
| **The slice** | **$152.00** | 2,221 | 365.2M | |

The run's three sessions:

- **The first run session, $11.28.** It ended when P3 asked a question about the moved-text
  criterion, at 17:23; the answer came within two minutes.
- **The main run session, $120.50.** It ran from P3 to the close-out, which was rendered at
  04:21, and then waited 32 minutes on a PilotApp `Build-Main` run.
- **The fixes pass, $1.21.** Most of its 55 minutes was a wait on another `Build-Main` run.

By model, the run was Opus 5.5 at $131.75, and Sonnet 5.5 at $1.26 for the test agent.

### The run by role

| Role | Cost | Share | Active |
|---|---|---|---|
| code-writer, 21 phases | $107.42 | 81 % | about 5.3 h of calls |
| code-reviewer, the slice review | $8.46 | 6.4 % | 13 min |
| doc-writer | $7.14 | 5.4 % | 12 min |
| wrap-up | $4.03 | 3.0 % | 21 min |
| the stage session's own calls | $3.54 | 2.7 % | |
| test-agent | $1.26 | 0.9 % | 37 min |
| completion consult | $1.18 | 0.9 % | 2.5 min |

### The run by phase

Every phase is code-writer work, one dispatch each but P3's two, either side of its question.

| Phase | Cost | Calls | Phase | Cost | Calls |
|---|---|---|---|---|---|
| P1 docs | $3.23 | 46 | P11 MCP server | $4.73 | 69 |
| P2 service container | $3.66 | 52 | P12 | $4.33 | 62 |
| P3 session start and relay | $8.94 | 116 | P13 | $5.51 | 84 |
| P4 controller client | $5.15 | 71 | P14 | $7.01 | 80 |
| P5 brief and store tools | $4.55 | 56 | P15 | $3.88 | 56 |
| P6 the record's writes | $4.15 | 60 | P16 qlty, app Python | $4.53 | 65 |
| P7 | $3.24 | 53 | P17 qlty, template Python | $4.33 | 71 |
| P7a | $4.54 | 72 | P18 qlty, chat and timeline | $4.83 | 69 |
| P8 | $3.96 | 57 | P19 qlty, rest of the app | $7.63 | 87 |
| P9 | $5.31 | 65 | P20 qlty, template frontend | $7.18 | 88 |
| P10 scenario package | $6.73 | 93 | | | |

The sixteen split phases total $78.93, and the five qlty phases $28.49. There was no run-step
split phase: the plan was written with every phase in it.

### Against the plan and the peers

| Figure | Expected or peers | This slice |
|---|---|---|
| The slice's cost | $250–500 (the plan's Pilot extrapolation, 2026-12-13) | $152 |
| From the go to the close-out | one and a half to three days | about 13 h, 15:21 to 04:21 |
| Planning | about $13, the median of PilotApp's history | $18.94 |
| Run | about $106, the median of PilotApp's history | $133.00 |
| Run stage, all projects | median $27.95 over 656 stages | 4.8 times |
| Slice, all projects | median $73.54 over 343 slices | 2.1 times |
| Mean cost per phase | median $6.17 over all stages | $5.12 |
| Code-reviewer dispatch | median $1.77 over 2,661 | $8.46, 4.8 times |

The "go" is the planning's start, since no go was asked for any slice in this project. The
planning cost a little over PilotApp's median and under this project's, $20.70. The run cost a
quarter more than a feature slice's run, for a slice whose phase count is the largest of 344
stages on the dashboard.

**Why the extrapolation was high (inferred).** It scaled the history by the batch's size. Most of
these phases are not feature work: each split phase moved text with a tool and checked counts.
The reviewer's debrief puts it this way: "each split names its tool, its counts and its checks".

**Where the clock went.** Between the run's start at 16:20 and the review at 01:45:

- the 21 writer phases made about 5.3 hours of calls;
- the 21 phase gates took 3.9 hours, P1's 21 minutes and the others about 10 minutes each.

After the wrap-up there were two further waits:

- **49 minutes of red doc gates.** The doc gate ran red twice with the wrap-up's commits, 25 and
  23 minutes, before they were left out of the landing.
- **About an hour and a half of builds and the fixes pass.** The main session waited 32 minutes
  on a build after the close-out. The fixes pass then landed the left-out commits and waited on
  a build of its own.

**One data point for a later read.** The plan prices a firing of the run's split step at "a
writer phase (about $10–15 on PilotApp)". The split phases here cost $3.2–8.9 and each split
several files. They are not like for like: a firing splits a file a feature phase grew, inside
that slice. The read of how often the step fires should price its firings from their own runs.

## What the review did with a diff it could not read whole

### The diff

- **One file, 88,033 lines**, PilotApp only. The plan expected about 90,000.
- **295 files**, +39,865 and −37,326, from `801701df` to `eec40ef4`.
- **91 % of the changed lines are moved lines**, 70,076 of 77,191, by
  `git diff --color-moved=zebra --color-moved-ws=allow-indentation-change`:
  - the split phases, P1–P15 with P7a: 67,306 moved and 4,924 not, the latter including 720
    lines of `openapi.json`;
  - the qlty phases, P16–P20: 3,050 moved and 2,201 not.
- **The split phases take up the diff file's first 81,569 lines**, 92.7 % of it. The qlty phases
  take up the last 6,464 lines.

### What it read

- **The slice's own documents, in full**: the plan, `verification.json`, the method attachment,
  and the close-out entries already written.
- **P16 to P18 in the diff file, read in full**: lines 81,570–83,958, 2,389 lines, in eight
  reads.
- **P19 and P20 by two sub-agents**, dispatched in parallel at the start. Both were
  `general-purpose` and inherited Opus 5.5. Neither opened the diff file: each read the base
  and new files through `git show`.
  - The P20 reader took 151 seconds, with a peak context of 112k. It found the review's one
    finding.
  - The P19 reader took 115 seconds, with a peak context of 93k. It found no change in
    behaviour in any of its nine files.
  - The reviewer then re-read the finding's file against the base, and made its own pass over
    the SSE provider, which agreed with the sub-agent.
- **P1 to P15 by script, never opened.** The scripts:
  - a grep of every added line for words that narrate a change;
  - the test files' diffs, to check that each test changes only where it names a moved module;
  - the new modules' docstrings, the patch targets, and the docs' links and anchors;
  - a fresh-interpreter import of 160 backend modules and 7 collector modules, which at 167
    seconds was its longest step;
  - a comparison of the API cache.

  Beside the scripts it made a few targeted base-against-head reads: P4's route table, and
  P7a's and P13's blueprint hooks. It judged the seams from the new modules' docstrings and
  sizes, not by reading the cuts.
- **The criteria, which it leaned on, and said so.** The plan's line is "The moved text is
  checked by these criteria, not read line by line". The review lists the criteria it relied on
  and says: "The gate sweep is green throughout, and I re-ran none of it."

### Its time and limits

- **12 minutes 49 seconds of a 7,200-second timeout**, 11 % of it.
- **80 turns in the main session.**
- **A peak context of 320k**, with no compaction and no limit hit.
- **$8.46 in all**, the two sub-agents included. One round, since no finding funded a fix.

### What it found

- **The verdict:** sign off, with one finding. It was graded Minor and advisory, and carried
  nothing blocking.
- **The finding:** P20's rewrite of the tooltip puts a wrapper type at its root. So a switch
  between its title and content modes remounts the child, where the base kept it. The one
  caller never switches modes.
- **What happened to it:**
  - it went to the close-out as a nit;
  - the wrap-up fixed it, but its commits were left out of the landing when the doc gate ran
    red with them;
  - the fixes pass landed it, as PilotApp `229aff81`.

### What it said beyond what it read

The review opens: "I reviewed all twenty-one phases, P1 to P20 with P7a. The split phases moved
text as their records say and nothing was retyped." Three things in it rest on others' work:

- **P1–P15 were checked by script and by their records**, not read. The review does not say so.
- **"Nothing was retyped" is V05's claim, and nobody had checked it yet.** V05 is the criterion
  that no added line goes beyond the removals and the listed kinds. It is the test phase's, and
  had not run when the review signed off. The test agent then passed it by sampling: "V05 and
  V14 I judged by sampling the extra lines and commit file lists rather than reading every one,
  which is a softer proof than the others."
- **One check is the P19 sub-agent's, put in the first person**: "I checked the listener
  identities of `HeadDrag` and `FolderAsk`." The reviewer's own tool calls never touch those
  files (inferred from its transcript).

The substance held. The suites were green, the collected test counts matched the base, and the
API surface was identical up to hashes. The overclaim is in the wording: a reader of the sign-off
would take it for a full read.

## What I take from it

- **The plan's design for the review worked, and was cheap.** The criteria carried the moved
  text, and the review spent its time on the qlty phases, where its one finding was.
- **What I would change, though this read gates nothing:**
  - **The reviewer should say what it read** and what it took from the criteria and the scripts,
    phase by phase, when it reads a diff only in part. One line in `code-reviewer.md` would do
    it.
  - **"Nothing was retyped" should rest on a scripted check.** It rested on a sample. A script
    could compare every added line with the removals, as this read's own measure did. The test
    files' work item, card 7, ends on checks of its own and could take one.
- **The slice came in at 60 % of the extrapolation's low end.** Splitting with a tool costs about
  a feature run. The later reads of the refactor's cost should start from this slice, not from
  the plan's figures.

## Method and data

- **The spend.** Read through `pilot-projects`' `find_work`, `read_work` and `read_view` on
  2026-12-18. The tokens:
  - the planning stage, `stage:15204`;
  - the run stage, `stage:15208`;
  - the slice, `slice:15203`;
  - the review's dispatch, `dispatch:15297`;
  - the three run sessions, `psession:ca109545-…`, `299407e2-…` and `bfd7db27-…`.

  The phase figures add up to the code-writer role's total exactly. The writers' 5.3 hours is the
  sum of each phase's first-to-last-call span. Pilot's history figures are the plan's own
  (§ Method and data, from Pilot on 2026-12-13).
- **The record.** PilotAppSpecs `slices/completed/084_split_source_files_docs_and_qlty_findings/`
  at `4f6d3ace`:
  - `log.txt`, whose clock is Amsterdam time, as the dashboard's is;
  - `state.json`, `plan.md` and `verification.json`;
  - `review/code_review_r1.md` and `review/review_result_r1.json`;
  - `test_phase_result_r1.json` and the close-out files.

  The review's `diff_r1/` folder is not in the record's repository. The diff file's size and its
  phase markers come from the review's transcript, and the diff's figures from PilotApp
  `801701df..eec40ef4`.
- **The review session.** Its transcript is `2b7a1fb6-8b95-4cc1-b56e-d26e6eac8962` under
  `~/.claude/projects/-work-PilotApp/`, with its two sub-agents' beside it. Turns and peak
  context come from `turn_profile.replay`. The $8.46 is the dashboard's, and agrees with the
  transcript's own cost.
- **Not measured.** How many of the 4,924 split-phase lines that are not moves are what V05
  allows. That is V05's own check, which nobody ran in full.
