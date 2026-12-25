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

```
while phase := next_unfinished_phase(plan.md):   # re-parsed every iteration, document order
    executor session → gate → merge → driver stamps ✅ DONE
refactoring         → once: what is over the [refactor] bars gets a split phase per Target, loop again
full test run       → the driver runs lint+build+test per component; a red goes to the test-fixer or
                      becomes a red phase, loop again; a run that holds none stands
slice review        → every phase no review read; funded findings become fix phases, loop again
wrap-up             → once: the close-out report reconciled and worked, its fixes gated and merged
doc phase           → one writer, from the slice's diff; again for a phase that merges after it
delivery            → the driver: what the report still owes, the gate over what was written since the
                      full run, the project's checks, origin, the devlock; then a repo at a time pushed
                      and its build followed to its end; a red goes the full run's way, loop again
acceptance          → one session rules every criterion on what was delivered, and makes the push itself
                      where the driver cannot; blocking findings become phases, loop again
```

Once the close-out is answered, a command of its own makes the fixes the operator ruled for (§ The
fixes pass).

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
manifest of its own — where a project's own rules for its spec repo go. The check reads only what
the phase changed since its merge base, and lists every whitespace error, conflict marker, ragged
Markdown table, unclosed code fence and unparseable JSON file in it, one `path:line: what` each; a
table, a fence or a JSON file that was already broken at the base and that the phase did not touch
is not its red. Either command red is the gate's red. Spec repos had no manifest, script or CI, so
every doc writer wrote a throwaway check and the driver's re-run had nothing to run (AnsibleSpecs,
2026-10-10). The driver gates neither the wrap-up's nor the doc phase's commits in the spec repo:
neither cuts a branch there. The doc-writer runs the check itself, over its own files (§ Doc phase).
**`Target: root` is the repo as a whole**: its gate is `--project root` first, and when that ran
nothing — kc's exit 3, a root that declares no `test:` — every other component's own, as the full
test run has them. Root's own `test:` is what a manifest's author made the whole-repo gate
(KubeCoder's `root` is the uv workspace; the Go and TypeScript components are disjoint suites, and
running every one there would run them all for a Python-only phase), and a root without one
(FieldnotesApp, on purpose — its CI runner would run both suites again) was never gated at all;
either way no suite runs twice. Each component's is a command with an hour of its own
(`GATE_TIMEOUT`), so a re-gate and the run on the merge base take the red ones alone. Until 0.10.187
one bare `kc project test` ran them all under one hour, and PilotApp slice 091's P7 ran past it
(AIWF-358). Every dispatch that names a `kc project … --project <component>` gate says that exit 3
is kc's "nothing ran", not red — the component declares no statement for the verb — and the agent
says what it checked instead. A component is the invoking repo's first. A name it lacks resolves in
the one sibling repo whose `kc project list` has it (read lazily, only for such a name), and several
owners ask for the repo path; the environment's repos sit side by side, the layout `../` Targets
already assume. The component set is re-read at every plan parse, so a component a phase registers —
declared by a `Creates:` line under its `Target:` ([plan-template.md](plan-template.md)) — is a
valid target from the moment the creating phase merges, and may be named before that on the
declaration's word. A declared name that another repo already has fails the dry run
(plan-template.md, the rule after `Creates:`). The run's own plan check, before every phase, goes on
where the name is the invoking repo's by the time the phase runs: that repo has the component, or a
phase that runs first creates it there. Elsewhere it stops on the plan as it does for a Target that
does not resolve, before the phase lands in a sibling: one case is a creating phase that merged and
never registered the component, whose name a sibling has.

**A component whose files another repo holds is no Target** (AIWF-337): one whose `cwd` resolves
outside the repo that lists it, as RecipeImportServer's `client` had `../RecipeImportClient`. The
phase would be branched, reviewed and pushed in the repo that lists it. The dry run and the run's
own plan check refuse it, in this repo's manifest or a sibling's, as a Target and as a repo of `##
Push holds` or `## Push order`. The way out is a manifest in the repo that holds the files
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
  the wrap-up, the doc phase and Acceptance, and before the first push (§ Delivery). One added after
  that is not run. Only what Acceptance appends for its findings spends a generation (§ The
  generation bar). A phase added while the run stood stopped waits for the review, the docs or the
  acceptance round the stop cut short ([runner-state.md](runner-state.md) § Resume and crash
  recovery).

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
  review's diff (§ Slice review). The merge records the origin commit the branch took in, as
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
  round's done-record in `plan.md` may describe the patch rather than the tree. A phase that merges with
  no writer after it has them in an event for the operator. A save that fails
  bails the resume rather than resetting. SecretRotator slice 051's P12 writer hit the session
  cap, the resume reset its test edits away, and the next writer rebuilt them from the dead
  session's transcript.
- **Fetch** — before the session, the driver fetches the target repo's `origin`. Between that and
  Delivery nothing does: the driver branches off the **local** base and ff-merges back into it, so a
  repo cloned days ago keeps the `origin/<base>` that came with the clone, and an agent reading that
  ref reads the day of the clone — one run's executor called a sibling-repo commit that had been on
  `origin/main` for a day "absent from origin" and raised a Blocker over it. Refs only, save one
  move, which is made again before the full test run and before a push where the driver takes origin
  (§ Delivery, *Origin*): before a fresh phase cuts its branch, a base that is a plain ancestor of
  `origin/<base>` — no commit of its own, so none can be lost — is fast-forwarded to it, by `merge
  --ff-only` where the base is checked out (a shared repo's checkout included) and by ref where it
  is checked out nowhere. A base checked out in another worktree, or a fast-forward git refuses (a
  dirty file the commits touch), is left with a log line, never a bail. Ansible slice 049's P10 was
  cut from a `main` ten commits behind origin, where slice 052 had edited the same anchors, and its
  push needed a hand merge. **A base with commits of its own** — the slice's earlier phases,
  unpushed until Delivery — **takes origin at the fresh phase's start** where the run pushes that
  repo: a repo of this environment's own is rebased onto `origin/<base>` in place, a shared repo's
  base merged with it in the shared checkout, never rebased. PilotApp slice 036 diverged at P3 and
  its test phase rebased for 18 minutes over conflicts in 15 or more files; slice 031 diverged at P5
  and its test phase's rebase took 29. Left with a log line, never a bail, the phase cut from the
  base as it stands: the spec repo, which the run pushes after each commit and never rebases or
  merges (§ Protocol invariants); a project that does not push and a repo the plan holds, which no
  push will be rejected for; a base checked out anywhere but there, a dirty tree, a rebase or merge
  already under way; and a rebase or merge git does not finish, which is aborted — a conflict is
  left to Delivery. A resumed phase is never moved, and a fetch that fails here is logged and the
  phase goes on. Where origin was taken, every code-writer dispatch of the phase says how many
  commits each side held and how the driver took them (`origin_taken`). Wherever `origin/<base>`
  still holds commits the base lacks — a fast-forward or a move left, or a resume after origin moved
  — every code-writer dispatch of the phase, first round and fix rounds, says how many each side
  holds and which of origin's changed paths the phase's own section of the plan names word for word.
  Agents carry the other half of the rule — never conclude a commit is missing from a tree you have
  not fetched yourself.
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
  made after it by the gate of what was written then (§ The gates after the full test run). Green is
  recorded commit+log, and the merge re-gates a head it does not cover. A red gate is measured, goes
  to the test-fixer, and only what that hands back spawns an executor fix round (*A red gate is
  measured first*, below; cap 3 gate-fix rounds, then `gate_red` bails). A red while a service the
  pod runs was OOM-killed, or a tool container was lost mid-command, takes no round: it bails
  `service_oom_killed` (§ Protocol invariants). A gate kc says **ran nothing** (exit 3: the target
  defines no tests) is neither: the phase proceeds as with no gate, and no green is recorded. A
  `gate` ruling in the plan waives the gate outright (§ Driver rulings).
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
- **The gate lints what it tests** — beside each `kc project test` the gate runs, it runs the same
  project's `kc project lint`, into the same log: `--project <c>` for the Target and every touched
  component; root's in two steps, `--project root` and then bare `kc project lint` where that ran
  nothing, decided apart from the test's; bare in a whole-repo sibling, and in a spec repo that
  carries a manifest, after the test. The bare lint ran every component's, so none is linted again:
  `gate_projects` records each one's as `covered`, neither red nor green. A lint takes minutes, so
  root's is one command where its tests are not. A component that is there only because root
  declares no tests has no lint of its own beside its test. A red lint is the gate's red and a fix
  round, like a red test. A lint that ran nothing (no lint statement) is skipped: it neither reds
  the gate nor makes a gate green whose tests ran nothing. A lint an `accept` ruling covers is not
  run (§ Driver rulings). PilotApp slices 008 (P10) and 020 (P9) gated a frontend on Playwright
  alone, so its `pnpm check` — eslint, `tsc -b`, knip — waited for the full test run, while the
  plans said "tsc is green at this phase's gate."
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
  same way. The copy works as the full test run's does (§ Full test run): a failed test's folder
  first, under the same cap, in a folder that ignores itself. A copy that fails is logged and
  changes no outcome. The run on the merge base keeps no copy. The measurement's `copied` lists the
  copies, and both gate-fix dispatches name them.

  **A red the re-gate passes that is red on the base too is older than the phase.** The round ends
  there: no fixer runs, the re-gate's green is the phase's gate, and the close-out report gets an
  entry per suite, labelled as a red the full test run notes is (§ A red full test run), with a card
  request to make the suite deterministic, which names the failing tests where they were measured
  alone. A green on the base is the phase's red, a red the re-gate passed included: a red that
  passes once more is no measurement.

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

  **A green the driver ran is not run again on the same tree.** Every gate the driver runs, a
  phase's, the full test run and those after it, records each `kc project` command that went green
  or ran nothing with the content hash of the tree it ran on, in `state.json`'s `gate_greens`, and
  only where the tree is unchanged after the run. A phase gate's test over a selection is not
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
  change does to it; the full test run says that, since it runs them all on one tree and never takes
  a green by this rule. So a green counts here from the last full test run of that repo on: one that
  run ran or took, or one a gate after it ran. A suite it left red is run again. What the driver
  cannot attribute runs in full: a change to the repo's `.kubecoder/project.yaml`, a file no
  component takes, a tree git no longer has, a repo the full test run never took in. A component
  whose files another repo holds goes by that repo's tree. A file that `root` alone takes is every
  component's for a `test` where root declares none, as it is at a phase gate there: nothing else
  would test it. A `lint` or a `build` that reads such a file is not run again for it, and the
  push's build shows that red (AIWF-367). Left out: a suite that exercises another component, as
  PilotApp's Playwright suite boots its backend, is not run at the tail after a change to that
  component alone; PilotApp's CI runs it on the push. Before 0.10.160 the gate on the docs ran the
  bare verbs, and slice 082's ran the backend's suite in full after three commits to the frontend.
- **Merge** — straight after a green gate: no review stands between the gate and the merge, and the
  slice review reads the phase at the tail (§ Slice review). Worktree clean; a base that moved under
  the branch has the branch rebased onto it first, the diff proven unchanged and the record's head
  repointed — an unclean rebase or a changed diff bails `blocked` with the branch left as it is and
  the rebase handed to the operator, and the resume takes the rebased branch as the one it asked for
  (gate re-run; [runner-state.md](runner-state.md)); then gate green on HEAD (re-run if it moved,
  the rebase included; red cannot merge), ff-merge into the base branch, branch deleted, stamp. A
  shared target merges instead of rebasing, in its worktree (§ The plan is the queue).
- Executor terminals: `question` pauses the run for the operator (exit 4 — the answer lands in
  the plan's rulings section and the run resumes); `action` pauses it the same way, bailing
  `run_action`, on an act outside the run the phase waits on — a person running a step and
  pasting back its output, a Job Pilot runs through a work item — and what was pasted back lands
  where an answer does, so a stop the plan designed never goes through an error's diagnosis;
  `blocked` is an error bail.

## After the last phase

The run finishes everything that writes, on a suite that was green before the review read it. Then
the driver takes the slice out, and one session rules the criteria on what was delivered. **What a
command and its exit code decide is the driver's, and a session is dispatched only for a judgment.**
Each step below is taken in its order. A step that leaves a phase to run sends the loop back to it,
and the steps behind it are gone over again as far as each says.

### Refactoring

Once a run, when the plan's last phase has merged and before the full test run, the driver has what
the run grew taken back under the bars. The refactor check (`tools/refactor_check.py`) counts
everything the stage repo's `[refactor]` table holds to a bar
([project-contract.md](project-contract.md) § Refactor), as the table reads at that moment, and not
only the slice's diff: the doc phase, the fix phases and the wrap-up all write after the count, so a
count of the diff would miss what they grew. A sibling repo's own table is that project's runs' to
count.

- **A split phase per Target.** Each Target that holds a finding gets one phase at the end of the
  plan's phases, with the check's text for its body, the findings by kind, each kind with its brief.
  The title says what it does for each kind: `### P<n> — Split the files over <limit> lines, cut the
  functions at complexity <bar> or over and merge the identical code in <Target>`. Behaviour never
  changes. A file's Target is the component that holds it, as the gate maps a diff (§ The per-phase
  round), the first in `kc project list`'s order where several do, `root` where none does. Identical
  code goes by its first copy's file, and a spec page's Target is the spec repo. The phase is on
  record first (`refactor`), then in the plan, committed in the spec repo, and spends no generation.
  It is no `appended_phases` entry, since a phase there is rework to the labeller.
- **It runs like any phase**, and the slice review reads it with the rest: a split moves code, and a
  cut or a merge rewrites it. Either is a judgment the suites cannot make (a suite passes on
  `test_x_part2.py`), and a phase after the one review would go unreviewed
  (`docs/research/file-size-plan-2026-12-12.md` § Why it runs before the review).
- **The driver counts again** once, when every split phase has merged, and appends no second one.
  What the count still finds, which its writer left as the brief allows, is a decision in the
  close-out report, each option worded as a `fix now` of the fixes pass's: to let the finding stand
  by the table, which is recommended, or to do it after all.
- **A check that cannot count is a stop**, never a pass (`protocol_failure`, with the check's fix).
  The resume counts again. [preflight.md](preflight.md) says when it cannot.
- **Once is once across resumes**: nothing is appended, counted or entered twice. With no table the
  step runs and finds nothing.
- **A plan with no phases is this step's.** `/dev:refactor`, the ad hoc refactoring run, writes such
  a plan, so the count is its plan. The driver starts on one only where the check finds something,
  and refuses it, as a plan with no work, where the check finds nothing or cannot count. `--dry-run`
  prints the split phases it would append, each with its `target=` line, so the start's push ask
  names their repos.

### Full test run

Once every phase has merged the driver runs `kc project lint`, `build` and `test` itself, a command
per component so that every red is seen, in every repo of the run (`state.json`'s `bases`) that
carries a kc manifest, the spec repo aside. It takes a moved origin first where the driver takes
origin (§ Delivery, *Origin*). Its record is `gate_sweep`, stamped with each repo's commit, and its
logs are in `<slice>/sweeps/r<N>/`.

**A run that holds no red stands for the rest of the run**, whatever merges after it: a later phase
has its own gate, and what is written behind it has the gates after it. While any commit had the
suites run whole again, they ran some five times a slice. It is made again only

- after something was done about a red in it: a fix is in the tree, or its red phase has merged;
- once a repo of the run has moved, where nothing in it ran: that is unverified, and proves nothing;
- where the `gate` ruling that waived one of its rows was withdrawn;
- before the push, in each repo that origin's commits came into since: taken by the driver or merged
  in a phase's branch, in a shared repo and in one the run never covered too; or by a hand that
  brought the base onto its origin, but only in a repo that the run covered, and not in a shared
  one, where every session's do. A red they brought is measured there against origin's side, where
  the gate before the push would put it to the operator. The take is on record before the base
  moves, so that no stop loses it. No review waits for that run;
- after the wrap-up, where its gate met a red of the base's and a repo has moved since (§ Wrap-up).

In the last two it runs in those repos alone. Any other keeps its rows, the commit they are of and
its greens (`since`), as a green on an unchanged tree stands whatever a sibling holds: PilotDeploy's
origin moves with every green build of PilotApp's, and would have PilotApp's suites run whole again
under the lease for a line of image tags.

**A row.** Every run takes, row by row, a green that an earlier gate recorded on the row's tree (§
The per-phase round, *A green the driver ran*). A command kc says ran nothing is `nothing ran`, no
red and no green. One whose tool the environment has not got is `unrunnable`, the same. One that a
ruling covers is shown as waived or accepted. A command past its hour stops the run (`timeout`).

**What the review and Acceptance get is the run as fact**, each repo named whose base moved since,
and no agent runs a green suite again. Neither is handed a red to route: **a branch with a red that
nobody has ruled on or placed is not pushed**. A known-red docs build "owed to the doc phase" was
let through once, pushed, and failed in CI: a spent session and a failed build for a fact known when
the last phase had merged. So the run is made before the devlock is taken, but for origin's commits
that arrive under it.

**A red `test` row is run once more**, its failing tests alone, by the rules and for the reasons a
red phase gate is measured by (§ The per-phase round, *On the failing tests alone*). It stays red
either way and its mark says how the rerun went: a red that passes again is reported, never dropped,
since one apparent flake was a real bug in a template's test setup. What differs from the phase
gate:

- Where a listed test goes red again, the list also runs on the commit before the slice, in a
  worktree: the commit the repo stood at before the slice's first commit there, or origin's side of
  the slice's commits once origin was taken in (`slice_starts`). Each test is placed by the two,
  `phase` meaning the slice's work. With no commit of the slice's there, or a run that measured
  nothing, nothing is placed.
- **Where none goes red again, the whole suite runs again**, once, and its outcome is the rerun's. A
  test may pass alone and go red in the suite every time, from what runs beside it, and a noted red
  lets the run go on, so that a pass of the tests alone would let it go on with the suite never
  green on the tree. The same where the list was no use, and one that times out is the outcome and
  no bail. Until AIWF-314 the rerun was always the whole suite: 14 of them took PilotApp 121
  minutes. Where both whole runs left a list, the mark and the test-fixer's dispatch say which of
  the first run's tests were red again and which are new. Only a test red in both and green alone is
  said to pass alone and fail in the suite.
- What each run left is kept in the run's folder: the `test_results.md` it wrote, under the repo's
  and the component's name, since two suites writing one file overwrote each other's cause; and of a
  red one the Playwright `test-results/`, under 50 MB, a failed test's folder first, in a folder
  that ignores itself. A passing test's logs once filled the cap and left the failing test's
  `backend.log` out.

A lint, a build and a red that a container's death explains are not run again.

**A red `test` row in a repo whose phase gates select goes on record** (`selection_reds`, AIWF-318):
what the choice to select is judged by ([project-contract.md](project-contract.md)).

### A red full test run

Each red is routed by the driver's own rules, with no session asked (`red_run.py`). A row a ruling
covers is no red. A row that had its red phase asks before any other is routed.

| The red row | What the driver does |
|---|---|
| a `test` row, in a repo that is not shared | the test-fixer's round, whether the rerun reproduced the red or passed |
| a `lint` or a `build` row | a red phase on the row's component |
| a row in a shared repo | a red phase: a fixer's commit cannot be taken back out of a tree that holds other sessions' work. A suite the driver's own runs put before the slice is noted instead |
| a row of a component whose files another repo holds | a red phase on that repo, whether or not the slice made the red: no run on an earlier commit can place it (§ The plan is the queue) |
| a row a container's death explains | the run bails `service_oom_killed` before anything else is routed (§ Protocol invariants) |
| a row that had its red phase | the operator's question, wherever its red is measured now |

**The test-fixer's round** is one session in the row's repo, on the base, before any phase is
appended: one round per suite per run, Delivery's counted apart. Mechanical work goes there first. A
test that still pins what the slice changed on purpose was seven of the eight real reds of 22
PilotApp slices, and a phase for one takes about half an hour. Beside what a phase gate's fixer
answers, its verdict says where the red belongs (`placed`) and which Target the fix belongs in
(`target`, a bare component being one of the repo it worked in;
[test-fixer.md](../agents/test-fixer.md)). It is held against its commits as a phase gate's is.

- `clean`, its fix committed: the full run is made again. No phase, no generation. The fix counts
  while it is in the tree: taken out by hand over a stop, the red has none.
- Not settled, and the slice's own: what it committed is taken back, and a red phase follows. Any
  other commit made on the base meanwhile, and any edit, is put aside before the base goes back
  ([runner-state.md](runner-state.md) § What the driver takes out of a repo).
- Not settled, and older than the slice or placed nowhere: the red is **noted**. The report gets a
  defect entry with a card request, one per suite, the row reads `noted (close-out <id>)` on that
  commit, the push is not held, and no phase is appended. A later commit in that repo is a tree
  nobody judged: a red there is measured and routed again, and noted again under the same entry. A
  note covers the suite's tests and never a container's death.
- `blocked`: what it left is taken back, the run bails with its summary, and the resume makes the
  run again, since what blocked it is outside the tree. On a red that passed on its rerun it stops
  nothing, as at a phase gate (§ The per-phase round): the red goes by its placement, and an event
  has the fixer's words.

**Where a red belongs is measured, never argued.**

1. The fixer's measurement of that very red comes first: the slice's, where one of the failing tests
   is. What a fixer found of the suite in an earlier run places nothing, since that was another red
   on another commit.
2. Where it placed nothing, the driver's own runs of the failing tests do: older only where every
   one is.
3. Where a red that reproduced is still unplaced and no verdict says `unplaced` of it, the suite
   runs whole, once, on the commit before the slice, and is held against the runs on the tree as a
   red gate's is (§ The per-phase round, *A test command's red on the base*). Red on the same tests
   it is older, and else the slice's. So is one that measured nothing or told nothing (`unread`), so
   that none goes out unlooked at: the suite may have been red there for want of a checkout beside
   the repo, which the worktree lacks.
4. A red that passed again and that nobody placed is noted, where a fixer can take it at all.
5. A suite that was noted before and that nothing places now has one more round of the fixer's, on
   this red. It comes back each time another fix or origin moves the repo. A phase for it could not
   pass its own gate, and noted by what was found earlier it could hide a new red beside it.

A pass is no measurement. PilotApp slice 038's P7 put a deadlock in the database pool, red in 7 of
14 full runs after it and in none of 5 before. It was called a flake and hidden by a raised timeout
until someone counted the reds per phase, about three hours of a 9.5-hour run. Slice 039's product
regression was called a flake on one pass and went out.

**A red phase** is appended as a split phase is: on record first (`red_phases`), then in the plan,
committed, with no generation spent. There is one per Target, `### P<n> — Resolve the full test
run's red in <Target>`: the Target the fixer's verdict names where the driver can resolve it, else
the row's component.

- It is on record as soon as its red is known to be a phase's, before the next row's fixer starts,
  and the sections follow together once every row is routed. A stop in between leaves the phase
  owed: the resume appends it before anything runs again, whether the suite would pass by then or
  not.
- Its writer sees the red before it changes code and keeps the failing test. Where the red does not
  come it changes nothing and says what it ran.
- It is gated and merged as any, but a red at its gate is measured on the commit before the slice.
  Its merge base is the tree its red was found on, where a race of the slice's would be red too and
  pass as older than the phase.
- The full run is made again after it, also where it changed nothing, and the slice review reads it
  with the rest. One for a red of Delivery's is reviewed, documented and delivered, with no full run
  of its own.

**One red phase per red row per run.** A row red again after it stops the run with a question
(`red_question`, exit 4), an ask a row. Where the red is measured by then makes no exception: the
driver's one run on the commit before the slice can be red by chance, and the test the phase was for
would go out noted. The document says what each answer does.

- Once more is one further phase, on record before another suite's fixer commits. The answer is for
  the tree it was asked on: with a commit since in a repo that is not shared, a red asks again.
  Where another session's commit in a shared repo has the full run owed again, the phase is appended
  first, since that run could pass by chance.
- To go on takes a `- accept <target> <verb> — <why>` bullet, for that component alone (§ Driver
  rulings). An answer with no bullet written costs one phase, and the question comes back.

A stop in a fixer's round is taken up before anything else runs, since the fixer may have moved the
commit its red was on ([runner-state.md](runner-state.md) § Resume and crash recovery).

### Slice review

One fresh **code-reviewer** reads every merged phase that no review has read, the first time the
whole slice (AIWF-290). A phase is the unit the driver gates, merges and would roll back, and the
review reads the finished work once, as the reviewer of a pull request does. **It starts on a full
test run that holds no red.** Round 2 and later start on the fix phases' own gates. Where that run
ran nothing the slice is unverified, and the review is told so.

**What it is handed** beside the plan, `verification.json`, the repos' conventions and the skills of
the phases under review:

- **The diff, written by the driver**: one file per repo under `<slice>/review/diff_r<N>/`, a
  section per phase, `git diff --stat` and then the diff over the range the phase landed (`landed`).
  Never the base branch since the slice began, which in parallel lanes holds the other lanes'
  merges. The spec repo's `slices/` tree is held out.
  - Of a phase that merged origin's commits (`landed.origin`), the section is the phase's head
    against git's own merge of the two (`git merge-tree`): the conflict resolutions and the phase's
    own edits, with the conflicts listed. That leaves 22 of the 172 files in PilotApp slice 052's
    P19. Where git cannot make that merge again the section is the whole range.
  - A phase that changed nothing the driver could diff is stated as such: one Ansible phase's work
    sat in 13 scratch clones while its Target's range was empty.
- **The commits a phase made outside its Target**, each a section in the file of the repo it is in:
  those its writer's verdict reports (`commits`), and those its `Review: <file>` gained since the
  phase began ([plan-template.md](plan-template.md)). RecipeImportServer slice 004's P3 targeted the
  backend and moved a golden card in the spec repo, which can turn a suite green by itself, and no
  file of the review's said so (AIWF-342). In a shared repo and the spec repo, where other sessions
  commit, the writer's word is all that credits a commit. In every other repo of the run the driver
  finds what the verdicts leave out (§ Delivery, *Whose a commit is*), and the section says that no
  verdict names it. One the driver cannot diff is a row that says why.
- **What the run's own rounds committed on the bases**, closing each repo's file: what the
  test-fixer and an acceptance round reported and no earlier review was handed. No phase's range has
  them, and a test-fixer's can change what an existing test asserts. **Such commits start no
  review**: with no unread phase none runs, and the log names those that no review read. The
  wrap-up's are none of them, since what it fixes has no reviewer
  ([close-out.md](close-out.md#the-wrap-up)).
- **The full test run's report as fact**: a green row is not run again, a noted one is no finding,
  and a repo whose base moved since, or that the run did not cover, is named.

**Every diff the driver hands an agent is redacted.** Each line inside a Secret's `data:` or
`stringData:` is a stub, `[Secret <name>: N data lines]` (`tools/redact_secrets.py`): slice 050's
range printed five removed Secrets' CA keys and passwords to a reviewer that ran `git diff`. The
paths under a phase's `Never print:` are held out of its sections, and out of every section over a
commit of no phase's range in a repo that phase landed in. A section that comes out empty by that is
a row that says so, and one the redactor cannot redact bails `redaction` before the session starts
([runner-state.md](runner-state.md)).

**Which findings fund a fix is the driver's rule** (`review_call`), read off the round and the
verdict's findings, with no session asked. A review starts a **cycle** at round 1.

| Round | What it does |
|---|---|
| 1 | every finding tagged blocking funds a fix phase |
| 2 | a finding tagged blocking on an anchor other than `none` funds one, whatever its severity. With none the slice goes on |
| 3 and later | such a finding is the operator's question (`review_question`, exit 4). With none the slice goes on |
| any | a `critical` verdict is the operator's question; so are, from round 2, findings the driver cannot read |

**A Major or a Blocker on the anchor `failing-test` or `coverage-gap` counts as tagged blocking,
whatever its tag** (AIWF-315), at every round and under a `signoff` too, unless its category is
`comment-prose`: comment wording drives no round. Those two anchors name a failing test and a
criterion the diff leaves uncovered. `contradiction` does not say whether it names a criterion or a
line of the plan, so the reviewer's tag stands there. PilotApp slice 094's reviewer anchored a Major
on a failing test, wrote that it departed from a criterion and tagged it advisory, and nothing was
funded; of that project's 64 Majors on the anchor 60 were tagged blocking. The reviewer's tag stays
on record, the driver's reading beside it (`raised`).

**A funded finding becomes a fix phase.** The driver appends one per Target that holds a funded
finding, at the end of the plan's phases, `### P<n> — Resolve slice review <N>'s findings in
<Target>`, and commits it in the spec repo. It spends no generation. It runs as any phase does:
writer, gate, merge, stamp.

- Its writer works **failure-first**. A finding whose failure does not come is **refuted**: no code
  changes, the evidence goes into the review file and an event of the close-out report, and it is
  never relitigated.
- It resolves its funded findings alone. Advisory ones stay in the review file and the report.
- Each finding's `target` routes it. Where the reviewed phases share one Target, all go there. One
  whose Target is none of theirs gets the reviewer's session nudged once to name it, and is then the
  operator's question.
- Review round N+1 reads the fix phases alone, the rest of the slice its context. Fix phases that
  changed nothing and refuted every finding they were funded for settle the cycle with no review.

**Work that lands later gets a cycle of its own**, from round 1, on that work's own gates: a phase
of Acceptance's, a red phase, an executor's flaky-test phase, an operator's edit. One that lands
while a cycle is open closes it, and everything unread starts at round 1. `state.json`'s `review`
has which phases were read.

**The question names the findings, and the document says what each answer does.** The answer is the
resume's first work, ahead of a phase the operator added with it. What the resume goes by:

- **Fix once more**: fix phases for the findings the question named, with no review before them. The
  next review goes by its round's rule, so past round 3 a finding that clears the bar asks again.
- **Go on**: a `- proceed R<N> — <why>` bullet under `## Driver rulings`
  ([plan-template.md](plan-template.md)). One already in the plan answers before the question is
  asked. An answer with no bullet written costs one fix round.
- **Take it out**, after a `critical` alone: for what a commit must not carry and no later one takes
  back, a secret or what the project's rule for a public repository forbids. The stage's session
  takes it out of the commit that has it, among those origin does not have, and writes `- rewrite
  R<N> <finding ids> — <why>`. No fix phase is funded for those findings, one per Target is for the
  others the question named, and an event says what was done. **The ruling is held against what the
  commits say**: where every commit the review read in the finding's repo is still there with its
  message and its lines, moved by a rebase or not, the run stops (`blocked`), as it does over an id
  the review did not find. It is read before a `proceed` of the same review; the two together have
  the slice go on with what the first does not name. The driver's record of the slice's commits
  follows a rewrite (§ Delivery, *Whose a commit is*), so that nobody is handed the old diff with the
  text in it.
- **Stop the slice**: the run stays stopped.

What the slice goes on with unresolved, the findings a later round left unfunded among it, stands in
the review file and in an entry of the close-out report, whose trigger and impact are `unknown`, so
that the wrap-up looks at it. The reviewer may split its reading across sub-agents
([code-reviewer.md](../agents/code-reviewer.md)), and has two hours.

### Wrap-up

Once a run, when the review is over and before the docs are written: what writes is finished before
anything goes out. One `dev:wrap-up` session reconciles the close-out report, settles what is owed
before the push and before Acceptance, and works through what the table gave it. What it does with
an entry is [close-out.md](close-out.md#the-wrap-up)'s. It runs whenever the report holds a live
entry, since reconciling is its job, and has no switch.

**Its commits stand on a branch of their own**, `phase/<NNN>-wrap-up`, cut from the base in every
code repo the slice touched, but one the plan holds and one sessions share, which are not its to
change. In the spec repo it commits on the branch checked out there, as every agent does. Its
dispatch names per repo the files the slice changed (in `wrap_up_files.txt` where they are more than
forty) and the checks for its own fixes. It is handed no diff, and reads one through the redactor.
It runs no suite: the driver's gate behind it does (AIWF-313). In PilotApp's slices 075 to 094 the
session ran a component's whole gate in all 13 wrap-ups that changed code, 13 to 21 minutes each,
then the driver ran the suites again, and neither of its two reds was a fix's.

**Its gate** runs on those branches once the session has ended (§ The gates after the full test
run), each suite whole in every repo but the primary, whose gate can select. A repo with no manifest
has none. Once every repo is green, each branch is fast-forwarded into its base, locally. The
slice's push carries it.

**Whose a red is, a live run says.** A command that goes red or times out runs once more on the same
tree, and green there it goes on: PilotApp slice 031's gate went red on one test of 497, a timeout,
and that one sample dropped five fixes. Red twice, the same command runs on the base without the
wrap-up's commits. That run is always made: slice 084's wrap-up was left out over two flakes held
against a green from hours before, with two verified fixes in it (AIWF-335).

| What the runs show | Whose the red is |
|---|---|
| both runs with the commits listed their failing tests, and none is in both lists, as in slice 084 | nobody's: a flake, whatever the run without them came to |
| a test in both lists | the wrap-up's, unless that very test is red without the commits too, or the full test run noted it |
| one of the two left no list | held against the run without the commits as a phase gate's red is against the merge base's (§ The per-phase round): `no_test_ran` and `other_red` are the wrap-up's, `red` and `unread` the base's. So is one the full test run noted |
| a `lint` or a `build` | the base's where it is red there |
| a timeout | the base's where all three runs timed out |
| anything these do not tell apart | the wrap-up's |

**A red that is not the wrap-up's leaves nothing out**, which would hold the push on every entry it
settled: the gate goes on to the commands behind it.

- One the full test run noted, on the same tests or where nothing tells the two apart, has its
  entry. A red on another test of that suite is another red.
- A flake, and a red of the base's where no repo has moved since the full test run, is entered as a
  defect with a card request.
- A red of the base's **once a repo has moved** since, or in one that run never covered, was perhaps
  made by a phase that merged after it, a fix phase that breaks a build no phase gate runs. So the
  full test run is made again before the docs, in that repo and those that moved, and its red goes
  the way of any (§ A red full test run). The wrap-up does not run again. A command green there was
  a flake after all, and is entered as one.

**The wrap-up is never a reason to stop a run.** A timeout, a missing verdict, a `blocked`, changes
it left uncommitted, a commit outside its branches, a red of its own, or an error of the driver's in
the stage is a *soft failure*:

- All of its commits are left out, in every code repo, green ones included. The branches stay,
  unmerged. What is uncommitted in a tree is put aside, since somebody may have made it there
  beside the session, and so is a commit on a base
  ([runner-state.md](runner-state.md) § What the driver takes out of a repo).
- What it wrote in the store and in `verification.json` is taken back (below). What else it
  committed in the spec repo, a fold or prose, stays, since that tree has no branch of the
  wrap-up's.
- An event of the report names the branches, where each thing that was put aside is, and what is
  still owed before the push or Acceptance, since the run stops on that (§ Delivery, *The hold*). Where commits stand on the branches it asks
  to land them, which is a `fix now` of the fixes pass's.
- Each entry it was given, or changed, gets the run loop's note on what became of it.

In a shared repo a base that moved meanwhile and an uncommitted edit are another session's, and are
not held against it. Memory is the operator's: a gate's `service_oom_killed` is the one bail the
stage lets past.

**Taken back is what the wrap-up wrote, and nothing else** (`take_back.py`). Others write in the
same two files, over a stop above all: the operator adds a phase with its criterion, enters an
entry, strikes one.

- In the store the signature tells, field by field and label by label. What is signed `wrap-up`
  goes, and what anyone else signed, or nobody, stays. The id of an entry that goes is not given out
  again.
- **What has an entry owed stays**: the relabel or the amendment that makes it so, a last word of
  `--unsettled` on it, and an entry of the wrap-up's own that is owed. That is about the slice's
  commits, which stand, and nobody else may read them for it before the hold does. Its strike and
  its clearing note go all the same, since the fix behind them does not stand, and the entry is live
  again.
- In `verification.json` nothing is signed. A criterion it reworded goes back, one it took out comes
  back and one it added goes, unless it is otherwise than when the session ended, which is by hand.
  Where the driver died with the session that is not on record: every one worded otherwise goes
  back, one that came since stays, and an event has each criterion's two wordings, since the
  operator's own can be among them.

### Doc phase

After the wrap-up, so that the docs are written once, from the code as it goes out. One
**doc-writer** session reads the project's slice-doc-plan doc (`doc_phase.plan`) and executes it:
the pages that already describe the changed behaviour, brought up to date from the slice's diff, on
a branch of its own, never pushing ([doc-writer.md](../agents/doc-writer.md)). It carries no slice
task and owes no criterion. What doc work is a phase of the plan instead is
[plan-template.md](plan-template.md)'s.

**What it is handed**: the plan digested, with every phase's done-record, and the slice's diff on
disk, `<slice>/doc_phase/<repo>.diff`, in a folder that ignores itself. A diff past the tool's
output limit round-trips through a persisted file, so it is read by path. Each file has

- a section per merged phase over its landed range, never to HEAD, which is the doc branch;
- the commits a phase made outside its Target, the slice review's set (AIWF-67: slice 057's two
  runbook corrections were in no section);
- and, closing it, the slice's own commits after its phases: the test-fixer's, an acceptance round's
  and the wrap-up's, each with the role that made it (AIWF-260: PilotApp slice 066's tail reworded a
  schema, and the writer found it only by `git log`).

A role is credited with the commits it reports and with no other, never by a range or a time window
(AIWF-285). In the spec tree other sessions commit: slice 072's rounds were credited with two design
records of Pilot's, and slice 069's round rebased the base, which broke its range and left two fixes
in no section. What is missing from the files is named in the dispatch, with why. They are redacted
as the review's are (§ Slice review).

A doc edit in the spec repo is checked by the writer itself, with the spec check over the files it
changed there: that tree holds other runs' files, and a check over all of it never came back clean
during a run (AIWF-249, AnsibleSpecs slices 066, 071 and 073).

**Its landing is local.** The driver fast-forwards the base to the branch: no gate, no push and no
lease of its own, since Delivery's gate and push carry the docs. A base that moved while the run
stood stopped has the branch rebased onto it first, and a conflict bails `blocked`.

- **The doc branch exists in the primary repo alone.** A doc edit in another code repo of the
  slice's is committed on the base checked out there. So before anything lands the driver looks at
  each of those that was clean and on its base as the session started, but a shared one. Uncommitted
  work gets the commit nudge, and after it stops the run (`protocol_failure`), as a commit left on
  another branch does: no push would take it out.
- In the primary repo the branch of another name, or the detached head, that the writer ended on
  stops the run the same way where it holds a commit that neither the doc branch nor the base has.
  A branch that the writer left again is looked at neither there nor in a sibling.

**It runs again for what merges after it**: a phase of Acceptance's, a red phase of Delivery's, a
review's fix phase, a phase the operator added. That run has its own number and files,
`<slice>/doc_phase/r<N>/`, which hold those phases alone and the rounds no run was handed yet, and
its dispatch lists what the earlier runs committed, which it may bring up to date. A phase that made
no commit is owed none.

### The gates after the full test run

What is written after the full test run has a gate of its own: the wrap-up's commits, on their
branch; before the push, each repo of the run on its base with everything committed since, the docs
among it (§ Delivery); and the fixes pass's (§ The fixes pass). Each is `kc project lint`, `build`
and `test`, a command per component, over the components that changed since their last green (§ The
per-phase round, *At the tail, a gate runs only the components that changed*), and it ends at its
first red. A command that ran nothing is not red, and what a ruling covers holds nothing up, for its
component alone. A repo the full test run never took in runs whole. Delivery's gates are counted
over every repo, `delivery_gate_r<N>.log`.

**A project can have them run a selection of its tests** (`[doc_gate] selection`, off by default,
AIWF-345, [project-contract.md](project-contract.md) § A selection at the gates after the full test
run), apart from the phase gates' switch and read from the gated repo's own tree. The full test run,
and the wrap-up's gate in another repo than the primary, keep the full suites.

- **What runs over a selection** is each `kc project test` the gate would have run whole. Which
  components it runs, its `lint` and its `build` do not change, and a component none of whose files
  changed still takes its green.
- **What it selects by** is `DEV_CHANGED_FILES`, the paths that differ between the gate's tree and
  the tree of that suite's last full green since the full test run, and an empty `DEV_NAMED_TESTS`.
- **A suite runs whole** where it has no such green, one the full test run left red above all, where
  another repo holds its component's files, and where git cannot compare the trees. Its green is a
  full one, and the next selection starts from it.
- **The run without the wrap-up's commits** goes over the selection of the red run it answers: by
  fewer paths it could leave out the very test that was red. **Before the push a run after a red
  one** covers the paths of both, since a fix that takes a change back drops its path.
- **A selection's green** lets the slice go on and is never in `gate_greens`. A later run of the
  same gate on the very same tree takes it (`selected_greens`), so the second run after a red is of
  the red command and of what the first never reached.
- The log's closing line says of each test whether it ran as a selection, and by how many paths, or
  whole, and why. Every test command lists its reds, and where the repo selects a red one's
  `test-results/` is copied beside the gate's log at once.

**A red over a selection is measured before the push**, as a red phase gate's is, against the tree
of the suite's last full green, which the selection was taken from. The failing tests run alone on
both trees. Where they cannot, the selection runs again on both. Where every one is red on that tree
too, the gate runs once more, and the red is older only where that second run is green. A `lint`, a
`build` and a suite that ran whole are not measured, and count as the slice's. A red the selection
leaves out reaches `origin`, and the project's CI shows it.

### Delivery

The driver takes the slice out, with no session (`tools/delivery.py`): what the run wrote is pushed
once, and each build and rollout it started is followed to its end. The commands are the project's,
`.aiworkflowrc`'s `[delivery]` table, and [project-contract.md](project-contract.md) § Delivery says
what each has to do and to bear. A red is still a test-fixer's or a phase's (below), and three cases
leave the push to the acceptance session (*Where the acceptance session delivers*, below).

A **round** goes over the same steps until a pass changed nothing, so that what is pushed is what
was gated and checked on origin as it stands. Each pass begins with the look for what somebody else has
in a tree ([runner-state.md](runner-state.md) § What came in over a stop). A step whose answer still stands
costs nothing: a green counts on its tree, and within the round a check on its range.

1. **The hold**, below, on what the report owes, on whose commits would go out and on the repos
   nobody was asked about. Then the full test run again, in each repo that origin's commits came into
   since (§ Full test run).
2. **The gate** (§ The gates after the full test run), in every repo of the run that carries a kc
   manifest, a held one too, on the base as it would be pushed. A round of some repos alone has the
   others' components too whose files one of these holds (§ The plan is the queue).
3. **The project's checks**, below, in each repo with a push to make, over the range that push would
   carry. With `push.enabled = false` the round ends here.
4. **Origin** is taken in, below.
5. **The devlock**, where the project names one and something is to be pushed or waited for
   ([project-contract.md](project-contract.md), `devlock.lease`). Once it is held the steps are
   gone over again, so that an origin which moved during the wait is taken and tested under it.
   After four hours the wait stops the run (`devlock_timeout`).
6. **The plan** is read once more. A phase it gained runs before anything goes out, but where the
   round has a push on record already, another hand's or a refused one among them. Then it runs
   after the round's last push.
7. **The first repo that is owed something** has it done: its push, followed to its end, or the
   follow alone of a commit that is out already. Then the steps are gone over again for the next
   repo. Once none is left the driver looks at each push that a later one overtook and at each
   rollout that failed in an earlier round. A base that moved since the gate, as another session's
   commit moves a shared repo's, is gated and checked before its push, and so is a repo whose origin
   moved since the checks.

**The order** is the plan's `## Push order` ([plan-template.md](plan-template.md)), and then by
path. Each push has the steps before it gone over again, but for what the report owes (*The hold*,
below), since the build of one repo can commit into the next: a green PilotApp build pins its images
in PilotDeploy, whose push is then rejected until that commit is taken in. A repo under `## Push
holds` is passed over and reported. One the plan came to hold once its push was out is still
followed.

**The hold** (`tools/owed.py`). Nothing goes out while the report owes something first: an entry
owed before the push, or before Acceptance ([close-out.md](close-out.md#the-labels), *What is owed
before the push*), that is neither struck nor cleared. As a round's first step, and again after a
test-fixer has worked in it, the driver stops the run with an ask for each (`owed_hold`, exit 4): an
action as the operator's to do, any other as their decision, with the recommendation the document
gives. An action whose checks hold is struck and asks nothing. It holds over a wrap-up that was left
out, over an entry the wrap-up could not settle and over one entered since: that a wrap-up never
stops a run is about the wrap-up. What a left-out wrap-up had struck or cleared is asked too. A
report that does not read stops the run (`protocol_failure`). The resume reads the report again, so
the answer is what was written there. An entry that comes in after a round's last look stops none of
its pushes: a row under `## Push holds` does, which is read before each.

- **A clearing note is about the code as it stood**, whoever wrote it. An amendment of the entry
  ends it, and so does a later change to a file the entry names. Three things a changed file does
  not end: the operator's answer; a precondition noted as met, since what they set up is in no file
  of the slice's; and any note where the change is a test-fixer's commit alone, which is mechanical
  and gated green, and which the driver notes on the entry.
- **What a push took out is not asked about before the next** (`tools/let_out.py`). An entry that
  was live as the hold passed goes out with each repo it names, by its label or by a file, one repo
  at a time, and it is asked about again before the first push of one it has not gone out with. One
  that names neither is let out once all that had something to go out is out, but for a repo the
  plan holds. One about no repo that had is not let out. A repo is out once origin has each of the
  slice's commits that were to go, whoever pushed them and whatever a rebase made of them. What was
  written on the entry since asks all the same where it is about the next push: an amendment, a note
  that an unpushed commit holds it, a corrected label that has it owed, a strike taken off again. So
  does an entry that a phase's role or a test-fixer enters after the push.
- **An entry of the acceptance session's is written on what is deployed**, and reaches the operator
  as written. It holds a push only where it is about a repo that had something to go out and has it
  still, or where what asks above was written on it since: by another role or, once a hold has passed
  over it, by the session itself. What is owed before Acceptance is asked before each round.
- **A precondition an agent noted as met** is struck once the last acceptance round has run on it,
  so that it does not come to the operator as still to do. One they went on without stays open, and
  does.

**What another run left is asked about before it goes out** (`tools/another_run.py`). A run that stops
leaves its merged phases on each base, and what kept it from pushing them would go out with the next
slice's push of that base. So before a repo goes out, whoever pushes it, the driver stops the run
(`another_run`, exit 4) where commits wait there that another run put there and that run is not over, or
is over and its plan holds that repo. The question names the slice, where its run stands, the repos and
the commits, and recommends taking that run up first.

- **A person alone lets them out.** The driver reads `Let them out` in the document itself, takes it
  from nobody else, and holds it for those commits. The resume looks again, and asks nothing once that
  run is over, or once the commits are off the base or on origin.
- Where that run stands at this same question over this run's commits, each would wait for the other:
  there letting them out is the recommendation.
- What a person committed by hand goes out as before. A repo that sessions share is not asked about, nor
  is the fixes pass, which pushes its own commits alone.

**A repo nobody was asked about is asked about before its first push** (`tools/push_ask.py`), in a run
whose launch had no grant for a push that deploys (`run --ask-push`, with the repos the operator agreed
to). A run comes to others on its way: by a commit outside a phase's Target, by a phase that a finding, a
red or the operator added, and by one that switches `push.enabled` on. The driver stops (`push_ask`, exit
4) with the question that the start puts. The resume names the repo they agreed to, or the plan's `## Push
holds` has it. What a launch said stays on record for a resume that says nothing, and `--no-ask-push`
lifts it. A run whose launch had the grant is asked nothing. The fixes pass asks the same way (§ The fixes
pass).

**The checks before a push** are the table's `before`, and `others` in a repo the table has no entry
for. One that exits other than 0 stops the run (`delivery_hold`, exit 4) with its output in the
document: what it found may be in a commit, and the driver takes no commit out of merged history.
The resume runs it again, and nothing but the check itself passes it: a hit that is none is cleared
by the operator's `Accept it`, which the check reads. Each hit an answer let out is an event of the
close-out report that comes to the operator, since nobody else would see an answer that is not
theirs. The driver pushes no range but one that every check passed in that round: where either end of it
moved since, origin's or the base's, they run again first. What a session rebases or commits after the
checks they have not read.

**What somebody took off origin is not put back.** Where a push would give origin's branch a commit that
it had and has no more, whatever sha a rebase gave it since, or would make a branch anew that is gone from
there, the run stops (`blocked`) and names what it is. It can have been taken off for what is in it, which
no check has to know. So the commits come off the base, or somebody who wants them out again pushes them by
hand.

**A push that is the operator's to make is read by none of them** (`tools/by_hand.py`): that of a
repo the plan holds, and that of a commit the run cannot push. Its action in the close-out report
ends in a paragraph that says so, *Before you push*, with the checks as lines to paste, or that the
project names none for that repo. The plan loop writes it into a hold's action by the table as it is
then. Each time the driver reports the hold it brings the paragraph to what it would run itself, in
the text the operator reads: the wrap-up's where that restated the entry.

**A slice can add a check to its own pushes and take none off** (`tools/check_table.py`), since any
session can edit the file. Beside the checks the table names now run those it named before the
slice.

- **The table before the slice** is the one on the last commit that the primary repo's base shares
  with origin and that has nothing of the slice's in it. The driver first asks as the run starts,
  before any push can take the slice's own table to origin. It follows origin's commits that come in,
  whoever brings them, up to the first of the slice's or of any that was pushed out of this checkout
  since the run began: one of the slice's that somebody made anew, to clear a hold, is on no record. A
  check another slice retired is retired here too, but one retired out of this checkout meanwhile, which
  takes a `Retire it`. One it added holds here though a conflict in the file was settled without it.
  Where the file does not read there, the last commit before it where it did counts, and the log says so.
- **What waits unpushed in a repo carries the checks it is to be read by.** A slice can stop with
  commits on a base, held by a check, and a push there by the next one takes them along by a table
  that need not name that check any more. So each run has a row in the git folder of every repo it works
  in (`aiworkflow-checks.json`): its commits that wait there, and the checks before their push. The row
  stands from before the run lands anything until it is over, and then for as long as something of it
  waits. Whoever pushes there runs those checks too. While that run is not over they also read what
  nobody can place: a commit made anew by hand to clear a hold, or one of a session that was cut short.
  A file there that does not read stops the run (`blocked`).
- **A check retired on purpose** cannot run any more where the script went with it. So the stop on a
  check that the file names no more offers `Retire it` where `Accept it` stood. The driver reads
  that answer in the document itself, and takes it from a person alone. The slice and its fixes pass
  then go out from that repo without the check. Another repo it holds is asked about by itself,
  since nobody has looked at what it would find there. One the file still names, on the base's last
  commit or in the tree, is passed by nothing but the check.
- The slice's fixes pass goes by the table origin has as it first asks, and beside it by what this
  slice took off its own pushes. An event tells the operator which checks the file lost or has
  otherwise since the primary repo's push, and which one an answer retired.

**Origin** (AIWF-319). With `[devlock] take_origin = true`, and in a project that pushes with
`test_phase` off, whose pushes are nobody else's, the driver takes a moved origin into every code
repo of the run, every phase merged on it, as a fresh phase's start does (§ The per-phase round,
*Fetch*): a rebase, or a merge in a shared repo. It runs `kc project setup` in each repo that took
one, since origin's commits may have changed what the repo installs, and the full test run is made
again there. It does so

- before a full test run and before each push;
- **while it waits for the lease**: once the first attempt has found it taken, and every five
  minutes after that. A red there ends the wait, since its fixer and its phase need no lease and the
  other slice's hold can last hours. A free lease is taken at once, and a flock has no queue, so
  neither gives up a place in one. PilotApp slice 094 waited 69 minutes for the lease with another
  slice's push already on origin, and its own 41-minute gate after the rebase would have fitted
  inside that wait.

It leaves a repo's origin out where taking it is a session's work. A rebase or a merge that
conflicts is aborted. New migrations on both sides are left before anything moves, since the slice's
may have to be renumbered; the driver knows one by `[migrations]` alone, so a project that has
migrations and names none gets its origin taken over them, which preflight warns of. So is what a
phase's start leaves, a dirty tree or a base checked out elsewhere. A base left is not tried again
until one of its two sides moves. Passed over are a repo the plan holds, and one whose base has no
commit origin lacks. Each take, and each base left, is a row of `test_origin`.

**Whose a commit is** (`tools/slice_commits.py`) goes by its author, the second it was made in and
its subject, which a rebase, a cherry-pick and an amend keep, against the run's own record: what its
phases landed, what they committed outside their Targets and what its other sessions reported. As
each phase merges the driver looks at what came into the base of every repo of the run that no other
session shares. What is on no record there, and origin did not bring, goes on that phase's record as
`unreported`: its writer left it out, or somebody made it by hand.

**A base that somebody rewrote takes nothing of the slice's off the record**
(`tools/history_rewrite.py`), whether or not a ruling says so. Each commit on record is moved to the
one it is now, those of the docs among them, and a phase's range to where its first and its last are.
A squash with new words or a new date leaves nothing to know a commit by, and a range that holds
origin's commits is not looked for as one. What the base has then over the slice's start, that origin
did not bring and no record has, goes on the record that lost its own: a phase's as `unreported`, of
the phase whose old commit it is, else of the last that lost any. So the review, the docs, the digest,
the migration check and the hold read it, and no old commit is handed to anybody. Whose work is in a
commit that no verdict names nobody can say, so every phase's `Never print:` paths are held out of it.

**A repo that a phase committed in and none targets is one of the run's from then on**, with its
place in the full test run, the gates and the pushes. In two cases the run does not take it, and the
commit is an action of the operator's in the close-out report:

- where nothing could push it: the repo has no `origin` or no base, or its base has not got the commit;
- where its base holds a commit that origin lacks and that was made before the phase began: another
  slice's that its plan or a check holds back, or a person's. The push would take that out too. A repo
  that a later phase targets may be ahead, as at the start of a run.

**A push** is of the commit that was gated and checked, never of the branch: the project's `push`
command, else `git push origin <commit>:refs/heads/<base>`. Whether it went out is read off origin,
fetched after it, and never off an exit that says it failed: PilotApp's roll check exits other than
0 after a push that went out, and a `git push` does where its connection drops once the ref has
moved. What the command found goes to Acceptance. A push that did not go out is made again on what
origin holds by then, a minute later where origin had not moved. After three in a row, or a command
that hung to the driver's cap, the run bails `blocked`. In a shared repo a push is made only where a
commit of the slice's waits, and it takes along what other sessions have on that base.

**The push is followed** by the project's `follow` command, started on the pushed commit and waited
on to its end. A repo that names none is done once it is pushed, and the acceptance session is told
that nobody waited.

| Exit | What the driver does |
|---|---|
| 0, delivered | the next repo, and after the last one Acceptance |
| 1, the build is red | routes it, below |
| 2, the rollout failed | an action of the operator's in the close-out report, then Acceptance, with that as its first fact. Repos still to be pushed go out in a round after it |
| any other | the command once more, then the bail `blocked`, its details with the end of the output |
| none within 3 hours | the bail `blocked` |

- **How a push ended says that of its own commit alone.** A good end can mean that there was nothing
  to build, so one that a later push overtook before it was followed is looked at by itself behind
  that one.
- **What another hand pushed is followed as well**: the operator over a stop, another session out of
  a shared repo, the acceptance session behind a delivery of the driver's, and in a repo the plan
  holds too. Each is read off git's own log of origin's branch, which has a line for every push out
  of the checkout, and one out of another clone by a commit of the slice's that origin has and no
  push on record carried. Once the slice is out in a repo that no session shares, so is whatever is
  pushed there behind it. No check of the project's read such a push.
- **What the acceptance session pushes in a round of its own is its own to wait for.** The driver
  checks there that it went out (§ Acceptance) and follows nothing, and the run can end behind it.
  Where the loop goes round again, the next round that the driver delivers has those pushes
  followed.

**After a failed rollout nothing goes out before a session has looked at the stage**, after a stop
too. The one exception is an answer made over that stop: a commit that a phase or a person put in a
repo since, never a page of the doc phase's, or a push that somebody made, in the failed repo too.
That repo alone goes out, and the driver looks at the failed rollout again: it runs `follow` once
more on the same commit, which starts no build. Come through, the other repos have their turn, and
else the session is next.

- **The driver looks again in each later round of its own**, once whatever else was to go out has:
  one of those pushes may have been the cure. Nothing but that look says that it came through, no
  good end of a later push of its repo either. Then its entry is struck and the next session is
  told. An entry that a phase struck for a cure that was none comes back.
- **A run whose last rollout is still broken ends as any other**, with exit 0 and the entry left
  open: it is the operator's, in the document they read at the run's end, with what the session
  found in the entry's own text. A stop as well would ask the same twice. The fixes pass, whose
  document is answered by then, stops instead.

**A red of the gate** is held against what is known of the suite. **The devlock is let go before
anything runs to tell whose a red is**, since that can take as long as the gate did, and the next
push takes it again.

- One the full test run noted, on the same tests, has its entry and holds nothing up. Nor does one
  that nothing tells from it, as in a project whose tests are named nowhere, since asking each time
  would stop its every run.
- One over a selection that is measured as older (§ The gates after the full test run) is entered
  with a card request, and the gate goes on over it, on that tree alone. A suite that has had its
  red phase is the operator's question all the same once the test-fixer had its round, with going on
  recommended: that phase was to make it pass.
- In a shared repo with uncommitted edits the red command runs again on the commit alone, in a
  worktree. Green there, it is of another session's edit.
- Any other is taken as the slice's. A suite's goes to the test-fixer, one round per suite per round
  of Delivery, and one it does not settle is the operator's question (`red_question`). A `lint`, a
  `build`, a suite in a shared repo and a component whose files another repo holds become a red
  phase, and after that the question.
- **A test-fixer that answers `blocked`** stops the run, but on a red the gate passes on the same
  tree (§ The per-phase round, *A `blocked` on a red the gate passes*). Where nothing has run it
  again whole, the gate runs once more for it. Green, the slice goes out past the red, and the event
  asks for a card, since nobody works the report by then. A suite that has had its red phase is the
  operator's question all the same, and so is one whose red the fixer places in the slice: nothing
  outside it is the cause then.
- **A red of another command in any second look** is a red of the gate's own. It is measured and
  goes to the test-fixer as any, and is not run once more first, where a flake would be green and
  nobody told.
- **An answer is acted on before anything runs again**: a phase the operator asked for is appended
  though the red would not come back. It holds for the tree it was given on, so a commit made since
  has the gate decide, and the log says that the answer was dropped.

**A red build** is routed as a red full test run is (§ A red full test run). It left the stage as it
was, so the devlock goes first. The driver runs the failing tests that `follow` listed, alone, by
each component's `kc project test`, and on the commit before the slice where one goes red. A
component whose tests a `gate` ruling waives is left out.

- Each suite red here is a row of that table. Where none is, or no list served (none, more than 25
  tests, no manifest, no component that has them), the build itself is the row, and the test-fixer
  gets its log. The listed tests count as passed here only where the runs passed as many as the
  build listed.
- A fix, one round of the fixer per suite per round of Delivery, is gated and pushed, and its build
  followed. A red phase ends the round. A `blocked` never goes on here, since the build deployed
  nothing: where the listed tests pass here its words are in the operator's question, and else the
  run bails with it.
- **A commit whose build went red is never taken as delivered** but by an `accept` ruling. A hold
  the plan gained since is none. Once nothing is left to push in its repo it is followed again, as a
  build with a red of its own: behind a phase that found nothing to change there or was added over a
  stop, and by the resume of a stop on that build. A suite red again there after its red phase, or
  noted, is the operator's question (`delivery_red`): nothing is left to push that would start
  another. One that shows first in that second build goes the way of any red. A noted red of a build
  excuses nothing: a later gate that is red on it routes it.
- **The driver has it built again** by an empty commit it pushes on top of the red one: at the
  operator's word, and once what a `blocked` test-fixer named was put right. The resume follows the
  red commit first, since somebody may have had it built, and makes that commit where it is still
  red, nothing merged since the stop and the slice has none of its own to push there. It goes out as
  any push, so the roll of the new build is under the devlock, watched by the project's command and
  read by the checks. A build started by hand has none of the three: in the review of PilotApp's
  commands one rolled the stage under the acceptance of the slice that had taken the lease
  meanwhile. A build of the same code has a test-fixer's round of its own, and red once more the
  question says so.

**A fix that went into another repo goes out before the red repo is owed anything more**, also where
that one has a commit of its own again, the docs of the fix say: no build of it is green without the
fix.

- A fix is what any phase that merged since the build was first red committed there, inside its
  Target or outside, or what somebody committed there by hand. A red phase of another red is none,
  nor a commit of the docs', the wrap-up's or a test-fixer's, nor one that a rebase gave another
  sha. It keeps its turn over any number of looks at the red build, and its own red build is seen to
  first.
- Where that repo holds other commits of the slice's, unpushed since before the red, and `## Push
  order` has the red repo ahead of it, they may need the very build that is red. Then the operator
  is asked (`delivery_red` too): the whole of it first, which a plain resume is, or the fix alone,
  which they push. The driver has the red repo built again behind either, with no second question.
  With no order in the plan nothing is asked.

**The round ends and the loop goes round again**, the devlock let go while the run writes, for a red
phase, a full test run red on what origin brought, and a phase the plan gained. After a red build's
phase come its review, the docs and another round, and no full test run: the next build is the
second one. A test-fixer's commit in a round is gated and pushed with it and has no run of the doc
phase behind it, unless a phase follows.

**What the acceptance session commits behind a delivery** goes out in another round, with another
acceptance round behind it, and so does what a failed rollout kept back. Each costs a push and a
build, and a session that commits every time would never let the run end: a third round in a row
that carries nothing but such commits is not made, and the run stops (`blocked`).

**Where the acceptance session delivers.** In three cases, each in a project with a procedure doc,
it pushes in the driver's place, after steps 1 to 6:

- the project names no `follow` command, or its first table waits for the driver's next start
  ([project-contract.md](project-contract.md) § Delivery);
- the plan's `## Push order` says that the slice is delivered by hand;
- the driver left origin out of a repo this round.

It rebases, gates, pushes and waits by its procedure doc, and the push check follows it (§
Acceptance). Its dispatch says what the driver took in and tested, or what it left out and why.
Where a build of the driver's is red behind that round, the driver follows it again once the session
has handed back, and a criterion that needs it is `owed` to that. Behind a delivery by hand nobody
follows it, and the run can end over the red build. With `test_phase` off the session has no
procedure to deliver by, and an origin the driver cannot take in bails `blocked`.

**Everything is on record before it is acted on** (`delivery`). A resume goes on in the round that
stands open, and a push that reached origin is not made again ([runner-state.md](runner-state.md) §
Resume and crash recovery). A command is ended with every process it started when the driver stops
waiting for it, and one that outlived a driver killed alone is ended first thing as the next one
starts, by a start that Pilot's halt refuses too (`tools/project_command.py`).

### Acceptance

One fresh `test-agent` session rules every criterion of `verification.json` on what was delivered,
by the project's slice-testing-strategy doc (`test_phase.strategy`). Its dispatch calls it the test
phase, as the contract's key does.

**The lease.** The driver holds the devlock for the session, and releases it once the round is clean
and the push check has passed. It is let go while the run writes: a phase that a finding became, or
that the plan gained meanwhile, takes its review and the docs again with it, which can take an hour
and more on a stage that carries the slice's push. The next round of Delivery takes it again. It is
kept where all that is left is a push, or the wait for one that is out. Every stop lets it go too.
Under it what the procedure has the session do on dev is pre-authorized, since the lock is the
coordination, and so are its own pushes where the session delivers, production's too: a slice is
expected to reach production. A push that deploys is the run's only on Pilot's grant or the
operator's word (§ Delivery; [project-contract.md](project-contract.md), `push.deploys`).
Running a promotion pipeline is the operator's, but for a target a `prd` ruling names (§ Driver
rulings).

**Its dispatch says whose the pushes are.** Behind a delivery of the driver's none is the session's,
nor a rebase, and a wait only for a repo that names no `follow`. It has, per repo, each push of the
slice's with its end and what the project's commands wrote. An earlier push is told beside the last
one, since the last one's build may have had nothing to do: then what rolled the stage is the
earlier one's. Of a push that a round which ended was handed it says that, and how it ended. A
failed rollout comes first, with what is still to come. The session finds out what the stage runs
and why, and what it finds of a cause that is no phase's it writes into the driver's entry, which
reaches the operator.

**What comes back.** A blocking finding becomes a phase, by the generation bar, a criterion the
slice falls short of among them at every generation. A sub-bar finding goes in the close-out report
and reaches the operator as the session wrote it, since the wrap-up ran before it. An act outside
the run that the procedure waits on comes back as `action`, as an executor's does (§ The per-phase
round). A question or a stop has the resume run the round again.

**With `test_phase` off the session still runs**, since nothing else rules the criteria. It has no
procedure doc: it rules them from the code and the suites, and pushes, deploys and promotes nothing.
The checks below hold it as they hold any, and its findings become phases. Where the project pushes
it is told of the last gate before the push, since the full test run's logs are of an older tree. It
takes no devlock of its own, but behind a failed rollout, which sends it to the stage.

**No run ends with a criterion nobody ruled on.** The driver holds each in `verification.json` to a
verdict once the session answers `clean`, or `findings` that appended no phase: `pass` or `fail`
with a rationale and at least one evidence entry, or `owed` with its `owed_after` and a rationale
([plan-template.md](plan-template.md)). While a repo still waits for its push or its build behind a
failed rollout or a red build, `owed` needs no `owed_after`, and its rationale is to name that repo.
The driver does not check that it does: the round after it is held to a verdict on each that names
it or has no `owed_after`, and any other stays `owed`. A criterion with a gap goes back to that
session once, under the role's own timeout, since recording a verdict can mean verifying the
criterion. Still without one, or with no session to nudge, the run bails `unverified`, and the
resume runs the round again. This is a check of completeness: a `fail` is a verdict.

**No clean pass stands over a failed criterion** (AIWF-315). PilotApp slice 094's round ruled two
`fail`, left them as close-out entries, answered `clean`, and the slice went on. A criterion ruled
`fail` is a finding, or its verdict is wrong. The driver cannot make the finding itself, since a
phase needs a Target and an outcome and a criterion names neither. So the session is nudged once,
with the failed criteria and their rationales, and what it corrects decides: a phase it appends
takes the findings' road, an `action` or a `blocked` stops the run, a corrected verdict lets the
round go on, and so does a criterion reworded to a ruling of the plan's that already accepts what it
failed on. One still `fail` bails `unverified`. The stage's session puts it to the operator, whose
ruling lands in the plan. An `owed` criterion is no failure.

**The push check.** Where the session delivers, the driver verifies that it did, once no phase is
left to run: for every repo of the run, the spec repo aside, it fetches and compares
`origin/<base>..<base>`. A repo left behind nudges the session, twice at most, and then bails
`unpushed`. The driver checks there and does not push: the session's procedure can need an act
between two pushes. A sibling's merged commit that stayed local crash-looped one run's dev roll.
Behind a delivery of the driver's there is no check to make: what is ahead of origin goes out in
another round (§ Delivery).

### Driver rulings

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
  pass needs a `gate` ruling. The fixes pass does not go by it (§ The fixes pass).
- A **`prd`** ruling authorizes the acceptance session to run the promotion pipeline for that
  target. A push needs no ruling, production's included. With `test_phase` off it does nothing.
- **`proceed`** and **`rewrite`** answer a slice review's question (§ Slice review).

The full test run's red is worked out each time it is read, against the rulings as they stand then.
The first time a ruling takes effect an event of the close-out report says so, and what it leaves
unverified. The case behind the first two: one slice's sibling needed Postgres and MinIO, which its
environment does not declare, and the operator ruled "the Jenkins build is the gate". The driver's
own gate still spent three fix rounds that could only answer `blocked`, and "a red row does not
leave the machine" then deadlocked against that same ruling.

**A repo the plan holds** (`## Push holds`) is pushed by nobody. It is left out of the push check,
named in Acceptance's dispatch, whose procedure doc says *push*, and has an outstanding action in
the report where it holds commits origin lacks, with the checks that have not read them (§ Delivery,
*The checks before a push*). Before the driver knew of a hold the run had two
exits, violate the ruling or bail: one slice held `../HelmCharts`, whose push deploys dev and prd
together, the session honoured it, the driver bailed `unpushed`, and the run session pushed 38
seconds later, crash-looping prd.

**`push.enabled = false` switches every push off**, the driver's and the session's
([project-contract.md](project-contract.md)). It is a standing mode and no outstanding action, so it
is logged and not reported. It is read afresh at each push, so that a project's first deploy slice,
whose phase switches it on, is pushed in that same run. A `.aiworkflowrc` that does not load there
bails `protocol_failure`, resumable once the file is fixed.

### The generation bar

It ends the loop of phases that Acceptance's findings append. The first follow-up generation appends
only work the plan *owes* and no phase delivered: a requirement, a ruling or a criterion. A touch-up
the slice ships without is a close-out entry, one word of the operator's, and no phase, which costs
an executor round, a review, the docs, a delivery and another acceptance round. The second appends
blocking work only. A third pending generation is the operator's question, and the resume then runs
what the plan still holds. Only what Acceptance itself found counts: a phase the plan gained beside
a clean round is the operator's and spends none, nor does a phase the driver appends.

**Mechanical residue is never appended**: comment and formatting fixes with no behaviour change,
and, where no test reads the words, wording fixes in docs, in a description string a user reads and
in an example value, all in files the slice's diff touched (the operator's ruling on AIWF-322). The
wrap-up fixes what it meets. An acceptance round fixes it only where the session makes the pushes
itself, since its push carries the commit. Behind a delivery of the driver's such a commit would
start another, so the residue stays as it is, and is reported only where the words would mislead
whoever reads them, an operator, a developer or an agent as well as a user.

### The close-out report

Nothing from a run is carded per finding: what an agent noticed and the loop did not act on is in
the slice's close-out report ([close-out.md](close-out.md), which has who writes what in it, the
driver's own entries among it). The driver creates it at the run's start where planning left none,
names it and its tool in the dispatches of the roles that write in it, and tells a role that works
after the wrap-up that it is over, since it then strikes what its phase resolves. It renders the
report before the doc phase, after the wrap-up, at every bail and when the run completes, and the
stage's session registers it with Pilot ([pilot.md](pilot.md) § The documents).

## The fixes pass

`run_loop.py fixes <slice> [--detach] [--spec-push] [--ask-push [<repo> …]|--no-ask-push]
[--go-on|--leave-out "<words>"]` is the run's continuation's: it runs once the close-out is answered and the rulings that are a `fix now` are
marked ([close-out.md](close-out.md) § The continuation).

- It works on a slice folder wherever it stands, `slices/completed/` included. It takes `run.lock`
  as `run` does and records its exit as the pass's, so `wait`, `status` and `stop` work on it, and
  **the same command takes up a pass that stopped**. `run --resume` over one is refused, since a run
  would take the pass's round for its own.
- **Its exits**: 0 whatever became of the fixes; 2 for a run that is not over, a slice another
  driver holds, a slice with no state or store, or an answer that does not fit where the pass
  stands; 3 at an error; 4 on a question of its delivery's (*Where it stops*, below); 7 at Pilot's
  halt or a usage limit.
- **What `wait` prints at its end**: a line per entry, `landed: B3 <sha>`, `carded: T4 — <reason>`,
  or `fixes: nothing was ruled fix now`; and `asks: E9 — <headline>` for an entry the pass wrote
  that is the operator's, since the document they answered cannot bring it to them. At a stop they
  are a run's lines, with the pass's own command as `next:`.

What the pass does, in order:

- **Nothing marked, nothing done.** Where `close_out.py worklist --fixes` names nothing, it ends
  with no dispatch.
- **Its repos are there**, before anything else is done: the primary, and every repo the run
  recorded a base in or a phase landed in, the spec repo aside. A `github:` clone that the run's end
  removed is cloned again, on the base the run recorded. A repo that is gone otherwise, or a clone or
  checkout that fails, stops the pass (exit 3, `fixes_setup`): nothing is carded, and every mark
  stays on. IntercomServer's pass met the Architecture clone its run's end had removed, carded every
  entry untried, one in a repo that was there included, and exited 0 (AIWF-278).
- **They are set up on what is checked out for its work**, as at a run's start (§ Protocol
  invariants): before the session, once the branches are cut and any landing is picked, and before
  the test-fixer or the gate works in them, once what origin brought and the fixes themselves are in.
  A repo whose tree is the one this driver last set it up on is passed over. An install of another tree
  is red with the fixes and green without them, which left the good fixes of PilotApp's slices 057 and
  069 out.
- **Branches of its own.** Each code repo the slice touched and the plan does not hold gets
  `phase/<NNN>-fixes`, or `…-2` while an earlier pass's stands under that name, cut from its base,
  which is brought onto its origin first where the project pushes. A repo with uncommitted work, or
  on another branch than its base, is a soft failure before anything is dispatched. A shared repo is
  never branched: a fix there is committed on the branch that is checked out and stays there.
- **The landing a left-out wrap-up asked for** is the driver's: the commits its event names are
  picked onto the fixes branch, in order. One that is gone or does not pick cleanly takes that
  entry's picks back, and the entry is carded.
- **One `dev:wrap-up` session makes every other fix** ([wrap-up.md](../agents/wrap-up.md) § The
  fixes pass). When it has ended, the trees are settled as after the first wrap-up. A session that
  timed out, or a tree that is dirty as it ends, is a soft failure, and so is a `blocked`: nothing in a
  code repo goes out, the branches stay, and each entry is carded with the reason and with where what was
  uncommitted is.
- **In a tree that other sessions share a commit is the pass's only where its session's verdict
  reports it** (`commits`), whatever sha it has since. The spec repo is such a tree. An entry's id in
  a subject says nothing there: each slice has a B1, and others are committed beside the pass's. In 3
  of 18 slices with a pass another slice's commit had struck an entry as fixed.
  - A commit that names an entry, and of which no verdict of a session that ended well says whose it
    is, is not pushed and settles nothing: the entry is a card that names it. So it is behind a soft
    failure, and where the verdict's list is missing or has a line that names no commit.
  - In the spec repo one that changes nothing outside `slices/` is a slice's record, and no fix.
  - One that was taken out or taken back over a stop is gone, whatever stands in its place there.
- **Its delivery**, below, and then **the record**.

**The fixes stand on their branch, and no base has them before origin does.** A stop can stand for
days, and other work goes on in the same checkouts meanwhile: on the base, what a check held or the
operator refused would go out with the next slice. So the gate, the test-fixer, origin's commits,
the project's checks and its push command all work with the branch checked out, and what is pushed
is its commit, onto origin's base. The base is brought up to that once it is out. At a stop of the
delivery each repo is on its base, but for one with a test-fixer's round open or edits in its tree,
where no run of another slice works meanwhile ([runner-state.md](runner-state.md) § Resume and crash
recovery).

- **What somebody commits on the branch over a stop of the delivery goes out with the fixes**, or
  stays there with them: it is where the documents say that something is put right. Where it stays
  behind a push it gets a branch of its own, `aside/<NNN>-fixes`, and an event says so.
- **What somebody commits on the base is not the pass's.** It is not pushed and holds nothing up.
  Where fixes went out beside it an event names it, since whoever made it may have meant it to go
  with them. In a project that does not push there is no origin to tell the two apart by, and it
  leaves the fixes out.
- **An edit nobody committed stops the pass** (`blocked`), but in a shared repo.
- **What became of a fix is read off origin**, commit by commit, whoever pushed it. A commit is
  known as in *Delivery* (§ Delivery, *Whose a commit is*), and **a fix is where its change is**:
  laid once more on what is there, a change that is in it adds nothing, and one that comes back
  whole was taken out, dropped or reverted. So a commit that was rebased, amended, reworded or
  squashed by hand is found again, one whose change origin had already landed by origin's commit,
  and one that a later commit took back did not land.

**Its delivery** (`tools/fixes_delivery.py`) is a round of *Delivery* over the repos the pass has
commits in, and no other repo of the run. A fix in the spec repo has no part in it. It differs from
a run's in this:

- **There is no full test run.** Origin is taken in whatever `take_origin` says, since nobody else
  would, before the first gate and before each push, and the gate runs again over what it brought.
- **The driver delivers in every project**, by the commands it names or a plain push, also where the
  plan had the slice delivered by hand. There is no session behind the push to do it.
- **A red is run once more on the same tree**, and one that comes back is held against the commit
  the fixes stand on, live: red there too, it holds nothing up and is entered with a card request,
  but in a suite that the full test run noted: that has its entry, and gets no other on whatever
  tests it is red. One that is the fixes' has one round of the test-fixer's where it is a suite's in
  a repo that is not shared. So a red of the gate that passes again never reaches a fixer here, and
  a `blocked` stops the pass.
- **An `accept` ruling of the plan's has no say here.** The operator let the slice go on to its push
  with that red. A red of the same suite behind it is another.
- **A component whose files another repo holds** (§ The plan is the queue) is gated by itself where
  the pass has a fix in that repo. Its red is the fixes' where they changed that repo, and else it
  is entered with a card request.
- **What the project's push command found is the operator's.** A run hands it to Acceptance. Here a
  push that went out by a command that then exited other than 0, or that a stop cut off, has an
  event with the end of its output.
- **A repo nobody was asked about is asked about before the pass's first push**, as in a run, where its
  launch or an earlier one had no grant for a push that deploys (`--ask-push`). Agreed to in the run
  is agreed to here, and a repo that the run pushed is not asked about. The answers are the pass's own,
  `Push them` and `Leave the fixes out`.
- **The hold asks only about what is new in the pass**: an entry that came in since it began, and
  what was written on an older one since that holds the push up. The operator was asked about the
  rest before the slice went out, or has answered it.

**What is left out.** What is not on origin yet can still be taken back, so nobody is asked. That is
the end of a red that is the fixes' and that no fixer takes or settles, a gate past its time twice,
an origin the driver cannot take in, and a base that held commits origin lacks when the branch was
cut. The branch keeps the fixes, and every entry with a fix that is not on origin is carded with the
reason and the branch. An entry with a part of its fix on origin is carded too, and the card says
which and how its push ended. In a shared repo the commit stays and goes out with the next push
there. **What is out is followed to its end all the same**, and asked about where it needs that.

**Where it stops.** The pass stops where only the operator can rule, or where something outside the
code is in the way, and lets the devlock go. With nothing the same command tries again. `--go-on
"<words>"` goes on over a red build or a failed rollout. `--leave-out "<words>"`, at any point of
the delivery, leaves out what is not on origin, carded with those words, and answers for the push
the pass stopped on. Either holds from the moment its command was given, over any stop behind it,
where Pilot's halt kept that command from starting too, and with no words in it.

| The stop | What the same command does |
|---|---|
| `delivery_hold` (4): a check of the project's exited other than 0 | runs the check again. As in a run nothing passes it but the check, or a person's `Retire it` on one that the file names no more; `--go-on` is refused |
| `owed_hold` (4): an entry is due before the push | reads the report again: a strike, a clearing note or an action's check that holds lets it go, and a ruling on an entry that came in since the pass began |
| `push_ask` (4): a fix is to go out in a repo that nobody was asked about, with no grant for a push that deploys | asks again, unless it names that repo with `--ask-push` or has `--no-ask-push` |
| `delivery_red` (4): a red build that the test-fixer's round did not settle. No phase is appended | follows the same commit, and has it built again by an empty commit where it is still red |
| `rollout_failed` (4): nobody looks at the stage behind the pass, so a failed rollout is the operator's. The repos behind it wait | follows the same push once more, which starts no build |
| `service_oom_killed` (4) | runs the gate again |
| `blocked`, `devlock_timeout` and the other errors (3), and with `--leave-out` a push of which nobody can say whether it went out while origin is out of reach | goes on from there |

A stop of the pass is in `fixes`' `stops`, not in the run's `bailouts`, and `run_phase` stays
`done`.

**The record is the driver's.** A strike the session wrote in the pass is taken back first. A fix
that landed is ruled carried out, with its commit as the upstream holds it, how its build and
rollout ended and what its gate passed over. The landing of a left-out wrap-up also brings back what
that wrap-up wrote to the store, over no ruling made since, and no strike by a commit that somebody
took out over a stop. An entry that did not land is carded: with the session's card request where it
wrote one, else with the driver's, the entry's whole section with the reason and what of it is out.
The section is whole because an agreed section of a workflow document is filed verbatim, at the
length it has. No later pass makes that fix before its card is filed, but on a new `fix-now` mark.
Then the report is rendered and committed.

**A pass stopped before its delivery starts over**: its branches are cut anew and what its session
wrote in the store is taken back, as a wrap-up's is (§ Wrap-up). What a person did on a fixes branch
meanwhile is put aside, and never goes out with the fixes. What the session had committed in the
spec repo or a shared repo stands. The next session is told of each commit there that names an entry,
and reports those that are the pass's with its own. A stop in the delivery or after it is taken up
there, and one behind the pass's end begins no other.

## The steps Pilot shows

The run keeps the steps it goes through in `state.json`'s `progress`, and the session's own
processes publish them as the work item's progress, its launcher once and its `wait` from then on
([pilot.md](pilot.md) § The progress, which holds what Pilot is sent and why). The driver writes the
list and calls nothing. A step is a `code`, a `label` short enough for a phone and a `state`:
`pending`, `active` or `done`, with no failed and no skipped state. The code is
`[<phase>.]<name>[-<round>]`, its name from a fixed set, and a round past the first is a step of its
own, never a reused one, so the tile shows the work growing. A code once used is never given another
meaning, since the debrief, the labeller and Pilot's history read it. Each name has its `kind`, by
which Pilot estimates a step's length, from the one map in `pilot_progress.py`:

| Name and kind | Codes and labels | Active from, to its end |
|---|---|---|
| `code`, kind `code-writer` | `P3.code` "P3 · \<title\>", `P3.code-2` "P3 · code 2" | a code-writer round's dispatch (the first, a fix phase's, a gate fix), through the gate and the merge after it |
| `sweep` | `sweep` "Full test run", `sweep-2` "Full test run 2" | a full test run, through the test-fixer's rounds on its reds. One that Delivery makes for origin's commits has a step of its own while Delivery's clock stands still |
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
keeps its number and so its step, and so does a round of Delivery that a resume takes up again.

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
the one it had. The run holds the why in `why_next` ([runner-state.md](runner-state.md) §
state.json) from the moment the round before ends unsettled until the step takes it off as it
starts, so that a halt or a resume in between loses none; the last line set stands. Whose words it
is:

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
| A full test run made again with nothing above | what the wrap-up's gate met red of the base's on a tree the recorded run never ran on, the repos origin was taken in since it, those that moved, or the gate ruling withdrawn |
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
leftovers the driver takes back (§ The per-phase round), and the wrap-up, whose miss is a soft
failure. The reviewer's and the acceptance session's trees are not looked at. A nudge whose answer
is the harness's synthetic no-op — no response, or "No response requested." — never reached the
model: the session's last turn ended with a background task whose completion had landed mid-turn,
and the first resume after that is the harness's stopped-task bookkeeping
([agent-dispatch.md](agent-dispatch.md) § Nested delegation). What the driver does with that no-op
depends on which nudge got it. Every nudge but the verdict one is sent once more: the session's work
was done and only the nudge was lost. The verdict nudge is not — a session that ended without its
verdict *and* answers with the no-op was cut mid-wait, and the report it was waiting on is gone, so
"do not start new work" would leave it no legal move but `blocked` (slice 209's doc-writer lost the
fourth of four surveys, twice). The driver resumes it with the recovery prompt instead: the report
was lost, its transcript is saved, recover it — the sub-agent resumed for its report, a command's
output file, the tree for what already landed — re-dispatch only what cannot be recovered, then
finish and write the verdict. That resume runs under the role's own timeout, not the nudge's, and is
the same round — its number kept, its duration added to the row — at most twice per round (the
doc-writer yields twice); past that the verdict nudge falls back to the same-prompt retry. A session
killed by the account's session-limit window is not an agent outcome: the driver waits out the
stated reset and redispatches the same round — nothing counted, the active step's clock paused
through the wait so that it is no time of the step's ([§ The steps Pilot
shows](#the-steps-pilot-shows)); Pilot's halt ends that wait early (below). One killed by any other
usage limit, the weekly one above all, halts the run (below). The driver asserts its agent
definitions resolve before dispatching anything (`kc session create-headless --agent` does not
validate names).

**The loop stops at Pilot's halt.** Pilot writes `/work/.quota-limit-halt-requested` while a usage
halt or the project's pause holds ([pilot.md](pilot.md) § The nudge and the halt). The run loop
looks for it at its safe points, where nothing is in flight: each iteration of the phase loop; every
dispatch, once the round's number is drawn and its in-flight record written, so the resume
dispatches it fresh under that number, as after an interrupt there; every push and every check
before one; every take of origin but a phase start's; every poll of the devlock wait and of the wait
on a build; and every minute of the session-limit sleep, which then ends early and leaves the
redispatch's check to stop the run. A running role's turn, a running gate and a push in flight
finish first. So does the work of the devlock wait, a take of origin and the full test run on it (§
Delivery, *Origin*): it runs between two polls, begins only once the poll before it has found no
halt, and the poll after it looks again. Found, the run releases the devlock, records the stop in
`state.json`'s `halts` and exits **7** with `run_phase` where `--resume` re-enters — the interrupt's
path, branches left as they stand — and nothing else: no bail, no `bailout.json`, nothing for the
close-out report, since the run is not over. The stop passes the wrap-up's leave-out as an interrupt
does, and the resume takes that stage up as § Wrap-up says. Present at the start, the file refuses
the start with exit 7 and nothing recorded, so the start after it is the same command. The plan loop
looks for it before each pass ([plan-loop.md](plan-loop.md)).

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
  restart`. The wrap-up lets the bail past as it does an interrupt (§ Wrap-up), and the fixes pass
  stops on it too.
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
about 3 hours (AIWF-139). PilotApp slice 066's full test run reported `frontend test → RED
(reproduced)` when the modern-app tool container had died at its 8Gi limit and no test had failed
(AIWF-259).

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
fixes pass sets its repos up again wherever their tree changed (§ The fixes pass).
