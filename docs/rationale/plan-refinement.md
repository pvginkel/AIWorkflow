# Plan refinement — the interview, the refinement document, and the requirements asks

> *Written 2026-09-02 from session notes at plugin 0.9.13; every figure re-checked on 2026-09-03
> against the pushed `docs/research/plan-interview-2026-09-01.md`, and § What judged it added from
> the first five slices' read. § Planning in Pilot added 2026-10-30, at 0.10.9.*

This doc covers the half of planning that puts the slice's open questions to the operator. Since
0.10.9 planning is a stage Pilot runs: the `plan-preparer` grounds the slice and writes the
requirements asks, and the operator answers them as a document in Pilot
([§ Planning in Pilot](#planning-in-pilot-0109)). Everything above that section is the record of
how it got there: how `/dev:plan-slice` pinned requirements at 0.9.13, what a read of 49
planning sessions found wrong with the way it asked, the ruling that replaced the question
dialogs with a per-slice refinement document, and what its first five slices showed. The mechanics of the plan loop that follows the interview
are [`plan-loop.md`](../../plugins/dev/docs/plan-loop.md); how a slice reaches planning is
[`overview.md`](overview.md); the reporting shape this ruling borrows from is
[`reporting.md`](reporting.md); the planner-effort experiments that preceded it are in
[`improvements.md`](improvements.md) and [`history.md`](history.md).

## Planning at 0.9.13

The present tense of this section is 0.9.13's, and so are the sections of the skill it names.

`/dev:plan-slice` is the **refinement session** — in the skill's words, "the dev team going through
the idea with the PO" ([`skills/plan-slice/SKILL.md`](../../plugins/dev/skills/plan-slice/SKILL.md)
§ Your role, then). The session is "a coordinator and the PO's advocate, not the technical architect": it
captures every explicit request in the operator's words, rules every scope boundary in or out before
the loop launches, and surfaces feasibility concerns now. It reads exactly one input, the slice
folder's `slice.md`, and everything it settles has to land in one output, because "nobody downstream
reads slice.md or this chat: what reaches the executors is `plan.md`, nothing else."

The interview itself is the skill's § 2, "Pin the requirements with the operator": Q&A to bottom the
ask out, bringing "open choices, contradictions, and anything that changes the shape", never
relitigating settled input, with two guards — a hedged answer is not a ruling, and exploration is
one focused sub-agent per load-bearing question, never a fan-out. The skill names no mechanism for
the Q&A. In practice the sessions asked through Claude Code's question dialogs (`AskUserQuestion`:
a prompt, two to four options, one marked recommended), and the 2026-09-01 read counted 317 of them.

What the session then authors is the plan's **header** — the one-liner, a `## Requirements /
rulings` section carrying every requirement and ruling in the operator's words, ordering
constraints, not-in-scope, and a `## Push holds` bullet for any repo a ruling forbids pushing
([`plan-template.md`](../../plugins/dev/docs/plan-template.md) § plan.md). Phases are not its to
write: every `###` heading is the plan-writer's. The header is authoritative on intent, the
plan-writer preserves it verbatim, the plan-reviewer treats it as "the operator's settled input",
and `/dev:run-slice` appends mid-run operator answers to it — so whatever the interview settles is
read by every later session through this section alone.

The hand-off is `plan_loop.py`: one fresh plan-writer pass completes the plan, one fresh
plan-reviewer pass judges it, and there is no review loop — "a writer pass, a reviewer pass, and
exit — findings go to the operator for adjudication, whose rulings land in `plan.md` and drive
exactly one fix pass" (v0.4.0, [`CHANGELOG-workflow.md`](../../CHANGELOG-workflow.md)). Exit 4 is
the loop's only way of talking to the operator: writer questions, or a review pending adjudication.
A gap, a blocking finding whose fix needs no product choice, skips the operator and goes to that
fix pass (0.10.32).
Rulings are edited in place, never chained; the round history lives in `plan_review_r*.md`. Nobody
re-reviews the fix pass: "the operator's read is the second look, and it is the cheapest review pass
there is" ([`plan-loop.md`](../../plugins/dev/docs/plan-loop.md)).

Two earlier decisions shaped what the interview has to settle:

- **Task shape and the research budget (v0.4.3, catalogue A1 + A2).** The plan-writer declares
  `pre-settled` / `localized` / `cross-cutting` before it investigates, justified in one line from
  `slice.md` facts; `pre-settled` forbids research sub-agents and repo sweeps, and any research
  dispatch must name the open question it settles. The grounding was slice 153, which spent
  34 % of the slice "before any code existed on a slice whose slice.md said 'you are not
  designing anything'" (v0.4.3). A well-run interview is what makes `pre-settled` true: slice 190's task-shape line reads
  "pre-settled — the refinement rulings above fix the mechanism for each of the four requirements"
  (`slices/completed/190_fleet_state_under_faults/plan.md` § Task shape). The declaration went in
  0.10.138 ([`improvements.md`](improvements.md) § 3).
- **Upfront difficulty grading stays rejected (catalogue A4, a decision record).** The first
  research briefing opened with "Planner always deep-dives … An earlier attempt to grade tasks by
  complexity upfront and route them to different models/effort levels produced poor results"
  ([`research.md`](../research/research.md) § Observed problems). A4 records why not to retry it:
  difficulty is not a stable property of the request, models misjudge it from surface framing, and
  judges are least reliable on near-ties — with the scope note that a label a human adjudicates
  before anything acts on it is a different lane
  ([`interventions.md`](../research/interventions.md) § A4). The operator ruling in the interview is
  that human adjudication.

Two completed headers show what the interview produces. Slice 190 (four triaged cards) carries
one ruling per requirement, each quoting the operator and each followed by the same sentence
shape — "The two alternatives put to the operator and **not** chosen: …" — the residue of a
three-option dialog per decision (`190_fleet_state_under_faults/plan.md` § Rulings from refinement).
Slice 195 (raised in chat, no card) quotes the operator's typed messages in order — "I don't really
want the hacky solution from Trello … I was just hoping that it would be relatively simple to
support it natively" — and then a ruling per open point
(`195_mcp_adapter_oidc_north_auth/plan.md` § Requirements / rulings). Read side by side, the
difference is visible in the quoted "operator's words": typed sentences in 195, and in 190 prose
with the shape of a dialog option's description — "Smallest change; closes the witnessed incident."
That reading is the author's, not a measurement.

## The interview, read (2026-09-01)

**Measured.** On 2026-09-01 the operator asked for the dialogs to be read, with a brief
that they were uncomfortable: cornering, code cut off in the option text, questions that assumed the
slice was fresh, padded alternatives, the session relapsing into dialogs after being told "let's
talk", and second-round questions too specific to answer. The read (`plan_qa_readout.py` over both
projects' planning transcripts, against a written rubric) covered 49 slices and 317 dialog
questions — about six per slice.

| Figure | What it says |
|---|---|
| 86 of 317 questions carried no recommendation | A quarter of the dialogs asked the operator to choose with nothing to react to. |
| 19 % deviation from the recommendation (45 of 231) | The operator's own prior estimate; four in five dialogs ended on the option the session already preferred. |
| Of the 45 deviations, 27 were typed answers, 18 a listed alternative | The listed alternatives were chosen 8 % of the time; when the operator disagreed, they mostly wrote rather than picked. |
| 17 recommendations would have been wrong; 15 questions rested on a stale premise | Following the recommendation blind is not safe, and the questions did not check what they assumed. |
| 0 of 13 Accept/Reject findings rejected | The accept-or-reject dialog over review findings carried no information; it always went one way. |
| 9 dialogs dismissed; 8 of 10 "let's talk" moments re-asked as dialogs | The operator's attempts to leave the dialog were overridden by the next turn. |
| 52 % not readable cold | Half the questions cannot be understood a week later without the transcript around them. |

Read together: the dialog was doing two jobs badly. As a decision device it offered options the
session composed, cut off the code the decision rested on, and in a quarter of cases offered no
view of its own; as a record it left nothing anyone could read afterwards, while the one durable
artifact — the `plan.md` header — had to be reconstructed from the chosen option's text.

## The ruling (2026-09-01)

**Ruled.** No dialogs in `/dev:plan-slice`, ever. In their place:

- A **`refinement.md` per slice**, written by a dedicated sub-agent (`dev:refinement-writer`,
  pinned through `model:` in its frontmatter to a stronger tier than the session's own; the
  per-call override outranks it) from the material the session collects — the grounding, the open
  choices with their grounds, the recommendation and what it rests on.
- The **session** (any model) grounds the slice, walks the operator through the writer's receipt,
  and records rulings in `plan.md` as before. Single-choice rulings, review adjudication and
  premise corrections are settled **agree-or-comment in chat**; the writer's own questions are
  rendered into the document as a second round rather than asked one by one.
- A **premise check** (#785, taken in a narrow form): one read-only sub-agent checks every
  requirement's premise before it is absorbed; a premise that has evaporated opens the refinement
  doc under "Where we are". Flagged to the operator as strikeable if it earns nothing.
- The user-level backstop `permissions.deny: ["AskUserQuestion"]` was **declined**: "I'll do this
  if I feel I need to." It is not to be re-proposed unless the record shows a relapse.

The stated reason, as recorded: the recommendation is not safe to follow blind (17 wrong, 15 stale
premises), so the document exists to expose the recommendation's grounds for refutation — and a
writer that only formats what it is handed flags an unverified premise instead of laundering it
into a confident option. Shipped as dev 0.9.19; the contract is `plugins/dev/docs/refinement.md`.

## Why a document and not a better dialog

The shape is not new to the pipeline; it is the third time the same move was made, one stage
further upstream each time.

- **Close-out (v0.5.0).** Per-finding tracker cards were replaced by one document per slice that the
  operator reads in one sitting and dispositions in their own words under each entry — `card`,
  `fix now`, `fold into <slice>`, `close`, `defer`, free form — with a skill that executes the words
  ([`reporting.md`](reporting.md)).
- **Triage (v0.5.2).** The rubric verdict, "the one thing it never persisted", became a label on the
  card; the operator pass got a stated vocabulary of rulings and dispositions instead of one
  invented per run; a conditional ruling was declared "not an approval" and routed back as a
  research line (v0.5.2). The label was withdrawn on 2026-09-17: the committed status document
  holds the verdict, and nothing read the label; the document itself went on 2026-09-30, read
  as unread — one chat message carries the fates, the questions and the slices
  ([`reporting.md`](reporting.md)).
- **Refinement (0.9.19, reshaped 0.9.21).** The session's recommendation becomes a document the
  operator reads, agrees with or comments on in chat, and that survives as the record the header's
  rulings point back to; its grounds stay with the session and reach the plan through the header.

What the record on disk supports about the difference: a dialog forces a choice among options the
session composed, in a box that cuts off code (the brief) and that a quarter of the time offered no
recommendation (86 of 317); the answer is a click, so "the operator's words" in the
header are the option's description, and the reasoning that made the option preferable is gone
with the transcript (52 % not readable cold). The `plan.md` header already is the durable artifact
every downstream session reads; the plan loop already treats the operator's read as its second
review pass. A document puts the recommendation where that read happens and keeps what it rested
on, so a wrong recommendation can be refuted on its grounds rather than out-voted by a click. This
is the argument as the sources give it; what the first five slices measured is below.

## What judged it (2026-09-03)

The pre-registered read ran on the first five slices planned on it — KubeCoder 198–202, all on
plugin 0.9.20, four of the five docs read cold the next morning
([`refinement-read-2026-09-03.md`](../research/refinement-read-2026-09-03.md)):

- **Dialogs: zero** in all five sessions (`plan_qa_readout.py table`), no relapse after a reframe,
  no dismissal. The declined deny-list backstop stays declined.
- **The operator's messages:** twelve decisions, no deviation from a recommendation, one comment in
  the file (a fact only the operator held), two questions back — one a reframe answered in prose,
  one a design change of the operator's own the doc had not offered — and two explicit
  delegations: "I trust you get this right", "I don't have the faintest about the other one".
- **Readable cold: no.** The docs were 27–35 KB; in three of five more than half was a
  premise-by-premise verification with functions quoted whole, and eight of the twelve decisions
  were engineering choices the session could have ranked itself. The operator: "a wall of text I
  can't make heads or tails of … I really don't believe it has value. It shouldn't be necessary",
  and "assume the low number of responses is to a large degree due to me not understanding the
  document."
- **The premise check earned its sub-agent** — 198's handover paraphrased a seam that had moved
  (six corrections), 202 had a fifth clone-host site and a decision record saying the opposite of
  the target — but its reader is the plan-writer, not the operator.

The design's premise, that the operator reads the recommendation's grounds and refutes them, is not
what happened; the grounds were skimmed and the recommendations trusted. Reworked as 0.9.21 on the
operator's four rulings: the doc opens with an introduction of one to three paragraphs, carries no
code and no handles (the "code in full" rule was a misread of the dialog brief — the code cut off
there was UI mock-ups in option text), puts a decision only where the operator could plausibly rule
the other way, and lists what the session settled in one sentence each, filtered to what touches a
surface the operator owns; the evidence stays in the session's material and reaches the plan-writer
through the `plan.md` header. The next read is the first four slices on 0.9.21: doc length, decisions
per slice, whether the delegating replies stop, and whether a settled item ever draws a correction.
The introduction went on 2026-09-10, before that read — the incident is in the list below.

## What the contract's rules rest on (moved here 2026-09-09)

Until 0.9.33 the contract (`plugins/dev/docs/refinement.md`, deleted in 0.10.9) carried its
evidence inline — the incidents below, read by the Fable writer on every dispatch. The 2026-09-09
prompt audit ([`platform-cost-read-2026-09-09.md`](../research/platform-cost-read-2026-09-09.md)
§ 3.2) moved them here; the rules stand in the contract without them. Slices are KubeCoder, all on
0.9.19–0.9.21.

- **"Settled by the session", and what a decision is.** The first five docs put twelve decisions
  and the operator engaged with four; the other eight were engineering choices the session could
  rank on its own grounds — strict versus lenient argument parsing in a test stub, a capture
  script versus attached fixtures, a request header versus a process lookup, a new boolean versus
  reusing an old one, a flat map versus a nested one, an environment variable versus a config key
  — and drew "I don't have the faintest about the other one. I assume you know what you're doing."
- **A doc asks nothing the slice does not leave open.** Three questions at once about surfaces a
  slice merely touched drew "I have no idea what we're discussing. I thought we were just removing
  duplication between images." Nine doc nits presented as a decision matrix is the shape the
  operator stopped: that slice went from nine requirements to no phases once five edits shipped
  in-session and three closed on the evidence.
- **Size is material.** Slice 183 ran a clean interview and went back to triage on a phase count
  the interview never surfaced.
- **No placeholder outlives a ruling.** Slice 199's doc went to the record with one decision still
  reading *agree, or comment here* beside a plan that recorded the agreement, and another still
  recommending what the plan's rulings had reversed; a reader checking a ruling against the
  refinement that produced it found the opposite advice and no sign it had been overruled.
- **Fact questions get their own answer line.** Slice 197's operator answered both decisions and
  neither fact — the facts sat as bullets — and asked whether the bullets were questions at all.
- **Review adjudication is agree-or-comment, not accept/reject.** Of 13 accept/reject findings
  put through dialogs, none was rejected, but eleven adjudication answers were typed: the pair
  carried no information and the typing did.
- **No introduction; a decision carries its own context and its ask.** 0.9.21's doc opened with
  one to three paragraphs — the slice, the prior rulings, the premises that no longer held — and
  a decision's body began at "yours because". On slice 221 (0.9.33) the operator read the first
  decision and could not find the request it served: "I'm missing something like 'the request is
  that occurrences of the production DNS name in the manual site are replaced with the dev one'
  … The introduction has this, kind of, but not clearly. It's a lot of hunting for context."
  Their ideal was "just a list of questions", so 0.9.34 (2026-09-10) folded the introduction
  into the entries: each decision opens with its context and the ask in plain words, a premise
  that no longer holds is stated once where its consequence lands, and the settled list closes
  the doc.

## Planning in Pilot (0.10.9)

The refinement document went in 0.10.9, with its writer and the interactive session that walked
the operator through it. What the reads above taught stayed; the vehicle changed.

- **The asks are a document in Pilot.** `/dev:plan-slice` is a stage Pilot runs as a work item
  ([`pilot.md`](../../plugins/dev/docs/pilot.md)). Nothing is asked in chat, so a dialog cannot
  come back, and the agree-or-comment walkthrough and the blanket "agree" have nothing to run
  in. The operator answers each ask in the app, and Pilot writes the answers back into the file.
- **The preparation leaves the session.** A `plan-preparer` sub-agent absorbs `slice.md` and the
  cards routed to it, grounds every claim an ask rests on, writes `grounding.md`, and appends the
  requirements asks to a store that `asks.py` renders. The session renders, registers and ends
  its turn; the continuation hands each ruling to a sub-agent that writes it into `plan.md` in
  the operator's words. The planner had been ending sessions above 250 k tokens of context, and
  a stage may wait days for its answers (ruled 2026-10-30, the P-111 plan's decision 5).
- **The order stayed.** The requirements asks come first and the plan loop after, as before;
  each ask carries the approach in short, never a drafted plan the answers would then rewrite.
  The plan-writer's questions and the plan-reviewer's findings reach the operator the same way,
  as documents the plan loop renders at its exit 4 (0.10.5).
- **How the asks are worded is the writing skill's.** The refinement read is one of the reads
  `skills/writing/SKILL.md` rests on: the cold reader, only what the operator could rule the
  other way, a pick of the planner's an ask or off the page, every ask with its
  recommendation. The rules of
  `refinement.md` that a document in Pilot made moot — placeholders on the answer lines, a
  second round appended to the same page, the walkthrough — went with it (0.10.7, 0.10.9).
- **The opening is data, and holds no pick.** The requirements document opened on free
  paragraphs until 0.10.17, and the rehearsal's showed what they carried: four of the preparer's
  calls under "a note overrules any of them", decisions with no block to answer them in. The
  store now types what an opening says — the premises that do not hold, what is left out, the
  size — and the render builds it, as the close-out's is built; a pick the operator could rule
  the other way is an ask, and a plain reading of their words is the plan's, marked as the
  preparer's (ruled 2026-10-31).
- **A question back is answered by a sub-agent.** A clarification Pilot asks about a block is
  answered by a fresh sub-agent pointed at the slice's folder, never from the session's own
  reading. Whether that costs real budget on an aged session is P-128's read.

**Untested:** the first slices planned through Pilot are the read of this shape.
