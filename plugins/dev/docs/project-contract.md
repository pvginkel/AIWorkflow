# The project contract — what a repo must provide to use the pipeline

The pipeline is generic and portable; each project describes **itself**. A repo becomes usable
by the pipeline when it provides the three things below. Nothing here is a template you copy — it is
a small set of facts the pipeline reads. The first two, read via `kc` and one config file, are
**enforced by preflight** (`${CLAUDE_PLUGIN_ROOT}/tools/preflight.py`; see
[`preflight.md`](preflight.md)), and a new repo self-onboards from preflight's error text; the
third is the host's.

## 1. `.kubecoder/project.yaml` — the component manifest

Present and valid, so `kc project list --output=json` returns the repo's components (each with a
`name`, an effective `cwd`, and a description) in file order. This is the single source of the
**project set** and each component's working directory — the pipeline never hardcodes them and never
parses the YAML itself; only `kc` reads it. The manifest also declares the **curated automation**
(`kc project build|test|lint --project <name>`) the dev agents run for a deterministic green signal.

- **Absent or malformed** → preflight (plan/run) bails.
- A phase's `Target:` in `plan.md` must name one of these component names (or a sibling repo
  path, or `github:<owner>/<repo>` — see [run-loop.md](run-loop.md)).
- **A component's `cwd` stays inside the repo.** One in a sibling (`cwd: ../<Repo>`) is no `Target:`,
  since the run loop branches, reviews and pushes the repo that lists it, and preflight warns of it.
  The sibling gets a manifest of its own, with those commands, and a phase targets `../<Repo>`
  ([run-loop.md](run-loop.md) § The plan is the queue).

See `kc`'s own `project-manifest.md` for the manifest schema.

### The tests that failed (optional)

A red phase gate is measured before anyone fixes it: is the red the phase's, or older? Without
help from the project the driver answers with two more full runs of the red command, on the
phase's tree and on the commit before the phase. A project whose `test:` statements read two
environment variables has the red measured on the tests that failed alone, in minutes
([run-loop.md](run-loop.md) § The per-phase round). A red `test` row of the loop-tail sweep is
run again the same way: its failing tests alone first, and where one of them goes red again, on
the commit before the slice too (§ After the last phase). The driver sets them on
`kc project test`, which hands them to the statements; a project that reads neither loses nothing.

- **`DEV_FAILED_TESTS=<file>`**: a run that completes writes every test that went red in it to
  this file, one name per line. A test that failed and then passed on a retry is listed: a flaky
  red is what the measurement most often places. A run in which none went red leaves the file
  empty, and a run that broke before it could tell leaves none. The driver removes the file before
  the run. Every statement of the command gets the same file, so a statement adds its lines to
  what another wrote and never truncates it.
- **`DEV_RERUN_TESTS=<file>`**: the run executes the tests this file lists and no other, on one
  process, repeated as often as the project finds a flaky test needs, with no retry that would
  hide a red. It honours `DEV_FAILED_TESTS` as any run does. A listed test the tree does not
  have is skipped, never an error: the commit before the phase, or before the slice, has no test
  added since. A run with nothing left to execute passes. Nor is one of another component's an
  error: the tests of a red build come in one list, which each component's command is given in turn
  ([§ Delivery](#delivery)).

A name is the project's own: whatever tells one test from another and stays the same from run to
run and from tree to tree, so a file and a title rather than a line number. The driver compares
names as whole lines and reads nothing in them. It sets `DEV_FAILED_TESTS` on the test commands
of a phase gate, of the sweep, of a wrap-up's gate, of the gate before the push and of
[a doc gate that selects](#a-selection-at-the-doc-gate-optional),
and on every run that measures a red of any of them, on the tree and on the commit it is compared
with; `DEV_RERUN_TESTS` on those of them that run the failing tests alone. It falls back to the full
runs wherever a list is missing, empty on a red, or longer than 25 tests, which is a suite broken
wholesale.

The lists also decide what a full run on the older commit says. Its red is the same red only where
it lists every test the gate listed, and a run there that leaves no list, in a project whose runs
leave one, measured nothing. So a suite that stops before its first test must leave no file, never
an empty one. For a project that lists nothing the driver goes by what the runner prints, where it
can read it ([run-loop.md](run-loop.md) § The per-phase round). Where it reads no name either, it
cannot tell an old red from the slice's own: one the full test run meets costs a phase, unless the
test-fixer's verdict puts it before the slice or says that nobody can tell.

### A selection at the phase gate (optional)

A project whose suites take long can have each phase's gate run a selection of them, and leave the
full suites to the full test run, once a slice after its last phase. It trades attribution for time:
a red the selection did not run shows at that run, not at the phase that made it; one that a phase
after that run makes, the fix of a review's finding, shows at the gate before the push or in the
build the push starts. `[phase_gate] selection = true` in `.aiworkflowrc` turns it on
([§ 2](#the-switches)), and the project's `test:` statements then read two more variables:

- **`DEV_CHANGED_FILES=<file>`**: the paths the phase changed in this repository, from the commit
  before the phase to the head the gate runs on, one per line, relative to the repository's
  root. A deleted file is listed, and a renamed one under both names. Every component's command
  gets the whole list. For a phase that merged origin's commits into its branch, they are the paths
  that differ between the origin commit it took in and that head: the slice's own changes, none of
  what origin's commits changed.
- **`DEV_NAMED_TESTS=<file>`**: the tests the phase's code-writers named in their verdicts, one
  name per line, in the names of [the tests that failed](#the-tests-that-failed-optional). Empty
  where they named none.

A statement that finds `DEV_CHANGED_FILES` set runs its selection instead of the suite: what it
derives from those paths, the named tests, and whatever fixed set the project wants at every
gate. What it derives is the project's own business, and so is how many workers it runs on: the
driver reads neither a path nor a name. The statement:

- takes the lock that the full suites take, where they take one. The lock manages the load on the
  machine, and a selection can come close to the whole suite. A wait for it counts towards the
  command's hour;
- lists its reds in `DEV_FAILED_TESTS`, as any run does;
- skips a path or a name the tree does not have, since the same two files go to a run on the
  commit before the phase;
- passes where it selects nothing.

The driver sets the two variables on every `kc project test` of a phase's gate, the re-gates
after a fix and the merge's included, and on the runs that measure a red gate whole. It never
sets them beside `DEV_RERUN_TESTS`, which is a run of the listed tests and nothing else, nor on
the sweep or a wrap-up's gate in another repository, which stay the full suites; the doc gate has
[a switch of its own](#a-selection-at-the-doc-gate-optional). A selection's green
lets the phase merge and stands for no later gate. Each red of the sweep is kept in the run's
state as `selection_reds`, with the tests it listed and the gates that ran a selection of that
suite: how often such a red shows first at the sweep is what the choice to select is judged by.

### A selection at the doc gate (optional)

The doc gate runs the suites of the components that the wrap-up's commits touched and, before a push of
the run's or the fixes pass's, of those that changed since they were last green, each of them whole. `[doc_gate] selection = true` in `.aiworkflowrc`
([§ 2](#the-switches)) has it run a selection of them instead, by the same two variables and the
same statement as [a phase gate](#a-selection-at-the-phase-gate-optional). Two things differ:

- **`DEV_CHANGED_FILES`** holds the paths changed since the last full green of that component's
  tests, so each component's command gets a list of its own. It covers the whole repository all the
  same: what another component changed is on it.
- **`DEV_NAMED_TESTS`** is set and empty. Nobody names a test here.

A sibling repo follows its own `.aiworkflowrc`. A component with no full green since the run's last
sweep runs its whole suite, with neither variable set. Everything else is as at a phase gate: what the statement does with the two files, the
runs that measure a red, and a green that lets the landing go on and stands for no other gate.

**No sweep follows the doc gate.** What its selection misses is on `origin` with the push, and
the project's CI is the next full run. So this is for a project whose red build deploys nothing and
moves nothing.

## 2. `.aiworkflowrc` — everything else the pipeline reads

TOML at the repo root. One file carries every fact about the project the pipeline needs: where its
slices live, which procedure docs its phases execute, which phases it runs at all. The schema of
record is [`project_config.py`](../tools/project_config.py); a repo that has none gets the minimal
file, its four pointers, printed back at it by preflight.

```toml
spec_repo = "../KestrelSpecs"
design_philosophy = "docs/conventions/change-discipline.md"

[test_phase]
strategy = "docs/operations/slice-test-plan.md"

[doc_phase]
plan = "docs/operations/slice-doc-plan.md"

[devlock]
lease = "scripts/.devlock.lock"
take_origin = true

[push]
enabled = true
deploys = true

[delivery]
before = ["scripts/leak-scan.sh"]
follow = "scripts/follow-build.sh"
others = ["$DEV_PROJECT_ROOT/scripts/leak-scan.sh"]

[[delivery.repos]]
path = "../KestrelDeploy"
follow = "$DEV_PROJECT_ROOT/scripts/follow-build.sh"

[progress]
gate_mark_minutes = 40

[phase_gate]
selection = true

[doc_gate]
selection = true

[migrations]
paths = ["backend/app/migrations/versions/*.py"]
check = "cd backend && test \"$(uv run alembic heads | wc -l)\" -eq 1"

[[component_paths]]
component = "architecture"
paths = ["*/architecture.yaml"]

[[file_classes]]
class = "generated"
paths = ["backend/openapi-cache/**"]

[refactor]
max_lines = 1000
paths = ["**/*.py", "**/*.ts", "**/*.md"]
exclude = ["backend/alembic/**"]
spec_paths = ["design/database.md", "design/database/**/*.md"]
qlty = true
allow = [{ path = "backend/app/keys.py", function = "dispatch" }]
```

Paths are absolute or relative to the repo root, except the two keys whose subject is the spec
repo, which are relative to it: `devlock.lease`, because the lease is shared by every code repo
contending for the same dev instance, and `refactor.spec_paths`, because the spec repo has no
`.aiworkflowrc` of its own. Unknown keys are refused rather than ignored: `enable = false`
silently running the phase the project meant to switch off is the failure this file exists to
prevent.

- **`spec_repo`** — where slices and each run's `state.json`/`log.txt` live (the separate
  spec/planning repo). `triage` and `plan-slice` cannot allocate or plan a slice with nowhere to
  write it, so all three profiles require it and check the path is a directory.
- **`design_philosophy`** — the project's change-discipline / design-philosophy doc
  (delete-don't-tombstone, no defensive caveats, testability). Named in every `code-writer`,
  `code-reviewer`, `plan-writer` and `plan-reviewer` dispatch, and read by the `/dev:plan-slice`
  session before it commits the operator's rulings into `plan.md`, since its rules bind that commit
  too. Run profile checks the file exists.
- **`test_phase.strategy`** — the project-owned doc describing the slice-level deploy-verification
  procedure (what it checks, how findings route, and the pushes and the waits its session makes where
  the driver does not deliver). The run loop's **test phase** is
  "read this doc and execute"; nothing else names the doc.
- **`doc_phase.plan`** — the project-owned doc describing the slice-level documentation pass (which
  existing doc surfaces a slice brings up to date from its diff, and the gates its writer runs). It
  runs before the slice's push, so nothing in it can wait for what the push deploys.
  The run loop's **doc phase** is "read this doc and execute".

### The switches

**Defaults are the pipeline's full behaviour**, so a project that names only its pointers runs
every phase and nobody loses one by omission. Each switch is an opt-*out*:

- **`test_phase.enabled`** (default true) — a project with nothing to deploy-verify sets it false
  and names no `strategy`. Its slices' acceptance criteria are ruled all the same, by a session that
  goes by the code and the suites ([run-loop.md](run-loop.md) § After the last phase). A phase that is
  off and still names its procedure doc is refused: one of the two is wrong.
- **`doc_phase.enabled`** (default true) — likewise for the documentation pass.
- **`push.enabled`** (default true) — whether a run's work reaches `origin` at all. The driver pushes
  where the project names a command that follows a build ([§ Delivery](#delivery)), and in a project
  with no test phase, where nothing else would: every merge of the run is a local fast-forward
  into the base, primary repo and siblings alike. In any other, the test phase's procedure doc pushes
  and the driver checks it happened. Set it false and the slice's commits stay in the pod,
  and no push check runs. The driver reads it afresh at its
  push point — the push check or its own push — so a phase that switches it,
  as a project's first deploy slice does, takes effect in that same run. This is the project's
  standing mode; a single slice holding a single repo is [`plan.md`'s `## Push holds`](run-loop.md)
  instead, which is reported as an outstanding action where this is not.
- **`push.deploys`** (default true) — whether a run's push deploys something: rolls the project's
  dev stage, triggers a build that ships. Pilot's grants hold back "a push that deploys" while auto
  pilot is off, so `/dev:run-slice` asks the operator first and launches on their word; a push not
  known to be harmless counts as one that deploys. Set it false for a project whose push reaches
  `origin` and nothing else. Refused beside `enabled = false`: a run that pushes nothing deploys
  nothing. Preflight's `run` pass reports both keys ([preflight.md](preflight.md) § Output).
- **`devlock.lease`** — the flock inode for the cooperative occupancy lease over a single dev
  instance, held from before the run's first push until the test phase is over, but while a phase its
  findings became is written, and again while the fixes pass pushes and follows what it pushed
  ([run-loop.md](run-loop.md)). This one defaults
  **off**: one dev instance is a fact about a deployed project, not about every repo, and a lease
  that is not named cannot be taken. Run profile checks the directory it would live in exists — a
  typo'd path takes a lock nothing else contends for, which looks exactly like coordination and is
  none.
- **`devlock.take_origin`** (default off) — the driver takes a
  moved origin into the code repos before a full test run and before each push, and, where the project
  names a lease, before it takes that and while it waits for it, so the rebase and the gate on the
  rebased head mostly happen before the lease and not
  under it ([run-loop.md](run-loop.md) § After the last phase, *Origin before the push*). A
  [`[delivery]`](#delivery) table needs it on. A project with no test phase has it whatever it says,
  since nobody else takes origin there. Where the test phase's session pushes, its own rebase
  under the lease stays, for an origin that moves in between. The driver leaves a repo to that
  session where the rebase conflicts, and where origin's new commits and the slice's own both
  carry migrations, which it knows by `[migrations]`'s `paths` alone. So a project whose
  migrations need renumbering after a rebase declares that table before it turns this on.

- **`[migrations]`** (default off) — the project's migration check. `paths` are git glob
  pathspecs, relative to the repo root, that a migration file matches; `check` is a command, run
  through `sh -c` from the phase's tree, that exits 0 while the migrations are consistent — for
  alembic, that `alembic heads` prints one head. Both keys or neither. The run loop closes a
  phase's gate with it, for a phase whose Target is in this repo, when the phase adds a file
  under `paths` or its start brought origin's commits in over the slice's own migrations
  ([run-loop.md](run-loop.md) § The per-phase round); a red is taken like any red gate. The
  run profile checks each glob matches a tracked file: one that matches nothing is a typo the
  check would never fire on. The pipeline names no migration tool; the command is the project's.

- **`progress.gate_mark_minutes`** (default 40) — when a code round's step is published to Pilot
  as marked, the workflow saying it is in trouble, which Pilot shows as "longer than usual": once
  the driver's own gate runs inside that round total more than this many minutes, the run on it
  still going counted as it goes ([run-loop.md](run-loop.md) § The steps Pilot shows). A positive
  whole number. The default is the threshold measured on PilotApp's code steps (PilotAppSpecs
  `tools/cost-dashboard/eta.md` § 8, "The second pass"); a project whose gate runs long by nature
  sets it higher.

- **`phase_gate.selection`** (default false) — a phase's gate runs a selection of the project's
  tests, and the full suites run once a slice, at the full test run. This one defaults **off**:
  it takes a `test:` statement that selects, which [§ 1](#a-selection-at-the-phase-gate-optional)
  describes, and nothing can check that the statement does. Preflight's `run` pass reports the
  key where it is on. A sibling repo or a clone follows its own file.

- **`doc_gate.selection`** (default false) — the doc gate runs a selection too
  ([§ 1](#a-selection-at-the-doc-gate-optional)). It needs `phase_gate.selection` no more than that
  one needs it: each names one gate, and the statement they share reads the same two variables at
  both. The table is no part of `doc_phase`: the gate is the wrap-up's and the one before a push, and a project whose `doc_phase` is off has it too. Preflight
  reports it as it does the other.

A phase that is off is not checked for anything: preflight requires a procedure doc only for a
phase that runs, or an optional phase would be mandatory again.

### Delivery

**`[delivery]`** (default none) has the driver take the slice out, with no session waiting on a build:
it pushes each repo of the slice once, follows what the push started to its end, and hands the test
phase a delivered stage ([run-loop.md](run-loop.md) § After the last phase, *Delivery*). The table
names the project's commands for the repo that holds the file, and each `[[delivery.repos]]` those
for the sibling repo at its `path`, which has no table of its own:

- **`before`**, a list: the checks run before a push, in order. Exit 0 lets the push go on. Any other
  exit holds it, and the run stops with the check's output for the operator. A check reads the range
  to be pushed, a scan for credentials say, or records something to compare after the push. It runs
  again whenever that range changed, so it can run more than once in a round. The output it prints
  reaches a document and an agent's dispatch, so a scan says where a hit is and never what it is.
  The driver passes over no check that failed, so **a hit that is nothing is the check's to clear, by
  the operator's answer**: the stop's document offers `Accept it`, quotes the end of the output, and
  stands answered in the slice folder's `asks/`, three folders up from `DEV_DELIVERY_DIR`
  (`<slice>/delivery/r<N>/<name>`). A check that can be wrong reads it there, and takes nothing the
  slice commits as an answer. Each hit that an answer lets out it prints on a line of its own that
  begins `ACCEPTED`, with where the hit is and which answer it went by, and never what it is: the driver
  enters those lines in the close-out report, by which the operator sees an answer that is not theirs.
  Where the test phase's session delivers, the checks run before it starts: what it rebases or commits
  after that, its procedure doc has it check itself.
- **`push`**: a wrapper that makes the push itself, for a project that measures something across it.
  Without one the driver runs `git push`. **It pushes the commit `DEV_PUSH_COMMIT` to `DEV_PUSH_BRANCH`,
  and never the branch**, `git push origin "$DEV_PUSH_COMMIT:refs/heads/$DEV_PUSH_BRANCH"`: in the fixes
  pass the base has none of what goes out, and anywhere else somebody may have committed on it since the
  commit was gated and read. The driver asks origin whether the commit arrived and does
  not go by the wrapper's exit, which goes to the test phase with its output. The fixes pass has no test
  phase, so there an exit other than 0 after a push that went out goes to the operator, in the close-out
  report. A wrapper that did not push is run again, three times in all, unless it ran into the cap below.
- **`follow`**: the command that follows the pushed commit to its end. Its exit says how that was:
  - **0**, delivered: the build is green and the stage rolled, or there was nothing to build;
  - **1**, the build is red, the tests that failed listed in `DEV_FAILED_TESTS`;
  - **2**, the rollout failed or never came;
  - **any other**, it could not tell. It is run once more, and then the run stops.

  **So a failure the command did not foresee must exit 3 or more**, or it reads as a verdict: an
  uncaught error exits 1 in most languages, and a wrong argument or a shell's syntax error 2.

  **Its last lines are read by whoever has to act on it.** The question on a red build quotes the end of
  what it printed, and so does a stop on one that could not tell. So they say what the command alone
  knows: that the stage runs the slice though a second job was red, or what gets a build going again.

  It must bear being started again on the same commit, after a halt or a crash, and once the build is
  long over. After a red build somebody built again it follows the new one. It is started on any commit
  of the slice's that reached origin, also one that the operator or a session pushed.

  **Asked about a commit that a later push stands on, it says what became of that commit's work**: how the
  newest build that carries it and had work to do ended. The driver asks so of a commit whose rollout
  failed, behind whatever goes out after it, and takes no other command's exit 0 for its cure. So a fix
  that a later push rolled is exit 0 here, and a page of docs pushed on top of a broken rollout is still
  2.

  The driver has a red commit built again by an empty commit that it pushes on top. So a push of one
  has to start a build, of all that the red one left undone, and a build that skipped its work over a
  red one is not "nothing to build".

**`others`**, a list beside the table's own keys, is the checks before a push of a repo of the slice's that
has no entry, held to what `before` is. An entry needs its clone, so a repo that no environment of the
project declares, a `github:` Target or a sibling, can have none, and a project whose repos are public
names its scan here. In a project with `before` checks and no `others` such a push goes out with none. An
entry with no `before` says that its repo needs none, and the driver cannot tell it from one where the check
was forgotten. So in a project that has checks the dry run, the log and the test phase's dispatch name
every repo that goes out with none, whoever pushes it, and which of the two it is.

One `follow` anywhere in the table makes the driver deliver. It then pushes a repo that names none as
well, and tells the test phase that nobody waited there. With no `follow` at all, the test phase's
session pushes and waits, by its procedure doc, and the `before` checks still run. A `push` with no
`follow` is refused in a project that runs a test phase, since nothing would run it. The table needs
`[devlock] take_origin = true`, as the driver takes origin in before it pushes, and a project that
has migrations declares `[migrations]` with it. The spec repo has no entry: the driver pushes it after
each session.

Each command runs through `sh -c` from the root of the repo that is pushed, with `DEV_PUSH_COMMIT` checked
out. In the fixes pass that is on a branch of the pass's own, so a command goes by these variables and never
by the branch that is checked out:

| Variable | What it holds |
|---|---|
| `DEV_PROJECT_ROOT` | the root of the repo whose `.aiworkflowrc` names the command, for a script of its own in a sibling's entry |
| `DEV_PUSH_REPO` | the root of the repo that is pushed |
| `DEV_PUSH_BRANCH` | its base branch |
| `DEV_PUSH_COMMIT` | the commit pushed, or about to be |
| `DEV_PUSH_RANGE` | what the push carries, `<origin's commit>..<that commit>`, or the commit alone where origin has no such branch: an argument for `git log` |
| `DEV_DELIVERY_DIR` | a folder of the command's own for this run, for its files and logs |
| `DEV_FAILED_TESTS` | `follow` alone: the file for a red build's failing tests, one a line, by the names the project's test commands take in `DEV_RERUN_TESTS` ([§ 1](#the-tests-that-failed-optional)), every component's in the one file. Without it the red build goes to the test-fixer with the build's output |

What a command prints is `<slice>/delivery/r<N>/<Repo>_<what>.log`. One still running after three
hours is ended. A `before` then holds the push, as at any exit but 0. A `push` whose commit is on
`origin` by then has the run go on to the `follow`. A `push` that did not get it there, or a `follow`,
stops the run, and only the resume starts it again. The cap is for a command that hangs, so the project's
command keeps the build's own deadline.

**Whatever a command started is ended with it**, when it exits and when the driver stops waiting for it:
SIGTERM to each process, and SIGKILL to what is left ten seconds later. One that the driver cannot end is
named at the end of the command's log. So a command:

- **waits for what it put in the background** before it exits. The `tee` of `exec > >(tee …)` is ended
  with the last lines not written. The shell waits for a pipeline by itself, whose exit wants
  `set -o pipefail`;
- **exits in its `trap`**, as in `trap 'rm -f "$tmp"; exit 1' INT TERM`. After a trap that returns, the
  shell goes on to its next line, which may be the push;
- **leaves no slow clean-up to a `trap`**: what the trap starts is ended as well, in a fraction of a
  second. What has to be put back is for the start of the command's next run;
- **gives what it starts on another machine a deadline there**, by ssh or `kubectl exec`. The driver
  reaches the processes of its own pod alone, those behind `cexec` among them.

The table is read once, as the driver starts, unlike `push.enabled`: a phase that changes a `push` or a
`follow` changes it for the next start. **A project's first table is gone by at once**: where the file
named none as the driver started and has one since, by origin's commits or a phase's, Delivery takes it
up, and the log says so. Only where `take_origin`, `lease` or `[test_phase] enabled` came to be another
beside it does it wait for the next start, and the log and the dispatch of the session that delivers
meanwhile say that. A `before` or an `others` that a slice takes out or changes still
runs as it was before each push of that slice's and of its fixes pass's, beside what the table says now
([run-loop.md](run-loop.md) § After the last phase, *Delivery*), and before a later slice's push that takes
along what this one left on a base. So a slice that retires a check on purpose
leaves what the check runs in place, for the slice after it to remove. Where it is gone too, the push is
held, and the operator can answer `Retire it`, for each repo it holds. The run profile of preflight checks that each `path`
is a git checkout.

The order of the pushes is the slice's, in its plan ([plan-template.md](plan-template.md), `## Push
order`).

### Component paths

**`[[component_paths]]`** (default none) names the files a component that runs from the repo root
owns. The phase gate runs a component for the files of the phase's diff it holds
([run-loop.md](run-loop.md) § The per-phase round). A component whose cwd is a directory holds
what is in that directory. A file outside every such directory goes to `root` and to every other
component that runs from the repo root. That is right for a component that checks the whole tree,
and wrong for one that checks a set of files scattered through it, such as an `architecture`
component that validates each app's `*/architecture.yaml`. Each entry is a `component`, as
`kc project list` names it, and its `paths`, git glob pathspecs relative to the repo root, as
`migrations.paths` are. A component with an entry takes exactly the files its paths match,
wherever they sit, beside the component whose directory holds them, and leaves the root
catch-all.

- `root` names no paths: it is the catch-all.
- A component is named once.
- The run profile checks that each component is listed, runs from the repo root, and that each
  glob matches a tracked file. A glob that matches nothing names a gate that never runs.
- The run loop reads the entries from the phase's own tree, so a phase that edits them is gated
  by what it wrote.

### File classes

**`[[file_classes]]`** (default none) — the project's own rules for the class of a file in its
repository, for the dashboard's labeller, which classes every file the dashboard holds as one of
`code`, `test`, `docs`, `spec`, `generated` or `record`. Each rule is a `class` and its `paths`,
one or more patterns. A pattern matches the repository-relative path with `/` separators: `*`
matches within one segment, `**` any number of segments, and a pattern with no `/` matches the
basename anywhere. The rules are tried in the file's order and the first that matches wins; a
project's rules go ahead of the labeller's starting list. A rule's shape is checked here, its
patterns only by the labeller. The labeller reads no checkout, so the plan loop and the run loop
copy the rules into the run records at their start ([runner-state.md](runner-state.md) § The run
records), and a changed rule reaches it with the next plan or run.

### Refactor

**`[refactor]`** (default none) holds a project's files to a line limit, in the repo and in its
spec repo, and with `qlty = true` its source to two bars of qlty, the code-quality CLI. What the
check finds over any of them is a finding, and every kind of finding is treated alike.

- **`max_lines`**, a positive whole number, is the limit. **`paths`** name the files held to it,
  and **`exclude`** takes files out of them: git glob pathspecs relative to the repo root, as
  `migrations.paths` are. `max_lines` and `paths` are required.
- **`spec_paths`** name the spec repo's pages held to the same limit, relative to the spec repo.
- **What counts** is the physical lines of every tracked file that matches. A file
  `[[file_classes]]` classes as `generated` is left out; those rules are the code repo's, so they
  class none of the spec repo's pages.
- **`qlty = true`** (default `false`) adds two kinds of finding in the repo, which qlty measures:
  - a function at or over **`function_complexity`**, qlty's cognitive complexity (default 35);
  - **`identical_code`**, the same code in two or more places (default `true`; `false` turns
    this kind off).

  They read source only. qlty leaves out the tests that **`test_patterns`** name, qlty globs
  (default `["**/tests/**", "**/*.test.*", "**/*.spec.*"]`). The check leaves out the
  migrations' paths, what `[[file_classes]]` classes as `generated`, and every untracked file.
  `paths`, `exclude` and the spec repo are the line limit's alone. Every other smell of qlty is
  off, and no linter runs through it.
- **The plugin manages qlty, and a project keeps no `.qlty/`.** Before each count the check
  writes qlty's rule set as `.qlty/qlty.toml` at the repo root and keeps `.qlty/` out of git
  through `.git/info/exclude`. Where git tracks a `.qlty/`, the check cannot count.
- **qlty comes with KubeCoder's dev image,** and the check runs it from the PATH. The project
  selects nothing for it. No version is pinned or checked: qlty floats with the image, at its
  latest release. Where `qlty` is not on the PATH, or qlty cannot run, the check cannot count,
  and preflight fails ([preflight.md](preflight.md) § Notes on the refactor check).
- **`allow`** lets a finding of qlty's stay, since qlty has no exception for one function. It is
  the check's own filter over qlty's findings, a list of entries of two shapes:
  - `{ path = "…", function = "…" }` lets a function stay whole, keyed by its file and its name.
    qlty gives a method's name without its class, so two methods of one name in one file share
    an entry.
  - `{ identical = ["…", "…"] }` lets identical code stay whose copies are in exactly those
    files.

  The decision a run writes for a finding a writer left names the entry to add.
- **A run fixes what it grew:** once the plan's last phase has merged, the run loop appends a
  phase that fixes every finding ([run-loop.md](run-loop.md) § After the last phase).
- **Planning refuses** while the check finds anything. The fix is `/dev:refactor`, or a plain
  commit where all it finds is one or two functions over the complexity bar. Before a run,
  preflight only warns ([preflight.md](preflight.md) § Notes on the refactor check).
- With no table, nothing is held to a bar and nothing changes.

## 3. Host conventions (`~/.claude/CLAUDE.md`)

The skills speak about the **issue tracker** and **notifications** in the workflow's own
vocabulary, never a concrete tool's. A **card** is one tracker item, cited by its id as the
tracker writes it. Each project owns its cards, and how the tracker tells one project's cards from
another's is the host's. A project has an **intake queue**, and a **pre-filtered** state its
triage takes its batch from, where a card meant for a slice goes — routed there by the host's
own intake as it files the card, or moved there by the operator; the operator has an **action
queue**.
A card is **closed** with one of three dispositions — **resolved** (the work happened),
**absorbed** (folded into a slice, under whose card it then hangs) or **rejected** (ruled out,
invalid, a duplicate) — or **deferred**, which parks it open. One **slice card** per slice advances
**triaged → planned → in progress → delivered → done**: a run ends at *delivered*, merged, and
its continuation moves it to *done* once it has carried out the close-out's answers, the
operator's review of the slice ([pilot.md](pilot.md) § Cards).
The tracker holds no triage verdict. The concrete wiring — which tracker, what realises
each of those roles, states and dispositions, how a project is named there, the notification command
— is environment-specific and lives in the host's own instructions: its `~/.claude/CLAUDE.md`, or a
skill the host ships. The workflow neither ships nor duplicates it, and nothing in it loads a host
skill: a skill that touches the tracker says to load the convention before its first tracker call.

## Keeping `CLAUDE.md` disciplined

Every dev session loads it, every turn, so its size is carried in the context of every agent the
pipeline spawns, on every turn:

- **State every fact once.** A rule that belongs in a `docs/` topic doc goes there, with a pointer —
  not inline *and* in the doc. Two copies drift, and agents reading different copies behave
  differently.
- **Two strikes, one screen.** Per Anthropic's guidance, `CLAUDE.md` grows only when the same issue
  has bitten twice, and never exceeds ~one screen (~80–100 lines). When it is full and something new
  must go in, something old moves out — usually demoted to a `docs/` topic doc (read on demand
  instead of every turn), not deleted.
- **Nothing the pipeline reads by machine lives here.** That is what `.aiworkflowrc` is for; a fact
  in both files is a fact that will disagree with itself.

Onboarding a repo is when the trim is cheapest to make.

## What a good root `CLAUDE.md` contains

A `CLAUDE.md` that serves the pipeline well describes the project so a fresh dev session lands
oriented — it is for the reader, human or agent, where `.aiworkflowrc` is for the driver. A rough
shape (prose, not a template):

- **One-paragraph overview** — what the project is and its high-level shape (the components map to
  `kc project list`).
- **Repo structure** — one line per component and where the spec repo lives; the commit-early rule
  for the spec repo (it is a separate git repo).
- **Design philosophy** — the non-negotiable cross-component rules (`.aiworkflowrc`'s
  `design_philosophy` points at the fuller doc; a short summary here is fine).
- Pointers to the per-component `docs/` a dev agent reads (code style, conventions), and to the
  project's decision index if it keeps one.

Each component may also carry its own `CLAUDE.md` and `docs/`; a phase's plan section points the
executor at what its Target's docs require (dispatches run at the repo root — see
[agent-dispatch.md](agent-dispatch.md)).
