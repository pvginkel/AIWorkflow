# After the last phase

The run loop's steps ([run-loop.md](run-loop.md)) from the plan's last phase to what goes out.
Delivery and Acceptance, which come behind them, are [run-delivery.md](run-delivery.md).

The run finishes everything that writes, on a suite that was green before the review read it. Then
the driver takes the slice out, and one session rules the criteria on what was delivered. **What a
command and its exit code decide is the driver's, and a session is dispatched only for a judgment.**
Each step below is taken in its order. A step that leaves a phase to run sends the loop back to it,
and the steps behind it are gone over again as far as each says.

## Refactoring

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
  changes. A file's Target is the component that takes it, as the gate maps a diff
  ([run-phase.md](run-phase.md) § The per-phase round), the first in `kc project list`'s order where
  several do, `root` where none does. Identical code goes by its first copy's file, and a spec
  page's Target is the spec repo. The phase is on record first (`refactor`), then in the plan,
  committed in the spec repo, and spends no generation. It is no `appended_phases` entry, since a
  phase there is rework to the labeller.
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

## Full test run

Once every phase has merged the driver runs `kc project lint`, `build` and `test` itself, a command
per component so that every red is seen, in every repo of the run (`state.json`'s `bases`) that
carries a kc manifest, the spec repo aside. It takes a moved origin first where the driver takes
origin ([run-delivery.md](run-delivery.md) § Delivery, *Origin*). Its record is `gate_sweep`,
stamped with each repo's commit, and its logs are in `<slice>/sweeps/r<N>/`.

**In a repo with several apps** ([project-contract.md](project-contract.md) § Several apps in one
repository) **it is of the apps that the slice changed and of those that its plan names** (`## Apps
that run too`, [plan-template.md](plan-template.md)). Each runs whole, every component of it, and
nothing of the others does (`run_sweep_apps.py`).

- **What the slice changed** is its net diff there, from the commit before its work to where the base
  stands, with origin's commits left out. A file counts for the app whose folder holds it, and beside
  that for the app of a component that names it (`[[component_paths]]`). One that no app's folder
  holds is the root app's alone. Work in another repo that holds a component's files changes that
  component's app.
- **Where the slice made nothing, no app runs** but one that the plan names. The repo a run starts from
  can be such a one, since the run takes it in whether or not a phase works there.
- **Where the driver cannot tell, every app runs**, and the log says why: git cannot compare the trees,
  or a phase worked there whose commits are not on record. One such phase is enough, since the commit
  before the slice's work may then be a later one that hides what the phase did.
- **An app that is left out is no green.** It has no row. The record, the log, the slice review and
  Acceptance have it by name as left out, and what the gates behind the run make of it is below (§ The
  gates after the full test run). A run that left out every app has nothing to be unverified for, and
  the slice goes on.

**A run that holds no red stands for the rest of the run**, whatever merges after it: a later phase
has its own gate, and what is written behind it has the gates after it. While any commit had the
suites run whole again, they ran some five times a slice. It is made again only

- after something was done about a red in it: a fix is in the tree, or its red phase has merged;
- once a repo of the run has moved, where nothing in it ran: that is unverified, and proves nothing;
- where the `gate` ruling that waived one of its rows was withdrawn, or where no ruling covers a red
  any more in an app that a merge left as it was (below);
- where the plan names an app by now that it left out, before the push at the latest;
- before the push, in each repo that origin's commits came into since: taken by the driver or merged
  in a phase's branch, in a shared repo and in one the run never covered too; or by a hand that
  brought the base onto its origin, but only in a repo that the run covered, and not in a shared
  one, where every session's do. A red they brought is measured there against origin's side, where
  the gate before the push would put it to the operator. The take is on record before the base
  moves, so that no stop loses it. No review waits for that run;
- after the wrap-up, where its gate met a red of the base's and a repo has moved since, or in an app
  that the run left out or that a merge left as it was (§ Wrap-up).

In the last three it runs in those repos alone. Any other keeps its rows, the commit they are of and
its greens (`since`), as a green on an unchanged tree stands whatever a sibling holds: PilotDeploy's
origin moves with every green build of PilotApp's, and would have PilotApp's suites run whole again
under the lease for a line of image tags. It keeps the apps it left out too, on the tree they were
left out on.

**A run made again in a repo never leaves out an app that the one before it ran there.** It is of
those, of each that anything changed since, origin's commits among it, and of the app of the red it is
made for. By the slice's diff alone a red would go off the record: a red phase may have changed
nothing, and the wrap-up's gate can meet a red of the base's in an app that was left out.

**Where the project says which libraries its apps use**
([project-contract.md](project-contract.md) § The libraries an app uses), **a run made again for
origin's commits is of the apps that these touch, and of no other** (`run_sweep_merge.py`). The
operator's rule: a change of an unrelated app needs no full test of the slice's again.

| An app of such a repo | In the run made again for origin's commits |
|---|---|
| the run before had it, and origin brought a change of a file of its own or of a library it uses | runs whole |
| the run before had it, and origin brought neither | **stays as it was**: it keeps the rows it has, with the run and the commit they are of. What the slice changed of it since is for the gate before the push |
| the run before left it out, and only origin changed it since, or a library it uses | stays left out |
| the run before left it out, and the slice changed it since, or the plan names it by now | runs whole |
| the run before did not have it, and origin moved a change of the slice's into it | runs whole |

- **It is held against what the app last ran on**, so that a second merge misses nothing of the first.
  What origin brought is told by the commits, whoever took them in: what of the slice's own is on
  origin by then is not among it.
- **What the slice changed goes by where it is now** (`_slices_own`), also what it changed before the run
  before. Origin moves a file into another app, lists the file's folder as an app, or lists an app over
  another repo that the slice changed: that app holds the slice's change then, and is no unrelated one.
- **A repo's first run for origin's commits** is of the slice's apps. One that has other components by now
  than its rows are of runs whole.
- **An app that came into being after the run before** runs whole where the slice added it or a change of
  the slice's is in it. One that origin alone brought stays out, also where a session took it in.
- **A component whose files another repo holds** has them for its app's own: origin's commits there have
  the whole app run, and an app that was left out stays out.
- **A run made again for anything else has the apps that the one before it ran**, origin's commits in it
  or not, and adds none that origin alone changed. One that a merge left as it was stays so, until
  something of it or of a library it uses changes. It runs where what the run is made for is its own: a
  waiver withdrawn, a red that no ruling covers any more, a red that the wrap-up's gate met.
- **An app that stays as it was is not green on the merged tree, and nothing has it as that.** It is in
  the record's `kept`, with rows that are none of this run's, and the log, the history, the slice review
  and Acceptance have it by name as not tested on the merged tree, with the run and the commit that its
  results are of. A red that was noted on it stays noted on that commit. A merge that touches no app
  of the slice's leaves such a record too, with nothing run.
- **Where the driver cannot tell, it goes by the rule above**, and the log says why: the project's
  answer cannot be had, a phase worked there whose commits are not on record, a merge on origin holds
  commits of the slice's and of others alike, or the run began on a plugin that left no app out.

**A row.** Every run takes, row by row, a green that an earlier gate recorded on the row's tree
([run-phase.md](run-phase.md) § The per-phase round, *A green the driver ran*). A command kc says
ran nothing is `nothing ran`, no red and no green. One whose tool the environment has not got is
`unrunnable`, the same. One that a ruling covers is shown as waived or accepted. A command past its
hour stops the run (`timeout`).

**Pilot's halt stops it before it begins and between two commands, and the resume goes on where it
stood** (`run_sweep_course.py`). A command that runs finishes first, a red suite's second run with it.
What ran does not run again: the run keeps its number, its step and its rows, a red's too, and its time
is that of its parts. PilotApp slice 089 was paused just before such a run, which went on into it and
had to be interrupted by hand.

- **Origin is not taken before it goes on**, since that would leave nothing of what it has. It comes in
  before the push, as what reaches origin during any run does.
- **Once a repo of the run has moved, it is a new run**, under the next number. It takes the greens that
  still stand, and a red runs again, since it may have been seen to.
- **After any other stop it is a new run too**, an interrupt, a kill or a timeout. Each green is on record
  as its command ends, so that run takes them. A red runs again, since whoever resumes may have put right
  what it came from.

**What the review and Acceptance get is the run as fact**, each repo named whose base moved since,
and no agent runs a green suite again. Neither is handed a red to route: **a branch with a red that
nobody has ruled on or placed is not pushed**. A known-red docs build "owed to the doc phase" was
let through once, pushed, and failed in CI: a spent session and a failed build for a fact known when
the last phase had merged. So the run is made before the devlock is taken, but for origin's commits
that arrive under it.

**A red `test` row is run once more**, its failing tests alone, by the rules and for the reasons a
red phase gate is measured by ([run-phase.md](run-phase.md) § The per-phase round, *On the failing
tests alone*). It stays red either way and its mark says how the rerun went: a red that passes again
is reported, never dropped, since one apparent flake was a real bug in a template's test setup. What
differs from the phase gate:

- Where a listed test goes red again, the list also runs on the commit before the slice, in a
  worktree: the commit the repo stood at before the slice's first commit there, or origin's side of
  the slice's commits once origin was taken in (`slice_starts`). Each test is placed by the two,
  `phase` meaning the slice's work. With no commit of the slice's there, or a run that measured
  nothing, nothing is placed.
- **Where none goes red again, the whole suite runs again**, once, and its outcome is the rerun's. A
  test may pass alone and go red in the suite every time, from what runs beside it, and a noted red
  lets the run go on, so that a pass of the tests alone would let it go on with the suite never
  green on the tree. The same where the list was no use, and one that times out is the outcome and
  no bail. The rerun was once always the whole suite: 14 of them took PilotApp 121
  minutes. Where both whole runs left a list, the mark and the test-fixer's dispatch say which of
  the first run's tests were red again and which are new. Only a test red in both and green alone is
  said to pass alone and fail in the suite.
- What each run left is kept in the run's folder: the `test_results.md` it wrote, under the repo's
  and the component's name, since two suites writing one file overwrote each other's cause; and of a
  red one the Playwright `test-results/`, under 50 MB, a failed test's folder first, in a folder
  that ignores itself. A passing test's logs once filled the cap and left the failing test's
  `backend.log` out.

A lint, a build and a red that a container's death explains are not run again.

**A red `test` row in a repo whose phase gates select goes on record** (`selection_reds`):
what the choice to select is judged by ([project-contract.md](project-contract.md)).

## A red full test run

Each red is routed by the driver's own rules, with no session asked (`red_run.py`). A row a ruling
covers is no red. A row that had its red phase asks before any other is routed.

| The red row | What the driver does |
|---|---|
| a `test` row, in a repo that is not shared | the test-fixer's round, whether the rerun reproduced the red or passed |
| a `lint` or a `build` row | a red phase on the row's component |
| a row in a shared repo | a red phase: a fixer's commit cannot be taken back out of a tree that holds other sessions' work. A suite the driver's own runs put before the slice is noted instead |
| a row of a component whose files another repo holds | a red phase on that repo, whether or not the slice made the red: no run on an earlier commit can place it ([run-loop.md](run-loop.md) § The plan is the queue) |
| a row a container's death explains | the run bails `service_oom_killed` before anything else is routed ([run-loop.md](run-loop.md) § Protocol invariants) |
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
  nothing, as at a phase gate ([run-phase.md](run-phase.md) § The per-phase round): the red goes by
  its placement, and an event has the fixer's words.

**Where a red belongs is measured, never argued.**

1. The fixer's measurement of that very red comes first: the slice's, where one of the failing tests
   is. What a fixer found of the suite in an earlier run places nothing, since that was another red
   on another commit.
2. Where it placed nothing, the driver's own runs of the failing tests do: older only where every
   one is.
3. Where a red that reproduced is still unplaced and no verdict says `unplaced` of it, the suite
   runs whole, once, on the commit before the slice, and is held against the runs on the tree as a
   red gate's is ([run-phase.md](run-phase.md) § The per-phase round, *A test command's red on the
   base*). Red on the same tests it is older, and else the slice's. So is one that measured nothing
   or told nothing (`unread`), so that none goes out unlooked at: the suite may have been red there
   for want of a checkout beside the repo, which the worktree lacks.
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
(`red_question`, exit 4), an ask a row. A row of a build is red again only on what the build named
before ([run-delivery.md](run-delivery.md) § Delivery, *A red build*). Where the red is measured by then makes no exception: the
driver's one run on the commit before the slice can be red by chance, and the test the phase was for
would go out noted. The document says what each answer does.

- Once more is one further phase, on record before another suite's fixer commits. The answer is for
  the tree it was asked on: with a commit since in a repo that is not shared, a red asks again.
  Where another session's commit in a shared repo has the full run owed again, the phase is appended
  first, since that run could pass by chance.
- To go on takes a `- accept <target> <verb> — <why>` bullet, for that component alone
  ([run-loop.md](run-loop.md) § Driver rulings). An answer with no bullet written costs one phase,
  and the question comes back.

A stop in a fixer's round is taken up before anything else runs, since the fixer may have moved the
commit its red was on ([runner-state.md](runner-state.md) § Resume and crash recovery).

## Slice review

One fresh **code-reviewer** reads every merged phase that no review has read, the first time the
whole slice. A phase is the unit the driver gates, merges and would roll back, and the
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
  file of the review's said so. In a shared repo and the spec repo, where other sessions
  commit, the writer's word is all that credits a commit. In every other repo of the run the driver
  finds what the verdicts leave out ([run-delivery.md](run-delivery.md) § Delivery, *Whose a commit
  is*), and the section says that no verdict names it. One the driver cannot diff is a row that says
  why.
- **What the run's own rounds committed on the bases**, closing each repo's file: what the
  test-fixer and an acceptance round reported and no earlier review was handed. No phase's range has
  them, and a test-fixer's can change what an existing test asserts. **Such commits start no
  review**: with no unread phase none runs, and the log names those that no review read. The
  wrap-up's are none of them, since what it fixes has no reviewer
  ([close-out.md](close-out.md#the-wrap-up)).
- **The full test run's report as fact**: a green row is not run again, a noted one is no finding,
  and an app that was left out or that a merge left as it was, and a repo whose base moved since or
  that the run did not cover, is named.

**Every diff the driver hands an agent is redacted.** Each line inside a Secret's `data:` or
`stringData:` is a stub, `[Secret <name>: N data lines]` (`tools/redact_secrets.py`): slice 050's
range printed five removed Secrets' CA keys and passwords to a reviewer that ran `git diff`. The
paths under a phase's `Never print:` are held out of its sections, and out of every section over a
commit of no phase's range in a repo that phase landed in. A section that comes out empty by that is
a row that says so, and one the redactor cannot redact bails `redaction` before the session starts
([state-json.md](state-json.md)).

**Which findings fund a fix is the driver's rule** (`review_call`), read off the round and the
verdict's findings, with no session asked. A review starts a **cycle** at round 1.

| Round | What it does |
|---|---|
| 1 | every finding tagged blocking funds a fix phase |
| 2 | a finding tagged blocking on an anchor other than `none` funds one, whatever its severity. With none the slice goes on |
| 3 and later | such a finding is the operator's question (`review_question`, exit 4). With none the slice goes on |
| any | a `critical` verdict is the operator's question; so are, from round 2, findings the driver cannot read |

**A Major or a Blocker on the anchor `failing-test` or `coverage-gap` counts as tagged blocking,
whatever its tag**, at every round and under a `signoff` too, unless its category is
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
  follows a rewrite ([run-delivery.md](run-delivery.md) § Delivery, *Whose a commit is*), so that
  nobody is handed the old diff with the text in it.
- **Stop the slice**: the run stays stopped.

What the slice goes on with unresolved, the findings a later round left unfunded among it, stands in
the review file and in an entry of the close-out report, whose trigger and impact are `unknown`, so
that the wrap-up looks at it. The reviewer may split its reading across sub-agents
([code-reviewer.md](../agents/code-reviewer.md)), and has two hours.

## Wrap-up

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
It runs no suite: the driver's gate behind it does. In PilotApp's slices 075 to 094 the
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
against a green from hours before, with two verified fixes in it.

| What the runs show | Whose the red is |
|---|---|
| both runs with the commits listed their failing tests, and none is in both lists, as in slice 084 | nobody's: a flake, whatever the run without them came to |
| a test in both lists | the wrap-up's, unless that very test is red without the commits too, or the full test run noted it |
| one of the two left no list | held against the run without the commits as a phase gate's red is against the merge base's ([run-phase.md](run-phase.md) § The per-phase round): `no_test_ran` and `other_red` are the wrap-up's, `red` and `unread` the base's. So is one the full test run noted |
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
  made by a phase that merged after it, a fix phase that breaks a build no phase gate runs. One in
  an app that the run left out nobody has run at all, and one in an app that a merge left as it was
  nobody has run on the merged tree. So the full test run is made again before the docs, in that
  repo and those that moved, and its red goes the way of any (§ A red full test run).
  The wrap-up does not run again. A command green there was a flake after all, and is entered as
  one.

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
  still owed before the push or Acceptance, since the run stops on that
  ([run-delivery.md](run-delivery.md) § Delivery, *The hold*). Where commits stand on the branches
  it asks to land them, which is a `fix now` of the fixes pass's.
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

## Doc phase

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
- the commits a phase made outside its Target, the slice review's set (slice 057's two
  runbook corrections were in no section);
- and, closing it, the slice's own commits after its phases: the test-fixer's, an acceptance round's
  and the wrap-up's, each with the role that made it (PilotApp slice 066's tail reworded a
  schema, and the writer found it only by `git log`).

A role is credited with the commits it reports and with no other, never by a range or a time window.
In the spec tree other sessions commit: slice 072's rounds were credited with two design
records of Pilot's, and slice 069's round rebased the base, which broke its range and left two fixes
in no section. What is missing from the files is named in the dispatch, with why. They are redacted
as the review's are (§ Slice review).

**What origin holds that the docs are written without** is in the dispatch too, and the writer gets it
as a fact: no base is moved for it, and nothing stops. The driver fetches each code repo of the slice
first. In the primary repo the commits are counted against the doc branch, in any other against the base,
which a doc edit there is committed on, and a repo that lacks none has no line. The line says

- how many commits there are, up to which of origin's;
- why the driver left them out: what came of the last time it set out to take origin there
  (`origin_tried`), at a phase's start too, and how many came in after it; or that it takes none into
  that repo, or has no try on record. It gives no reason it does not know;
- which docs they changed: the project's doc plan first, which the writer executes, then every page of
  Markdown, reStructuredText or AsciiDoc, 20 paths in all and the number of the rest.

PilotApp slice 104 wrote its docs 52 commits behind, after three takes met a conflict in one test file.
Origin had changed 28 doc files, the doc plan among them, and the writer found out by chance.

A doc edit in the spec repo is checked by the writer itself, with the spec check over the files it
changed there: that tree holds other runs' files, and a check over all of it never came back clean
during a run (AnsibleSpecs slices 066, 071 and 073).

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

## The gates after the full test run

What is written after the full test run has a gate of its own: the wrap-up's commits, on their
branch; before the push, each repo of the run on its base with everything committed since, the docs
among it ([run-delivery.md](run-delivery.md) § Delivery); and the fixes pass's
([run-delivery.md](run-delivery.md) § The fixes pass). Each is `kc project lint`, `build` and
`test`, a command per component, over the components that changed since their last green
([run-phase.md](run-phase.md) § The per-phase round, *At the tail, a gate runs only the components
that changed*), and it ends at its first red. A command that ran nothing is not red, and what a
ruling covers holds nothing up, for its component alone. A repo the full test run never took in runs
whole. Delivery's gates are counted over every repo, `delivery_gate_r<N>.log`.

**An app that the full test run left out stays out while nothing of it changed** since the tree it was
left out on (`run_left_out.py`). The gate's log and its history row name it.

- What origin brought is no such change where the project says which libraries its apps use, above all in
  the fixes pass, which takes origin in and makes no full test run. There it includes what another slice
  pushed out of the same checkout once the run was over. It is one where it moved a change of the slice's
  into the app, in the fixes pass one of the pass's. Where nobody can tell what origin brought or what
  the apps use, it is one, and the log says why.
- After any other change of it, one of text alone among them, every component of it runs, but for what a gate
  had green since. None has a green from before: the full test run took none for it.
- Nothing takes it for green: no bare command from its components, no selection as the green it counts
  from. It is no red, and no "nothing ran" either.
- One of its components that runs from the repo's root is a gate's for a file that no app's folder holds
  ([run-phase.md](run-phase.md) § The per-phase round), and then runs by itself.
- Where git cannot say what changed since, no app is left out.

**Of an app that a merge left as it was, such a gate runs what it would have run with no merge**: what
the slice changed of it since its own last run, over the paths that the slice changed. The rest is not
run and is no green either: the log and the history row (`kept`) have its results as those of a run from
before the merge, and a gate that ran nothing beside them says `left out`. What origin brings after the
run that left it so is a change to the gate as any.

**A project can have them run a selection of its tests** (`[doc_gate] selection`, off by default,
[project-contract.md](project-contract.md) § A selection at the gates after the full test
run), apart from the phase gates' switch and read from the gated repo's own tree. The full test run,
and the wrap-up's gate in another repo than the primary, keep the full suites.

- **What runs over a selection** is each `kc project test` the gate would have run whole. Which
  components it runs, its `lint` and its `build` do not change, and a component none of whose files
  changed still takes its green.
- **What it selects by** is `DEV_CHANGED_FILES`, the paths that differ between the gate's tree and
  the tree of that suite's last full green since the full test run, but for what a merge brought that
  left the suite's app as it was, and an empty `DEV_NAMED_TESTS`.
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
