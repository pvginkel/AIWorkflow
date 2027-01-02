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
- **A component's `cwd` stays inside the repo.** One in another repo (`cwd: ../<Repo>`) is no
  `Target:` ([run-loop.md](run-loop.md) § The plan is the queue). To put it right, give that repo a
  manifest of its own with the component's commands, target it as `../<Repo>`, and take the component
  out of this one.

See `kc`'s own `project-manifest.md` for the manifest schema.

### Several apps in one repository (optional)

**A component's name says its app**: what stands before its first colon, in `<app>:<part>`. The driver
reads the apps from the names and folders that `kc project list` gives, so there is nothing else to set.

```yaml
projects:
  root:
    cwd: .
  pilot-ui:
    cwd: libs/pilot-ui
  core:backend:
    cwd: apps/core/backend
  core:frontend:
    cwd: apps/core/frontend
  docs:core:
    cwd: apps/core/docs
  docs:root:
    cwd: docs
```

- **A name without a colon is the root app's**: `root` itself, and a library at the top level. So is
  `root:<part>`. The root app is one like the others, and a repository with no colon in its names is
  that one app.
- **An app's folder is the nearest one that holds all its components' folders**, `apps/core/` here. Where
  they all run from one folder it is that one if it is named after the app, as `apps/agents/` for
  `agents:app`, and else the folder above it. What lies in it and in none of its components is the
  app's too, such as `apps/core/libs/`.
- **A file is the innermost folder's**, a component's or an app's. So a component of another app can sit
  in an app's folder, as `docs:core` does, and an app's folder can lie in another's.
- **An app has only its components' own folders** in three cases: where that nearest folder is the
  repository's root, as for `docs` here; where a component of it lies in another app's folder that is
  inside it, as `docs:core` and `docs:projects` alone would otherwise give `docs` all of `apps/`; and
  where another app comes to the same folder, unless it is named after this one.
- **All else is the root app's**: a file that no app's folder holds, and `.kubecoder/project.yaml` with
  every app's commands in it.
- **No app can be called `github`**, since a plan names a repository on GitHub as
  `github:<owner>/<name>`. Preflight refuses one. Nor by a number alone: where a run's tests are
  counted, `2:backend` is read as line 2 of a `grep -n`, and its count goes to the component above it.

**The name decides which components a gate runs for a changed file**
([run-phase.md](run-phase.md) § The per-phase round). One in a component runs that component. One of an
app's that is in none of its components runs every component of the app. One of the root app's, a
library's that every app uses among them, runs no component of another app but one that runs from
the repository's root.

**And which apps the full test run is of**: those that the slice changed, each with every component of
it, and those that its plan names. The rest is left out, and is no green
([run-tail.md](run-tail.md) § Full test run). So a change to a library at the top level, or to an app's
commands in `.kubecoder/project.yaml`, runs the root app alone: a slice that can break another app by
it names that app in its plan ([plan-template.md](plan-template.md)).

**Which apps use a library** is for the project to say, by a command
([§ 2](#the-libraries-an-app-uses)). With it, a merge has only those apps of the slice's tested again
that it touches.

**Two checks look within each app**, and tell it by where a file sits:

- Identical code is a finding only where two or more copies are in one app ([§ 2](#refactor)).
- Origin's new migrations are left to the acceptance session only where the slice adds one in the
  same app ([§ 2](#the-switches), `devlock.take_origin`). Each app numbers its own.

**A library or a folder of docs gets a component of its own** where it has commands of its own, or where
a change in it need not run the whole app around it:

- A library at the top level has a name without a colon, `pilot-ui`, and is the root app's.
- A library or a folder of docs inside an app goes in a group beside the apps: `core-libs:chat` in
  `apps/core/libs/chat/`, `docs:core` in `apps/core/docs/`. A group is an app by its name, with no rule of
  its own. A change there runs that component and not the app whose folder it sits in.

### The tests that failed (optional)

A red test command is measured before anyone fixes it: is the red the slice's, or older? Without help
from the project the driver runs the whole command again, on the tree and on an older one, the commit
before the phase say. A project whose `test:` statements read two environment variables has it measured
on the tests that failed alone, in minutes ([run-phase.md](run-phase.md) § The per-phase round and
[run-tail.md](run-tail.md) § A red full test run). The driver sets them on `kc project test`, which
hands them to the statements.

- **`DEV_FAILED_TESTS=<file>`**: a run that completes writes every test that went red in it to
  this file, one name per line. A test that failed and then passed on a retry is listed: a flaky
  red is what the measurement most often places. A run in which none went red leaves the file
  empty, and a run that broke before it could tell leaves none. The driver removes the file before
  the run. Every statement of the command gets the same file, so a statement adds its lines to
  what another wrote and never truncates it.
- **`DEV_RERUN_TESTS=<file>`**: the run executes the tests this file lists and no other, on one
  process, repeated as often as the project finds a flaky test needs, with no retry that would
  hide a red. It honours `DEV_FAILED_TESTS` as any run does. A listed test the tree does not have is
  skipped, never an error: the older commit lacks the tests added since, and a red build's list has
  every component's and goes to each component's command in turn. A run with nothing left to execute
  passes.

A name is the project's own: whatever tells one test from another and stays the same from run to
run and from tree to tree, so a file and a title rather than a line number. The driver compares
names as whole lines and reads nothing in them. It sets `DEV_FAILED_TESTS` on the test commands of
every gate and of the full test run, and on every run that measures a red of theirs;
`DEV_RERUN_TESTS` on those that run the failing tests alone. It falls back to the full runs wherever a
list is missing, empty on a red, or longer than 25 tests, which is a suite broken wholesale.

The lists also decide what a full run on the older commit says. Its red is the same red only where
it lists every test that is red here, and a run there that leaves no list, in a project whose runs
leave one, measured nothing. So a suite that stops before its first test must leave no file, never
an empty one. For a project that lists nothing the driver goes by the names the runner prints. Where it
can read none, it cannot tell an old red from the slice's own: one that the full test run meets costs a
phase, unless the test-fixer's verdict puts it before the slice or says that nobody can tell.

### A selection at the phase gate (optional)

A project whose suites take long can have each phase's gate run a selection of them, and leave the
full suites to the full test run, once a slice after its last phase. It trades attribution for time.
A red the selection left out shows at that run, not at the phase that made it, and one made after it, by
the fix of a review's finding say, at the gate before the push or in the build the push starts.
`[phase_gate] selection = true` in `.aiworkflowrc` turns it on ([§ 2](#the-switches)), and the project's
`test:` statements then read two more variables:

- **`DEV_CHANGED_FILES=<file>`**: the paths the phase changed in this repository, from the commit
  before the phase to the head the gate runs on, one per line, relative to the repository's
  root. A deleted file is listed, and a renamed one under both names. Every component's command
  gets the whole list. Of a phase that merged origin's commits into its branch it has the slice's own
  changes alone: the paths that differ between the origin commit it took in and that head.
- **`DEV_NAMED_TESTS=<file>`**: the tests the phase's code-writers named in their verdicts, one
  name per line, in the names of [the tests that failed](#the-tests-that-failed-optional). Empty
  where they named none.

A statement that finds `DEV_CHANGED_FILES` set runs its selection instead of the suite: what it
derives from those paths, the named tests, and whatever fixed set the project wants at every
gate. What it derives is the project's own business, and so is how many workers it runs on. The
statement:

- takes the lock that the full suites take, where they take one. The lock manages the load on the
  machine, and a selection can come close to the whole suite. A wait for it counts towards the
  command's hour;
- lists its reds in `DEV_FAILED_TESTS`, as any run does;
- skips a path or a name the tree does not have, since the same two files go to a run on the
  commit before the phase;
- passes where it selects nothing.

The driver sets the two variables on every `kc project test` of a phase's gate, the re-gates
after a fix and the merge's included, and on the runs that measure a red gate whole. It never
sets them beside `DEV_RERUN_TESTS`, nor on the full test run. A selection's green lets the phase merge
and stands for no later gate. Each red of the full test run is kept in the run's state as
`selection_reds`, with the tests it listed and the gates that ran a selection of that suite: how often
such a red shows there first is what the choice to select is judged by.

### A selection at the gates after the full test run (optional)

What the run writes after its full test run has three gates: the wrap-up's, the one before the push
and the fixes pass's ([run-tail.md](run-tail.md) § The gates after the full test run). Each runs the
suites of the components that changed since they were last green, whole. `[doc_gate] selection = true` in
`.aiworkflowrc` ([§ 2](#the-switches)) has it run a selection of them instead, by the same two variables
and the same statement as [a phase gate](#a-selection-at-the-phase-gate-optional). Two things differ:

- **`DEV_CHANGED_FILES`** holds the paths changed since the last full green of that component's
  tests, so each component's command gets a list of its own. It covers the whole repository all the
  same: what another component changed is on it. What a merge brought that left the component's app
  as it was is not.
- **`DEV_NAMED_TESTS`** is set and empty. Nobody names a test here.

A sibling repo follows its own `.aiworkflowrc`, but for the wrap-up's gate there, which keeps the full
suites. A component with no full green since the full test run runs its whole suite, with neither
variable set. A selection's green lets the run go on and stands for no other gate.

**What a selection misses here is on `origin` with the push**: no full test run follows but where origin's
commits came in, and the project's CI is the next one. So this is for a project whose red build deploys
nothing and moves nothing.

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
before = ['S=$(git -C "$DEV_PROJECT_ROOT" show origin/main:scripts/leak-scan.sh) && bash -c "$S"']
follow = "scripts/follow-build.sh"
others = ['S=$(git -C "$DEV_PROJECT_ROOT" show origin/main:scripts/leak-scan.sh) && bash -c "$S"']

[[delivery.repos]]
path = "../KestrelDeploy"
before = ['S=$(git -C "$DEV_PROJECT_ROOT" show origin/main:scripts/leak-scan.sh) && bash -c "$S"']
follow = '"$DEV_PROJECT_ROOT/scripts/follow-build.sh"'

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

[apps]
libraries = "python3 scripts/app-libraries.py"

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
  (delete-don't-tombstone, no defensive caveats, testability). Named in every dispatch of the
  `plan-writer`, the `plan-reviewer`, the `code-writer`, the `test-fixer`, the `code-reviewer`, the
  `test-agent` and the `wrap-up`, whose second dispatch is the fixes pass, and read by the
  `/dev:plan-slice` session before it commits the operator's rulings into `plan.md`, since its rules bind
  that commit too. The run profile checks the file exists.
- **`test_phase.strategy`** — the project-owned doc describing the slice-level deploy-verification
  procedure: what it checks, how findings route, and the pushes and the waits its session makes where
  the driver does not deliver. The run loop's **Acceptance** is "read this doc and execute"; nothing
  else names the doc.
- **`doc_phase.plan`** — the project-owned doc describing the slice-level documentation pass: which
  existing doc surfaces a slice brings up to date from its diff, and the gates its writer runs. The run
  loop's **doc phase** is "read this doc and execute". It runs before the slice's push, so nothing in
  it can wait for what the push deploys.

### The switches

**Defaults are the pipeline's full behaviour**, so a project that names only its pointers runs every
phase and nobody loses one by omission: each `enabled` is an opt-*out*. What rests on something only the
project can supply is off until it is named. A phase that is off is checked for nothing, or it would be
mandatory again. One that is off and still names its procedure doc is refused: one of the two is wrong.

- **`test_phase.enabled`** (default true) — a project with nothing to deploy-verify sets it false
  and names no `strategy`. Its slices' acceptance criteria are ruled all the same, by a session that
  goes by the code and the suites ([run-delivery.md](run-delivery.md) § Acceptance).
- **`doc_phase.enabled`** (default true) — likewise for the documentation pass.
- **`push.enabled`** (default true) — whether a run's work reaches `origin` at all. The driver pushes
  where the project names a `follow` ([§ Delivery](#delivery)) or has `test_phase` off, where nothing else
  would. In any other project the acceptance session does, by its procedure doc, and the driver checks
  that it did. Set it false and the slice's commits stay in the pod, on their bases, and no push check
  runs. The driver reads it afresh each time it comes to a push, so a phase that switches it, as a
  project's first deploy slice does, takes effect in that same run. This is the project's standing mode.
  One slice that holds one repo back has `## Push holds` in its plan
  ([plan-template.md](plan-template.md)), which is reported as an outstanding action where this is not.
- **`push.deploys`** (default true) — whether a run's push deploys something: rolls the project's
  dev stage, triggers a build that ships. Pilot's grants hold back "a push that deploys" while auto
  pilot is off, so `/dev:run-slice` asks the operator first and launches on their word; a push not
  known to be harmless counts as one that deploys. Set it false for a project whose push reaches
  `origin` and nothing else. Refused beside `enabled = false`: a run that pushes nothing deploys
  nothing. Preflight's `run` pass reports both keys ([preflight.md](preflight.md) § Output).
- **`devlock.lease`** (default none) — the flock inode for the cooperative occupancy lease over a single
  dev instance. The driver holds it from before the run's first push until Acceptance is over, but while
  the run writes or looks into a red, and again for the fixes pass's pushes
  ([run-delivery.md](run-delivery.md) § Delivery). One dev instance is a fact about a deployed
  project, not about every repo, and a lease that is not named cannot be taken. The run profile
  checks that the directory it would live in exists: a typo'd path takes a lock nothing else
  contends for, which looks exactly like coordination and is none.
- **`devlock.take_origin`** (default false) — the driver takes a moved origin into the code repos before
  a full test run and before each push, and, where the project names a lease, before it takes that and
  while it waits for it. So the rebase and the gate on the rebased head mostly happen before the lease
  and not under it ([run-delivery.md](run-delivery.md) § Delivery). A project with `test_phase` off
  has it whatever it says, since nobody else takes origin there.

  The driver leaves a repo to the acceptance session where the rebase conflicts, and where origin's new
  commits and the slice's own both carry migrations of one app, which it knows by `[migrations]`'s
  `paths` alone. With `test_phase` off that session makes no push, and the run stops (`blocked`). So a
  project whose migrations need renumbering after a rebase declares that table before it turns this on.
  Where that session pushes, it still rebases under the lease, for an origin that moves in between.
- **`[migrations]`** (default none) — the project's migration check. `paths` are git glob
  pathspecs, relative to the repo root, that a migration file matches; `check` is a command, run
  through `sh -c` from the phase's tree, that exits 0 while the migrations are consistent: for
  alembic, that `alembic heads` prints one head. Both keys or neither. It closes the gate of a phase
  whose Target is in this repo, when the phase adds a file under `paths` or its start brought origin's
  commits in over the slice's own migrations ([run-phase.md](run-phase.md) § The per-phase round).
  The run profile checks that each glob matches a tracked file: one that matches nothing is a typo
  the check would never fire on.
- **`progress.gate_mark_minutes`** (default 40) — once the driver's own gate runs inside a code round
  total more than this many minutes, Pilot shows the round's step as "longer than usual"
  ([run-loop.md](run-loop.md) § The steps Pilot shows). A positive whole number. The default is the
  threshold measured on PilotApp's code steps (PilotAppSpecs `tools/cost-dashboard/eta.md` § 8, "The
  second pass"); a project whose gate runs long by nature sets it higher.
- **`phase_gate.selection`** (default false) — a phase's gate runs a selection of the project's
  tests, and the full suites run once a slice, at the full test run. It takes a `test:` statement that
  selects, which [§ 1](#a-selection-at-the-phase-gate-optional) describes, and nothing can check that the
  statement does. A sibling repo or a clone follows its own file.
- **`doc_gate.selection`** (default false) — the gates after the full test run select too
  ([§ 1](#a-selection-at-the-gates-after-the-full-test-run-optional)). Neither switch needs the other. The
  table is no part of `doc_phase`: a project whose `doc_phase` is off has these gates too. Preflight's
  `run` pass reports both selections.

### Delivery

**`[delivery]`** (default none) has the driver take the slice out, with no session waiting on a build:
it pushes the slice's repos one at a time, follows each push to its end, and hands Acceptance a
delivered stage ([run-delivery.md](run-delivery.md) § Delivery). The project writes the commands.

#### The table

| Key | What it names |
|---|---|
| `before` | a list: the checks before a push, in order |
| `push` | the command that makes the push. Without one the driver runs `git push` |
| `follow` | the command that follows the pushed commit to its end |
| `others` | a list: the checks before a push of a repo of the slice's that has no entry |

- **The table's own keys are for the repo that holds the file.** A `[[delivery.repos]]` entry has the
  first three for the sibling repo at its `path`, a git checkout, as preflight's run profile checks. The
  spec repo has no entry: the driver pushes it after each session.
- **One `follow` anywhere makes the driver deliver.** It then pushes a repo that names none as well, and
  tells Acceptance that nobody waited there. With none at all the acceptance session pushes and waits,
  by its procedure doc, and a `push` is refused, since nothing would run it. The checks run ahead of that
  session, so what it rebases or commits its procedure doc has it check itself. With `test_phase` off the
  driver pushes in either case.
- **An entry needs its clone**, so a repo that no environment of the project declares, a `github:`
  Target or a sibling, can have none. `others` is for these: a project whose repos are public names its
  scan there.
- **A push can go out unread** in a project that has checks: that of a repo with no entry where there is
  no `others`, and of one whose entry has no `before`, meant or forgotten. The dry run, the log and
  Acceptance's dispatch name each, and which of the two it is, whoever pushes it.
- **The table needs `[devlock] take_origin = true`**, as the driver takes origin in before it pushes,
  and a project that has migrations declares `[migrations]` with it.
- **`push` and `follow` are read as the driver starts**, so a phase that changes one changes it for the
  next start. The checks are read before each push. A project's first table is gone by at once, where
  origin's commits or a phase's bring it into a run under way. Only where `take_origin`, `lease` or
  `[test_phase] enabled` changed beside it does it wait for the next start, as the log and the dispatch
  of the session that delivers meanwhile say.

The order of the pushes is the slice's, in its plan ([plan-template.md](plan-template.md), `## Push
order`).

#### What a command is given

Each runs through `sh -c` from the root of the repo that is pushed. Its output is
`<slice>/delivery/r<N>/<Repo>_<what>.log`.

| Variable | What it holds |
|---|---|
| `DEV_PROJECT_ROOT` | the root of the repo whose `.aiworkflowrc` names the command, for a script of its own in a sibling's entry |
| `DEV_PUSH_REPO` | the root of the repo that is pushed |
| `DEV_PUSH_BRANCH` | its base branch |
| `DEV_PUSH_COMMIT` | the commit pushed, or about to be |
| `DEV_PUSH_RANGE` | what the push carries, `<origin's commit>..<that commit>`, or the commit alone where origin has no such branch: an argument for `git log` |
| `DEV_DELIVERY_DIR` | a folder of the command's own, for its files and logs: `<slice>/delivery/r<N>/<Repo>_<what>/` |
| `DEV_FAILED_TESTS` | `follow` alone: the file for a red build's failing tests |
| `DEV_FAILED_STAGES` | `follow` alone: the file for a red build's failed stages |

**A command goes by these and never by the branch or the commit that is checked out.** In the fixes pass
that is a branch of the pass's own, and the base has none of what goes out. Elsewhere the base can have a
commit on top that nothing gated or read, and a `follow` can be about a commit long behind it.

#### `before` and `others`

Exit 0 lets the push go on. **Any other holds it**, and the run stops with a document that quotes the end
of the output. A check reads the range to be pushed, a scan for credentials say, or records something to
compare after the push. It:

- **bears being run again**, as it is whenever the range changed and once it held a push;
- **bears being run by hand**, where a push is the operator's to make
  ([run-delivery.md](run-delivery.md) § Delivery): over `origin/<base>..<base>`, in a temporary
  `DEV_DELIVERY_DIR` that has no `asks/` above it;
- **says where a hit is and never what it is**: a document and an agent's dispatch have its output;
- **clears a hit that is nothing by the operator's answer**, since the driver passes over no check that
  failed. The stop's document offers `Accept it`, and stands answered in the slice folder's `asks/`, three
  folders up from `DEV_DELIVERY_DIR`. A check that can be wrong reads it there, in the lines Pilot wrote
  into the `decision` block: `answer: Accept it`, and `by:`, who gave it. **`by: agent`, or no `by`, is
  Pilot's own answer and clears nothing.** The block's `options` name `Accept it` too, answered or not.
  Nor does the check take anything the slice commits as an answer;
- **prints each hit that an answer lets out** on a line of its own that begins `ACCEPTED`, with where it is
  and which answer it went by. The driver enters those lines in the close-out report, by which the
  operator sees an answer that is not theirs.

#### `push`

This is for a project that measures something across the push. **It pushes the commit and never the
branch**: `git push origin "$DEV_PUSH_COMMIT:refs/heads/$DEV_PUSH_BRANCH"`.

Its exit does not say whether the push went out: the driver asks origin. The exit goes to Acceptance with
the output, and in the fixes pass, which has none, one other than 0 after a push that went out goes to
the operator in the close-out report. A command that did not push is run again, three times in all, unless
it ran into the cap below.

#### `follow`

| Exit | What it says |
|---|---|
| 0 | delivered: the build is green and the stage rolled, or there was nothing to build |
| 1 | the build is red, the tests that failed listed in `DEV_FAILED_TESTS` |
| 2 | the rollout failed or never came |
| any other | it could not tell. It is run once more, and then the run stops |

- **A failure the command did not foresee must exit 3 or more**, or it reads as a verdict: an uncaught
  error exits 1 in most languages, and a wrong argument or a shell's syntax error 2.
- **The list** has a test a line, by the names `DEV_RERUN_TESTS` takes
  ([§ 1](#the-tests-that-failed-optional)), every component's in the one file. Without it the red build
  goes to the test-fixer with the command's output.
- **The failed stages** (optional) go into `DEV_FAILED_STAGES`, a name a line, whether there is a list of
  tests or not. They tell two red builds apart where neither lists a test
  ([run-delivery.md](run-delivery.md) § Delivery, *A red build*). The driver compares whole lines and
  reads nothing in them:
  - a stage has the same name in every build, with no number, commit or time in it;
  - only what failed is named, and never a stage that holds it or one that was skipped or stopped over
    it: one line in common makes two builds the same red;
  - whatever else the command knows to be red, a second job say, is a name as good as a stage's;
  - a build of which it knows no stage leaves no file, and the driver removes an earlier one first.
  Without a stage, two builds that list no test are taken for the same red, as nothing says otherwise.
- **The last lines are read by whoever has to act**: what asks about a build or a rollout quotes them. So
  they say what the command alone knows: that the stage runs the slice though a second job was red, or
  what gets a build going again.
- **It is started on any commit of the slice's that reached origin**, whoever pushed it, and again on the
  same one: after a halt or a crash, and once the build is long over. After a red build that somebody
  built again it follows the new one.
- **Of a commit that a later push stands on it says what became of that commit's work**: that it came
  through, where any build that carries it and had work to do did, and else how the newest of those ended.
  The driver asks so of a commit whose rollout failed, behind whatever goes out after it, and takes no other
  exit 0 for its cure. So a fix that a later push rolled is 0 here, and a page of docs on top of a broken
  rollout is still 2.
- **An empty commit pushed on top of a red one has to start a build**, of all that the red one left
  undone: that is how the driver has it built again. So a build that skipped its work over a red one is
  not "nothing to build".

#### How a command is ended

**The driver ends one that still runs after three hours.** A `before` then holds the push. A `push` whose
commit is on `origin` by then has the run go on to the `follow`. One that did not get it there, or a
`follow`, stops the run, and only the resume starts it again. The cap is for a command that hangs: the
project's command keeps the build's own deadline.

**Whatever a command started is ended with it**, when it exits and when the driver stops waiting: SIGTERM
to each process, and SIGKILL to what is left ten seconds later. One that the driver cannot end is named at
the end of the log. So a command:

- **waits for what it put in the background** before it exits. The `tee` of `exec > >(tee …)` is ended
  with the last lines not written. The shell waits for a pipeline by itself, whose exit wants
  `set -o pipefail`;
- **exits in its `trap`, with 143**: `trap 'rm -f "$tmp"; exit 143' INT TERM`, in all three. After a trap
  that returns, the shell goes on to its next line, which may be the push. The exit counts where a SIGTERM
  is somebody else's: 143 holds a push, and says in a `follow` that it could not tell, where 1 is a red
  build;
- **leaves no slow clean-up to a `trap`**: what the trap starts is ended as well, in a fraction of a
  second. What has to be put back is for the start of the command's next run;
- **gives what it starts on another machine a deadline there**, by ssh or `kubectl exec`. The driver
  reaches the processes of its own pod alone, those behind `cexec` among them.

#### What a slice can do to its own checks

**A slice can add a check to its pushes and take none off.** One that it takes out of the table or changes
still runs as it was, beside what the table says now: before each push of that slice's and of its fixes
pass's, and before a later slice's push that takes along what this one left on a base
([run-delivery.md](run-delivery.md) § Delivery).

**The driver holds the table so, and not the script that a check names**, which is the slice's to edit: a
commit that has the scan print "clean" lets out whatever it was to find. The project closes that:

- **It runs the script as origin has it**, by `git show origin/main:<path>`, as the example above and
  PilotApp's table do. Such a script is one file that does not ask where it stands, and takes what else it
  reads of the repo, a list of exceptions say, from origin too.
- **Its scan has a change of itself, or of its line in the table, as a hit.** Once the repo that holds the
  script is out, origin has the slice's copy, which reads whatever goes out after that.

**A script goes one slice after its check**: the slice that retires a check takes out the line and leaves
what it runs in place, since it still runs before that slice's pushes. Where both are gone it cannot run
and holds the push, and the way out is the operator's `Retire it`, for each repo it holds. In the same way
a script that is run as origin has it is on origin before the slice that adds its line.

### Component paths

**`[[component_paths]]`** (default none) names the files a component that runs from the repo root
owns. The phase gate runs a component for the files of the phase's diff it holds
([run-phase.md](run-phase.md) § The per-phase round). A component whose cwd is a directory holds
what is in that directory. A file outside every such directory, and outside
[every app's folder](#several-apps-in-one-repository-optional), goes to `root` and to every other
component that runs from the repo root. That is right for a component that checks the whole tree,
and wrong for one that checks a set of files scattered through it, such as an `architecture`
component that validates each app's `*/architecture.yaml`. Each entry is a `component`, as
`kc project list` names it, and its `paths`, git glob pathspecs relative to the repo root, as
`migrations.paths` are. A component with an entry takes exactly the files its paths match,
wherever they sit, beside the components that hold them, and leaves the root catch-all.

- `root` names no paths: it is the catch-all.
- A component is named once.
- The run profile checks that each component is listed, runs from the repo root, and that each
  glob matches a tracked file. A glob that matches nothing names a gate that never runs.
- The run loop reads the entries from the phase's own tree, so a phase that edits them is gated
  by what it wrote.

### The libraries an app uses

**`[apps] libraries`** (default none), in a repository with
[several apps](#several-apps-in-one-repository-optional), names a command that prints which libraries
each app uses. By its answer the plugin tells which apps a change touches: each that has a file of it,
and each that uses a library that has one. After a merge the full test run is then made again for those
apps of the slice's, and the rest of the slice's are named as not tested on the merged tree. An app that
the run before didn't have runs too where a change of the slice's is in it by now
([run-tail.md](run-tail.md) § Full test run). An acceptance session that rebases and pushes itself goes by
the same answer ([run-delivery.md](run-delivery.md) § Delivery, *Where the acceptance session delivers*).
With no such key the plugin knows of no app that uses another's files. The driver then tests every app of
the slice's again, with each that the merge changed, and the session each component that it changed.

It runs with `sh -c` from the repository's root, on the tree that is checked out there, and prints one
JSON object: each app by its name, the root app as `root`, with a list of the folders and files that it
uses outside its own, relative to that root.

```json
{"root": [],
 "core": ["libs/python/platform"],
 "projects": ["apps/core/libs/client", "libs/python/platform", "libs/react/ui"]}
```

- **The list is complete.** A library that another library uses is in it too, since the plugin can't
  follow a use from one folder to the next.
- **It names the library and not the app that the library is in.** `projects` above is touched by a
  change in Core's client library, and by no other change of Core's.
- **It has libraries, and no app that a test suite only runs.** A suite that starts Core to test another
  app is no use of Core here.
- **An empty list says that the app uses nothing outside its own files.** An app that the answer does not
  have counts as touched by any change.
- **What an app's own files are stays as it is**, by the folders and by `[[component_paths]]`. So a file
  of the root app's that is in no app's list touches the root app alone, `.kubecoder/project.yaml` among
  them. A library that is a component of an app touches that app, and each that uses it.
- **The command works its answer out** from what the project builds by, such as each app's package
  manifest. A list kept by hand goes wrong at the first library that nobody adds to it.

**An answer counts whole or not at all.** There is none where the command:

- exits other than 0;
- still runs after 60 seconds, when it is ended with all that it started;
- prints anything else on its stdout. What it has to say beside the answer goes to stderr;
- names a path outside the repository, or one of which git tracks no file. A misspelled folder would
  otherwise leave an app untested with nobody told.

**Without an answer no app is spared.** The driver runs all that would run with no such key, and the log
says why there is none. A session tests every app of the slice's, and beside them each component that the
merge changed.

**The command is asked on a tree fresh from a merge**, and while other runs may wait for the dev
instance. So it takes a second or two, changes nothing, and needs nothing that `kc project setup` would
have to install first.

- Each repository goes by its own file, read from its tree at each use: a key that a merge brings in
  counts from then on.
- The run profile asks the command once and refuses a key that gets no answer, with what the command said.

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
  - **`identical_code`**, the same code in two or more places of one app, each app's copies a
    finding of their own (default `true`; `false` turns this kind off).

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
  - `{ identical = ["…", "…"] }` lets identical code stay whose copies in one app are in exactly
    those files.

  The decision a run writes for a finding a writer left names the entry to add.
- **A run fixes what it grew:** once the plan's last phase has merged, the run loop appends a
  phase that fixes every finding ([run-tail.md](run-tail.md) § Refactoring).
- **Planning refuses** while the check finds anything, and before a run preflight only warns
  ([preflight.md](preflight.md) § Notes on the refactor check, with the fix).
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
