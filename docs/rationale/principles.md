# The design rules, each with the incident that produced it

The rules the plugin holds every agent, script and author to, stated once each with where the
rule now lives and the incident or measurement that put it there. This is the "why" behind
sentences the contract docs state as flat fact; the mechanics stay in those docs. The flow they
add up to is [`overview.md`](overview.md); the narrative of how they arrived is
[`history.md`](history.md); the fuller case for each change, with its readout, is
[`improvements.md`](improvements.md). Labels: **measured** (a number from the record), **ruled**
(an operator decision without a measurement), **untested** (built, not yet read).

## Structure

**The plan is the queue; document order is authoritative; ids are labels.** One `plan.md` per
slice, phases as `### P<id> — <title>` headings, re-parsed before every phase so work appended
mid-run is picked up next iteration.
*Origin:* the task-folder model it replaced ran unbounded plan/review loops — one slice went
through 6 plan-writer, 6 plan-reviewer, 9 code-writer and 8 code-reviewer rounds
(`workflow-improvements/ANALYSIS.md` § 4, slice 052; **measured**). The phased plan shipped as
v0.4.0 after four pilot slices ran it end to end.
*Stated in:* [`run-loop.md`](../../plugins/dev/docs/run-loop.md) § The plan is the queue,
[`plan-template.md`](../../plugins/dev/docs/plan-template.md).

**Every agent may edit the plan; only the driver stamps `✅ DONE`.** Executors append
done-records and edit later phases their work changes, and append a phase for a flaky older test
their gate met that their own phase cannot fix; Acceptance's session appends phases, and so does
the driver, by its rules; the operator edits at will. The stamp is mechanical, after the gate passed
and the merge landed.
*Origin:* the shared, writable plan is what lets work grow without an orchestrator; the
driver-only stamp is what keeps a self-declared "done" from ever counting. Both are design
decisions of v0.4.0, not incident responses (**ruled**).
*Stated in:* `run-loop.md`, `plan-template.md`, `agents/code-writer.md` rule 2.

**Files are durable, sessions are ephemeral.** No long-lived session drives anything; every agent
is a fresh context reading its inputs from the slice folder and leaving its outputs there.
*Origin:* the pre-plugin orchestrator session was 53 % of all spend over 1,338 conversations; on
slice 038 it re-entered repeatedly and carried 70 % of the slice's cost re-priming context
(`workflow-improvements/ANALYSIS.md`; **measured**). The redesign's first validation cut its share
to about 13 % (`workflow-improvements/PLAN.md`, slice 072).
*Stated in:* [`architecture.md`](../architecture.md); `workflow-improvements/PLAN.md` is where the
sentence was coined.

**Scripts drive, agents judge.** Gates, git, caps, stamping, parsing, rendering, the push and the
wait for its build are Python; judgment is a dispatched agent with a bounded job and a verdict file.
What a command and its exit code decide is the driver's, and a session is dispatched only for a
judgment.
*Origin:* three applications made the rule. The runner started running the test gate itself
(2026-07-16 entry, [`CHANGELOG-workflow.md`](../../CHANGELOG-workflow.md)): "detecting green is
deterministic — no session is spawned to learn the gate's color", so the `code-tester` agent went
and a `test-fixer` spawns only on red. Then the close-out report became tool-written (v0.6.0)
after hand-typed entries drifted from the template and, on slice 154, 10 of the 16 Bugs sat
struck but full-bodied ahead of the six the operator had to decide on (**measured**). Then the tail
redesign took from sessions what an exit code decides there: a consult after every full run, and a
test agent that sat out the build ([`improvements.md`](improvements.md) § 9).
*Stated in:* [`architecture.md`](../architecture.md); `run-tail.md`; `close-out.md`.

**The loops bail, they don't chat.** Exit 3 is an error, exit 4 a question only the operator can
answer, rendered as a document the stage registers with Pilot; exit 7 a halt. Loop stdout never
reaches the stage's session, which waits on the loop inside its turn and reads only the exit.
*Origin:* the same orchestrator finding — a session that watches a run pays for every line it
watches. The run-slice skill's "escalate, don't absorb" is the operator-side half.
*Stated in:* `run-loop.md`, [`runner-state.md`](../../plugins/dev/docs/runner-state.md),
`skills/run-slice/SKILL.md`.

## Review

**One review, of the finished slice, on a green suite.** No phase is reviewed on its own. Each is
gated and merged, and once the full test run holds no red one code review reads the whole slice
against the plan, `verification.json` and the repos' conventions. Its funded findings come back as
fix phases the driver appends, and the next round reads those, on their own gates. A phase is the
unit the driver gates, merges and would roll back, and the plan-writer sizes it.
*Origin:* Anthropic's harness article (December 2026): "With Claude Opus 4.6, the evaluator
moved from intermediate stages to a single work completion check of the final application." Our
phases are its sprints. Round-1 blocking had fallen to 11 % on Opus 5.5, from 18 % on 5.1, and
19 of 20 coverage-gap fix rounds changed tests only. Against it stood the reviewer's catches of
contract, manual and deploy defects, and the 5.1-era finding that a large diff is reviewed worse
(`docs/research/unhobbling-read-2026-12-11.md` § H4, § H6). Built in v0.10.145 with no switch,
and the plan-writer's sizing in v0.10.144 (**ruled**). PilotApp's first 13 slices on it had 18
blocking findings, none refuted, 10 of them a defect a user or the operator would meet
(PilotAppSpecs `research/post-coding-tail/findings.md` § 4; **measured**). The green start is the
tail redesign's: "We need to be able to hand the slice reviewer a green suite before it starts"
(**ruled**, `docs/research/tail-redesign-plan-2026-12-23.md` § 9, R4 and R5). Until then the
completion consult's `complete` could have it run over a red.
*Stated in:* [`run-tail.md`](../../plugins/dev/docs/run-tail.md) § Slice review,
`agents/code-reviewer.md`, `agents/plan-writer.md`.

**Fixes resolve blocking findings only; an advisory finding is reported once and never
relitigated.** A later round reads the fix phases alone and does not re-derive the slice.
*Origin:* Ansible slice 013 (3 h wall for a small slice) spent the second rounds of two of
its three phases on comment wording: the reviewer's advisory prose findings were pulled into the
fix round, the comment fixes became the delta review's subject and bred new comment findings
(v0.4.2; **measured**).
*Stated in:* `run-tail.md` § Slice review; `agents/code-reviewer.md` rule 4.

**A `blocking` tag needs an anchor; no anchor is advisory by construction.** Five anchors —
failing test, repro trace, analyzer output, requirement-to-code contradiction, coverage gap
against a named criterion; readability, taste and hypothetical performance can never anchor.
*Origin:* the research corpus's false-rejection study: 87 % of wrongly rejected code came with a
claim carrying no falsifiable counterexample (v0.4.3 shipped the taxonomy, v0.5.4 quotes the
figure; see [`literature.md`](literature.md)). The finding rate per anchor is telemetry in
`state.json` since v0.4.3 (**measured**).
*Stated in:* `agents/code-reviewer.md` rule 6.

**Fixes are failure-first.** A finding with an executable anchor is witnessed — the failing
test written, the repro run — before any code changes; one that cannot be made to fail is
refuted, recorded, and never raised again.
*Origin:* the self-correction literature (Huang et al.: models cannot reliably judge unverifiable
claims) translated into a protocol — v0.4.3's C2. Slice 190's P1 shows it working: the fix round
wrote two tests that each fail under their own mutation, and the round-2 review "re-derived, not
taken on the executor's word" ([`overview.md`](overview.md)). The phase the driver appends for a red
of the full test run is held to the same.
*Stated in:* `run-tail.md` § Slice review and § A red full test run.

**Describe the problem, never the fix.** A review finding states what is wrong, the failure it
produces and the evidence; a finding that carries its own fix is invalid output. The one place a
reviewer's fix idea may go is an entry of the close-out report, whose labels ask what is decided
about the fix.
*Origin:* the July 2026 redesign's agent trims — "Reviewers describe, never fix"
(`workflow-improvements/PLAN.md`, workstream G; **ruled**) — on the reasoning that the fix design
belongs to the executor who has the code open, and a prescribed fix invites a round about the
prescription.
*Stated in:* `agents/code-reviewer.md` rule 2, `agents/plan-reviewer.md`.

**Comments match the surrounding code; a prose finding must show the text is wrong.** The measure
of a comment is the file's own density, naming and idiom, and none narrates change history; wording
drift that preserves meaning is not a finding.
*Origin:* research run 1's problem B — reviewers weakening "will" to "may" at a cost and to no
functional effect (`docs/research/research.md`); comment and prose findings were about 49 % of all
findings in the grounding sample (`docs/research/interventions.md`; **measured**). Shipped as
v0.4.5's pair B1 + B4, where B1 had comments state verifiable invariants, with predictions and
strength-graded claims ("will/may/should …") deleted, not hedged. 0.10.138 put the surrounding code
in B1's place (`docs/research/unhobbling-read-2026-12-11.md` § R1).
*Stated in:* `agents/code-writer.md` rule 6; `agents/code-reviewer.md` rule 4.

**From round 2 a rule funds the next round, and round 3 is the last.** Round 1's fix is
automatic; round 2 funds only a finding tagged blocking on an anchor, whatever its severity; what
still clears that bar at round 3, and a `critical` at any round, goes to the operator.
*Origin:* the previous scheme — a cap of 3 extendable by two grants — came from slice 082, where a
finding raised in the final round had its fix written but never re-reviewed and 4 of the slice's
11 tasks shipped a real defect (2026-07-16 entry; **measured**). v0.3.0 replaced the grants with
the consult so the decision to spend is made against the findings, not a counter. 0.10.140 put
the consult's bar in code: the bar already rose by tier in its prompt, the failure-first fix round
already refutes a finding that cannot be made to fail, and the consult was a reviewer of the
reviewer (`docs/research/unhobbling-read-2026-12-11.md`, H2). It put round 2 at Blocker, the
consult's round-3 tier, where the consult's round 2 had funded any blocking finding.
Reviewers grade almost no finding Blocker: 3 of the 176 blocking findings in PilotApp's
reviews, 0 of 16 in IntercomServer's. So that rule funded round 1 alone. Slice 079 of PilotApp
then shipped a defect its own fix phase had introduced, a Major/blocking finding with a failing
test. 0.10.152 dropped the severity
(`docs/research/epic16-first-slices-read-2026-12-12.md`; **measured**).
*Stated in:* `run-tail.md` § Slice review.

**The generation bar.** The first follow-up generation of Acceptance's findings appends only work
the plan owes and no phase delivered; the second, blocking work only; a third pending generation
bails to the operator. A touch-up the slice ships without is a close-out entry — one operator
word — not a phase. A phase the driver appends by a rule of its own spends no generation.
*Origin:* named in v0.4.0, for the completion consult too until the tail redesign retired it;
re-priced in v0.5.1 after slice 146's consult appended a phase for a test nit, with the consult it
forced, reasoning "cheaper to fix than to card" against a card cost that no longer existed
(**measured**).
*Stated in:* `run-delivery.md` § The generation bar.

## Reporting

**Everything out of the loops' scope goes to one close-out report per slice — never a tracker card
per finding.** A card is filed only where the operator's answer to the close-out asks for one;
the slice card is the run's only other tracker output (0.10.8 retired the card that pointed at
the report).
*Origin:* Ansible slice 007 produced eleven entries from five uncoordinated write paths, merged
by the operator into ten cards of which one was a must-act (`docs/research/close-out-report.md`;
**measured**). v0.5.0 replaced the cards; [`reporting.md`](reporting.md) has the full case.
*Stated in:* [`close-out.md`](../../plugins/dev/docs/close-out.md).

**Every claim carries its evidence class.** An entry's `Provenance:` opens `witnessed` or `read`;
the body leads with the symptom and states a cause only where it was shown.
*Origin:* the same false-rejection study — symptom claims held at 93–100 %, cause attributions at
44–75 % (v0.5.4; **measured** in the literature, adopted as a rule here).
*Stated in:* `skills/writing/SKILL.md` § What an ask rests on, and `close-out.md` § Writing an
entry for the `Provenance:` line.

**Reading the report is never a license to act on it.** A phase's agents write in the report and do
none of the work an entry describes; reconciling it is the wrap-up's; the operator answers the
document in Pilot, and the run's continuation carries the answers out.
*Origin:* the scope-bleed argument — a writer "fixing while here" what an earlier phase reported
turns the report into a second work queue (**ruled**, `close-out.md` § Who writes what).
*Stated in:* `close-out.md`.

## Git and gates

**The per-phase gate runs each gated project's tests and its lint; lint, build and test run whole,
per component, once the last phase has merged; a branch whose gates are red is not pushed.** That
full test run is made before the slice review and routed until it holds no red. Then it stands, and
rides the review's and Acceptance's dispatches as deterministic fact: what is written after it passes
a gate over what changed. In a repository with several apps it is of whole apps, those that the slice
changed and those that its plan names, and the others are on its record as left out, never as green.
Made again for what a merge brought, it is of those apps of the slice's alone that the merge touches,
one that others moved a change of the slice's into among them, where the project says which libraries
its apps use. The rest is told as not tested on the merged tree.
A red's road is a table (`red_run.py`), with the test-fixer's measurement as its one judgment.
*Origin:* slice 152 reached the completion consult with a known-red manual build "owed to the doc
phase"; the consult answered `complete`, the test phase pushed, and CI failed a build the tree could
never pass (comment above `_sweep_targets` in `run_sweep.py`; **measured**). The per-phase gate
stayed test-only by operator ruling from v0.7.5 — a per-phase lint taxes every phase to save the one
that fixes it — until 0.9.145. PilotApp slices 008 and 020 showed the price of that: a frontend's
type check and eslint were not in the gate while the plans said "tsc is green at this phase's gate",
so reviewers ran lint by hand or static errors waited for the sweep (**measured**). Since 0.9.145
the gate lints what it tests. The one full run that stands is the tail redesign's: before it any
commit had the suites run whole again, some five times a slice, and a consult ruled on each red
(**measured**, PilotApp's 78 slices; [`improvements.md`](improvements.md) § 9). That it leaves out
an app is v0.11.2's (**ruled**): what a slice can break beyond the apps it changes is named in its
plan, since a rule that runs every app for it would soon have "all tests running regularly" again.
That a merge has no unrelated app tested again is v0.11.3's (**ruled**). A break between two apps that
this misses is left to the build of the push.
*Stated in:* `run-phase.md` § The per-phase round, `run-tail.md` § Full test run, § A red full test
run and § The gates after the full test run.

**What writes comes first; then the slice goes out once.** The full test run, the review, the
wrap-up and the docs are over before anything is pushed. The build that push starts is the second
full run of the suites, and what it deploys is what Acceptance rules on.
*Origin:* the wrap-up and the docs used to follow the test phase, so product code or tests changed
after its clean verdict in 21 of PilotApp's 25 recent slices, and went out in a second push whose
build and rollout nothing read (PilotAppSpecs `research/post-coding-tail/findings.md` § 1;
**measured**). The operator ruled one push, behind the wrap-up and the docs (**ruled**,
`docs/research/tail-redesign-plan-2026-12-23.md` § 9, R1 and R6). What it gives up: the docs are
written before the slice is proven on the deployed stage.
*Stated in:* `run-tail.md` § After the last phase.

**The driver delivers; a plan can hold a repo's push.** The driver pushes each repo in the plan's
order and follows its build and rollout to the end, with no session waiting. Where the project names
no command that follows a build, where the plan says so, or where origin cannot be taken in,
Acceptance's session pushes and the driver checks that it did. What a push must not carry stops it:
an entry of the close-out report that is owed before the push, and a hit of the project's own check.
Each is the operator's to clear, since the driver takes no commit out of merged history. `plan.md`'s
`## Push holds` is a section the driver parses, as `## Push order`, `## Apps that run too` and
`## Driver rulings` are.
*Origin:* until the tail redesign the driver checked pushes and made none in a project with a test
phase, since a multi-repo slice may need an order only the agent running the verification knew. That
order is the plan's now, and of the test phase's 45 minutes 34 were a session waiting for the build
(**measured**, at the median). "If you can move waits to the driver, then by all means" (**ruled**,
the plan's § 9, R7; R9 for the check). The hold is older:
slice 135 held `../HelmCharts` by ruling (a push there deploys dev and prd together);
the test agent honoured it, was nudged twice, the driver bailed `unpushed`, and the run session
pushed 38 seconds later — `IaC/HelmCharts` #5668 deployed both stages and `kubecoder@prd`
crash-looped (v0.8.0; **measured**).
*Stated in:* `run-delivery.md` § Delivery, `project-contract.md` § Delivery, `plan-template.md`,
`skills/run-slice/SKILL.md` § The continuation.

**A ruling that bends a driver rule needs a machine-readable half.** The driver doesn't read
prose, so a ruling it must obey — waive a target's gate, accept a red row, go on past a review,
authorize prd — is a `## Driver rulings` bullet beside the words in Requirements / rulings. The gate
waiver is keyed per target, not per phase, so one bullet reaches the phase gate, the full test run
and every gate after it alike.
*Origin:* Ansible slice 030 ruled "the Jenkins build is the gate" for a sibling that its environment
couldn't test. Jenkins went green, but the driver's gate spent three fix rounds and bailed
`blocked`, and the test phase's red-row rule deadlocked against the same ruling (v0.9.50;
**measured**).
*Stated in:* `run-loop.md` § Driver rulings, `plan-template.md`.

**One driver per slice; a phase branch is reconciled against its record.** A `flock` on the slice
folder; every commit the record vouches for must still be on the branch, or the base decides, or
the run bails `lost_work`.
*Origin:* slice 148's P2 gated green on commit `6373316` and round 2 started from a tree with none
of that work — two drivers were running the slice at once in two environments sharing the spec
repo but not the code checkout (v0.9.1; **measured**).
*Stated in:* `runner-state.md`.

**Never call a commit missing from a tree you have not fetched.** Preflight pulls once before a
run, and in it the driver fetches the repo a phase targets before it dispatches the writer. Any other
repo an agent reads holds refs as old as its clone. Origin's commits come into a base at the
driver's own points: a fresh phase's start, and, as `[devlock] take_origin` has it, before the full
test run and before a push. Planning goes further: what it says another repository holds today is read
at that repository's origin, and `grounding.md` names the commit.
*Origin:* one run's executor called a sibling-repo commit that had been on `origin/main` for a
day "absent from origin" and raised a Blocker over it (`run-phase.md` § The per-phase round,
*Fetch*). Preflight owning the pull is v0.9.13. Taking origin before the push is v0.10.167: PilotApp
slice 094 waited 69 minutes for the dev lease with another slice's push already on origin, and its
own 41-minute gate would have fitted inside that wait (**measured**). Planning's rule is v0.11.12: one
that read a mirror, which copies GitHub once a night, asked the operator for a fix made that same
afternoon (**ruled**).
*Stated in:* `run-phase.md` § The per-phase round and `run-delivery.md` § Delivery,
`agents/code-writer.md` rule 9, `agents/plan-preparer.md` step 2,
[`preflight.md`](../../plugins/dev/docs/preflight.md).

**Never work around an environmental problem — report `blocked`.** A missing tool, a dead
service, a broken harness is the operator's, and an agent that improvises past it hides the fault.
*Origin:* a standing bound of every agent definition since the July 2026 redesign (**ruled**).
*Stated in:* `agents/code-writer.md` rule 8, `docs/AUTHORING.md` § Agent definitions.

## Dispatch and delegation

**The dispatch carries the deterministic facts; the agent reads what they point at.** The
code-writer gets a rendered digest of the plan for its phase, not "read the plan"; the doc-writer
gets the slice's diff on disk, the plan digested whole and the close-out verbs with their argument
shapes.
*Origin:* code-writer sessions read the whole plan in 182 of 184 corpus sessions and then spent a
median 14 turns before the first edit re-deriving what the driver already held (v0.9.7;
**measured**). The digest is 30 KB at the median phase against a 45 KB plan. Doc-writer sessions
round-tripped a 26 k-character diff through a file three times and spent turns on `--help`
(v0.9.9; **measured**).
*Stated in:* `run-phase.md` § The per-phase round and `run-tail.md` § Doc phase.

**Delegate the reading, keep the judgment; receipts and conclusions, never evidence; delegate,
then yield.** A sub-agent returns a conclusion, not the material; every verdict stays with the
dispatcher; a role that dispatches ends its turn with nothing else in flight.
*Origin:* evidence handed upward sits in the caller's context for the rest of the session — the
cost the delegation existed to avoid. The yield rule came from the doc-writer sessions read for
the doc-phase rework: every survey report landed 18–49 turns after dispatch, past the writer's
first edit, at 15–21 % of the session (`docs/research/doc-phase-plan.md` § 1; **measured**).
*Stated in:* [`agent-dispatch.md`](../../plugins/dev/docs/agent-dispatch.md) § Nested delegation.

**No per-task model routing: Opus at `xhigh` everywhere, two roles pinned to Sonnet.**
*Origin:* two measured failures. The graded writer lane of v0.3.0, retired with the task folders in
v0.4.0, "bought nothing on an inflated base, and 'mechanical' routing produced Opus redos whenever
mechanical turned out to mean judgment" (`agent-dispatch.md`). The plugin's own trial — stepping the code-writer's first round
down to `high` on small-shape plans — moved only output tokens, about 20 % of a round's cost, for
a saving of at most 1 % of a slice against one witnessed 4 % rework strike, and was withdrawn
(v0.7.0 → v0.7.3; **measured**, then **ruled**). Moving every Opus role to `high` in v0.9.71
was withdrawn the same day in v0.9.72 on the operator's tests of its four slices (2026-10-03,
**ruled**; `docs/research/model-effort-read-2026-10-03.md`).
*Stated in:* `agent-dispatch.md` § Models.

**A timeout is a bail, not a retry; a usage-limit kill is not an agent outcome.** A stuck agent
is surfaced; a session limit is slept out and the same round redispatched, and any other account
limit halts the loop, nothing counted.
*Origin:* masking a stuck agent hides the problem; counting a killed session as a redo would trip
caps and fuses on an event that was not the agent's (**ruled**).
*Stated in:* `agent-dispatch.md` § Timeouts and § Account usage limits.

## Text, authorship and portability

**State every claim once.** Before adding prose, search for what already says it; two copies
diverge, and agents reading different copies behave differently.
*Origin:* the 2026-07-10 docs diet ("state every fact exactly once; no recap sentences"), then
applied to configuration in v0.9.0: adding a second file beside the `CLAUDE.md` contract lines
"would have left two places a project says how its pipeline behaves, and the first bug is a repo
whose two answers disagree" (**ruled**).
*Stated in:* [`docs/AUTHORING.md`](../AUTHORING.md) § Single source of truth.

**Rulings are living text; no correction chains.** A ruling that corrects an earlier one replaces
it in place; git and the review files hold the history. The same "delete, don't tombstone" the
code follows.
*Origin:* a superseded ruling kept alive with a correction after it is read by every downstream
session as two rulings (**ruled**; the plan reviewer flags it, item 6).
*Stated in:* `plan-template.md`, `agents/plan-reviewer.md`.

**An agent without a `description` is silently not registered.** Dispatches fall back to
`general-purpose` with no error.
*Origin:* the dev agents once shipped with only a `name`, on the theory that name-dispatched
agents need no description, and every run silently fell back to `general-purpose` — the files
were present and valid (2026-06-19 commit "agents require a description to register";
**measured** the hard way).
*Stated in:* `docs/AUTHORING.md` § `description` is mandatory.

**Never hardcode a project; never parse the manifest — only `kc` reads it.** Each project
describes itself through `.kubecoder/project.yaml` and `.aiworkflowrc`, both enforced by
preflight.
*Origin:* the plugin rework's decision (`plugin-plan.md` § 1): every Jinja blank and per-repo
constant of the template era became either a `kc` call or a line in the project's own contract.
Onboarding a second project (Ansible) then showed the test, doc and devlock phases had to be
switches, not KubeCoder-shaped defaults (v0.9.0).
*Stated in:* [`architecture.md`](../architecture.md);
[`project-contract.md`](../../plugins/dev/docs/project-contract.md).

**No item is ever closed by machine judgment alone; the operator's words are recorded verbatim.**
Triage recommends and the operator closes; requirements land in `slice.md` and rulings in
`plan.md` in the operator's own words; answers are quoted as written, never paraphrased or
completed.
*Origin:* triage's rubric was honed against the research corpus's judge-mode bias and sycophancy
findings (v0.4.4) — the rubric went in 0.9.60, the rule stayed: a proposed close rests on the
source, an operator ruling or a research verdict, never on the session's belief; the plan reviewer names a dropped, softened or substituted requirement "the
worst defect this review exists to catch", because nothing downstream checks the plan against
`slice.md` again (**ruled**).
*Stated in:* `skills/triage/SKILL.md`, `plugins/dev/docs/pilot.md` § The continuation,
`close-out.md` § The continuation, `agents/plan-reviewer.md`.
