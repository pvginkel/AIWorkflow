# AIWorkflow — the `dev` plugin marketplace + workshop

This repo is a **Claude Code plugin marketplace**. It hosts the slice-development workflow as an
installable plugin (`dev`), and it is the workshop where that workflow is measured and improved.

The workflow used to be a template you copied into each project and filled in. It is now a **plugin
you install once** into `~/.claude`; each project describes *itself* through its
`.kubecoder/project.yaml` manifest (read by `kc`) and an `.aiworkflowrc` at its root. This version
targets the **KubeCoder environment** — it is kc-native and expects `kc` on PATH (always true inside
a KubeCoder pod).

## The `dev` plugin

The slice pipeline: **`/dev:triage` → `/dev:plan-slice` → `/dev:run-slice`**.

- **Triage** is the operator's own chat skill. It files a batch of cards and findings as slices,
  the questions first and the slices as their consequence.
- **Planning and the run are stages.** Pilot, the project manager, runs each as a work item. The
  skill puts every ask it has into a document Pilot shows the operator, ends its turn, and
  carries the answers out when Pilot writes them back
  ([`pilot.md`](plugins/dev/docs/pilot.md)). The close-out is the run's continuation, not a
  step of its own. Without Pilot, the skill prints each document's path and the operator answers
  in the file.
- **`/dev:refactor` is a third stage,** the ad hoc refactoring run. Planning refuses while the
  refactor check finds something over the project's bars, a file over its line limit or, with
  qlty on, a function over its complexity bar or identical code, and this stage fixes it: it
  writes a slice with no plan loop and no phases, and runs it as `/dev:run-slice` does, the run's
  Refactoring step appending the phases from its own count. One or two functions over the bar and
  nothing else take a plain commit instead.
- **Beside them,** `/dev:onboard` brings a repo onto the pipeline, and `/dev:arch-design`
  writes a design with its options.
- **Two skills are no workflow.** `/dev:document-format` is the format of a document Pilot reads,
  and `/dev:writing` is how everything the operator reads is written.

`plan-slice` has the plan-preparer ground the slice and put its requirements asks, then
drives a plan-writer/plan-reviewer round (`plan_loop.py`) to a reviewed **phase queue**;
`run-slice` launches a kc-native run loop (`run_loop.py`) that takes each phase through a bounded
loop — fetch → branch → code-writer → gate + test-fixer → ff-merge → `✅ DONE`. After the last phase
everything that writes comes first, and only then does anything go out:

1. **Refactoring** — what the repo holds over the project's `[refactor]` bars, fixed in phases the
   driver appends.
2. **Full test run** — lint, build and test of every component, or, in a repository with several apps,
   of those apps that the slice changed or its plan names. Each red is routed by rule: the test-fixer,
   a phase the driver appends, a card request, or the operator.
3. **Slice review** — one, of the whole slice. Its blocking findings are fixed in phases the driver
   appends, funded by rule, three rounds before the operator is asked.
4. **Wrap-up** of the close-out report, then the **Doc phase**.
5. **Delivery** — the driver gates what was written since the full test run, pushes once and follows
   each build and rollout to its end. A project that names no command for that has the next step's
   session push and wait.
6. **Acceptance** — a short session rules every acceptance criterion on what was delivered.

The run's continuation makes what the operator ruled `fix now` in a fixes pass, which the driver
delivers the same way. Every agent is a headless `kc session`. Both loops run inside the stage's turn
and stop at a question with a document for the stage to register. The gate is `kc project test` and
`lint`, run by the loop itself: detecting green needs no model, only fixing red does. **Files are
durable; sessions are ephemeral;** scripts drive, agents judge.

**The plan is the queue.** One `plan.md` per slice holds phases as `### P<id> — <title>` headings,
each opening with a `Target:` line naming a `kc project list` component, a sibling repo or a
`github:<owner>/<repo>`. Document
order is authoritative; only the driver stamps a phase done. Every agent in the loop may edit the
plan — appending a phase is how work grows, bounded by a generation bar (work the plan owes
first, blocking work only after, then the operator). **Everything out of the loops' scope goes in
one close-out report per slice**
(`close-out.json`, rendered at the run's end as `close-out.md`, the document Pilot reads, and
`close-out-record.md`; created at planning, written by every agent as it goes): nothing from a
run is carded per finding. The author of an entry labels what it is, a table in the tool routes
it, the operator answers what comes to them in Pilot and the run's continuation carries the
answers out.

- **`plugins/dev/`** — the plugin: 8 skills, 9 agents, the contract docs ([below](#docs)), and the
  tools: the two drivers, `run_loop.py` and `plan_loop.py`, and the modules and commands beside
  them, with their suites. A file's docstring says what it does, and
  [`docs/architecture.md`](docs/architecture.md) maps them all.
- **`.claude-plugin/marketplace.json`** — makes this repo installable.

`kc project test` and `kc project lint` gate the plugin from this repo — the suites are the reason
the workflow is safe to change here.

### Install

```
/plugin marketplace add <this repo>     # e.g. /plugin marketplace add /work/AIWorkflow
/plugin install dev@aiworkflow
```

Then make a repo adoptable — author a `.kubecoder/project.yaml` and an `.aiworkflowrc` (where the
spec repo, the procedure docs and the optional phases live). Preflight enforces the whole
contract and tells a new repo exactly what is missing. See **[`docs/ADOPTING.md`](docs/ADOPTING.md)**.

## The workshop

- **`plugins/dev/tools/turn_profile.py`** — what a run's turns *did*: over a session transcript
  that `turn_replay.py` replays turn by turn, it classifies each turn, by role. They ship with the
  plugin rather than living here because the labeller imports them; several readouts under
  `docs/research/tools/` build on the same replay.
- **`workflow-improvements/`** — the R&D / evidence trail behind the workflow's design: the July
  2026 cost investigation and the plan it produced, frozen as written. It describes the task
  runner that preceded the plugin, not the loops that run today; the story since is
  [`docs/rationale/history.md`](docs/rationale/history.md).
- **`archive/quality/`** — the retired quality capability (`quality-improver`,
  `quality-issue-finder`, `refactor-audit`) and the `code_health` grader, one folder per source
  project because the copies drifted apart. Parked while the tool is rebuilt; `/dev:onboard` sweeps
  each project's copies in here. See [`archive/quality/README.md`](archive/quality/README.md).

## Docs

- **[`docs/ADOPTING.md`](docs/ADOPTING.md)** — install the plugin and make a repo adoptable
  (manifest + `.aiworkflowrc`), with a worked example.
- **[`docs/architecture.md`](docs/architecture.md)** — the map of the plugin's tools, agents, skills
  and docs, and the ideas that explain most design choices.
- **[`docs/settled-rulings.md`](docs/settled-rulings.md)** — the operator's decisions that the code
  cannot show, each with its grounds.
- **[`docs/change-discipline.md`](docs/change-discipline.md)** and
  **[`docs/slice-doc-plan.md`](docs/slice-doc-plan.md)** — what every change to the plugin obeys, and
  which docs a slice of this repo brings up to date. Its `.aiworkflowrc` names both.
- **[`docs/AUTHORING.md`](docs/AUTHORING.md)** — the durable rules for writing/maintaining agents,
  skills, and docs so they stay lean and drift-free.
- **[`docs/rationale/`](docs/rationale/README.md)** — the explanation layer: why the pipeline is
  shaped the way it is, with the incidents and numbers behind each rule — the flow in one read, the
  design principles, the history and reversals, the improvement catalogue, how runs are measured,
  how the research literature was used, the close-out report's case, and how planning came to
  its documents.
- **[`plugins/dev/docs/`](plugins/dev/docs/)** — the plugin's own contract: `pilot.md` (a stage
  as a Pilot work item: the turns, the brief, the documents, the continuation), `run-loop.md` (the
  phase queue, and the way in to `run-phase.md`, `run-tail.md`, the steps after its last phase, and
  `run-delivery.md`) with `runner-state.md` and `state-json.md`, `plan-loop.md`,
  `plan-template.md`, `agent-dispatch.md`, and `close-out.md` / `close-out-template.md` (the
  per-slice report every agent writes its out-of-scope observations to) beside it, plus
  `project-contract.md`, `preflight.md`, `spec-tree.md` (the rule for every commit into the
  shared spec tree and for citing a line) and `labeller.md` (the command Pilot's analysis
  dashboard runs for the workflow's labels of every transcript, and its replay check) with
  `labeller-rules.md`.
- **[Fieldnotes](https://github.com/pvginkel/FieldnotesApp)** — a cross-project observation store
  beside the workflow, in a repo of its own: agents post what got in their way while working —
  what is about the work stays in the slice's close-out report — and a scheduled reconciler
  curates it into a triage queue the operator rules on in the app. It is developed in a KubeCoder
  environment of its own, with its design note and slices in `pvginkel/FieldnotesAppSpecs`.
- **[`CHANGELOG-workflow.md`](CHANGELOG-workflow.md)** — the plugin's changelog.
