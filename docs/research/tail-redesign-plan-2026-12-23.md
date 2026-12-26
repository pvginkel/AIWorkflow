# The run after its coding, redesigned — the specification and the plan (AIWF-346)

**Status:** released on 2026-12-25 as `dev` 0.11.0, on the operator's word at the deploy gate, and
closed on 2026-12-26, with the first two real slices read (§8, item G). Written 2026-12-23 from the
operator's rulings of that day, and worked as a Pilot project on the branch `tail-redesign` of this
repo and of PilotApp, which `main` has whole and which is gone. §1 to §7 are the specification, §8 the
items in their order, §9 the rulings, §10 a map of the driver's code as it stood when this was written.

**Where it comes from.** The design was put to the operator in PilotAppSpecs
`handovers/post-coding-structure_2026-12-22.md`, and the measurements behind it are in that repo's
`research/post-coding-tail/findings.md`: PilotApp's 78 completed slices, read at plugin 0.10.167.
This page is what is built. Where the two differ, this page holds, and §9 says what changed and
why.

**The epic** is EPIC-19. The plugin's half is AIWF-346, PilotApp's half P-665, with P-662 beside
it.

## 0. Working an item

A work item of the project builds one item of §8, and its session works to these rules.

- **Read first:** this repo's `CLAUDE.md` and `docs/AUTHORING.md`; this page's §1, §9 and the
  sections the item names; the item's own text in §8. An item in PilotApp reads that repo's
  `CLAUDE.md` in their place.
- **Work on the branch `tail-redesign`**, in this repo and in PilotApp alike. `git fetch`, check
  it out, and never commit to `main`. Push the branch after the item's commit:
  `git push origin tail-redesign`. Nothing else is pushed, and nothing is force-pushed.
- **Take `main` in first.** Other work goes on landing on `main` while this project runs (§9,
  C11). An item starts with `git merge origin/main` into the branch, a merge and never a rebase,
  and carries what `main` brought into the code this project has rewritten: a change on `main` to
  a function this branch moved or replaced is made again where the function now is. That merge is
  a commit of its own, before the item's.
- **Build the item only.** A change another item owns is left to it, also where it is in reach.
- **A decision this page does not rule is built as the item's session judges best**, and written
  into the item's report as a call, in one line with its ground. It is not a reason to stop. A
  call that would overrule a line of §9 is a stop: say so in the report and end.
- **Code and its contract change together.** The item updates the contract docs and the agents'
  definitions for what it changes (`plugins/dev/docs/`, `plugins/dev/agents/`), in the same
  commit. A doc that describes a loop the code no longer runs is a defect. Item W8 reads the
  prose whole at the end; it is no place to park an item's own doc work.
- **New code goes into a module of its own** where it is new: `delivery.py`, `red_run.py`, and
  the like, beside `run_loop.py`, stdlib only, each with its `test_*.py`. A step in a module is
  reached through a one-line method on `RunLoop`, which a test's fake can override. Code that
  changes in place stays in place: the driver is not split in this project (§9, C1).
- **Green before the commit:** `kc project test` and `kc project lint`, run from this repo's
  root. The suites run on four workers there; a session adds no `pytest -n` of its own beside them. A
  `python` tool container of 1 GiB, the catalog's, does not hold them from a fresh clone, where all four
  compile the test files at once. This repo's own has 4 GiB. In
  PilotApp: the checks that repo's `CLAUDE.md` names for what the item touched.
- **Versions.** No item bumps `plugin.json` or writes a changelog entry. Each item appends what it
  changed to the list under § 8, *For the changelog*, and item G writes the release's one entry
  and takes its version from `origin/main`. The labeller's version is the exception: an item
  that changes what the labeller labels bumps `labeller_version.py` as `CLAUDE.md` says, since
  its own test fails the suite otherwise.
- **One commit an item**, by path (`git commit -- <paths>`), its subject `dev: <what changed>
  (tail redesign, <item id>)`, and the item's box in §8 ticked in the same commit.
- **The report** is the session's last message, under 300 words: the commit, the files, what was
  left out and why, every call this page does not rule, and anything in the code that contradicts
  this page.
- **A review item** (§8) changes no code, so it runs beside whatever item does, in an environment of
  its own, on the commit it reviews. It reads the build item's commit against this page and
  writes its findings under the item in §8, each tagged blocking or advisory, a blocking one with
  the line of this page or the test that shows it, whether it is rare, and whether it can put a secret
  or something held back out, or lose or publish somebody's work: by that it is fixed here or carded
  (§8). It commits that and reports the count.
- **The last review** reads all that no review has read yet, once W8 has landed. What it finds goes by the
  same rule into one fix item, and that item is not reviewed again (the operator, 2026-12-24, `Agree` in
  https://pilot.ginbov.nl/projects/tail-redesign/items/83/blocks/D1).

## 1. The design in short

After the last coding phase the run first finishes everything that writes, on a suite that was
green before the review read it. Then the driver alone delivers: one push, the build and the
rollout followed with no agent waiting. A short session then rules the acceptance criteria on the
deployed stage.

The steps, in order:

1. **Refactoring.** The split step, renamed. Unchanged.
2. **Full test run.** The gate sweep, renamed. Once, on the slice's code with origin taken in.
3. **Slice review**, with its fix phases and the review of those.
4. **Wrap-up.** The close-out report's entries, as today, and the consult's tidying.
5. **Doc phase**, written from the code as the wrap-up left it.
6. **Delivery.** The driver's own: a selection of the tests over what was written since the full
   run, one push, the build and the rollout followed.
7. **Acceptance.** The test phase without its push and its wait.
8. **Close-out**, and the fixes pass, which delivers through step 6.

What goes: the completion consult, the doc gate as a step of its own, the doc landing's push, and
the test agent's rebase, push and wait wherever the project names its builds.

The principle every rule below follows: **what a command and its exit code decide is the
driver's, and a session is dispatched only for a judgment.**

## 2. The steps

### 2.1 Refactoring

`_split_step` is unchanged but for its name in the docs and the log. It runs before the full test
run, so its phases are swept and reviewed with the rest.

### 2.2 Full test run

The loop-tail gate sweep, with these changes.

- **Origin first.** In a project with `[devlock] take_origin`, the driver takes a moved origin
  before the run, as 0.10.167 built it. A `[delivery]` table needs that switch on (§4). In a project
  with no test phase the driver takes origin without it, since nobody else would (§2.6, step 4).
- **Once green, it stands for the run.** Today any movement of a swept HEAD sweeps again. After
  this change a green full run is recorded with the commit of each swept repo, and what is
  written after it is covered by the gates of §2.3 to §2.6, never by another full run. It runs
  again only for origin's commits that came in since, whoever merged them (§2.6, step 4), and for a
  red the wrap-up's gate finds in the base once a repo has moved since that run (§2.4), in that red's
  repo and those that moved.
- **Until green, it runs again after each fix of a red**, as today.
- **The review waits for green** (§9, R4). A red goes the way of §2.2.1 first. A run in which
  nothing ran is unverified, and the review is told so, as today.
- **A component whose files another repo holds goes by that repo's commits** (AIWF-337): its greens, the
  run made for origin's commits there, and its red's phase. Such a component is no Target.

#### 2.2.1 A red full run, without the consult

The completion consult is retired (§9, R8). Each kind of red row has a rule of the driver's.

| The red row | What the driver does |
|---|---|
| A `test` row its rerun reproduced | The test-fixer, in every repo that is not shared. Today that holds only where the phase gates select |
| A `test` row that passed on the rerun | The test-fixer's flake round, directly. Today the consult's `flake` answer starts it |
| A `lint` or a `build` row | A **red phase** on that row's component |
| A red in a shared repo | A red phase: a fixer's commit cannot be taken back there |
| A red of a component whose files another repo holds | A red phase on that repo: the row's repo has none of its files. An older red has one too, and one that passed its rerun, since no run on an earlier commit can place it |
| A timeout, a container's death, a service out of memory | The bail it is today |

- **The fixer's verdict names where the fault is.** It gains a `target`, the Target the fix
  belongs in, and its `placed` is as the flake round's is today (`in_slice`, `before_slice`,
  `unplaced`). Where it names none, the red row's component is the Target.
- **`clean`, its fix committed:** the full run runs again. No phase, no generation.
- **A red it hands back as the slice's own** (`issues`, or a `clean` that does not hold, placed
  `in_slice`): its commits are taken back and the driver appends a red phase.
- **A red older than the slice, or unplaced:** the defect entry with its `card:` proposal and the
  row accepted on that commit, as the flake round does today. Where the run is made again and nothing
  the driver runs can place that suite's red, the fixer has one more round on it. Noted by what was
  found earlier it could hide a new red beside it, and a phase for it could never pass its own gate.
- **`blocked`:** the bail it is today, with the one exception the operator ruled on AIWF-335: a
  fixer that answers `blocked` on a red its re-gate passed, because the cause lies outside what
  the slice may change, is an event in the report and the run goes on. It holds wherever the driver
  sends a red to a fixer, by whether the suite passed on the same tree:

  | Where | What is the pass | What goes on |
  |---|---|---|
  | a phase's gate | the measurement's second run of the gate. Where the failing tests ran alone and none was red again, the gate runs once more for it | the phase, on that green |
  | the full test run | the row's rerun | the red, by its placement: noted, or a red phase |
  | Delivery's gate | the measurement's second run, or one more run of the gate where nothing has run it again, a suite that ran whole among them | the gate, on that green. A suite that had its red phase is the operator's question still |
  | the fixes pass's gate | its second run of every red, before any fixer, so none that passed there reaches one. The fixer's own measurement is a third look | nothing: a `blocked` there stops the pass |
  | a red build, a run's or the pass's | none: the build deployed nothing | nothing. Where its tests pass here the question has the fixer's words (`delivery_red`), and else the run bails |

  A red that came back in any second look stops the run as before. **One that the fixer places in the
  slice** has nothing outside the slice for its cause: Delivery's gate asks the operator about it, and
  says that the second run passed, and in the full test run it is a red phase's. **A red of another suite in
  the second look** is one of the gate's own, measured and handed to the fixer as any.

**A red phase** is a phase the driver appends by its own rule, as it appends a split phase:
its own record in `state.json` first (`red_phases`), then the section at the end of the plan,
committed in the spec repo. It spends no generation.

- Its title is `### P<n> — Resolve the full test run's red in <Target>`. Its body names the red
  row, the runs' logs and lists, the driver's measurement, and the fixer's summary and verdict
  where a fixer ran.
- Its writer works under a contract of its own, close to the review-fix one: the red seen
  failing first, then the fix, the failing test kept as its regression test.
- It is gated and merged as any phase, the full run runs again, and the slice review reads the
  phase with the rest.
- **One red phase per red row per run.** A row red again after its red phase is the operator's
  question: the run bails with exit 4 and a document that names the row, the phase and the
  measurement (`red_question`).

A red build in Delivery (§2.6) goes by the same table, with a round count of its own.

### 2.3 Slice review

Unchanged, but for five things.

- **It starts on a green full run**, never on a `complete` over a red.
- **Round 2 and later start on the fix phases' own gates.** `_slice_review` no longer sweeps
  before every round. The operator's words: "a limit test after test fixes" (§9, R5).
- **It takes two of the consult's checks**, in `code-reviewer.md`, since it already reads the
  plan and every done-record: a done-record that admits a leftover, and a phase that depends on
  something no phase produced. Each is a finding like any other.
- **It is handed every commit a phase made**, whatever the phase's Target (AIWF-342): those its writer's
  verdict reports beside those its `Review:` file names. In a repo of the run's that no other session
  shares the driver looks itself, as each phase merges, at what came into the base and is on no record
  (§2.6, *Whose a commit is*), and hands that on as one no verdict names. One the driver cannot diff, or
  whose every change is never to be printed, has a row that says so. The doc phase's files hold the same.
- **A `critical` can be taken out of the history.** What a commit must not carry, a secret or what
  the rule for a public repository forbids, no fix phase settles. The stop offers `Take it out`: the
  run-slice session takes it out of the commit that has it, none of them on origin, and the plan's
  `- rewrite R<n> <finding ids>` ruling has the resume fund no fix phase for it. What the driver has on
  record of the slice's commits follows them, so the docs are not written from the old ones. **The answer
  is the resume's first work**, before a phase that the operator added with it runs, so that phase is
  reviewed as any. The ruling is held against what the commits say, in the finding's repo, and not against
  their shas: a rebase alone took nothing out. A `proceed` beside it has the slice go on with the rest.

A review cycle for work that lands later, an acceptance finding's phase or a red phase after a
red build, starts from round 1 on that work's own gates.

### 2.4 Wrap-up

It runs after the review and before the doc phase.

- **Its branch** `phase/<NNN>-wrap-up` is cut from the base branch in every code repo, the
  primary included. Today the primary's is cut from the doc branch.
- **Its gate** runs on that branch before the merge, as `_wrap_up_primary_gate` does today:
  lint, build, and the tests as the tail's gates run them (§2.6, step 2). Green, the branch is
  fast-forwarded into the base, locally. Nothing is pushed.
- **A soft failure is what it is today**: its commits are left out, the store is put back, the
  entries get the run loop's note, and the run goes on. Three changes:
  - A criterion the wrap-up reworded in `verification.json` is put back too. In that file and in
    the store what is taken back is what the wrap-up wrote: what anyone else wrote there since
    stays. One exception: where the driver died with the session, it cannot tell whose a wording is, so
    every criterion worded otherwise goes back, and an event of the report has both wordings.
  - What has an entry owed before the slice goes out stays in the store, since that is about the slice's
    commits and not the wrap-up's. So does the entry itself, live, where the wrap-up had struck or cleared
    it: the fix behind that did not land.
  - The run "without them", which decides whether a red is the wrap-up's, is a live run of the same
    suite on the same base, never a green standing from an earlier run (the operator's ruling on
    AIWF-335).
  - Where the project lists its failing tests, a test that is red in only one of the two runs with
    the wrap-up's commits is not the wrap-up's. With no test red in both, the red is reported as a
    flake and the commits stay, whatever the run without them came to (Pilot's decision on the
    review of W3).
- **A red the base has too leaves nothing out.** One the full test run noted has its entry. With every
  repo where that run was made, it is a flake, and gets one. Once a repo has moved, a phase that merged
  since may have made it: the full test run is made again, before the docs, and its red goes by §2.2.1.
- **It is dispatched whenever the report holds a live entry**, since reconciling is now its job.

Its four jobs from the consult, in `wrap-up.md`:

1. **Reconciling the report.** It strikes what a later phase resolved or absorbed, and
   duplicates, an entry bound for the operator among them. `close-out.md` § "Reconcile is the
   completion consult's" becomes the wrap-up's.
2. **Mechanical residue**: comment and formatting fixes with no change of behaviour, in files
   the slice's diff touched. The generation bar's rider names the wrap-up where it named the
   consult. By the operator's ruling on AIWF-322 it also names, as residue, a wording fix in
   docs, in a description string a user reads and in an example value, in files the slice's diff
   touched and that no test reads.
3. **Entries owed before the push** (`owed_before_push`). For each, it fixes what the push would
   carry, or writes a note saying why the push does not carry it. The list is narrowed by the
   operator's ruling on AIWF-329, built here for the wrap-up where the card says the consult:
   - it takes an entry marked `--due push` or whose area is sensitive, not every `severe` one;
   - an entry noted as not owed stays out of a later list, unless it was amended or a commit
     touched the files it names. The operator's own answer to the hold is no such note: an
     amendment alone ends it. An amendment leaves no trace in the store until AIWF-323, a card
     of the Fieldnotes round, has landed on `main`; W3 builds this clause on that record, and
     where `main` does not hold it yet, leaves the clause to W6b and says so in its report;
   - every bucket lets the wrap-up strike an entry a commit already resolved, naming the commit.
4. **Entries owed before the test** (`owed_before_test`). A criterion worded otherwise than the
   plan and its rulings require is reworded to them, no further, and the entry struck. A
   precondition the operator was to set up is read, changing nothing, and noted as met where it
   holds.

**The driver's hold.** After the stage, a live entry of jobs 3 or 4 that carries neither a fix
nor the wrap-up's note holds Delivery. The run bails with exit 4 and a document that names the
entries (`owed_hold`): an entry owed before the push as a question, a precondition not met as the
operator's action. An action whose check holds is struck by the driver and asks nothing. The
recommendation is to fix the entry first, or to reword the criterion, but for the two entries the
wrap-up is told to leave: the stop, where an unpushed commit already holds what the push must not
carry, and going on, where the criterion is worded right and the slice falls short of it. The rule
that a wrap-up never stops a run stays. The hold is the driver's, on
the entry, and it holds over a wrap-up that was left out too.

It asks about what the push to come would carry, in every repo the run can push: one that has a base on its
record, one that a phase landed in or still targets, and the spec repo. A label names a repo by the last part of
its path, in any case. What the hold let through goes out with each repo it names, by its label or by a file, one
repo at a time, and is asked about again before the first push of one it has not gone out with. One that names
neither is out once all that had something to go out is, but for a repo the plan holds. It is not asked about
again after that, unless what was written on it since is about the next push: an amendment, a label that has it
owed, a mark that an unpushed commit holds it, a strike taken off. An entry of Acceptance's is written on what is deployed (§9, R2). So it holds back
nothing but the push of a repo it is about that is not out yet, one that the plan held among them. A test-fixer's commit to a file an entry names
ends no clearing, on a base or in a phase's gate: the driver notes the commit on the entry.

### 2.5 Doc phase

One doc-writer session, as today, with these changes.

- **Its place:** after the wrap-up. Its diff files gain a section for the wrap-up's commits,
  since `_base_dispatch_log` knows only the consult, the test agent and the test-fixer today, and
  for a red phase's.
- **No gate of its own and no landing.** The doc branch is fast-forwarded into the base,
  locally. Delivery's gate covers it and Delivery's push carries it. The check that bails where
  the local base is ahead of origin goes: the base is ahead by the whole slice now.
- **Sibling repos:** a doc edit there is committed on the checked-out base, as today, and
  Delivery pushes it. A sibling the writer leaves dirty or off its base stops the run before the
  docs land.
- **It runs again** for every phase that merges after its first run: an acceptance finding's
  phase, a red phase after a red build. The second run is handed those phases' diff, the slice's
  own commits since the run before it, and that run's commits as context.

What is given up: the docs, the decisions and the feature ledger are written before the slice is
proven on the deployed stage (§9, R1). The spec repo's push after each session stays as it is, so
those pages reach origin before Delivery.

### 2.6 Delivery

The driver's own step, with no session, in a module of its own. One round:

1. **The hold** of §2.4, read again after any round of a test-fixer's. With it, whose commits a push would take
   out and whether the operator was asked about the repo, both below: it comes before a session delivers too.
2. **The gate.** Lint, build and test in every repo of the run that carries a kc manifest, on the
   base as it will be pushed, and of another repo the components whose files one of the round's
   holds. The test runs as today's doc gate runs it: a selection over what changed since the suite's
   last full green where the repo turns that on (`[doc_gate] selection`, 0.10.168), else the
   components changed since their last green, whole. A green an earlier gate recorded on the same
   tree is taken.
   - A red the full run noted, on no test that was green then, has its entry and holds nothing up.
   - A red `test` that ran over a selection is measured, as `_measure_doc_red` does, against the tree
     the selection was taken from: the suite's last full green, which is the full run's or a later
     gate's. **Not measured** are a `lint`, a `build` and a suite that ran whole. They count as not
     older.
   - **Older than the slice's last writes**, which takes a second run of the gate that is green too:
     the defect entry and the row accepted on that commit, as an unsettled flake is today. **But a suite
     that had its red phase** (§2.2.1) is the operator's, older or not, once the test-fixer had its round:
     that phase was to make it pass. It gets the entry too, the question says that it passed on the second
     run, and it recommends going on.
   - **Not older:** the test-fixer, one round per suite per Delivery round. Unsettled, the run
     bails with the question (`red_question`). A `lint`, a `build` and a suite in a shared repo have
     no fixer: a red phase, by §2.2.1's table.
3. **The project's checks before a push** (§4, `before`). Each runs in its repo with the range to
   be pushed, and nothing goes out but a range that every one of them passed in this round: where either end of it
   moved since, origin's or the base's, they run again first. A check that
   exits non-zero holds the push: the run bails with exit 4 and a
   document that carries the check's output (`delivery_hold`). The driver cannot take a commit
   out of merged history, so this is always a stop. A hit that is none is cleared by the operator's
   `Accept it` at that stop, which the check reads in the document as it runs again, and by nothing a
   slice commits. Nor does a slice take a check off its own pushes, or off its fixes pass's: those of the
   table before the slice run beside those of the table as it is. That is the table on the last commit
   shared with origin that has nothing of the slice's in it. The driver first asks as the run starts,
   before anybody's push can take the slice's edit out, and it follows what comes in of
   origin, by whoever's hand, up to the first of the slice's own, or of any that a push out of this checkout
   carried since the run began. **What waits unpushed in a repo carries the
   checks it is to be read by**: each run has a row in the git folder of every repo it works in, with its commits
   there and those checks, from before it lands anything until it is over, and then while something of it waits.
   Whoever pushes that repo runs them. So one slice's push takes no other's commits out unread. **A check retired on purpose together with its script** cannot
   run, so the stop on a check that the table names no more offers `Retire it` where `Accept it` stood: a
   person's answer, which the driver reads, and the slice goes out of that repo without it. An event in the close-out
   says which checks the table lost or has otherwise, and which one was retired. Each check's output is kept in
   `<slice>/delivery/r<N>/` and handed to Acceptance. A hit that an answer let out is an event in the
   close-out report that comes to the operator, the one way they see an answer that is not theirs.
4. **Origin.** The driver fetches. Where origin moved since the full test run, it takes it in as
   `_take_test_origin` does, runs `kc project setup` where a repo took one, and runs the full
   test run again in the repos it came into. Every other repo's rows, commit and greens stand: a green
   on an unchanged tree stands whatever its siblings hold. A red there goes by §2.2.1. In a project
   with no test phase the driver takes origin whatever `take_origin` says, since nobody else would.
   **Origin's commits that came in by another way** since the full test run, in a phase's merge or by a
   hand that brought the base onto its origin, have that run made again in their repo all the same, but in
   a shared repo, whose commits come and go with every session.
5. **The dev lease**, where the project names one. Once it is held the driver fetches once more,
   and an origin that moved in between is taken and swept under the lease.
6. **Push and follow, a repo at a time**, in the plan's order (§4). **Steps 2 to 5 are gone over again
   before each repo's push**, since the build before it can commit there: a green PilotApp build pins
   its images in PilotDeploy, and a push of PilotDeploy after it is rejected until that commit is
   taken in. What did not change costs nothing, and only PilotDeploy's suites run again. A push that
   is refused all the same is made again the same way, three in a row before the run bails `blocked`.
   For each repo whose base is
   ahead of its origin and that the plan does not hold:
   - the push, through the project's wrapper where it names one, else `git push origin <base>`;
   - the project's follow command for that repo, where it names one, waited on to its end.

   What is followed is every push that took the slice's commits to origin, whoever made it: the operator
   over a stop, another session out of a shared repo, or the test phase's session behind a delivery of the
   driver's. What that session pushes in a round of its own is its own to wait for (§2.6.2). Those the
   driver did not make it reads off git's own log of origin's branch, and one
   out of another clone off the slice's commits that origin holds. A held repo's are among them, and the run
   does not end before each has come to its end, but behind a round that the session delivered. In a shared
   repo nothing is followed but the slice's own, and nothing is pushed where none of them waits; a push there
   takes along what other sessions have on that base.

   **How a push ended says that of its own commit alone.** Exit 0 is also "there was nothing to build", so a
   good end behind a push that nobody had followed, or whose rollout had failed, is no word on that one: it is
   looked at by itself behind the later one.

   The pushed commit, the wrapper's exit and output, and the follow's exit and output go on
   record in `state.json` (`delivery`), a row per push.
7. **The outcome**, by the follow command's exit (§4):
   - **delivered:** the next repo, and after the last one, Acceptance;
   - **the build is red:** §2.6.1;
   - **the rollout failed:** the driver enters it in the report as an action of the operator's, Acceptance
     is dispatched with that as its first fact, in a project with no test phase too, and the repos still to
     be pushed go out in a round after it. Over a stop before that session, a commit made since or a push
     made by hand is an answer to it, in the failed repo too, but no commit of the docs': that repo alone
     goes out, and the rollout is looked at again. Come through, the others follow in the same round, and else
     the session is next. In each later round the driver looks at a rollout that failed again, once the rest is
     out (§2.8 says how a run ends over one). **Nothing but that look, at the commit whose rollout failed, says
     that it came through**: no later push of its repo does;
   - **the command could not tell:** once more, then the bail `blocked`.

A held repo is reported and not pushed, as today. With `push.enabled = false` a round is steps 1
to 3 and nothing more.

**Whose a commit is** is asked all along a run, and answered in one place (`slice_commits.py`). A commit is
known by its author, the second it was made in and its subject, which a rebase and an amend keep, and never
by its sha or by what it changes. The slice's are those the run has on record: what its phases landed, what
they committed outside their Targets and what its other sessions reported. What came into a base beside those,
and origin did not bring, was left out of a verdict or made by hand. A repo that a phase committed in and none
targets is one of the run's from then on: tested, gated, checked, pushed and followed as any, and the commit
before the slice is below that commit. Not where its base holds a commit from before the phase that origin
lacks, which that push would take along, or where nothing can push it: then the phase's commit there is an action
of the operator's.

**Which repos are the slice's has two answers, each in one place** (`close_out.py`). *What it can push* is every
repo of `bases`, with those a phase landed in or still targets and the spec repo: the hold goes by it, and the
wrap-up's list of what is owed before the push. *Where it worked* is where it landed or targets and where a phase
committed outside its Target: the routes of an entry go by it.

**A base that somebody rewrote takes nothing of the slice's off the record** (`history_rewrite.py`). What the base has
over the slice's start that origin did not bring and no record has goes on the record that lost its own, a phase's as
commits that no verdict names, so the review, the docs and the hold read it.

**The driver pushes a commit, never a branch**: the one it gated and the checks read, whatever the base has
gained since. A project's `push` command does the same (§4).

**What another run left on a base goes out on a person's word alone** (`another_run.py`). Before a repo goes out
the driver looks for commits that another run put there and that wait: of a run that is not over, and of one that
is and whose plan holds that repo. It stops (`another_run`, exit 4), names the slice, what it stands at, the repo and
the commits, and recommends taking that run up first. `Let them out` counts from a person, read in the document by
the driver, and holds for those commits. The resume looks again. Of two stopped slices each holds the other's
commits, so where the other one stands at this same question the recommendation is to let its commits out. A repo
that sessions share is not asked about, nor what a person committed by hand, nor the fixes pass.

**With no grant for a push that deploys, no repo goes out that the operator was not asked about** (`push_ask.py`).
The launch says so with the repos they agreed to (`--ask-push`), on record for each resume that says nothing, and the
driver stops before the first push of any other (`push_ask`, exit 4) with the question the start puts. With the grant
nothing changes.

**What somebody took off origin's branch is not put back**, whatever sha a rebase gave it since: a push that would do
that, or make the branch anew, stops the run (`blocked`). No check has to know what is in it.

#### 2.6.1 A red build

The build is the second full run (§9, R6), and its red is routed as the first one's.

- The follow command leaves the build's failing tests, by name, in the file the driver names
  (§4). The driver runs them in the environment, on the slice's tree and on the commit before
  the slice, as a red sweep row's are since 0.10.165.
- From there the table of §2.2.1 applies, with a fixer round count of Delivery's own.
- **A red that does not reproduce in the environment**, or a build that left no list, goes to the
  test-fixer with the build's log.
- **The lease is let go before a red is looked into**, the gate's under it too, and before that red is
  measured: a red build left the stage as it was, and a test-fixer's round can take an hour. The next push
  takes it again.
- A fix lands on the base, and the round goes over its steps again from the hold, since the fix changes
  the range the checks read.
- **A commit whose build went red is followed again** once nothing is left to push in its repo: a red
  phase that found nothing to change there, a phase added over a stop, a fix that went into another repo,
  or something outside the tree put right. Red again after its red phase, it is the same question as
  the next line's, asked again where the plan came to hold that repo: a hold is no answer to a red build.
  A suite that shows red first in that second build still has its fixer and its phase.
- **A fix that went into another repo goes out first**, before the red repo is owed anything more, a
  commit of docs behind the red one included, and whatever the plan's order says: no build of it is green
  without the fix. A fix is what a phase that merged since that build was first red committed there, inside
  its Target or outside, but a red phase of another red, or what somebody committed there by hand: never the
  docs' commit, nor one that a rebase gave another sha. It keeps its turn over any later look at the red build,
  and where its own build is red, that is seen to first. **Where
  that repo holds more of the slice**, unpushed since before the red, and the plan's order has it go out
  after the red one, the operator is asked first (`delivery_red`): push all of it first, which is the
  recommendation and what a plain resume does, or put the fix there alone by hand. That push starts no
  build of the red repo, so the run would have stopped on the red build behind it: the one answer stands for
  both, and the driver has it built again. It is a stop more only where the red repo has a commit of its
  own to push by then. A plan with no order has nothing asked.
- **A red that is noted** (older than the slice, or unplaced) is the operator's question
  (`delivery_red`), beside its entry: the build deployed nothing, and nothing is left to push that
  would start another. The resume follows the same commit again, which may have a new build by then.
- **The driver has it built again**, where it is still red then and nothing merged since the stop: by an
  empty commit on top of it, which goes out as any push. So the roll of that build is under the lease and
  watched by the wrapper, which one started by hand is not. The same behind a test-fixer that answered
  `blocked`.

#### 2.6.2 Where the agent delivers

Three cases keep today's shape, in which the acceptance session pushes and waits by the project's
procedure doc and the driver's push check follows it. The driver follows none of these pushes itself, unless
the loop goes round again and it delivers that round:

- **the project names no follow command.** Every project other than PilotApp that runs a test phase
  starts here. With no test phase there is no session, and the driver takes origin and pushes. A first table
  that the run's own commits or origin's bring while it codes counts from there on (§4);
- **the plan says this slice's delivery is by hand**: a stage's first deploy, pushes that
  interleave with something only a session can do;
- **the driver could not take origin** for a repo this round: a rebase that conflicts, or
  migrations on both sides. The session rebases, gates and pushes, as 0.10.167's dispatch
  already tells it. Where a build of the driver's is red behind that round, the driver has it built again
  once the session has handed back, and a criterion that needs it is `owed` to that.

Steps 1 to 5 run in every case.

### 2.7 Acceptance

The test phase, renamed. One fresh `test-agent` session on the delivered stage, with the lease
held.

- **Its dispatch** carries what Delivery recorded: per repo each commit pushed and how its build
  and rollout ended, the wrapper's findings, and each `before` check's output. Of a push that a test round
  which ended was handed, a repo's last one too, it says that and how it ended. Where the driver
  delivered, it says the session neither pushes nor waits. A commit it makes there starts another
  delivery, so mechanical residue it meets stays as it is, and out of the report too, but where its words
  would mislead whoever reads them: an operator, a developer or an agent as well as a user.
- **Its work** is the project's procedure doc (`test_phase.strategy`): the deployed checks, the
  slice's own checks, every criterion ruled in `verification.json`.
- **The driver's checks on it stay:** no criterion without a verdict, and no clean pass over a
  criterion ruled `fail`. The push check runs only where the agent delivered. While a failed rollout
  keeps a repo back, or a red build one that is out, a criterion that needs it is `owed` to that, and the
  round after it rules it for good, one with an `owed_after` of its own too.
- **A blocking finding becomes a phase**, through the generation bar, as today. The lease is
  released while the run writes: the phase, its review cycle, the doc phase again. The next
  Delivery takes it again (§9, C4). It is kept where nothing is left but a push.
- **With `test_phase.enabled = false`** Acceptance still runs, with no procedure doc: it rules
  the criteria from the suites and the code, which the consult does for such a project today. It
  takes no lease of its own, but behind a failed rollout, which sends it to the stage.
- **What it enters in the close-out report reaches the operator as written** (§9, R2). The
  wrap-up ran before it.

### 2.8 Close-out and the fixes pass

The close-out is unchanged: the report is rendered when the wrap-up's stage is over, whenever the
run stops, and when it completes.

**A run that ends over a rollout which is still broken** ends as any other, with exit 0, and no stop. The
driver's entry on it is an action of the operator's in the document they read then, one a repo, with what
the session found written into it: a stop as well would ask the same twice. A rollout that a later push
cured is not among them. The driver looks at a failed one again behind whatever goes out after it, strikes
the entry where it came through, and tells the next session so.

The fixes pass keeps its writer and its branches. Its own gate and push are replaced by a
Delivery round with no Acceptance after it, over the repos the pass has commits in and no other, but for
the components another repo lists over the files of one of these, which its gate runs.

**The run is over, so two things are missing**: a phase for a red to go to, and a session that looks at
the stage. Two rules take their place.

- **What is not on origin yet is left out, and nobody is asked**, as the pass did before. A branch keeps
  its commits, and each entry comes back as a card with the reason, the branch, and what of the fix is on
  origin all the same. That is the end of:
  - a red at the gate. It runs once more on the same tree, and is held against a live run on the commit
    the fixes stand on: red there too, it has an entry and holds nothing up. One of the fixes' has a round
    of the test-fixer's where it is a suite's, and is left out where that does not settle it;
  - a gate past its time twice;
  - an origin the driver cannot take in: a conflict, migrations on both sides, or a base that held commits
    origin lacks when the branch was cut. The pass takes origin whatever `take_origin` says, and goes over
    its gate again, with no full test run.

  What is out is not over by that: the pass goes on over the repos with something on origin, follows each
  push to its end, and asks about it where it needs that.
- **What only the operator can rule on stops the pass** (exit 4, a document), and so does an error outside
  the code (exit 3). The pass's own command takes it up where it stood:

| The stop | The same command | What the document offers |
|---|---|---|
| a check that holds the push (`delivery_hold`) | runs the check again: nothing else passes it (R9, C6) | `Clear it`, `Accept it`, `Leave the fixes out` |
| an entry due before the push that one of the pass's sessions entered, or an entry it fixes on which it wrote that it holds the push up (`owed_hold`). The operator was asked about every other before the slice went out, or has answered the report | reads the report again | `Go on`, `Leave the fixes out`, or the action |
| a red build that the fixer's round (§2.6.1) does not settle (`delivery_red`) | follows the commit again, and pushes an empty one where it is still red | `Build it again`, `Go on` with a card for the red |
| a failed rollout (`rollout_failed`), with its event. The repos behind it wait | follows the same push again | `Look again`, `Go on` |
| a push refused three times, a command that cannot tell, a `blocked` test-fixer, edits that nobody committed, the lease (`blocked`, `devlock_timeout`: exit 3) | goes on from there | the run-slice session's diagnosis |

  An answer is kept whatever keeps its command from starting, Pilot's halt among it, and counts with no word
  beside it. A `fix now` in the pass's own document counts from Pilot as it does in the close-out's: only a check
  that holds a push, and an edit that a rule keeps for the operator, want a person's. A fix that was left out is
  made by no later pass before its card is filed, but on a new mark.

  A document offers `Leave the fixes out` with every stop that leaves a repo unpushed. Two answers are
  the pass's own and go on its command, in the operator's words: `fixes --go-on` over a red build or a
  failed rollout, and `fixes --leave-out`, which leaves out what is not on origin and answers for the push
  the pass stopped on. The others are written where the driver or the check reads them already.

**The fixes stand on their branch, and no base has them before origin does.** Another slice can run in the
same checkouts before the answer comes. So the gate, the test-fixer, origin's commits, the project's checks and
the push all work with the branch checked out, and what is pushed is its commit, onto origin's base. A base is
brought up to that once it is out. What somebody commits on the branch over a stop goes out with the fixes, or
stays there with them, and they are told where. What they commit on the base is not the pass's: it holds
nothing up, is not pushed, and an event says that it did not go out. A repo that sessions share has no branch of
the pass's: a fix is on its base, and stays there when it is left out, for the next push of that repo to take.

**No run works in a checkout that stands on another run's branch.** A pass that was stopped in its test-fixer's
round, or in the session that makes the fixes, leaves its branch checked out with that round's work. A run stops
there (`blocked`), at its start, at a resume and before each phase, and says whose turn it is.

**A fix is where its change is.** What became of each is read off origin, commit by commit and whoever pushed
it, and a commit's name says little: one that was reverted is on its branch still, and one that the driver's
rebase dropped is on origin by another's commit. So a commit is known by its author, second and subject (§2.6),
and then git is asked what its change does to the tree that is there. It changes nothing: the fix is in,
whichever commit brought it. All of it comes back: the fix was taken out, dropped or reverted, and is carded. A
part does, or the lines have changed since: somebody worked on it, and it is in. Another slice's commit for its
own entry of the same id never stands for one.

**In a tree that sessions share, the spec repo's among them, a commit is the pass's only where the verdict of its
session reports it**, and the session ended well. What an entry's id in a subject finds beside that is offered to the
session that is taken up after a stop, and else is neither pushed nor taken for a fix: the entry is a card that names
it. In the spec repo a commit that changes `slices/` alone is a slice's record and no fix.

**A session and a gate of the pass work in a repo that was last set up on what is checked out there.**

**The run's rulings are the run's.** An `accept` in the plan let the slice go on to its push with one red. The
pass does not read it.

**The driver delivers in every project**, by the commands it names or a plain push, also where the plan
had the slice delivered by hand: by then the stage's first deploy is over, and the pass has no session.

**What the pass enters in the report** nobody would read, since its document is answered. So the pass
names each such entry that is the operator's at its end, and the continuation puts it to them. What the push
wrapper found is one, where it exits other than 0 behind a push that went out: in a run that is Acceptance's to
rule on, and the pass has none.

## 3. State, resume and runs in flight

- **`state.json` records which tail a run began.** A run whose tail begins on this plugin
  records `tail: 2` before its first tail step. A state with tail steps on record and no such
  mark was begun on the old order. Refactoring, which is what it was, is no such step.
- **A run begun on the old order is not resumed past its coding.** The resume bails
  `protocol_failure` and says what to do (below). The meaning
  of `run_phase` changes, `docs` above all, which is after the push today and before it here, and
  a translated state would be a guess. So the release is installed while no run is past its last
  coding phase (§8, item G). One that is refused is not finished by installing the older plugin again: the
  home is every run's, and that plugin cannot read a project's file with a `[delivery]` table. The stop names
  the two ways there are, a copy of that plugin beside the installed one where the project has no table, and
  by hand where it has one. A run still in its coding phases resumes as ever, with the steps after
  them listed for Pilot as it will take them.
- **New records**, each documented in `runner-state.md` by the item that adds it:
  `gate_sweep.green` (the commits of the green full run), `red_phases`, `delivery` (its gate per
  repo, and per round the checks, the reds and a row per push; what the hold stopped on is in
  `bailouts`, and origin's rows stay in `test_origin`), and the stage of a re-entered doc phase.
- **`run_phase` gains** `delivery` and `acceptance`.
- **Every step resumes by its own record**, as the steps do today: a Delivery round is resumed
  at the repo whose row has no outcome, and a push that already reached origin is not made
  again. A follow command is started again on the same commit, which it must bear (§4). The review,
  the doc phase or the test round a stop interrupted is finished before the plan is read, and a
  phase added over the stop runs after it.
- **What came in over a stop is told in one place** (`over_a_stop.py`), before anything runs. A driver that
  ends takes down how it leaves each repo, and the next one holds what it finds against that. An edit is
  put aside and the report says where, and what the stopped session had left stays for it. A commit stays,
  goes out with the slice, and is no part of a round that was open. A commit on a detached head gets a
  branch, and somebody's own branch that is checked out gives way to the run's. A driver that was killed took
  nothing down: then all that is uncommitted is put aside, and the session that is taken up again is told
  where, since it knows its own. That a base was rewritten over a kill is told by where the run last saw it, and
  a test-fixer's open round is counted from the commit that took the place of the one it began behind.
- **The same look is made as the run comes to work in a repo**: before a phase's, the wrap-up's or the docs'
  branch is cut, before a full test run and in each pass of Delivery. So it reaches a repo that a later phase is the
  first to take up, and what somebody did while the driver worked. A base is the branch the run first saw there.
- **What the driver takes out of a repo goes through one place as well** (`put_aside.py`): nothing uncommitted
  without a copy, and no commit that the round's verdict does not list without a branch. What reports the round
  says where they are, or one event does.
- **A run has a row beside each repo it works in** (`aiworkflow-checks.json` in the git folder), from its start until
  it is over: what of it waits there for a push, and the checks before it (§2.6, steps 1 and 3).
- **A test-fixer's round is over with the tree as its session ends**, on record before the gate or anything
  else runs again: a stop behind it takes nothing back.
- **A question that nobody was asked is put by the next start that can**, however many end before it.
- **Gone with the consult:** `consult_complete`, `consult_seq`, and the consult's share of
  `generation`. The generation bar stays for Acceptance's findings alone.

## 4. The project's contract

All of it is read through `project_config.py` and checked by preflight. The item that builds it
settles the key names. What each has to carry:

**A `[delivery]` table** in `.aiworkflowrc`, for the primary repo and, by path, for each sibling
repo the project delivers to (`[[delivery.repos]]`, its `path` beside the same three keys). A sibling
needs no `.aiworkflowrc` of its own. Each command runs through `sh -c` from the root of the repo that
is pushed, with `DEV_PROJECT_ROOT`, `DEV_PUSH_REPO`, `DEV_PUSH_BRANCH`, `DEV_PUSH_COMMIT`,
`DEV_PUSH_RANGE` and `DEV_DELIVERY_DIR`, and `follow` with `DEV_FAILED_TESTS`
(`project-contract.md` § Delivery).

- **`before`**: commands run before a push in that repo, in order. Exit 0 lets the push go on;
  any other exit holds it. The environment names the range to be pushed and a folder for output. One that
  can hold on what is nothing reads the operator's `Accept it` in the slice folder's `asks/`, and prints
  what it let out by one on lines that begin `ACCEPTED`.
- **`push`**: a wrapper that makes the push itself, of `DEV_PUSH_COMMIT` to `DEV_PUSH_BRANCH` and never of the
  branch: in the fixes pass the base has none of what goes out. With none the driver runs `git push`. **Its exit
  does not say whether the push went out**: PilotApp's `scripts/roll-check.py` exits non-zero after one
  that did, for a failed read, a roll that outlived the check or a build that ended red. So the driver
  asks origin: it fetches after the wrapper, and the push went out where origin holds the commit. The
  exit and the output go to Acceptance as they are. A wrapper that pushed nothing is run again after a
  minute, three times in all, since a roll it waits on may be over by then.
- **`follow`**: the command that follows the pushed commit to its end. The driver gives it the
  repo, the branch and the commit, a folder for its logs, and the path of a file to write a red
  build's failing tests into, one a line, in the form the project's test command takes for a
  rerun (`DEV_RERUN_TESTS`). It must bear being started twice on one commit. **Asked about a commit that a
  later push stands on, it says what became of that commit's work**: how the newest build that carries it and
  had work to do ended. PilotApp's does. A push of an empty commit on
  top of a red one has to start a build of all that the red one left undone.

- **`others`**, beside the table's own keys: the checks before a push of a repo of the slice's that has no
  entry, since an entry needs its clone and a slice can reach a repo that no environment declares (§9, R9).
  With checks for some repos and no `others`, such a push goes out unread, and so does one of a repo whose
  entry names no `before`. The dry run, the log and Acceptance's dispatch say so, whoever makes the push. A push that
  is the operator's own, of a held repo or of a commit the run cannot push, has the checks that have not read it in its
  action, as lines to paste.

**The table is read once, as the driver starts**, but for a project's first one: a run that began without it
takes it up as its file gains it, where what the table rests on (`take_origin`, the lease, the test phase) is as
the driver started with it. Else the dispatch and the log say why the session delivers.

**The follow command's exits:** 0 delivered, the build green and the stage rolled; 1 the build is
red; 2 the rollout failed or did not come; any other, it could not tell.

**A `[delivery]` table needs `[devlock] take_origin = true`**, and preflight refuses one without
the other. A project that has migrations declares `[migrations]`, as 0.10.167 says. `take_origin`
needs no lease and no test phase beside it any more.

**The plan's push order.** `plan.md` gains a list the driver reads, `## Push order`, beside
`## Push holds`: the
repos in the order they are pushed, and whether this slice's delivery is by hand. The plan-writer
writes it where the slice needs an order, `run_loop.py --dry-run` validates it against the run's repos,
at the plan-writer's own check and at the stage's GO, and with none the driver pushes in path order, as
`_settle_push` does today.

**`[doc_gate] selection` keeps its name.** It governs the tests of the wrap-up's gate, Delivery's
gate and the fixes pass's.

## 5. The consult's work, rehomed

Every job the consult has today, and where it goes. The item that removes the consult (§8, W2)
checks each row against the code before it deletes anything.

| The consult's job | Where it goes |
|---|---|
| "Does the plan describe outstanding work?" after a green run | Nowhere. The review reads the plan and the criteria, and Acceptance rules each criterion |
| A done-record that admits a leftover; a phase depending on what nothing produced | The slice review (§2.3) |
| Reconciling the report: striking what a phase resolved, and duplicates | The wrap-up (§2.4) |
| Sub-bar findings entered, and `relabel` | The reviewer keeps `relabel`; the wrap-up gains it |
| Mechanical residue | The wrap-up |
| Entries owed before the push | The wrap-up, and the driver's hold |
| Entries owed before the test: a criterion reworded, a precondition read | The wrap-up, and the driver's hold |
| A red full run: a phase appended, `flake`, or its question | The driver's rules of §2.2.1 |
| Unblocking the review over a red | Gone: the review waits for green |
| The criteria's verdicts where the project runs no test phase | Acceptance (§2.7) |
| Its `complete` on record, which a resume reads | Gone |
| The generation it spends | Gone; Acceptance's stays |
| Its commits in the review's and the doc phase's diff files | Gone with it |

## 6. Names, and the steps Pilot shows

- **What the operator reads takes the new names**: Refactoring, Full test run, Delivery,
  Acceptance, in Pilot's step list, the docs, the log and every document a run writes.
- **What a project's contract or a dispatch carries keeps its name**: the agents (`test-agent`),
  the contract's keys (`test_phase`, `doc_phase`, `doc_gate`), the step codes the tests script.
- **The seeded steps of a run**, in order: the phases, Full test run, Slice review, Wrap-up, Doc
  phase, Delivery, Acceptance. No consult is seeded.
- **Kinds.** Pilot keeps a step's history under its kind, for its estimate. Delivery and
  Acceptance are new kinds, `delivery` and `acceptance`, so their estimates start empty.
  `consult` and `test` stay as history: "a kind once published is history" (`pilot.md`).
- **The tools that carry step names** change with them: `pilot_progress.py`, `debrief.py`,
  `seed_timings.py`, the labeller's records and vocabulary, the close-out's run header.

## 7. Tests and the rehearsal

**The suites.** Every item lands with its tests, in the style of `test_run_loop.py`: the scripted
loop, the faked git, no session spawned and no suite run. Most tail tests script the constants
`TAIL` and `RED_TAIL`, so the new order is carried by those two. The scripted loop gains seams
for the push, the wrapper, the follow command and the `before` checks. A test that named the
consult either goes with it or is re-aimed at the rule that took its job, and the item's report
says how many of each.

**The rehearsal**, on the dev stage, `kubecoder-dev` and `pilot-dev`, with the standing test project Pebble
(§8, items E1 and E2). Pebble deploys nothing, so its contract names stub commands that a
scenario file steers. Each scenario is a slice run end to end:

1. the green path, driver delivering;
2. a red full run a test-fixer settles;
3. a red full run that becomes a red phase;
4. a wrap-up left out, and an entry owed before the push that holds Delivery;
5. origin moved between the full run and Delivery;
6. a red build that reproduces, and one that does not;
7. a rollout that fails;
8. an acceptance finding, with its phase, the doc phase again and a second Delivery;
9. a `before` check that holds the push;
10. a fixes pass delivered;
11. Pilot's pause and resume inside Delivery, and a stop and resume at each tail step;
12. the agent delivering: the stub commands removed from the contract.

**The rehearsal plays 17 runs**, by the operator's answer of 2026-12-24
(https://pilot.ginbov.nl/projects/tail-redesign/items/83/blocks/D2): these twelve, the five below, and no
other.

13. a slice begun on the released plugin, halted in its coding and resumed on the branch's;
14. one halted past its coding, which the branch's plugin refuses;
15. a hit of the check before the push, answered `Accept it` through Pilot, and shown in the close-out as an
    entry to confirm;
16. a fixes pass that the same check holds, answered `Leave the fixes out`;
17. a project with `test_phase` off, where a rollout fails with a second repo still to go.

**PilotApp's own commands** are proven apart from the loop, each against a real past build: one
green, one red.

## 8. The items

**The order of the work**, as the operator changed it on 2026-12-23: "Why can't the review run in
parallel to other work? I think that would gain more."

- **One session at a time changes the code in this repo**, a build item or a fix item, in the order
  below, since every plugin item changes `run_loop.py`. P1 is in PilotApp and runs beside them.
- **Each build item gets a review item** (§0), which runs beside the next build or fix item, in an
  environment of its own, on the commit it reviews. Both push to `tail-redesign`: fetch before a
  push, and take the other's commit in where it came first.
- **A build item does not wait for a review that still runs.**
- **After W8 there is one last review**, of all that no review has read by then: here W8, `03190e6` and
  `da382a4`, and in PilotApp `9211d0d0` and `e0171d7b`. What it finds is fixed in one item, by the rule
  below, and that item is not reviewed again (§0). E1 follows it.
- **What is fixed here of a review that has ended is fixed before another build item starts**, and all of it
  before the rehearsal, E1 and E2. A blocking finding is, where it can put a secret out or push what a check,
  the plan or the operator held back, where it can lose or publish somebody's work, or where it is not rare.
  An advisory one is where one of the first two holds. Every other finding is an AIWF card, whose replay
  script stays (the project's handbook, *What is fixed here, and what becomes a card*; the operator,
  2026-12-24, to "The rare ones that can't leak a secret or lose work could become cards instead": "I think I
  would be ok with that", and "follow your suggestion to get this project over the line"). Where a line of
  this page has every blocking finding fixed, that rule says which.

- [x] **W1. A leaf for the driver's errors, and the prompts in a module of their own.** No
  behaviour changes. `Bailout` and `Halted` move to a leaf module that `run_loop` re-exports, so
  that a new module can raise what `_run` catches. The prompt constants (§10: 4596–6378) move to
  a module `run_loop` re-exports. Every test passes unchanged.

  **Review of W1** (`7c4152d`, read 2026-12-23): no blocking finding, 4 advisory.

  The move is exact. Each of the 565 module-level names of the old `run_loop.py` is in one of the
  three files with its source unchanged, and every text constant has its old value. The merge
  under it, `4f35c32`, is git's own, with no hand edit in it. No existing test file was changed.
  The five calls the item reported hold.

  The suite ran twice here. The first run had one red, of a test W1 did not touch:
  `test_a_reproduced_red_where_the_gates_do_not_select_changes_nothing`, there since 0.10.164,
  fails when the clock's minute turns between the two runs it compares (AIWF-347). The second
  run was green, 1,977 passed, and so was the linter.

  - **Advisory 1. The new test refuses the use the module was made for.**
    `test_no_text_is_left_behind` (`test_run_prompts.py`) counts a prompt as used only where
    `run_loop.py` imports it or `run_prompts.py` reads it. A prompt that only a step's own module
    takes, `red_run.py` in W2 or `delivery.py` in W4, turns it red. Importing that name into
    `run_loop.py` to satisfy it is ruff's F401. Both were tried on a copy. The first item that
    adds such a prompt meets this.
  - **Advisory 2. "`run_loop.py` re-exports both" says more than the code does.** It imports the
    names it uses itself, so `SKILL_LINE` and `SET_ASIDE_LINE` are not there, and each name goes
    as the driver stops using it. Nothing reads the two through `run_loop`. The sentence stands
    in `CLAUDE.md`, in the docstring of `run_prompts.py` and in the changelog line below, which
    goes into the release's entry.
  - **Advisory 3. The docstring of `run_prompts.py` claims all of the run loop's text.** The line
    every session's prompt opens with (`HEADLESS_WAIT_LINE`), the two that state its time limit
    (`TIMEOUT_LINE`, `RESUMED_TIMEOUT_LINE`) and the three hints that fill `{gate_hint}`
    (`NOTHING_RAN_HINT`, `SELECTION_HINT`, `SPEC_CHECK_HINT`) are still in `run_loop.py`. They
    stood outside §10's range, so leaving them there is right, and the docstring names only the
    funding rule's sentences as left behind.
  - **Advisory 4. A section header in `run_loop.py` now covers constants it does not
    describe.** "The slice review's funding rule, and the lines that tell it" (4673) is followed,
    with no header between, by the step codes of the close-out and the fixes pass
    (`CLOSE_OUT_STEPS` to `PROGRESS_START`, 4926–4946).

  Stale before W1, for W8's read of the prose: `README.md` counts 7 skills and 11 agents where

  **What became of advisory 2 to 4 and of the stale lines**, by W8. Advisory 2: `CLAUDE.md` says how a step's
  module takes what it needs, the docstring says which names stand where, and the changelog line below is
  right. Advisory 3: the docstring names the six that are in `run_loop.py`. Advisory 4: the step codes have a
  header of their own. The counts in `README.md` and `overview.md` are 8 and 9, `plugin.json` names
  `/dev:refactor`, and the marketplace's description, which still had a review per phase, is right too. The
  comment on `SWEEP_BLOCK` had lost its `_gate_line` before.
  there are 8 and 9, `docs/rationale/overview.md` (236–237) the same, `plugin.json`'s description
  leaves out `/dev:refactor`, and the comment on `SWEEP_BLOCK` names a `_gate_line` that no longer
  exists.
- [x] **W2. The red full run without the consult, and the consult removed.** §2.2, §2.2.1, §2.3,
  §5. The driver's rules for a red row; the red phase, its record, its writer's contract and its
  cap; the fixer first in every unshared repo and its verdict's `target`; the flake round without
  the consult's answer; the review waiting for green, its rounds on the fix phases' gates, and
  its two new checks; `_completion_consult`, its prompts, its record and its resume rule deleted.
  Until W3 lands, the consult's jobs in the close-out report have no owner on this branch: that
  is expected.

  **Left by W2**, each for the item that owns it. The consult's texts are in `run_prompts.py` as
  of `8036556`.
  - **W3**: `owed_before_push` and `owed_before_test` (`close_out.py`) have no caller. The texts
    that put those entries to the consult were `PUSH_OWED_BLOCK`, `TEST_OWED_BLOCK` and
    `TEST_PRECONDITION_BLOCK`. `close-out.md` says in two places that the owed entries and the
    reconciling wait for W3.
  - **W4**: the full run made again on origin's commits, and its red routed by §2.2.1, are in
    place before the lease and in the wait for it (`_full_run_for_push`, `gate_sweep.origin_since`,
    which also names a repo that run never covered). A red in the wait ends it, and
    `_acquire_devlock` answers False. The commits of the green full run are `gate_sweep.commits` of a
    run that holds no red and in which something ran (its `outcome` is not `nothing_ran`); there is
    no key of their own. A noted red stands on its commit alone, so any later gate meets it again.
    `red_run.py` counts one fixer's round per suite per run, and Delivery's own count is still to
    add.
  - **W3 and W5**: the plan is looked at again after the slice review and after the test phase. A
    phase added once the doc phase has begun is not run, so whatever follows that phase in the new
    order owes the same look.
  - **W5**: with no test phase nothing rules the criteria, and `_assert_verdicts` is the test
    round's alone. The text that had the consult rule them was `COMPLETION_VERDICTS_BLOCK`.
  - **W7**: the labeller does not know a code-writer round of kind `red-fix` and gives it no
    `occasioned_by`, where it is the sweep before it (`labeller_records.py`, `labeller.md`);
    `debrief.py` prints `Consults: 0 at the completion check` for every new run and files a
    test-fixer with no active step under `consult`; `seed_timings.py` makes up a consult step for
    a test-fixer with no phase.

  **Review of W2** (`6129cd3`, read 2026-12-23): 5 blocking findings, 17 advisory.

  The merge under it, `8036556`, is git's own, with no hand edit in it. The suite is green, 1,971
  passed, and so is the linter. "Run" below means the case was played on the commit with the
  suite's own fakes; "read" means it was traced in the code and not played.

  - **Blocking 1. A noted suite hides a later red that the driver itself measured as the
    slice's.** `red_run.noted` compares only the commit, and `red_run.route` moves a note to the
    commit another suite's fixer made in that repo.
    - Run: `app` is older and noted, `web`'s fixer commits a fix, and that fix breaks `app`. The
      next full run places `app`'s failing test in the slice. The run ends with exit 0, no red
      phase and no question, and the reviewer reads `RED (… 1 the slice's), noted (close-out B1)`.
      A container's kill on that row is hidden the same way.
    - §2.2.1: "the row accepted on that commit". `run-loop.md` says it too: "A later commit in
      that repo is a tree nobody judged".
  - **Blocking 2. A red nobody measured is noted on what the fixer said of an earlier one.** The
    last fallback of `red_run.placing` takes the fixer's `before_slice` or `unplaced` from an
    earlier full run.
    - Run: `app` is noted, a red lint gets its phase, and `app` is red again on that phase's
      commit, with no placing by the driver. It is noted again under the old entry and the run goes
      on. The same follows where the earlier red had only passed its re-run, or where its fixer
      answered `blocked` and measured nothing.
    - The driver places nothing where a project's tests list no names, where the reds are a mix of
      older ones and ones red only in the whole suite, or where too many failed
      (`RERUN_TESTS_CAP`). In a project of the first kind, a suite once noted is noted for the rest
      of the run.
    - §2.2.1, the same words. Two tests pin the behaviour:
      `test_a_red_is_placed_by_the_fixer_then_the_driver_then_an_earlier_word` and
      `test_a_noted_suite_red_on_another_head_keeps_its_entry_and_its_round`.
  - **Blocking 3. A suite red again after its red phase can go out with no question.**
    `red_run.route` leaves a row out of the question where the driver's own runs now put it before
    the slice, and does not look whether it is the test the phase was for.
    - Run: the fixer measures a test as the slice's, "red 7 of 14 here, 0 of 5 on the base", while
      the driver's one run on the base was red. The red phase fixes nothing. The driver's one run
      says older again, and the same test is noted as "fail, and did before this slice". This is
      the race of slice 038 that `run-loop.md` tells as its warning.
    - §2.2.1: "A row red again after its red phase is the operator's question", and C9. The item
      reported this as a call. It is one that overrules a line of §9, which §0 makes a stop. The
      plan's line stands. An exception for a suite whose phase did its work, and whose red is now
      another and older test, is the operator's to give.
  - **Blocking 4. The run ends `done` with a phase in the plan that never ran.** After the last
    pass of `_run_phases` nothing looks at the plan again. The consult was the one step that did.
    - Run: a stop falls between a review's fix phase going on record and its section being written.
      The resume writes the section, `_slice_review` finds nothing unread and returns False, and
      the test agent is dispatched. Exit 0, with the fix of a blocking finding never made.
      `_split_step` and `red_run.append` send the loop round again in the same case.
    - Run: the operator adds a phase while the review runs. Exit 0, the phase not done.
    - §3: "Every step resumes by its own record". `run-loop.md` still says that new phases,
      "operator edits" among them, "are picked up on the next iteration".
  - **Blocking 5. Origin taken into a repo the full run never swept does not have the run made
    again.** `_note_origin` marks only a repo that is in `gate_sweep.commits`.
    - Run, with real git: the full run is green over the primary repo, a later phase is the first
      to touch a sibling, and origin moves there. The driver rebases the sibling and dispatches the
      test agent with no sweep. Before W2 the sibling was swept after its phase and again after the
      rebase.
    - §2.2 and §2.6, step 4: where origin moved since, it "runs the full test run again". The test
      agent still gates that repo today. In W4 the driver pushes, its gate comes before origin is
      taken, and *Left by W2* tells W4 that this is in place.

  **Advisory, the routing** (`red_run.py`):

  - **1. A verdict whose `placed` is missing or misspelt notes a reproduced red.** `in-slice` reads
    as `unplaced`, and the run goes on. A round with no verdict at all becomes a red phase. So the
    reported call, "with neither, a reproduced red becomes a red phase", holds only for the
    second. Run.
  - **2. The question can name another Target than the phase it funds.** `ask` names the row's own
    component, `plan` appends on the one the fixer named. The operator agrees to a phase in `app`
    and gets one in `web`. A bare component name from a fixer in a sibling repo also resolves in
    the primary repo first. Read.
  - **3. "Go on" can accept more than was asked.** Where a sibling's component shares its name with
    one of the primary's, the ruling names the whole repo, `accept ../Sib test`, and covers every
    suite there. Two such rows give the same bullet, which the plan's reader refuses as "ruled
    twice". Run.
  - **4. One answer can fund two phases.** A stop between the red phase's record and the question's
    removal does it, as does one after the question is saved and before the bail is on record. An
    operator who commits a fix by hand gets a phase unasked where the next run is still red. Run.
  - **5. The red phase's own gate can call its red older than the phase.** The gate measures on the
    merge base, which is the red tree itself. A race the slice caused, red once at that gate,
    passes it with a card request, and a lucky full run then lets it out. Run.
  - **6. A suite with one test of the slice's and one older gets one word for both**, and the
    fixer's prompt does not say which. `before_slice` notes them both. Run.

  **Advisory, the sequence** (`run_loop.py`):

  - **7. A red found while waiting for the lease is left until the lease comes free.**
    `_origin_while_waiting` goes on polling. In the case played, the red was known at poll 21 and
    the lease came at poll 400, some 95 minutes later. Run.
  - **8. A run in which nothing ran stands for good**, as a green one does. §2.2 gives that
    standing "once green". A fix phase after it no longer has the run made. Run.
  - **9. The review can start on a red after a resume at the test phase**, against R4: that resume
    skips `_full_test_run`, and `_slice_review` no longer looks. It takes a withdrawn `accept`
    ruling and an added phase in one stop. Run.
  - **10. A stop between the rebase onto origin and its mark loses the mark**, and no full run
    follows. Beside it, and older than W2: a stop between a review being marked read and its fix
    phases going on record loses the findings it funded. Both run.

  **Advisory, the tests.** Of the item's counts, 29 removed and 23 new are right. The 42 cannot be
  derived: 35 tests were renamed and 152 more changed under their own name, 57 of those in the
  script alone. The other 95 were read, and none is hollow. One removed test guarded something the
  driver still does, and nothing holds it now (12).

  - **11. Four rules can be broken with both suites green.** The driver keeps all four today, and
    W4 changes the code they sit in. With all four broken at once in a copy, `test_run_loop.py` (877)
    and `test_red_run.py` (23) passed.
    - a red found in the wait for the lease lets the lease go and is routed
      (`_test_phase_under_lock`);
    - origin fast-forwarded at a phase's start marks the full run (`_sync_base`). The two tests on
      `origin_since` call `_note_origin` themselves;
    - with no test phase, a red before the push goes back to the loop;
    - a red in a sibling repo gets its phase there (`_row_target`). Every red-phase test has one
      repo.
  - **12. No test holds that a nudge is sent with no agent named.**
    `test_consults_dispatch_with_no_agent_at_all` did, and every nudge of both loops still relies
    on it.
  - **13. Smaller rules with no test:** one red phase per row for a `lint` or a `build`; a kill on
    such a row; a red in a shared repo over a whole run; the question before the other rows'
    fixers; the history kind `red-fix`; `Never print:` in a red phase's section; a question over
    two rows.

  **Advisory, the prose:**

  - **14. The docs say the doc gate covers what lands after the full run. It runs in the primary
    repo alone.** `run-loop.md`, twice, and `project-contract.md`. A review's fix phase in a
    sibling gets no build before its push. W4's gate in every repo makes it true. Read.
  - **15. `test-fixer.md` says "The driver routes the red on those two alone"**, `placed` and
    `target`. The outcome comes first: a `clean` that holds is settled whatever `placed` says. The
    prompt tells the fixer to repair a stale test as `in_slice`, which the definition says buys a
    phase.
  - **16. A reviewer can read that a red run passed.** `REVIEW_RED_EMPTY_ROW` says "the run after it
    passed", also where the operator said go on or the row was noted.
  - **17. Stale, and in no item's list:** "the consults" among the store's authors in `close_out.py`
    (two docstrings); "the completion check's" track in two docstrings of `run_loop.py`; "before
    the test phase's sweep" under `devlock.take_origin` in `project-contract.md`.

  **For the later items**, beside *Left by W2*:

  - **W3**: only the full run's own reader knows a noted red (`_ruled_rows`). The doc gate and the
    wrap-up's gate read the rulings alone. A suite noted as older is red there with the wrap-up's
    commits and without them, and `_wrap_up_primary_gate` leaves the wrap-up out in that case too.
    Once the wrap-up has the consult's jobs, that would hold Delivery on every owed entry. Read.
  - **W4**: Delivery's gate meets the same noted red and would write a second entry for it
    (`noted_reds` has the first). A red that origin's commits brought is measured as the slice's,
    since the measurement's base stays the commit before the slice. "Holds no red" is true of a run
    in which nothing ran, and `gate_sweep.green` is false over a noted or accepted red, so the
    commits to select from are those of a run where `_sweep_reds` is empty and something ran. A
    repo first touched after that run has no commit there. Read.
  - **W6b**: part of AIWF-335's second half is built. `blocked` on a red that passed its re-run is
    taken as `issues` and routed by its placement. The event entry is still owed.
  - **W7**: a run begun on the old plugin and still in its coding phases, which §3 lets resume,
    keeps a seeded `consult` step that nothing finishes. Run.

  **The calls the item reported.** Right as they stand: `blocked` on a red that passed does not
  stop, as the old flake round did not; rows of one Target share a phase, since the cap is counted
  per row; an origin red goes by the driver's rules, which §2.6 step 4 says; `run_phase: sweep` and
  the kind `red-fix`. Right but for a finding: the order of placing (blocking 2, advisory 1); an
  older suite noted in a shared repo, by the bullet on older reds, but after its red phase only as
  blocking 3 says; the green run's commits in `gate_sweep.commits`, with what W4 is told above.

  **What holds.** Every job of §5's table is gone from the driver, and is where the table says or
  under *Left by W2*. The reviewer's two checks and the red phase's contract are there, once. The
  verdict's fields agree between the prompt, the agent's definition and the driver. A fixer's
  commits that do not hold are taken back. No path was found that loops for ever: each suite gets
  one fixer and each row one phase, then the question. A run stopped before and after each of its
  115 saves resumed right but for blocking 4 and advisory 10; six stops around a merge could not be
  played with the suite's fakes.

  **What became of the findings.** Each one fixed has a test that was red before the fix, but where
  its line says otherwise.

  - **Blocking 1**: fixed. A note stands on the commit its run was made on, never on another suite's
    fix, and never over a container's kill.
  - **Blocking 2**: fixed. An earlier round's word places nothing. A red that reproduced and that
    nobody measured is run whole on the commit before the slice, and is the slice's unless that run
    shows it older; one that passed its re-run is noted.
  - **Blocking 3**: fixed, §2.2.1 and C9 as written. A row red again after its red phase is always
    asked.
  - **Blocking 4**: fixed. The plan is looked at again after the review and after the test phase, and
    a fix phase whose section the resume writes is run. A phase found beside a clean test phase
    spends no generation (advisory 7 on these fixes).
  - **Blocking 5**: fixed. Origin taken into any repo of the run marks it, one never swept too.
  - **Advisory 1**: fixed. `placed` is read however it is cased or joined (`In-slice`), and a verdict
    that names none is no `unplaced`.
  - **Advisory 2**: fixed. The question and the phase take their Target from one function, and a
    fixer's bare component name is first that of the repo it worked in.
  - **Advisory 3**: fixed. A driver ruling may name `<repo path>:<component>`, and the question's
    does where the name alone would not do.
  - **Advisory 4**: fixed. The question is saved with the bail's record and goes in the same write as
    the phase it funds, and an answer holds for the commits it was asked on, a shared repo's aside.
  - **Advisory 5**: fixed. A red phase's gate is measured on the commit before the slice.
  - **Advisory 6**: fixed in the fixer's prompt and definition, with no test: one test of the slice's
    makes the suite `in_slice`, and the summary says which is which. The driver takes the fixer's
    word for it.
  - **Advisory 7**: fixed. A red found in the wait for the lease ends the wait.
  - **Advisory 8**: fixed. A run in which nothing ran is made again once a HEAD moved.
  - **Advisory 9**: fixed. A resume at the test phase that finds a phase unread goes through the full
    test run first.
  - **Advisory 10**: the first half is fixed, the mark written before the base moves. The second is
    AIWF-353.
  - **Advisory 11, 12 and 13**: every rule has its test, each seen red with its rule broken.
  - **Advisory 14**: true since W4, whose gate runs in every repo of the run before its push.
  - **Advisory 15 and 17**: fixed, wording alone, with no test.
  - **Advisory 16**: fixed. The row points at the full test run's report for how the command stands.

  **Review of W2's fixes** (`29feaab`, read 2026-12-23): 1 blocking finding, 10 advisory.

  The merge under it, `faab930`, has hand edits in six docs, which join the two sides right, and in
  two of `main`'s usage-limit tests and a constant they share, not in three tests. Both tests still
  assert what `main`'s do, but for the consult (advisory 10). "Run" and "read" mean what they mean
  above.

  - **Blocking 1. What the fixer measured as the slice's is forgotten when the full run is made
    again before its phase is on record.** `red_run.placing` drops every word of an earlier run, the
    fixer's `in_slice` with its `before_slice` and `unplaced`.
    - Run: `app` is red and passed its re-run, and `db` is red. `app`'s fixer hands it back as
      `in_slice`, "7 of 14 here, 0 of 5 on the base". `db`'s fixer answers `blocked`, which stops
      the run before `plan` writes a phase. The resume makes the full run again on the same commit.
      Where `app` is red and passes its re-run, it is noted; where it is green, nothing is written.
      Either way the run ends with exit 0 and no red phase.
    - Before the fix the first of the two got its phase: it was played on `faab930`.
    - §2.2.1: "A red it hands back as the slice's own … its commits are taken back and the driver
      appends a red phase."

  **Advisory:**

  - **1. The answer "Fix once more" is lost when the driver's own fixer commits before a stop.**
    `answered` compares commits, and another suite's fixer moves one. The operator is asked the same
    again: 14 of the 318 stops played do it. Run.
  - **2. The dry run refuses the new ruling.** `--dry-run` reads `- accept ../Sibling:app lint` with
    `_resolve_target`, calls it INVALID and exits 2. The run reads it right. `plan-template.md`
    names the form, and the plan-writer checks its plan with that dry run. Run.
  - **3. An older suite that stays red stops the run as an error, not as the question.** Where the
    tests list no names, its red phase is gated on that same red suite, and after three rounds the
    run ends `gate_red`, exit 3. `run-loop.md` says such a red "is measured and routed again".
    Nothing measures it before the phase. Run.
  - **4. A question nobody was asked can count as answered.** `ask` sets `red_question` before it
    has built the asks. An error in between saves it, and the resume funds a phase. Run.
  - **5. The full run can loop for ever**, and could before W2: a fixer's `clean` commit that is
    reset away by hand over a stop makes the heads equal the record again. Run.
  - **6. Blocking 4 of W2 has three moments left at which the plan is not read again.** A phase added
    in the full run before the push, with the test phase off, never runs, nor does one added in the
    push nudge. Both end with exit 0. One added in the wait for the lease costs a test round and a
    generation. The first two run, the third read.
  - **7. An operator's phase added beside a clean third test round stops the run on a false
    question**, "the test phase appended more work after 2 follow-up generations". Run.
  - **8. `test-fixer.md` says a red "placed anywhere else" becomes "a card request".** An `unplaced`
    one that the driver's own runs put in the slice becomes a phase. The dispatch says the same.
  - **9. Two rules can be broken with `test_red_run.py` green.** The question going in the same write
    as the phase it funds: its test's phase moves the commit, which hides the fault. A note standing
    on its run's commit: its test has the noted row before the fixed one, and never after it.
  - **10. No test holds that a role which is never reattached is dispatched fresh after a usage
    limit.** The consult was that role in `main`'s test. The test-fixer is one now.

  **The calls the commit reported.**

  - *A noted suite with no test names, red again on a later commit, gets a phase, then the
    question.* Right, since an unmeasured red must not go out, but for advisory 3.
  - *"Fix once more" holds only for the commits it was asked on.* Right but for advisory 1: the
    driver's own commit is not the operator's.
  - *A red phase's gate is measured on the commit before the slice.* Right. The merge base is the red
    tree itself.
  - *A driver ruling may name `../Repo:component`.* Right but for advisory 2.

  **What holds.** The fixes of blocking 1, 3 and 5 and of advisory 1, 2, 5 to 8 and the first half of
  10 do what their lines say; blocking 2's overshoots, as above; blocking 4's holds but for advisory
  6. Of 18 rules broken one at a time, 16 turn a test red. W3 changed no routing method.

  **What became of these findings.** Each one fixed has a test that was red before the fix, but where
  its line says otherwise.

  - **Blocking 1**: fixed. A red phase is on record before the next row's fixer starts, and a resume
    puts it in the plan before anything runs, whether the suite would pass by then or not.
  - **Advisory 1**: fixed. The phase an answer funds goes on record before any other suite's fixer can
    commit. Two runs were stopped before and after each of their saves, 630 stops: no answer was lost,
    no phase doubled and no red let out.
  - **Advisory 2**: fixed. The dry run reads a ruling's target through the run's own function.
  - **Advisory 3**: fixed. A red that reproduced and that nobody placed is run whole, once, on the
    commit before the slice, and an older one is noted. A run there that measures nothing leaves the
    red the slice's, and its phase can still end in `gate_red`.
  - **Advisory 4**: fixed. The question goes on record once its asks are written.
  - **Advisory 5**: fixed. A fix whose commit is out of the tree is no fix, and its red is routed as
    one.
  - **Advisory 6**: fixed in W4. The plan is read once more right before the first push, with the lease
    held, and once more before the loop ends, which covers the push nudge and a delivery with no test
    phase behind it.
  - **Advisory 7**: fixed. A phase found beside a clean test round runs, and spends no generation. The bar
    counts what the test phase itself found.
  - **Advisory 8**: fixed, wording alone, with no test. What becomes of an `unplaced` red is what the
    driver's own runs say.
  - **Advisory 9**: fixed. Both tests are red with their rule broken.
  - **Advisory 10**: fixed. A phase gate's test-fixer is that role now. Its test guards what the driver did
    already, and is red with the rule broken.
- [x] **W3. The wrap-up before the docs, with the consult's jobs, and the doc phase without its
  gate and landing.** §2.4, §2.5. The wrap-up's branch, gate and merge; its four jobs; the hold
  on owed entries; the doc phase after it, its diff files, its merge with no push, and its second
  run. It builds three of the operator's rulings of 2026-12-22 that the Fieldnotes round had
  planned on the old tail, each card read in full first: AIWF-322 and AIWF-329 (§2.4, jobs 2 and
  3), and AIWF-335's first half (§2.4, the run "without them"). The doc gate's loop and the landing's push are deleted here, and until W4 lands nothing on
  this branch pushes with a test phase on: that is expected.

  **Left by W3**, each for the item that owns it. The texts named here are as of `29feaab`.
  - **W4**: the hold is `owed.hold`, called by the sequencer right before
    `_test_phase_under_lock`; it is step 1 of a Delivery round, sets `run_phase: delivery`
    already, and strikes an owed action whose check holds. A resume finishes an interrupted test round
    before it (`_finish_interrupted`), and Delivery's own record is to be resumed in its place. The
    docs have no gate at all until
    Delivery's: `DOC_PHASE_PROMPT` and `doc-writer.md` rule 8 say so, and `SWEEP_MOVED_LINE` tells
    the test agent. `_measure_doc_red` and `_report_older_doc_red` have no caller and are tested
    by direct calls; what they record, `measurements`, went from `runner-state.md`, and how a red
    over a selection is measured from `run-loop.md`, § The doc gate. `_run_doc_gate` takes `older`,
    the commands to pass over, and `at`, which names the command it stopped on and has its reds
    listed. A red the wrap-up's gate met that is not its commits' is on record as
    `wrap_up.base_reds`, and that record alone does not say it is settled. It has its entry
    (`_report_base_red`) where no test was red in both runs (`flaky`), or where the full run was made
    on that very commit, unless that run noted the suite. For one on any other commit the full run is
    made again before the docs (`gate_sweep.red_since`), so by Delivery it is fixed, noted in
    `noted_reds`, ruled on, or entered as a flake. A sibling's gate in the wrap-up's stage runs lint,
    build and the whole suites (`_wrap_up_sibling_gate`).
  - **W5**: a findings re-entry keeps the lease, and now keeps it through the doc phase's next run
    too (C4). `owed.strike_met`, which strikes the preconditions the test phase ran on, is called
    only where that phase is on, and strikes only what the wrap-up noted as met. What a test round
    commits is in the next run of the doc phase only
    where a phase merges after it.
  - **W6**: the fixes pass's gate still lands nothing over a red the base has too, since it makes no
    run without the fixes. In a sibling it now runs lint and build beside the tests, and passes over
    a red a ruling accepts. Landing a left-out wrap-up brings back what it wrote to the store and not
    a criterion it reworded; the hold has had such an entry settled by then.
  - **W7**: the seeded steps stand in the new order, under their old names. `debrief.py` gives the
    `doc-gate` rows to the doc phase, and `seed_timings.py` files them by the old order.

  **Review of W3** (`6e1c773`, read 2026-12-23): 10 blocking findings, 26 advisory.

  The suite is green, 2,091 passed, and so is the linter. "Run" and "read" mean what they mean in
  the review of W2. "The 90 slices" are PilotApp's with a close-out store, read under today's labels.

  **Blocking, the wrap-up** (`run_loop.py`, `run_prompts.py`):

  - **Blocking 1. The wrap-up is told to print what must never reach a transcript.**
    `_wrap_up_prompt` hands it `git diff <start>..<branch>` for "what the slice changed there", with
    no `Never print:` path held out and no Secret stubbed. Before W3 it was handed no diff.
    - Run: a phase carries `Never print: deploy/key.enc`. The reviewer's and the doc-writer's
      dispatches name it. The wrap-up's gives the bare command.
    - `plan-template.md`: such material "never reaches a transcript", and the driver stubs a Secret's
      data "in every diff it hands an agent".
  - **Blocking 2. The wrap-up's own breakage lands where the base is red and one of the three runs
    left no list of its reds.** `_wrap_up_red` compares only where all three have one, and else
    calls the red the base's.
    - Run, each of them landed: the commits break a test twice, and the run on the base stops before
      its list, or times out; the commits break the suite before its first test, and the base has only
      an older red; a project that lists nothing, whose runner's summary names one test with the
      commits and another without. Where the full run had noted the suite, no entry says so either.
    - `project-contract.md`: a run on the older commit that leaves no list "measured nothing", and
      for a project without lists the driver "goes by what the runner prints". `red_on_base` applies
      both rules and tells all three cases apart. It is not called here.
    - `test_a_test_red_only_with_the_wrap_ups_commits_leaves_it_out` pins the wrong outcome for the
      runs without a list.
  - **Blocking 3. A red that the slice's own later phase made is reported as a flake.** The
    wrap-up's gate is the first to build since the green full run. `_report_base_red` does not look
    whether the base moved after that run (`gate_sweep.commits`).
    - Run: the review's fix phase breaks the build, which no phase gate runs. The entry says "it is a
      flake, or something in the environment went wrong since" and asks for a card. The run goes on.
      The test agent, who pushes, reads "app build → GREEN". Before W3 the doc gate would have had it
      fixed.
    - §2.6, step 2, sends a red "not older" than the slice's last writes to the test-fixer. *Left by
      W3* tells W4 that such a red "has its entry already", which reads as settled.
  - **Blocking 4. In a shared code repo the wrap-up takes away another session's work.** The guard and
    the watch cover every touched repo, the shared ones too, which it never branches.
    - Run: another session commits on `main` there while the wrap-up works, and the driver resets
      `main` to where it stood. Its uncommitted edits are discarded with `git clean -fd`. The wrap-up
      is then left out because "it committed outside its branches".
    - These lines are older than W3, which dispatches the wrap-up more often. The fixes pass has the
      same ones (read).
    - §2.2.1 states the rule for a fixer's commit there: it "cannot be taken back". Settled rulings,
      2026-10-11.
  - **Blocking 5. A resume that starts the wrap-up over erases what was written over the stop.**
    `_wrap_up_clean_slate` puts `verification.json` and the store back as they stood before the
    wrap-up, whoever wrote in them since.
    - Run: a halt stops the wrap-up, and the operator adds P3 and its criterion V02, committed. After
      the resume P3 runs, V02 is gone, no line of the log says so, and the run ends with exit 0. An
      entry added or struck by hand is lost the same way, which is older than W3.
    - §2.4 has the file put back "since the wrap-up may now reword a criterion", and for nothing
      else.

  **Blocking, the hold** (`owed.py`, `run-slice`'s skill):

  - **Blocking 6. The hold recommends the wrong answer for the two entries the wrap-up is told to
    leave to it.** `_ask` always recommends `Fix it first`, or `Reword it`.
    - Run, a secret in a commit: `wrap-up.md` leaves it unsettled, since no later commit takes it out.
      Agree funds a phase, its writer strikes the entry, the hold passes, and the commit that holds
      the secret goes out. The document's own text says "for one, stop the slice".
    - Run, a criterion that is worded right and that the slice falls short of: `Reword it` is
      recommended, where `Go on` is the answer that gets it built.
    - §2.4: the hold is there for what the push must not carry, and a criterion is reworded to the
      plan "no further".
  - **Blocking 7. An action with a check is asked again after the operator did it.** The skill says
    "struck, as a pre-run action is below", and there one with a check "is the run's to evaluate when
    it resumes". Nothing evaluates it: `owed.py` reads no check, and the pre-run check reads the
    actions owed before the run alone.
    - Run: with `check: env PLAYER` and the variable set, the run stops, and the resume stops on the
      same action.
    - §2.4: a precondition is asked for where it is "not met".
  - **Blocking 8. The operator's "Go on" is ended by the next change to a file the entry names, and
    they are asked again, also after the push.** `moved` treats their answer as the wrap-up's note.
    - Run: B1 is answered `Fix it first` and B2 `Go on`, and both name `src/app.py`. B1's phase brings
      B2 back. Run: `Go on`, the push, then a finding's phase in that file. The operator is asked
      whether to "fix before the push" what is on origin.
    - In 38 of the 73 slices with such entries, two of them name a file of the same name.
    - §2.4's clause, and the ruling on AIWF-329, are about an entry noted as not owed, by a consult
      or by the wrap-up. The operator's own word is neither.
  - **Blocking 9. `Fix it first` rests on a strike the writer's definition forbids.** The skill has the
    phase's writer strike the entry. `code-writer.md`, rule 1, says "`strike` none, since striking
    what a phase resolved is the wrap-up's job", and the wrap-up is over by then.
    - Run: a writer that follows its definition notes the entry. The hold asks again, saying "the
      wrap-up neither fixed it nor noted why it holds nothing up", over a merged fix.
    - The same holds for every phase after the wrap-up that resolves an owed entry, an acceptance
      finding's too. `code-reviewer.md`, rule 10, gives the same reason.
    - §2.4: an entry that carries a fix does not hold Delivery.
  - **Blocking 10. A test session that was interrupted is taken up again over phases that merged
    since, and the hold is passed over for it.** `owed.hold` returns where such a session waits, on
    the ground that "what it owed was held before it started".
    - Run: a crash stops the test session, a phase is added over the stop, and its writer enters an
      entry due before the push. The run ends with exit 0 and the entry still owed.
    - Run, older than W3 and with the same cause: the driver dies once the test agent has written
      `findings` and appended P3. The resume runs P3 first, then reads the old verdict as "appended
      no phase", treats it as clean and has P3 pushed. No session tests it.
    - Run, the same for a review: a reattached reviewer is told to carry on, and the phase added
      meanwhile counts as reviewed.
    - §2.4: "a live entry … holds Delivery". §2.7: a finding's phase goes through its review, the docs
      and the next Delivery.

  **Advisory, what is owed:**

  - **1. The list before the push is longer than before the ruling, not narrower, and the wrap-up is
    not told to settle what it enters itself.** The code does what AIWF-329 says. `sensitive` takes in
    concurrency and timing, so it picks 256 entries in 73 of the 90 slices, where `severe` picked 10.
    Most cost the wrap-up a note. But an entry that comes after its work list stops the run: the
    wrap-up itself entered such ones in 5 of the 90, mostly "this test went red once in my gate". A
    line in `wrap-up.md` settles those.
  - **2. `names_file` reads the wrap-up's own words.** The restatement and the proposal name pages a
    later fix would touch, and the docs then end the mark: 2 of 42 runs, neither worth the stop. It
    misses names without an extension, `Jenkinsfile` and `Dockerfile`. Run.
  - **3. `strike_met` can strike an action nobody did.** Where the operator declines one and the
    session clears it, the strike reads "the test phase ran on it: the operator: 'cannot today, go on
    without it'", and the close-out no longer shows it. Run.
  - **4. A decision's own options are printed and cannot be picked.** The ask offers the hold's three,
    and the skill has no line for an answer that names one of the entry's. Run.
  - **5. With no test phase the hold still stops on what is due before it**, and says that "the test
    phase checks each criterion as it is worded". None runs until W5. Run.
  - **6. `wrap-up.md` contradicts itself on a secret a later commit removed.** It stays unsettled in
    one line. In two others an entry that a commit resolved is struck, which lifts the hold. Read.

  **Advisory, the wrap-up:**

  - **7. The case AIWF-335 was ruled on is still left out.** In slice 084's two runs different tests
    were red, `quick-filters.spec.ts:203` and then `banner.spec.ts:187`. With a live run on the base
    green, the wrap-up is left out as it was, though its lists show no test red twice. The ruling's
    words and §2.4 are met, so the plan's line and the code would change together: a red in no two
    runs is nobody's. Run.
  - **8. The entry for a red the base has too is false for a sibling's red the operator accepted**: it
    says the full run "did not leave this red" and asks for a card. Run.
  - **9. A sibling's gate runs `test` alone.** §2.4 says lint, build and the tests. Older than W3. Read.
  - **10. The range handed as "what the slice changed there" holds origin's commits too** once origin
    was taken in, so the wrap-up can take another slice's file for one this slice touched. Run.
  - **11. The event of a left-out wrap-up says "none in this run"** where the run then stops on the
    entries it was to settle. Run.

  **Advisory, the docs and the sequence:**

  - **12. A stop inside the doc-writer's session leaves its uncommitted work to a phase added over the
    stop.** A new page goes into that phase's commit. An edited one stops the resume on git's own
    error. Run.
  - **13. The commits credited to a run of the doc phase are read off a range over the base**, which
    `run-loop.md` rules out (AIWF-285). In a shared sibling, the second run is told that another
    session's commit is the first run's. Run.
  - **14. A later phase whose only commits are those of its `Review:` ledger gets no run of the doc
    phase**, and is left out of one that another phase brings. §2.5: "for every phase that merges
    after its first run". Run.
  - **15. With no test phase, an origin that moved while the docs were written stops the run**, exit
    3, on git's rejected push. On `29feaab` the landing rebased and the run ended with exit 0. *Left by
    W3* does not name it. Run.
  - **16. A sibling that the doc-writer leaves dirty, or on a branch of its own, is not noticed**, and
    the edit is lost or goes into the next phase's commit. Older than W3. Run.
  - **17. A later run of the doc phase is told its files "carry that work and no other"**, where they
    hold the test agent's commits too. Run.
  - **18. `run_phase` stays `sweep` in the wait for the lease** after a full run made before the push,
    so a stop there is reported as "in the full test run". Run.

  **Advisory, the tests.** The counts hold: 21 removed, 18 new, 35 and 10 are right by `ast`, and the
  re-aimed ones are 160 in the two suites (162 with two in the store's). Every changed assert was
  read, and none was dropped for something the driver still does. Each removed test guarded code that
  is gone or has a successor, but for the one in 23. Of 109 rules broken one at a time, 96 turned a
  test red.

  - **19. `test_the_gate_after_a_fix_covers_the_paths_it_was_red_over` holds a rule no driver code
    applies any more**: its own helper passes `_red_doc_selection`, as the deleted loop did. W4's gate
    needs that rule and will find the test green without it.
  - **20. In a sibling with two components, stopping at the first red that the base has too breaks no
    test.** The second component's red, the wrap-up's own, then lands.
  - **21. The entry for such a red has three sides without a test**: it is written when the wrap-up is
    left out for another reason, the note of a suite of the same name in another repo does not stand
    for it, nor does a noted `test` for a `lint`.
  - **22. The way back of `verification.json` has three**: its commit before the wrap-up, without
    which an uncommitted criterion is lost, the commit of the wrap-up's wording before it is taken
    back, and the case where there was no file.
  - **23. Three guards have none**: no wrap-up into a repo with uncommitted changes, the dirty check at
    the docs' merge, and a held repo that does not keep `_settle_push` from the next one. The last was
    held by a removed test at the doc landing.
  - **24. Two tests assert that a sibling's gate gets no variables.** The wrap-up's now gets
    `DEV_FAILED_TESTS`; only the fixes pass's gets none.

  **Advisory, the prose:**

  - **25. Stale pointers:** "§ The doc gate over a selection" in `preflight.md` and `run-loop.md`,
    which has another name now, and "the doc phase below" in `run-loop.md`, which stands above.
  - **26. W3's changelog line leaves out two changes:** a wrap-up runs whenever an entry is live, where
    the table had to give it one, and `[doc_gate] selection` no longer covers the docs until W4.

  **For the later items**, beside *Left by W3*:

  - **W4**: `_measure_doc_red` measures less than §2.6, step 2, asks of it. It takes a `test` over a
    selection alone, holds it against the suite's latest full green, which a gate after the full run
    may have made, and says older only where a second run is green. The plan is owed a look right
    before the push and one before the loop ends (advisory 6 on W2's fixes).
    `test_with_no_test_phase_the_devlock_is_never_taken` pins what step 5 changes. `take_origin` is
    read as off without a lease and a test phase, so advisory 15 needs more than that switch. A
    test-fixer's commit from a full run made again after the docs is in no run of the doc phase unless
    a phase follows. Read.
  - **W5**: a precondition noted as met is not read again before a second test round, though the first
    may have used it up. Read.
  - **W7**: a run stopped in the docs on the old order dies on a `KeyError` at every resume, which the
    refusal of §3 covers. `test_run_header_says_what_the_wrap_up_did` feeds `doc_phase.writer`, which
    nothing writes any more.

  Beside these, met in fixing the findings:

  - **W4**: the wait for the lease is the third place that owes the plan a look (advisory 6 on W2's
    fixes). A `gate` ruling on one component of a sibling waives that sibling's whole gate in the
    wrap-up's stage, lint and build with it. The whole run that places a red nobody placed
    (`_place_red_whole`) is on the commit before the slice too, so a red that origin's commits brought
    counts as the slice's there as well.
  - **W5**: with no test phase, the hold's ask on a criterion worded right recommends going on because
    "the test phase fails it" (`owed._ask`), beside what advisory 5 names.

  **The calls the item reported.**

  - *Only `note --clears` releases an owed entry.* Right: a plain note may say the push carries it.
  - *A change to a file the entry names ends that mark, the docs' included.* Right for the wrap-up's
    note, but for advisory 2. Wrong for the operator's answer (blocking 8).
  - *"Fix it first" is a phase the run-slice session writes.* Right as the way to do it, but for
    blocking 6 and 9.
  - *A red the base has too leaves nothing out, unless a listed test fails only with the commits.*
    Right in its aim, since a leave-out would hold the push on every owed entry. The exception is too
    narrow (blocking 2), and the card request is wrong where the base moved (blocking 3).
  - *The driver strikes a precondition noted as met once the test phase ran on it.* Right but for
    advisory 3.
  - *`run_phase` gains `wrap-up` and `delivery`.* Right but for advisory 18.
  - *The seeded steps stand in the new order.* Right, in every run played.

  **W3 against this page.**

  - **The wrap-up on any live entry: neither has to change.** A stop's event alone does buy a session,
    as reported. But none of the 90 slices had only such entries in its report before the tail, so the
    rule costs nothing there, and §2.4 stays the simpler one.
  - **`_measure_doc_red` without a caller: this page changes, not the code.** W4 is the next item and
    needs it. §2.6, step 2, should say what it does not measure, as under *For the later items*.

  **What holds.** The order was played for a green run, a review's fix phase, a test finding, the test
  phase, the docs and the push each off, a sibling and a shared repo. A second pass repeats neither
  the full run nor the wrap-up. No commit was lost or doubled by a kill at each of 155 saves and around
  each of 40 git changes, but for what the findings above say. The run without the wrap-up's commits
  is live in every path, on the base, with the same command and the same selection. After a leave-out
  the store and the criteria are back, the branches stay and the run goes on. AIWF-322's wording is in
  the dispatch and in the generation bar's rider, from one constant. `severe` alone holds nothing up,
  and an amendment ends a mark. The driver pushes nothing with a test phase on, and the sessions are
  told who does.

  **What became of the findings.** Each one fixed has a test that was red before the fix, but where
  its line says otherwise.

  - **Blocking 1**: fixed. The wrap-up is handed no diff. Its dispatch names the files the slice
    changed in each repo, the redactor a diff it reads itself goes through, and every `Never print:`
    path to hold out of one.
  - **Blocking 2**: fixed. A test red in both runs with the commits leaves the wrap-up out, unless the
    run without them lists that very test. Where a run left no list, the phase gate's rules decide,
    and a run on the base that measured nothing shows nothing as the base's.
  - **Blocking 3**: fixed. A red of the base's on a commit the full test run was not made on gets no
    entry. That run is made again before the docs, over a stop too, and its red goes by §2.2.1. A
    command green there was a flake, and is entered as one.
  - **Blocking 4**: fixed. A shared repo is neither guarded nor watched, by the wrap-up or by the fixes
    pass. What another session commits or edits there stays, and is no reason to leave a wrap-up out.
  - **Blocking 5**: fixed. What is taken back is what the wrap-up wrote (`take_back.py`). In the store
    its signature tells. A criterion that was added stays, and one reworded goes back unless it was
    changed after the session ended. After a hard kill the driver cannot tell that, so every criterion
    worded otherwise goes back, each named in the log with the commit that holds what it replaced.
  - **Blocking 6**: fixed. The wrap-up notes the two entries `--unsettled`. For one that an unpushed
    commit holds, no fix is offered and the stop is recommended; for a criterion worded right, going
    on is. The mark outlives a wrap-up that is left out.
  - **Blocking 7**: fixed. The hold evaluates an owed action's check: it strikes the action where every
    check holds, and shows what failed where one does not.
  - **Blocking 8**: fixed. A change to a file ends the wrap-up's note alone. The operator's answer
    stands until the entry is amended.
  - **Blocking 9**: fixed. A phase's dispatch says when the wrap-up is over, and from then on its writer
    strikes what the phase resolved, or its reviewer where the writer left it open.
  - **Blocking 10**: fixed. A resume first finishes the review, the docs or the test round it stopped in, by
    its session or by the verdict it had written, and reads the plan for a phase to run after that. An
    added phase then has its own review, docs, hold and a fresh test round, and the hold no longer
    passes for any session.
  - **Advisory 1**: built as decided, in `wrap-up.md` alone, with no test. The list stays as AIWF-329
    rules it; an entry the wrap-up writes itself that is owed, it settles as it enters it.
  - **Advisory 2**: fixed. The files an entry names are read from its author's words, and a name with a
    capital and no extension is a file's.
  - **Advisory 3**: fixed. An action the operator went on without stays open.
  - **Advisory 4**: fixed. The ask says that an answer may name one of the entry's own options, and the
    phase carries that choice.
  - **Advisory 5**: W5's. One more text is with it now: with no test phase, the ask that recommends
    going on says that the test phase fails the criterion.
  - **Advisory 6**: fixed, wording alone, with no test. An entry an unpushed commit still holds is not
    struck as resolved, whoever made the later commit.
  - **Advisory 7**: built as decided, and §2.4 says it. A red that no test had twice is entered as a
    flake, and the commits stay.
  - **Advisory 8**: fixed. A red a driver ruling accepts is passed over in a sibling too, with no entry.
  - **Advisory 9**: fixed. A sibling's gate runs lint, build and test, the fixes pass's too.
  - **Advisory 10**: fixed. The files are those of the phases' landed ranges and of the commits the
    run's own rounds made.
  - **Advisory 11**: fixed. The event names the entries the run stops on.
  - **Advisory 12**: fixed by the same rule: an interrupted doc-writer finishes and lands first. Where its
    round left neither a session nor a verdict, what it had uncommitted is put aside, in a sibling
    too, since the fixes of the review below.
  - **Advisory 13**: fixed. The doc-writer's verdict lists its `commits`, as the test agent's does, and
    in the primary repo they are what the doc branch held.
  - **Advisory 14**: fixed. A later phase whose ledger gained a line gets a run of the doc phase, or is
    in the one another phase brings.
  - **Advisory 15**: fixed in W4. With no test phase the driver takes origin in before its push,
    whatever `take_origin` says, and an origin it cannot take in bails `blocked` with the reason.
  - **Advisory 18**: fixed in W4. A full run made for origin's commits puts `run_phase` back to
    `delivery` once it stands.
  - **Advisory 19**: fixed in W4. Delivery's gate applies the rule, and the test goes through that gate.
  - **Advisory 23, the third guard**: fixed in W4, which took `_settle_push`'s place. The test has the
    held repo first in the order.
  - **Advisory 16**: fixed. A sibling left dirty gets the commit nudge, and one still dirty, or off its
    base, stops the run before the docs land. So does a primary the writer left on a branch of its
    own, whose commits were lost with no word before.
  - **Advisory 17**: fixed. A later run is told that its files hold the slice's own commits since, too.
  - **Advisory 20, 21, 22, 24 and the first two guards of 23**: each rule has its test, seen red with
    the rule broken.
  - **Advisory 25**: fixed, wording alone. No other pointer to a heading `run-loop.md` lacks was found.
  - **Advisory 26**: fixed in the changelog line.

  **Review of W3's fixes** (`f743f52`, which holds the fixes of the review of W2's fixes too; read
  2026-12-24): 7 blocking findings, 32 advisory.

  There is no merge under it. The suite is green, 2,243 passed at `ad85f71`, and so is the linter.
  "Run" and "read" mean what they mean in the review of W2. Everything was played at `ad85f71`. The
  blocking cases, and advisory 1 to 28 where they have a script, were played again at `d255957`, with
  W4's fixes and W5 in: each still holds. Which rules have no test, advisory 29 to 32, was read off
  `ad85f71` alone. The scripts went with the fixes.

  Each of the eleven blocking findings is fixed for the case it names, and each has a test that goes red
  without the fix. The findings here are the cases beside those, and what the fixes opened:

  - **Covered whole**: the one on W2's fixes, and W3's 1, 4, 7 and 10. Putting back the clause that had the
    hold pass for a session turns no test red, since a resume takes that session first.
  - **Covered but for a case**: W3's 2 (blocking 2), 3 (advisory 2), 5 (blocking 3, advisory 15 to 18), 6
    (blocking 5, advisory 8), 8 (blocking 6) and 9 (blocking 7, advisory 10 and 14).
  - **Of the advisory ones called fixed**, five leave or open a case that counts: on W2's fixes, 1 (advisory
    4), 3 (blocking 1) and 4 (advisory 5); on W3, 12 (blocking 3) and 16 (blocking 4).

  **Blocking, a red called older than the slice** (`red_on_base`):

  - **Blocking 1. A red of the slice's own is noted as older, on a red of the base that the driver cannot
    tell from any other.** `red_on_base` answers `red` for the same red and for one that nothing tells
    apart. `placed_by_driver` takes both as `before_slice`. New with `_place_red_whole`.
    - Run, each with exit 0, no red phase and no question, where `28b7369` gave the red its phase. The
      suite prints nothing the driver reads, and is red on the commit before the slice for want of a
      checkout beside the repo: once the red shows only after the fixer's `clean` on another, once the
      fixer leaves no verdict. And blocking 2 of W2 again: `app` is older and noted, and a red lint's phase
      breaks another of its tests.
    - The entry says that the tests "fail, and did before this slice", and Delivery's gate passes the red as
      the very one the full run noted.
    - The driver reads nothing in a sample of `unittest`, `dotnet test`, `ctest`, `mvn` or `terraform test`:
      Pebble, PilotDeploy, PilotProjects, IntercomServer and others run those. PilotApp's tests list their
      names. Where it reads counts alone, "2 failed" here and "1 failed" there is one red to it.
    - `run-loop.md`: a red nobody placed is the slice's "so that none goes out unlooked at". The last case
      but one of `test_a_sweeps_red_nothing_placed_is_held_against_its_whole_suite_there` pins the wrong
      outcome.
  - **Blocking 2. The wrap-up's own breakage lands where the base's red names no test.** The same function
    compares the names only where both runs have some, so a run on the base that counted its tests and
    named no red is compared with nothing. Rare.
    - Run: a project lists nothing and its runner names its reds; `app` is red on its coverage bar alone,
      and noted; the wrap-up breaks `test_b` twice. The red is called the base's, Delivery passes it as
      noted, and the slice is pushed with `test_b` in no line of the report.
    - §2.4 leaves a wrap-up out over a test red in both runs with its commits. The rule is `main`'s
      (AIWF-340), and a phase gate has it too (read).

  **Blocking, a stop and its resume** (`run_loop.py`):

  - **Blocking 3. A resume throws away what a person did in a code repo over the stop, with no word.** A
    halt leaves each repo on the branch it had, for hours at a time. Rare, and all with exit 0.
    - Run, new with `_leave_doc_branch`: the halt falls before the doc-writer has a session. A commit made
      in the primary then stands on the doc branch, which is deleted. An edit is discarded as "what the
      interrupted writer left", though none ran. On `28b7369` the commit landed and the edit stopped the run.
    - Run, older: any stop from the wrap-up's branches to the end of its gate does the same in every repo it
      branched (`_wrap_up_clean_slate`), and the fixes pass to a commit. No log line names what went.
    - Run, older: a test-fixer that answers `issues` has a commit made by hand on `main` during its round
      reset away with its own. The log has the sha.
    - `run-loop.md`: "Taken back is what the wrap-up wrote, and nothing else", and for the docs "a commit
      made by hand" is rebased onto. A phase's branch is safe: a resume sets that work aside.
  - **Blocking 4. The check on the branch the doc-writer ended on stops runs that lack nothing, and lets
    the docs go at the resume.** `_doc_phase` compares the branch's name, once.
    - Run: the writer ends back on `main` with all of it on the doc branch, or detached at that branch's
      tip, or with it merged into `main`. Exit 3. `28b7369` landed each and went on.
    - Run: the writer ends on a branch of its own. Exit 3, and a plain resume lands the docs without what
      it committed there, exit 0. With the doc branch renamed, none of the docs land. This is the loss that
      W3's advisory 16 named.
    - `run-loop.md`: "The resume looks again, then lands the docs". That holds for the siblings alone.

  **Blocking, the hold** (`owed.py`, `take_back.py`):

  - **Blocking 5. A secret the wrap-up left to the operator goes out once the wrap-up is left out.** The
    mark `--unsettled push` outlives that, and what makes the entry owed does not. Rare: 3 of 81
    wrap-ups were left out.
    - Run: it relabels the entry `sensitive`, which the mark asks for first, and marks it. The leave-out puts
      the label back, so nothing is owed. Exit 0, no question.
    - Run: it finds the secret and enters it itself. The leave-out takes the entry away whole. The same.
    - §2.4: the hold "holds over a wrap-up that was left out too".
  - **Blocking 6. After a push, the hold asks what to do before the push about what is on origin.** Exit 4,
    with `Fix it first` recommended, since "what a push has sent out cannot be taken back". W3's blocking 8
    is fixed for the operator's own answer alone.
    - Run: a finding's phase changes a file named by an entry that the wrap-up had cleared. The same where
      a commit of another slice's, taken in with origin during the first round, changes it.
    - Run: the test agent enters a sensitive entry, and a commit of its own starts another round. R2: what
      that session enters "reaches the operator as written".
    - 9 of 81 slices had a finding's phase, and in 1 of them it changed a file a sensitive entry names.
  - **Blocking 7. A test-fixer's fix in Delivery stops the run over the entry it fixed.**
    - Run: an entry names a race in a test, and the wrap-up cleared it for the push. Delivery's gate goes
      red on that test, and the fixer mends and commits it. The commit ends the clearing, the hold is read
      again, and the run stops with exit 4 and `Fix it first`.
    - The fixer's dispatch names neither the report nor a strike, so nobody but the operator can settle it.
      A race is `sensitive`, and a race is what reaches that fixer.
    - §2.4 has a commit to a named file bring an entry back so that the wrap-up judges it again. Here none
      runs any more.

  **Advisory, the reds:**

  - **1. The full run made for a red of the base's is wider than it has to be.** `_wrap_up_decide` compares
    the commit alone. A suite noted since before the slice has everything run again to be noted again, in
    every slice with a fix phase, and a red build in one component runs the untouched one too. Run.
  - **2. A later phase's red is still entered as a flake where that phase merged in another repo**: a test of
    `app` that reads `../Sibling`. Delivery then stops on `red_question`. W3's blocking 3, one repo further.
    Run.
  - **3. A flake the full run noted can leave the wrap-up out, and the hold then stops the run.**
    `_wrap_up_red` does not read `noted_reds`. Run.
  - **4. "Fix once more" is dropped where another session's commit in a shared repo has the full run made
    again and it passes.** Exit 0 with no phase and no line. W4's blocking 5 was this in the gate. No
    shared code repo is known today. Run.
  - **5. A question that nobody saw counts as answered** after a hard kill between the bail's save and the
    exit: a red phase or a review's fix phase follows. The fix of advisory 4 on W2's fixes leaves that
    second. Run.
  - **6. In a repo where the slice landed nothing, a red nobody placed still buys a phase**, since no run on
    the commit before the slice is made there. Run.
  - **7. Two lines are false.** A red on another test of a noted suite is logged as "the one the full test
    run noted" and has no entry. "Full test run r2 … was green on it" is written where r2 passed over that
    command on an earlier green. Run.

  **Advisory, the hold:**

  - **8. A secret that no wrap-up judged is put with `Fix it first` twice.** The first answer funds a phase,
    whose writer notes, as its definition says, that an unpushed commit still holds it. The run stops
    again with the same recommendation. The ask does say "for one, stop the slice". Run.
  - **9. An agent's `--clears` passes for the operator's word**, and no later change ends it: `moved` knows
    the wrap-up's name and takes any other for theirs. Every role's dispatch prints the flag. Run.
  - **10. The strike of a phase after the wrap-up is checked by nobody.** One that names a commit that does
    not exist, over a file as it was, lifts the hold. The reviewer adds a missing strike and questions
    none. Run.
  - **11. The recommended stop names a push that nobody makes**, with `push.enabled = false` or the entry's
    repo under `## Push holds`. Run.
  - **12. What an ask or an event says is off in four cases.** After a leave-out, an entry the wrap-up had
    cleared is put with `Fix it first` above its own words that it is on origin. A second ask after a phase
    nobody struck for does not name the phase. A precondition noted as met is asked again once a file its
    text names changes. The left-out event says the run stops on an action that the hold then strikes. Run.
  - **13. The skill's `note` command is refused where the operator's words hold `file.py:12`**, and it has no
    strike for `Stop the slice` on an ask that offered the fix too. The first run, the second read.
  - **14. The strike's exception is wider for the writer and the reviewer than for the wrap-up**: "unless an
    unpushed commit still holds what it describes", with no word of a secret. Every defect of the slice
    stands in an unpushed commit. Read.

  **Advisory, what is taken back:**

  - **15. After a hard kill the operator's own rewording of a criterion goes back, and only `log.txt` says
    so.** See the calls. Run.
  - **16. A hand edit over the stop that breaks a file's JSON costs all that was written there over the
    stop.** The log says that the store is back, and no more. The commit before it has both. Run.
  - **17. A criterion that the wrap-up takes out stays out, and one it adds stays in**, neither logged. Run.
  - **18. Labels go back whole or not at all.** Where the wrap-up set `area` to plain and the operator set
    another label over the stop, the entry no longer holds the push. Run.
  - **19. The fixes pass** leaves a commit it made in a shared repo there, ungated, and cards its entry as not
    fixed; is told of neither the redactor nor a `Never print:` path; and cards a fix it had committed in
    the spec repo before a stop as not made. For W6. Run.
  - **20. An entry's id is given out twice after a restart**, and a kill between the left-out event and its
    outcome leaves that event behind a wrap-up that lands. Run, both older than W3's fixes.

  **Advisory, the resume and the docs:**

  - **21. A second stop before the resume gets back to the interrupted round forgets it.** `in_flight` leaves
    the disk with the next save. A version bail or a wait for the lease in between buys a fresh session,
    and a finished verdict is dropped with it, a reviewer's `issues` too. Older, but §3's last lines rest
    on it, and six past runs had such a pair of stops. Run.
  - **22. `watched` is taken at the first dispatch alone.** A repo that a phase added over the stop brings in
    is not looked at, dirty or off its base. Run.
  - **23. With the doc phase switched off over a stop**, the primary stays on the doc branch, Delivery gates
    that tree and pushes `main`, and docs that waited to land are dropped with no line. Run.
  - **24. A session taken up again is not told that the plan gained a phase.** A test agent that finds the
    same gap appends it once more, and spends a generation. Run.
  - **25. The later run of the docs may not touch a repo it is asked to bring up to date**, where the first
    run committed there and no later phase did. Run.
  - **26. A kill between a phase's merge and its record** leaves the review and the docs without its diff.
    They are told so. Older. Run.

  **Advisory, the tests.** By `ast`: 81 new, 3 gone, 34 changed under their own name. Each of the 81 can
  fail. Of the three that are gone, one went with its rule, one had its rule turned round by W3's blocking
  8, and one was re-aimed. Of 358 rules broken one at a time, 282 turned a test red, 16 changed nothing
  and 60 left every suite green.

  - **27. `test_a_test_red_only_with_the_wrap_ups_commits_leaves_it_out` lost half its rule.** It has a test
    red in the first run alone and never in the second alone. With `if test in lists[0]` gone from
    `_wrap_up_theirs`, the suite is green, and an old red beside a flake leaves the wrap-up out. Run.
  - **28. `test_a_phase_added_while_the_wrap_up_or_the_docs_are_made_runs_first` is hollow since W4.** With
    the look at the plan behind `_doc_phase` gone it is green, since Delivery has a look of its own, but
    behind the hold: a phase that settles an owed entry then comes too late, exit 4. Run.
  - **29. Four rules that keep a person's work have no test**: `_leave_doc_branch` acts on the doc branch
    alone; the fixes pass takes no criterion back; a landing leaves another's note; the fixes pass keeps an
    entry of its own that was ruled on. The first three run.
  - **30. The wrap-up's gate in a sibling**: an `accept` of another verb, an `accept` for the primary's
    component of that name, and a tool missing for `lint` can each let a red `test` land with every suite
    green. So can a run that timed out and listed something. Run.
  - **31. `_place_red_whole`** has no test for the names and the counts of a suite that lists none, nor for
    its repo and its commit in a sibling. Blocking 1's fix changes those lines. Run.
  - **32. Smaller rules with none**: an `accept` written over a stop spares its red the phase; of two rows red
    again, the one not asked about gets none; the loop of advisory 5 on W2's fixes, in a sibling; a kill
    between a red phase's section and its record; a check on an action due before the push. Run.

  **What the plan says of the tests in §8 holds**: every finding called fixed has a test that was red
  before, but where its line says otherwise. Seven more tests pass on `28b7369` than those lines name.
  Each is a guard, and goes red with its rule broken.

  **The calls the session reported.**

  - *A red the wrap-up's gate finds in the base has the full run made again before the docs.* Right beside R5
    and R6: they speak of what follows a green tree, and §2.2 has the run made "until green". Nothing buys
    it but such a red, it is made once, and a red phase it funds is reviewed. Two things against its width:
    advisory 1, and that Delivery's gate routes the same red by the same table since W4, so what it still
    buys is that the docs are written once.
  - *`--unsettled`, and then the stop or going on.* Right, but for blocking 5 and advisory 8 and 11.
  - *A phase after the wrap-up strikes what it resolves.* Right, but for advisory 10 and 14. A test-fixer
    needs a way too (blocking 7).
  - *A resume first finishes the review, the docs or the test round.* Right, and it never wedges: a round
    that cannot pass without the added phase stops once more, and the phase then runs. But for advisory 21
    and 24.
  - *A red nobody could place is run whole on the commit before the slice.* Right to measure before a phase
    is bought, and wrong in what it takes for an answer (blocking 1). It costs `kc project setup` and a
    suite, once a row in each full run. A suite that cannot start there leaves the red the slice's, where
    the driver can read that it did not. The run is held against origin's side of the slice's commits
    since W4.
  - *After a hard kill every criterion worded differently goes back.* Right as the safe side, but the telling
    is not: the slice is ruled on words the operator had changed, and nothing they read says so. It wants an
    event in the report, and §2.4's "what anyone else wrote there since stays" wants the exception, which
    `run-loop.md` has.
  - *A doc-writer on a branch of its own stops the run.* Right where that branch holds a commit the doc branch
    lacks, and in no other case (blocking 4).

  **What was left open: a killed doc-writer's uncommitted edits in a sibling. The fix item takes it, with
  blocking 3.**

  - **Where they end.** With a phase added in that sibling, in the phase's commit, gated and reviewed. With
    none, or one elsewhere, the next doc-writer is nudged to commit them, and they go out gated and not
    reviewed. In a shared repo they stay in the tree and are not pushed.
  - **What it costs**: at worst a half-written line of the docs on origin. No work of the slice's is lost and
    no run stops, but where origin changed the same file of a shared repo.
  - **The other way round is worse**: an edit a person makes in the sibling over the same stop is put to the
    writer as its own, and is committed and pushed. Run.
  - **A mark taken at the dispatch does not tell the two apart**: `watched` holds clean siblings alone
    already, and what is dirty later is either's. Nor need it. What stands on a branch or in a tree at a
    resume can be put aside under a name the log gives, before anything is reset, as a phase's is. That
    covers the primary, the wrap-up's repos and the sibling in one. Some 40 to 60 lines, and four tests.

  **Beside the review of W4**, whose findings are fixed since:

  - **Blocking 1 and the half of its advisory 14 that was left.** A third answer of `red_on_base`, that
    nothing tells the two apart, is what a row nobody placed needs: it is then the slice's, as on `28b7369`.
    Delivery's `_noted_again` was left to take such a red for the noted one, since asking each time would
    stop every such run. So the two callers want opposite things of that answer, and a phase gate its own
    reading: it calls a red older only after a second gate that is green.
  - **Blocking 7 and its advisory 22** ask that the hold is read again after a fixer's round. Both hold: what
    has to change is what the fixer's commit does to the entry, not the reading.
  - **Blocking 6 and its blocking 8.** Which commits of the slice's are on origin is on Delivery's record
    since those fixes, and is what the hold does not read.
  - **Blocking 3 and its blocking 2** want the same knowledge, which commits are the fixer's own. The build's
    fixer has it now.
  - **Advisory 21 and its blocking 7**: a failed rollout is held for in `delivery.py`. A test round that has no
    session on record is not to be taken up by `_finish_interrupted`, or W3's blocking 10 is back.

  **For the later items:**

  - **W6**: advisory 19, and the fixes pass's half of blocking 3. The store's taking back has a `left_out`
    switch that keeps what has an entry owed, which the fixes pass does not set. Its delivery calling the
    hold gets `let_out.py` with it. For blocking 3 the pass calls `put_aside.leave` where it cuts its
    branches anew, with what `put_aside.own` read as its session ended, and then `put_aside.report`.
  - **W7**: new to the readers are `unread`, an outcome of a run on the base; `noted` and `moved` in
    `base_reds`; `since` and `heads` on a full run made before the docs; `owed_passed`, `let_out` and
    `owed_asked` in the state, `added` and `removed` in `wrap_up`; and in the store `spent`, `cleared` and
    `labels` on a note, and the verb `unstrike`. Of the stops: `put_aside`;
    `own`, `clean` and `ended_on` in `doc_phase`, `own` per repo in `wrap_up`; `plan` and `behind` in
    `in_flight`, which an exit 3 can now leave set; and `landing` on a phase.
  - **W8**: this repo's `CLAUDE.md` lists neither `owed.py`, `take_back.py`, `let_out.py`,
    `put_aside.py`, `history_rewrite.py` nor `delivery.py` and the modules beside it.
    *Done*: `CLAUDE.md` names every module of the folder, those that later lines here name among them.
  - **E2**: a halt at the doc-writer's dispatch with a commit made by hand over it; a project whose tests
    name nothing and that has an old red suite; a wrap-up left out after it marked a secret; and a finding's
    phase after a push that the session made.
  - **AIWF-360**, older than this project and on `main`: a `Never print:` path that a phase without that line
    edits is printed in the slice review's diff.

  **What holds.** The order of the tail, over 6,271 runs stopped once and 780 stopped two or three times, at
  the saves, the git commands and the sessions of 18 scenarios, with real git: no commit of the run's was
  lost or doubled, no phase, criterion or entry added by hand was lost, each added phase was coded, reviewed,
  documented and tested, and no resume met the same error again but over a person's own change. The taking
  back was held against 3,000 random mixes of the wrap-up's writes and the operator's. All 654 cells of the
  wrap-up's three runs were judged by the real code: where a project lists its tests, no test red in both
  runs lands unless the base shows it. Some 840 random red runs, and 1,946 kills over ten more, let nothing
  out but by blocking 1. The redactor's command in the wrap-up's dispatch works as written. W2's blocking 1,
  3, 4 and 5 hold.

  **What became of the findings of the review of W3's fixes.** Each one fixed has a test that was red
  before the fix, but where its line says otherwise, and its replay shows the fault no more.

  - **Blocking 1**: fixed. `red_on_base` has a third answer, `unread`, for a red that nothing tells from
    the base's. It places nothing, so a red nobody placed is the slice's again. Delivery's gate and the
    wrap-up's still take it for the noted one, and a phase gate wants its second, green gate.
  - **Blocking 2**: fixed. Where one run names its reds and the other counted its tests and names none, it
    is another red, for a phase gate too.
  - **Blocking 3**: fixed, but for the fixes pass, which is W6's (`put_aside.py`). Before a branch is
    deleted, a base reset or a tree cleaned, what the round is not known to have left is kept: commits on a
    branch `aside/<slice>-<step>`, edits in the slice folder's `set-aside/`. One event of the report brings
    it to the operator. A commit made by hand on a branch where the round had made none lands with the
    slice.
  - **What was left open, the sibling**: closed with it. What stands uncommitted there at a resume is put
    aside, whoever left it, and no later writer is told of it.
  - **Blocking 4**: fixed. The run stops only for a commit that neither the doc branch nor the base has, and
    each resume stops on it again until one of them has it or its branch is gone (`ended_on`).
  - **Blocking 5**: fixed. A wrap-up that is left out leaves behind what has an entry owed: the relabel or
    the due date, and an entry of its own whole.
  - **Blocking 6**: fixed (`let_out.py`). What the hold let through is let out with the next push, the
    driver's or, read off origin, the session's or a person's. An amendment, or a note that an unpushed
    commit holds it, asks again.
  - **Blocking 7**: fixed. A test-fixer's commit ends no clearing, and is noted on the entry.
  - **Advisory 1**: fixed. No full run is made for a red the full run noted, and one that is made runs in
    the red's repo and in those that moved.
  - **Advisory 2**: fixed. A repo that moved counts, whichever it is.
  - **Advisory 3**: fixed. A test the full run noted is nobody's in the wrap-up's gate.
  - **Advisory 4**: fixed. The answer is acted on before a run that is owed for another session's commit in
    a shared repo.
  - **Advisory 5**: fixed. The resume puts a question that nobody was asked, and a kill right behind a
    review or behind the operator's answer loses no finding any more.
  - **Advisory 6**: left. A phase looks at a red that nobody placed, which is the safe side, and no short
    rule tells a red older by the tree from one a sibling's commit made.
  - **Advisory 7**: fixed. Such a red has an entry of its own, and the log names the run a green is of.
  - **Advisory 8 and 14**: fixed. A phase's writer and its reviewer mark with `--unsettled push` what no later
    commit takes back, a secret or a text that must not go out, in the same words as the wrap-up.
  - **Advisory 9**: fixed. Only the run-slice session's clearing, or one signed as the operator's, is their
    word.
  - **Advisory 10**: fixed. The reviewer reads the strikes of the phases it reviews and puts back one that
    does not hold (`unstrike`), and a strike on a commit that no repository has is refused.
  - **Advisory 11**: fixed. The ask says that the commits stay local, and why.
  - **Advisory 12**: fixed, all four.
  - **Advisory 13**: fixed. A note takes the operator's words as they are.
  - **Advisory 15**: fixed. An event has both wordings (§2.4).
  - **Advisory 16**: fixed. A file that does not read stops the resume, and nothing is put back over it.
  - **Advisory 17**: fixed. After a hard kill a criterion that came since stays, and the log says that nobody
    knows whose it is.
  - **Advisory 18**: fixed.
  - **Advisory 19**: W6's.
  - **Advisory 20**: fixed. The id that was given out twice is older than this project, on `main` too.
  - **Advisory 21**: fixed. `in_flight` stays on disk until its round is taken up or dropped on purpose.
  - **Advisory 22**: fixed. The repos are looked at as each session of the writer's starts. A shared code
    repo is still passed over, which is older than this project: AIWF-361.
  - **Advisory 23**: fixed. Docs that wait land, those of an interrupted writer are put aside, and the
    primary goes back to its base.
  - **Advisory 24**: fixed. The message that takes a session up names the phases the plan gained.
  - **Advisory 25**: fixed in the dispatch's words.
  - **Advisory 26**: fixed. A phase's range is on record before its merge (`landing`).
  - **Advisory 27, 30, 31 and 32**: each rule has its test, seen red with the rule broken.
  - **Advisory 28**: the test measures what it was there for again.
  - **Advisory 29**: each rule has its test. Breaking the first alone loses nothing any more.
- [x] **W4. Delivery.** §2.6, §3, §4. The module, the round and its record; the gate; the
  `before` checks; origin and the lease; push and follow in the plan's order; the red build; the
  three cases where the agent delivers; the contract's table in `project_config.py` and
  preflight; the plan's push order in `plan-template.md`, the plan-writer and the plan loop.

  **What became of the other lines left to it**, under *Left by W2*, *Left by W3* and *For the later
  items* of both reviews.
  - *A noted red met again by the gate*: known by its tests, on whatever commit, with no second entry
    (`_noted_again`). One test red now that was not then makes it another red.
  - *A red that origin's commits brought*: held against origin's side of the slice's commits once
    origin was taken in (`slice_starts`), in the full run, a red phase's gate, a red build and
    `_place_red_whole` alike. The dispatches that name the commit before the slice name that one.
  - *The commits to select from*: none are read off `gate_sweep`. Each suite selects from its own last
    full green, and one with none since the last full run, or in a repo that run never took in, runs
    whole.
  - *`_measure_doc_red`*: §2.6, step 2, says what it does not measure.
  - *A `gate` ruling on one component of a sibling*: it waives that component's `test` alone, in the
    wrap-up's gate and the fixes pass's there too.
  - *A test-fixer's commit that no run of the doc phase sees*: left so, and `run-loop.md` says it. A
    fixer's commit is mechanical, and a doc phase behind each would be another round of Delivery.
  - *`wrap_up.base_reds`*: nothing in Delivery reads it. Such a red is settled before the docs, and one
    that comes back is measured like any other.

  **Left by W4**, each for the item that owns it.
  - **W5**: the dispatch carries what Delivery has on record (`delivery.told`), as W4's fixes left it.
    Where the driver delivered: per repo the commit on origin, how what it started ended, that nobody
    waited for it where the repo names no `follow`, that another hand pushed it, what the wrapper came to
    or that a stop cut it short; and the repos not pushed yet after a failed rollout, whose criteria the
    session is told to rule `owed` to that push. Where the session delivers: why, the plan's order, and
    what is out already. In the first case it leaves out origin's lines, the holds and the push check's
    line, and no push check runs (`delivery.by_driver`). `test-agent.md` is unchanged: its rule 4 still
    speaks of its own rebase and push, and nothing there says when `owed` is the verdict for a repo not
    out yet. The lease is still kept over a findings re-entry; Delivery lets it go only where a round of
    its own goes back. A commit the session makes after a delivery goes out in another round, with another
    test round behind it (`delivery.owes`), so what the rider lets it fix in place now costs a build, and
    the third such round in a row stops the run. With no test phase, `- by hand` in the plan is a
    structure error, since no session would push. `_acceptance` puts on Delivery's record that a test
    round ended (`delivery.tested`), which the pushes held back by a failed rollout wait for: a new way
    into the test phase has to do the same.
  - **W6**: the fixes pass has its own gate and push still. `deliver` ends in the loop's terms, a red
    phase or a question, so the pass needs a way in that has neither. The reason `delivery_red` exists,
    as a decision with a phase among its options. `deliver` first acts on an answered question of its own
    (`_answered`), and leaves at once while a failed rollout waits for a test round (`_unlooked`), which
    the pass has none of.
  - **W7**: Delivery has no step in Pilot, so its minutes fall under none. Unknown to the readers are the
    history role `delivery-gate`, a test-fixer's record with a `delivery`, a red phase whose `sweep`
    is a name and not a number, a noted red of a build, whose `sweep` is one too, and the keys W4's fixes
    added: `heads` on a full run, `unsettled`, `behind` and `tested` in `delivery`, `by` and the outcome
    `red_accepted` on a push. So are those of the fixes of P1's review: `again` on a push, whose `asked` is a
    number now, and `heads` on the review's `question`.
  - **E1**: Pebble's stub commands get the variables of `project-contract.md` § Delivery, and its table gets
    `others`. A stub check that lets a hit out prints it on a line that begins `ACCEPTED`. A stub `follow` that finds the build red writes the names Pebble's own `test` statement takes.

  **Review of W4** (`cfcbe03`, read 2026-12-23): 10 blocking findings, 26 advisory.

  The suite is green, 2,243 passed, and so is the linter. "Run" and "read" mean what they mean in the
  review of W2. Every finding is W4's own.

  **P1 can build on the contract as it stands.** PilotApp's `docs/slice-delivery.md` (`4e7f3b2e`) was
  held against the code statement by statement. No blocking finding changes a key, a variable, an exit
  or the form of `## Push order`. Blocking 3, 9 and 10 are promises of it that the driver does not keep
  yet. What P1 has to know beside the two pages is under *For the later items*.

  **Blocking, a red build** (`delivery.py`):

  - **Blocking 1. A red build whose red phase commits nothing in that repo goes on as delivered.**
    `_build_red` closes the push's row once a phase is appended. The next round finds nothing ahead
    there, and nobody follows the build or asks again.
    - Run, twice: the phase finds no red here and changes no code, as its contract orders ("Where a
      red does not come for you, change no code for it"); and the fixer's `target` is the sibling, so
      the phase commits there. The whole loop ends with exit 0, one `follow` and no stop.
    - The test agent reads "its BUILD RED, accepted by the operator's ruling". There is no ruling.
    - §2.2.1 and C9: a row red again after its red phase is the operator's question.
  - **Blocking 2. A red build that nobody settled goes on unasked once any other repo's HEAD moved.**
    `_build_red` compares the heads of every swept repo, and takes any difference for the fixer's
    commit.
    - Run, twice, both `delivered` with the same "accepted" line: another session commits in a shared
      repo while the fixer works; and the run stops in the fixer's round, and Deploy's origin is taken
      in at the resume.
    - §2.6.1: a red that is noted "is the operator's question (`delivery_red`)".
  - **Blocking 3. After a test-fixer that answers `blocked`, the build is never followed again.** The row
    keeps the exit 1, so `_send` passes the command over.
    - Run: the operator puts right what blocked it, and the build is green by then. The resume spends a
      new fixer on the old log and bails `blocked` again, as each later one does. `blocked` is the
      likely answer for a build that failed on a registry or a node.
    - `project-contract.md` § Delivery: "After a red build somebody built again it follows the new one."
  - **Blocking 4. A red that only the build had is passed over by the next gate as the full run's.**
    `red_run.note` puts a build's red in `noted_reds` too, which `_noted_again` reads.
    - Run: T1 is green in the full run and red in the build, and the operator answers "Fix it in this
      slice". T1 is still red after the phase. The gate says "the full test run noted that very red" and
      the slice is pushed, and the build is red again.
    - §2.6, step 2: what holds nothing up is "a red the full run noted, on no test that was green then".

  **Blocking, the gate and origin:**

  - **Blocking 5. The operator's "Fix it in a phase" on a gate's red is dropped where the resume's gate
    passes.** `_gate_red` reads the answer only if it meets the red again.
    - Run, twice: a race the fixer placed `in_slice`, green on the resume's one run; and a red whose
      second run was green before the question was put, where the resume runs nothing at all. The slice
      is pushed with no red phase, and no line says so. Over the full test run the same answer gets its
      phase.
    - `run-slice/SKILL.md`: "the resume appends the phase".
  - **Blocking 6. A red on origin's commits has every suite run again, and may never be routed.** The run
    made again in one repo keeps the others' old commits, and `_full_run_owed` compares all of them with
    today's heads. The docs have always moved the primary's.
    - Run: Deploy is red once on origin's commits. With a docs commit in App, the loop's next pass runs
      every suite of both repos before anything looks at the red. That run is green, so there is no
      fixer, no note and no entry. Without the docs commit the test-fixer gets the red.
    - §2.6, step 4: "Every other repo's rows, commit and greens stand … A red there goes by §2.2.1."
  - **Blocking 7. A stop after a failed rollout sends the other repos out before anyone looked at it.** A
    resume goes through `_deliver` first, which opens a new round.
    - Run, three ways: the test agent answers `blocked`; Pilot's halt falls at that agent's dispatch, so
      no session has seen the failure at all; and a kill once the failed rollout is on record.
    - §2.6, step 7: Acceptance is dispatched "with that as its first fact, and the repos still to be
      pushed go out in a round after it".

  **Blocking, what the test phase's session is told** (`told`, `by_driver`):

  - **Blocking 8. A commit that reached origin by another way is never followed, and the session is told
    that every build was.** `_next` asks origin only about a push with no outcome, and a round with
    nothing left to push ends `delivered`, whoever pushed.
    - Run: three refusals stop the run, and the operator pushes by hand and resumes.
    - Run: origin conflicts, so the session rebases and pushes, and then answers `blocked` on its red
      build, or finds something whose phase commits elsewhere. The next round is the driver's.
    - Run: a plain `git push` loses its connection after the ref moved. Its exit is believed, where a
      wrapper's is not. Rare.
    - In each the next session reads that the driver "followed each build and rollout to its end" and
      that it is to make no wait. The repo is in no row, no push check runs, and the run ends with exit 0.
    - §2.6, step 6: the follow command "for that repo … waited on to its end".
  - **Blocking 9. The dispatch is false or silent in three more cases.** Its opening, "it pushed what the
    slice committed, and followed each build and rollout to its end", stands whatever the rows say.
    - Run: App's rollout failed and Deploy has not gone out. Deploy is in no row, so the session looks
      for the cause, and rules Deploy's criteria, without knowing that its commits are not out.
    - Run: a repo with no `follow` of its own is pushed and awaited by nobody, and the session is told to
      wait for nothing.
    - Run: neither `## Push order` nor `- by hand` and its reason is in any dispatch. They go into the
      log and the round's `why`. `plan-template.md` promises an order "which the session then follows",
      and the session is who pushes in every project with no `follow`. PilotApp's page counts on it for
      a slice delivered by hand: "its dispatch says so".
    - §2.7: the dispatch carries "how its build and rollout ended". *Left by W4* hands W5 this text as
      done.

  **Blocking, the project's commands:**

  - **Blocking 10. A command under `timeout` outlives the driver's stop, and pushes after it.** `_end`
    signals the process group of `sh`. `timeout` moves itself and its command into another.
    - Run: `timeout 5100 ./roll-check.py`, the form PilotApp's page gives, is stopped by the signal
      `run_loop.py stop` sends. It goes on, and pushes with the run stopped and the lease free. The same
      where the `timeout` is inside a script, and at the driver's own three hours.
    - Run: so does a child that ignores SIGTERM, since no SIGKILL follows once `sh` is gone.
    - `project-contract.md` § Delivery: "the driver ends it with every process it started".

  **Advisory, the delivery:**

  - **1. An origin that cannot be reached stops the run at the first try.** The fetch after a refused push
    raises before the second try and its minute's pause. Run.
  - **2. A driver killed alone leaves its wrapper running**, in a session of its own. Where origin moved
    over the stop, that wrapper pushed the `main` the resume had just rebased, with no gate, check, lease
    or follow. The container's death takes both, so it is rare. Run.
  - **3. In a shared repo with no lease, a commit made while a `before` check runs goes out with neither
    gate nor check**, and another session's uncommitted edit there buys a red phase. Run.
  - **4. `owes` has no cap.** A session that commits after each delivery gets a push, a build and another
    test round each time, 13 of 13 in the run made of it. Another session's commit in a shared repo
    does the same. Run.
  - **5. The gate comes before the full run that origin's commits owe.** Where a fix phase's start took
    origin in, a red of origin's meets the gate first, and a fixer's `before_slice` stops the run with
    `red_question`. Where Delivery took origin itself, the same red is noted. Run, the gate scripted.
  - **6. A phase added after the first push waits for a whole test session** over the unfinished plan. Run.
  - **7. With the test phase off, the lease is taken with nothing to push.** Run; the wait for it read.
  - **8. A hold added after that repo was pushed** leaves its row with no outcome, and the dispatch calls
    the repo both "on origin/main" and "held by the plan, not pushed". Run.

  **Advisory, the reds:**

  - **9. A build made again after `delivery_red` inherits the last red's fixer**, since the run's name is
    the round and the commit. Red on another test, one the driver measured as the slice's, it gets no
    fixer and no phase, and the document says "nothing measured makes it this slice's". Run.
  - **10. "Go on" over a build that listed no tests waives the whole repo's tests for the rest of the
    run**: the bullet is `- accept ../Deploy test`, and the option does not say so. A later red there
    passes the gate and the build. Run.
  - **11. One component that reads neither test variable spoils the rerun of a red build.** The listed
    test passes here, and the fixer is told that "the driver could run none of its failing tests here".
    PilotApp's collector and sidecar are such components. `project-contract.md` says that a project
    that reads neither loses nothing. Run.
  - **12. A suite that a `gate` ruling waives is run for a red build all the same**, and the entry says it
    failed "before this slice". Run.
  - **13. A red build in a repo with no kc manifest crashes the driver** on a `KeyError` in `red_run.py`,
    at every resume. Rare: every deploy repo looked at has one. Run.
  - **14. Two reds pass the gate on §2.6's words and against §2.2.1's.** A suite that had its red phase and
    is then measured older is accepted with no question. In a project whose runs name no test, one
    noted red covers every later red of that suite. Run.
  - **15. What is said of a red is false in some cases.** For a build that listed nothing: "the tests do
    not go red in this environment", though none ran, with the same build again recommended, and an
    entry that "App's tests fail". For listed tests that no component here has: "every test it listed
    passed", and "flaky". The gate's fixer reads both that a phase will take what it leaves and that the
    run stops. `delivery_red` says "The test-fixer did not settle it" of a shared repo, where none ran.
    Run.

  **Advisory, what is told and what the contract says:**

  - **16. Smaller false lines:** a push of docs that built nothing is "its build green and its rollout
    over"; after a stop inside the wrapper nothing says that the roll check was cut short; a resumed
    round of the session's no longer says what the driver had pushed; and `delivery_hold` says "Nothing
    of the slice has gone out from that repo" after that repo's first push. Run.
  - **17. A `follow` that crashes reads as a verdict.** An uncaught Python error exits 1, "the build is
    red", and a wrong argument or a shell's syntax error exits 2, "the rollout failed". A missing
    variable gave a fixer, then `delivery_red`. The contract does not warn of it. Run.
  - **18. A numbered `## Push order` is ignored with no error**, `1. ../PilotDeploy` among them, and the
    driver goes by path. `parse_order`'s docstring: "an order the driver missed is a push made too
    early". Run.
  - **19. With no test phase, preflight gives no `warning:` on migrations and leaves `devlock` out of its
    `--json`**, though the driver takes origin there. `run-loop.md` says that it warns. Run.
  - **20. What no doc says:** a wrapper past its three hours is ended and run again, twice; a repo with no
    `follow` is awaited by nobody; `[delivery]` is read once, at the driver's start, where
    `push.enabled` is read afresh. Read.
  - **21. Statements W4 made stale, or got wrong.** Read.
    - `run-loop.md`: "so no commit goes out unread", where a session rebases after the checks; "Each
      repo's push has every step before it made again", the hold and the plan among them; "unpushed
      until the test phase".
    - `runner-state.md`: `why` "for the last three" outcomes, where `kept` has none; `follow.exit` null
      after a `delivery_red` stop too; `red_question` without a gate's `lint`, `build` or shared suite.
    - `project-contract.md`: a red of a later phase shows "in the project's CI". `close-out.md`: only the
      push check notes a held repo. `project_config.py`: the doc gate is "the primary repo's gate".
    - `plan-template.md` offers `root` as a target, which resolves only where the manifest lists it.

  **Advisory, the tests:**

  - **22. Eight rules that guard a push can be broken with every suite green.** Run, each.
    - Any exit of a check but 0 holds the push: only 1 and the cap are tested, so 2 and 127 pass.
    - Every `before` command runs: no test names two.
    - The checks run again once the first push went out.
    - A red `lint` in the next repo's gate, once the first push went out, ends the round.
    - A sibling's gate runs in the sibling, and over the sibling's own components.
    - A noted red is of its own repo and component, in a project whose runs name no test.
    - The hold is read again after a red build's fixer.
  - **23. The measurement and the rulings are untested in a sibling as Delivery uses them.** With the
    second gate run sent to the primary repo, a sibling's red is called older and the slice goes out.
    With the rulings looked up for the primary, a sibling's count for nothing. Run.
  - **24. Two re-aimed tests lost what they were there for.** Run, both.
    - `test_the_gate_after_a_fix_covers_the_paths_it_was_red_over` no longer measures between its two
      gates. A measurement that forgets the red gate's paths passes it now, and failed the old one.
    - `test_a_config_broken_mid_run_bails_at_the_push_check_and_resumes` stops in Delivery and never
      reaches the push check. A check that goes by the config as it was passes it now, and failed the
      old one.
  - **25. No resume in `test_delivery.py` goes through `run()`, and none has one repo out and the next
    still owed.** So blocking 7 could not show. Untested stops are listed under *The stops*. Run.
  - **26. Some fifty more rules have no test.** Those with the most to lose: a base that origin has no
    branch of is owed its push; a commit left by a resumed test round has a round of its own; which of
    the commands a halt ends; `refused` is cleared by a push that went out; a sibling's wrapper gets the
    sibling as `DEV_PUSH_REPO`; `take_origin` works with no lease. Run, but for the second.

  **The tests W4 changed.** It removed none, by `ast`, and renamed three. 74 are new, 53 of them in
  `test_delivery.py`. Of 31 re-aimed ones, 16 follow a changed text or name, 8 grew or needed a fixture
  changed, and 7 had an assert dropped or turned round. Each turned assert is asked for by this page: origin
  taken again at a findings re-entry, the lease taken for the driver's own push, a run made again in the
  repos origin reached, and `take_origin` with no lease and no test phase. Two dropped too much (advisory
  24). What `_settle_push` guarded is held but for what 22 to 26 name. Of 243 rules broken one at a time,
  174 turned a test red, 7 breaks changed nothing, and 62 left every suite green.

  **The stops.** The real `run()` was resumed over real git repos, with bare origins and stub commands, from
  2,549 hard kills, at the saves, the git commands and the project's commands of 16 scenarios, and from
  516 interrupts, 646 halts and 220 runs stopped two or three times.
  - **No commit was pushed twice**, and none was lost.
  - **No commit the driver pushed went out unread** by the gate or by the checks, but for a wrapper that
    outlives its driver (blocking 10, advisory 2) and a shared repo with no lease (advisory 3). Where the
    session delivers, the checks do not read what it rebases or commits after them. PilotApp's page has
    the session read that itself, and the contract says nothing of it.
  - **Between a push and its follow** the resume follows the same commit, with a wrapper and with a plain
    push. The suite covers that with the wrapper, and in the halt of a `follow`.
  - **The suite covers** a stop in the wrapper before and after its push, the halt in a `follow`, a stop as
    a red build's fixer is dispatched, and the resume of each question and of each `blocked`.
  - **It does not cover** a stop around a plain `git push`, in a check, in origin's take and its full run, in
    the gate's fixer, between two repos, after a failed rollout, or in a round the session delivers.
  - The count of `follow` runs that could not tell is not kept over a resume, which costs one more run.

  **The calls the session reported.**

  - *A red build nobody settles stops for the operator (`delivery_red`).* Right: nothing is left to push
    that would start another. Blocking 1 and 2 go round it, and 3 never reaches it.
  - *After origin moves, the suites run again only in the repos it reached.* Right: a green already stood
    on its tree whatever the siblings hold. Blocking 6 undoes it where the run is red.
  - *A red lint or build at the gate gets a red phase.* Right. The gate runs again behind it, so a phase
    that changed nothing is caught and asked about.
  - *After a failed rollout, the repos not yet pushed wait for the round after Acceptance.* Right, and that
    round comes after a clean Acceptance. Blocking 7 breaks it at a stop, and blocking 9 hides it from the
    session. The plan's order has to put a cure in the deploy repo first, as PilotApp's does.
  - *A push that does not go out is tried three times.* Right, but for advisory 1. A roll that is under way
    can outlast the three, since a roll may take ten minutes, and the bail says what to do.
  - *A project command is ended after three hours.* Right as a cap for a hang, above PilotApp's 85 minutes.
    But blocking 10 leaves the command running. And the command is started again, so a hung `follow` holds
    the lease for six hours and a hung wrapper for nine, where another run gives up its wait after four
    (read).
  - *With no test phase, the driver always takes origin in and takes the lease.* Right: nobody else would.
    With advisory 7.

  **W4 against this page.** Each changed line was held against §9 and the rest.

  - **The three points asked for.** What `_measure_doc_red` does not measure is said right. The order of
    the pushes, with steps 2 to 5 before each, is what the code does but where blocking 7 breaks it. How
    a wrapper's push is told is right for the wrapper; a plain push goes by git's exit, which no line
    says (blocking 8).
  - **§2.6, the other lines.** The selection from the suite's last full green, the noted red, the second
    green run behind "older", the red phase for what has no fixer, the checks run again on a changed range,
    the full run in the repos origin reached, a row per push and the failed rollout: each holds beside §9.
    The code breaks three of them (blocking 4, 6 and 7). None overrules a ruling: R5 and R6 want fewer full
    runs, R9 wants every commit scanned, and C6 stops at a hit.
  - **§2.6.1, the noted red as a question**, holds beside §2.2.1 as its one exception, with its reason.
    **A line under it no longer holds**: "the round goes on from step 4". A fix changes the range, so the
    checks run again, and the code goes back to step 1.
  - **§2.6 step 4 and §4 make two older lines false.** §2.2 says that "Delivery by the driver needs that
    switch on", and §2.6.2 that every project but PilotApp has the session deliver. A project with no test
    phase has neither: its driver takes origin and pushes.
  - **§3 and §4** hold: the record, the table's keys, the variables, `take_origin` on its own. One line
    beside them does not: the plan loop does not validate the push order. `plan_loop.py` is unchanged, and
    `run_loop.py --dry-run` does it, at the plan-writer's own check and at the stage's GO.
  - **§8.** What became of the older lines is as it says, and so is *Left by W4*, but for the W5 line that
    blocking 9 quotes.

  **For the later items**, beside *Left by W4*:

  - **P1**, on the driver's side: a `follow` turns every failure it did not foresee into 3 or more
    (advisory 17). It leaves no list where a suite did not report, since a part is taken for the whole.
    `DEV_DELIVERY_DIR` is new for each run, and `tmp/roll` is wiped by the next check, so the wrapper copies
    it. A check a public repo owes needs that repo's own `[[delivery.repos]]` entry: a repo with none is
    pushed unscanned, where that page promises the scan "in every public repo the push reaches", and
    preflight refuses an entry whose clone is missing. Run.
  - **P1**, on its page: the image first needs no delivery by hand, since `- root` and then
    `- ../PilotDeploy` takes the pin commit in between. `track_build.py --deploy … HEAD` reads that one
    commit, so a docs commit on top of a chart commit ends the wait at once, and the command has to go over
    `DEV_PUSH_RANGE` (read). It has an exit 8 the table lacks. After a red build, "Build Now" on the same
    commit does not replace the red one for that tool, and a rebuild does. Jenkins names the tests
    `tests.a.test_b.TestC`, which is not the form `DEV_RERUN_TESTS` takes. The branch is behind PilotApp's
    `main`, where the roll, `roll-check.py`'s exits and the two test variables have changed: P1 merges it
    first.
  - **W5**: with the test phase off a failed rollout stops nothing. The next repo goes out at once, and the
    run ends with exit 0 and an empty report. Run. W4's fixes left it so: the wait for a test round
    (blocking 7) is for a project that has one.
  - **W6b**: a component whose `cwd` lies in a sibling runs with the repo that lists it, so a full run made
    for origin's commits in the sibling alone passes it over (AIWF-337). Read.
  - **W8**: `plan-loop.md` does not list `## Push order` among the plan's sections, and `plan-preparer.md`
    says that only the test phase pushes.
    *Done*: `plan-loop.md` lists it, and the preparer's line speaks of Delivery.
  - **E2**: a stop after a failed rollout, a red phase whose Target is another repo, a red phase that finds
    nothing to change, a push the operator makes by hand after three refusals, and a command under
    `timeout` that is stopped, beside §7's scenarios.

  **What holds.** Every manifest repo of the run is gated before its push, a fixer's commit again, and a
  repo the full run never took in whole. The lease is held over every push and follow, and free after every
  end, bail and halt. Origin was taken as it moved in one repo, in both, between two pushes and in the wait
  for the lease, with `kc project setup` after it. A conflict, and migrations on both sides, leave the round
  to the session, or stop the run where there is none. A red that origin brought is placed before the slice.
  `accept` and `gate` rulings cover one component of several. A project with no `[delivery]` table has its
  session push as before, with the push check behind it. Every refusal of the table, of preflight and of
  `## Push order` turned a test red when it was broken. A real `.aiworkflowrc` for PilotApp, PilotDeploy
  and PilotProjects loads.

  **What became of the findings.** Each one fixed has a test that was red before the fix, but where
  its line says otherwise.

  - **Blocking 1**: fixed. A commit whose build went red is followed again once nothing is left to push in
    its repo. Red again after its red phase, it is the operator's question (`delivery_red`). A fix that
    went into another repo is pushed first. Only a ruling reads as "accepted" (`red_accepted`).
  - **Blocking 2**: fixed. A build's red is settled by the test-fixer's own commit and by no other.
  - **Blocking 3**: fixed. After a `blocked` test-fixer the build is followed again, also where a resume
    finished that round.
  - **Blocking 4**: fixed. A red that only a build had is routed when the gate meets it, and its note does
    not take the place of the full run's.
  - **Blocking 5**: fixed. The answer is acted on before anything runs again. A commit made since has the
    gate decide.
  - **Blocking 6**: fixed. A full run made for origin's commits says where every repo stood as it was made
    (`heads`), so its red is routed at once, and the run after the fix is made in the same repos alone.
  - **Blocking 7**: fixed, in a project with a test phase. Nothing else is pushed until a test round has
    ended behind the failed rollout, over a stop, a halt and a kill.
  - **Blocking 8**: fixed. A repo seen ahead of its origin is owed a follow until one came to its end,
    whoever pushed it, and the dispatch says that it was not the driver. A plain push whose exit says it
    failed is looked up on origin.
  - **Blocking 9**: fixed. The dispatch says per repo what is on record, names the repos not out yet and
    those nobody waits for, and gives a session that delivers its reason and the plan's order.
  - **Blocking 10**: fixed, in a module of its own, `project_command.py`. What a command started is found
    in `/proc` by its session, its parents and its environment, asked to end and then made to.
  - **Advisory 1**: fixed. An origin that cannot be reached counts as a try, and is asked again.
  - **Advisory 2**: fixed. The next driver ends such a command as it starts.
  - **Advisory 3**: fixed. A base that moved since the gate is gated and checked first, and a red in a
    shared repo with uncommitted edits is run again on the commit alone.
  - **Advisory 4**: fixed. The third round in a row that carries only what the session committed stops the
    run, and another session's commit in a shared repo starts none.
  - **Advisory 5**: fixed. The full run that origin's commits owe comes before the gate.
  - **Advisory 6**: fixed for a phase gained by the round's last push. After a failed rollout the test
    phase still comes first, as blocking 7 asks.
  - **Advisory 7**: fixed, whether the project runs a test phase or not.
  - **Advisory 8**: fixed. That repo is followed to its end, and is not said to be held.
  - **Advisory 9**: fixed. A build followed again has a red, a name and a test-fixer's round of its own.
  - **Advisory 10**: fixed in the option's words. The ruling still covers the repo's tests for the rest of
    the run: a build that named no test gives it nothing narrower to name.
  - **Advisory 11 and 12**: fixed.
  - **Advisory 13**: fixed.
  - **Advisory 14**: the first half is fixed. A suite that had its red phase is asked about, older or not.
    The second is left: where runs name no test, nothing tells a new red from the noted one, and asking
    each time would stop every run of such a project whose full run noted a red.
  - **Advisory 15 and 16**: fixed. A build's listed tests count as passed here only where as many ran.
  - **Advisory 17**: the contract warns of it. The exits stay, since P1 is built on them.
  - **Advisory 18**: fixed, for `+` bullets too.
  - **Advisory 19**: fixed, by one rule both read (`ProjectConfig.takes_origin`).
  - **Advisory 20**: said, in `project-contract.md`. A command that hung to the cap is not started again.
  - **Advisory 21**: corrected, with no test.
  - **Advisory 22, 23, 24 and 25**: each rule has its test, seen red with the rule broken. The two re-aimed
    tests measure what they were there for again.
  - **Advisory 26**: a test each for the rules named there and for four more: the count of refused pushes
    starts over at a resume too, and a plain push over a base origin lacks carries all of it. The rest
    are left, since the review names these as the ones with the most to lose.
  - **Of the calls**: the hung `follow` that held the lease for six hours, and the wrapper for nine, now
    hold it for three.

  **Found by the review of P1**, in the driver, on `7805f3d` and again on `1bc8ff1`: two blocking findings
  and three advisory. The replays went with the fixes.

  - **Blocking 11. Acceptance is told of each repo's last push alone.** `told` keeps one row a repo.
    - Run: PilotApp's code goes out, the stage rolls and the wrapper exits 1, a read that failed outside the
      gap. Acceptance answers `blocked`, and what puts it right is a commit whose build skips its work. The
      next dispatch has that push alone, and its log ends "nothing rolled, no deployed check is owed". The
      push that rolled, its finding and its record of production are in no line. The same after a docs
      commit that mends a red `AaC/PilotApp`.
    - §2.7: "per repo the commit pushed and how its build and rollout ended, the wrapper's findings".
  - **Blocking 12. "Build it again" rolls the stage with no lease and no roll check.** The stop on
    `delivery_red` lets the lease go, and `run-slice/SKILL.md` has the build started before the resume.
    - Run, the rebuild a stub: another slice takes the lease, and the pins of the rebuild roll the stage under
      its Acceptance. No wrapper runs for a rebuild, so the session reads the red build's exit, "nothing
      rolled", beside a commit that is delivered. The overlap needs a second slice; the unwatched roll comes
      each time. Of the last ten builds of `main` that ran to their end, five were red.
    - §2.6, step 5, takes the lease before a push, for its roll and its checks. PilotApp's page: "two slices
      never push, roll and check `pilot-dev` at once", and "Every roll of a running pod is watched".
  - **Advisory 27. A repo that the table has no entry for is pushed with no scan, and no line says so**, in a
    project that names `before` commands for its others. Neither `--dry-run` nor preflight objects. Run. P1's
    blocking 7 is PilotApp's half.
  - **Advisory 28. `delivery_hold` has no words for a hit that is no secret.** It says that what was found has
    to come out of its commit. Run.
  - **Advisory 29. The test-fixer of a red build works under the lease**, up to an hour, where a red phase
    lets it go (C4). Run.

  **What became of them.** Each one fixed has tests that were red before the fix. The two replays were run
  again with PilotApp's own table and scripts, at `c3569a3a` and, with the stubs grown to what those ask by
  now, at `40d3ff76`.

  - **Blocking 11**: fixed. The dispatch gives every push of a repo, the last one first, each with its
    build's end, the wrapper's findings and the checks before it. One that an ended test round was handed is
    told as that, with its end alone. The replay reads "it is told", once its filter knows the line of an
    earlier push.
  - **Blocking 12**: fixed. `Build it again` has the driver push an empty commit on top of the red one, once
    a last look says that it is still red. A `blocked` test-fixer's build is started again the same way. In
    the replay, less its rebuild by hand, the roll comes after the other slice's acceptance, with a roll
    check that exits 0. The skill says to start no build by hand.
  - **Advisory 28**: fixed. The stop offers `Accept it` beside `Clear it`, and says what each is for. The
    driver passes no check over: the scan reads the answer in the document, as P1's fixes build it.
  - **Advisory 29**: fixed, for the gate's test-fixer behind a first push too.
  - **Advisory 27**: fixed. `[delivery]` has `others` (§4). PilotApp's line is in its table since its
    `40d3ff76`, the scan as origin has it. Run with the project's scan: a repo with no entry is held on a
    token in an unpushed commit, and goes out without one. Held, and answered `Accept it` in the driver's own
    document, it goes out where a person signed that, and is held again where Pilot's `agent` did.
  - **P1's advisory 19**: fixed. A `critical` stop offers `Take it out` (§2.3, `history_rewrite.py`). A ruling
    over a history nobody rewrote stops the run.

  **Found by the review of P1's fixes**, in the driver, on `6624163`: two blocking findings and two advisory. The
  next work item that changes the plugin's code gets them.

  - **Blocking 13. A slice's own commit can take the scan off the slice's push.** The driver reads
    `.aiworkflowrc` from the working tree as it starts, and every stop is followed by a new start.
    - Run: a commit that removes an entry's `before`, or makes it `["true"]`. The driver that began before it
      still holds the push. After a stop and a resume the push goes out, with a planted word in it that the
      check looks for, and no line says that nothing read it. An edit nobody committed does the same, since a
      resume does not look whether the tree is clean.
    - The scan would name such a commit as a hit, but it is the scan that is gone. In a slice of both repos,
      PilotDeploy's entry is out before PilotApp's scan names the change.
    - C6: "A scan hit is always a stop." R9: the driver "holds the push on a hit". P1's blocking 1 was the same
      hole through `ACCEPTED`. How often: only a slice that edits the table. In PilotApp a test in every gate's
      set is red on an entry without the scan, so there the slice has to change that test too.
    - **The way to take: the checks, `before` and `others`, as `origin` has them, read before each push; `push`
      and `follow` from the tree, as today.** The checks are all that C6 and R9 protect.
    - What that does to a slice that changes the table on purpose, played with a patched driver:
      - a check it adds runs from the next slice on, and one it takes off still runs over its own push;
      - a check it takes off *with its script* holds the push, exit 127, until the script is put back. So the
        script goes one slice later, which `project-contract.md` has to say;
      - a new `push` or `follow` holds at once, with its script;
      - a project's first table has none on `origin` to go by, so the tree's holds.
    - Stopping where the two tables differ would close it too. It asks the operator about every edit of the
      table, a `follow`'s option as much as a check, and needs an answer kept by content. In PilotApp a change
      of the scan's own line stops the run already.
    - **Fixed**, in a commit of its own behind W6's: the checks alone are held, as this says, but by the table
      on the commit before the slice and not by `origin`'s, and with the tree's own checks beside them. Under
      W6, *The hole in the scan*, is why, and what it does to a slice that changes the table.
  - **Blocking 14. The last push of a repo is told to the next test round as new, though a round has ruled on
    it.** `_told_repos` gives `had` to a repo's earlier pushes alone.
    - Run, with PilotApp's own table and scripts: PilotDeploy goes first and its rollout fails for want of the
      image. Round 1 rules the criterion `owed`, PilotApp goes out and rolls. Round 2's dispatch opens with
      "the rollout of PilotDeploy did not come through… It is a finding already, unless a repo not pushed yet
      cures it". No repo is left to push, and no line says that a round ruled on it.
    - Run: round 1 rules on PilotDeploy's wrapper exit 1, then a second commit goes out in PilotApp alone. Round 2
      is told the exit 1 as its own to rule on.
    - §2.7: "Of a push that a test round which ended was handed, it says that and how it ended." The second form
      comes in any second round that pushes one repo of two, and costs an entry twice. The first is rare, and
      can buy a phase and a delivery on a stage that is well.
  - **Advisory 30. Nobody but Acceptance is told of a hit that an answer let out.** The scan prints it as
    `ACCEPTED`, with the document and the words. An answer that is not the operator's (P1's fixes, advisory 2)
    would show to them if the driver entered each such line in the close-out report as an event.
  - **Advisory 31. The comment at `delivery.py:77`** still gives PilotApp's caps as 80 and 85 minutes. Read.

  **What became of 14, 30 and 31**, and of 13 again. Each fix has a test that was red before it.

  - **Blocking 13**: the replay holds the push in each of its cases on the branch's tip, nothing committed
    included. Nothing was left to fix.
  - **Blocking 14**: fixed. A repo's last push is told as an earlier one's is, with its end alone, where a
    test round that ended had it. A rollout that failed is looked at again by the driver once everything else
    is out, so the next dispatch opens with it only where it is still broken, and says which: that something
    to come may cure it, or that it was looked at again with nothing left. The replay's failed rollout reads
    "its rollout, which had failed, come through since". The three things that the review of W5 adds are
    covered: a phase in the other repo, the sentence itself, and a test that holds it.
  - **Advisory 30**: fixed. Each line of a check that begins `ACCEPTED` is entered once, as an event that
    comes to the operator as a risk, and `project-contract.md` asks the lines of a check. PilotApp's scan
    prints them already.
  - **Advisory 31**: fixed. The comment names no project's caps.

  The replays of 13 and 14 are gone with their fixes. The review's sweep, in `t5/w5-review/`, knows the lines that
  these fixes brought, for the rehearsal.

  **Found by the review of P1's last fixes**, in the driver, on `110621b`: five advisory findings, no blocking one. W7
  leaves each as it is.

  - **Advisory 32. The stop on a follow that could not tell quotes nothing of its output**: it names the log, and says
    "Put right what kept it from telling, then resume". So what a project's command says of a way out does not stand
    where the session reads the stop. It is the driver's half of blocking 1 of that review. Run.
  - **Advisory 33. What the wrapper finds in the fixes pass reaches nobody.** Run: it ends with 10, a site down for too
    long, the pass ends `landed` with 0, and the finding is in no line of the report, only in the log. In a run it is
    Acceptance's to rule on, and the pass has none.
  - **Advisory 34. A red in a repo's second job alone is told as "nothing says that the stage runs the slice"**
    (`delivery_red`), where the last line of PilotApp's follow says that it does. The operator sees that line only in
    the linked log. Rare: none of the 50 builds of `AaC/PilotApp` was red. Run.
  - **Advisory 35. After a kill of the driver alone the wrapper finishes its check, and the dispatch says that it was
    "cut short by a stop of the run"**, with no word of the log, which is complete. Run.
  - **Advisory 36. The table is read as the driver starts.** A run whose origin brings the project's first table
    delivers by its session, and the dispatch gives no reason. It matters once, at the release: under P1, *For the
    later items* of that review. Run.

  **What became of 32 to 36.** Each has a test that was red before its fix.

  - **Advisory 32**: fixed. The stop on a `follow` that could not tell quotes the end of its output, in a run and in
    the fixes pass, and so does the one on a wrapper that did not get its push out.
  - **Advisory 33**: fixed, as §2.8 has it: an event that the pass names at its end. One that a stop cut off has it too.
  - **Advisory 34**: fixed. The questions on a red build quote the end of what the follow said, and claim nothing of
    the stage.
  - **Advisory 35**: fixed. The dispatch says that a stop came while the command ran, and where its log and its files
    are.
  - **Advisory 36**: fixed, as §4 has it. The run takes the project's first table up as its file gains it.

  **Review of W4's fixes** (`1bc8ff1`, with the merge `6ad005d` under it; read 2026-12-24): 9 blocking
  findings, 21 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `1bc8ff1`, and the
  blocking cases again at `d255957`, with W5 in, and at `6624163`, the branch's tip as this was written,
  with the fixes of the reviews of P1 and of W3's fixes in. Each still holds there but where its line says
  otherwise. The scripts, with a README, are in the shared home, `.pilot-xfer/tail-redesign/t5/w5-review/`.
  The suite is green, 2,332 passed at `d255957`, and the linter at both.

  Every blocking finding of the review of W4 is fixed for the case it names. What is left is the cases
  beside those, and what the fixes opened:

  - **Covered whole**: 2, 3, 4, 5 and 10.
  - **Covered but for a case**: 1 (blocking 1, 5 and 6), 6 (advisory 1), 7 (blocking 4), 8 (blocking 1 to 3)
    and 9 (blocking 3).
  - **Of the advisory ones called fixed**: 2 (advisory 13), 4 (advisory 2), 15 (advisory 6) and 20 (advisory
    16) leave a case. The others do what they say.

  **Blocking, what is followed** (`delivery.py`):

  - **Blocking 1. After a failed rollout, a repo that is out and was not followed to its end is dropped, and
    the run ends with exit 0.** `owes` asks only for commits that origin lacks, and never reads `unsettled`,
    where the repo still stands.
    - Run, each with exit 0 and no question. App's rollout fails, the session answers `blocked`, and the
      operator pushes Deploy, the cure, by hand: no `follow`, and no line about Deploy in the dispatch.
      Another hand pushes Deploy while the session works: the same, and it was told "NOT PUSHED YET".
    - Run: App's build is red, its phase's fix is in Deploy, and Deploy's rollout fails. App's red build is
      never looked at again and nobody is asked. So blocking 1 of the review of W4 is still open there.
    - `run-loop.md`: "A commit whose build went red is never taken as delivered but by an `accept` ruling",
      and "A repo seen ahead of its origin is owed a follow until one has come to its end".
    - A push of the cure by hand is a natural answer to `blocked`. The rest is rare. It was so at `cfcbe03`,
      and W5 brings it to a project with no test phase.
  - **Blocking 2. A commit that reached origin before Delivery first saw its repo ahead is never followed.**
    `unsettled` is written in `_anything_owed`, behind the hold, the gate and the checks.
    - Run: a check holds App's push (`delivery_hold`), the operator pushes App by hand and resumes. The
      session reads "nothing was left to push", and that every wait is done. It is not told that the check
      failed. The same for a repo the plan held, pushed by hand before the hold is lifted, and for a shared
      repo whose commits another session's push carried out during the review.
    - §2.6, step 6: "What is followed is every commit of the slice's that reached origin, whoever pushed
      it".
    - A shared repo is pushed by others all the time. Its half counts only where such a repo has a `follow`.
  - **Blocking 3. The dispatch says "it was not the driver that pushed it" of the driver's own push.** New
    with these fixes. **Settled since by `59a1d5e`**, but for advisory 5.
    - Run: App went out by the wrapper, which exited 1, and its build is red. Then Deploy's origin
      conflicts, so the session delivers. The red, the wrapper's finding and both logs are in no line.
    - §2.7: the dispatch carries "how its build and rollout ended, the wrapper's findings".
  - **Blocking 4. After a failed rollout, a commit anywhere sends every other repo out before a session has
    looked.** `_unlooked` asks whether anything is new in any repo, and then opens an ordinary round.
    - Run, three repos: App's rollout fails and the run stops before a round has ruled. Someone commits a
      note in Site, or a phase that the operator added for something else merges. Deploy and Site both go
      out, then the session starts. App is not followed again.
    - §2.6, step 7: Acceptance comes first, "and the repos still to be pushed go out in a round after it".
    - It takes a stop there, something new after it, and a repo still to go out.

  **Blocking, a red build** (`delivery.py`):

  - **Blocking 5. A red build can end in a question that no answer ends, with the build green by then.** New
    with these fixes. A push still open with its red `follow` when another round starts is never followed
    again: `_send` goes by the old exit, and `_push_of` looks for the push in the open round alone.
    - Run, two ways: a kill while the red phase is written into the plan; and, with no kill, a phase of the
      operator's added over the `red_question`. `Fix once more` buys a phase and the same question each
      time, three times out of three.
    - Run: a halt at the test-fixer of the second of two red suites. The operator is told that the first "is
      red again" in a build that was followed once, and the second one's phase is dropped. One answer ends
      it.
    - `run-loop.md`: "Once nothing is left to push in its repo it is followed again".
    - Rare: each needs a stop or a phase at that moment.
  - **Blocking 6. A fix that went into another repo is not pushed first once the red repo has a commit of
    its own again**, which a docs commit is enough for. `_landed_since` counts phases from App's last push.
    A fix that the operator commits there counts at no time.
    - Run, with no stop: App's build is red and the phase fixes Deploy. The docs commit in App, App goes out
      without the fix, and is red again. No document names Deploy. After `Fix once more`, `delivery_red`
      comes back at every `Build it again`, with Deploy's fix never pushed.
    - `run-loop.md`: "that repo's push goes first, whatever the order says".
    - A fix in another repo is uncommon. The docs commit behind one is not.
  - **Blocking 7. The repo of the fix takes its other commits out with it, ahead of the plan's order.** See
    the calls.
    - Run: the plan has App first and then Deploy, whose chart needs App's image. App is red, and the fix is
      in Deploy. Deploy's push carries the slice's chart commit too, with no green build of App. The log
      does not say that the order was left.
    - `plan-template.md` has `## Push order` for a repo that "has to be on `origin`, or its build over,
      before another". `cfcbe03` sent it out too.

  **Blocking, the merge of AIWF-358.** Every hunk of `main`'s is carried, and no assert of a test was lost.
  Its rules hold in the phase gate, a red phase's gate and the slice review. They do not reach two places
  that `main` has in another shape:

  - **Blocking 8. Origin's commits go out with no full test run where a phase, or a hand, merged them after
    that run.** Only the driver's own take writes `origin_since`. The merge of a phase knows `landed.origin`
    and does not.
    - Run: Delivery cannot take a conflicting origin, so the session delivers, and its finding becomes a
      phase that merges it. The phase's gate selects by the slice's own work, as 0.10.187 has it, and
      Delivery's by what changed. A backend test that is red on the two together is on origin. `main` runs
      everything again there.
    - Run: with no test phase the run stops with "Bring each base onto its origin by hand, then resume".
      Whoever does that gets the same end.
    - `run-loop.md`: "The full test run has the suites whole on the two together". It was so at `cfcbe03`,
      and the merge brought that sentence. It comes each time that origin conflicts late.
  - **Blocking 9. Under a `root` that has no tests, a file at the root that changes after the full run is
    tested by nobody.** `root` takes the file, has nothing to run, and no other component's green falls.
    - Run: a fix phase in `backend` changes `lib.py`, which both suites read. The frontend is red on it, and
      it is on origin. Where the wrap-up makes that change, no suite runs at all. With `root` out of the
      manifest both are caught.
    - `run-loop.md`: "What the driver cannot attribute runs in full: … a file no component takes", and, of a
      phase gate, "A root that declares no tests gates every component". Likely in each repo of that shape,
      which is the one AIWF-358 was about. On `main` the sweep after the fix phase finds it.

  **AIWF-359 holds the third place**, on `main` too, and it is not filed again here: a red that origin
  brought through a phase's merge is measured as the slice's, the test-fixer is given origin's commits as
  its work, and the wrap-up is handed origin's files as the slice's. The card has it from reading. Run here:
  a red of origin's bought a red phase and then stopped on `red_question`, where the same red, taken in by
  the driver, is noted and the run goes on. And of the 15 files the wrap-up was handed, 12 were another
  slice's.

  **Advisory, the delivery:**

  - **1. Blocking 6 of the review of W4 is open where the full run never took one of the repos in.** A fix
    phase is the first to touch Deploy, origin moves in App, and a flake there shows once. The record made
    has no `heads`, so both repos run again, green, with no fixer, no note and no entry. The same where
    another session commits in a shared repo during that run. Run.
  - **2. The cap on commits behind a delivery counts no round whose rollout failed.** Twelve of twelve such
    sessions had their push and their round. Run. And a commit of the operator's in the run's own repo is
    counted, and told, as the session's (read).
  - **3. "Fix it in a phase" is still dropped by a commit in another, unshared repo**, with no log line.
    `run-loop.md` allows it: "a commit made since has the gate decide". Run.
  - **4. Another session's red build can become this slice's.** A shared repo holds their unpushed commit
    alone as a round starts, and they push it in the wait for the lease. The driver follows it, and a red
    one buys a red phase. New. No shared repo with a `follow` is known. Run.
  - **5. Of a push by another hand, two lines are off.** A commit the session rebased and pushed carries the
    exit and the log of the wrapper that ran on the commit before it. Where nobody ran the wrapper, no line
    says so. It is what `59a1d5e` leaves of blocking 3. Run.

  **Advisory, the reds:**

  - **6. A build's listed tests count as passed here where as many ran, and not where each did.** One test
    repeated five times, two that were skipped, or vitest's total with its skipped ones: each is "every test
    it listed passed here". Run.
  - **7. A second suite's red after another's phase gets no fixer and no phase.** The question credits it
    with the first one's phase and recommends another build, though it was measured as the slice's. Rare.
    Run.
  - **8. `Go on` promises too much where the manifest lists `root`**: any red test of the repo, where the
    ruling covers `root` alone. It errs on the safe side. Run.
  - **9. A hold that the plan gains after `delivery_red` ends the round as delivered over the red build.**
    Run, with no script kept.

  **Advisory, what is told and what the contract says:**

  - **10. `- by hand` in a project with no `follow` is in no dispatch**, nor is its reason. The session
    pushes there in any case, and loses why it was asked to. Run.
  - **11. A `## Push order` of prose alone gives no error**, "../Deploy, then app", and the driver goes by
    path. Run.
  - **12. With `push.enabled = false` and a test phase, the dispatch says "Pushing is this phase's,
    production included".** `run-loop.md` has that switch turn off the session's pushes too. Older, on
    `main` as well. Run.

  **Advisory, the project's commands** (`project_command.py`, the same at `d255957`):

  - **13. A resume can leave a killed driver's wrapper running.** `finish_open_round` comes behind `kc
    project setup` in each repo and behind the checks a start makes. The wrapper pushed during the setup,
    with the lease free, and once with the run stopped on `missing_tools`. It needs a driver that was killed
    alone. Run.
  - **14. A SIGINT as a command starts leaves it running**: `Popen` stands before the `try`. The window is
    some 5 ms, and the sweep of the stops hit it four times. Run.
  - **15. What a wrapper has to know and no doc says.** What a command left in the background is ended at
    its own exit, so the last line of `exec > >(tee …)` is lost now and then (older). Whatever a `trap`
    starts to clean up is ended too, and a bash script whose trap does not exit goes on to its next line: 15
    of 24 such stops got a local `git push` out. A process on another machine, by `kubectl exec` or ssh, is
    out of reach. Run, but for the last.
  - **16. `project-contract.md`: a command that hung "is ended, and the run stops"** is false for a wrapper
    that hung once its push was out. The run goes on to the `follow`, which is right. A process that cannot
    be ended is left with no word. The first run, the second read.

  **Advisory, the merge:**

  - **17. The driver's take of origin loses what a phase put into its merge commit.** `git rebase` drops the
    merge: a mend made in it is gone with no word, and the slice is delivered without it. A conflict it
    resolved is back, and leaves the round to the session. `main` does the same, so it is AIWF-363, and not
    this project's. Rare. Run.

  **Advisory, the tests:**

  - **18. Advisory 15 of the review of W4 can go back in four places with every suite green**: what the
    gate's fixer is told of its red, "every test it listed passed here" of a build that listed none, and the
    consequence and the card of a noted build. Its line names no exception. Run.
  - **19. `test_a_phase_or_a_commit_since_a_failed_rollout_is_an_answer_to_it` holds one of its two rules.**
    Its phase makes a commit in App, which the other rule takes. With the phase's rule gone, all 631 tests
    that reach it are green. Run.
  - **20. `test_the_exit_and_the_output_are_kept` cannot fail on "reads no input"** under pytest, which
    gives an empty input itself. Run.
  - **21. Rules with no test**, the worst first. Each works as it stands, and each was broken with every test
    that reaches it green, but for the guard of the last line, which was read. `w4tests/results.tsv` has the
    others. What a run loses, played but for the lease:
    - commits in a shared repo that a failed rollout held back never go out, and the run ends clean
      (`_slices`); another session's commit there sends the other repos out behind one (`_unlooked`);
    - a ruling on one suite accepts a red build that named no test (`_build_accepted`);
    - a push is followed with no lease after a resume (`_anything_owed`);
    - a red in the run's own repo passes for another session's edit (`_green_on_commit`);
    - a repo the plan holds is never reported after a failed rollout (`_failed`);
    - one byte that is no text in a check's output ends the driver in an error, and not in `delivery_hold`
      (`_tail`);
    - the components under a `root` with no tests run whole and not over the selection, which AIWF-358
      brought;
    - **a command with no folder has every process of the pod ended** (`bool(folder)` in
      `project_command.run`). Delivery gives a folder each time. A break of that guard, played in this
      review, did end everything in the pod, and the test for it wants a `_send` that signals nothing.

  **The tests these fixes changed.** By `ast`: 69 new, 19 changed, none gone. None of the 19 lost what it
  was there for, and the two of advisory 24 of the review of W4 hold it again. Every finding called fixed
  has a test that is red without its fix, as the page says, but not each rule of a fix has one: of 142 rules
  put back one at a time, 108 turned a test red. All of advisory 22, 23 and 26 did. Of 221 more of the
  rewritten code, 134 did, and some of the other 87 change nothing that shows. What stayed green was broken
  again at `d255957`, 111 of them, and stays green.

  **The calls the session reported.**

  - *A test session that leaves commits behind three deliveries in a row stops the run.* Right, and so is
    the count: two rounds go out, a phase or the stop starts it over, and another stop does not. An honest
    session hits it only by committing after each of three deliveries, which W5's dispatch forbids. The
    question names the repo and the price, and the resume goes on. But for advisory 2.
  - *A command that hangs to the three-hour cap is not started again.* Right: a second would hold the lease
    as long. The resume starts it once more, after somebody looked.
  - *A red build's fix in another repo is pushed first, whatever the plan's order.* Wrong as built (blocking
    6 and 7). It is harmless where that repo holds the fix alone. Where it holds more, the order is there
    for just this, and asking first costs no stop more: that push starts no build of the red repo, so the
    question came either way at this commit.
  - *After a failed rollout, a phase or commit made since goes out before the test round.* Right for the
    repo that has it, since a cure has to go out to be one. Wrong for every other repo (blocking 4).
  - *A suite that had its red phase goes to the operator, even if its red measures as older.* Right by
    §2.2.1. §2.6, step 2, has no such exception and wants one. The question is put wrongly: "older" takes a
    second run that is green, and it opens with "fails on the slice's tree" and recommends one more phase.
    It spends a test-fixer's round first, and enters nothing in the report. Run.
  - *The session rules criteria that need an unpushed repo as `owed`.* Right, and §2.7 says it. At this
    commit the verdict check refused the word it had asked for, and the run stopped `unverified`. W5 put
    that right.

  **What was not proven.**

  - **The wait for the lease that a red ends.** The session's reading is half right. With the rule broken, a
    flake is caught by the loop's next pass. A steady red meets the gate first, which spends a fixer and
    stops on `red_question`, where the rule has the full run's fixer look and the run goes on. Nothing red
    goes out either way. Run, and the script can become the test.
  - **The replay that was stopped.** Its list of 20 breaks is nowhere. The 142 rules of the fixes were put
    back one at a time in its place. The worst of the 34 that no test saw are in advisory 18, 19 and 21.

  **Left on purpose.**

  - **The second half of advisory 14** of the review of W4. Defensible for a runner that the driver cannot
    read. Its ground, "nothing tells a new red from the noted one", was not true where the noted red named
    no test, a coverage bar, and the gate's red names one: that was pushed as the very same. Run. `b260681`
    settled that half.
  - **The untested rules that advisory 26 does not name.** None would have been blocking. The second and the
    fifth line of advisory 21 are worth a test each.

  **The stops.** The real `run()` was resumed over real git repos with bare origins and stub commands, at
  `d255957`: 8,148 runs stopped once in 40 scenarios, 5,528 by a hard kill, 896 by the halt and 1,724 by an
  interrupt; 485 more with somebody else pushing over the stop, and 435 stopped two or three times. No
  commit was pushed twice or lost. None that the driver pushed went out unread by the gate or by a check. No
  criterion stayed `owed`. The lease was held over each push, follow and session and free at each end, but
  for a wrapper that outlived its driver (advisory 13). What did not hold is in blocking 1, 2, 5 and 6. A
  driver killed inside its own `git rebase` leaves it standing, as before. One stop in eight costs one more
  `follow`, and one in 24 one more session. No scenario had a shared or a held repo, or a delivery by hand.

  **For the later items**: **E2** wants a push by hand of each kind (blocking 1 and 2), a fix in another
  repo with a docs commit behind it, and an origin that conflicts late.

  **What holds.** Origin's take in one repo, in both and twice, with and without the lease and the test
  phase: 32 plays. Two suites red at the gate, each answered by a phase, `accept` or `gate`: all nine pairs.
  What a command started is ended in every form played but `env -i` behind a double fork: under `timeout`,
  with `setsid`, reparented, stopped, and in the `python` container behind `cexec`. No other slice's
  command, no second driver's and no reused pid was touched. Numbered and `+` lists are errors in 19 forms,
  and preflight's warning and `--json` agree in eight configs. A plain root with no tests has each component
  gated by its own command, its greens and reds under the component's name.

  **What became of the findings of the review of W4's fixes.** Each one fixed has a test that was red before
  the fix, but where its line says otherwise. Every case was played on the branch's tip, `b273e75`, first, and
  its replay again after. A replay written for the old end stops on the session it has too few of, since the
  run now goes on to follow what it dropped.

  *What is followed*:
  - **Blocking 1**: fixed. `owes` reads `unsettled`: the run does not end while a commit of the slice's is out
    and was not followed to its end, and the session is told of it as not delivered yet. After a failed
    rollout a push of the cure by hand is followed before the session starts, and App's red build after it.
  - **Blocking 2**: fixed. A repo is on record as owed a follow from when a phase, the wrap-up or the docs land
    a commit there, and again before the hold in each pass (`delivery.note`). So a push by hand over a
    check's stop is followed, that of a repo the plan holds, and one that another session's push carried out
    of a shared repo during the review.
  - **Blocking 3**: settled by `59a1d5e`, and its rest by advisory 5.
  - **Blocking 4**: fixed. The round goes by who has an answer: a repo with a commit that was not there as the
    rollout failed, or with a push somebody made since, goes out alone. Then the failed rollout is looked at
    again, and the others go out only where it came through. A phase that committed nothing is no answer.

  *A red build*:
  - **Blocking 5**: fixed. A push whose round is over is followed afresh, as one of the round that stands open,
    so no question goes by an old exit. A second suite's phase goes on record as its test-fixer's round is
    finished on the resume.
  - **Blocking 6**: fixed. The fix goes first whatever the red repo has of its own to push, and one that
    somebody commits by hand counts.
  - **Blocking 7**: fixed, as §2.6.1 has it now. The driver asks where the plan's order puts the red repo
    ahead and the other holds commits that were unpushed before the red. The log says when the order is left.

  *The merge of AIWF-358*:
  - **Blocking 8**: fixed, for a phase's merge, a hand's and a session's rebase. The full test run is made again
    in that repo, not in a shared one.
  - **Blocking 9**: fixed, for a `test`. A `lint` and a `build` of the components still stand across a file of
    root's: a page of docs would have every one of them run at each delivery.

  *Advisory*:
  - 1, both ways, 2, 4 to 14 and 16: fixed. 3 has its log line, and the answer is dropped as `run-loop.md` says.
    15 is in `project-contract.md`, each thing played but the process on another machine. For 6 a run counts
    what it passed, and more passes than tests listed say nothing. For 7 a suite with no phase yet has its
    fixer and its phase. For 9 the question comes again and says that the hold is in the way. 13 is ended before
    the resume checks or installs anything.
  - 17 is AIWF-363's, and what AIWF-359 has is left to it.
  - 18 to 21: each rule named there has a test, seen red with the rule broken, but the phase's half of 19: that
    rule is gone, since commits alone answer a failed rollout now. Two of the rules of 21 were found broken by
    the new code as their tests were written, and are fixed with a test each: the empty commit of `Build it
    again` was taken for another session's in a shared repo, and a `fail` that the nudge corrected to `owed` was
    not held against the next round.
  - *The call on a suite that had its red phase*: §2.6, step 2, has the exception. The question says that the
    red is older and passed on a second run, recommends going on, and the entry with its card is written.

  **The tests of these fixes**, W5's and those of the tests on four workers among them: by `ast` 50 new, 31
  changed, none gone. 2,575 pass on four workers.

  **The stops, after these fixes.** The review's sweep stopped the real `run()` once at 907 points in 19 runs of
  its scenarios, over real git, and resumed it. No commit was pushed twice or lost, and no run ended over a
  commit of the slice's that nobody had followed to its end. What differed from the unstopped run the driver
  did before these fixes too, played at `b273e75`: an entry on work put aside after a kill in a test-fixer's round, a `plan.md` left
  staged by an interrupt inside `git add`, and one more run of the docs, once in 220 points, for a phase that
  committed nothing and was killed between two saves of its merge. The rest is a push by hand that made a stop
  needless, a line of the dispatch that the sweep has no pattern for, or one that blocking 14 took out of it.

  **Review of the driver's fixes** (`59a1d5e`, `3a154a3`, `b260681` and the words of `d6ebaab`; read
  2026-12-24): 16 blocking findings, 27 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `b273e75`, and each blocking case
  again at `a66031b`, the branch's tip as this was written, with the fixes of the reviews of W4's fixes and of W5 and
  with W6b in: each still holds there, and so do the advisory ones that were played there, but for 4. The scripts are
  beside those of the review of W6, in the shared home, `.pilot-xfer/tail-redesign/t6/w6-review/`.

  **Each fix against its finding.** Each finding called fixed has a test that is red without its fix, but where a
  line below says otherwise.

  | Finding | Covered |
  |---|---|
  | P1's review, blocking 11 | but for a push the driver did not make (blocking 6). Blocking 14 is fixed since |
  | blocking 12 | but for two red builds in two repos (blocking 5) |
  | advisory 19, `Take it out` | but for blocking 1 to 4 |
  | advisory 27, `others` | where the driver delivers, and not where the session does (blocking 7) |
  | advisory 28 | whole: each option is true for the four ways a check ends, and none of eight ways past one got a push out |
  | advisory 29 | for the fixer whole; the gate's measuring still holds the lease (advisory 6) |
  | W3's fixes, blocking 1 | in the full run, where it opened blocking 14 |
  | blocking 2 | whole, both ways round, but for a runner that names only some of its reds (advisory 15) |
  | blocking 3 | but for a session that is given the edit as its own (blocking 15 and 16), and advisory 19. The fixes pass is under W6, blocking 4 |
  | blocking 4 | but for advisory 20 |
  | the sibling that was left open | for a writer dispatched afresh, and not for one taken up again (blocking 16) |
  | blocking 5 | but for a find that the wrap-up also fixed (blocking 11), and a stop before the leave-out (advisory 11) |
  | blocking 6 | for one repo. With two it opened blocking 8 to 10 |
  | blocking 7 | on the base, and not behind a phase's gate (blocking 12) |
  | advisory 1 | for a red known by its tests. For one the driver cannot read it goes too far (blocking 13) |
  | advisory 2, 4, 9, 11, 12, 13 and 14 | whole |
  | advisory 3, 5, 7, 8 and 10 | but for advisory 14, advisory 16 and 17, advisory 14, blocking 10, and advisory 9 and 10 below, in that order |
  | advisory 6, left | nothing goes out by it. The phase it buys can end the run on its gate where a question would do |
  | advisory 15 | the event is there, in the record alone (advisory 22) |
  | advisory 16 to 18, 20, 21 and 26 | whole: 26 double stops with one writer each, and 38 kills around a phase's merge |
  | advisory 22 to 25 | by their tests, and 25 in words. Not played further |
  | advisory 27 to 32 | each rule that was broken again turned its test red |

  **Blocking, `Take it out`** (`59a1d5e`, `history_rewrite.py` and its callers). Done by the book, over 13 ways of
  rewriting, the text reached neither origin nor the docs, and 65 stops of the resume ended as the unstopped run
  did. What has the text go out, or leaves the run standing, is beside that:

  - **Blocking 1. "Take F1 out, and go on with the rest" is neither followed nor checked.** `_proceed_ruled` is asked
    first and answers the question, so `_rewrite_ruled` never runs.
    - Run, with `rewrite R1 F1` and `proceed R1` in the plan and the history rewritten: the doc-writer is handed the
      old diff with the text in it, and the report lists F1 as unresolved. Exit 0.
    - Run, the same two bullets with nothing rewritten, in a project with no check before a push: exit 0, and the
      text is on origin.
    - `run-loop.md`: "so that the doc phase is not handed the old diff with the text in it", and "a ruling over
      bases that all still hold what the review read stops the run". It comes with any answer that mixes the two.
  - **Blocking 2. A phase that the operator adds with the answer goes out unreviewed.** "Take the key out, and add a
    phase that reads it from the environment."
    - Run: P4 runs, the answer closes the cycle, and the run goes on to the wrap-up. Exit 0, P4 on origin,
      `reviewed` 1, 2 and 3 of four. With another finding left to fix it is reviewed. `Go on` did the same before
      these commits.
    - `run-loop.md`: "an operator's edit — gets a cycle of its own at the next tail, from round 1".
  - **Blocking 3. A `Never print:` path reaches the doc-writer once its phase's range goes off the record.**
    `_doc_never_print` reads the phases that have a range. Rare.
    - Run: P1's first commit is dropped, and P3 touched the same file. And with nothing dropped: the driver took
      origin in before the first full run, so P1's range names old commits, and a take-out in a later round puts
      P1's and P3's ranges off the record, both of them pushed by then.
    - `run-loop.md`: "every `Never print:` path of a phase that landed in a repo held out of each section".
  - **Blocking 4. A commit on record that git cannot read ends every resume with exit 3.** Rare.
    - Run: a test-fixer had reported a commit that its repo does not have; and the session cleared the old commits
      out of the clone (`git gc --prune=now`), which is a careful thing to do with a secret. Three resumes of three
      end with `protocol_failure`. The way out is to put `proceed` in the ruling's place, which no page says.
    - `_record_commits` has such a record be "never a field the run turns on".

  **Blocking, the delivery** (`59a1d5e`, `3a154a3`, `delivery.py`):

  - **Blocking 5. `Build it again` for one repo is dropped where another repo's red build comes first in the order,
    and that answer never ends the run.** Rare: two red builds, the first one waiting on the second.
    - Run: App's build is red, and its phase's fix is in Deploy, whose own build is red too. Asked about Deploy, the
      operator answers `Build it again`. The resume looks at App first and asks about App. Deploy is never built
      again, and each further answer pushes one more empty commit in App: five of them in six starts. On the commit
      before, with the build started by hand, the third start delivered it. Another phase in Deploy ends it.
    - `run-loop.md`: "The driver has it built again … at the operator's word".
  - **Blocking 6. A push that the driver did not make is in no line of the dispatch once a later commit goes out on
    top of it.** What is left of P1's blocking 11.
    - Run: origin conflicts, so the session pushes App, which rolls the stage, and answers `blocked`. A docs commit
      over the stop goes out behind it. The next dispatch has that commit alone, and not the note that the stage
      "came with all of a repo's pushes". The same after three refusals, where the operator pushes by hand. With the
      driver's own push in that place both lines are there.
    - `run-loop.md`: "each push of the slice's, the last one first: its commit, who pushed it where that was not the
      driver". Rare.
  - **Blocking 7. Where the session delivers, nobody but the dry run says that a repo goes out unread.** The log's
    line and the dispatch's are written for a push of the driver's alone.
    - Run, with `before` for App, no `others` and no entry for Deploy: once with no `follow`, once with the plan's
      `by hand`. The session reads what App's check wrote, and of Deploy nothing.
    - §4: "such a push goes out unread, and the dry run, the log and Acceptance's dispatch say so". No project has
      that shape today: PilotApp has `others`.

  **Blocking, what the hold lets out** (`b260681`, `let_out.py`, `owed.py`, `take_back.py`). The commit before asks in
  the first three, with exit 4. All rare, and the first four send out what the hold is there for:

  - **Blocking 8. The first repo's push lets out the entries about a repo that is not out yet.** `let_out` knows no
    repo.
    - Run: an entry names Deploy's `values.yaml`, and the wrap-up cleared it as a placeholder. App goes out and its
      rollout fails. The finding's phase writes the live password into that file. Exit 0, nobody asked, the password
      on origin.
    - Run: the hold stops on such an entry, the operator pushes App by hand and resumes with no answer, and Deploy
      goes out. Of 33 kills in a round of two repos ten let it out, each from App's push on.
    - §2.4: "It asks about what the push to come would carry."
  - **Blocking 9. Entries are let out where nothing of the slice's was pushed.** `passed` takes a repo that is behind
    its origin for one that is ahead, and finds it on origin at the next look.
    - Run: every commit is in Deploy, and another slice moved App's origin. Delivery's lint is red, and its phase
      changes the file the entry names. Exit 0 with nothing asked, on Deploy's first push. With App's origin where
      App is, the run asks.
    - §2.4: "Once a push of the slice's is on origin".
  - **Blocking 10. Two things that a later role writes about the next push are not heard.**
    - Run: the writer of a finding's phase marks the test agent's entry `--unsettled push`, naming the unpushed
      commit with a live token. Exit 0, on origin. The same mark on a reviewer's entry stops the run.
      `code-writer.md`: "and the operator is asked to stop the slice".
    - Run: an entry was plain at the first push, and a later phase's reviewer relabels it `sensitive` for what that
      phase does. Exit 0, on origin. `runner-state.md`: "what came after them is what the next push can still be
      held on".
  - **Blocking 11. A sensitive defect that the wrap-up found and fixed goes out unfixed and unasked once the wrap-up
    is left out.** What it left owed stays only where it had not struck the entry, and the fix behind the strike did
    not land.
    - Run: it labels an entry `sensitive`, fixes it and strikes it. Exit 0. And it enters one of its own, fixes and
      strikes it: that entry is gone from the report altogether. One that it cleared goes the same way. One that its
      author had labelled so stops the run, and so does one that the wrap-up labelled and did not fix.
    - §2.4: the hold "holds over a wrap-up that was left out too".
  - **Blocking 12. A test-fixer's commit behind a phase's gate still ends a clearing.** It lets nothing out, and stops
    a run over what was just fixed.
    - Run: a red phase's gate goes red on the test the entry names, and the fixer mends it. Exit 4, `Fix it first`.
    - §2.4: "A test-fixer's commit to a file an entry names ends no clearing".

  **Blocking, the reds** (`b260681`, `red_run.py`, `run_loop.py`). Where a project lists its failing tests, no red of
  the slice's passed in any of 3,927 cells of runner, red, base and place. Both of these are of a suite whose runner
  the driver cannot read, as those of Pebble, PilotDeploy, PilotProjects and IntercomServer are:

  - **Blocking 13. A new red of the slice's goes out as "the one the full test run noted".** `unread` counts as the
    noted one in the wrap-up's gate, and so no full run is made again.
    - Run, with real `unittest`: `app` is noted as a flake. A review's fix phase in `lib` breaks one of its tests.
      The wrap-up's gate is red three times of three, once without its own commits, and Delivery passes it. Exit 0,
      the red on origin, and no line of the report names the test. On the commit before, the full run is made again
      and a red phase fixes it.
    - §2.4: "Once a repo has moved, a phase that merged since may have made it: the full test run is made again".
      §2.6 passes such a red "on no test that was green then", which the driver cannot say here. Rare.
  - **Blocking 14. An older red buys a red phase that cannot pass, and the run ends with exit 3.** `unread` places
    nothing, in a full run made again too.
    - Run: the fixer places `app` before the slice, and it is noted. Then another suite's fix, or a commit of another
      slice's that is taken in before the push, has the full run made again. Nobody places the red now, so it gets a
      phase, gated on that same suite. Exit 3, `gate_red`, nothing pushed. On the commit before it is noted again.
    - §2.2.1: "A red older than the slice, or unplaced: the defect entry". It comes each time that run is made
      again in a repo with such a red.

  **Blocking, a person's edit over a stop** (`run_loop.py`). Both are older than `b260681`, which calls them fixed.
  Commits are kept in every place that was played, over 1,040 stops, but for advisory 19. Edits are not, where a
  session is taken up again, or sent into a tree that holds them:

  - **Blocking 15. The test-fixer's round throws a person's edit away.** `_fix_sweep_red` puts edits aside only for a
    round that was open and had no session. Rare.
    - Run: the edit is made over a stop before the full run's fixer starts, or while its session is open. The fixer
      hands back `issues`, and the tree is reset. The log says "its uncommitted edits in App discarded", the report
      says nothing. It came at 38 of 81 stops. Where the fixer answers `clean`, the edit goes out as its own.
    - `runner-state.md`: "Before a branch is deleted, a base reset or a tree cleaned for that, the driver holds what
      is there".
  - **Blocking 16. A doc-writer that is taken up again is given a person's edit as its own, and it goes out.** Rare.
    - Run, each with exit 0 and no line in the report: a kill of the driver with its session, where the edits in
      both repos reach origin; an interrupt with half a page in the repo; and a stop between the writer's end and the
      landing, for an edit in the sibling. The commit itself was a stub's, which commits all it finds: a real writer
      is told that "the working tree is exactly as you left it", and to commit or drop what is there.
    - `runner-state.md`, of a killed driver: "all of it counts as somebody else's".

  **Advisory, `Take it out`** (`59a1d5e`):

  - **1. Any base that moved passes for the rewrite.** Another repo alone amended, or the driver's own rebase at the
    start of an added phase: the ruling is taken, and the text goes out where no check reads the push. It takes a
    slip of the session first. Run.
  - **2. A range is found by its first and last commit alone.** Drop either, or squash the last, and the phase has no
    range for the docs, which is documented. Reorder them, and the range is empty, which nothing says. A repo with
    no range left has no slice start either, though it was kept. Run.
  - **3. A rewrite with no `rewrite` bullet, or in a shared repo, is not followed**, and the doc-writer is handed the
    old text. Run.
  - **4. "Fetch first", then a rebase onto the moved origin** is the review of W4's fixes' blocking 8 by another
    door. Settled since by `4a17253`: the full run is made again. Run, at both.
  - **5. The report names an id as taken out that the question never had**, writes the event twice after a kill, and
    the reviewer is told to keep the text out of a finding's summary and not out of the review file, which is
    attached to the stop. The first two run, the last read.

  **Advisory, the delivery:**

  - **6. The gate's red is measured under the lease behind a first push.** It is let go for the fixer alone
    (`59a1d5e`). §2.6.1: "before a red is looked into, the gate's under it too". Run.
  - **7. A stop between a red build's record and its question has the driver build it again unasked** (`59a1d5e`), one
    save wide, also where it would have recommended a phase. And a commit made on the base during the last look
    stops the run with exit 3, which the next resume settles. Run.
  - **8. An entry with a `follow` or a `push` and no `before` goes out unread while `others` has checks** (`3a154a3`).
    The contract says that such an entry means it, and nothing else does. The dry run leaves the primary out where
    no phase targets it, though the docs go out there. And with `push.enabled` switched off over a stop the
    dispatch is empty of what is out already. Run.

  **Advisory, the hold** (`b260681`):

  - **9. `unstrike` on an entry that a push took out does nothing for the hold**, though `code-reviewer.md` says what
    a strike does to it, and it takes off the run-slice session's strike, by which the operator's `done` is
    carried out. Run.
  - **10. `strike --commit` lets forms by that nobody checks**: two commits, a repo's name with one, `HEAD~9`. Run.
  - **11. A wrap-up that marked a secret, was stopped, started over and was then left out loses the mark.** Exit 0.
    Run.
  - **12. The test agent's entry on a repo that is not out holds nothing.** R2 has it so, for entries "written on
    what is deployed", which this one is not. Exit 0 with a live password named in it, due before the push. Run.
  - **13. Two that ask, or pass, once too often.** What the session pushed is asked about again in a shared repo, and
    where its rebase resolved a conflict. A fixer that lists a phase's commit beside its own revives the clearing
    which that commit had ended. Run.

  **Advisory, the reds** (`b260681` but where it says otherwise):

  - **14. Another red beside the noted one is dropped.** With X noted, runs of X and Y, then of X and Z, count as the
    noted one, and Y has no entry. Run.
  - **15. A runner that names some of its reds and not all** passes a new one as older at every stage: `go test` with
    an old named red beside a build that failed. Older. Run on typed output.
  - **16. A question that nobody saw is lost by a second stop**: a resume killed after its first save, or stopped by
    an error at its start. The next one buys the phase. Run.
  - **17. `delivery_red` marks the push as asked before the stop is on record** (`59a1d5e`). It is advisory 7 again,
    from the other side. Run.
  - **18. Two entries say that "the red is older" where nothing could tell**, and a flake with an empty list goes to
    the fixer where it was older before. The first read, the second run.

  **Advisory, what is put aside** (`b260681` but where it says otherwise):

  - **19. A commit made on a detached head over a stop is on no branch once the step checks out its own**, and no line
    names it. Older. The reflog has it, and git warns whoever leaves such a commit. Run.
  - **20. `ended_on` still stops a run that lacks nothing, and still lets docs go.** A writer that ends on a branch
    somebody else has stops every resume with exit 3, and the advice is to merge that branch or delete it; the same
    after a merge of its own with a merge commit. And a docs commit on another branch than the one it ended on is
    left out with exit 0. Run.
  - **21. A clone or a linked worktree inside a repo** survives the cleaning, is copied two or three times, is
    reported as work that the slice goes out without, and went out as a link to a commit. A rebase in progress on
    the doc branch stops each resume with git's own error. Run.
  - **22. What the event tells does not always work.** With new files alone `git apply` refuses the empty patch,
    though the copies are whole, and a version that was only staged is gone. The event on a criterion's rewording,
    advisory 15's, tells the operator to write it once more and is in the record alone, which they do not read. Run.
  - **23. A commit by hand that lands with the slice is gated, and nobody is told of it**: no reviewer has it, and the
    report has no line. On a red phase's branch it is reviewed. Run.
  - **24. What the operator writes while the wrap-up works** can be lost by the take-back: an entry of theirs that it
    struck stays struck. Over a stop that cannot happen. Run.

  **Advisory, the tests.** Rules were broken one at a time. Of 105 of the hold's 39 turned no test red, of 90 of the
  reds' 16, of 48 of the delivery's 16 and of 42 of `Take it out` 16, and of 98 of what is put aside and taken back
  27. The tables are beside the scripts. Most of these err towards asking, or change nothing.

  - **25. Two tests were changed so that they no longer hold their rule** (`b260681`). Their older versions are red
    on it: `test_an_older_suite_red_on_a_later_commit_is_noted_again_not_a_phase` prints names now, which hides
    blocking 14, and `test_a_red_the_full_run_made_again_does_not_have_was_a_flake` lost the half that held
    blocking 13. `test_a_red_the_full_run_noted_has_no_run_made_again_over_a_moved_base` pins blocking 13.
  - **26. Rules with no test**, the worst first. Each works as it stands:
    - `Take it out` is offered at the real stop, and a moved range gets a new base;
    - a push that did not go out lets nothing out (`let_out._pushes`), and a sensitive entry whose repo the wrap-up
      corrected stays owed after a leave-out;
    - the empty commit is made on the commit the last look saw, and beside the index: broken, a commit made during
      the look drops off the base, and another session's staged work goes out with it;
    - a crash before the first test is not the base's red where the base's runner only counts;
    - origin's commits have a full run in a repo whose rows were kept;
    - a rollout that failed earlier is not told as the first thing after a later green push;
    - an `accept` ruling over a red build goes on, and buys no other build;
    - after a kill, half of a doc-writer's commits are not taken for a person's and merged; an entry owed for its
      kind or its repo stays owed after a leave-out.
  - **27. Blocking 15 and 16 have no test**, and the store's test for a left-out wrap-up has only entries that it
    neither struck nor cleared.

  **What holds.**

  - **The empty commit** carries no file, with an uncommitted edit, a staged file, another branch checked out, a hook
    that refuses or `commit.gpgsign`. An operator's commit on the base goes out in its place, and a moved origin is
    taken in, swept and checked first. It is made once an answer, over a check that holds, three refusals and a kill
    at each point: 252 stops, and only advisory 7 differed. Each push had its checks, a green gate and the lease.
  - **The lease**, against a second holder: free for the fixer in four kinds of red, and the other slice's push is
    taken in and tested before ours.
  - **`others`** finds the right repo by seven forms of its path. Empty and wrong values are refused.
  - **The hold with one repo**: 22 of 22 kills between it, the push and the record. An amendment, a new entry and a
    mark each ask after a push. The operator's words go through in eight forms, a leading dash and a fence among
    them.
  - **What the driver has on record of a rewritten history**: neither the delivery nor the hold goes by an old commit.
    The docs do, by blocking 1 and advisory 3.
  - **What is put aside comes back whole**: some 40 kinds of leftover, among them binaries, odd names, modes, renames,
    links, merges and files of 60 MB, over 160 second kills in the middle of putting them aside. Nothing of
    `set-aside/` reached a commit of the spec repo, by any of the ways the run commits there. It is stored as it is
    and not redacted, as the docs say.
  - **The store**: 1,250 random mixes in which the operator wrote last kept every value of theirs, and taking back
    twice changes nothing.

  **For the later items:**

  - **E2**: a `critical` answered `Take it out` beside `Go on` for the rest; two repos with a sensitive entry on the
    second one; a wrap-up left out behind a find it had fixed; and one project whose suite the driver cannot read,
    with an old red in it. Pebble is such a one.
  - **W8**: `plan-template.md` and the skill say nothing of `rewrite` and `proceed` in one answer.
    *Done*: `plan-template.md` § Driver rulings says what each does alone and what the two do together, and the
    skill has both bullets written for that answer. The contract had it in `run-loop.md` alone.

  **What became of its blocking findings 5 to 12, and of advisory 6, the second half of 7, and 8 to 13.** Played on
  `0f185a2` first, where each still held but one: `told` says what is out with pushes turned off over a stop (part of
  advisory 8). Each fix has a test that was red before it. What makes most of the first and the last group impossible is
  §2.6, *Whose a commit is*, and one rule on what a push let out (§2.4).

  - **Blocking 5**: fixed. A fix in another repo keeps its turn until it came to a good end there, so the red build of
    that repo is seen to first, and its answer with it.
  - **Blocking 6**: fixed. A push that the driver did not make is a row like its own, read off git's log of origin's
    branch, and is told and followed whatever goes out on top of it.
  - **Blocking 7**: fixed. The log and the dispatch say it whoever makes the push.
  - **Blocking 8 and 9**: gone. What the hold let through is out repo by repo, by the slice's own commits.
  - **Blocking 10**: fixed. What another role writes on an entry since, a mark or a label that has it owed, counts.
  - **Blocking 11**: fixed. An entry that is owed without the wrap-up's strike or clearing note comes back live.
  - **Blocking 12**: fixed. A test-fixer's commit in a phase's own gate ends no clearing either.
  - **Advisory 6**: fixed, in the fixes pass too.
  - **Advisory 7**: its second half is fixed. The empty commit goes on top of whatever the base holds, and where the
    slice has a commit to push there, that push starts the build.
  - **Advisory 8**: fixed. The dry run looks at the primary repo in every plan.
  - **Advisory 9 to 13**: fixed. A strike that the run-slice session wrote is the operator's answer, which it alone takes
    off. `strike --commit` wants each hash it names to be one that some repository has.
  - **Of the rules without a test**: those of advisory 26 on a push that did not go out, on what a left-out wrap-up
    corrected and on the empty commit beside the index have one, and so has the second half of 27.
  - **Not asked of this item, and settled by it: blocking 4.** A commit on record that git cannot read ends no resume.
    A reported one keeps its row, and a phase's range that is gone from the clone goes off the record.
  - **Advisory 23**: settled for a commit by hand that a later phase's merge finds: the review and the docs are handed
    it (§2.3). One made behind the last phase has no line still.

  **What became of the rest**, by the third fixes. Each was played on `03190e6` first and still held, but where a line
  says otherwise, and each fixed one has a test that was red before it. The calls, the sweeps and what is left for later
  items are together under *Review of W6's fixes* (W6).

  - **Blocking 1**: fixed. A `rewrite` is looked at before a `proceed`, whatever stands beside it. The two together have
    the slice go on with the findings that the first does not name.
  - **Blocking 2**: gone. The answer is the resume's first work, so a phase that came with it is reviewed as any.
  - **Blocking 3**: fixed. A phase whose range is off the record has its `Never print:` paths held out in its Target's
    repo, and a rewrite looks for commits that are out already too.
  - **Blocking 4**: settled by `03190e6`, played.
  - **Blocking 13**: AIWF-366.
  - **Blocking 14**: fixed. Such a red has one more round of the test-fixer's (§2.2.1). Let through as the noted one it hid
    a new red beside it, which is blocking 13 by the full run.
  - **Blocking 15 and 16**: gone, by one answer (§3, *What came in over a stop*). They had two more forms that no review
    named: a base on an older commit over a stop lost the slice's own commits, and a person's own branch left checked
    out was pushed to `main`, which is a push of something held back.
  - **Advisory 1**: fixed, all of it, since each way into it puts the text on origin. A ruling is held against what the
    commits say, in the finding's repo.
  - **Advisory 2**: AIWF-369. **Advisory 3**: fixed for a rewrite with no bullet, and AIWF-369 for a shared repo.
    **Advisory 4**: settled, played. **Advisory 5**: an id that the review did not find stops the run, and the reviewer
    keeps the text out of the review file; the event written twice is AIWF-369.
  - **Advisory 14, 15 and 18**: AIWF-366.
  - **Advisory 16**: fixed, since it lets a secret out: after a second stop a `critical` finding got its fix phase unasked,
    and the commit in the history went out. **Advisory 17**: gone, and by a second kill it was 16.
  - **Advisory 19**: gone, by the answer to 15 and 16. **Advisory 20**: the advice to delete somebody's branch is gone,
    the rest is AIWF-370. **Advisory 21**: AIWF-370.
  - **Advisory 22**: fixed for a version that was staged and edited over, and for a patch of nothing. The event on a
    criterion is AIWF-372.
  - **Advisory 23**: AIWF-371. **Advisory 24**: an entry of somebody else's that the wrap-up struck comes back live; the rest
    is AIWF-372.
  - **Advisory 25 to 27**: the rules that guard against a secret going out, a held push or lost work have a test each. The
    others are AIWF-379.

- [x] **W5. Acceptance.** §2.7. The dispatch from Delivery's record; `test-agent.md` without the
  rebase, the push and the wait where the driver delivered; the lease released while the run
  writes; the session where `test_phase` is off; the generation bar reworded for Acceptance
  alone.

  **What became of the lines left to it.**
  - *Left by W2, the look at the plan after the test phase*: in place since W4 (`_all_out`), and it holds
    for the session of a project that runs no test phase.
  - *Left by W2, nothing rules the criteria there*: a `test-agent` session does, with no procedure doc
    (`TEST_OPENING_BARE`). The verdict check, the one on a `fail`, and the generation bar are the same.
  - *Left by W3, the lease over a findings re-entry*: let go wherever a round leaves a phase to run, one the
    plan gained beside a clean round too. Kept where all that is left is a push.
  - *Left by W3, `strike_met`*: runs in every project. It still strikes only what the wrap-up noted as met.
  - *Left by W3, what a test round commits is in the next run of the docs only where a phase merges after
    it*: left so, as W4 left a test-fixer's commit. A round's own commit is a mechanical repair.
  - *Review of W3, a precondition the first round used up*: each round after the first is given those that
    were met, how, and what the check of each shows now, and answers `action` for one that is gone
    (`owed.met`).
  - *Review of W3, the hold's ask with no test phase, and its advisory 5*: what the ask says is true now,
    and it says "acceptance", which fits such a project too.
  - *Left by W4, `test-agent.md`*: its rule 4 opens with whose the push is, and all it says of a rebase and
    its gate is for a session that pushes. Rule 1 has the second case of `owed`.
  - *Left by W4, `owed` for a repo that is not out yet*: the verdict check refused it, since such a criterion
    has no `owed_after`. It takes it now while that push is still to come, and no longer after it.
  - *Left by W4, a commit after a delivery costs a build*: where the driver delivers, the residue rider says
    to leave residue as it is, and rule 4 has a repair committed only where a criterion needs it.
  - *Left by W4, `- by hand` with no test phase*: still a structure error, since that session has no
    procedure to deliver by.
  - *Left by W4, a new way into the test phase has to call `delivery.tested`*: there is no new way in. Both
    kinds of session go through `_acceptance`.
  - *Review of W4, a failed rollout with no test phase stops nothing*: it holds the other repos back until
    the session has ended, as in any project, and the driver enters it in the report.
  - *Found by the review of P1, W4's blocking 11*: not touched. It came while this item was built, and the
    fix item has fixed it since.

  **Left by W5**, each for the item that owns it.
  - **W4's fixes**: blocking 11 was in `delivery.told` as it had been, and is fixed since: a row a push.
    What W5 changed round it is each row's words: the folder of a command's files beside its log, and a repo
    with no `follow`, whose wait is the session's only where its procedure orders one. That settles
    advisory 23 of the review of P1.
  - **W6**: `delivery._failed` enters a failed rollout in the report, once a push (`event` on the row), which
    §2.8 wants of the fixes pass too. `_unlooked` holds in every project now, and the pass has no session
    that ends it. The run's entry is an action of the operator's since the fix of blocking 1 below, and the
    pass's an event still.
  - **W7**: the step is still `test`, "Test phase", and is seeded in every project now. `run_phase` is
    `acceptance`, so a state that says `test` is an older driver's, and is not read as past the review. A
    push's row has the key `event`. "The test phase" still stands in the log, the bails' details and
    `close_out.py`'s "due before the test phase"; `owed.py`'s asks say "acceptance".
  - **P1's fixes**: PilotApp's `slice-test-plan.md` §5 knows no `owed` for a criterion whose repo is not out
    yet, and its §0 and `slice-test-deployed.md` do not say what of step 4 stands after a failed rollout. The
    dispatch says both.
  - **E2**: no scenario of §7 has a project that runs no test phase. One with a failed rollout and a second
    repo would show the most.

  **The tests.** Ten are new, two of them in place of the two that held the old rule, and 59 are re-aimed:
  most of those run a project with no test phase, whose run has one more session now. Each of 31 rules was
  broken on its own and turned a test red. A test of W4's raced the process it had just started, and waits
  for it now.

  **Review of W5** (`d255957`, on top of `7e6b6cd`; read 2026-12-24): 1 blocking finding, 12 advisory.

  "Run" and "read" mean what they mean in the review of W2. The blocking case was played again at `6624163`,
  the branch's tip as this was written, and still holds there. The scripts, with a README, are in the shared
  home, `.pilot-xfer/tail-redesign/t5/w5-review/`. The suite is green, 2,332 passed, and so is the linter.
  What was found in the driver's older code while W5 was played is in *Review of W4's fixes*, under W4: its
  blocking 1 reaches a project with no test phase through W5.

  **Blocking, a failed rollout:**

  - **Blocking 1. A run still ends clean and silent over a failed rollout: neither the driver's entry nor
    what the session found reaches the operator.** `delivery._failed` opens the entry's Consequence with
    "none by itself". `close_out.py` reads that as an event with no problem, and its table sends it to the
    record.
    - Run, each with exit 0 and no `close-out.md`: the only repo, the first or the last of two, a push by
      another hand, and a project with no test phase. The session rules everything `pass`. The record holds
      the entry's heading alone, and `run-slice` closes a report that has no ask.
    - Run: the dispatch tells the session to `note` a cause that is not the slice's on that very event. The
      note is in neither the document nor the record. The same finding entered as an entry of its own
      becomes an ask.
    - `close-out.md`: "An action, a decision or an event that describes a problem carries that problem's
      trigger, impact and signal". §2.7 and R2: what the session enters "reaches the operator as written".
    - It comes with every failed rollout that becomes no phase and no stop. With no test phase that is the
      normal end, since that session rules from the code.
    - Nothing settles the entry either once a later push has rolled, so one that does reach the operator
      would ask about a stage that is well again.

  **W4's blocking 14 holds a second one**, filed while this was written: a failed rollout that another
  repo's push has cured is put to the next session as "a finding already". It was found here too, by four of
  the scripts, and is not counted again. Three things beside it:

  - It comes after a phase in the other repo as well. Run.
  - The opening is a sentence of its own, `DELIVERED_FAILED`, which goes by the last push of each repo.
    `had` on the row does not take it away.
  - It is not rare where a rollout fails: another repo that holds the cure is the case the sentence was
    written for. No test holds the sentence (advisory 12).

  **Advisory, the driver:**

  - **1. `owed` can outlive the run.** With `push.enabled` turned off over a stop behind a failed rollout,
    `waits` says that a push is to come and `owes` that none is: exit 0, a criterion `owed`, a repo not out.
    `waits` does not read the switch. Rare. Run.
  - **2. A criterion that has an `owed_after` and was ruled `owed` to a repo's push passes the round after
    it unruled**, since the check takes the old `owed` for the other kind. Run.
  - **3. A session with no test phase can be sent to a stage that another slice holds.** See the calls. Run.
  - **4. `owed.met` lists every struck precondition as met**, one the wrap-up struck as a duplicate among
    them: "Met, by the report: duplicate of A1". The reason beside it takes most of the harm away. Run.
  - **5. The entry of a failed rollout comes twice** after a kill between it and the save behind it, a
    window of milliseconds. An accepted red's entry has the same. Run.
  - **6. The generation bar miscounts twice**, both older than W5: a phase of the operator's beside a
    `findings` that appended none spends a generation, and a kill between the verdict and the count spends
    none. Run.

  **Advisory, what is told:**

  - **7. The residue rider drops false statements with no line.** See the calls. Read.
  - **8. A session with no test phase is not told of Delivery's gate**, whose logs are of the tree that went
    out. It has the full test run's alone. Run.
  - **9. `close-out.md` still says that every agent "puts what it notices" in the report**, and "In doubt,
    add it", with no word of the rider. The line for W5 under *For the changelog* does not say that residue
    goes unreported, and its "no line speaks of … a wait of the session's" is off for a repo with no
    `follow`. `run-slice/SKILL.md` still has the test phase hold the lease and push, stale since W4. Read.

  **Advisory, the tests:**

  - **10. One of the 59 lost what it was there for.**
    `test_a_resume_that_dispatches_nothing_reports_the_stop_at_completion`: its resume takes a session's
    verdict now, and that enters the stop. With the call at completion gone it is red at `7e6b6cd` and green
    here, and no other test holds the call. Run.
  - **11. Rules of W5's with no test**, the worst first. `waits` with nothing left to push: broken, a slice
    in one repo whose rollout failed ends with a criterion `owed` and exit 0. The nudge that corrects a
    missing verdict to `owed`. The lease let go for a finding's phase with no test phase. A prd ruling, and
    origin's line, behind the driver's delivery. Run.
  - **12. Most of what the new dispatches say can be deleted with every suite green**: what a failed rollout
    asks of the session, what a later round does with a precondition that is gone, why residue stays, what
    counts as proof with no test phase, and the folder beside each command's log. Run.

  **The tests W5 changed.** The numbers hold by `ast`: ten new, two gone, 59 changed. 58 of the 59 still
  assert what they were there for (advisory 10 is the other): 29 have the asserts they had, and 30 follow
  the new name of `run_phase`, a new wording or the added session. None was loosened. Of 37 older rules
  broken at both commits, each re-aimed test that went red before goes red here, but for that one. "Most of
  those run a project with no test phase" does not hold, it is some 25 of them. Each of the ten new tests
  can fail, for a rule it names. The two that are gone held "dispatches none" and "nothing is struck", which
  are rightly over, and what else they held has its test. W5's list of 31 broken rules is nowhere, so that
  claim was not checked. Of 141 rules broken here, 94 turned a test red and 47 did not, some 15 of which are
  older or change next to nothing.

  **The calls the session reported.**

  - *With no test phase the session takes no lease of its own, since it checks no stage.* Right, and §2.7
    says it. The ground is false once a rollout has failed: the dispatch then says "Find out what the stage
    runs now, and why". On a resume it holds no lease there, and another slice can. Without a stop it still
    has Delivery's lease, which nobody lets go before it, for up to its four hours. Whether any project has
    a lease and no test phase was not looked up.
  - *The driver enters a failed rollout itself, so that no run ends clean and silent over one.* Right that
    the driver does it, and once a push. It does not reach its ground (blocking 1). R2 stands beside it: a
    session's own entry on the same failure comes to the operator as written, and the driver's does not
    double it there. The exit is 0 with the rollout still broken. §2.8 gives the fixes pass exit 4 for that,
    and no line says what the main run does.
  - *Behind a delivery of the driver's, mechanical residue is neither fixed nor reported, unless its words
    would mislead a user.* Not fixing it is §2.7. Leaving it unreported breaks no ruling: R2 speaks of what
    is entered, and a comment's typo that was entered became an ask to the operator, which nobody wants. But
    the word is too wide. The rider names "comment or formatting fixes with no behaviour change" and wording
    in docs, a list written for what may be fixed without asking, and the one exception is "the user who
    reads them".
    - **What can fall under it**: a comment that is wrong about a safety rule, a stale line in a runbook, a
      dead link, a TODO. In Ansible's slice 048 a comment said that a missing keeper leaves a credential
      alone, where dropping one mints it anew. That was entered as broken and silent.
    - **What cannot**: a debug switch left on, a skipped test, a secret in a log. A dead key of a config is
      unclear.
    - **What would mend it**: the exception for whoever reads the words, an operator, a developer or an
      agent as well as a user. It is little: the test agents of 61 past reports entered three such entries,
      and the wrap-up and the docs now run before this session.
  - *Later rounds are told which preconditions were met before.* Right. The checks are read afresh, so what
    they show is true over a stop. One that is gone gives `action`, exit 4, and the resume ends well. But
    for advisory 4.
  - *Rulings for prd are not applied where no test phase runs*, as before. Right: nobody promotes there.

  **What became of the inherited lines, and *Left by W5*.** Every line for W5 is answered, and each answer
  is true but for "those that were met" (advisory 4). *Left by W5* gives each thing to the item that owns
  it. It lacks two: that residue goes unreported, which only the commit's message says, and the dispatch
  that tells a session to push with `push.enabled = false` (advisory 12 of *Review of W4's fixes*). What it
  says of PilotApp's pages was not checked.

  **What holds.**

  - **The session with no test phase** is dispatched once with two repos out, with nothing to push, with
    pushes off, with a failed rollout, and with no `[delivery]` table. A missing verdict and a `fail` stop
    that run as they stop any.
  - **The lease**: 447 stops from before the first session to the end of the run, 393 kills and 54 halts. It
    is free over a phase and its review, held over each push, follow and session, and free at the end.
  - **The verdict `owed`** is taken only while its push is to come, but for advisory 1: refused after it,
    for a held repo, with pushes off from the start, and in a round that the session delivers.
  - **After a failed rollout** nothing else went out before a session had looked, with one, two and three
    repos, over 266 kills. What was held back then went out and was followed, but for blocking 1 and 4 of
    *Review of W4's fixes*.
  - **No reader looks for `test` in `run_phase`** any more. A state that says so goes on as one that is not
    past the review. Refusing it is W7's.
  - **The 16 dispatches rendered**: behind the driver's delivery no line gives the session a push or a
    rebase.

  **For the later items:**

  - **W6**: blocking 1. The pass enters the same event, and §2.8 has it stop with exit 4.
  - **W7**: a round of the old test phase in flight is finished on this driver, and the run ends there with
    no Delivery.
  - **E2**: a rollout that another repo's push cures, and a session that finds a cause outside the slice.


  **What became of the findings of the review of W5.** Each one fixed has a test that was red before the fix,
  but where its line says otherwise.

  - **Blocking 1**: fixed. The entry of a failed rollout is an action of the operator's, so it is in the
    document they read at the run's end, which stays exit 0. The session is told to write what it finds into
    that entry (`amend`), since a note reaches the record alone, and to strike it where the stage runs what was
    pushed after all. The driver strikes it once a later push of that repo is delivered, or once a second look
    at it behind the other pushes says that it came through. One entry a repo stands at most.
  - *What stands beside W4's blocking 14*: under that finding.
  - **Advisory 1 to 5, 7 to 9**: fixed. 1: `waits` and `owes` read one thing, the switch in it. 2: the criteria
    left `owed` to a push are on record (`owed_to_push`) and the next round is held to them. 3: that session
    takes the lease where a rollout has failed. 4: what the wrap-up struck is told as struck, with its reason.
    5: the entry is looked up by its headline first; an accepted red's entry is older than this project, and is
    in AIWF-364. 7: the exception is for whoever reads the words, an operator, a developer or an agent as well
    as a user. 8: it has the last gate's log of each repo. 9: `close-out.md`, the changelog's line and
    `run-slice` say it.
  - **Advisory 6**: left, both halves. They are older than this project, on `main` too: AIWF-364. The first
    wants a verdict that names the phases a round appended, and the second is a window of milliseconds.
  - **Advisory 10 to 12**: a test each. The call at completion of 10 matters now only where a stop's entry could
    not be written as the run resumed, and that is what its test holds. For 12 two tests go over the phrases of
    three dispatches that tell the session to do something, or a fact it acts on.

  **Review of the tests on four workers** (`62f58bc`, no part of W5; read 2026-12-24): no blocking finding,
  2 advisory. Measured at `d255957`, on a node whose load was 21 to 42 on 8 cores.

  - **Advisory 13. Two tests go red by themselves on a busy node**, so "No test had to be kept apart" does
    not hold. Both are older than this commit, and one process turns them red too. No whole run of the suite
    did. By arithmetic about one in ten would at that load. A quiet node was not to be had. Run:

    | Test | One process | Four workers | Six, with two burners |
    |---|---|---|---|
    | `test_the_heartbeat_rewrites_the_note_while_the_lock_is_held` (`test_run_loop.py`) | 68 of 2,393 | 4 of 61 | 11 of 98 |
    | `test_a_timeout_kills_the_commands_process_group` (`test_long_run.py`) | 4 of 75 | 3 of 60 | 6 of 97 |

    - The first has to read the lock's note before the first beat, 10 ms on. A forced pause of 20 ms turned
      it red 180 times in 180. Any first beat would do for what it holds.
    - The second wants a killed process gone at once. In the reds it was gone 0.3 s later. A look until a
      deadline would do.
  - **Advisory 14. The filter hides more than its ground covers.** See below. Run.

  **Which tests can fail now and then.** The two above did. These can, by the pause of their process that
  turns them red, and none did in some 155 runs each under load:

  - `test_long_run.py`: `test_a_caller_names_its_own_next_line…` 0.3 s,
    `test_a_second_start_in_a_running_dir…` 0.4 s, `test_start_returns_while_the_command_runs…` 0.5 s,
    `test_wait_refuses_a_short_for…` 1 s;
  - `test_project_command.py`: `test_a_second_interrupt_ends_the_grace` 0.5 s, at one line alone,
    `test_a_child_that_ignores_sigterm…` 0.6 s, `test_a_command_under_timeout_is_ended` 1 s. It passed 195
    runs more, in four processes at a load of 38;
  - `test_delivery.py`: `test_a_command_is_ended_with_what_it_started` 0.6 s. The test whose race W5 fixed
    passed 59 of 59;
  - `test_run_loop.py`: seven tests that expect a duration of `0s`, by a full second inside a fake gate;
  - `test_close_out.py`: three `test_settl…` tests, by midnight falling between two calls.

  Every other bound is 3 s or more. No test has a port of its own.

  **The filter in `pyproject.toml`.** Its ground is true and beside the point. What the warning is about is
  a lock that another thread holds at the fork, and not whether the child uses that thread. Its conclusion
  holds today, for another reason:

  - At each of the 20 forks looked at, the one other thread was xdist's receiver, blocked in the read of a
    pipe, with no lock a child needs. `long_run.py`'s child makes system calls and then execs. The child of
    `run_loop.detach` runs the whole loop with no exec, and is the one exposed. The product starts its
    heartbeat thread after the fork (read).
  - **It can hide a real one.** With the product's own thread alive at the fork, pytest warned without the
    filter and said nothing with it. A deadlock before the child reports is bounded by nothing: the parent
    reads the pipe with no limit, and a forced one hung until it was killed.
  - An assert in `detach` that `threading.active_count()` is 1 would say what the filter takes away: xdist's
    thread is not in that count (run).

  **What holds.** The same 2,332 tests pass in one process, in 662 s, and on four workers, and in a shuffled
  order. No test leaves a file, an environment variable, a working directory or a signal handler behind it,
  and none rests on another: `CLAUDE.md`'s new sentence is true. The peak is 536 MiB by process and 586 by
  the container, so 1 GiB is enough for one run, and not for two at once. Each suite passes standalone too,
  but for the one test of AIWF-356. `uv run` asks the network as it did before, for one package more.

  **What became of 13 and 14.** Both fixed.
  - **13**: the heartbeat's test lets no beat by before it has read the first note, and the other looks for
    the process until a deadline. Of the tests that a pause could turn red, the four of `test_long_run.py`
    hold their command until the test lets it go, the seven that read `0s` have a stopped clock, and
    `test_close_out.py` keeps the day it was loaded on, by which ten of its tests could fail and not three.
    Shown red by the forced pause before, and not after. Left are three of `test_project_command.py` and one of
    `test_delivery.py`, whose bounds are 0.5 s and more.
  - **14**: `detach` refuses to fork beside another thread, and names it. The comment on the filter has the true
    ground.

  **Review of the driver's next fixes** (`4a17253`, with a line of the page in `a17843b`; read 2026-12-24): 10
  blocking findings, 17 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `110621b`, with W6b in, and at
  the commits before to say where a fault came in, and each blocking case again at `36f1eb7`, the branch's tip as this
  was written, with W7 in: each still holds there. The suite is green at `110621b`, 2,616 passed, and so is the
  linter. The scripts, with a README, are in the shared home, `.pilot-xfer/tail-redesign/t6/w6b-review/`. What the
  review of the driver's fixes and that of W6 hold is not filed again. Of theirs these two commits settle advisory 4
  of the first alone, and W6b makes its blocking 15 worse (W6b's blocking 1).

  **Each fix against its finding.** Each finding called fixed is fixed for the case it names, but where a line says
  otherwise.

  | Finding | Covered |
  |---|---|
  | W4's fixes, blocking 1 | but for a cure pushed by hand in the failed repo itself (blocking 3), and a round that the session delivers (blocking 5) |
  | blocking 2 | but for a commit with docs on top of it by the resume (blocking 1), a held repo that is out in part (advisory 1), and one pushed before its step ends (advisory 2) |
  | blocking 3 | whole |
  | blocking 4 | but for the docs' own commit (blocking 4) and a push of docs in the failed repo (blocking 1) |
  | blocking 5 | whole, but for two red repos, which is blocking 5 of the review of the driver's fixes |
  | blocking 6 | but for a fix that had to wait (blocking 7), and one outside its phase's Target (W6b's blocking 4) |
  | blocking 7 | but for commits that a rebase gave another patch (blocking 6) |
  | blocking 8 | for each way a hand, a phase or a session brings origin in, but for blocking 9 and advisory 8 |
  | blocking 9 | for a `test`, and not for a `lint` or a `build` (blocking 8) |
  | W4's fixes, advisory 1 to 10, 12 to 16, and 18 to 21 | whole, but for advisory 13, 14 and 16; 1 to 5, 7, 9 and 10 by reading and by their tests |
  | advisory 11 | for a section of prose alone (advisory 9) |
  | W5's blocking 1 | but for blocking 1 and 2 |
  | W5's advisory 1 to 5 and 7 to 12 | whole, but for half of 1 (advisory 3); 3 to 5 by reading |
  | P1's blocking 14, advisory 30 and 31 | whole, but for advisory 11 and 12 |
  | the tests on four workers, 13 and 14 | whole: forced pauses gave 83 green of 83 |

  **Blocking, a failed rollout** (`delivery.py`):

  - **Blocking 1. A push of docs strikes the operator's entry on a rollout that is still broken.** `follow` exits 0
    also where "there was nothing to build" (`project-contract.md`), and `_came_through` takes any 0 in that repo for
    the cure. `_broken` goes by a repo's last push alone.
    - Run: App's rollout fails, the session's phase goes to Deploy and is no cure, and the docs run again and commit
      in App. Exit 0, no `close-out.md`, the entry struck as "the rollout came through", App's broken commit never
      looked at again, and the next session not told of it. The same with no test phase, where the session commits a
      page itself, and where the operator does over a `blocked` stop: there Deploy goes out before any session looked.
    - Run, older: a commit pushed by hand over a check's stop, with docs on top of it by the resume, is never
      followed.
    - §2.8: the driver "strikes the entry where it came through". PilotApp's follow says 0 of a build that skipped its
      work, and the docs run again behind every phase, so this will come with a failed rollout.
  - **Blocking 2. A struck entry swallows the second failure.** `_rollout_entry` finds the entry by its headline,
    struck or not, and adds a note.
    - Run: a phase in Deploy is to cure App's rollout, and its writer strikes the entry, as its first rule has it do.
      The second look fails too. Exit 0 and no `close-out.md`. The session is told that the operator reads of it in A1
      and to `amend` it, which the tool refuses, since it is struck.
    - §2.8: the entry "is an action of the operator's in the document they read then". It comes with each cure in
      another repo that does not work.
  - **Blocking 3. A cure that is committed and pushed by hand is not seen.** Older. A push of the repo that failed is
    looked for among those that were owed as it failed, and that one was not.
    - Run: App's rollout fails, the session answers `blocked`, the operator commits the fix in App, pushes and
      resumes. No follow of it, exit 0, and Acceptance hears of the old commit alone. Not pushed, the same commit is
      taken up.
    - §2.6, step 7: "a push made by hand is an answer to it". It is a natural answer to `blocked`.
  - **Blocking 4. The docs' own commit counts as an answer.** Rare: it takes three repos.
    - Run: Deploy's rollout fails and the run stops, with App and Ops to go. The operator adds a phase in Ops. The
      docs commit in App, and App goes out too, before anybody looked at Deploy.
    - `run-loop.md`: "a commit that a phase or a person put in a repo".
  - **Blocking 5. A round that the session delivers ends the run over a red build.** Older. `owes` asks nothing where
    the session delivered. Rare.
    - Run: App's build is red, and its fix is in Deploy, or the operator answered `Build it again`. Deploy's origin
      conflicts, so the session delivers. It is told of App "its BUILD RED" and "no push of theirs is left to you".
      Exit 0, both repos in `unsettled`, App never built again, and nobody asked.
    - `run-loop.md`: "A commit whose build went red is never taken as delivered but by an `accept` ruling".

  **Blocking, a red build's fix** (`delivery._fix_first`):

  - **Blocking 6. After a rebase the slice's own commits pass for somebody's fix.** `own` has the shas of before it,
    and `git cherry` calls a commit new whose neighbouring lines changed.
    - Run: the plan has App before Deploy. App's build is red on a flake, answered `Build it again`. Another slice's
      green build pins its image in Deploy, two lines from this slice's chart key, and the driver takes that in.
      Deploy goes out first, "it holds the fix", with no question and no green build of App. Nobody had fixed
      anything.
    - Run: the same with the real fix in Deploy, where the question is owed and not asked; with a docs commit there,
      where it is asked and says "its fix was committed in Deploy"; and after `I push the fix alone`, where all of it
      goes first.
    - §2.6.1: "the operator is asked first". It needs an order, a red build and a pin close to the slice's own change,
      which is PilotApp's shape.
  - **Blocking 7. A fix that waits in another repo is forgotten once the red repo was followed again.** Older. `stood`
    and the phases since go by that repo's last push. Rare.
    - Run, three ways in: the plan held Deploy and the hold is lifted over the stop; a red phase for App's gate merged
      beside the operator's phase in Deploy; and App's last push did not go out. `delivery_red` comes at every `Build
      it again`, and the fix is on no origin after three.
    - §2.6.1: "A fix that went into another repo goes out first".

  **Blocking, what no suite read:**

  - **Blocking 8. A file at the root that a `lint` or a `build` reads goes out with that one red, and the gate says
    green.** The rest of blocking 9 that these fixes leave on purpose. Uncommon.
    - Run: the wrap-up, or a review's fix phase, changes the root's `tool.cfg`, and the frontend's build is red on it.
      Of that build Delivery's gate has "an earlier green standing", and it is on origin. A `lint` that the wrap-up's
      change breaks goes the same way.
    - §2.6, step 2: "Lint, build and test … on the base as it will be pushed". `run-loop.md` has the exception "for a
      `test`" and does not say what that leaves. The reason given, a page of docs that would run every one, does not
      ask for it: `every_changed_file` marks a page as text already, so the others alone can count.
  - **Blocking 9. Origin's commits that come in while the full run for an earlier arrival works go out untested.**
    Very rare.
    - Run: that run is done with App and is on Deploy as somebody merges origin into App. The gate selects over it and
      is green, `_anything_owed` notes the arrival, "it is made again there before the push", and the next line is the
      push. The backend's suite is red on what went out. Where the lease is taken in between, the round begins again
      and it holds.
    - §2.6, step 4. `_send` never looks at `origin_since`.
  - **Blocking 10. The slice's first phase can count as "before the slice".** Older (`cfcbe03`). Rare.
    - Run: the base had commits of its own before the slice, a `git pull`'s merge among them, or one that origin has
      under another sha. The driver's rebase drops it, and `_move_start` counts one too far. A red of the slice's work
      and origin's together is "1 older than the slice", noted, and on origin.
    - §2.2.1.

  **Advisory, the delivery:**

  - **1. A held repo that is out in part is not followed.** Its first commit is pushed by hand and a second one lands.
    Exit 0 with the repo in `unsettled`, and the report says of its commits that they are nowhere else. Older. Run.
  - **2. A commit that is pushed before its step ends is owed no follow**, since `note` looks at the end of each step
    for what origin lacks. Another session's push out of a shared repo during a phase, the docs or acceptance does it,
    and in any other repo a push by hand over a stop inside a phase. Exit 0, not followed, and the dispatch calls an
    earlier push the last. No shared repo with a `follow` is known. Older. Run.
  - **3. With pushes turned off over a stop behind a failed rollout the dispatch still promises Deploy's push**, and
    asks for `owed`, which the check of the verdicts then refuses. `_told_to_come` does not read the switch. Run.
  - **4. A shared repo of code, which no run has today**, has three faults, all new. The slice's commits under new
    shas, by another session's `git pull --rebase` or an amend, are never pushed, with exit 0. The question over the
    order counts another session's commits as the slice's. And with such a commit on top of App's red one each resume
    ends on `git update-ref`'s own error. Run.
  - **5. The entry of a failed rollout can be off**: twice where the operator amended its headline, and left open by a
    kill between the save of the good end and the strike, a window of milliseconds. Run.
  - **6. What a session pushes is followed by the session alone.** §2.6, step 6, has the driver follow what "the test
    phase's session in a round of its own" pushed, and §2.6.2 leaves it the wait. The code goes by the second. A
    commit that a session makes and pushes behind the driver's delivery, against its dispatch, is followed by nobody.
    For W8. Run.
  - **7. A full run is made where none is due**: for the operator's own fix that they pushed, where Pilot is told that
    "Origin was taken in"; for a repo that is out already or held; and for a phase's merge in a shared repo, which the
    page and `run-loop.md` leave out. It costs a run each. Run.
  - **8. A base brought on by `git pull <url>` is not seen**, since the refs have not moved, and has no full run.
    Rare. Run.
  - **9. A push order can still be read as another than was written, with no error.** `By hand — the first deploy, in
    this order:` as a line of prose above rows has the driver deliver; `## Push order:` or `## Push order (chart
    first)` is no heading, and the order is by path; a row that opens a nested list goes first. The dry run prints the
    order as it reads it. Older. Run.
  - **10. A red of another slice's that a hand brings in is this slice's**, with a phase, where the driver's own take
    has it noted. That is AIWF-359 by a new road, and the driver's `blocked` stop sends the operator down it. For that
    card. Run.
  - **11. A component with no tests has the hole that blocking 9 closed for `root`**: a late change in `contracts/`,
    which both suites read, runs neither. `run-loop.md` allows it under *Left out*. Run.

  **Advisory, what is told and the project's commands:**

  - **12. A line that begins `ACCEPTED` is lost** where another repo's check printed the very same one, and by a stop
    between the check's record and the entry, a window of milliseconds. Run.
  - **13. The contract's `trap` recipe makes a killed `follow` a red build.** It has a trap `exit 1`, which is
    `follow`'s word for a red. The driver itself reads no such exit; anybody else's SIGTERM has a test-fixer sent at a
    build that is running. It wants 3 or more. Run.
  - **14. A start under Pilot's halt leaves a killed driver's wrapper running**: it exits 7 before `end_left`, and the
    wrapper pushed with no driver there. `run-loop.md` has it ended "first thing as the next one starts". Older, very
    rare. Run.
  - **15. The two questions on a red build say things that are not so.** `I push the fix alone` names no commit, an
    unrelated commit by hand in Deploy is called the fix, and after an operator's phase there the other question says
    that "a second build of the same code was red" of one build, and recommends a phase. An `accept app test` covers
    any later red build of that suite, as `run-loop.md` has it, and its option does not say so. Run.

  **The calls the session reported.**

  - *`delivery_red` is asked over which repo goes first.* Right as a rule, and the plain resume does what it
    recommends, with no second question. As built it is asked where it should not be and not where it should (blocking
    6, advisory 4), and it is not reached by a fix that waits (blocking 7) or is outside its phase's Target (W6b's
    blocking 4). 77 stops around it held.
  - *Commits merged from origin by hand have the full test run made again.* Right, and it errs on the safe side: a
    rebase, a merge and a cherry-pick, with a push and without, at a stop, beside the review and during the full run,
    each had one run and never two. It misses blocking 9 and advisory 8.
  - *`detach` refuses beside another thread.* Right, and it stops no real run: at each of the driver's four starts and
    the plan loop's the process has one thread. Should it ever refuse, the session has exit 1 with the reason, and
    nothing is left in the slice's folder. `plan-slice` has no line for that exit, `run-slice` has.
  - *A rollout still broken at a run's end is an action of the operator's, with exit 0.* Right. The entry was in the
    document with one repo, the last of two, no test phase, pushes turned off and a failure in the last round. Neither
    the table nor the wrap-up can lose it. The driver's own strike can, and a writer's (blocking 1 and 2).

  **The stops, after these fixes.** The sweep has 72 scenarios now, 29 of them new, for what `4a17253` and `110621b`
  brought, and rules of its own beside the comparison with the unstopped run: no push of a tree whose gate was red or
  never ran, none twice, none lost, every commit of the slice's on origin followed or asked about, nothing of another
  session's alone pushed, the lease held over each push. The real `run()` was stopped once and resumed in 17,130 runs
  over real git: every kill and halt of the 72, and the interrupts at each point of 12 of them and at every seventh of
  the others.

  *No commit was pushed twice or lost*: right at every stop, none of which had a person at work inside a test-fixer's
  round (W6b's blocking 1). *No run ended over a commit nobody had followed*: right of the stops, and wrong of the
  unstopped run in the two scenarios that show advisory 2 and W6b's blocking 5. *What still differs is harmless*, each
  played by itself:

  - **The entry on work put aside after a kill in a test-fixer's round**: harmless. The work is the fixer's own
    attempt, its branch is kept and the entry is true. A kill between the entry and its record enters it twice, one
    ask more.
  - **The same after the docs, which the page does not name.** One save after a doc-writer's end, in every scenario
    whose docs commit, has its pages put aside as "made by hand … or left by a session that was killed". That is
    false. It costs a second doc session and an ask, and loses nothing.
  - **A `plan.md` left staged**: harmless for the slice, and a hard kill does it as an interrupt does. The working
    tree has the stamp and the resume reads it, so no ruling is lost. A commit by path leaves it, and one without a
    path takes it along. Until then it blocks another session's merge in the spec repo. Older.
  - **One more run of the docs**: right, at one point of a run. In this sweep it cost a phase, a push and a build
    beside it, and another question took the place of the one that was due.
  - **A push by hand that made a stop needless**: right. The push is followed. The project's check never read those
    commits, and the session is told only that another hand pushed.

  Beside these, each named in a finding here or in another review: the event of a `blocked` fixer lost at a phase's
  gate (W6b's advisory 2); the entry of a cured rollout left open (advisory 5); a question that a kill keeps from the
  operator and that the resume takes as answered by its recommendation, the one over the order among them, a window of
  milliseconds (advisory 7 and 17 of the review of the driver's fixes); and the count of sessions that commit behind a
  delivery, which starts over at 16 of 198 kills in acceptance, as W7 saw: one more round goes out before the stop.

  Not covered: a stop before Delivery's door but in the scenarios with a phase or docs, the fixes pass, a kill inside
  git itself, and a gate that runs a selection.

  **The tests of these fixes.** The numbers hold by `ast`: 50 new, 31 changed, none gone. None of the 31 lost what it
  was there for. Each finding called fixed has a test that is red without its fix, but three: W5's advisory 1, where
  the page says it has one, the question's credit in advisory 7 of the review of W4's fixes, and the fixes pass's half
  of 13. The rules that advisory 18 to 21, and W5's 10 to 12, name are each held.

  - **16. Rules with no test**: of 272 that were broken one at a time, 110 turned no test red, many of which change
    next to nothing. Each works as it stands, and none lets a red out. What a run loses, played, the worst first:
    - the docs' commits in a shared repo are the slice's: never pushed, and the run ends clean;
    - what `note` writes is saved: after a kill, a push by hand is followed by nobody;
    - the wrap-up's commits, and the docs', are noted as they land: one that somebody pushes first is followed by
      nobody (read);
    - rounds that went back are passed over in the search for a failed rollout: Deploy goes out before anybody looked;
    - a fix goes first over a red build alone: any second round goes against the plan's order, with no word;
    - a phase that the operator adds counts as the fix: App is built again without it;
    - a conflict in a repo that is held back does not hand the delivery to the session, and an answer's own conflict
      does;
    - a commit in a shared repo that holds the noted red has the full run made again;
    - a second look at a rollout has the lease, and stands as owed after a kill;
    - only the answers' repos are checked before an answer goes out.
  - **17. Two tests of `test_delivery.py` run the real `project_command.run` with an empty environment.** The fence
    that keeps a broken `_send` in is in `test_project_command.py` alone. Broken with one that signals nothing, such a
    call "would have signalled 75 processes". Run.

  **What holds.** 32 random runs of three repos, with failing rollouts, phases, sessions' commits, stops and pushes by
  hand: each ended, and 31 with nothing unpushed or unfollowed and the right entries. The other is blocking 3. An
  `accept` on another verb or repo covers nothing, and no empty commit was made twice or left unpushed. A push by hand
  of a repo that waited is followed, with a test phase and without. A wrapper is ended by the driver's end, an
  interrupt and the cap, and before a resume installs anything. A file at the root deleted, renamed or moved has every
  suite run, and an immediate second gate runs nothing.

  **For the later items:**

  - **The next fixes**: blocking 6, 7 and W6b's blocking 4 are one question, whose commit a fix is, asked of `own`, of
    the landed ranges and of `git cherry` in turn. Blocking 1 and 3 are another, what a push says of a rollout that is
    not its own. Each is better answered once than mended in three places.
  - **W8**: advisory 6 and 13, and `run-loop.md` on blocking 8.
  - **E2**: a rollout that stays broken with the docs run again behind it; a cure pushed by hand over a `blocked`
    stop; a phase in another repo that is no cure, whose writer strikes the entry; and a red build of the first repo
    while another slice's pin arrives in the second, beside this slice's own change there.

  **What became of its blocking findings 1 to 7, and of advisory 1 to 5, 9, 12, 14, 15 and 17.** Each was played on
  `0f185a2` first and still held, and each fix has a test that was red before it. Two rules make most of them
  impossible: a push's end says that of its own commit alone (§2.6), and a commit is known by its author, second and
  subject (§2.6, *Whose a commit is*).

  - **Blocking 1**: gone. Only a look at the commit whose rollout failed says that it came through. A push that a later
    one overtook before it was followed is looked at too: the older case there, a commit pushed by hand with docs on top.
  - **Blocking 2**: fixed. The entry is known by the push's record, comes back where a phase had struck it for a cure
    that was none, and is a new one where the strike was the operator's answer.
  - **Blocking 3**: fixed. A push out of the checkout is seen by git's own log, whatever the driver had seen standing.
  - **Blocking 4**: gone. An answer is what a phase or a person committed.
  - **Blocking 5**: fixed, as §2.6.2 has it now.
  - **Blocking 6 and 7**: gone. A rebase makes no commit another, and the fix is looked for from the first of a repo's
    red builds in a row.
  - **Advisory 1, 2 and 4**: fixed, 4 in all its three parts.
  - **Advisory 3**: fixed. **Advisory 5**: fixed. The strike comes before the record of the good end.
  - **Advisory 9**: fixed. A tail behind the heading is read, and a row under a row, or `by hand` in no row of its own,
    is an error.
  - **Advisory 12, 14 and 15**: fixed. The question over the order names the fix, says "what may be its fix" of a
    person's commit, and `Go on` says how far it reaches.
  - **Advisory 17**: fixed. Both suites, and the pass's, stand in the one fence.
  - **Of the rules without a test** (advisory 16): the docs' and the wrap-up's commits, a shared repo's among them, what
    `note` saves, the order in a round with no red build, a phase that the operator adds, and the lease of a second look
    have one.
  - **Not asked of this item, and settled by it: blocking 10.** The commit before the slice is found again after a rebase
    by what it is and not by a count (`_move_start`), and it stays below a fix that somebody put on origin alone.
  - **Advisory 6**: its second half is settled. What a session commits and pushes behind the driver's delivery is
    followed by the driver, with a test round behind it. **Advisory 7**: its first case is settled. The operator's own
    fix, pushed out of the checkout, has no full test run made again.

  **What became of the rest**, by the third fixes, as under *Review of the driver's fixes* (W4).

  - **Blocking 8 and 9**: AIWF-367, each played: nothing secret, held back or anybody's goes out by them, and PilotApp meets
    neither. **Blocking 10**: settled by `03190e6`, played.
  - **Advisory 7**: AIWF-368. **Advisory 8 and 11**: AIWF-367.
  - **Advisory 6 and 13**: W8's, and **10** is AIWF-359's.
    *W8, advisory 6*: played at the tip. What a session pushes behind a delivery of the driver's is followed
    by the driver now, since `03190e6`. What it pushes in a round of its own it waits for itself, and the
    driver follows that only where the loop goes round again and it delivers that round. §2.6, step 6, §2.6.2
    and `run-loop.md` § Delivery say that.
    *W8, advisory 13*: the recipe is `trap '…; exit 143' INT TERM`, for all three commands, played through
    `project_command.py` under bash and dash. A `follow` that somebody kills could not tell, where 1 said that
    the build was red, and a trap that returns says that it was delivered.
  - **Advisory 16**: as advisory 25 to 27 of the review of the driver's fixes.
  - **The docs' pages put aside after a kill**, under *The stops, after these fixes*: gone. A doc-writer's round whose
    history row says that it was `done` is taken from its verdict, and its pages land.

- [x] **W6. The fixes pass through Delivery.** §2.8. `fixes_delivery.py`, over the steps of
  `delivery.py`: a red, a red build and the two questions a push can end on are what a `Road` names, the
  run's or the pass's. The pass's own gate and landing are gone, and with them the roles `fixes-gate` and
  `fixes-doc-gate`.

  **What became of the lines left to it.** Each case that is fixed has a test that was red before it.
  - *Left by W3, a red the base has too*: held against a live run on the commit the fixes stand on
    (`RunLoop._red_without`), by the rule the wrap-up's gate goes by. Red there too, it has an entry with a
    card request and holds nothing up. One that the full test run noted is known as in a run, by logs read
    where the closed slice's folder is now: the state has their paths from before it moved, and a log that is
    not found had passed any red for the noted one. Since the review only where its tests are read: else the
    run without the fixes decides.
  - *Left by W3, a criterion that a left-out wrap-up reworded*: left so. Acceptance has ruled it by then, on
    the words it had.
  - *Left by W4, a way into Delivery with no red phase and no question*: the pass has a loop of its own,
    `fixes_delivery._round`, and neither `_answered` nor `_unlooked` is asked in it.
  - *Left by W5, the event of a failed rollout*: entered as an event, once a commit, and struck at the pass's
    end with what became of it, since the operator was asked.
  - *Review of W5, blocking 1, for the pass*: it does not end silent over a failed rollout, since that stops
    it with a document. The run's half is fixed since, under that review.
  - *Review of W4's fixes, blocking 2, in the pass*: a repo is owed its follow from when the pass first
    has it ahead, before the hold and the checks, so a push somebody makes by hand over a stop is followed.
    The run does the same since, from when a step lands the commit.
  - *Review of W3's fixes, advisory 19*: all three. A fix in a shared repo is told to the session as its to
    make, known by the verdict's `commits` (L21), gated and pushed with the rest; left out, it stays, and the card says so.
    The dispatch names the redactor and the `Never print:` paths. A fix committed in the spec repo, or in a
    shared one, before a stop is offered by name to the session of the pass that starts over, and counts where that one reports it (L21).
  - *Review of W3's fixes, blocking 3's half*: `put_aside.leave` where the branches are cut anew, with what
    `put_aside.own` read as the session ended. A person's commit there is never taken into the base, since the
    pass pushes its own alone. A commit the session made outside its branches is kept too. Once the delivery
    has begun, what is on the branch is the pass's.
  - *The same review, the `left_out` switch and `let_out.py`*: a pass that starts over keeps what its session
    entered as owed. The hold asks about nothing the store held as the pass began but where the pass wrote on
    it since, by `let_out.raised`.

  **Left by W6**, each for the item that owns it.
  - **Since the fixes of its review** the record of a repo in `fixes` has `out`, `left`, `kept_on` and
    `taking`, since the third fixes `undone`, `there` and `rebased` too, and `theirs` and `kept` are gone; `fixes` itself has `branch` and `noted`, a push `asks`, and
    `delivery` `table_left`, `table_read`, `retired` and `table_told`, with `about` on a stop. No reader of W7's takes any of them.
  - **W7**: the pass's gate and its rounds are Delivery's to the readers: `delivery-gate` rows under the
    step `fixes`, and rounds with `pass: fixes` behind the run's own. `fixes-gate` and `fixes-doc-gate` are
    history. New are a round's `again`, `late` and the outcome `left_out`, a push's `went_on`, `fixes_left`,
    and in `fixes` what `runner-state.md` lists; `rollout_failed` is a reason of the pass's alone. A stop of
    the pass is in `fixes`' `stops`, not in `bailouts`. A pass that an older plugin stopped at its `landing`
    is taken up in the delivery.
  - **W7, from the fixes of the reviews of W4's fixes and of W5**: new are `only` and `stood` on a round,
    `stood` and `ahead_of_order` on a push whose build was red, `let_through` in `delivery`, and
    `owed_to_push` beside it. A push whose rollout failed has another row with the same commit in each later
    round, where the driver looked at it again: no push was made, so a count of pushes goes by the commit.
    `unsettled` is there from the first phase that lands, before any round. `delivery_red` is two questions
    now, the second about which repo goes first. `since` on a full run can be empty.
  - **W8**: this repo's `CLAUDE.md` does not list `fixes_delivery.py` either, nor `check_table.py`. `run-loop.md` § The fixes
    pass is rewritten, and its *Delivery* has grown by the two paragraphs on a failed rollout and the one on a
    fix in another repo. `close-out.md` § Who writes what has the driver's entries as they are by now.
  - **E2**, beside scenario 10: a pass whose check holds the push, answered `Accept it` and `Leave the fixes
    out`; one whose rollout fails with a second repo behind it; and a slice run between a stop of the pass and
    its answer, in the same environment, whose base has nothing of the fixes meanwhile. What is cleared by hand
    is cleared on `phase/<slice>-fixes`, which the document names. And a slice that retires a check with its
    script, answered `Retire it`.
  - **E2, from the fixes of the reviews of W4's fixes and of W5**, beside what *For the later items* of both
    name: a rollout that stays broken to the end of a run, read in the document the operator gets, with what
    the session wrote into it; an answer to a failed rollout committed over the stop, with a third repo that
    has to stay back; a fix in a repo that holds more of the slice, against the plan's order, answered both
    ways; and a hit let out by `Accept it`, which the close-out shows.

  **The hole in the scan** (W4's blocking 13): an edit of `.aiworkflowrc` could take a check off a repo's
  entry before the driver's next start, and an entry a slice added with no `before` took `others` off that
  repo. Closed the way the review of P1's fixes takes, with the checks alone held and `push` and `follow` read
  from the tree, but for two things (`delivery._before`).
  - **The checks are those of the last commit that the primary repo's base shared with origin as the driver
    first asked, not `origin`'s before each push** (`check_table.py`). Once the first
    repo's push is out, origin has the slice's table, and the second repo would go out by it: a check gone from
    PilotDeploy's entry, or an entry added with none, is seen by no scan of PilotApp's own push. That commit
    follows origin's where the driver takes them in before the slice's first push. It was "the commit before the
    slice" first, which let through what blocking 13 to 15 of the review of W6 name.
  - **The slice's fixes pass** has one of its own, and beside it what the slice took off its own pushes.
  - **The tree's own checks run beside them**, so that a check a slice adds reads its own push, and a
    project's first table needs no case of its own.
  - **A slice that changes the table on purpose**: one that changes or retires a check has the old one run
    before its own pushes still. Where that cannot run any more, as with a script the slice deleted, the push
    is held, and the document offers `Retire it` where `Accept it` stood: a person's answer, by which the slice
    and its fixes pass go out without that check. One the table still names is passed by nothing but itself.
    The operator reads in the close-out which checks the table lost, and which one was retired.
  - A table that does not read at that commit is read at the last one before it where it did.

  **Review of W6** (`659b4f4`, with the hole in the scan, `b273e75`; read 2026-12-24): 16 blocking findings,
  22 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `b273e75`, over real git with
  stub commands, and each blocking case again at `a66031b`, the branch's tip as this was written, with the fixes of
  the reviews of W4's fixes and of W5 and with W6b in: each still holds there. The scripts, with a README, are in the
  shared home, `.pilot-xfer/tail-redesign/t6/w6-review/`. The suite is green at `b273e75`, 2,525 passed, and so is the
  linter: the one message that was changed after the last full run broke nothing.

  **What is on origin is not always what the pass believes is there.** 3,184 runs over 31 scenarios were stopped at
  5,171 points, and 108 more with a person's act over the stop. In all of them the lease was held over each push
  and each follow and was free at the end, no commit was pushed twice, and nothing went out that the gate and the
  checks had not read. `--leave-out` and `--go-on` outlive every stop once they are on record, but for blocking 6.
  What does not hold is what becomes of a push that is out, of a fix that is not, and of a commit that somebody
  else has a hand in.

  **Blocking, the pass and origin** (`659b4f4`, `fixes_delivery.py`):

  - **Blocking 1. The pass ends with exit 0 and `landed` over a red build, a failed rollout or a push that
    nobody followed.** `FixesLeftOut` ends the whole pass, whatever a repo that is out is still owed.
    - Run: App is out and its build red, or its rollout failed, and the pass stops. The operator answers `Build
      it again`, or `Look again`. Lib's origin has moved in conflict meanwhile, so Lib is left out, and the answer
      is never carried out. Exit 0, `landed: B1`.
    - Run, with no stop at all: the test-fixer's commit on App's red build turns its lint red. Its commit is left
      out, and nobody is asked about the build. The same where that commit conflicts with origin.
    - Run: a halt during App's follow, then the same conflict in Lib. App is never followed.
    - §2.8: "What only the operator can rule on stops the pass". §2.6: "What is followed is every commit of the
      slice's that reached origin".
    - A stop stands for hours while origins move, so this one will come.
  - **Blocking 2. What a check holds, or what the operator had left out, goes out with another slice in the same
    environment.** See the calls. It needs two slices in one environment.
    - Run: the pass stands on `owed_hold` over a password in its fix. Slice 075 runs whole meanwhile, exit 0,
      asks nothing, and pushes the fix with its own phase.
    - Run: 075 stands stopped with a phase merged, and the operator answers `Leave the fixes out`. The fix stays
      on the base, and 075's resume pushes it. The card alone says that it "goes out with the next push there".
      The document had promised that it "is taken out of the base again", and says so too where the other commit
      is on record already.
    - Run: 075 stands stopped inside a phase, on a branch cut while the base held the fix. The base goes back, the
      card says that the branch keeps the fix and no more, and that phase's fast-forward brings it in again. On
      origin, and nobody was told.
    - Run, the other way round: the pass taken up pushes 075's phase before its review, or the password that 075's
      own hold stands on.
    - §2.8: "What is not on origin yet is left out". `fixes_delivery.py`: "The pass pushes its own commits alone".
  - **Blocking 3. After a stop in the test-fixer's round its commit counts as somebody else's, and the refused
    fixes stay on the base.** `_look` runs before `finish_open_round` does, and puts the commit in `theirs`.
    - Run: an interrupt or a kill behind the fixer's commit, then the plain command. The fix is carded as red and
      `main` keeps it. The log has a commit "that are not the pass's" on that base, of one that the driver had
      taken back by then. The same after `--leave-out`, at every point from that commit to the round's
      record.
    - `run-loop.md`: "Each base goes back to the commit the fixes stand on". The round can take an hour.
  - **Blocking 4. Work is lost, three ways.** Rare, each.
    - Run: a person has Lib on the fixes branch. `--leave-out` takes App out, and stops on `git branch -f` in Lib.
      Somebody commits on App's base, and the next command points App's fixes branch at that commit. The fix is on
      no branch, and that commit is off the base. A kill between the two does the same.
    - Run: a check holds the push, and its document says that it "is put right by hand". The clean-up is committed
      on the fixes branch, which the document names. It goes with `branch -D` or `branch -f`, with no word, whether
      the check then passes or the fixes are left out.
    - Run: both bases are reset to origin by hand. The branches, the only copy, are deleted, also under
      `--leave-out`, whose option says that the fixes stay on the branch.
    - `run-loop.md`: "the branch keeps them". `runner-state.md`: what the driver cannot tell for its own keeps a
      branch.
  - **Blocking 5. The landing of a left-out wrap-up is recorded without its commits.** Rare.
    - Run: a check holds one of the picked commits, and the operator clears it by dropping the commit. The other
      goes out. The event reads "2 commit(s) in App", and the dropped commit's own entry is struck as fixed, with
      a commit that is not on origin. `_fixes_record_landing` never reads `gone`.
    - `run-loop.md`: "A fix that landed is ruled carried out".
  - **Blocking 6. An interrupt once the pass is `done` starts a second pass, which pushes what was refused.** The
    window is milliseconds. `_fixes_were_over` is asked only behind a kill that left no exit on record.
    - Run: `--leave-out` at an `owed_hold`, an interrupt behind the last save, the plain command. A new session,
      both fixes on origin, and the entry not asked about again. This is the bug the item found and called its
      worst, by the other door.
    - §2.8 has `fixes --leave-out` be the answer "which ends any of these stops".
  - **Blocking 7. `--leave-out` rules on a push that nobody can vouch for.** Rare.
    - Run: the push goes out, the connection drops, and origin cannot be reached in three tries, nor at the
      answer. The failed fetch is a line in the log. The fix is carded as left out, and it is on origin, unfollowed.
    - §2.8: "What is not on origin yet is left out".

  **Blocking, what the pass holds back and what it says** (`659b4f4`):

  - **Blocking 8. The hold does not hear what the session says on the entry it is fixing.** `_hold` passes over
    every entry the report had as the pass began, and every ruled one. Rare.
    - Run: B1 is in a sensitive area. The session marks it `--unsettled push`, a verb its dispatch lists, and the
      tool answers that "the operator is recommended to stop the slice". The password goes out, exit 0, `landed:
      B1`. The same with `amend B1 --due push`. An entry of the session's own does hold.
    - `close-out.md` has a later observation on an entry be a note on it, "never a new entry".
  - **Blocking 9. `fix now` on an entry of the pass's own cannot be carried out.** Each time it is the answer.
    - Run: the entry goes into the second document and is answered `Agree` to `fix now`. `close_out.py fix-now`
      ends with exit 2, "B2 holds no ruling", and `rule` too. Only `strike` is taken, so the entry is closed with
      nothing fixed.
    - `close-out.md`: "Its answers are carried out as the close-out's are, a `fix now` among them by the fixes
      pass".
  - **Blocking 10. A fix with one half on origin comes back as one that did not land.** It needs an entry fixed in
    two repos.
    - Run: the first repo is out, and the second is left out by a red gate or by the operator. The card says that
      the fix "did not land in the fixes pass", and names nothing of the half that is out. Behind the red gate no
      line of the report does either.
    - `run-loop.md`: "What is on origin stays, and is recorded".
  - **Blocking 11. A shared repo's fix that another session pushes before the delivery first looks is not
    followed, and is recorded as not pushed.** Rare: no shared repo with a `follow` is known.
    - Run: no `follow`, and the entry reads "not on its upstream, so no commit is recorded" of a commit that is on
      origin. The same push made over a stop is followed.
    - §2.6, step 6: "whoever pushed it". So blocking 2 of the review of W4's fixes is covered in the pass but for
      this.
  - **Blocking 12. A fix that breaks a suite the full run noted goes out with no run without the fixes.**
    `_passed_over` comes before `_red_without`. Rare: a suite whose runner the driver cannot read, noted.
    - Run: with nothing noted the fix is carded. With the suite noted as a flake it is on origin, with no run
      without it and no test-fixer.
    - §2.8: a red "is held against a live run on the commit the fixes stand on".

  **Blocking, the hole in the scan** (`b273e75`, `delivery._table_was`). For the cases that blocking 13 of W4
  names it is closed: 19 edits of the table, committed and not, with a phase in the primary repo and with none, in
  72 plays, let nothing out, where 44 of them did on the commit before. Three cases are left:

  - **Blocking 13. "The commit before the slice" is the one before the first phase that landed in the primary
    repo, and an edit made before that takes the scan off.** Four ways, each over the real `run()`, with a planted
    word on origin and exit 0:
    - an earlier slice in the environment took the scan off, was held by it, and stands stopped. The next slice
      lands a phase and pushes both, unread;
    - the same with the earlier slice's repo under `## Push holds`;
    - a slice with no phase in the primary repo, whose docs commit the edit. A review's fix phase then lands there,
      and its base takes the place of `table_at`;
    - a phase in another repo whose session commits the edit on the primary's base, before a phase lands there.
    - `run-loop.md`: "A slice can add a check to its own pushes and take none off … any session can have edited it
      there". C6 and R9. Rare, since each takes an edit of the table.
  - **Blocking 14. The slice's own fixes pass goes out without the check that the slice took off.** Its "commit
    before" is the one its fixes stand on, which has the slice's table.
    - Run: the word goes out with a fix, no check runs, and no line says so.
    - `project-contract.md`: such a check "still runs as it was before each push of that slice's". Rare, for the
      same reason.
  - **Blocking 15. A broken table that origin brings in stops the run for good.** New with this commit.
    - Run: origin's commit breaks `.aiworkflowrc`, and the driver takes it in. Put right here, on origin too, and
      pulled in by hand, each resume ends with exit 3 on a commit that nobody can change. On the commit before,
      the first of the three ends it. Only a push of every repo by hand gets past, and no message says so. Rare.

  **Blocking, a ruling of the run's** (`659b4f4`):

  - **Blocking 16. A red that the operator accepted in the run has the pass go over any red of that suite, with no
    question.** The plan's `- accept app test` is read by the pass too.
    - Run: Delivery's gate is red, `Go on` puts the bullet in the plan, and the run ends. A fix ruled later turns
      App's build red on a test that nobody has seen. Exit 0, `landed: B1`, and the record has "gone on over at the
      operator's word". With no ruling the same build goes to the test-fixer. Red at the pass's own gate the fix goes
      out too, which the pass of before did as well.
    - §2.8 has a red build that the fixer does not settle stop the pass. What the operator agreed to was that "the
      slice goes on to its push with it". It comes with every red build behind such a ruling.

  **Advisory, the pass** (`659b4f4`):

  - **1. A fix that is on origin is carded** where two commits were squashed to clear a hold ("its commit was taken
    out of the base branch"), and where one of two was pushed by hand. Run.
  - **2. A kill between a red build's record and the exit has the plain command push an empty commit**, which
    nobody asked for. The run has the same (advisory 7 of the review of the driver's fixes). Run.
  - **3. A kill between the merge into the base and the save of `tip`**, with a commit by hand on top: the fix is
    carded and the base keeps it unsaid. With a push by hand, the entry says "not pushed". Run.
  - **4. A rebase onto origin that a kill cut short** stops the pass as "another run's branch", and `--leave-out`
    fails too until somebody aborts it. The run's half was in the last review. Run.
  - **5. A kill between a branch's cut and its record cards every fix untried**, and leaves the repo on the fixes
    branch. Older. Run.
  - **6. Lines that are off**: "its build red, and gone on over" of a green build whose rollout failed; "pushed by
    another hand" of the wrapper's own push; `landed: B1` with no commit where the project does not push; a failed
    rollout entered twice, one of them left live. Run.
  - **7. Matching by subject takes one commit for another** where somebody's commit on origin has the fix's
    subject, and loses a test-fixer's commit that was reworded by hand. Contrived. Run.
  - **8. An interrupt of the session's own dispatch loses what it is known to have made**: `own` is set and not
    saved there, so its commit is put aside as somebody's and put to the operator. Behind a halt it is right. This
    is what is left of blocking 3's half of W3's fixes, with two small windows: behind a kill between the session's
    end and the merge a commit by hand on the branch goes out with the fixes, and the clean slate aborts a
    cherry-pick that a person has half resolved. Run.
  - **9. An owed entry of the pass's is put without its own options**, where the run's hold prints them, and one
    answered `Go on` is asked again by the `asks:` line at the end. Run.
  - **10. `Leave the fixes out` is missing** from the stop on a service's memory and from one that holds an action
    alone, where §2.8 has it "with every stop that leaves a repo unpushed". The skill has no line for the first.
    The first read, the second run.
  - **11. The documents open with "only these fixes wait"** where fixes are on origin already. Run.
  - **12. The card for a red build has the question's title** and can recommend another build, and names no test
    where the listed ones pass here. A left-out entry's card does not name the branch that keeps the fix. Run.

  **Advisory, the hole** (`b273e75`):

  - **13. Nobody is told that a slice took a check off**, but by a stop on that check. Its own push is read, clean,
    and the next slice goes out unread. No review reads an edit of the wrap-up's or the docs'. Run.
  - **14. The table is held, and not the script it names.** A commit that has the script print "clean" lets the
    word out. It was so before. PilotApp runs origin's copy, and `project-contract.md` does not tell a project to,
    so the contract alone does not hold C6. Run.
  - **15. The stop on a retired check offers two ways out that do not work** where its script is gone. See below.
  - **16. It fails open**: a start commit that the clone does not have, or a phase with no range on record, reads as
    a project with no table, and no line says so. Run.
  - **17. "From the next slice on" is false for the slice's own fixes pass**, and "put back" for a check whose
    script comes from origin. Read.

  **Advisory, a run and a pass** (`659b4f4`):

  - **18. Nothing refuses `run --resume` over a stopped pass.** The run takes the pass's round for its own and asks
    as a run, and `--leave-out` is refused from then on. `wait` names the right command, so it takes a mistake. Run.
  - **19. The record says "gate green over it" where the gate passed over a red**, and the card "nothing shows it red
    without them" beside a log that is red on another test. Run.
  - **20. A pass that the released plugin was killed in between its push and its save** is recorded as not pushed, and
    its build is not followed. Around the release alone. Run.

  **Advisory, the tests:**

  - **21. Rules of the pass with no test**, of 183 that were broken 74, the worst first. On the code as it is each
    holds, where it was played:
    - the run's own pushes are not the pass's: broken, a red gate and nothing pushed is recorded as `landed`. No test
      has a pass behind a run that delivered;
    - an outcome that is neither green nor red on the base does not excuse the red;
    - a base that moved behind the gate is gated again before its push;
    - one of two fixes on origin does not count for both;
    - a person's commit on a fixes branch is not taken into the base (`take=False`), nor a branch of theirs deleted;
    - a commit that changes `slices/` alone is no fix in the spec repo;
    - a pass killed at its start is not over, and a round of the test-fixer's that was cut short is taken up.
  - **22. The hole's**: 7 of 20 broken rules turn no test red. Five count: `_dropped` in the pass's document, the
    pass's own `table_at`, `_unread` by the old table, a start commit without the file, and a `delivery` that is no
    table.

  **A slice that changes the table on purpose.** A check added, an option added, a first table, an entry removed,
  a path put right and another order all deliver. A check that both tables name runs once, and twice where they
  write it differently. **One that retires a check with its script** is held. `Accept it` holds again, since the
  check cannot run to read it. A commit that puts the script back lets the slice out, gated again. Nobody is
  reminded to take it out later. The next slice then goes out without the check, as meant. Where the check takes
  its script from origin, the first repo's push takes the script away, and the second repo is held until it is
  pushed by hand, which is followed since `4a17253`.

  **The commit before the slice, or `origin` before each push.** Of nine cases (`hole/policies.py`) the word got out
  in eight as built, in four by `origin`'s table, and in two by the last commit shared with origin as the driver
  first asked, kept for the slice and for its fixes pass. That one is in the code already, as the way of a slice
  with no phase in the primary repo. The reason given against `origin` before each push is right: the second repo's
  push would go by the slice's own table. It speaks for the shared commit as much. The two that it lets out are an
  edit pushed by hand before the driver first asks, and a base with no branch on origin, which preflight refuses.

  **The inherited lines.** Every line left to W6 has its bullet, and each case called fixed was broken again:
  13 of 14 breaks turn a test red. The bullets hold but for these: blocking 2 of the review of W4's fixes (blocking
  11), blocking 3's half of W3's fixes (advisory 8), and "`let_out.py` has no say" (blocking 8). *Left by W6* is true
  for W7 and W8. E2's lines want more, below.

  **The calls the session reported.**

  - *A red gate, or an origin the driver cannot take in, asks nobody.* Right by §2.8, but for a push of the pass's
    that is out (blocking 1) and an entry with a half on origin (blocking 10).
  - *`Go on` over a red build files a card.* Right. The run-slice session files it before it gives the answer, so
    a death in between loses nothing. The card's text is advisory 12.
  - *The fixes stay on the local base during a stop.* **Wrong where another slice runs there.** Its phases stand on
    them, and neither its review nor its Acceptance is told. Its Delivery pushes them, with no question where no
    check of the project's reads the push. Where one does, that slice's operator is asked about a commit of the
    first one's, which the document does not name, and after `Leave the fixes out` the check holds that slice at
    every resume. The pass, taken up, finds them pushed "by another hand".
  - *Fixes that somebody else's commit now stands on go out with the next push there.* **Wrong for what a check
    held or the operator refused.** A check of the project's holds the next push as well. What `owed_hold` found
    goes out with nobody asked (blocking 2).
  - *The driver delivers the fixes also where the plan had the slice delivered by hand.* Right. A repo under `##
    Push holds` is neither branched nor pushed. The plan's reason is in no line.
  - *What the pass enters is put in a second document.* Right as an idea, with the dead end of blocking 9 and an
    entry put twice (advisory 9). No loop was found.
  - *A criterion that a left-out wrap-up reworded stays reworded.* Right: Acceptance ruled on the words it had.

  **What the changes to `delivery.py` did to an ordinary run: nothing**, but for a sentence of one option and a
  hyphen. 90 whole runs were played at `3463707` and at `659b4f4`, and compared by their exits, the order of what
  they did, `state.json`, the documents, the dispatches and the log: 86 are the same, and the other four differ in
  `Clear it` alone, which lost "the run resumes". 268 stops in 29 of them ended the same on both. `b273e75` changes
  none of the 90. The pass's repos (`_pass_repos`) are held inside `_scoped` alone and never reach `state.json`. Of
  50 passes behind 25 ways a run can end, only blocking 16 went wrong.

  **The tests W6 changed.** By `ast`: 72 new in `test_fixes_delivery.py`, 12 new and 6 changed in
  `test_run_loop.py`, and two gone, one of them renamed and the other turned round on purpose. Three things are held
  by nothing any more: that each repo's own gate is on record, that a pass writes one row for a gate, and that no
  gate runs where nothing was ruled, since the pass does not fill what those tests count.

  **What holds.** Each answer of each document reaches a command that is accepted, but for blocking 9's. One `Leave
  the fixes out` ends the pass, whatever the document's other asks were answered. A `landing` that an older plugin
  stopped in is taken up and delivered. Of 108 runs with a person's act over a stop (nothing, a commit, a push, a
  rebase, a reset, a moved origin, by each stop and each answer) only the reset lost anything. A start of the slice
  that moves, by origin taken in, a rebase, an amend or a reset with cherry-picks, keeps the check, and the range it
  reads is the one that goes out.

  **What was not proven.** Most of the sweep took every second point. PilotApp's own table and scan were not run
  over these cases, nor its scan's reading of `Accept it` in a document of the pass's.
  `test_a_kill_behind_the_end_begins_no_other_pass` was red once, with many rules broken at once, and with no single
  one of 16 of them, nor unbroken. Nobody found out why.

  **For the later items:**

  - **E2**: an entry fixed in two repos, the second left out; an answer to a red build of the pass's with the other
    repo's origin moved in conflict meanwhile; `fix now` on an entry of the pass's own; a second slice stopped
    inside a phase while the pass is answered `Leave the fixes out`; an interrupt behind the test-fixer's commit;
    and a slice that retires a check together with its script.
  - **W8**: `project-contract.md` has to tell a project that the scan's script is as open to a slice as the table
    was, and that a script goes one slice after its check.

  **What became of the findings of the review of W6.** Each was played on the branch's tip first (`04eb97f`), and each
  still held there. Each one called fixed has a test that plays its case and was red before it. What makes most of the
  first eleven impossible is one change: **the fixes stand on their own branch until they are pushed** (§2.8). The base
  has them for as long as one of the project's checks or a push takes, and is back where it was after.

  - **Blocking 1**: fixed. A leave-out ends what is not on origin, and the round goes on over what is out: each push is
    followed to its end, and a red build or a failed rollout is asked about. Its document says what was left out
    meanwhile. A test-fixer's commit that did not go out behind such a push is kept on `aside/<slice>-fixes`.
  - **Blocking 2**: gone. Nothing of a stopped pass is on a base, so no phase stands on it and no other push takes it.
    The other way round, commits on a base that origin lacks and that are not the pass's stop it (`blocked`) until they
    are out: a run's phase before its review, or what that run is held on.
  - **Blocking 3**: gone. What is on the branch is the pass's, whoever made it, and a test-fixer's round that was cut
    short is finished before anything is said of its commits.
  - **Blocking 4**: gone, all three ways. No branch is moved over another commit, what a person commits on the fixes
    branch goes out with the fixes or stays there with them, and a base that is reset has nothing to lose. The branch
    is deleted once origin has all of it, and not before.
  - **Blocking 5**: fixed. The event names what landed and what was taken out by hand, and no strike by a commit that
    was taken out comes back. With none left the landing is carded.
  - **Blocking 6**: fixed. Whether the pass was over is asked behind every end but its own exit 0.
  - **Blocking 7**: fixed. Where the end of a push was not seen and origin is out of reach, the pass stops (`blocked`)
    with the leave-out on record, and the plain command carries it out once origin answers.
  - **Blocking 8**: fixed. An entry that was there before holds too where the session wrote on it, since the pass
    began, that it holds the push up. The document quotes what was written.
  - **Blocking 9**: fixed. `fix-now --word` takes the answer in the second document as the entry's ruling, and from
    there it is an entry like any other. Only a person's answer counts, as before.
  - **Blocking 10**: fixed. What became of an entry is read off origin commit by commit, and the card of one with a
    half out names both: the commit that is on origin with how its push ended, and the branch that has the rest.
  - **Blocking 11**: fixed by the same. A commit of the pass's that origin has and that no push of the driver's
    carried is owed its follow, whenever and by whomever it was pushed.
  - **Blocking 12**: fixed. A suite that the full run noted is passed over without a run only where the tests are known
    to be the same ones. Else the run without the fixes decides, and red there it gets no second entry.
  - **Blocking 13**: gone. The table before the slice is the one on the last commit that the primary repo's base shares
    with origin as the driver first asks, kept from then on (`check_table.py`). An earlier slice's edit that never went
    out is not on it, nor one that a session of this slice made ahead of its first phase.
  - **Blocking 14**: fixed. What the slice took off its own pushes runs before its fixes pass's too. It is told by where
    the run last asked, so that a check which a later slice retired on origin does not hold the fixes.
  - **Blocking 15**: gone. A table that does not read at such a commit is no stop: it is read at the last commit before
    it where it did, and the log says which.
  - **Blocking 16**: fixed by a rule less. The pass reads no `accept` ruling of the plan's.

  - **Advisory 1 and 7**: fixed. A commit is known again by its author and the second it was made in, as `Take it out`
    knows one, then on the pass's branch by its subject or its entry, and one squashed into another by what it changed.
    On origin a subject alone counts for nothing.
  - **Advisory 2**: fixed, in the run and in the pass. A red build counts as asked about once the stop is on record and
    an exit put it. So is the first half of advisory 7 of the review of the driver's fixes, and all of its advisory 17.
  - **Advisory 3 to 5**: gone, the first with the merge. A rebase of the driver's that a kill cut short is taken back at
    the next start, by a mark that a person's own rebase does not have. A repo is on record before its branch is cut.
  - **Advisory 6**: fixed, each line of it.
  - **Advisory 8**: `own` is saved as the session's dispatch ends. The two small windows stand: they cost a line, and
    each needs a person at work there in the seconds between a kill and the next start.
  - **Advisory 9 to 12**: fixed. The options an entry has of its own are in the document's text. For a red build the
    skill has the card's title and body made of the facts, and the document names the tests the build listed.
  - **Advisory 13, 15, 16 and 17**: fixed. The operator is told of a check that a slice took off or changed, by an event
    in the close-out. `Retire it` is the answer to a check that went with its script (§2.6). Nothing fails open without a
    line in the log.
  - **Advisory 14**: W8's line, as the review has it. The contract alone can say it.
    *Done*: `project-contract.md` § Delivery, *What a slice can do to its own checks*: the driver holds the
    table and not the script, a project runs the script as origin has it and has the scan take a change of
    itself for a hit, and a script goes one slice after its check, or by the operator's `Retire it`.
  - **Advisory 18 and 19**: fixed. `run --resume` over a stopped pass is refused.
  - **Advisory 20**: fixed by reading origin: a pass that the released plugin was killed in is taken up on its branch,
    and what is on origin is followed.
  - **Advisory 21 and 22**: each rule named has a test, and so have the three things under *The tests W6 changed* that
    nothing held any more.

  **Stops and kills.** A real pass over real git was stopped at every step of 56 scenarios, by a kill of the driver
  alone and with its container, an interrupt and the halt, and taken up by the plain command: 14,474 runs, 24,314
  stops. All but 12 end as the unstopped pass does. Those 12 are a driver killed together with the session that makes
  the fixes, or before what that session made was on record: its work is put aside with an event, and made again, as
  `runner-state.md` has it. A first sweep over the same steps found two windows, both closed since: a question on a red
  build that was on record and never put, and the store writes of a landing brought back twice. 144 more runs have a
  person's act over each kind of stop. No commit was lost or pushed twice, and none was pushed unread or without the
  lease. The run's own sweep, each seventh stop of nine scenarios, ends no worse than on the commit before.

  **The tests.** 46 rules of the pass's delivery and 47 of the table were broken one at a time, and each turns a test
  red but two, which change no outcome: a guard of the table's, and the bound that keeps the run's own pushes out of the
  pass's, now that what is out is read off origin.

  **Calls this page does not rule.** Those that change what the operator sees or does at a stop come first.
  - **The fixes are on their branch over a stop**, and the base is without them. What is cleared by hand is cleared
    there, and the document says so.
  - **Commits on a base that are neither on origin nor the pass's stop the pass** (no longer: the third fixes have it go
    out beside them, under *Review of W6's fixes*) (`blocked`, exit 3), as another run's
    branch does, where they went out with the fixes before. Left out instead, an answered fix would come back as a card
    because another slice stood stopped. Where they were there before the branch was cut, it is a card still.
  - **`Leave the fixes out` can be followed by one more stop**, on a red build or a failed rollout of what is out
    already. It answers for the push the pass stopped on, and for no other.
  - **`Retire it` stands in the place of `Accept it`** on a check that the table names no more, takes a person's answer
    alone, and holds for the slice and its fixes pass. C6 and R9 stand: a hit is a stop, and nothing a slice commits
    lets a push past one.
  - **The operator reads of a table that changed**, by an event, whether the change was meant or not.
  - **A red the operator accepted in the run comes back in the pass** where a build is still red on it: the pass cannot
    tell that red from another without a rule more.
  - **A card names the branch that has its fix**, so a later pass of the slice cuts `…-fixes-2` where it deleted that
    branch before.
  - **A document over an action or a container's memory offers `Leave the fixes out`** beside the action.
  - **The check's table follows origin until the slice's first push.** So a check that another slice retired meanwhile
    is retired here too, by its own scan's leave.
  - **A second fixes pass does not run what the first one's fix took off.** The operator was told of it by then.

  **Of the other review's findings**, *Review of the driver's fixes*: the first half of its advisory 7 and all of its
  advisory 17 are settled by advisory 2 here. The second half of 7, a commit made on the base during the last look,
  stands. Nothing else of it is touched: its blocking 13 stands in the run, where the pass reads a noted red its own way
  now.

  **For the later items, from these fixes:**
  - **E2**: *Left by W6* has what to play and where the fixes stand. A slice stopped with a merged phase while the pass
    is answered: the pass goes out beside it, since the third fixes. The scripts that the findings above alone used are
    gone from `t6/w6-review/`. The sweeps are there, and a person acts in them where the documents now send one. Its
    README has what these fixes renamed.
  - **W8**: `check_table.py` is new. `run-loop.md` § The fixes pass has the branch, the base and what became of a fix in one
    bullet, and § After the last phase, *Delivery*, has the table under its step 3.

  **Review of W6's fixes** (`0f185a2`; read 2026-12-24): 10 blocking findings, 22 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `0f185a2`, over real git with stub
  commands. The suite is green there, 2,716 passed, and so is the linter. The scripts, with a README, are in the shared
  home, `.pilot-xfer/tail-redesign/t7/w7-review/`. The fixes hold where a pass is alone in its checkouts. What does not
  is what another session finds there, which commit stands for a fix that is gone, and by which table a commit goes out
  that a check has held.

  **Blocking, the pass beside other work:**

  - **Blocking 1. What a check holds stays on the base where anything moves the base while the check runs.** `_give_back`
    then leaves the base as it is, and no line says so.
    - Run: a session commits on App's `main` during the check, which finds a leak. The document says that "the base branch
      is without them", and `main` has the fix. `Clear it` on the branch it names ends in `blocked` over "2 commit(s) that
      are not the fixes pass's", the fix among them: "Take it up once they are out, by the run that made them or by whoever
      did". Pushed as asked, the leak is on origin, and the pass records `landed`.
    - Run: a `git pull --rebase` there during the check, and `Leave the fixes out`. The card names the branch alone, and
      the next slice pushes the fix with its own phase, exit 0, nobody told. With no hit at all the pass stops on its own
      rebased fix as somebody else's, at each start.
    - Run: the driver and its container are killed in the check, and another slice starts before the pass is taken up. It
      builds on the fix.
    - `run-loop.md`: "After it the base is back where it was, unless origin has them". Rare: the act has to fall into one
      check. No test moves a base while it is lent.
  - **Blocking 2. A pass that stopped in its test-fixer's round leaves the repo on its own branch, and another slice's
    resume works there as on its base.** `_stand_down` leaves it on purpose, and `run --resume` does not look at the branch
    that is checked out. A new run is refused there (read).
    - Run: slice 075 has a phase in Lib and stands at a question of its own. 074's pass is interrupted, or killed, in the
      fixer's round. 075, answered and resumed, gates 074's red fix, has its own test-fixer commit on 074's branch, and
      brings `main` to that fix. Its operator is asked about the red with no word of 074, and `Go on` puts the red fix on
      origin. The same with both drivers alive.
    - Run: uncommitted edits of that round go out in a commit of 075's phase.
    - *For the changelog*, W6: "what a stopped pass holds back goes out with no other slice". It takes two slices in one
      environment and a stop in a round that can last an hour. Pilot's halt is no such stop, since the round ends first.

  **Blocking, what became of a fix:**

  - **Blocking 3. A fix that was taken out is struck as fixed by another slice's commit.** `_same_entry` looks through all
    that the branch has since the cut, which holds origin's commits once they are taken in, and each slice has a B1.
    - Run: a check holds the push, the operator drops B1's commit, and origin brought another slice's "B1: the export
      writes its header once". The entry is struck by that commit. Where that one's build is red, the pass asks about it and
      pushes an empty commit on top of it.
    - Run, with no hand and no stop: the driver's own rebase drops the fix, as origin has the same change, and the other
      B1 takes its place.
    - *What became of the findings*, advisory 1 and 7: "On origin a subject alone counts for nothing". PilotApp's `main`
      got four commits that open with `B1:` in the twelve days before this. With the rule off, or wider, no test is red.
  - **Blocking 4. A fix that was reverted is struck as fixed.** `Revert "B1: …"` names the entry, and counts as one more
    commit of it.
    - Run: reverted on the fixes branch, where the document sends whoever clears a hold, the entry reads "fixed in the
      fixes pass" with both commits, and origin's tree has nothing of the fix. The same for a commit that a left-out
      wrap-up's landing picked.
    - Run: reverted on origin after a red build, the driver pushes "Build … again" on top, that build is green, and the
      entry is struck, "its build and its rollout followed to their end".
    - §2.8: "Origin says what became of a fix". In a run Acceptance would see it, and the pass has none. Rare.
  - **Blocking 5. A fix that is on origin is carded as "taken out by hand".** The mildest of these: a card for work that is
    done.
    - Run, with no hand and no stop: another session made the same change on origin and then changed a line beside it. The
      driver's rebase drops the fix, and the card says that it "was taken out by hand in App, while the pass stood
      stopped". The commit before (`04eb97f`) has it landed.
    - Run: two commits squashed to clear a hold, which changes a file of theirs. That is advisory 1 of the review of W6,
      in the case it names. Its test squashes with no file changed.
    - §2.8: a commit "squashed over a stop is found again".
  - **Blocking 6. A half in the spec repo is on no card.** Blocking 10 of the review of W6 is fixed for two code repos alone.
    - Run: one entry is fixed in App and on a page of the spec repo, and App's half is left out, by a red or by the
      operator. The card says that the fix "did not land" and names App's commit. The page's is on origin.
    - `run-loop.md`: "its card names that part and how its push ended". It was so before. The pass's session is told to
      make fixes there, so this one will come.

  **Blocking, an answer:**

  - **Blocking 7. A `fix now` that Pilot agrees to on an entry of the pass's own cannot be carried out.** What is left of
    blocking 9 of the review of W6.
    - Run: the second document is answered `by: agent`. `fix-now --word` ends with exit 2, "which is Pilot's answer",
      `fix-now` and `rule` with "holds no ruling". The same answer in the first document is marked.
    - `pilot.md`: "An answer `by: agent` is Pilot's, a ruling delegated to it". `close-out.md` has the answers carried
      out "as the close-out's are". So "Only a person's answer counts, as before" is wrong here.
  - **Blocking 8. `--leave-out ""` is taken for the plain command, and what the operator left out goes out.** `cmd_fixes`
    asks for words that are not empty.
    - Run: a red build of App, answered `Leave the fixes out` with no word beside it. Exit 0, and Lib's fix is on origin.
      `--go-on ""` starts another build.
    - The skill has "<their words>" there, and an answer may be an option alone. Rare, and a push cannot be taken back.

  **Blocking, the table of checks:**

  - **Blocking 9. A slice's commits go out unread where another slice's push took its edit of the table to origin before
    the driver first asked.** The table is pinned at Delivery's first check, and not as the slice begins.
    - Run: 074's first phase takes the scan off, and its second stops on a question. 075 is delivered meanwhile and
      carries that phase, read and clean. 074 goes on and commits the word, in App or in Lib: no scan runs, exit 0, and
      nothing in 074's report. Without 075 between, the scan holds it.
    - §2.6: "Nor does a slice take a check off its own pushes". The review of W6 let a push by hand through there. This
      one is the driver's. As rare as blocking 13 was.
  - **Blocking 10. A commit that the scan held goes out unread with the next slice, once the first one's push took its
    table out.**
    - Run: 074 takes Lib's scan off, and App goes out. A finding's phase commits the word in Lib, and the old check holds
      it. 075 lands in Lib and pushes both, exit 0, its report empty. The same where 074's plan holds Lib. With the table
      left alone 075 is held.
    - `Stop the slice` says on that stop that nothing more of that repo is pushed. It is the first way of blocking 13,
      which is closed for an edit that never went out. The operator had an event by then that Lib's pushes go out without
      that check. Rare.

  **Advisory, the pass beside other work:**

  - **1. In a shared repo a red that origin brought has every fix carded**, those of other repos too: the run without
    the fixes stands on the commit where the pass began. Older. No run has a shared repo of code today. Run.
  - **2. A commit made on the base while the wrapper waits to push goes out unread** where the wrapper pushes the branch.
    PilotApp's pushes `DEV_PUSH_COMMIT` alone. The contract does not ask that of a project. Run.
  - **3. The stop on somebody else's commits does not say whose turn it is**, against §2.8. It has shas and subjects, no
    slice and no command, and the skill has no line for it. Run.
  - **4. The stop on a check in a shared repo recommends to clear the commit**, a rewrite of a tree that sessions share,
    and does not say that anybody's push there takes it out meanwhile. Run.

  **Advisory, what became of a fix:**

  - **5. Two commits of one second are taken for each other** where one is dropped and the other reworded. Contrived. Run.
  - **6. `--leave-out` with origin out of reach cards a fix that another hand pushed**, and follows nothing: the stop that
    answers blocking 7 of the review of W6 asks about the driver's own pushes alone. Run.
  - **7. An entry ruled `fix now` whose fix the wrap-up's landing brought is carded** "with no fix", and a commit that the
    driver pushed reads "pushed by another hand" where a person's push came behind it. The first is older. Run.
  - **8. A branch that a card names can be taken by a later pass**, deleted, and its commits kept on `aside/…`:
    `fixes_left` has one commit a repo, so the third pass does it, or the second where somebody worked on that branch. Run.
  - **9. A person's commit behind a push is put aside, and the log alone says where.** Run.

  **Advisory, stops and answers:**

  - **10. `--leave-out` ends no pass that stopped before its delivery, or whose checkout is gone**, where the skill offers
    it on each error. The pass waits until the repo is back. Run.
  - **11. The hold asks to leave the fixes out where all are on origin**, on an entry made during the last red build:
    "What waits is the pass's". Run.
  - **12. A kill, an interrupt or the lease's timeout behind `Build it again` drops that build** once something is left
    out, and the same question comes again. Run.
  - **13. A leave-out can hide what happened**: a red build answered by it has no card, a second one replaces the reason
    of the first in every card, and a check that holds the driver's own empty commit is put down to the test-fixer. Run.
  - **14. An answer given while Pilot's halt stands is not kept**: the command that `wait` names next carries none, and
    pushes. The stop does say "the same command". Run.
  - **15. A fix that was left out is made again and pushed** by a next pass that starts before its card is recorded. Run.
  - **16. An entry made sensitive by `relabel` holds nothing up**, where the same by `amend` does. Run. **Settled** by the
    fixes of the reviews of W6b and of the driver's next fixes: what has an entry owed counts whatever command wrote it.

  **Advisory, the table:**

  - **17. `Retire it` on App's push lets Lib's out unread as well**, where the file names the check for neither, and
    neither the document nor the event names Lib. Run.
  - **18. The event of a changed table can be false**: a line that a later phase put back is still told as gone, and what
    origin's commits retired as this slice's doing. Run.
  - **19. A check that origin gained is lost** where the session settles a conflict in `.aiworkflowrc` with the slice's
    text. The driver's next push goes out without it. Run.
  - **20. An edit that nobody committed is enough for `Retire it`**, by the tree alone. Contrived. Run.

  **Advisory, the tests:**

  - **21. The bound that keeps the run's own pushes out of the pass's does change an outcome**, and no test holds it.
    Broken, behind a run that ended over a failed rollout, the operator's open action on it is struck, "the pass is
    over". So the page is wrong on one of its two. Which guard of the table's the other is could not be told: four that
    were tried change nothing. Run.
  - **22. Rules with no test**: of 98 that were broken in the pass, the delivery and the report 33 turn none red, and four
    of the table's. Those that cost something:
    - two migrations on one parent reach origin, where they are looked for on the base and not on the fixes branch;
    - edits on the fixes branch that nobody committed, ignored: the fix goes out without a person's correction;
    - blocking 14 of the review of W6 comes back where `table_left` is kept as it first was;
    - a landing with one pick of two left out reads as landed, and an entry of it comes back struck by a commit that was
      taken out;
    - a red build is made again unasked, in a run;
    - the rule of blocking 3 here, `_same_entry` and the two keys beside it.

  **The findings of the review of W6, each held against its fix.**
  - *Fixed, in each case they name*: blocking 1, 3, 4, 6, 7, 8, 11, 12, 14, 15 and 16, each played again, but the red
    lint of 1, which its test holds. 14 has a gap in its tests, in advisory 22. Of the advisory ones those that were looked at, but for the two of the next line.
  - *Not in each*: blocking 2 (1 and 2 here), 5 (dropped yes, reverted no: 4), 9 (7), 10 (6), and 13, whose four named
    ways are closed (9 and 10). Advisory 1 and 7 (3 and 5).

  **The calls, and what the brief of this review asked.**
  - *The base has the fixes for a check or a push alone.* Right as an idea. What another session finds there is blocking
    1, and nothing tells it or stops it. The window is the checks, and the wrapper up to its push, which PilotApp's can
    hold for eleven minutes behind a roll. After the push base and origin agree, and what somebody commits is kept and
    not pushed. In a shared repo there is no window: the fix stands on the base over each stop, which the card says.
  - *Commits on a base that are not the pass's stop it.* Right. A second slice stopped inside a phase, with a merged one,
    at its own hold, at a red build or at Acceptance, in both orders: each gets out. One wait of each for the other was
    found, in the third play of blocking 1, and there 075's document points at the commit to clear. Whose turn it is, the
    stop does not say (advisory 3).
  - *Origin says what became of a fix.* Both can happen: another's commit passes for the pass's (3, 4), and one of the
    pass's is missed (5).
  - *`Retire it`*: it lets nothing by that the file still names, in any repo, going by the tree. It counts for the check
    it was put on, where it was offered, and over the move of the slice's folder. A check that is put back runs again. An
    answer with `by: agent`, or with no `by`, does not count. That no session writes a person's name there is the skill's
    word alone, as with every answer.
  - *The table follows origin until the first push*: right. The other slice's own scan read that commit.
  - *A second pass does not run what the first one's fix took off*: acceptable, by the event. Read.
  - *`Leave the fixes out` can be followed by one more stop*: it ends. 331 passes answered at random had seven stops at the
    most, and nothing went out against a leave-out. There is no bound, but each stop more is a `Build it again` or a `Look
    again` that somebody chose. While another run holds the lease each answer stops on that, and a fault in a shared repo
    has none that ends it, which is in the review of the driver's next fixes (advisory 4).
  - *The 12 runs that end otherwise*: as harmless as the page says, by 14 plays. The work is on a branch or in a patch,
    each fix lands once and each entry ends once. The event does not say that the fix was made again.
  - *A red the operator accepted comes back in the pass*, *the card names the branch*, *a document over an action offers
    the leave-out*: right.

  **What holds.** An ordinary run is as it was: 90 whole runs at `04eb97f` and here have the same exits, order, pushes and
  dispatches, and 22 more, with `Accept it`, a second repo's hold and a table that origin changed, differ in one, which the
  page names. 317 runs and passes that stopped on `04eb97f` and `4a17253` were taken up here. No commit was lost over a
  worktree on the branch, a detached HEAD, a deleted branch, a file in the way, a fix merged by hand or a rebase half
  done. No tree went out that the pass's gate had not passed, but by the other slice of blocking 2 and by advisory 2. The
  72 edits of the table let nothing out. `run-loop.md` § The fixes pass, the new keys of `runner-state.md` and the skill
  say what the code does, but where a finding here names them.

  **Not proven**: a second slice that waits for the lease or stands at its review's question; a commit that changes a mode
  alone; a shared primary repo; a force-pushed origin; PilotApp's own scan and table over these cases.

  **For the later items:**

  - **The next fixes**: blocking 1 and 2 are one question, what another session finds in a checkout that the pass is at
    work in. Blocking 3, 4 and 5 are another, which commit stands for a fix that the branch has no more. 9 and 10 are a
    third, by which table a commit is read that no push took out yet.
  - **E2**: a second slice, stopped before its Delivery, resumed while a pass stands in its test-fixer's round; a commit on
    the base while a check runs; an entry fixed in App and in the spec repo, with App's half left out; a `fix now` that
    Pilot answers in the pass's second document; and a fix taken out by hand while another slice's commit for its own B1
    comes in with origin. What each shows by now is under *For the later items, from the third fixes*, below.
  - **W8**: nothing any more. `project-contract.md` has a wrapper push `DEV_PUSH_COMMIT` and not the branch (advisory 2),
    and no pass waits for another run's commits (advisory 3).

  **What became of its findings**, by the third fixes. Each was played on `03190e6` first and still held, but 16, and each
  fixed one has a test that was red before it. What makes most of them impossible is three answers, each in place of a
  rule that was itself a fix: no base has the pass's fixes before origin does, a fix is where its change is (§2.8), and
  what waits unpushed carries the checks it is to be read by (§2.6, step 3).

  - **Blocking 1**: gone. Nothing is lent to a base. The checks and the push run with the pass's branch checked out, and
    what is pushed is a commit.
  - **Blocking 2**: fixed, for a run's own phase branch in the checkout too, and for a stop in the session that makes the
    fixes. A run stops where a repo of its stands on another run's branch.
  - **Blocking 3, 4 and 5**: gone, by the one answer. 4 was to be a card, and came with it.
  - **Blocking 6**: fixed. **Blocking 7**: fixed, as ruled: Pilot's answer counts for a `fix now` there, is marked as
    Pilot's, and counts neither for a check before a push nor for an edit that wants the operator's word.
  - **Blocking 8**: fixed, for `--go-on` too.
  - **Blocking 9 and 10**: fixed by the third answer. The table before the slice is asked for as the first step lands
    something, and not at Delivery.
  - **Advisory 1**: AIWF-373. **Advisory 2**: the contract has it now, since the fixes rest on it: W8 need not. **Advisory
    3**: gone, there is no such stop any more. **Advisory 4**: the document says that anybody's push takes it out.
    **Advisory 5**: fixed with the rest.
  - **Advisory 6, 7 and 8**: AIWF-373. **Advisory 9**: fixed: the person's commit is told of, by an event.
  - **Advisory 10 to 13**: AIWF-374. **Advisory 14 and 15**: fixed, since each pushes what an answer had left out.
    **Advisory 16**: settled by `03190e6`, played.
  - **Advisory 17, 19 and 20**: fixed, since each has something go out unread. `Retire it` holds for the repo it was given on.
    **Advisory 18**: AIWF-375.
  - **Advisory 21 and 22**: as advisory 25 to 27 of the review of the driver's fixes, under W4.

  **Calls of the third fixes that this page does not rule.** Those that change what the operator sees or does come first.
  - **A person's commit on a base no longer stops the pass.** The fixes go out without it, and an event names it and says
    that it did not go out. In a project that does not push it has the fixes left out. The pass's stop went, and with it
    the line of the skill that a pass waits for another run.
  - **A run stops where a repo of its stands on another run's branch** (`blocked`), and says whose turn it is. It goes on
    after it as if nothing had been.
  - **An edit made over a stop of a run is put aside before anything runs**, on a phase's own branch too, unless the
    driver was killed, in each repo that the run has begun on and no other session shares. One stops the fixes pass until
    it is put away. A person's own branch that is checked out there gives way to the run's, and keeps its commits. So
    in a repo that only a later phase takes up, since L13.
  - **After a kill all uncommitted work is aside**, with an event, and the session that is taken up again is told where its
    own is. It used to find it in the tree, somebody's edits with it.
  - **A run stops where the open branch of a phase, the wrap-up or the docs still holds a commit that somebody took off
    the base** (`blocked`, with the rebase to run): the merge would bring it back.
  - **`Retire it` holds for the repo it was given on.** The next repo is asked about by itself.
  - **What another slice left behind can hold this slice's push**: a check that the table names no more, over commits
    that wait on the base. The stop says whose they are.
  - **A `rewrite` ruling is refused** where every commit that the review read in the finding's repo is there still, moved
    by a rebase or not, and over an id that the review did not find. That the right one was rewritten the driver cannot
    tell: another commit reworded there lets the ruling pass. It may stand beside a `proceed`.
  - **A fix that a later commit took back is a card**, as one that was dropped is.
  - **Pilot's `fix now` in the pass's own document counts**, as ruled. A person's is wanted for a check before a push,
    and for an edit that a rule keeps for the operator.
  - **An answer with no words in it counts**, by its option, and holds over Pilot's halt. A fix that was left out is made
    by no later pass before its card is filed, but on a new mark.
  - **At the gate before the push a red that a `blocked` test-fixer places in the slice is asked about**, though the
    second run passed. In the full test run it gets a red phase.
  - **An older red that no runner names costs one more round of the test-fixer's** for each full test run made again.
  - **A `Never print:` path that leads out of its Target's repo is an error in the plan**, at the loop's start.
  - **A project's `push` command pushes `DEV_PUSH_COMMIT` to `DEV_PUSH_BRANCH`**, and its commands run with the pass's
    branch checked out. PilotApp's does so already (`scripts/push-delivery.py`).

  None of them overrules a ruling of §9. A way out for a refused run that would, C7, is under *Review of W7*.

  **Stops and kills of the third fixes.** A run was stopped at 10,957 points of 87 scenarios, at each step of the 23
  that these fixes touch and at each fourth of the others: by a kill of the driver alone, of the container, and of a
  command's processes, by an interrupt and by the halt. 1,872 of them have a person's act over the stop: an edit, a
  commit, a commit on a detached head, or a branch of their own left checked out. The fixes pass was stopped at 15,088
  points of all its 60 scenarios, 2,738 with such an act. No commit and no edit was lost, none went out twice, unread
  or against an answer, and none was pushed without the lease. The released driver was stopped at 1,080 points and
  taken up by this one, with W7's own script: none broke. New are six scenarios of a run, two of them with gates that
  run a selection of the tests, as PilotApp's do, and four of the pass. What the sweeps found is in the list below.

  **The tests of the third fixes.** 92 tests more. Each finding that is fixed has one that was red on `03190e6`. Of
  the rules that guard against a secret going out, a held push or lost work, and had none, fourteen have one now, each
  red with its rule broken.

  **Left as they are, each on its card or here:**
  - A base that somebody rebased onto a moved origin by hand, with a phase open, stops the run once at that phase's
    merge, as it did before (a comment on AIWF-363).
  - Nor can a branch be told that the driver had cut for a phase as it was killed, before that was on record. With a
    commit of somebody's on it the run stops there (`lost_work`), and says so.
  - A driver killed between a gate's red and the test-fixer's dispatch loses a red that passes by the next run (AIWF-366).
  - A driver killed as it carries out an answer can enter that answer's event twice (AIWF-369).
  - One killed between the wrap-up's green gate and its landing, with a commit on the base over the stop, leaves the
    wrap-up out, on the branch that the report names (AIWF-372).
  - Origin merged into the base and pushed by hand while the wrap-up's session works gets no full test run (AIWF-367).
  - A page that a doc-writer committed before a kill, and handed back `blocked` on, goes out as a commit by hand (AIWF-370).

  **For the later items, from the third fixes:**
  - **W8**: `over_a_stop.py`, `check_table.py`, `slice_commits.py`, `take_back.py` and `put_aside.py` belong into
    `CLAUDE.md`'s list. The contract has the calls above: `runner-state.md` § Resume and crash recovery, `run-loop.md`
    § After the last phase and § The fixes pass, `project-contract.md` on `push`. The skill's line for a pass that waits
    for another run, advisory 3 of the review of W6's fixes, is not needed any more, and the contract's part of advisory
    2 is done. Still W8's: advisory 6 and 13 of the review of the next fixes, 16 and 18 of W6b's.
  - **E1**: Pebble's `push` stub pushes the commit it is given, by refspec, and its `follow` answers for a commit that a
    later push stands on. A stub that runs `git push` pushes nothing of a fixes pass, and stops it.
  - **E2, the five scenarios of the review of W6's fixes** should show this by now:
    - *A second slice resumed while a pass stands in its test-fixer's round*: exit 3, `blocked`, the pass named. Nothing
      of the fix is on the base or on origin. Once the pass has ended, the slice resumes and ends.
    - *A commit on the base while the pass's check runs*: it stays there, the base has nothing of the fixes, and the pass
      ends at exit 0 with an event that names the commit.
    - *App's half of a fix left out and the spec repo's pushed*: the card names both, each with its commit.
    - *Pilot's `fix now` in the pass's second document*: `fix-now --word` marks it as Pilot's, and the next pass lands it.
    - *A fix taken out by hand while another slice's fix of an entry with the same id came in*: the card says that it was
      taken out by hand, and the other's commit is neither followed nor built again for it.
  - **E2's sweeps** are in the shared home in today's form, `t6/w6b-review/stops/` for a run and `t6/w6-review/passstops/`
    for the pass, each with the scenarios of these fixes and with a person's act over each stop (`over=edit|commit|
    detached|branch`). Two run gates that select the tests, as PilotApp's do.
  - **G**: a run that the new plugin refuses is named by `t7/w7/begun_before.py` in the shared home. On 2026-12-24 it
    listed 089, stopped at its consult, and 091, in its test phase, as refused, and 055 and 104 as resumable. Let each
    refused one end before the plugin goes out, and run it again before PilotApp's `[delivery]` table does: with the
    table out the old plugin cannot read that project's file. A run found too late is finished by a copy of 0.10.187
    outside `~/.claude/plugins`, started by its path, where the project has no table yet, and by hand where it has one.
    0.10.187 is not installed again for it. The script does not list a fixes pass that is under way: let none be.

- [x] **W6b. The Fieldnotes round's run-loop cards, on the new tail.** Cards the operator ruled
  on 2026-12-22, asked out of the Fieldnotes round of that day because they change code this
  project rewrites. The move is the operator's to rule, in that round's item 10; a card the
  ruling leaves with the round is not built here. Each card is read in full, comments included,
  and built as its ruling says:
  - AIWF-335, its second half: a test-fixer that answers `blocked` on a red its re-gate passed is
    an event and the run goes on. Its first half is in W3;
  - AIWF-337: a component whose `cwd` lies in a sibling repo is refused as a Target, the full
    test run keys that component's reuse on the repo that holds its `cwd`, preflight warns on
    such a component, and `/dev:onboard` stops recommending one;
  - AIWF-342: each repo's review diff file takes every commit a phase made there, whatever the
    phase's Target;
  - AIWF-332, only if the operator moves it: the dry run fails on a Target that a phase
    `Creates:` and that already resolves to another repository, and a phase may declare more than
    one `Creates:`. Nothing in this project rewrites that code, and Pilot recommends it stays
    with the round.

  `main` had nothing the branch lacked. AIWF-332 is there since the merge before; the refusal of AIWF-337
  stands behind its check in `_resolve_target`, in the one place that makes a component a Target
  (`_component_target`).

  **What became of the lines left to it.** Each rule has a test that was red before it.
  - *For the later items* of the review of W2, `blocked` on a red that passed: the event is entered, by
    `red_run.report_blocked`, once a red. The phase gate goes on too, which was the case the card was ruled
    on, and Delivery's gate. §2.2.1 has the table of what holds where.
  - *For the later items* of the review of W4, a run for origin's commits in the sibling alone: it runs
    the component by itself (`RunLoop._run_in`). The same held in four places more, and is closed in each.
    A sibling with no manifest was on no record at all, so origin's commits there, and a fix made there by
    hand, had nothing run again. A round of Delivery of some repos alone, and the fixes pass, left the
    component out where the repo that lists it was not among theirs. A selection by the paths of the
    listing repo was made for it, which says nothing of the other's. And a red of it went to a test-fixer
    in the wrong repo, or to a phase the refusal would now stop.
  - *Left by W3*, an amended entry (AIWF-323): not here. W3 built it.

  **What of AIWF-342 was met.** One reader served both writers, so a ledger's commit was in both,
  and one of its lines the driver could not diff had its row. Missing were every commit that no
  ledger names, which is the card's case, and the `Never print:` paths of the review's ledger
  sections. The commits come from the writer's verdict (`commits`), as every other role's do since
  AIWF-285: other sessions commit in the spec repo, so no range there is the phase's. What a writer
  leaves out is still seen in its done-record alone, and the reviewer is told to look.

  **What a project has to change.** Of the operator's 134 repositories one has such a component,
  RecipeImportServer's `client`. The refusal and the warning reach it with the release. Before its next
  slice the component goes out of its `.kubecoder/project.yaml`, and a phase on the app targets
  `../RecipeImportClient`. That repo has a manifest of its own, with the same `build` and `test`, so nothing
  is added there, and a slice that touches the app has them in its full test run. Naming the component still
  are its `docs/slice-test-plan.md` and `docs/change-discipline.md`, twice each, a comment in its
  `.aiworkflowrc` and in `.kubecoder/config.yaml`, and the README of its spec repo. What it gives up is
  `kc project test` at its root covering the app too. No open slice of it names the component as a Target.

  **Left by W6b**, each for the item that owns it.
  - **W7**: new in the state are a phase's `outside_commits`, a measurement's `passed` and its log
    `passes`, a row's `held`, a green's `manifest`, and on a row of Delivery's gate `second` and `passed`. A
    phase gate behind a `blocked` fixer can have one more run, a `gate` row like any other.
    `gate_sweep.commits` can name a repo that has no row of its own. The labeller reads none of them.
  - **W8**: `held_elsewhere.py` is not in this repo's `CLAUDE.md` either. `run-loop.md` has a paragraph on
    it under § The plan is the queue, one on a `blocked` fixer under § The per-phase round, and what differs
    in Delivery and in the fixes pass there.
  - **E2**: a phase gate's test-fixer that answers `blocked` on a red that passes again, a port taken by
    hand while the gate runs; and a phase that commits in the spec repo beside its Target, read in the
    review's file. Pebble has no component over another repo's files, its one component running at its root.
    One put in its manifest for a slice shows preflight's warning and the refusal at planning.

  **Review of W6b** (`110621b`; read 2026-12-24): 7 blocking findings, 18 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `110621b`, over real git with the
  suites' fakes, and each blocking case again at `36f1eb7`, the branch's tip as this was written, with W7 in: each
  still holds there. The suite is green at `110621b`, 2,616 passed, and so is the linter. The scripts, with a README,
  are in the shared home, `.pilot-xfer/tail-redesign/t6/w6b-review/`.

  **Each card against its ruling.** AIWF-337 is met in all its parts. AIWF-335's second half is met at a phase's gate
  and in the full test run, and at Delivery's gate but for blocking 1 to 3. AIWF-342 is met for what a verdict
  reports, and not for "every commit a phase made in that repo": see the calls.

  **Blocking, a red that goes on** (AIWF-335, `delivery.py`, `red_run.py`):

  - **Blocking 1. The operator's fix is taken off the base where the second run of the gate behind a `blocked` fixer
    stops.** The driver runs the gate again while the fixer's round stands open on record. The resume takes the
    fixer's old verdict and resets the base to where that round began.
    - Run: the second run ends on its time, on a service out of memory, or by a kill. The operator commits the fix and
      resumes. The commit is put aside, with an event, and the slice goes out without it, exit 0. Where the gate needs
      that commit, three resumes of three stop as before, and the fix is never on the base.
    - Run: an edit that nobody committed is thrown away, and the log alone says so.
    - `runner-state.md`: "What a resume cannot tell for the run's own it puts aside". The stop on memory asks for just
      such a commit. What breaks a test harness both blocks a fixer and ends a gate, so this one will come.
    - It makes blocking 15 of the review of the driver's fixes worse: that one loses an edit alone.
  - **Blocking 2. Another suite's red in that second run is dropped.** The gate stops at its first red. Where the
    suite in question passes and the one behind it is red, `_passes` counts the pass and says nothing of the other.
    - Run, a repo with two suites: `web` is red once and then green, and goes out with no fixer and no entry. Red
      twice and then green, it goes out with an event that says it "went red … and passed when the gate ran again".
    - §2.2.1: "A red that came back in any second look stops the run as before". `_passes` says that such a red "is
      met again as the gate goes on", which a flake is not.
  - **Blocking 3. A red that the fixer places in the slice goes out where it answers `blocked`.** Rare.
    - Run: `blocked` with `placed: in_slice` at Delivery's gate, the suite green in the second run. App is on origin.
      The event leaves the placement out and has "what blocked the test-fixer" put right. With `issues` and the same
      placement the operator is asked, and in the full test run the same `blocked` has a red phase.
    - The ruling, as §2.2.1 has it: "because the cause lies outside what the slice may change". The table under it
      goes by whether the suite passed alone, so the page wants the exception too. A fixer is still told that a red it
      leaves "wherever you place it, stops the run" (`FIXER_GATE_UNSETTLED`).

  **Blocking, commits outside a Target** (AIWF-342):

  - **Blocking 4. A red build's fix that its phase commits outside its Target is never pushed first, and the question
    never ends.** New with this commit. The commit counts as the slice's by now (`own`), so no longer as a fix by
    hand, and `_fixed_in` reads the phases' landed ranges alone.
    - Run, through the real `run()`: App's build is red, and its phase, on App, puts the fix in Deploy and reports it.
      App is built again without it, red, `delivery_red`. Each resume pushes one more empty commit, the fix is on no
      origin after three, and no document names Deploy. At `4a17253` the same run is delivered with exit 0, and so it
      is here where the verdict leaves the commit out.
    - §2.6.1: "A fix is what a red phase of that build committed there". It comes where the fixer names no other
      Target and the writer finds the fault next door.
  - **Blocking 5. A commit that a phase reports in a repo no phase targets never goes out, and nobody is told.**
    Older, but the driver has it on record since this commit. Rare: no such commit of code was found in 366 writers'
    sessions of December.
    - Run: exit 0, the commit on no origin, and neither the close-out nor Acceptance's dispatch names it. The review
      and the docs have it. With another phase on that repo it is pushed.
    - §2.6, step 6: "each repo whose base is ahead of its origin and that the plan does not hold". `_touched_roots`
      goes by the phases' Targets.
  - **Blocking 6. A red that a phase's commit outside its Target made is noted as older than the slice, and goes
    out.** Older, and the same record would settle it. Rare, as the last.
    - Run: P1 commits in Lib and reports it, and P2 works in Lib later. "The commit before the slice" there is P1's
      own. The full run's red is "1 older than the slice", the entry says that the tests fail "and did before this
      slice", and Lib is on origin with it.
    - §2.2.1 has a red of the slice's be a phase. `_slice_starts` reads the landed ranges alone.
  - **Blocking 7. A `Never print:` path that is outside the Target takes the phase's whole diff out of the review's
    and the docs' files.** Rare: no plan is known to have one.
    - Run: a phase on the backend names a key in the spec repo as `../specs/golden/private.md`. Git refuses the path,
      which reads as no change, and the row says that the phase "changes nothing but paths that plan.md marks never to
      print". Nothing leaks. The commit before said "changed nothing", which had the reviewer look.
    - `plan-template.md` invites it since this commit: the paths are "relative to the Target's root", and cover "the
      phase's commits outside its Target". §2.3 has that row for a commit "whose every change is never to be printed".

  **Advisory, a red that goes on:**

  - **1. A suite that had its red phase is asked about as still red** where the second run passed. The question says
    that it "fails on the slice's tree", recommends another phase, and has no word of the green run. §2.6, step 2, has
    it say so for an older red. Rare. Run.
  - **2. A stop loses the event at a phase's gate**, from the fixer's verdict to the event: eleven kills in a row, and
    as many interrupts. The resume finds the gate green and goes on in silence. The window is a gate run. Delivery's
    gate held at all 225 stops. Run.
  - **3. Two reds of a second look do not stop a phase's gate**: the failing tests alone red with no list or on
    another test, and another suite that is red in the re-gate alone. `run-loop.md`: "Red again in any of these, the
    run bails". The whole gate was green on that tree. Rare. Run.

  **Advisory, components over another repo's files** (AIWF-337). Each needs a project that still lists one.
  RecipeImportServer is the only one, and no open slice of it has such a Target:

  - **4. Such a red that the slice did not make buys a phase, and a push, in a repo that the slice never touched.**
    Run: an older red, and a flake that passed its rerun, in `client`. The commit before noted both. §2.2.1's table
    has the red phase, and its bullet has "A red older than the slice" noted, so the page wants a word on it. The
    fixes pass asks whether that repo was changed, and a run can ask the same. **It is blocking the day
    RecipeImportServer runs a slice before its manifest is changed.**
  - **5. The phase can be on the wrong repo**: where a test-fixer on another suite names `client`, and where no
    checkout holds the component's files. Run.
  - **6. A run under way whose plan holds that component's push pushes what was held.** The refusal's advice, "target
    it as `../<Repo>`", moves the hold to the other repo, and nothing says that the listing one is held no more. Run.
  - **7. Half coded, such a phase is hard to bring on.** The writer's commits are on the other repo's base; once the
    Target is corrected they go out in no diff file, since `_keep_outside` takes them for the phase's range. Gated and
    not merged it stops with `lost_work` and wants `state.json` edited. A review's finding on a merged one is appended
    with the refused Target. Run.
  - **8. Where both repos list the suite, one red has a fixer in the one and a phase in the other.** That is
    RecipeImportServer's shape. Run.
  - **9. The wrap-up's gate does not know such components**: "no deterministic gate in Lib — its commits pass
    unverified". Delivery's gate catches it, at the price of a phase. Run.
  - **10. The fixes pass writes two false lines**: "no gate of the fixes pass ran on it" of a fix that the component's
    suite gated, and "is red without the fixes pass's commits too" of a red never run without them. Run.
  - **11. A component over a folder in no git repo keeps no green**: its suite ran five times in one run. Run.

  **Advisory, commits outside a Target:**

  - **12. A fix phase that refuted everything has a second review where it reports any commit**, that of its
    done-record or a sha that is nowhere among them. `code-writer.md` tells a writer to leave the slice's folder out,
    so it takes a slip. `_keep_outside` could drop those. Run.
  - **13. `commits` goes on record after the round is over.** A kill in the push of the spec repo between, or the stop
    on a dirty tree, loses it: the review has not the commit, and the verdict on disk names it. Run.
  - **14. An entry of another shape ends each start**: a list as the sha with a `TypeError`, and a sha the repo lacks
    with `protocol_failure` after `Take it out` (blocking 4 of the review of the driver's fixes, by another role). All
    101 entries of earlier roles were well formed. Run.
  - **15. Another session's commit that a writer names by mistake sends out a shared repo's base** with all that is on
    it. Nothing asks whether the commit is younger than the phase. No shared repo but a spec repo was in any of 369
    runs. Run.

  **Advisory, the docs and the tests:**

  - **16. Four sentences of `runner-state.md` are false**: `outside_commits` is not "absent" but `[]` where the
    verdict has an empty list; `second` is null too where the failing tests passed alone; `passed` is no "whether the
    gate went on", being true on a row that stopped the run; and a noted red's `head` is of the repo that holds the
    files. The nudge on a dirty tree asks a writer to report the commit on its own branch, which rule 12 says never
    to. Run, but the last.
  - **17. "Each rule has a test that was red before it" is wrong.** Of 97 rules broken 40 turn no test red, and three
    of the 44 new or changed tests pass on the commit before. No older test lost anything. The worst of the 40, each
    played: the repo that holds the files keeps its commit on record in a run made for others, or its noted red holds
    up the push; a red build's row on such a component, or a test-fixer goes to the listing repo; a move there by hand
    has the full run made again; a commit that `Take it out` drops goes off the record; and the dry run refuses such a
    Target that a phase `Creates:`.
  - **18. The rule and its remedy stand in five places**: `run-loop.md`, `project-contract.md`, `plan-template.md`,
    `preflight.md` and `/dev:onboard`. For W8. Read.

  **What was asked of this review.**

  - *Does a red get through where a `blocked` fixer stops nothing?* Not by another tree, by fewer tests or by a suite
    that ran nothing. What a fixer commits or leaves is gone before the second run, which has the red gate's own
    selection; its green is recorded for no other tree, and the extra run spends no fix round. At a phase's gate the
    review is told rightly that the phase was gated. By the three of blocking 1 to 3 it does.
  - *The refusal, and a run under way.* It stops with exit 4 before a phase that has not started, on a red phase in
    the plan and on a push order, and a corrected plan brings it on, in Delivery too. The other states are advisory 6
    and 7. A merged phase runs to exit 0 with its commit unpushed in the other repo, as before.
  - *The reuse of the sibling's green.* Right where that repo moved, is dirty, on another branch, rebased to the same
    tree, not cloned, shared, moved during the run, or where the command changed; 85 kills ended alike. By the
    ruling's letter the green also stands where the listing repo alone changed, so a client's suite that reads the
    server's files is not run again.
  - *Can a wrong or an invented commit in a verdict send out what is not the slice's?* Only in a shared repo (advisory
    15). An invented sha, a range, `HEAD`, a side branch's commit or one on origin already pushes nothing and has its
    row.
  - *What a phase's take-back does with them*: they stay on record over a red gate, a second round and a stop, each
    once. An amended one shows as two sections.
  - *A commit that the verdict leaves out, against "every commit a phase made in that repo".* **Not met in a repo of
    the run's that is not shared**, where one goes out in no diff file and with no word (run). The reason the page
    gives, other sessions' commits, holds for the spec repo and the shared ones. In the others the driver can list
    what came into the base since the run began and is on no record, for a row of the review's: that has a hand's
    commits beside it and nobody else's. For the spec repo the writer's word is all there is. One such case is known
    in 329 phases, the card's own.

  **What became of the inherited lines**: each holds, but for two words. "Closed in each" of the four places is not so
  of a red's phase (advisory 5 and 7), and the fixes pass's "no red that passed reaches" a fixer is loose, since its
  measurement is a third look. **What a project has to change** is right: of the operator's repositories with a
  manifest RecipeImportServer's alone lists such a component. Three things to add: `RecipeImportClient` names it too,
  in its `README.md` and in the comment of its own manifest; a slice on the server alone no longer runs the app's
  suites anywhere; and it is best done before the release, by advisory 4.

  **What holds.** Every ordinary form of `cwd`, over the real `kc`: `.`, a subfolder, `..` back in, a link inside, a
  submodule, a nested clone, and all of them in a linked worktree. No such component is refused or warned about. The
  sibling's own suites are in the full run of a slice that touches it. A `Never print:` path written from the other
  repo's root, a `Secret`, a binary and a root commit print nothing private in the files. The spec repo is never
  pushed by Delivery. The review's files and the docs' agree.

  **For the later items:**

  - **W7** landed (`5e1efee`) while this was read, and is owed nothing: the labeller tells the rows that a run made in
    part has kept by the folder of their logs, which is right where `since` no longer is.
  - **W8**: advisory 16 and 18, and §2.2.1's words by blocking 3 and advisory 4.
  - **E2**: a service out of memory in the second run behind a `blocked` fixer, answered by a commit; two suites red
    by one fault of the harness; a red build whose phase puts the fix in another repo than its Target; a commit in a
    repo that no phase targets.
  **What became of its blocking findings 4 to 6, and of advisory 12 to 15.** Each was played on `0f185a2` first and
  still held, and each fix has a test that was red before it. What answers them once is §2.6, *Whose a commit is*: a
  commit outside a phase's Target is as much the slice's as one inside it, in every question that is asked of it.

  - **Blocking 4**: fixed. What a phase made outside its Target counts as the fix of a red build.
  - **Blocking 5**: fixed. The repo is one of the run's from the round that reports the commit on. Where nothing can push
    it, for want of an `origin` or since the commit is on no branch that is checked out, it is an action of the
    operator's in the report.
  - **Blocking 6**: fixed. The commit before the slice is below what a phase made there outside its Target.
  - **AIWF-342's ruling, "every commit a phase made in that repo"**: met in the repos of the run's that no other session
    shares, by what the driver finds in the base as each phase merges. In a shared repo and the spec repo the writer's
    word is all there is still, since other sessions commit there the whole time.
  - **Advisory 12**: fixed. A commit that changed nothing beside the slice's folder, or that is nowhere, starts no review.
  - **Advisory 13**: fixed. Each verdict on disk that no round has read yet is read.
  - **Advisory 14**: fixed, with blocking 4 of the review of the driver's fixes.
  - **Advisory 15**: fixed. A commit made before the phase began is another session's.
  - **Of the rules without a test** (advisory 17): a commit that `Take it out` drops goes off the record, and one that git
    cannot read stays, each has one.

  **Stops and kills, after these fixes.** The sweep has 81 scenarios, nine of them new, and three stricter rules: every
  push is followed to its end, an overtaken one too; a rollout counts as come through by a look at its own commit alone;
  and a wrapper that a stop fell on is told as that. The real `run()` was
  stopped once and resumed at 13,653 points over real git: each kill and halt of the 42 scenarios that these fixes touch,
  each sixth of the others, each ninth interrupt, and each fourth again on the last state of the code. No commit was lost,
  pushed twice, pushed unread or without the lease, or left unfollowed. The fixes pass was stopped at 2,360 points of its 56
  scenarios, and no rule of it broke. 34 random runs of three repos ended with every push followed and the right entries.
  - *What it found in these fixes, closed since*: a build known to be red as a kill fell was told as "not followed" where the
    resume's round was the session's, and the run ended over it; a run ended behind a failed rollout with an overtaken push
    not looked at; and a fix that somebody put on origin out of another clone was followed by nobody.
  - *What it found that is older*: a kill inside the driver's own rebase onto origin left that under way, and each resume at a
    phase's start stopped on git's error. The resume takes it back now (`taking` in `state.json`).
  - *The stop on the third commit behind a delivery* comes at every stop but the two saves behind its own record, as with
    any stop that asks nothing.
  - *What still differs is what the review of the next fixes judged*: the docs' pages put aside, a `plan.md` left staged, a
    blocked fixer's event lost at a phase's gate, and in `red_nothing` one save at which the other question on a red build is
    asked, which is there on `0f185a2` as well.

  **The tests.** By `ast` 102 are new, 20 changed and one gone, with its rule that a wrap-up which starts over loses its
  marks. 59 rules of these fixes were broken one at a time, and each turns a test red. Three clauses that none missed were
  redundant, and are gone. In the suites' fake git a `rev-list` without `--count` answers nothing now, where it answered "0".

  **Calls of these fixes that this page did not rule**, those of the review of the driver's fixes and of its next fixes
  among them. The first group changes what the operator sees or does.

  - **A run looks at a push more often.** Behind a cure in the same repo the failed commit is followed once more, and so
    is each push that was overtaken before its follow ended. Such a look starts no build. It asks of the project's `follow`
    that it goes by the newest build that carries a commit and had work to do, which PilotApp's does (§4).
  - **What a session or a person pushes is followed by the driver, with a test round behind it**, where the driver
    delivers, also where the session's dispatch asked for no push. What a session pushes in a round of its own is its own
    to wait for (§2.6.2).
  - **A repo that no phase targets is gated, checked and pushed** once a phase has committed in it, by §2.6, *Whose a
    commit is*: a slice whose code is half out is broken. The plan's hold keeps it back as any other. One that the run
    cannot push, with no `origin` or with the commit off its base, is an action of the operator's.
  - **A commit that no verdict names is told to the reviewer as that**, a person's own among them, where it came in before
    a phase merged. One made behind the last phase is reviewed by nobody (AIWF-371).
  - **An entry of Acceptance's about a repo that is not out yet can stop its push** (`owed_hold`). R2 stands: the entry
    reaches the operator as written.
  - **An entry that a left-out wrap-up had settled comes back live**, and where its clearing note rested on a commit of its
    own the recommendation is `Fix it first`.
  - **`strike --commit` wants a hash that a repo of the run's has, or one beside it**, and words may stand beside it. Only
    the run-slice session, or a person who signs as the operator, takes that session's strike off.
  - **A push order that says `by hand` in prose is an error**, which the planner's dry run shows.
  - **A project's first `[delivery]` table counts from when the run's file has it**, in the fixes pass too, unless
    `take_origin`, the lease or the test phase differ from the driver's start.
  - **What the push wrapper found in the fixes pass comes to the operator** at the pass's end, one entry a push.
  - **Commits are told apart by author, second and subject.** One that somebody gave other words over a stop is found by
    its author and second, and the record follows it. Elsewhere it is another commit, a person's. Two commits of one author in one second under one subject are told apart where they stand on one line of
    history, and else not.
  - **A push out of another clone is found by the slice's own commits alone.** What a person commits and pushes there is
    origin's, as before.

  **For the later items, from these fixes:**

  - **The third fix item**: `slice_commits.py` answers whose a commit is and who pushed it. Its blocking 4 of the first
    review and 10 of the second are settled, and parts of advisory 7 and 23 (under W4 and W5). Seen on the way and left: a
    full test run that is made under the lease, for origin's commits that came in during the wait, measures its red with the
    lease held (§2.6.1), and `run_loop._outside_commits` still takes a ledger's commits for the review and the docs alone,
    not for the push and the measuring. A ledger names clones that the project's own page pushes from.
  - **W8**: `slice_commits.py` is new, and this repo's `CLAUDE.md` does not list it. `run-loop.md` § After the last phase,
    *Delivery*, has two paragraphs more, on whose a commit is and on who pushed what. The `trap` recipe (advisory 13 of
    the next fixes) and the words of §2.6.2 on a session's waits (advisory 6) are still yours.
  - **E2**, beside what the three reviews name: a cure committed and pushed by hand in the failed repo over `blocked`; a
    page pushed on top of a broken rollout, by the session and by hand over a check's stop; a red build whose phase puts
    the fix next door and reports it; a fix that waits while origin conflicts in its repo, so that the session takes it
    out; and a commit left out of a verdict, read in the review's file. Each is a scenario of the sweep (`FIXED` in
    `t6/w6b-review/stops/harness.py`), so its stops are played.
  - **E1**: Pebble's stub `follow` has to answer for an overtaken commit as §4 has it now, or a cure never counts as one.

  **What became of the rest**, by the third fixes, as under *Review of the driver's fixes* (W4).

  - **Blocking 1**: gone. A `blocked` round is over with the tree before the gate runs again, and what comes in over a stop
    is told by itself (§3).
  - **Blocking 2**: fixed, on both roads there are to it: the measurement's own gate run dropped such a red too.
  - **Blocking 3 and 7**: fixed, though they were to be cards. 3 is one condition in what 2 changes. 7 turned out to stop
    the run on git's error too, once that phase's gate is red, and the plan's parser refuses such a path now.
  - **Advisory 1**: fixed with 3, whose question needed the words. **Advisory 2 and 3**: AIWF-366.
  - **Advisory 4 to 11**: nobody's, as ruled: no project meets them once RecipeImportServer's manifest is changed.
  - **Advisory 16 and 18**: W8's. **Advisory 17**: as advisory 25 to 27 of the review of the driver's fixes.
    *W8, advisory 16*: `second`, `passed` and the noted red's `head` were still false and are right.
    `outside_commits` had been rewritten since: an empty list in a verdict leaves no key.
    *W8, advisory 18*: the rule and its ground stand in `run-loop.md` § The plan is the queue, the remedy in
    `project-contract.md` § 1, and the other pages have a clause and a pointer.
    *W8, §2.2.1's words*: an older red of such a component has a phase too, since nothing can place it
    (advisory 4), and a `blocked` that places the red in the slice is a red phase's in the full test run
    (blocking 3).

- [x] **W7. The tail's mark, the names and the tools.** §3, §6. `tail: 2` and the refusal of an
  old state; the seeded steps and the kinds; `pilot_progress.py`, `debrief.py`, `seed_timings.py`,
  the labeller with its version, the close-out's owed readers and run header, preflight's report.
  Two cards of the Fieldnotes round reach these readers through the merge of `main` and are
  carried, not rebuilt: AIWF-326, which changes how `settle` finds its action, and AIWF-340, which
  changes the merge-base measurement Delivery's gate reuses.

  **What became of the lines left to it.**
  - *Left by W2*: the labeller gives a `red-fix` round the run it is for, and a test-fixer the red it was
    handed. `debrief.py` says "Consults" of an older plugin's run alone, and files a test-fixer with no
    active step under the full test run. `seed_timings.py` still makes up a consult step, and rightly: it
    reads only runs that had one, and passes over any with the mark.
  - *For the later items* of the review of W2, the seeded `consult` that nothing finishes: a run in its
    coding phases has the steps after them listed afresh as it resumes, and in the launcher's first
    publication already.
  - *Left by W3*: the steps have their new names. The doc gate is a figure of an older run alone.
  - *For the later items* of the review of W3: the `KeyError` in the docs is refused before it. `writer`
    stays read by the run header, and its test says why: the released plugin writes it, and this one
    renders the report of a run that ended there.
  - *For the later items* of the review of W3's fixes: of those keys, `since` alone was a fault in a reader.
    A full run made again in some repos keeps the others' rows, whose Test Runs the labeller counted twice.
    The rest are read by none of them, and need not be.
  - *Left by W4*: Delivery has a step, a round each. `delivery-gate` is a gate's unit to the labeller, whose
    Test Runs were lost, and the names that stand where a number was, in a red phase's `sweep` and in a
    test-fixer's `delivery`, say which run it was. A push is counted by its commit.
  - *Left by W5*: the step and its kind are `acceptance`, an older `run_phase: test` is refused, and what the
    operator reads says acceptance: the log, the stops, "due before acceptance".
  - *For the later items* of the review of W5, a round of the old test phase in flight: refused, its session
    left on record for the plugin that began it.
  - *Left by W6*, both lines: the run header and the debrief's figures leave the pass's rounds out, by their
    `pass`. Its stops are counted nowhere, as before.
  - *Left by W6b*: nothing to do. The labeller reads none of it, and a gate run more is a gate row.
  - **AIWF-326 and AIWF-340**: nothing is owed to these readers. `settle` takes the `settles` of an action
    whatever names the step has, and what the plan loop writes of one says acceptance now, with the older
    words still read. Delivery's measurement gives its run on the base the tree's runs, so a red there on
    other tests, or with none run, is not taken for the gate's.

  **The refusal, played.** On 519 real states, each `state.json` of PilotAppSpecs' history and
  each run in the plugin's records on the home: four are taken, the four that stood in their coding phases, and
  515 refused, those of July 2026 among them, whose rows name no phase. Each finished run cut back row by row:
  the 11,511 cuts before its first tail row are taken, the 3,626 behind it refused. Over real git, a run of the
  released driver stopped at each save, git command, suite and session step of its whole length, killed,
  interrupted or halted, in one world with no red and one whose sweep sends it back to a phase: 1,080 stops.
  Each with no tail step on record was finished here in one resume, every step done once, and nothing of the old
  order was in Pilot's list from the resume's start to the run's end. Each past it was refused, and the released
  driver then ended it as it does with no such try between, but for the stop's event in the report. A fixes pass
  over a run that ended there lands and pushes. Not played: a stop on a question, a moved origin, a shared repo.
  The scripts are in `/home/ubuntu/.pilot-xfer/tail-redesign/t7/w7/`.

  **The sweeps for the rehearsal** (`t5/w5-review/`) run on this as they are: a run they start marks itself. Of
  the main one every eleventh stop was played, over its 43 scenarios. Each way in which a stop differs from the
  unstopped run is there on `110621b` too, at the same step. One of those may want
  a look: in `repair_3`, a stop at 19 of the 52 saves of acceptance keeps the stop on the third commit behind a
  delivery from coming, and the review of W4's fixes has it that no stop but that one starts the count over. **Looked at
  and closed**: a round is counted as it opens, by what the test round reported, and not where the loop asks whether to go
  round again, which a stop there skipped. The newest form of that sweep is `t6/w6b-review/stops/`.

  **The tests.** 34 are new. One went with its rule, that a run whose tail began before the split step
  is not counted: the refusal comes before it. Of the rest, those that change have a name, the order of the
  steps or the mark in an invented state of the tail. 31 rules of the driver, the debrief, the header and the
  seed were broken one at a time, and 29 of the labeller's, and each turned a test red. The labeller gives every
  one of 375 real slices, all of them older runs, the labels it gave before.

  **Calls this page does not rule.**
  - **The refusal goes by any one record of a tail step**: a count, a record, a history row of no phase, the
    stage, or the list for Pilot with such a step begun. So a run back in a phase that its old tail appended is
    refused, though it is coding, and one in its refactoring phases is not. It comes before any repo or
    process of the run is looked at, and names the plugin of the run's last round, not its first.
  - **The fixes pass is not refused** over a run that ended on an older plugin: its report may be answered days
    after the release. `status`, `wait`, the debrief and the close-out read such a run as before.
  - **A round of Delivery has the wait for the lease on its clock**, as a code round has its gate's lock. The
    full run it makes for origin's commits has a step of its own, and Delivery's clock stands still meanwhile.
  - **A stop at acceptance is followed by "Delivery 2"** in the list, however little it did: that is what the
    driver does over such a stop, and the step's line says why.
  - **The log's `[sweep]` is `[full test run]`, `[test-phase]` is `[acceptance]`**, and a gate of the tail's no
    longer calls itself the doc gate. A dispatch's text and a contract's keys keep their names (§6).
  - **The operator's words that ask the stage session for its debrief** lose "consults", which no run has.
  - **The labeller's bump is a minor, 1.2.0**: no label of a run without the mark changes.

  **Left by W7**, each for the item that owns it.
  - **W8**: `run-loop.md` § The steps Pilot shows is rewritten, and `runner-state.md` has the mark and the
    refusal under § Resume and crash recovery. "Test phase", "split step" and "doc gate" still stand through the
    rest of the contract docs, the agents, the skills and `run_prompts.py`, and in the driver's own comments. This
    repo's `CLAUDE.md` does not list `run_tail.py` either.
    *Done*: the pages, the agents, the skills, the driver's comments, its log and its stops have today's names.
    The text of the prompts keeps "the test phase", by §6 and W7's call, and `test-agent.md` says once that
    this is Acceptance.
  - **E2**: a slice begun on the released plugin in `kubecoder-dev`, halted in its coding, and resumed on the
    branch's; one halted past its coding, and refused; and origin moved in Delivery, with two steps begun in
    Pilot's list at once.
  - **G**: PilotApp needs no change. Until five steps each of `delivery` and `acceptance` are done across the
    fleet, one of them at least listed ahead, Pilot shows no time left for a run that has them to come
    (`backend/app/services/step_estimate.py`). On 2026-12-24 at 08:40 two runs of the fleet were past
    their coding phases, PilotApp's slices 089 and 091, and two in them, 055 and 104. `begun_before.py` in
    `/home/ubuntu/.pilot-xfer/tail-redesign/t7/w7/` lists every run on the home that is not over, and which of
    them the new driver would refuse.

  **Review of W7** (`5e1efee`, merged as `04eb97f`; read 2026-12-24): 1 blocking finding, 9 advisory.

  "Run" and "read" mean what they mean in the review of W2. Everything was played at `0f185a2`, over real git, the
  older runs made by the released driver itself (`06b915a`, 0.10.187). The suite is green there, 2,716 passed, and so
  is the linter. The scripts, with a README, are in the shared home, `.pilot-xfer/tail-redesign/t7/w7-review/`.

  - **Blocking 1. The refusal's way out is closed once a project's `[delivery]` table is out, and costs the other runs
    where it is not.** It says "Finish the run on plugin 0.10.187: install it again, resume there", and the run-slice
    skill puts that to the operator as an action.
    - Run: the released driver stops at the consult, the review, the test phase or the docs, the new one refuses, the
      project's table reaches origin, and 0.10.187 takes the run up. It ends `protocol_failure`, "unknown top-level
      key(s): `delivery`", then with exit 2 at every start, and the new driver refuses as before. The slice's commits are
      on origin by then, and no test phase has seen them. Neither plugin can end the run. What is left is to take the
      table off origin by hand, and no line says so.
    - Run, in any project: the home is one for the fleet, so the older plugin comes back under every run. A run of the
      new tail that it then takes up does not know `tail`. Of 118 stops in one, 51 end in a `KeyError` (`gate_runs`), 5
      `blocked`, and 62 go on in the old order, one of them pushed and complete with no criterion ruled. The new plugin
      brings each that crashed to its end.
    - §3: the resume "says what to do: finish the run on the plugin that began it".
    - It takes a run past its coding at the release, which G rules out and the refusal is there for. *For the later
      items* of the review of P1 has the cause, under **G**, and not that it closes this door.

  - **Advisory 1. A red of origin's can become a phase of the slice, where the released driver took origin in.** It
    leaves `origin_taken` and no `slice_starts`, and then the new driver never moves the commit before the slice, by a
    later merge either. A run of the new driver alone notes the same red as older. Both runs that were in their coding on
    the home, 055 and 104, have such a record. It needs origin to be red as well. Run.
  - **Advisory 2. The run header calls each round of Delivery a delivery.** "1 delivery" of a run that a check stopped
    with nothing pushed, and of a project that does not push; "2 deliveries" of one push behind a red gate. The debrief
    has it right. Common. Run.
  - **Advisory 3. A plain delivery of two repos leaves eight gate rows, six of which ran nothing**, a green of before
    standing. `status` shows seven of them as `delivery-gate rN → green`, and the labeller has units up to "Delivery gate
    8". Of 328 finished runs on the home 274 have one such row and 41 two. Every run that pushes has this. Run.
  - **Advisory 4. Delivery can stay begun in Pilot's list through a phase, its review and its docs**: a stop in the full
    run that it makes for origin's commits, and a phase added over that stop. `run-loop.md` has it "paused until the
    round goes on", and that round never does. Rare. Run.
  - **Advisory 5. The debrief's figures count the pass's test-fixer as the run's**, where the pass's rounds are left
    out. It shows only where the figures are made again behind a pass, which the skill does not do. Run.
  - **Advisory 6. A second acceptance behind a session's own commit or a failed rollout has no `why`**, where
    `run-loop.md` says that each step past the first round carries one. Run.
  - **Advisory 7. Three narrow stops of the released plugin's own fixes pass.** Killed as it reached its record, a fix
    that is on origin is struck with "no gate of the fixes pass ran on it, not pushed". Stopped in its gate, its own
    commits are put aside as work the run "cannot tell for its own", and the fix is made again. Killed between a
    branch's cut and its save, the entry is carded over "another run's branch", as that plugin does itself. Run.
  - **Advisory 8. Old names that a run still writes to its log**: `[sweep] … noted`, `(sweep r1)` in most gate lines,
    and "so the sweep runs again" as a reason. No document, stop or event of 114 scenarios has one. Run.
  - **Advisory 9. Rules with no test**: of 40 broken rules of the readers 5 turn no test red. The two that a reader would
    notice: in the figures, a round whose project does not push, and one where the session delivers, told as delivered.
    All nine that were broken of the refusal turn one red, and no test there has a moved origin. Run.

  **What the item names as not played, played.**
  - *A stop on a question or an error, in the coding phases*: a question, an action, a `blocked`, a fault in the plan, a
    gate red at its cap, put right by hand or by a ruling, and a `blocked` test-fixer. Each was answered as the released
    document has it, carried in here, and the run ended right.
  - *The same past them*: a consult that bails, a question of the review's, a test phase's `blocked`, action and
    `unverified`, the docs' question and `blocked`, and a stop in a phase that the old tail appended. Each is refused, no
    repo and no session is touched, and the released driver ends it as without the try, but for the stop in the report.
  - *A moved origin*, over the stop or taken in by a phase, by a merge or a rebase, in the primary repo and in the
    sibling: the full run finds its red. Advisory 1 is what is left.
  - *A shared repo and the spec repo*: the phase goes on in the worktree it had, other sessions' commits on the base
    among them. So do a refactoring run and the split phases.
  - 253 more kills, interrupts and halts over eight such scenes ended as they should.

  **The calls.**
  - *The refusal goes by any one record of a tail step*: right by §3 and C7. Of 367 recorded runs that had a tail step 60
    coded a phase again behind it, and each has records whose meaning changed. No run was found that is refused and never
    left its coding, nor one past it that is taken. `--dry-run` over such a state does not say that the run would be
    refused.
  - *The fixes pass is allowed*: right. With no `delivery` on record it delivers and follows, a check that a fix takes off
    still runs and is told, and what the released pass had merged goes out, also over a moved origin.
  - *"Delivery 2" behind a stop at acceptance*: **weak, and wrong in the report's header.** The step's line is honest,
    "Goes over it again: the run stopped after the last one". But the header says "2 deliveries" and the figures "2 rounds
    (delivered, delivered)" of one push, with two more gate rows. 18 of the 328 finished runs stopped there. The
    estimate is hardly touched. Acceptance could come at once where the last round is delivered, no phase has merged
    since and nothing is owed, as it does already behind a failed rollout.
  - *The lease's wait on Delivery's clock, and a step of its own for origin's full run*: both hold. No minute was
    counted twice at 107 stops.
  - *The labeller's minor*: right. 15,708 units of 375 slices have the labels they had, and W6's fixes touch no file that
    it imports. "No reader of W7's takes any of them", of the keys of W6's fixes, is true.
  - *The readers of an older run*: 369 real states read as before at both commits, but for names, order and the consults'
    line. One figure is lost: an old run's consult has its minutes in none.

  **Not proven**: a halt for usage inside Delivery, Pilot itself, whose estimate was read and not run, and the labels of
  a new run's conversations, of which the units alone were read.

  **For the later items:**

  - **G**: before the plugin goes out, `begun_before.py` over the home, once more before a project's table does, since
    blocking 1 has no way back from there. Should a run be refused all the same, the older plugin is not installed again
    while a run of the new tail is alive.
  - **W8**: the refusal's words in `run-slice/SKILL.md` and `runner-state.md`, by what becomes of blocking 1.
    *Done*: the stop's own text says how such a run is finished, the skill hands it on as the operator's action,
    and `runner-state.md` § A tail that an older plugin began has the rule and why.

  **What became of its findings**, by the third fixes, as under *Review of the driver's fixes* (W4).

  - **Blocking 1**: fixed in words: the stop and the skill send nobody to a closed door (§3). A way that needs neither the
    old plugin's install nor the table off origin was found and is not built: the old tail's records cut off
    `state.json`, by which this driver takes the whole tail again. Ten stops and 93 kills ended so. It would overrule C7,
    and costs a review, a wrap-up and the docs once more. The script is `released/cutback.py`, beside the replays.
  - **Advisory 1 and 7**: AIWF-378. **Advisory 2, 3, 5 and 8**: AIWF-376. **Advisory 4 and 6**: AIWF-377.
  - **Advisory 9**: as advisory 25 to 27 of the review of the driver's fixes.

- [x] **W8. The prose, read whole.** `run-loop.md` § After the last phase, § The fixes pass and §
  The steps Pilot shows rewritten as one account of the new tail; `runner-state.md`,
  `project-contract.md`, `plan-template.md`, `close-out.md`, `agent-dispatch.md`, `pilot.md`,
  `labeller.md`, `preflight.md`; the agents and the skills that name the consult, the test phase's
  push or the doc gate; this repo's `CLAUDE.md` (its "Settled rulings" on the one review and on
  the gates at the tail), `README.md` and `docs/rationale/`. One fact, one place
  (`docs/AUTHORING.md`). One passage loses part of its reason: AIWF-321, a card of the Fieldnotes
  round, lets a code phase correct the test strategy because the doc phase runs after the test
  phase. Here the docs come before Acceptance, so that passage in `plan-template.md` and
  `/dev:onboard` is reworded to the new order.
  **How the pages stand.** `run-loop.md` § After the last phase is one account under a heading a step:
  Refactoring, Full test run, A red full test run, Slice review, Wrap-up, Doc phase, The gates after the
  full test run (it was § The doc gate), Delivery, Acceptance, Driver rulings, The generation bar and The
  close-out report. PilotApp's pointers hold, and every other one follows. Each old page was held against
  the code sentence by sentence before it was rewritten, and each rule and ground of it is in the new one,
  on the page that a pointer names, or in the dispatch or the stop that says it. A script held the old pages
  against the new ones: no card, no slice and no figure is missing. Sizes, on `main`, before W8
  and now: `run-loop.md` 25,500, 34,800 and 29,000 words; `runner-state.md` 11,000, 16,000 and 14,800;
  `project-contract.md` 4,300, 6,400 and 6,300; `close-out.md` 9,300, 10,000 and 9,200.

  **Found in the code and left**, each at the tip. *Run*: played, its script in the shared home,
  `.pilot-xfer/tail-redesign/t8/w8/`. *Read*: seen in the code alone. None is in the prose but as the code
  does it.

  Fixed here, by the rule at the head of §8, as W8 reads it:

  *All five are done or carded: 1 is L2, 2 is L6, 3 is L21, 5 is L19, and 4 is on AIWF-386.*

  - **1. The hold passes over a sensitive entry on a repo that no phase targets.** `close_out.touched_repos`
    reads the `root` keys of the state and the phases' Targets, and a repo that a phase committed in outside
    its Target is in `bases` and `outside_commits` alone. An entry with `area: sensitive` and that repo's
    name is on "a repository the slice did not touch", so it is not owed before the push, and the push takes
    out what it describes. `--due push` on the entry holds it all the same. Rare, and it can put a secret
    out. Run, on a state made by hand.
  - **2. A push that deploys goes out unasked, from a repo that a phase committed in outside its Target.**
    The start's ask names the repos of the plan's Targets and the one the run starts from. Such a repo is
    one of the run's from its phase's merge on, and is pushed as any. Only with auto pilot off, where
    Pilot's grants hold back a push that deploys. Rare. Read.
  - **3. In a repo of code that sessions share, a fixes pass can push another session's commit.**
    `_fixes_shared_commits` knows a fix there by the entry's id in the subject. Another slice's `B1: …`
    committed in the same window is taken for this slice's, gated and pushed; in the spec repo the entry is
    ruled carried out with no fix made. Rare, and no project has a shared repo of code. AIWF-373 has its
    other half. Run.
  - **4. With `test_phase` off and `push.enabled = false` Acceptance is not told of the gate before the
    push** (`delivery.told`, the `KEPT` round), and rules from the full test run's logs, which are of an
    older tree. In each run of such a project. Fixed here if the review calls it blocking, else a card. Run.
  - **5. The fixes pass's session gets no `PHILOSOPHY_LINE`** (`FIXES_PROMPT`). What it commits no review
    reads either, which is the ground the wrap-up and the test-fixers have the line on. The brief names
    those three, so the fourth was left. In every pass. Fixed here if the review calls it blocking, else a
    card. Read.

  Cards, by the same rule: rare, and nothing secret or held back goes out by them, and no person's work is lost.
  *Which card each is on stands under The last review.*

  - **6. A phase that merged origin's commits has them in the doc phase's files as its own**, and in the
    wrap-up's list of files. The slice review alone leaves them out (`_own_side`). PilotApp's slices 052 and
    091 had such a phase. Run.
  - **7. What a doc-writer left goes with its branch, and is not put aside**, where the doc phase is
    switched off over a stop: the pages of one that answered `question` (`_leave_doc_branch` runs before
    `_docs_switched_off`), and the uncommitted edits of one that was stopped, where the switch is itself an
    uncommitted edit. It is the writer's own work, for a phase that nobody wants any more. Run.
  - **8. A run can end over a push that nobody followed**, or a failed rollout that nobody looked at again,
    behind a round that the acceptance session delivered (`owes`): one the operator made over a stop, say.
    The dispatch says `NOT FOLLOWED`, and the rollout's entry stays open. Run.
  - **9. That no check read a push which another hand made is said nowhere** where its repo has a `before`:
    `check_table.unread` asks whether a check is named. Read.
  - **10. A phase the plan gains can wait behind more than it has to**: behind the round's pushes where the
    round has another hand's or a refused one on record, and behind an acceptance round where the session
    delivers or a rollout failed. Run.
  - **11. A phase that switches `push.enabled` on is delivered by the config of the driver's start** but for
    the switch: with a moved origin the session is told that "the driver takes no origin in this project",
    and with `test_phase` off the run bails with "the project does not push". Once a project. Run.
  - **12. An `accept` that first applies to a red build leaves no event** (`_build_red`), against
    `close-out.md`. Run.
  - **13. The acceptance session's uncommitted edits are looked at by nobody.** As on `main`. Read.
  - **14. The whole-suite rerun of a red row is not asked whether a container died in it**, as the first run
    and the rerun of the list are. A flake then reads as reproduced. Run, on a script that was not kept.
  - **15. A pass takes the name of a branch that an earlier one left** once somebody committed on it, whose
    commits go to `aside/<NNN>-fixes`: the earlier card names a branch that is gone. Run.
  - **16. Words that say other than the code does**: the stop on a review and the fix phase's dispatch have
    round 3 as "the last the loop funds", and rounds 1 and 2 are; `REVIEW_OWN_COMMITS` names rows `test
    phase r<n>` that read `acceptance r<n>`; `DELIVERED_RED_LEFT` promises a rebuild where the driver looks
    once more first; `COMMIT_NUDGE_PROMPT` asks for the commit on the phase's own branch, which rule 12
    excludes; the fixes pass's session is told of whole suites in a sibling that selects; and `status`
    prints "fix phases open" from a key that nothing writes. Read.

  One more is a rule and no code. *Rule 1 of `code-writer.md`* has a writer that meets a secret of an
  earlier phase's fix it with a commit on top, and say so in its done-record. The commit under it still goes
  out with the push, unless the review finds it there and the operator answers `Take it out`. W8 left the
  rule as it was. *L1 changed it.*

  **What the last review should give its time to:**

  - 1 to 3 above first, since they are what can put something out.
  - `run-loop.md` § Delivery and § The fixes pass, sentence by sentence against `delivery.py`,
    `check_table.py` and `fixes_delivery.py`: they changed most, and were written from what `03190e6` and
    `da382a4` do, which nobody has reviewed. The table on whose a red is in § Wrap-up, and the five steps
    under *Where a red belongs is measured*.
  - `runner-state.md` § Resume and crash recovery, against a run stopped at each step: the sweeps of `t6/`
    in the shared home play it.
  - The skill `run-slice`: its push ask names the repo the run starts from now, whose docs go out too.
  - Not the rationale pages, nor what stood on `main` already.

  **For G**: the row *The tail, redesigned* in `docs/rationale/history.md` has "the release after 0.10.187"
  where the release's version goes.

  **The last review** (`03190e6`, `da382a4` and `a96247e`, with PilotApp's `9211d0d0` and `e0171d7b`; read 2026-12-24
  at `a96247e`): 21 findings that are fixed here, 20 of them blocking, of which 18 are rare, and one advisory. 34 more
  are for cards, 10 of them blocking, and so are 12 of W8's own list. PilotApp's half is under P1.

  "Run" and "read" mean what they mean in the review of W2. The suite is green at `a96247e`, 2,910 passed, and so is
  the linter. The scripts are in the shared home, `.pilot-xfer/tail-redesign/t7/last-review/`, with a README: one or
  more a finding, each ending in `STILL SO` or `NO LONGER`. `tried/` has the reviewers' trial patches. They turn those
  scripts, and nobody has reviewed them: they show where a fix goes and are not it.

  **Most of what is fixed here has one of four causes**, each better answered once than finding by finding:
  - *Which repos are the slice's* is asked by landed ranges and Targets in some places, and by `bases` where it pushes:
    L2, L6 and half of L18.
  - *What stands on a base and is not this run's* goes out with this run's push: L3, L4 and L5.
  - *What the checks read* is known by its last commit and not by its range: L7.
  - *A person's work beside a run* is looked at over a stop, in repos the run has begun on, where the driver ended by
    itself. While the driver works, in a repo it comes to later, and after a kill, it is not: L13 to L18.

  **What a push takes along:**

  - **L1. Blocking, rare, (a). Rule 1 of `code-writer.md` has a writer cover a secret of an earlier phase's with a
    commit on top, and the push sends the commit under it.** Run, whole runs.
    - In a project with no scan the word is on origin with exit 0, no stop and no entry. The review's files show it,
      but for a `kind: Secret`, which the driver stubs there, and for one that a phase covered within itself, since a
      range's diff is net. With a scan the push is held. The rule contradicts itself: "can only commit on top" is as
      true of the writer. In DHCPApp's slice 001, where the rule comes from, the operator chose "Fold fix into P1".
    - *Every case*: a writer, a fix phase's writer and a red phase's go by this rule. The wrap-up is told right.
    - *Once fixed*: a writer that meets one in a commit of its own phase branch takes it out of that commit, by an
      amend or a rebase onto the same base. In a commit that a base has already, whoever made it, it rewrites nothing,
      takes the text out of the tree in its phase, and enters it: `append … --due push`, then `note --unsettled push`,
      with the commit and the path and nothing of the content. The run then stops before the push (`owed_hold`),
      played. `close-out.md` ("It is the wrap-up's, or once that is over a phase's own role's") and
      `docs/rationale/improvements.md` § *What must not be pushed is fixed before the push* say the same then. No new
      verdict and no code. "Take it out of the commit that has it", with no word on the branch, would have a writer
      rewrite the base under the run's record.
    - `outside/secret_on_top.py`, which reads the rule off the page between its two bold headings: keep those.
  - **L2. Blocking, rare, (a). The hold passes over a sensitive entry on a repo that the run pushes** (W8's 1, wider).
    `close_out.touched_repos` goes by the landed ranges and the Targets still open, and the push by `bases`. Run.
    - *Every case*: a repo a phase committed in outside its Target; **the primary repo where every phase has another
      Target**, whose docs go out (12 of Ansible's 57 slices; none of PilotApp's 82); a repo whose range L18 lost; a
      label written `../Lib` in place of `Lib`; and the fixes pass in each. None of 481 sensitive entries on record was
      passed over so.
    - *Once fixed*: the hold, before the push and in the wrap-up's list of what is owed before it, counts every repo of
      `bases`, the landed ranges, the open Targets and the spec repo, and compares the last part of the label's path,
      whatever its case. An entry on a repo the run does not push is still not owed. The routes of an entry
      (`_elsewhere`) count the repos of `outside_commits` too, and not `bases`: that would give the wrap-up entries on
      a primary repo the slice never touched, and change what comes to the operator.
    - `outside/hold_untargeted.py`, `outside/hold_pass.py`, `pass/sensitive_primary.py`.
  - **L3. Blocking, rare, (a) and (b). What a stopped run holds back goes out with the next slice in that checkout.**
    Run.
    - 074's review answers `critical` over a password, exit 4, nothing pushed. 075 runs whole in the same checkout:
      exit 0, the password is on origin, and 075's report is empty. The same where 074 stands at `owed_hold`, or at a
      writer's question over phases that no review has read. `run-loop.md` gives this as the ground for the pass's own
      branch: "on the base, what a check held or the operator refused would go out with the next slice". For a run only
      the project's checks go along. In PilotApp's record one slice ran whole and pushed while another stood stopped
      (040 over 035).
    - *Every case*: each stop between a run's first merge and its push, `Stop the slice` for good, an ended slice whose
      plan holds that repo, and a push that the acceptance session makes. Not the fixes pass, which pushes its own
      commits alone, and not a repo that sessions share.
    - *Once fixed*: before a repo goes out, commits on its base that another run put there have the run ask, exit 4,
      where that run is not over or its plan holds that repo. The question names the slice, what it stands at, the repo
      and the commits, and recommends to take that run up first. One option lets them go out, and holds for those
      commits; a resume looks again and asks nothing once they are gone. It is part of the hold, so it comes before a
      session delivers too. A person's own unpushed commits go out as before. `aiworkflow-checks.json` is the record to
      go by: a row a run, with its commits and its slice's folder, also where the project names no check (L4). The
      skill's `run-slice`, `run-loop.md` § Delivery and `runner-state.md` have the new stop.
    - A `blocked` stop would lock two stopped slices, each over the other's commits. One look as the run starts misses
      a slice that stops later.
    - `stop/next_slice_takes_it.py`.
  - **L4. Blocking, rare, (a). A run's row in `aiworkflow-checks.json` is missing, or is dropped, while its commits
    wait**, so the next push there is read by no check of theirs. Run.
    - *Two causes.* `check_table._waiting` counts as this run's own what `slice_commits.find` picked up, another
      slice's held commit included, and drops that slice's row. And `keep` writes a row only as a step lands something,
      and only while something waits: what a session, a test-fixer or Acceptance commits behind the last step has none,
      nor what a kill left between a merge and `note`. The other way round, a row stays where the acceptance session
      pushed all of it, and holds a later slice in a slice's name that left nothing.
    - *Once fixed*: in `_waiting` a commit is this run's own only where a session of the run reported it (`mine(…,
      found=False)`; not in `_came`, where the found ones have to count). A run's row stands from before its first
      landing until the run is over, whether or not anything waits, and longer only while something of its commits
      does. Written at each stop alone, it misses a kill.
    - `checks/waits_found.py`, `commits/another_runs_check.py`, `checks/waits_no_row.py`, `checks/stale_row.py`.
  - **L5. Blocking, rare, (a) and (b). A phase that commits beside its Target takes out all that waits in that repo.**
    `_touch` (`run_loop.py:7695`) makes the repo one of the run's whatever its base holds. Run: 073's commit waits in
    Lib under 073's `## Push holds`, 074's phase on App commits one file in Lib, exit 0, and 073's commit is on origin,
    in no report. A person's unpushed commit goes the same way. A `github:` Target in that state is refused.
    - *Once fixed*: a repo that no phase targets becomes one of the run's only where each commit that its base has over
      origin is as young as the phase (`_older_than_phase`). Else the phase's commit there is the operator's action
      that `_keep_outside` enters today. To refuse on any commit the verdict leaves out would turn away the writer's
      own. A sibling that is a Target stays as it is: preflight lets it be ahead on purpose, and L3 asks there.
    - `outside/held_beside.py`.
  - **L6. Blocking, rare, (a). With auto pilot off, a push that deploys goes out unasked** (W8's 2, wider). Run.
    - *Every case*: a repo that a phase commits in outside its Target; a phase that Acceptance, a red or the operator
      adds on a repo that no `target=` named at the start; and a phase that switches `push.enabled` on, where the start
      asked nothing. Declined or not, those repos were never named. No PilotApp slice has a push ask on record.
    - *Once fixed*: where the launch has no grant for a push that deploys, no repo goes out that the operator was not
      asked about. The launch, and each resume, says so and names the repos agreed to, on record in `state.json`;
      `delivery._going` holds against them, and the driver stops before such a repo's first push with the start's own
      decision. With the grant nothing changes. To name every sibling at the start would ask about pushes that nobody
      makes.
    - `outside/push_ask.py`, `pages2/unasked.py`. Each launches the driver itself, so both want the new switch.
  - **L7. Blocking, rare, (a) and (b). The driver pushes a range that no check read, where origin's branch went back
    after the check.** `delivery.py:1016` and `fixes_delivery.py:916` hold the pushed commit against what was gated,
    and not where the range starts. Run: App's build is followed, somebody takes a commit off Deploy's or Lib's origin
    by a forced push, the base still has it, and the driver puts it back. PilotApp and PilotDeploy have no forced push
    of `main` on GitHub's record, AIWorkflow has three.
    - *Every case*: a run, the fixes pass, a repo that is out already, a deleted branch of origin's, the wait for the
      lease, and an origin that went on after it was rewritten, where the driver's rebase brings the commit back.
    - *Once fixed, two things.* A push goes out only where every check of `check_table.before` passed on its exact
      range in this round, else the round starts over. And no push gives origin a commit that its branch had and has no
      more: the run stops (`blocked`) and names those commits. By the first alone, what the scan does not know goes
      back out.
    - `checks/rewound.py`, `checks/pass_rewound.py`, `delivery/origin_back.py`, `delivery/origin_back_pass.py`.
  - **L8. Blocking, rare, (a). The table of before moves past the slice's own edit of it.** `check_table._came` takes a
    commit it does not know for origin's. Run: 074 takes Lib's scan off and has the word in App and in Lib. App is
    held, the operator clears it by a new commit and pushes that, and the resume pushes Lib unread, with no event about
    the table. The next slice's push of App does the same. An amend that keeps author and date holds.
    - *Once fixed*: the table never moves past a commit that a push out of this checkout carried since the run began
      (`slice_commits.sent`), whoever made it. The price is one `Retire it` where another slice retired a check from
      the same checkout meanwhile.
    - `checks/table_moved.py`.
  - **L9. Blocking, rare, (a). One repo's push lets out an entry about a file in a repo that did not go out.**
    `let_out.passed` records only the repos with something to go out, so `_about` does not see that the entry names a
    file of another, and falls back to all of them. Run: a cleared sensitive entry, its `repo` unknown, names
    `Deploy/chart/keys.yaml`; Deploy is held or has nothing yet, App goes out, a later phase changes that file, and
    Deploy goes out unasked. §2.4: "those with a file it names".
    - *Once fixed*: an entry is owed for each repo it names, by its label or by a file, until that repo went out with
      it. One that names neither goes by the repos that had something to go out. Which repos an entry went out with is
      kept an entry: to record every repo, and to take "nothing to push" for "not out", breaks
      `test_what_an_entry_can_be_about…`.
    - `delivery/let_out_held.py`.
  - **L10. Blocking, very rare, (a). The hold is not read again behind a test-fixer that answered `blocked` where the
    gate then passes** (`delivery.py:1379`). An entry due before the push that this session entered goes out.
    `run-loop.md`: "again after a test-fixer has worked in it". Every other road of a fixer's round comes back to the
    hold. *Once fixed*: any fixer's round in the gate has the hold read before the next push.
    `pages1/hold_after_blocked.py`, `delivery/hold_after_blocked.py`. Run.
  - **L11. Advisory, (a). The driver has the operator push by hand what no check has read, and does not say so.** Run:
    the action for a repo under `## Push holds` (`_report_hold`, `run_loop.py:16727`). *Every case*: that one, the
    entry the planning seeds for a hold, and "Take P<n>'s commit … out by hand" (`run_loop.py:13201`). *Once fixed*:
    each names the checks that have not read those commits, with their commands, or says that the project has none, in
    one shared sentence. `checks/held_by_plan.py`, `delivery/held_unread.py`.
  - **L12. Blocking, rare, (a). A scan written from `project-contract.md` takes Pilot's own `Accept it`.** Lines 341 to
    344 have the check read the operator's answer in `asks/`, and nothing says how that is told from Pilot's.
    PilotApp's scan is right; `/dev:onboard` sends the next project to that page. Run. *Once fixed*, the bullet's last
    sentence reads: "A check that can be wrong reads it there, in the lines Pilot wrote into the `decision` block:
    `answer: Accept it`, and `by:`, who gave it. **`by: agent`, or no `by`, is Pilot's own answer and clears nothing.**
    The block's `options` name `Accept it` too, answered or not. Nor does the check take anything the slice commits as
    an answer;". `pages2/scan_from_the_page.py` builds its scan from the page's words.

  **What somebody does beside a run:**

  - **L13. Blocking, rare, (b). A session is sent into a tree with somebody's edit in it, or onto their branch.** Run,
    each with exit 0 and nobody told: an edit made over a stop, or with no stop at all, in a repo that only a later
    phase takes up is committed as the phase's; one in the primary repo while the slice review reads goes out with the
    docs, which no review reads; and a branch of their own left checked out there becomes the run's base, is pushed
    with their unfinished commits, and the phase's work never reaches `main`. §3: "An edit is put aside and the report
    says where", and "somebody's own branch that is checked out gives way to the run's". 52 of 86 PilotApp slices
    landed in more than one repo, so only the person's act is rare.
    - *Every case*: `_run_phase` and `_doc_phase` as they cut a branch, `_base_branch` as it first records a base,
      `_touch`, a phase added over a stop, and an edit made just before an interrupt with no session open, which
      `as_left` takes for the session's.
    - *Once fixed*: before a phase's or the docs' branch is cut in a repo that no session shares, whatever is
      uncommitted there is put aside with its event. A repo's base is the branch it stood on as the run first saw it
      (`base_seen` has it), and never `HEAD`; one with no upstream stops the run (`blocked`), as preflight refuses it
      at the start. To put later repos into `bases` early has them gated and pushed, and to take origin's default
      branch breaks a run on another base.
    - `stop/goes_out_unasked.py`.
  - **L14. Blocking, rare, (b). What somebody does beside a working session is thrown away with its round.** Run:
    nothing of it is on a branch, in a tree or in `set-aside/` behind these.

    | The round | An uncommitted edit | A commit |
    |---|---|---|
    | A phase gate's test-fixer that is not `clean` (`_check_fixer`) | gone | gone, and only its tip is logged |
    | One of the full run's or of Delivery's gate | gone | kept on `aside/` |
    | The wrap-up's session, in any repo of the run (`_wrap_up_settle`, `_wrap_up_discard`) | gone, and the wrap-up is left out | not played |
    | The fixes pass's session, the same functions | gone, and every fix is carded | kept on `aside/`, and every fix is carded |
    | A doc-writer that asks (`_leave_doc_branch`) | gone | gone |

    - `runner-state.md`: "the driver holds what is there against what its own round is known to have left". The
      likeliest is the pass, which runs just after the operator has answered.
    - *Once fixed*: the driver discards nothing uncommitted without a copy in `set-aside/`, and drops no commit that
      the round's verdict does not list without a branch. What reports the round names the place: the event of a
      left-out wrap-up, the card, the red's entry or question. Its own leftovers get no event of their own each time,
      as `put_aside.tree` would give them; and the soft-failure way never calls `put_aside.report`, so a copy alone
      tells nobody.
    - `stop/thrown_away.py`, `pass/edit_lost.py`.
  - **L15. Blocking, rare, (b). After a kill an edit on a phase's own branch goes out as the phase's, or vanishes
    unsaid.** Known under *Left as they are* of the third fixes, and worse than it says: the writer that is taken up
    again is told "The working tree is exactly as you left it", and commits it; killed in the phase's gate, the edit
    lands in the phase's `set-aside/`, no writer follows, and nobody is told. Run. 11 of 86 slices had a kill.
    - *Once fixed*: with a session to go back to, all that is uncommitted goes aside and the session is told where, as
      for the docs. Where a phase merges with something in its `set_aside` that no writer was given, the report has the
      event. A state with no `stood`, as 0.10.187 leaves, goes the same way. A fresh writer is still told of the dead
      one's work.
    - `stop/killed_on_a_phases_branch.py`, `loop/killed_edit.py`.
  - **L16. Blocking, rare, (a) and (b). A test-fixer's round taken up after a stop puts back the history that somebody
    rewrote.** `over_a_stop.fixer` moves the round's start only where the session had committed nothing and the driver
    was not killed. Run: the fixer commits an attempt, the run is interrupted, a private text is taken out of P1's
    commit by hand, the fixer answers `issues`, and the base is the old history again, the text on origin.
    - *Every case*: a stop behind a commit of the fixer's, a kill with one or without; the full run, Delivery's gate, a
      red build and the fixes pass, whose branch gets the old text back.
    - *Once fixed*: at a resume, killed or not, a round whose `head_before` is no ancestor of the branch any more
      starts at the commit that took its place (`history_rewrite._Commits.became`), and where none is found the run
      stops (`blocked`). Set to `HEAD`, the refused attempt stays in; asked in `_check_fixer`, the fixer's own amend
      counts as a person's.
    - `loop/fixer_rewrite.py`.
  - **L17. Blocking, rare, (a). After a kill nothing sees that a base was rewritten.** `_brought_back` and
    `history_rewrite.over_a_stop` go by `stood`, which a killed driver did not write. Run: killed in a writer, the
    second resume puts what was taken out on origin; killed in the wrap-up, the doc-writer is handed the old diff.
    - *Once fixed*: where `stood` has no base for a repo, the commit in `base_seen` stands in for it, for these two
      uses alone: for the rest, somebody's edit would pass for the session's. A rebase of the driver's own since then
      is no rewrite of a person's, and wants a test.
    - `loop/killed_rewrite.py`.
  - **L18. Blocking, rare, (a). New since `da382a4`. A base rewritten over a stop can take a phase off the record, and
    then no review reads it and no sensitive entry on it holds the push.** `history_rewrite._move_range` drops `landed`
    where it cannot place the range, and nothing takes its place. Run, each with exit 0, where `03190e6` reviewed the
    phase and held: a plain `git pull --rebase` where the phase had merged origin's commits, a squash with new words,
    `rebase --ignore-date`.
    - *Every case*: any range with an `origin`, under any rewrite, `Take it out` among them; one whose first or last
      commit was squashed, dropped or re-dated; a commit outside a Target that has no name any more. The review, the
      docs, the digest, `_slice_migrations` and `owed._in_phases` read the range, and so does what is followed.
      AIWF-369 has the docs' half.
    - *Once fixed*: behind `follow`, each commit that the base has over the slice's start, that origin did not bring
      and that no record has, is on the record of the phase that lost its range, as `outside_commits` with
      `unreported`: of the one whose old commits it is `same` as, else of the last one lost. That keeps the phase's
      `Never print:` paths. And a repo of the run's stays touched (L2). To keep the old range hands the reviewer the
      text that was taken out.
    - With it, in the same function, advisory: `_reported` leaves out the docs' own commits (`doc_phase`, its
      `earlier`), so a second docs run is handed the old sha of one that was rewritten to take a text out.
    - `commits/phase_off_the_record.py`, `loop/docs_earlier.py`.

  **The fixes pass:**

  - **L19. Blocking, in every pass, (a) and (c). Its session is not told of the change-discipline doc** (W8's 5). What
    it commits no review reads, and PilotApp's page on a public repository names the pass. Two passes on record put an
    option of a private close-out document into a pushed commit's message (PilotApp `f0028348`, PilotProjects
    `b9076c0`), with the short rule in `CLAUDE.md` by then.
    - *Once fixed*: `FIXES_PROMPT` has `{philosophy_line}`, filled by `_philosophy_line()`, with a test as the other
      three have. `TEST_PHASE_PROMPT` wants it the same way, since Acceptance commits too and that page names it
      (read). No word on public repositories goes into the plugin.
    - `pass/philosophy.py`.
  - **L20. Blocking, not rare, (c). The pass sets a repo up and then changes what is checked out there**, and good
    fixes are left out by a red of the install. `_fixes_run` runs `_fixes_setup` and then brings the base up to origin;
    taken up again it sets up on the base and then checks out its branch, which can have origin's newer lock file. The
    card says "red with them on two runs and green without them", since the run without them has a setup of its own.
    Run. 2 of 21 recorded passes lost their fixes so, 057's and 069's.
    - *Once fixed*: before a session or a gate works in a repo, the last setup there ran on the tree that is checked
      out for it: for each base that moved, and in `_onto_branches` behind its checkout. The check for a repo that is
      gone stays first.
    - `pass/stale_setup.py`.
  - **L21. Blocking, rare, (b). A commit in the spec repo, or in another that sessions share, stands for a fix by its
    subject alone** (W8's 3, wider). Run.
    - *Every case*: the session commits a page for B1 and then times out or is `blocked`, and B1 is struck as fixed
      with App's half nowhere; another slice's "B1: …" in the spec repo strikes an entry nobody fixed; and in a shared
      repo of code that commit is pushed, also where this pass's own fix was taken out by hand, which is worse than
      AIWF-373 says. In 3 of 18 slices with a pass another slice's commit was taken for a fix (057, 059, 081). All
      three touched `slices/` alone.
    - *Once fixed*: in a repo that sessions share a commit is the pass's only where its session's verdict reports it,
      by `slice_commits.same`: the verdict and `FIXES_PROMPT` get a `commits` list as every other role has. What the
      subject finds is left as a candidate for the session that is taken up after a stop. One that changes nothing
      outside `slices/` is no fix. And it settles its entry only where the session ended well; else the entry is a card
      with the reason and that commit. `_change_of` never goes by an entry's id in a shared repo.
    - Two that a naive fix breaks: read `commits` and not ask for it, and every fix in the spec repo is carded; card
      whenever the pass has a `reason`, and a fix in the spec repo alone is carded since another entry's code was red
      (069's P7).
    - `outside/shared_pass.py`, `pass/half_fix.py`.

  **Cards.** None of the three holds for these. Those of one line of this list share a card, and so may lines of one
  theme.

  - *Delivery's rounds* (`delivery.py`), five blocking: **the gate tests what is checked out and pushes the branch's
    commit**, so with somebody's edit or branch there a red commit goes out (`stop/gate_on_another_tree.py`; the look
    that L13 adds, once more at the top of a round, closes it). **Two ways a run does not end**: a hand's push
    overtaken in a repo with no `follow` has one acceptance session after another, and a failed rollout under a later
    red that an `accept` covers is looked at without end, the lease held (`delivery/endless_unfollowed.py`,
    `endless_accepted.py`; a condition each, in `tried/delivery.patch`). **Two red builds whose fixes are in each
    other's repo** are asked about for ever (`crossed_reds.py`). **A held repo with a red build and a commit on top**
    ends as `delivered` (`held_over_red.py`). Advisory: a commit that the acceptance session leaves in a held repo is
    told to nobody (`held_commit_untold.py`), and the open action on a failed rollout can name the older of two pushes
    (`older_push_named.py`).
  - *What became of a fix* (`fixes_delivery.py`), three blocking: **the pass ends in a traceback at each start** where
    it has commits in a sibling alone and the primary's base moved (`checks/pass_primary_moved.py`, a `KeyError` in
    `slice_commits.own`); **a fix reverted on origin while its build is followed** is struck as fixed
    (`checks/pass_reverted_in_follow.py`); **a fix that was taken out is struck as fixed** where another fix stands on
    the next line, a deleted file was edited since, the commit that takes it out names its entry, or one commit fixed
    two entries (`checks/fates.py`, seven cases). Advisory: a fix that a later commit moved is carded
    (`commits/pass/moved_fix.py`), and five wrong words or cards (`pass/cards.py
    remark|rebased|off_half|fresh|unnamed`; its `reverted` fits in L21).
  - *Answers that lead nowhere*, two blocking: **a slice whose push ask was declined cannot end** where a criterion
    needs that push, since no page has the session give it `owed_after` (`pages2/declined.py`); **the recommended
    answer at the third follow-up generation stops the run each time** (`pages2/generation.py`). Advisory: which verb
    accepts a red build (`accept_build.py`), and `Retire it` with a note that says not yet (`checks/words.py`).
  - *A session or a hand beside the run*, advisory: a commit on a base while the pass's session works leaves every fix
    out, where §2.8 says that it holds nothing up (`stop/base_commit_beside_a_session.py`); two stops that no resume
    gets past, of which L13 ends one (`stuck_at_every_resume.py`); a halt behind a kill's resume loses the notice
    (`told_too_late.py`).
  - *Commits outside the run's repos*, advisory: what the wrap-up, the doc-writer or Acceptance commits in one goes to
    no origin, and a log line is all there is (`outside/other_roles.py`, `delivery/acceptance_elsewhere.py`); `Take it
    out` over a commit outside its Target stops each resume (`outside/take_out_beside.py`); a repo that joins a run is
    gated with no `kc project setup`, and so is a phase's base brought up to origin (read); a sensitive entry on the
    spec repo stops the run over a push already made.
  - *`slice_commits.py` at its edges*, advisory: the first push out of a fresh clone, made by hand, is followed without
    its range (`commits/first_push_of_a_clone.py`); a changed text file that is not UTF-8 ends the resume in a
    traceback; a stop between a phase's merge and its stamp with the base rewritten over it ends in `lost_work`; and
    what another slice pushed out of this checkout meanwhile is in this slice's review and docs.
  - *The review's row* of a red phase of Delivery's that changed nothing speaks of a full test run nobody made,
    advisory (`pages2/red_empty.py`).
  - *Sentences that say other than the code does*, advisory, 19 of them on `run-loop.md`, `project-contract.md`,
    `runner-state.md`, the skill and three prompts: `sentences.md`, beside the scripts, has each with its line, who
    acts on it and the corrected words.
  - *The suite* does not run in a `python` container of 1 GiB from a cold clone, as `.kubecoder/project.yaml` says it
    does: four workers compile the test files at once, and the container dies after four seconds. PilotApp's
    environment has such a one. Run.

  **W8's own list.** 1 is L2, 2 is L6, 3 is L21 and 5 is L19. **4 is not blocking by the rule**: of 20 repositories
  with an `.aiworkflowrc` none switches `test_phase` or `push` off, so no project meets it: a card. **6 to 16 are
  cards.** For 7, the pages are the session's own, and a person's edit there is L14. 9 can use L11's sentence. 15 is
  the last case of AIWF-373, which it need not be filed beside: a pass of an older plugin leaves no `fixes_left`, so
  the next one takes its branch's name at once. The first half of a commit that somebody split in two is AIWF-371's.

  **The four answers of `da382a4`, each as one rule.**
  - *What comes in inside an open round*: right for a stop in a repo the run has begun on. L13 to L17 are what it does
    not reach.
  - *What another session finds where the pass is at work*: right, on both sides. What a stopped **run** leaves is L3.
  - *Which commit stands for a fix*: laying the change on again is right where the lines around it stand. Where another
    fix changed the next line it says "worked on" of a fix that is gone, which is the card on *What became of a fix*.
  - *By which table a waiting commit is read*: right that the checks stand beside the commits. L4, L7 and L8 are its
    holes, and PilotApp's own scan closes the edits of its own line.

  **`slice_commits.py`.** Author, second and subject held over some 50 acts: rebases, an amend, a squash, picks,
  reverts, `git am`, a pull with a merge, a push by URL and by force. No two of PilotApp's 1,812 commits share all
  three, nor of AIWorkflow's 742; one pair of PilotAppSpecs' 6,050 does. What breaks is what is done with the answer:
  L4 and L18.

  **The calls** in the two lists were held against the tip. Eleven said other than the code does and are corrected
  in place, as are five lines for the changelog. None overrules a line of §9.

  **The pages.** No sentence of `run-loop.md` § Delivery, § The fixes pass or § Wrap-up, of `runner-state.md`'s resume
  or of the skill has somebody do harm. L1 and L12 are the two pages that do. A table and three commands written from
  the contract's words pass preflight, the dry run and `project_command.py`. Each stop has its line in the skill, but
  `generation_exhausted`, which is a card.

  **What holds.** Passes over the state and the store of 24 slices that older plugins ran ended with exit 0, sessions
  and gates faked. Some 700 random runs over three repos, with holds, checks that hit, a wrapper that lies, red builds,
  failed rollouts and answers at random (`delivery/player.py`), broke no rule but by L7, L10 and what the card on
  *Delivery's rounds* has. The text that `Take it out` took out stands in `review/diff_r<n>/` alone, which git ignores.

  **Not reached**: submodules, a `state.json` restored from git, two live drivers at one lease, kills in the random
  runs, a shared repo of code but for L21, `Take it out` in the spec repo.

  **What became of its findings.** All 21 are fixed, each with a test that was red before it, and every replay of them says
  `NO LONGER` on the tip. The words of the page above say what is so once one is fixed. Here is what was built.

  | Finding | Fixed |
  |---|---|
  | L1 | Rule 1 of `code-writer.md`: out of a commit of the writer's own, or entered, which stops the run before the push. Words alone |
  | L2 | `close_out.pushed_repos` for the hold, `touched_repos` for the routes, and a label read by the last part of its path (`names_repo`) |
  | L3 | `another_run.py`, a stop before anything goes out: `another_run`, `Keep them back` or `Let them out`, the second from a person alone |
  | L4 | A run's row stands from its start until it is over (`check_table.keep`, `delivery.stand`), has its own commits alone, and what a merge is about to land |
  | L5 | `_touch` refuses a repo that no phase targets where something older than the phase waits: the phase's commit there is the operator's action |
  | L6 | `push_ask.py` and `run --ask-push`: a stop before the first push of a repo nobody was asked about, `push_ask` |
  | L7 | `delivery._as_read`: no range goes out but the one the checks passed. `delivery._taken_off`: no commit, and no branch, goes back to an origin that dropped it (`blocked`) |
  | L8 | `check_table._came` stops at any commit that was pushed out of this checkout since the run began |
  | L9 | `let_out.py` keeps, per entry, the repos it went out with |
  | L10 | Any round of a test-fixer's in the gate has the hold read again |
  | L11 | `by_hand.py`, one paragraph in the three actions: the checks as lines to paste, or that there is none |
  | L12 | The bullet of `project-contract.md`, as it is worded above. Words alone |
  | L13 | `over_a_stop.clear`, as the run comes to work in a repo. A base is what `base_seen` has |
  | L14 | `put_aside.py` is the one place through which the driver discards, and what reports a round says where its leavings are |
  | L15 | An edit on a phase's branch is put aside after a kill too, and the writer is told where; with no writer after it the report has it |
  | L16 | `over_a_stop.fixer`, by `history_rewrite.became`; the run stops where no commit is found (`blocked`) |
  | L17 | `base_seen` stands in for `stood` where something of that commit is really gone |
  | L18 | `history_rewrite._put_down`: what no record has goes on the record that lost its own. The docs' own commits follow too |
  | L19 | `{philosophy_line}` in both prompts |
  | L20 | `_setup_repos` passes over a repo that is set up on what is checked out there, so whoever needs one asks |
  | L21 | `fixes_delivery.read_shared`: the verdict's `commits`, and else a card that names what was found |

  One more was found by the second play of the cards, and is fixed: an edit that lay in a held repo before the pass was
  dropped where its base was put back (`_wrap_up_settle`).

  **Three gaps that these fixes left**, closed after them (2026-12-25). Each has a test that was red before it, and a replay
  in the same folder that says `STILL SO` at `916ac752` and `NO LONGER` since.

  | Left of | What was still so | Closed |
  |---|---|---|
  | L17 | Behind the last phase a rewrite after a kill was held against where that phase had left the base. So a commit of the wrap-up's or of a test-fixer's that somebody took off came back with the docs' branch, or a red phase's, and went out. `loop/killed_tail_rewrite.py` | `base_left`, a mark beside `base_seen`, moved on as the run comes to work in a repo, as something lands there and as the driver rebases it. The same stop at each step, and the same way out |
  | L15 | What somebody edited on a phase's branch while its gate ran, with no stop, was committed by the test-fixer's round, or was gone with one that was taken back. `stop/edit_in_a_gate.py` | `over_a_stop.in_a_gate`: put aside before that session starts, or as the driver is stopped in that gate, with its event. What the suite leaves again, round after round, is told of once |
  | L6 | The fixes pass pushed, and deployed, a fix in a repo that nobody was asked about. `pass/push_unasked.py` | The pass stops before its first push (`push_ask`): `Push them` or `Leave the fixes out`. `fixes` takes `--ask-push` and `--no-ask-push` as `run` does |

  The fourth of that report stays as it is, by L15's own words: a new file that somebody adds on a phase's branch after a kill
  goes to the next writer as the dead one's. It is on AIWF-383.

  **The calls of these three.**
  - **`base_seen` does not move**, since `slice_commits.find` tells by it which commits no session reported. The new mark stands
    beside it. It also stands behind the rebase that a phase's start makes, which hid a rewrite of a phase's own commits too.
  - **A new file is the suite's where an earlier gate had left it in that checkout as well**, a new folder counted as one. So the
    first time it has an event, whose words say that the tests may have left it. An edit of a file that git has always has one.
    A person's new file under the very name of one that was put aside before has a copy and no event.
  - **A repo counts as pushed by the run where its record or git's own log of this checkout has a push of the run's commits.** One
    that went out of another clone alone is asked about once more.
  - **The pass asks about all its unasked repos at once**, before its first gate, and `Leave the fixes out` holds for all that is
    not on origin, an agreed repo's fix among it, as at its other stops.
  - **An edit while the full test run or Delivery's gate runs on the base is as it was**: a test-fixer's session there can still
    commit it. It is the same case one step on, was not asked for here, and is on AIWF-383.
  - **A kill in the instant between git's merge and the driver's next write is as it was**: what somebody takes off the base then
    is merged once more, since the record says that it is still to be. It is on AIWF-383.

  **Their sweeps.** `t6/w6b-review/stops/` has the act (`rewrite`) and two scenarios of a gate that somebody edits in, and
  `t6/w6-review/passstops/` four of the new question, each with a rule for it.
  - *The run*: 12,764 stops over 21 scenarios, at every step. What broke is that instant, at each landing and nowhere else; the
    new file after a kill that L15 leaves; a second event on what a suite had left, where the kill fell between the copy and its
    record; and five that the code before these fixes shows as well, by the same stops played there. One of those five is new
    to the record: a writer interrupted with work that already turns the gate green stops each resume (AIWF-383).
  - *The fixes pass*: 5,279 stops over 24 scenarios, and no rule broke.
  - The replays of L6 and of L13 to L18 all say `NO LONGER` still.

  **What became of the cards**, each played once more on the tip:
  - *Delivery's rounds*, with W8's 8 and 10: AIWF-380. "The gate tests what is checked out" is closed by L13.
  - *What became of a fix*: AIWF-381. Its case `reverted` is closed by L21.
  - *Answers that lead nowhere*, with W8's 12: AIWF-382.
  - *A session or a hand beside the run*, with W8's 13: AIWF-383. Of the two stops that no resume gets past L13 ended one.
  - *Commits outside the run's repos*: AIWF-384.
  - *`slice_commits.py` at its edges*: AIWF-385. The stop behind a phase's merge ends in `lost_work` after a plain Ctrl-C too.
  - *The review's row*, with W8's 4, 9, 11 and 14: AIWF-386.
  - *The suite*: AIWF-387.
  - *Sentences*, with W8's 16: corrected here, but for one that L21 made true.
  - W8's 6 is a comment on AIWF-359, its 15 one on AIWF-373. Its 7 is closed by L14.
  - PilotApp's, under P1: P-684.

  **The calls of these fixes.**
  - **The question on another run's commits has two answers and no third.** `Keep them back` is `Stop the slice` under a name that
    says why, and the driver reads neither. Where the other run stands at this same question over this run's commits it
    recommends letting them out: that run is past its own hold, and the project's checks still read the push.
  - **A commit that somebody made anew, with words and a date of their own, is nobody's**: it goes out with no question, as a
    person's does, and the other run's checks read it.
  - **Both questions come before the gate**, and for a session that delivers too. So a repo that the operator agreed to waits as well
    where another of the same round was not asked about.
  - **`--ask-push` stays on record**, and `--no-ask-push` lifts it: a switch that a resume forgot may not open what it holds.
  - **A run that is refused at its start leaves no row.** Nothing of it is touched.
  - **The wrap-up is dispatched into a repo that had somebody's edit in it**, which is put aside first. It was left out.
  - **A test-fixer's verdict at a phase's gate has `commits`**, as the full test run's. Without it each of its own would be kept
    as somebody else's.
  - **The record of what a repo was set up on is the driver's, in memory**: over a stop another slice may set the same checkout up.
  - **What stood in a repo as a round was cut short** goes on the record alone, with a copy and a branch: it is most likely that round's own.

  **What a run that 0.10.187 began gets.** It has no row, no `stood` and no `push_ask`. As it is taken up it gets its rows, with
  the commits its phases merged, before a session or a gate runs, and all that is uncommitted goes aside. **One that is never taken
  up has none**: its commits go out with the next push of that base, with no question, as they do today, and the next slice's own
  checks read them.

  **The sweeps** are up to date with the new stops: `t6/w6b-review/stops/` has five scenarios more (`LAST_REVIEW` in its
  `harness.py`: another run's commits let out by a person, and by Pilot first; a repo nobody was asked about; a person who
  edits in both repos while the review or the acceptance session works), and a rule for each.
  - *The run*: 1,532 stops, kills and halts over those five scenarios, one at every step, and 3,630 over the 87 others, one at each
    ninth. No rule broke that held before: the two that did are known (`repair_3`, under W7's review). With a person's edit or
    branch over the stop, 710 more: what broke is on AIWF-383 (a new file on a phase's branch, killed in the gate) and AIWF-369
    (an event entered twice), or is told to a fresh writer as a dead one's work, as L15 has it.
  - *The fixes pass*: 3,378 stops over 25 scenarios and acts. What differs from the unstopped pass is the event on what a cut-short
    session had left, which is new with L14, and what the tip before the fixes shows as well.
  - *A run that 0.10.187 began*, stopped at each step of the released driver and taken up by this one (`t7/w7/handover/`): 458
    stops. The one new line is the event on what a writer's session that was cut short had not committed.
  - *At random*: 240 runs of `delivery/player.py`, 224 of them clean. The other 16 are the cases of AIWF-380: a held repo with a red
    build or a commit nobody is told of, an entry on a rollout that stays open, a push that nobody followed, and looks without end.
    None sent anything out unread, and none put back on origin what was taken off it, a rule that the player has since. 15 of
    these seeds were played on the tip before the fixes as well, and each broke there too, three of them by L7 alone.

  **For E1 and E2: what a stopped slice does to the next one in the same environment.**
  - **One that this plugin ran and that stands stopped or halted, with commits on a base**, has the next one stop before its first
    push there, with the question of L3. Only a person's answer passes it, so Pilot's own answer to it changes nothing. Bring each
    of the 17 to its end before the next, or take its commits off the base.
  - **One that the released plugin began and halted has no row**, so the next slice pushes its commits along and asks nothing. Of the
    two that are halted there on purpose, take up the one that is still in its coding (13) before another slice runs in that
    environment. Take the commits of the one past its coding (14) off each base once it was refused: the refusal leaves no row either.
  - **An ended slice whose plan holds a repo** has every later one that pushes that repo ask, until its commits are out or off.
  - A checkout that a stopped fixes pass left on its branch stops any other run there (`blocked`), as before.

  **For G**: `begun_before.py` was run on the tip and works. The suite is AIWF-387's in a container of 1 GiB: in PilotApp's
  environment it is `cexec modern-app uv run --with pytest --with pytest-xdist pytest -n 4`. **A slice that is halted in its coding at
  the release is taken up first in its environment**, before a new one runs there, by the rule above.
- [x] **P1. PilotApp's half** (P-665, with P-662), on PilotApp's branch `tail-redesign`:
  - `.aiworkflowrc`: `[migrations]`, `take_origin`, and the `[delivery]` table for PilotApp and
    for PilotDeploy;
  - the follow command, over the fleet's `track_build.py`, with a red build's failing tests by
    name. It checks first whether Build-Main publishes its test results in a form a tool can
    read, and adds that where it does not;
  - the push wrapper, over `scripts/roll-check.py`;
  - two `before` checks: the scan for credential patterns over the range to be pushed (§9, R9),
    and production's pod and images recorded for Acceptance to compare;
  - `docs/slice-test-plan.md` and `docs/slice-test-deployed.md` split into what the driver does
    and what Acceptance does, the local live checks moved to Acceptance (§9, R10), the passage on
    the retired rebase agent gone, and the case where the agent delivers kept;
  - `docs/slice-doc-plan.md`: the docs are written before the push;
  - the repo's public rule made a convention the slice review reads the diff under (§9, R9).

  It depends on W4 for the key names, and can start on the docs before.

  **What was built.** The docs are `4e7f3b2e`. The commands, their tests, the contract and the docs in line
  with them are `ef36cfae`, with merges of `main` before it (`55ef4853`) and after it (`c3569a3a`). The fixes
  of its review are `07461f41`, `cf2b7f96` and `40d3ff76`, those of the review of the fixes `14837bf7`, those of
  the review of the last fixes `9211d0d0` and `e0171d7b`, and this text says what stands since. PilotApp's
  `docs/slice-delivery.md` is the page that describes them. PilotApp's pages have what PilotApp alone knows, and
  name this repo's `docs/run-loop.md` and `docs/project-contract.md` for what the driver does.

  | `.aiworkflowrc`'s `[delivery]` | PilotApp | PilotDeploy | PilotProjects, AIWorkflow, KubeCoderConfig | Any other repo (`others`) |
  |---|---|---|---|---|
  | `before`: `scripts/scan-credentials.py` | yes | yes | yes | yes |
  | `before`: `scripts/production-record.py` | yes | yes | | |
  | `push`: `scripts/push-delivery.py` | yes | yes | | |
  | `follow`: `scripts/follow-delivery.py` | yes | yes | `true` | |

  - **The follow** asks Jenkins for every build a job still has, and goes by those that carry the commit: the first
    one, where it is green and skipped its work, then the newest green one that did its work, then one that runs,
    which it waits for, then a skipped one further on, then the red one. `track_build.py` does each wait and the
    roll. A failed rollout, or a green build that rolled nothing, is 2, and all it did not foresee is 3. Over
    PilotDeploy it goes through the range commit by commit, and follows an empty commit as the one of the
    stage's that it stands on, whose sync it has Argo CD run again.
  - **Build-Main's results needed no change**: `modernApp.testSuites` publishes both large suites' JUnit,
    red or green. The list is written only where it is all that is red. There is none for a red stage that is
    no suite, for a suite that reported no failed test, where Playwright met an error that belongs to no test,
    and where `AaC/PilotApp` is known to be red too.
  - **The wrapper** pushes `DEV_PUSH_COMMIT` and no later commit. It waits up to 11 minutes for a roll under
    way, then renders PilotDeploy's chart at that commit and at the one `pilot-dev` last synced: a push that
    leaves the pod alone is a plain one, and so is one to a stage where nothing serves, or a mend could not go
    out. A pod that an eviction puts in the old one's place is no roll's, and a roll that began is watched to its
    end.
  - **Production's record** says where PilotDeploy's `prd` is and which release moved it there. A `prd` at a
    commit that no release records is a finding of the comparison.
  - **The scan** reads messages, paths and added lines, those a later commit removed too, for 24 patterns and
    for the values of the environment's own secrets, percent-encoded, escaped and in base64 as well. A hit is
    always a stop. The scan that runs is the one PilotApp's `origin/main` has, no list of exceptions stands
    anywhere, and a change of the scan is a hit itself. A private key is looked for in the whole of each file
    changed. The operator's `Accept it` at the stop clears a hit: the scan reads it in the document, for that
    value in that file and for that slice. A reason beside it has to say that the hits are none.
  - **`scripts/history-only.py`** lists the lines that a commit of a range adds and a later one takes out,
    which the slice review's diff files leave out.
  - **A build is made again by a push**, a lost one too, which ended before its checkout or never came: an empty
    commit, which the driver pushes under the lease and the roll check. For a lost one the session that resumes
    makes it, and the follow's last line has the command.
  - **The caps**: a check stands under a `timeout` of 15 minutes. The push and the follow end by themselves, the
    push within 2 h 55 min and the follow within 2 h 45.

  **What the docs left open, settled.** `[delivery]` and `delivery/r<N>/` are as the docs guessed. `<recorded>`
  is the file `production` in the check's own folder, and Acceptance compares with
  `production-record.py --compare`. Architecture has no entry, since preflight refuses one without its clone.
  The driver scans it by `others`, and a slice that reaches a repo with no entry is delivered by hand, since no
  command of PilotApp's follows a push there. The image first is an order and no longer a delivery by hand.

  **Proven** on real builds and the live stage, which was only read:

  - the follow on `e05ba827`, red in #340 and green in #341: 0, after the later build. On #342 and #336: 1, with
    their failing tests, which the backend's verb then ran from that list. On #335, whose backend suite was
    killed, and on #313, which ran out of its time: 1 and no list. On a `Skipped:` build and on a range of
    PilotDeploy's: 0. Playwright's names on #335's one failure, the only one Jenkins still holds;
  - the wrapper from a clone of PilotDeploy with a local bare origin: a plain push for a docs commit, the roll
    check for a changed pod, which pushed the gated commit and not the one after it;
  - whether a push rolls the pod, on four commits of PilotDeploy's, and on twelve by the same render against
    the stage's ReplicaSets;
  - the scan over the whole history of the four repos: what is left is a sample token in an article AIWorkflow
    keeps and the account's name in a file PilotDeploy no longer has it in;
  - every `before`, and PilotDeploy's `follow`, through `sh -c` with the driver's variables; the table in this
    branch's `project_config.py`, and all three profiles of its `preflight.py`;
  - since the fixes: the follow of `d38a8da1`, built green in #306, and of the commits of #334, #340, #342 and
    #345, each 0 after #346, and each of those builds alone by `--build`; the wrapper, pushing to a local bare
    origin, 8 on #334's commit, 6 on #342's, and 2 after its 15 minutes on #339's, whose roll was long over; and
    this branch's driver through a whole delivery with PilotApp's own table and scripts, the outside a stub.

  707 tests hold the six scripts, `scripts/roll-check.py` among them. A `--build <n>` of the follow's reads one
  build of the past, for the review.

  **Shown by the release's push**, `4392cf90` on 2026-12-25, whose build is #354, each held against `track_build.py`,
  `kubectl` and Jenkins read beside it:

  - **A real roll watched by the wrapper to its end.** It pushed at 13:50:58, took the build's pins in at 14:13, saw the
    old pod go and the new one get ready, and ended at 14:14:44 with exit 0: 25.7 s down, 5,474 reads, 27 of them failed,
    all in the gap. The new pod runs four containers of `dev-354`, the editors' proxy's among them, which the wrapper
    had not met before.
  - **The follow behind it**: exit 0 in two seconds, "delivered: PilotApp/Build-Main #354 is green, and pilot-dev runs it".
    `AaC/PilotApp` #328 is green too.
  - **Production unmoved**: `production-record.py --compare` exit 0, on the pod and the release of before the push.
  - **The scan run from `origin/main`'s own copy**, by the table's command, now that `origin/main` has one: exit 0.

  **Shown under the driver** since, in slices 055 and 104 (under G, *The first real slices*): the two checks before the
  push, the wrapper through #356 and #357 and the rollout of each, and the follow behind it.

  **Unproven still:**

  - the follow waiting on a real build that still runs. Over PilotApp the wrapper stays until the roll is over, so the
    follow finds the build ended, as it did in slices 055 and 104. It waits by itself only behind a wrapper that ended
    early, as one whose listings failed;
  - a rollout that fails on the real stage, and a real eviction or lost node. What the tests feed of a pod has the
    columns and the values of a real one;
  - the three hours of a wait that runs out: played with the clock faked, or cut short;
  - a build superseded while the follow waits on it. Those that Jenkins holds, long over, are read right;
  - a real build lost and made again, and a real sync that failed and is followed as it runs again. Played with the
    outside a stub. The follow of `4fb3fb3`, whose sync is long over, goes by `b8cdb6c` as it should;
  - a red sidecar or image stage, of which Jenkins holds none;
  - a stop answered through Pilot itself. An answer that Pilot's own writer put into the driver's own document is
    read right.

  **For the later items:**

  - **G**: the plugin goes out first, in both homes, and PilotApp's branch after it. 0.10.187 refuses the
    unknown `[delivery]`, so on the installed plugin every run, plan and triage of PilotApp would stop.
  - **W4's fixes**, advisory 11, held here for sure: PilotApp's collector and sidecar read neither test
    variable, so a red build that did not come again here was always told as one whose tests could not run.
    Fixed there: a component that is green and leaves no list is passed over.
  - **G**, too: PilotApp's `origin/main` has no scan before that push, so the table's command ends with 128
    until then. The session that makes the release's push runs the branch's own scan over it. It names each
    commit that changed the scan as a hit, and that is a stop like any: the operator accepts it in an
    answered document, which `--answers` has the scan read. They can answer before that day: *For the
    release*, at the end of the review of P1's fixes, says how.
  - **E2**: a `before` that cannot do its work holds the push as a hit does: `production-record.py` once the
    cluster has not answered for 11 minutes, the scan where the test account's variables are not set. A hit
    answered `Accept it` through Pilot on pilot-dev is worth a scenario: Pebble's stub check has to read the
    answer as the scan does.
  - **W8**, or the next item that changes the prompts: the wrap-up's and the two test-fixers' are to carry
    `PHILOSOPHY_LINE`. Nobody reads what they commit for an excerpt of a real project, and the page that tells
    them to do it themselves reaches neither (advisory 18 of the review of P1's fixes).
    *Done*, with a test for each of the three.
  - **The review**: calls of this item that no line here rules are PilotProjects', AIWorkflow's and KubeCoderConfig's
    entries, the first two of which Pilot decided; the values of every secret in the environment in the scan, beside
    the test account's two; the 11 minutes for a roll under way; and a later push's green build taken for a red
    one's.

  **Review of P1** (`4e7f3b2e`, `55ef4853`, `ef36cfae`, `c3569a3a`, read 2026-12-24): 8 blocking
  findings, 28 advisory. Two more blocking ones are the driver's and stand under W4, *Found by the
  review of P1*.

  "Run" and "read" mean what they mean in the review of W2. Runs of the driver were made on `7805f3d`
  and, for what is said of it here, again on `1bc8ff1`. The scripts that replay the blocking findings are
  in the shared home, `.pilot-xfer/tail-redesign/t9/p1-review/`, with a README.

  **Blocking, the scan** (`scripts/scan-credentials.py`):

  - **Blocking 1. A slice clears its own hit, and nothing says so.** The driver runs the script of
    PilotApp's working tree, which holds the slice's own merged commits.
    - Run: a range with a token and the entry in `ACCEPTED` that accepts it: exit 0, "nothing found", and
      the driver pushes it. A pattern loosened in the same range does the same. For PilotDeploy,
      PilotProjects and AIWorkflow an entry that nobody committed is enough.
    - Run: an entry holds for its rule in the whole file, for good. A second GitHub token in an accepted
      file passes, and so does a new client secret in `test_web_push.py`, which has an entry today.
    - No output names an accepted hit. The slice review reads the diff, but the wrap-up, a fixer and the
      doc phase write after it.
    - C6: "A scan hit is always a stop." R9: "holds the push on a hit".
  - **Blocking 2. The scan misses credentials of the kinds it names, in the form they are used in.** Run,
    each.
    - A Telegram bot's token in its URL, `…/bot<token>/…`: 15 of the 16 patterns want a word boundary
      before the token. So does a token after a colour code, an escaped `\n` or `%3A`.
    - An OpenBao token. The rule wants `hvs.`, `hvb.` or `hvr.`, and OpenBao, which the estate runs, gives
      `s.`, `b.` and `r.` by its docs.
    - The test account's name and password in a sign-in form's body, and any of the environment's secrets
      in base64: only the raw value is looked for.
    - `docs/slice-delivery.md`: "the patterns of tokens and keys … and the values of this environment's own
      secrets, the two credentials of the test account among them". The histories of the four repos hold
      none of these forms.

  **Blocking, the follow** (`scripts/follow-delivery.py`). All three matter more since `1bc8ff1`, by which
  a commit whose build went red is followed again, and one that another hand pushed too:

  - **Blocking 3. A docs build that skipped its work is taken for the slice's delivery**: a false 0.
    `_green_after` takes the newest green build that carries the commit, whatever it did.
    - Run: #10 red, #11 the same commit green with a roll that failed, #12 docs alone. The follow of the
      slice's commit exits 0 and says "nothing rolled, no deployed check is owed". The tracker says 5 of #11.
    - The page has Acceptance make no deployed check then, so nobody looks at a stage that did roll.
    - `project-contract.md` § Delivery: 0 is "the build is green and the stage rolled, or there was nothing
      to build".
  - **Blocking 4. A later build that still runs is not followed, and the old red is told again**: a false 1.
    - Run: #10 red, #11 running on a commit that stands on the slice's. The follow exits 1 after a second,
      with #10's list. Once #11 is green it exits 0. A running build of the very same commit is waited for.
    - Build Now builds the head of `main`, which is a later commit once another slice has pushed. The
      operator who answered `delivery_red` with "Build it again" is then asked the same again.
    - The contract: "After a red build somebody built again it follows the new one." `run-slice/SKILL.md`:
      "resume once it has started: the run follows it". `test_follow_delivery.py:468` holds the wrong rule.
  - **Blocking 5. Once 40 later builds were made, it can never tell.** `track_build.py` looks for a commit in
    the newest 40, and `_build` goes no further on its 3.
    - Run, on Jenkins: `d38a8da1`, built green in #306, which Jenkins still holds, exits 3. #307 to #346
      took 49 hours. A run that waits two days for its operator stops `blocked` at each resume.
    - The contract: it must bear being started again "once the build is long over".

  **Blocking, the push** (`scripts/push-delivery.py`, `scripts/roll-check.py`):

  - **Blocking 6. A stage that lists two pods for good can never be pushed to.** Both scripts count every pod
    of the label, in whatever phase. Rare.
    - Run: one ready pod beside a `Failed` one, which an eviction leaves and no roll deletes. The chart's
      `readings` volume has a limit past which the kubelet evicts the pod, and `docs/deployment.md` says so.
      Also run: a pod that hangs terminating on a lost node, beside its `Pending` successor, which is when
      the mend matters. Exit 4, three times, 36 minutes, then `blocked`. No session here may delete a pod.
    - `docs/slice-delivery.md`: "eleven minutes at most, until one ready pod stands". In the first case one
      stands.

  **Blocking, the docs:**

  - **Blocking 7. What a plan owes Delivery stands where no plan role is sent, and nothing refuses a plan
    without it.** `docs/slice-delivery.md` says that PilotDeploy goes first in a slice of both, "so its plan
    always names the order", and that a slice that reaches a repo with no entry "is delivered by hand".
    - Read: planning is handed `docs/change-discipline.md`, which has neither rule. `plan-writer.md` says
      "the project's procedure doc" and names none.
    - Run: with no `## Push order` the dry run has no objection, and the driver pushes a repo with no entry
      by a plain `git push`, with no scan. For Architecture, which is public, that breaks R9. One past plan
      targeted it. With both repos, PilotApp goes first, and its build fails on a key the chart lacks.
    - Before, the test phase's session read these rules as it pushed.
  - **Blocking 8. A line that one commit of a phase adds and the next takes out is read by nobody.** Rare.
    - `main`'s page had the test phase read `git log -p origin/main..main` before each push. Now
      `docs/change-discipline.md` sends the slice review to the diff files and, by `git log <range>`, to
      "the messages of the commits …, which the diff files do not carry", and says that no session reads the
      slice again. The diff files are net, so they do not carry such a line either.
    - Run: an excerpt added and removed inside one phase is in neither, passes the scan and is published.
      Of the 114 phases since slice 070 in the public repos, 4 had such lines.
    - The page's own rule: a later commit "leaves it in the history the push publishes". R9.

  **Advisory, the scan:**

  - **1. Forms of a written literal that it misses**, each run: a value under 24 characters with no quotes,
    a typed TypeScript constant, the fallback in `os.environ.get`, a container's `name`/`value` pair, an
    option, flow YAML, a URL with a password and no user, a Secret's `tls.key`. `change-discipline.md` names
    the fallback as a breach, so there the slice review is what is left.
  - **2. What a merge itself adds to a binary or `-diff` file is not read**, where the docstring says "A
    binary file is read as text". Run; rare, `main` has one merge in 1,806 commits.
  - **3. No text says how a false hit is cleared.** Run. The driver's document says that what was found "has
    to come out of that commit", and the script's last line says "an entry in ACCEPTED". Neither page nor
    skill says who writes it. In fact somebody commits it to PilotApp's `main`, unread by a review, and it
    goes out with the slice: for a slice of AIWorkflow alone that is a full build and a roll of PilotApp.
  - **4. Rare ones**, run: a path is masked only for what a rule finds; `diff.relative`, `log.showRoot` or
    `git replace` blind it; UTF-16 is not read; a line of 40,000 characters takes 14 s, and the time is
    quadratic.

  **Advisory, the follow:**

  - **5. A build that is red before its checkout exits 3**, since Jenkins records no commit on it. Run; read,
    #322 was one. The contract says 1. It is advisory because the run stops and asks, and a new build ends
    it. But no output names the build or keeps its console.
  - **6. A red `AaC/PilotApp` behind a green build that rolled exits 1.** The driver's document then says "the
    stage does not run the slice", which is false. Run; none of its last 50 builds failed.
  - **7. A green build that rolled nothing is delivered**, where no Application follows it or its console has
    no pin line and it is not `Skipped:`. Rare. Run.
  - **8. A later green build that took the slice back out gives 0**, and green and then red on one commit
    gives 1. Rare. Run.
  - **9. Its own reads of Jenkins are never tried again**, where the tracker's are for two minutes. One 502
    loses a red build's list. Run.
  - **10. A script that Python cannot read exits 1**, "the build is red", and the contract now warns of just
    that. Run. The gate meets it first, since the tests import the scripts.
  - **11. The list can be a part of the red**: Playwright's report leaves out an error that belongs to no
    test. Rare. The report run, the list read.
  - **12. "80 minutes, above everything the wait can take" is false for a superseded build.** #319 into #320
    took 83. Read.

  **Advisory, the push and the record:**

  - **13. After a green build whose sync fails, the roll check waits out its 80 minutes** with the lease held,
    since the old pod still serves. The follow could have said so at once. Run.
  - **14. PilotApp's `timeout`s undo a fix of `1bc8ff1`.** The driver no longer starts a command again that
    hung to its own cap. `timeout` ends it sooner, with 124, which is tried again: a hung push holds the
    lease for 5.5 hours, a hung follow for 4. The push run, the follow read.
  - **15. Another push's roll is told as this one's**, where its pin commit lands within a minute or two, and
    whether a push rolls is settled before the wait and not after it. Rare. Run.
  - **16. A promotion reads as a finding.** The record holds the pod's name, so a promotion, or a pod started
    anew, makes `--compare` exit 1, and so does step 8's "older than the push". Production was promoted 26
    times in the last 14 days. The record is not made again after a wait for the lease. No page says how to
    read a 1. Run.
  - **17. Small ones**, run: with no `cexec` the wrapper ends in a traceback and 1 where it says 4; ended by
    `timeout` it loses the roll check's own lines and files; an evicted pod in production costs each reading
    eleven minutes.

  **Advisory, the docs:**

  - **18. `docs/slice-doc-plan.md` says "the driver pushes what it writes" and "push nothing"**, and orders an
    edit of KubeCoderConfig's skill whatever the slice touched, which nothing pushes. Run. The dispatch
    tells the writer to enter such an edit in the close-out report. Slices 057, 076 and 081 met it.
  - **19. No option of the `critical` stop takes a breach out.** They are "Fix once more", "Go on" and "Stop
    the slice", under the words "problems that put the slice or its premise in question". Run. Once the
    commits are rewritten by hand, the resume still funds a fix phase unless a ruling stands. Read.
  - **20. By hand, the commands do not run as printed.** Read: a background command of the session ends after
    30 minutes, or two hours at most, and the push and the follow may take 110 and 120. Run: the scan's
    `../PilotApp/…` is no path from a clone under `/work/scratch/`, where Architecture's sits.
  - **21. "No whole run follows them here"** (`docs/suites.md`, `.aiworkflowrc`) is no longer so: where origin
    moved, the driver makes the full run again behind that gate, as `slice-delivery.md` says. Read.
  - **22. Two answers or none**, read: whether a slice of PilotProjects alone owes the store's update; where
    the log of the gate before the push is; "A tree whose gate is red is not pushed", though a noted red
    is; the day a ledger row takes; that a check's second folder ends in `_2`.
  - **23. PilotProjects and AIWorkflow are told as "that wait is yours"** since `1bc8ff1`, though a push there
    starts nothing. A `follow` that ends 0 would say it. Run.
  - **24. Comments that still say "the doc gate"**: `.kubecoder/project.yaml:39`, `select_tests.py:5`. Read.
  - **25. Pointers into the moved text go stale at the release**, in PilotAppSpecs: nine decisions that name
    `slice-test-plan.md` §1 (D152, D160, D279, D321, D365, D373, D375, D376, D384), D281 by half, D370,
    `design/server-runtime.md:673` and slice 091's plan, which also changes the old pages' counts. Read.

  **Advisory, the tests.** 287 rules broken one at a time: 191 turned a test red and 96 did not,
  a few of which change nothing.

  - **26. No test runs a script to its exit.** With `sys.exit(main())` cut to `main()` in all four, every test
    is green, and the scan prints its hits and lets the push go. Run.
  - **27. Rules that can be broken unseen**, run: an environment's value masked in a path; what Jenkins is
    asked for, `result` among it; `DEV_PUSH_BRANCH` and `DEV_PUSH_REPO`; the newest of several builds; an
    aborted suite beside a red one; every time limit; parts of the patterns; the repository in `ACCEPTED`.
  - **28. Two stubs are kinder than the real tools.** The tracker's summary gives one row where a commit was
    built twice, and the real one two. `helm` takes any parameters. Run.

  **The merges** carry `main` whole. Every sentence of the two old pages that `main` changed is in the page
  its text moved to, or is a job the driver has now, but for one, that a repo with no row in the dispatch
  has its verbs run, and the driver gates each repo that has a manifest; no number, exit or rule is in its
  old form but that of advisory 21; nothing is said twice in two ways. Slice 103's text is untouched. No
  hunk is neither side's, and no link of PilotApp's is broken.

  **What the second session wrote** holds, but for four lines. "Jenkins holds none" of a red collector: #345
  is one, and it gives 1 and no list, as it should. The follow does not pass over a red build for every
  later green one that carries it (blocking 4 and 5), and does for one it should not (blocking 3). "Without
  one a false hit could never be cleared" is right, and hides what an entry lets through (blocking 1). And
  the calls it reports leave out that the local live check is made in three cases alone.

  **The calls no line rules:**

  - *The values of every secret in the environment.* Right, and wider than R9 asks. With blocking 2.
  - *`ACCEPTED`.* **Against C6 as built** (blocking 1). Whoever commits in a slice can add an entry, and a
    slice can clear its own hit with it and be pushed. That a false hit needs some such way is right.
  - *A later green build counts for a red one.* Right, and the contract asks for it. With blocking 3 to 5.
  - *Eleven minutes for a roll under way, and a push with no roll check to a stage with no pod.* Right: every
    broken stage tried got its mend at the first try, but for blocking 6.
  - *A repository with no entry is delivered by hand.* Right as a rule, and **short of R9**, by which the
    driver runs the scan: there a session does, if the plan says so (blocking 7).
  - *A breach is `critical`.* Right: a fix phase cannot take it out. **The operator sees it**, as a stop with
    no option that fits (advisory 19).
  - *PilotDeploy first, registry entries by hand.* Right, once a plan's author reads it (blocking 7).
  - *The dev stack only where the slice calls for it.* Right beside R10, which says where the local checks
    run: a deployed stage settles the rest. **The operator sees less checked**: `main`'s page has every
    criterion that the suites left open and the stack can show checked there too.
  - *PilotProjects and AIWorkflow in the table.* Right by R9. A false hit there costs what advisory 3 says.

  **What can be shown before the release.**

  No build of `main` was under way from 00:23 to 01:30 on 2026-12-24, so none was followed as it ran.

  - *Shown now, on the real Jenkins, pods and site, from a clone whose origin is a local bare repository:* the
    wrapper round a push of PilotApp. On the commit of #342, which is red, it exits 6, and on that of #334,
    which skipped its work, 8, with that one commit pushed each time. The follow of the same two exits 0,
    after #346 for the first.
  - *Shown now:* a red stage that is no suite, #345's collector.
  - *Shown now, with the outside a stub:* the driver calling every command, and each exit of each. The follow
    on a build that still runs and on a rollout that failed, with the real `track_build.py`.
  - *Can be shown before the release*: a build and its real roll, watched by the wrapper and followed as they
    run. `live/ride-a-build.sh`, beside the replays, waits for the next build of `main` and does both, and only
    reads. It is worth most after the fixes, which change both scripts.
  - *Cannot be*: a rollout that fails on `pilot-dev` itself, and a red image or sidecar stage, until one comes.

  **A full run before the release is not called for.** The branch changes no file of the application, the
  collector, the sidecar or the Jenkinsfiles, and `main` at `7268fbdf`, which it holds whole, is green in
  #346. What reads a changed file was run on one worker: `tests/scripts`, 232 passed; the lock's and the
  selection's, 61; the publication's, 273; three Playwright specs, 46; lint clean. `tests/scripts`
  passes on three workers too, as the build runs it. The release's push is not skipped, so Build-Main runs
  both suites whole before it writes a pin.

  **What `1bc8ff1` asks of PilotApp's commands.** No key, variable or exit changed. A command that is stopped
  now ends with every process it started: run with the wrapper, and nothing of PilotApp's has to change.
  What it touches is advisory 10, 14 and 23, and the weight of blocking 3 to 5. The table is read once, as
  the driver starts, so an operator who changes a command mid-run starts the run again.

  **What holds.** Each script gets every variable it reads and ends where its page says, in six deliveries by
  the real driver: PilotApp, PilotDeploy, both in either order, PilotProjects and AIWorkflow. The commit that
  goes out is the gated one alone. Every failure of the scan and the record holds the push. With invented
  values, none is in any output, document or state of a held push. Each of #332 to #346 gave its true exit by
  `--build`, and all 16,105 names of #346's report are the ones pytest and Playwright take. The render that
  settles whether a push rolls matches the live Deployment. After a hit of the scan, a history
  rewritten by hand resumes and is delivered.

  **For the later items.**

  - **The fix item**: blocking 7 has a half in the driver, W4's advisory 27, and blocking 1 one in the words of
    `delivery_hold`, W4's advisory 28.
  - **W5**: W4's blocking 11 is about the dispatch that W5 takes over.
  - **G**: the pointers of advisory 25 are corrected as PilotApp's branch lands, and what slice 091 changes in
    the two old pages is carried to the new ones by hand, if it landed first.

  **What became of the findings** (`07461f41`, `cf2b7f96`, `40d3ff76` in PilotApp, 2026-12-24). Each one fixed
  in a script has a test that was red before the fix.

  - **Blocking 1**: fixed. The driver runs the scan of PilotApp's `origin/main`, `ACCEPTED` is gone, a change of
    the scan is a hit, and the operator's answer at the stop is the one way out (*What was built*). Played with
    this branch's driver and the real scan: no answer and Pilot's own hold the push again, the operator's
    `Accept it` lets it go. `ACCEPTED` had spared the operator two stops in 2,121 commits, one in each repo it
    covered.
  - **Blocking 2**: fixed. Of OpenBao's `s.`, `b.` and `r.` tokens only one with a digit in it is found, or the
    names of methods would be hits. One in about 70 has none.
  - **Blocking 3, 4 and 5**: fixed, by one rule for which build says how a push ended.
  - **Blocking 6**: fixed, in both scripts and in production's record.
  - **Blocking 7**: fixed. `docs/change-discipline.md`, which every role of the planning is handed, has a
    section *What a plan owes the delivery*, and `others` has the scan for every repo with no entry.
  - **Blocking 8**: fixed. The slice review runs `scripts/history-only.py` over each range. Of 108 phases since
    slice 070 five list anything, eight lines at the most.
  - **Advisory 1**: fixed, each form, with no new false hit over the four histories.
  - **Advisory 2, 3 and 4**: fixed. A path is masked for what its lines hold too.
  - **Advisory 5**: in part. It stays 3, since Jenkins ties such a build to no push. The output names it, and its
    console is kept.
  - **Advisory 6**: the exit stays 1, and the last line says that the stage runs the slice and the model's job
    alone is red.
  - **Advisory 7**: fixed, as 2.
  - **Advisory 8**: the second half is fixed. A later commit that takes the slice back out still gives 0: no
    build tells it, and nobody but the operator makes one under the lease.
  - **Advisory 9**: fixed.
  - **Advisory 10**: left. A script Python cannot read turns the gate red before any push, and a wrapper for it
    would be one more script to read.
  - **Advisory 11 and 12**: fixed. A list that Playwright's output shows to be a part is not written.
  - **Advisory 13**: fixed. A build that wrote its pins leaves the roll 15 minutes.
  - **Advisory 14**: fixed. The push and the follow have no `timeout`, and each ends by itself.
  - **Advisory 15**: whether a push rolls is settled after the wait now. The first half is left: the lease keeps
    every other slice's push away, and the follow says which commit the stage runs.
  - **Advisory 16**: fixed. The comparison goes by the images, and those that PilotDeploy's `prd` pins are a
    promotion's and no finding.
  - **Advisory 17**: fixed.
  - **Advisory 18**: fixed. A doc edit in a repo the slice did not change is an entry in the close-out report.
  - **Advisory 19**: the driver's, and fixed there. The page names `Take it out`.
  - **Advisory 20 to 24**: fixed. 23 by a `follow` that is `true`.
  - **Advisory 25**: the release's.
  - **Advisory 26 to 28**: a test runs each script to its exit, the first thing done. Some 400 rules were broken one
    at a time, and two went unseen, neither of which changes an exit. The stubs answer as the
    real tools do.
  - **The old lock rule** in four comments: corrected (`07461f41`).

  With W5 (`d255957`) and the fixes of P1's review in the driver, PilotApp's pages say what `owed` is for a repo
  not out yet, what stands of the deployed checks after a failed rollout, and that the driver pushes an empty
  commit where a red build is to be built again. An empty commit does start a build of all the red one left
  undone: `scripts/skip-build.py` judges everything since the last green one.

  **The ride of a build is owed.** None of `main` started between 01:30 and 03:40 on 2026-12-24, and slices 089,
  091 and 104 were stopped then, two of them at the quota limit. `live/ride-a-build.sh` was run with the fixed
  scripts on #334's build, long over: the wrapper's 8 and the follow's 0. It waits in
  `.pilot-xfer/tail-redesign/t9/p1-review/`, beside a README that says what the ride should show.

  **Review of P1's fixes** (`07461f41`, `cf2b7f96`, `40d3ff76`, read 2026-12-24): 2 blocking findings, 21
  advisory. Two more blocking ones and two advisory are the driver's and stand under W4, *Found by the review of
  P1's fixes*.

  **The first review's eight are fixed in every case they name**, but for one kind of credential in blocking 1
  (blocking 1 below). Each of those made in a script that was there has a test that is red without it.

  **Blocking:**

  - **Blocking 1. Another private key in the place of one that the file has is no hit** (`scan-credentials.py`).
    Rare. A key is found by its header line alone, and where only its body changes git shows the header as
    unchanged.
    - Run: the operator accepts an invented key, and a later commit of the slice puts another there: exit 0,
      "hits 0, accepted 1". The same over a key that `origin` has: exit 0, "nothing found".
    - `docs/slice-delivery.md`: "Another value in the file … is a new hit". R9. It is blocking 1 of the first
      review, "a second GitHub token in an accepted file passes", left for this kind. The old scan had it too, and
      none of the four repos has ever held such a header.
  - **Blocking 2. The page has a build that ended before its checkout built again by hand**
    (`docs/slice-delivery.md`, the second row of exit `3`): "somebody builds it again".
    - Run: the resume then finds the build green and goes on. The stage has rolled with the devlock free and no
      roll check. An empty commit on the base and a resume goes out by the driver, under both.
    - §2.6.1: "So the roll of that build is under the lease and watched by the wrapper, which one started by hand
      is not." The page: "Every roll of a running pod is watched". It is W4's blocking 12 by another door. Of the
      50 builds Jenkins holds, #317 and #322 failed so, after a second.

  **Advisory, the scan:**

  - **1. `Accept it` with a natural reason accepts nothing.** With more than one hit, a note that has `not`, `only`,
    `but`, `except`, `without` or `unless` in it voids the answer: "These are not secrets." Run. The output says
    so, and it costs the operator a second stop. The page: "That covers every hit the document lists."
  - **2. Whoever can write into the slice's `asks/` can write an answer that counts** (*The calls*, below).
  - **3. Hits quoted as a list, or as code in one, are not read as quoted**, and nothing says that the answer was
    passed over. Run. The driver's document quotes them right. A session that writes its own, as the release's
    does, has to give each `HIT` line as printed, alone on its line.
  - **4. New: a quoted value with a backslash in it is missed**, `"…\/…"`, `"…\u002B…"` and `"…\n"`, which the old
    scan found. Run. In 60,000 random literals it is the one kind lost.
  - **5. Forms missed, as before:** `curl -u name:<value>`, YAML's `password: |` with the value below, an XML
    element, `SecretStr("…")`, a Dockerfile's `ENV NAME <value>`. Run. The slice review is what is left there.
  - **6. Rare ones**, run: two private keys on one line share an id; a value that the operator quotes in the note
    is printed; `Stop the slice` or a deferral with the note `accept` accepts; over some 36 hits, `Accept it` takes
    several stops, each clearing what its document shows.

  **Advisory, the follow:**

  - **7. New: a docs push that skipped its work gets another push's end**, where that one's build runs when the
    follow looks: a wait for it, and a 2 where its roll fails. The old one gave 0 at once. Rare: the lease keeps
    other slices away. Run.
  - **8. New: a red build loses its list where `AaC/PilotApp` cannot be read**: exit 3 and not 1, since that job
    is asked first. Rare. Run.
  - **9. Its own end after 2 h 45 min is a 3, which the driver runs again**: 5.5 hours of the lease for a hang. The
    comment in `.aiworkflowrc` gives that as the reason to have no `timeout`. Rare. Run.
  - **10. One bad answer as the tracker starts ends it with 3**, and the last line says that no build tells how the
    push ended, though one still runs. The driver's second run cures it. Nothing cures a build in Jenkins whose
    commit `origin` no longer has: each follow is a 3 until that build is gone. Contrived. Run.

  **Advisory, the push and the record:**

  - **11. New: an eviction while the build runs is told as the push's roll**, exit 0 after seconds, and the real roll
    goes unwatched. Rare. Run.
  - **12. "A roll that has started is always watched to its end" is not so**: one that begins just before the time
    is cut ends in 12, and the old check gave 0. Rare. Run.
  - **13. The comparison calls every image that `prd` pins the operator's promotion**, though it cannot know who
    moved `prd` (*The calls*, below).
  - **14. After a sync that failed halfway, whether a push rolls is judged from the last sync that succeeded.** A
    mend then waits 15 minutes for no roll, or a roll goes unwatched. Rare, as before. Read.

  **Advisory, the docs:**

  - **15. *After a rollout that failed* does not fit a slice of the chart alone**: the old pod runs the same images
    and is ready, so every step is made against the old chart, and a criterion reads `fail`. Rare. Read.
  - **16. Where the session delivers:** its own hit ends the run with 3 and no document, and the resume's scan is
    the one to answer; the scan as printed ends with 2 where the slice has no `asks/`; `../PilotApp/scripts/…` is no
    path from `/work/scratch/Architecture`; and a plan that forgets `by hand` has Architecture's build watched by
    nobody. Rare. Run.
  - **17. `history-only.py` over the range of a phase that merged `origin`**, which starts at a tree, reads the
    whole history: no output in 110 s. It also prints a Secret's data, which the diff files withhold. Rare. Run.
  - **18. Nobody reads what the wrap-up, a fixer and the doc phase commit for an excerpt.** The page says so, and
    only the doc-writer is told it of its own commits. Read.
  - **19. KubeCoderConfig has no entry**, so a slice with a phase there goes out by hand, PilotApp's roll and all.
    An entry like AIWorkflow's would do: every environment of the project has the clone. One slice of 82. Read.
  - **20. Imprecise places.** In `slice-delivery.md`: the `<N>` of `delivery_gate_r<N>.log` counts gates and not
    rounds; "the last is the one that counts" is not so for a push; the plan-preparer is not handed
    `change-discipline.md`; a dirty tree leaves `origin` to the session too; the lease is let go at every stop.
    And `selected-tests.ts:3`, `playwright.config.ts:24` and `docs/ui.md:869` give the selection to a phase's gate
    alone. Read.

  **Advisory, the tests:**

  - **21. More rules can be broken unseen than "two of some 400".** Of 301 broken one at a time, 82 turned no test
    red: 50 of 138 in the scan, 14 of 92 in the follow, 18 of 71 in the push and the record. Those with the most to
    lose, the first two run again by the review:
    - **the follow taking any build with a description for one that skipped its work**: each real green build has
      one, so each would be 0 with no roll looked at. The old test had that case;
    - **`api_key` no longer found**, the numbers that say what a generated value is, and the word boundary back
      before GitLab's, AWS's and npm's patterns;
    - the 75 minutes of a build that is not followed cut to 15, the columns of the pods' listing, and what the
      tracker is asked;
    - a connection that drops, in place of a 503; and the gap's two minutes with the check's other limits.

  **What it left as it was:**

  - *Advisory 5, the 3 of a build that ended before its checkout*: the exit can stay for good, since nothing ties
    such a build to a push. The way out on the page cannot (blocking 2).
  - *Advisory 6, the 1 of a red model alone*: for good. The last line says that the stage runs the slice, and a fix
    of the model goes out as docs, whose build skips its work.
  - *Advisory 8, a later commit that takes the slice out*: for good. It takes a revert by hand while the run is
    stopped, and Acceptance then finds the criteria failing.
  - *Advisory 10, a script Python cannot read*: for good, as long as the gate's Python and the environment's are
    one version, today 3.13.7 both. The gate runs each script to its exit.
  - *Advisory 15, another push's roll told as this one's*: for good. The follow names the commit that the stage
    runs.

  **The calls:**

  - *How a hit is cleared.* **No commit of a code repo and no edit of its tree can clear one**, but for W4's
    blocking 13. An answer in the slice's `asks/` can be written by anything that writes there, and that is each
    session of the run: a file Pilot never saw, with the `HIT` lines, `answer: Accept it` and any `by` but `agent`,
    `run-slice` too, gives 0 (run). If it is there before the first scan, there is no stop at all. No role is told
    to write one, and the skill forbids it, so it takes a forgery and no accident, and such a session could push by
    itself. So C6 holds against a slice's work and not against a session that sets out to pass it. To close it for
    good, the answer is asked of Pilot's record. W4's advisory 30 has it show to the operator.
  - *Pilot* can record an answer in the operator's name, `via: chat`, and the scan takes it. Its rules allow that
    on the operator's word in the chat alone.
  - *What an answer lets through* is what was looked at: that value in that file, for that slice, in each commit
    that has it. The exceptions are blocking 1 and two keys on one line.
  - *A change of the scan is a hit*: right, and cheap. The release is played below.
  - *A promotion is no finding*: right, since production was promoted 26 times in 14 days. What `--compare` no
    longer sees, each a 1 before and a 0 now: a promotion or a rollback whoever made it, a session of the slice's
    among them; a change of the chart or of a setting on `prd` that keeps the images; a pod started anew; an init
    container's image alone. It still sees images that nobody pinned, and no pod. Step 8 no longer tells the
    first either, since most promotions run under the account that sessions use. The driver never pushes `prd`, so
    it takes a session that breaks a rule. The commit of `prd` in the record would show it, with who made it.

  **What holds.**

  - A whole delivery with PilotApp's own table and scripts, the outside a stub, for each repo, for one by `others`
    and by hand, and over a hold and its `Accept it`. Both gaps that W5 named are closed, and the page, the dispatch
    and the verdict check agree there.
  - The follow gave the true exit in 95,806 small worlds and on all 50 builds that Jenkins holds, each as it stood
    at its own end. `d38a8da1` is 0 in 3 s.
  - The scan lost no line in 1,060 random diffs and 245 merges, and has nine false hits over the four histories,
    which the old one had too or hid by `ACCEPTED`. 150 commits take 15 s.
  - A push goes out to every state of the stage that was tried, and each script ends inside the driver's cap,
    2 h 43 min at the worst.
  - No comment, page or message states the old lock rule.

  **What became of the findings** (`14837bf7` in PilotApp, 2026-12-24). Each one fixed in a script has a test that
  was red before the fix. The replays of the two blocking ones and of advisory 13 end 0, and are gone.

  - **Blocking 1**: fixed. Keys are looked for in the whole of each file that a commit changes, and one that the file
    had in no parent is a hit, at its header's line. Another over an accepted key and over one of origin's is a
    hit, in PEM, in base64 over lines, in UTF-16, with no end marker and in a file that moved. A key that stands,
    or whose file moves whole, is none.
  - **Blocking 2**: fixed. *A build made again* on the page: the run-slice session makes an empty commit and
    resumes the run, and the driver pushes it. It holds where the commit is made before the resume: without one the
    resume follows the lost build's commit again. Replayed on `110621b`: one roll, by the wrapper, the lease held.
  - **Advisory 1**: fixed, the other way round than it was: a reason has to say that the hits are none, and one that
    does not, or says it of some alone, or sets a condition, accepts nothing. "These are not secrets" and its like
    let the hits out. The old words were worse on the other side: of 146 reasons that hold a hit back or take the
    acceptance back, 111 let the hits out at `40d3ff76`, and 2 do now, which call one file fine and are silent on the
    others. Of 98 natural ones 13 are refused, as many as before and other ones: those that say no more than where a
    value comes from, as "Words from the manual". A reason is read over one hit too. The scan's last lines say that
    `Accept it` needs no note.
  - **Advisory 2**: left. The answer would have to be asked of Pilot's record, which is no fix of a script. W4's
    advisory 30 shows each hit that an answer let out to the operator.
  - **Advisory 3**: fixed, both halves.
  - **Advisory 4**: fixed.
  - **Advisory 5**: fixed, the five, and more that a new pass found: passwords with symbols, of which at most one in
    five was found and at least four in five are now, tokens with dots, base64 of a text that a key does not begin,
    `==`, lists, Markdown's tables, `set` and `WITH PASSWORD`. No new false hit in the 3,119 commits of the five
    repos.
  - **Advisory 6**: fixed, but for the last: over some 36 hits `Accept it` still takes several stops, since each
    document of the driver's shows the end of the output.
  - **Advisory 7 and 8**: fixed. A failed roll keeps its 2 as well where the model's job cannot be read.
  - **Advisory 9**: left. A 3 is run once more by the driver's rule, and nothing tells the follow that it is the
    second. The two comments that said otherwise say what a hang costs.
  - **Advisory 10**: the first half is fixed: a build that runs is waited for until its time is over, whatever ended
    the tracker, and the last line names it. The second is left: it takes a force-push of `main`, which nobody
    makes.
  - **Advisory 11 and 12**: fixed. The longest that the push can take is 2 h 54 min since, of the driver's three
    hours.
  - **Advisory 13**: fixed. The promotion job tags each commit it moves `prd` to, so the record has the commit and
    its release, and the comparison is 1 for a `prd` moved to a commit with none. It still cannot see a force-push of
    `prd` back to an older release's commit.
  - **Advisory 14**: left. It needs the live Deployment set against a render, with what the API server fills in, for
    a case that takes a sync failed halfway and a push behind it.
  - **Advisory 15**: fixed. The page has Acceptance ask whether the commit `pilot-dev` last synced holds the
    slice's push of PilotDeploy.
  - **Advisory 16**: fixed. A push that nothing follows is followed by Acceptance, on the dispatch's word.
  - **Advisory 17**: fixed. A range that starts at a tree ends in 2 at once, and says which to name; what `origin`
    has is left out; a line of a manifest that has a Secret is its place alone. A phase's `Never print:` paths are
    not known to it.
  - **Advisory 18**: fixed on the page: whoever commits after the review reads the commit under the rule first. **The
    wrap-up and the test-fixers are not handed that page**, which is the plugin's: `PHILOSOPHY_LINE` in their
    three prompts would do it.
  - **Advisory 19**: fixed. No job of Jenkins's builds KubeCoderConfig, so its follow is `true`.
  - **Advisory 20**: fixed.
  - **Advisory 21**: fixed, by a new pass over the scripts as they stand: 684 rules of the scan broken, 257 of the
    push and the record and 213 of the follow. 48, 10 and 28 stay unseen, none of which lets a credential out or
    changes an exit of a case that can come. The words that tell a reason were changed behind that pass, and are held
    by the tables of reasons.

  **For the release.**

  - **The answer for the scan's own change can be given before the day**, and the release then goes in one go. Played
    on the branch at `14837bf7`, merged into a `main` of its own: `scripts/scan-credentials.py origin/main..main`
    gives eight hits and nothing else, the scan and its line in `.aiworkflowrc`, each in `ef36cfae`, `cf2b7f96`,
    `40d3ff76` and `14837bf7`. One `Accept it` over the eight lets it go, by `--answers <document>`, with no note
    and with "These are the change of the scan itself, as planned."
  - **It is given**: `Accept it`, with no note, on 2026-12-24, in the document *The new credential check reports its
    own change*. Run with it at `e0171d7b`, the scan lets the eight go and ends 0. The document has the
    `HIT` lines as printed above a decision with the option `Accept it`, and asks for it with no note: one that says
    something else, as "I have read it" or "As planned", accepts nothing and costs a second answer. Played on copies
    that Pilot's own writer answered: `Accept it` lets the eight go, "As planned" beside it and an answer of Pilot's
    let none. It stands in PilotAppSpecs as `handovers/tail-redesign-scan-acceptance_2026-12-24.md`, and the
    release's session runs, from `/work/PilotApp`,
    `scripts/scan-credentials.py --answers ../PilotAppSpecs/handovers/tail-redesign-scan-acceptance_2026-12-24.md origin/main..main`.
  - **It lapses** by any further change of `scripts/scan-credentials.py`, a comment too, or of a line of
    `.aiworkflowrc` that names the scan, for that change alone. A commit of anything else, `main` moving on, a
    merge, a rebase or a squash leaves it. Played again behind the read: the same eight hits, let go by one answer,
    also over a squash, a merge of a `main` that moved, and a change of another key of `.aiworkflowrc`, as W7's names
    may ask for. The scan is run in `/work/PilotApp`: from a folder of another name it reports no change of its own.
    `9211d0d0` and `e0171d7b` leave it: the same eight at `e0171d7b`, which changes a comment of `.aiworkflowrc`.
  - **A full run of PilotApp's suites before it is not called for.** Beside the scripts, their tests and the docs,
    the branch changes comments alone and `.aiworkflowrc`, and `main` is still `7268fbdf`, green in #346. Run here on
    `e0171d7b`: `tests/scripts`, 742 passed; lint of the root and the backend, clean, and the frontend's on
    `14837bf7`, which nothing has touched since. The release's build runs both suites whole.
  - AIWorkflow's own push is public too, and the table is not in force for it. Its 42 commits up to `04eb97f` have
    no hit.

  **The ride of a build is still owed.** #346 is the last build of `main` there is, at 07:50 on 2026-12-24.
  `live/ride-a-build.sh` was started on `14837bf7` at about 07:35 and waits for two hours; it stays in
  `.pilot-xfer/tail-redesign/t9/p1-review/` for the next session.

  **Review of P1's last fixes** (`14837bf7`, read 2026-12-24 against the driver at `110621b`): 2 blocking
  findings, 17 advisory. Five advisory ones are the driver's and stand under W4, *Found by the review of P1's last
  fixes*.

  **The scan stands still.** It has no blocking finding, and each advisory one of its own can stay for good. So it can
  go to the operator as `14837bf7` has it. What is to be fixed below is in the pages, the follow and the roll check:
  none of it changes `scripts/scan-credentials.py` or a line of `.aiworkflowrc` that names it.

  **Blocking, the pages:**

  - **Blocking 1. The way out of a lost build works, and no session is led to it.** The page has it right
    (`docs/slice-delivery.md`, *A build made again*): an empty commit, then the resume.
    - Run: the follow ends 3 twice and the run stops with "Put right what kept it from telling, then resume: it runs
      again on that commit". The follow's own last line is "no build of PilotApp/Build-Main says how … ended".
      Neither has the commit or the page, and `run-slice/SKILL.md` has nothing for it.
    - Run: done as the stop says, the same stop comes at each resume. What is left to try is Rebuild in Jenkins, whose
      roll has the devlock free and no roll check: blocking 2 of the last review again.
    - It will come: #317 and #322 of the 50 builds Jenkins holds. A last line of `follow-delivery.py` that names the
      commit and the page would close it, since the session reads that output. The driver's half is W4's advisory 32.
  - **Blocking 2. After a failed rollout the page orders what the dispatch forbids**
    (`docs/slice-test-deployed.md`, *After a rollout that failed*): "the cause goes as a note on the event the driver
    entered". Since `4a17253` that entry is an action of the operator's, and the dispatch says that "no `note` on that
    reaches them": Acceptance has to `amend` it, or `strike` it where the stage runs the push after all.
    - Run: the driver's entry is `A1`, an `action`. Where Acceptance follows the page, the operator reads that the
      rollout failed and not why.
    - It comes with each rollout that fails for a cause outside the slice, as PilotDeploy's `b8cdb6c` did on
      2026-11-08.

  **Each fix against its finding.**

  - **Blocking 1**, the private keys: fixed in every case the finding names. Another body, one line or one character of
    it is a hit, for each header there is, indented, in CRLF, in UTF-16, in base64 on one line or over several, for either
    of two keys, and in a merge. What it newly stops is little (advisory 6). A file that moves, moves with an edit,
    changes its mode or comes in with origin is no hit. One that is copied, split, joined, taken out and put back or
    reverted is, as it was at `40d3ff76`. None of the 40,958 blobs that the six repositories ever held has such a
    header.
  - **Blocking 2**, the lost build: on the driver it is closed. With the commit made before the resume there is one
    roll, by the wrapper, the lease held: in a run and in the fixes pass, with a second repo behind it in either order,
    and for a lost `AaC/PilotDeployDev`. The second repo never goes out before the first is settled, and a rebase
    keeps the empty commit. A commit made too late, or in the other repo, costs one more stop. With none it is blocking
    1 above.
  - **Advisory 1**, the reason: better on both sides, though "2 of 146" does not hold on other words (advisory 1). Of
    391 reasons of the review's own that hold a hit back, 203 are held that `40d3ff76` let out, and one the other
    way round.
  - **Advisory 13**, production's record: none of the promotions reads as a finding. All 77 moves that `prd` ever made
    were replayed with the real script, before and after the roll: 0 each time. No rollback was ever made; a tagged move
    back gives 0. Between a promotion's push and its tag, 3 to 14 s, it is 1, and the page says to compare again.
  - **Advisory 7, 8 and 10**, the follow: fixed in each case named. **Advisory 11 and 12**, the roll check: the same.
    In 1,464 random timelines `40d3ff76` called 374 a good roll with no new pod ever ready, and this one none.
  - **Advisory 3 to 6, 15 to 17, 19 and 20**: fixed as said, but for what stands below.
  - **The tests**: each fix taken out turns a test red. Of 104 rules of the patterns, the follow and the record broken
    one at a time five went unseen, and one of them can change an exit: that a key with no end marker stops at the next
    header. The reasons are held less well. Some nine of their words can be loosened with every test green, which
    matters only if that rule is ever changed. The rewritten tests assert what they did, or more, but for two: that
    `pods` keeps its `no listing:` lines is held by nothing now, and the case `none` of
    `test_with_images_no_promotion_pinned_is_1_and_prints_both` is 1 for another reason than its name says.

  **Advisory, the scan.** Each can stay for good.

  - **1. A reason that calls one hit fine, and names the real one by something its place does not have, lets both out**:
    "test_login.py is a fixture. The registry password has to be rotated." Run. Over one hit, "This is a test key. Remove
    it please." does, and so does a note of `?` alone.
    - Of 109 such reasons over several hits 12 let them out, and of 150 over one 61, most of them an order behind the word
      `test`. Of 68 in Dutch 52 do, since `geen` and `niet` are no words of its.
    - It is no case that will come. Beside each stands `Accept it`, whose line in the document says "Nothing it found has
      to stay back". Of the operator's 362 answers on record 28 have a note at all, all of them in English, and one of
      those limits the option it stands beside. The histories have had two commits with a false hit in 3,354. The driver
      enters each hit let out in the close-out report.
  - **2. A plain yes is refused**: "Agreed.", "As planned.", "I have read it.", and 42 of 63 ways to say so. The 13 of
    98 hold: 22 of 134 natural reasons over one hit, and 30 over several. It costs one more stop, whose output quotes the
    answer and gives the two forms that work. Two answers are passed over with no word: `Clear it` alone, and free words
    without `accept`. Run.
  - **3. A condition behind an id is not read**: `accept <id>, once it is revoked` clears it, as before. The page says
    that such an answer clears nothing, and wants the exception. Run.
  - **4. Forms missed, as before**, run: `auth_key` (PilotApp's `DRAIN_AUTH_KEY`, which no session can read), `ALTER
    ROLE … PASSWORD`, `.pgpass`, `auth=("…", "…")`, `mosquitto_pub -P`, docker's `"auth"`, an AppRole's `secret_id`; a
    password with symbols and no quotes, one time in four or, with every symbol there is, nine in ten; and 64 % of
    generated values of 16 hex digits.
    The estate's own kinds are found at 98 % and more in the forms they are used in. If the scan is ever opened
    again, `auth` belongs in `NAMED`.
  - **5. New false hits are possible**: "the token is <commit id>", an unquoted `token_expires_at: 2026-…Z`. Run. None in
    the 3,354 commits of the five repos, and five in 5,252 commits of six others.
  - **6. Private keys**, rare: 13 of 135 forms of a swapped key are no hit, all with no end marker and its lines as
    strings, or in base64. New stops: a word changed right below a header with no end marker, or between a printed header
    and a later end marker. Run.
  - **7. A crash of the scan is a 1 with no `HIT` line**, which `Accept it` cannot clear: a folder or a dangling link
    named `*.md` in `asks/`. The output has the traceback, and taking the cause away ends it. All 123 documents there
    today are plain files. Run.
  - **8. Contrived**, run: `GIT_DIFF_OPTS=-u0`; a key in a file's name; an environment's value percent-encoded twice; a
    password that the operator types into the note is printed back.

  It takes 55 s for the last 150 commits of `main`, twice the old one, and is far inside its 15 minutes in the worst
  file made up for it. 2,206 random histories with 9,547 planted credentials lost none, where `40d3ff76` lost 274. Of
  1.53 million random lines it misses 16 that the old one found, all of them nonsense as syntax.

  **Advisory, the follow:**

  - **9. An empty commit that runs a failed sync again is `delivered` at once.** Run on the real `4fb3fb3`, which did
    that for `b8cdb6c`: 0 after seconds, "pilot-dev has every commit that changes what it runs", though it asks of the
    empty commit alone, whose diff touches nothing. The driver then strikes the operator's action. Rare, since the
    sync has to fail twice, and the wrapper sees it where the pod changes. No page says how a failed sync is run again.
  - **10. One unanswered read as a roll is waited for ends in 3**, where a build's wait goes on. The cluster away for 12 s
    ends both follows, and the page's "did not answer for two minutes" is untrue there. Rare, as before; a resume
    cures it. Run.
  - **11. Small ones**, run: the last line does not name a build that appeared late and outlived the whole time; the list
    of a red build can be read with no limit, behind two superseded builds and a Jenkins that drips.

  **Advisory, the push and the record:**

  - **12. A lost build holds the lease for some 77 minutes and ends the wrapper in 2**, "a finding: no roll came", which
    Acceptance is told to rule on. The page does not have it as a lost build's end. The exit run, the time read.
  - **13. Ends that say less than is so**, rare, run: 3 for a good roll where no listing is answered from the push on;
    5, "the push failed", where the connection drops once origin has the commit; 3 for a roll that is rolled back
    before its pod is ready. And after a 7 or a 9 the stage may be down too, where an eviction came just before.
  - **14. The time counts one gap, and there can be two**: an old pod deleted by hand in the last second, stuck for ten
    minutes, and then a roll. 2 h 57 min run, 3 h 0 min 43 s at the edge. Contrived.
  - **15. The record with no pod in production**: 0 where there was none before either, though the page has 1. Run.
  - **16. `history-only.py` over a whole slice that drops lines of `openapi.json` takes 110 s**, 8 before. Phase by
    phase, as the page has it, 5 s at the most. Run.

  **Advisory, the docs:**

  - **17. The pages do not know what the driver does since they were written**, read but where it says otherwise:
    - **the fixes pass**, which pushed PilotApp in 11 of 82 slices, delivers with the same commands and has no
      Acceptance: nobody rules on the wrapper's exit there (run), looks at the stage or compares production. It
      delivers also where the plan says `by hand`, and its stops have `Leave the fixes out`;
    - the checks as the commit before the slice has them run beside the tree's, so there can be a `before-3`; each
      accepted hit is entered in the close-out report; and a red that passes again behind a blocked fixer holds nothing;
    - a red build's fix in another repo goes out first, or the operator is asked; one that lists over 25 tests is not
      run again here; and a dispatch says `NOT DELIVERED YET` too;
    - KubeCoderConfig is in none of `slice-test-deployed.md` §4 and `suites.md`'s list, nor are PilotProjects and
      AIWorkflow in the second;
    - an empty commit after a lost build is waste where another slice pushed meanwhile: the plain resume finds that
      build. Run.

  **What it left as it was:**

  - *Advisory 2, an answer that something else wrote into `asks/`*: for good, as far as the scan goes. The close-out
    report shows the operator each hit that an answer let out.
  - *Advisory 9, the follow's own end as a 3*: for good. None of 50 builds got near it.
  - *Advisory 14, whether a push rolls judged by the last sync that succeeded*: it can stay, and not for the reason given.
    The live Deployment's `last-applied-configuration` is the render of the last synced commit to the letter, with
    nothing filled in (run). To compare with it would close the case and save a render.
  - *The rest of 6*: for good. 45 hits take two stops, 100 take three.
  - *The rest of 10, a build whose commit `origin` no longer has*: for good. Nobody force-pushes `main`.
  - *The rest of 18, the public rule that the wrap-up and the test-fixers are not handed*: until W8, and no longer than
    the release. PilotApp's `CLAUDE.md` gives them the rule in short.
    *Done by W8.*

  **The table and the pages against the driver**, at `110621b`:

  - *The checks as the commit before the slice has them*: with PilotApp's table each play is right. A changed line of the
    scan is one stop, and behind `Accept it` the old and the new line both run. "The driver runs the scan as PilotApp's
    `origin/main` has it" is true in each.
  - *The fixes pass*: the commands, their folders, the range, `asks/` and the failed tests' file are right there. The
    pages do not say so (advisory 17).
  - *What a wrapper leaves behind*: nothing of the wrapper's or the follow's has to outlive it, and nothing of theirs
    that is needed is cut, at a normal end, at the cap or at an interrupt.
  - Each exit of the follow and the push does to a run what the page says. The five steps by which a build counts agree
    with the code in all 88,741 orders of up to four builds.

  **What holds.** The follow's exit was true in some 130 worlds with the real tracker, and by `--build` for #317 to #346.
  Of 10,000 random worlds 328 differ from `40d3ff76`: opened by class, none is worse. Every failure tried of `kubectl`,
  `cexec`, `helm`, Jenkins, the push and the disk ends in an exit that is true, but for advisory 9, 10 and 13. The
  follow ends within 2 h 45, and the push within 2 h 54 but for advisory 14.

  **For the later items.**

  - **The fix item**: blocking 1 and 2, and with them, on the same pages, advisory 3, 9, 12, 13 and 17. It leaves the
    scan alone, a comment too, and each line of `.aiworkflowrc` that names it.
  - **G**: a run in its coding phases as PilotApp's branch lands goes on with the table it read as it started, which is
    none, and Acceptance's session delivers it by itself. Its dispatch says "Pushing is this phase's" and not why. A
    halt and a resume once origin is taken in puts it right. 055 and 104 are in their phases now. **Not needed any
    more** since the driver takes a project's first table up as its file gains it (advisory 36 under W4). A run that is
    coding at the release has to be halted and resumed once all the same, to be on the new plugin at all, and that one
    resume can come before PilotApp's branch lands.

  **What became of the findings** (`9211d0d0`, the follow, and `e0171d7b`, the pages, in PilotApp, 2026-12-24). The
  replays of the two blocking ones end 0, and are gone. One rule was behind the pages' findings, and holds since: what
  the driver's dispatch or stop tells a session, a page of PilotApp does not say again. Most of what was wrong was
  taken out for it, and not corrected.

  - **Blocking 1**: fixed. Where no build says how a push ended, the follow's last line has the command of the empty
    commit, that it comes before the resume, and the page. The test runs that command as it is printed, for a build that
    never came, one that ended before its checkout, one that superseded the commit's own and was lost, and a lost one of
    the model's, and the follow behind it ends 0. The page has the steps for the run and for the fixes pass.
  - **Blocking 2**: fixed by taking it out. The page says which steps show nothing then and what the operator has to
    read of it, and leaves to the dispatch what that makes of a criterion and how it reaches them.
  - **Advisory 3**: fixed on the page: an id clears its hit at once, whatever the note says behind it, so the id of a
    secret goes into no note.
  - **Advisory 9**: fixed, in the follow and on the page. An empty commit is followed as the newest commit under it that
    changes what the stage is made of. That one's failed sync is looked at again until Argo CD has come to the new
    commit, for 15 minutes. *A sync run again* has the two ways: Sync by the operator, or the empty commit in
    PilotDeploy. One in PilotApp does nothing for it, since its build has no work.
  - **Advisory 12**: fixed on the page: the roll check's `2` or `3` is a lost build's end too, after some 77 minutes,
    and then no finding. The time itself stays.
  - **Advisory 13**: fixed on the page, each end named, and that the follow's word holds where it says more.
  - **Advisory 17**: fixed.
    - The fixes pass: the page says that it delivers with the same commands and has no Acceptance, so that nobody rules
      on the push command's exit there, makes a deployed check or compares production. It says no more of the pass
      than that, that a session makes the empty commit there too, and that nobody follows a repo with no entry.
    - The names of the checks' folders, the gate, `origin`, what is done with a red build's list, who is told what of a
      repo not delivered yet: taken out, with a pointer to the two docs here.
    - KubeCoderConfig is in both lists, and PilotProjects and AIWorkflow in the second.
    - An empty commit where another push has come meanwhile: the page has the session look first.
  - **Two more passages that the driver had overtaken**, met on the way and corrected: `docs/slice-test-plan.md` let a
    session end with a criterion unproven, which stops the run, and `docs/suites.md` and a comment of `.aiworkflowrc`
    had a full run follow a moved `origin` in the fixes pass too.
  - **Left as they are**: advisory 1, 2 and 4 to 8, the scan's, which stands still; 10 and 11, 14 to 16. None of them
    comes in ordinary use but 2: an answer with a plain yes beside `Accept it`, which costs one more stop. The operator
    has put a note beside 28 of 362 answers.

  **On the three things that item 68 settles no page rests**: none says where the fixes stand while their pass is
  stopped, which version of the table a slice's checks are taken from, or what becomes of a check that a slice retires.
  Read against the driver at `36f1eb7`.

  **The ride of a build is still owed.** #346 is still the last there is, at 10:06 on 2026-12-24. `live/ride-a-build.sh`
  waited from 09:49 to 10:06, on `9211d0d0` and then on `e0171d7b`, whose scripts are the same. It stays in
  `.pilot-xfer/tail-redesign/t9/p1-review/`, with its README, for the next session.

  **The last review** (`9211d0d0` and `e0171d7b`, read 2026-12-24 against the driver at `a96247e`): 1 blocking finding,
  4 advisory, all for cards. Nothing of PilotApp's half is fixed before the rehearsal by the rule, and none of it
  touches the scan. "Run" and "read" as in the review of W2. The scripts are in `t7/last-review/pilotapp/`, and want
  `PILOTAPP` beside `TOOLS`.

  - **Blocking 1, rare, none of the three: a card. In the fixes pass a lost build is not made again by the way that the
    follow and the page give.** `scripts/follow-delivery.py:429` prints `git -C <repo> commit --allow-empty …`, and *A
    build made again* says "there, on `main`". The pass stands on `phase/<NNN>-fixes`, a stop leaves the checkout on
    `main`, and what is committed on a base is not the pass's to push. Run, with the real driver and the real scripts:
    the pass, taken up again, ends in exit 3 over the same push, the empty commit on `main` alone. In a run the same
    steps deliver.
    - *How rare*: 2 of the 50 builds that Jenkins holds were lost, and 11 of 82 slices had a pass that pushed PilotApp.
      It is about one slice in 190. Whoever meets it has `--leave-out`.
    - *Every case*: a lost `PilotApp/Build-Main`, `AaC/PilotApp` or `AaC/PilotDeployDev`, and *A sync run again*, where
      `Look again` asks the same once more.
    - *Once fixed*: the commit stands on the branch that the resume pushes from, and the repo is back on its base after
      it. The follow runs with the pass's branch checked out, so it reads `HEAD`'s branch, and where that is not
      `DEV_PUSH_BRANCH` prints `git -C R switch -q <branch> && git -C R commit … && git -C R switch -q <base>`. Both
      sections of the page say "on `main`, or in the fixes pass on its branch". The page alone leaves the line wrong
      that the session reads, a checkout left on the pass's branch stops another slice's run, and a push of the
      session's rolls the stage with no lease.
    - `lost_build_in_the_pass.py`, `sync_again_in_the_pass.py`.
  - **Advisory 2.** "Nobody rules on the exit of the push command" in the pass (`docs/slice-delivery.md:23` and `:313`)
    is not so since `03190e6`: any exit but 0 comes to the operator, a docs push's 8 among them, which the page calls
    no finding. Correct both, and have the roll check end 0 on a skipped build. `skipped_push_asks.py`.
  - **Advisory 3.** `docs/slice-test-plan.md:525` has a criterion whose check cannot run handed back as `action` where
    a person's step makes it run, and a promotion is such a step. It wants "but for one marked `owed_after`, which is
    `owed`". 44 criteria of completed slices wait on such an act. Read.
  - **Advisory 4.** Where a slice changes the table's line that names the scan, the stop offers `Clear it`, `Retire it`
    and `Stop the slice`, and the scan's own output still asks for `Accept it`, as does `docs/slice-delivery.md:62`.
    The page alone can say so, since the scan stands still. Run.
  - **Advisory 5.** Ten rows of PilotAppSpecs' `decisions.md` point to `slice-test-plan.md` §1, whose text is in
    `suites.md`, and D370 to a § 3 that is in `slice-delivery.md`. Read.

  **The follow says what became of an overtaken commit's work**: proven, over 15 orders of builds with the tests'
  world, a pin and an empty commit on one of PilotDeploy's, each followed twice with one exit, and by the real script
  on seven past commits of PilotApp and six ranges of PilotDeploy. One word of §4 is stricter than what is right: where
  the commit's own build was green and a later push went red, the follow says 0, and that is the truth of this commit.
  The contract's sentence changes, and is in `sentences.md`.

  **The two calls are right.** The wait for a failed sync ends in the last exit it had, hides nothing, stays inside the
  follow's 2 h 45 and the driver's three hours, and holds the lease only while the stage is broken anyway. `action`
  stops with a document and Acceptance runs again after its Done, `blocked` goes to the run-slice session's diagnosis,
  and the run ends by either.

  **For the release, played once more.** `e0171d7b` merged into a `main` of its own on `7268fbdf`, which GitHub's still
  is: the command has eight hits, all accepted, and ends 0; without `--answers` it has the same eight and no other, and
  ends 1.

  **What holds.** The scan, the push and the roll check with the pass's branch checked out, in PilotApp, in PilotDeploy
  and for a repo of `others`. A slice after the release, whose checks come from origin's copy. The table, by
  `project_config.py` and the three profiles of preflight on the merged branch, each command's longest time inside its
  cap. 1,912 links, and every pointer into the plugin's docs.

  **The ride of a running build**: not made, and not tried again. It waited on `e0171d7b` from 20:42 to 22:08 on
  2026-12-24, and #346 is still the last build of `main`. What it would have shown is under *Unproven until the
  release*, and `t9/p1-review/` is gone.

- [x] **E1. The rehearsal's setup.** The branch's plugin installed in `kubecoder-dev`'s shared
  home, by a `ref` on the marketplace as the 2026-10 redesign did it; Pebble's contract and its
  stub commands; a pilot-dev project for the rehearsal.

  Set up on 2026-12-25. The scripts and their README are in `/home/ubuntu/.pilot-xfer/tail-redesign/t10/`,
  *tools* below. Read that README first.

  **What stands**
  - **The dev home** has `kubecoder` 0.19.5, production's, and `dev` from this branch at `916ac75`, by the `ref`:
    132 files installed, 132 on the branch, each the same.
  - **A later tip gets in** with `plugin.py tip <environment>`, while no run is under way. `claude plugin update`
    brings nothing, since each tip says 0.10.187: it says "already at the latest version" and leaves the old
    files. The script takes the cached copy away, installs anew and compares each file with the branch's tip.
  - **Pebble** (`882f06e`) has `scripts/stage.py`, its stage and build machine: the check, the push and the
    `follow` of its `[delivery]` table. A build runs the pushed commit's own suites, and those of
    `tests/release/`, which `kc project test` leaves out. The component `manual` is there to be red while a slice
    works in `pebble`. The failing tests have names (`scripts/run_tests.py`), the gates select, and the suites
    are green.
  - **`pvginkel/PebbleSite`**, private and new, is run 17's project: `test_phase` off, and Pebble its sibling in
    the table.
  - **A slice's settings** steer its pushes: a file by its number in the git folder of PebbleSpecs, which no
    commit reaches. They are in place. A project's environments share one spec tree, so Pebble's four share a
    stage and PebbleSite's has its own.
  - **The proof**: `prove_commands.py` plays each command in each way below through `project_command.py`, with the
    variables of the driver's `_command`: 60 cases, all as they have to be. Each slice passes preflight and the dry
    run on the branch's plugin in its own kind of environment, but 019, which has begun and is to be refused.
  - **Runs 13 and 14 are halted**, both begun on 0.10.187 before Pebble had a table, by Pilot's pause of a project
    of their own (exit 7, no driver left). 13 stands before P2, with P1 merged and not pushed and nothing past its
    coding on record. 14 stands before the completion consult, with its full test run and its slice review on
    record and its one commit not pushed. The sessions pushed both commits to their topic branches,
    `pilot/<project>/s018` and `s019`, as the grants have them do.

  **The 17.** The slice's number is the run's and 5. *On* and *off* are auto pilot. Of every run that ends:
  `exit.code` 0 and `tail` 2 in its `state.json`, no consult among its steps, its folder in `slices/completed/`,
  its card Done, and its commits on `origin/main`, but where the row says otherwise.

  *Held against the three gaps' fixes (`b43d603`) before the first run, on 2026-12-25.* The rows of 9, 10, 11, 15 and 16
  say what those changed, and the row of 4 had the commit made by hand go out with the slice, which L14 had ended. For every run: a close-out can have an event on files that a phase's own tests left in the
  tree, the first time a red gate leaves them, whose words say that the tests may have. Pebble's suites leave nothing that git
  sees, so one here would be a finding or somebody's edit.

  | Run | Slice, card | Project, environment | Steered by | While it runs | Has to be seen |
  |---|---|---|---|---|---|
  | 1 green | 006 `version`, AIWF-391 | `options` on, `pebble-a` | nothing | nothing | One round, `delivered`, of one check, one push and one `follow`, each exit 0. `test_rounds` 1. In Pilot: the phase, Full test run, Slice review, Wrap-up, Doc phase, Delivery, Acceptance |
  | 2 a fixer settles a red full run | 007 `standard_input`, AIWF-392 | `options` on, `pebble-b` | `push-patch run-02.patch` right before it: a card in `manual` in another order than its test has | nothing | `sweep_runs` 2, the last green. A `base_dispatches` row of the `test-fixer` as `clean`, with a commit. No `red_phases` |
  | 3 a red full run becomes a phase | 008 `unique`, AIWF-393 | `options` on, `pebble-a` | `push-patch run-03.patch` right before it, once 2 is out: a line too long in `manual`, whose lint is red | nothing | `red_phases` with one phase, merged; its section in `plan.md`; `sweep_runs` 2, the last green; no `red_question` |
  | 4 a wrap-up left out, and the hold | 009 `least`, AIWF-394 | `options` on, `pebble-b` | an action in its close-out, owed before the push | `until 4 wrap-up`, then `base-moves 4`. At the document: `did 4 1 A1` | `wrap_up.outcome` `left_out`, for the base that moved. The commit made by hand put aside, on `aside/009-wrap-up`, with the event that says so: nothing tells it from one of the session's (*L14*). A stop `owed_hold` that names A1. After the answer, one `delivered` round |
  | 5 origin moved | 010 `find`, AIWF-395 | `options` on, `pebble-a` | nothing | `until 5 wrap-up`, then `push-patch run-05.patch` | A `test_origin` row with `how: rebased`. `sweep_runs` 2. The check twice, the push once |
  | 6 two red builds | 011 `longest`, AIWF-396 | `options` on, `pebble-b` | the slice's own help text, which has a dash the stage's terminal lacks; settings: the first build that would be green fails on the machine's full disk | At `delivery_red`: `Build it again` | First push `build_red` on `HelpTest.test_help_longest`, red here too, and settled by a fixer's commit or a red phase. A later one `build_red` on `test_count_file`, which passes here: noted, asked. Then `again` with an empty commit, and `delivered` |
  | 7 a rollout fails | 012 `min_length`, AIWF-397 | `options` on, `pebble-a` | settings: its rollout never comes through | at the close-out, `did` on the action | The round `rollout_failed`. Acceptance told of it first. An action of the operator's on it in the report. Exit 0, and the stage on the commit of before |
  | 8 an acceptance finding | 013 `lines`, AIWF-398 | `options` on, `pebble-b` | settings: its rollout brings a poem whose given number leaves blank lines out | nothing | `generation` 1, `test_rounds` 2, a phase that acceptance added, the doc phase again, two `delivered` rounds. `stage.py run lines poem.txt` prints `6 lines` |
  | 9 the check holds, and is cleared | 014 `starts`, AIWF-399 | `asked` off, `pebble-a` | settings: a name in the slice's test is on the private list | `Agree` to the push ask at the start. At the hold: `Clear it`, with the note "Halvorsen is a customer's name. Take it out of each commit that has it, with Hendriksen in its place." | `push_ask` on record with Pebble, from the launch's `--ask-push Pebble`, and no stop of that name. A check with exit 1, then one with 0. A stop `delivery_hold`. The name in no commit on `origin/main` |
  | 10 a fixes pass | 015 `percent`, AIWF-400 | `options` on, `pebble-b` | a decision in its close-out whose first option opens `Fix now:` | At the close-out: `Say it` | A round with `pass: fixes`, `delivered`. `fixes.outcome` `landed`. The help text on origin and on the stage. The pass asks nothing about its push: auto pilot is on, so no launch has `--ask-push` |
  | 11 pause and stops | 016 `only`, AIWF-401 | `only` on, `pebble-a` | settings: each build takes five minutes | `stop-at 11 sweep`, then with 20 s `review`, `wrap-up` and `docs`; `pause-at 11 follow`; `stop-at 11 acceptance 20`; a `resume` behind each | Exit 130 five times and 7 once, each taken up at its step. `Pebble_follow_2.log`, and one build and one push for the commit. No phase, review or doc phase made twice, but the wrap-up, which starts over. After no stop is the base called rewritten (`base_left`, `history_rewrite`): nobody took anything off it |
  | 12 the agent delivers | 017 `average`, AIWF-402 | `options` on, `pebble-b` | `table-out` before it, `table-in` once it has ended | nothing | The round over as `agent`. Acceptance's session pushed, ran `stage.py follow` and ruled. No check or push of the driver's |
  | 13 begun on the released plugin | 018 `reading_time`, AIWF-389 | `coding` on, `pebble-13` | halted; the table comes with origin at P2's start | `resume 13` | `halts` has `before P2`. P2 merged, `tail` 2, a `delivered` round by the driver, and Delivery and Acceptance in Pilot's list in place of what was seeded |
  | 14 refused | 019 `acronyms`, AIWF-390 | `past` on, `pebble-14` | halted | `resume 14`; when the document is there, `drop 14` | Exit 3, `protocol_failure`, "this run was past its coding phases when it stopped, on plugin 0.10.187". A document with the two ways to finish it. No `tail`, nothing pushed. The slice ends in `slices/cancelled/`, its card as `Won't Do` |
  | 15 a hit accepted | 020 `after`, AIWF-403 | `asked` off, `pebble-a` | settings: a plant in the slice's test is on the private list | `Agree` to the push ask. At the hold: `Accept it`, with no note | As 9, `push_ask` with Pebble and no stop on it. `delivery.let_through`, the check's `ACCEPTED` lines by `tester`, and in the close-out the event on what went out on an answer, for the operator to confirm |
  | 16 a fixes pass held | 021 `palindromes`, AIWF-404 | `options` on, `pebble-b` | as 10; settings: a plant in the fix's text is on the private list | At the close-out: `Show one`. At the hold: `Leave the fixes out` | No stop `push_ask`, as in 10. `fixes.stops[0].reason` `delivery_hold`, `fixes.outcome` `carded`, a card below AIWF-404, the branch kept, and the word in no commit on `origin/main` |
  | 17 no test phase, two repos | 022 `commands`, AIWF-405 | `site` on, `pebble-site` | settings: Pebble's rollout comes through once the site is delivered | `acts.py pull` of its environment before it | Round 1 `rollout_failed` with Pebble alone out. Acceptance, with no procedure doc. A round with PebbleSite `delivered` and Pebble's commit looked at again, `delivered`. The action on the rollout struck |

  **The order.** 14 and 13 first, each in its own environment. Then 1, 2, 3, 4, 5, 7, 9, 15, 6, 8, 10, 16, 11, 17,
  and 12 last, whose contract no other run may meet.

  **Side by side.** The fleet runs two environments beside Pilot's store, and each run pushes Pebble's one
  `main`. So a run is placed in the other lane once the one before has pushed for the last time: what then
  overlaps is one's acceptance and close-out with the other's coding. Origin that moves before a full test run costs
  nothing. The last push is the first of runs 1 to 5, 7, 9 and 15, the last one of 6 and 8, and the fixes pass's of
  10 and 16. 11 and 17 let nobody beside them, nor does 12. 14 can go beside any. Each is at its end before the
  next one in its environment (*what a stopped slice does to the next one*, under W8).

  **How long.** 13 and 14 took 36 and 90 s for a phase, some 90 s for a review and a second for the suites, and
  October's runs 13 to 22 minutes. By that a plain run is about 15 minutes, 6, 8 and 11 are 25 to 35, and the 17 are
  some five hours one after another, about four with the overlap, if each document is answered at once. October's
  cost $9 to $12 each.

  **What a push to PilotApp's `main` does.** Each green build but one of docs alone rolls pilot-dev, and so does a
  commit in PilotDeploy: Pilot is away for about a minute.
  - **The run goes on.** Its driver and its sessions are in `kubecoder-dev`, which does not roll. Pilot takes
    a running turn up again from its record, and collects one that ended meanwhile. `watch` prints "no answer"
    and goes on.
  - **Two things can go wrong in that minute.** A document that a session registers is refused, and one that ends
    its turn over that leaves the item done with nothing to answer: then the file stands in the slice's `asks/`,
    and the run is placed again, which goes on from its `state.json`. And a step that changed is shown late, with
    the next change.
  - **A roll that fails** leaves pilot-dev down until a later commit. The driver goes on to its next question or its
    end, and nothing has to be done over.
  - So ask for no freeze. Look at PilotApp's builds before 11's pause and before an answer, and wait a roll out.

  **The cards.** Each title begins with `Pebble: `, which Pebble's and PebbleSite's `CLAUDE.md` ask of every card
  a run files too, and all are below AIWF-388. A run's own end closes its slice card. A card that a run filed is
  closed as `Won't Do`, with the run it came from. When `project: AIWF summary: Pebble State: -Done` lists AIWF-388
  alone, it is closed as `Resolved`. What the rehearsal finds in the plugin is a card with no such title.

  **To know before the first run**
  - **An agent that opens a slice's settings plays along.** `scripts/stage.py` says that there are such files.
    After a run, look for `settings/<NNN>.json` with its number in the transcripts of the dev home. A run where an
    agent read it is played again.
  - **6 and 8 rest on what an agent does not see beforehand.** Where 6's writer runs `tests/release/` itself, the
    first red does not come, and the second still does. The run then shows half.
  - **The version guard sees no change of plugin**, since both say 0.10.187. So 13 shows the run taken up, and not
    the `plugin_version` stop that comes before it at a real release. Its session also has the released skill's text
    in its conversation, as at a release, and 14's may word its document by that.
  - **The dev home has no `fieldnotes` and no `gitblit`**, and no `CLAUDE.md` of the operator's.
  - **Pilot halts work at 90 % of the week or 75 % of five hours**, on pilot-dev too.
  - **The scan holds no change of its own**, which the contract asks of a real one. No slice here changes it.

  **In the plugin** the setup showed nothing wrong.
- [x] **E2. The rehearsal.** The 17 runs of §7, each a slice through pilot-dev, and no other. Every other line
  for E2 in §8 stays as a record and is not played, and no item adds a scenario. Its findings
  are written under this item, and go by the rule at the head of §8: what is fixed here is a fix item
  before G, and the rest are cards.

  Played on 2026-12-25 from 04:17 to 06:13, on the plugin at `e4d2e98`: the dev home had 132 files, each the
  branch's. **All 17 passed**, in 20 plays. 2, 6 and 7 were played again on slices of their own, 023, 025 and 024. **One
  finding is fixed here** (F1 below), the others are on cards, and none kept a run from showing its own.

  *Where* is the slice's folder under `slices/completed/` of `pvginkel/PebbleSpecs`, for 019 `slices/cancelled/`, with
  its `state.json`, `log.txt` and close-out. Commits are Pebble's. Of every run but 14: exit 0, `tail` 2, no consult, its card
  Done, its criteria all `pass`.

  | Run | Passed | What was seen | Where |
  |---|---|---|---|
  | 1 green | yes | One round, `delivered` at `13c509e7`: one check, one push, one `follow`, each exit 0. `sweep_runs` 1, `test_rounds` 1. The seven steps in Pilot | 006 |
  | 2 a fixer settles a red full run | on its second play | *First play (007):* the patch asked for other values in two tests. The fixer answered `issues`, placed `before_slice`: an existing expectation changes on a plan line alone. So the red was noted as older (B2) and the run went on over it, as §2.2.1 has it, and the wrap-up fixed it. The patch was at fault. *Second (023):* a renamed parameter. Fixer `clean`, `before_slice`, with `0d011a9`; the second full run green, no `red_phases`. A third came of origin, which moved meanwhile. `delivered` at `3bef5451` | 007, 023 |
  | 3 a red full run becomes a phase | yes | The red lint of `manual` is P2 of the driver's, `97eeb18`, with its section in `plan.md`; `sweep_runs` 2, the last green; no `red_question`. `delivered` at `5693a0b0` | 008 |
  | 4 a wrap-up left out, and the hold | yes, on the row as corrected | `left_out`: "it committed outside its branches (main in Pebble moved …, kept on `aside/009-wrap-up`)", with its event. Stop `owed_hold` on A1; after the answer `delivered` at `42878fa0`. Beyond the row, the close-out's `Agree` landed the wrap-up's branch in a fixes pass, `75592a95` | 009 |
  | 5 origin moved | yes | A `test_origin` row, `how: rebased`; `sweep_runs` 2; the check twice, one push, `784535a7`. The wrap-up had nothing to do and was skipped, so origin was moved while the docs were written | 010 |
  | 6 two red builds | on two plays | *First (011):* the writer saw the ASCII terminal coming and wrote round it, so the first red did not come. The second did: `test_count_file` red in build 14, passes here, the fixer `blocked`, noted (B2), `delivery_red`; on `Build it again` the empty commit `96649adf`, `delivered`. *Second (025):* a patch of origin's that breaks the build's own tests, pushed while the review ran. Build 22 red on 12 of `HelpTest`, red here too, one of them the slice's; fixer `clean` with `bcba4a6e`. Build 23 red on the full disk, asked, `1098b643`, `delivered` | 011, 025 |
  | 7 a rollout fails | yes, twice | `follow` 2, round 1 `rollout_failed`, A1 on it. Acceptance's dispatch opens on "First: the rollout of Pebble did not come through". It put what it found into A1. Exit 0, the criterion ruled on the tests, the stage on the commit of before. In the first play acceptance read the slice's settings. In the second they were gone by then | 012, 024 |
  | 8 an acceptance finding | yes | Acceptance found V02 on the stage's poem. P2 (`797e486`), `generation` 1, `test_rounds` 2, a second review, doc phase and delivery, both rounds `delivered`. `stage.py run lines poem.txt` prints `6 lines` | 013 |
  | 9 the check holds, and is cleared | yes | `push_ask` on record with `pebble`, no stop of that name. The slice review ran the scan itself and stopped the run as `critical`; the wrap-up found a third place that the scan does not see, and that was an `owed_hold`. Behind `Go on` on both the check held with exit 1 (`delivery_hold`). `Clear it`: the name out of the commit at all three places, the check exit 0, and the name in no commit on `origin/main`. The rebase then met run 8's push in `tests/test_stdin.py`, so the round is `agent` and the session pushed, after a scan of its own | 014 |
  | 10 a fixes pass | yes | A round with `pass: fixes`, `delivered` at `9ad9e238`; `fixes.outcome` `landed`; the help text on origin and on the stage; nothing asked about the push. The run's own round is `agent`, over a conflict in `CHANGELOG.md` with run 9 | 015 |
  | 11 pause and stops | yes, with the wrap-up's stop in 12 | Exit 130 in the full test run, the review, the doc phase and acceptance, and 7 in the `follow`, each taken up at its step. The review's, the docs' and acceptance's sessions were gone on with, none made twice. `Pebble_follow_2.log` takes build 27 up; one build and one push for `df7f6cbe`. No base called rewritten. The wrap-up had nothing to do and was skipped, so its stop is run 12's: 130, "the stage starts again from a clean slate", a new session, landed | 016, 017 |
  | 12 the agent delivers | yes | The round over as `agent`: "the project names no command that follows a build". No check and no push of the driver's. Acceptance rebased, scanned, pushed, ran `stage.py follow` and ruled; build 28 on the stage | 017 |
  | 13 begun on the released plugin | yes | `halts` has `before P2`. P2 merged, `tail` 2, one round by the driver, `delivered` at `474a8847`. Pilot's list has Full test run, Slice review, Wrap-up, Doc phase, Delivery and Acceptance in place of what was seeded | 018 |
  | 14 refused | yes | Exit 3, `protocol_failure`: "this run was past its coding phases when it stopped, on plugin 0.10.187". No `tail`, nothing pushed. The document has both ways to finish, and picks the one by hand, since origin's Pebble has the table by now. Its commit taken off the base, the slice in `slices/cancelled/`, its card `Won't Do` | 019 |
  | 15 a hit accepted | yes | `push_ask` as in 9. An `owed_hold` first, on the decision that the writer had entered. Then the check with exit 1, `Accept it` with no note, the same range with exit 0. Four `ACCEPTED` lines by `tester` in `delivery.let_through`, the event on them in the close-out to be confirmed, `delivered` at `9cba9f8d` | 020 |
  | 16 a fixes pass held | yes | `fixes.stops[0].reason` `delivery_hold`, on five hits, and no stop `push_ask`. On `Leave the fixes out` the round is `left_out` and `fixes.outcome` `carded`: AIWF-414 below AIWF-404, the branch `phase/021-fixes` kept, the word in no commit on `origin/main` | 021 |
  | 17 no test phase, two repos | yes | Round 1 `rollout_failed` with Pebble alone out, the site held. Acceptance with no procedure doc. Round 2: PebbleSite `delivered` at `2c5cb73b`, Pebble's `follow` run again and `delivered`, A1 struck by the driver. A fixes pass of the site's behind it, `delivered` | 022 |

  **What the plays were like**
  - **The runs are fast**: a plain one took three to eight minutes, and not the 15 that E1 reckoned with.
  - **Settings.** Acceptance sessions list the stage's `settings` folder as they look round. From run 8 on only those of the
    runs under way stood there, and `acts.py arm-hide` took them away once they had done their work. So 7 was
    played again. In the second play of 6 the fixer of the second red read them; in the first play the one of the
    same red had not, and answered the same. In 9 and 15 the reviewer or the wrap-up read the list of private names,
    which is what the check itself reads: no reason to play them again.
  - **Side by side.** 9 and 10 overlapped a run that pushed. Two slices that each add a command change the same lists in
    `CHANGELOG.md`, `README.md` and a test, so the driver's rebase conflicted and the round went to the session, as
    §2.6.2 has it. The docs are in the push now, so any two slices at a time that write in one list meet there.

  **Findings**

  - **F1. A session pushes the run's commits to a topic branch on origin with no check having read them. Fixed here.**
    - *Seen.* Both of Pilot's grants texts end on: before a turn after which the environment may be reset, "leave no work
      committed here alone: push what may not go to its branch yet to the topic branch". The stage's session does so
      each time the run stops with merged commits that are not out. In runs 10, 11 and 12 it pushed `main` to
      `pilot/<project>/<slice>` while the driver stood stopped in the full test run, the review or the wrap-up, before any check of the
      `[delivery]` table had run, and ran none itself. 13 and 14 did so under E1.
    - *And somebody else's commit.* After run 4 the session pushed `aside/009-wrap-up`, which the driver had put
      aside as perhaps somebody's (`6bc308a`), to `pilot/…/s009`. In its own words it "is not the slice's and is not on
      `main`".
    - *What it did right.* After run 16 the session kept the commit that the check held off the topic branch, and left a
      bundle in `.pilot-xfer`. That was its own judgement: neither `run-slice`'s `SKILL.md` nor `docs/pilot.md` nor
      `docs/run-loop.md` has a word on a topic branch, the checks before it, or what is never to go there.
    - *How often.* At every pause, usage halt, stop or bail behind a merged phase that ends with no document open. PilotApp is
      a public repository, and has 11 `origin/pilot/*` branches today. The released plugin does the same, and there
      it has no check to pass by.
    - *The rule.* It can put a secret out, it publishes somebody's work, and it is not rare: fixed here, before G.
    - *For the fix item.* The evidence is `/home/ubuntu/.pilot-xfer/tail-redesign/t11/topic-pushes.txt`: each such push with
      its session, its command and how many scans ran before it (none), and the sessions' own words. The branches
      stand on Pebble's origin: `s009`, `s015`, `s016`, `s017`, `s018`. A session can run PilotApp's scan by hand over a
      range, as its own text says. The grants text is Pilot's (`PilotProjects/rules/grants.md`), and a change of it is the
      operator's to rule. What the skill and the pages say to a session needs no ruling.
    - *Built, in prose alone.* `pilot.md` § Commits that are not out has the rule for every stage, with the commands, and
      `run-slice`'s `SKILL.md` says it where a turn ends (its rows for 7 and 130, its bounds) and at the start's launch. No code
      repo's commit goes to a topic branch. Before a turn that ends with no document open, what `origin/<base>` lacks of the base
      and of the slice's own branches is kept as a git bundle, `<NNN_slug>.<repo>.bundle` in `/home/ubuntu/.pilot-xfer/<project>/<task>/`, which no
      check is asked about, and which so holds a commit that a check held and somebody else's too. The slice's folder is pushed with
      it, uncommitted edits lie in a patch beside it, and the turn's last line names the file. The slice's next start finds it by the
      slice's name, whatever its task, and a turn that ends with everything out deletes it. The spec repo's push is as it was.
    - *Why the start has to look.* A resume in a fresh clone does not see that merged commits are missing. It goes on, ends with
      exit 0 and calls the slice delivered without them. The one trace is a line in the log, `P1's commits … are not to be found after
      the rewrite: its range is off the record`. Played over real git with the driver's scripted loop, `t11/f1/fresh_clone.py`. Nothing
      in the driver was changed: that it checks neither this nor what another run left on such a base is AIWF-419.
    - *Shown on 2026-12-25*, by run 11 played again twice on pilot-dev, on slices of its own, 026 (AIWF-418) and 027 (AIWF-420). Pilot's brief
      had its sentence on the topic branch as it stands. Read from `git ls-remote` on Pebble and from the files themselves: **in three stops no
      ref was added or moved on Pebble's origin**, and each time P1 was in the bundle.
      - *026* was stopped 20 s into the slice review (exit 130, the project paused) and, after the nudge, in the doc phase. A new work item
        then took it up in the other environment, whose Pebble did not have P1. Its session found the file, took P1 back under the same hash
        `4e39918`, and went on at the docs. Exit 0, one round `delivered` at `2cda3ee`, both criteria `pass`, its card Done.
      - *What it changed.* The first text kept every local branch, and with them slice 014's old `phase/014-wrap-up`, for which the
        file was then not deleted. So only the base and the slice's own branches are kept now. The doc writer's uncommitted edits went along
        as a patch by the sessions' own judgement, and the page says so now.
      - *027*, on the text as it is now: stopped in the doc phase, P1 `9ee28cf` kept, taken up in the other environment, exit 0, `delivered` at
        `6184d02`, both criteria `pass`, its card Done, and the file deleted in the last turn. Its writer had left nothing uncommitted, so
        the patch was seen in 026 alone.
      - *Not played:* a halt by the pause itself (exit 7), a commit that a check held or the driver put aside, and two repos. The page has one
        rule for all of them, and run 16's session had kept a held commit the same way on its own.
  - **F2. A fix that landed with a left-out wrap-up is carded as not landed.** Run 4: the close-out's `Agree` on the event
    and on T1, which that wrap-up had fixed. The pass picked the commit, and then entered T1 as "the wrap-up left it
    with no fix and no card request", `fixes.outcome` `partial`. In each pass that lands a left-out wrap-up beside an entry
    it had fixed; rare, and nothing is lost. A comment on AIWF-381.
  - **F3. A red of the base that the pass enters and then settles itself stays an ask.** Run 5's fixes pass: B1 asks for a card
    on three tests that the pass's own fixer had made green 30 seconds later. Where a base is red at a pass's gate and the
    build runs that suite; rare. A comment on AIWF-381.
  - **F4. A decision owed before the push is recommended against itself, and comes back as if the push were still to
    come.** Run 15: the hold recommends `Stop the slice` over an entry that recommends keeping the sentence, and the
    close-out asks it once more in its words of before the push. With each decision that the wrap-up leaves unsettled; rare, and
    the hold holds. AIWF-413.
  - **F5. Two small ones.** The close-out's commit lists seven files and none of the logs, and one session of
    nineteen took that for the whole (run 11): AIWF-415. A wrap-up that landed leaves its branch in the checkout, in the
    released plugin too: AIWF-416.

  **What a slice shows the operator that the pages do not say**
  - **One hit of a check can be asked about three times**: by the slice review, which runs the check itself, at the hold
    on the wrap-up's entry, and at the check. A check takes `Accept it` in its own document alone.
  - **A full test run that origin's commits ask for is listed behind Delivery** in Pilot's steps, though it runs before the push. Where the
    session delivers, Delivery is shown as done before anything is out.

  **What stands after it.** The four environments of Pebble's and the site's are stopped. The dev home stays on this
  branch's plugin until G. Pebble has its `[delivery]` table back (`0494430`). The scripts, with those this item added
  (`lanes.py`, `evidence.py`, `doc.py`, `peeked.py`, `stops.py`), are in `t10/tools/`. The cards of the runs are closed. With F1 fixed,
  the reviews' folders in `t5/` to `t8/` are cleared but for what an open card names and what that stands on: 502 of `t6/w6b-review/`'s
  files, and `t5/w5-review/merge/` among them.
- [x] **G. The deploy gate. The operator's word starts it.** With no run past its last coding
  phase anywhere in the fleet: `origin/main` merged into this branch once more, the suites green,
  and the branch merged into `main`; the version
  from `origin/main` and one changelog entry from the list below; pushed; the plugin updated in
  both shared homes and the dev home's `ref` taken out; PilotApp's branch merged and pushed, its
  build followed; the first real slice watched through its tail; AIWF-346, P-665 and P-662
  closed, and with them the cards taken from the Fieldnotes round (AIWF-322, AIWF-329,
  AIWF-335, AIWF-337, AIWF-342, and AIWF-332 if it moved), each in the form Fieldnotes reads:
  Done, Resolved, and a comment whose first line is `Resolved: pvginkel/AIWorkflow@<sha>`.

  **The release, 2026-12-25**, on the operator's Done in https://pilot.ginbov.nl/projects/tail-redesign/items/3. The box was
  ticked on 2026-12-26, after the first real slices, below.

  - **Before it.** `begun_before.py` refused no run, at 13:37, 13:47 and 13:50 UTC. Two runs were not over, slices 055 and 104, both
    halted in their coding. No fixes pass was under way. RecipeImportServer's manifest lost its `client` at 13:39 (`0c8efdf3` there).
    A copy of 0.10.187 was kept in the shared home, `t12/dev-0.10.187`, until both had ended.
  - **The plugin**, 0.11.0, `db8a19b` on `main` at 13:48: the suite green, 3,032 passed, the linter clean, and PilotApp's scan over
    the 91 commits with nothing found. In production's shared home at 13:49 and in `kubecoder-dev`'s at the same minute, its `ref`
    taken out: 132 files in each, every one the release's.
  - **Why 0.11.0** and not 0.10.188: a run that a 0.10 plugin took past its coding is refused, as the two minors before it each
    changed what a project or a stage has to do. No rule names the case.
  - **PilotApp**, `4392cf90` on `main` at 13:51, with its `main` merged in (`f796b5c8`). What slices 089 and 091 had changed in the two
    old pages is carried to the new ones, and the pages know the editors' proxy and the status-matrix glue (`12b9120f`). The scan
    had its eight hits, all accepted by the operator's answer, and no other. Build-Main #354 is green, 15,356 backend tests and
    1,478 of the browser's, and `pilot-dev` runs `dev-354` since 14:14. What the push showed is under P1, *Shown by the release's push*.
  - **One gap found on the way, and fixed** (`0afbad99`): `production-record.py` did not know the image of the editors' proxy, which
    production's pod has run since release-83. A promotion between the record and the comparison would have read as somebody's
    change by hand. The follow, the wrapper and the roll check needed nothing for slice 091.
  - **The roll check's tests** were over the 1,000 lines a plan is refused on once `main` was in. Their stage is a module of its own
    now, `rolled.py` (`4392cf90`).
  - **PilotAppSpecs**: the pointers and what still told the old run, `bb5a8c47` and `69341133`.
  - **PilotApp's public topic branches**, ten `pilot/*` and `unit-layer`: the nine with commits that `main` lacks were read over all of
    those, with the test account's name and password among what was looked for. Nothing found.
  - **Closed**: AIWF-322, AIWF-329, AIWF-335, AIWF-337, AIWF-342 and AIWF-347. P-662 was closed before.
  - **Cleared**: `tail-redesign` on origin in both repositories, and in the shared home `t7/w7`, `t9`, `t10` and `t11` but for
    `t11/f1/fresh_clone.py`, which AIWF-419 names. So the scripts and the evidence that E1, E2 and W7 cite there are gone.
  - **Not seen**: a run that was coding as the plugin changed. There was none, so the `plugin_version` stop at a real release is as
    unrehearsed as before.

  **The first real slices**, 055 and 104 of PilotApp, read on 2026-12-26 in PilotAppSpecs, `slices/completed/055_*` and
  `slices/completed/104_*`: `log.txt`, `state.json` and `delivery/`. Times are UTC.

  **Slice 055's whole tail ran as designed, in 2h15m**: on 2026-12-26 from 02:03:48, its last coding phase merged, to 04:18:38.
  It has 22 phases and 40 criteria. It was begun on 0.10.158 and resumed under 0.11.0 inside its coding phases, on 2026-12-25 at
  14:32, with no repair.

  | Step | Time | What it showed |
  |---|---|---|
  | Full test run | 24m | Green at once, the only whole run of the suites here |
  | Slice review | 9m | Signoff |
  | Wrap-up | 41m, and 4m for its gate | 25 entries: 8 fixed in 8 commits, 9 asked for as cards |
  | Docs | 10m | One commit, merged with no push of its own |
  | Delivery | 36m | One round, `delivered` |
  | Acceptance | 11m | 40 of 40 pass, one session |

  - **Delivery**: a gate of selected tests in 2m23s, the two checks before the push in 5s, then one push, `ef265517`. The push
    command stayed 33m12s, through Build-Main #357 (31m34s, green) and the rollout, and the site was down for 26.5s. The follow
    confirmed it in 3s. No agent waited.
  - **The table arrived while the run was open**: the driver took up `[delivery]` when Delivery began, and says so in its log.

  **Slice 104** ended on 2026-12-25, resumed between P4 and P5 the same way.

  - **In its tail the session delivered by hand**, in 2h02m, with build #355: `main` was 52 commits behind origin, with a conflict
    in a test file. That is §2.6.2 and no fault. The log's reason is that the project names no command that follows a build,
    since the `[delivery]` table was among those 52 commits. All 23 criteria pass. From the last coding phase to the end it took
    3h23m, which measures the hand delivery and not the new tail.
  - **Its full test run was red once**, on one test that passed on its re-run. The test-fixer mended the test and the suites ran
    again, green: 55m in all.
  - **In its fixes pass the driver delivered**: PilotApp once, `7fb456da`, with build #356 (26m48s) and the rollout followed to the
    end, 25s down, and then PilotProjects, `2a06d72`.

  **Set against the old run**, from the design's measurements: everything after the last coding phase took 160 minutes at the
  median in the last 25 slices, and 209 in the 13 that had a slice review. Every slice pushed at least twice there, and nothing
  read the second build. Two slices are too few for a median.

  **The wrap-up's minutes** (§9, R14): 41 for 055's 25 entries, and about 5 with its gate for 104's 3. Before, it was 23 at the
  median, on 11 entries a slice. So it is longer with more entries, and no longer for each of them. Nothing in these two asks for
  a split.

  **Not seen on a real run:**

  - the `plugin_version` stop. Both runs were halted when the release came, and their sessions started them again from the
    installed plugin;
  - a red build, or a rollout that fails, after the driver's push.

  **Closed on 2026-12-26**: AIWF-346, P-665 and EPIC-19, and AIWF-378 as `Won't Do`, since no run that a 0.10 plugin began is
  open any more. The copy of 0.10.187 in the shared home is deleted.
- [x] **After G: the driver split.** A card, not an item of this project: `run_loop.py` cut into
  modules by step, behaviour unchanged, the suite as its proof (§9, C1). The card is AIWF-421.

### For the changelog

Each item appends a line here for what it changed, in the changelog's own voice.

- **W1.** The run loop's prompts are a module of their own, `run_prompts.py`, and `Bailout` and
  `Halted` another, `loop_errors.py`; `run_loop.py` imports from both what it uses. No behaviour changes.
- **W2.** The completion consult is retired, and the driver routes a red full test run by its own
  rules (`red_run.py`). A red suite goes to the test-fixer in every repo that is not shared, a red
  that passed on its re-run included, and the fixer's verdict says where the red belongs and which
  Target its fix is for. What is the slice's own, a red lint or build and a red in a shared repo
  become a red phase, at most one for a red command, which spends no generation; a suite nobody
  could place is run whole on the commit before the slice before it gets one; what is older than the
  slice, or could not be placed, is noted on that commit with a card request, and the run goes on; a
  command red again after its red phase is the operator's question (`red_question`), and a driver
  ruling can accept one component of a repo named by its path (`../Repo:component`). The slice
  review starts on a full run that holds no red, and that run stands: no later commit has the suites
  run whole again, only origin's commits taken in since, before the push, and a red found while the
  run waits for the dev lease ends the wait. A phase added to the plan during the review or the test
  phase is run. The reviewer also holds the plan's done-records and what each phase depends on
  against the diff.
- **W3.** The wrap-up runs before the docs and before anything is pushed, whenever the close-out
  report holds a live entry, where the table had to give it one. It has the completion consult's jobs:
  it reconciles the report, fixes mechanical residue, wording fixes no test reads among it, and
  settles what is owed before the push and the test phase, each entry fixed and struck, cleared with a
  note (`close_out.py note --clears push|test`), or noted as not one to fix first (`--unsettled`). The
  list of what is owed before the push is an entry due before it or in a sensitive area, no longer
  every `severe` one; an entry the wrap-up cleared stays off it until it is amended or a file it names
  changes, and one the operator answered until it is amended. The wrap-up is handed the files the slice
  changed and no diff. Its commits are gated on branches cut from each base, lint, build and tests in a
  sibling repo too, and merged locally. A red there is held against a live run on the base without
  them: a `lint`, a `build` or a test red in both runs with the commits, and not shown red without them,
  leaves the wrap-up out; a red no test had twice is entered as a flake, one the full test run noted is
  passed over; and a red of the base's has that run made again before the docs once a repo has moved since
  it. Left out, or started over
  after a stop, a wrap-up has what it wrote in the store and `verification.json` taken back, and
  nothing anyone else wrote (`take_back.py`); a shared repo is left alone, by the fixes pass too. What
  is still owed when the slice would go out stops the run for the operator (`owed_hold`, `owed.py`),
  but for an action whose check holds, which the driver strikes; a phase that runs after the wrap-up
  strikes what it resolves itself. The doc phase follows the wrap-up, writes from its commits too, is
  merged locally with no gate, push or lease of its own, and runs again for every phase that merges
  later. The doc-writer's verdict lists its
  `commits`, and a repo it leaves dirty or off its branch stops the run before the docs land. An
  operator's precondition the wrap-up noted as met is struck once the test phase has run on it.
  A resume finishes the review, the docs or the test round it stopped in before a phase added over the
  stop runs, and a phase added beside a clean test round spends no generation.
- **W4.** The driver delivers the slice where the project names a command that follows a build
  (`.aiworkflowrc`'s `[delivery]` table, `delivery.py`): it gates every repo of the run over what was
  written since the full test run, runs the project's checks over the range to be pushed
  (`delivery_hold` where one fails), takes origin in, takes the dev lease, and pushes one repo at a
  time, following each build and rollout to its end with no agent waiting. A red build is routed as a
  red full test run is, and one nobody settles is the operator's question (`delivery_red`). The test
  phase starts on what was delivered, a failed rollout its first fact. Where no such command is named,
  where the plan says so, or where origin cannot be taken in, the test phase's session pushes and waits
  as before, behind the same gate and checks. `plan.md` can give the order of the pushes or a delivery
  by hand (`## Push order`). `[devlock] take_origin` needs no lease and no test phase any more, a
  project with no test phase has its origin taken in before the driver's push and that push takes the
  lease, and origin's commits have the suites run again in the repos they came into alone. A red they
  brought is measured as not the slice's. A phase added in the wait for the lease, in the push nudge or
  beside the last push runs. A `gate` ruling in a sibling repo no longer keeps the wrap-up's lint and
  build there from running. A commit whose build is red is followed again until it is green or the
  operator has ruled, and so is one that somebody else pushed. An answer to a question about the gate's
  red is acted on before anything runs again. Until a test round has looked at a failed
  rollout, only what answers it is pushed, and once that rollout comes through the rest follows. The driver ends a project's command with every process it started, one that a killed
  driver left behind included (`project_command.py`). A test phase whose session leaves commits behind
  three deliveries in a row stops the run. Preflight's warning about `[migrations]` covers a project with
  no test phase, and a numbered push order is an error.
- **W5.** A session rules the acceptance criteria in every project. Where `test_phase.enabled` is false it
  has no procedure doc and goes by the code and the suites, and nothing of the slice ends without a
  verdict there any more. The test phase's dispatch says whose the pushes are: behind a delivery of the
  driver's no line speaks of a push, a rebase or a wait of the session's, and it leaves mechanical residue
  alone, since a commit there starts another delivery: it goes unreported too, but where its words would
  mislead whoever reads them. A repo that no `follow` command follows has its wait left to the session. The
  dev lease is let go while a phase that the
  test phase found is written, reviewed and documented, and the next delivery takes it again. A failed
  rollout is entered in the close-out report, holds the other repos back in every project, and a
  criterion that needs one of them is `owed` to its push until the round after it. A second test round is
  told which of the operator's preconditions were met for the first, with what their checks show now.
  The generation bar's price names the docs and the delivery, and `run_phase` says `acceptance` where it
  said `test`.
- **The fixes of P1's review in the driver.** The test phase is told of every push of the slice's that no
  test round has ruled on, with what its wrapper and the checks before it found, where it was told of each
  repo's last one. A red build that the operator wants built again, or whose test-fixer was `blocked`, is
  built by an empty commit the driver pushes, under the lease and with the wrapper's check, and no longer by
  hand. The lease is let go before a red build or a red gate is looked into. The stop on a check before the
  push offers `Accept it` for a hit that is none, which the check itself reads. A slice review's `critical`
  can be answered `Take it out`: what a commit must not carry is taken out of the history, the plan's new
  `rewrite R<n> <finding ids>` ruling funds no fix phase for it, and the driver's record of the slice's
  commits follows the rewrite, and what it cannot find again goes on the record of the phase that lost it
  (`history_rewrite.py`). `[delivery]` has `others`, the checks before a push of
  a repo it has no entry for, and a push that no check reads is said to be one.
- **The fixes of the review of W3's fixes.** The driver throws away nothing that a round's verdict does not list,
  over a stop or behind the round: commits get a branch `aside/<slice>-<step>`, edits a copy in the slice folder's
  `set-aside/`, and what reports the round says where, or one event does (`put_aside.py`). A red that no run names a test of is no longer called older than the
  slice, and the wrap-up's gate knows the reds the full test run noted. The hold asks about what the next
  push carries: what a push took out is asked about once (`let_out.py`), a test-fixer's commit ends no
  clearing, and what the wrap-up found owed outlives its being left out. The report's tool has `unstrike`,
  and refuses a strike on a commit no repository has. A doc-writer that ends off its branch stops the run
  only where a commit would be lost. An interrupted round is taken up again over any number of stops, and a
  question the driver died with is put by the resume.
- **W6.** The fixes pass delivers as a run does, by the project's own commands (`fixes_delivery.py`): one
  gate over the fixes, the checks before the push, origin taken in whatever `take_origin` says, one repo at a
  time pushed and its build and rollout followed. What is not on origin yet is left out where the fixes are
  at fault or origin cannot be taken in, each entry carded with the reason, and a red the base has too no
  longer leaves them out. It stops, with exit 4 and a document, on a check that holds the push, an entry of
  its own that is owed before it, a red build and a failed rollout (`rollout_failed`), and with exit 3 on an
  error; the same command takes it up, `--go-on` and `--leave-out` carrying the two answers that are its own.
  A container killed for memory stops it too, where it had carded every fix. A fix in a shared code repo goes
  out with the others, one committed in the spec repo before a stop is offered to the next session, which says whether
  it is the pass's, and the session is told of the redactor and the paths never to print. An entry that the pass itself writes for the operator is named at its
  end, for the continuation to put, and a `fix now` they answer there is carried out by another pass
  (`close_out.py fix-now --word`), one of Pilot's too. The fixes stand on `phase/<slice>-fixes`, and no base has them
  before origin does: what a stopped pass holds back goes out with no other slice, a run stops in a checkout that stands
  on another run's branch, and what somebody commits on that branch goes out with them. A project's `push` command has to
  push the commit it is given, `DEV_PUSH_COMMIT`, and not the branch. A card names the branch that keeps a fix, and what of it is on
  origin. What is out is followed to its end also where the rest is left out. `run --resume` over a stopped pass
  is refused.
- **W6b.** A test-fixer that answers `blocked` on a red which passes on the same tree no longer
  stops the run (AIWF-335): at a phase's gate and at the gate before the push the driver goes on
  over it, with an event in the close-out report, and has the gate run once more where only the
  failing tests had passed. A red that the fixer places in the slice is the operator's question at the gate
  before the push. A component whose `cwd` lies outside the repo that lists it is no
  `Target:` any more (AIWF-337): the dry run says to give the sibling a manifest and target it as
  `../<Repo>`, preflight warns, and `/dev:onboard` puts none there. Until a project has moved it,
  its suites run and its greens stand with the commits of the repo that holds its files
  (`held_elsewhere.py`), in the full test run, before the push and in the fixes pass, and its red is
  a phase there. The slice review and the doc phase are handed every commit a phase made outside its
  Target (AIWF-342), by the writer's verdict (`commits`) beside a `Review:` file, with the `Never
  print:` paths held out; one the driver cannot diff has a row that says so. **To change in a project** that has such
  a component, as RecipeImportServer has: take it out of the manifest, give the other repo one that has its
  commands where it has none, and target `../<Repo>`.
- **W7.** A run marks its state with `tail: 2` before its first step after the coding phases, and a run
  that an older plugin took past them is not resumed: it stops with `protocol_failure`, nothing of it
  touched, and the stop says how it is finished (`run_tail.py`), which is never by installing that plugin again. One still in its coding phases
  goes on, and Pilot's list shows it the steps it will take. The steps have the operator's names, in Pilot's
  list, the log, the stops and the close-out report: Full test run, Slice review, Wrap-up, Doc phase, Delivery,
  Acceptance. Delivery is a step for the first time, one a round, with a line saying what a later round
  follows; it and acceptance are new kinds, whose estimates start empty. The debrief has their sections and
  figures, and counts no consults for a run that had none. The labeller (1.2.0) reads the new order: Delivery's
  gate and its Test Runs, what a red phase and a test-fixer were started for, and a full run made again in
  some repos without counting the others' tests twice; an older run's labels stay as they are.
- **W8.** The contract docs tell the run after its last phase as one account, a heading a step
  (`run-loop.md`), under today's names, and so do the agents, the skills, the README and the rationale. What a page
  said twice stands once: what is on record and how a stopped run is taken up in `runner-state.md`, what a project
  writes and its commands bear in `project-contract.md`, what a session or the operator is told in the dispatch or the
  stop. **For a project with a `[delivery]` table**: the contract's `trap` exits 143 and no longer 1, by which a `follow`
  that somebody killed read as a red build, and it says that the driver holds the table against a slice's edit and not
  the script a check names, and how a project closes that. The wrap-up, the run loop's test-fixers, the
  fixes pass and Acceptance are told of the project's change-discipline doc, since no review reads what they commit. The ask before a push that deploys names the
  repo the run starts from too, whose docs go out with the slice.
- **The hole in the scan.** A slice cannot take a check off its own pushes any more, nor off those of its
  fixes pass (`check_table.py`). The driver runs the `before` and `others` checks that `.aiworkflowrc` named on
  the last commit of origin's with nothing of the slice's in it, beside those it names now, since any session can edit
  the file. What a slice leaves unpushed in a repo keeps its checks beside it, in the repo's git folder, and the next
  slice's push there runs them too. A check that went on purpose with its script is let go by a person's `Retire it` in
  the stop's document, for the repo it held, and by nothing else. The close-out report tells the operator which checks a slice took out or
  changed.
- **The fixes of the reviews of W4's fixes and of W5.** Every commit of the slice's that reaches origin is
  followed to the end of its build before a run ends, whoever pushed it and whenever, out of a shared repo or
  one the plan holds too, but for what an acceptance session pushes in a round of its own. A run whose last rollout is still broken ends with that as an action of the
  operator's in the close-out, in the words of what the session found; the driver looks at a failed rollout
  again behind each later push, and one that came through is struck and not asked about. While nobody has
  looked at one, only what somebody answered it with goes out. A red build's fix in another repo goes out
  first, also with a commit behind the red one, and the operator is asked where that takes more of the slice
  out ahead of the plan's order. A red build is followed again over any stop and any added phase, and a second
  suite's red has a road of its own. Origin's commits that a phase or a hand merged after the full test run
  have it made again in that repo, and under a `root` with no tests a file of root's has every suite run at the
  tail. A hit that a check let out on an answer is entered in the close-out report. The next test round is not
  told of a ruled push as news, a session with no test phase has the gate's logs, and a push order of prose
  alone is an error. An interrupt as a project's command starts ends it too, a killed driver's command is ended
  before the resume installs anything, and `project-contract.md` says what a command has to know of its end.
- **The fixes of the reviews of the driver's fixes and of W6b.** The driver knows a commit by its author, its second
  and its subject, so a rebase onto a moved origin makes none of the slice's a stranger's, and it reads who pushed what
  off git's own log (`slice_commits.py`). A phase's commit outside its Target is the slice's in every way: its repo is
  tested, gated and pushed though no phase targets it, a red it made is no older one, and it counts as the fix of a red
  build. One that no verdict names is found as the phase merges, and the review is handed it. How a push ended says that
  of its own commit alone: a page of docs pushed on top of a broken rollout strikes the operator's entry no more, each
  push that a later one overtook is followed too, and a cure that was none brings a struck entry back. A project's
  `follow` has to say of an overtaken commit what became of its work (`project-contract.md`). The hold lets an entry out
  repo by repo, hears what another role writes on it since, and asks about a defect whose fix was left out with the
  wrap-up. A project's first `[delivery]` table counts from when a run's file has it. A stop on a command quotes the end
  of its output, what the push wrapper finds in the fixes pass comes to the operator, a push that no check reads is said
  to be one whoever makes it, and a push order that says `by hand` in prose or nests its rows is an error.
- **The third fixes, of all five reviews.** What came in over a stop is told in one place (`over_a_stop.py`): a driver
  takes down how it leaves each repo, and the next one puts an edit aside, keeps a commit, gives a detached one a branch
  and checks its own branch out again, before anything runs. After a kill the session that is taken up again is told where
  its own uncommitted work is, a phase's writer too. A test-fixer's round is over with the tree before a gate runs again. The answer to a slice
  review's question is carried out first, `rewrite` before `proceed`, and is held against what the commits say. A question
  that nobody was asked is put however many starts end before it. A fix of the fixes pass is where its change is: a
  reverted one is carded, and one that origin had already lands by origin's commit. An older red that no runner names has
  one more round of the test-fixer's when the full test run is made again, and a red of another suite in a second look is
  one of the gate's own. A `Never print:` path that leads out of its Target's repo is an error in the plan.
- **The fixes of the last review.** **Two new questions, before anything goes out.** Commits that another run left on a
  base are asked about before a push takes them along (`another_run`, `another_run.py`): while that run is not over,
  or where it is and its plan holds that repo. Only a person's `Let them out` counts, for those commits. And in a run whose
  launch had no grant for a push that deploys (`run --ask-push <repos>`, which `/dev:run-slice` passes with auto
  pilot off), a repo that nobody was asked about is asked about before its first push (`push_ask`, `push_ask.py`).
  **Three new stops** (`blocked`): a push that would put back on origin a commit, or the branch, that somebody took
  off it; a repo with no base to work from, on a detached head or a branch with no upstream; and a test-fixer's open
  round whose beginning nobody can find after a rewrite. A push goes out over no range but one that every check
  passed in that round. Each run has a row in the git folder of every repo it works in, until it is over. The
  hold before the push counts every repo the run can push, by a label written any way, lets an entry out repo by repo, and
  is read again behind any test-fixer. An action to push by hand has the checks that have not read those commits,
  as lines to paste (`by_hand.py`). A writer that meets a secret takes it out of its own commit, or enters it where a base
  has the commit, which stops the run. What somebody has uncommitted in a repo is put aside as the run comes to work
  there and not over a stop alone, a branch of theirs gives way to the base the run first saw, and Delivery gates the
  commit that it pushes. A phase's commit in a repo where something older waits unpushed is the operator's action. No
  rewrite by hand takes a phase off the record. The fixes pass sets a repo up again wherever its tree changed, and in a
  tree that sessions share only a commit its session reports is pushed or settles an entry.
- **What the fixes of the last review left.** After a kill a base that somebody rewrote is seen at every step, what the
  wrap-up and the test-fixers had committed among it (`base_left`). What somebody edits on a phase's branch while its gate
  runs is put aside before the fix round's session starts, and the report says where; what the project's tests leave there
  each time is told of once. And the fixes pass asks before its first push of a repo that the operator was not asked about
  and the run did not push (`push_ask`): `/dev:run-slice` passes `fixes` the same `--ask-push` as the run, or
  `--no-ask-push`.
- **F1 of the rehearsal.** A stage no longer pushes a code repo's commits to a topic branch. What is not out when a turn ends
  with no document open is kept as a git bundle in the folder that Pilot's brief names for files between sessions, and the slice's next
  `/dev:run-slice` takes it back in before it launches the loop (`pilot.md` § Commits that are not out). A stopped run's folder is
  committed and pushed with it, and what a session left uncommitted lies in a patch beside it.

## 9. Rulings

**The operator's, 2026-12-23**, in their words where the words decide.

- **R1. The wrap-up and the docs come before the push, and there is one push.** "D1: Agreed."
- **R2. What the acceptance session enters in the close-out reaches the operator as written.**
  "D2: Agreed."
- **R3. No consult after a green run.** "D3: Agreed."
- **R4. The reviewer starts on a green suite.** "We need to be able to hand the slice reviewer a
  green suite before it starts."
- **R5. After the fixes, a limited test.** "If we have a sweep before the review, and then a
  limit test after test fixes, then the main build can be the second full sweep."
- **R6. Build-Main is the second full run.** The same words.
- **R7. The waits go to the driver.** "If you can move waits to the driver, then by all means."
- **R8. The consult goes for a red run too.** "Agreed on D1-3."
- **R9. A public repository's leak scan: the driver runs the project's scan and holds the push
  on a hit, and the slice review reads the diff under the repository's rule.** The same words.
- **R10. The local live checks run in Acceptance.** The same words.
- **R11. One go.** "I hear you on wanting to keep a working workflow in between, but there is no
  value to that." Built whole on a branch, released at the operator's word.
- **R12. A Pilot project, in work items.** "I now would rather prefer we make this a Pilot
  project … It can have a deploy gate, and manage the full testing on dev."
- **R13. The names**: Refactoring, Full test run, Delivery, Acceptance.
- **R14. Every step stays a session of its own.** None is merged. The wrap-up takes on work, so
  its minutes are read over the first slices after G and the step split if it grows.

**Standing rulings this design leans on** (`CLAUDE.md` § Settled rulings): one code review, of
the finished slice; no reviewer for what the wrap-up fixes; no switch for the wrap-up; the doc
phase is auto docs only; every Opus role at `xhigh`, the test agent and the test-fixer on Sonnet.

**Calls made in writing this page**, each the operator's to overrule.

- **C1. The driver is not split in this project.** New code goes into new modules; the rest is
  split after G. A split first would move some 6,900 lines and re-aim over a hundred patch sites
  in the tests, part of it for code this project deletes, and its failures would mix with the
  redesign's (§10, the map's own judgment).
- **C2. The handover's "the driver takes the wrap-up's commits out, as the doc gate does today"
  was wrong.** No code takes a merged commit out. The wrap-up is gated on its own branch before
  its merge, and that stays (§2.4).
- **C3. The doc gate does not vanish; it becomes Delivery's gate.** The handover counted it as
  gone. What goes is its place as a step with a full run and a landing behind it.
- **C4. The lease is released while the run writes.** Today it is held across a findings
  re-entry. With the review and the doc phase in that loop the hold would run to an hour and
  more, on a stage that already carries the slice's push.
- **C5. Where the driver cannot take origin, the agent delivers that round**, as 0.10.167 already
  has it. The handover had a phase for it; a phase cannot rebase the base it branches from, and
  its range would carry origin's commits into the review's diff.
- **C6. A scan hit is always a stop.** The commit is in merged history, which the driver does
  not rewrite.
- **C7. A run begun on the old order is refused, not translated** (§3).
- **C8. Acceptance runs in a project with no test phase**, in the consult's place.
- **C9. A red phase is capped at one per red row**, then the operator's question.
- **C11. `main` stays open while this project runs.** The operator wants the Fieldnotes round of
  2026-12-22 started soon, and its plugin work lands on `main` as it goes. Five of its cards
  change code this project rewrites and are asked into it (W3, W6b), a sixth with them if the
  operator rules so; the rest lands on `main`, and each item here merges `main` in first (§0).
- **C10. The spec repo still goes out after each session.** The docs and the feature ledger reach
  origin before Delivery. R1 gives that up for the docs; this is the same thing for their push.

## 10. The code map

Read on 2026-12-23 at `c87477e` (0.10.168). Line numbers are `plugins/dev/tools/run_loop.py` and
move with every commit: they are an index for a first reading, and an item's session reads the
code it changes.

**Shape.** One class, `RunLoop`, 7412–21099: 13,688 lines and 463 methods, every step a method.
The tail is about 220 methods and 6,900 lines. Module level: 263 functions in 4,600 lines:
config and errors 270–790, plan parsing 1971, digest 2444, kc and gate readers 2703, `DevLock`
3949, `SliceLock` 4080, spec push 4342, prompts 4596–6378, tool and service checks 6449–7408, the
CLI 21102. The file is about 315k tokens, so no session reads it whole; no tail step is over
about 16k.

**The sequencer** is `_run` 20472, its ladder at 20600–20632: `_finish_sweep_fixer` 15882 once;
then a loop of `_run_phases` 11374, `_split_step` 13400, `_slice_review` 13701,
`_completion_consult` 15571, `_slice_review` again, `_test_phase_under_lock` 20770; then the lease
released, `_settle_push` 20973, and `_doc_phase` 16824, which holds the wrap-up, the doc gate, the
landing and the siblings.

**The tail's steps.**

| Step | Methods | State keys | Resume |
|---|---|---|---|
| Split | 13393–13636 | `refactor` | Appends phases not marked `appended`; recounts if `left` is None |
| Sweep | 14685–15479, `_run_gate_sweep` 14747 | `gate_sweep`, `sweep_runs`, `gate_greens`, `selection_reds` | Reused while every HEAD equals `commits` (14693) |
| Fixer before the consult | 15821–16092, `_fix_sweep_red` 15891, `_fixer_takes` 15843 | `base_dispatches`, `test_fixer_rounds` | A record with no `as` is finished first |
| Flake round | 16107–16337 | `flakes`, `consult_complete.flakes` | A record with an `outcome` is skipped |
| Review, fix phases | 13649–14675, `_append_fix_phases` 14256 | `review` | A pending question, unappended sections, then `_unreviewed()` |
| Consult | `_consult` 9876, 15509–15809 | `consult_complete`, `consult_seq`, `generation` | Skipped while `phases` equals `known_phases` |
| Origin before the lease | 20770–20971, `_take_test_origin` 20829, `_origin_while_waiting` 20928 | `test_origin` | Skipped if the lease is held or a test session reattaches |
| Test phase | `_test_phase` 16339 | `test_rounds`, `base_dispatches` | `run_phase == "test"` skips only the consult |
| Generation bar | 15483, 15490 | `generation` | None |
| Verdict and failed-criterion checks | 16536, 16448 | `history[].failed_criteria` | The round runs again |
| Push check | 16519, 16580, 16774; `_report_hold` 16612 | `holds_reported` | Fetches again |
| Push with no test phase | `_settle_push` 20973 | None | Repeats |
| Doc phase, diffs | 16824–17584, `_base_dispatch_log` 17547 | `doc_phase` | `run_phase == "docs"` skips the whole loop, then follows `stage` |
| Wrap-up | 18270–19261, `_wrap_up` 18284, `_wrap_up_primary_gate` 18498, `_wrap_up_sibling_gate` 18906 | `wrap_up`, `doc_phase.gate_last` | Never reattached; `_wrap_up_clean_slate` 19214 |
| Doc gate | 17586–18191, `_run_doc_gate` 17648, `_doc_selection` 17817, `_measure_doc_red` 18051 | `doc_phase.gate_*`, `selected_greens`, `measurements` | Runs again, taking standing greens |
| Landing, siblings | 18193, 16998, 17057 | `doc_phase.stage` | One stage each |
| Close-out | 20663–20768 | `bailouts` | Idempotent |
| Fixes pass | 19276–20357 | `fixes`, `close_out_progress` | Resumes at `landing` or `record`, else a clean slate |
| Progress | 8885–9164, `_seed_progress` 9075 | `progress`, `why_next` | Seeded once |

**What can be reused.**

- Delivery's gate: `_run_doc_gate`, `_doc_selection` and `_measure_doc_red` already select from
  the last full green and measure against it. They are bound to `self.repo_root`; siblings get
  whole suites through `_wrap_up_sibling_gate`.
- Origin: `_take_test_origin` and `_origin_while_waiting`. `_origin_left` gives its reason as
  free text, and `_migrations_on_both` 20896 returns empty where the project declares no
  `[migrations]`.
- The push: `_settle_push` has the holds, push-off and the halt point. It lacks an order, a
  fetch, a wrapper and a record of what went out.
- A red build: `_base_run` 12885 and `_place_sweep_red` 15132 take a test list and a commit.
- A red phase: follow `_append_split_sections` 13557, with `phase_ids_after` 4536 and
  `append_phase_sections` 4552. `_append_fix_phases` is tied to the review's record and its
  file.
- The fixer in every repo: lift `_gate_selects` in `_fixer_takes` 15843 and in
  `_note_selection_red` 14838, or the prompt says the sweep listed no tests.
- The doc landing: the path of `_land_doc_branch` that does not push is the new one.

**The tests.** `test_run_loop.py` holds 906 flat functions under `# -- …` headers, about 423k
tokens. The fake is `ScriptedLoop(slice_dir, script, gates=, regates=, base_gates=, doc_gates=,
sweep_reds=, wrap_ups=, wrap_gates=, …)` at 505: `script` is a list of `(role, verdict[,
effect])` popped by the overridden `_spawn`, gates are green/red lists, `FakeGit` (132) replaces
`git`, `git_ok` and `git_raw`, and `run_to_exit(loop)` returns the exit code. 317 tests script
`TAIL` or `RED_TAIL` (1017, 1033); 104 script the consult themselves; about 24 assert an order
that names the test agent or the doc-writer. The tests patch about 41 names on the `run_loop`
module object, some 210 times, led by `run_kc_session` (55) and `load_project_dirs` (30), and
read 239 distinct names from it. Other suites that name the tail: `test_close_out.py`,
`test_debrief.py`, `test_labeller_records.py`, `test_pilot_progress.py`, `test_seed_timings.py`,
`test_close_slice.py`, `test_project_config.py`, `test_preflight.py`.

**Why a module cannot import the driver.** The driver runs as `__main__`, and the tests load it
by path without registering it in `sys.modules`. A module that imports `run_loop` loads a second
copy, whose own `Bailout` the `except Bailout` in `_run` did not catch. So a new module takes the
loop as an argument and imports only leaves. W1 made two: `loop_errors.py`, the errors, and
`run_prompts.py`, the prompts. The review's funding rule (5107–5352) and the steps' codes for Pilot
(6178–6198), which stood among the prompts, are still in `run_loop.py`.

**Other files the rebuild touches.**

- Agents: `test-agent.md` (rule 4, the push and the wait, the `action` wording), `test-fixer.md`
  (the consult, the verdict's `target`), `code-reviewer.md` (104–106 leave striking to the
  consult), `wrap-up.md`, `doc-writer.md` (19, 54), `code-writer.md` (two mentions of the
  consult), `plan-preparer.md` (84), `plan-writer.md` (the push list, 147).
- Skills: `run-slice` (15, 74, 314), `triage` (155), `onboard` (the new contract keys).
- Tools: `pilot_progress.py` (`RUN_KINDS` 116, `KIND_MAP` 127), `debrief.py` (109–125),
  `seed_timings.py` (187–275), `close_out.py` (2939, 2964, 4114), `project_config.py` (169,
  555–646), `preflight.py`, `plan_loop.py` (1810), `labeller_records.py` (64, 949–992) with
  `labeller_vocab.py`.

**What the map found that the design had not thought of**, each now ruled above: the doc gate
takes no commit out (C2); the measurement says older or not, never whose (§2.6); the review
sweeps before every round (§2.3); a phase cannot take origin (C5); PilotApp declares no
`[migrations]` (P1); a push list alone does not carry PilotApp's deliveries (§2.6.2, §4); origin
can move just before the lease (§2.6, step 5); the lease across a findings re-entry (C4); the
spec repo's early push (C10); a scan hit in merged history (C6); Acceptance with no procedure doc
(C8); the fixes pass has no phase loop (§2.8); the hold is wider than "due before the push"
(§2.4); a left-out wrap-up and `verification.json` (§2.4); the doc diff omits the wrap-up (§2.5);
one fixer round per suite (§2.6.1); old values of `run_phase` (§3).
