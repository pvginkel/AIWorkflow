# The run loop — the Markdown plan is the queue, the driver is its bookkeeper

`${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py` drives a slice end to end from one operator-legible phased
plan (`<slice>/plan.md`). It owns the whole flow, from the first phase to the ruling on every
criterion, and stops only on an **error** (exit 3), an **operator question** (exit 4) and Pilot's
**halt** (exit 7). The `/dev:run-slice` session that launches it is a stage of Pilot's
([pilot.md](pilot.md)): it waits on the run inside its turn, registers what the run asks and the
close-out, carries the answers back, and never drives. What the loop records is
[runner-state.md](runner-state.md); session mechanics and models are
[agent-dispatch.md](agent-dispatch.md); the plan's authoring is [plan-loop.md](plan-loop.md); where
every agent puts what the loop will not act on is [close-out.md](close-out.md).

This page has the plan as the queue, the driver's rulings, the close-out report, the steps Pilot
shows and the protocol every step keeps. The steps themselves are on three more:

| Page | What it has |
|---|---|
| [run-phase.md](run-phase.md) | a phase's round: its branch, its writer, the gate and what a red there goes through, the merge |
| [run-tail.md](run-tail.md) | the steps after the last phase, up to what goes out: Refactoring, the full test run and its reds, the slice review, the wrap-up, the docs, and the gates after the full test run |
| [run-delivery.md](run-delivery.md) | Delivery, Acceptance, the generation bar on the phases its findings append, and the fixes pass |

```
while phase := next_unfinished_phase(plan.md):   # re-parsed every iteration, document order
    executor session → gate → merge → driver stamps ✅ DONE
refactoring         → once: what is over the [refactor] bars gets a split phase per Target, loop again
full test run       → the driver runs lint+build+test per component, of several apps in one repo those
                      of the apps the slice changed; a red goes to the test-fixer or becomes a red
                      phase, loop again; a run that holds none stands
slice review        → every phase no review read; funded findings become fix phases, loop again
wrap-up             → once: the close-out report reconciled and worked, its fixes gated and merged
doc phase           → one writer, from the slice's diff; again for a phase that merges after it
delivery            → the driver: what the report still owes, the gate over what was written since the
                      full run, the project's checks, origin, the devlock; then a repo at a time pushed
                      and its build followed to its end; a red goes the full run's way, loop again
acceptance          → one session rules every criterion on what was delivered, and makes the push itself
                      where the driver cannot; blocking findings become phases, loop again
```

Once the close-out is answered, a command of its own makes the fixes the operator ruled for
([run-delivery.md](run-delivery.md) § The fixes pass).

## The plan is the queue

Phases are `### P<id> — <title>` headings, id free-form `[A-Za-z0-9]+` — `P3a` inserts between
`P3` and `P4`. **Document order is authoritative; ids are labels.** Each phase opens with a
one-line **`Target:`** naming where it lands — a `kc project list` component, or a sibling repo
path (`../SiblingRepo`) — from which the driver roots its git operations (branch, merge,
dirty-checks in that repo) and picks the gate, each test beside its lint
([run-phase.md](run-phase.md) § The per-phase round): `kc project test --project <name>` for a
component, `root` included, run from the root of the repo that lists it, and the same for every
other component the phase's diff touches ([run-phase.md](run-phase.md) § The per-phase round); `kc
project test` from the sibling's own root when it carries a manifest, looked for at gate time in the
phase's own tree, so the phase that adds the manifest is gated by it; no deterministic gate
otherwise (the slice review is told that repo's state is unverified). **The spec repo always has
one**: the plugin's own spec check, `python3 <tools>/spec_check.py --base <merge-base> <the phase's
worktree>`, then `kc project test` there when the spec repo carries a manifest of its own — where a
project's own rules for its spec repo go. The check reads only what the phase changed since its
merge base, and lists every whitespace error, conflict marker, ragged Markdown table, unclosed code
fence and unparseable JSON file in it, one `path:line: what` each; a table, a fence or a JSON file
that was already broken at the base and that the phase did not touch is not its red. Either command
red is the gate's red. Spec repos had no manifest, script or CI, so every doc writer wrote a
throwaway check and the driver's re-run had nothing to run (AnsibleSpecs, 2026-10-10). The driver
gates neither the wrap-up's nor the doc phase's commits in the spec repo: neither cuts a branch
there. The doc-writer runs the check itself, over its own files ([run-tail.md](run-tail.md) § Doc
phase). **`Target: root` is the repo as a whole**: its gate is `--project root` first, and when that
ran nothing — kc's exit 3, a root that declares no `test:` — every other component's own, as the
full test run has them, or in a repo of several apps those of the root app's other components alone
([run-phase.md](run-phase.md) § The per-phase round). Root's own `test:` is what a manifest's author
made the whole-repo gate (KubeCoder's `root` is the uv workspace; the Go and TypeScript components
are disjoint suites, and running every one there would run them all for a Python-only phase), and a
root without one (FieldnotesApp, on purpose — its CI runner would run both suites again) was never
gated at all; either way no suite runs twice. Each component's is a command with an hour of its own
(`GATE_TIMEOUT`), so a re-gate and the run on the merge base take the red ones alone. Until 0.10.187
one bare `kc project test` ran them all under one hour, and PilotApp slice 091's P7 ran past it.
Every dispatch that names a `kc project … --project <component>` gate says that exit 3 is kc's
"nothing ran", not red — the component declares no statement for the verb — and the agent says what
it checked instead. A component is the invoking repo's first. A name it lacks resolves in the one
sibling repo whose `kc project list` has it (read lazily, only for such a name), and several owners
ask for the repo path; the environment's repos sit side by side, the layout `../` Targets already
assume. The component set is re-read at every plan parse, so a component a phase registers —
declared by a `Creates:` line under its `Target:` ([plan-template.md](plan-template.md)) — is a
valid target from the moment the creating phase merges, and may be named before that on the
declaration's word. A declared name that another repo already has fails the dry run
(plan-template.md, the rule after `Creates:`). The run's own plan check, before every phase, goes on
where the name is the invoking repo's by the time the phase runs: that repo has the component, or a
phase that runs first creates it there. Elsewhere it stops on the plan as it does for a Target that
does not resolve, before the phase lands in a sibling: one case is a creating phase that merged and
never registered the component, whose name a sibling has.

**A component whose files another repo holds is no Target**: one whose `cwd` resolves outside the
repo that lists it, as RecipeImportServer's `client` had `../RecipeImportClient`. The phase would be
branched, reviewed and pushed in the repo that lists it. The dry run and the run's own plan check
refuse it, in this repo's manifest or a sibling's, as a Target and as a repo of `## Push holds` or
`## Push order`. The way out is a manifest in the repo that holds the files
([project-contract.md](project-contract.md) § 1). A ruling may still name it, since the full test
run has rows of it.

Until a project has done that, **such a component runs with the commits of the repo that holds its
files** (`held_elsewhere.py`), whichever repo of the run lists it and whether or not the other has a
manifest:

- a green of it stands on that repo's tree, under the manifest its command is from, and not on the
  tree of the repo that lists it. In a full test run of RecipeImportServer's the client's green was
  taken though the client had moved a whole phase;
- the full test run's record has that repo's commit beside the others', and each row of the component
  says `held`. A run made for commits in that repo alone, origin's among them, runs the component by
  itself, or in a repo with several apps its whole app where that was left out before. Where the project
  says which libraries its apps use, [run-tail.md](run-tail.md) § Full test run has what runs;
- so do Delivery's gate, in a round of some repos, and the fixes pass's;
- its red is a phase on the repo that holds the files. No test-fixer takes it, whose tree would be the
  other repo's, and no run on an earlier commit places it: a worktree of the repo that lists it has
  none of the files.

**A sibling path config.yaml declares but the pod has not cloned is not a plan problem.** A repo
added to `.kubecoder/config.yaml` while the environment runs is cloned at the next pod start, and
until then its Target does not resolve. When `kc env describe` lists the path among the declared
repos, the driver stops with `target_not_cloned`, an error, not an operator question, and nudges no
session to fix a plan that is fine. The details give the fix: `kc env restart`, or a clone at the
declared path plus `kc project setup` there, then `--resume`. When `kc env describe` does not
answer, the Target is reported as one that does not resolve, as before.

**`Target: github:<owner>/<repo>` names a repo the environment does not check out.** A sibling
path must exist under `/work`, and putting it there took a `repos:` entry in the project's
`.kubecoder/config.yaml` — the repo in every environment of the project for one slice's sake.
KubeCoder puts a task's repo in `/work/scratch/<repo>`, so the driver clones it there, hard-coded,
and from then on it is a sibling path: branched, merged and pushed in that clone, gated by `kc
project test` from its root when it carries a manifest, and set up at run start like every Target
repo (§ Protocol invariants, *The loop sets up its Target repos*). The first resolution in a
process clones it, or adopts a clone already there: origin must be that repo, and a dirty clone, a
detached HEAD, a `phase/` branch, no upstream or commits ahead of origin are refused; otherwise it
is fetched and fast-forwarded. A clone the run has already recorded as one of its repos (a resume
over its own merged phases) is only checked, never synced. Every resolution calls the one helper
(`tools/github_target.py`) — the phase, the dry run (which is where planning clones it), the plan
loop's held-repo name — and preflight's sync covers the clones it made
([preflight.md](preflight.md) § Notes on the sync). Refused outright, before any clone: a repo
some checkout under `/work` already has as its origin — the environment's own, named `../Repo`
instead. A `github:` repo without a manifest has no gate, and its phase needs a `gate` line under
`## Driver rulings` ([plan-template.md](plan-template.md)): without one the dry run lists a plan
problem and the run refuses the phase. A phase that declares that it adds the manifest
(`Creates:`) needs no ruling. The check moves to its gate, where a clone that still has no
manifest is the same plan problem. The first phase a run resolves on a clone enters it in the
close-out report as an event; at the run's end the driver removes the clone when its tree is
clean, it holds no stash and every commit on its branches is on a remote, and says so under the
event — otherwise it says what it found there and leaves it. A fixes pass that comes after
clones a removed one again ([run-delivery.md](run-delivery.md) § The fixes pass).

**A shared repo is never branched in place.** A repo kc marks `shared` (`kc env describe
--output=json`, `repos[].shared` — one clone mounted into every environment of the project; the
spec repo, in every onboarded project) is one working tree every session in every environment
commits into: the loops and the sessions they dispatch, the operator's triage, the plan-slice
and run-slice sessions, the operator by hand. So a phase whose `Target:` resolves to
one — or to the spec repo, whether kc marks it shared or not: that tree holds the slice folder
the run writes into, and the spec repo is a legal `Target:` (a slice whose whole deliverable is
the wire contracts names it) — works in a **linked worktree** of that repo,
`/work/scratch/worktrees/<Repo>/<NNN>-P<id>`, on its phase branch; the shared checkout stays on
its base throughout, and nothing anyone commits or leaves uncommitted there can reach the phase.
The driver reads the shared set from `kc env describe --output=json` once, records it in
`state.json` (`shared_repos`) and reads it back on a resume, so a phase that began in a worktree
finishes in one; kc not answering is a `protocol_failure`. The worktree is recorded on the phase
(`phases.P<id>.worktree`, [state-json.md](state-json.md)). A shared primary repo is refused at
startup, since the gate and the dev services are the environment's own checkout's.

The worktree is added **locked** (`git worktree add --lock`, the reason naming the slice, phase,
environment, host and pid): its registration lives in the shared git dir, every other environment
sees its path as missing, and `git gc`'s prune would otherwise delete a live worktree's
registration. Everything that reads or changes a working tree runs in the worktree — the dirty
checks, the resume's set-aside and reset (a plain `reset --hard`: nothing but the phase writes
there), the gate (`kc project test` from the worktree's root where the repo carries a manifest; the
verbs are cwd-bound) — while `bases`, `landed.root`, the pushes and the slice review's and the doc
phase's diffs keep the shared repo. The executor's dispatch names the worktree and says that the
shared tree stays on its base and the plan is edited there, as for any sibling target; the run
record is untracked and never in a worktree. A resume reuses the worktree it recorded (a reattached
session needs the tree as it left it) and, finding it gone — a Reset, a resume in another
environment — unlocks and prunes the branch's stale registrations and re-adds it from the branch:
the committed work is in the shared git dir, the uncommitted is lost as a lost code-repo tree loses
it. A bail or a stop leaves the worktree and its branch for the resume; the merge removes them.

**A phase worktree gets no `kc project setup`,** so a shared repo's gate must need none. The
loop's setup runs in the shared checkout (§ Protocol invariants, *The loop sets up its Target
repos*), and a worktree is added bare: a gate there that needs what setup installs goes red on
code that is fine, and the writer is sent to fix it. Every repo kc marks shared is a spec repo,
with no manifest and the plugin's stdlib spec check for its gate, so the limit is recorded rather
than built. Preflight warns under `run` for a shared repo whose manifest declares a setup
([preflight.md](preflight.md)).

**The merge of a shared target is a merge, not a fast-forward.** In order: the worktree must be
clean (`protocol_failure` otherwise, as everywhere); in the spec repo, a change under
`slices/**` on the branch — the slice tree is never a phase's deliverable, and a writer that
edited the worktree's copy of the plan put its done-record in the wrong tree — is put back to its
state at the branch's merge base in one commit on the branch and logged (back to the fork, not
the base's tip, so the branch then changes nothing there and cannot conflict with a parallel
session's edit); the gate re-runs where its green no longer covers the head; then `git merge
<branch>` on the base in the shared tree — a fast-forward when the base stood still, a merge
commit when it moved, so the branch is never rebased and the record's commits keep their shas. A
file another writer left uncommitted in the shared tree that the merge would overwrite is
**swept**: one commit on the base carrying that edit, then the merge again — a change on other
lines of the same file merges, a true overlap conflicts. A conflict is aborted and bails
`blocked`, asking for the merge by hand; the resume finds the branch in the base at the merging
stage, clears the worktree and the branch, and stamps (with no landed range on record). A busy
`index.lock` is retried; five attempts, then `protocol_failure`. Then the worktree is removed,
the branch deleted, the phase stamped.

The shared tree's own state is still asserted where the driver commits into it — the stamp, the
report — and before every dispatch: that repo on its base, else `blocked` naming the branch it is
on; and a shared checkout found holding the phase's own branch in place is a `blocked` stop too,
nothing touched. Nothing in a run moves that tree any more, so either fires only on a hand
checkout, or on a run of a plugin older than 0.9.93 in the transition; the plan loop keeps the
same check ([plan-loop.md](plan-loop.md)). Every session that commits into the shared tree stages by name
([spec-tree.md](spec-tree.md)), and a commit that carries another writer's uncommitted hunk in a
file it also commits is accepted, not a defect. A bail (either exit) checks every code repo the
run touched back out onto its base branch when the tree is clean and the branch is this run's
own — a branch it did not create is a parallel session's business. Which branch is a repo's base is
[runner-state.md](runner-state.md) § What came in over a stop.

**The plan doc is writable by every agent in the loop — deliberately; this is load-bearing.**
Executors append their done-record and edit later phases their work changes, and append the
phase a flaky test older than the slice needs when it reached their fix round and their own phase
cannot carry the fix ([code-writer.md](../agents/code-writer.md), rule 1); test sessions
append phases; the operator edits at will. The driver's mechanical bookkeeping is what
keeps the shared doc parseable:

- **Only the driver stamps `✅ DONE <date>`** on a phase heading — mechanically, after the merge
  landed. Agents never stamp.
- Known phase ids live in `state.json`. A parse error, a vanished phase, or a missing/unknown
  `Target:` is **nudged back to the session that produced it** ("fix the plan doc" — the same
  resume mechanism as the verdict nudge), never treated as fatal while a session can fix it;
  broken with nobody to nudge, it is an operator question.
- New phases appearing mid-run (refactoring's, a red phase, the slice review's fix phases,
  Acceptance's findings, an executor's flaky-test phase, operator edits) are picked up on the next
  iteration: the plan is re-parsed before every phase, and looked at again behind the slice review,
  the wrap-up, the doc phase and Acceptance, and before the first push
  ([run-delivery.md](run-delivery.md) § Delivery). One added after that is not run. Only what
  Acceptance appends for its findings spends a generation ([run-delivery.md](run-delivery.md) § The
  generation bar). A phase added while the run stood stopped waits for the review, the docs or the
  acceptance round the stop cut short ([runner-state.md](runner-state.md) § Resume and crash
  recovery).

## Driver rulings

`plan.md`'s `## Driver rulings` ([plan-template.md](plan-template.md) has the grammar) is read again
at every point of use, so a ruling written while the run sits at a bail holds from the resume on.

- A **`gate`** ruling waives the driver's test gate for a target, and not for a phase, because "this
  environment can't run these suites" is a fact about the repo. A phase it covers runs no gate and
  gets no fix round, and the executor is told that a red suite there is not its to fix. The target's
  `test` is waived in the full test run and in every gate after it, with the substitute the ruling
  names; its lint and build still run. A phase whose Target is a whole repo is covered by any gate
  ruling in that repo, since its gate cannot leave one component out. The driver never runs or polls
  a substitute. Acceptance's dispatch names it, and its result is the evidence. It excuses no red
  build.
- An **`accept`** ruling makes one red command (target plus verb) hold nothing up, in the full test
  run and in every gate of the run after it, for whatever goes red there to the run's end. Named by
  a repo's path alone it covers that verb in every component. On a red build it lets the delivery go
  on to Acceptance; where no component's tests are red here it has to name the repo, or `root`. At a
  phase gate it covers the lint alone, which is then not run: a test gate the environment cannot
  pass needs a `gate` ruling. The fixes pass does not go by it ([run-delivery.md](run-delivery.md) §
  The fixes pass).
- A **`prd`** ruling authorizes the acceptance session to run the promotion pipeline for that
  target. A push needs no ruling, production's included. With `test_phase` off it does nothing.
- **`proceed`** and **`rewrite`** answer a slice review's question ([run-tail.md](run-tail.md) §
  Slice review).

The full test run's red is worked out each time it is read, against the rulings as they stand then.
The first time a ruling takes effect an event of the close-out report says so, and what it leaves
unverified. The case behind the first two: one slice's sibling needed Postgres and MinIO, which its
environment does not declare, and the operator ruled "the Jenkins build is the gate". The driver's
own gate still spent three fix rounds that could only answer `blocked`, and "a red row does not
leave the machine" then deadlocked against that same ruling.

**A repo the plan holds** (`## Push holds`) is pushed by nobody. It is left out of the push check,
named in Acceptance's dispatch, whose procedure doc says *push*, and has an outstanding action in
the report where it holds commits origin lacks, with the checks that have not read them
([run-delivery.md](run-delivery.md) § Delivery, *The checks before a push*). Before the driver knew
of a hold the run had two exits, violate the ruling or bail: one slice held `../HelmCharts`, whose
push deploys dev and prd together, the session honoured it, the driver bailed `unpushed`, and the
run session pushed 38 seconds later, crash-looping prd.

**`push.enabled = false` switches every push off**, the driver's and the session's
([project-contract.md](project-contract.md)). It is a standing mode and no outstanding action, so it
is logged and not reported. It is read afresh at each push, so that a project's first deploy slice,
whose phase switches it on, is pushed in that same run. A `.aiworkflowrc` that does not load there
bails `protocol_failure`, resumable once the file is fixed.

## The close-out report

Nothing from a run is carded per finding: what an agent noticed and the loop did not act on is in
the slice's close-out report ([close-out.md](close-out.md), which has who writes what in it, the
driver's own entries among it). The driver creates it at the run's start where planning left none,
names it and its tool in the dispatches of the roles that write in it, and tells a role that works
after the wrap-up that it is over, since it then strikes what its phase resolves. It renders the
report before the doc phase, after the wrap-up, at every bail and when the run completes, and the
stage's session registers it with Pilot ([pilot.md](pilot.md) § The documents).

## The steps Pilot shows

The run keeps the steps it goes through in `state.json`'s `progress`, and the session's own
processes publish them as the work item's progress, its launcher once and its `wait` from then on
([pilot.md](pilot.md) § The progress, which holds what Pilot is sent and why). The driver writes the
list and calls nothing. A step is a `code`, a `label` short enough for a phone and a `state`:
`pending`, `active` or `done`, with no failed and no skipped state. The code is
`[<phase>.]<name>[-<round>]`, its name from a fixed set, and a round past the first is a step of its
own, never a reused one, so the tile shows the work growing. A code once used is never given another
meaning, since the debrief, the labeller and Pilot's history read it. Each name has its `kind`, by
which Pilot estimates a step's length, from the one map in `pilot_steps.py`:

| Name and kind | Codes and labels | Active from, to its end |
|---|---|---|
| `code`, kind `code-writer` | `P3.code` "P3 · \<title\>", `P3.code-2` "P3 · code 2" | a code-writer round's dispatch (the first, a fix phase's, a gate fix), through the gate and the merge after it |
| `sweep` | `sweep` "Full test run", `sweep-2` "Full test run 2" | a full test run, through the test-fixer's rounds on its reds. One that Delivery makes has a step of its own while Delivery's clock stands still |
| `review` | `review` "Slice review", `review-2` "Slice review 2" | a slice review's dispatch, through the driver's funding rule and the fix phases it appends. A run before 0.10.145 reviewed each phase: `P3.review` "P3 · review" |
| `wrap-up` | `wrap-up` "Wrap-up" | the wrap-up, through its gate and its merge, or its leave-out |
| `docs` | `docs` "Doc phase", `docs-2` "Doc phase 2" | a doc-writer's dispatch, to the merge of its branch |
| `delivery` | `delivery` "Delivery", `delivery-2` "Delivery 2" | a round of Delivery, from the hold to its last build and rollout: its gate, the checks, the wait for the lease, the pushes, and the test-fixers on a red of its gate or of a build |
| `acceptance` | `acceptance` "Acceptance", `acceptance-2` "Acceptance 2" | an acceptance round's dispatch, to its verdict and the checks after it |
| `consult`, `test` | as an older run listed them | nothing: the completion consult, which is retired, and the test phase before it was Acceptance. Pilot's history has both kinds, and no new run adds to it |
| `close-out` | `close-out` "Close-out" | the close-out's continuation, its clock paused while `fixes` runs |
| `fixes` | `fixes` "Fixes", "Fixes · 2 landed, 1 carded" once done | the fixes pass: its dispatch, delivery and record |

The round is the one the run counts: the phase's code-writer rounds, the full test runs, the slice
reviews, the doc phase's runs, the rounds of Delivery, the acceptance rounds. A reattached round
keeps its number and so its step, and so does a round of Delivery that a resume takes up again, and
a full test run that Pilot's halt stopped.

**The list is known from the start.** Before the start is reported the whole known list goes in
`pending`: each phase's `code` in the plan's order, then `sweep`, `review` and `wrap-up`, then
`docs` where the project runs that phase, then `delivery` and `acceptance` (`run_tail.py`).

- A resume keeps the list it finds, but for a run still in its coding phases, whose steps behind the
  phases are listed afresh: one begun on an older plugin listed a consult, and the test phase before
  the docs. A state with no list, from before 0.10.29, gets the whole one, each phase already `✅
  DONE` as `done`.
- A phase the plan gains, whoever adds it, has its step added `pending` at the next parse, before
  the first pending step of a later phase or of the steps behind the phases.
- A step that starts goes in before the first pending one, or is the pending one of its code, and
  marks the step before it `done`, so the list reads in the order the run went. A merged phase's
  steps are all `done`, and so is a run's every step at exit 0.
- **A step the run passes over** is finished unrun, `done` with no duration: the full test run and
  the review over a record that stands, the wrap-up where the report holds no live entry, and at the
  run's end any that is left. A step of a run that stops before it stays `pending`.

**The launch's list.** A fresh `run --detach` publishes the list, every step `pending`, before it
hands back, whatever the driver has started meanwhile. A `--resume --detach` publishes it as it
stood before the driver went on, a round the stop left active still active, and a run still in its
coding phases as the driver is about to list it. So a step that is known at the launch stands on the
work item's first list before it starts (pilot.md § The progress says why). A publication that fails
is a line in `log.txt` and never fails the launch.

**The clock.** A step's time is `spent`, the seconds it banked, and the stretch since `started`, for
`wait`'s `running` line (`running: P4 code, 12m`) and, once it is `done`, for its `duration`, which
Pilot keeps as its timing. It is the run's own measure:

- **A usage halt is not in it.** The session-limit sleep pauses the active step's clock, however the
  sleep ends. Nor is a step inside it: the full test run that Delivery makes.
- **A stop is not in it.** Every exit banks the active step's open stretch, so a hand-back's wait on
  the operator is not the step's. A driver killed with no exit on record is banked up to its last
  sign of life, `log.txt`'s last write as the resume finds it, a gate run it left open ended there
  too.
- **A reattached round counts whole.** A stop keeps the active step active, so a stopped run's tile
  says where it stopped. The resume runs its clock on from what it banked, its own start's checks
  and installs with it.
- **A wait for a lock is in it**, the test suite's in a gate or the devlock in a round of Delivery,
  as everything folded into the step is.

What fits no name is folded into the step it happens in: the gate, the merge and a rebase onto a
moved base into the code round before them; a test-fixer into the full test run whose red it takes;
the review's funding rule and its fix phases' append into the review; the wrap-up's gate and merge
into the wrap-up. In no step are a fresh run's start (preflight, the tool and service checks, the
setup) and refactoring's counts.

**The conversations.** A step carries the sessions that did its work, each added to the active step
the moment the loop notes it, from the round's start. A sub-agent's work is its session's. A full
test run and a round of Delivery spawn none of their own, so their steps name only those of the
test-fixers on their reds.

**The gate mark.** The driver's gate runs inside a phase's code round, the measurement's among them,
are timed on that round's step: `gate_started` on disk before the run, so a `wait` meanwhile counts
it as it runs, and its seconds added to `gate_s` at its end. Once they pass the repo's `[progress]
gate_mark_minutes` ([project-contract.md](project-contract.md)), 40 by default, `wait` publishes the
step `marked`, and it keeps that to its end (the operator, 2026-11-20). A gate run under another
step is not timed. `wait` reads the setting from the `.aiworkflowrc` of the repo it runs in, a
missing or broken one taken as the default, so that a publication is never refused over it.

**The close-out's steps are the continuation's**, a work item of its own, never the run's (the
operator, 2026-11-20: a close-out with a fixes pass publishes two steps). They are `state.json`'s
`close_out_progress`: `close-out`, and `fixes` where a pass is made. `progress` stays the run's
record as the run left it.

- The continuation's session runs `run_loop.py progress <slice> --close-out start` before its first
  step, which lists `close-out` and starts it, two publications in one call, and `done` after its
  last, which gives it the seconds its clock ran. `start` begins the list afresh, since each
  continuation's list starts empty. `progress` refuses with exit 2 while a driver holds `run.lock`,
  writes no `updated_at`, prints nothing and exits 0 whatever Pilot answered, what could not be
  published in `log.txt`.
- The pass's detached launcher lists `fixes` `pending` and publishes it before it hands back. The
  pass starts it and pauses `close-out`'s clock, so that each keeps a length of its own, and any
  exit of the pass banks `fixes` and runs the other again. A pass that ends without starting the
  step finishes it unrun. One taken up again in the same continuation keeps its one step, with the
  time it ran. The pass's sessions and its debrief entry are that step's, and its `wait` publishes
  this list.
- A state from before 0.10.91 whose `fixes` step a pass left active in `progress` has it moved over.

**A repeat round's why.** The step that opens a round past the first carries `why`, one line of at
most 120 characters that says what the round before left unsettled. A round opens at its first step:
a phase's at `code`, the slice review's at `review`, the full test run's at `sweep`, Delivery's at
`delivery`, an acceptance round's at `acceptance`. A round dispatched again under its number keeps
the one it had. The run holds the why in `why_next` ([state-json.md](state-json.md)) from the moment
the round before ends unsettled until the step takes it off as it starts, so that a halt or a resume
in between loses none; the last line set stands. Whose words it is:

| What ended the round before | The why |
|---|---|
| A slice review's blocking findings, its round 1 fix phases automatic (on the next review) | the findings' own one-line summaries, in the review's order, joined by `;`; with none listed, "The reviewer found blocking issues" (or "critical problems") |
| Fix phases funded for some of a review's findings, from round 2 on (on the next review) | the funded findings' summaries, as above |
| A red phase gate | "The gate went red: " and the commands that went red |
| The test-fixer's `clean` on a full test run's red | "The test-fixer committed in " and the repos, then " on full test run 1's red, so the full test run is made again" |
| Red phases appended for a full test run's red (on the next one) | "Follows P9, for full test run 1's red: " and the red rows |
| Acceptance's `findings` | the test agent's `why`, on the next round; without one, "Acceptance appended P9" |
| A phase the plan gained beside a clean acceptance round | "The plan gained P9 while acceptance ran" |
| A round of Delivery (on the next one) | the phases merged since, "Follows P9", or "Goes over it again", then what sent the last one back to the code, as "the build's red has a phase", or that its last rollout failed or the run stopped after it; or "Commits came in behind the last one". Read off Delivery's record as the round starts, so no `why_next` holds it |
| A full test run made again with nothing above | what the wrap-up's gate met red of the base's on a tree the recorded run never ran on, or in an app it left out, the repos origin was taken in since it, that the plan names an app it left out, that no ruling covers a red any more in an app it left as it was, the repos that moved, or the gate ruling withdrawn |
| A stop in a phase, the review, the full test run or Acceptance, which the resume follows | an operator question: "Follows the operator's answer to the question the run stopped on"; a run's action: "Follows what was pasted back on the action the run stopped on"; a timeout: "The round before ran out of time: " and what ran out; any other: "Resumed after the run stopped: " and its reason |

The test agent's verdict carries `why` for this, and the reviewer's findings carry their summaries
already. A second doc phase names the phases it follows. The wrap-up and the fixes pass have one
step each, and so no why.

## Protocol invariants

Every spawned agent ends by writing the verdict JSON named in its dispatch, its debrief in it
([runner-state.md](runner-state.md) § debrief.json), and leaves the worktree committed. A miss gets
one resume-nudge each — the verdict nudge for a missing verdict, the commit nudge for a dirty tree —
and a verdict on disk after either counts: a session that ended without one routinely writes it
while committing on the commit nudge (slice 198 P6 committed its code, its done-record and a valid
verdict there; the driver's earlier `blocked` ruling stood, bailed the run, and `--resume` spent a
fresh executor round on finished work). Only after both nudges does a missing verdict count
`blocked`, and a tree still dirty bails — save for a test-fixer, whose miss is `issues` and whose
leftovers the driver takes back ([run-phase.md](run-phase.md) § The per-phase round), and the
wrap-up, whose miss is a soft failure. The reviewer's and the acceptance session's trees are not
looked at. A nudge whose answer is the harness's synthetic no-op — no response, or "No response
requested." — never reached the model: the session's last turn ended with a background task whose
completion had landed mid-turn, and the first resume after that is the harness's stopped-task
bookkeeping ([agent-dispatch.md](agent-dispatch.md) § Nested delegation). What the driver does with
that no-op depends on which nudge got it. Every nudge but the verdict one is sent once more: the
session's work was done and only the nudge was lost. The verdict nudge is not — a session that ended
without its verdict *and* answers with the no-op was cut mid-wait, and the report it was waiting on
is gone, so "do not start new work" would leave it no legal move but `blocked` (slice 209's
doc-writer lost the fourth of four surveys, twice). The driver resumes it with the recovery prompt
instead: the report was lost, its transcript is saved, recover it — the sub-agent resumed for its
report, a command's output file, the tree for what already landed — re-dispatch only what cannot be
recovered, then finish and write the verdict. That resume runs under the role's own timeout, not the
nudge's, and is the same round — its number kept, its duration added to the row — at most twice per
round (the doc-writer yields twice); past that the verdict nudge falls back to the same-prompt
retry. A session killed by the account's session-limit window is not an agent outcome: the driver
waits out the stated reset and redispatches the same round — nothing counted, the active step's
clock paused through the wait so that it is no time of the step's ([§ The steps Pilot
shows](#the-steps-pilot-shows)); Pilot's halt ends that wait early (below). One killed by any other
usage limit, the weekly one above all, halts the run (below). The driver asserts its agent
definitions resolve before dispatching anything (`kc session create-headless --agent` does not
validate names).

**The loop stops at Pilot's halt.** Pilot writes `/work/.quota-limit-halt-requested` while a usage
halt or the project's pause holds ([pilot.md](pilot.md) § The nudge and the halt). The run loop
looks for it at its safe points, where nothing is in flight: each iteration of the phase loop; every
dispatch, once the round's number is drawn and its in-flight record written, so the resume
dispatches it fresh under that number, as after an interrupt there; every full test run and each of
its commands, after which the resume goes on with the rest of them ([run-tail.md](run-tail.md)
§ Full test run); every push and every check before one; every take of origin but a phase start's;
every poll of the devlock wait and of the wait on a build; and every minute of the session-limit
sleep, which then ends early and leaves the redispatch's check to stop the run. A running role's
turn, a running gate, a running command of the full test run and a push in flight finish first. The
work of the devlock wait, a take of origin and the full test run on it
([run-delivery.md](run-delivery.md) § Delivery, *Origin*), runs between two polls and has its own
safe points, as anywhere else. Found, the run
releases the devlock, records the stop in `state.json`'s `halts` and exits **7** with `run_phase`
where `--resume` re-enters — the interrupt's path, branches left as they stand — and nothing else:
no bail, no `bailout.json`, nothing for the close-out report, since the run is not over. The stop
passes the wrap-up's leave-out as an interrupt does, and the resume takes that stage up as
[run-tail.md](run-tail.md) § Wrap-up says. Present at the start, the file refuses the start with
exit 7 and nothing recorded, so the start after it is the same command. The plan loop looks for it
before each pass ([plan-loop.md](plan-loop.md)).

**A usage limit no wait covers halts the run too**
([agent-dispatch.md](agent-dispatch.md) § Account usage limits are not an agent outcome). A session
or a nudge that ends on one exits the run **7** the same way, with no halt file: the stop in `halts`
names the limit, as the API worded it, and the reset it states. Pilot writes its file from its own
reading of the quota, which can come later. The weekly limit ended the code-writer of PilotApp slice
074's P4 first. The driver spent the nudge and two recoveries on it and bailed `blocked`, and the
stage was sent to diagnose what only the reset could lift. The round is left as an interrupt leaves
it: a role that reattaches carries on in its session, any other is dispatched afresh, under the
number the round had. A resume before the reset
meets the limit again and halts again, nothing counted.

**The spec repo is pushed after every commit.** The driver pushes the spec repo's base after each
commit it makes there — a phase's stamp, the close-out report's creation, every commit of the
report's store — and after each session it dispatched returns, a round that bails included, so
what that session committed there goes too; an interrupt pushes nothing, and the resume's first
push takes what it left. It is a plain `git push` of the base to its upstream, whatever the tree
has checked out, never forced, with no prompt and a two-minute timeout, and none is made while
the base holds nothing its upstream lacks. Another environment reads a spec repo through GitHub, or
gitblit's daily mirror of it, and what waited for the stage's end was out of its reach: one card
cited a close-out a day ahead of GitHub, and another a NotificationsSpecs commit no clone could
find. The run never takes origin into the spec repo — no rebase, no merge — and a push that fails
never stops it.

**A run that cannot push says where its tip is.** A refused push, a branch with no upstream, or a
push not permitted is `state.json`'s `spec_unpushed`: the unpushed `tip`, the commits it is `ahead`
of the upstream, the `environment` holding it, `since` when, and the `error`. The log has it when
it first appears or its reason changes, the next commit tries again, the push that lands clears it
and says so, and `status` prints it. **The push is not permitted** where `.aiworkflowrc` sets
`push.enabled = false`, read afresh at each push, or where the loop was launched without
`--spec-push`, the flag the stage's session passes on the brief's grant to push the spec repo
([pilot.md](pilot.md) § The brief) — per launch, so a resume without it has no grant. Either way
the push is skipped, and the run counts as one that cannot push: its `error` says push is disabled
or not granted, not what git answered. The stage's push at its end stays the backstop for the
session's own commits.

**The loop runs only under the plugin version its agents load.** Every session it spawns loads the
installed plugin (`~/.claude/plugins/installed_plugins.json`), whatever version the loop was
launched from; a 0.9.43 plan loop drove a 0.9.47 plan-writer, whose `owed_after` it ignored without
a word. So both loops compare their own manifest's version with the installed one at startup and
before every dispatch:

- **From a newer one the loop goes on by itself** (`tools/newer_plugin.py`). It stops as at a halt,
  its log names both versions, and the installed copy of its script takes the same process over:
  `run --resume`, the plan loop's `run` or the fixes pass's own command, with the options of the
  launch. The round it was about to begin is the newer loop's, under the same number. A detached
  loop keeps its pid, so `wait` and `stop` find it as before, and the commands that `wait` names are
  the newer copy's. It goes on to a later version alone, whose copy is there and says that it is
  that version, so no loop goes round.
- **Where it cannot, it bails** `plugin_version` (exit 3), naming the installed copy's `tools/` path
  to relaunch from, the run loop with `--resume` and the plan loop by a plain rerun. That bail is on
  record before the process is handed over, and the newer loop clears it as it takes the run over.
  So one that ends before that leaves it standing, with what it said at the end of a detached loop's
  log. What a newer loop refuses after that is its own stop
  ([runner-state.md](runner-state.md) § A tail that an older plugin began).
- **A round in flight is not left for it.** Where a session ended without its verdict or its commit
  and the loop is to go back to it, a newer plugin is a bail too.
- **A missing file or entry passes**: the check never holds a loop up on its own bookkeeping.
- **A loop that runs from a checkout stays what it is**: one from outside `~/.claude/plugins/`, such
  as a branch a session was given with `--plugin-dir`. A `kc session` takes no plugin directory, so
  its agents load the installed plugin whatever the loop runs, and the difference is that run's
  premise. The log says so once, naming both versions.

The same points reject a `verification.json` item key outside
[plan-template.md](plan-template.md)'s schema as `protocol_failure` — the second guard, for a newer
agent's field the driver would otherwise drop.

**The loop does not start over an open pre-run action.** At startup, fresh or `--resume`, before
any dispatch, the run loop reads the slice's close-out store for the actions whose headline
begins `Before /dev:run-slice` ([close-out.md](close-out.md) § Who writes what, when) and
evaluates each one's check (the vocabulary is `tools/checks.py`'s, which the store
holds every action's check to). One whose checks all hold is met: a live one the driver strikes,
"its checks hold: …", by the run loop, so that nobody comes back to strike what the pod already
shows. One whose check fails is open, struck or not — a strike does not make the fact true:
slice 007's restart was struck while the commit it waited on was unpushed, and preflight passed.
One whose check is `manual`, or that has none the driver can read, is met once it is struck: on
the operator's word, or by the run-slice session that read it done (the skill's § The actions
owed before the run). Any open one bails `prerun_action` (exit 4), its document an `action` per open one with what
failed. Once all are met their ids go into `state.json`'s `prerun_held`, and they are never
evaluated again: the checks gate the start. Slice 027's first executor was dispatched while its
A1 — push two toolchain commits, restart the pod — was still open, failed its first `cexec` and
handed back `blocked`. The after-run actions the plan loop seeds (a held push, a criterion owed
after it) do not stop a run; they are what the run leaves behind. `--dry-run` lists the open
entries with their checks without evaluating or failing.

**Every operator question is a document before the exit.** A bail that exits 4 renders its asks into
the slice's `asks/<n>-<slug>.md` through `asks.py` before it exits, and names the file in
`bailout.json`'s `document` and the `bailouts` row, for the stage to register with Pilot
([pilot.md](pilot.md) § The documents): a writer's question as a decision where its verdict gives
`options` (and the `recommend`), a question otherwise, its options said in the body where `asks.py`
refuses them; a role's `action` as an `action`, what to paste back closing its body; the driver's
own question on a review, on a red that its phase or the test-fixer did not settle, on a red build
and on a check that holds a push as a decision with its courses; each close-out entry owed before
the slice goes out as a decision, or as an `action` where it is the operator's to do; a container
killed for memory as an `action`; a plan problem and an exhausted generation as a decision with the
driver's proposal; a missing tool container or service as an `action` with the details' fix; the
pre-run actions as above. The document carries `run --step`'s plan task as its `step`. One that
cannot be written is logged, and the bail stands without it.

**The loop commits its own entries before a role writes.** The driver's close-out entries — a
refuted finding, a held push, a resumed stop — are written between sessions. Before every
dispatch and every nudge, the run loop commits the store when `close-out.json` shows a change,
the files a render left beside it with it, staged by name. Left in the store, they would ride
the next role's commit, since a JSON file cannot be staged in part: PilotApp's slice 002 P9
reviewer committed its own T6 together with the loop's E1 and a header bump. A commit that
fails is logged and the dispatch goes ahead.

**The loop does not start without the tool containers its Targets' manifests call.** At startup,
fresh or `--resume`, once the plan's Targets resolve and before any dispatch, the run loop scans
each Target repo's `.kubecoder/project.yaml` for `cexec <tool>` calls — a text scan, never a parse
of the manifest, and a guarded call does not count: `if cexec …`, and both halves of `! cexec X … ||
cexec X …`, quoted or not, up to the statement's next `;` or `&&` — and holds them against the tool
containers the environment runs (`kc env describe`). A tool missing bails `missing_tools` (exit 4),
naming each tool, the manifest that calls it and the `- use: <tool>` line to add under `tools:` in
the host's `.kubecoder/config.yaml` — or, where that line is already there, that the pod predates it
and `kc env restart` applies it. The run-slice session can fix neither (the restart ends it), so the
bail is the operator's. A repo whose gate the plan's `## Driver rulings` waive for every verb the
full test run has — `gate` for test, `accept` for lint and build, on every component — is not held
to it. The plan loop runs the same check at GO ([plan-loop.md](plan-loop.md)), `--dry-run` lists it
as a problem, and a run that meets `cexec: tool "X" is not available` mid-run anyway — a component a
phase registered, an environment that changed — reads it the same way: a row of the full test run or
a command of a gate after it is `unrunnable`, not red, like one that ran nothing; a phase gate bails
`missing_tools` instead of spending fix rounds against a tool that is not there. FieldnotesApp slice
001's P6 ran in an environment without `aac-tools`: `kc project test` failed at `cexec aac-tools
gen-architecture` after ten minutes of writer work and handed back `blocked`, and the fix ended the
session that would have resumed it; Ansible slice 033 bailed at the full test run on KubeCoder's
lint and build rows for the same reason and needed `accept` rulings to get past them.

**Nor without the services its own environment declares.** In the same place, the run loop
reads the `services:` list of the host's `.kubecoder/config.yaml` — both entry forms,
`- <service>` and `- use: <service>`, by a line scan as above — and holds it against the services
`kc env describe` says the pod runs. A service the host declares and the pod does not run bails
`missing_services` (exit 4), naming each service and that the pod predates the line, so
`kc env restart` applies it. Every service the host declares counts, one only `setup` uses
included, and the same waiver exempts it. Any other Target repo — a sibling, a `github:` clone, a
code repo the run's `bases` hold — declares its services for its own workspace, and nothing in its
environment config says which of them its gates use, so the start does not read them at all.
KubeCoder slice 244 stopped in planning over Ansible's `terraform-backend-git` for a phase editing
one sentence of Ansible's docs, whose gates never touch the state backend: both ways out — a
sidecar nothing uses, or Ansible's whole gate waived — took an operator ruling. The `warning:` line
that named such services at every start after that was noise too: PilotApp slice 030 logged
PilotProjects' `pilot-sync` at each plan and run loop start, and PilotProjects' gate never needs
it. The plan loop checks the host at GO, and `--dry-run` lists the host's as a problem. A phase
gate that goes red in another repo is an ordinary red, whatever services that repo declares:
unlike a tool, a missing service leaves no fixed line in the gate log, so the driver cannot tell
a red it caused from any other, and a bail on the declaration alone fired on every red in a repo
that merely declared one (PilotProjects' `pilot-sync`, PilotApp slice 030). The red is measured
and goes to the test-fixer, and its dispatch and the executor fix round's gate hint both name the
services the phase's tree declares and the pod does not run, so that either, reading the log,
hands back `blocked` naming one when it is the cause; where kc cannot say which services run, the
hint names none. What it takes is the measurement, and at most a fixer and a fix round, before the
`blocked`: Ansible slice 036's P14 targeted ElectronicsInventory from an environment
without its `postgres` and `s3storage`, setup and tests failed on `localhost:5432` and `:9000`,
and the run stopped on the writer's `blocked`.

**A container killed for memory stops the gate, not the code.** A service the pod runs, killed
for memory mid-suite, drops every connection the suite holds, and the red it leaves reads like a
regression. A tool container killed mid-command ends the command with cexec's line `the
connection to the <tool> tool container was lost while the command was running`. Unlike a
service the pod lacks, both leave a trace. `kc env describe` gives each service's last
termination (`reason`, `exitCode`, `finishedAt`) and its memory limit. It gives no last
termination for a tool container, so for a tool the trace is cexec's line alone, and the driver
can say the tool was lost but not that memory killed it, nor at what limit. So when a gate
command goes red — a kc command or the migration check, never the spec check, which calls no tool
and uses no service — the driver asks kc whether a service was `OOMKilled` at or after that
command began, and reads the command's own output for cexec's line.

- **In a phase gate and the gates after the full test run** either bails `service_oom_killed` (exit
  4) before a fix round or a leave-out. The details name each container and the command, and for a
  service the limit it was killed at and when. They also give the fix, which is the operator's
  because of the restart: `resources: {limits: {memory: …}}` on the container's `- use: <name>`
  entry, under `services:` or `tools:`, in the host's `.kubecoder/config.yaml`, then `kc env
  restart`. The wrap-up lets the bail past as it does an interrupt ([run-tail.md](run-tail.md) §
  Wrap-up), and the fixes pass stops on it too.
- **In the full test run** the row stays red, is not re-run — the same tree meets the same limit —
  and reads `RED: <name> OOMKilled at <limit>` or `RED: <tool> tool container lost mid-run`. The run
  bails `service_oom_killed` on it as a gate does, with no fixer and no red phase, unless an
  `accept` ruling covers the row, and drops that run's record, so that the resume runs the suites
  again. A kill during a red row's rerun of its failing tests alone makes that run no measurement,
  and the whole suite runs again.
- **On the merge base**, in a red gate's measurement, a kill makes that run no measurement
  (`oom_killed`) rather than a bail. On the tree a run of a phase gate's failing tests alone bails
  as the gate does, and in Delivery's measurement it is no measurement, and the gate runs again.

A kill older than the command counts for nothing: `lastTermination` outlives the restart that
follows it. A red is checked whatever its log says, because a dropped connection reads differently
in each driver and language, and the call is one kc read. Where kc does not answer, a warning is
logged and only cexec's line counts. PilotApp slice 036's postgres was killed at its 512Mi limit
during 4 of P2's 5 gate runs. The writer spent 46 to 96 minutes treating the dropped connection as a
regression, and P4's gate died 4 times in 5 before it bailed after 77 minutes. Seven kills cost
about 3 hours. PilotApp slice 066's full test run reported `frontend test → RED (reproduced)` when
the modern-app tool container had died at its 8Gi limit and no test had failed.

**The loop sets up its Target repos before the first dispatch.** At startup, fresh or `--resume`,
right after the tool and service checks, the run loop runs a bare `kc project setup` once from the
root of each repo the tool check holds — every pending phase's Target repo and the code repos the
run has touched, each once, those with a `.kubecoder/project.yaml` only — with the output in the
slice's `setup/<repo>.log` and a `[setup]` line per repo in `log.txt`. A repo that defines no setup
(exit 3) passes. A red setup, or one still running after 900 s, is a warning and the run goes on:
the gate decides, and meets what setup could not fix exactly as it would have without the step. A
gate that fails on install state rather than on the change sends an executor into fix rounds on code
that is fine: Architecture slice 034's P11 met `No module named 'click'` in a sibling Target never
set up, KubeCoder slice 238's P1 `No module named 'croniter'` in a venv behind its lockfile, and `kc
project setup` fixed both in about a minute. `--dry-run` runs no setup. A repo that takes a moved
origin before a full test run or a push is set up once more, the same way, before the run on it. The
fixes pass sets its repos up again wherever their tree changed ([run-delivery.md](run-delivery.md) §
The fixes pass).
