---
issue: AIWF-299
---

# EPIC-16's first slices: a preliminary read

Research read, 2026-12-12. It covers the first three slices on plugin 0.10.151, the EPIC-16 batch
(`docs/research/unhobbling-read-2026-12-11.md`): PilotApp 078 and 079, and IntercomServer 008,
which ran as one whole Pilot project. It compares them with the slices of the month before on the
same projects. AIWF-299 asks for five slices; this is the first three, so read it as a direction,
not a result.

## The verdict

**The batch is behaving well, and the one rule that wasn't is fixed in 0.10.152.**

- **Nothing stopped.** No run was blocked and none asked a question; the run before had about one
  stop in two.
- **Review costs less.** It is a fifth to a quarter of the writer's spend, down from a third to a
  half and more.
- **Cost per shipped line is about flat on PilotApp and down on Intercom.**
- **Review quality held.** The single slice review found real defects, among them tests that
  pass with the rule they pin removed.

The rule that failed was the round-2 funding bar, H2 as 0.10.140 built it. From round 2 it funded
only a finding graded Blocker, a grade reviewers almost never give. So only round 1 was ever
fixed, and 079 shipped a regression its own fix phase had introduced. 0.10.152 drops the
severity: from round 2 any finding tagged blocking on an anchor funds a fix phase.

Nothing else calls for a change yet. Four things are worth watching in the rest of AIWF-299's
read; they are listed under § What to watch.

## What 0.10.152 changed, and why

**The bar.** From review round 2, a finding funds a fix phase when it is tagged blocking on an
anchor other than `none`, whatever its severity. Round 1 is unchanged. Round 3 is still the last
the loop funds on its own: a finding that clears the bar there goes to the operator.

**The evidence.**

- **Reviewers don't use Blocker.** Of 176 blocking findings in PilotApp's reviews, 3 were graded
  Blocker; of IntercomServer's 16, none. A bar on that grade funds nothing after round 1.
- **079 shipped what it should have fixed.** Review 1's fix phase, P9, keyed whether a resumed
  chat "came up" to the time its session started. That time is written before the first message
  is sent, so a resume whose send failed reads `resumes=true`. Review 2 found it, tagged
  Major/blocking on a failing test, against `chat-api.md` and F180.4. The rule left it unfunded.
  The completion consult filed it as close-out entry B6, and it waits on the operator's ruling.
- **The old consult had the right tier.** The consult the rule replaced judged round 2 against a
  blocking-only bar and moved to Blocker-only at round 3 (`_review_bar` before 0.10.140). The
  rule put round 2 one tier early.

**The price.** At most one extra fix round per cycle, at round 2. On 079 that would have been one
fix phase and one review, about $8. A round-3 question to the operator can now come where the old rule
went on. How often that happens is for the rest of the read.

## The numbers

Pricing is the 0.10.100 table, Opus 5.5 and Sonnet 5.5. Shipped lines are each phase's landed
range, additions and deletions, without the generated OpenAPI cache, lockfiles and snapshots.

| Slice | Plugin | Lines | Cost | $ / 100 lines | Review $ / writer $ | Stops |
|---|---|---|---|---|---|---|
| PilotApp 070 | 0.10.101 | 9,610 | $107.1 | 1.11 | 40 % | 1 (protocol failure) |
| PilotApp 072 | 0.10.101 | 3,610 | $58.6 | 1.62 | 31 % | 0 |
| PilotApp 073 | 0.10.124 | 4,824 | $83.5 | 1.73 | 47 % | 0 |
| PilotApp 074 | 0.10.136 | 13,902 | $140.1 | 1.01 | 37 % | 1 (blocked) |
| **PilotApp 078** | **0.10.151** | **17,409** | **$225.1** | **1.29** | **28 %** | **0** |
| **PilotApp 079** | **0.10.151** | **12,361** | **$145.4** | **1.18** | **19 %** | **0** |
| Intercom 001–006 | 0.10.101 | 2,805–7,709 | $52.6–94.3 | 1.22–1.88, mean 1.62 | 35–65 % | 4 of 6 |
| **Intercom 008** | **0.10.151** | **5,414** | **$49.3** | **0.91** | **22 %** | **0** |

"Stops" counts bails other than a plugin-version restart. Across all twelve PilotApp slices
066–077 there were four (an operator question, a protocol failure, two blocks); across
Intercom 001–007, four blocks.

**Cost per line** falls as a slice grows, since planning is a fixed cost. The fair comparison for
078 and 079 is therefore 070 and 074, the two large ones: $1.01–1.11 before, $1.18–1.29 after.
That is about 15 % more, inside the spread of the slices before ($1.01–1.73 for those over 3,000
lines). Intercom 008 sits below every Intercom slice before it.

**Where the money went**, by stage, for the three slices:

| | Plan | Writer | Review (in sub-agents) | Test | Doc | Wrap-up | Consult | Stage |
|---|---|---|---|---|---|---|---|---|
| 078 | $37.1 | $123.2 | $34.6 ($24.0) | $3.4 | $9.3 | $12.4 | $2.9 | $2.3 |
| 079 | $30.3 | $78.1 | $14.6 ($4.0) | $2.8 | $9.2 | $7.1 | $2.0 | $1.2 |
| 008 | $13.9 | $21.4 | $4.7 ($0) | $0.4 | $3.6 | $1.9 | $1.7 | $1.6 |

**Calls per turn** did not move when the batching rule went (R2): the writer made 1.04–1.08 tool
calls a turn before on PilotApp and 1.04–1.06 after, 1.07–1.09 before on Intercom and 1.10
after.

## What worked

- **One review of the finished slice (H4).** 078's review read 17k lines through six sub-agents
  and found four blocking problems:
  - a crash in Create project's question;
  - two specs that pass with the rule they pin removed;
  - a missing spec for a refusal toast.

  One fix phase resolved them and round 2 signed off. 079's first review found a wrong
  `resumes` flag and another vacuous test. Intercom 008 signed off at round 1, in 11 minutes. The
  findings read as sharp as the per-phase reviews', at a smaller share of the spend.
- **Every criterion has a verdict before landing (H3).** 079's live check found that a Pilot
  chat's title showed its brief, a bug the fake controller had hidden. The loop appended P10,
  reviewed it and tested again, with no word from the operator. P10's writer also fixed the
  fake.
- **The funding rule's other half (H2).** No consult was spent on funding, and none of the three
  runs reached round 3.
- **The flake path (AIWF-294).** 078's third sweep went red on a race in a dashboard spec the
  slice never touched. The consult ruled it a flake, the test-fixer could not reproduce it, and
  the fourth sweep was green.
- **A whole project with little of the operator's time.** Intercom's track schemes ran from
  start to finish in Pilot. Planning took 35 minutes and the run 2h01m. The operator was needed
  for the requirements document, a check on the phone and the finish.

## What to watch

These are for the rest of AIWF-299's read. None calls for a change on three slices.

**One review of a very wide slice.**
- 078 shipped 17.4k lines in 18 phases. The review split its reading across six sub-agents and
  left 16 minor findings beside its 4 blocking ones.
- The wrap-up then landed eleven commits that closed 13 entries, most of them the review's minor
  UI defects. By the ruling that the wrap-up's fixes get no reviewer, none of that work was
  reviewed.
- The run's own session thought the slice should have been two.
- What to read: whether the wrap-up's share of real fixes keeps growing with slice width. If it
  does, it is a slice-sizing question for triage, not a review one.

**Sessions running out of context.**
- **The cause was a Claude Code default, and it is now off.** Claude Code 2.1.334 set the
  auto-compact window of a model with a 1M context to about 400k, which cuts a session at about
  367k tokens. The cut first shows here on 4 December, on 2.1.336. Before that no run session
  compacted, and writers ran to 531k uncut. On 2026-12-12 the operator set `"autoCompactWindow":
  1000000` in the home's settings, which gives every new session the model's full window again.
- **Large sessions are not more frequent.** From 1 November to 3 December, 37 of 635 code-writer
  sessions (6 %) went past 367k. Since 4 December, 7 of 113 (6 %) have been cut.
- **The eight cuts did no real harm.** Each came in the second half of its session, most of
  them after the phase's code was written, and each session would have fit in 373k to 496k. The
  summaries kept the brief's rules, the files and the pending steps; what they lost was reasons,
  not facts. Re-orienting took between 10 seconds and 2 minutes. Every review finding on these
  sessions is on work done before the cut.
- **One cost may be compaction's.** 074 P2's summary kept "re-run the full backend suite" but
  dropped why: 63 test files use the fixture the writer had moved. The writer ran only the files
  it touched, the gate went red on 44 tests in six files, and a test-fixer round took about 40
  minutes. Writers no longer run the full suite, so this may have happened uncut too.
- **What to read: how big a writer's context gets.**
  - Code-writers' median peak context has about doubled since September, from about 100k to
    180k–220k through November.
  - About 60 % of a writer's growth is tool output, most of it reads of large files.
  - PilotApp's largest files are growing fast. From 1 November to now, its session-start
    service went from 95 KB to 122 KB, and that service's tests from 303 KB to 473 KB, about
    120k tokens.
  - The operator reads this as files grown too large, which means refactoring in PilotApp
    (2026-12-12).
  - Two habits the briefs already ask for were skipped. Code-writers re-read `plan.md` whole,
    and skipping that alone would have spared 078 P17, which went over by 6k. 079's doc writer
    read whole pages instead of surveying them with Explore agents.

**The close-out's size.**
- 078's report had 30 entries, the most in PilotApp's month; 079's had 16; Intercom 008's had 8.
- Of 078's entries the wrap-up closed 20 and Pilot ruled 9; the operator ruled one.
- What to read: whether one review of the whole slice adds entries the operator must read, or
  only entries the wrap-up and Pilot close.

**PilotApp's flaky suites.**
- Six of 078's seventeen phase gates went red on flaky tests, through the suite's detect-flakes
  step. Each cost a test-fixer round, a little over an hour in all.
- One flake was a garbage-collection pause of up to 0.86 s against a test's 0.5 s budget. It
  pauses the same way on the base commit.
- This is PilotApp's test health, not the workflow's. A card in PilotApp's tracker would take it
  up; that is the operator's call.

## Corrections to the run's own accounts

079's stage debrief says review 2's unfunded finding "reached the close-out store without a
label". It did not. The driver records the findings a slice goes on with as an event whose
labels are `unknown`, and an `unknown` entry goes to the wrap-up. The completion consult got to
it first, filed B6 and pointed the event at it.

## Caveats

- **Three slices.** Any one number here can move with the next slice's mix.
- **Lines for five PilotApp baseline slices could not be counted** (066, 069, 071, 076, 077):
  their landed commits are no longer in PilotApp's history. Intercom 007 could not be counted
  either.
- **The two sides are the same model and effort**, Opus 5.5 at `xhigh` with the Sonnet roles,
  but not the same weeks; AIWF-299's full read should keep that in mind.

## Method and data

- **Cost.** `slice_cost.py` as it stood before 0.10.101 removed it, restored from git (`git show
  7edbb50^:plugins/dev/tools/slice_cost.py`), with its `turn_profile.py`. It prices every
  recorded session and its sub-agents from the transcripts that `state.json` and
  `plan_state.json` name.
- **Intercom's state files** are the run records under
  `~/.claude/plugins/data/dev-aiworkflow/runs/IntercomServerSpecs/`. Its repos and spec repo were
  cloned into scratch to count lines and read the slice folder.
- **Review findings** are each review's `review_result_r<N>.json`, phase reviews and slice
  reviews alike, across every PilotApp and Intercom slice on this pod.
- **Compaction and peak context** cover every session the run records name, across every
  project: each session's `compact_boundary` records and its largest prompt (input plus cache).
  A cut session's uncut need is its context at the cut plus its growth after it; no session
  re-read after the cut a file it had read before. Two Opus readers judged each cut's harm from
  the transcript, the gate in `log.txt` and the review files. The scripts are `sweep.py`,
  `weekly.py`, `needed.py` and `reread.py`.
- **Scripts and data:** `docs/research/archive/scripts/epic16-first-slices-2026-12-12/`.
