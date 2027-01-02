# A phase of the run — its branch, its writer, its gate and its merge

How the run loop takes one phase from its dispatch to its stamp. The loop around it, and the
protocol every session in it keeps, is [run-loop.md](run-loop.md).

## The per-phase round

Fresh **code-writer** session per phase (prompt: *"Execute P\<n\> of slice \<name\>"* plus the
standing contract and **the phase digest** — it works its phase against the live repo from the
digest, runs the tests its change touches, appends the done-record, commits on the phase branch
`phase/<slice>-P<id>`). The digest is the driver's rendering of what it already holds, appended to
every executor round's prompt (first round and fix rounds alike, rebuilt per round because rulings
and done-records land mid-run): the slice's intent paragraph (slice.md's first) and the plan's
title, the `## Requirements / rulings`, `## Without a criterion` and `## Not in scope` sections
verbatim, **this phase's section whole**, earlier phases' done-record **summaries** — the
`**Done (…)**` paragraph and the `Later phases:` list ([plan-template.md](plan-template.md)),
never the record's narrative nor the phase text, which is the distractor; a record without the
list rides whole and the driver's log says so — later phases' headings and `Target:` lines, every
acceptance criterion, and `git diff --stat` of what each earlier phase changed, over the phase's
own landed range in its repo (`landed` in `state.json`, recorded at its ff-merge) and over each
commit it made outside that — never the base branch since the slice began, which in parallel lanes
carries the other lanes' merges.
The writer reads that instead of the whole plan; the plan stays the file it edits and the file it
opens for what the digest points at. The slice review reads the whole plan — a feature of the
review, not a cost. Then:

- **Branch** — `phase/<slice>-P<id>`, cut from the target repo's base branch and reused for
  every round of that phase. The driver reconciles it against the record before it resets or
  recreates it and again after every executor round: a commit the record vouches for that the
  branch no longer carries is a `lost_work` bail, not a branch to rebuild from base
  ([runner-state.md](runner-state.md), which also carries the one-driver-per-slice lock the
  first such loss came from), unless the branch was rewritten onto its base. A writer or a
  test-fixer may rebase the branch onto a moved base, on a ruling or on its own, or reshape its
  commits. A branch that carries the base's tip and has commits of its own over it, while the
  base carries none of the record's, is taken as that rewrite: the gate's green is dropped, so
  the gate re-runs before the merge, and the slice review reads the phase's whole landed range
  as it reads every phase's. That is the bar the driver's own rebase meets. A branch reset back
  to its base keeps no work and is still `lost_work`. The phase's range is `<merge-base>..HEAD`, and the driver takes
  the merge base (`git merge-base <base> <branch>`) afresh at every read — each code-writer
  dispatch's gate hint, each gate and its measurement, the merge's landed record — never once
  for the phase: a writer that rebases the branch onto a moved base, or merges
  the base in, moves the range with it, and the log says the merge base moved. PilotApp slice
  020's P3 writer rebased onto `main` as the operator's ruling asked; the range the driver had
  taken before the rebase carried main's own commit, the gate took in the frontend suite the
  phase never touched, and the run stopped (AIWF-104). Had that suite been green, the stale
  range would have gone on unsaid into the spec check and the landed record, and from there into
  the slice review.

  **A writer that merges `origin/<base>` into its branch** does not move the merge base: the local
  base has not got those commits, and the range holds them beside the phase's own work. It happens
  where the driver could not take origin at the phase's start, and a phase was planned or appended
  to merge it. Two readers leave origin's commits out: the gate's selection (below) and the slice
  review's diff ([run-tail.md](run-tail.md) § Slice review). The merge records the origin commit the
  branch took in, as `landed.origin`. PilotApp slice 091's P7 merged 60 commits, and its gate
  selected tests by the 231 paths they had changed; the slice itself had changed 76 (AIWF-358).
  Every other reader of the range has it whole.

  A resume that does not reattach resets the branch's tree to its
  last commit, so a fresh round never builds on half-applied edits without knowing it — and sets
  the dead round's uncommitted work aside first: `git diff HEAD --binary` as
  `phases/P<id>/set-aside/r<N>.patch` (`N` the phase's last code-writer round) and a copy of its
  untracked files in `r<N>-untracked/`, which the reset leaves in the tree. The folder ignores
  itself, as `doc_phase/` does: the patch is git's raw answer, Secret data and all. The phase's
  next code-writer, whatever stage the round died in, is given the paths and told that the dead
  round's done-record in `plan.md` may describe the patch rather than the tree. A phase that merges with
  no writer after it has them in an event for the operator. A save that fails
  bails the resume rather than resetting. SecretRotator slice 051's P12 writer hit the session
  cap, the resume reset its test edits away, and the next writer rebuilt them from the dead
  session's transcript.
- **Fetch** — before the session, the driver fetches the target repo's `origin`. A full test run that
  takes origin first and the doc phase ([run-tail.md](run-tail.md) § Doc phase) fetch again, and up to
  Delivery nothing else does: the driver branches off the **local** base and ff-merges back into it,
  so a repo cloned days ago keeps the `origin/<base>` that came with the clone, and an agent reading that
  ref reads the day of the clone — one run's executor called a sibling-repo commit that had been on
  `origin/main` for a day "absent from origin" and raised a Blocker over it. Refs only, save one
  move, which is made again before the full test run and before a push where the driver takes origin
  ([run-delivery.md](run-delivery.md) § Delivery, *Origin*): before a fresh phase cuts its branch, a
  base that is a plain ancestor of `origin/<base>` — no commit of its own, so none can be lost — is
  fast-forwarded to it, by `merge --ff-only` where the base is checked out (a shared repo's checkout
  included) and by ref where it is checked out nowhere. A base checked out in another worktree, or a
  fast-forward git refuses (a dirty file the commits touch), is left with a log line, never a bail.
  Ansible slice 049's P10 was cut from a `main` ten commits behind origin, where slice 052 had
  edited the same anchors, and its push needed a hand merge. **A base with commits of its own** —
  the slice's earlier phases, unpushed until Delivery — **takes origin at the fresh phase's start**
  where the run pushes that repo: a repo of this environment's own is rebased onto `origin/<base>`
  in place, a shared repo's base merged with it in the shared checkout, never rebased. PilotApp
  slice 036 diverged at P3 and its test phase rebased for 18 minutes over conflicts in 15 or more
  files; slice 031 diverged at P5 and its test phase's rebase took 29. Left with a log line, never a
  bail, the phase cut from the base as it stands: the spec repo, which the run pushes after each
  commit and never rebases or merges ([run-loop.md](run-loop.md) § Protocol invariants); a project
  that does not push and a repo the plan holds, which no push will be rejected for; a base checked
  out anywhere but there, a dirty tree, a rebase or merge already under way; and a rebase or merge
  git does not finish, which is aborted — a conflict is left to Delivery. A resumed phase is never
  moved, and a fetch that fails here is logged and the phase goes on. Where origin was taken, every
  code-writer dispatch of the phase says how many commits each side held and how the driver took
  them (`origin_taken`). Wherever `origin/<base>` still holds commits the base lacks — a
  fast-forward or a move left, or a resume after origin moved — every code-writer dispatch of the
  phase, first round and fix rounds, says how many each side holds and which of origin's changed
  paths the phase's own section of the plan names word for word. Agents carry the other half of the
  rule — never conclude a commit is missing from a tree you have not fetched yourself.
- **Gate** — the driver runs the target's deterministic gate itself: each gated project's `kc
  project test` with its `kc project lint` beside it (*The gate lints what it tests*, below). **The
  migration check closes the gate** where the project names one (`.aiworkflowrc`'s `[migrations]`,
  [project-contract.md](project-contract.md) § 2) and the phase's Target is in the repo that holds
  it: when the phase's diff adds a file under its `paths`, or when the phase's start took origin
  over migrations the slice's merged phases added there. It runs last, its command through `sh -c`
  from the phase's tree; any exit but 0 is a red gate, taken like any red, and its green never makes
  a gate green whose tests ran nothing. Slice 036's P1 and P5 added migrations that reused revision
  ids origin's already had, and nothing said so until the test phase's push was rejected; now the
  collision is red at the phase that made it, or at the first phase start that brings origin's in.
  No phase gate runs a build: a breakage is caught deterministically by the full test run, and one
  made after it by the gate of what was written then ([run-tail.md](run-tail.md) § The gates after
  the full test run). Green is recorded commit+log, and the merge re-gates a head it does not cover.
  A red gate is measured, goes to the test-fixer, and only what that hands back spawns an executor
  fix round (*A red gate is measured first*, below; cap 3 gate-fix rounds, then `gate_red` bails). A
  red while a service the pod runs was OOM-killed, or a tool container was lost mid-command, takes
  no round: it bails `service_oom_killed` ([run-loop.md](run-loop.md) § Protocol invariants). A gate
  kc says **ran nothing** (exit 3: the target defines no tests) is neither: the phase proceeds as
  with no gate, and no green is recorded. A `gate` ruling in the plan waives the gate outright
  ([run-loop.md](run-loop.md) § Driver rulings).
- **The gate covers what the diff touches** — a component Target's gate, `root`'s included,
  also runs every other kc project the phase's diff touches, after the Target's own: `kc project test --project <c>`
  each, into the same `gate_r<N>.log`, every one run so that every red is known. The diff is the
  phase's, `git diff --name-only <merge-base>..HEAD`, so what the gate covers is what the phase
  changed. A file belongs to the component whose directory holds it most deeply. One in an app's
  folder that is in none of its components belongs to every component of that app
  ([project-contract.md](project-contract.md) § Several apps in one repository). Any other file
  belongs to `root`, where kc lists one, and to every other component that runs from the repo root,
  except one that names its files in `.aiworkflowrc`'s `[[component_paths]]`
  ([project-contract.md](project-contract.md)). That component takes exactly the files its paths
  match, wherever they sit, beside the components that hold them, and the phase's tree's
  `.aiworkflowrc` says which they are. A file no component takes is logged as one no gate covers.
  Any red is the gate's red, and the fix round's prompt names the red commands; a touched component
  that ran nothing (exit 3, a `root` with no `test:` among them) is not red, nor is one a `gate`
  ruling covers, which is not run. A waived Target runs nothing at all, as before, and a whole-repo
  Target's gate — a sibling repo path, a GitHub clone — is bare `kc project test`, the repo's
  already. A root that declares no tests gates the root app's other
  components, touched or not, and each once: in a repo of one app, every component. A frontend phase
  in PilotApp (2026-10-19) also added a backend endpoint and its tests; the reviewer was told GREEN
  about the frontend suite alone and ran the backend's itself only because it noticed (AIWF-91). A
  root phase in KubeCoder (2026-11-03) changed Go code under `worker/` and gated green on root's own
  suite, though its plan said the worker would be gated (AIWF-154). Until 0.10.97 the deepest
  directory won outright, so in KubeCoder, whose `manual` runs from the repo root beside `root`, a
  worker phase's change to `controller/tests/` gated `manual` and never root's 5133 tests; in
  DockerImages, `architecture` validates every `*/architecture.yaml` from the root and lost
  `git-sync/architecture.yaml` to `git-sync` (AIWF-243).
- **The gate lints what it tests** — beside each `kc project test` the gate runs, it runs the same
  project's `kc project lint`, into the same log: `--project <c>` for the Target and every touched
  component; root's in two steps, `--project root` and then bare `kc project lint` where that ran
  nothing, decided apart from the test's; bare in a whole-repo sibling, and in a spec repo that
  carries a manifest, after the test. The bare lint ran every component's, so none is linted again:
  `gate_projects` records each one's as `covered`, neither red nor green. A lint takes minutes, so
  root's is one command where its tests are not. In a repo of several apps the bare lint would run
  the other apps' too, so root's second step there is `--project <c>` for each of the root app's
  other components, whether the gate tests it or not. Otherwise a component that is there only
  because root declares no tests has no lint of its own beside its test. A red lint is the gate's
  red and a fix round, like a red test. A lint that ran nothing (no lint statement) is skipped: it
  neither reds the gate nor makes a gate green whose tests ran nothing. A lint an `accept` ruling
  covers is not run ([run-loop.md](run-loop.md) § Driver rulings). PilotApp slices 008 (P10) and 020
  (P9) gated a frontend on Playwright alone, so its `pnpm check` — eslint, `tsc -b`, knip — waited
  for the full test run, while the plans said "tsc is green at this phase's gate."
- **The driver gates; the writer runs the tests its change touches.** No code-writer dispatch runs
  the phase gate. The first round, a fix phase's round and a gate-fix round each run the tests their
  change touches, the linter once, and hand back; each dispatch names the gate the driver runs after
  it, so that the writer knows what has to pass. A `done` verdict carries the round's handover: each
  behaviour it changed on purpose, with the plan line that asks for it, and each existing test it
  expects that change to break. The driver keeps it on the phase (`handovers`), for the test-fixer;
  a verdict with none, or one off its shape, is logged and never refused. Until the gate moved, the
  writer ran it itself, through a wrapper of the driver's whose green the driver took in place of
  its own, and its session sat out the gate's 3 to 12 minutes: in PilotApp's week of 2026-11-01 to
  11-08 those waits were 108 prompt-cache misses, which the chunked wait had already cut.
  What the move adds is a green detected with no model call, and a red measured before anyone edits
  it.

  **A project can have its gates run a selection of its tests** (`[phase_gate] selection` in
  `.aiworkflowrc`, off by default, AIWF-318), and the full suites once a slice, at the full test
  run. The switch is read from the phase's own tree, so a sibling repo's gate follows the sibling's
  file. Where it is on, each `kc project test` of the phase's gate runs with `DEV_CHANGED_FILES` and
  `DEV_NAMED_TESTS` beside its log, the paths of the diff the gate takes its components from and the
  tests the phase's code-writers named in their verdicts' optional `tests`, every round's
  ([project-contract.md](project-contract.md) § A selection at the phase gate). A `tests` that is no
  list of one-line names is logged and adds none; a verdict is never refused for it.

  What runs is the project's own choice: the driver reads neither a path nor a name. The lint beside
  the test runs as ever, and an earlier full green on the tree still stands for the test. The
  merge's re-gate selects as the phase's gate does; the gates after the full test run have a switch
  of their own. The phase merges on a selection's green, which is no green of the suite: it is never
  in `gate_greens`, so no later gate takes it, and the full test run has the suite whole. Over 22 of
  PilotApp's slices, 261 gate runs of both its suites, 23 minutes each under a lock every
  environment shares, found eight real reds. The price is attribution: a red the selection missed
  shows at the full test run, not at the phase that made it.

  **A red gate is measured first.** Each red banks a gate-fix round, before anyone edits. The driver
  runs what went red again on the phase's tree and on the merge base, the commit before the phase's
  work, and the two say whose the red is. It runs the tests that failed alone where the project
  lists them, and the red commands whole where it does not. The round's record is in `measurements`,
  with the sentences the test-fixer and the executor round read.

  The merge base runs in a linked worktree of its own under the scratch root, set up with `kc project
  setup` and removed after, its output and the setup's in the run's log. The phase's tree is never
  checked out to the base: a build the base's run made there outlived the checkout back, and
  PilotApp slice 072's test-fixer ran its preview-mode Playwright tests against the base's frontend
  (AIWF-283).

  **On the failing tests alone** (AIWF-314). Every `kc project test` of a phase gate runs with
  `DEV_FAILED_TESTS` naming a file beside the gate's log,
  `gate_r<N>_<component>_failed-tests.txt`, where a project that reads the variable lists each test
  that went red ([project-contract.md](project-contract.md)). A red one that listed any runs again
  with `DEV_RERUN_TESTS` naming that list, once on the tree and once on the merge base
  (`measure_r<N>_rerun_tree.log`, `measure_r<N>_rerun_base.log`), and lists its reds again. A name is
  one line, which the driver compares and never reads. Each test is placed by the two runs:

  - red on the base, `older`: older than the phase, however it went on the tree;
  - red on the tree and not on the base, `phase`: the phase's, a test the phase added among them;
  - red in neither, `suite_only`: red only in the whole suite. The test-fixer takes it as it takes
    any red: a test that passes alone makes no suite green.

  The command is placed where the first of `phase`, `suite_only` and `older` that any of its tests
  has is, so it is older than the phase only where every one of them is. These runs are no gate: they
  record no green in `gate_greens`, no green commit and no history row. Until then full runs measured
  every red, 16 to 25 minutes each in PilotApp and 133 minutes in one slice; 21 of 36 of them were
  over one flaky test, and in 5 the suite went red again on another test than the gate's, which two
  outcomes compared cannot tell.

  **By full runs**, where the failing tests cannot measure a red command, each reason logged and on
  the record (`full_runs`): a lint, which lists no tests, and the spec and migration checks; a gate
  run that left no list, or an empty one; more than 25 tests (`RERUN_TESTS_CAP`), a suite broken
  wholesale, whose tests repeated on one process outlast the suite; and a run of the list that timed
  out, left no list of its own or went red on none of the tests it was given. A merge base from
  before the project read the variables is one of those: it runs its suite whole and lists nothing.
  A command that one of its two runs fails goes to full runs for both, so that like is compared with
  like. The driver gates the tree again, which runs these commands alone (every green one stands from
  the red gate: *A green the driver ran*, below, and one placed on its failing tests stands red in
  it, not run), then runs each red `kc project` command once on the merge base, into
  `phases/P<id>/measure_r<N>_base.log`. The spec check and the migration check have no run there:
  what they check is the phase's diff, so their red is the phase's. Where the gate ran a selection,
  a full run is that selection again: the re-gate and the run on the base are given the red gate's
  own two files, never beside `DEV_RERUN_TESTS`, and the sentences say so. A worktree that cannot be added
  or set up, a component the base has not got, a missing tool, a service killed for memory or a tool
  container lost is no measurement (`not_run`, `unrunnable`, `oom_killed`), never an older red. The
  sentences say, for each of these commands, how many of its two runs on the tree went red, how it
  fared on the base, and whose red that makes it.

  **A test command's red on the base is `red` only where it is the gate's red too** (AIWF-340). The
  driver holds the base's whole run against what the runs on the tree show of their tests: the
  `DEV_FAILED_TESTS` list, which the base's run is asked for as well, and for a project that lists
  none what its runner prints, read as the suites' `test_counts` are (pytest, Playwright, vitest,
  `go test`, `node --test`). Three outcomes come of it that are not `red`:

  - `no_test_ran`: no sign that a test ran there, where the tree's runs have one. The run listed no
    red, and either its output counts no test of a component that went red on the tree, or it counts
    none and the list this project's runs leave is missing. It is no measurement.
  - `other_red`: it went red, and a test that went red on the gate did not there: a flaky test
    elsewhere in the suite, or a file that could not be collected. So it is where one of the two runs
    names its reds and the other ran its tests and names none, red on its coverage bar alone. The red
    is the phase's.
  - `unread`: it went red, and nothing tells the two reds apart. No run names a test, as where the
    project lists nothing and its runner's output is not one of those (Gradle's, `unittest`'s,
    `dotnet test`'s), or names no more than how many failed. What it is taken for is left to whoever
    asked. Here the exit code decides, as for a `red`: an older red, where the re-gate is green.

  Neither of the first two is an older red, so both go to the test-fixer. RecipeImportServer's
  `golden` suite reads a checkout beside its repo, which the base's worktree has not got, and exits
  before its first test.
  Slices 003 and 004 each had a close-out entry that called a new defect older than the phase for
  it.

  **A red gate run keeps what its failing tests left.** Every later run empties a component's
  `test-results/`: the measurement's runs on the tree, then the test-fixer's own. So right after a
  gate run's `kc project test` goes red, the re-gate's included, the driver copies what that run
  wrote there into `phases/P<id>/gate_r<N>_<component>_test-results/`, a bare `kc project test`
  every component's; a red run of the failing tests alone leaves its copy beside its own log the
  same way. The copy works as the full test run's does ([run-tail.md](run-tail.md) § Full test run):
  a failed test's folder first, under the same cap, in a folder that ignores itself. A copy that
  fails is logged and changes no outcome. The run on the merge base keeps no copy. The measurement's
  `copied` lists the copies, and both gate-fix dispatches name them.

  **A red the re-gate passes that is red on the base too is older than the phase.** The round ends
  there: no fixer runs, the re-gate's green is the phase's gate, and the close-out report gets an
  entry per suite, labelled as a red the full test run notes is ([run-tail.md](run-tail.md) § A red
  full test run), with a card request to make the suite deterministic, which names the failing tests
  where they were measured alone. A green on the base is the phase's red, a red the re-gate passed
  included: a red that passes once more is no measurement.

  Where every red command was placed `older` on its failing tests, the phase still has no green gate:
  the suite has not run whole since the red, and what stands behind a fail-fast command's first
  failing statement never ran. So in that case alone the driver then gates the tree again, the red
  commands whole. Green, the round ends as above; red, the red goes to the test-fixer, told that its
  tests are older than the phase.

  **Any other red goes to the test-fixer**, on Sonnet, in the phase's tree on its branch. Its
  dispatch carries the red commands and the gate's log, the measurement, with each failing test and
  its placement where they ran alone, the phase's own section of the plan, every code-writer round's
  handover, the phase's diff and the merge base it measures against. Where the driver ran a red
  command's list on the phase's tree and it measured (`lists`), which proves the project takes
  `DEV_RERUN_TESTS` there, the dispatch says how to run one the same way and names the driver's
  file. It runs the failing tests and never the gate: the driver gates after it. Its verdict is held
  against its commits. A `clean` that committed nothing is `issues` — a re-run to green is no fix —
  and so is a `clean` that left the tree dirty after the commit nudge, one that left the phase's
  branch (which is checked back out), and a session with no valid verdict. Whatever is not `clean`
  leaves no commit and no edit: the branch goes back to where the round found it (`taken_back` on
  its row), and what its verdict does not list as its own is put aside for the operator
  ([runner-state.md](runner-state.md) § What the driver takes out of a repo). A `clean` is gated
  again, and spends no
  executor round; an `issues` is the round's executor fix round, which reads the measurement and the
  fixer's summary; a `blocked` bails `blocked` with its summary, but on a red its gate passes
  (below). The fixer belongs to the gate: it is no step of Pilot's of its own, and only the executor
  round, at its own code step, gets a why. A stop in the measurement or the fixer is resumed by
  gating again and, on a red, measuring afresh (`gate_fix_open`): a fixer's session is never
  reattached, and what it left uncommitted is set aside under its own name.

  **A green gate on the resume does not settle a red that was measured before the stop** (the
  operator's ruling on AIWF-448). Where that gate began on the `tree` which the round measured, the red
  is a flake that was found, and the round goes on under its own number with whoever was next: the
  test-fixer, or the writer whose round it had handed the red to. Both are told what was measured and
  that the gate has passed since. So it is with a red that nothing placed, which is the test-fixer's
  without a stop too. A red that was measured as older than the phase gets its close-out entry instead,
  also where its re-gate was red: the resume's gate is then the green that was missing. An entry that
  the stop kept from being written is written on any tree. Otherwise the green gate is the phase's:
  after the tree changed, a rebase onto a moved base included; where the round has no measurement on
  record; and where none of the red commands ran green, as under a gate that the operator has waived
  since. PilotApp slice 115's new test failed in 1 of 5 runs. Pilot's halt stopped the run just before
  the test-fixer, the gate passed on the resume, and the slice went out with the test as it was.

  **A `blocked` on a red the gate passes stops nothing** (the operator's ruling on AIWF-335). What
  blocks a fixer there lies outside what the slice may change, a port of the test harness's or a defect
  that has its card, and the suite runs here all the same: PilotApp slice 080's P10 stopped for an hour
  on one. The measurement's re-gate is that pass, where it ran the red whole, and so is the gate of a
  resume that passed on that tree, whatever was red before it. Where the failing tests
  ran alone and none was red on the tree again, the gate runs once more, its red commands alone, since a
  pass of theirs is no green of the gate. Green, it is the phase's gate, and the phase goes on with an
  event in the close-out report: the red, what the fixer said and the logs. Red again in the
  re-gate, alone or in that last run, the run bails.

  **A green the driver ran is not run again on the same tree.** Every gate the driver runs, a
  phase's, the full test run and those after it, records each `kc project` command that went green
  or ran nothing with the content hash of the tree it ran on, in `state.json`'s `gate_greens`, and
  only where the tree is unchanged after the run. The full test run does so as each command ends, by the
  tree which that one began on. A phase gate's test over a selection is not
  recorded: it stands in the measurement's re-gate of that very gate, and nowhere else. Nor is one
  of a later gate's, which stands in a later run of that gate on the same tree. A later gate that
  finds a record of the same command on its tree takes it in place of running it, and a `test` also
  takes one across a change that runs nothing differently: Markdown files (`.md`), and Python files
  (`.py`) whose parsed tree (`ast.dump`) is the same on both sides, which is a change of comments
  and formatting alone. A `lint` or a `build` reads both (a docs build, a Markdown lint, a `#
  noqa`), so it takes one on the same tree only. A red is never recorded, so never taken; the spec
  check always runs. The row's `reused` maps each command taken to the run it came from. Slice 034's
  gate on its docs ran lint, build and test for 575 s over a diff of docs alone, minutes after the
  full test run had run them green.

  **A docstring is a change to the component that holds it, and to no other** (AIWF-313). It can be
  what a test reads (a PilotApp endpoint's docstring is its OpenAPI text, which a test holds to a
  committed copy), so where nothing but docstrings, Markdown, comments and formatting changed, the
  suite of each component holding a changed docstring runs, and the others' greens are taken; whose
  a file is, the gate maps as it maps a phase's diff (*The gate covers what the diff touches*,
  above). Slice 088's second full run, over two re-wrapped docstrings in the backend, ran every
  suite for 34 minutes.

  Each of these is still a change for every suite: a Python file added, deleted, changed in mode
  or not parsed by the driver's Python; and a comment in any other language, which would take a
  parser per language. Left out: a suite that reads Markdown files or comments, a fixture or a
  docs test, is not run again after a change to them alone.

  **At the tail, a gate runs only the components that changed** (AIWF-313): the wrap-up's,
  Delivery's and the fixes pass's, in the primary repo or a sibling. There every verb, `lint` and
  `build` too, takes a component's green across any change that touches none of its files, mapped as
  a phase gate maps its diff. A change of text alone (Markdown, Python comments and formatting)
  still counts for no `test`. A component's own green says nothing of what another component's
  change does to it. The full test run says that of the apps it is of: it runs every component of them
  on one tree, and never takes a green by this rule. So a green counts here from the last full test run
  of that repo on: one that run ran or took, or one a gate after it ran. A suite it left red is run
  again. An app it left out is not tested against the change. It has no green, and stays out until
  something of it changes. One that a merge left as it was counts from the last run that ran it, and what
  it takes is no green of the merged tree ([run-tail.md](run-tail.md) § The gates after the full test
  run). Where git no
  longer has the tree, and in a repo the full test run never took in, everything runs. A component
  whose files another repo holds goes by that repo's tree. A change that is no one component's counts
  for every component of the root app, which in a repo of one app is every component: one to the repo's
  `.kubecoder/project.yaml`, and one to a file no component takes. So does a file that `root` alone
  takes for a `test` where root declares none, as at a phase gate there: nothing else would test it. A
  `lint` or a `build` that reads such a file is not run again for it, and the push's build shows that
  red (AIWF-367). Left out: a suite that exercises another component, as PilotApp's Playwright suite
  boots its backend, is not run at the tail after a change to that component alone; PilotApp's CI runs
  it on the push. Before 0.10.160 the gate on the docs ran the bare verbs, and slice 082's ran the
  backend's suite in full after three commits to the frontend.
- **Merge** — straight after a green gate: no review stands between the gate and the merge, and the
  slice review reads the phase at the tail ([run-tail.md](run-tail.md) § Slice review). Worktree
  clean; a base that moved under the branch has the branch rebased onto it first, the diff proven
  unchanged and the record's head repointed — an unclean rebase or a changed diff bails `blocked`
  with the branch left as it is and the rebase handed to the operator, and the resume takes the
  rebased branch as the one it asked for (gate re-run; [runner-state.md](runner-state.md)); then
  gate green on HEAD (re-run if it moved, the rebase included; red cannot merge), ff-merge into the
  base branch, branch deleted, stamp. A shared target merges instead of rebasing, in its worktree
  ([run-loop.md](run-loop.md) § The plan is the queue).
- Executor terminals: `question` pauses the run for the operator (exit 4 — the answer lands in
  the plan's rulings section and the run resumes); `action` pauses it the same way, bailing
  `run_action`, on an act outside the run the phase waits on — a person running a step and
  pasting back its output, a Job Pilot runs through a work item — and what was pasted back lands
  where an answer does, so a stop the plan designed never goes through an error's diagnosis;
  `blocked` is an error bail.
