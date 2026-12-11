# Prompt audit — the `dev` plugin's prompts after AIWF-289 (0.10.137–0.10.142)

Audit of 2026-12-11, `/claude-api prompt-audit`, read-only: no file in the repository was changed.
This is the systematic pass behind `docs/research/unhobbling-read-2026-12-11.md` (the read). It
reports what the read missed, and where the delivered text falls short of the read's own intent.
What the read already holds (H1–H8, R1–R8, S1–S6, E1–E7, P1, its "Kept" list) is not re-reported.

## Top of the report: what to act on first

1. **The plan-writer is still told to write the task-shape declaration R5 removed** (F1). The
   dispatch prompt in `plan_loop.py` says "Complete the plan per your contract: the task-shape
   declaration (before you investigate), …", while the contract it points at no longer has one.
   Both texts load into one session. This is the one finding that contradicts a delivered item
   outright.
2. **From review round 2, the fix round is told two different sets to fix** (F2). H2's
   `{resolves}` names "the findings this round is funded for … and no other", and the very next
   sentence says "Resolve each blocking finding failure-first". An unfunded blocking Major is
   both "not yours" and "each blocking finding".
3. **Nothing in the house style covers the driver's prompt constants** (F6). Roughly 2,000 lines
   of prompt text in `run_loop.py` and `plan_loop.py` sit outside `docs/AUTHORING.md`'s scope.
   Their "prompts carry only instance data" rule lives only in two code comments. That is how F1
   slipped through R5's sweep.

Counts: 17 findings — **1 high, 6 medium, 10 low** in severity. By group: Group 1 (dated prompt
text) 6, Group 2 (brittle skill and configuration files) 11, Group 3 (tool descriptions) not
applicable, Group 4 (request config) not applicable to the text audited. 13 carry a proposed
hunk; 4 are `flag` items with no hunk.

This audit did not run your code or prompts, so it has not measured what any change does on your project. Test each change before you rely on it.

## Assumptions and limits

- **Project root:** `/work/AIWorkflow` (the working directory). Scope as the request named it:
  `plugins/dev/agents/*.md` except `rebase-agent.md` (being removed: the request said to skip it,
  and the local 0.10.142 commit deletes it from `REQUIRED_AGENTS`), `plugins/dev/skills/*/SKILL.md`,
  the prompt constants of `plugins/dev/tools/run_loop.py` and `plan_loop.py`, and
  `docs/AUTHORING.md`. Contract docs under `plugins/dev/docs/` were read only where a finding
  needed a fact checked.
- **Target models.** Agent definitions and the prompts sent to them: Claude Opus 5.5 at `xhigh`,
  except `test-agent`, `test-fixer` and the prompts sent to them (`TEST_PHASE_PROMPT`,
  `GATE_FIXER_PROMPT`, `FLAKE_FIX_PROMPT`, the push and verdict nudges to the test-agent):
  Claude Sonnet 5.5. Skills: Claude Opus 5.5. Consult prompts (no agent definition): Opus 5.5.
- **No git history.** Every `git` command in this session required an approval that was not
  given, so `git blame`/`git log -S` were not run. Provenance comes from `CHANGELOG-workflow.md`
  and `docs/research/`; where neither records a rule, the finding says so.
- **Working tree.** At the start the tree held uncommitted changes to `run_loop.py`,
  `test_run_loop.py`, `run-loop.md`, `agent-dispatch.md` and `CLAUDE.md` (another session's work,
  presumably). Line numbers are of the working tree as read.
- **Symbolic links:** only `.venv/` entries; nothing in scope passes through one.
- **Searches** used Claude Code's Grep tool (ripgrep) and one shell `grep` over the changelog and
  two research files; the shell's `grep` on some builds skips files the `.gitignore` lists.
- .env files, credential files, private keys, and a coding agent's settings and MCP files are outside this audit, so a prompt or model ID kept in one may not have been checked.
- **What runs today is older than all of this.** This session's own agent listing shows the
  installed `dev` plugin still has `dev:arch-design` and `dev:rebase-agent`, and a code-reviewer
  that "Adversarially reviews": nothing from 0.10.137 on has reached the shared home yet
  (`CLAUDE.md` § Releasing).

## Inventory

- **Agents (8):** `code-writer`, `code-reviewer`, `doc-writer`, `plan-preparer`, `plan-reviewer`,
  `plan-writer`, `test-agent` (Sonnet), `test-fixer` (Sonnet), `wrap-up`.
- **Skills (7):** `arch-design`, `document-format`, `onboard`, `plan-slice`, `run-slice`,
  `triage`, `writing`.
- **`run_loop.py` prompt constants:** `HEADLESS_WAIT_LINE`, `TIMEOUT_LINE`,
  `RESUMED_TIMEOUT_LINE`, `EXECUTOR_PROMPT`, `PHILOSOPHY_LINE`, `CLOSE_OUT_LINE`, `SKILL_LINE`,
  `GATE_WAIVED_NOTE`, `SET_ASIDE_LINE`, `ORIGIN_AHEAD_LINE`, `ORIGIN_TAKEN_LINE`,
  `ORIGIN_TAKEN_MIGRATIONS`, `EXECUTOR_GATE_FIX_PROMPT`, `GATE_MEASUREMENT_LINE`,
  `GATE_FIXER_LINE`, `GATE_COPIED_LINE`, `GATE_FIXER_PROMPT`, `EXECUTOR_REVIEW_FIX_PROMPT`,
  `REFUTATION_TAG`, `OPERATOR_RULING_TAG`, `RUN_ACTION_TAG`, `REVIEW_QUESTION_TAG`,
  `REVIEWER_PROMPT`, `REVIEWER_DELTA_PROMPT`, the `REVIEW_SET_*`/`REVIEW_SECRETS_NOTE`/
  `NEVER_PRINT_NOTE`/`REVIEW_EMPTY_RANGE_NOTE` notes, the `GATE_*_LINE`/`*_SENTENCE` gate
  paragraphs, `REVIEW_BAR`, `reviewer_round_line`, `writer_round_line`, `writer_resolves`,
  `delta_verify`, `GENERATION_BARS`, `GENERATION_RIDER`, `COMPLETION_CONSULT_SITUATION`,
  `PUSH_OWED_BLOCK`, `TEST_OWED_BLOCK`, `COMPLETION_VERDICTS_BLOCK`, `TEST_PRECONDITION_BLOCK`,
  `SWEEP_BLOCK` and its `SWEEP_STANCE_*`/`SWEEP_*_NOTE`/`SWEEP_FLAKE_ROUTE` parts,
  `FLAKE_FIX_PROMPT`, `TEST_PHASE_PROMPT`, `DOC_PHASE_PROMPT`, `DOC_GATE_NUDGE_PROMPT`,
  `STARTS_LINE`, `HOLD_BLOCK`, `PUSH_CHECK_LINE`, `WRAP_UP_PROMPT`, `WRAP_UP_VERIFICATION_LINE`,
  `WRAP_UP_HOLD_BLOCK`, `FIXES_PROMPT`, `PRD_LINE`, `PRD_RULINGS_LINE`, `RULINGS_BLOCK`,
  `PUSH_NUDGE_PROMPT`, `VERDICTS_NUDGE_PROMPT`, `CONSULT_PROMPT`, `PLAN_DOC_NUDGE_PROMPT`,
  `VERDICT_NUDGE_PROMPT`, `LOST_WAIT_PROMPT`, `COMMIT_NUDGE_PROMPT`, `REATTACH_PROMPT`.
- **`plan_loop.py` prompt constants:** `WRITER_INITIAL_PROMPT`, `WRITER_FIX_PROMPT`,
  `FIX_OPENING_*`, `WRITER_RESUME_NOTE`, `REVIEWER_PROMPT`, `OTHER_HOLDS_LINE`,
  `VERDICT_NUDGE_PROMPT`, `HANDBACK_NUDGE_PROMPT`, `COMMIT_NUDGE_PROMPT`, `SCRATCH_NUDGE_PROMPT`.
- **`docs/AUTHORING.md`**, as the guide the prompts are written to.

Checked and clean against the read's intent: H1's timeout and cap lines reach every prompt that
needed them, the doc-gate fix round included (`run_loop.py:14646`, the doc-writer's own timeout);
H3's `COMPLETION_VERDICTS_BLOCK` and `VERDICTS_NUDGE_PROMPT`; R1, R2 (but see F8), R3, R6, R8; S1,
S2, S3, S4, S5; the batching rule is gone from every agent but one sentence (F8).

## Findings, highest confidence first

### F1 — `plan_loop.py:518`: the plan-writer is still asked for the task-shape declaration

- **Severity:** high. **Confidence:** high. **Action:** `rewrite`.
- **Evidence:** `WRITER_INITIAL_PROMPT`: "Complete the plan per your contract: the task-shape
  declaration (before you investigate), the phases (each opening with its `Target:` line), …"
- **Pattern:** Group 2, instructions that contradict each other on the same point (a dispatch
  prompt against the subagent definition it loads with); Group 2, volatile specifics (a claim
  the repository contradicts).
- **Why:** R5 (0.10.138) removed "declare the task shape first" from `plan-writer.md`, the
  plan-reviewer's item that checked it, and `## Task shape` from `plan-template.md` and
  `plan-loop.md`. `plan-writer.md` now says "Spend planning effort in proportion to what slice.md
  leaves open." The prompt still names the declaration as part of "your contract", "before you
  investigate". Opus 5.5 follows instructions literally, and the only place that still asks for
  the declaration is the instance prompt, so the writer will most likely go on writing one. The
  read's own reason for R5 — a reasoning scaffold that causes over-planning — still applies.
- **Provenance:** the declaration dates from 0.4.3 (Opus 5.1; slice 153 spent 34 % of its cost
  planning, per the read's R5). The 0.10.138 changelog entry lists every file R5 touched;
  `plan_loop.py` is not among them. No test asserts the prompt's words (the `## Task shape`
  strings in `test_run_loop.py` and `test_close_out.py` are plan fixtures, which R5 says stay
  readable).

```diff
--- a/plugins/dev/tools/plan_loop.py
+++ b/plugins/dev/tools/plan_loop.py
@@ -515,9 +515,8 @@ WRITER_INITIAL_PROMPT = """\
 
 Read slice.md and plan.md there. plan.md's requirements/rulings section is
 the operator's settled input — keep the operator's words in it verbatim.
-Complete the plan per your contract: the task-shape declaration (before you
-investigate), the phases (each opening with its `Target:` line), ordering
-constraints, not-in-scope, attachments/ only where an executor genuinely
-cannot derive the design, and verification.json's outcome-level acceptance
-criteria.
+Complete the plan per your contract: the phases (each opening with its
+`Target:` line), ordering constraints, not-in-scope, attachments/ only where
+an executor genuinely cannot derive the design, and verification.json's
+outcome-level acceptance criteria.
 {philosophy_line}{skill_line}{close_out_line}
```

### F2 — `run_loop.py:4213`: the review-fix round is told to fix every blocking finding after being told which few

- **Severity:** medium. **Confidence:** high. **Action:** `rewrite`.
- **Evidence:** `EXECUTOR_REVIEW_FIX_PROMPT`: "Read {review_path} and resolve {resolves}. The
  reviewer describes problems; the fix design is yours. Resolve each blocking finding
  failure-first." From round 2, `writer_resolves` fills `{resolves}` with "the findings this
  round is funded for, F2, and no other. The review's other findings merge with the phase as
  they stand, …" (`run_loop.py:4698`).
- **Pattern:** Group 2, instructions that contradict each other (two lines of one prompt).
- **Why:** H2 (0.10.140) made the funded set the driver's rule: from round 2 only an anchored
  Blocker funds a round, "and the round resolves the funded findings alone". The sentence after
  `{resolves}` predates H2 and still says "each blocking finding". A Major tagged blocking that
  the round is not funded for falls under both. A writer that fixes it widens the delta review,
  which `delta_verify` has just told "Round 2's other findings are not yours to verify". That
  undercuts H2's intent.
- **Provenance:** the failure-first paragraph predates 0.10.140; `{resolves}` was added by it
  (changelog 0.10.140, "named by id to the writer and to the next reviewer").

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ -4211,4 +4211,4 @@ EXECUTOR_REVIEW_FIX_PROMPT = """\
 is git diff {merge_base}..HEAD on {branch}{where}). Read {review_path} and
 resolve {resolves}. The reviewer describes problems; the fix design is yours.
-Resolve each blocking finding failure-first. If its anchor is executable — a
+Every finding you resolve is resolved failure-first. If its anchor is executable — a
 failing test, a repro trace, analyzer output — witness the failure before
```

### F3 — `test-agent.md:25-29`: "The flaky-or-pre-existing call has been wrong every time it was made"

- **Severity:** medium. **Confidence:** high. **Action:** `rewrite`. **Target:** Sonnet 5.5.
- **Evidence:** "2. **Never dismiss a failure as flaky or pre-existing.** Treat the suite as
  green before this slice's work — nothing verifies that, so a failure now is a finding. The
  flaky-or-pre-existing call has been wrong every time it was made. Only a measurement places a
  red before the slice: …"
- **Pattern:** Group 2, a claim the repository contradicts; Group 1a, pressure language (an
  absolute with no measured basis); 1c, a prohibition where a positive rule says it.
- **Why:** the plugin itself now treats flakes as real and routes them. The completion consult
  may answer `flake` (`SWEEP_FLAKE_ROUTE`), an unsettled flake "does not block the push"
  (`SWEEP_FLAKE_NOTE`), and test-fixer rule 4 says "Red as often on the base: the red is older
  than the slice". The rule's own next sentence names the measurements that place a red before
  the slice. The heading says "never", and the history line says the call is always wrong. Both
  sit badly with that exception, and Sonnet 5.5 follows rules literally. The working content is
  "a failure is the slice's until a measurement says otherwise". That stays.
- **Provenance:** not in the changelog. It predates the amendment recorded at
  `CHANGELOG-workflow.md:1397` ("the test-agent's 'never flaky or pre-existing' yields to a
  measurement"), which added the exception but kept the history sentence.

```diff
--- a/plugins/dev/agents/test-agent.md
+++ b/plugins/dev/agents/test-agent.md
@@ -25,5 +25,4 @@
-2. **Never dismiss a failure as flaky or pre-existing.** Treat the suite as green before this
-   slice's work — nothing verifies that, so a failure now is a finding. The flaky-or-pre-existing
-   call has been wrong every time it was made. Only a measurement places a red before the slice:
-   the test-fixer's, against the commit before the slice, or a row your dispatch marks an
-   unsettled flake.
+2. **A failure is the slice's until a measurement says otherwise.** Treat the suite as green
+   before this slice's work — nothing verifies that, so a failure now is a finding. Only a
+   measurement places a red before the slice: the test-fixer's, against the commit before the
+   slice, or a row your dispatch marks an unsettled flake.
```

### F4 — `run_loop.py:5392-5393`: the consult is told to add a close-out entry "if in doubt"

- **Severity:** medium. **Confidence:** medium. **Action:** `rewrite`.
- **Evidence:** `CONSULT_PROMPT`: "Out-of-scope findings and sub-bar leftovers go there as
  entries; `list` before you write, add if in doubt."
- **Pattern:** Group 1a, "If in doubt, use [tool]" / "Default to [tool]" (over-triggering).
- **Why:** the line was written for a free-form report, which anyone could add to. Since 0.9.57
  the report is triaged at the source, and `/dev:writing` says "An entry that reports and
  proposes nothing is not written; one that is written says what its author would do." A
  default-to-add on doubt pushes the one session that reconciles the report towards entries
  with no position. Current models over-apply such defaults. What the line is really for — check
  for a duplicate before adding — survives without the doubt clause.
- **Provenance:** 0.5.0, 2026-08-15 (`docs/research/close-out-plan.md:143`, "read it before
  writing; add if in doubt"), on Opus 5.1, before Opus 5.5 went live here.

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ -5392,2 +5392,2 @@ CONSULT_PROMPT = """\
 {close_out_line} Out-of-scope findings and sub-bar leftovers go there as
-entries; `list` before you write, add if in doubt.
+entries; `list` before you write, and add what is not there yet.
```

### F5 — The dev plugin's own descriptions are the feature lists the read's E6 trims elsewhere

- **Severity:** medium. **Confidence:** medium. **Action:** `rewrite` (five hunks, one pattern).
- **Evidence:** the `description` of `plan-slice` (≈ 85 words), `run-slice` (≈ 80), `triage`
  (≈ 150), and of the always-by-name agents `wrap-up` (≈ 70) and `plan-preparer` (≈ 65). Each
  retells the procedure: "has the plan-preparer ground the slice and put its requirements asks,
  registers them, carries the answers into plan.md, launches … detached and waits on it inside
  its turn, registers what the loop asks, and at its end promotes the plan".
- **Pattern:** Group 2, trigger-case enumeration ("descriptions ride in every request"); Group
  3's trigger/behaviour split (the routing sentence stays, the behaviour retold goes).
- **Why:** E6 makes each of KubeCoderConfig's 12 descriptions "one trigger sentence", because
  they "sit in every session's context". The dev plugin's 7 skill descriptions sit in every
  interactive and stage session's skill listing, and its 9 agent descriptions in every session's
  Agent tool listing — this audit's own session included. `docs/AUTHORING.md` already rules the
  same: a description should "Say when to use the skill, not merely what it is", and for an
  agent "always dispatched by name … a one-line role statement is enough". The stage skills
  start from a brief that names them, so their procedure summary routes nothing. `writing` and
  `document-format` are left alone: their "Load it before you write …" clause is the trigger, and
  their length is mostly that clause.
- **Provenance:** each description grew one clause per stage change (S5, the close-out, the
  fallback). The read's E6 never looked at this plugin's own descriptions.

```diff
--- a/plugins/dev/skills/plan-slice/SKILL.md
+++ b/plugins/dev/skills/plan-slice/SKILL.md
@@ -3 +3 @@
-description: The planning of a triaged slice, as a stage Pilot runs — a headless session that has the plan-preparer ground the slice and put its requirements asks, registers them, carries the answers into plan.md, launches ${CLAUDE_PLUGIN_ROOT}/tools/plan_loop.py detached and waits on it inside its turn, registers what the loop asks, and at its end promotes the plan. Started by a work item whose brief opens `/dev:plan-slice <slice>`; without Pilot, the operator starts it the same way and writes the answers into the documents.
+description: The planning of one triaged slice, as a stage Pilot runs headless — grounds it, puts its requirements and the plan loop's questions to the operator as documents, and promotes the finished plan. Started by a work item whose brief opens `/dev:plan-slice <slice>`; without Pilot, the operator starts it the same way and writes the answers into the documents.
```

```diff
--- a/plugins/dev/skills/run-slice/SKILL.md
+++ b/plugins/dev/skills/run-slice/SKILL.md
@@ -3 +3 @@
-description: The run of a planned slice, as a stage Pilot runs — a headless session that launches ${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py detached and waits on it inside its turn, registers what the run asks as documents, carries the answers back into the run, and at the run's end registers the close-out and carries out its answers. Started by a work item whose brief opens `/dev:run-slice <slice>`; without Pilot, the operator starts it the same way and writes the answers into the documents.
+description: The run of one planned slice, as a stage Pilot runs headless — drives run_loop.py to the slice's end, puts what the run asks to the operator as documents, and carries out the close-out's answers. Started by a work item whose brief opens `/dev:run-slice <slice>`; without Pilot, the operator starts it the same way and writes the answers into the documents.
```

```diff
--- a/plugins/dev/skills/triage/SKILL.md
+++ b/plugins/dev/skills/triage/SKILL.md
@@ -3 +3 @@
-description: File a batch of findings, bugs, or requests — read every ask as the operator wrote it, check it against the project's standing decisions, and put the batch to the operator in one chat message (the questions only they can answer first, each with its recommendation; then one line per proposed slice with the cards it files and the slices it must follow; then any other fate, only where an item has one); then record the survivors' asks verbatim as slice folders (slice.md under slices/backlog/NNN_slug/), citing by its id what the project's decision record already holds, the required input to /dev:plan-slice. Runs over the project's pre-filtered batch — or its whole intake queue, or a selection, when the operator names it — in one sitting. Comprehension, questions, and routing only; grounding, design, and planning happen in /dev:plan-slice.
+description: File a batch of findings, bugs or requests as backlog slices — check each ask against the project's standing decisions, put the batch to the operator in one chat message, and record what survives verbatim as slice.md, the input to /dev:plan-slice. Use it over the project's pre-filtered batch, or its whole intake queue or a selection when the operator names it. Comprehension, questions and routing only; grounding, design and planning happen in /dev:plan-slice.
```

```diff
--- a/plugins/dev/agents/wrap-up.md
+++ b/plugins/dev/agents/wrap-up.md
@@ -3 +3 @@
-description: Works through what a slice's close-out report gives the wrap-up — fixes what is decided and safe, one commit per entry; asks for a card where a likely problem is more than it can fix responsibly; gives the labels an author could not; vets what comes to the operator; leaves the rest closed. Runs on Opus. Spawned by the run loop after the doc phase, before the report is rendered for Pilot, and once more, in the fixes pass, for what the operator ruled `fix now`.
+description: Works through what a slice's close-out report gives the wrap-up — fixes what is decided and safe, asks a card or the operator's word for the rest, and vets what comes to the operator. Spawned by the run loop after the doc phase, and again in the fixes pass for what the operator ruled `fix now`.
```

```diff
--- a/plugins/dev/agents/plan-preparer.md
+++ b/plugins/dev/agents/plan-preparer.md
@@ -3 +3 @@
-description: Prepares a triaged slice for its plan loop, for the plan-slice stage — absorbs slice.md and the cards routed to the slice, grounds every claim an ask or the plan rests on, writes grounding.md, seeds plan.md's header, and appends the requirements asks to the slice's asks store for the operator. Runs on Opus at xhigh. Spawned as a sub-agent by the plan-slice session.
+description: Grounds a triaged slice for its plan loop — writes grounding.md and plan.md's seeded header, and appends the requirements asks for the operator. Spawned as a sub-agent by the plan-slice session.
```

(The model and effort stay in each file's frontmatter, which is what the harness reads.)

### F6 — `docs/AUTHORING.md`: the house style does not cover the driver's dispatch prompts

- **Severity:** medium. **Confidence:** medium. **Action:** `add`.
- **Evidence:** AUTHORING.md's scope, line 3: "Rules for writing and maintaining the plugin's
  artifacts: agent definitions, skills, the contract docs, and the `.aiworkflowrc` each project
  provides." The rule the prompts are meant to follow appears only as two code comments:
  `run_loop.py:3956` "Role contracts live in the agent definitions; prompts carry only instance
  data", and `plan_loop.py:507`, which says the same. No doc under `docs/` or `plugins/dev/docs/`
  states it.
- **Pattern:** Group 2, instructions that contradict each other — here a prompt against its
  agent definition (F1). The guide's own rule is that information lives in exactly one place.
- **Why:** the prompt constants are about as much prompt text as all the agent definitions
  together, and they load into the same session as the definition. R5's sweep went through the
  agents, the skills and the contract docs, which is AUTHORING.md's scope, and missed
  `plan_loop.py` (F1). The read's "Kept" list says repeated rules are harmless because "each
  agent is its own session and sees one copy". That holds across agents. It does not hold for a
  definition and the dispatch prompt sent to it, which arrive together (F16). The read's S6 made
  AUTHORING.md stop contradicting the audits. This hunk extends it to the other half of the
  prompt surface.
- **Provenance:** the comment-only rule is older than the plugin rework. AUTHORING.md was last
  revised in 0.10.138 (S6, and the delegation sentence).

```diff
--- a/docs/AUTHORING.md
+++ b/docs/AUTHORING.md
@@ -3,3 +3,4 @@
 Rules for writing and maintaining the plugin's artifacts: agent definitions, skills, the contract
-docs, and the `.aiworkflowrc` each project provides. They exist to prevent duplication, keep
+docs, the driver's dispatch prompts, and the `.aiworkflowrc` each project provides. They exist to
+prevent duplication, keep
 context windows clean, and make drift easy to spot. The mechanics of adopting the plugin are in
@@ -48,2 +49,12 @@
 brief carries, or a ceiling that was measured (the doc-writer's two `Explore` agents).
 
+## Dispatch prompts — instance data, never the contract
+
+The prompt constants in `plugins/dev/tools/run_loop.py` and `plan_loop.py` (`*_PROMPT`,
+`*_LINE`, `*_BLOCK`, `*_SITUATION`, `GENERATION_BARS`) are prompt text like a definition, and
+they reach the same session as the definition they are sent to. They carry the instance: paths,
+the round and its cap, the driver's facts. For the contract they point at the definition and do
+not restate it. A rule in both is read twice in one context, and the copy a later change misses
+contradicts the other. So a change to a role's contract searches these constants too. A consult
+has no definition, so its prompt is its whole protocol.
+
 ## `description` is mandatory — an agent without one silently isn't registered
```

### F7 — Capitals as emphasis survive in the driver prompts that R7 cleared from the agents

- **Severity:** low. **Confidence:** medium. **Action:** `rewrite` (six one-word hunks, one
  pattern).
- **Evidence:** `EXECUTOR_GATE_FIX_PROMPT` "ends at its FIRST failing statement"
  (`run_loop.py:4127`); `DOC_GATE_NUDGE_PROMPT` "the log ends at the FIRST failing statement"
  (`:5161`); `EXECUTOR_REVIEW_FIX_PROMPT` "Findings tagged advisory are NOT yours to fix"
  (`:4223`); `GATE_GREEN_LINE` "The deterministic test gate ran GREEN on this exact commit"
  (`:4442`); `GENERATION_BARS[2]` "append BLOCKING work only" (`:4733`); `HOLD_BLOCK` "pushing
  them is NOT part of this phase" (`:5182`).
- **Pattern:** Group 1a, pressure language: say it at normal volume.
- **Why:** R7 dropped the bold that stressed words inside a sentence "across the agents". These
  capitals reach the same sessions through the dispatch prompt, and R7's reason applies to them
  too: an emphatic prompt makes for a cautious model. The `RED`/`GREEN`/`WAIVED`/`UNRUNNABLE`
  words in the sweep blocks are left alone. They are the labels the rows print
  (`GATE_OUTCOME_LABELS`, `run_loop.py:2645`), not emphasis.
- **Provenance:** not found in the changelog; they predate 0.10.138.

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ -4126,2 +4126,2 @@ EXECUTOR_GATE_FIX_PROMPT = """\
 The gate went red on {red_cmds}; its output is in {gate_log}. Each command is
-fail-fast and terse, so its output ends at its FIRST failing statement — there
+fail-fast and terse, so its output ends at its first failing statement — there
@@ -4223 +4223 @@ EXECUTOR_REVIEW_FIX_PROMPT = """\
-Findings tagged advisory are NOT yours to fix: they stay in the review file
+Findings tagged advisory are not yours to fix: they stay in the review file
@@ -4442 +4442 @@ GATE_GREEN_LINE = """\
-The deterministic test gate ran GREEN on this exact commit ({green_at}):
+The deterministic test gate ran green on this exact commit ({green_at}):
@@ -4732,2 +4732,2 @@ GENERATION_BARS = {
 This is the loop's second follow-up generation of at most {cap}: append
-BLOCKING work only — work without which the slice's acceptance criteria are
+blocking work only — work without which the slice's acceptance criteria are
@@ -5160,2 +5160,2 @@ DOC_GATE_NUDGE_PROMPT = """\
 `kc project lint` + `build` + `test`, output in {gate_log}. The sweep is
-fail-fast, so the log ends at the FIRST failing statement — there may be more
+fail-fast, so the log ends at the first failing statement — there may be more
@@ -5182 +5182 @@ HOLD_BLOCK = """\
-- The plan holds these repos — pushing them is NOT part of this phase, and
+- The plan holds these repos — pushing them is not part of this phase, and
```

### F8 — `code-writer.md:69-70`: the batching rule's last sentence survived R2

- **Severity:** low. **Confidence:** medium. **Action:** `rewrite`.
- **Evidence:** rule 7: "Run your change's tests there — single tests, the linter once,
  collecting every violation and fixing all of them in one message — never the whole gate."
- **Pattern:** Group 1b/1f, output-shaping choreography; the read's R2 (a batching rule).
- **Why:** R2 removed "Batch independent tool calls into one message" from eight agents because
  Opus 5.5 batches unprompted. Its basis, 1.07 calls per turn, was measured on Opus 5.1. This
  clause tells the model how many messages to use for its edits — the same kind of rule. "The
  linter once" is worth keeping: running it per fix is the waste it guards against.
- **Provenance:** "the code-writer runs the linter once itself before handing back" dates from
  0.7.5 (2026-08-20, Opus 5.1). The "one message" clause is not separately recorded.

```diff
--- a/plugins/dev/agents/code-writer.md
+++ b/plugins/dev/agents/code-writer.md
@@ -68,3 +68,3 @@
 7. **The driver gates; you run the tests your change touches.** Your dispatch names what the
-   driver's gate runs. Run your change's tests there — single tests, the linter once,
-   collecting every violation and fixing all of them in one message — never the whole gate. A
+   driver's gate runs. Run your change's tests there — single tests, the linter once — never
+   the whole gate. A
    Playwright run in preview mode serves the build on disk and builds nothing: build the tree
```

### F9 — `plan-reviewer.md:22`: "## What to attack" — R7's stance edit reached only the code-reviewer

- **Severity:** low. **Confidence:** medium. **Action:** `rewrite`.
- **Evidence:** the heading "## What to attack" over the ten review items.
- **Pattern:** Group 1a, pressure language (the reviewer's stance); the read's R7.
- **Why:** R7 dropped the code-reviewer's "adversarially" and "assume wrong until proven",
  because an adversarial stance gives an anxious, over-reporting reviewer. The plan-reviewer
  still frames its whole charter as an attack, though its own text says "Do not manufacture
  findings — a clean plan gets `go`". The items under the heading need no change. "The worst
  defect this review exists to catch" stays: it ranks, and gives its reason.
- **Provenance:** not in the changelog; the heading predates 0.10.138.

```diff
--- a/plugins/dev/agents/plan-reviewer.md
+++ b/plugins/dev/agents/plan-reviewer.md
@@ -22 +22 @@
-## What to attack
+## What to check
```

### F10 — `wrap-up.md:216-218`: one project's record convention named in the portable plugin

- **Severity:** low. **Confidence:** medium. **Action:** `rewrite`.
- **Evidence:** "as the project's own convention for its record says — the spec repo's `README`
  or `CLAUDE.md` says where it keeps one and how; in PilotApp, a `decisions.md` row and the
  passage's `(→ Dnnn)` mark."
- **Pattern:** Group 2, instructions that contradict each other (the agent against the repo
  `CLAUDE.md`'s "Never hardcode a project's names, paths, tracker or tooling into the plugin");
  Group 1c, example over-indexing (a single gold example).
- **Why:** the general route is complete without the example. The operator confirmed it on
  2026-12-01: the record's convention is found through the spec repo's `README` or `CLAUDE.md`.
  A wrap-up on another project gets one concrete shape to match, a `decisions.md` row and a
  `Dnnn` mark, which pulls it towards a convention that project may not have. The read's "Kept"
  covers the two slice numbers used as reasons in `wrap-up`. This is a third PilotApp reference,
  and it prescribes rather than explains.
- **Provenance:** 0.10.115, 2026-12-01 (AIWF-261, from a PilotApp Fieldnotes report).

```diff
--- a/plugins/dev/agents/wrap-up.md
+++ b/plugins/dev/agents/wrap-up.md
@@ -216,4 +216,4 @@
   spec repo, as the project's own convention for its record says — the spec repo's `README` or
-  `CLAUDE.md` says where it keeps one and how; in PilotApp, a `decisions.md` row and the
-  passage's `(→ Dnnn)` mark. The doc phase has already run, so a record change left for later
+  `CLAUDE.md` says where it keeps one and how. The doc phase has already run, so a record change
+  left for later
   leaves the record contradicting the code. One commit per entry, its id in the subject,
```

### F11 — `AUTHORING.md:31-33`: the example bound "run don't read" exists in no agent

- **Severity:** low. **Confidence:** high. **Action:** `rewrite`.
- **Evidence:** "4. **Bounds** — the rules that make it different: "describe the problem never
  the fix", "run don't read", commit discipline, …"
- **Pattern:** Group 2, volatile specifics (an example the repository no longer holds).
- **Why:** no agent in `plugins/dev/agents/` carries "run don't read" (searched). A guide's
  examples are the strongest signal it gives, and this one points whoever writes the next role at
  a rule the plugin has since dropped. "Never weaken a test" is a bound the test-fixer and the
  test-agent both hold today.
- **Provenance:** not in the changelog; template era.

```diff
--- a/docs/AUTHORING.md
+++ b/docs/AUTHORING.md
@@ -31,3 +31,3 @@
-4. **Bounds** — the rules that make it different: "describe the problem never the fix", "run
-   don't read", commit discipline, "never work around an environmental problem → report
-   `blocked`".
+4. **Bounds** — the rules that make it different: "describe the problem never the fix", "never
+   weaken a test", commit discipline, "never work around an environmental problem → report
+   `blocked`".
```

### F12 — `onboard/SKILL.md:121-124`: two agents listed as ones "the plugin provides" are gone

- **Severity:** low. **Confidence:** high. **Action:** `rewrite`.
- **Evidence:** under "Delete (the plugin provides each):" — "the dev agents a pre-plugin copy
  holds — `code-writer`, …, `test-fixer`, `rebase-agent`, `arch-design` — plus the retired
  `plan-briefer`, …"
- **Pattern:** Group 2, volatile specifics (a claim the repository contradicts).
- **Why:** S4 (0.10.138) removed the `arch-design` agent and R4 (0.10.142) the `rebase-agent`.
  Copies of either in a project should still be deleted, so both stay in the list. But the list
  says the plugin provides them, and the skill's own test is "can you name the replacement?". The
  hunk moves them to the retired names and names their replacements. The removals' sweep did not
  reach this list.
- **Provenance:** the list predates 0.10.138; the changelog entries for S4 and R4 do not name
  `onboard`.

```diff
--- a/plugins/dev/skills/onboard/SKILL.md
+++ b/plugins/dev/skills/onboard/SKILL.md
@@ -121,4 +121,5 @@
 - the dev agents a pre-plugin copy holds — `code-writer`, `code-reviewer`, `doc-writer`,
-  `plan-writer`, `plan-reviewer`, `test-agent`, `test-fixer`, `rebase-agent`, `arch-design` — plus
-  the retired `plan-briefer`, `plan-scribe`, `slice-grounder`, `slice-verifier` and an older
-  `code-tester`, likewise at every `.claude`;
+  `plan-writer`, `plan-reviewer`, `test-agent`, `test-fixer` — plus the retired `rebase-agent`
+  (the test-agent rebases itself), `arch-design` (the `/dev:arch-design` skill designs),
+  `plan-briefer`, `plan-scribe`, `slice-grounder`, `slice-verifier` and an older `code-tester`,
+  likewise at every `.claude`;
```

### F13 — `run_loop.py:4753`: "Judge honestly" in the completion consult's situation

- **Severity:** low. **Confidence:** medium. **Action:** `remove` (the word).
- **Evidence:** `COMPLETION_CONSULT_SITUATION`: "Every phase of the plan is stamped done. Judge
  honestly, against both the plan and the repo: does the plan describe outstanding work?"
- **Pattern:** Group 1c, padding (a generic virtue); Group 1a, a booster.
- **Why:** the next sentences say what an honest judgment checks: a criterion with no work to
  point at, a done-record that admits a leftover, an undelivered ruling, a dangling dependency.
  The adverb adds no check, and a booster pushes towards caution — here, appending phases. Effort
  is the lever for shallow reasoning, and it is already `xhigh` by ruling.
- **Provenance:** not found in the changelog.

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ -4753,2 +4753,2 @@ COMPLETION_CONSULT_SITUATION = """\
-Every phase of the plan is stamped done. Judge honestly, against both the
-plan and the repo: does the plan describe outstanding work? Signals worth
+Every phase of the plan is stamped done. Judge against both the plan and
+the repo: does the plan describe outstanding work? Signals worth
```

### F14 — `run_loop.py:4745-4746` (flag): "keep gofmt honest where the change is Go"

- **Severity:** low. **Confidence:** low. **Action:** `flag`, no hunk.
- **Evidence:** `GENERATION_RIDER`: "Fix it in this session: make the edit, keep gofmt honest
  where the change is Go, and commit to the checked-out branch."
- **Pattern:** Group 2, the recency trap (one project's stumble as a rule); volatile specifics.
- **Why:** this is a language-specific hint in a prompt that goes to every project. The next
  sentence already says the driver's lint, build and test sweep re-runs on the commit, and it
  catches a gofmt red in any Go project. The changelog does not record the incident behind the
  hint. If no Go project has an unformatted residue commit on record, the clause can go. If one
  does, "format it as the project's linter expects" covers every language.

### F15 — `code-writer.md:18-44` (flag): rule 1 has grown by patch accretion

- **Severity:** medium. **Confidence:** low. **Action:** `flag`, no hunk.
- **Evidence:** rule 1, "Work your phase only; nothing else", runs to 27 lines. It holds the
  scope rule, all four close-out verbs, labels, the writing skill, "follow the project's
  patterns", the secret exception and the flaky-red exception. The flaky-red exception branches
  again into a spec-side fix and an appended phase with its id rules. One sentence: "The one the
  driver's re-gate passes it enters itself; one that reached your fix round stands in your
  phase's gate, so it is the slice's to fix."
- **Pattern:** Group 1d, patch accretion ("many narrow conditionals, each traceable to one
  incident").
- **Why:** this is the most-read rule of the role that runs most often, and its two exceptions
  ("What must not be pushed is the exception … is the other") are hard to find inside it. The
  fix is structural: move the two must-fix-in-this-phase exceptions into a rule of their own,
  and say once why each overrides the scope rule. That is a rewrite of the writer's central rule.
  It should be measured on its own, not folded into a batch, so no hunk is proposed.
- **Provenance:** the secret exception follows DHCPApp slice 001's B3 (`run_loop.py:4788`
  comment); the flaky-red exception's fix-round branch is recorded at
  `CHANGELOG-workflow.md:1395`.

### F16 — Dispatch prompts restate the contract their definition already states (flag)

- **Severity:** low. **Confidence:** low. **Action:** `flag`, no hunk.
- **Evidence:** `EXECUTOR_PROMPT`'s "When done" list (`run_loop.py:3975-3985`) against
  `code-writer.md` rules 2 and 11. `REVIEWER_PROMPT` "Judge outcomes, not approach. The slice
  spans multiple phases — only this phase's scope is under review; …" (`:4302-4304`) against
  `code-reviewer.md:12-19`. `GATE_GREEN_LINE` "Do not re-run … to confirm it. Targeted runs
  remain yours …" (`:4445-4449`) against `code-reviewer.md` rule 8. `DOC_PHASE_PROMPT`'s
  description of the diff file (`:5107-5117`) against `doc-writer.md` rule 1, nearly word for
  word. "The repo is truth for current state, the plan for intent" appears in both
  `EXECUTOR_PROMPT` and `code-writer.md:9`.
- **Pattern:** Group 2, duplicated rules within one context (keep-list item 8 protects them
  while they agree).
- **Why:** the copies agree today, so no deletion is proposed. They are worth flagging because
  the read's "Kept" premise — "each agent is its own session and sees one copy" — does not hold
  for a definition and its dispatch prompt. They load into one context, and F1 is what happens
  when one copy is updated and the other is not. F6's AUTHORING section is the forward fix.
  Trimming the prompts to instance data is the clean-up, best done the next time each prompt is
  touched.

### F17 — `onboard/SKILL.md` (flag): the one skill S6 did not reach

- **Severity:** low. **Confidence:** low. **Action:** `flag`, no hunk.
- **Evidence:** "## Procedure" with seven numbered steps. Only some of their order is protocol:
  step 1's "Inventory — report before you touch anything", 2b's archive-before-delete, and step
  7's "Finish" (preflight green). Steps 3 to 6 — the manifest, `.aiworkflowrc`, the spec repo,
  the tracker — do not depend on each other's order. Step 2b also rests on a fact that will date:
  the quality capability is "retired pending a rebuild of the tool".
- **Pattern:** Group 1c, step-by-step choreography; Group 2, time-sensitive content.
- **Why:** S6 rewrote AUTHORING.md to "a skill is a goal, not a procedure; steps are numbered
  only where their order is a protocol", and S4 applied it to `arch-design`. `onboard` (396
  lines, interactive, rarely run) already opens on its goal — "Done means one thing: …
  `preflight.py --for run` exits 0" — so the cost of leaving it is small. It is flagged for the
  next onboarding rather than proposed as a diff. Whether 2b's rebuild is still pending is the
  operator's to say; if it was dropped, 2b goes.

## Not findings, checked on purpose

- **The delegation sentence in eight files** is the read's R3, repeated across roles by design.
  AUTHORING.md names the exception itself ("the same wherever it stands").
- **The writing skill's numbers** (18.7 words, 77 %, 35 of 41) are evidence and illustration
  under S3, not counts to meet.
- **Triage's "about ten to twelve" phases, fourteen the ceiling** is a value measured on 81 Opus
  5.5 slices (0.9.147, `docs/research/phase-count-read-2026-10-27.md`): context, kept.
- **The plan-reviewer's "put to the operator only what is worth their time" and "leanness
  findings matter only where …"** read as severity filters. They are covered by the settled
  ruling "No catch-rate or reviewer-recall work".
- **Approval gates** — triage's "no item is ever closed by machine judgment alone", arch-design's
  approval before a plan cites it, onboard's stops and the archive-first rule — were set by a
  person on purpose: kept.
- **`HEADLESS_WAIT_LINE`, the doc-writer's no-tool-call wait, and `REATTACH_PROMPT`'s "never
  report `blocked` for having been stopped"** are the read's kept early-stop lines.

## Next step

The driver is agent-loop code. `/claude-api harness-audit` over `plugins/dev/tools/` (the read's
P1) covers what this prompt audit does not: session rotation, the injected nudges, and how tool
results come back.
