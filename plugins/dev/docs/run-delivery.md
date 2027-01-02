# Taking the slice out — Delivery, Acceptance and the fixes pass

The run's last two steps, the bar on the phases that the second one's findings append, and the pass
that makes what the operator ruled `fix now` once the run is over. The loop they are steps of is
[run-loop.md](run-loop.md), and what comes before them is [run-tail.md](run-tail.md).

## Delivery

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
   since, and in each where the plan names an app by now that it left out
   ([run-tail.md](run-tail.md) § Full test run).
2. **The gate** ([run-tail.md](run-tail.md) § The gates after the full test run), in every repo of
   the run that carries a kc manifest, a held one too, on the base as it would be pushed. A round of
   some repos alone has the others' components too whose files one of these holds
   ([run-loop.md](run-loop.md) § The plan is the queue).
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

**Origin.** With `[devlock] take_origin = true`, and in a project that pushes with
`test_phase` off, whose pushes are nobody else's, the driver takes a moved origin into every code
repo of the run, every phase merged on it, as a fresh phase's start does
([run-phase.md](run-phase.md) § The per-phase round, *Fetch*): a rebase, or a merge in a shared
repo. It runs `kc project setup` in each repo that took one, since origin's commits may have changed
what the repo installs, and the full test run is made again there, of which apps in a repo with several
[run-tail.md](run-tail.md) § Full test run says. It does so

- before a full test run, but for one that goes on after Pilot's halt, and before each push;
- **while it waits for the lease**: once the first attempt has found it taken, and every five
  minutes after that. A red there ends the wait, since its fixer and its phase need no lease and the
  other slice's hold can last hours. A free lease is taken at once, and a flock has no queue, so
  neither gives up a place in one. PilotApp slice 094 waited 69 minutes for the lease with another
  slice's push already on origin, and its own 41-minute gate after the rebase would have fitted
  inside that wait.

It leaves a repo's origin out where taking it is a session's work. A rebase or a merge that
conflicts is aborted. New migrations of one app on both sides are left before anything moves, since the
slice's may have to be renumbered; the driver knows one by `[migrations]` alone, so a project that has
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
- One over a selection that is measured as older ([run-tail.md](run-tail.md) § The gates after the
  full test run) is entered with a card request, and the gate goes on over it, on that tree alone. A
  suite that has had its red phase is the operator's question all the same once the test-fixer had
  its round, with going on recommended: that phase was to make it pass.
- In a shared repo with uncommitted edits the red command runs again on the commit alone, in a
  worktree. Green there, it is of another session's edit.
- Any other is taken as the slice's. A suite's goes to the test-fixer, one round per suite per round
  of Delivery, and one it does not settle is the operator's question (`red_question`). A `lint`, a
  `build`, a suite in a shared repo and a component whose files another repo holds become a red
  phase, and after that the question.
- **A test-fixer that answers `blocked`** stops the run, but on a red the gate passes on the same
  tree ([run-phase.md](run-phase.md) § The per-phase round, *A `blocked` on a red the gate passes*).
  Where nothing has run it again whole, the gate runs once more for it. Green, the slice goes out
  past the red, and the event asks for a card, since nobody works the report by then. A suite that
  has had its red phase is the operator's question all the same, and so is one whose red the fixer
  places in the slice: nothing outside it is the cause then.
- **A red of another command in any second look** is a red of the gate's own. It is measured and
  goes to the test-fixer as any, and is not run once more first, where a flake would be green and
  nobody told.
- **An answer is acted on before anything runs again**: a phase the operator asked for is appended
  though the red would not come back. It holds for the tree it was given on, so a commit made since
  has the gate decide, and the log says that the answer was dropped.

**A red build** is routed as a red full test run is ([run-tail.md](run-tail.md) § A red full test
run). It left the stage as it was, so the devlock goes first. The driver runs the failing tests that
`follow` listed, alone, by each component's `kc project test`, and on the commit before the slice
where one goes red. A component whose tests a `gate` ruling waives is left out.

- Each suite red here is a row of that table. Where none is, or no list served (none, more than 25
  tests, no manifest, no component that has them), the build itself is the row, and the test-fixer
  gets its log. The listed tests count as passed here only where the runs passed as many as the
  build listed.
- **Where one component alone ran all of those tests here, the phase's Target is that component**,
  unless the test-fixer's verdict names another. Where two ran some it is the repo, whose gate takes
  in what the phase changed. The evidence links the run of each component that ran some, and no other.
  What `Go on` accepts is the repo's in either case.
- **Which red is the same one again goes by what the build named** (`same_red.py`). Reds of the full
  test run and of the gate are compared with one another by their suite, but most red builds are one
  row with no component: an image that did not build and a flaky test were the same red, and PilotApp's
  slice 108 stopped twice to say that a phase had not fixed what it was never for.
  - The build's failed tests name it, or its failed stages where it listed no test
    ([project-contract.md](project-contract.md) § `follow`). Two reds that share one of them are the
    same, and what no phase was for is said beside it. A build that lists its tests and one that
    lists none are two reds.
  - Two that name nothing are the same, and the question says that nothing shows it.
  - It is held so against a red phase of the full test run's or of the gate's too, and a red of
    theirs against a build's phase.
  - Another red has the test-fixer's round and the phase of any first red. An answer on a build's red
    funds a phase for that build's alone.
- A fix, one round of the fixer per red per round of Delivery, is gated and pushed, and its build
  followed. A red phase ends the round. A `blocked` never goes on here, since the build deployed
  nothing: where the listed tests pass here its words are in the operator's question, and else the
  run bails with it.
- **A commit whose build went red is never taken as delivered** but by an `accept` ruling. A hold
  the plan gained since is none. Once nothing is left to push in its repo it is followed again, as a
  build with a red of its own: behind a phase that found nothing to change there or was added over a
  stop, and by the resume of a stop on that build. A red that comes back there after its red phase,
  or is noted, is the operator's question (`delivery_red`): nothing is left to push that would start
  another. One that shows first in that second build goes the way of any red. A noted red of a build
  excuses nothing: a later gate that is red on it routes it.
- **The driver has it built again** by an empty commit it pushes on top of the red one: at the
  operator's word, and once what a `blocked` test-fixer named was put right. The resume follows the
  red commit first, since somebody may have had it built, and makes that commit where it is still
  red, nothing merged since the stop and the slice has none of its own to push there. It goes out as
  any push, so the roll of the new build is under the devlock, watched by the project's command and
  read by the checks. A build started by hand has none of the three: in the review of PilotApp's
  commands one rolled the stage under the acceptance of the slice that had taken the lease
  meanwhile. A build of the same code has a test-fixer's round of its own. Where the same red comes
  back in it, the question says so and recommends no third. Red on something else it is a new red,
  and the question says that.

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
phase, a full test run red on what origin brought or on an app that the plan names since, and a
phase the plan gained. After a red build's phase come its review, the docs and another round, and no
full test run: the next build is the second one. A test-fixer's commit in a round is gated and
pushed with it and has no run of the doc phase behind it, unless a phase follows.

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

**After a rebase of its own it tests again what the driver would.** Its push rests on a gate that it
ran itself, on the head it pushes. What that gate is of, a command names (`tools/rebase_gate.py`), by
the change between the head before the rebase and the one after it. The dispatch has the command ready
for each repo of the run that the plan does not hold (`run_rebase_gate.py`), with the slice's apps
there.

| The repo | What the session gates in it |
|---|---|
| has several apps, and its project says which libraries they use ([project-contract.md](project-contract.md) § The libraries an app uses) | each of the slice's apps of which something that came in is a file of its own or of a library it uses, or which has other components by now, whole. No other app, one that what came in alone changed among them |
| any other | each component whose files differ between the two heads, as a gate maps a diff |
| has several apps, and its project's command gives no answer | every app of the slice's, since any may use what came in, and each component whose files differ. The answer says why |

- **The slice's apps are those of its full test run**, one that a merge of the driver's left as it was
  among them, and none that the run left out or that came after it. In a repo that run never took in they
  are those that the slice changed there and those that its plan names, or every one where the driver
  cannot tell.
- **A component whose files the rebased repo holds and another one lists** is named with the rebased one:
  with its whole app where that is one of the slice's and the repo that lists it says what its apps use,
  and by itself where that says nothing. So a repo with no manifest can have something to gate too.
- **An app that the run did not run and that a gate of the driver's ran since** is none of the slice's
  here: one that the run left out and that the docs or the wrap-up changed, or one that a later phase
  added. So it is never gated whole for what came in, though a merge of the driver's has it run whole.
  Where the project says what its apps use, nothing of it is gated. In any other repo each component of
  it whose files differ is, as the table has it.
- **The dispatch gives the command each such app**, but none that origin's commits alone changed or
  added, and the command names it as not tested on the head that is pushed, with what of it came in.
  Where the project's command gives no answer it names the components of it that are not gated, and
  leaves out an app of which every one is. In a repo whose project says nothing of what its apps use it
  names none, as it names no app that it spares there.
- **Any other app that holds a change of the slice's on that head** is none of the slice's here either: one
  that others moved the change into, or one that a commit of the session's own changed or added. What is
  gated of it, and in which repos the command names it, is as for an app that only a gate ran.
- **The command finds such an app by where the change is now**, as the full test run made again does
  ([run-tail.md](run-tail.md) § Full test run). Where it can't tell, it names every other app, and why.
  Where the driver can't tell what the slice changed in a repo, the dispatch gives nothing of that repo,
  and the command finds there only a change that wasn't on origin before the rebase. In a shared checkout
  it takes what the session pushed of its own before another rebase for others'.
- **None of these is green on what goes out.** The round's hand-back names each app that the command
  gives as not tested so, with the run that tested it last, if any did.
- A procedure doc may order more after a rebase, and this takes nothing of that back.

Where a build of the driver's is red behind that round, the driver follows it again once the session
has handed back, and a criterion that needs it is `owed` to that. Behind a delivery by hand nobody
follows it, and the run can end over the red build. With `test_phase` off the session has no
procedure to deliver by, and an origin the driver cannot take in bails `blocked`.

**Everything is on record before it is acted on** (`delivery`). A resume goes on in the round that
stands open, and a push that reached origin is not made again ([runner-state.md](runner-state.md) §
Resume and crash recovery). A command is ended with every process it started when the driver stops
waiting for it, and one that outlived a driver killed alone is ended first thing as the next one
starts, by a start that Pilot's halt refuses too (`tools/project_command.py`).

## Acceptance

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
Running a promotion pipeline is the operator's, but for a target a `prd` ruling names
([run-loop.md](run-loop.md) § Driver rulings).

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
the run that the procedure waits on comes back as `action`, as an executor's does
([run-phase.md](run-phase.md) § The per-phase round). A question or a stop has the resume run the
round again.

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

**No clean pass stands over a failed criterion.** PilotApp slice 094's round ruled two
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

## The generation bar

It ends the loop of phases that Acceptance's findings append. The first follow-up generation appends
only work the plan *owes* and no phase delivered: a requirement, a ruling or a criterion. A touch-up
the slice ships without is a close-out entry, one word of the operator's, and no phase, which costs
an executor round, a review, the docs, a delivery and another acceptance round. The second appends
blocking work only. A third pending generation is the operator's question, and the resume then runs
what the plan still holds. Only what Acceptance itself found counts: a phase the plan gained beside
a clean round is the operator's and spends none, nor does a phase the driver appends.

**Mechanical residue is never appended**: comment and formatting fixes with no behaviour change,
and, where no test reads the words, wording fixes in docs, in a description string a user reads and
in an example value, all in files the slice's diff touched (the operator's ruling). The
wrap-up fixes what it meets. An acceptance round fixes it only where the session makes the pushes
itself, since its push carries the commit. Behind a delivery of the driver's such a commit would
start another, so the residue stays as it is, and is reported only where the words would mislead
whoever reads them, an operator, a developer or an agent as well as a user.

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
  entry untried, one in a repo that was there included, and exited 0.
- **They are set up on what is checked out for its work**, as at a run's start
  ([run-loop.md](run-loop.md) § Protocol invariants): before the session, once the branches are cut
  and any landing is picked, and before the test-fixer or the gate works in them, once what origin
  brought and the fixes themselves are in. A repo whose tree is the one this driver last set it up
  on is passed over. An install of another tree is red with the fixes and green without them, which
  left the good fixes of PilotApp's slices 057 and 069 out.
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
  would, before the first gate and before each push, and the gate runs again over what it brought, but for
  an app that the full test run left out ([run-tail.md](run-tail.md) § The gates after the full test run).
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
- **A component whose files another repo holds** ([run-loop.md](run-loop.md) § The plan is the
  queue) is gated by itself where the pass has a fix in that repo. Its red is the fixes' where they
  changed that repo, and else it is entered with a card request.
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
wrote in the store is taken back, as a wrap-up's is ([run-tail.md](run-tail.md) § Wrap-up). What a
person did on a fixes branch meanwhile is put aside, and never goes out with the fixes. What the
session had committed in the spec repo or a shared repo stands. The next session is told of each
commit there that names an entry, and reports those that are the pass's with its own. A stop in the
delivery or after it is taken up there, and one behind the pass's end begins no other.
