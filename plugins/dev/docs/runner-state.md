# The run loop's run record — state, bail-outs, and resume

What `${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py` writes down, and how a run picks up where it stopped. A
`/dev:run-slice` session decides by this alone: the driver's stream never reaches it, so the exit code,
`state.json` and `bailout.json` are the whole interface. What the loop does while nothing stops it, and why,
is [run-loop.md](run-loop.md).

## state.json

Written atomically by the driver, and while no driver holds the lock by `run_loop.py progress --close-out`,
for `close_out_progress` alone. A dry run writes none of it. A key is there from the first thing it has to
record. A repo is named by its path and a commit by its sha, and a **tree** is a content hash of a repo's
files, uncommitted ones among them. What an older run's record has otherwise is told once, under § An older
run's record.

### The run, and its stops

- `slice`, `created_at`, `updated_at`, and `plugin_version`, the plugin the run was created under. A resume
  does not rewrite it, so runs can be read before and after a plugin change.
- `orchestrator`: the launching session's `session` id and `transcript` path, null for a hand-run.
- `driver`: the driver that holds `run.lock`, as its note names it: `environment`
  (`KUBECODER_ENVIRONMENT_ID`, null outside KubeCoder), `host`, `pid`, `started`, and for the fixes pass
  `pass: fixes`. Each start writes its own, and `status` prints it beside the lock's liveness and heartbeat.
- `step`: the plan task the run serves, as `run --step` gave it from Pilot's brief. Every document the run
  renders carries it, and a resume that gives none keeps it.
- `run_phase`: the stage the run is in, which a stop leaves as it is: `phases`, refactoring's count among
  them; `sweep`, a full test run and the routing of its reds, one that Delivery makes for origin's commits
  too; `review`; `wrap-up`; `docs`; `delivery`; `acceptance`; `done`.
- `tail`: `2` from right before the run's first step after its phases: which order those steps are in (§ A
  tail that an older plugin began).
- `in_flight`: the round at work, null between rounds, by which a resume goes back to it (§ A round that a
  stop cut short): `phase`, `role`, `round`, `verdict_path`, `session`, the phases the `plan` had, and what
  its history row will carry (`started_at`, `model`, `effort`, `kind` or `cycle_round`). `behind` is the
  record of an interrupted round it was dispatched ahead of, and `aside` the rows of `put_aside` its session
  is told of.
- `exit`: how the run ended, its `code` and `ts`, and `pass: fixes` for the pass's: the driver's last write,
  after `bailout.json`. The next start clears it, so a run that is not running and has none was killed from
  outside.
- `bailouts`: every stop the run made, kept here because the next start deletes `bailout.json`: that file's
  keys, the `details` clipped to 600 characters, and the `run_phase`. A stop on a check of the project's has
  `about`: the `repo`, the `cmd` and whether `Retire it` was offered (`retire`); one on what another run left
  has the `runs` it asked about, by the ask, each its `run` and its `commits` per repo. `reported` says that the
  resume entered it in the close-out report as an event, so that each stop is entered once; `untold`, that
  nobody was asked its question (§ What a start does first); and `unread`, why its document did not read
  back.
- `halts`: every stop at Pilot's halt file or at a usage limit that ended a session: `at`, where the run
  stood, the `run_phase`, `fixes` for the fixes pass, `ts`, and at a limit `limit`, the API's notice, and
  `resets_at`, null where none reads. A halt is no bail, and nothing reports it.
- `prerun_held`: the ids of the actions owed before the run, once all were met. They are never evaluated
  again: the checks gate the start and nothing after it.
- `stood`: how the last driver left each code repo that no other session shares: the `branch` and `head`
  checked out, the commit its `base` stood at, and the `tree`, null where git could not say. A resume holds
  the repos against it and takes it off (§ What came in over a stop). It is absent after a driver that was
  killed and at exit 0, and a start that ended before it had looked leaves the one it found.
- `taking`: the repo whose base the driver is taking origin into, for as long as that rebase or merge runs.
- `put_aside`: what the driver took out of a repo (§ What the driver takes out of a repo), a row each: the
  `step`, `stop` for what a resume finds before anything runs, `found` for what lies there as the run
  comes to work in the repo, `gate` for what came into it while a phase's gate ran, `docs`, `wrap-up`,
  `test-fixer` or `fixes`;
  the `repo`; `entry`, the id of the close-out entry that told the operator of it, or the stop that did,
  null until one has, and `tests` for what the project's tests left there again; at a gate `new`, the files
  and folders that were not there before; `cut` where all of it stood there as a round was cut short; and either the `branch`
  with its `commits`, `{sha, subject}`, or the `patch`, `empty` where nothing tracked was changed, the
  folder of `untracked` copies, null with none, how many `files` it holds, and `staged`, a second patch,
  where a version that was staged had been edited over.

### The plan and the repos

- `known_phases`: the plan's phase ids in document order, as last parsed.
- `appended_phases`: the ids the plan gained since the run started, Acceptance's findings, a red phase, a
  fix phase or the operator's. Refactoring's are in `refactor`, and read as appended beside these.
- `generation`: the follow-up generations that Acceptance's findings spent.
- `bases`: per repo of the run's its base branch, the one that `base_seen` has where that has the repo.
- `shared_repos`: the repos kc marks shared, read from kc once and read back on a resume, so that a phase
  begun in a worktree finishes in one.
- `target_roots`: the repos the unfinished phases' `Target:` lines resolved to, replaced at every plan load.
  A phase that is done drops out, and its `landed` root stands for it.
- `slice_starts`: per repo the driver took origin into after the slice's first phase had landed there, and
  before any of the slice was on origin, the commit its work follows since; and per repo whose base somebody
  rewrote, where that commit is by now. A red is measured against it in place of the first landing's base.
- `base_seen`: per repo that a phase targets and no other session shares, from the first plan load that names
  it, the branch it stood on then and the commit that branch stood at as the driver last looked, as each
  phase merges. Commits that no session reported are told by it. A repo that stands on no base (§ What
  came in over a stop) is not in it.
- `base_left`: per repo of the run's that no other session shares, the commit its base stood at as the run
  last had it in hand: as it came to work there, as a phase's or the wrap-up's commits landed, as the
  driver rebased it onto origin, and once a resume had looked. After a kill a rewrite of the base is told
  by it.
- `spec_unpushed`: there while the spec repo's branch holds commits that the driver could not push, or was
  not permitted to: `tip`, `ahead`, null with no upstream, `environment`, `since` and `error`. `status`
  prints it.
- `push_ask`: there where a launch had no grant for a push that deploys (`--ask-push`), the run's or its
  fixes pass's: the repos the operator agreed to, by the names the launches gave. The driver pushes no
  other before it asked ([run-loop.md](run-loop.md) § Delivery, § The fixes pass).
- `holds_reported`, `rulings_reported`, `scratch_clones_reported`: the repos under `## Push holds`, the
  `## Driver rulings` and the `github:` clones that the driver has entered in the close-out report, each
  once a run. What a hold's action says of the project's checks is brought up to date after that too.

### The steps for Pilot

[run-loop.md](run-loop.md) § The steps Pilot shows says which step is which and how its clock runs, and
[pilot.md](pilot.md) § The progress how they are published.

- `progress`: the steps in order, each its `code`, `label`, `state` and `kind`; a `why` on one that opens a
  round past the first; its clock, `started`, when it last started, `spent`, the seconds banked before,
  `paused` with the reason while it stands still, and once done its `duration` in whole seconds; its
  `conversations`; and on a code round `gate_s`, the seconds its finished gate runs took, `gate_started`
  while one runs, and `marked` once they passed the repo's threshold.
- `close_out_progress`: the close-out continuation's own steps, `close-out` and `fixes`, in the same shape.
  `progress` stays the run's record.
- `why_next`: the why waiting for the next round of a track, `P<id>`, `check` for the full test run,
  `review` or `acceptance`: set where a round ends unsettled or the run stops, and taken off by the step
  that opens the next one, or with the phase that merges.

### The full test run, and the reds

- `sweep_runs`: the full test runs made, which numbers them.
- `gate_sweep`: the one on record. It is null until the first, and again once a `blocked` test-fixer or a
  container's kill stopped the run on it, so that the resume makes it again. When else it is made again is
  [run-loop.md](run-loop.md) § Full test run.
  - `run`, its number; `ran_at`; `outcome`, `red` on any red row, else `green` on any green one, else
    `nothing_ran`; `green`; and `results`, a row a command.
  - `commits`, per repo the commit it ran on, a repo among them whose files another repo's component runs
    over; and `trees`, by which a later gate tells what changed since.
  - `origin_since`, the repos origin's commits came into since, covered by it or not: on record before the
    base moves, and taken off where git left it. The run is made again there before the push.
  - `red_since`, the records of `wrap_up`'s `base_reds` that were met once a repo had moved since. The run
    is made again before the docs.
  - On a run made in some repos alone `since`, per repo it left out the number of the run whose rows, commit
    and tree stand for it, and `heads`, where every repo stood then, by which a red it holds is known to
    have been seen to since.

  **A row** has its `repo`, `component`, `verb`, `log`, `duration_s` and `green`, and its `outcome`:
  `green`, `red`, `nothing_ran`, `unrunnable`, over a cexec `tool` this environment lacks, or `waived` by a
  ruling, with its `substitute` and `why`. `reused` names the earlier run whose green stands for it, and
  `held` the other repo that holds the component's files, null where no checkout does. A `test` row that ran
  has the files it kept as `artifacts`, and as `test_counts` the tests its log counted,
  `{"repo", "component", "tests", "passed"}` per component whose output held a runner's count (the
  labeller's `kc_test_counts`). A red one has its `rerun`, or, where a container's death explains it,
  `killed`: `name`, `kind`, `service` or `tool`, and `memoryLimit`, null for a tool.

  **A `rerun`** has an `outcome` of its own, `green`, `red`, `nothing_ran`, `unrunnable` or `timeout`, a
  `log`, `duration_s` and `artifacts`, and never changes the row's.
  - Where the failing tests ran alone: the `list` they ran by, and `tests`, each `test`, its outcome on the
    `tree`, and where it is `placed`, `older`, `phase`, here the slice's work, or `suite_only`. With one red
    again that run is the `rerun`; and where they then ran on the commit before the slice, each test has its
    outcome there as `base`, and the `rerun` a `base` of its own: `sha`, `log`, `duration_s`. With none red
    again the `rerun` is the whole suite's run after them, and `alone` holds the `log` and `duration_s` of
    theirs.
  - Where the whole suite ran: as `reds` the tests it listed, null where it left no list or came to no green
    or red; and as `first`, where no list ran alone and both whole runs left one, those of the row's own
    run.
  - Where a red reproduced and nothing placed it: `whole_base`, the whole suite's run on the commit before
    the slice: `sha`, `log`, `duration_s` and an `outcome` as a measurement's on the `base`. One that
    measured nothing is kept too, and not made again.
- `gate_greens`: each `kc project` command that a gate of the driver's had green or with nothing to run, but
  for a `test` over a selection: `repo`, `component`, null for the whole repo's, `verb`, `outcome`, `tree`,
  `run`, `log`, and `sweep`, the number of the last full test run by then. For a component whose files
  another repo holds, the tree is that repo's, beside the hash of the `manifest` its command is from. What a
  later gate takes of them is [run-loop.md](run-loop.md) § The per-phase round.
- `selection_reds`: every red `test` row of a full test run in a repo whose phase gates select, but for a
  container's death: the `sweep`'s number, `repo`, `cmd`, the `tests` it listed, null with no list, the
  `gates` that had run that suite over a selection, as `P1 gate r2`, the outcome of its `rerun`, and as
  `fixer` what the test-fixer's round came to. Nothing in it is replaced.
- `red_phases`: per red phase the driver appended, by id: its `target`; as `sweep` the run whose red it is
  for, a full test run's number or the name of one of Delivery's, as `Delivery r2's gate`; its `rows`; and
  whether its section is `appended` to the plan. Until it is, that run's later reds of the Target join it,
  and it takes a fresh id where a phase another hand added has its own. A row is what the section is written
  from: `repo`, `component`, `verb`, the `evidence` lines, the driver's measurement as `measured`, the
  test-fixer's hand-back as `fixer`, null where none ran, and `after`, the red phases the row had before.
- `noted_reds`: a record per suite whose red the run went on over, and one more per suite, or per repo with
  a null `component`, whose build's red was noted for its card alone: `repo`, `component`; the last `sweep`
  it was red in, a number or a name; `placed`, `before_slice` or `unplaced`; `head`, where the repo that
  holds the suite's files stood in that run, on which alone the red is accepted; the `logs` of that red and
  its rerun, which a later gate holds a red of the suite against; and the close-out `entry` that asks for
  its card, null where none could be written.
- `red_question`: the question a stop put on reds that no red phase and no test-fixer settled: the `sweep`,
  a number or a name, the `commits` it ran on, and the `rows`, each `[repo, component, verb]`. The answer
  holds while those commits stand. It is on disk with the stop's own record, and gone once it is answered,
  in the same write as a red phase it funds.
- `test_fixer_rounds`: the test-fixer's rounds on a full test run's reds and on Delivery's, which numbers
  their verdict files. A phase gate's go by its gate-fix round.
- `base_dispatches`: the run's own rounds on the base branches, in dispatch order, by which alone the diff
  files of the review and of the docs credit a role ([run-loop.md](run-loop.md) § Doc phase): the `role`,
  `test-agent`, `test-fixer`, or `wrap-up` for one that landed commits, the `round`, and the `commits` its
  verdict reported, or the wrap-up's branches carried, `{repo, sha}`. The record is there before the
  session, and `commits` once the verdict is read, for an acceptance round again once its push check is
  over. A round that handed back no verdict has none, and a reattached one keeps its record. A test-fixer's
  is one suite's round, and has also
  - from before the session the `sweep`, a number or a name, `delivery` for one of Delivery's, `r<N> gate`
    or `r<N> build`, which gives the suite a round of its own there, the `repo` and `component`, null for a
    build that no component's tests showed red, the `tests` that run listed, and `head_before`;
  - for one that answered `blocked`, `settled`, what the driver made of it before the gate ran once more,
    with the `tree` it left;
  - once it is over what a measurement's `fixer` has, `placed`, where it put the red, `before_slice`,
    `in_slice` or `unplaced`, and `target`, the Target it says the fix belongs in, both null where the
    verdict names none. `commits` is empty for any `as` but `clean`.

  One with no `as` is a round a stop left open, and one whose `as` is `blocked` does not count as its
  suite's.

### Refactoring, and the slice review

- `refactor`: made at the first count, so its presence says that count was taken. `phases` has per split
  phase its `target`, its `findings` and whether its section is `appended`; `left` is null until the count
  after them, then what that found, each with `reported`, whether its close-out decision is written. Where
  the first count found nothing it is `{"phases": {}, "left": null}`. A finding is
  `{repo, path, kind, value, bar, function, line, end, others}`, `repo` being `repo` or `spec`, and the last
  four those of qlty's kinds.
- `review`: made at the run's start.
  - `runs`, the reviews dispatched, which number the files in `review/`; `cycle` and `round`, the last cycle
    opened and its last round, `round` 0 while none is open; `reviewed`, the phases a review has read.
  - `fix_phases`, per fix phase the driver appended its `review`, `cycle`, `round`, `target`, the `ids` it
    resolves, empty for every finding tagged blocking, the `broadcast` ids no Target was named for, whether
    it is `appended`, and `refuted`, the ids its writer refuted.
  - `funded`, the `review` and `ids` that the open cycle's fix phases are funded for; and `unfunded`, the
    findings of a review that funded others, `review`, `outcome`, `findings` and `why` each, entered in the
    close-out report when the cycle closes.
  - `question`, the driver's own question after a review: `review`, `round`, `outcome`, `findings`, the
    `asked` ids, the `unfunded`, the `why`, the `subject` phases, and `heads`, where each repo's base stood,
    against which a `rewrite` ruling is held. `told` is there once that rewrite has its event.
  - `own_commits`, the commits of `base_dispatches` that a review was handed, `{repo, sha, review}`, or as
    the round reported them where the driver could not diff the commit. Written before the review's session,
    and replaced where it is dispatched again under its number.

### The wrap-up, the docs, and what the report owes

- **`own`**, in three records below, is what stood in a repo as a session ended: the `commits` on its
  branch and the `tree` with what was uncommitted, null for a clean one. It is read as the session ends, at
  a stop too, and is null where git could not say.
- **A gate's record**, in `wrap_up` and `delivery.gates`: `gate_runs`, and where that gate selects
  ([run-loop.md](run-loop.md) § The gates after the full test run) `gate_selection`, per `test` command of
  the latest run what it selected by: the two files `changed` and `named`, how many `paths` the first holds,
  and `since`, the run whose full green they are counted from, with its `tree`; `selected_greens`, per
  command the last green over a selection, `tree`, `outcome`, `run`, `log`; and `gate_red`, the selected
  command the latest run went red on, `cmd`, `log` and what was `copied`.
- `wrap_up`: its `outcome`, null while the stage is not over: `skipped` where the report held no live entry,
  `landed`, or `left_out` with its `reason`.
  - its `session`; the `entries` it was given, its work list and what was owed; `store`, the spec repo
    commit the store and `verification.json` stood at before it;
  - `reworded` and `added`, per criterion the criterion as its session left it, and `removed`, the ids of
    those it took out, none of the three where the driver died with the session;
  - `repos`, per repo its `branch`, the `base` sha it was cut from, and once the session is over its `head`
    and `own`; and `green`, that every gate passed and it may land;
  - its gate's record in the primary repo, and `base_reds`, per command that was red twice under its gate
    and whose red is not its commits': `repo`, `cmd`, `head`, the base's commit it was then run on without
    them, the `tests` that run listed or its runner named, null for none, the `logs` of the three runs, and
    each only where it holds `flaky`, the list of each run with the commits, for a red no test had in both,
    `noted`, for one the full test run noted, and `moved`, the repos that stood elsewhere than that run had
    them.
- `doc_phase`: the doc phase's run, the first or the one a later merge owed.
  - its number as `run`; its `stage`, `writer`, `landing` or `done`; its `session`; the `phases` it was
    handed; `rounds`, how many of `base_dispatches` it and the runs before it were handed the commits of;
  - `watched`, the code repos its writer's last session found clean and on their base, the primary and a
    shared one left out, empty once the driver has seen that it left them so;
  - until the writer is over `own`, null while a session runs; from then on `ended_on`, the branch other
    than its own and the base that it left the primary repo on, null for none;
  - the `commits` it is credited with, `{repo, sha}`; `spec_base`, the spec repo's HEAD at the first
    dispatch, which its spec check runs against; and `earlier`, the runs before it, each its `run`,
    `phases`, `rounds` and `commits`.
- What the hold goes by ([run-loop.md](run-loop.md) § Delivery):
  - `owed_cleared`, per close-out entry and what it was owed before, `push` or `test`, the agent's clearing
    note the driver last saw on it, `note`, its place among the entry's notes, and `bases`, where each code
    repo stood then, or at a test-fixer's commit since: what a later change to a file the entry names is
    read against;
  - `owed_asked`, per entry the hold last asked about, how many `notes` it had and the phases `merged` by
    then;
  - `owed_passed`, how things stood when the hold last passed: how many `notes` each live entry had, and
    `repos`, each with commits of the slice's still to go out: its `base`, those `commits`, where `origin`
    stood, empty for a branch it had not, and how many `pushes` had gone out of the checkout;
  - `let_out`, per entry that the slice's pushes took out, each repo it went out with and how many notes it
    had then: a push there can still be held on what came after them alone.

### Delivery, and Acceptance

- `delivery`: Delivery's record, the run's rounds and after them the fixes pass's
  ([run-loop.md](run-loop.md) § Delivery).
  - `gate_runs`, its gate's runs over every repo; `gates`, per repo that gate's record, with `measurements`,
    one per red over a selection (§ A measurement); and `rounds`, below.
  - `unsettled`, per repo the range a push would have carried, `from` and `commit`, when the driver last saw
    commits of the slice's there that origin lacked. It looks as each step lands something, and the row
    stands until the repo's last push was followed to its end.
  - `behind`, how many rounds in a row carried what an acceptance round had committed behind the one before,
    -1 once that stopped the run, whose resume counts for none.
  - `let_through`, per repo the lines by which a check said that an answer let a hit out, each entered in
    the close-out report once.
  - `table_at`, the commit whose `[delivery]` table is taken for the one before the slice, null for none;
    `table_left`, where the primary repo's base stood as the run last asked, by which the fixes pass knows
    what the slice took off its pushes; `table_read`, per commit whose file does not read the one that was
    read in its place, null for none; `retired`, a row per check and repo that an answer retired it for:
    `cmd`, `repo`, whose answer it was, `by` and `at`, the `document`, and the id of its `event`, null until
    it is written; and `table_told`, the changes of the table that the close-out report has, each a repo, or
    `others`, and a command.
  - `let_go`, a row per run and repo whose commits a person let out with this slice's push: the `run`, by
    its slice and when it began, the `repo`, the `commits`, whose answer it was, `by` and `at`, and the
    `document`.

  **A round** has its number as `round`, `started_at`, `merged`, how many phases had merged as it began, and
  its `outcome`, null while it stands open: `delivered`; `rollout_failed`; `agent`, where the acceptance
  session pushes; `kept`, where the project pushes nothing; `back`, where the run had something to write
  first; or `left_out`, where the fixes pass left out what was not on origin. `why` goes with `agent`,
  `back` and `left_out`. It also has
  - `accepted`, the reds its gate goes on over: `repo`, `cmd`, the `tree` it holds on alone, `log`, `why`;
  - `checks`, the project's checks before a push: `repo`, the `range` read, and how the command ran;
  - `reds`, the runs whose red the round routed: `run`, its name, `commits`, and `results`, rows as
    `gate_sweep`'s with their `delivery` and what was `measured`;
    - a suite's of the gate has `second`, what a second look on the same tree saw: `red`, where the gate or
      one of its failing tests alone was red again, `green`, where the gate ran again and it was not, and
      null where the gate did not run again, as where those tests passed alone;
    - `passed`, once its test-fixer answered `blocked`: whether `second` is green by then. It does not say
      that the gate went on: a suite that had its red phase, or whose red the fixer places in the slice, is
      the operator's question all the same;
    - `older`, true on a red that the slice's last writes did not make and that is asked about, since the
      suite had its red phase;
    - a build's has `build`: its `commit`, the `dir` of what the project's command wrote, the `tests` it
      listed, and `why` they say nothing here, null where they do;
  - `met`, per repo another command's red on which a second look at one red ended, until the gate takes it
    up: `tree`, `cmd`, `log` and `start`, the byte its output begins at;
  - `pushes`, below, and `refused`, per repo how often in a row its push did not go out;
  - `unread`, the repos whose push no check of the project's reads, once the log has said so; and `table`,
    why the project's first `[delivery]` table, gained since the driver started, waits for its next start;
  - `tested`, the acceptance round that ended behind it, which a failed rollout waits for before anything
    else is pushed; `only`, in a round before that, the repos that hold an answer to it, which alone go out;
    and `stood`, at an end by the driver, per repo the commit it stood at and what it was owed, `push`,
    `follow` or null, by which such an answer is known;
  - `behind`, true where an acceptance round's commits had the loop go round again behind it;
  - in the fixes pass `pass`, `fixes`, `again`, the reds it ran once more, each its repo, command and tree,
    and `late`, where its branches stood under a gate past its time.

  **A push** is a row of the round it was made in. So is one that another hand made, `by` saying so, and a
  commit followed afresh, after a red build, a failed rollout or a push that overtook it. It has its `repo`
  and `base`; `from`, where origin stood, null for a base it has no branch of; the `commit`; `pushed`,
  whether origin has it; `push`, how the project's wrapper ran, null for a plain `git push`; `follow`, how
  the command that followed it last ran; and its `outcome`: `delivered`; `pushed`, where nothing follows it;
  `build_red`; `red_accepted`, where a ruling, or in the fixes pass the operator's words, goes on over that
  red; `rollout_failed`; `overtaken`, by a later push or by its round's end; `not_pushed`; or null until it
  is known.
  - One whose build is red has `stood`, where each repo stood as it was found red; `again`, the empty commit
    the driver made to have it built again; and where it is the operator's question `asks`, `asked`, how
    many phases had merged by then, and `stop`, which of the stops on record put it. It counts as asked once
    that stop is on record and is not `untold`: a driver killed before that asked nobody. `ahead_of_order`
    names the repos with its fix that they were asked to push ahead of the plan's order.
  - One whose rollout failed has as `event` the close-out entry the driver made of it, null where it could
    not be written.
  - `went_on` has the operator's words where the fixes pass went on over it.

  **How a command ran** is its `cmd`, its `exit`, null for one ended at the driver's cap, its `log` and the
  `dir` it was given. A wrapper is there with `cut` and no exit while it runs, which a stop leaves so.
- `test_rounds`: the acceptance rounds dispatched, which number their verdict files.
- `test_origin`: every origin that had moved when the driver looked, before a full test run or a push or in
  the wait for the devlock, a row each in the order met: the `round`, the acceptance round to come; `repo`
  and `base`; `origin`, the commit its base stood at; the `own` and `behind` counts of the commits each side
  had alone; `how`, `rebased`, `merged` or `left`; `head`, the base's commit after it; for one taken the
  `sweep` that ran on that head, null where none did, and for one left `why`. The round's dispatch says a
  repo's last row.
- `owed_to_push`: the criteria the last acceptance round left `owed` to a push still to come, each with its
  rationale. The round after that push is held to a verdict on them.

### The fixes pass

- `fixes`: the pass's record ([run-loop.md](run-loop.md) § The fixes pass).
  - `stage`, `cut`, `dispatch`, `delivery`, `record` or `done`; `outcome`, `nothing`, `landed`, `partial` or
    `carded`; the `reason` what is not on origin was left out; `branch`; `session`; `started_at` and
    `ended_at`; and `store`, the spec repo commit the store stood at as the pass found it.
  - `entries`, per entry its `state`, `pending`, `landed` or `carded`, whether it is a left-out wrap-up's
    `landing`, its `commit` and `repo`, the `reason` it was carded and whose `card` it is, `wrap-up` or
    `driver`, and `written`, once the store has its end.
  - `repos`, below; `spec_commits`, its fixes in the spec repo; `unsure`, per repo that sessions share the
    commits there that name an entry and of which no verdict says whose they are, each its sha and its
    subject; and `picked`, per landing entry and repo each wrap-up commit with its pick.
  - `since`, where each repo that sessions share stood as the pass first began; `known`, the entries the
    report held then, and `noted`, how many notes each had.
  - `rounds_before` and `gates_before`, how many rounds and gate runs `delivery` held as its own delivery
    began, `run_pushed`, the repos that had been pushed by then, and a `table_at` of its own.
  - `stops`, its stops as `bailouts` has a run's, less `phase`, `run_phase` and `attach`; `asked_on`, the
    repo and commit of the push one asked about, until the operator went on over it; and `asks`, the `id`
    and `headline` of each entry it leaves for them.

  **A repo** has the pass's `branch`, null in one that sessions share, which is `shared`; its `base`; the
  `cut` sha; the `head` and `own` the session left; and what `tools/fixes_delivery.py` reads off git before
  it does anything:
  - `commits`, the pass's own as the branch or origin has them by now, a test-fixer's and a person's among
    them, each its sha and the subject it is known by; `out`, those origin has, and `pushed` where that is
    all of them;
  - `undone`, per sha the commit that took its change back; `gone`, those taken out by hand over a stop;
    `left`, those left out; and `there`, those whose change origin had already, each with the commit of
    origin's that has it;
  - `without`, the commit the fixes stand on; `tip`, where the pass last saw its branch; `taking`, where
    that stood before the driver began to take origin in, and `rebased`, that this moved it, until the
    commits are looked for again;
  - `landed`, the sha the base stood at at the end, null where nothing of it is out; `kept_on`, the branch
    beside the pass's own that has what was left behind a push; and `stands`, where the base holds what was
    left out all the same.
- `fixes_left`: per repo the commit a fixes branch was left at that did not go out. A card names that
  branch, so a later pass takes another.

### A phase

`phases` has per phase:

- `status`, `pending`, `in_progress` or `merged`; `stage`, `executor`, `gate`, `merging` or null; `branch`;
  `target`; and `worktree`, a shared target's, until the merge removes it.
- `executor_rounds`, `gate_fix_rounds` and `gate_runs`, and `gate_fix_open`, a banked gate-fix round whose
  measurement or fixer has not finished, so that a resume redoes it without banking another.
- `gate_green_commit` and `gate_green_log`, the gate's evidence; and `gate_tree`, the tree the last gate
  began on, where it was the same at its end, which the re-gate takes the greens of.
- `gate_cmd`: the Target's own test command, or on a spec-repo phase the repo's own, the spec check's where
  it has no manifest.
- `gate_projects`: what the last gate ran or waived, an entry per kc project, the Target first, then every
  other component the diff touches, or every other one where root declares no tests: `project`, `cmd`,
  `outcome` (`green`, `red`, `nothing_ran`, `waived`), `test_counts` as a full test run's row has them, the
  `artifacts` of a red test, and beside it its `lint`, `cmd` and `outcome`, which can also be `covered`,
  root's bare lint having run it, or `accepted`. One the diff does not touch has a `lint` only where root's
  went bare. On a spec-repo phase `spec_check` comes first, and an owed `migration_check` last, neither with
  a `lint`.
- In a repo whose phase gates select, `gate_selection`, the last gate's two files as `changed` and `named`,
  with the `origin` commit `changed` is counted from where the branch merged it; and `named_tests`, those
  the phase's writers named, each once.
- `origin_taken`: how the phase's start took a moved origin into a diverged base: `how`, `rebased` or
  `merged`, `base`, the `own` and `behind` counts, and the slice's `migrations` there where origin came in
  over them, which the phase's gate then owes the check for.
- `review_set_start` and `review_set_ambiguous_start`: a `Review:` phase's ledger as the phase began, its
  clone and commit pairs, and the lines naming more than one commit for a clone. The slice review is pointed
  past them.
- `handovers`: per code-writer round, its number as a string, what the test-fixer reads: `changed`, each
  `behaviour` with its `plan_line`, and `breaks`, each `test` with its `behaviour`, or null for a round that
  gave none or one off that shape.
- `measurements`, one per gate-fix round (§ A measurement); and `mended`, what the gate's test-fixer
  committed, as the branch held it then, none of which ends a clearing note once the phase has merged.
- `outside_commits`: the commits its code-writer rounds reported making anywhere but on its branch,
  `{repo, sha}`, or as the verdict had it where the driver cannot read one; and as `unreported` those that
  no session had reported, which the driver found as the phase merged, or once somebody had rewritten its
  commits, in place of a `landed` that is gone. `outside_read` is the last round whose verdict was read for
  them.
- `set_aside`: what a resume set aside from a dead round's tree, each its `round`, `by` `test-fixer` where
  one left it, and the files as a `put_aside` row names them. The phase's next code-writer prompt names it,
  and it goes once that session returns. Where the phase merges with no writer after it, it becomes rows of
  `put_aside`.
- `rebase_requested`: a rebase at the merge was handed to the operator: `base`, `from`, the branch head it
  asked to rebase, and `ts`.
- `landed`, set at the merge: the phase's `root`, for a worktree phase the shared repo; the `base`, its
  branch's merge base, taken before the merge, since after it that is the branch's own head; the `head` that
  merged; and as `origin` the last commit of `origin/<base>` that the branch had merged and `base` had not.
  With `origin` the range holds origin's commits beside the phase's own: the phase digest and the doc
  phase's files read it as it is, and the slice review's leave them out. `landing` is the same, on record as
  the driver is about to merge and gone once it has. A phase the operator merged by hand has neither, unless
  a `landing` stood by then, and the dispatches name its range as missing.

### A measurement

What the driver ran again to say whose a red is ([run-loop.md](run-loop.md) § The per-phase round). **A
phase gate's** has

- its gate-fix `round`, the `red` commands, `base_sha`, whether the red is `older` than the phase, and the
  `text` the test-fixer and the writer read;
- `reruns`, per command measured on its failing tests alone where its red is `placed`, `older`, `phase` or
  `suite_only`, and `tests`, each `test`, `red` or `green` on the `tree` and on the `base`, and its own
  `placed`; and `lists`, the file of failing tests of each command whose run of it on the tree measured;
- `full_runs`, why each other red command was measured by full runs; `regate` and `base`, the outcome on the
  tree and on the merge base of each command that ran whole again there; and `passed`, whether the `regate`
  was the whole gate, green;
- the `logs` of the `gate`, the `regate`, the `base`, the failing tests alone, `rerun_tree` and
  `rerun_base`, and the gate's run after a `blocked` test-fixer, `passes`; and `copied`, the `test-results/`
  copies of the red gate and of the runs on the tree;
- `fixer`, the round's test-fixer: its `verdict` file, `outcome` as answered and `as` the driver took it,
  `summary`, `head_before` and how many commits it had `taken_back`.

**Delivery's gate's** is held against the tree of the suite's last full green, and is of one `red` command.
It has `since`, the run whose green that is; `tests`, null where they could not be measured alone,
`full_runs` then saying why, and `list`, the file they ran by; `regate` and `base`, the command's outcome
where it ran whole again there; `passed`, whether that second gate was green, and `met`, the command, log
and byte of another red it ended on; and `round`, `base_sha`, `logs`, `copied`, `older` and `text`.

**An outcome on the `base`** is `green`, `red`, `nothing_ran`, `not_run`, `unrunnable`, `timeout`,
`oom_killed`, or a red that is not, or cannot be told to be, the tree's: `other_red`, `no_test_ran`,
`unread`. The run records' merge-base files have the same.

### `history`

Append-only, a row per agent run and per gate run of the driver's: `ts`, when it ended; `started_at`;
`phase`, null after the phases; `role`; `round`; `outcome`; `summary`; `session`; `transcript`;
`duration_s`; `plugin_version`, of the process that wrote it, which a resume may make a later one than the
run's; and `model` and `effort`, null where no agent ran. A reattached round's row takes them from its
`in_flight`.

- **The driver's own roles**: `gate`, a phase's; `sweep`, a full test run; `doc-gate`, the wrap-up's gate in
  the primary repo; `wrap-up-gate`, that in another repo, and in any repo the run of a red command without
  the wrap-up's commits, `without` that command; `delivery-gate`, Delivery's and the fixes pass's, one a
  repo.
- **Their rows**: the outcome is `green`, `red` or `nothing_ran`. `repo` is there where it is not the
  primary, and on every `wrap-up-gate`; `reused` maps each command it took from an earlier green to that
  run; `older`, each command whose red it passed over as not these commits' to the log that shows it;
  `selection` has the `repo`, the `cmds` that ran over one, and the two files with their `origin`, or in a
  gate after the full test run `by`, what each selected by; `test_counts` is what the tests that ran
  counted; and a phase gate's has its `gate_projects` as `projects`.
- **`kind`**, a code-writer's: `first`, the phase's opening round, again on the one after its question;
  `gate-fix`; `red-fix`, a red phase's opening round; or `review-fix`, a fix phase's. A wrap-up's is
  `first`, or `fixes` in the fixes pass.
- **A code-reviewer's** `round` is the slice review's number, and `cycle_round` the round within its cycle.
  It has the verdict's `findings`, and `raised`, the ids of those the driver counted as tagged blocking
  though the reviewer tagged them advisory. A review-fix row has its `refuted` list. Both lists are as the
  agent gave them.
- **A test-agent's** whose clean pass the driver refused has `failed_criteria`, the ids that stood `fail`,
  and the `outcome` and `summary` of the answer after the nudge.
- **A test-fixer's**, on a phase gate's red its `round` the gate-fix round, else with no phase, has
  `head_before`, and `as` and `taken_back` where the driver overrode it or took its commits back. **A
  wrap-up's** has the id lists of its verdict.
- **A round with no verdict**: one the session limit cut off has a row, `session_limit`, and is dispatched
  again under a row of its own; a wrap-up's is `timeout` or `invalid`; any other that timed out has none.

The **transcript path** points at that session's conversation JSONL under `~/.claude/projects/`, with its
own sub-agents beside it under `<session-id>/subagents/`, so any later session can research exactly what an
agent saw and did. That is why `/dev:run-slice` commits `state.json` and `log.txt` with the slice's
artifacts: together they are the run's complete who-did-what record.

**Every timestamp both loops write or print**, the `ts` fields here, the `[HH:MM:SS]` prefixes in `log.txt`
and on the stdout announce lines, the dates stamped into `plan.md`, is the **operator's local wall clock**,
taken from the process's `TZ` (UTC when unset). The ISO stamps stay offset-aware, so they remain unambiguous
to anything that parses them back.

### An older run's record

- **Before the tail redesign** there is no `tail`, `run_phase` and the steps are of the older order, with a
  `consult_complete` and history rows of the roles `consult`, `fixes-gate` and `fixes-doc-gate`. A fixes
  pass at the stage `landing` is taken up as at its delivery. Its `spec_commits`, which that plugin took by
  their subjects, are `unsure` from then on. One stopped before that starts over with its `store` as the
  spec repo's `since`.
- **Before 0.10.187** a test's outcome in `gate_projects` can be `covered`, `gate_cmd` is bare
  `kc project test` where a root phase's own ran nothing, and no `landed` has an `origin`. Before 0.9.145 no
  entry has a `lint` and a whole-repo Target has none, and before 0.9.125 there is no `gate_projects`.
- **Before 0.10.180** a halt at a usage limit does not name it. **Before 0.10.179** a `red` on a
  measurement's `base` does not say that the same tests went red. Before 0.10.165 every `rerun` of a full
  test run was of the whole suite, with neither `tests` nor `reds`, and before 0.10.162 full runs measured
  every red of a phase's gate, with neither `reruns` nor `full_runs`.
- **Before 0.10.156** a finding of `refactor` has none of qlty's four fields.
- **Before 0.10.145** each phase had a review of its own, and its record may hold that one's keys and a
  `stage` of `review`. Only `review_rounds` is read: a merged phase with one or more is one its own review
  read, and `review`, made at the resume, starts with it in `reviewed`. A phase still at `review` merges at
  its gate, its leftovers dropped, and the slice review reads it. A code-reviewer's row names the phase,
  `round` its review round, and a code-writer's `kind` may be `ruling`, the round after the operator ruled
  on a question raised in review or funded one further fix round.
- **Before 0.10.136** no record of `base_dispatches` has `commits`, and before 0.10.114 there are no
  records.
- **Before 0.10.91** a step has no kind, clock or conversations, and the fixes pass's is in `progress`,
  which a run started before 0.10.29 has from its first resume on.
- **Before 0.10.84** nothing has `test_counts`, and before 0.10.80 no history row has `started_at`,
  `plugin_version`, `model`, `effort` or `kind`.
- A run begun on a plugin without them has no `sweep` in `gate_greens` and no `trees` in `gate_sweep`: its
  later gates take no green by what changed.

### The files beside it

**`close-out.json`** and the **`close-out.md`** rendered from it are not the driver's: created by the loops,
written by every agent through `close_out.py`, and rendered, with `close-out-record.md`, the record, by the
loops at their stages and by `/dev:run-slice` once more at the run's end, never on a write. The run header
in the record is read off this state (`created_at` → `updated_at`, the phases with those appended,
`bailouts`, `wrap_up.outcome`, `doc_phase.stage`, `delivery`'s rounds, `test_rounds`, `run_phase`), and so
is which repositories the slice touched and which it can push. What goes in the report, and what counts
for the two, is [close-out.md](close-out.md).

| Where | What |
|---|---|
| the slice folder | `log.txt`, the driver's narration; per stage a verdict file and its gate's logs: `test_fixer_result_r<N>.json`; `wrap_up_result.json`, `wrap_up_files.txt`, the slice's files where the dispatch has too many to name, `doc_gate_r<N>.log`, the wrap-up's gate in the primary repo, and `wrap_up_gate_r<N>.log`; `doc_phase_result.json`, a later run's `…_r<N>.json`; `delivery_gate_r<N>.log`, `…_commit.log`, a shared repo's red on its commit alone, and `delivery_measure_<Repo>_r<N>_….log`; `test_phase_result_r<N>.json`; `fixes_result.json`, and `delivery_gate_r<N>_without.log`, a red on the commit the fixes stand on |
| `phases/P<id>/` | `executor_result_r<N>.json`; `gate_r<N>.log`; of a red's measurement `measure_r<N>_rerun_tree.log`, `measure_r<N>_rerun_base.log` and `measure_r<N>_base.log`, the full runs on the merge base; and the test-fixer's `gate_fixer_result_r<N>.json`, with `gate_fixer_r<N>.diff` where the phase changes Secret data |
| `phases/P<id>/set-aside/` | what a dead round left uncommitted: `r<N>.patch` and `r<N>-untracked/`, a test-fixer's as `fixer-r<N>…` |
| `sweeps/r<N>/` | `<Repo>_<component>_<verb>.log`; a red test's `…_test_rerun.log`, the whole suite, `…_test_rerun_tree.log` and `…_test_rerun_base.log`, its failing tests alone, and `…_test_base.log`, the whole suite on the commit before the slice; what the suites wrote; and `test_fixer_r<N>.diff`, by the fixer's number |
| `review/` | `code_review_r<N>.md`, `review_result_r<N>.json` and `diff_r<N>/<repo>.diff` |
| `doc_phase/` | `<repo>.diff`, a later run's under `r<N>/`, rewritten at every dispatch |
| `delivery/r<N>/` | what the project's commands printed in the round, `<Repo>_before-<n>.log`, `<Repo>_push.log`, `<Repo>_follow.log`, a second run's `…_2.log`, and the folder of that name each was given |
| `set-aside/` | what the driver put aside in a repo: `<step>-<Repo>.patch`, `…-staged.patch`, `…-untracked/` |
| `setup/<repo>.log` | the last `kc project setup` of each repo the run or the fixes pass works in |
| `asks/`, `renders/P<id>/` | the questions' documents, and the images a code-writer's question lists |

- **Beside the log of a `kc project test`**, by its name, are `…_<component>_failed-tests.txt`, the tests
  that went red in it, `…_failed-tests.txt` for a bare one, empty where none did and absent where the
  project lists none; the `…_<component>_test-results/` a red one left; and where the gate selects
  `…_changed-files.txt` and `…_named-tests.txt`.
- **A diff file** has a section per phase over its `landed` range and one per commit made outside its
  Target, every `kind: Secret`'s data lines stubbed and every `Never print:` path held out: git's answer
  written down, not an agent's copy.
- **What may hold a secret, or a suite's own output, ignores itself**, so no `git add -A` in the spec repo
  commits it: the diff folders, both kinds of `set-aside/`, whose patches are unredacted, and the
  `test-results/` copies.
- **A gate's log** holds kc's own lines and, below them, the full output kc keeps under `/tmp/kc/project`,
  inlined so the log stands on its own once that file is gone: whole up to 1.25 MiB, past that its first 256
  KiB and its last 1 MiB, with a line between them saying how many bytes were cut (slice 030's backend gate
  logs ran to 35 MB each, committed to the spec repo).
- A writer's inputs come from `plan.md`, never from copies.
- **One file is in the git folder of a repo** that a run works in, `aiworkflow-checks.json`: a row per run,
  by its slice and when it began, with the folder of its `slice`, its `commits` that wait there and the
  `checks` they are to be read by before anybody's push takes them out ([run-loop.md](run-loop.md) §
  Delivery). It stands until the run is over, and then while something of it waits. A run that a plugin up to
  0.10.187 began gets its rows as it is taken up. What one left that is not taken up has none, and goes out
  with the next push there, as it did.

## The run records

What both loops keep of a run, as it goes, for a reader of every slice on the home at once: the
analysis dashboard's labeller, which its collector runs over the home's `~/.claude/plugins`, and
whose reading of these records is [labeller.md](labeller.md) § Work Units. They
live in the installed plugin's data folder, Claude Code's `${CLAUDE_PLUGIN_DATA}`, for
`dev@aiworkflow` `~/.claude/plugins/data/dev-aiworkflow/`. That variable reaches no Bash command,
so the loops compute the folder from the installed key (`plugin_data_dir`), and a loop run from a
checkout keeps its records in the installed plugin's folder all the same.
Every environment shares the home, so the folder holds every project's slices:

| Path | What it holds |
|---|---|
| `runs/<spec-repo>/<NNN_slug>/state.json` | the run loop's `state.json`, whole, at every save and at the exit record |
| `runs/<spec-repo>/<NNN_slug>/plan_state.json` | the plan loop's `plan_state.json`, the same way |
| `runs/<spec-repo>/<NNN_slug>/grounding.json` | `{"started"}`, the grounding's start, from the plan-slice session's `plan_loop.py progress --ground start` to its `--ground done`, which times the grounding's step from it and deletes the file ([plan-loop.md](plan-loop.md) § The grounding's steps); kept here so the wait dirties no slice folder |
| `runs/<spec-repo>/<NNN_slug>/slice.json` | the slice's facts beyond its state files, for the labeller, which reads no slice folder (below) |
| `…/gates/P<id>_gate_<n>.json` | every run of the phase's gate, `n` from 1 — the first, the one after a fix round or a `clean` test-fixer, the merge's re-gate: its history row and its log's path |
| `…/gates/P<id>_regate_<n>.json` | every re-gate of a red by its measurement, the red commands again on the same tree, the same way |
| `…/gates/P<id>_merge-base_<n>.json` | every full run of a red's `kc project` commands on the merge base: the gate-fix `round`, `base_sha`, each command's `outcomes`, `started_at`, `ts`, `duration_s`, `plugin_version` and the `log` |
| `…/gates/P<id>_rerun-tree_<n>.json`, `…/gates/P<id>_rerun-base_<n>.json` | every run of a red's failing tests alone, on the tree and on the merge base, the same way, the tree's with no `base_sha` |
| `…/gates/<role>_<n>.json` | the `doc-gate`, `delivery-gate` and `wrap-up-gate` runs, and an older run's `fixes-doc-gate` and `fixes-gate`, as a phase's gate, with `test_counts` over every test it ran |
| `…/sweeps/r<n>.json` | every full test run that was made, the record `gate_sweep` holds of the last |
| `projects/<repo>.json` | a project's file-class rules: `{"repo", "file_classes", "updated_at", "plugin_version"}`, its `.aiworkflowrc`'s `[[file_classes]]` in their order ([project-contract.md](project-contract.md) § File classes), `[]` where it states none; written whole by both loops at their start, so a removed rule reaches the labeller. `<repo>` is the project repository's name, as `<spec-repo>` is the spec repo's |
| `groups/<SpecRepo>.toml` | the history's groups: the seed's copy of the prototype's `adopted/*.toml` |

- **The keys.** `<spec-repo>` is the spec repo's name, the last component of its `origin`
  remote (else the checkout's directory name), and `<NNN_slug>` the slice folder's, which stays
  the same as the folder moves between `backlog/`, `active/` and `completed/`.
- **Whole files.** Every file is written to a temp file beside it and renamed into place, so a
  reader never sees half of one; a numbered record never replaces another.
- **`slice.json`.** `{"slice", "card", "title", "plan": {"phases", "acceptance_criteria"},
  "close_out": {"entries", "fixed", "carded", "closed"}, "updated_at", "plugin_version"}`, and the
  seed's two findings keys and `filing_commit` below; a key only where its fact is known. Every writer reads
  the file,
  puts its own keys over it, keeps the rest, and writes it whole. `card` is the `issue:` line of
  `slice.md`'s front matter as given and unchecked, null where it has none; `title` the text of
  its first `# ` heading. Both loops write them at their start; `plan` the plan loop at its clean
  end — `phases` as `parse_plan` counts plan.md's, `acceptance_criteria` the items of
  `verification.json` — and the run loop at its start where no plan loop wrote it, less the
  phases the run appended (`appended_phases`, `refactor`'s); `close_out` `close_out.py close`, once the
  report
  is closed.
- **The close-out's fates.** Every entry has one, the first that holds: **carded** where its
  strike hands it on, its reason opening `folded into` (a fold into another slice) or `deferred
  to` (Pilot's `deferred`); **fixed** where its strike names a commit, a change landed for it —
  the wrap-up's, the fixes pass's (`rule --commit` puts the commit on the strike)
  or a ruling carried out in a commit; **carded** where the ruling's `did`, or the strike's reason,
  holds the word card and a card id (`carded as P-12`), as the continuation records a filed card;
  **closed** otherwise, with no change: left by the wrap-up, ruled closed, struck as a duplicate,
  closed with the report. `entries` counts them all. A report not closed that still has a live
  entry tells no fates.
- **Bookkeeping never holds up a run.** The log says at the loop's start where the records are
  kept, or that none are; a write that fails is one log line for the whole run, and the run goes
  on. Nothing in a run reads them back but `slice.json`, to merge into it: the slice folder's
  state files stay the run's own.
- **The seed.** `seed_run_records.py [--groups DIR] [--data-dir DIR] [--dry-run] SPEC_REPO…`
  copies the state files of every slice folder of the spec repos it is given into the same
  places, and the groups files beside them, and writes each such slice's `slice.json` from its
  folder: `card` and `title` from `slice.md`, `plan` from `plan.md` where it parses as a phase
  queue, the close-out's fates from `close-out.json` (a Markdown report, before 0.9.57, gives
  none), and two keys a live run's history rows hold instead: `plan_review_findings`, round →
  the findings of `plan_review_rN.json` as the plan-reviewer's row keeps them
  ([plan-loop.md](plan-loop.md)), for each round whose row has none (a row from before the loop
  kept them has none), and `code_review_findings`, phase id → round → the `findings` of
  `phases/P<id>/review_result_rN.json` as the reviewer gave them, for each round whose
  code-reviewer row has none (rows carry them since 0.4.3); the keys are strings, the phase id
  as history rows give it, `{"2": {"1": [...]}}`, and a round with no findings is left out. From
  the spec repo's history it adds `filing_commit`, `{"hash", "subject", "authored_at"}`: the first
  commit that added a `slice.md` under the slice's folder, by `git log --no-renames
  --diff-filter=A`, so a moved folder's first add is its filing (the labeller's R5,
  [labeller.md](labeller.md) § Work Units). A fact the folder does not hold is left out, never
  guessed. It never replaces a record that is there, so a second run adds only what the first
  could not see — and `filing_commit`, alone, to a `slice.json` that has none. It runs in an environment
  holding the spec repos,
  a checkout or a fresh clone, since a completed slice's state files are committed.
- **The timings' seed is another tool.** `seed_timings.py` reads the same committed state files of
  a repository's completed slices, not these records, and sends their finished steps to Pilot as
  step timings for its estimate, run once per repository by a work item placed there
  ([pilot.md](pilot.md) § The progress, the past runs' timings).
- **The folder's lifetime**, tried on this home on 2026-11-15: created at its first write, kept
  across plugin updates, and **deleted when the plugin is uninstalled** from its last scope.
  Uninstall with `--keep-data`. The seed brings back whatever the spec repos hold, but not the
  gate and sweep records.

## debrief.json

Every role the run dispatches is asked at its hand-back, in the operator's words, "Before you
hand back, add a debrief: a few lines, in your own words, on how you feel this went for you.",
and gives it as its verdict's `debrief`; nothing else primes it or labels it. The ask is in the
hand-back of the code-writer, the code-reviewer, the test agent, the doc writer and the
wrap-up, and in the driver's two dispatches of the test-fixer, a phase
gate's red's (`GATE_FIXER_PROMPT`) and a full test run's or Delivery's red's (`SWEEP_FIXER_PROMPT`), never
in
`test-fixer.md`: Acceptance and the doc phase dispatch the test-fixer as a sub-agent, and a role's
own sub-agents give none.

The driver keeps each dispatch's debrief in `debrief.json` beside `state.json`, as an entry of its
own, in the order it dispatched them: `{"entries": [...]}`, an entry appended after the round's
history row, and never a field of the row; a verdict the commit nudge salvages gives the round's
entry its debrief, as it gives the row its outcome. A full test run that was made has an entry
too, its result in place of words; no other gate row has one. A dispatch that timed out, wrote no
verdict or gave no debrief in it has an entry with neither words nor a result, and a verdict the
driver cannot take keeps its debrief as the entry's words, as a valid one does; a round a session
limit cut off is dispatched again, and its entry is the one. `tools/debrief.py`
writes the file; the plan loop keeps `plan_debrief.json` by the same rules
([plan-loop.md](plan-loop.md) § The debrief). An entry:

| Field | What it holds |
|---|---|
| `section` | where the full debrief Pilot shows puts it: a phase's entries, its code rounds and its gate's test-fixer, under its first step's label, `P3 · <title>`; and every other dispatch under the label of the step it ran in, less its round (`run_tail.STEPS`): `Full test run` with its test-fixers, `Slice review`, `Wrap-up`, `Doc phase`, `Delivery` with the test-fixers of its gate and of a red build, `Acceptance`, and the fixes pass's under `Fixes` |
| `round` | the round of the step it ran under, as Progress numbers it |
| `role` | `Code writer`, `Code reviewer`, `Full test run`, `Test fixer`, `Test agent`, `Doc writer` or `Wrap-up` |
| `duration` | the dispatch's whole seconds, as its history row has them; a timeout's, the role's timeout |
| `words` | the debrief as the role gave it, the whitespace around it left off |
| `passed` | a full test run's result: `true` green, `false` red, left out where nothing in it ran |
| `why` | on the first entry of a step that carries one: the why its round opened with ([run-loop.md](run-loop.md) § The steps Pilot shows) |
| `step` | the code of the step the dispatch ran under, the active one, which `section` and `round` are read off: in `progress`, or for the fixes pass's sessions in `close_out_progress`; the plugin's own |

Beside `entries`, the file holds `debrief`, the stage session's own account of the run, given at
the close-out and handed to Pilot with the entries, each less its `step`, and `figures`, the
loop's figures as `debrief.py input` printed them to that session, kept by `input` and handed with
them where Pilot takes them ([pilot.md](pilot.md) § The debrief). `/dev:run-slice` commits the file with the
folder at the
close-out.

## bailout.json and exit codes

```json
{"reason": "<enum>", "phase": "<id|null>", "details": "…", "question": false, "document": "<path|null>", "attach": ["renders/P3/<name>.png"], "ts": "…"}
```

Deleted as a run or a fixes pass starts, so its presence means the last of them bailed. `question` splits
the two bail classes: `true` exits 4 (only the operator can move it), `false` exits 3 (an error the
orchestrator diagnoses). A question's `document` is the one the driver rendered before it exited,
`asks/<n>-<slug>.md` in the slice folder, for the stage to register; null for an error, or where it could
not be written, which the log says. `attach` is what goes with it, a line of `wait`'s each: the images a
code-writer's `question` listed under `renders/P<id>/` and the driver kept (a regular file inside that
phase's folder with an image suffix; the rest is logged and dropped), the slice review, or the close-out
record.

A `§` in the table is [run-loop.md](run-loop.md)'s, which says what the answers do. The `details` say what
the stop is on and what puts it right.

| Reason | Question? | Raised when |
|---|:-:|---|
| `operator_question` | ✓ | a code-writer or the doc-writer returned `question` |
| `run_action` | ✓ | a code-writer or the test agent returned `action`: an act outside the run (§ The per-phase round) |
| `review_question` | ✓ | the driver's rule sends a slice review's verdict to the operator: a finding that clears the bar at round 3 of its cycle or later, a `critical` at any round, from round 2 findings it cannot read, or funded findings that name no Target of the reviewed phases (§ Slice review) |
| `red_question` | ✓ | a row of the full test run, of the gate before the push or of a red build is red again after the red phase appended for it, or a suite's red at that gate is not settled by the test-fixer (§ A red full test run, § Delivery). The details give the bullet that goes on over it |
| `delivery_hold` | ✓ | a check the project names before a push exited other than 0 on the range that push would carry. The resume runs it again whatever was answered, but for a person's `Retire it` (§ Delivery) |
| `delivery_red` | ✓ | the build of a commit the driver followed is red, and nobody made it the slice's, or its red phase left nothing to push in that repo and it is red again; or its fix is in another repo, beside commits that the plan's `## Push order` has go out after the red one (§ Delivery) |
| `owed_hold` | ✓ | a live close-out entry owed before the push or Acceptance is neither struck nor cleared as the slice is to go out. The resume reads the report again (§ Delivery) |
| `another_run` | ✓ | a push of this slice's would take out commits that another run left on the same base, one that is not over or whose plan holds that repo. A person's `Let them out` lets them go, and the resume looks again (§ Delivery) |
| `push_ask` | ✓ | the launch had no grant for a push that deploys, and a repo is to go out that the operator was not asked about. The resume names it with `--ask-push`, or the plan holds it (§ Delivery). In the fixes pass its command names it, or leaves the fixes out (§ The fixes pass) |
| `plan_doc` | ✓ | the plan doc is broken and no session could fix it on a nudge |
| `plan_unreadable` | – | `plan.md` cannot be read at all (the details give the OS error) |
| `generation_exhausted` | ✓ | a third follow-up generation of appended work is pending (§ The generation bar) |
| `prerun_action` | ✓ | at a start, before the actions owed before the run were all met: one whose check fails, struck or not, or one without a check the driver can run that nobody struck (§ Protocol invariants) |
| `missing_tools` | ✓ | a Target repo's manifest calls a `cexec <tool>` this environment does not run, at a start or at a phase gate that meets it (§ Protocol invariants) |
| `missing_services` | ✓ | the host's own `.kubecoder/config.yaml` declares a service this environment does not run, at a start (§ Protocol invariants) |
| `service_oom_killed` | ✓ | a command of any gate or of a full test run went red while `kc env describe` says a service the pod runs was `OOMKilled` since it began, or while cexec lost its tool container. No fix round is spent (§ Protocol invariants) |
| `rollout_failed` | ✓ | in the fixes pass alone, the rollout of a push failed or did not come (§ The fixes pass) |
| `fixes_setup` | – | a repo the fixes pass works in is gone or cannot be set up, with nothing carded (§ The fixes pass) |
| `target_not_cloned` | – | a pending phase's `Target:` is a repo path the environment's `.kubecoder/config.yaml` declares and the pod has not cloned (§ The plan is the queue) |
| `blocked` | – | an agent reported `blocked`, or its protocol failed after the nudge; a merge or a rebase conflicts; a checkout stands on another run's branch, or off the one the run needs; a repo stands on no branch that can be its base; a base was rewritten while a branch under way holds what was taken off it, or so that nobody can tell where a test-fixer's open round began; a `rewrite` ruling stands over a history nobody rewrote, or names an id the review did not find. In Delivery: a push that did not reach origin in three tries, a `follow` command that could not tell twice how the push ended, either of them ended at the driver's three hours, commits that came in behind three deliveries in a row, commits, or a branch, that somebody took off origin and that the push would put back, an `aiworkflow-checks.json` that does not read, or with `test_phase` off an origin the driver could not take in |
| `gate_red` | – | the gate stayed red through the gate-fix cap (three rounds, each a measurement, the test-fixer and, on its `issues`, a writer's round), or is red at the merge |
| `devlock_timeout` | – | the dev occupancy lease stayed held past the wait cap |
| `timeout` | – | a command of a phase's gate, of a full test run or of the gate before the push exceeded its limit, or an agent session did with no usable verdict on disk |
| `unverified` | – | after the one nudge a criterion in `verification.json` still has no verdict the driver accepts, or is still ruled `fail` with no phase appended for it (§ Acceptance) |
| `unpushed` | – | where the acceptance session delivers, `origin/<base>` still lacks commits of a repo of the slice's after the push check's nudges (§ Acceptance) |
| `redaction` | – | a diff the driver hands an agent could not be redacted (`tools/redact_secrets.py`): a manifest's Secret it cannot bound (JSON, flow style, a line that reads as `kind: Secret` but is not a block-style key, a comment included), a diff that does not match its blobs, or a blob it could not read. The details name the file, side and line, never a line of it. No agent is handed that diff |
| `plugin_version` | – | the installed plugin's version differs from the loop's own, at a start or before a dispatch (§ Protocol invariants) |
| `protocol_failure` | – | a git command failed; an agent left uncommitted changes, or work on another branch; the worktree was dirty at a merge; a shared target's merge failed five times over; the primary repo is shared, or `kc env describe` does not answer; a `CLAUDE.md` procedure-doc pointer is missing; `.aiworkflowrc` no longer loads; the refactor check cannot count; a `verification.json` item carries a key outside the schema; the close-out store or `verification.json` does not read where the run goes by it; or a resume finds a tail that an older plugin began |
| `lost_work` | – | a commit the driver recorded on a phase branch is not on it any more, and the branch is no rewrite of the phase's work onto its base, or a `pending` phase's branch carries commits the run has no record of ([below](#a-phases-branch-held-against-its-record)) |

Exit codes: **0** slice complete · **3** error bail · **4** operator question · **7** halted: Pilot's halt
file, met at a safe point, or a usage limit other than the session limit, which ended a session, each with
`state.json` current and the stop in `halts`; or the halt file at the start, with nothing run or recorded ·
**2** usage or precondition: a `state.json` that exists without `--resume`, a run resumed over its stopped
fixes pass, a slice another driver is running, a missing or unparseable `plan.md`, a missing
`verification.json`, a dirty tree at preflight, a missing agent definition · **130** interrupted · **1**
unexpected error. The fixes pass has the same ones, and [run-loop.md](run-loop.md) § The fixes pass says
which stops are its own.

**Detached.** `run … --detach`, what `/dev:run-slice` launches, puts the driver in a session of its own, off
any terminal, so no caller's cap on one command can kill it: the harness's background cap is 2 h, and on
2026-09-30 it killed three runs mid-flight. It returns once the driver holds `run.lock`, or with the
driver's own refusal and exit 2. It publishes the run's steps once before that, and `wait` from then on.

**`run_loop.py wait <slice-dir> [--for S]`** waits on the driver in the foreground, inside the session's
turn, since a turn's end is the work item's ([pilot.md](pilot.md) § A turn's end is the run's end). By
default it waits a minute under the Bash tool's cap on a foreground call, `BASH_MAX_TIMEOUT_MS`, which the
host's settings put in the session's environment, and at most 3300 s; 540 s, inside the tool's own ten
minutes, where no cap is set. Each return costs the session a model call, so the call is as long as the cap
lets it be, and while the driver runs a `--for` under that default is refused with exit 2 and the `next:`
wait to run instead: the full wait or none. What it answers is a signal, not a report:

- **0**, the run ended: `ended: exit <n>`. For a halt then where it stopped, `halted: before P3`, and at a
  usage limit its reset and notice too, `halted: in the [P4] [code-writer] session — the account's usage
  limit, resets 2026-12-10T11:00+01:00: You've hit your weekly limit · resets 11am (Europe/Amsterdam)`. For
  a bail its `reason:`, the `document:` to register where there is one, its `attach:` lines, and the
  `bailout:` file.
- **5**, still running: `running`, with the active step and the time in it where the state names them,
  `running: P4 code, 12m`, and the `next:` wait to re-arm with nothing read.
- **6**, no `exit` recorded: `gone`, and the `next:` relaunch.

Every `next:` that names a wait is followed by a `timeout:` line, the milliseconds the session's Bash call
for it takes. A fixes pass's lines are its own ([run-loop.md](run-loop.md) § The fixes pass).
**`run_loop.py stop <slice-dir>`** sends the driver SIGINT, as Ctrl-C: the 130 path.

## Resume and crash recovery

`run_loop.py run <slice-dir> --resume` goes on from `state.json`. It runs no preflight: the caller owns the
state it resumes into. Each step is taken up by its own record. `run_phase` says one thing beside: a run
that stopped after its slice review makes neither the full test run nor the review again, but for a phase
that no review has read (before 0.9.28 the bail overwrote it, and slice 209 paid a second full test phase
for that).

A bail leaves each code repo on its base, but for one with uncommitted work or on a branch the run did not
make. An interrupt, a halt and a kill leave everything as it stood, since a session may be gone back to.

### What a start does first

In this order:

1. **The lock**, and the driver that `state.json` records ([below](#one-driver-per-slice-folder)): exit 2.
   Then Pilot's halt file: exit 7, nothing recorded. Then a fixes pass that stands stopped, which its own
   command takes up: exit 2.
2. **The record becomes this driver's.** The log says where the one before left no `exit`. `exit` is
   cleared, `driver` written, the active step's clock runs on from what it banked, and `bailout.json` is
   deleted. The commits of an acceptance round whose verdict nobody had read are taken from it.
3. **What a killed driver left running is ended**: a command of the project's, since a wrapper would push on
   its own, which a start that the halt file refuses ends too; and a rebase or merge of the driver's own
   (`taking`), which is aborted. An edit in that tree is somebody's, since the driver rebases a clean one,
   and is put aside first.
4. **A tail that an older plugin began** stops the run (below).
5. **A question nobody was asked is asked.** Where a driver was killed or interrupted with one on record, in
   `bailouts`, before an exit 4 put it, this start writes it to `bailout.json` again and exits 4 with it: a
   resume would else take the plan as it stands for the answer. It is `untold` until an exit 4 puts it, over
   any number of starts that end before they come to it. One of the fixes pass's is marked the same at its
   next start, so that a red build is asked about once more and not built again.
6. **What refuses a start**: the plugin's version, an action owed before the run, a checkout on another
   run's branch.
7. **What came in over the stop** is told from the run's own (below). Then the tools and services are
   checked, and the installs run.
8. **What the stop cut short after the phases is finished**, before the plan is read for a phase to run:
   were the phase first, a session would be taken up again over work it never saw, and that work would count
   as reviewed or tested. In turn a test-fixer's open round on a red of the full test run or of Delivery's;
   the wrap-up; the answer to a slice review's question, so that a phase the operator added with it gets a
   review of its own, and the driver's own rebase at its start passes for no rewrite of the history; and
   else the slice review, the docs or the acceptance round, where it has a session to go back to, its
   verdict is on disk, or the docs' writer was over. An acceptance round takes the lease first, as any does.
9. **The loop.** The plan is parsed again, so phases appended since run. Stamped ones are skipped, and one
   under way goes on from its last clean stage. What merged since the last review, docs or acceptance round
   has a new one of each.

### The steps after the phases

What a resume finds of each, and does with it. A split phase, a red phase or a fix phase on record that is
not `appended` gets its section.

- **Refactoring.** `refactor` is there: the first count is not taken again, the second only where `left` is
  null, and no finding is entered twice.
- **Full test run.** One that a stop cut short has no record, and is made under the next number, with the
  greens that stand. A test-fixer's round with no `as` goes on under its number; one that never had a
  session starts from the base as it stands, so that a commit made there by hand is no part of what is taken
  back; and one whose history row says that it was over is ruled on alone. A red it finds to be a phase's
  goes on record at once, since the next run would not know what it measured. `red_question`: the answer's
  further phase is appended, or the run goes on over the row a ruling accepts.
- **Slice review.** An interrupted one goes back to its session, or its verdict is taken. `question`: the
  answer is carried out without reviewing again.
- **Wrap-up**, with no `outcome` yet. `green`, it lands. Any other is undone, its branches deleted and what
  it wrote in the store and `verification.json` taken back, and starts over when the run gets there. Where
  one of the two files does not read, as after a hand edit with one comma too many, the resume stops first
  and changes nothing in it.
- **Doc phase.** At `writer` the round goes on in its session, or its verdict is taken; one whose history
  row says that it was `done` is not made again, and its pages land. With neither, the doc branch is cut anew
  and the primary repo goes back on its base. What is uncommitted there and in the repos it `watched` is put
  aside, since a phase that runs first would commit it. At `landing` each repo, and the branch it `ended_on`,
  is looked at again, and the docs land with no second writer. With the phase switched off over the stop, docs
  whose writer was over land, and those of a writer that was cut short are put aside, since none will write
  them again.
- **Delivery.** An open round goes on, unless a phase merged since, which closes it as `back`. The answer to
  a red's question comes before anything runs. A gate's green stands on its tree and a check's pass on its
  range. Origin is asked whether a push went out, and one that did is not made again. A build whose end is
  not known is followed again on the same commit. After a round that ended `rollout_failed` and is not
  `tested`, Acceptance is next, but for a repo that holds an answer to it.
- **Acceptance.** An interrupted round goes back to its session, or its verdict is taken. Any other is
  dispatched afresh.

### A round that a stop cut short

When a run dies mid-agent (host restart, quota stop, Ctrl-C) or a usage limit halts it there, `in_flight`
lets the resume **reattach**.

- **The verdict file is read first.** Every dispatch unlinks it, so a valid one was written by the
  interrupted round, and the round is complete: counted from the file under the record's session id, with no
  duration on its row and no session resumed or spawned. Slice 222 spent a second full test phase on a
  `clean` verdict already on disk.
- **Else the session is resumed**, with a recovery prompt that says the interruption came from outside and
  is no outcome of its own: Ansible 034's doc-writer, reattached after a kill, read its cut transcript as
  one and handed back `blocked` within 18 seconds. It names each phase the plan has gained since the
  dispatch, which a `test-agent` would else find missing and append once more, and what was put aside of its
  tree.
- **The round keeps its number**, whatever its role, so caps do not re-fire, counters do not double-advance,
  and the verdict path the resume computes is the one the record names.
- **The record stays until the round is taken up again or dropped on purpose**, over any number of stops: a
  resume that is stopped before it gets there, by a missing tool, an updated plugin or a wait for the lease,
  leaves it to the next.
- **The session id is in it from the turn's first seconds**: the driver polls `kc session status` while the
  send runs rather than reading it after, because a send that hangs once the turn has ended never returns
  (slice 222's test agent). The same read logs the id and the transcript path.
- **Never reattached** are a session that timed out, whose record is cleared as the timeout fires, since a
  stuck agent is a problem to surface, not to continue; a phase gate's test-fixer, whose round is measured
  and dispatched afresh; and the wrap-up, in either of its dispatches, whose stage starts over unless its
  gates were green already.

**A valid verdict on disk counts, whatever ended the session**, since it is the last step of every role's
protocol: a timeout, where the agent finished its work, committed it, and the turn wedged afterwards; a
non-zero exit, the send killed or the worker interrupted; and a commit nudge, which repairs a round ruled
`blocked` for a missing verdict, its history row and the outcome the loop acts on, where it also left a
valid one. Only a missing or invalid verdict is the timeout's bail or the protocol failure.

### What came in over a stop

A run stands stopped for hours, each repo on the branch it had, and people work there. So a driver takes
down how it leaves each repo as it ends (`stood`), at a bail, an interrupt and a halt alike, and the next
one holds what it finds against that (`tools/over_a_stop.py`). After it each session, gate and install finds
the repo as the run left it.

- **An edit** is put aside. What the stopped session had left uncommitted stays for that session, and the
  edit alone goes. No later writer is told of it. Where no session was open as the driver ended, nor had
  left something that the driver was still to settle, all that is uncommitted is an edit.
- **A commit** stays where it was made, and goes out with the slice. It is no part of a test-fixer's round
  that was open: the round is counted from behind it, where its session had committed nothing yet.
- **A commit on a detached head**, which no branch has, gets one, `aside/<slice>-<step>` as below.
- **Another branch that is checked out** is somebody's own: the one the driver left checked out is again,
  and theirs stays as it is.
- **A base that somebody rewrote** has the driver's record of the slice's commits follow, with a ruling for
  it or without ([run-loop.md](run-loop.md) § Delivery, *Whose a commit is*). Where the branch of a phase,
  a wrap-up or docs under way still holds a commit that they took off that base, the run stops (`blocked`)
  until the branch is taken along: its merge would bring it back. A test-fixer's open round is counted from
  the commit that took the place of the one it began behind, known by its author, date and subject. Where none
  has them, the run stops (`blocked`), and the operator names it as the round's `head_before` in `state.json`.
- **After a driver that was killed nobody can tell** a session's half-done work from an edit. All of it is
  put aside, and the session that is taken up again is told where, since it knows its own. That a base was
  rewritten is told by `base_left`, at every step alike: it was where something is gone of what stood there
  as the run last had it in hand, and a rebase, the driver's or a session's, takes nothing off it. A record
  with no `stood`, as an older plugin leaves, is read as a killed driver's, and one with no `base_left` by
  `base_seen`.
- **A phase's own branch** is looked at for an edit alone, and a commit there is the phase's. With no writer's
  session to go back to, what is uncommitted goes into the phase's `set-aside/`, and its next writer is told
  of it. Where the phase merges with no writer after that, the operator is, by the event below. The wrap-up's
  is not looked at: it starts over, and knows its own. **A shared repo** is passed over, whose tree and base
  are every session's.

**The run looks again as it comes to work in a repo** that no session shares: before it cuts a branch there,
a phase's, the wrap-up's or the docs', before a full test run, and as each pass of Delivery begins. A repo that
only a later phase takes up is first looked at then. No session of the run's is at work in it, so whatever is
uncommitted there is put aside and any branch but the base gives way, as over a stop. The suites read what is
checked out, and what goes out is the base.

**And before a red phase gate is fixed.** Nobody of the run's works on the phase's branch while its gate
runs, so what came in there since the gate began is put aside before the test-fixer's session or the
writer's starts, or as the driver stops in that gate, and the operator is told. What lay there before stays, a dead round's new files among it.
The project's own tests can leave files too, round after round, and nothing in a tree says whose one is. So
new files that an earlier gate of the run had left in that checkout as well are put aside with no word to
anybody. An edit of a file that git has is always told of, and so is anything new beside theirs.

**A repo's base is the branch it stood on as the run first saw it**, whatever somebody has checked out there
since. A `phase/…` branch, a detached head and a branch with no upstream are none. A phase that comes to a
repo on one of these stops the run (`blocked`) until its base is checked out, as preflight refuses the first
and the last at the start.

### What the driver takes out of a repo

People work in a checkout while a session is at work there too, and nothing in a tree says whose an edit is.
A test-fixer's round that is not `clean` is taken back, and so is what a wrap-up or a fixes pass that is
left out had not committed on its branch. A step that starts over goes back to its base: the wrap-up, a
doc-writer's round and a fixes pass before its delivery. All of it goes through one place
(`tools/put_aside.py`), before a branch is deleted, a base reset or a tree cleaned:

- **Nothing uncommitted goes without a copy**, whoever left it: a patch that `git apply` takes, and copies of
  the new files, in the slice folder's `set-aside/`.
- **No commit goes that the round's verdict does not list.** It keeps a branch, `aside/<slice>-<step>`, which
  nothing of the run's deletes. A round that was cut short has listed none. Where nothing stood on the
  branch as the round ended (`own`), a commit made there since is taken into the base instead, if that
  fast-forwards, and goes out with the slice; but on the branch of a fixes pass, which pushes its own alone.
  Once the pass is in its delivery, what is on that branch is the pass's.
- **The operator is told of each once.** What reports the round names the place: the event of a wrap-up that
  was left out, the card of a fix that did not land, the entry on a noted red, the question or the bail of a
  stop. What none of these names by the next dispatch has one event of its own, and it comes to the operator,
  who alone knows whether it is theirs. Where all of it stood there as a round was cut short it is most
  likely that round's own, and the event goes to the record and asks nobody.

A phase's own round that died is the one exception: only the phase works on its branch, and what it left
goes to its next writer (`set_aside`, `P<id>/set-aside/`).

**No run works in a checkout that stands on another run's branch.** A slice's fixes pass takes its branch in
the same checkouts, and stands on it while a test-fixer's round is open. A run stops there (`blocked`) at
its start, before a phase and as often as its steps go round, with whose turn it is.

### A tail that an older plugin began

Before the tail redesign the docs and the wrap-up came after the push and a completion consult before the
test phase, so the same records mean something else: `run_phase: docs` was a slice that is out, and is one
of which nothing was pushed. A state translated from the one to the other would be a guess. So a run marks
its state with `tail: 2` before its first step after the phases, and a resume that finds such a step on
record and no mark bails `protocol_failure` (`tools/run_tail.py`): a full test run, a slice review, a
consult, a test round, a run of the docs, a wrap-up, or the list for Pilot with one of them begun, each
alone, since a run stops between two writes.

- No repo is touched and what the state had on record stands, the interrupted session among it, so the older
  plugin takes the run up as if this stop had not been.
- The bail names the plugin that ran the last round and says how the run is finished. That plugin is never
  installed again for it, since the plugin home is one for every run.
- A run whose old tail appended a phase and codes it now is past its coding all the same, by what it has on
  record. One in the phases that refactoring appended is not: that step is what it was.
- A run still in its coding phases is resumed as any, and takes the steps after them here. So is the fixes
  pass over a run that an older plugin finished.

### A phase's branch, held against its record

Before the driver resets or recreates a phase's branch, and again after every writer's and test-fixer's
round, the commit it recorded there, the gate's last green (`gate_green_commit`), must still be on it. Where
it is not:

- **The base carries it**: the merge landed and the run died before the record caught up. The resume stamps
  the phase, with the range that was on record as `landing`, and moves on.
- **The branch carries the base's tip and has commits of its own over it**: it was rewritten onto its base,
  by a writer's or a test-fixer's rebase onto a moved base, on a ruling or on its own, or by a reshaping of
  its commits. The record follows it: the gate's green is cleared, so the gate runs again before the merge,
  and the slice review reads the phase's whole landed range as it reads every phase's. That is the bar the
  driver's own rebase meets. Before 0.10.150 such a branch bailed `lost_work`, and the two remedies the bail
  offered were lossy.
- **Anything else** means the work is gone, and the run bails `lost_work` rather than rebuilding the branch
  from base and spending a round redoing a commit it cannot account for: a branch that does not carry the
  base's tip, and one reset back to its base, with no commit of its own.

A `pending` phase whose branch exists with commits the base has not got bails the same way: the
`git branch -D` that would otherwise clear the name takes them with it. Rounds spent before the first green
gate are the one gap: they leave no commit on the record to check.

**The driver rewrites the record itself in one case**: a base that moved under an unshared target's branch
by merge time (a shared target merges instead). The branch is rebased onto it, the phase's diff proven
identical before and after, and the gate's green cleared. Where that rebase does not apply cleanly, or
changes the diff, the driver bails `blocked`, hands the rebase to the operator and marks the phase
`rebase_requested`, since a hand rebase has the `lost_work` shape. The resume takes a branch that then
carries the base's tip as the one asked for, its gate run again, and bails `blocked` again over one that
does not.

### The fixes pass

Its own command takes it up, by `fixes.stage`. At `cut` or `dispatch` it starts over from a clean slate, and
keeps `since`, `known`, `noted` and its branch's name. At `delivery` or `record` it goes on there, in the
round of `delivery` that stands open: a test-fixer's session is taken up again, the wrap-up's never. One
that was `done` when its driver was cut short begins no other pass.

### One driver per slice folder

The run holds a `flock` on `<slice>/run.lock` from start to exit, and a second driver on the same folder
exits 2 naming the holder from the lock's note, its KubeCoder environment, host, pid, start time and
heartbeat. The folder is on the spec repo, the mount every environment shares, while the code repo each
driver branches is its own. So two drivers write one `log.txt`, one `state.json` and one `phases/**` while
working two different checkouts, and the second finds no phase branch where the record says work is
committed.

- **It is held in-process**, as the devlock is, so a driver that dies releases it and a `--resume` walks
  straight in. A clean exit empties the note, so a note on a free lock is a driver that died, which the next
  logs as killed from outside.
- **A thread rewrites the note's `heartbeat:`** every 60 s through the lock's own fd, in the note only,
  never in `state.json`, which the main thread alone writes. The flock reaches across the environments, but
  `ps` in one pod cannot see a driver in another, and the note says which environment to look in.
- **The file is never tracked.** The driver that takes the lock adds `/slices/**/run.lock` to the spec
  repo's `info/exclude`, local to the checkout every session there shares and to its worktrees, so a sweep's
  `git add -A` never tracks a lock and no pull or stash puts one back. It stays until the close-out:
  `close_slice.py` deletes it from the folder it moves to `slices/completed/`, and preflight's sync passes
  an untracked one over ([preflight.md](preflight.md) § Notes on the sync).
- The plan loop holds `plan.lock` the same way ([plan-loop.md](plan-loop.md)).

**The lock alone is not the test.** A run.lock put back under a live driver, by a checkout, a pull or a
stash that rewrites the file, is a new file the driver does not hold, and reads free: on 2026-12-03 two
slices' sessions resumed a second driver that way, and one phase merged on the second reviewer's signoff
while the first held a blocking defect (AIWF-281). So a `run`, a `--resume` and a fixes pass that take the
lock read `state.json`'s `driver` before anything else, and refuse with exit 2, naming the record and what
they found, while it lives: on this host, a process with its pid that is no zombie and started no later than
its `started` (30 s slack), a later one being a pid reused since. `wait` counts such a driver as running and
`status` names it. A driver recorded on another host is not checked: its pod's process table is not this
one's, and the flock alone speaks for it there.
