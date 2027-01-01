# The labeller's rules — how each label is decided, and the modules that decide it

What stands behind the answers of [labeller.md](labeller.md), which has the contract with Pilot's
collector: the labels by entity, the Work Units, Test Runs and CI Builds they rest on, where the
labeller departs from the prototype, and its modules.

## The labels, by entity

Each rule below reads the transcript's own lines and what [labeller.md](labeller.md) § What Pilot
hands with a conversation gives. § Work Units gives the session's *tie*: its slice, stage, round and
role, from the run records.

**Transcript**, main threads only. `adopted_group` is the key of the group whose adopted slice the
transcript served (§ Work Units, *The groups*), and none otherwise.

**Launch.** `work_unit` is the lowest Work Unit the Launch carried out (assertion 553), by its tie
(§ Work Units). It is none for a Launch that served no unit.

**Call.**

- **`call_class`** is `turn_profile.classify_turns`' class for the Call's turn. The turn is one
  billed assistant message, by `message.id`, as `replay` reads it. The flags come from the
  transcript's role (`turn_profile.turn_flags`):
  - a loop dispatch's main thread takes its history row's role;
  - a stage's own session takes `orchestrator:<stage>`, whether Pilot ran it or not;
  - a sub-agent takes `subagent:<agent_type>`;
  - anything else takes none, an R3 session included.
- **`avoidable_kind`** is `retry` or `fumble` where the class is that, else `batchable` where
  `batchable_strict` holds. The prototype's `avoid_of` reads them the same way.
- **`batchable_condition`** is the turn's `batchable_why` code, on a read-class turn only
  (`orient-read`, `work-read`, `git-inspect`).
- **`segment`** is the position of the Segment the Call falls in.
- **`wait_cause`** is what woke the transcript between the Call before and this one. The first of
  these rules that holds decides it. In rules 1 to 4, a first Call is the first counted one:
  1. The first Call of the transcript: `startup`.
  2. The first Call of a later Launch, in a transcript the run records name as a dispatch: `driver`.
  3. The first Call of a later Launch, in a transcript neither Pilot nor the run records know:
     `person`.
  4. The first Call of a later Launch of a Pilot conversation (t17-labeller-2.md D6), from the
     Holds and Turns handed with its Sessions ([labeller.md](labeller.md) § What Pilot hands with a
     conversation). The Launch's Turn is the latest of the conversation's Turns started at or before
     the Launch's `started_at` plus 5 s, and the gap before it runs from the start of the Turn
     before that one. `hold` where a Hold of any of its Sessions overlaps the gap; else `person`
     where the Launch's Turn's cause is a person's, `person`, `continuation` (the run going on once
     the operator answered its documents) or `resume` (a person's Resume); else `driver`. With no
     Turn handed that started it: none.
  5. A person's prompt came in between: a user line that is no tool result, no task notification
     and not meta, as `turn_replay`'s `_user_text_kind` reads it: `person`.
  6. A task notification came in between, or the Call before waited on a background task
     (`TaskOutput`, `BashOutput`, `Monitor`): `background_task`.
  7. The Call before ran tools: the one whose result arrived last decides, or with no result yet,
     the Call before's last tool. An `Agent` (or `Task`) call gives `sub_agent`; any other gives
     `command`.
  8. Otherwise none.

**Segment.** Each Call has a kind, `turn_profile`'s class read through this table, the one the
prototype has (`analysis.py`'s `CLS_KIND`):

| Class | Kind |
|---|---|
| `orient-read` | `start` |
| `gate` | `gate` |
| `commit`, `record` | `records` |
| `wait` | `wait` |
| anything else | `work` |

A Segment is a maximal run of consecutive Calls of one kind, in `position` order. That gives one
partition of the Transcript's Calls, and two stretches of one kind are two Segments (assertion
554; decision 79.24). A settled Call's class is final, so its Segment keeps its position and its
kind (§4.33).

**Tool Call.** The rules read a `Bash` command through `turn_shell`'s shell reading
(`bash_segments`, `_unwrap`), so `cexec`, `timeout` and `cd … &&` wrappers do not hide the
program.

- **`command_class`** is the first of these that holds:
  1. `ci_wait`: it runs `track_build.py`.
  2. `chunked_wait`: it runs `run_loop.py wait`, `plan_loop.py wait` or `long_run.py wait`.
  3. `gate`: it runs `run_loop.py gate` or `spec_check.py`.
  4. `test_suite`: it runs `kc project test`, `pytest`, `go test`, `playwright test`,
     `vitest` (bare or through `npx`, `pnpm` or `yarn`), `node --test`, `npm test`, `pnpm test`,
     `yarn test` or `uv run --with pytest`. `npm test`, `pnpm test` and `yarn test` cover
     `run test`, a `test:<script>` and the folder options before the script.
  5. `gate`: it runs `kc project lint|build`, `ruff`, `mypy`, `tsc`, `golangci-lint` or
     `ansible-lint`.
  6. `sleep_poll`: it has a `sleep <n>` segment.
  7. `git`: its program is `git`.

  A matching program name inside quoted text or a heredoc does not count.
- **`effect_kind` and `effect_subject`**, from a successful call alone:

  | Tool Call | Effect kind | Subject |
  |---|---|---|
  | `mcp__youtrack__create_issue` | `card_created` | the new card's id, from the result |
  | `mcp__youtrack__update_issue`, `mcp__youtrack__add_comment` | `card_updated` | the card's id, from the input |
  | `mcp__fieldnotes__post` | `fieldnote_posted` | the fieldnote's id, from the result |
  | `mcp__pilot__register_document` | `document_registered` | the path it was given |
  | a `git push` that exited 0 | `push` | none |

  Any `mcp__<server>__<tool>` whose tool is one of these counts, whatever the server's name. A
  `post` that answers `"id": null`, a fieldnote the store already held, has no effect. A push has
  exited 0 where the call succeeded and its output shows no rejection.
- **`rules`** lists the codes of the Rules the call breached:
  - `no_sleep_poll`: a poll loop, a `while`, `until` or `for` loop that sleeps and runs a check
    in its body, whatever the command's class. A single sleep that lets something settle, as in
    `sleep 5 && curl …`, breaches nothing.
  - `no_git_add_all`: `git add -A`, `git add --all`, `git add .`, or `git commit` with `-a`
    (`-am`), in a spec repo's tree, a linked worktree of one included: the one tree the
    workflow's contract knows is shared (t17-labeller-2.md D10). A spec repo is
    [labeller.md](labeller.md) § File classes'.
  - `no_tail_on_background_log`: a `tail` of a file that a background task of the same Launch is
    still writing. That means the output file its notification will name, or the target of a
    `>` or `tee` in a `run_in_background` command, where that task has not yet been notified as
    ended.

**Event**, the labeller's own. `gate_red` marks a Tool Call whose command class is `gate` or
`test_suite` and whose result failed: a non-zero exit, or `is_error`. Its `call` is the Call that
asked for the Tool Call. Its `at` is the result line's time. Its `detail` is the `kc` project and
verb (`frontend test`), else the program.

**Context Part**, the labeller's own. On the first Call of a Launch of a dispatch, the opening
prompt's orientation digest gives one `digest_section` per `## ` section of the block that opens
`# Orientation digest —`. These are `plan_digest.build_phase_digest` and `build_slice_digest`.
`name` is the heading up to its first ` (`. `characters` is the section's length with its heading.

**Document.** `ask_category` comes from the source path and from which Session put the document:

| Document | Ask category |
|---|---|
| no `source_path` (Pilot's own), or put by a `chat` or `job` Session | `pilots_own` |
| `<slice>/close-out.md` | `close_out` |
| `<slice>/asks/<n>-requirements.md` | `requirements` |
| `<slice>/asks/<n>-plan-review.md` | `plan_review` |
| any other `<slice>/asks/<n>-<slug>.md`, put by a plan stage's Session | `plan_question` |
| any other `<slice>/asks/<n>-<slug>.md`, put by a run stage's Session | `run_question` |
| anything else | none |

Here `<slice>` is a slice folder, by [labeller.md](labeller.md) § File classes' pattern alone, in
whatever repository. The stage is the putting Session's tie. The slugs are the ones the writers use:
the plan-preparer's `requirements`, the plan loop's `plan-review` and `plan-questions`, and the run
loop's `QUESTION_DOCS`. The record's samples put `asks/4-run-stopped-on-postgres-memory.md`, which a
run-slice session wrote, under `run_question` (`tools/cost-dashboard/logical-model.md` §5).

## Work Units

**How a session is tied to its unit.** The run records are the authority. The index maps every
`session` of every history row, every `in_flight.session` and every `orchestrator.session` of
`runs/*/*/state.json` and `plan_state.json` to its slice, stage and row. Each main thread's
Launches are tied in this order:

1. **A dispatch.** Its session id is on one or more history rows, or is the `in_flight` of the
   slice's run. The Launch is tied to the dispatch whose row's `[started_at, ts]` holds the
   Launch's `started_at`, else to the first row ending after it. `started_at` is the row's, else
   `ts − duration_s` for a row from before 0.10.80. A Launch no ended row holds is the running
   round, named from `in_flight`; with no `in_flight`, a Launch after every row ended has no
   unit.
2. **A stage's own session.** Its session id is a state file's `orchestrator.session`. For a
   Pilot work item, that is Pilot's conversation id. Every Launch is the stage's, except one whose
   Pilot Session is a clarification, which is the slice's: the prototype gave a clarification its
   slice and no stage. A Launch's Pilot Session is the latest one created at or before its
   `started_at` plus 5 s, from the context. A session that orchestrated two stages, a plan and a
   run on one conversation, places each Launch the same way by the stages' `created_at`: the
   latest stage created by then, else the first.
3. **A Pilot stage before its loop.** The conversation's first Session has a brief that
   `^\s*/dev:(plan|run)-slice\s+(\S+)` matches, and no state file names it yet, as in a plan-slice
   stage while its plan-preparer runs. This gives no unit until the loop's state file names the
   conversation. A slice's key needs its spec repo, which only the run records give. When they
   arrive the stamp changes, and the transcript is labelled again whole.
4. **An old session** under the adoption rules R2 to R4 (*The groups*, below): the stage's unit, or
   for R3 its phase's.
5. Otherwise none. That includes every chat, job, conversation and dashboard Session, and every
   person's session no rule ties.

A sub-agent carries out no Launch, so its Calls reach their unit through their main thread's
Launch (assertion 543). A continuation Session on the same conversation is the same stage's,
since its conversation is the orchestrator's.

**Keys.** A key is the same at every relabel (database.md, Work Unit):

| Kind | Key | Example |
|---|---|---|
| slice | `<spec-repo>/<NNN_slug>`, the run records' folder names | `PilotAppSpecs/044_web_push` |
| stage | `<slice>\|<stage>`, the stage being `plan` or `run`, or for an old slice `triage` or `close-out` | `PilotAppSpecs/044_web_push\|run` |
| phase | `<slice>\|run\|P<id>` | `…\|run\|P1` |
| dispatch in a phase | `<phase>\|<role>\|<round>` | `…\|run\|P1\|code-writer\|1` |
| dispatch in a stage | `<stage>\|<role>\|<round>` | `…\|plan\|plan-reviewer\|2`, `…\|run\|test-agent\|1` |
| sweep | `<slice>\|run\|sweep\|<n>`, `n` the sweep's place among its stage's `sweep` rows. Its row's `round`, the number of its `sweeps/r<round>.json`, is higher where a stop cut a sweep before it short: that one took a number and left no row. After Pilot's halt a sweep goes on under its number, and has one row | `…\|run\|sweep\|1` |
| a phase's gate | `<phase>\|gate\|<round>` | `…\|run\|P1\|gate\|2` |
| a stage's gate | `<stage>\|<role>\|<round>`, the role being `wrap-up-gate` or `delivery-gate`, or in an older run `doc-gate`, `fixes-gate` or `fixes-doc-gate` | `…\|run\|delivery-gate\|1` |

- `<role>` and `<round>` are the history row's own. The triple (phase, role, round) repeats in the
  history, as with a question and the round after its ruling, a reattached session, or old rows
  with no phase. So the *n*-th row of one such triple, in history order, takes `.<n>` after its
  round from the second on, as in `…|code-writer|1.2` or `…|gate|1.2`. History is append-only,
  so a row's key never changes.
- A row with no round takes its place among its role's rows in that phase or stage.
- A history row of the role `orchestrator` is no dispatch.
- *An older run*, here and in [labeller.md](labeller.md), is one whose `state.json` has no `tail` of 2
  ([runner-state.md](runner-state.md) § Resume and crash recovery). The steps after its phases
  came in another order, with a completion consult among them.
- A state file of the older task runner, with a `tasks` key, is read the same way: its `task` and
  `tasks` stand for the phases, and its run stage is done when its top-level `phase` is `done`.

**The attributes**, each read from the run records alone:

- **`title`:**
  - a slice: `slice.json`'s `title`, else its folder;
  - a stage: `Plan`, `Run`, `Triage` or `Close out`;
  - a phase: the label of its `P<id>.code` step in `progress`, else `P<id>`;
  - a dispatch: `<role> <round>`;
  - a sweep: `Full test run`, from the second on `Full test run <round>`; in an older run
    `Gate sweep <n>`;
  - a gate: `Gate <round>`, `Wrap-up gate <round>` or `Delivery gate <round>`, and in an older run
    `Doc gate <round>`, `Fixes gate <round>` or `Fixes doc gate <round>`.
- **`variant`:**
  - a stage: its stage;
  - a dispatch: the row's `kind` (`first`, `gate-fix`, `red-fix`, `review-fix`, `ruling`, `fixes`),
    or a consult's `site`, where the row has one;
  - a gate: its row's role.
- **`role`:** a dispatch's, from its row. A gate has none.
- **`round`:** a dispatch's, a gate's or a sweep's, from its row; an older run's sweep's `n`.
- **`card`:** a slice's, `slice.json`'s `card`, as given (AIWF-157).
- **`started_at` and `ended_at`:**
  - a dispatch, a gate or a sweep: its row's start and `ts`, or `in_flight.started_at` and none
    while it runs;
  - a phase: its first dispatch's start, and its last row's `ts` once its `status` is `merged`;
  - a stage: its state file's `created_at`, and its end once it is done. The plan stage is done
    when `plan_state.json`'s `phase` is `done`. The run stage is done when `state.json`'s
    `run_phase` is `done`. The end is `exit.ts` of a code-0 exit, else the last row's `ts`;
  - a slice: its earliest stage's start, and its run stage's end.
- **`outcome`:**
  - a dispatch, a gate or a sweep: its row's `outcome`, whatever its role, through the table
    below;
  - a phase, a stage or a slice: `done` once it is done, as above.

  | History outcome | Unit Outcome |
  |---|---|
  | `done`, and `clean` (a test-agent's, a test-fixer's, the old code-tester's) | `done` |
  | `signoff`, and `go` (the plan-reviewer's) | `signoff` |
  | `issues`, `critical` (the code-reviewer's) and `findings` (the test-agent's) | `issues` |
  | `red`, `green` | the same |
  | `question`, and `questions` (the plan-writer's and the plan-reviewer's) | `question` |
  | a word `unit_outcome` declares past the six | the same |
  | any other word | none |

  A word that means one of the record's six takes it, and every other word the driver writes is
  a value of its own (t17-labeller-2.md D5; [labeller.md](labeller.md) § The vocabularies).

- **`rework_kind`**, on dispatches:
  - An older run's completion consults take `consult`. These are the consult rows whose `site` is
    `completion`, and on a row with no `site`, the first consult row of the run with no phase.
  - Every other consult, every dispatch of an appended phase, and every dispatch of round 2 or
    later that is not the continuation of a `question`, `action` or `blocked` row of its role and
    phase take `rework`. The continuation is the next row of that phase, or of the stage where
    there is no phase. Before a test agent's round, in a run that is no older one, what Delivery did
    since the last of them is passed over: its gate, the full test run it makes for origin's
    commits, and the test-fixers on either.
  - The plan stage's dispatches take none.
- **`occasioned_by`**, on a dispatch, points at the unit whose outcome made it necessary:
  - a code-writer round of kind `review-fix`, or on a row with no `kind` one that follows an
    `issues` review in its phase: that review — or, for a fix phase the slice review appended
    (0.10.145), the last slice review, a code-reviewer row with no phase;
  - kind `ruling`, or a writer's or the test agent's row that is the continuation of its own
    `question` or `action` row, whatever its kind: that row's dispatch;
  - a code-writer round of kind `gate-fix`, or on a row with no `kind` one that follows a red gate
    or a test-fixer in its phase: the red gate before it;
  - a code-writer round of kind `red-fix`: the run that `state.json`'s `red_phases` names for its
    phase. That is the sweep whose row has that number as its `round`; for Delivery's gate, the
    last red run of it before the round; and for a build none, since a build has no unit;
  - a test-fixer in a phase: the red gate before it; one with no phase: the sweep before it, but
    where its record in `base_dispatches` has a `delivery`, the last red run of Delivery's gate
    before it, and for a build none;
  - a doc-writer round of a later run of the doc phase: the last phase that `doc_phase` says the
    run was handed;
  - a consult with a phase: the review before it;
  - a plan-writer round after the first: the plan-reviewer round before it.
- **Measures** (`unit_measure`):
  - `planned_phases` and `acceptance_criteria` sit on the slice, from `slice.json`'s `plan`.
  - `review_findings` sits on each code-reviewer and plan-reviewer dispatch. It counts the row's
    `findings`, else `slice.json`'s `code_review_findings[phase][round]` or
    `plan_review_findings[round]`, which the seed writes for rows that have none
    ([runner-state.md](runner-state.md) § The run records).
  - The four close-out figures sit on the run stage, from `slice.json`'s `close_out` (t17 D3: "on
    the slice's run").
  - A measure is left out where its fact is.

**The stage's anchor.** The units no Launch carries out are the sweeps and the gates, with the
driver's Test Runs. The *anchor* carries them, together with every other unit of its stage. The
anchor is the stage's `orchestrator.session` transcript, else, for a stage run by hand with no
orchestrator, the transcript of its first history row that names a session. The anchor's stamp
covers its whole stage, so it is labelled again whole when any unit of the stage changes. A run
stage's orchestrator is a small transcript of waits, so that costs tens of milliseconds.

**The groups.** `groups/<SpecRepo>.toml`, the seed's copy of the prototype's `adopted/*.toml`,
holds the header `spec_repo`, `repo` and `environment`, then `[[project]]` tables with `name`,
`summary` and `slices`. `vocabularies` declares each as `{"key", "spec_repo", "name",
"summary", "slices"}`, where `slices` are the keys of its adopted slices. A project with no adopted
slice is not declared, and an adopted slice no project lists gets a group of its own, so the
declared groups follow the `pilot` header.

- **The key** is `<SpecRepo>/<the lowest slice folder it lists>`. It survives a rename and slices
  added later. A group of its own is keyed `<SpecRepo>/<folder>` and named after its
  `slice.json` title, as the toml's own comment has it. If that slice later joins
  a group whose lowest slice it is, the project keeps its row and takes the group's name.
- **An adopted slice** is a slice of a spec repo that has a groups file, whose state files have no
  `tasks` key, and none of whose recorded sessions (orchestrators, history rows, `in_flight`) is
  in the `pilot` header's conversations. That last test is the record's "a slice any Pilot
  session ran is not adopted".
- **Adoption** is the prototype's `adopted_db`. A main thread goes to the first rule that takes it,
  in the order R1, R2, R4, R5, R3:
  - **R1:** its session is an adopted slice's orchestrator or a history row's.
  - **R2:** an interactive session with no Pilot Session whose first person prompt is
    `/dev:plan-slice` or `/dev:run-slice` on a slice, or which ran `plan_loop.py` or
    `run_loop.py` on it. The stage comes from the command, else from the loop, with `run_loop`
    first.
  - **R4:** an interactive session with `/dev:close-out`, or whose first prompt says close out.
    Its stage is `close-out`.
  - **R5:** an interactive session whose own `git commit` filed slices (t17-labeller-2.md D8).
    It files an adopted slice where a Bash command's text after `git … commit`, normalised as the
    prototype's `_norm` does it (no quotes or backslashes, whitespace one space, lower case),
    holds the first 50 normalised characters of the subject of the slice's filing commit, within
    two days of that commit's author time. A subject shorter than 12 characters names nothing. The
    filing commit is `slice.json`'s `filing_commit`, which the seed notes
    ([runner-state.md](runner-state.md) § The run records). Of the group holding most of the
    slices it filed, ties going to the group of the lowest slice, the session is tied to the
    lowest slice. Its stage is `triage`.
  - **R3:** a headless session (`sdk-cli`) that no state file records, whose first prompt names
    the slice, with the role and phase that the prototype's `R3_ROLES` read from it.

  The spec repo of a name with no repo is the one the session's working directory names, as
  `spec_of_cwd` gives it. The transcript's `adopted_group` is its slice's group. Each R2 to R5
  slice name goes into the stamp's `<named>`, every slice an R5 session filed among them.

## Test Runs and CI Builds

**A Test Run of a Tool Call.** A foreground Tool Call of the class `test_suite` whose result shows
a test runner's summary is one Test Run per suite. A `kc project test` that runs several
components is one per component. A background run, a result saved to disk with no summary in what
the model saw, and a result with no summary give none. So does a `kc` component whose output
holds no runner's count. A summary whose component head a `tail` cut off is `--project`'s
component where the command names one, else it is dropped. A line that opens with a number and a
colon, as `grep -n` gives it, is no component's head. Each Test Run takes these fields:

- `suite` is the Test Suite's code: `<repo>/<component>/<verb>` for `kc project`
  (`PilotApp/core:backend/test`), else `<repo>/<runner>`. `<repo>` is the checkout the command ran
  in, and `<component>` the component's whole name, its app with it. The suite's name in
  `test_suites` is the same words with spaces, `PilotApp core:backend test`.
- `passed` is whether the suite's summary has no failure, and for a `kc` component also whether kc
  marked every command of it `OK`: a command can fail with no failed test in its summary.
- `tests` is the summary's count. A plain `go test` prints no count of tests, so without `-v` it
  counts the packages.
- `retries_allowed` is the retries the command's flag shows (Playwright's `--retries=<n>`,
  pytest's `--reruns`, vitest's `--retry`), else those the output shows, as the detect-flakes
  mode's reruns, else none.
- `started_at` and `ended_at` are the call's request and result times.
- One Test Failure is made per test the summary names as failed or flaky, with whether it was
  `flaky` and its attempts: the output's count, else the retries allowed plus one, else 1 (2 for
  a flaky test). A Test is its runner's own name: a pytest node id; a Playwright file and its
  titles, `file › title › title`, with no `:line:col` and no `[project]`; a Go test as
  `<package>.<Test>`.

Part 3 pins the summaries this reads (pytest, Playwright, vitest, `go test`, `node --test`, and
kc's own per-component lines) with fixtures, one for each runner.

**A Test Run of a Work Unit**, from the driver's records. The driver reads each suite's count of
tests from its own gate log as the gate ends, with the reader above
(`labeller_summaries.kc_test_counts`), and keeps it as `test_counts` (t17-labeller-2.md D7;
[state-json.md](state-json.md)). A Test Run is one per count kept: on a `verb: test` result of a
sweep (`sweeps/r<round>.json`'s `results`), run by the sweep's unit; on a `projects` entry of a phase
gate's record (`gates/P<id>_gate_<n>.json`), and on a stage's gate's record
(`gates/<role>_<n>.json`), run by the gate's unit. It takes these fields:

- `suite` is `<repo>/<component>/test`, the count's own. The repo is the count's `repo`, else the
  result's, or for a phase gate the base name of `state.json`'s `phases[<id>].landed.root`, else
  of its `target`. Its name in `test_suites` is the same words with spaces, as a Tool Call's
  is.
- `passed` and `tests` are the count's: no failure in its summaries and kc's mark `OK`, and the
  summaries' count.
- `started_at` and `ended_at` come from the record. A sweep's result ended at the sweep's
  `ran_at` and started its `duration_s` before.
- No Test Run comes of an app that a sweep left out, which has no result, of one that a merge left as an
  earlier sweep had it, whose results are in the record's `kept` and not in its `results`, of `nothing_ran`, of
  a sweep result marked `reused`, of one that a sweep made again in some repos alone (`since`)
  kept from an earlier sweep, whose folder its `log` lies in, of a gate's `spec_check`,
  `migration_check`, `waived` or `covered` entries, or of a record with no count: the gates
  and sweeps kept from 0.10.80 to 0.10.83, before the driver counted them. Old slices have no
  gate or sweep records at all (runner-state.md, "not the gate and sweep records").

**CI Builds** come from the wait (F152.10; AIWF-195). A Tool Call of the class `ci_wait` is read
like this:

- The command gives `job` (the positional) and the commit (`--hash`). A `--deploy` or `--buildnr`
  wait names no commit.
- The summary that `track_build.py` prints to stdout under `=== Build tracking summary ===` gives
  the rest. It reaches the transcript in the call's own result, or for a background wait in a
  later Tool Call's result. That later call is one that reads the output file its task
  notification names or the target of the wait's own `>` or `tee`, or `TaskOutput` or
  `BashOutput` with its task's id. Failing those, it is the latest unmatched background wait on
  the same job in the same Launch.
- Each table row is one CI Build, by `job` and `number`. That includes the pipelines the build
  triggered, which are rows of the same table, each with a CI Wait from the same Tool Call.
  - `result` is the row's word, as a `build_result`.
  - `queued_at`, `started_at` and `ended_at` come from the row's `↳ queued … started … ended …`
    line (DI-42, 2026-11-15). A `?`, or a summary from before DI-42, gives none.
  - `commit` is the `--hash`, for the row whose job the command named, a build that superseded
    the first one included.
- **`deployed_at`** goes on the build that a handoff heading of the `=== Argo CD follow ===` section
  names (`… pushed to main, pins … (PilotApp/Build-Main #180)`), where that section's `Result:` line
  opens `rolled`. It is the moment the wait returned (database.md, CI Build): for a background wait
  its task notification's time, or the reading call's result time where the summary was read before
  the notification came. DI-42's `↳ sync …, roll ended <t>` is read and not taken.
- A wait whose summary never reached the transcript makes no CI Build and no CI Wait. Its Tool
  Call keeps `ci_wait` and its run time. Neither does a run that exited before its table: no build
  appeared, or `--help`.

## Where it departs from the prototype

- **One engine, and labels the collector can join.** The prototype replayed each transcript whole
  through `turn_profile` once per flag set. The labeller classes each transcript once, under its
  role's flags, and labels by the collector's Call ids.
- **Loop commands as `turn_steps` reads them.** The prototype's `LOOP_RE`
  (`run|wait|stop|status|resume`, with no quotes and no `long_run`) is not used. R2 reads the
  loops with `turn_steps`' `WORKFLOW_RE` and `_workflow_op`, which know `fixes`, `progress` and
  a quoted path.
- **R2 prefers `run_loop`.** The prototype sorted on the verb (`x[1] != "run"`), not on the loop.
- **Completion consults by `site`.** Where a row has a `site`, every `completion` consult is one.
  The prototype took only the first consult with no phase.
- **No work types.** `ROLE_WORK_TYPES`, `SUBAGENT_WORK_TYPES` and `subagent_work_type` have no
  place in the record. A Work Unit carries the history's `role`, and a sub-agent its
  `agent_type`, a fact. With them goes the test-fixer's double work type, `test-fixer` as a row
  and `test` as a sub-agent.
- **Ids by key.** No uuid5 project or session ids, and no synthetic work items or turns: an
  adopted Project is Pilot's, found by its group's key (F152.8).
- **Tied by the run records.** The prototype placed a loop conversation on a Pilot Turn by time
  (`TURN_SLACK`, `BEFORE_FIRST_TURN`, `AFTER_TURN_END`). That placement is now Pilot's own, its
  Launch's `session` (assertion 538). The labeller only maps a Launch to its dispatch row.
- **R5 from the seed's filing commit, one session at a time.** The labeller reads no spec repo's
  history, so the seed notes each old slice's filing commit (t17-labeller-2.md D8). The prototype
  gave each slice the one session, of all those whose commits named it, nearest the filing
  commit in time. The labeller judges each session alone, as its stamp needs, so a slice the
  commits of two sessions name within the two days is filed by both.
- **The clarification keeps the prototype's split.** It is the slice's, not the stage's, though a
  Launch is placed by its Session's `created_at` where the prototype used the Turns' times.

## Modules and build parts

`plugins/dev/tools/` is no package. The labeller is a script and its sibling modules, each but
`labeller_basics.py` with a `test_*.py` beside it under the repo's runner conventions:

| Module | Holds |
|---|---|
| `labeller.py` | the verbs, the request and answer shapes, the contract check, the refusals, the stamp's text and its context inputs, the JSON Lines stream, the batch loop |
| `labeller_version.py` | the labeller's version ([labeller.md](labeller.md) § Running it) and its major |
| `labeller_vocab.py` | every declared list as data: [labeller.md](labeller.md) § The vocabularies, the nestings, `declarations` |
| `labeller_records.py` | the run records: the groups and adoption, the stamp's record inputs, and through the five below the rest |
| `labeller_index.py` | the index and its blob |
| `labeller_units.py` | Work Units and their keys, attributes, outcomes, measures and anchors, the driver's Test Runs |
| `labeller_ties.py` | ties |
| `labeller_facts.py` | what a main transcript's own content holds for the adoption rules |
| `labeller_basics.py` | the readings of a value and the digests that these share |
| `labeller_tools.py` | the rules of one Tool Call or prompt: effects, rule breaches, Test Runs, CI Builds, digest sections, and through the three below the rest. Pure functions of the call, its result and a little context |
| `labeller_commands.py` | command class |
| `labeller_summaries.py` | the Test Run summaries |
| `labeller_builds.py` | `track_build.py`'s summary |
| `labeller_engine.py` | the transcript engine: reading from a byte, matching the handed Calls, the classifier steps, wait causes, Segments, open stretches, settledness, the boundary and the checkpoint |
| `labeller_files.py` | [labeller.md](labeller.md) § File classes: the grammar, the starting list, the spec repos, `file_rules` |
| `labeller_check.py` | [labeller.md](labeller.md) § The replay check's command: the transcripts as the collector finds them, the cuts, Pilot's merge, the comparison, the report |

**The interfaces between them**, as built:

- **`labeller.py`** calls `label_batch(request, records, write_line, index=None)`,
  `stamps(request, records, index=None)` and `labeller_files.classify(files, rules)`, the index
  being the blob `Records.load` handed back. It caps the index handed out at 16 MiB. It hands
  `label_one` the request's transcript with `session_id`, `file` (its absolute path), `stamp`,
  `conversation`, `pilot` and `restamp(named) -> (stamp, tie)` added; the slices a file names reach
  `records.tie` as the transcript's `named`.
- **`labeller_records.Records`**: `load(data_dir, blob=None) -> (records, blob)`;
  `tie(conversation, transcript) -> Tie`; `unit_rows(keys)`; `stage_rows(stage_key)`;
  `test_runs(stage_key)` and `driver_test_runs(stage_key)`; `groups()`, as `vocabularies`
  declares them; `use_pilot(ids)`; `needs_facts(conversation, transcript)` and
  `named_from_facts(facts)`, beside `labeller_facts.read_facts(path, size=None)`; the properties
  `spec_repos` and `spec_digest`; `filings_digest()`; `project_rules`; `stamp_inputs(tie,
  context)` and `stamp(tie, context)`, the context being `{"conversation", "transcript",
  "pilot"}` with `pilot` a frozenset.
- **`labeller_tools`**: `tool_labels(name, input, result, ctx)`, `ctx` a `ToolCtx`, giving the
  labels and, for the engine, `ci_wait`, `ci_summaries`, `background` and `reads`;
  `digest_sections(prompt_text)`; and `ci_builds`, `repo_of`, `result_text`, `deployed_at` and
  `gate_red_event`. Beside it stand `labeller_builds.parse_track_summary`,
  `labeller_commands.command_class`, `labeller_summaries.parse_test_summaries` and
  `labeller_summaries.kc_test_counts`, which the run loop also reads its gate logs with, as it
  reads a red one's test names with `parse_test_summaries`. Commands are read through the private
  shell helpers of `turn_shell` (`_split`, `_unwrap`, `_blank`, `_word_end`, `_unquote`) and
  `turn_steps` (`_bash`, `_verb`), so a change to them is a change to the labeller and runs its
  suites.
- **`labeller_engine`**: `label_one(item, tie, records)`, raising `LabelError(code, message)`. It
  steps `turn_profile.TurnClassifier(reads_are_work, plan_is_edit, first_edit_turn, state)` with
  `.step(turn, last)` and `.state()`, `first_edit_turn` being `"auto"`, a turn or none, and reads
  through `turn_replay.Replay(first_i)` with `.feed(record)`; `classify_turns` and `replay` are
  built on them and answer as before. An item's `size`, which no request carries, reads the file
  as it stood at that byte, for `check`.

**The build parts.** There were five: the command and the declarations (`labeller.py`,
`labeller_vocab.py`, `labeller_files.py`), the run records, the Tool Call rules and the engine,
built beside one another against the interfaces above, and last the check and the release:

- the corpus tests and `labeller.py check` ([labeller.md](labeller.md) § The replay check);
- the timings against [labeller.md](labeller.md) § The stamp's targets, on the home;
- `CLAUDE.md`'s tool map and `README.md`'s lines;
- the plugin version and changelog entry.

Slice 052's planning reads this page as released. PilotApp's stub labeller (F122.5) answers the
same shapes.
