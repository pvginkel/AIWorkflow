---
issue: EPIC-16
---

# Unhobbling the workflow: what Anthropic's harness article asks of us

Research read, 2026-12-11. Source: "Unhobbling agent harnesses" (claude.dev, 2026-12-08), and the
two audits that put it into practice, `shared/prompt-audit.md` and `shared/harness-audit.md` in
Anthropic's `claude-api` skill (github.com/anthropics/skills). Scope: the `dev` plugin (agents,
skills, contract docs, `run_loop.py` and `plan_loop.py`), the KubeCoderConfig plugin, and every
CLAUDE.md, hook and setting on this home.

## The recommendation

**Our prompts are mostly clean. The article's anti-patterns sit in our harness.** Two earlier
prompt audits found no caps boosters, no reasoning scaffolds and no self-check rituals: the
2026-09-09 audit on Opus 5.1, and the 0.9.80 re-run on Opus 5.5. This read agrees. The
anti-patterns the article names are in the run loop's design and in the stage skills:

- **Review after every phase.** From round 2, a second Opus session reviews the review.
- **Fresh session per fix round.** Every fix round is a new session, and every kind of repair has
  its own fixed specialist. Each one re-reads from files what the last session already knew.
- **Mandated hand-offs.** The operator-side skills require 17 hand-offs to a sub-agent, some as
  small as a single doc read.
- **Hidden limits.** No role is shown the limits it runs under: none knows its session timeout,
  and the writer and reviewer are not told the round caps.

What I'd do, in order:

1. **Now, as one batch.** Everything graded **Obvious** or **Likely** below, about twenty
   changes. Each is a few lines of prompt or a small driver change.
2. **Two trials, behind a temporary switch.** One final review of the whole slice instead of a
   review after every phase. Fix rounds that go back to the writer's own session.
3. **Hold the Risky rewrite** (one writer session per slice) until both trials have been read.

Price: the batch is two or three sittings. Each trial is a switch plus a readout after about ten
slices on each side.

### Grades

- **Obvious.** A plain match with the article, and nothing we rely on changes. Do it.
- **Likely.** A match, and our own evidence agrees or says nothing. A small change in behaviour;
  look at the first slices after it lands.
- **Trial.** A match, but against a design of ours that was measured or ruled. Build it behind a
  switch, run both sides, keep the winner.
- **Risky.** A re-architecture the article points to, where our own cost structure makes the
  outcome a guess. Only after the trials.

### At a glance

| # | Proposal | Grade | Where |
|---|---|---|---|
| H1 | Show every role the limits it runs under | Obvious | run_loop.py, plan_loop.py |
| H2 | Funding consult becomes a rule; three rounds, then the operator | Likely | run_loop.py |
| H3 | Every acceptance criterion has a verdict before the slice lands | Likely | run_loop.py, test-agent |
| H4 | One review of the finished slice instead of one per phase | Trial | run_loop.py, code-reviewer |
| H5 | Fix rounds go back to the writer's own session — closed, Won't Do | Trial | run_loop.py, code-writer |
| H6 | The plan-writer sizes phases; the split-the-largest rule goes | Trial | plan-writer, plan-reviewer |
| H7 | Measure the wrap-up's second looks, drop them if idle | Trial | wrap-up, close_out.py |
| H8 | One writer session per slice | Risky | run_loop.py |
| R1 | Comments: match the surrounding code | Likely | code-writer, code-reviewer |
| R2 | Drop the batching rule from nine agents | Likely | agents |
| R3 | Delegation by worth, not by rule — one wording everywhere | Likely | agents, skills |
| R4 | Fold the rebase-agent into the roles that rebase | Likely | rebase-agent, test-agent |
| R5 | The plan-writer's task-shape declaration goes | Likely | plan-writer, plan-reviewer |
| R6 | Self-check passes become properties of the finished work | Likely | four agents |
| R7 | Reviewer stance, emphasis and restated rules | Obvious | agents |
| R8 | Output caps become outcomes | Likely | code-writer, test-agent |
| S1 | Stage sessions read small things themselves | Likely | plan-slice, run-slice, triage |
| S2 | Triage: one end check instead of spot checks | Likely | triage |
| S3 | Writing skill: outcomes instead of word counts | Likely | writing |
| S4 | arch-design: the skill does the design | Likely | arch-design skill and agent |
| S5 | A stage step's command stamps its own progress | Likely | plan-slice, run-slice, tools |
| S6 | AUTHORING.md: a skill is a goal, not a procedure | Likely | docs/AUTHORING.md |
| P1 | Run Anthropic's two audits on both plugins, per model release | Obvious | process |
| E1–E7 | Changes outside this repo | Obvious to Likely | see § Changes elsewhere |

## What the article says, in one screen

The article's guidance falls into six groups:

- **Verification.** Run checks on finished work against clear completion criteria. Send the
  specific failures back, and limit the retries. Avoid verification instructions and
  intermediate review steps that duplicate those checks.
- **Effort.** Control it with the effort setting, not boosters (IMPORTANT, MUST, CRITICAL) or
  scripted reasoning. "If work looks shallow, try higher effort before adding instructions."
- **Process.** Give the goal, the reasons and the completion criteria. Prescribe steps only
  where their order or completeness matters. Remove outdated rules. For the rules you keep, say
  when they apply and why.
- **Tools.** Prefer general tools with simple interfaces. Keep a narrow tool only where it
  enforces a boundary or testing shows it helps.
- **Multi-agent.** Say when delegation is worthwhile. Avoid mandatory delegation and fixed roles
  ("roles that mirror your org chart"). Divide work by the context each part needs.
- **Resources.** Show the real time and token limits. Say whether to finish quickly or to use
  what is available. Name the kinds of early stop to avoid. Keep hard limits as backstops.

Its measurements come from a toy support-desk benchmark, and it says the numbers are
illustrative:

| Pattern | Cost per ticket | Accuracy |
|---|---|---|
| A verification ritual | +23 % | no gain |
| A reviewer on every tool call | +89 % | no gain |
| Mandatory delegation to a specialist | +55 % | duplicate lookups |
| A booster ("be extra careful") | +11 % | — |

A visible budget that was too small made Claude stop early and write hand-off notes nobody read:
41 % of late tickets resolved, against 100 % with an adequate budget.

The audits turn this into rules:

- **Rules tied to a retired model** are presumptive removals. Every removal is "a hypothesis to
  measure", one change at a time, with cost per completed task as the metric.
- **What stays:** deterministic checks, safety and permission boundaries, facts the model cannot
  find for itself, and values someone measured.
- **The most relevant line for us:** "Context resets, session rotation, fixed sprint loops …
  Each reset throws away working state. Use one continuous session with server-side compaction."

## The harness: run loop and plan loop

### H1 · Show every role the limits it runs under — Obvious

Every dispatch should state the role's own limits, plus one line: "There is no hurry inside this
limit; use the time the work needs." The limits to state are:

- the session's timeout;
- for a fix round, which round it is of how many;
- for the test-agent, that an unpushed head is nudged twice and then the run stops.

Price: a template line per prompt.

Today no role is shown its timeout. The timeouts are in `run_loop.py`'s `TIMEOUTS`:

| Role | Timeout |
|---|---|
| code-writer | 2 h |
| code-reviewer | 1 h |
| consult | 30 min |
| test-agent | 4 h |
| test-fixer | 1 h |
| doc-writer | 2 h |
| wrap-up | 2 h |

The round caps are also hidden from the roles they bind:

- **Gate-fix rounds** (`GATE_FIX_CAP = 3`): the writer's prompt says "fix round {round}" with no
  cap.
- **Review rounds** (`REVIEW_ROUND_CAP = 5`): the reviewer sees "(review round {round})" with no
  cap.
- **Push nudges** (`PUSH_NUDGE_CAP = 2`): the test-agent is never told.

Fix two defects with it:

- **The doc-gate nudge drops its round and cap.** The driver passes them, but
  `DOC_GATE_NUDGE_PROMPT` has no place for them.
- **The doc-gate fix runs under the wrong timeout.** It runs as a nudge under `NUDGE_TIMEOUT`
  (15 minutes), not the doc-writer's 2 hours, although it is a real fix job.

- **Article:** "Claude can't plan around a limit it can't see." The harness audit: "run-ending
  limits the model is never shown … Propose showing the limit."
- **Not proposed: an elapsed-time clock.** The audit adds one only where finishing sooner
  matters, and our measure is cost and quality, not latency. Opus 5.5 under time pressure "might
  search and verify a little less".
- **Ruling:** none.

### H2 · The funding consult becomes a rule; three rounds, then the operator — Likely

From review round 2, and on any `critical` verdict, a bare Opus session reads the review and
decides whether its findings fund another fix round. That is a reviewer of the reviewer. The
bar it applies already rises by tier in the prompt: blocking, then Blocker, then critical.

Put that bar in code:

- **Round 2** funds only Blocker findings that carry an anchor.
- **Round 3** is the last.
- **A finding still blocking at the cap** goes to the operator as a question. Today a budget
  consult at round 5 chooses between merge and bail.

The failure-first fix round already refutes a finding that cannot be made to fail, so the
consult's judgement of "is this real" is covered.

Price: a small driver change. The consults were about 4 % of a slice's spend (Opus 5.1,
`docs/rationale/measurement.md`), and phases rarely reach round 3.

- **Article:** avoid intermediate quality review steps. The Claude Code team's verification
  post: "If a check is still failing after three rounds, Claude stops and brings in a human."
  The harness audit flags "an LLM executor for a deterministic plan".
- **Ruling:** consistent with "fix rounds resolve blocking findings only".

### H3 · Every acceptance criterion has a verdict before the slice lands — Likely

Before landing, the driver checks that every criterion in `verification.json` has a verdict with
evidence. Criteria owed after a deploy keep their existing route, as actions.

Today only the test-agent records a verdict per criterion, and the test phase is optional. With
it off, "nothing marks them verified" (`run-loop.md`). The driver checks the file's schema and
never its verdicts. Where the test phase is off, the end-of-run check records the verdicts
instead: the completion consult today, or the final review under H4.

Price: a small driver check and a prompt line.

- **Article:** the first verification rule, "run checks on finished work against clear
  completion criteria". `verification.json` is exactly those criteria.
- **Ruling:** none.

### H4 · One review of the finished slice instead of one per phase — Trial

Behind a switch, drop the per-phase code review. After the loop-tail sweep is green, run one
review of the whole slice's diff against `verification.json` and the plan's rulings. Its fix
rounds are capped at three, as in H2. The reviewer may split the diff by component or Target
across sub-reviewers, which is dividing the work by context, as the article allows.

The per-phase gates stay: they are deterministic checks.

Price:
- **To build:** a driver change of a few hundred lines with tests.
- **Expected saving:** up to about a fifth of a slice. The code-reviewer was 19.6 % of spend and
  rework a median 8 % (22 slices, Opus 5.1, `measurement.md`). Nothing on 5.5 splits cost by
  role.

**This is the article's central example.** "With Claude Opus 4.6, the evaluator moved from
intermediate stages to a single work completion check of the final application." Our phases are
its sprints.

**Our own evidence argues both ways.**

For the trial:
- **The rate is lower on Opus 5.5.** Round-1 blocking fell to 11 %, from 18 % on 5.1 (Ansible,
  `docs/research/model-effort-read-2026-10-03.md`).
- **Most fix rounds changed only tests.** 19 of 20 coverage-gap fix rounds changed tests only,
  and "no shipped defect sits behind any of them" (`docs/research/r1-blocking-2026-09-01.md`).

Against it:
- **The reviewer catches what the gate can't.** It found wire-contract text the code does not
  honour (14 blocking findings over 18 phases that touched `api/`), manual pages describing
  behaviour the product lacks, and deploy-breaking HelmCharts changes
  (`docs/research/risk-review-2026-08-27.md`). Those would still sit in the final diff.
- **Late fixes cost more.** A defect found at the end that later phases built on costs more to
  fix than one found in its own phase.
- **A large diff is reviewed worse.** On 5.1, phases of 600+ lines blocked at 50 %.

No run has ever compared the two shapes, so the trial is the measurement.

- **Ruling:** "No rework lever on cost grounds". The ground here is the article's claim that
  intermediate review buys nothing, not cost alone, but it is your call whether the ruling
  covers it. "No catch-rate or reviewer-recall work" is not touched: the trial measures output
  quality and cost, not recall.

### H5 · Fix rounds go back to the writer's own session — Trial

Behind a switch, resume the phase's writer session for a red gate and for a review's blocking
findings. Hand it the gate output and the driver's measurement, or the review file. The writer
may still dispatch `dev:test-fixer` for mechanical breakage, but no longer must go through it.

Today every round is a fresh session (`_run_phase`: "Every round is a fresh session"). On a red
gate a fresh Sonnet test-fixer comes first, then a fresh writer, so the knowledge travels writer
→ fixer → new writer through files.

Price: a moderate driver change. Nudges already resume sessions.

- **Article and audit:** "Each reset throws away working state"; specialists "start cold and
  re-read what the lead knew". The operator's own `~/.claude/orchestration.md` says the same:
  "Send each round back to the agent that built it: it still holds the code, so the brief is
  paid once."
- **Evidence against:** a resumed round cost about 2.2× per turn on Opus 5.1
  (`docs/rationale/improvements.md`). A gate often outlasts the 5-minute cache window this
  harness forces, so a resume pays a cache write of the writer's whole context. A fresh round
  re-reads a digest of about 7.7k tokens and then its own reads. Which costs less on 5.5 is not
  known.
- **Ruling:** none directly. A resumed round stays within one phase, so the "no auto-compact"
  ruling is rarely reached.

**Closed 2026-12-11, not built (AIWF-291, Won't Do).** On a closer look the resume loses on cost
before quality comes into it:

- **The miss rewrites more than a fresh round reads.** A resume after the 5-minute window writes
  the writer's whole context again. That context is a superset of what a fresh round reads. The
  median code-writer peaked at 189k tokens in late October, and 283k on phases of 2,000+ lines
  (`session-size-read-2026-10-27.md`). A fresh round starts from about 50k.
- **Every resumed turn then re-reads it.** At write 1.25× and read 0.1× of input, an illustrative
  round costs about 650k input-token units resumed, against about 330k fresh.
- **The 1-hour cache would avoid the miss**, but every write in the writer's session would then
  cost 2×.
- **The quality upside is small.** Fix rounds are a median 8 % of a slice, and a fresh round
  already gets the specific failures and the handover, which is what the article endorses.

The same economics weigh harder on H8.

### H6 · The plan-writer sizes phases; the split-the-largest rule goes — Trial

The plan-writer and plan-reviewer currently require "the largest or riskiest phase" to be split
or to justify itself, and the reviewer makes a breach a blocking finding. Drop the rule and let
the writer size phases by what is gated and merged together. Keep "roughly PR-sized" as the
reason a phase exists: it is the merge and rollback unit.

Price: a few prompt lines; read the next slices' phase sizes and fix-round rates with the
existing readouts.

- **Article:** "Opus 4.5 needed long builds split into sprints to stay coherent"; that need is
  gone.
- **Ours:** on 5.5, writer and reviewer spend per 100 lines falls as phases grow: $1.60 at 300–600
  lines, $0.49 above 2,000 (`docs/research/session-size-read-2026-10-27.md`). The fix-round rate
  by size does not rise steadily: 32 %, 27 %, 42 %, 11 %.
- **Ruling:** "Fewer rounds come from phase sizing at plan time". That rests on the 5.1-era
  r1-blocking read, so this item reopens its premise on 5.5.

### H7 · Measure the wrap-up's second looks, and drop them if idle — Trial (read only)

The `check` and `recheck` rows give an entry a second look before the table closes it. Count how
often that look changed a label in the last month's slices, and drop the rows if it rarely did.

Price: one readout with `close_out_readout.py`, then a table edit.

- **Article:** redundant review steps.
- **Ruling:** "The close-out report is triaged at the source". The rows are details of it
  (0.9.58; the recheck in 0.9.144), not the ruling itself.

### H8 · One writer session per slice — Risky

The full axe. The writer runs the whole plan in one continuous session and reports each phase
done. Between phases the driver keeps doing what is deterministic: gate, merge, stamp, rebase,
and the per-Target repo switch. Then it resumes the same session with "P3 is merged; P4 is next".
Claude Code's own compaction keeps the context in bounds. The single review (H4) and the end
checks (H3) stay.

This is what the harness audit prescribes for "context resets, session rotation, fixed sprint
loops".

Price: a new driver mode, large. Only after H4 and H5 read positive.

**Why it is risky for us:**
- **Context is our cost.** Cache reads are 56 % of spend and cache writes 23 %
  (`measurement.md`). A session whose context only grows re-reads it every turn.
- **The long-lived design already failed once.** The pre-plugin orchestrator, a long-lived
  session, was 53 % of spend (older model).
- **Long sessions go with rework.** The top 5 % of writer sessions take a fix round 41–44 % of
  the time, against 16–20 % for the rest. This is confounded: a hard phase could cause both.

- **Ruling:** overrules "No context compression, auto-compact windows, turn or token caps, or
  history summarisation for writers and reviewers". It also overrules idea 2 of the repo's
  `CLAUDE.md`, "sessions are ephemeral".

## The roles: agent definitions

### R1 · Comments: match the surrounding code — Likely

Replace two rules with "match the surrounding code's comment density, naming and idiom":

- **code-writer rule 6** ("Comments state verifiable invariants … prefer trimming or deleting
  existing commentary");
- **code-reviewer rule 4** ("Sparse comments are correct — over-commenting is a defect").

Keep the two parts that patch failures we still see: never narrate change history, and never
cite an id local to the slice.

Price: a few prompt lines.

- **Article:** this is its own example. Claude Code's "avoid comments" rule "could be wrong for a
  codebase with detailed docstrings".
- **Ruling:** none. Comment findings stay advisory under "fix rounds resolve blocking findings
  only".

### R2 · Drop the batching rule from nine agents — Likely

Remove "Batch independent tool calls into one message … read around it (±40 lines)" from the
nine agents that carry it. Opus 5.5 batches unprompted.

The rule came over with the July port, and its basis (1.07 calls per turn) was measured on Opus
5.1. Check calls per turn in the labeller's data on the first slices after.

- **Audit:** "Measure the share of multi-call turns before adding a batching reminder."
- **Ruling:** none.

### R3 · Delegation by worth, not by rule — one wording everywhere — Likely

Replace every delegation mandate with one sentence of when delegation pays, the same wording
everywhere:

> Delegate a piece of work to a sub-agent when it is separable — an independent read or search,
> a component with a clean interface — big enough to repay a fresh session's reading, and able to
> hand back a compact result. Do the rest yourself.

The mandates it replaces:

- **test-agent:** "Delegate mechanical repair; do not absorb it" (to test-fixer and rebase-agent).
- **doc-writer:** surveys are "a sub-agent's job"; mechanical breakage must go to test-fixer.
- **plan-writer:**
  - "a genuinely wide survey is a sub-agent's job";
  - a `pre-settled` slice "forbids research sub-agents … outright".
- **plan-preparer:** sub-agent counts by requirement count.
- **arch-design agent:** "parallel Explore agents, one per axis", with their reports re-opened
  before use.

Keep the doc-writer's "at most two Explore agents" as a ceiling. It was measured: sub-agent spend
rose 6× under the two-stage doc phase.

- **Article:** "Avoid mandatory delegation"; "tell Claude when sub-agent delegation is
  worthwhile". Mandating a specialist cost +55 %. Our own doc-phase revert measured the same
  effect at about 2× (`docs/research/doc-phase-read-2026-09-04.md`).
- **Ruling:** none. The doc-phase ruling's single writer is kept.

### R4 · Fold the rebase-agent into the roles that rebase — Likely

The test-agent rebases itself, with the conflict rules from `rebase-agent.md`: rote versus
semantic, and escalate the semantic. The driver's own rebases are code already.

It is 0.2 % of spend over 8 sessions. The test-agent already re-runs the gate itself after a
rebase because it may not trust the agent's green (AIWF-262), so the hand-off buys nothing.

Price: one agent removed and a paragraph moved.

- **Article:** fixed specialist roles.
- **Ruling:** none.

### R5 · The plan-writer's task-shape declaration goes — Likely

"Declare the task shape first — before any investigation" is a written declaration whose job is
to bind the writer's own process. Plan-reviewer item 2 checks it. Replace both with "spend
planning effort in proportion to what slice.md leaves open".

Behind the rule: slice 153 spent 34 % of its cost planning a slice that designed nothing. That
was 0.4.3, on Opus 5.1.

- **Article:** reasoning scaffolds and fixed process. The audit calls "plan before acting"
  instructions a cause of over-planning.
- **Ruling:** none.

### R6 · Self-check passes become properties of the finished work — Likely

Four instructions are rituals. Each becomes a property the finished work has:

- **plan-writer:** "every load-bearing claim … carries a citation you verified this pass" becomes
  "every load-bearing claim carries its citation".
- **plan-reviewer item 3:** "Derive at least one load-bearing expectation independently … and
  diff it against the plan" goes. Item 8 already makes a wrong code claim a finding.
- **plan-preparer:** "Three checks against grounding.md before each append" become properties of
  a correct ask.
- **doc-writer:** "Reconcile before you gate — one named pass" becomes the completion criterion
  "a fact stated on several pages says the same everywhere".

- **Article:** verification rituals cost +23 % for no gain. The audit removes them on Opus 5.5
  and keeps "a check of whether the task meets its written definition of done".
- **Ruling:** the doc-phase ruling names "the reconcile step". The rewording keeps it as a
  criterion, not a pass.

### R7 · Reviewer stance, emphasis and restated rules — Obvious

Three edits:

- **code-reviewer's stance.** It opens "adversarially" and "Assume wrong until proven", and later
  says "A second opinion, not a prosecution". Keep the second, and keep the list of what to
  stress.
- **Bold used as emphasis.** About thirty spans across the agents; drop the bold and keep the
  words.
- **wrap-up's "What you never do".** It restates four rules stated earlier in the same file;
  remove the restatements.

- **Audit:** "an anxious prompt produces a cautious, hedging model". Within one context,
  "duplicated rules make the model spend effort reconciling wordings".
- **Ruling:** none.

### R8 · Output caps become outcomes — Likely

Two caps:

- **code-writer's done-record:** "hard cap ~25 lines" becomes "what a later phase needs, no
  more".
- **test-agent's "Run suites `-q`":** this becomes "keep suite output short enough to read".
  The flag collides with a repo's own pytest settings: ANS-434 (2026-12-06) took `-q` out of
  this repo's `addopts` so that an agent's own `-q` still prints the summary line.

- **Audit:** "output caps starve reasoning"; express the goal "without the number".
- **Ruling:** none.

## The skills

### S1 · Stage sessions read small things themselves — Likely

Three passages:

- `plan-slice`: "The session coordinates; it never reads the slice";
- `run-slice`: the same;
- `triage`: "This session never opens application code".

Replace them with the goal: keep your context small over a stage that may run for days. Delegate
a read that is large, such as a bail's logs or the whole slice. Do small ones yourself: a
document's answers, one doc, a few tracker calls.

These passages generate most of the 17 hand-offs: 6 in plan-slice, 7 in run-slice, 3 in triage.
Each starts a fresh Opus session that has to find its way around the slice again, for jobs as
small as one read. `triage` itemises cards "from the dump" anyway, so its delegated card fetch
adds a write-then-read hop.

Price: rewording, and the "A sub-agent …" sentences fall away.

- **Article:** mandatory delegation. Our doc-phase read measured the same thing: "a fresh session
  working from a hand-over brief re-orients regardless".
- **Ruling:** none. Stage sessions are not among the roles any ruling fixes.

### S2 · Triage: one end check instead of spot checks — Likely

Two changes:

- **The spot check.** "Verified on the tracker itself, by spot check, never from the agent's
  report" becomes one query at the end of the run: the batch's cards against the rulings. It
  dates from 0.5.2, with no later incident of a misreported tracker write. Keep the disjoint card
  sets, which prevent a real race.
- **"Stop means stop."** It is said twice; say it once.

- **Article:** checks on finished work, not after every step.
- **Ruling:** none. The triage message format, which is ruled, is untouched.

### S3 · Writing skill: outcomes instead of word counts — Likely

Turn the numbers into the outcomes they stand for:

- **"A heading is about twelve words, and the ruling is whole in about sixty"** becomes "the
  heading and the paragraph under it carry the ruling alone". Keep the evidence as illustration:
  headings averaging 18.7 words were read as walls.
- **"One point to a paragraph, three to a list"** keeps its goal, "structured, never dense", and
  drops the counts.
- **The finding-number tuples on every rule**, such as "(1.1, 1.2, 1.9)", come out of the
  prompt. The loading model cannot follow them, and the operator quotes beside them already
  carry the why.

The skill already says "a cap produces more, not less", so it contradicts its own caps.

- **Audit:** numeric clamps are "re-expressed as audience/outcome framing without the number".
  On history narratives: "state the current rule; drop the archaeology".
- **Ruling:** the skill's own "a rule changes on a read, never on taste". The read here is
  Anthropic's, not one of yours, so this one is yours to wave through or hold.

### S4 · arch-design: the skill does the design — Likely

The chat session has already framed the question and gathered the requirements. It does the
design itself, delegating wide code research under R3's wording.

Today the `arch-design` skill hands the design to the `dev:arch-design` agent, a fixed role that
re-reads what the session already gathered. The skill's five fixed steps become the goal plus
two orderings that matter: requirements before design, and approval before a plan cites it.

- **Article:** fixed roles, fixed process.
- **Ruling:** none.

### S5 · A stage step's command stamps its own progress — Likely

The stage skills must call `progress --ground pending`, then `--ground active` "in a call of its
own", then `debrief.py ground --start/--end`, each at exact points. Make the command that starts
a step stamp it.

Price: small tool changes; several protocol lines leave the skills.

- **Article:** narrow, single-purpose tools.
- **Ruling:** none.

### S6 · AUTHORING.md: a skill is a goal, not a procedure — Likely

AUTHORING.md says a skill contains "the numbered procedure". Make it say:

- what the skill achieves and when it is done;
- numbered steps only where their order is a protocol: exit codes, or files another program
  reads.

It already keeps agent definitions thin. The stage-skill section ("the procedure is the turns")
is protocol and stays.

- **Article:** "Avoid prescribing steps unless their order or completeness matters."
- **Your rule** that conventions for future files go into a skill is met by P1: the `claude-api`
  audit skill is that skill. AUTHORING.md only has to stop contradicting it.

### P1 · Run Anthropic's two audits on both plugins, per model release — Obvious

For each plugin:

- **`/claude-api prompt-audit`** over the agents, skills and contract docs. The target is Opus
  5.5, and Sonnet 5.5 for the three Sonnet roles.
- **`/claude-api harness-audit`** over `plugins/dev/tools/`.

Give the audit the Fieldnotes store as evidence; it is written to use one.

Its provenance step is what this read could only sample: for each rule, which failure on which
model it patched, and whether that failure still reproduces. Test rules dated before Opus 5.5
went live (2026-09-22) first.

Price: two sessions per plugin, and a diff to review.

Needs E1.

## Changes elsewhere

### E1 · settings.json: let your sessions reach the audits — Obvious

The Claude Code binary carries the `claude-api` skill with `prompt-audit` and `harness-audit`.
But `~/.claude/settings.json` sets `"disableBundledSkills": true`, which very likely hides
`/claude-api` from your sessions. `/doctor prompt-audit` may still work, since `/doctor` is
built in.

Turn bundled skills on, or install `claude-api` from anthropics/skills as a plugin. Dispatched
roles keep `CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1` and are unaffected.

### E2 · `~/.claude/orchestration.md`: delegation by worth — Likely

The SessionStart hook's text opens "Delegate jobs to sub-agents; you orchestrate", and it
overrides the harness's calibrated advice: "The Agent tool's advice to do the work yourself does
not hold here."

Keep:
- its economics: your context holds the conversation with the operator, a compaction loses it,
  and a sub-agent's reading is gone when it reports;
- its "quick fix is not a job";
- "send each round back to the agent that built it";
- the model choices.

Drop the override sentence. Put the rest as when delegation pays, in R3's wording.

Loop roles are unaffected: they run with `NO_ORCHESTRATION=1`. Stage sessions started by Pilot
do get it, on top of S1's mandates.

- **Audit:** "Standing delegation mandates … rewrite into 'when delegation pays' … Don't append
  'delegate less' beside the mandate."

### E3 · AIWorkflow `CLAUDE.md` — Likely

Two changes:

- **"Who writes what."** "Code and mechanical work … goes to an Opus sub-agent" is a delegation
  rule by kind of work. Replace it with R3's wording. Keep the prose half, which is about who
  writes the prompts, not delegation.
- **The Commands section.** It carries about thirty lines cataloguing the research readout
  scripts, loaded into every session in this repo. Move the catalogue to a new README beside
  the scripts in `docs/research/tools/`, and leave one line pointing at it for research work.

- **Context-engineering post:** "Avoid stating 'the obvious' things Claude should know by looking
  at … your repo"; "a tree of files that can be loaded at the right time".

### E4 · `~/.claude/CLAUDE.md`: two sections into skills — Likely

"Logs that kubectl no longer has: Elasticsearch" and "Waiting on a Jenkins build and its deploy"
are facts few sessions need. They load into every session on the home, every headless role
included. Move each into a KubeCoderConfig skill whose description triggers on the need: a pod's
past logs, a Jenkins build you caused.

Keep "Fieldnotes" where it is. It is the article's recommended problem-report tool for
unattended runs, and every role already has it.

### E5 · `/etc/claude-code/CLAUDE.md` (KubeCoder) — no change

The template is KubeCoder's `worker/internal/claudemd/templates/CLAUDE.md.tmpl`. It is mostly
facts the model cannot discover, and they render per capability. One line already is the
article: "Never dispatch one to review, verify or double-check your own work." Its "Waiting on
work" section names the early stops to avoid, which the article endorses.

### E6 · KubeCoderConfig skills — Obvious to Likely, one Trial

Obvious:
- **The three digest skills.** `data-modelling`, `jenkins-pipelines` and `modern-app` open with
  "strictly: a … that breaks one of its rules is wrong, whatever else it gets right" — a
  booster. Say plainly that the guide's rules apply.
- **`youtrack-usage` still describes the `Solution Known` lane.** The dev plugin dropped it in
  0.10.10, and nothing in the plugin reads it.
- **`file-editor` agent.** Remove "Follow the prompt carefully." and "Your changes will be
  reviewed after you finish."

Likely:
- **`data-modelling`.**
  - The six-part write-up "in order" and the "options in order, each with a verdict" ladder
    become required for a new model or a design document only.
  - Its description triggers on "a migration", while its own "Not covered" excludes migrations.
- **`kubecoder-env`.** Its description triggers on "running `kc` or `cexec`", which is every
  session; narrow it to changing the environment and cloning an undeclared repo.
- **All 12 descriptions.** They are 60–130-word feature lists that sit in every session's
  context; make each one trigger sentence.
- **`onboard`.** At 615 lines:
  - drop the state-note file ritual;
  - drop the dated toolset snapshots, which break the repo's own "no skill carries a copy of what
    the deployment offers";
  - turn the eight-step runner check into its goal (prove the frontend-to-data path through the
    published URL, and beware a stale instance holding the port);
  - drop the fixed seven-part final report.
- **`pilot-usage`.** Drop the snapshot of `reference.json`'s item kinds and the field-by-field
  lists of files the model can read.
- **`youtrack-usage`.**
  - The 60- and 200-word description caps become "a pointer, not a mirror".
  - The restated slice lifecycle, which the dev plugin owns, goes.

Trial:
- **Shrink the guide digests** in `jenkins-pipelines`, `modern-app` and `data-modelling` to the
  rules a model gets wrong from the reference file, plus an index of rule ids. Today they run
  140 lines of rules in `jenkins-pipelines` alone, and `dev-guides` requires a digest skill per
  guide. This changes your convention, so it is yours to rule.

Each KubeCoderConfig change bumps that plugin's version (its `CLAUDE.md`).

### E7 · The memory index — Obvious

`MEMORY.md`'s "Project state" line is about 10 KB of push and install history, loaded into every
session in this repo. Git and the changelog record all of it. Prune it to what is open: unread
readouts and unruled proposals.

## Kept, and why

- **Effort.** Every Opus role runs at `xhigh`. This is the article's lever, and the setting was
  measured on 2026-10-03. The Opus 5.5 guide's "reserve `xhigh` for measured gains" is met.
- **Deterministic gates and the loop-tail sweep.** "Checks on finished work", the article's
  first rule.
- **Failure-first fix rounds with anchors, blocking findings only.** "Send specific verification
  failures back … and limit retries."
- **The stage boundaries: triage, plan with its asks, run, close-out.** The harness audit keeps a
  fixed step "where a person must decide", and these are where you decide.
- **The test phase, the doc phase and the completion consult.** Each is a check of the finished
  slice, not of intermediate work.
- **The plan review.** It is intermediate, but it is where your questions surface before the
  costly part: 16 of 30 reviews returned questions to you. A re-read on 5.5 of what it found
  that the run would have caught anyway would settle it; no switch is needed.
- **`close_out.py`, `asks.py` and the label-and-table routing.** These are narrow tools, but they
  enforce a boundary Pilot reads, which is the article's own exception. An agent labels and code
  routes, which is what the audit wants deterministic work to look like.
- **`long_run.py`'s chunked waits.** They follow the audit's fire-then-poll pattern, but they
  exist for a measured cache cost: 108 of 118 waits past 300 seconds missed the cache.
- **No turn or token caps.** The article warns against undersized budgets, and we have none.
- **Fieldnotes in every role.** This is the article's problem-report tool, already in place.
- **The named early stops.** The headless wait line, the doc-writer's "a reply with no tool
  call", and "never report `blocked` for having been stopped".
- **Rules repeated across agents.** Each agent is its own session and sees one copy, and the
  audit keeps "working redundancy". These are a maintenance concern, not the article's.
- **Incident archaeology in prompts.** There is almost none: no AIWF ids in any agent or skill,
  and two slice numbers in `wrap-up`.

## How to measure

The article's own instruction is to run evals before and after and compare score and cost. The
audit adds three rules: one change at a time, cost per completed task, and the same model and
week on both sides. We have no offline eval; our eval is live slices read by the labeller, the
cost dashboard and the readout scripts.

- **For the Obvious and Likely batch.** Land it, then compare the first five slices on Opus 5.5
  with the month before. Read:
  - cost per 100 shipped lines;
  - the fix-round rate;
  - test-phase findings and appended phases;
  - exit-4 stops;
  - calls per turn (for R2).

  A regression is read in its transcripts first. If the loss is real, the minimal form of the
  rule comes back, not the old text.
- **For the trials (H4, then H5).** Use a temporary `.aiworkflowrc` switch, removed after the
  readout. Alternate slices, about ten on each side. Read:
  - the same cost measure;
  - defects found later: test-phase findings, close-out entries that are bugs, and fix slices
    filed within two weeks that cite the slice;
  - how often you were stopped.
- **The faster alternative.** Replay the plans of five completed slices from their base commits
  through the trial side on scratch branches. Each pair costs about one slice's spend, and the
  comparison is paired.

Run H4 first, since it is the larger lever. H8 is only considered if H4 and H5 both read at
least neutral on quality.
