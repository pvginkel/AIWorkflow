# Architecture

The map of the `dev` plugin: its tools, agents, skills and contract docs, the ideas that explain
most design choices, and where a run's record is.

- **`plugins/dev/tools/`** — the two drivers and the commands, in modules by subject, with their
  suites. Each module has its line [below](#the-tools).
- **`plugins/dev/agents/`** (9) and **`plugins/dev/skills/<name>/SKILL.md`** (8) — the dispatched
  roles; the three stages Pilot runs and the operator's chat skills; `document-format`, which a
  session loads to write a document Pilot reads; and `writing`, which every writer for the
  operator loads.
- **`plugins/dev/docs/`** — the **canonical contract** for all of the above. Behaviour changes here
  and in the code together; a doc that describes a loop the code no longer runs is a defect.
  - The run: `run-loop.md`, the way in, with `run-phase.md` (a phase's round), `run-tail.md` (the
    steps from Refactoring to the docs) and `run-delivery.md` (Delivery, Acceptance and the fixes
    pass).
  - What a run writes down: `runner-state.md` (the run records, the exits, the resume) and
    `state-json.md` (the keys of `state.json` and the files beside it).
  - The planning: `plan-loop.md` and `plan-template.md`.
  - The close-out report: `close-out.md` and `close-out-template.md`.
  - What a project provides: `project-contract.md` and `preflight.md`.
  - `agent-dispatch.md`, how a role is spawned; `spec-tree.md`, the rule for a commit into the spec
    repo and for citing a line; `pilot.md`, a stage as a Pilot work item.
  - `labeller.md`, the labeller's contract with Pilot's collector, and `labeller-rules.md`, how it
    labels.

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

## The tools

`plugins/dev/tools/` is a folder of scripts, no package: a script puts the folder on the path and
imports the modules beside it. Below is what each module is for. How it works is in its docstring.

- [The run loop](#the-run-loop), a class made of a module per step
- [The plan loop](#the-plan-loop), made the same way
- [What both loops stand on](#what-both-loops-stand-on)
- [The stores and the contract](#the-stores-and-the-contract), the asks, the close-out report and
  what checks a project's files
- [Commands the skills run](#commands-the-skills-run)
- [For Pilot's dashboard](#for-pilots-dashboard)
- [The suites](#the-suites)

### The run loop

`run_loop.py` is the command, with its dry run, and `RunLoop`, which has a constructor and nothing
else: its methods are those of the classes it inherits, each in a module of its own named
`run_<subject>.py`. Three rules hold it together:

- **No module imports `run_loop.py`.** It runs as `__main__`, so an import would load a second copy
  of it. What the driver and a module both need stands in a leaf, as `Bailout` does in
  `loop_errors.py`.
- **A method is reached through `self`**, whichever module has it, so its name is unique over all
  the classes. Of two with one name, that of the class `RunLoop` lists first would win, and neither
  the lint nor an import says so.
- **A function outside the class that works for a run takes its `RunLoop` as `loop`.**

**The run as a whole:**

- `run_course.py` — a run from its lock to its end, with the steps in their order
- `run_start.py` — what a start is refused for
- `run_stops.py` — a bail, a halt, and a question that a killed driver never put
- `run_tail.py` — the steps after the last coding phase and their names, the mark of the tail a run
  takes, the refusal of one that an older plugin began
- `run_state.py` — `state.json` with its history rows, the exit, the log
- `run_project.py` — the project: its repo, its `.aiworkflowrc`, its devlock
- `run_plan.py` — the plan as a run loads it and stamps it
- `run_rulings.py` — the plan's push holds and driver rulings
- `run_extra_apps.py` — the apps the plan has run too, held against the repos that have them
- `run_targets.py` — what a phase's `Target:` stands for
- `run_needs.py` — what a run needs before its first dispatch: the actions owed, the tools, the
  services, the setup
- `run_repos.py` — git in the run's repos, and how the run stands in each
- `run_origin.py` — the fetch, and a moved origin taken into a base
- `run_landed.py` — the range each phase landed, and the commit each repo stood on before the slice
- `run_appended_phases.py` — the phases that join the plan while the slice runs
- `run_progress.py` — the steps Pilot shows of the run
- `run_report.py` — the driver's own part in the close-out report
- `run_spec_push.py` — when the run pushes the spec repo

**A session and a gate:**

- `run_sessions.py` — a role's session, from the checks before it to its history row
- `run_reattach.py` — a round that a stop cut short, taken up again
- `run_dispatch.py` — what a phase's dispatches carry beside their prompt
- `run_diffs.py` — the commits that a phase's `Review:` file lists, and a test-fixer's diffs
- `run_gate.py` — a phase's gate
- `run_gate_scope.py` — which components, tests and checks a gate takes in
- `run_gate_command.py` — one command of a gate, and the reds that are the environment's
- `run_greens.py` — the greens on record, and which of them stands for a command

**A phase:**

- `run_phase.py` — the plan worked front to back, and one phase from its branch to its merge
- `run_branch.py` — the phase's branch held against its record, and its merge base
- `run_worktrees.py` — the linked worktree that a shared repo's phase works in
- `run_handover.py` — what a code-writer hands back beside its commits
- `run_merge.py` — the merge, and the rebase onto a base that moved
- `run_github.py` — a phase whose Target is a GitHub repo, and its scratch clone
- `run_red_gate.py` — the road of a red gate until it is green, over a stop too
- `run_measurement.py` — a red gate measured before anyone edits
- `run_on_base.py` — red commands run on the commit before the work they are red on
- `run_gate_fixer.py` — the test-fixer's round on a red gate

**Refactoring and the full test run:**

- `run_refactoring.py` — the refactor check's count after the last phase, and the phases for it
- `refactor_split.py` — the section of such a phase in the plan
- `run_sweep.py` — the full test run and its record
- `run_sweep_apps.py` — which apps it is of, in a repo with several
- `run_sweep_merge.py` — which of them origin's commits have it run again, where the project says what
  its apps use, which stay as an earlier run had them, and which hold the slice's change by now
- `run_left_out.py` — an app it left out, at the gates after it: whether it still is, and that nothing
  takes it for green
- `run_sweep_owed.py` — whether it has to be made, or made again, where and why
- `run_sweep_course.py` — that run under way: each command behind a look for Pilot's halt, and the run
  that goes on after one
- `run_sweep_command.py` — one command of it
- `run_sweep_rerun.py` — a red suite run once more, and on the commit before the slice
- `run_sweep_rows.py` — a row of it, as the rulings leave it and as a dispatch says it
- `run_sweep_fixer.py` — the test-fixer's round on a red suite
- `red_run.py` — the road of each red: the test-fixer, a red phase, a noted card, the operator's
  question
- `same_red.py` — which red is the same one again: a build's by the tests or the stages it named, any
  other by its suite

**The slice review:**

- `run_slice_review.py` — the review, round by round
- `run_review_diffs.py` — the diff files the reviewer reads
- `run_diff_sections.py` — what those and the doc-writer's are made of alike
- `review_funding.py` — which findings fund a fix phase, and which go to the operator
- `run_fix_phases.py` — the fix phases that the findings fund
- `run_review_question.py` — the findings no phase takes, and the question to the operator

**The wrap-up and the docs:**

- `run_wrap_up.py` — the wrap-up, from its work list to its branches landed
- `run_wrap_up_session.py` — what its session is handed, and its dispatch
- `run_wrap_up_gate.py` — the gate on its commits
- `run_wrap_up_red.py` — whose a red under that gate is
- `run_wrap_up_left_out.py` — the wrap-up left out of the landing
- `run_take_back.py` — when what a wrap-up wrote in the slice's folder is taken back
- `take_back.py` — how it is told from others' writes there, which stay
- `run_docs.py` — the doc phase and the doc-writer's round
- `run_docs_landing.py` — what the doc-writer leaves, and its merge
- `run_doc_diffs.py` — the diff files the doc-writer writes from
- `run_doc_origin.py` — what the doc-writer is told of origin's commits that its docs are written
  without
- `run_doc_gate.py` — the gate over what is written after the full test run

**Delivery**, the slice's push by the driver:

- `delivery.py` — one round of it, and how it ends
- `run_delivery.py` — the run's calls into it
- `owed.py` — the hold before anything goes out, on what the close-out report still owes
- `let_out.py` — what a push took out, which the hold asks nothing about again
- `another_run.py` — what another run left on a base that this one is about to push
- `push_ask.py` — a repo that nobody was asked about, with no grant for a push that deploys
- `by_hand.py` — which of the project's checks have not read a push that is the operator's
- `check_table.py` — which of the project's checks run before a push, whatever the slice's own edit
  of them took out
- `run_push_origin.py` — origin taken before the push
- `run_delivery_reds.py` — a build's failing tests run here, and a red of the gate held against what
  the run has
- `run_delivery_measurement.py` — a red gate over a selection, measured
- `delivery_rounds.py` — a round opened and over, and who delivers in it
- `delivery_turns.py` — which repo is next, and what goes out before it
- `delivery_order.py` — the push order the plan gives
- `delivery_repos.py` — what each repo would push, and what it is owed
- `delivery_gate.py` — the gate before a push
- `delivery_checks.py` — the project's checks before a push
- `delivery_push.py` — a push, made and followed
- `delivery_red_build.py` — a red build
- `delivery_rollouts.py` — how a push ended, and the rollouts that failed
- `delivery_told.py` — what the acceptance session is told of it all
- `delivery_commands.py` — the project's commands as Delivery runs them
- `project_command.py` — a project's command run, and ended with all it started
- `delivery_record.py` — `state.json`'s `delivery`, and the words it is written in
- `delivery_road.py` — what a step comes to where a run's round and the fixes pass's part

**Acceptance:**

- `run_acceptance.py` — an acceptance round and what its answer comes to
- `run_criteria.py` — the check on its verdicts
- `run_push_check.py` — the check on the pushes, where its session makes them
- `run_rebase_gate.py` — what that session is told of the gate it owes after a rebase of its own
- `rebase_gate.py` — the command that names that gate: what is tested again, and which apps are not
  tested on what the session pushes

**The fixes pass**, which makes what the operator ruled `fix now`:

- `run_fixes.py` — the pass, from its refusals to its end
- `run_fixes_repos.py` — the repos it works in
- `run_fixes_session.py` — the pass up to its delivery
- `run_fixes_record.py` — what it records of each entry
- `fixes_delivery.py` — its delivery, from wherever a stop left it
- `fixes_round.py` — its round of Delivery, and where that goes another way than the run's
- `fixes_branches.py` — its branches, from the checkout to the landing
- `fixes_commits.py` — what became of each of its commits, read off git
- `fixes_shared.py` — which commits are its own in a tree that other sessions share
- `fixes_fate.py` — what became of an entry's fix, in words
- `fixes_reds.py` — a red of its gate or of its build
- `fixes_questions.py` — the questions it stops on
- `fixes_left_out.py` — what is not on origin yet, left out
- `fixes_take_up.py` — the pass over a stop
- `fixes_events.py` — what the report has of it once it is over

**What several steps ask about commits and repos:**

- `slice_commits.py` — whose a commit is, which push took it out, and what origin brought
- `named_commits.py` — the commits that a session names outside its phase's branch
- `held_elsewhere.py` — a component whose files another repo holds
- `history_rewrite.py` — the record moved onto commits that somebody rewrote
- `over_a_stop.py` — what somebody else did in the repos, over a stop and while the run works
- `put_aside.py` — what the driver takes out of a repo, kept

**What the steps read and say:**

- `driver_config.py` — each role's model, effort and timeout, and the caps
- `plan_phases.py` — `plan.md` as phases: the parse, the stamp, the sections appended
- `plan_rulings.py` — the parse of its push holds, its apps that run too and its driver rulings
- `plan_digest.py` — the digest of it that a dispatch carries
- `gate_commands.py` — a gate's commands, and how their exits read
- `gate_output.py` — what a command prints and leaves behind
- `failed_tests.py` — the lists of red tests a project's test command writes
- `red_measurement.py` — what a measured red comes to, and its words
- `role_verdicts.py` — a role's verdict, the handover and the criteria's verdicts, checked
- `run_questions.py` — what a run asks the operator, and the document it goes into
- `run_prompts.py` — a phase's prompts and the slice review's, what any role's dispatch carries, and
  the words to a session that ended short
- `sweep_prompts.py` — the full test run's report, and the prompts on a red of it, of Delivery's
  gate or of a build
- `tail_prompts.py` — the prompts of the steps after the slice review

### The plan loop

`plan_loop.py` is the command and `PlanLoop`, made as `RunLoop` is, of classes in modules named
`planning_<subject>.py`. No module of the plugin imports it either.

- `planning_course.py` — a planning from its lock to its end
- `planning_passes.py` — the writer's pass, the review, and the fix pass after it
- `planning_sessions.py` — a session of the loop's, with the guards before it
- `planning_prompts.py` — what its sessions are told
- `planning_handback.py` — what a role hands back for the operator, and the exit 4
- `planning_incoming.py` — a ruling or an entry that another slice sends this one
- `planning_scratch.py` — a plan that cites a scratch clone, sent back
- `planning_owed.py` — the actions a plan owes the operator, entered in the close-out report
- `planning_go.py` — the gate before exit 0
- `planning_state.py` — `plan_state.json` and the log
- `planning_steps.py` — the steps Pilot shows, the grounding's among them
- `planning_repo.py` — the spec repo as the loop works in it
- `planning_basics.py` — the loop's bail, and its roles' model, effort, timeout and outcomes

### What both loops stand on

- `loop_errors.py` — the run loop's bail and what it leaves a step out by, and Pilot's halt and a
  newer plugin met, which both loops raise
- `loop_basics.py` — the clock, a file read or written whole, a line clipped
- `loop_git.py` — git where `RunLoop.git` does not fit
- `loop_halts.py` — Pilot's halt file and the account's usage limits
- `loop_locks.py` — the devlock, the slice lock, and who holds one
- `loop_log.py` — a loop's log, opened anew where another session has replaced it
- `kc_session.py` — one headless `kc` session: its flags, its environment, its turn
- `kc_environment.py` — the components, checkouts, tools and services `kc` says there are
- `repo_apps.py` — the apps of a repo, by its components' names and folders, and whose a file is
- `app_changes.py` — which apps a change touches, by their own files and by the libraries that the
  project says they use
- `plugin_install.py` — the plugin that runs and the one installed, held together
- `newer_plugin.py` — a loop that goes on from a newer installed plugin by itself
- `run_records.py` — a slice's run records in the plugin's data folder
- `spec_repo_push.py` — the push of the spec repo, and who may make it
- `detached_run.py` — the detached start, `wait`, `stop` and `status`
- `github_target.py` — the `github:` Target's scratch clone
- `pilot_steps.py` — a loop's steps, their clock and marks, and the list as Pilot takes it
- `step_lists.py` — the lists that a launch, a `wait` and the close-out's `progress` publish
- `pilot_client.py` — the calls of Pilot's tools
- `pilot_progress.py` — the publishers of the steps, and a command for the stage session
- `debrief.py` — a loop's debrief file: every dispatch's own account, and the stage session's,
  handed to Pilot at the loop's end

### The stores and the contract

**The asks**, a stage's questions to the operator:

- `asks.py` — the command and the store
- `asks_checks.py` — what an ask may hold, and every fault of one
- `asks_document.py` — the document Pilot reads, and the answers read back out of it

**The close-out report** ([`close-out.md`](../plugins/dev/docs/close-out.md)). The command is
`close_out.py`, and both loops import the modules beside it:

- `close_out_store.py` — the store: the lock, the load and save, `append`
- `close_out_labels.py` — the vocabulary of the labels
- `close_out_routes.py` — the two tables that route an entry from its labels
- `close_out_author.py` — the verbs an author writes with, and what is refused there
- `close_out_edits.py` — a note, a strike, a relabel and an amendment, and the plan loop's seed
- `close_out_worklist.py` — what waits in the report, and for what
- `close_out_wrap_up.py` — what the wrap-up writes on an entry
- `close_out_rulings.py` — the operator's answers taken in, and the close
- `close_out_fixes.py` — the entries of the fixes pass
- `close_out_fold.py` — an entry folded into a later slice
- `close_out_document.py` — the document, the record and `show`
- `close_out_entry.py` — one entry in words
- `close_out_slices.py` — what is read of the slice and of those beside it
- `close_out_text.py` — the small things of text they share

**Preflight** ([`preflight.md`](../plugins/dev/docs/preflight.md)). The command is `preflight.py`,
with the checks of each stage in their order:

- `preflight_answer.py` — how a check fails, and how that is said
- `preflight_kc.py` — `kc`, the manifest's components and the baseline build
- `preflight_config.py` — `.aiworkflowrc` and what it points at
- `preflight_slice.py` — the slice, its Targets, and the slices it follows
- `preflight_repos.py` — what a checkout must not have about it
- `preflight_sync.py` — every repo pulled onto its origin
- `preflight_refactor.py` — what the refactor check finds, as preflight acts on it
- `preflight_git.py` — what these ask of git

**What both sides are held to:**

- `project_config.py` — the `.aiworkflowrc` schema and its read
- `checks.py` — an action's checks: the vocabulary, and their evaluation before a run
- `refactor_check.py` — what in a repo owes a refactor, by its `[refactor]` table, which preflight
  refuses planning on and the run loop's Refactoring fixes
- `spec_check.py` — the spec repo's phase gate
- `redact_secrets.py` — the `kind: Secret` stubbing of every diff the driver hands an agent

### Commands the skills run

- `allocate-next-slice.sh` — the next slice number
- `close_slice.py` — a finished slice moved to `slices/completed/`, its README entry with it
- `slice_cards.py` — triage's check that every card a `slice.md` quotes in full matches the dump
- `find_quote.py` — where a quoted line stands in its file, white space and line breaks collapsed
- `refactor_slice.py` — the slice `/dev:refactor` writes for what the refactor check finds
- `long_run.py` — a long command run detached, and waited on in chunks under the prompt cache's five
  minutes

### For Pilot's dashboard

- `labeller.py` — the command Pilot runs for the workflow's labels of every transcript, from the run
  records. Its modules, `labeller_*.py`, have their table in
  [`labeller-rules.md`](../plugins/dev/docs/labeller-rules.md) § Modules and build parts. The
  labeller has a version of its own, which a change to any of them raises
  ([`change-discipline.md`](change-discipline.md) § The labeller's version).
- The classifier of a session's turns, which the labeller reads and research builds on:
  - `turn_replay.py` — a transcript read into its turns
  - `turn_profile.py` — each turn put in exactly one class
  - `turn_steps.py` — what one tool call did, and what a turn's calls did together
  - `turn_shell.py` — how a Bash command is read
- `seed_run_records.py` — a run-once copy of old slices' state files into the run records
  (`runner-state.md` § The run records)
- `seed_timings.py` — a run-once send of a repository's past step timings to Pilot (`pilot.md` § The
  progress)

### The suites

`test_<module>.py` stands beside the module it is about. One too long for a file is several,
`test_<module>_<part>.py`. A few small modules have none of their own. `test_apps_whole_run.py` is
about no one module: it plays whole runs of the driver over a made-up repo with several apps, from the
first phase to the push. Sessions, `kc` and the gate are faked, so no test spawns an agent.

What two suites or more use stands in `testkit_<subject>.py`. `testkit_driver.py` loads the driver,
once a process, and stubs what would reach the machine; `testkit_loop.py` has the loops whose
sessions are scripted, and `testkit_git.py` the fake git and the real one. `conftest.py` has pytest
explain a red assertion in a helper file as it does in a suite. The rules for suites and helpers are
in [`change-discipline.md`](change-discipline.md) § Tests.

## Reading a run

A slice's record is its folder in the project's spec repo
(`slices/completed/NNN_slug/`): `log.txt` is the driver's narration, `state.json` is per
`state-json.md`, `phases/P*/` holds each writer round's result files and `review/` the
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
`turn_replay.replay`.
