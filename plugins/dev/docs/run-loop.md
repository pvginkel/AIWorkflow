# The run loop — the Markdown plan is the queue, the driver is its bookkeeper

`${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py` drives a slice end to end from one operator-legible
phased plan (`<slice>/plan.md`). It owns the whole flow — every phase's dev round, the full test
run, the slice review, the wrap-up, the doc phase, the delivery, the test phase — and bails only on **errors** (exit 3) and **operator
questions** (exit 4). The `/dev:run-slice` session that launches it is a stage of Pilot's
([pilot.md](pilot.md)): it waits on the run inside its turn, registers what the run asks and the
close-out, carries the answers back, and never drives. What the loop records is [runner-state.md](runner-state.md); session mechanics and models
are [agent-dispatch.md](agent-dispatch.md); the plan's authoring is [plan-loop.md](plan-loop.md);
where every agent puts what the loop will not act on is [close-out.md](close-out.md).

```
while phase := next_unfinished_phase(plan.md):   # re-parsed every iteration, document order
    executor session → gate → merge → driver stamps ✅ DONE
split step          → once: what is over the [refactor] bars gets a split phase per Target, loop again
full test run       → driver runs lint+build+test per component until no red is left; a red goes to
                      the test-fixer or becomes a red phase, loop again; then it stands
slice review        → every phase no review read; funded findings become fix phases, loop again
wrap-up             → once: the close-out report reconciled and worked, its fixes gated and merged
doc phase           → "read the slice-doc-plan doc and execute"; diff-based, single writer; again for
                      a phase that merges after it
delivery            → the driver alone: the hold on what the report still owes, the gate over what
                      was written since the full run, the project's checks, origin taken in, the
                      devlock; then a repo at a time pushed and its build followed to its end
test phase          → "read the slice-testing-strategy doc and execute" on what was delivered, and
                      the push itself where the project names no command that follows a build; the
                      criteria ruled from the suites and the code where the project runs no test
                      phase; findings become phases, loop again
```

## The plan is the queue

Phases are `### P<id> — <title>` headings, id free-form `[A-Za-z0-9]+` — `P3a` inserts between
`P3` and `P4`. **Document order is authoritative; ids are labels.** Each phase opens with a
one-line **`Target:`** naming where it lands — a `kc project list` component, or a sibling repo
path (`../SiblingRepo`) — from which the driver roots its git operations (branch, merge,
dirty-checks in that repo) and picks the gate, each test beside its lint (§ The per-phase
round): `kc project test --project <name>` for a component, `root` included, run from the root of the repo that lists it, and the same for every other component
the phase's diff touches (§ The per-phase round); `kc project test` from the sibling's own
root when it carries a manifest, looked for at gate time in the phase's own tree, so the phase
that adds the manifest is gated by it; no
deterministic gate otherwise (the slice review is told that repo's state is unverified). **The spec repo
always has one**: the plugin's own spec check, `python3 <tools>/spec_check.py --base
<merge-base> <the phase's worktree>`, then `kc project test` there when the spec repo carries a
manifest of its own — where a project's own rules for its spec repo go. The check reads only
what the phase changed since its merge base, and lists every whitespace error,
conflict marker, ragged Markdown table, unclosed code fence and unparseable JSON file in it, one
`path:line: what` each; a table, a fence or a JSON file that was already broken at the base and
that the phase did not touch is not its red. Either command red is the gate's red. Spec repos
had no manifest, script or CI, so every doc writer wrote a throwaway check and the driver's
re-run had nothing to run (AnsibleSpecs, 2026-10-10). The driver gates neither the wrap-up's
nor the doc phase's commits in the spec repo: neither cuts a branch there. The doc-writer runs
the check itself, over its own files (§ After the last phase). **`Target: root` is
the repo as a whole**: its gate is `--project root` first, and when that ran nothing — kc's exit
3, a root that declares no `test:` — every other component's own, as the full test run has them. Root's own
`test:` is what a manifest's author made the whole-repo gate (KubeCoder's `root` is the uv
workspace; the Go and TypeScript components are disjoint suites, and running every one there would
run them all for a Python-only phase), and a root without one (FieldnotesApp, on purpose — its
CI runner would run both suites again) was never gated at all; either way no suite runs twice.
Each component's is a command with an hour of its own (`GATE_TIMEOUT`), so a re-gate and the run on
the merge base take the red ones alone. Until 0.10.187 one bare `kc project test` ran them all
under one hour, and PilotApp slice 091's P7 ran past it (AIWF-358).
Every dispatch that names a `kc project … --project <component>` gate says that exit 3 is kc's
"nothing ran", not red — the component declares no statement for the verb — and the agent says
what it checked instead. A component is the
invoking repo's first. A name it lacks resolves in the one sibling repo whose `kc project list`
has it (read lazily, only for such a name), and several owners ask for the repo path; the
environment's repos sit side by side, the layout `../` Targets already assume. The component
set is re-read at every plan parse, so a component a phase registers — declared by a `Creates:`
line under its `Target:` ([plan-template.md](plan-template.md)) — is a valid target from the
moment the creating phase merges, and may be named before that on the declaration's word. A
declared name that another repo already has fails the dry run (plan-template.md, the rule after
`Creates:`). The run's own plan check, before every phase, goes on where the name is the invoking
repo's by the time the phase runs: that repo has the component, or a phase that runs first creates
it there. Elsewhere it stops on the plan as it does for a Target that does not resolve, before the
phase lands in a sibling: one case is a creating phase that merged and never registered the
component, whose name a sibling has.

**A component whose files another repo holds is no Target** (AIWF-337): one whose `cwd` resolves
outside the repo that lists it, as RecipeImportServer's `client` had `../RecipeImportClient`. The
phase would be branched, reviewed and pushed in the repo that lists it. The dry run and the run's own
plan check refuse it, in this repo's manifest or a sibling's, as a Target and as a repo of
`## Push holds` or `## Push order`. The message gives the way out: a manifest in the repo that holds
the files, `../<Repo>` as the Target, and the component out of the other manifest. A ruling may still
name it, since the full test run has rows of it.

Until a project has done that, **such a component runs with the commits of the repo that holds its
files** (`held_elsewhere.py`), whichever repo lists it and whether or not the other has a manifest:

- a green of it stands on that repo's tree, under the manifest its command is from, and not on the
  tree of the repo that lists it. In a sweep of RecipeImportServer's the client's green was taken
  though the client had moved a whole phase;
- the full test run's record has that repo's commit beside the others', and each row of the component
  says `held`. A run made for commits in that repo alone, origin's among them, runs the component by
  itself;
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
clones a removed one again (§ The fixes pass).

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
(`phases.P<id>.worktree`, [runner-state.md](runner-state.md)). A shared primary repo is refused at
startup, since the gate and the dev services are the environment's own checkout's.

The worktree is added **locked** (`git worktree add --lock`, the reason naming the slice, phase,
environment, host and pid): its registration lives in the shared git dir, every other environment
sees its path as missing, and `git gc`'s prune would otherwise delete a live worktree's
registration. Everything that reads or changes a working tree runs in the worktree — the dirty
checks, the resume's set-aside and reset (a plain `reset --hard`: nothing but the phase writes
there), the gate (`kc project test` from the worktree's root where the repo carries a manifest; the
verbs are cwd-bound) — while `bases`, `landed.root`, the test phase's pushes and the slice review's
and the doc phase's diffs keep the shared repo. The executor's dispatch names the worktree and says
that the shared tree stays on its base and the plan is edited there, as for any sibling target; the
run record is untracked and never in a worktree. A resume reuses the worktree it recorded (a
reattached session needs the tree as it left it) and, finding it gone — a Reset, a resume in another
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
own — a branch it did not create is a parallel session's business — and the base a run records
for a repo is the branch it finds there the first time it touches it, a `phase/…` branch refused
at the record.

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
- New phases appearing mid-run (the split step's, the full test run's red phases, the slice
  review's fix phases, test findings, an executor's flaky-test phase, operator edits) are picked up
  on the next iteration — the plan is re-parsed before every phase, and looked at again once the
  slice review, the wrap-up, the doc phase and the test phase are over, so that nothing goes out
  with a phase still to run. One added after that is not run. Only what the test phase appends for its
  findings spends a generation (the generation bar, § After the last phase). A phase added while the
  run stood stopped waits for the review, the docs or the test round the stop cut short
  ([runner-state.md](runner-state.md) § Resume and crash recovery).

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
own landed range in its repo (`landed` in `state.json`, recorded at its ff-merge) — never the
base branch since the slice began, which in parallel lanes carries the other lanes' merges.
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
  review's diff (§ After the last phase). The merge records the origin commit the branch took in, as
  `landed.origin`. PilotApp slice 091's P7 merged 60 commits, and its gate selected tests by the 231
  paths they had changed; the slice itself had changed 76 (AIWF-358). Every other reader of the
  range has it whole.

  A resume that does not reattach resets the branch's tree to its
  last commit, so a fresh round never builds on half-applied edits without knowing it — and sets
  the dead round's uncommitted work aside first: `git diff HEAD --binary` as
  `phases/P<id>/set-aside/r<N>.patch` (`N` the phase's last code-writer round) and a copy of its
  untracked files in `r<N>-untracked/`, which the reset leaves in the tree. The folder ignores
  itself, as `doc_phase/` does: the patch is git's raw answer, Secret data and all. The phase's
  next code-writer, whatever stage the round died in, is given the paths and told that the dead
  round's done-record in `plan.md` may describe the patch rather than the tree. A save that fails
  bails the resume rather than resetting. SecretRotator slice 051's P12 writer hit the session
  cap, the resume reset its test edits away, and the next writer rebuilt them from the dead
  session's transcript.
- **Fetch** — before the session, the driver fetches the target repo's `origin` (and every repo
  the run has touched before the push and the test phase). Nothing else in a run fetches: the driver branches
  off the **local** base and ff-merges back into it, so a repo cloned days ago keeps the
  `origin/<base>` that came with the clone, and an agent reading that ref reads the day of the
  clone — one run's executor called a sibling-repo commit that had been on `origin/main` for a
  day "absent from origin" and raised a Blocker over it. Refs only, save one move, which a project
  with `[devlock] take_origin` has made once more before its push (§ After the last phase):
  before a fresh phase cuts its branch, a base that is a plain ancestor of `origin/<base>` — no commit of its
  own, so none can be lost — is fast-forwarded to it, by `merge --ff-only` where the base is
  checked out (a shared repo's checkout included) and by ref where it is checked out nowhere.
  A base checked out in another worktree, or a fast-forward git refuses (a dirty file the commits
  touch), is left with a log line, never a bail. Ansible slice 049's P10 was cut from a `main`
  ten commits behind origin, where slice 052 had edited the same anchors, and its push needed a
  hand merge. **A base with commits of its own** — the slice's earlier phases, unpushed until
  Delivery — **takes origin at the fresh phase's start** where the run pushes that repo: a
  repo of this environment's own is rebased onto `origin/<base>` in place, a shared repo's base
  merged with it in the shared checkout, never rebased. PilotApp slice 036 diverged at P3 and its
  test phase rebased for 18 minutes over conflicts in 15 or more files; slice 031 diverged at P5
  and its test phase's rebase took 29. Left with a log line, never a bail, the phase cut from the
  base as it stands: the spec repo, which the run pushes after each commit and never rebases or
  merges (§ Protocol invariants); a project that does not
  push and a repo the plan holds, which no push will be rejected for; a base checked out
  anywhere but there, a dirty tree, a rebase or merge already under way; and a rebase or merge
  git does not finish, which is aborted — conflicts stay the test phase's, the
  backstop. A resumed phase is never moved, and a fetch that fails here is logged and the phase
  goes on. Where origin was taken, every code-writer dispatch of the phase says how many commits
  each side held and how the driver took them (`origin_taken`). Wherever `origin/<base>` still
  holds commits the base lacks — a fast-forward or a move left, or a resume after origin moved —
  every code-writer dispatch of the phase, first round and fix rounds, says how many each side
  holds and which of origin's changed paths the phase's own section of the plan names word for
  word. Agents carry the other half of the rule — never conclude a commit is missing
  from a tree you have not fetched yourself.
- **Gate** — the driver runs the target's deterministic gate itself: each gated project's
  `kc project test` with its `kc project lint` beside it (*The gate lints what it tests*, below).
  **The migration check closes the gate** where the project names one (`.aiworkflowrc`'s
  `[migrations]`, [project-contract.md](project-contract.md) § 2) and the phase's Target is in the
  repo that holds it: when the phase's diff adds a file under its `paths`, or when the phase's
  start took origin over migrations the slice's merged phases added there. It runs last, its
  command through `sh -c` from the phase's tree; any exit but 0 is a red gate, taken like any red,
  and its green never makes a gate green whose tests ran nothing. Slice 036's P1 and P5 added
  migrations that reused revision ids origin's already had, and nothing said so until the test
  phase's push was rejected; now the collision is red at the phase that made it, or at the first
  phase start that brings origin's in.
  No phase gate runs a build: a breakage is caught deterministically by the full test run, and one
  made after it by the gate of what was written then (§ The doc gate). Green is
  recorded commit+log, and the merge re-gates a head it does not cover. A red gate is measured, goes to the test-fixer,
  and only what that hands back spawns an executor fix round (*A red gate is measured first*, below;
  cap 3 gate-fix rounds, then `gate_red` bails). A red while a service the pod runs was OOM-killed,
  or a tool container was lost mid-command, takes no round: it bails `service_oom_killed`
  (§ Protocol invariants). A gate kc says **ran
  nothing** (exit 3: the target defines no tests) is neither: the phase proceeds as with no
  gate, and no green is recorded. A `gate` ruling in the plan waives the gate outright (§ After the last
  phase, operator rulings).
- **The gate covers what the diff touches** — a component Target's gate, `root`'s included,
  also runs every other kc project the phase's diff touches, after the Target's own: `kc project test --project <c>`
  each, into the same `gate_r<N>.log`, every one run so that every red is known. The diff is the
  phase's, `git diff --name-only <merge-base>..HEAD`, so what the gate covers is what the phase
  changed. A file belongs to the component
  whose directory holds it most deeply. A file no component deeper than the repo root holds
  belongs to `root`, where kc lists one, and to every other component that runs from the repo
  root, except one that names its files in `.aiworkflowrc`'s `[[component_paths]]`
  ([project-contract.md](project-contract.md)). That component takes exactly the files its paths
  match, wherever they sit, beside the component whose directory holds them, and the phase's
  tree's `.aiworkflowrc` says which they are. A file no component takes is logged as one no gate
  covers. Any red
  is the gate's red, and the fix round's prompt names the red commands; a touched component
  that ran nothing (exit 3, a `root` with no `test:` among them) is not red, nor is one a `gate`
  ruling covers, which is not run. A waived Target runs nothing at all, as
  before, and a whole-repo Target's gate — a sibling repo path, a GitHub clone — is bare `kc
  project test`, the repo's already. A root that declares no tests gates every component, touched or
  not, and each once. A frontend phase in PilotApp (2026-10-19) also added a backend endpoint
  and its tests; the reviewer was told GREEN about the frontend suite alone and ran the
  backend's itself only because it noticed (AIWF-91). A root phase in KubeCoder (2026-11-03)
  changed Go code under `worker/` and gated green on root's own suite, though its plan said the
  worker would be gated (AIWF-154). Until 0.10.97 the deepest directory won outright, so in
  KubeCoder, whose `manual` runs from the repo root beside `root`, a worker phase's change to
  `controller/tests/` gated `manual` and never root's 5133 tests; in DockerImages, `architecture`
  validates every `*/architecture.yaml` from the root and lost `git-sync/architecture.yaml` to
  `git-sync` (AIWF-243).
- **The gate lints what it tests** — beside each `kc project test` the gate runs, it runs the
  same project's `kc project lint`, into the same log: `--project <c>` for the Target and every
  touched component; root's in two steps, `--project root` and then bare `kc project lint` where
  that ran nothing, decided apart from the test's; bare in a whole-repo sibling, and in a spec repo
  that carries a manifest, after the test. The bare lint ran every component's, so none is linted
  again: `gate_projects` records each one's as `covered`, neither red nor green. A lint takes
  minutes, so root's is one command where its tests are not. A component that is there only because
  root declares no tests has no lint of its own beside its test.
  A red lint is the gate's red and a fix round, like a red test. A lint
  that ran nothing (no lint statement) is skipped: it neither reds the gate nor makes a gate
  green whose tests ran nothing. A lint an `accept` ruling covers is not run (§ After the last
  phase, operator rulings). PilotApp slices 008 (P10) and 020 (P9) gated a frontend on
  Playwright alone, so its `pnpm check` — eslint, `tsc -b`, knip — waited for the loop-tail
  sweep, while the plans said "tsc is green at this phase's gate."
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
  `.aiworkflowrc`, off by default, AIWF-318), and the full suites once a slice, at the sweep. The
  switch is read from the phase's own tree, so a sibling repo's gate follows the sibling's file.
  Where it is on, each `kc project test` of the phase's gate runs with two more variables, each
  naming a file the driver writes for that gate run beside its log:

  - `DEV_CHANGED_FILES`, `gate_r<N>_changed-files.txt`: the paths of the diff the gate takes its
    components from, `<merge base>..HEAD`, relative to the repo's root, one per line, a deleted
    file and both ends of a rename among them. Where the phase's branch merged origin's commits, the
    diff is from the origin commit it took in instead: the slice's own changes, its earlier phases'
    among them. The full test run has the suites whole on the two together.
  - `DEV_NAMED_TESTS`, `gate_r<N>_named-tests.txt`: the tests the phase's code-writers named in
    their verdicts' optional `tests`, every round's, one per line, each once. Empty where they
    named none. A `tests` that is no list of one-line names is logged and adds none; a verdict is
    never refused for it.

  What runs is the project's own choice ([project-contract.md](project-contract.md)); the driver
  reads neither a path nor a name. The lint beside the test runs as ever, and an earlier full green
  on the tree still stands for the test. The merge's re-gate selects as the phase's gate does, by
  files of its own; of the other gates the doc gate alone can select, by a switch of its own (§ The
  doc gate). The phase merges on a selection's green, which is no
  green of the suite: it is never in `gate_greens`, so no later gate takes it, and the full test run
  runs the suite. Over 22 of PilotApp's slices, 261 gate runs of both its suites, 23 minutes each under a
  lock every environment shares, found eight real reds. The price is attribution: a red the
  selection missed shows at the sweep, not at the phase that made it (§ After the last phase).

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
  same way. The copy works as the sweep's does (§ After the last phase, the loop-tail
  gate sweep): a failed test's folder first, under the same cap, in a folder that ignores itself.
  A copy that fails is logged and changes no outcome. The run on the merge base keeps no copy. The
  measurement's `copied` lists the copies, and both gate-fix dispatches name them.

  **A red the re-gate passes that is red on the base too is older than the phase.** The round ends
  there: no fixer runs, the re-gate's green is the phase's gate, and the close-out report gets an
  entry per suite, labelled as a red the full test run notes is (§ After the last phase),
  with a card request to make the suite deterministic, which names the failing tests where they were
  measured alone. A green on the base is the phase's red, a red the re-gate passed included: a red
  that passes once more is no measurement.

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
  leaves no commit and no edit: what it committed is reset away (`taken_back` on its row) and what
  it left uncommitted is discarded, ignored files kept. A `clean` is gated again, and spends no
  executor round; an `issues` is the round's executor fix round, which reads the measurement and the
  fixer's summary; a `blocked` bails `blocked` with its summary, but on a red its gate passes
  (below). The fixer belongs to the gate: it is no step of Pilot's of its own, and only the executor
  round, at its own code step, gets a why. A crash in the measurement or the fixer is resumed by
  gating again and measuring afresh (`gate_fix_open`): a fixer's session is never reattached, and
  what it left uncommitted is set aside under its own name.

  **A `blocked` on a red the gate passes stops nothing** (the operator's ruling on AIWF-335). What
  blocks a fixer there lies outside what the slice may change, a port of the test harness's or a defect
  that has its card, and the suite runs here all the same: PilotApp slice 080's P10 stopped for an hour
  on one. The measurement's re-gate is that pass, where it ran the red whole. Where the failing tests
  ran alone and none was red on the tree again, the gate runs once more, its red commands alone, since a
  pass of theirs is no green of the gate. Green, it is the phase's gate, and the phase goes on with an
  event in the close-out report: the red, what the fixer said and the logs. Red again in any of these,
  the run bails.

  **A green the driver ran is not run again on the same tree.** Every gate the driver runs — a
  phase gate, the sweep, the doc gate, a wrap-up gate in a sibling — records each `kc project`
  command that went green or ran nothing with the content hash of the tree it ran on, in
  `state.json`'s `gate_greens`, and only where the tree is unchanged after the run. A phase gate's
  test over a selection is not recorded: it stands in the measurement's re-gate of that very gate,
  and nowhere else. Nor is a doc gate's, which stands in a later run of that gate on the same tree.
  A later gate
  that finds a record of the same command on its tree takes it in place of running it, and a
  `test` also takes one across a change that runs nothing differently: Markdown files (`.md`),
  and Python files (`.py`) whose parsed tree (`ast.dump`) is the same on both sides, which is a
  change of comments and formatting alone. A `lint` or a `build` reads both (a docs build, a
  Markdown lint, a `# noqa`), so it takes one on the same tree only. A red is never recorded,
  so never taken; the spec check always runs. The row's `reused` maps each command taken to the
  run it came from. Slice 034's doc gate ran lint, build and test for 575 s over a diff of docs
  alone, minutes after the sweep had run them green.

  **A docstring is a change to the component that holds it, and to no other** (AIWF-313). It can
  be what a test reads (a PilotApp endpoint's docstring is its OpenAPI text, which a test holds
  to a committed copy), so where nothing but docstrings, Markdown, comments and formatting
  changed, the suite of each component holding a changed docstring runs, and the others' greens
  are taken; whose a file is, the gate maps as it maps a phase's diff (*The gate covers what the
  diff touches*, above). Slice 088's second sweep, over two re-wrapped docstrings in
  the backend, ran every suite for 34 minutes.

  Each of these is still a change for every suite: a Python file added, deleted, changed in mode
  or not parsed by the driver's Python; and a comment in any other language, which would take a
  parser per language. Left out: a suite that reads Markdown files or comments, a fixture or a
  docs test, is not run again after a change to them alone.

  **At the tail, a gate runs only the components that changed** (AIWF-313): the gate on a
  wrap-up's commits and Delivery's, in the primary repo or a sibling. There
  every verb, `lint` and `build` too, takes a component's green across any change that touches
  none of its files, mapped as a phase gate maps its diff. A change of text alone (Markdown,
  Python comments and formatting) still counts for no `test`. A component's own green says
  nothing of what another component's change does to it; the sweep says that, since it runs
  them all on one tree and never takes a green by this rule. So a green counts here from the
  run's last sweep of that repo on: one that sweep ran or took, or one a gate after it ran. A suite that sweep
  left red is run again. What the driver cannot attribute runs in full: a change to the repo's
  `.kubecoder/project.yaml`, a file no component takes, a component whose directory is outside the
  repo, a tree git no longer has, a run with no sweep. A file that `root` alone takes is every component's
  for a `test` where root declares none, as it is at a phase gate there: nothing else would test it. Left
  out: a suite that exercises another
  component, as PilotApp's Playwright suite boots its backend, is not run at the tail after a
  change to that component alone; PilotApp's CI runs it on the push. Before 0.10.160 the doc gate ran the bare
  verbs, and slice 082's ran the backend's suite in full after three commits to the frontend.
- **Merge** — straight after a green gate: no review stands between the gate and the merge, and
  the slice review reads the phase at the tail (§ After the last phase). Worktree clean; a base
  that moved under the branch has the branch rebased onto it first, the diff proven unchanged
  and the record's head repointed — an unclean rebase or a changed diff bails `blocked` with the
  branch left as it is and the rebase handed to the operator, and the resume takes the rebased
  branch as the one it asked for (gate re-run; [runner-state.md](runner-state.md)); then gate
  green on HEAD (re-run if it moved, the
  rebase included; red cannot merge), ff-merge into the base branch, branch deleted, stamp. A
  shared target merges instead of rebasing, in its worktree (§ The plan is the queue).
- Executor terminals: `question` pauses the run for the operator (exit 4 — the answer lands in
  the plan's rulings section and the run resumes); `action` pauses it the same way, bailing
  `run_action`, on an act outside the run the phase waits on — a person running a step and
  pasting back its output, a Job Pilot runs through a work item — and what was pasted back lands
  where an answer does, so a stop the plan designed never goes through an error's diagnosis;
  `blocked` is an error bail.

## After the last phase

- **The split step** — once per run, when the plan's last phase has merged and before the sweep,
  the driver fixes what the run grew. The refactor check (`tools/refactor_check.py`) counts
  everything the stage repo's `[refactor]` table holds to a bar
  ([project-contract.md](project-contract.md) § Refactor), as the table reads at that moment, not
  only the slice's diff: the files over its limit, in that repo and its spec pages, and with
  `qlty = true` the functions at or over its complexity bar and the identical code, in the
  repo's source. The doc phase, the fix phases and the wrap-up all write after the count, so a
  count of the diff would miss what they grew. A sibling repo's own table is that project's
  runs' to count.
  - **A split phase per Target.** Each Target holding a finding gets one phase at the end of the
    plan's phases, its `Target:` line, and the check's text: the findings by kind, each kind with
    its brief, the check's own (`KINDS`). Behaviour never changes: a file is split along its
    seams, a function is cut along the jobs it does, and of identical code one copy stays, which
    every caller uses. The title names what the phase does for each kind it holds, in the check's
    order: `### P<n> — Split the files over <limit> lines, cut the functions at complexity <bar>
    or over and merge the identical code in <Target>`.

    A finding's Target is where its file is: a repo file's is the component that holds it, as
    the gate maps a diff (§ The per-phase round), the first in `kc project list`'s order where
    several do, `root` where none does. Identical code goes by its first copy's file. A spec
    page's is the spec repo, `../<SpecRepo>`. Like a fix phase, the split phase goes on
    `state.json`'s record first (`refactor`, [runner-state.md](runner-state.md)), then into the
    plan, committed in the spec repo, and spends no generation. It is no `appended_phases`
    entry, since a phase there is rework to the labeller.
  - **It runs like any phase**: its writer on the first round's contract, the gate, the merge, the
    stamp. The gate's suites show behaviour unchanged, and the slice review reads the phase with
    the rest: a split moves code, and a cut or a merge rewrites it. Either is a judgment the
    suites cannot make (a suite passes on `test_x_part2.py`), and a phase after the one review
    would go unreviewed (`docs/research/file-size-plan-2026-12-12.md` § Why it runs before the
    review).
  - **The driver counts again** once every split phase has merged, once, and appends no second
    split phase. What the count still finds, which its writer left as the brief allows, is a
    close-out decision the driver writes, each option worded as a `fix now` the fixes pass makes
    once ruled (§ The fixes pass):
    - a file left whole as one unit: exclude it from the table, recommended, or split it;
    - a function left whole as one job: allow it in the table's `allow`, recommended, or cut it;
    - identical code left as copies that must stay apart: allow it in `allow`, recommended, or
      merge it.
  - **A check that cannot count is a stop**, never a pass: a `.aiworkflowrc` the run's own work
    broke, a glob git refuses, no spec repo where `spec_paths` names pages, and with `qlty = true`
    no `qlty` on the PATH, a qlty that cannot run, or a tracked `.qlty/`. It bails
    `protocol_failure` with the check's fix, and the resume counts again.
  - **Once is once across resumes.** A resume appends no split phase the record holds twice,
    counts again only where the second count has not run, and enters no finding twice. With no
    table the count finds nothing and nothing changes; the record says only that the step ran.
  - **A plan with no phases is the split step's.** `/dev:refactor`, the ad hoc refactoring run,
    writes such a plan, so the count is its plan. The driver starts on a plan with no phases only
    where the check finds something, and refuses it, as a plan with no work, where the check finds
    nothing or cannot count. The step then runs at once and plans the whole run. `--dry-run`
    prints the split phases it would append, each with its `target=` line, so the start's push
    ask names their repos.
- **The full test run**, `gate_sweep` in `state.json`. Once the plan's phases
  and the split phases have merged, the driver itself runs
  `kc project lint` + `build` + `test`, per component so every red is visible (component sets
  re-read at sweep time), across every repo
  in `state.json`'s `bases` that carries a kc manifest (spec repo excluded). In a project with
  `[devlock] take_origin` it takes a moved origin first (*Origin before the push*, below). Full
  logs land in `<slice>/sweeps/r<N>/`, and the record is commit-stamped in `state.json`.

  **A run that holds no red stands for the rest of the run**, whatever merges after it: a later
  phase has its own gate, and so does what the wrap-up fixes. While any commit had the
  suites run whole again, they ran some five times a slice. A run in which nothing ran holds no red
  either, but proved nothing, so it is made again once a HEAD it covered has moved. Any other is
  made again only

  - after something was done about a red in it: a swept HEAD moved, or a red phase it had appended
    has merged (below);
  - where the `gate` ruling that waived one of its rows was withdrawn;
  - before the push, where the driver took origin's commits into a repo of the run since, at a
    phase's start or for the push: one the run never covered too, which a later phase was the first
    to touch, and one with no manifest whose files another repo's component runs over. The take goes
    on record before the base moves, so that no stop between the two loses it. No review waits for
    that one. It runs in the repos origin came into. Any other keeps its rows, the commit they are
    of and its greens (`since`), as a green on an unchanged tree stands whatever a sibling repo
    holds: PilotDeploy's origin moves with every green build of PilotApp's, and would have
    PilotApp's suites run whole again under the devlock for a line of image tags;
  - after the wrap-up, where its gate met a red of the base's and a repo has moved since the run
    (below, *Whose a red is*): in the red's repo and in each that moved, the others' rows kept in
    the same way.

  A run made again takes, row by row, a green an earlier gate recorded that stands on the row's
  tree (§ The per-phase round, *A green the driver ran*). A command kc says ran nothing (exit 3, no
  statement for that verb) is its own row, `nothing ran`: it neither reds the run nor holds the
  push, and the green stance claims only the rows that ran. A run in which nothing ran at all is
  unverified, not green. Rows a `gate` or `accept` ruling covers are shown as waived or
  accepted and don't count as red (below). **A red `test` row is run once more, and what each run
  left is kept.** Right after each component's test command the driver copies the
  `test_results.md` that run wrote — the component's directory first, then the repo root, only a
  file the command changed — into `sweeps/r<N>/` as `<Repo>_<component>_test_results.md`: two
  suites writing one file at the repo root no longer overwrite each other's cause. On a red run
  it copies the component's Playwright `test-results/` too (the files that run wrote under a
  50 MB cap, a failed test's folder first — one holding Playwright's `error-context.md` — then
  the rest, each smallest first: a passing test's logs once filled the cap and left the failing
  test's `backend.log` out; the folder ignores itself, so none of it reaches the spec repo),
  then reruns the row's failing tests alone where its run listed them, and the same
  `kc project test --project <c>` whole where that reproduced nothing (below), and keeps that run's
  files the same way. The row stays red either way and is marked `RED (reproduced)` or `RED (flaky: passed on re-run)` — a flaky row is reported, never dropped: one
  apparent flake was a real bug in a template's test setup. Lint, build and waived rows are not
  rerun, and neither is a red that a container's death explains: its row names the container (§ Protocol invariants).

  The slice review and the test phase both receive the run as deterministic fact, with each repo
  named whose base moved since, and agents do not run a green suite again. Neither is ever handed a
  red to route, under one principle: **a branch whose gates are red is not pushed**. The incident
  this front-loads: a known-red docs build "owed to the doc phase" was let through, pushed by the
  test phase, and failed in CI — a spent test session and a failed build for a fact knowable once
  the last phase had merged. The run is made before the devlock is taken, but for origin's commits
  that arrive under it.

  **A red row's rerun is its failing tests alone** (AIWF-314), as a red phase gate's measurement is
  (§ The per-phase round). Every `test` command of the sweep runs with `DEV_FAILED_TESTS`, the list
  beside the row's log. Where the red run listed 1 to 25 tests, the driver runs the same command on
  the same tree with `DEV_RERUN_TESTS` naming that list, into `…_test_rerun_tree.log`. One listed
  test red again makes the rerun `red`, reproduced, whatever the command exited with, and the whole
  suite does not run again. Until then the rerun was always the whole suite: 14 of them took
  PilotApp 121 minutes.

  Where one went red again, the same list then runs on the commit the repo stood at before the
  slice's first phase merged there, as a red gate's runs on the merge base: in a linked worktree set
  up and removed after (`<NNN>-sweep-base`), into `…_test_rerun_base.log`. Each test is placed by
  the two runs as the gate's are, `phase` here meaning the slice's work. The row's mark counts the
  tests red again and those of each placement. With no landing of the slice in that repo on record, or a
  run there that measured nothing, nothing is placed and the tree's result stands. None of these runs
  is a green of the command.

  **Where none of the listed tests went red again, the whole suite runs again**, once, into
  `…_test_rerun.log` and with `DEV_FAILED_TESTS` as it first ran, and its outcome is the rerun's:
  green is the flaky mark, red `reproduced in the whole suite`. A test may pass alone and go red in the suite every
  time, from what runs beside it, and a red the driver notes (below) lets the run go on with the
  suite never green on the tree, so a pass of the tests alone is never the rerun. It stays on the row beside it, each
  test `suite_only`, and the mark says both. Nothing runs on the commit before the
  slice in the full run itself then. The whole suite runs again the same way where the run left no
  list, an empty one or one of more than 25 tests, and where the run of the list measured nothing, by
  the gate's own rules: it timed out, left no list, went red on none of its tests, or lost a tool or
  a container.
  The reason is logged, but for a project that lists nothing. A whole rerun that times out is its
  outcome, not a bail.

  A suite can go red again on another test than the first time: 5 of the 36 full re-gates counted
  for the phase gate's measurement did. So where both whole runs left a list, the mark and the
  test-fixer's dispatch say which of the first run's tests were red again and
  which are new in the rerun. Only a test red in both and green alone is said to pass alone and fail
  in the suite.

  **A red `test` row in a repo whose phase gates select is put on record** (AIWF-318). Each red one
  a container's death does not explain is logged and added to `state.json`'s `selection_reds`: its
  command, the tests it listed, the phase gates that had run that suite over a selection, its rerun's outcome, and what the test-fixer made of it (below). It is what the choice
  to select is judged by.

- **A red full test run** — each red is routed by the driver's own rules, with no session asked
  (`red_run.py`). A row a ruling covers is no red. Of the rest:

  | The red row | What the driver does |
  |---|---|
  | a `test` row, in a repo that is not shared | the test-fixer's round, whether the rerun reproduced the red or passed |
  | a `lint` or a `build` row | a red phase on the row's component |
  | a row in a shared repo | a red phase: a fixer's commit cannot be taken back out of a tree that holds other sessions' work. A suite the driver's own runs put before the slice is noted instead |
  | a row of a component whose files another repo holds | a red phase on that repo (§ The plan is the queue) |
  | a row a container's death explains | the run bails `service_oom_killed`; the resume makes the run again |
  | a row that had its red phase | the operator's question, wherever its red is measured now |

  **The test-fixer's round** is one session in the row's repo, on the base branch the run was on,
  one row after the other, before any phase is appended: one round per suite per run, Delivery's
  reds counted apart (*Delivery*, below), and another on a red that was noted and that nothing places
  now (*Where a red belongs*, below). Mechanical
  work goes there first: a test that still pins what the slice changed on purpose was seven of the
  eight real reds of 22 PilotApp slices, for each of which a phase takes about half an hour. Its
  dispatch carries the command, the runs' logs, lists and copies, the tests the run listed, what
  the driver's runs of those alone came to and how to run a list the same way (neither where no
  list ran), which phase gates ran a selection of that suite, every merged phase's handover, the
  range each phase landed in that repo (its Secret data and `Never print:` paths handled as the
  phase gate's fixer's), and the commit before the slice. The driver runs everything again after
  it, so it runs the failing tests and not the suite. Its verdict adds two fields to the phase
  gate's: `placed`, where its measurement put the red (`before_slice`, `in_slice` or `unplaced`),
  and `target`, the Target the fix belongs in, where a component's bare name is that of the repo
  the fixer worked in. It is held against its commits as a phase gate's fixer's is (§ The per-phase
  round), and comes to one of these:

  - `clean`, its fix committed: the full run is made again. No phase, no generation. The fix counts
    while it is in the tree: with the repo back on the commit the red was found on, by hand over a
    stop, the red is routed as one with no fix.
  - Not settled, and the slice's own: what it committed is taken back, and the red is a red phase's.
    That is what its verdict reports. Any other commit made on the base meanwhile is put aside before
    the base goes back ([runner-state.md](runner-state.md) § Resume and crash recovery).
  - Not settled, and older than the slice or placed nowhere: the red is **noted**. The close-out
    report gets a defect entry with a `card:` proposal, one per suite, so it comes to the operator
    as a card request. The row reads `RED …, noted (close-out <id>)` on the commit that run was
    made on, the push is not held, and no phase is appended. A later commit in that repo, another
    suite's fix among them, is a tree nobody judged: a red there is measured and routed again, and
    noted again under the same entry only where that places it before the slice, or it passed on its
    rerun. A note covers the suite's tests and never a container's death.
  - `blocked`: what it left in the tree is taken back first, and that goes on record (`settled`), so that
    whatever comes into the tree over a stop behind it stays. Then the run bails with its summary. What
    blocked it is outside the tree, so the record is
    dropped and the resume makes the run again on the same commits; a suite still red there has its
    round then. On a red that passed on its rerun a `blocked` stops nothing, as at a phase gate (§ The
    per-phase round): its placement routes the red, and an event in the close-out report has the
    fixer's words and the entry or the phase the red went to.

  **Where a red belongs** is measured, never argued. The fixer's measurement of that very red
  comes first: the slice's where one of the failing tests is. Where it placed nothing, the driver's
  own runs of the failing tests do, by the same rule: older only where every one is. What the fixer
  found of the suite in an earlier run places nothing, since it measured another red on another
  commit. Where neither places a red that reproduced, as after a round whose verdict names no place,
  or for a suite red again since its round, in a project whose tests list no names or where the list
  was no use, the driver measures it before it buys a phase: the suite whole, once, on the commit
  before the slice, into `…_test_base.log`, and held against the runs on the tree as a red gate's is
  (§ The per-phase round, *A test command's red on the base*). Red there on the same tests, it is
  older; green or red on others, it is the slice's. A run there that measured nothing, or is red with
  nothing that tells the two reds apart (`unread`), leaves it the slice's, so that none goes out
  unlooked at: the suite may have been red before the slice for another reason, a checkout beside
  the repo that the worktree lacks. A red that passed again and that nobody placed is
  noted. **A suite that was noted before and that neither places now has one more round of the
  test-fixer's, on this red.** The run is made again whenever another suite's fix or origin's commits move
  the repo, and the older red comes back each time: a phase bought for it is gated on that same suite,
  which it cannot make pass, and noted by what was found earlier it may hide a new red beside it.
  A pass is no measurement: PilotApp slice 038's P7 put a deadlock in
  the database pool, red in 7 of 14 full runs after it and in none of 5 before, that was called a
  flake under load and hidden by a raised timeout until someone counted the reds per phase, about
  three hours of a 9.5-hour run; slice 039's product regression was called a flake on one pass and
  went out with the branch. The code-writer and the test-fixer hold the same presumption, and the
  test-fixer raises no timeout at all ([code-writer.md](../agents/code-writer.md) rule 7,
  [test-fixer.md](../agents/test-fixer.md)).

  **A red phase** is appended by the driver as a split phase is: on record first (`red_phases`),
  then its section at the end of the plan's phases, committed in the spec repo. It spends no
  generation. It is on record as soon as its red is known to be a phase's, before the next row's
  fixer starts, and the sections follow together once every row is routed. A stop in between, a
  `blocked` fixer's among them, leaves the phase owed: the resume appends it before anything runs
  again, whether the suite would pass by then or not. There is one per Target,
  `### P<n> — Resolve the full test run's red in <Target>`:
  the Target the fixer's verdict names where the driver can resolve it, else the row's component.
  Its body names each red command, what its runs left, the driver's measurement and the fixer's
  hand-back. Its writer works failure-first, sees the red before it changes code, and keeps the
  failing test as the regression test; where the red does not come it changes nothing and says what
  it ran. The phase is gated and merged as any, but for the commit a red at its gate is measured on:
  the one before the slice, which once origin was taken in is on origin's side of the slice's commits
  (`slice_starts`): a red that origin's commits brought is not the slice's. Its merge base is the tree its red was found on, so a race of the slice's
  would be red there too, and pass as older than the phase. The full run is made again after it, also
  where the phase changed nothing, and the slice review reads the phase with the rest.

  **One red phase per red row per run.** A row red again after its red phase stops the run with a
  question (`red_question`, exit 4), one ask per row, that names the phase, the measurement and the
  Target a further phase would have. Where the red is measured by then makes no exception: the
  driver's one run on the commit before the slice can be red by chance, and the test the phase was
  for would go out noted. Its three courses:
  - **fix once more**: the resume appends one further red phase, and red after that asks again. The
    phase is on record before another suite's fixer commits. The answer is for the tree the question
    was asked on: with a commit since in a repo that is not shared, the operator's own fix or a phase
    they added to the plan, a red asks again too. Where another session's commit in a shared repo has
    the full run owed again, the phase is appended first, since that run could pass by chance;
  - **go on**: the answer lands as a `- accept <target> <verb> — <why>` bullet under `## Driver
    rulings`, which the bail's details give, and the row is accepted, that component alone. An answer
    of go on with no bullet written costs one phase, and the question comes back;
  - **stop the slice**: the run stays stopped.

  A stop in a fixer's round is finished first by the resume, before a phase runs or anything sweeps,
  since the fixer may have moved the HEAD its red was on: under the same number its session is
  reattached or its verdict taken, and one already ruled on is not run again. A red that round found
  to be a phase's goes on record then too, since the next full run would not know what it measured.
  A round that runs out of time has its leftovers taken back before the run bails `timeout`, and the
  resume routes the red. One stopped before it had a session starts from the base as the resume finds
  it, so that a commit made there by hand is no part of what is taken back.
- **The slice review** (AIWF-290) — one fresh **code-reviewer** over every merged phase no review
  has read: the whole slice, the first time, after the full test run. It replaced
  a review of each phase before its merge: a phase is the gate, merge and rollback unit, and the
  review reads the finished work once, as the reviewer of a pull request does. **It starts on a
  full test run that holds no red** (above), and no round after the first has the suites run again:
  round 2 and later start on the fix phases' own gates. A run
  where nothing ran is unverified, and the review is told so. Its dispatch carries:
  - **the diff, written by the driver**: one file per repo under `<slice>/review/diff_r<N>/`, a
    section per phase — `git diff --stat`, then the phase's own diff over the range it landed
    (`landed`, never the base branch since the slice began, which in parallel lanes carries the
    other lanes' merges), the spec repo's `slices/` tree held out. For a phase that merged origin's
    commits (`landed.origin`) it is the phase's head against git's own merge of the two instead, the
    tree `git merge-tree` writes: the conflict resolutions and the phase's own edits, each conflict
    with both sides on the removed lines, and the section says so and lists the conflicts. Of the
    172 files in PilotApp slice 052's P19 that leaves 22. Then come **the commits a phase made
    outside its Target**, each a section in the file of the repo it is in: those its writer's
    verdict reports (`commits`), and those its `Review: <file>`
    ([plan-template.md](plan-template.md)) gained since the phase began. RecipeImportServer slice
    004's P3 targeted the backend and moved a golden card in the spec repo, which can turn a suite
    green by itself, and the review's files had no word of it (AIWF-342). In a shared repo and the
    spec repo the writer's word is all that credits one, never a range over that repo, where other
    sessions commit (*The doc phase*, below). In every other repo of the run the driver finds what the
    verdicts leave out (*Whose a commit is*, below), and the section says that no verdict names it;
    a commit on the phase's own branch is in its range already. A ledger line naming two distinct
    commits for one clone is no pair: the dispatch shows it for the reviewer to find the phase's
    commit — slice 055's ledger named each bump's parent after it. A commit the driver cannot diff
    is a row that says why: no checkout, no such commit, a root or a merge commit, a report that
    names none. A phase that changed nothing the driver could diff, with no commit outside its
    Target, is stated as such — one Ansible phase's work sat in 13 scratch clones while its Target's
    range was empty. Every section is redacted: every line inside a Secret's `data:`/`stringData:`
    stubbed as `[Secret <name>: N data lines]` by `tools/redact_secrets.py` (slice 050's range
    printed five removed Secrets' CA keys and passwords to a reviewer that ran `git diff`), and a
    phase's `Never print:` paths held out of its sections, those over its commits outside its Target
    too, and out of these the paths of each phase that landed in that repo. A section that comes out
    empty by that is a row that says so. The dispatch gives the context command's shape over the
    paths. A section the redactor cannot redact bails `redaction` before the reviewer is spawned
    ([runner-state.md](runner-state.md));
  - **what the run's own rounds committed on the base branches**, closing each repo's file as it
    closes the doc phase's (below, the same section and the same rule of credit): every commit a
    test-agent round or the test-fixer on a red of the full test run reported before the review is
    dispatched and no earlier review was handed. No phase's range carries them, and the
    test-fixer's, which can change what an existing test asserts, is there before the first review.
    A repo with such commits and no phase's section gets its file for them. A commit a phase's range
    carries, or that it made outside its Target, is left to that section. The `Never print:` paths
    of every phase that landed in the repo are held out of the section. A reported commit the driver
    cannot diff is a row in the dispatch, as it is in the doc phase's; a round that reported no list
    of commits is not. `review.own_commits` records which commits a review was handed, before its
    session: a later review gets the new ones alone, and a review dispatched again under its number,
    by a resume or after a `blocked`, the same ones again. **Such commits start no review**: with no
    unread phase none runs. Once the test phase is over the log names those no review was handed,
    and nothing else is done for them. The wrap-up's commits are none of them: what it fixes has no
    reviewer ([close-out.md](close-out.md#the-wrap-up));
  - **the full test run's report as fact**, the gate paragraph the review used to get from each
    phase's gate: green rows are not re-run; a noted row is no finding; the repos whose base moved
    since the run are named; a repo of a commit outside a Target that the run did not cover is named
    unverified;
  - the plan, `verification.json`, the repos' conventions, and every phase's skills.

  The reviewer may split its reading across sub-agents
  ([code-reviewer.md](../agents/code-reviewer.md)), and runs under a 2-hour timeout. A
  `blocking` tag needs an anchor from the closed list in the reviewer's contract (no anchor is
  advisory by construction), and the verdict reports every finding machine-readably — Target,
  severity, impact, category, anchor — which the driver persists into `state.json`'s history.
  **Which findings fund a fix is the driver's rule** (`review_call`), read off the round and the
  verdict's findings, with no session asked. A review starts a **cycle** at round 1; round 1
  funds every finding tagged blocking; from round 2 only a finding tagged blocking on an anchor
  other than `none` funds one, whatever its severity, and with none the slice goes on. Round 3 is
  the last the loop funds from on its own: a finding that clears the bar there goes to the
  operator as a question (`review_question`, exit 4). So does a `critical` verdict at any round,
  and, from round 2, a verdict whose findings the driver cannot read.

  **A Major or a Blocker on the anchor `failing-test` or `coverage-gap` counts as tagged blocking,
  whatever its tag** (AIWF-315), at every round and under a `signoff` too, unless its category is
  `comment-prose`: comment wording drives no round. Those two anchors name a failing test and a
  criterion the diff leaves uncovered. `contradiction` does not say whether it names a criterion
  or a line of the plan, so the reviewer's tag stands there. PilotApp slice 094's reviewer
  anchored a Major on a failing test, wrote that it departed from a criterion and tagged it
  advisory, and no fix round was funded; of that project's 64 Majors on the anchor, 60 were tagged
  blocking. The review file and its findings on record keep the reviewer's tag. The driver's
  reading stands beside them, `raised` on the review's history row, and in `log.txt`, the fix
  phase's section, its writer's dispatch, the next review's and the question.

  **A funded finding becomes a fix phase.** The driver appends one phase per Target holding a
  funded finding, at the end of the plan's phases — the next number after the plan's highest,
  `### P<n> — Resolve slice review <N>'s findings in <Target>`, its `Target:` line, the
  `Review:` and `Never print:` lines and the skills of the reviewed phases on that Target, and a
  body naming the review file and the funded ids — commits it in the spec repo, and loops. It
  spends no generation. The phase runs like any other — writer, gate, merge, stamp — its writer
  dispatched under the review-fix contract: **failure-first**, a finding with an executable
  anchor witnessed (the failing test written, the claimed repro run) before any code changes;
  witnessed, the test rides the fix as its regression test; unable to fail, the finding is
  **refuted** — no code change, the record appended to the review file and a Notable-events entry
  with the refutation evidence written to the close-out report by the driver, never
  relitigated. A fix phase resolves its funded findings alone: advisory findings stay in the
  review file and the close-out report (the wrap-up mops up the mechanical ones). Each
  finding's `target` routes it; where the reviewed phases share one Target, every finding goes
  there. A funded finding whose Target matches none of the reviewed phases' gets the reviewer's
  session nudged once to name it, and still unmatched it is a verdict the driver cannot route:
  the question. Then comes review round N+1 of the
  cycle, over the fix phases alone, the rest of the slice its context. Fix phases that changed
  nothing and refuted every finding they were funded for settle the cycle with no review.

  **Work that lands after a cycle closed** — the test phase's phases, a red phase, an
  executor's flaky-test phase, an operator's edit — gets a cycle of its own at the next tail,
  from round 1, on that work's own gates; the cap of 3 rounds is per cycle. `state.json`'s `review`
  records which phases a review has read ([runner-state.md](runner-state.md)). The question
  names the findings and offers three courses, a fourth after a `critical`. The answer is the resume's first
  work, ahead of a phase that the operator added with it, which gets a review of its own then:
  - **fix once more**: the ruling lands in the plan's rulings section, and the resume appends
    the fix phases for the findings the question named, without reviewing again; the review
    after them is ruled by its round's rule, so past round 3 a finding that still clears the bar
    asks again;
  - **go on**: the answer lands as a `- proceed R<N> — <why>` bullet under `## Driver rulings`
    ([plan-template.md](plan-template.md)), which the resume reads, and the slice goes on with
    review N's findings recorded. Such a bullet already in the plan answers the question before
    it is asked. An answer of go on with no bullet written costs one fix round, and the question
    comes back;
  - **take it out**, after a `critical` alone: for what a commit must not carry and no later one takes
    back, a secret or what the project's rule for a public repository forbids. The run-slice session
    takes it out of the commit that has it, among those origin does not have, and writes
    `- rewrite R<N> <finding ids> — <why>`. The resume funds no fix phase for those findings and one
    for each other the question named, and an event in the close-out report says what was done. The
    driver's record of the slice's commits follows them to what they became, by author and author date
    (`tools/history_rewrite.py`), so that the doc phase is not handed the old diff with the text in it: at
    any resume, whether or not a ruling says that the history was rewritten.
    A range it cannot find again goes off the record, and the dispatch says that the phase has none. **The
    ruling is held against what the commits say**: where each commit that the review read in the finding's
    repo is still there with its message and its lines, moved by a rebase or not, the run stops
    (`blocked`), and so it does over an id that the review did not find. It is read before a `proceed` for
    the same review: the two together have the slice go on with the findings the first does not name;
  - **stop the slice**: the run stays stopped.

  Findings the slice goes on with unresolved are never lost: they stay in the review file, and
  the driver records them in the close-out report with their listing — the findings a round left
  unfunded while funding others among them, once the cycle closes. That entry's trigger and
  impact are `unknown`, so the wrap-up looks at it.
- **Wrap-up** — once a run, when the slice review is over and before the docs are written: what
  writes is finished before anything goes out. One `dev:wrap-up` session reconciles the close-out
  report, settles what is owed before the push and the test phase, and works through what the
  table gave it ([close-out.md](close-out.md#the-wrap-up)). It runs whenever the report holds a
  live entry, since reconciling is its job, and has no switch.

  **Its commits sit on a branch of their own**, `phase/<NNN>-wrap-up`, cut from the base branch
  in every code repo the slice touched and the plan does not hold, the primary included. In the
  spec repo it commits as every agent does, on the branch checked out there: the store, a
  criterion it reworded, a fold into another slice, and prose of the spec repo where a phase
  targeted it. Its dispatch carries the report and the tool, its work list with what is owed under
  it (`close_out.py worklist`), what counts as mechanical residue, and per repository the path, the
  branch, the files the slice changed there and what it checks its own fixes with: the targeted
  tests of what it changed, and the `lint` and the `build` of the component. The files are those of
  the ranges its phases landed and of the commits its own rounds reported, as in the slice review's
  diff files, so what origin brought in is not among them; more than forty go into
  `wrap_up_files.txt` in the slice folder. It is handed no diff. One it reads itself goes through
  the redactor, with the `Never print:` paths of the phases that landed there held out: the
  dispatch gives the command and the paths. It runs
  no suite: the driver's gate behind it is the one full run (AIWF-313). In PilotApp's slices 075
  to 094 the session ran a component's whole gate in all 13 wrap-ups that changed code, 13 to 21
  minutes, then the driver ran the suites again, and neither of its two reds was a fix's.

  **Its gate** runs on those branches once the session has ended: in the primary repo the doc gate
  (§ The doc gate), and in every other repo it committed to the same commands under the same rules,
  `kc project lint` + `build` + `test` over the components it changed, but each suite whole. Where
  the doc gate selects, the dispatch says so: no
  full run follows before the push, so every existing test a fix can break is among the tests the
  session runs. Green, each branch is fast-forwarded into its base, locally: the slice's push
  carries it.

  **Whose a red is, a live run says.** A command that goes red or times out with its commits is run
  once more on the same tree, and green there it goes on: PilotApp slice 031's gate went red on one
  test of 497, a timeout, and one sample dropped five fixes the continuation then redid, about 55
  minutes. Red twice, the same command is run on the base without the commits, over the same
  selection where the gate selects. That run is always made, and no green an earlier gate left
  stands in for it: slice 084's wrap-up went on two flakes held against a green from hours before,
  with two verified fixes in it (AIWF-335).
  - **Both runs with the commits listed their failing tests, and none is in both lists**: the red is
    nobody's, whatever the run without them came to. Slice 084's two runs were so, on one test and
    then on another. It is a flake.
  - **A test in both lists** is the wrap-up's, and it is left out (below), unless the run without the
    commits shows that very test red as well, or the full test run noted it: a flake that run saw is
    red twice in a row now and then, and green once without the commits. A run there that left no list,
    was cut short, timed out or ran no test measured nothing, so it shows nothing as the base's.
  - **One of the two left no list**: each is held against the run without the commits as a phase
    gate's red is against the merge base's (§ The per-phase round, *A test command's red on the
    base*), and against what the full test run noted, by the tests it named. `no_test_ran` and
    `other_red` are the wrap-up's, `red` is the base's, and so is `unread`, where no run names a test.
  - A `lint` or a `build` is the base's where it is red there, and a timeout where all three runs
    timed out. Green without the commits, or anything these do not tell apart, is the wrap-up's.

  A red that is not the wrap-up's leaves nothing out, which would hold the push on every entry it
  settled: the gate passes over that command and goes on to those behind it. What becomes of it is
  settled with the stage, left out or not:
  - A red the full test run noted has its entry, and no run is made again for it, whatever moved
    since. It is that one by its tests, or where nothing tells the two apart (`noted`), as before the
    push (*Delivery*, below). A red on another test of the same suite is another red: the entry it
    comes to leaves out the noted tests.
  - A flake, and a red of the base's with every repo where the full test run was made, are entered as
    a defect with its `card:` proposal.
  - A red of the base's **once a repo has moved** since that run has no entry. A phase that merged
    since can have made it, a review's fix phase that breaks a build no phase gate runs, or one in the
    repo beside, which the suite reads, and no full run has seen those trees (`moved`). So the full
    test run is made again at once, before the docs, on the base as the wrap-up leaves it
    (`red_since`), and a red there goes the way of any (*A red full test run*, above). A command green
    there was a flake after all, and is entered as one. A repo that run never covered counts as moved.
    The wrap-up is over by then and does not run again.

  **The wrap-up is never a reason to stop a run.** A timeout — whatever the session had
  written by then — a missing or invalid verdict, a `blocked`, changes it left uncommitted, a
  commit it made outside its branches, which keeps a branch of its own, a red of its own, or any error the
  driver itself meets in the stage is a *soft failure*: all of its commits are left out, in
  every code repo, the repos whose gate was green included — the branches stay, unmerged, for
  whoever wants to read them — what it wrote in the store and `verification.json` is taken back
  (below), the
  failure is entered in the report as an event that names the branches, and the run goes on. The
  event also names what is still owed before the push or the test phase, since the run stops on
  that (*The hold*, below). In a shared repo a base that moved while the wrap-up worked, and an
  uncommitted edit, are another session's: neither is held against it, and both stay. What
  it committed in the spec repo beside those two
  — a fold, prose — stays where it is: that tree has no branch of the wrap-up's to leave
  behind. Each entry it was given, or changed in reconciling, gets the run loop's note, read off
  the store as the
  wrap-up left it: what it did there — fixed it in a commit, which stays on its branch, struck,
  folded, marked or relabelled it — why its landing was left out, and that the entry is back as
  it stood; or, where it left no mark on one it was given, that it did not. The entry's section opens
  with that note
  (**Reached, not landed.** or **Not landed.**) in place of **Not reached.**, which would say
  nobody looked at it ([close-out.md](close-out.md) § Lifecycle). Where the wrap-up left commits
  on its branches, the event asks to land them: its proposal is a `fix now`, and its `left_out`
  keeps the branches and the store as the wrap-up left it, committed before it is taken back.
  Agree has the fixes pass land them (§ The fixes pass). A repo it would branch that holds
  uncommitted work is a soft failure before anything is dispatched.

  **Taken back is what the wrap-up wrote, and nothing else** (`take_back.py`). Others write in the
  same two files, over a stop above all: the operator adds a phase with its criterion, enters an
  entry, strikes one.
  - In the store the signature tells. What is signed `wrap-up` goes: its entries, notes, marks,
    strikes, restatements, and the fields and the labels it was the last to change, each on its
    own. What anyone else signed, or nobody, stays, also on an entry both wrote on. The id of an
    entry that goes is not given out again.
  - **What has an entry owed stays**, before the push or the test phase: the relabel or the
    amendment that makes it so, a last word of `--unsettled` on it, and an entry of the wrap-up's own
    that is owed. That is about the slice's commits, which stand, and nobody else may read them for it
    before the hold does. The wrap-up's strike and its clearing note go all the same, since the fix
    behind them does not stand. So an entry that is owed without the two is live again.
  - In `verification.json` nothing is signed. One reworded goes back, one the wrap-up took out comes
    back and one it added goes, unless it is otherwise than when the session ended
    (`wrap_up.reworded`, `added` and `removed`), which is by hand. Where the driver died with the
    session, that is not on record: every one worded otherwise goes back, every one that is missing
    comes back, and one that came since stays. The operator's own rewording can be among them, so an
    event of the report has each criterion's two wordings and the spec repo's commit that holds the
    file as it stood until then. The log names each in any case.

  An account session limit is waited out and the session redispatched, as for every role. A gate's
  `service_oom_killed` (§ Protocol invariants) is the one bail the stage lets past: the memory is
  the operator's. After that bail, an interrupt or a crash, the resume's first work, before any
  phase runs, is the wrap-up's: one whose gates were green is landed, and any other is undone — its
  branches deleted, what it wrote in the store and `verification.json` taken back — for the stage to
  start over when the run gets to it. Where either file does not read by then, as after a hand edit
  with one comma too many, the resume stops first (`protocol_failure`, the file and the parser's
  word) and leaves it as it is; one that a wrap-up left broken at its own end is put back whole. What
  was made on a branch or in a tree by another hand is put aside, or its base takes it
  ([runner-state.md](runner-state.md) § Resume and crash recovery). The
  session leaves its `history` row whatever its outcome.
- **Doc phase** — after the wrap-up, so that the docs are written once, from the code as it goes
  out. Auto docs: one `doc-writer` session told to read the
  slice-doc-plan doc (`.aiworkflowrc`'s `doc_phase.plan`) and execute it — the doc surfaces that
  already describe the changed behavior, brought up to date from the whole slice's diff, single
  pass, manual + dev docs together, on its own branch, **never pushing**. The writer may survey
  the doc tree through sub-agents it yields for, grounds and writes every page itself, leaves
  every fact the same on each surface that states it, gates once and commits
  (`agents/doc-writer.md`). The phase
  carries no slice task and owes no acceptance criterion: a doc change a requirement names is a
  phase of the plan ([plan-template.md](plan-template.md)), merged before this point like any
  other — unless the slice-doc-plan doc gives that kind of doc work to this phase, which then
  does it as the doc plan says, but for a doc the run itself works from, which a code phase may
  have corrected already (the same page).

  **Its dispatch** carries the driver's deterministic facts, in the phase digest's spirit: the
  slice's diff **on disk**, one `<slice>/doc_phase/<repo>.diff` per repo a phase merged or
  committed into, a section per merged phase (`git diff --stat` on top, then the diff, over the
  phase's landed range — its branch's merge base as it merged to the head that fast-forwarded
  the base — with the spec repo's `slices/` tree held out; never the base branch since the slice began,
  which in parallel lanes carried the other lanes' merges and the slice's own run record, and
  never HEAD, which is the doc branch, so a redispatched writer's own commits never read as
  shipped work) and, after its repo's landings, one per commit a phase made
  outside its Target — the slice review's set, over the commit's parent to it, a commit a landed
  range already carries left to that range's section (AIWF-67: slice 057's two runbook
  corrections were on the doc branch and in no section), and, closing the file, one section
  for the slice's own commits after its phases: each commit the test-fixer on a red of the full test
  run or a test-agent round (its sub-agents' commits among them) reported in its result file's
  `commits`, and each the wrap-up landed (all of them recorded in `base_dispatches`), headed
  by the commit and the role that made it, over the commit's parent to it (AIWF-260: PilotApp
  slice 066's tail reworded a schema, a docstring and the OpenAPI cache, and the writer
  found it only by `git log`). A role is credited with the commits it reports and with no
  other, never by a range or a time window over the base (AIWF-285): in the spec tree other
  sessions commit to, PilotApp slice 072's own rounds were credited with two Pilot
  tasks' design-record commits, and slice 069's test round rebased the base, which broke its
  range and left the renumbered migrations and two fixes it made in no section. A reported
  commit a later rebase rewrote is still credited, its diff the change that shipped; a commit
  a section above already carries is left to it; a merge commit, a commit its repo lacks and a
  round with no `commits` on record are named in the dispatch as missing from the files; a
  repo that is none of the run's gets its file
  and a row saying nothing pushes a doc edit there, so a doc it needs goes in the close-out
  report; a phase merged with no range on record, and a commit outside a Target the driver cannot
  diff, or a ledger line that names more than one, is named in the
  dispatch as missing from the files; every
  `kind: Secret`'s data lines stubbed, a section the redactor cannot redact a `redaction` bail;
  every `Never print:` path of a phase that landed in a repo, or made a commit there outside its
  Target, held out of each section of that
  repo's file, stat and hunks alike, and named on its row (until 0.10.147 the doc-writer alone
  got those files in full);
  the folder ignoring itself, so no `git add -A` in the spec repo commits it), read by
  path instead of re-running `git diff`, which past the tool's output limit round-trips through a
  persisted file; the plan **digested whole** — title, rulings sections, every phase's
  done-record — so the plan is opened only where a record points and slice.md not at all. The
  close-out verbs it writes with (`append`, `note`, `strike`) come in the dispatch line every
  role gets ([close-out.md](close-out.md)). A doc edit in the spec repo, committed on its
  checked-out base branch, is checked by the writer: the dispatch gives the spec check's
  command, over the files the writer changed there (`--paths`, after the repo) against the
  spec repo's HEAD at the writer's first dispatch (`doc_phase.spec_base`). That tree holds
  other runs' files and the run's own record, and a check over all of it never came back
  clean during a run (AIWF-249, AnsibleSpecs slices 066, 071 and 073).

  **Its landing is local.** The driver merges the branch into the base, a fast-forward: no gate of
  the docs' own, no push and no lease, since what gates and pushes the slice carries them. The base
  is ahead of its origin by the whole slice by then. A base that moved while the run stood stopped,
  a commit made by hand, has the branch rebased onto it first, and a rebase that conflicts bails
  `blocked`. **The doc branch exists in the primary repo only**: a doc edit in another code repo the
  slice touched is committed on the base checked out there, and goes out with that repo's push. So
  before it lands anything the driver looks at each of those repos that was clean and on its base as
  the writer's session started, but for a shared one, whose tree is every session's. Uncommitted work
  there gets the commit nudge: it is the writer's own, since an edit that came there over a stop is put
  aside before anything runs ([runner-state.md](runner-state.md) § Resume and crash recovery). What is uncommitted after it stops the run (`protocol_failure`), and so
  does a commit the writer left on another branch there, which would go out with no push. In the
  primary repo the driver lands the doc branch and no other. So a commit on the branch the writer
  ended on, or on a detached head, that neither the doc branch nor the base has stops the run the same
  way, and one that ends elsewhere with all of it on either stops nothing. The branch goes on record
  (`ended_on`; a detached head is given one), and the resume looks at it again: it lands the docs, with
  no second writer, once the commit is on the doc branch or no branch of that name is there. The stop
  says to give it another name, never to delete it: it can be somebody's own.

  **Switched off over a stop**, the phase takes nothing up: docs whose writer was over land, and those
  of a writer the stop cut short are put aside, since none will write them again
  ([runner-state.md](runner-state.md) § Resume and crash recovery).

  **It runs again for what merges after it**: a finding of the test phase that became a phase, or a
  phase the operator added. That run is one of its own, with its number: its files, under
  `<slice>/doc_phase/r<N>/`, hold those phases alone, with the commits of the rounds no run was
  handed yet, and its dispatch lists what the earlier runs committed, which it may bring up to date in
  any of those repos. A run is credited
  as a role is above, with the commits its writer's verdict reports; the primary repo's come off the
  doc branch as it lands. A phase that made no commit, neither in its Target nor outside it, is owed
  none.
- **The hold** (`tools/owed.py`) — nothing goes out while the report owes something first. As
  Delivery's first step, and again after a test-fixer's round there, the driver reads which live
  entries are owed before the push and before the test phase
  ([close-out.md](close-out.md#the-labels), *What must land first*). One that is neither struck
  nor cleared stops the run (`owed_hold`, exit 4): an action is put as the operator's to do, any
  other as a decision between fixing it first (a criterion's: rewording it), which is recommended,
  going on and the stop. One noted unsettled, by the wrap-up or by a phase's own role once that is
  over, is not one to fix first: where an unpushed
  commit holds it, it is put without the fix and the stop is recommended; where the slice falls
  short of a criterion worded right, going on is, since the test phase then fails it and the finding
  becomes a phase. An action's check is evaluated first, as before the run (§ Protocol invariants):
  the driver strikes an action whose checks hold, and puts one whose check fails with what it
  showed. The hold stands over a wrap-up that
  was left out, over an entry the wrap-up could not settle, and over one entered since; the rule
  that a wrap-up never stops a run is about the wrap-up. What a left-out wrap-up had struck is
  asked too, since the fix behind the strike did not land, and so is what it had cleared. For the
  second going on is recommended, unless its note names one of its own commits, or those or later
  ones changed a file the entry names. An ask on commits that this run does not push, in a project
  that pushes nothing or a repo under `## Push holds`, says so and names no push. One asked again
  names the phases that merged since the first time where nobody wrote on the entry.

  **A clearing note is about the code as it stood**, whichever agent wrote it: an amendment of the
  entry ends it, and so does a later change to a file the
  entry names, read off each base's tree since the driver first saw the note (`owed_cleared`).
  Three things a changed file does not end: the operator's answer, which the run-slice session
  writes; a precondition noted as met, since what they set up is in no file of the slice's; and,
  where the change is a test-fixer's commit alone, any. That commit is mechanical and gated green,
  on a base or in the gate of a phase that has merged, and the driver notes on the entry which one it
  was.

  **What a push took out is not asked about before the next** (`tools/let_out.py`). As the hold
  passes, the driver records which entries are live and, per repo, which of the slice's commits are
  still to go out. An entry that was live then is let out, whatever changes in a file it names, once
  each of those repos that it can be about is out:
  - The repos it can be about are the one its label names and those that hold a file it names. Where
    it names neither, they are all that had something to go out. A repo the plan holds is none of
    them.
  - A repo is out once origin has each of those commits, whoever pushed them and whatever a rebase
    made of them.

  What was written on the entry since asks all the same where it is about the next push: an amendment,
  which makes it another fact, a note that an unpushed commit holds it, a corrected kind, area or repo
  that has it owed, and a strike that was made since and taken off again. So does an entry that a
  phase's role or a test-fixer enters after the push.

  An entry of the test phase's session is written on what is deployed, and reaches the operator as
  written. It holds a push in two cases: it is about a repo that was to go out and has not, or
  another role has since written on it what asks above. What is owed before the test phase is asked
  before each round as ever.

  The resume reads
  the report again, so the answer is what was written there. A precondition an agent noted as
  met is struck by the driver once the last test round has run on it, so that it does not come to the
  operator as something still to do; one they went on without stays open, and does. A round may use a
  precondition up, so the dispatch of each round after the first lists those that were met, with what
  the check of each shows now, and has the session read them again: one that is gone, and that a
  criterion needs, is its `action`.
- **Delivery** (`tools/delivery.py`) — the driver takes the slice out, with no session: what the run
  wrote is pushed once, and each build and rollout is followed to its end. The commands are the
  project's, `.aiworkflowrc`'s `[delivery]` table ([project-contract.md](project-contract.md)
  § Delivery). A round goes over the same steps until a pass changed nothing, so that what is pushed
  is what was gated and checked on origin as it stands. A step whose answer still stands costs
  nothing: a green counts on its tree, and a check on its range.

  1. **The hold**, above. Then the full test run, in each repo that origin's commits came into since
     by another way than step 4: at a phase's start, by a phase that merged them, or by a hand that
     brought the base onto its origin, an operator's over a stop or a session's that delivered. A red
     that a phase's start brought is measured there against origin's side, and the gate would ask the
     operator about it. A shared repo's commits come and go with every session, and there the gate alone
     takes what changed.
  2. **The gate** (§ The doc gate), in every repo of the run that carries a kc manifest, on the base
     as it would be pushed. A round of some repos alone has the others' components too whose files one of
     these holds (§ The plan is the queue).
  3. **The project's checks** (`before`, and `others` in a repo the table has no entry for), in each repo
     with a push to make, over the range that push would carry. One that exits other than 0 stops the run
     (`delivery_hold`, exit 4) with its output in the document: what it found may be in a commit, and the
     driver takes no commit out of merged history. The resume runs it again, whatever the answer was: a
     hit that is none is cleared by the check, which reads the operator's `Accept it` in that document,
     and never by the driver. **Each hit an answer let out is an event in the close-out report**, one that
     comes to the operator: nobody else would see an answer that is not theirs. A range that origin or a fix changed since is checked again, so the driver
     pushes no commit unread. **A slice can add a check to its own pushes and take none off**
     (`tools/check_table.py`): beside the checks the table names now, those run that it named before the
     slice, since any session can edit the file. What a session
     that delivers rebases or commits after the checks they have not read. With `push.enabled = false` the
     round ends here.
     - **The table before the slice** is the one on the last commit that the primary repo's base shares
       with origin and that has nothing of the slice's in it. The driver first asks as a step lands
       something, before any push can take the slice's own table to origin, another slice's among them. It
       follows origin's commits that come in, whoever brings them, up to the first of the slice's: so a
       check that another slice retired is retired here too, and one that it added holds here though a
       conflict in the file was settled without it. A file that does not read there is read at the
       last commit before it where it did, and the log says so.
     - **What waits unpushed in a repo carries the checks it is to be read by.** A slice can stop with
       commits on a base, held by one of them, and the next slice's push there takes those along, by a
       table that need not name that check any more. So the driver keeps the checks of the slice's push
       beside the commits, in the repo's git folder (`aiworkflow-checks.json`), from the step that landed
       them for as long as anything waits there that is not the pushing run's own, and whoever pushes that
       base runs them too: what was left may have been amended since, to clear the hold.
       The stop on one says whose commits it is run for. A file there that does not read stops the push
       (`blocked`).
     - **The slice's fixes pass** goes by the table origin has as it first asks, and beside it by what this
       slice took off its own pushes.
     - **A check retired on purpose** cannot run any more where the script went with it. So the stop on a
       check that the file no longer names offers `Retire it` in the place of `Accept it`. The driver reads
       that answer in the document itself and takes it from a person alone. The slice and its fixes pass then
       go out from that repo without the check. Another repo it holds is asked about by itself: nobody has
       looked at what it would find there. One that the file still names, on the base's last commit or in the
       tree, is passed by nothing but the check.
     - **The operator is told** in the close-out report, by an event that comes to them: which checks the
       file lost or has otherwise since the push of the primary repo, and which one an answer retired.
  4. **Origin** is taken in, below.
  5. **The devlock**, where the project names one and something is to be pushed or waited for: a
     `flock` on the inode `devlock.lease` names, which releases on crash. Once it is held the round
     starts over, so an origin that moved during the wait is taken and tested under it.
  6. **The plan** is read once more. A phase it gained runs before anything goes out. One it gains
     once a push is out runs after the round's last push, and before the test phase.
  7. **The first repo that is owed something** has it done: its push, followed to its end, or the
     follow alone of a commit that is out already (below). Then the round starts over for the next
     one, and once none is left each push that was overtaken before it was followed, and a rollout that
     failed in an earlier round, is looked at. A base that moved since the gate, as another session's
     commit moves a shared repo's, is gated and checked before its push.

  **The order** is the plan's `## Push order` ([plan-template.md](plan-template.md)), and then by path.
  A repo under `## Push holds` is passed over and reported (below); one the plan came to hold once its
  push was out is still followed. Each repo's push has steps 2 to 5 made again, and the hold once a
  test-fixer has worked in the round, since the build of one can commit into the next: a green PilotApp
  build pins its images in PilotDeploy, whose push is then rejected until that commit is taken in.
  In a shared repo the driver pushes, follows and waits for nothing but commits of the slice's.

  **Whose a commit is** (`tools/slice_commits.py`) goes by its author, the second it was made in and its
  subject, which a rebase, a cherry-pick and an amend keep, against the run's own record: what its phases
  landed, what they committed outside their Targets and what its other sessions reported. As each phase
  merges, the driver looks at what came into the base of each repo that a phase targets and that no other
  session shares. What is on no record there, and origin did not bring, goes on that phase's record as
  `unreported`: its writer left it out, or somebody made it by hand. A repo that a phase committed in and
  none targets is one of the run's from then on, with its place in the full test run, the gates and the
  pushes. Where nothing can push it, for want of an `origin` or since the commit is on no branch that is
  checked out, it is an action of the operator's in the close-out report.

  **Who pushed what** is read off git's own log of origin's branch, which has a line for every push out of
  the checkout. Each one that carries the slice and that the driver did not make is on record as another
  hand's, and once the slice is out in a repo that no session shares, so is whatever is pushed there behind
  it. A push out of another clone has no such line, and is known by a commit of the slice's that origin has
  and no push on record carried.

  **A push** is the project's wrapper (`push`), else `git push origin <base>`. Whether it went out is
  read off origin, fetched after it, and never off an exit that says it failed: PilotApp's roll check
  exits other than 0 after a push that went out, for a read that failed, a roll that was late or a red
  build, and a `git push` does where its connection drops once the ref has moved. The wrapper's exit
  and its output go on record and to the test phase, whose findings they are. A push that did not go
  out, refused because origin moved or not made by the wrapper, is made again on what origin holds by
  then, a minute later where origin had not moved, and an origin that cannot be reached is asked again
  as often. After three in a row the run bails `blocked`, and at once after a wrapper that hung to the
  driver's cap.

  **The push is followed** by the project's `follow` command, started on the pushed commit and waited
  on to its end. A repo that names none is done once it is pushed, and the test phase's dispatch says
  that nobody waited for what that push started: where the project's procedure orders a wait there, it
  is that session's. **What is followed is every push of the slice's that reached origin**, whoever made
  it: the operator over a stop, another session out of a shared repo, or the test phase's session in a
  round that was its own or behind the driver's, and in a repo the plan holds too. The run does not end
  before that. **How a push ended says that of its own commit alone**: a good end can mean that there was
  nothing to build, so one that a later push overtook before it was followed is looked at behind that one.
  The command's exit is the outcome:

  | Exit | What the driver does |
  |---|---|
  | 0, delivered | the next repo, and after the last one the test phase |
  | 1, the build is red | routes it, below |
  | 2, the rollout failed | an action of the operator's in the close-out report, then the test phase, with that as its first fact. Repos still to be pushed go out in a round after it (below) |
  | any other | the command once more, then the bail `blocked`, its details with the end of the output |
  | none within 3 hours | the bail `blocked` |

  **After a failed rollout nothing goes out before a session has looked at the stage**, after a stop too.
  The one exception is an answer to it made over that stop: a commit that a phase or a person put in a
  repo since, never a page of the doc phase's, or a push that somebody made, in the failed repo too. That
  repo's push goes out, or its build is followed, and no other's. Then the driver looks at the failed
  rollout again: it runs the `follow` command once more on
  the same commit, which starts no build. Come through, the other repos have their turn, and else the
  session is next.

  **The driver looks at a failed rollout again in each later round**, once whatever else was to go out has:
  one of those pushes may have been the cure. **Nothing but that look says that it came through**, no good
  end of a later push of its repo either. Then its entry is struck, and the next session is told that it
  did. Where the look finds it broken still, an entry that a phase struck for a cure comes back. **A run whose last rollout
  is still broken ends as any other**, with exit 0 and the entry left open: it is the operator's, in the
  document they read at the run's end, with what the session found in the entry's own text. A stop as well
  would ask the same twice. The fixes pass, whose document is answered by then, stops instead.

  **A red of the gate** is held against what is known of the suite. One the full test run noted, on
  the same tests, has its entry and holds nothing up. Nor does one that nothing tells from it, as in a
  project whose tests are named nowhere, since asking each time would stop its every run. A `test`
  over a selection is measured against the suite's last full green (§ The doc gate), and one older
  than the commits since is entered with a card request. The gate goes on over it, but for a suite that
  has had its red phase: that phase was to make it pass, so it is the operator's, in the words of what was
  measured and with going on as the recommendation. In a shared repo
  with uncommitted edits the red command runs again on the commit alone, in a worktree: green there, it
  is of another session's edit. Where the gate goes on, it does so on that tree alone. **The devlock is let
  go before anything runs to tell whose a red is**, since that can take as long as the gate did, and the
  next push takes it again. Any other red
  is taken as the slice's: a suite's goes to the test-fixer, one round per suite per round of Delivery,
  and one it does not settle is the operator's question (`red_question`). A `lint`, a `build` and a
  suite in a shared repo become a red phase, and after that the question. **The answer is acted on
  before anything runs again**: a phase the operator asked for is appended though the red would not
  come back. It holds for the tree it was given on, so a commit made since has the gate decide, and the
  log says that the answer was dropped.

  A test-fixer that answers `blocked` there stops the run, but on a red the gate passes on the same tree
  (§ The per-phase round, *A `blocked` on a red the gate passes*). Where the measurement ran nothing
  again but the failing tests, and none was red, or measured nothing, as for a suite that ran whole, the
  gate runs once more for it. Green, the slice goes out past the red, and the event asks for a card, since
  nobody works the report by then. A suite that has had its red phase is the operator's question all the
  same, and so is one whose red the fixer places in the slice: nothing outside it is the cause then. The
  question says that the second run passed. **A red of another command in any second look** is a red of the
  gate's own: it is measured and goes to the test-fixer as any, and is not run once more first, where a
  flake would be green and nobody told. **Behind a red build a `blocked` never goes on**: the build deployed nothing. Where the tests it
  listed pass here, what the fixer said is in the operator's question, and else the run bails with it.

  **A red build** goes the way of a red full test run (above), and lets the devlock go first: it left
  the stage as it was, and what follows can take an hour. The next push takes it again. The `follow` command lists the build's
  failing tests, and the driver runs those alone in this environment, by each component's `kc project
  test`, and on the commit before the slice where one goes red; a component whose tests a `gate` ruling
  waives is left out. Each suite red here is a row of that table. Where none is, the build itself is
  the row, and the test-fixer gets its log. The listed tests count as passed here only where the runs
  passed as many as the build listed, those they skipped left out; what kept them from running (no list or
  one of more than 25, no kc manifest, no component that has them) is said, and so is a count over that
  number, by which a suite that repeats a test does not say that each had its turn. A fix, one round of the fixer per suite per round
  of Delivery, is gated and pushed, and its build followed. A red phase ends the round.

  **A commit whose build went red is never taken as delivered** but by an `accept` ruling. A hold that the
  plan gained since is none. Once nothing is left to push in its repo it is followed again, as a build
  with a red of its own: after a phase that found nothing to change there or that was added over a stop,
  and by the resume of a stop on that build. A suite red again there after its red phase, or noted, is the
  operator's question (`delivery_red`): the build deployed nothing, and nothing is left to push that would
  start another. One that shows first in that second build goes the way of any red. A noted red of a build
  has its card asked for and excuses nothing: a later gate that is red on it routes it.

  **A fix that went into another repo goes out before the red repo is owed anything more**, also where that
  one has a commit of its own again, the docs of the fix say: no build of it is green without the fix. It is
  a fix where any phase that merged since the build was first red committed there, inside its Target or
  outside it, but a red phase of another red, or where somebody committed there by hand. No commit of the
  docs', the wrap-up's or a test-fixer's is one, nor one that a rebase gave another sha. It waits its turn
  over any number of looks at the red build, and where the fix's own build is red, that is seen to first.
  Where that repo holds other commits of the slice's, unpushed since
  before the red, and the plan's `## Push order` has the red repo ahead of it, they may need the very build
  that is red. Then the operator is asked, `delivery_red` too: the whole of it first, which a plain resume
  is, or the fix alone, which the question names and they push. The driver has the red repo built again behind either, with no
  second question. With no order in the plan nothing is asked.

  **The driver has it built again**, by an empty commit it pushes on top of the red one: at the
  operator's word, and once what a `blocked` test-fixer named was put right. The resume follows the red
  commit first, since somebody may have had it built, and where it is still red with nothing merged
  since the stop, makes that commit on top of whatever the base holds by then. Where the slice has a commit
  to push there, that push starts the build, and no other is made. It goes out as any push, so the roll of the new build is under the
  devlock, watched by the project's wrapper, and has the checks before it. A build started by hand has
  none of the three: in the review of PilotApp's commands one rolled the stage under the acceptance of
  the slice that had taken the lease meanwhile. A build of the same code has a test-fixer's round of its
  own, and red once more the question says so.

  **The round ends and the loop goes round again**, with the devlock let go while the run writes, for
  a red phase, a full test run red on what origin brought, and a phase the plan gained. After a red
  build's phase come its review, the docs and another round, and no full test run: the next build is
  the second one. A test-fixer's commit in a round is gated and pushed with it and has no run of the
  doc phase behind it, unless a phase follows.

  **Everything is on record before it is acted on** (`delivery`, [runner-state.md](runner-state.md)). A
  resume goes on in the round that stands open. A push that reached origin is not made again, and a
  build whose end is not known is followed again on the same commit, a red one too where a phase merged
  over the stop. Pilot's halt ends the wait on a
  `follow` command, which only reads, and waits for a check or a wrapper to finish. A command is ended
  with every process it started when the driver stops waiting for it, and one that outlived a driver
  killed alone is ended first thing as the next one starts, before its checks and its installs, and by a
  start that Pilot's halt refuses too (`tools/project_command.py`).

  **Origin before the push** (AIWF-319). With `[devlock] take_origin = true` in `.aiworkflowrc`, and in
  a project that runs no test phase, whose pushes are nobody else's, the driver takes a moved origin
  into every code repo the run works in:
  - **before a full test run and before the push**, every phase of the slice merged on it, as a fresh
    phase's start does (§ The per-phase round, *Fetch*): a rebase, or a merge in a shared repo. It runs
    `kc project setup` in each repo that took one, since origin's commits may have changed what the
    repo installs, and the full run is made again there;
  - **while it waits for the lease**: once the first attempt has found the lease taken, and every five
    minutes after that. An origin that moved is taken and tested before the polling goes on. A red
    there ends the wait, since its fixer and its phase need no lease and the other slice's hold can
    last hours. A free lease is taken at once, and a flock has no queue, so neither gives up a place in
    one. PilotApp slice 094 waited 69 minutes for the lease with another slice's push already on
    origin, and its own 41-minute gate after the rebase would have fitted inside that wait.

  It leaves a repo's origin out where taking it is a session's work. A rebase or merge that conflicts
  is aborted. An origin whose new commits add migrations, where the slice's own do too, is left before
  anything moves: the slice's may have to be renumbered. The driver knows a migration by
  `[migrations]` alone, so a project that has migrations and names none gets its origin taken over
  them, which the run profile of preflight says in a `warning:` line. A base left at a phase's start (a
  dirty tree, a base checked out elsewhere) is left here too, and a base left is not tried again until
  one of its two sides moves. Passed over are a repo the plan holds, and one whose base has no commit
  origin lacks. Each take, and each base left, is a row of `test_origin`.

  **The test phase's session delivers** in the driver's place, after steps 1 to 6, in three cases, each
  in a project that runs a test phase:
  - the project names no `follow` command, or its first table waits for the driver's next start
    ([project-contract.md](project-contract.md) § Delivery);
  - the plan's `## Push order` says the slice is delivered by hand;
  - the driver left origin out of a repo this round.

  It rebases, gates, pushes and waits by its procedure doc, and the push check (below) follows it. Its
  dispatch says why the pushes are its own and in what order the plan has them go out, per repo what the
  driver took in and tested, or what it left out and why, what is out already, and what of the rest no
  check of the project's reads. Where a build of the
  driver's is red behind that round, the driver has it built again once the session has handed back, and a
  criterion that needs it is `owed` to that. In a project that
  runs none the session has no procedure to deliver by, and an origin the driver cannot take in bails
  `blocked`.

  **What the test phase's session commits after a delivery** goes out in another round, with another
  test round behind it. Three rounds in a row that carry nothing else stop the run (`blocked`), whatever
  became of their rollouts: each costs a push and a build, and a session that commits every time would
  never let the run end. What a failed rollout kept back counts for none.
- **Test phase** — the slice's acceptance: a fresh `test-agent` session that rules every criterion of
  `verification.json` on what was delivered. It is told to read the project's slice-testing-strategy
  doc (`.aiworkflowrc`'s `test_phase.strategy`) and execute it. **The driver holds the devlock** for
  this phase, as Delivery took it before the first push, and releases it once the phase is clean and
  the push check below has passed.

  **The lease is let go while the run writes.** Where a round leaves a phase to run, one its findings
  became or one the plan gained meanwhile, the driver releases it: the phase, its review and the docs
  again can take an hour and more, on a stage that already carries the slice's push. The next round
  of Delivery takes it again. It is kept where all that is left is a push, that of a repo a failed
  rollout held back or of a commit the session made.

  **The dispatch says whose the pushes are.** Where the driver delivered, it says that no push, no
  rebase and no wait is the session's, and gives per repo each push of the slice's, the last one first:
  its commit, who pushed it where that was not the driver, how its build and its rollout ended or that
  nobody waited for them, and what the wrapper and the `follow` command wrote, a wrapper that was at work
  as the run was stopped among them, whose exit nobody has. An earlier push is told
  because the last one's build may have had nothing to do, a commit of docs behind the one that rolled
  the stage: then what rolled, and what its wrapper found, are the earlier one's. Of a push that a test
  round which ended was handed, a repo's last one too, the dispatch says that and how it ended, and no
  more. A failed rollout comes first, with what is still to come: a repo not out yet, and one whose commit
  is out and was not followed to a green build. The session finds out what the stage runs and why. What it
  finds of a cause that is no phase's it writes into the driver's entry (`amend`), since a note does not
  reach the operator, and it strikes that entry where the stage runs what was pushed after all. A criterion
  that needs one of those repos is `owed` to its push, which the round after that push rules for good, one
  with an `owed_after` of its own too. Where the session delivers, the dispatch gives what *Delivery* above
  says, and where the project pushes nothing, it says that. In every project it gives what the checks
  before each push no test round has ruled on wrote.

  Under the hold what the procedure has the session do on dev is pre-authorized — the lock *is* the
  coordination — and so are its pushes where they are its own, production's too where the project's
  deploy path is a push: a slice is expected to reach production.
  A push that deploys is the run's only once Pilot's grants allow it or the operator agreed to the
  run's pushes before it launched (`/dev:run-slice`'s start, `push.deploys` in
  [project-contract.md](project-contract.md)); a repo they did not agree to is a push hold.
  What is operator-gated is running a promotion pipeline — assume a project has one wherever it
  has more than one stage, unless its deploy-operations doc says the stages are separate
  environments with nothing promoted between them — except for a target a `prd` ruling names
  (below).
  Blocking findings come back as appended phases, a criterion the slice falls short of among them
  in every generation; sub-bar findings go in the close-out report, and reach the operator as the
  session wrote them, since the wrap-up ran before it;
  `verification.json` is checked off, which the driver checks (the verdict check, below). An act outside the run that the procedure waits on comes
  back as `action` and stops the run as an executor's does (§ The per-phase round); the resume
  runs the test phase again. The dispatch lists each repo's commit before the slice,
  the base of the first phase that landed there; the test-agent hands its repo's to a
  test-fixer it dispatches on a red, which measures the red against it before it edits
  ([test-fixer.md](../agents/test-fixer.md) rule 4). The doc phase's dispatch lists them the
  same way.

- **With `test_phase.enabled = false` the session still runs**, since nothing else rules the criteria.
  It has no procedure doc: it rules them from the code and the suites, in the environment, and pushes,
  deploys and promotes nothing. The checks below hold it to a verdict on each, and its findings become
  phases as any round's do. It is told of the last run of the gate before the push in each repo, since the
  full test run's logs are of an older tree. It takes no devlock of its own and keeps what Delivery took,
  but behind a rollout that failed: then it is sent to the stage, and takes the lock after a stop as well.
  The doc phase above and the devlock are optional too ([project-contract.md](project-contract.md)).
- **The verdict check** — no slice lands with a criterion nobody ruled on. Before the push
  check, the driver reads `verification.json` and holds every criterion to a
  verdict: `pass` or `fail` with a rationale and at least one evidence entry, or `owed` with
  its `owed_after` and a rationale ([plan-template.md](plan-template.md)). While a repo still waits
  for its push behind a failed rollout, `owed` needs no `owed_after`: another round comes after that
  push, and is held to a verdict on it. It runs on the
  answer that goes on: the test phase's `clean`, or its `findings` that appended no phase. A criterion without its verdict goes back
  to that round's session once, named with what it lacks, under the role's own timeout, since
  recording a verdict can mean verifying the criterion. Still without one, or with no session
  to nudge, the run bails `unverified`, and the resume runs the round again. This check is of
  completeness, not of the outcome: a `fail` is a verdict.
- **No clean test pass over a failed criterion** (AIWF-315). Right after the verdict check, a test
  round about to go on as clean with a criterion ruled `fail` is a contradiction the driver
  refuses: the criterion is a finding, or its verdict is wrong. PilotApp slice 094's round ruled
  two `fail`, left them as close-out entries and answered `clean`, and the slice went on to its
  doc phase. The driver cannot make the finding itself, since a phase needs a Target and an
  outcome and a criterion names neither, so the round's session is nudged once, the failed
  criteria and their rationales named, under the role's own timeout. What it corrects decides:
  - a phase appended for the criterion takes the findings route and spends a generation;
  - an `action` or a `blocked`, for a failure outside the slice's work, stops the run as from a
    first answer;
  - a verdict it corrects lets the round go on, and so does a criterion reworded to a ruling in the
    plan that already accepts what it failed on, reworded to the ruling and no further.

  A criterion still `fail` with no phase, or no session to nudge, bails `unverified`. The
  run-slice session puts that to the operator as its diagnosis, their ruling lands in the plan,
  and the resume runs the test phase again. An `owed` criterion is no failure.
- **The push check** — where the test phase's session delivers, the driver verifies it
  happened, once the phase is over: for every repo in `state.json`'s `bases` — the run's own record of
  what the slice touched, the spec repo excluded — it fetches and compares `origin/<base>..<base>`. A
  repo left behind nudges the test agent's session (cap 2), then bails `unpushed`. The driver **checks
  rather than pushes** there: a multi-repo slice may need an order only the agent running the
  verification knows. A merged-but-unpushed sibling commit otherwise never reaches the deploy it
  was meant for — one run's dev roll crash-looped exactly that way, its sibling's half of the
  change still local. Where the driver delivered there is no check to make, and what is ahead of origin
  after the test phase, a commit its session made or a repo a failed rollout kept back, goes out in
  another round of Delivery with another test round after it.
- **The plan is looked at once more before the loop ends**: a phase added in the push check's nudge
  runs.
- **`push.enabled = false` switches every push off**, the driver's and the session's. That is a
  standing mode, not an outstanding action, so unlike a plan hold it is logged and not reported.
  It is read afresh at each push point, not once at the run's start, so the phase that
  switches it on — a project's first deploy slice — is pushed in that same run; a `.aiworkflowrc`
  that no longer loads there bails `protocol_failure`, resumable once the file is fixed.
- **A repo the plan holds is exempt from all of that.** `plan.md`'s `## Push holds` section
  ([plan-template.md](plan-template.md)) names repos this slice must not push. The driver pushes
  none of them, leaves them out of the check, states them in the dispatch of a test phase that
  pushes — whose procedure doc says
  *push*, so a held repo has to be named as a deterministic fact or the agent is left choosing
  between two instructions — and notes the Outstanding-actions
  entry the plan loop seeded for each held repo, or writes one for a hold added after planning. Before this, a plan's hold was invisible to the driver and the run had two
  exits: violate the ruling or bail. One slice held `../HelmCharts` (a push there deploys dev and
  prd together and rolls both controllers); the test agent honoured the ruling, was nudged twice,
  the driver bailed `unpushed` — and the run session pushed 38 seconds later, crash-looping prd.
- **Operator rulings bend three of the rules above.** `plan.md`'s `## Driver rulings` section
  ([plan-template.md](plan-template.md) holds the bullet grammar) is re-read at every point of
  use, so a ruling written while the run sits at a bail holds from the resume on.
  - A **`gate`** ruling waives the driver's test gate for a target, keyed per target and not per
    phase, because "this environment can't run these suites" is a fact about the repo. A phase
    it covers runs no gate and so gets no fix round. The sweep's report the slice review reads
    shows the target's rows waived, with the substitute the ruling names, and the executor is
    told a red suite there is not its to fix. The target's `test` rows drop out of the sweep (its lint and
    build rows still run), and so does its test in every gate after it, a sibling repo's too. A phase whose Target is a
    whole repo is covered by any gate ruling in that repo, because its gate can't leave one
    component out.
  - An **`accept`** ruling turns one red sweep row (target plus verb) non-blocking. It is
    rendered as accepted and is no red to route, and the gates after it honour it too. On a red
    build's suite it lets the delivery go on to the test phase over that build. It covers whatever else
    goes red there to the run's end, which the `Go on` of a question says. At
    the per-phase gate it covers the lint alone, which is then not run, so a repo whose
    environment cannot run a lint stays gated on its tests. It never covers a phase gate's
    tests: a test gate the environment can't pass needs a `gate` ruling.
  - A **`prd`** ruling authorizes the test phase to run the promotion pipeline for that target.
    Every target it doesn't name keeps its promotion operator-gated; a push needs no ruling,
    production included.

  The full run's red is worked out each time it is read, against the rulings as they stand
  then, so a ruling added after the sweep ran still counts. The test phase's dispatch lists the
  gate rulings with their substitutes, whose results are its evidence. The driver never runs or
  polls a substitute: it is a name the driver passes on, and a phase branch isn't pushed at gate
  time anyway. The first time a ruling takes effect, the driver writes a Notable-events entry,
  so the report says what the run left unverified. The case behind this section: one slice's
  sibling needed Postgres and MinIO, which its environment doesn't declare. The operator ruled
  "the Jenkins build is the gate", and Jenkins went green. The driver's own gate still spent its
  three fix rounds, and the fixes could only answer `blocked`. Meanwhile the test phase's "a red
  row does not leave the machine" deadlocked against that same ruling.

**The generation bar** terminates the append loop: the first follow-up generation appends only
work the plan *owes* and no phase delivered — a requirement, ruling or acceptance criterion left
undelivered; a touch-up the slice ships without is a close-out entry (one operator word), not a
phase (an executor round, a review of its work, the docs and the delivery again and another test
phase) — the second
appends blocking work only, a third pending generation bails to the operator. The bar counts what
the test phase itself found: a phase the plan gained beside a clean round, the operator's, runs, and
the test phase after it, and spends no generation. Advisory leftovers
go in the close-out report as they are found. One rider holds at every generation: mechanical
residue is not appended. It is comment or formatting fixes with no behaviour
change, and, where no test reads the words, wording fixes in docs, in a description string a user
reads and in an example value, all in files the slice's diff already touched (the operator's ruling
on AIWF-322). The wrap-up fixes what it meets. A test round that finds some after it fixes it in
place only where the session makes the push itself: it runs what the edit touches and commits, since
the full test run does not run again for that commit, which its push carries. Behind a delivery of the
driver's such a commit would start another, so the residue stays as it is, and is reported only where
the words would mislead whoever reads them, an operator, a developer or an agent as well as a user.

**Close-out.** Nothing from a run is carded per finding: everything an agent noticed but the
loop did not act on is in the slice's close-out report — who writes what there is
[close-out.md](close-out.md). The driver's own part is deterministic: it creates the report at
run start when planning left none, names the report and `close_out.py` (the only way to write to
it) in every dispatch, with the labels each kind carries and the arguments of `append`, `note`
and `strike` — and, to the code-reviewer, `relabel`, for an entry whose labels
it can show wrong; and, to the roles of a phase that runs after the wrap-up, that it is over, since
they then strike what the phase resolves — enters refuted findings, the findings a slice review leaves unresolved, a red
the full test run noted, a rollout that failed, a hit of a check before the push that an answer let out,
a finding the split phases left over its bar, and every stop of the run (written by the resume
that follows the stop, from `state.json`'s `bailouts`, at that resume's first dispatch), dispatches the wrap-up, and renders the report — before the doc
phase, after the wrap-up and after the fixes pass, whenever the run stops, and when it completes,
the run header from `state.json` with it; the launching session
registers the report with Pilot
([pilot.md](pilot.md) § The documents).

## The doc gate

The doc gate is the gate on what the run writes after its full test run: the wrap-up's commits in the
primary repo, on their branch; and before the push, each repo of the run on its base, with everything
committed since that run, the docs among it (*Delivery*, above), or each repo of the fixes pass
(§ The fixes pass). It is `kc project lint` +
`build` + `test`, a command per component, over the components changed since their last green (§ The
per-phase round, *At the tail, a gate runs only the components that changed*), fail-fast. A command
that ran nothing is not red, and what a ruling covers is left out for its component alone. A repo the
full test run never took in, which a later phase was the first to touch, runs whole. Delivery's runs
are counted over every repo, `delivery_gate_r<N>.log`.

A project can have it run a selection of its tests (`[doc_gate] selection` in
`.aiworkflowrc`, off by default, AIWF-345, [project-contract.md](project-contract.md) § A selection
at the doc gate). The switch is read from the gated repo's own tree as the gate starts, and is apart
from the phase gates'. The sweep and a wrap-up's gate in another repo than the primary keep the full
suites.

- **What runs over a selection** is each `kc project test` the gate would have run whole. Which
  components it runs, its `lint` and its `build` do not change. A component none of whose files
  changed still takes its green.
- **What it selects by** is `DEV_CHANGED_FILES`, the paths that differ between the gate's tree and
  the tree of that suite's last full green, and an empty `DEV_NAMED_TESTS`. That green counts from
  the run's last sweep on, as every green does at the tail. The files are
  `doc_gate_r<N>_<component>_changed-files.txt` and `doc_gate_r<N>_named-tests.txt`
  (`delivery_gate_…` before the push, the fixes pass's too).
- **A suite with no such green runs whole**, one the last sweep left red above all. Its green is a
  full one, recorded as ever, and the next selection starts from it. In a run with no sweep every
  suite runs whole.
- **The run without the wrap-up's commits** goes over the selection of the red run it answers. By
  fewer paths it could leave out the very test that was red.
- **A run after a red one** covers the paths of both, before the push: a fix that takes a change back
  drops its path, and by the rest alone the red test could be left out.
- **A selection's green** lets the slice go on. It is never in `gate_greens`. A later run of the
  same gate on the very same tree takes it (`selected_greens`), so the second run after a red is of
  the red command and of what the first never reached.
- **The log says it.** The closing line names each test that ran as `backend test (a selection, by 3
  path(s) changed since sweep r2)`, or as `backend test (whole: no full green of it since the last
  sweep)`, and the greens it took as before. The history row's `selection` has the commands and what
  each selected by.
- **Every test command lists its reds** (`DEV_FAILED_TESTS`), and a red one's `test-results/` is
  copied beside the gate's log at once.

- **A red over a selection is measured before the push**, as a red phase gate's is, against the tree
  of the suite's last full green, which the selection was taken from. The failing tests run alone on
  both trees. Where they cannot (no list, a run that measured nothing), the selection runs again on
  both. Where every failing test is red on that tree too, the gate runs once more, and the red is
  older only where that second run is green. The logs are
  `delivery_measure_<Repo>_r<N>_….log`, and the record is `measurements`. Three things are not
  measured, and count as the slice's: a `lint`, a `build`, and a `test` whose suite ran whole. And the
  tree it is held against is not always the full test run's: a later gate may have had the suite
  green whole.

What it costs is a red the selection leaves out, which no sweep catches: it reaches `origin`, and the
project's CI shows it.

## The fixes pass

`run_loop.py fixes <slice> [--detach] [--spec-push] [--go-on|--leave-out "<words>"]` is the run's
continuation's: it runs once the close-out is answered and the continuation has marked the rulings that
are a `fix now` ([close-out.md](close-out.md) § The continuation). It works on a slice folder wherever it
stands, `slices/completed/` included. It refuses with exit 2 a run that is not over, a slice another
driver holds, a slice with no state or no store and an answer to a stop it does not stand at, and with
exit 3 a spec repo off its base, a stale plugin or a `kc project list` that fails. It takes `run.lock` as
`run` does and records its exit as the pass's (`exit.pass`), so `wait`, `status` and `stop` work on it,
and the same command takes up a pass that stopped. `run --resume` over one is refused with exit 2: a run
would take the pass's round for its own. It exits 0 whatever became of the fixes, 3 where it cannot set up a repo it works in, with every fix untried, or at an error in its
delivery, and 4 on a question of its delivery's (*Where it stops*, below). What became of the fixes is
`state.json`'s `fixes` ([runner-state.md](runner-state.md)), and `wait`'s end lines say it an entry a
line: `landed: B3 <sha>`, `carded: T4 — <reason>`, or `fixes: nothing was ruled fix now`; and
`asks: E9 — <headline>` for an entry the pass wrote that is the operator's, since the document they
answered cannot bring it to them. At the exits 3 and 4 they are a run's lines for a stop, with the
pass's own command as `next:`.

- **Nothing marked, nothing done.** Where `close_out.py worklist --fixes` names nothing, the pass
  ends at once, with no dispatch: the `fixes` step its launcher listed `pending` is done unrun,
  with no duration, as it is wherever the pass ends without starting it, a refusal past its start
  included, so the continuation's list is whole. The skill launches the pass only where a ruling
  is marked.
- **Its repos set up first.** Before anything else, each repo the pass works in is set up as at
  a run's start (§ Protocol invariants, *The loop sets up its Target repos*): the primary repo
  and every repo the run recorded a base in or a phase landed in, the spec repo aside. A
  `github:` clone the run's end removed is cloned again and put on the base the run recorded.
  A repo that is gone and is no clone of a `github:` target the plan names, or a clone or
  checkout that fails, is a bail: exit 3, `bailout.json`'s `fixes_setup`, with a line per repo
  saying what fixes it. Nothing is dispatched and nothing is carded, every `fix_now` mark stays
  on, and the same command takes the pass up once the repo is back. A red `kc project setup`
  warns, as at a run's start: the gate decides, over fixes that were tried. IntercomServer's
  pass met the Architecture clone its run's end had removed, carded every entry untried, one
  in a repo that was there included, and exited 0; cloned by hand, the same pass landed both.
- **Branches of its own.** The store is committed as the pass found it. Each code repo the slice touched and the plan does not hold gets
  `phase/<NNN>-fixes`, or `…-2` where an earlier pass left fixes under that name, cut from its base; where the project pushes, the base is fast-forwarded to
  its origin first, since the continuation may come days after the run. A repo that holds
  uncommitted work, or stands on a branch other than its base (another run's), is a soft failure
  before anything is dispatched. A shared repo is never branched: the session commits a fix there on
  the branch that is checked out, as every session does, and the driver knows it by the entry's id.
- **The landing a left-out wrap-up asked for** is the driver's: the commits its event's
  `left_out` names are cherry-picked onto the fixes branch, in order. A commit that is gone or
  does not pick cleanly takes that entry's picks back, and the entry is carded.
- **The dispatch.** One `dev:wrap-up` session takes every other entry
  ([wrap-up.md](../agents/wrap-up.md) § The fixes pass). Its commits go on the fixes branches,
  and in the spec repo on the branch checked out there. It strikes nothing, and a fix it takes
  back it restates as a card request. It is told of the redactor and of the paths never to print, as
  the first wrap-up is. When the session has ended, the trees are settled as after the first
  wrap-up's.
- **The fixes stand on their branch, and no base has them before origin does.** A stop can stand for days,
  and other work goes on in the same checkouts meanwhile: on the base, what a check held or the operator
  refused would go out with the next slice. So the gate, the test-fixer, origin's commits, the project's
  checks and its push command all work with the branch checked out, and what is pushed is its commit, onto
  origin's base. The base is brought up to that once it is out. At a stop each repo is on its base, but for
  one with a test-fixer's round open or edits in its tree, where no run of another slice works meanwhile
  ([runner-state.md](runner-state.md) § Resume and crash recovery).
  - **What somebody commits on the branch over a stop goes out with the fixes**, or stays there with
    them: it is where the documents say that something is put right. Where it stays behind a push it has a
    branch of its own, and an event says which.
  - **What somebody commits on the base is not the pass's.** It is not pushed and holds nothing up. Where
    fixes went out beside it an event names it, since whoever made it may have meant it to go with them.
  - **An edit nobody committed stops the pass** (`blocked`), on the base or on the branch. After a kill in a
    test-fixer's round it may be that session's own: it is put aside, and the session told where.
  - **What became of a fix is read off origin**, commit by commit, whoever pushed it. A commit is known by
    its author, second and subject, on the pass's own part of the branch by less, and **a fix is where its
    change is**: laid on what is there once more, a change that is in it adds nothing, and one that comes
    back whole was taken out, dropped or reverted. So a commit that was rebased, amended, reworded or
    squashed by hand is found again, one whose change origin had already landed by origin's commit, and one
    that a later commit took back did not land. Another slice's commit for an entry of the same id is
    never taken for it.
    A repo that sessions share has no branch: a fix is committed on its base there, and stays.
- **Its delivery** (`tools/fixes_delivery.py`). The driver makes a round of *Delivery* (§ After the last
  phase) over the repos the pass has commits in, and no other repo of the run: the gate, the project's
  checks, origin, the devlock, then a repo at a time its push and what that started. It differs from a
  run's in this:
  - **There is no full test run.** An origin that moved is taken in whatever `take_origin` says, since
    nobody else would, before the first gate and before each push, and the gate runs again over what it
    brought.
  - **The driver delivers in every project**, by the commands it names or a plain push, also where the
    plan had the slice delivered by hand. There is no session behind the push to do it.
  - **A red is run once more on the same tree**, and one that comes back is held against the commit the
    fixes stand on, live: red there too, it is entered with a card request and holds nothing up. One of a
    suite that the full test run noted is passed over unrun only where the tests are known to be the same
    ones. The devlock is let go before the first of these runs. One that is the fixes' goes to the
    test-fixer where it is a suite's, one round. So a red that passes again never reaches a fixer here, and
    one that answers `blocked` stops the pass.
  - **What the project's push command found is the operator's.** A run hands it to the test phase. Here
    a push that went out by a command that then exited other than 0, or that a stop cut off, has an event
    with the end of the output, which the pass names at its end (`asks:`).
  - **An `accept` ruling of the plan's has no say here.** The operator let the slice go on to its push
    with that red. A red of the same suite behind it is another.
  - **A fix in a repo whose files another repo's component runs over** (§ The plan is the queue) has that
    component gated, by itself. Its red has no run without the fixes, which a worktree of the repo that
    lists it could not make: it is theirs where they changed the repo that holds the files, and else it
    is entered with a card request.
  - **The hold asks about what the pass's own sessions entered, and what they wrote** on an entry they
    fix that says it holds the push up (`note --unsettled push`, `amend --due push`). Every other entry
    the operator was asked about before the slice went out, or has answered in the report.
  A fix in the spec repo has no gate and no part in this.
- **What is left out.** What is not on origin yet can still be taken back, so nobody is asked: a red
  that is the fixes' and that the test-fixer did not settle, a gate past its time twice, an origin the
  driver cannot take in, a base that held commits origin lacks when the branch was cut. The branch keeps
  them, and every entry with a fix that is not on origin is carded with the reason and the branch. An
  entry with a part of its fix on origin is carded too, and its card names that part and how its push
  ended. In a shared repo the commit stays and goes out with the next push there, which the card says.
  **What is out is followed to its end all the same**, and asked about where it needs that: the pass
  goes on over the repos with something on origin. A commit that came behind such a push, as a
  test-fixer's on a red build, is kept on `aside/<NNN>-fixes`.
- **Where it stops.** The pass stops where only the operator can rule, or where something outside the
  code is in the way. The devlock is let go, and **the same command takes the pass up where it stood**.
  With nothing it tries again. `--go-on "<words>"` goes on over a red build or a failed rollout.
  `--leave-out "<words>"` leaves out what is not on origin, carded with those words, and answers for the
  push the pass stopped on. Either is the answer with no words in it too, and holds from the moment its
  command was given, over any stop behind it and where Pilot's halt kept that command from starting.

  | The stop | What the same command does |
  |---|---|
  | `delivery_hold` (4): a check of the project's exited other than 0 | runs the check again. As in a run nothing passes it but the check itself, which reads the operator's `Accept it`, or on a check that the file no longer names their `Retire it`; `--go-on` is refused |
  | `owed_hold` (4): an entry the pass's sessions entered, or wrote on, is due before the push | reads the report again: a strike or a clearing note lets it go |
  | `delivery_red` (4): a red build, after the test-fixer's round. No phase is appended | follows the same commit, and has it built again by an empty commit where it is still red |
  | `rollout_failed` (4): nobody looks at the stage behind the pass, so a failed rollout is the operator's. The repos behind it wait | follows the same push once more, which starts no build |
  | `service_oom_killed` (4) | runs the gate again |
  | `blocked`, `devlock_timeout` and the other errors (3): a push refused three times, a command that cannot tell, a test-fixer that answers `blocked`, edits, another run's branch, and with `--leave-out` a push of which nobody can say whether it went out while origin is out of reach | goes on from there |

  A stop of the pass is in `fixes`' `stops`, not in the run's `bailouts`, and `run_phase` stays `done`.
- **The record is the driver's.** A fix that landed is ruled carried out (`rule --did
  --commit`), with its commit as the upstream holds it, how its build and rollout ended and what its gate
  passed over, after any strike the session wrote in the pass is taken back. The landing of a left-out
  wrap-up also brings back what that wrap-up wrote to the store, over no ruling the operator has made
  since, and no strike by a commit that somebody took out over a stop. An entry that did not land is
  carded: with the session's card request where it wrote one, else with the driver's, its
  section restated as the card with the reason it did not land and what of it is out, in the spec repo
  among them, whole: an agreed section of a
  workflow document is filed verbatim, at the length it has. No later pass makes that fix before its card is
  filed, but on a new `fix-now` mark.
  Then the report is rendered and committed.
- **A soft failure before its delivery lands nothing.** It is any of a first wrap-up's soft failures:
  its session timed out, or left a tree dirty. The fixes branches stay, unmerged, for whoever wants to
  read them, and every entry is carded with the reason.
- **A pass stopped before its delivery starts over.** Its branches are cut anew and what its session
  wrote in the store is taken back. What a person did on a fixes branch meanwhile is put aside
  ([runner-state.md](runner-state.md) § Resume and crash recovery), and never goes out with the fixes.
  What the session had committed in the spec repo or a shared repo stands: the next session is told of
  it, and it counts as made.

The pass's wrap-up gives its debrief as every dispatch does, kept in `debrief.json` under
`Fixes`; Pilot was handed the run's debrief once, when the run completed, so this one stays in
the file the continuation commits.

**Its step is the continuation's, not the run's.** The close-out's continuation is a work item
of its own, and its list is the close-out's steps alone, `state.json`'s `close_out_progress`
(the operator, 2026-11-20: a close-out with a fixes pass publishes two steps): `close-out`, which
the continuation's session publishes itself (§ The steps Pilot shows), and `fixes`. The detached
launcher lists `fixes` `pending` at the end of that list and publishes it before it hands back,
so the step stands listed before it starts; the pass starts it as its first act, `Fixes`, and
pauses the `close-out` step's clock, so that each keeps a length of its own; its end, or any exit
of it, banks `fixes` and runs the close-out's clock again. The pass's sessions are `fixes`'s
conversations, its debrief entry's step is `fixes`, and its `wait` publishes the continuation's
list, never the run's `progress`, which stays the run's record as the run left it. A pass
relaunched after an error keeps its one step, the time it ran kept; a state from before
0.10.91 whose `fixes` step a pass left active in `progress` has it moved over.

A stop before the delivery starts the pass again from a clean slate: the trees put back, the
fixes branches deleted and what its session wrote in the store taken back, as a wrap-up's is
(§ After the last phase). A stop in the delivery or after it takes the pass up there, and one behind its
end, before the driver could say so, begins no other pass.

## The steps Pilot shows

The run keeps the steps it goes through in `state.json`'s `progress`, and the session's own
processes publish them as the work item's progress, its launcher once and its `wait` from then on
([pilot.md](pilot.md) § The progress, which holds what Pilot is sent and why). The driver writes
the list and calls nothing. A step is a `code`, a `label` short enough for a phone and a `state`:
`pending`, `active` or `done`, with no failed and no skipped state. The code is
`[<phase>.]<name>[-<round>]`, its name from a fixed set, and a round past the first is a step of
its own, never a reused one, so the tile shows the work growing. Each step also carries its
`kind`, the name Pilot estimates its length by, from the one map in `pilot_progress.py` (the
operator, 2026-11-20). A code once used is never given another meaning, since the debrief, the
labeller and Pilot's history read it:

| Name | Kind | Codes and labels | Active from, until the next step starts |
|---|---|---|---|
| `code` | `code-writer` | `P3.code` "P3 · \<title\>", `P3.code-2` "P3 · code 2" | a code-writer round's dispatch (the first, a fix phase's, a gate fix), through the gate and the merge after it |
| `sweep` | `sweep` | `sweep` "Full test run", `sweep-2` "Full test run 2" | a full test run that is made, to its record, and again through the test-fixer's rounds on its reds; the first is listed from the start, and one the run passes over, its record reused, is finished unrun. One that Delivery makes for origin's commits runs inside Delivery's step, whose clock stands still meanwhile |
| `review` | `review` | `review` "Slice review", `review-2` "Slice review 2" | a slice review's dispatch, through the driver's funding rule and the fix phases it appends; the first is listed from the start, and finished unrun where the run passes over it. A run before 0.10.145 reviewed each phase: `P3.review` "P3 · review" |
| `wrap-up` | `wrap-up` | `wrap-up` "Wrap-up" | the wrap-up, through its gate and its merge, or its leave-out |
| `docs` | `docs` | `docs` "Doc phase", `docs-2` "Doc phase 2" | a doc-writer's dispatch, to the merge of its branch |
| `delivery` | `delivery` | `delivery` "Delivery", `delivery-2` "Delivery 2" | a round of Delivery, from the hold on what the report owes to its last build and rollout: its gate, the checks, the wait for the lease, the pushes, and the test-fixers on a red of its gate or of a build |
| `acceptance` | `acceptance` | `acceptance` "Acceptance", `acceptance-2` "Acceptance 2" | a test round's dispatch, to its verdict and the verdict and push checks after it |
| `consult`, `test` | `consult`, `test` | as an older run listed them | nothing: the completion consult, which is retired, and the test phase before it was acceptance. Pilot's history has both kinds, and no new run adds to it |
| `close-out` | `close-out` | `close-out` "Close-out" | the close-out's continuation, published by its session, its clock paused while `fixes` runs; on the continuation's list, never the run's (below) |
| `fixes` | `fixes` | `fixes` "Fixes", "Fixes · 2 landed, 1 carded" once done | the fixes pass, after the close-out is answered: its dispatch, delivery and record; on the continuation's list (§ The fixes pass) |

The round is the one the run counts: the phase's code-writer rounds, the sweep runs, the slice
reviews, the doc phase's runs, the rounds of Delivery, the test rounds. A reattached round keeps
its number and so its step, and so does a round of Delivery that a resume takes up again.

At the start, on disk before the start is reported, so that the first `wait` finds it, the whole
known list goes in `pending`: each phase's `code` in the plan's order, then the first `sweep` and
the first slice `review`, which every run takes, then `wrap-up`, then `docs` where the project runs
that phase, then `delivery` and `acceptance` (`run_tail.py`). A resume keeps the list it finds, but
for the steps after the phases of a run that is still in its coding phases. Those are listed afresh,
before the start is reported, so that a run begun on an older plugin, which listed a consult and had
the test phase before the docs, shows the steps it will take. A state with no list, from a run
started before 0.10.29, gets the whole one, each phase already `✅ DONE` as `done`. A phase the plan gains, a split phase, a red phase, a fix phase, the
test phase's or the operator's, has its step added `pending` at the next parse, before the first pending step
of a later phase or of the run's tail, the first sweep's now among them. A step that starts goes
in before the first pending step, or is the pending one of its code, so the list reads in the
order the run went, and starting it marks the step before it `done`. A merged phase's steps are
all `done`, and so is a run's every step at exit 0.

**A step the run passes over** is finished unrun, `done` with no duration, never left `pending`
on a run that went past it: the sweep and the review once the run is past both, over a sweep on
record that stands or on a resume past the review; the wrap-up, where the report holds no live
entry; and at the run's end any that is left, as the docs of a project that switched them off on
the way. A step of a run that stops before it stays `pending`.

**The launch's list.** A fresh `run --detach` publishes the seeded list, every step `pending`,
before it hands back, whatever the driver has started meanwhile; a `--resume --detach` publishes
the list as it stood before the driver went on, read before it is spawned: done steps done, a
round the stop left active still active, the rest pending, those of a run still in its coding
phases as the driver is about to list them. So every step the driver starts after
the launch stood on the work item's first list, and only a round running across a stop comes onto
a continuation's list begun (pilot.md § The progress, listed before it starts). A publication
that fails is a line in `log.txt` and never fails the launch.

**The clock.** A step that starts carries `started`, the time its clock last started, and
`spent`, the seconds it banked before; its time is the two together, for `wait`'s `running` line
(`running: P4 code, 12m`, `running: review r2, 1h05m`) and, once it is `done`, for its
`duration`, the whole seconds Pilot keeps as its timing. Pilot is sent neither `started` nor
`spent`. The time a step runs is the run's own measure:

- **A usage halt is not in it.** The session-limit sleep pauses the active step's clock
  (`paused`), and it runs again however the sleep ends.
- **A step inside it is not.** The full test run that Delivery makes for origin's commits pauses
  Delivery's clock the same way, and a stop in between leaves it paused until the round goes on.
- **A stop is not in it.** Every exit banks the active step's open stretch, so the time the run
  then stands stopped, a hand-back's wait on the operator above all, is not the step's. A driver
  killed with no exit on record is banked up to its last sign of life, `log.txt`'s last write as
  the resume finds it before writing a line, a gate run it left open ended there too.
- **A reattached round counts whole.** A stop leaves the list as it stood: a bail, a halt or an
  interrupt keeps the active step active, so a stopped run's tile says where it stopped; the
  resume runs its clock on from what it banked, and the resume's next step marks it `done` with
  the time it ran on both sides of the stop.
- **A wait for the test-suite lock is in it**, as everything folded into the step is.

What fits no name is folded into the step it happens in, never given a step of its own: the gate,
the merge and a rebase onto a moved base into the code round before it; the test-fixer that takes a
sweep's red into that sweep; the review's funding
rule and its fix phases' append into the review; the wrap-up's gate and merge into the wrap-up. In
no step are the run's start (preflight, the tool and service checks, the setup) and refactoring's
counts.

**The conversations.** A step carries the sessions that did its work, each added to the active
step the moment the loop notes the session, from the round's start: the writer's, the
reviewer's, a gate-fix's, the test agent's, the doc writer's, the wrap-up's and the
test-fixer's, a sub-agent's work being its session's. A sweep and a round of Delivery spawn no
session of their own, so their steps name only those of the test-fixers on their reds.
They are kept as noted and sent clipped as pilot.md § The progress says.

**The gate mark.** The driver's own gate runs inside a phase's code round, its gate, the re-gate
after a fix and the measurement's re-gate, its runs on the merge base and those of the failing tests
alone, are timed on that round's step: `gate_started` on disk before the run, so a `wait` meanwhile
counts it as it runs, and its seconds added to `gate_s` at its end. Once they pass the repo's
`[progress] gate_mark_minutes` ([project-contract.md](project-contract.md)), 40 by default, `wait`
publishes the step `marked`, and the step keeps `marked` to its end (the operator, 2026-11-20). A
gate run under another step, is no code round's and is not timed. `wait` reads the setting from the
`.aiworkflowrc` of the repo it runs in, a missing or broken one taken as the default, so a
publication is never refused over it.

**The close-out's steps** are the continuation's, a work item of its own, never the run's:
`state.json`'s `close_out_progress`, beside `progress`, which stays the run's record as the run
left it. The continuation's session runs `run_loop.py progress <slice> --close-out start` before
its first step, which lists the step `pending` and then starts it, two publications in one call,
then `done` after its last, each publishing that list from the session's own environment
(`pending` and `active` are still taken, one of `start`'s two moves each); `pending` starts the
list afresh, since each
continuation's list starts empty, and `done` gives `close-out` the seconds its clock ran, none
where it never started, `fixes` as it stands. The fixes pass lists and runs `fixes` on the same
list (§ The fixes pass). `progress` refuses with exit 2 while a driver holds `run.lock`, writes
no `updated_at`, prints nothing and exits 0 whatever Pilot answered, what could not be published
in `log.txt`.

**A repeat round's why.** The step that opens a round past the first carries `why`, one line of
at most 120 characters saying what the round before left unsettled, cut with an ellipsis past
that. A round opens at its first step: a phase's at its `code` step, the slice review's at its
`review`, the full test run's at its `sweep`, Delivery's at `delivery`, a test round's at
`acceptance`. A round dispatched again
under its number carries none. The run keeps the why in `state.json`'s `why_next` from the moment the round before ends
unsettled until the step takes it off as it starts ([runner-state.md](runner-state.md) §
state.json), so that a halt or a resume in between loses none; a stop in between puts its own line
in its place (the table's last row), the last line set standing. Whose words the why is:

| What ended the round before | The why |
|---|---|
| A slice review's blocking findings, its round 1 fix phases automatic (on the next review) | the findings' own one-line summaries, in the review's order, joined by `;`; with none listed, "The reviewer found blocking issues" (or "critical problems") |
| Fix phases funded for some of a review's findings, from round 2 on (on the next review) | the funded findings' summaries, as above |
| A red phase gate | "The gate went red: " and the commands that went red |
| The test-fixer's `clean` on a sweep's red | "The test-fixer committed in " and the repos, then " on full test run 1's red, so the sweep runs again" |
| Red phases appended for a sweep's red (on the next sweep) | "Follows P9, for full test run 1's red: " and the red rows |
| Acceptance's `findings` | the test agent's `why`, on the next test round; without one, "Acceptance appended P9" |
| A round of Delivery (on the next one) | the phases merged since, "Follows P9", or "Goes over it again", then what sent the last one back to the code, as "the build's red has a phase", or that its last rollout failed or the run stopped after it; or "Commits came in behind the last one". Read off Delivery's record as the round starts, so no `why_next` holds it |
| A sweep run again with nothing above | what the wrap-up's gate met red of the base's on a tree the recorded sweep never ran on, the repos origin was taken in since it, those that moved, or the gate ruling withdrawn |
| A stop the resume follows | an operator question: "Follows the operator's answer to the question the run stopped on"; a run's action: "Follows what was pasted back on the action the run stopped on"; a timeout: "The round before ran out of time: " and what ran out; any other: "Resumed after the run stopped: " and its reason |

The test agent's verdict carries `why` for this; the reviewer's findings carry
their summaries already. A second doc phase names the phases it follows. The wrap-up and the fixes
pass have one step each, and so no why.

## Protocol invariants

Every spawned agent ends by writing the verdict JSON named in its dispatch, its debrief in it
([runner-state.md](runner-state.md) § debrief.json), and leaves the worktree committed. A miss gets one resume-nudge each — the verdict nudge for a missing verdict,
the commit nudge for a dirty tree — and a verdict on disk after either counts: a session that
ended without one routinely writes it while committing on the commit nudge (slice 198 P6
committed its code, its done-record and a valid verdict there; the driver's earlier `blocked`
ruling stood, bailed the run, and `--resume` spent a fresh executor round on finished work).
Only after both nudges does a missing verdict count `blocked`, and a tree still dirty bails —
save for the test-fixer on a phase gate's red or the full test run's, whose miss is
`issues` and whose leftovers the driver takes back (§ The per-phase round), and the wrap-up, whose
miss is a soft failure. A nudge whose answer is the harness's synthetic no-op — no response, or "No response requested." —
never reached the model: the session's last turn ended with a background task whose completion
had landed mid-turn, and the first resume after that is the harness's stopped-task bookkeeping
([agent-dispatch.md](agent-dispatch.md) § Nested delegation). What the driver does with that
no-op depends on which nudge got it. The commit and push nudges are sent once more:
the session's work was done and only the nudge was lost. The verdict nudge is not — a session
that ended without its verdict *and* answers with the no-op was cut mid-wait, and the report it
was waiting on is gone, so "do not start new work" would leave it no legal move but `blocked`
(slice 209's doc-writer lost the fourth of four surveys, twice). The driver resumes it with the
recovery prompt instead: the report was lost, its transcript is saved, recover it — the
sub-agent resumed for its report, a command's output file, the tree for what already landed —
re-dispatch only what cannot be recovered, then finish and write the verdict. That resume runs
under the role's own timeout, not the nudge's, and is the same round — its number kept, its
duration added to the row — at most twice per round (the doc-writer yields twice); past that
the verdict nudge falls back to the same-prompt retry. A session killed by the account's
session-limit window is not an agent outcome: the driver waits out the stated reset and
redispatches the same round — nothing counted, the active step's clock paused through the wait
so that it is no time of the step's ([§ The steps Pilot shows](#the-steps-pilot-shows));
Pilot's halt ends that wait early (below). One killed by any other usage limit, the weekly one
above all, halts the run (below). The
driver asserts its agent definitions resolve before dispatching anything (`kc session
create-headless --agent` does not validate names).

**The loop stops at Pilot's halt.** Pilot writes `/work/.quota-limit-halt-requested` while a usage
halt or the project's pause holds ([pilot.md](pilot.md) § The nudge and the halt). The run loop
looks for it at its safe points, where nothing is in flight: each iteration of the phase loop;
every dispatch, once the round's number is drawn and its in-flight record written, so the resume
dispatches it fresh under that number, as after an interrupt there; every push and every check before
one; every take of origin before the push; every poll of the devlock wait and of the wait on a build;
and every minute of the session-limit sleep, which then ends early and leaves the redispatch's check to stop the run. A
running role's turn, a running gate and a push in flight finish first. So does the work of the
devlock wait where that switch is on, a take of origin and the sweep on it (§ After the last phase):
it runs between two polls, begins only once the poll before it has found no halt, and the poll after
it looks again.
Found, the run releases the devlock, records the stop in `state.json`'s `halts` and exits **7**
with `run_phase` where `--resume` re-enters — the interrupt's path, branches left as they stand —
and nothing else: no bail, no `bailout.json`, nothing for the close-out report, since the run is
not over. The stop passes the wrap-up's leave-out as an interrupt does, and the resume takes that
stage up as § After the last phase says. Present at the start, the file refuses the start with exit 7 and nothing
recorded, so the start after it is the same command. The plan loop looks for it before each pass
([plan-loop.md](plan-loop.md)).

**A usage limit no wait covers halts the run too** (AIWF-327;
[agent-dispatch.md](agent-dispatch.md) § Account usage limits are not an agent outcome). A session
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
gitblit's daily mirror of it, and what waited for the stage's end was out of its reach: AIWF-34
cited a close-out a day ahead of GitHub, and the Notifications card N-1 a NotificationsSpecs
commit no clone could find (AIWF-159). The run never takes origin into the spec repo — no rebase,
no merge — and a push that fails never stops it.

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

**The loop runs only under the plugin version its agents load.** A loop keeps the version it was
launched from, while every session it spawns loads the installed plugin
(`~/.claude/plugins/installed_plugins.json`); a 0.9.43 plan loop drove a 0.9.47 plan-writer,
whose `owed_after` it ignored without a word (AIWF-16). So both loops compare their own
manifest's version with the installed one at startup and before every dispatch, and bail
`plugin_version` (exit 3) on a difference, naming the installed copy's `tools/` path to relaunch
from — the run loop with `--resume`, the plan loop by a plain rerun. A missing file or entry
passes: the check never holds a loop up on its own bookkeeping. So does a loop that runs from
outside `~/.claude/plugins/`, a checkout such as a branch a session was given with
`--plugin-dir`: a `kc session` takes no plugin directory, so its agents load the installed plugin
whatever the loop runs, and the difference is that run's premise. The log says so once, naming
both versions. The same
points reject a `verification.json` item key outside [plan-template.md](plan-template.md)'s schema as
`protocol_failure` — the second guard, for a newer agent's field the driver would otherwise drop.

**The loop does not start over an open pre-run action.** At startup, fresh or `--resume`, before
any dispatch, the run loop reads the slice's close-out store for the actions whose headline
begins `Before /dev:run-slice` ([close-out.md](close-out.md) § Who writes what, when) and
evaluates each one's check (AIWF-88; the vocabulary is `tools/checks.py`'s, which the store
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

**Every operator question is a document before the exit.** A bail that exits 4 renders its asks
into the slice's `asks/<n>-<slug>.md` through `asks.py` before it exits, and names the file in
`bailout.json`'s `document` and the `bailouts` row, for the stage to register with Pilot
([pilot.md](pilot.md) § The documents): a writer's question as a decision where its verdict gives
`options` (and the `recommend`), a question otherwise, its options said in the body where
`asks.py` refuses them; a role's `action` as an `action`, what to paste back closing its body;
the driver's own question on a review and on a red its phase did not settle as a decision with
its courses; each close-out entry owed before the slice goes out as a decision, or as an `action`
where it is the operator's to do;
a plan problem and an exhausted generation as a decision with the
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

**The loop does not start without the tool containers its Targets' manifests call.** At
startup, fresh or `--resume`, once the plan's Targets resolve and before any dispatch, the run
loop scans each Target repo's `.kubecoder/project.yaml` for `cexec <tool>` calls — a text scan,
never a parse of the manifest, and a guarded call does not count: `if cexec …`, and both halves
of `! cexec X … || cexec X …`, quoted or not, up to the statement's next `;` or `&&` — and holds them against the tool containers the environment runs (`kc env describe`). A
tool missing bails `missing_tools` (exit 4), naming each tool, the manifest that calls it and the
`- use: <tool>` line to add under `tools:` in the host's `.kubecoder/config.yaml` — or, where that
line is already there, that the pod predates it and `kc env restart` applies it. The run-slice
session can fix neither (the restart ends it), so the bail is the operator's. A repo whose gate
the plan's `## Driver rulings` waive for every verb the loop-tail sweep runs — `gate` for test,
`accept` for lint and build, on every component — is not held to it. The plan loop runs the same
check at GO ([plan-loop.md](plan-loop.md)), `--dry-run` lists it as a problem, and a run that
meets `cexec: tool "X" is not available` mid-run anyway — a component a phase registered, an
environment that changed — reads it the same way: a sweep row or a doc-gate verb is `unrunnable`,
not red, like a row that ran nothing; a phase gate bails `missing_tools` instead of spending fix
rounds against a tool that is not there. FieldnotesApp slice 001's P6 ran in an environment
without `aac-tools`: `kc project test` failed at `cexec aac-tools gen-architecture` after ten
minutes of writer work and handed back `blocked`, and the fix ended the session that would have
resumed it; Ansible slice 033 bailed at the sweep on KubeCoder's lint and build rows for the
same reason and needed `accept` rulings to get past them.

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

- **In the phase gate, the doc gate and the wrap-up's gate in another repo**, either bails `service_oom_killed`
  (exit 4) before a fix round or a leave-out. The details name each
  container and the command, and for a service the limit it was killed at and when. They also
  give the fix, which is the operator's because of the restart: `resources: {limits: {memory:
  …}}` on the container's `- use: <name>` entry, under `services:` or `tools:`, in the host's
  `.kubecoder/config.yaml`, then `kc env restart`. The wrap-up lets the bail past as it does an
  interrupt (§ After the last phase), and the fixes pass stops on it too.
- **In the loop-tail sweep** the row stays red, is not re-run — the same tree meets the same
  limit — and reads `RED: <name> OOMKilled at <limit>` or `RED: <tool> tool container lost
  mid-run`. The run bails `service_oom_killed` on it as a gate does, with no fixer and no red phase,
  and drops the sweep's record, so that the resume runs the suites again. A kill during a red row's rerun of its
  failing tests alone makes that run no measurement, and the whole suite runs again.
- **On the merge base**, in a red gate's measurement, a kill makes that run no measurement
  (`oom_killed`) rather than a bail. On the tree, a run of the failing tests alone bails as the gate
  does.

A kill older than the command counts for nothing: `lastTermination` outlives the restart that
follows it. A red is checked whatever its log says, because a dropped connection reads
differently in each driver and language, and the call is one kc read. Where kc does not answer,
a warning is logged and only cexec's line counts. PilotApp slice 036's postgres was killed at its
512Mi limit during 4 of P2's 5 gate runs. The writer spent 46 to 96 minutes treating the dropped
connection as a regression, and P4's gate died 4 times in 5 before it bailed after 77 minutes.
Seven kills cost about 3 hours (AIWF-139). PilotApp slice 066's sweep reported
`frontend test → RED (reproduced)` when the modern-app tool container had died at its
8Gi limit and no test had failed (AIWF-259).

**The loop sets up its Target repos before the first dispatch.** At startup, fresh or `--resume`,
right after the tool and service checks, the run loop runs a bare `kc project setup` once from the
root of each repo the tool check holds — every pending phase's Target repo and the code repos the
run has touched, each once, those with a `.kubecoder/project.yaml` only — with the output in the
slice's `setup/<repo>.log` and a `[setup]` line per repo in `log.txt`. A repo that defines no setup
(exit 3) passes. A red setup, or one still running after 900 s, is a warning and the run goes on:
the gate decides, and meets what setup could not fix exactly as it would have without the step. A
gate that fails on install state rather than on the change sends an executor into fix rounds on
code that is fine: Architecture slice 034's P11 met `No module named 'click'` in a sibling Target
never set up, KubeCoder slice 238's P1 `No module named 'croniter'` in a venv behind its lockfile,
and `kc project setup` fixed both in about a minute. `--dry-run` runs no setup. A repo that takes a
moved origin before a full test run or the push is set up once more, the same way,
before the sweep on it.
