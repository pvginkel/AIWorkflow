# Architecture

The map of the `dev` plugin: its tools, agents, skills and contract docs, the ideas that explain
most design choices, and where a run's record is.

- **`plugins/dev/tools/`** — the drivers, each with a `test_*.py` beside it. `run_loop.py` (~23k
  lines) and `plan_loop.py` carry most of the logic, and their suites ~40k of the ~81k lines of
  suite. Beside them:
  - **The run loop's leaves:** `run_prompts.py` (its prompts, and the lines they are filled with)
    and `loop_errors.py` (`Bailout`, `Halted` and the fixes pass's leave-out). A step in a module of
    its own takes what it needs from these two and the `RunLoop` it works for as `loop`: an import
    of the driver would load a second copy of it.
  - **The run after its last phase, a module a step or a question:** `run_tail.py` (the steps and
    their names, the mark of the tail a run takes, the refusal of one an older plugin began),
    `red_run.py` (the full test run, and the road of each red in it: the test-fixer, a red phase, a
    noted card, the operator's question), `take_back.py` (what a wrap-up wrote in the store and
    `verification.json` taken back, others' writes kept), `owed.py` (the hold before anything goes
    out, on what the close-out report still owes) with `let_out.py` (what a push took out, which it
    asks nothing about again), `another_run.py` (what another run left on a base that this one is
    about to push) and `push_ask.py` (a repo that nobody was asked about, with no grant for a push
    that deploys, in a run and in its fixes pass), `delivery.py` (the slice's push by the driver: the gate before it, the
    project's own commands, each build followed to its end), `check_table.py` (which of the project's
    checks run before a push, a slice's own edit of them held against it, and the row each run has
    beside its repos), `by_hand.py` (the checks that have not read a push which is the operator's),
    `project_command.py` (a project's command run, and ended with all it started), and
    `fixes_delivery.py` (the fixes pass's delivery).
  - **What several steps ask:** `slice_commits.py` (whose a commit is, and which push took it out),
    `held_elsewhere.py` (a component whose files another repo holds), `history_rewrite.py` (the
    record moved onto commits that somebody rewrote), `over_a_stop.py` (what somebody else
    did in the repos, over a stop, as the run comes to work there and while a phase's gate runs) and `put_aside.py` (what the
    driver takes out of a repo, kept).
  - **The stores and the contract:** `asks.py` (the store of a stage's asks, rendered as the
    document Pilot reads, and the read-back of the answers Pilot writes into it), `close_out.py` (the
    close-out report: its store, the policy tables that route an entry from its labels, the
    rendering; imported by both loops), `checks.py` (an action's checks: the vocabulary the store
    holds a check to, and its evaluation, which the run loop runs on the actions owed before a run),
    `project_config.py` (the `.aiworkflowrc` schema and its read), `preflight.py`,
    `github_target.py` (the `github:` Target's scratch clone), `spec_check.py` (the spec repo's
    phase gate), `redact_secrets.py` (the `kind: Secret` stubbing of every diff the driver hands an
    agent), `pilot_progress.py` (a loop's steps as Pilot shows them), `debrief.py` (a loop's debrief
    file: every dispatch's own account, an entry each, beside its state file, and the stage
    session's, handed to Pilot at the loop's end), `long_run.py` (a long command run detached and
    waited on in chunks under the prompt cache's five minutes).
  - **For the skills:** `allocate-next-slice.sh`, `close_slice.py`, `slice_cards.py` (triage's check
    that every card a `slice.md` quotes in full matches the dump), `find_quote.py` (a citation's
    check: where a quoted line stands in its file, whitespace and line breaks collapsed),
    `refactor_check.py` (what in a repo owes a refactor: the files over its `[refactor]` table's line
    limit and, with `qlty = true`, the functions over its complexity bar and the identical code qlty
    finds, which preflight refuses planning on and the run loop fixes), `refactor_slice.py` (the
    slice `/dev:refactor` writes for what that check finds, its plan with no phases).
  - **For Pilot's dashboard:** `labeller.py` (the command it runs for the workflow's labels of every
    transcript, from the run records: its verbs, and `check`, the replay check over the home's
    transcripts; with `labeller_version.py`, its own version, `labeller_vocab.py`,
    `labeller_files.py`, `labeller_records.py`, `labeller_tools.py`, `labeller_engine.py` and
    `labeller_check.py`, `labeller.md`), `turn_profile.py` (the transcript replay and turn classifier
    the labeller reads), `seed_run_records.py` (a run-once copy of old slices' state files, their
    facts (`slice.json`) and the history's groups into the run records, the loops' record of every
    run in the plugin's data folder, `runner-state.md` § The run records), `seed_timings.py` (a
    run-once send of a repository's past runs' step timings to Pilot's `seed_step_timings`, from its
    spec repo's completed slices, for the estimate's history; `pilot.md` § The progress).

  Suites load their subject via `importlib.util.spec_from_file_location` (`tools/` is not a
  package) and fake sessions, git, `kc` and the gate — no agent is ever spawned by a test.
- **`plugins/dev/agents/`** (9) and **`plugins/dev/skills/<name>/SKILL.md`** (8) — the dispatched
  roles; the three stages Pilot runs and the operator's chat skills; `document-format`, which a
  session loads to write a document Pilot reads; and `writing`, which every writer for the
  operator loads.
- **`plugins/dev/docs/`** — the **canonical contract** for all of the above: `run-loop.md`,
  `plan-loop.md`, `runner-state.md`, `plan-template.md`, `agent-dispatch.md`, `close-out.md`,
  `close-out-template.md`, `project-contract.md`, `preflight.md`,
  `spec-tree.md`, `pilot.md`, a stage as a Pilot work item, and `labeller.md`, the labeller's
  contract with Pilot's collector. Behaviour
  changes here and in the code together; a doc that describes a loop the code no longer runs is a
  defect.

Four ideas span the files and explain most design choices:

1. **The plan is the queue.** One `plan.md` per slice holds phases as `### P<id> — <title>`
   headings opening with a `Target:` line (a `kc project list` component, a sibling repo path, or
   `github:<owner>/<repo>`, which the driver clones into `/work/scratch`).
   Document order is authoritative, ids are labels, every agent in the loop may edit the plan — and
   **only the driver stamps `✅ DONE`**.
2. **Files are durable, sessions are ephemeral; scripts drive, agents judge.** Deterministic work —
   gates, git, caps, stamping, parsing — stays in Python; judgment goes to a dispatched agent.
   Detecting a green suite needs no model, only fixing red does.
3. **Every agent is a headless `kc session`,** spawned through `kc_session.run_kc_session` (the plan
   loop calls it too). Opus at `xhigh` everywhere via explicit flags, except the always-Sonnet
   agents (`test-agent`, `test-fixer`) which pin `model:` in their own definitions.
4. **The loops bail, they don't chat:** exit 3 = error, exit 4 = operator question, exit 7 =
   halted, at Pilot's halt file or an account usage limit. An exit 4 leaves a document the stage registers with Pilot
   (`plugins/dev/docs/pilot.md`). `state.json`, `bailout.json` and the exit code are the entire
   interface to the stage's session — loop stdout never reaches it. What an agent noticed about the work but the loop will not act on has one
   destination — the slice's close-out report (`plugins/dev/docs/close-out.md`), where its
   author labels it and a table routes it — never a tracker card per finding. What got in its
   way while working goes to Fieldnotes instead (the host's `~/.claude/CLAUDE.md`), which is
   why every dispatched role is spawned with that MCP server.

**Portability is the constraint on every change.** The pipeline is generic; each project describes
itself through `.kubecoder/project.yaml` and an `.aiworkflowrc` (TOML at the repo root: the spec
repo, the procedure docs, and which phases the project runs at all), both enforced by
`preflight.py`. Never hardcode a project's names, paths, tracker or tooling into the plugin, and
never parse the manifest directly — only `kc` reads it.

## Reading a run

A slice's record is its folder in the project's spec repo
(`slices/completed/NNN_slug/`): `log.txt` is the driver's narration, `state.json` is per
`runner-state.md`, `phases/P*/` holds each writer round's result files and `review/` the
slice review's (`code_review_r<N>.md`, `review_result_r<N>.json`, `diff_r<N>/`; per phase in
`phases/P*/` before 0.10.145), `sweeps/r<N>/` each full test run's and `delivery/r<N>/` each round
of Delivery's, beside `plan.md`,
`slice.md`, `verification.json` and the close-out report — `close-out.json`, the record, and
the `close-out.md` rendered from it (Markdown only before 0.9.57; the document Pilot reads,
with `close-out-record.md` beside it, from 0.10.2).
`close_out.py list|show|worklist <slice_dir|close-out.md>` reads the report; `state.json`'s
`plugin_version` says which plugin ran it. A round whose session died
without a verdict leaves no history row — `log.txt` shows `[result] Done` with no `→ verdict`
line — so it is absent from the report; read it from the transcript with
`turn_profile.replay`.
