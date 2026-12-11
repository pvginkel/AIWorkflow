# Harness audit — the `dev` plugin's drivers, against Opus 5.5 and Sonnet 5.5

2026-12-11. `/claude-api harness-audit`, run read-only after the unhobbling read
(`docs/research/unhobbling-read-2026-12-11.md`) and the batch that delivered its H1–H3 and R/S items
(0.10.137–0.10.142). Nothing in the repository was changed and no loop was run.

## Act on these first

1. **The test-agent still has every operator MCP server, and the fleet tools.** It is the one role
   spawned without `--strict-mcp-config` and `--disable-fleet-admin`. The only reason given is
   Jenkins, and `ROLE_MCP_SERVERS` has been able to give a role Jenkins alone since AIWF-131. In a
   `fleetAdmin` environment, a Sonnet session can therefore reach other environments' lifecycle
   operations, the tracker, Pilot and a broadcast channel. Nothing structural stops it. The fix is
   two constants (finding 1).
2. **The push nudge asks for a push job under a 15-minute turn.** It asks the test-agent to rebase,
   re-run the gate, push, wait for the CI build and redo invalidated live checks, all under
   `NUDGE_TIMEOUT`. Today's batch fixed the identical defect in the doc gate's fix round (0.10.137).
   It also made the rebase the test-agent's own (0.10.138/0.10.142). The fix is one argument
   (finding 2).
3. **Nudges resume a session without `--agent`, `--model` or `--reasoning-effort`, in both
   loops.** Every other resume (reattach, recovery) passes all three. The repo does not record
   whether kc restores them on `--resume`. If kc does not, every nudge runs on the home's default
   model and effort, without the role's definition. Each one also rewrites the whole cache. Since
   today that covers three real-work turns: the doc gate's 2-hour fix, the verdict check and the
   push nudge. The fix is one transcript check, then three lines per loop (finding 3).

## Scope and assumptions

- **Project root:** `/work/AIWorkflow`.
- **Scope:** the drivers under `plugins/dev/tools/`, above all `run_loop.py` and `plan_loop.py`,
  with `preflight.py`, `asks.py`, `close_out.py`, `long_run.py` and `debrief.py` where they shape
  what a role may do or is told.
- **How it was read:** the contract docs first (`run-loop.md`, `plan-loop.md`,
  `agent-dispatch.md`, `runner-state.md`), then each finding confirmed in the code by search.
  `run_loop.py` was not read end to end.
- **State audited:** the working tree as found, including changes not yet committed when the
  session began.
- **Target models:**
  - Claude Opus 5.5 at `xhigh` for code-writer, code-reviewer, doc-writer, wrap-up, every
    consult, plan-writer and plan-reviewer;
  - Claude Sonnet 5.5 for test-agent and test-fixer, with effort unset, so Claude Code's default
    applies.

  `--model opus` and `--model sonnet` are assumed to resolve to these. Per-model facts come from
  the claude-api skill's `shared/model-migration.md` (Opus 5.5 and Sonnet 5.5 sections, and the
  Opus 5 behavioral shifts the Opus 5.5 section points back to).
- **The harness shape.** It does not call the Messages API itself. Every role is a headless Claude
  Code session driven through `kc session`. So `thinking`, `max_tokens`, `tool_choice`, history
  construction and compaction belong to Claude Code, and the audit's API-level rows apply only
  where the drivers choose a session's flags, prompts, timeouts or resumes. No non-Anthropic
  provider appears.
- **Not findings, by the operator's standing rulings** (repo `CLAUDE.md`):
  - model and effort per role (including the Sonnet roles' unset effort);
  - no compaction or turn and token caps;
  - fix rounds on blocking findings only;
  - the doc phase's shape;
  - the close-out's triage at the source;
  - the shared-repo worktree rule;
  - the rest of that list.
- **Not re-reported:** what the unhobbling read already holds: H1–H3 (delivered), H4 (trial),
  H5–H8, R1–R8, S1–S6, and its "Kept, and why" list (deterministic gates, failure-first rounds,
  the stage boundaries, the test, doc and completion-consult checks, the plan review, the narrow
  CLIs, `long_run.py`'s chunked waits, Fieldnotes, the named early stops).
- **Git history was skipped.** The guide's git commands (`git -c … blame/log`) needed an approval
  this session did not get. Provenance comes from `CHANGELOG-workflow.md`, the contract docs and
  code comments. Where none records a mechanism's origin, its provenance says "unknown — lookup
  skipped".
- **No logs or transcripts were read.** The repository keeps none (transcripts live under
  `~/.claude/projects/`, run records in the projects' spec repos), and the request named none.
  Usage accounting exists outside the drivers (the labeller and Pilot's cost dashboard), so
  "No token accounting" is not a finding. Several `measure` findings below are readouts over
  that data.
- Env, credential and key files, coding agents' settings files and MCP server entries were not
  audited, and any search match in them was discarded, so check any setting or model ID kept
  only there.
- **Prompt text is `prompt-audit`'s.** That audit covers the wording of the prompts; this one
  covers the harness. One handover for it is at the end.

## Counts

| | High | Medium | Low | Total |
|---|---|---|---|---|
| By severity | 2 | 7 | 2 | 11 |

| Group (harness-audit guide) | Findings |
|---|---|
| H1 — guards the target no longer needs | 1 (8) |
| H2 — per-model settings | 1 (9) |
| H3 — mechanics that break on newer models | 4 (1, 2, 6, 7) |
| H4 — problems that do not depend on the model | 4 (3, 4, 5, 10) |
| prompt-audit Group 4 — request config and architecture | 1 (11) |
| Worth adding: report a broken task | 0 — Fieldnotes is in every role |
| Worth adding: date and elapsed time | 0 — not needed: cost and quality are the measure, not latency |

Confidence: High 2 (1, 2), Medium 7 (3–9), Low 2 (10, 11).

## Inventory

- **The loop.**
  - The run loop's phase queue re-parsed per iteration: code-writer → driver gate → review
    rounds → merge → stamp, then sweep, completion consult, test phase and doc phase.
  - The plan loop: one write pass and one review pass.
  - Stop paths: verdict files and exits 3, 4 and 7.
- **Limits.**
  - Session timeouts: `TIMEOUTS` in both loops, `NUDGE_TIMEOUT` 900 s in both, `GATE_TIMEOUT`
    3600 s, `SETUP_TIMEOUT` 900 s, `SPEC_PUSH_TIMEOUT` 120 s, `DEVLOCK_MAX_WAIT` 4 h.
  - Caps: `GATE_FIX_CAP` 3, `REVIEW_ROUND_CAP` 3, `GENERATION_CAP` 2, `PUSH_NUDGE_CAP` 2,
    `LOST_WAIT_CAP` 2.
  - Every limit is shown to the role it binds since 0.10.137 (`timeout_line`, the round lines),
    except `LOST_WAIT_CAP`, deliberately.
- **Outcomes outside the work.**
  - The account session limit: `SESSION_LIMIT_*`, a sleep and then a redispatch.
  - Pilot's halt: `HALT_FILE`, exit 7.
  - The harness's swallowed nudge: `swallowed_nudge`, retried once or recovered.
  - A classifier refusal: not detected.
- **Tools.**
  - Claude Code built-ins.
  - Strict roles: `--strict-mcp-config` plus the promoted `fieldnotes`, `gitblit` and
    `kubecoder-worker`, with `jenkins` for the wrap-up.
  - The test-agent: every operator server, and no `--disable-fleet-admin`.
  - `--disable-slash-commands` for every role.
  - The narrow CLIs `close_out.py`, `asks.py`, `debrief.py` and `long_run.py` (kept).
  - Redacted diff files for Secret-bearing ranges.
- **Context.**
  - A fresh session per round, with the phase digest.
  - `FORCE_PROMPT_CACHING_5M`, and the prefix trim (`SPAWN_ENV`, `SPAWN_FLAGS`).
  - No compaction settings: Claude Code's defaults, per the ruling.
- **Sub-agents and review stages.**
  - Driver-dispatched: the code-reviewer per phase plus delta rounds, the plan-reviewer once,
    the completion consult (bare), the test-agent, the doc-writer and the wrap-up (plus the
    fixes pass).
  - The test-fixer, dispatched by the driver on every red phase gate and on a sweep flake.
  - Nested delegation by worth (R3).
- **Injected text.**
  - `HEADLESS_WAIT_LINE` opens every fresh session.
  - `TIMEOUT_LINE` or `RESUMED_TIMEOUT_LINE` closes every send.
  - The nudge prompts: verdict, commit, push, doc gate, verdicts, plan doc, lost wait, reattach.
  - `GENERATION_BARS`.
  - No date and no clock.
- **Request settings.** `--model` and `--reasoning-effort` from `MODELS` on every fresh dispatch
  and every reattach or recovery, but not on a nudge (finding 3). Thinking, `max_tokens` and
  retries are Claude Code's.
- **Start and resume.**
  - At start: preflight, the plugin-version check, tool and service checks, the pre-run action
    checks, `kc project setup` per Target repo, and the promoted-MCP file (atomic, identical
    rewrites).
  - On resume: a dead round's set-aside and reset (`r<N>-2` on collision), reattach with
    `REATTACH_PROMPT`, and `_report_bailouts` (idempotent via `reported`).

Everything in the start and resume list is safe to repeat.

## Findings

Ordered by confidence, then severity. "Cost today" quotes a number only where the docs or the
changelog give one.

---

### 1. The test-agent keeps every operator MCP server and, in a `fleetAdmin` environment, the fleet tools

- **Severity:** High. **Confidence:** High. **Action:** `rewrite` (an `add` of a structural
  boundary). **Tag:** none.
- **Where:** `run_loop.py`: `MCP_ROLES = frozenset({"test-agent"})` (l. 450),
  `ROLE_MCP_SERVERS` (l. 472), `spawn_flags` (l. 590). The prose is in `agent-dispatch.md`
  § Spawning ("`--strict-mcp-config` on every one but the test-agent's").
- **Mechanism.**
  - Every role but the test-agent gets `--strict-mcp-config --disable-fleet-admin` and a config
    holding only `fieldnotes`, `gitblit` and `kubecoder-worker`; the wrap-up also gets `jenkins`.
  - The test-agent gets neither flag. It loads every user-level server in `~/.claude.json`,
    which on this home includes write access to the tracker, Pilot and a broadcast channel.
  - kc prepends the fleet adapter's registration as an `--mcp-config` in a `fleetAdmin`
    environment, so the test-agent also gets fleet operations over other environments.
  - Its sub-agents, the test-fixer among them, inherit all of it.
- **Rule:** H3, "A security guardrail that relies on the model not doing something". Also H1,
  "Every tool loaded in every session" (server instructions ride the prefix).
- **Assumption:** the test-agent needs the operator's full server set to drive CI.
- **Tuned for:** no model. It is a configuration choice that predates AIWF-131.
- **Provenance.**
  - The exception's only stated reason is Jenkins ("a server the operator's config names and the
    plugin cannot", `agent-dispatch.md`).
  - 0.10.40 (2026-11-04) added `--disable-fleet-admin` to the strict roles because "no role's
    contract reaches other environments". Its entry says "The test-agent is unchanged".
  - AIWF-131 then added `ROLE_MCP_SERVERS`, which names `jenkins` for a role. That removes the
    stated reason.
  - `agent-dispatch.md` calls the operator's servers "a reach no role's contract ever gave it".
    The test-agent has exactly that reach.
- **Cost today.** No number for the exposure. On the prefix, the strict trim with the env vars
  took ≈ 7–8 k tokens off every turn of the other roles (measured 2026-08-23,
  `agent-dispatch.md`). The test-agent still pays the MCP share of that.
- **Change.** Give the test-agent `jenkins` the way the wrap-up has it, and spawn it strict: hunk
  A. Before landing:
  - Check each onboarded project's `test_phase.strategy` doc for any other MCP server it names.
    A server one names goes into the test-agent's entry, not back to the full set.
  - Update `agent-dispatch.md` § Spawning and the suites that assert the test-agent's flags.
  - `MCP_ROLES` is a public module-level name, so the hunk empties it rather than deleting it.
    Removing it is the owner's call.

### 2. The push nudge is a push job run under the nudge's 15 minutes

- **Severity:** High. **Confidence:** High. **Action:** `rewrite`.
- **Where:**
  - `run_loop.py` `_assert_pushed`, around l. 13964: `self._nudge(PUSH_NUDGE_PROMPT…, "test-agent")`
    takes the default `timeout=NUDGE_TIMEOUT` (900 s, l. 298).
  - `PUSH_NUDGE_PROMPT` (l. 5352).
  - `_nudge`'s docstring ("NUDGE_TIMEOUT unless the caller's nudge is real work: the doc gate's
    fix round…").
- **Mechanism.**
  - The prompt says: "Push what is owed … wait for the CI build it names, and redo any live check
    the push invalidates … A commit this makes — a rebase's, a fix's …".
  - Since 0.10.116 the test-agent pushes after a rebase only on a gate it ran itself. Since
    0.10.138/0.10.142 it does the rebase itself.
  - A gate alone takes 3–12 minutes (`run-loop.md`). A CI wait is why the test-agent's own
    timeout is 4 hours.
  - The turn is cut at 15 minutes, and the session is told so ("This turn is stopped 15 minutes
    after it starts"). A cut nudge logs "nudge timed out", the second nudge follows, and then
    the run bails `unpushed`, possibly with a rebase left mid-way.
- **Rule:** H3 cap and timeout row (a timeout sized for a reminder applied to real work). Also
  H4, "What the model is told differs from what the harness does": asked to wait for CI, given
  15 minutes.
- **Assumption:** a nudge repairs a protocol slip in a few minutes.
- **Tuned for:** no model. `NUDGE_TIMEOUT` predates the changelog's records (unknown — lookup
  skipped). It was right for verdict and commit nudges.
- **Provenance and the read.** This is the read's own H1 defect class. 0.10.137 found the doc
  gate's fix round "ran under the nudge's 15 minutes although it is a fix job" and moved it to
  the doc-writer's 2 hours. The push nudge has the same shape and was left. R4 then made the
  rebase part of it.
- **Cost today.** No number. A cut push nudge costs an operator stop (`unpushed`) and a resumed
  test phase. `run-loop.md` records what an `unpushed` bail led to once: the run session pushed
  38 s later and crash-looped prd.
- **Change.** Run the push nudge under the test-agent's own timeout, as the doc gate's fix runs
  under the doc-writer's: hunk B. Update `_nudge`'s docstring, `agent-dispatch.md` § Timeouts
  (which lists the doc gate's fix as the one nudge on a role's timeout) and the test that pins
  nudge timeouts.

---

### 3. A nudge resumes the session without `--agent`, `--model` or `--reasoning-effort`

- **Severity:** Medium; High if kc does not restore them. **Confidence:** Medium.
  **Action:** `rewrite`. Mechanical if kc already restores the three, behavioral if it does not.
- **Where:**
  - `run_loop.py` `_nudge` (l. 8392–8443) and `plan_loop.py` `_nudge` (l. 1048–1064). Both call
    `run_kc_session(…, resume_session=session_id, extra_env=SPAWN_ENV, flags=spawn_flags(role))`
    with no `agent`, `model` or `effort`.
  - Compare `_dispatch_rounds` (l. 8576, 8621–8628). Every reattach and recovery resume passes
    all three, under its docstring "Model and effort come from the MODELS config, passed
    explicitly on every dispatch".
- **Mechanism.**
  - `create-headless --resume ID` with no `--agent`, `--model` or `--reasoning-effort`.
  - If kc does not carry them over from the original session, a nudged session runs on the
    home's default model and effort, under Claude Code's default system prompt instead of the
    role definition.
  - That breaks the cached prefix: a full cache write, and a model switch is a cache miss by
    definition. On Opus 5.5 and Sonnet 5.5 a changed system prompt also fails the
    preserved-thinking prefix check on the replayed thinking blocks.
  - The repo's intent is plainly prefix identity. `_nudge`: "the resume carries the same spawn
    flags (a differing prefix would miss the cache)". `agent-dispatch.md`: "a nudge resumes with
    the role's own flags". Only the pass-through flags were carried.
- **Rule:** H4 cache-breaking habits ("a model switched mid-conversation"). Also H3 history edits
  (a system-prompt change mid-session).
- **Assumption:** kc restores a session's agent, model and effort on `--resume`. The repo does
  not record that. The 0.7.x note "effort is fixed within a session" is said of reattaches, which
  pass the flags anyway.
- **Tuned for:** unknown — lookup skipped.
- **Why it matters more since today.**
  - 0.10.137 runs the doc gate's fix round, a 2-hour fix job, through `_nudge`.
  - 0.10.141's verdict check nudges "under the role's own timeout, since recording a verdict can
    mean verifying the criterion".
  - The push nudge (finding 2) is a rebase, gate and push job.
  - All three are real work, done in a session that may lack its definition and its effort.
- **Cost today.** At a gate's median context of 218 k tokens (`agent-dispatch.md`), a full write
  at Opus 5.5's 5-minute rate ($5/MTok) is ≈ $1.09 per nudge, against ≈ $0.04 to read it.
- **How to confirm.** Read one nudged session's transcript with `turn_profile`, which records
  `model`, `effort` and the cache write per turn. Compare the nudge turn's `model` and `effort`
  with the first turn's, and check its first request's cache write.
- **Change.** Pass the role's agent, model and effort on every nudge, as `_dispatch_rounds` does:
  hunk C. If the transcript shows a mismatch,
  `/claude-api preserved-thinking-migration` is the sub-command that measures what the changed
  prefix dropped. This audit did not run it.

### 4. A classifier refusal is nudged with the same prompt, then recorded as `blocked`

- **Severity:** Medium. **Confidence:** Medium. **Action:** `add`.
- **Where:**
  - `run_loop.py` `_dispatch_rounds` (l. 8663–8706). The response is read only for the
    session-limit notice (`session_limit_notice`) and the harness no-op (`swallowed_nudge`).
  - `_rule_on_round` turns a missing verdict into `blocked` after the nudges.
  - The plan loop has the same gap.
- **Mechanism.**
  - A session whose model turn ends on `stop_reason: "refusal"` writes no verdict.
  - The driver then sends the verdict nudge (same request, same context, likely the same
    decline) and the commit nudge, and rules the round `blocked`. The bail's details carry no
    reason.
  - Nothing tells the operator that a classifier, not the work, stopped the run. Nothing tells
    which category it was.
- **Rule:** the guide's Step 1 loop inventory ("what happens … on `stop_reason: "refusal"`"),
  and H4, "a failure that looks like" another outcome.
- **Assumption:** a session without a verdict slipped on the protocol.
- **Tuned for:** no model. It is a missing piece.
- **Why now.** The target sections make refusal handling a [BLOCKS] item:
  - Opus 5.5 adds `bio` to `cyber` and `reasoning_extraction`.
  - Sonnet 5.5 declines in five categories.

  The plugin runs on security-adjacent repos (secret rotation, cluster and Ansible work), where
  `cyber` is the likely one.
- **Cost today.** No number. Each refusal costs two nudges into the same wall and a `blocked`
  stop whose diagnosis starts from nothing.
- **Change.** Read the session's transcript, which `_transcript_path` already locates and whose
  assistant records carry `message.stop_reason` (`turn_profile.py` reads it). On a decline,
  record a `refusal` row, skip the same-prompt nudges, and bail with the category: hunk D, a
  sketch.
  - A complete change also touches `runner-state.md`'s bail reasons, the labeller's vocabulary
    (with its version bump), the asks rendering if it becomes an operator stop, and the suites.
  - First confirm on one declined transcript how Claude Code records a refusal: a real assistant
    message with `stop_reason: "refusal"`, or a `<synthetic>` message.

### 5. A session cut by the account's usage limit is redispatched fresh, onto its own leftovers, untold

- **Severity:** Medium. **Confidence:** Medium. **Action:** `rewrite`.
- **Where:**
  - `run_loop.py` `_dispatch_rounds` (l. 8663–8676) and the loop-tail dispatch (l. 15454–15466):
    `self._wait_out_session_limit(notice, label); continue`.
  - The next pass sends the same `prompt` with the same `resume_session`, which is `None` for a
    fresh round.
  - `SESSION_LIMIT_RE` (l. 610), and `agent-dispatch.md` § Account session limits.
- **Mechanism.**
  - The design rests on "a session killed by it surfaces that notice as its whole output instead
    of doing any work". A usage window can also close mid-turn, after an hour of edits.
  - Pilot's halt is checked only at safe points, so a running turn runs on into the limit.
  - The redispatch starts a new session with the original prompt, in a tree that may hold the
    cut session's uncommitted edits or commits. Nothing tells it so.
  - The crash path treats the same situation carefully: set-aside, reset, the
    `SET_ASIDE_LINE`, or a reattach with `REATTACH_PROMPT`, whose text already names a "quota
    stop".
- **Rule:** H4, "an event the harness handles alone (interrupt, wait, limit, restart) and never
  tells the model". Also H4's resume row: the work on disk is overwritten or duplicated blind.
- **Assumption:** a session-limit stop happens before any work.
- **Tuned for:** unknown — lookup skipped. The handling predates the changelog's records. 0.10.3
  (2026-10-30) added the halt that shortens the wait, not the redispatch.
- **Cost today.** No number. It is visible in the run records: a `session_limit` history row with
  a long `duration_s` is a session cut mid-work.
- **Change.** Where the round heard a session id, resume that session after the wait with a
  prompt that says what happened, as the interrupt path does: hunk E, a sketch. The resume pays
  one cache write of the context, as a reattach does, and keeps the work. Count first: the
  share of `session_limit` rows over, say, 60 s.

### 6. The completion consult's 30 minutes were set for a judgment; since 0.10.141 it also verifies every criterion

- **Severity:** Medium. **Confidence:** Medium. **Action:** `measure`.
- **Where:** `TIMEOUTS["consult"] = 1800` (`run_loop.py` l. 290), `COMPLETION_VERDICTS_BLOCK`
  (l. 4833), and `_assert_verdicts`, whose nudge runs under the same 1800 s.
- **Mechanism.**
  - The consult was a bare session that judged whether the plan describes outstanding work.
  - In a project with the test phase off, it now also gives every criterion a verdict with
    evidence ("a path and the line quoted, or a command and what it printed").
  - It also reconciles the close-out report, fixes mechanical residue, and judges the owed-before
    blocks. Its limit stayed.
  - A consult timeout is a bail.
- **Rule:** H3 timeout row (a limit sized for a smaller job than the one now run under it).
- **Tuned for:** unknown — lookup skipped. The limit predates the changelog's records.
- **Short of the read's intent.** H3 moved verification onto the consult "where the test phase
  is off" without re-sizing its limit.
- **Cost today.** The consults were about 4 % of a slice's spend (Opus 5.1, `measurement.md`).
  No duration data is on record.
- **Measure.** On no-test-phase projects since 0.10.141, read from the run records:
  - consult durations against criteria count;
  - `timeout` bails at the consult;
  - the verdict-check nudges.

  Add this to AIWF-299's readout. The audit gives the limit no new value.

### 7. The timeouts and caps carry no measurement on Opus 5.5 or Sonnet 5.5

- **Severity:** Medium. **Confidence:** Medium. **Action:** `measure`.
- **Where and provenance:**

  | Value | Where | Provenance |
  |---|---|---|
  | code-writer 7200 s, code-reviewer 3600, consult 1800, test-agent 14400, test-fixer 3600, doc-writer 7200, wrap-up 7200 | `run_loop.py` `TIMEOUTS` | unknown — lookup skipped; one code-writer hit 7200 s on Opus 5.5 (SecretRotator 051 P12, 2026-10-14, AIWF-58) |
  | plan-writer 7200 s, plan-reviewer 3600 | `plan_loop.py` `TIMEOUTS` | unknown — lookup skipped |
  | nudge 900 s, both loops | `NUDGE_TIMEOUT` | unknown — lookup skipped |
  | gate subprocess 3600 s; setup 900 s | `GATE_TIMEOUT`, `SETUP_TIMEOUT` | unknown — lookup skipped |
  | gate-fix rounds 3 | `GATE_FIX_CAP` | "cap 3, as before" at 0.10.78; older origin unknown |
  | follow-up generations 2 | `GENERATION_CAP` | unknown — lookup skipped |
  | push nudges 2; lost-wait recoveries 2 | `PUSH_NUDGE_CAP`, `LOST_WAIT_CAP` | unknown; the second is "the doc-writer yields twice" (slice 209) |
  | review rounds 3 | `REVIEW_ROUND_CAP` | 0.10.140, from the article's "three rounds", not measured |

- **Rule:** H3 cap and timeout row (class 3: values for a measurement to set).
- **Why now.** The Opus 5.5 section says turns at `xhigh` run longer than on Opus 5: "plan
  timeouts … accordingly". Sonnet 5.5's levels are recalibrated. Every role is now told its limit
  (H1), so a limit sized too small is one it will plan down to, not only one it hits.
- **Already right.** A capped run is recorded as capped: each cap has its own bail reason
  (`gate_red`, `unpushed`, `review_question`, the generation bail, `timeout`).
- **Cost today.** No distribution is on record.
- **Measure.** From the run records' history rows since 2026-09-22:
  - per-role `duration_s`: p50, p95 and max against each limit;
  - `timeout` bails per role, and nudge timeouts (`nudge timed out` in `log.txt`);
  - the share of phases that reach each cap.

  No value is changed by this audit.

### 8. The test-fixer takes every red phase gate first; its 0.10.78 trial has no readout

- **Severity:** Medium. **Confidence:** Medium. **Action:** `measure`, then `rewrite` if the
  readout goes against it.
- **Where:** `run_loop.py` `_gate_until_green` and `GATE_FIXER_PROMPT` (l. 4166),
  `GATE_FIXER_LINE` (l. 4143), and `run-loop.md` § The per-phase round ("Any other red goes to
  the test-fixer").
- **Mechanism.**
  - On every red that is not older than the phase, the driver starts a fresh Sonnet test-fixer
    before any writer round, whatever the red.
  - What the fixer hands back as `issues` then goes to a fresh Opus gate-fix round, which re-reads
    the red, the measurement and the fixer's summary.
  - The knowledge travels measurement → fixer → writer through files.
- **Rule:**
  - H1 specialist row: a specialist that runs before another on the same data, with a hand-off
    that loses detail.
  - H2 Delegation: "Where code starts a sub-agent on every task whatever its size, rewrite it so
    the model gets that sub-agent as a tool it may call".
- **Tuned for:** Opus 5.5, Sonnet 5.5 and Fable 5.2. 0.10.78 (2026-11-15, AIWF-204) moved the
  gate out of the writer and put the fixer first, explicitly as a trial. Its entry lists what to
  read:
  - gate-fix commits that touch a timeout, an assertion or a spec the phase did not touch;
  - the reds that go on to the Opus round;
  - rounds and bails per phase;
  - the cost per red.

  No readout of it was found under `docs/research/`.
- **What the read left.** H5 described the fixer-first path and was closed on the cost of a
  resumed writer, not on the mandate. R3 turned every prompt's delegation into "by worth". The
  driver's own mandated hand-off is the one R3 did not reach.
- **Cost today.** Fix rounds are a median 8 % of a slice (Opus 5.1, `measurement.md`). There is
  no number for the fixer's share.
- **Measure.** The 0.10.78 list, especially:
  - the share of reds the fixer settled with a `clean` that held, against those handed on to
    Opus;
  - the fixer's cost and minutes per red that went on.

  If most go on, the change is to let the Opus gate-fix round take the measured red directly and
  dispatch `dev:test-fixer` by worth, with the fixer staying the driver's for sweep flakes.

### 9. R3 loosened delegation both ways, and nothing counts spawns

- **Severity:** Medium. **Confidence:** Medium. **Action:** `measure`. **Tag:**
  Mis-calibrated sub-agents.
- **Where:** the delegation sentence 0.10.138 put in every agent and skill. No code ceiling on
  spawns exists in either loop. AIWF-299 is the readout of the batch.
- **Mechanism.**
  - R3 replaced mandates that pushed work out (test-agent, doc-writer, plan-preparer) and one
    that held it in: the plan-writer's "a `pre-settled` slice forbids research sub-agents …
    outright".
  - The Opus 5 behavioral notes, which the Opus 5.5 section keeps as the starting point, say the
    model "reaches for [sub-agents] freely" and that "a deterministic ceiling on spawn count is
    the reliable lever".
  - The read's measurement list for the batch has cost, fix-round rate, test-phase findings,
    exit-4 stops and calls per turn. It has no spawn count.
- **Rule:** H2 Delegation: a spawn limit is class 3, and where there is none, the ceiling belongs
  in code, reported as `measure`.
- **Tuned for:** R3's wording was written for Opus 5.5 on 2026-12-11 and is not yet measured.
- **Cost today.** No number. The article's mandated delegation cost +55 %, and the doc phase's
  sub-agents measured about 2× (`doc-phase-read-2026-09-04.md`).
- **Measure.** Add to AIWF-299: Agent tool calls per role session, and the sub-agent share of
  each role's spend, for the month before against the first five slices after 0.10.138. If spawns
  rise without a quality gain, the lever is a ceiling in code (a hook that counts Agent calls),
  not more prose.

---

### 10. The doc gate's fix always resumes a session whose cache expired

- **Severity:** Low. **Confidence:** Low. **Action:** `flag` (`measure`).
- **Where:** `run_loop.py` `_doc_gate_until_green` (l. 14607–14654), and `_doc_phase`'s ladder:
  writer → wrap-up → gate → landing.
- **Mechanism.**
  - The doc-writer's session ends.
  - The wrap-up (up to 2 hours) and the full sweep run.
  - On a red, the doc-writer's session is resumed for the fix. The gap always exceeds the
    5-minute TTL forced by `FORCE_PROMPT_CACHING_5M`, so the resume rewrites the doc-writer's
    whole context.
  - This is the economics that closed H5 for the code-writer ("the miss rewrites more than a
    fresh round reads"), applied nowhere else.
- **Rule:** H4, "a cache TTL shorter than the gap between turns".
- **Cost today.** ≈ $1.09 per resume at the 218 k median gate context. The doc-writer's own
  context size is not on record.
- **Measure.** Doc-gate nudges per slice and their first request's cache write. The doc-phase
  ruling ("no hand-over stages") bounds any remedy, so this stays a flag.

### 11. A round-1 `issues` with no finding tagged blocking still funds a fix round

- **Severity:** Low. **Confidence:** Low. **Action:** `flag`.
- **Where:** `run_loop.py` `review_call`, l. 4632–4633: `if round_ <= 1: return
  ReviewCall("fix")`, without reading the findings.
- **Mechanism.**
  - From round 2 the driver reads the findings by rule. At round 1 it funds a writer round to
    resolve "every finding tagged blocking", even when there is none.
  - That happens when a reviewer breaches its contract (`issues` means findings tagged blocking,
    per `code-reviewer.md`). The result is a writer round and a delta review with nothing to do.
- **Rule:** prompt-audit Group 4, "An LLM executor for a deterministic plan": a call whose inputs
  determine that it has nothing to do.
- **Cost today.** No count. It is visible as round-1 `issues` verdicts whose findings are all
  `advisory`.
- **Change, if the count is non-zero.** At round 1, read the findings as later rounds do: none
  tagged blocking merges, with the findings recorded.

---

## Handed to `prompt-audit` (not counted)

R7 dropped emphasis from the agent definitions. The driver's own prompt strings, which every
role reads too, were outside its sweep:
- "its FIRST failing statement" (`EXECUTOR_GATE_FIX_PROMPT`, `DOC_GATE_NUDGE_PROMPT`);
- "Findings tagged advisory are NOT yours to fix" (`EXECUTOR_REVIEW_FIX_PROMPT`);
- "append BLOCKING work only" (`GENERATION_BARS[2]`);
- "pushing them is NOT part of this phase" (`HOLD_BLOCK`).

The next `prompt-audit` should include `plugins/dev/tools/*.py`'s prompt constants in its scope.

## Verification plan

This audit did not run your code or prompts, so it has not measured what any change does on your
project. Test each change before you rely on it.

There is no offline eval. The eval is live slices, read with the labeller, Pilot's cost dashboard
and the readout scripts, as the read's § How to measure says. `/claude-api build-eval` could
build a replay set from completed slices if paired comparisons are wanted. The read's "faster
alternative", replaying five slices' plans from their base commits, is that.

- **Cost.**
  - The `measure` findings (6–10, and the counts behind 3, 5 and 11) are readouts over run
    records and transcripts that already exist. They cost no model spend, only a session's time
    to write.
  - The code changes (1–5) are measured on the next live slices, which run anyway, so the cost is
    the readout, not extra spend.
- **One change at a time.** Land 1 and 2 together only because neither changes what a role does
  when it works. 1 removes reach; 2 removes a cut.
- **Strengthen the check before loosening.** For 1, first confirm each project's test strategy
  names no other server. A test-agent that loses a server its procedure needs fails loudly at
  its first call.
- **Per finding:**
  - **1:** the first test phases after it. Jenkins calls succeed, and no `mcp__` call to another
    server appears in the test-agent's transcripts.
  - **2:** push nudges that run past 15 minutes, now completing; `unpushed` bails per test phase.
  - **3:** first one transcript. If kc already restores the three, the change is mechanical and
    the readout is "cache writes on nudge turns unchanged". If not, compare the nudge turns' cache
    writes, the doc-gate fix outcomes and the verdict-check outcomes before and after.
  - **4:** a refusal is rare, so check that the row appears with its category on the next one.
    Find one first by scanning the corpus for `stop_reason: "refusal"`.
  - **5:** the share of redispatched rounds that reached the same verdict without redoing work,
    before and after.
- **Compare like with like:** the same models and efforts, in the same weeks. The 2026-12-11
  batch's own readout (AIWF-299) is running over the same slices, so attribute with care.
- **Re-audit at the next model release.** Re-measure every class-3 value in finding 7.

## Proposed diff

Not applied. Each hunk is one finding. "Sketch" hunks show the core and name the rest of the
change.

### Hunk A: finding 1 (behavioral: removes reach)

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ (l. 435)
-# trim SPAWN_ENV starts — agent-dispatch.md § Spawning has the why and the
-# numbers. `--disable-slash-commands` for every role (the plugin's agents
-# are not skills and still register); `--strict-mcp-config` for every role
-# but the test-agent, which keeps the operator's MCP servers because it
-# drives CI through Jenkins. Sub-agents inherit the parent's trim.
+# trim SPAWN_ENV starts — agent-dispatch.md § Spawning has the why and the
+# numbers. `--disable-slash-commands` for every role (the plugin's agents
+# are not skills and still register); `--strict-mcp-config` for every role,
+# the test-agent included: it drives CI through Jenkins, which
+# ROLE_MCP_SERVERS gives it as it gives the wrap-up. Sub-agents inherit the
+# parent's trim.
 SPAWN_FLAGS = ("--disable-slash-commands",)
@@ (l. 450)
-MCP_ROLES = frozenset({"test-agent"})
+# Roles spawned without `--strict-mcp-config`: none. A role that needs a
+# server beyond the promoted ones names it in ROLE_MCP_SERVERS.
+MCP_ROLES: frozenset[str] = frozenset()
@@ (l. 467)
-# The servers a strict role keeps beyond the promoted ones, copied the same
-# way into a config of its own (AIWF-131). Jenkins is the test-agent's to
-# drive and the wrap-up's to read: the wrap-up checks an entry whose claim
-# turns on a build in the build itself, its log and its tests, and its agent
-# file says never to trigger one. No other role gets it.
-ROLE_MCP_SERVERS = {"wrap-up": ("jenkins",)}
+# The servers a strict role keeps beyond the promoted ones, copied the same
+# way into a config of its own (AIWF-131). Jenkins is the test-agent's to
+# drive and the wrap-up's to read: the wrap-up checks an entry whose claim
+# turns on a build in the build itself, its log and its tests, and its agent
+# file says never to trigger one. No other role gets it.
+ROLE_MCP_SERVERS = {"wrap-up": ("jenkins",), "test-agent": ("jenkins",)}
```

Also update:
- `agent-dispatch.md` § Spawning: "on every one but the test-agent's", and the paragraph that
  says the test-agent keeps the operator's servers whole;
- the suites that assert the test-agent's flags;
- any server a project's test strategy names, added to the `"test-agent"` tuple.

### Hunk B: finding 2 (behavioral: a longer turn limit)

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ class RunLoop._assert_pushed (l. 13964)
             nudges += 1
             self._nudge(
                 PUSH_NUDGE_PROMPT.format(
                     repos="\n".join(f"- {u}" for u in unpushed),
                     nudge=nudges, cap=PUSH_NUDGE_CAP,
                     verdict_path=verdict_path),
-                self.repo_root, session, "[test-phase]", "test-agent")
+                self.repo_root, session, "[test-phase]", "test-agent",
+                # A push job, not a reminder: a rebase, the gate the agent
+                # runs on it, the push, its CI build and the live checks it
+                # invalidates — the test agent's own timeout.
+                timeout=TIMEOUTS["test-agent"])
@@ def _nudge (l. 8400)
-        `timeout`, NUDGE_TIMEOUT unless the caller's nudge is real work: the
-        doc gate's fix round runs under the doc-writer's own.
+        `timeout`, NUDGE_TIMEOUT unless the caller's nudge is real work: the
+        doc gate's fix round runs under the doc-writer's own, the push
+        nudge under the test agent's.
```

Also update `agent-dispatch.md` § Timeouts ("The doc gate's fix round is sent as a nudge … runs
under the doc-writer's 7200s": add the push nudge under the test-agent's 14400 s) and the suite
that pins the push nudge's timeout.

### Hunk C: finding 3 (mechanical if kc restores the three, else behavioral)

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ def _nudge (l. 8418)
         def send():
             try:
                 self._assert_current()
                 self._commit_own_entries(f"the {role} nudge" if role
                                          else "the nudge")
+                # The resumed session keeps the role it was created with —
+                # its definition, model and effort, as every reattach passes
+                # them — so its prefix, and its thinking, stay its own.
+                model, effort = MODELS.get(role, (None, None))
                 _, result = run_kc_session(
                     prompt=prompt, cwd=str(cwd), timeout=timeout,
+                    agent=None if role in (None, "consult") else role,
+                    model=model, effort=effort,
                     resume_session=session_id, extra_env=SPAWN_ENV,
                     flags=spawn_flags(role, self.log),
                     progress=lambda line: self._emit(f"    {label} {line}"),
                 )
--- a/plugins/dev/tools/plan_loop.py
+++ b/plugins/dev/tools/plan_loop.py
@@ def _nudge (l. 1055)
             try:
                 self._assert_current()
+                model, effort = MODELS[role]
                 run_kc_session(
                     prompt=prompt, cwd=str(self.repo_root),
                     timeout=NUDGE_TIMEOUT, resume_session=session_id,
+                    agent=role, model=model, effort=effort,
                     extra_env=SPAWN_ENV, flags=spawn_flags(role, self.log),
                     progress=lambda line: self._emit(f"    {label} {line}"),
                 )
```

Confirm that every `_spawn` caller passes `agent=role` for a non-consult role (the reads above
show it for the reviewer and the writers). Update `agent-dispatch.md` § Spawning: "a nudge
resumes with the role's own flags, agent, model and effort". The suites' fake sessions already
take the three arguments.

### Hunk D: finding 4 (behavioral; sketch)

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ after def session_limit_notice (l. 1788)
+def session_refusal(cwd: Path | str, session_id: str | None) -> str | None:
+    """`refusal`, with its category where the transcript keeps one, when the
+    session's last model turn ended on a classifier decline
+    (`stop_reason: "refusal"`); None otherwise or where the transcript
+    cannot be read. A decline is no protocol slip: nudging the same context
+    meets the same classifier."""
+    path = _transcript_path(cwd, session_id)
+    last = None
+    try:
+        with open(path or "", encoding="utf-8") as f:
+            for line in f:
+                try:
+                    o = json.loads(line)
+                except ValueError:
+                    continue
+                msg = o.get("message") if isinstance(o, dict) else None
+                if (o.get("type") == "assistant" and isinstance(msg, dict)
+                        and msg.get("model") != "<synthetic>"):
+                    last = msg
+    except OSError:
+        return None
+    if not last or last.get("stop_reason") != "refusal":
+        return None
+    category = (last.get("stop_details") or {}).get("category")
+    return f"refusal ({category})" if category else "refusal"
@@ def _dispatch_rounds (l. 8676)
                 self._wait_out_session_limit(notice, label)
                 continue
+            refusal = (None if _valid(verdict)
+                       else session_refusal(cwd, session_id))
+            if refusal is not None:
+                self.state["in_flight"] = None
+                self._record(phase_id, role, round_, "refusal", refusal,
+                             session_id, duration_s,
+                             transcript=_transcript_path(cwd, session_id),
+                             dispatch=facts)
+                raise Bailout("refusal", phase=phase_id, details=(
+                    f"the {role} session ended on a {refusal}: a safety "
+                    "classifier declined the request, not the work; no "
+                    "nudge was sent into the same context"))
             if _valid(verdict) or not session_id:
                 break
```

The rest of the change:
- the same check at the loop-tail dispatch (l. 15458) and in `plan_loop.py`;
- `refusal` in `runner-state.md`'s bail reasons and history outcomes;
- the labeller's vocabulary, with a `labeller_version.py` bump;
- whether it is exit 3 or an operator document (exit 4, an `action` to reword or re-scope);
- suites for each site.

Confirm the transcript shape first (finding 4).

### Hunk E: finding 5 (behavioral; sketch)

```diff
--- a/plugins/dev/tools/run_loop.py
+++ b/plugins/dev/tools/run_loop.py
@@ after REATTACH_PROMPT
+# The resume after the account's usage window, where the cut round heard
+# its session: the window can close mid-turn, after work the tree and the
+# transcript hold, and a fresh session would start over on it blind.
+SESSION_LIMIT_RESUME_PROMPT = """\
+Your session was stopped by the account's usage limit, which has since
+reset. The stop came from outside and is not an outcome of your work: what
+your transcript and the working tree already hold stands — carry on from
+it, then commit and write your verdict to {verdict_path}.
+"""
@@ def _dispatch_rounds (l. 8674)
                 # the redispatch is a row of its own, begun when it starts
                 facts = dict(facts, started_at=None)
                 self._wait_out_session_limit(notice, label)
+                if session_id:
+                    prompt = SESSION_LIMIT_RESUME_PROMPT.format(
+                        verdict_path=verdict_path)
+                    resume_session = session_id
                 continue
```

The rest of the change:
- the same at l. 15466;
- `agent-dispatch.md` § Account session limits: "redispatches the same round" becomes "resumes
  the round's session where it heard one";
- the suites that assert a fresh redispatch.

Hunk C should land first, so that this resume carries the role's agent, model and effort. It
already does: it goes through `_dispatch_rounds`, which passes them.
