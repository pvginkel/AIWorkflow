# state.json

The run loop's record of a run, key by key, and the files that stand beside it in the slice folder.
The run's other records, its exits and how it is taken up again are
[runner-state.md](runner-state.md), and what the loop does is [run-loop.md](run-loop.md).

Written atomically by the driver, and while no driver holds the lock by `run_loop.py progress --close-out`,
for `close_out_progress` alone. A dry run writes none of it. A key is there from the first thing it has to
record. A repo is named by its path and a commit by its sha, and a **tree** is a content hash of a repo's
files, uncommitted ones among them. What an older run's record has otherwise is told once, under § An older
run's record.

## The run, and its stops

- `slice`, `created_at`, `updated_at`, and `plugin_version`, the plugin the run was created under. A resume
  does not rewrite it, so runs can be read before and after a plugin change.
- `orchestrator`: the launching session's `session` id and `transcript` path, null for a hand-run.
- `driver`: the driver that holds `run.lock`, as its note names it: `environment`
  (`KUBECODER_ENVIRONMENT_ID`, null outside KubeCoder), `host`, `pid`, `started`, and for the fixes pass
  `pass: fixes`. Each start writes its own, and `status` prints it beside the lock's liveness and heartbeat.
- `step`: the plan task the run serves, as `run --step` gave it from Pilot's brief. Every document the run
  renders carries it, and a resume that gives none keeps it.
- `run_phase`: the stage the run is in, which a stop leaves as it is: `phases`, refactoring's count among them;
  `sweep`, a full test run and the routing of its reds, one that Delivery makes too; `review`; `wrap-up`;
  `docs`; `delivery`; `acceptance`; `done`.
- `by_app`: true from the run's start: its full test run can leave out an app that the slice did not
  change ([run-tail.md](run-tail.md) § Full test run). A run without it began before that, and has every
  component run.
- `tail`: `2` from right before the run's first step after its phases: which order those steps are in
  ([runner-state.md](runner-state.md) § A tail that an older plugin began).
- `in_flight`: the round at work, null between rounds, by which a resume goes back to it
  ([runner-state.md](runner-state.md) § A round that a stop cut short): `phase`, `role`, `round`,
  `verdict_path`, `session`, the phases the `plan` had, and what its history row will carry (`started_at`,
  `model`, `effort`, `kind` or `cycle_round`). `behind` is the record of an interrupted round it was
  dispatched ahead of, and `aside` the rows of `put_aside` its session is told of.
- `exit`: how the run ended, its `code` and `ts`, and `pass: fixes` for the pass's: the driver's last write,
  after `bailout.json`. The next start clears it, so a run that is not running and has none was killed from
  outside.
- `bailouts`: every stop the run made, kept here because the next start deletes `bailout.json`: that file's
  keys, the `details` clipped to 600 characters, and the `run_phase`. A stop on a check of the project's has
  `about`: the `repo`, the `cmd` and whether `Retire it` was offered (`retire`); one on what another run left
  has the `runs` it asked about, by the ask, each its `run` and its `commits` per repo. `reported` says that the
  resume entered it in the close-out report as an event, so that each stop is entered once; `untold`, that
  nobody was asked its question ([runner-state.md](runner-state.md) § What a start does first); and `unread`,
  why its document did not read back.
- `halts`: every stop at Pilot's halt file or at a usage limit that ended a session: `at`, where the run
  stood, the `run_phase`, `fixes` for the fixes pass, `ts`, and at a limit `limit`, the API's notice, and
  `resets_at`, null where none reads. A halt is no bail, and nothing reports it.
- `prerun_held`: the ids of the actions owed before the run, once all were met. They are never evaluated
  again: the checks gate the start and nothing after it.
- `stood`: how the last driver left each code repo that no other session shares: the `branch` and `head`
  checked out, the commit its `base` stood at, and the `tree`, null where git could not say. A resume holds
  the repos against it and takes it off ([runner-state.md](runner-state.md) § What came in over a stop). It is
  absent after a driver that was killed and at exit 0, and a start that ended before it had looked leaves the
  one it found.
- `taking`: the repo whose base the driver is taking origin into, for as long as that rebase or merge runs.
- `put_aside`: what the driver took out of a repo ([runner-state.md](runner-state.md) § What the driver takes
  out of a repo), a row each: the `step`, `stop` for what a resume finds before anything runs, `found` for
  what lies there as the run comes to work in the repo, `gate` for what came into it while a phase's gate ran,
  `docs`, `wrap-up`, `test-fixer` or `fixes`; the `repo`; `entry`, the id of the close-out entry that told the
  operator of it, or the stop that did, null until one has, and `tests` for what the project's tests left
  there again; at a gate `new`, the files and folders that were not there before; `cut` where all of it stood
  there as a round was cut short; and either the `branch` with its `commits`, `{sha, subject}`, or the
  `patch`, `empty` where nothing tracked was changed, the folder of `untracked` copies, null with none, how
  many `files` it holds, and `staged`, a second patch, where a version that was staged had been edited over.

## The plan and the repos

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
  phase merges. Commits that no session reported are told by it. A repo that stands on no base
  ([runner-state.md](runner-state.md) § What came in over a stop) is not in it.
- `base_left`: per repo of the run's that no other session shares, the commit its base stood at as the run
  last had it in hand: as it came to work there, as a phase's or the wrap-up's commits landed, as the
  driver rebased it onto origin, once a resume had looked, and as the run ended. After a kill a rewrite of
  the base is told by it, and in the fixes pass the slice's commits from what was pushed out of that
  checkout since the run. Without it all of that counts as the slice's there.
- `spec_unpushed`: there while the spec repo's branch holds commits that the driver could not push, or was
  not permitted to: `tip`, `ahead`, null with no upstream, `environment`, `since` and `error`. `status`
  prints it.
- `push_ask`: there where a launch had no grant for a push that deploys (`--ask-push`), the run's or its
  fixes pass's: the repos the operator agreed to, by the names the launches gave. The driver pushes no
  other before it asked ([run-delivery.md](run-delivery.md) § Delivery, § The fixes pass).
- `holds_reported`, `rulings_reported`, `scratch_clones_reported`: the repos under `## Push holds`, the
  `## Driver rulings` and the `github:` clones that the driver has entered in the close-out report, each
  once a run. What a hold's action says of the project's checks is brought up to date after that too.

## The steps for Pilot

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

## The full test run, and the reds

- `sweep_runs`: the full test runs begun, which numbers them.
- `sweep_halted`: one that Pilot's halt stopped between two commands: its number, `run`; `heads`, per repo
  the commit it stood at; `started_at`; `spent_s`, the time it ran; and `rows`, one for each command that
  it ran, in the form below. The next full test run takes it off, and goes on with it where no repo moved.
- `gate_sweep`: the one on record. It is null until the first, and again once a `blocked` test-fixer or a
  container's kill stopped the run on it, so that the resume makes it again. When else it is made again is
  [run-tail.md](run-tail.md) § Full test run.
  - `run`, its number; `ran_at`; `outcome`, `red` on any red row, else `green` on any green one, else
    `nothing_ran`, or `left_out` with no row since every app was left out, or stays as it was; `green`;
    and `results`, a row a command.
  - `left_out`, only where an app was: a row each, its `repo`, the `app`, its `components`, and as `held`,
    where another repo holds the files of one, that repo's tree. The app's own is the one `trees` has. It
    has no row in `results`.
  - `kept`, only where a merge left an app as an earlier run had it, so that this one did not run it: a row
    each, its `repo`, the `app`, its `components`, the `run` that ran it last, as `commits` the commit of
    the repo then and of each other one that holds the files of a component, the repo's `tree` then, and as
    `results` the rows of that run. None of them is in the record's own `results`, or on the commit that its
    `commits` has.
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
- `sweep_dropped`: of a run taken off the record in a repo with several apps, what the next one has to know
  of it: its `run`, `commits`, `trees`, `left_out`, `kept`, `origin_since` and `red_since`. The next one takes
  it off.
- `gate_greens`: each `kc project` command that a gate of the driver's had green or with nothing to run, but
  for a `test` over a selection: `repo`, `component`, null for the whole repo's, `verb`, `outcome`, `tree`,
  `run`, `log`, and `sweep`, the number of the last full test run by then. For a component whose files
  another repo holds, the tree is that repo's, beside the hash of the `manifest` its command is from. What a
  later gate takes of them is [run-phase.md](run-phase.md) § The per-phase round.
- `selection_reds`: every red `test` row of a full test run in a repo whose phase gates select, but for a
  container's death: the `sweep`'s number, `repo`, `cmd`, the `tests` it listed, null with no list, the
  `gates` that had run that suite over a selection, as `P1 gate r2`, the outcome of its `rerun`, and as
  `fixer` what the test-fixer's round came to. Nothing in it is replaced.
- `red_phases`: per red phase the driver appended, by id: its `target`; as `sweep` the run whose red it is
  for, a full test run's number or the name of one of Delivery's, as `Delivery r2's gate`; its `rows`; and
  whether its section is `appended` to the plan. Until it is, that run's later reds of the Target join it,
  and it takes a fresh id where a phase another hand added has its own. A row is what the section is written
  from: `repo`, `component`, `verb`, the `evidence` lines, the driver's measurement as `measured`, the
  test-fixer's hand-back as `fixer`, null where none ran, and `after`, the red phases the row had before. As
  `on` it has what a later red is held against: the `tests` its runs listed and, of a build alone, its
  failed `stages`, empty where it listed a test. A row without `on`, an older plugin's, is held against a
  later red by its suite.
- `noted_reds`: a record per suite whose red the run went on over, and one more per suite, or per repo with
  a null `component`, whose build's red was noted for its card alone: `repo`, `component`; the last `sweep`
  it was red in, a number or a name; `placed`, `before_slice` or `unplaced`; `head`, where the repo that
  holds the suite's files stood in that run, on which alone the red is accepted; the `logs` of that red and
  its rerun, which a later gate holds a red of the suite against; and the close-out `entry` that asks for
  its card, null where none could be written.
- `red_question`: the question a stop put on reds that no red phase and no test-fixer settled: the `sweep`,
  a number or a name, the `commits` it ran on, and the `rows`, each `[repo, component, verb]`; and `build`,
  true where it is on a build's red, whose answer holds for that `sweep` alone. The answer
  holds while those commits stand. It is on disk with the stop's own record, and gone once it is answered,
  in the same write as a red phase it funds.
- `test_fixer_rounds`: the test-fixer's rounds on a full test run's reds and on Delivery's, which numbers
  their verdict files. A phase gate's go by its gate-fix round.
- `base_dispatches`: the run's own rounds on the base branches, in dispatch order, by which alone the diff
  files of the review and of the docs credit a role ([run-tail.md](run-tail.md) § Doc phase): the `role`,
  `test-agent`, `test-fixer`, or `wrap-up` for one that landed commits, the `round`, and the `commits` its
  verdict reported, or the wrap-up's branches carried, `{repo, sha}`. The record is there before the
  session, and `commits` once the verdict is read, for an acceptance round again once its push check is
  over. A round that handed back no verdict has none, and a reattached one keeps its record. A test-fixer's
  is one suite's round, and has also
  - from before the session the `sweep`, a number or a name, `delivery` for one of Delivery's, `r<N> gate`
    or `r<N> build`, which gives the suite a round of its own there, the `repo` and `component`, null for a
    build that no component's tests showed red, the `tests` that run listed, `head_before`, and for a
    build's red what it is `on`, as `red_phases` has it, by which another red of that round's builds has a
    round of its own;
  - for one that answered `blocked`, `settled`, what the driver made of it before the gate ran once more,
    with the `tree` it left;
  - once it is over what a measurement's `fixer` has, `placed`, where it put the red, `before_slice`,
    `in_slice` or `unplaced`, and `target`, the Target it says the fix belongs in, both null where the
    verdict names none. `commits` is empty for any `as` but `clean`.

  One with no `as` is a round a stop left open, and one whose `as` is `blocked` does not count as its
  suite's.

## Refactoring, and the slice review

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

## The wrap-up, the docs, and what the report owes

- **`own`**, in three records below, is what stood in a repo as a session ended: the `commits` on its
  branch and the `tree` with what was uncommitted, null for a clean one. It is read as the session ends, at
  a stop too, and is null where git could not say.
- **A gate's record**, in `wrap_up` and `delivery.gates`: `gate_runs`, and where that gate selects
  ([run-tail.md](run-tail.md) § The gates after the full test run) `gate_selection`, per `test` command of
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
    `noted`, for one the full test run noted, `left_out`, for one in an app that run left out, and `moved`,
    the repos that stood elsewhere than that run had them, or, in an app that a merge left as it was, than
    the last run of it did.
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
- What the hold goes by ([run-delivery.md](run-delivery.md) § Delivery):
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

## Delivery, and Acceptance

- `delivery`: Delivery's record, the run's rounds and after them the fixes pass's
  ([run-delivery.md](run-delivery.md) § Delivery).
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
      listed and the failed `stages` it named, `why` the tests say nothing here, null where they do; and with
      no component `ran`, a row per component that ran some of them here with none red: `component`,
      `tests`, how many it counted, `log` and `duration_s`;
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
- `origin_tried`: per repo the last time the driver set out to take a moved origin into its base, at a
  phase's start as before a full test run or a push: `origin`, the commit it stood at, and `why` it was
  left, null where it is in. The doc-writer's dispatch gives it as the reason that the base lacks commits. A
  run that an older plugin began has none until its next try, and `test_origin`'s last row of the repo is
  read instead.
- `owed_to_push`: the criteria the last acceptance round left `owed` to a push still to come, each with its
  rationale. The round after that push is held to a verdict on them.

## The fixes pass

- `fixes`: the pass's record ([run-delivery.md](run-delivery.md) § The fixes pass).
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
  `cut` sha; the `head` and `own` the session left; and what `tools/fixes_commits.py` reads off git before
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

## A phase

`phases` has per phase:

- `status`, `pending`, `in_progress` or `merged`; `stage`, `executor`, `gate`, `merging` or null; `branch`;
  `target`; and `worktree`, a shared target's, until the merge removes it.
- `executor_rounds`, `gate_fix_rounds` and `gate_runs`, and `gate_fix_open`, a banked gate-fix round whose
  measurement, fixer or close-out entry has not finished, so that a resume takes it up without banking
  another.
- `gate_green_commit` and `gate_green_log`, the gate's evidence; and `gate_tree`, the tree the last gate
  began on, where it was the same at its end, which the re-gate takes the greens of.
- `gate_cmd`: the Target's own test command, or on a spec-repo phase the repo's own, the spec check's where
  it has no manifest.
- `gate_projects`: what the last gate ran or waived, an entry per kc project, the Target first, then every
  other component the diff touches, and every other one of the root app where root declares no tests:
  `project`, `cmd`, `outcome` (`green`, `red`, `nothing_ran`, `waived`), `test_counts` as a full test run's
  row has them, the `artifacts` of a red test, and beside it its `lint`, `cmd` and `outcome`, which can also
  be `covered`, root's bare lint having run it, or `accepted`. One the diff does not touch has a `lint` only
  where root's went bare, or where root declares none in a repo of several apps. A component of the root
  app's that such a gate lints and does not test is in the `lints` of root's entry, by its `cmd` and
  `outcome`. On a spec-repo phase `spec_check` comes first, and an owed `migration_check` last, neither with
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

## A measurement

What the driver ran again to say whose a red is ([run-phase.md](run-phase.md) § The per-phase round). **A
phase gate's** has

- its gate-fix `round`, the `tree` that the red gate began on, by which a resume tells whether its own gate
  ran on the same one, null where git cannot say and absent before 0.11.8, and no green gate takes such a
  red up; the `red` commands, `base_sha`, whether the red is `older` than the phase, its re-gate green, and
  the `text` the test-fixer and the writer read;
- `reruns`, per command measured on its failing tests alone where its red is `placed`, `older`, `phase` or
  `suite_only`, and `tests`, each `test`, `red` or `green` on the `tree` and on the `base`, and its own
  `placed`; and `lists`, the file of failing tests of each command whose run of it on the tree measured;
- `full_runs`, why each other red command was measured by full runs; `regate` and `base`, the outcome on the
  tree and on the merge base of each command that ran whole again there; and `passed`, whether the `regate`
  was the whole gate, green;
- the `logs` of the `gate`, the `regate`, the `base`, the failing tests alone, `rerun_tree` and
  `rerun_base`, the gate of a resume that passed on that `tree`, `resumed`, and the gate's run after a
  `blocked` test-fixer, `passes`; and `copied`, the `test-results/`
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

## `history`

Append-only, a row per agent run and per gate run of the driver's: `ts`, when it ended; `started_at`;
`phase`, null after the phases; `role`; `round`; `outcome`; `summary`; `session`; `transcript`;
`duration_s`; `plugin_version`, of the process that wrote it, which a resume may make a later one than the
run's; and `model` and `effort`, null where no agent ran. A reattached round's row takes them from its
`in_flight`.

- **The driver's own roles**: `gate`, a phase's; `sweep`, a full test run; `doc-gate`, the wrap-up's gate in
  the primary repo; `wrap-up-gate`, that in another repo, and in any repo the run of a red command without
  the wrap-up's commits, `without` that command; `delivery-gate`, Delivery's and the fixes pass's, one a
  repo.
- **Their rows**: the outcome is `green`, `red`, `nothing_ran`, or `left_out` where every app was, or stays as
  a merge left it. The apps left out are its `left_out`, a full test run's by repo. `kept` is what of an app
  that a merge left as it was did not run: a full test run's, by repo and app, the `run` and the `commit` its
  results are of; and a gate's, each command mapped to the run whose result it has. `repo` is there where it is not the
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

## An older run's record

- **A run without `by_app`** has every component in its full test run, whenever that is made, and no
  `left_out` in it. One on record stands with its greens.
- **Before `kept`** a full test run made again in a repo ran every app that the one before it had, so a
  record without it has none that stays as it was.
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

## The files beside it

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
  `checks` they are to be read by before anybody's push takes them out ([run-delivery.md](run-delivery.md) §
  Delivery). It stands until the run is over, and then while something of it waits. A run that a plugin up to
  0.10.187 began gets its rows as it is taken up. What one left that is not taken up has none, and goes out
  with the next push there, as it did.
