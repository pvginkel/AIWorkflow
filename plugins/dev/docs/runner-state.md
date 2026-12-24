# The run loop's run record — state, bail-outs, and resume

What `${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py` writes down, and how a run picks up where it
stopped. This is what a `/dev:run-slice` session reads to decide anything: the driver's stream never
reaches it, so the exit code, `state.json`, and `bailout.json` are the whole interface. The loop
those files record is [run-loop.md](run-loop.md).

## state.json

Written atomically by the driver and by nothing else. A run closed before 0.10.101 may carry a
`cost` block its close-out appended; nothing reads it now.
Slice level:

`slice`, `created_at`, `updated_at`, `plugin_version` (the plugin the run was created under, from
its manifest — what lets runs be read before/after a plugin change; a resume does not rewrite
it), `orchestrator` (the launching session's id and transcript
path, or `null` for a hand-run), `driver` (the driver that holds `run.lock`, as its note names it:
`environment` — `KUBECODER_ENVIRONMENT_ID`, `null` outside KubeCoder — `host`, `pid`, `started`;
a `--resume` writes its own over it, and so does the fixes pass, with `pass: fixes`; `status`
prints it beside the lock's liveness and heartbeat; on its own host it is also how a start, a
`wait` and `status` tell that the driver lives — § Resume and crash recovery), `spec_unpushed` (present only while the spec repo's branch holds commits its upstream
lacks and the driver could not push them, or was not permitted to: `tip`, `ahead` — `null` with
no upstream — `environment`, `since` and `error`; written and cleared at each push, and printed by
`status`, [run-loop.md](run-loop.md) § Protocol invariants),
`run_phase` (`phases` | `sweep` | `review` | `wrap-up` | `docs` | `delivery` | `acceptance` | `done` —
the stage the run is in, `sweep` the full test run and the routing of its reds, `review` the slice
review's from 0.10.145, `delivery` the hold on what the report owes, the push and what follows it, `acceptance`
the test phase; a full test run made for origin's commits in the delivery is `sweep` while it runs, and
where it holds a red until that is routed; a bail leaves it at the stage it stopped in, which is what `--resume`
re-enters, and records the stop in `bailouts` and `bailout.json`), `tail` (`2` from right before the
run's first step after its phases: which order those steps are in, `run_tail.py`. A run without it has
not come that far, or took them on a plugin that had another order, § Resume and crash recovery), `bases` (base branch per
target repo — the branch the run found there, never a
`phase/…` one; a bail checks each back out from the run's own branch), `shared_repos` (the repos
kc marks shared — one clone mounted into every environment — whose phases work in a worktree, as
the spec repo's do regardless; read from kc once and read back on a resume,
[run-loop.md](run-loop.md) § The plan is the queue), `known_phases` (the
plan's phase ids in document
order, as last parsed), `target_roots` (the repo roots the unfinished phases' `Target:` lines
resolved to at the last plan load, replaced at every load — a phase that is done drops out and
its `landed` root stands for it; never written by a dry run), `generation` (the follow-up generations the test
phase's findings spent), `test_rounds`, `sweep_runs`,
`gate_sweep` (the loop-tail sweep's record: per-command `results` with log paths and an
`outcome` — `green`, `red` or `nothing_ran` (kc's exit 3), with `green` kept beside it; a test
row that ran also lists the files it kept (`artifacts`) and the tests its log counted
(`test_counts`: `{"repo", "component", "tests", "passed"}` per component whose output held a
runner's count, read with the labeller's `kc_test_counts`; absent where none did, and on a row
kept before 0.10.84, when the driver began counting them, t17-labeller-2.md D7), and a red one its single re-run
(`rerun`: `outcome` — `green`, `red`, `nothing_ran`, `unrunnable` or `timeout` — `log`,
`duration_s`, `artifacts`, for one of the whole suite the `reds` it listed, and where its failing
tests ran alone what they came to, below),
which marks it reproduced or flaky and never changes its outcome; a
red one a container's death explains has `killed` instead of a re-run (`name`, `kind` — `service`
or `tool` — and `memoryLimit`, null for a tool, AIWF-259) — the
sweep's own `outcome` (red on any red row, else green on any green row, else `nothing_ran`) and
`green`, and the exact `commits` it ran on, a repo's among them whose files another's component runs
over, which each row of that component names as `held` ([run-loop.md](run-loop.md) § The plan is the
queue; null where no checkout holds them), which for one that holds no red the rulings and the
noted reds leave are the commits the rest of the run is measured from: such a record stands
whatever moves after it, and one that holds a red is replaced once something was done about it
([run-loop.md](run-loop.md) § After the last phase) — with the content-hash tree of each repo as
`trees`, from which the tail's gates tell what changed since; and `origin_since`, the repos of the
run the driver took origin's commits into since, whether that run covered them or not, written before
the base moves and taken off where git left it, which has the run made again before the push, in
those repos alone; on a run made in some repos alone, `since`, per repo it left out the number of the
run its rows, its `commits` and its `trees` are of, empty where it kept none, and `heads`, where every
repo stood as it was made, by which a red it holds is known to have been seen to since; and
`red_since`, the records of `wrap_up`'s `base_reds` that were met once a repo had moved since this
run, which has it made again before the docs, in the red's repo and those that moved; null until the
first sweep, and again after a test-fixer stopped the run
`blocked` or a container's kill did, so that the resume sweeps again), `gate_greens` (each `kc project` command a driver gate ran green or with nothing
run: its `repo`, `component` — none for the whole repo's — `verb`, `outcome`, the content-hash
`tree` it ran on, for a component whose files another repo holds that repo's, with the hash of the
`manifest` its command is from beside it, the `run` it came from, its `log`, and `sweep`, the number of the run's last
sweep when it ran; what a later gate takes in place of
running the command, [run-loop.md](run-loop.md) § The per-phase round; `trees` and `sweep` are
absent on a run begun on a plugin without them, whose tail gates take no green by what changed; a
phase gate's or a doc gate's `test` over a selection is never among them),
`slice_starts` (per repo the driver took origin into after the slice's first phase had landed there,
and before any of the slice was on origin, the commit its work follows since: what a red is measured
against in place of the first landing's base; absent where it took none),
`taking` (the repo whose base the driver is taking origin into, there for as long as its rebase or merge
runs: a resume takes back one that a kill cut short),
`stood` (how the driver before this one left each code repo as it ended, but for a shared one: the
`branch` and `head` checked out, the commit its `base` stood at, and the `tree` with what was uncommitted
in it, null where git could not say; what a resume holds the repos against before anything else, and
absent once it has, after a driver that was killed, and at exit 0),
`base_seen` (per repo that a phase targets and no other session shares, its base branch and the commit
that stood at as the driver last looked for commits that no session reported, as each phase merges),
`delivery` (Delivery's record, [run-loop.md](run-loop.md) § After the last phase, *Delivery*:
`gate_runs`, its gate's runs over every repo; `gates`, per repo that gate's `gate_selection`,
`selected_greens` and `gate_red`, as `wrap_up` has them, and `measurements`, one per red over a
selection: its `round`, the `red` command, `since`, the run whose full green it is held against, and
`base_sha`, that tree's commit; `tests`, each with its outcome on `tree` and `base` and where it is
`placed`, null where they could not be measured alone, `full_runs` then saying why; `list`, the file
they ran by; `regate` and `base`, the command's own outcome on the two trees where it ran again there,
and `passed`, whether that second gate was green; `logs`, `copied`, `older` and the `text` the
test-fixer reads; and `rounds`, one per round. A round has its number as `round`, `started_at`,
`merged`, how many phases had merged as it began, and `outcome`: `delivered`, `rollout_failed`, `agent`
where the test phase's session pushes, `kept` where the project pushes nothing, `back` where the run
had something to write first, or `left_out` where the fixes pass left out what was not on origin, with
`why` for `agent`, `back` and `left_out`; null while it stands open, which a resume
goes on in unless a phase merged since; `tested`, the test round that ended behind it, absent
until one has, which a failed rollout waits for before anything else is pushed; `only`, in a round before
that, the repos that hold an answer to it, which alone go out; and `stood`, at an end by the driver, per
repo the commit it stood at and what it was owed, `push`, `follow` or null, by which such an answer is
known, and `behind`, true where a test round's commits had the loop go round again behind it.
`accepted` is the reds
its gate passes over, each its `repo`,
`cmd`, the `tree` it holds on alone, its `log` and `why`; `checks` the project's checks before a push,
each its `repo`, the `range` it read and how it ran, as below; `reds` the runs whose red the round
routed, each with its name as `run`, the `commits` and the `results`, rows as `gate_sweep`'s with their
`delivery`, for a suite's of the gate `second`, `red` or `green` as a second look on the same tree had
it, null where nothing looked, and `passed`, there where its test-fixer was `blocked`: whether the gate
went on over it, and, for a build's, `build`: its `commit`, the `dir` of what the project's command wrote,
the `tests` it listed and `why` they could not run here; `refused`, per repo how often in a row its
push did not go out; `unread`, the repos whose push no check of the project's reads, as the log has said
of the round; `table`, why the project's first `[delivery]` table, gained since the driver started, waits
for its next start, absent where nothing does; and `pushes`, one per push made: its `repo` and `base`,
`from`, where origin stood (null for a base it has no branch of), the `commit`, `pushed`, whether origin
has it, `push`, how the project's wrapper ran, null for a plain `git push`, `follow`, how the command that
followed it last ran, and `outcome`: `delivered`, `pushed` where nothing follows it, `build_red`,
`red_accepted` where the plan's ruling accepts that red, `rollout_failed`,
`overtaken` by a later push, or `not_pushed`; null until it is known. A push that another hand made is a
row too, `by` saying so, and a commit followed afresh, after a red build, a failed rollout or a push that
overtook it, one more; `asks` is on the row of a red build that is the operator's question, and `asked`, how many phases
had merged by then, which counts once the stops on record are as many as `stop` says and that one is not
`untold`: a driver killed before that asked nobody;
`stood` on that of any, where each repo stood as it was found red, `ahead_of_order` the repos with its fix
that the operator was asked to push ahead of the plan's order, `again` on that of one the driver had built
again, the empty commit it made for that, and `event` on that of a failed rollout, the id of the close-out
entry the driver made of it, null where it could not be written. How a command
ran is its `cmd`, its `exit`, null for one ended at the driver's cap, its `log` and the `dir` it was
given; a wrapper is there with `cut` and no exit while it runs, which a stop of the run leaves so.
Beside the rounds, `unsettled` is per repo the two ends, `from` and `commit`, of the range a push
would have carried when the driver last saw commits of the slice's there that origin lacked, looked at as
each step lands something, and there until the repo's last push was followed to its end; `behind` how
many rounds in a row carried what a test round had committed behind the one before, -1 once that stopped
the run, whose resume counts for none; `let_through`, per repo the lines by
which a check said that an answer let a hit out, each entered in the close-out report once; `table_at`,
the commit whose `[delivery]` table is taken for the one before the slice, written as the first step lands
something and moved with origin's commits that come in, `fixes` having one of its own;
`table_left`, where the primary repo's base stood as the run last asked, by which the fixes pass knows what
the slice took off its pushes; `table_read`, per commit whose file does not read the one that was read in
its place, null for none; `retired`, a row per check and repo that an answer retired it for, its `cmd`
and `repo`, whose answer it was, `by` and `at`, the `document` and the id of its `event`; and `table_told`,
the changes of the table
that the close-out report has, each a repo, or `others`, and a command. A round of the fixes pass's has
`pass`, `fixes`; `again`, the reds it ran once more, each
its repo, command and tree, and `late`, where its branches stood under a gate past its time; and a push the
operator went on over has their words as `went_on`. `met` is, per repo, another command's red on which a
second look at one red ended, there until the gate takes it up),
`test_origin` (every origin that had
moved when the driver looked before a full test run or a push, or in the wait for the devlock,
[run-loop.md](run-loop.md) § After the last phase, a row each in the order met: the `round`, the
test round to come, the `repo` and its `base`, `origin`, the commit origin's base stood at, the
`own` and `behind` counts of the commits each side had alone, `how`, `rebased`, `merged` or `left`,
and `head`, the base's commit after it; for one taken, the number of the `sweep` that ran on that
head, null where none did, and for one left, `why`. A repo's last row of the round is what the
round's dispatch says; a resume keeps the rows and adds to them; absent where no origin had moved),
`owed_to_push` (the criteria the last test round left `owed` to a push that a failed rollout kept back,
each with its rationale: the round after that push is held to a verdict on them; absent until one did),
`selection_reds` (every red `test` row of a sweep in a repo whose phase gates select,
[run-loop.md](run-loop.md) § After the last phase, one a container's death explains left out: the
`sweep`'s number, the `repo`, the `cmd`, the `tests` it listed — null where it left no list — the
`gates` that ran that suite over a selection, as `P1 gate r2`, empty where no phase gate did, and
the outcome of its `rerun`, and, where the test-fixer took it, as `fixer` that
round's outcome as the driver took it, `clean`, `issues` or `blocked`; a later sweep adds to it and
replaces nothing; absent where there is none, and where the switch is off),
`review` (the slice review's record, from 0.10.145, [run-loop.md](run-loop.md) § After the last
phase: `runs`, the reviews dispatched, which number the files in `review/`; `cycle` and `round`,
the last cycle opened and its last round, `round` 0 while no cycle is open; `reviewed`, the phase
ids a review has read; `fix_phases`, per fix phase the driver appended, its `review`, `cycle` and
`round`, its `target`, the `ids` it resolves — empty for every finding tagged blocking — the
`broadcast` ids no Target was named for, whether its section is `appended` to the plan yet, and
`refuted`, the ids its writer refuted; `funded`, the `review` and `ids` the open cycle's fix
phases from round 2 on are funded for; `unfunded`, the findings of a review that funded others,
each with its `review`, `outcome`, `findings` and `why`, entered in the close-out report when the
cycle closes; and `question`, the driver's own question after a review — its `review`, `round`,
`outcome`, `findings`, the `asked` ids, the `unfunded`, the `why`, the `subject` phases and `heads`,
the commit each repo's base stood at, which says whether the history was rewritten since — so
the resume acts on the answer without reviewing again. `own_commits` holds the commits of the
run's own rounds on the base branches (`base_dispatches`) that a review was handed
beside the phases, each `{repo, sha, review}`: the repo's git root and the full sha, or both as
the round reported them where the driver could not diff the commit, and the number of the review.
It is written before that review's session, a review dispatched again under its number replaces
its own, and the key is absent while no review was handed any. Made at the first review; a resume of a
run begun before 0.10.145 makes it with every merged phase its own review read in `reviewed`),
`refactor` (the split step's record, [run-loop.md](run-loop.md) § After the last phase, made
when the step first runs, so its presence says the first count was taken: `phases`, per split
phase the driver appended, its `target`, its `findings` — each `{repo, path, kind, value, bar,
function, line, end, others}`, `repo` being `repo` or `spec`, the last four qlty's kinds' (a
function's name and lines, the other copies of identical code) and absent from a record written
before 0.10.156 — and whether its section is `appended` to the plan yet; and
`left`, null until the count after the split phases, then the findings it found, each a finding
with `reported`, whether its close-out decision is written. Where the first count found
nothing, no `[refactor]` table among the reasons,
it is `{"phases": {}, "left": null}`; absent on a run not yet at its tail),
`red_phases` (per red phase the driver appended, [run-loop.md](run-loop.md) § After the last phase,
by its id: its `target`, the number of the `sweep` whose red it is for, or for one of Delivery's the
name of its run, as `Delivery r2's gate`, its `rows`, to which that
run's later reds of the Target are added until it is appended, and whether its
section is `appended` to the plan yet; one that is not takes a fresh id where a phase another hand
added to the plan has its own; a row is what its section is written from, the `repo`,
`component` and `verb`, the `evidence` lines, the driver's measurement as `measured`, the
test-fixer's hand-back as `fixer`, null where none ran, and `after`, the red phases the row had
before; absent where no red phase was appended), `noted_reds` (one record per suite whose red the
run went on over, and one more per suite, or per repo with a null `component`, whose build's red was
noted, for its card alone, its `sweep` that run's name: its `repo` and `component`, the last `sweep` it
was red in, `placed`,
`before_slice` or `unplaced`, the `head` of its repo that sweep ran on, where alone it is accepted,
the `logs` of that run's red and its rerun, which the wrap-up's gate and Delivery's hold a later red
of the suite against, and the close-out `entry`
that asks for its card, null where none could be written; absent where there is none),
`red_question` (the question a stop put, on rows red again after their red phase, or on one of
Delivery's gate the test-fixer did not settle: the `sweep`, or the name of Delivery's run, the
`commits` it ran on and the `rows`, each `[repo, component, verb]`, so the resume acts on the answer
while those commits stand; on disk with the stop's own record, and gone in the same write as the red
phase it funds; absent once it is answered),
`test_fixer_rounds` (the test-fixer's rounds the run has dispatched on a
sweep's reds and on Delivery's, which numbers their
verdict files, `test_fixer_result_r<N>.json`; a phase gate's fixer is numbered by its gate-fix
round), `base_dispatches` (one record
per test-agent round and test-fixer round on a sweep's red or one of Delivery's, and one for a wrap-up that landed
commits, in dispatch order:
its `role` — `test-agent`, `test-fixer` or `wrap-up` — its `round`, the test
round's or `test_fixer_rounds`', written before the
spawn, and the `commits` its verdict reported, or the wrap-up's branches carried, each `{repo, sha}`, set once a verdict is read
and, for a test round, again once its push check is over; a reattached round keeps its record,
and a round that handed back no verdict has no `commits`. A `test-fixer` record is one suite's one
round, and another where a red that was noted is measured again ([run-loop.md](run-loop.md) § After the
last phase): from before the spawn also the `sweep`'s number, or the name of Delivery's run with
`delivery`, `r<N> gate` or `r<N> build`, which gives the suite a round of its own there, the `repo` and `component`, null for a build no component's tests showed red, the
`tests` the sweep's run listed and `head_before`; for one that answered `blocked`, `settled`, what the
driver made of it before the gate ran once more, with the `tree` it left; once the round is over what a
measurement's
`fixer` holds, its `verdict` file, `outcome` as answered and `as` the driver took it, `summary` and
`taken_back`, with `commits` empty for any `as` but `clean`; `placed`, where its measurement put the
red, `before_slice`, `in_slice` or `unplaced`; and `target`, the Target it says the fix belongs in,
as it wrote it — each null where the verdict names none, and both for a round that handed back no
verdict. One with no `as` is a round a stop
left open, which the resume finishes first, and one whose `as` is `blocked` does not count as its
suite's round. The doc phase's diff file gives these
commits its closing section, a slice review's those no earlier review
was handed (`review.own_commits`), and both credit a role with no other
(AIWF-260, AIWF-285, [run-loop.md](run-loop.md) § After the last phase); absent on a run older
than 0.10.114, and a record from before 0.10.136 holds `before` and `after` HEADs instead of
`commits`), `in_flight`, `exit` (how the run
ended — its exit `code` and `ts`, the driver's last
write, after `bailout.json`; cleared when a `--resume` starts, so a run that is not running and
has none was killed from outside; the fixes pass clears it as it starts and writes its own,
with `pass: fixes`, which `wait` reads its end lines by), `bailouts` (every stop this run made — `reason`, `phase`,
`question`, `ts`, the `run_phase` it stopped in, its `details` clipped to 600 characters and
the `document` an operator question rendered, or `null`, and its `attach`, the renders a
writer's question attached, slice-relative, `[]` where none — kept here because `bailout.json` is
unlinked on resume; the resume that follows a stop writes it
into the close-out report as an event and marks the row `reported`, so each stop is entered
once however often the run resumes), `halts` (every stop at Pilot's halt file or at a usage limit
that ended a session — `at`, where the run stood, the `run_phase` it stopped in, `fixes` for the
fixes pass, and `ts`; at a usage limit, from 0.10.180, also `limit`, the API's notice, and
`resets_at`, the reset it states, null where none reads; a halt is not a bail, and nothing reports it;
[run-loop.md](run-loop.md) § Protocol invariants), `step` (the plan task the run serves, as
`run --step` gave it from Pilot's brief; every document the run renders carries it, and a resume
that gives none keeps it), `prerun_held` (the ids of the actions owed before the run whose
checks held, or that a person struck, once all of them were met: never evaluated again, so the
checks gate the start and nothing after it; [run-loop.md](run-loop.md) § Protocol invariants),
`progress` (the steps the run shows on its Pilot work item, in order, each `{code, label,
state, kind}`, a step that opens a round past the first its `why` too; a step the driver started
its clock, `started`, the time it last started, and `spent`, the seconds it banked before,
`paused` while a usage halt's sleep or, for the close-out, the fixes pass stops it, which
`wait`'s `running` line counts and Pilot is never sent; a step done that ran its `duration`, its
whole seconds, and `paused` too while the full test run it makes has the clock, on Delivery's;
`conversations`, the sessions that did its work, each added as the loop notes it;
and on a code round `gate_s`, the seconds its finished gate runs took, `gate_started` while one
runs, and `marked` once they passed the repo's threshold: seeded before the start is reported,
edited as each round starts and ends, and read by the launcher and `wait`, which publish it,
never by the driver, which calls nothing; which round is which step, how its clock runs and where
each why comes from is [run-loop.md](run-loop.md) § The steps Pilot shows, the publishing
[pilot.md](pilot.md) § The progress; absent on a run started before 0.10.29 until its first
resume, and a step from before 0.10.91 has no kind, clock or conversations), `close_out_progress`
(the close-out continuation's own steps, the same shape: `close-out`, which its session's
`run_loop.py progress --close-out` writes, and `fixes`, the fixes pass's, which a state from
before 0.10.91 kept in `progress`; what a `wait` on the fixes pass and `progress --close-out`
publish, never the run's `progress`, which stays the run's record; [run-loop.md](run-loop.md)
§ The steps Pilot shows), `why_next` (the why waiting for the next round of each track, by its key — `P<id>`
for a phase, `check` for the full test run, `review`, `acceptance` — set where a round ends
unsettled or the run stops, and taken off by the step that opens that track's next round; a merged
phase's goes with it; [run-loop.md](run-loop.md) § The steps Pilot shows),
`appended_phases`
(the ids the plan gained after the run started — the test phase's, a red phase, a fix phase, or
the operator's, as opposed to the phases it began with; the split step's are in `refactor`
instead, and read as appended beside these), `holds_reported` (the repos held by the
plan's `## Push holds` section that the driver has already entered in the close-out report — one
entry per repo per run), `rulings_reported` (the `## Driver rulings` the driver has entered there,
once per run each, the first time one changed what it did) and `scratch_clones_reported` (the
`github:` scratch clones it has entered there), `wrap_up` (the wrap-up's record: `outcome` —
`skipped` when the report held no live entry, `landed`, or `left_out` with its `reason`, null while
the stage is not over; its `session`; the `entries` it was given, its work
list's and those owed before the push and the test phase; `store`, the spec repo commit the store
and `verification.json` stood at before it; what its session made of the criteria, as it ended:
`reworded` and `added`, per criterion the criterion as it left it, and `removed`, the ids of those
it took out, none of the three where the driver died with it; per
repo its `branch`, the `base` sha the branch was cut from, its `head` and `own`, as the doc phase has
it, once its session is over; `green`, that its gates
were and it may land, what a resume lands it on; `gate_runs`, the doc gate's; `base_reds`, a record
per command that was red twice under its gate and whose red is not its commits', its `repo` and
`cmd`, `head`, the base's commit it was then run on without them, the `tests` that run listed, or its
runner named where it left no list, the `logs` of the three runs and, each only where it holds,
`flaky`, the list of each run with the commits, for a red that no test had in both, `noted`, true for
one the full test run noted, and `moved`, the repos that stood elsewhere than that run had them;
and where the doc gate selects ([run-loop.md](run-loop.md) § The doc gate), and
only there, `gate_selection`, per `test` command of the latest run what it selected by: the two files
`changed` and `named`, how many `paths` the first holds, `since`, the run whose full green they are
counted from, and its `tree`; `selected_greens`, per command the last green over a selection, with
its `tree`, `outcome`, `run` and `log`; and `gate_red`, the selected command the latest run went red
on, its `log` and what was `copied`), `owed_cleared` (per close-out entry and what it was owed
before, `push` or `test`, the agent's clearing note the driver last saw on it: `note`, its
place among the entry's notes, and `bases`, the sha each code repo's base stood at then, or at a
test-fixer's commit since, which a later change to a
file the entry names is read against), `owed_asked` (per entry the hold last asked about, how many
`notes` it had then and the phases that were `merged`), `owed_passed` (how things stood when the
hold last passed: how many `notes` each live entry had, and `repos`, each with commits of the slice's
still to go out: its `base`, those `commits`, the commit `origin` had, empty for a branch it had not,
and how many `pushes` had gone out of the checkout),
`let_out` (per entry that the slice's pushes took out, how many notes it had: what came after
them is what the next push can still be held on), `put_aside` (what a resume, or a round taken back,
found in a repo and could not tell for the run's own (§ Resume and crash recovery), a row each: the
`step`, `stop` for what a resume finds before anything runs, `docs`, `wrap-up`, `test-fixer` or `fixes`,
the `repo`, and either the `branch` and its `commits`, `{sha, subject}`, or the `patch`, `empty` where
nothing tracked was changed, the folder of `untracked` copies, null with none, how many `files` it holds,
and `staged`, a second patch, where a version that was staged had been edited over; and the close-out
`entry` that tells of it, null until it is written; absent where there is none), `doc_phase` (the doc phase's run for the
slice, the first or the one a later merge owed: its number as `run`; its `stage` — `writer` |
`landing` | `done`; the
writer's `session`; the `phases` it was handed; `rounds`, how many of the rounds in
`base_dispatches` it and the runs before it were handed the commits of; `watched`, the code repos
its writer's last session found clean and on their base as it started, the primary and a shared one
left out, empty once the driver has seen that it left them so; until its writer is over `own`, what its
last session left in the primary repo as it ended, the `commits` it made on the doc branch and the id
of the `tree` it left uncommitted, null for a clean one, itself null while a session runs; then `ended_on`, the branch other than its own and the base
that it left the primary repo on, null for none; the `commits` it is credited with, each `{repo, sha}`;
`spec_base`, the spec repo's HEAD at the writer's first dispatch, the base its spec check of its own
edits there runs against; and `earlier`, the runs before it, each with its `run`, `phases`, `rounds`
and `commits`), `fixes` (the fixes pass's record, [run-loop.md](run-loop.md) § The fixes
pass: its `stage` — `cut` | `dispatch` | `delivery` | `record` | `done` — its `outcome`,
`nothing` | `landed` | `partial` | `carded`, and the `reason` what is not on origin was left out where
there is one; its `branch`; `started_at` and `ended_at`; `store`, the spec repo commit the store stood at as the pass
found it; its `session`; per entry
its `state` — `pending` | `landed` | `carded` — whether it is a left-out wrap-up's `landing`, its
`commit` and `repo`, the `reason` it was carded and whose card it is, `wrap-up` or `driver`; per
repo the `branch`, null in a repo other sessions share, which is `shared`, the `base`, the `cut` sha,
the `head`, its `commits` as the branch or origin has them by now, a test-fixer's and a person's among
them, each its sha and the subject it is known by, of those `out`, the ones origin has, `pushed` where that
is all of them, and `undone`, per sha the commit that took its change back; those `gone`, taken out by hand
over a stop, those `left`, left out, and those `there`, whose change origin had already, each with the
commit of origin's that has it; `own`, what its
session left, as `wrap_up` has it, `without`, the commit the fixes stand on there, `tip`, where the pass
last saw its branch, `taking`, while the driver takes origin in there, where the branch stood before,
`rebased`, that this moved it, until the commits are looked for again, `landed`, the sha the base stood at at
the end, null where nothing of it is out, `kept_on`, the branch beside the pass's own that has what was
left behind a push, and `stands` where the base holds what was left out all the same; `spec_commits`, its
fixes in the spec repo; `picked`, per landing entry and repo each wrap-up commit with its pick; `since`, where
each repo that sessions share stood as the pass first began, `known`, the entries the report held then,
and `noted`, how many notes each had; `rounds_before` and `gates_before`, how many rounds and gate runs `delivery` held as its own
delivery began, whose rounds and gates are `delivery`'s, each round with `pass: fixes`; `stops`, each
its `reason`, `question`, `details`, `document` and `ts`; `asked_on`, the repo and the commit of the
push a stop asked about, until the operator went on over it; and `asks`, the `id` and `headline` of each
entry it leaves for the operator), `fixes_left` (per repo the commit a fixes branch was left at that did
not go out: a card names that branch, so a later pass takes another), `phases`, and `history`.

Per phase: `status` (`pending` | `in_progress` | `merged`), `stage` (`executor` | `gate` |
`merging` | `null`), `branch`, `target`, `worktree` (a shared target's linked
worktree, from its creation to the merge that removes it), `executor_rounds`, `gate_fix_rounds`,
`gate_runs`, the gate's evidence pair `gate_green_commit` /
`gate_green_log`,
`gate_cmd` (the Target's own test command; before 0.10.187 bare `kc project test` when a root
phase's `--project root` ran nothing; on a spec-repo phase the repo's own command, or the spec
check's where it has no manifest), `gate_projects` (the last gate run, one entry per kc project it
ran or waived — the Target first, then every other component the phase's diff touches, a root
phase's from 0.10.52 on, or every other one where root declares no tests, from 0.10.187 on — each
with its `project`, `cmd` and `outcome`, `green` | `red` | `nothing_ran` | `waived` (before 0.10.187
also `covered`, as a lint's), its `test_counts` where its test's own output counted any (as
a sweep row's), its `artifacts` where its test went red and left files in a component's
`test-results/` (the copies' folders, from 0.10.93), and its `lint` beside it, `cmd` and `outcome` — `green` | `red` |
`nothing_ran` | `waived` | `covered` (a component's that root's bare second step already ran, not
run again) | `accepted`; a component the diff does not touch has a `lint` only where root's went
bare; on a
spec-repo phase the spec check's entry first, `project` `spec_check`, with no `lint`, then the
repo's own `kc project test` where it has a manifest; where the phase owes the migration
check, its entry last, `project` `migration_check`, with no `lint`; a gate-fix
round's prompt names the red ones; each gate history row carries its run's copy as `projects`.
A whole-repo Target records its one entry from 0.9.145 on; before, it recorded none. Absent or
`null` on a phase begun before 0.9.125, where `gate_cmd` is what both name, and before 0.9.145 no
entry has a `lint`),
`origin_taken` (how the phase's start took a moved origin into a diverged base — `how`,
`rebased` or `merged`, `base`, the `own` and `behind` counts, and the slice's `migrations` there
when origin came in over them, which the phase's gate then owes the check for; every
code-writer dispatch of the phase says it), `review_set_start` and `review_set_ambiguous_start`
(a `Review:` phase's ledger as the phase began: its clone and commit pairs, and the lines naming
more than one commit for a clone — what the slice review is pointed past),
`rebase_requested` (set when a merge-time rebase bails `blocked` and hands the
rebase to the operator — `base`, `from` (the branch head it asked to rebase), `ts`; cleared when
the resume takes the rebased branch, and at the merge), `set_aside` (what a resume set aside
from a dead round's tree — each entry's `round`, `patch`, `untracked` and `files`; named in the
phase's next code-writer prompt, and cleared once that session returns; one a test-fixer left has
`by` `test-fixer`), `handovers` (each code-writer round's handover, keyed by the round as a string:
`changed`, each `behaviour` with its `plan_line`, and `breaks`, each `test` with its `behaviour`, or
`null` for a round that gave none or one off that shape — what the test-fixer reads), `measurements`
(one per gate-fix round the driver measured: its `round`, the `red` commands, `reruns` and
`full_runs`, which of them each measured (below), `lists`, the file of failing tests of each
command whose run of it on the tree measured (absent where none did, and before 0.10.165), each
one's outcome on the `regate` and on the `base` where it ran whole again there, `base_sha`, the `logs` of the `gate`, the `regate` and the
`base` (null for one that did not run), where failing tests ran alone `rerun_tree` and `rerun_base`,
and where the gate ran once more behind a `blocked` test-fixer `passes`; `passed`, whether the `regate`
was the whole gate, green, whether the red is `older` than the phase, the `text` the fixer and the
executor round read, the `test-results/` copies of the red gate and of the measurement's runs on the tree as
`copied` (from 0.10.93), and the round's `fixer`, if one ran — its
`verdict` file, its `outcome` as answered and `as` the driver took it, `summary`, `head_before` and
how many commits it had `taken_back`), `mended` (the shas of what its gate's test-fixer committed, as
the phase's branch held them then, absent where none did: once the phase has merged, none of them
ends a clearing note), `outside_commits` (the commits the phase's code-writer rounds
reported making anywhere but on its branch, `{repo, sha}`, or as the verdict had it where the driver
cannot read one, and those the driver found as the phase merged that no session had reported,
`unreported` true: what the slice review and the doc phase are handed beside the phase's range; absent
where there is none), `outside_read` (the last round whose verdict was read for them), `named_tests` (the tests the phase's code-writer rounds
named, each once in the order first named; absent where they named none) and `gate_selection` (the
last gate's two files as `changed` and `named`, and as `origin` the origin commit `changed` is
counted from where the phase's branch merged it), both only in a repo whose phase gates select,
`gate_fix_open` (a banked gate-fix round whose measurement or
fixer has not finished, so that a resume redoes it without banking another), `gate_tree` (the
content hash the last gate began on, set only where the tree was the same at its end — what the
re-gate takes the greens of), and `landed` — set at
the merge: the phase's `root` (the shared repo, for a worktree phase), the `base` — the
branch's merge base with the base branch, taken before the merge, since after it that is the
branch's own head: the sha it was cut from, or the base commit a rebase carried it onto —
the `head` of the branch that merged — fast-forwarded into the base, or taken by a merge
commit for a shared target — and, from 0.10.187 and only where the branch merged commits of
`origin/<base>` that `base` has not got, the last of them as `origin`. That range is the phase's
own commits, with origin's among them where `origin` stands. The executor digest's touched list and
the doc phase's diff files read it as it is, and the slice review's leave origin's out;
a phase the operator merged by hand has none, unless the driver had put its range on record as it was
about to merge (`landing`, the same fields, gone once the merge is on record), and the slice review and
the doc dispatch name it as missing from the files.

A measurement's `reruns` holds each red command measured on its failing tests alone, by the command:
`placed`, `older`, `phase` or `suite_only`, where its red belongs
([run-loop.md](run-loop.md) § The per-phase round), and `tests`, one entry per test the gate's run
listed: the `test` as the project named it, `red` or `green` on the `tree` and on the `base`, and
its own `placed`. `full_runs` holds each other red command with the reason it was measured by full
runs. Neither key is on a measurement from before 0.10.162, when full runs measured every red.

A command's outcome on the `base` is `green`, `red`, `nothing_ran`, `not_run`, `unrunnable`,
`timeout` or `oom_killed`, and from 0.10.179 `other_red` or `no_test_ran`: a red there that is not
the tree's ([run-loop.md](run-loop.md) § The per-phase round). Until then both were `red`, and
`unread`, a red that nothing tells from the tree's, was until later, so a `red` there from an older
plugin does not say that the same tests went red. The run records'
`P<id>_merge-base_<n>.json` have the same values.

A sweep row whose failing tests ran alone has in its `rerun`, beside the other keys, the `list` that
run was given, the file the row's run listed them in, and `tests`, one entry per test as above, with
its outcome on the `tree`. Where one of them went red again, that run is the `rerun`, its `outcome`
`red`. Where they then ran on the commit before the slice too, each test has its outcome there as
`base` and its own `placed` (`phase` is the slice's work, no one phase's), and the `rerun` a `base`
of its own: that commit's `sha`, the run's `log` and its `duration_s`. Where none went red again,
each is `placed` `suite_only`, the `rerun`'s `outcome`, `log`, `duration_s` and `artifacts` are the
whole suite's that ran after them, and `alone` holds their own run's `log` and `duration_s`. A
`rerun` without `tests` was of the whole suite alone, as every one was before 0.10.165.

A red that reproduced and that neither the test-fixer nor a run of its failing tests alone placed has
in its `rerun` a `whole_base`: the whole suite's run on the commit before the slice, that commit's
`sha`, the run's `log` and `duration_s`, and its `outcome`, one of those of a gate measurement's
`base` above. One that measured nothing is kept too, and the red is not run there again.

A `rerun` of the whole suite has as `reds` the tests it listed, null where it left no list or came
to no green or red, and absent before 0.10.165. Where no list ran alone and both whole runs left
one, `first` holds the tests the row's own run listed, which `tests` names otherwise.

A phase record from before 0.10.145 may also hold its own review's keys — `review_rounds`,
`reviewed_head`, `reviewed_base`, `review_question`, `operator_question`, `run_action`, `funded`,
`unfunded` — and a `stage` of `review`. Only `review_rounds` is read: a merged phase with one or
more is one its own review read, and the slice review's record starts with it read. A phase still
at `review` merges at its gate on the resume, its leftovers dropped, and the slice review reads
it.

`history` is append-only, one entry per agent run plus one per gate run (role `gate`), one per
loop-tail sweep (role `sweep`), one per doc gate (role `doc-gate`), one per run of Delivery's gate in a
repo (role `delivery-gate`), one per gate on a wrap-up
branch outside the primary repo and per run of a red command without the wrap-up's commits, in any
repo (role `wrap-up-gate`, the latter's `without` that command; the fixes pass's gate is Delivery's, and
before the tail redesign was a `fixes-gate` row per branch outside the primary repo and a
`fixes-doc-gate` one in it), one per
test-fixer round on a sweep's red
(role `test-fixer`, no phase), one per test-fixer on a phase gate's red (role `test-fixer`, its
`round` the gate-fix round) — that one's, and a sweep's red's, with `head_before`, and `as` and
`taken_back` where the driver overrode it or took its commits back: `ts`,
`phase`, `role`, `round`, `outcome`, `summary`, `session`, `transcript`, `duration_s` (a gate,
sweep or doc-gate row's outcome is `green`, `red` or `nothing_ran`, and so is a fixes pass's; a
`wrap-up-gate` or `fixes-gate` row names its `repo`, and so does a `delivery-gate` one of a repo other
than the primary; any gate row that took a command from an
earlier gate's green has `reused` as a map of each such command to that run, and one that passed
over a command whose red is not the wrap-up's has `older`, each such command to the log of its run
without the commits; a
phase gate's row
whose tests ran over a selection has it as `selection`, the `repo`, the `cmds` that did, the two
files, `changed` and `named`, and the `origin` commit `gate_selection` has; a doc gate's has the `repo`, the `cmds` and, as `by`, what each command
selected by, as `gate_selection` below keeps it). Every row also
records `started_at`, when the round or the driver's own work began (`ts` is when it ended);
`plugin_version`, the plugin the process that wrote the row runs, which a resume may make a later
one than the state's own `plugin_version`, the run's first; `model` and `effort`, what the round
was dispatched on, null on a row no agent produced (every gate and sweep row); a code-reviewer
row its `cycle_round`, the round within its cycle — its `round` is the slice review's number, its `phase` null (before
0.10.145 a row of the phase it reviewed, `round` that phase's review round); and a code-writer
row its round's `kind`: `first`, the phase's opening round (again on the round resumed after the
writer's question), `gate-fix`, `red-fix`, the opening round of a red phase the full test run or Delivery
appended, or `review-fix`, the opening round of a fix phase the slice review
appended (before 0.10.145 a phase's own fix round, and `ruling` the round after the operator ruled
on a question the writer raised in review, or funded one further fix round). A wrap-up row's
`kind` is `first`, or `fixes` in the fixes pass. A
reattached round's row takes all of them from the interrupted round's `in_flight`. A row written
before 0.10.80 has none of them. A wrap-up row carries the id lists of its
verdict. A code-reviewer row additionally carries the verdict's `findings` list (id, severity,
impact, category, anchor per finding — the review contract's telemetry) and a review-fix executor
row its `refuted` list, exactly as the agent reported them; `raised` on a code-reviewer row lists
the ids of those the driver counted as tagged blocking though the reviewer tagged them advisory
([run-loop.md](run-loop.md) § After the last phase), absent where none was. A test-agent row whose
clean pass the driver refused has `failed_criteria`, the ids that stood `fail`, and the `outcome`
and `summary` of the answer after the nudge. The
**transcript path** points at that session's conversation JSONL under
`~/.claude/projects/`, with its own sub-agents beside it under `<session-id>/subagents/`, so any
later session can research exactly what an agent saw and did. That is why `/dev:run-slice` commits
`state.json` and `log.txt` with the slice artifacts at close-out: together they are the run's
complete who-did-what record.

**Every timestamp both loops write or print** — the `ts` fields here, the `[HH:MM:SS]` prefixes in
`log.txt` and on the stdout announce lines, the dates stamped into `plan.md` — is the **operator's
local wall clock**, taken from the process's `TZ` (UTC when unset). The ISO stamps stay
offset-aware, so they remain unambiguous to anything that parses them back.

**`close-out.json`** and the **`close-out.md`** rendered from it sit beside `state.json` and are
not the driver's: created by the loops, written by every agent through `close_out.py`, and
rendered — with `close-out-record.md`, the record — by the loops at their stages and by
`/dev:run-slice` once more at the run's end, never on a write. The run header in the record is read
off this state (`created_at` → `updated_at`, `known_phases` against `appended_phases` and
`refactor`'s phases, `bailouts`, `test_rounds`, `doc_phase.stage`), and so is which repositories the slice touched:
the `root` of every landed phase and the `target_roots`. What goes in the report is
[close-out.md](close-out.md).

Session outputs live under `<slice>/phases/P<id>/` (gate logs, verdict files; a run before
0.10.145 also has its phase's review docs there), under `<slice>/review/` for the slice review
(`code_review_r<N>.md`, `review_result_r<N>.json`, and `diff_r<N>/<repo>.diff`, `N` the review's
number: a section per reviewed phase over its `landed` range, less any commits of origin's that it
merged, and one per commit it made
outside its Target, every `kind: Secret`'s data lines stubbed and every `Never
print:` path held out, in a folder that ignores itself), and at
the slice root for the full test run's test-fixer and the test and doc stages, the wrap-up (`wrap_up_result.json`,
`wrap_up_files.txt`, the slice's files where its dispatch has too many to name, and
`wrap_up_gate_r<N>.log`) and the fixes pass (`fixes_result.json`, and
`delivery_gate_r<N>_without.log`, a red of its gate on the commit the fixes stand on), and where the doc gate selects, beside its log, the files its tests
selected by, their lists of failing tests and a red one's `test-results/`; the
run-start `kc project setup` logs under `<slice>/setup/` (one
`<repo>.log` per Target repo, rewritten at every start); the loop-tail sweep's logs live under
`<slice>/sweeps/r<N>/`, a red test row's whole re-run as `<Repo>_<component>_test_rerun.log`, the
runs of its failing tests alone as `…_test_rerun_tree.log` and, on the commit before the slice,
`…_test_rerun_base.log`, and the whole suite's there as `…_test_base.log`, each beside its list of
failing tests as a gate's is; the doc phase's diff
files under `<slice>/doc_phase/` (one `<repo>.diff` per repo a phase merged or committed into, a section per merged phase over its `landed` range and
one per commit it made outside its Target, rewritten at
every doc-writer dispatch, a later run's under `r<N>/` there and its verdict
`doc_phase_result_r<N>.json` — git's answer written down, not an agent's copy, with every `kind:
Secret`'s data lines stubbed; the folder's own `.gitignore`, `*`, keeps it out of any `git add -A`
in the spec repo). A phase gate's `gate_r<N>.log` holds kc's own lines and, below them, the full
output kc keeps under `/tmp/kc/project`, inlined so the log stands on its own once that file is
gone — whole up to 1.25 MiB; past that its first 256 KiB and its last 1 MiB, with a line between
them saying how many bytes were cut (slice 030's backend gate logs ran to 35 MB each, committed
to the spec repo). Beside it, `gate_r<N>_<component>_failed-tests.txt` lists the tests that went red
in that component's `kc project test`, `gate_r<N>_failed-tests.txt` those of the bare one: empty
where none did, absent where the project lists none. A red gate's measurement leaves
`measure_r<N>_rerun_tree.log` and `measure_r<N>_rerun_base.log` (`N` the gate-fix round), the
failing tests run alone on the tree and on the merge base, each with its lists beside it the same
way, and `measure_r<N>_base.log`, each red `kc project` command's full run on the merge base, its
lists beside it too from 0.10.179; and the
test-fixer on that red leaves its verdict, `gate_fixer_result_r<N>.json`. A gate run's red `kc
project test` leaves what its suite wrote in a component's `test-results/` as
`gate_r<N>_<component>_test-results/`, a folder that ignores itself ([run-loop.md](run-loop.md) §
The per-phase round). A test-fixer whose phase's diff changes Secret data has that diff redacted the
same way, as `gate_fixer_r<N>.diff`.
What a dead round left uncommitted, set aside by the resume before it resets the tree, is under
`phases/P<id>/set-aside/` (`r<N>.patch` and `r<N>-untracked/`, a test-fixer's as `fixer-r<N>.patch`,
unredacted, so that folder ignores itself the same way; [run-loop.md](run-loop.md) § The per-phase
round). A test-fixer on a sweep's red whose slice changed Secret data in that repo has the phases'
ranges redacted as `sweeps/r<N>/test_fixer_r<N>.diff`, by the sweep's number and the fixer's.
Executor inputs come from `plan.md`, never from copies.

## The run records

What both loops keep of a run, as it goes, for a reader of every slice on the home at once: the
analysis dashboard's labeller, which its collector runs over the home's `~/.claude/plugins`, and
whose reading of these records is [labeller.md](labeller.md) § Work Units. They
live in the installed plugin's data folder, Claude Code's `${CLAUDE_PLUGIN_DATA}`, for
`dev@aiworkflow` `~/.claude/plugins/data/dev-aiworkflow/`. That variable reaches no Bash command,
so the loops compute the folder from the installed key (`plugin_data_dir`), and a loop run from a
checkout keeps its records in the installed plugin's folder all the same.
Every environment shares the home, so the folder holds every project's slices:

| Path | What it holds |
|---|---|
| `runs/<spec-repo>/<NNN_slug>/state.json` | the run loop's `state.json`, whole, at every save and at the exit record |
| `runs/<spec-repo>/<NNN_slug>/plan_state.json` | the plan loop's `plan_state.json`, the same way |
| `runs/<spec-repo>/<NNN_slug>/grounding.json` | `{"started"}`, the grounding's start, from the plan-slice session's `plan_loop.py progress --ground start` to its `--ground done`, which times the grounding's step from it and deletes the file ([plan-loop.md](plan-loop.md) § The grounding's steps); kept here so the wait dirties no slice folder |
| `runs/<spec-repo>/<NNN_slug>/slice.json` | the slice's facts beyond its state files, for the labeller, which reads no slice folder (below) |
| `…/gates/P<id>_gate_<n>.json` | every run of the phase's gate, `n` from 1 — the first, the one after a fix round or a `clean` test-fixer, the merge's re-gate: its history row and its log's path |
| `…/gates/P<id>_regate_<n>.json` | every re-gate of a red by its measurement, the red commands again on the same tree, the same way |
| `…/gates/P<id>_merge-base_<n>.json` | every full run of a red's `kc project` commands on the merge base: the gate-fix `round`, `base_sha`, each command's `outcomes`, `started_at`, `ts`, `duration_s`, `plugin_version` and the `log` |
| `…/gates/P<id>_rerun-tree_<n>.json`, `…/gates/P<id>_rerun-base_<n>.json` | every run of a red's failing tests alone, on the tree and on the merge base, the same way, the tree's with no `base_sha` |
| `…/gates/<role>_<n>.json` | the `doc-gate`, `delivery-gate`, `fixes-doc-gate`, `wrap-up-gate` and `fixes-gate` runs, as a phase's gate, with `test_counts` over every test it ran, as a sweep row's |
| `…/sweeps/r<n>.json` | every loop-tail sweep that ran, the record `gate_sweep` holds of the last |
| `projects/<repo>.json` | a project's file-class rules: `{"repo", "file_classes", "updated_at", "plugin_version"}`, its `.aiworkflowrc`'s `[[file_classes]]` in their order ([project-contract.md](project-contract.md) § File classes), `[]` where it states none; written whole by both loops at their start, so a removed rule reaches the labeller. `<repo>` is the project repository's name, as `<spec-repo>` is the spec repo's |
| `groups/<SpecRepo>.toml` | the history's groups: the seed's copy of the prototype's `adopted/*.toml` |

- **The keys.** `<spec-repo>` is the spec repo's name, the last component of its `origin`
  remote (else the checkout's directory name), and `<NNN_slug>` the slice folder's, which stays
  the same as the folder moves between `backlog/`, `active/` and `completed/`.
- **Whole files.** Every file is written to a temp file beside it and renamed into place, so a
  reader never sees half of one; a numbered record never replaces another.
- **`slice.json`.** `{"slice", "card", "title", "plan": {"phases", "acceptance_criteria"},
  "close_out": {"entries", "fixed", "carded", "closed"}, "updated_at", "plugin_version"}`, and the
  seed's two findings keys and `filing_commit` below; a key only where its fact is known. Every writer reads the file,
  puts its own keys over it, keeps the rest, and writes it whole. `card` is the `issue:` line of
  `slice.md`'s front matter as given and unchecked, null where it has none; `title` the text of
  its first `# ` heading. Both loops write them at their start; `plan` the plan loop at its clean
  end — `phases` as `parse_plan` counts plan.md's, `acceptance_criteria` the items of
  `verification.json` — and the run loop at its start where no plan loop wrote it, less the
  phases the run appended (`appended_phases`, `refactor`'s); `close_out` `close_out.py close`, once the report
  is closed.
- **The close-out's fates.** Every entry has one, the first that holds: **carded** where its
  strike hands it on, its reason opening `folded into` (a fold into another slice) or `deferred
  to` (Pilot's `deferred`); **fixed** where its strike names a commit, a change landed for it —
  the wrap-up's, the fixes pass's (`rule --commit` puts the commit on the strike)
  or a ruling carried out in a commit; **carded** where the ruling's `did`, or the strike's reason,
  holds the word card and a card id (`carded as P-12`), as the continuation records a filed card;
  **closed** otherwise, with no change: left by the wrap-up, ruled closed, struck as a duplicate,
  closed with the report. `entries` counts them all. A report not closed that still has a live
  entry tells no fates.
- **Bookkeeping never holds up a run.** The log says at the loop's start where the records are
  kept, or that none are; a write that fails is one log line for the whole run, and the run goes
  on. Nothing in a run reads them back but `slice.json`, to merge into it: the slice folder's
  state files stay the run's own.
- **The seed.** `seed_run_records.py [--groups DIR] [--data-dir DIR] [--dry-run] SPEC_REPO…`
  copies the state files of every slice folder of the spec repos it is given into the same
  places, and the groups files beside them, and writes each such slice's `slice.json` from its
  folder: `card` and `title` from `slice.md`, `plan` from `plan.md` where it parses as a phase
  queue, the close-out's fates from `close-out.json` (a Markdown report, before 0.9.57, gives
  none), and two keys a live run's history rows hold instead: `plan_review_findings`, round →
  the findings of `plan_review_rN.json` as the plan-reviewer's row keeps them
  ([plan-loop.md](plan-loop.md)), for each round whose row has none (a row from before the loop
  kept them has none), and `code_review_findings`, phase id → round → the `findings` of
  `phases/P<id>/review_result_rN.json` as the reviewer gave them, for each round whose
  code-reviewer row has none (rows carry them since 0.4.3); the keys are strings, the phase id
  as history rows give it, `{"2": {"1": [...]}}`, and a round with no findings is left out. From
  the spec repo's history it adds `filing_commit`, `{"hash", "subject", "authored_at"}`: the first
  commit that added a `slice.md` under the slice's folder, by `git log --no-renames
  --diff-filter=A`, so a moved folder's first add is its filing (the labeller's R5,
  [labeller.md](labeller.md) § Work Units). A fact the folder does not hold is left out, never
  guessed. It never replaces a record that is there, so a second run adds only what the first
  could not see — and `filing_commit`, alone, to a `slice.json` that has none. It runs in an environment holding the spec repos,
  a checkout or a fresh clone, since a completed slice's state files are committed.
- **The timings' seed is another tool.** `seed_timings.py` reads the same committed state files of
  a repository's completed slices, not these records, and sends their finished steps to Pilot as
  step timings for its estimate, run once per repository by a work item placed there
  ([pilot.md](pilot.md) § The progress, the past runs' timings).
- **The folder's lifetime**, tried on this home on 2026-11-15: created at its first write, kept
  across plugin updates, and **deleted when the plugin is uninstalled** from its last scope.
  Uninstall with `--keep-data`. The seed brings back whatever the spec repos hold, but not the
  gate and sweep records.

## debrief.json

Every role the run dispatches is asked at its hand-back, in the operator's words, "Before you
hand back, add a debrief: a few lines, in your own words, on how you feel this went for you.",
and gives it as its verdict's `debrief`; nothing else primes it or labels it. The ask is in the
hand-back of the code-writer, the code-reviewer, the test agent, the doc writer and the
wrap-up, and in the driver's two dispatches of the test-fixer, a phase
gate's red's (`GATE_FIXER_PROMPT`) and a sweep's red's (`SWEEP_FIXER_PROMPT`), never in
`test-fixer.md`: the test and doc phases dispatch the test-fixer as a sub-agent, and a role's
own sub-agents give none.

The driver keeps each dispatch's debrief in `debrief.json` beside `state.json`, as an entry of its
own, in the order it dispatched them: `{"entries": [...]}`, an entry appended after the round's
history row, and never a field of the row; a verdict the commit nudge salvages gives the round's
entry its debrief, as it gives the row its outcome. A full test run that was made has an entry
too, its result in place of words; no other gate row has one. A dispatch that timed out, wrote no
verdict or gave no debrief in it has an entry with neither words nor a result, and a verdict the
driver cannot take keeps its debrief as the entry's words, as a valid one does; a round a session
limit cut off is dispatched again, and its entry is the one. `tools/debrief.py`
writes the file; the plan loop keeps `plan_debrief.json` by the same rules
([plan-loop.md](plan-loop.md) § The debrief). An entry:

| Field | What it holds |
|---|---|
| `section` | where the full debrief Pilot shows puts it: a phase's entries, its code rounds and its gate's test-fixer, under its first step's label, `P3 · <title>`; and every other dispatch under the label of the step it ran in, less its round (`run_tail.STEPS`): `Full test run` with its test-fixers, `Slice review`, `Wrap-up`, `Doc phase`, `Delivery` with the test-fixers of its gate and of a red build, `Acceptance`, and the fixes pass's under `Fixes` |
| `round` | the round of the step it ran under, as Progress numbers it |
| `role` | `Code writer`, `Code reviewer`, `Full test run`, `Test fixer`, `Test agent`, `Doc writer` or `Wrap-up` |
| `duration` | the dispatch's whole seconds, as its history row has them; a timeout's, the role's timeout |
| `words` | the debrief as the role gave it, the whitespace around it left off |
| `passed` | a sweep's result: `true` green, `false` red, left out where nothing in it ran |
| `why` | on the first entry of a step that carries one: the why its round opened with ([run-loop.md](run-loop.md) § The steps Pilot shows) |
| `step` | the code of the step the dispatch ran under, the active one, which `section` and `round` are read off: in `progress`, or for the fixes pass's wrap-up `fixes` in `close_out_progress`; the plugin's own |

Beside `entries`, the file holds `debrief`, the stage session's own account of the run, given at
the close-out and handed to Pilot with the entries, each less its `step`, and `figures`, the
loop's figures as `debrief.py input` printed them to that session, kept by `input` and handed with
them where Pilot takes them ([pilot.md](pilot.md) § The debrief). `/dev:run-slice` commits the file with the folder at the
close-out.

## bailout.json and exit codes

```json
{"reason": "<enum>", "phase": "<id|null>", "details": "…", "question": false, "document": "<path|null>", "attach": ["renders/P3/<name>.png"], "ts": "…"}
```

Deleted at the start of every run and every fixes pass, so its presence always means the last
of them bailed. `question` splits the two bail classes: `true` exits 4 (only the operator can
move it), `false` exits 3 (an error the orchestrator diagnoses). A question's `document` is the one the driver rendered before
it exited, `asks/<n>-<slug>.md` in the slice folder, for the stage to register
([run-loop.md](run-loop.md) § Protocol invariants); `null` for an error, or where the document
could not be written, which the log says. Its `attach` is the image files a code-writer's
`question` listed under `renders/P<id>/` and the driver kept (a regular file inside that phase's
folder with an image suffix; the rest is logged and dropped), for the stage to attach to the
document; `wait` prints each as an `attach:` line.

| Reason | Question? | Raised when |
|---|:-:|---|
| `operator_question` | ✓ | an executor or the doc-writer returned `question` |
| `run_action` | ✓ | an executor or the test agent returned `action`: a stop on an act outside the run, its document an `action` ([run-loop.md](run-loop.md) § The per-phase round) |
| `review_question` | ✓ | a slice review's verdict that the driver's rule sends to the operator: a finding that clears the bar at round 3 of its cycle or later, a `critical` at any round, from round 2 findings it cannot read, or funded findings it can append no fix phase for, naming no Target of the reviewed phases; its `phase` null, its document a decision between one further fix round, going on (`- proceed R<N> — <why>`) and the stop, and after a `critical` taking what it found out of the history (`- rewrite R<N> <ids> — <why>`), the review attached ([run-loop.md](run-loop.md) § After the last phase) |
| `red_question` | ✓ | a row of the full test run, of the gate before the push (a `lint`, a `build` and a shared repo's suite among them) or of a red build, red again after the red phase appended for it, or a suite's red at that gate that the test-fixer did not settle: its `phase` null, its document a decision per row between one (further) red phase, going on (`- accept <target> <verb> — <why>`, the bullet the details give) and the stop ([run-loop.md](run-loop.md) § After the last phase) |
| `delivery_hold` | ✓ | a check the project names before a push (`[delivery] before`) exited other than 0 on the range that push would carry: its `phase` null, its document a decision between clearing what holds it, accepting what it found, which the check itself reads, and the stop, with the end of the check's output; the resume runs the check again whatever was answered. On a check that the project's file no longer names, retiring it takes the place of accepting: the driver reads that answer, a person's alone, and does not run the check again ([run-loop.md](run-loop.md) § After the last phase, *Delivery*) |
| `delivery_red` | ✓ | the build of a commit the driver followed is red, and nobody made it the slice's, or its red phase left nothing to push in that repo and the same commit is red again: its `phase` null, its document a decision between building it again, one more phase and the stop; the resume follows the same commit again and has it built once more where it is still red, or runs the phase the plan gained (the same place). Or that build's fix is in another repo, beside commits that the plan's `## Push order` has go out after the red one: its document a decision between pushing that repo first, which the resume does, and the operator pushing the fix alone |
| `owed_hold` | ✓ | a live close-out entry owed before the push or the test phase was neither struck nor cleared when the slice was to go out: its `phase` null, its document an ask per entry under the entry's id, an `action` for one that is the operator's to do, else a decision between fixing it first (a criterion's: rewording it), going on and the stop, without the fix where an unpushed commit holds it, the close-out record attached ([run-loop.md](run-loop.md) § After the last phase, *The hold*) |
| `plan_doc` | ✓ | the plan doc is broken and no session could fix it on a nudge |
| `plan_unreadable` | – | `plan.md` cannot be read at all (the details give the OS error) |
| `generation_exhausted` | ✓ | a third follow-up generation of appended work is pending |
| `prerun_action` | ✓ | at startup, fresh or `--resume`, before the run's actions owed before it were all met: one whose check fails, struck or not, or one without a check the driver can run that nobody struck ([run-loop.md](run-loop.md) § Protocol invariants) |
| `missing_tools` | ✓ | a Target repo's manifest calls a `cexec <tool>` this environment does not run — at startup, fresh or `--resume`, or at a phase gate that meets it mid-run; the details name the tools and the `- use:` lines ([run-loop.md](run-loop.md) § Protocol invariants) |
| `missing_services` | ✓ | the host's own `.kubecoder/config.yaml` declares a service this environment does not run, at startup, fresh or `--resume` (another Target repo's are never read: a red gate there goes to its test-fixer and fix round, both told of them); the details name the services and the `services:` lines ([run-loop.md](run-loop.md) § Protocol invariants) |
| `service_oom_killed` | ✓ | a phase-gate, full-test-run, doc-gate or wrap-up-gate command went red while `kc env describe` says a service the pod runs was `OOMKilled` after the command began, or while cexec lost its tool container; no fix round is spent, and the details name each container, a service's memory limit and the `resources:` line ([run-loop.md](run-loop.md) § Protocol invariants) |
| `target_not_cloned` | – | a pending phase's `Target:` is a repo path the environment's `.kubecoder/config.yaml` declares and the pod has not cloned — the plan is fine, so no session is nudged; the details name each such phase and the fix: `kc env restart`, or a clone plus `kc project setup` ([run-loop.md](run-loop.md) § The plan is the queue) |
| `blocked` | – | an agent reported `blocked`, or a protocol failure after the nudge; or in the delivery, a push that did not reach origin in three tries, a `follow` command that could not tell twice how the push ended, either of them ended at the driver's three hours, commits that came in behind three deliveries in a row, or, in a project that runs no test phase, an origin the driver could not take in; or a `rewrite` ruling over a history nobody rewrote |
| `gate_red` | – | the gate stayed red through the gate-fix cap (three rounds, each a measurement, the test-fixer and, on its `issues`, an executor round), or at merge |
| `devlock_timeout` | – | the dev occupancy lease stayed held past the wait cap |
| `timeout` | – | a driver-run gate or sweep command exceeded its limit, or an agent session did with no usable verdict on disk |
| `unverified` | – | a criterion in `verification.json` was still without a verdict the driver accepts — `pass` or `fail` with a rationale and evidence, or `owed` with a rationale and `owed_after`, which one that waits for a push still to come does without — after the one nudge to the test round whose answer goes on to the push ([run-loop.md](run-loop.md) § After the last phase, the verdict check); or a criterion was still ruled `fail`, with no phase appended for it, after the one nudge to a test round that went on as clean |
| `unpushed` | – | a repo the slice touched was still behind `origin/<base>` after the test phase and its push nudges |
| `redaction` | – | a diff the driver hands an agent — a doc-phase or a slice-review diff file, or a gate test-fixer's range — could not be redacted (`tools/redact_secrets.py`): a manifest's Secret it cannot bound (JSON, flow style, a line that reads as `kind: Secret` but is not a block-style key, a comment included), a diff that does not match its blobs, or a blob it could not read; the details name the file, side and line, never a line of it. No agent is handed that diff |
| `plugin_version` | – | the installed plugin's version differs from the loop's own, at startup or before a dispatch, and the loop runs from an installed copy, not a `--plugin-dir` checkout; the details name the installed `tools/` path to relaunch from ([run-loop.md](run-loop.md) § Protocol invariants) |
| `protocol_failure` | – | a git command failed, an agent left uncommitted changes, the worktree was dirty at merge, a shared target's merge failed five times over, the primary repo is shared or `kc env describe` does not answer, a `CLAUDE.md` procedure-doc pointer is missing, `.aiworkflowrc` no longer loads where the driver re-reads `push.enabled`, a resume finds the steps after the phases begun on an older plugin (§ Resume and crash recovery), the refactor check cannot count at the split step (the file does not load, git refuses a glob of its `[refactor]` table, or the spec repo its `spec_paths` name is missing), or a `verification.json` item carries a key outside the schema |
| `rollout_failed` | ✓ | in the fixes pass, the rollout of a push failed or did not come: its document a decision between looking again, going on over it (`fixes --go-on`) and, with a repo still to be pushed, leaving the rest out ([run-loop.md](run-loop.md) § The fixes pass). In a run it is no stop: the test phase looks, and one that stays broken is the operator's in the close-out |
| `fixes_setup` | – | the fixes pass could not set up a repo it works in: one gone that is no clone of a `github:` target the plan names, a clone of one that failed, or a checkout of its base that failed; nothing was dispatched or carded, and the details give a line per repo with what fixes it ([run-loop.md](run-loop.md) § The fixes pass) |
| `lost_work` | – | a commit the driver recorded on a phase branch is not on it any more, and the branch is no rewrite of the phase's work onto its base (it does not carry the base's tip, or has no commit of its own over it), or a `pending` phase's branch carries commits the run has no record of |

Exit codes: **0** slice complete · **3** error bail · **4** operator question · **7** halted:
Pilot's halt file, met at a safe point, or a usage limit other than the session limit, which ended
a session, each with `state.json` current and the stop in `halts`; or the halt file at the start,
with nothing run or recorded ([run-loop.md](run-loop.md) § Protocol invariants) ·
**2** usage or precondition — a `state.json` that exists without `--resume`, a slice another
driver is already running (`run.lock` held, or the driver `state.json` records still live), a
missing/unparseable `plan.md` or missing
`verification.json`, a dirty tree at preflight, or a missing agent definition · **130**
interrupted · **1** unexpected error.

**The fixes pass stops with these too**, under the options it can carry out: `delivery_hold`,
`delivery_red`, `owed_hold`, `service_oom_killed`, `blocked` and `devlock_timeout`
([run-loop.md](run-loop.md) § The fixes pass, *Where it stops*).

**Detached.** `run … --detach`, what `/dev:run-slice` launches, puts the driver in a session of
its own, off any terminal, so no caller's cap on one command can kill it — the harness's
background cap is 2 h, and on 2026-09-30 it killed three runs mid-flight. It returns once the
driver holds `run.lock`, or with the driver's own refusal and exit 2; the run is unchanged, its
exit code on disk as `exit`. `run_loop.py wait <slice-dir> [--for S]` waits on it in the
foreground: by default a minute under the Bash tool's cap on a foreground call,
`BASH_MAX_TIMEOUT_MS`, which the host's settings put in the session's environment, and at most
3300 s; 540 s, inside the tool's own ten minutes, where no cap is set. Each return costs the
session a model call, so the call is as long as the cap lets it be. While the driver runs, a
`--for` under that default is refused with exit 2 and the `next:` wait to run instead: the full
wait or none. The stage's session waits
inside its turn, since a turn's end is the work item's ([pilot.md](pilot.md) § A turn's end is
the run's end). It is a signal, not a report, and answers **0** the run ended (`ended: exit
<n>`, then for a halt where it stopped, `halted: before P3`, and at a usage limit its reset and
notice too, `halted: in the [P4] [code-writer] session — the account's usage limit, resets
2026-12-10T11:00+01:00: You've hit your weekly limit · resets 11am (Europe/Amsterdam)`, for a bail
its `reason:`, the `document:` to register
where there is one, and the `bailout:` file), **5** still running (`running`, with the active step
and the time in it where the state names them, `running: P4 code, 12m`, and the `next:` wait to
re-arm with nothing read) or **6** `gone`, with no `exit` recorded (and the `next:`
relaunch). Every `next:` that names a wait is followed by a `timeout:` line, the milliseconds the
session's Bash call for it takes. A fixes pass's lines are its own ([run-loop.md](run-loop.md) §
The fixes pass). Liveness is the `flock`, or, on the driver's own host, the pid `state.json`'s
`driver` records (§ Resume and crash recovery). `run_loop.py stop <slice-dir>`
sends the driver SIGINT: the 130 path, as Ctrl-C. While it waits, `wait` publishes the run's
`progress` to Pilot, or, on a fixes pass, the close-out continuation's `close_out_progress`; the
detached launcher publishes it once first, before it hands back ([pilot.md](pilot.md) § The
progress).

## Resume and crash recovery

`run_loop.py run <slice-dir> --resume` continues from `state.json`: stamped phases are skipped
(the plan is re-parsed, so phases appended since the bail are picked up), the in-flight phase
restarts from its last clean stage, a stop on the slice review's question takes up the answer
without reviewing again, a stop on a red's question appends the further red phase the answer funds
or goes on over the row it accepts, a round of Delivery that stands open goes on at the push it had
not followed to its end — a fix phase or a red phase whose section the run died before
appending is appended then — a stop on what the report owes reads it again, and a bail from the
wrap-up or a stage after it re-enters that stage
rather than making the full test run and the review again — read off `run_phase`, which the bail leaves
where it was (before 0.9.28 it overwrote it, and slice 209 paid a second full test phase for
that). Resume skips preflight entirely — the caller owns the state it resumes into.

When a run dies mid-agent (host restart, quota stop, Ctrl-C) or a usage limit halts it there, the `in_flight` record — phase,
role, round, verdict path, session id, start time, the phases the `plan` then had, and the model,
effort and kind its history row will carry, with the record of an interrupted round it was dispatched
ahead of as `behind`, and `aside`, what the resume put aside before it — lets `--resume` **reattach**: the
interrupted session is resumed with a recovery prompt
instead of a fresh dispatch — one that says the interruption came from outside and is no outcome
of its own: Ansible 034's doc-writer, reattached after a kill, read its cut transcript as one and
handed back `blocked` within 18 seconds. It names each phase the plan has gained since the session was
dispatched, which a test agent would else find missing and append once more. The record stays until the
round is taken up again or dropped on purpose, over any number of stops: a resume that is stopped
before it gets there, by a missing tool, an updated plugin or a wait for the lease, leaves it to the
next. The session id is in the record from the turn's first seconds: the
driver polls `kc session status` while the send runs rather than reading it after, because a
send that hangs once the turn has ended never returns (slice 222's test agent) —
the same read logs the id and the transcript path. A reattached round keeps the round number its
interrupted dispatch ran under — executor, gate-fix, slice review and test rounds alike — so caps do
not re-fire, counters do not double-advance, and the verdict path the resume computes is the one
the record names. The resume reads that file before it dispatches anything: a valid verdict
there was written by the interrupted round (every dispatch unlinks the file first), so the round
is complete — counted from the file under the record's session id, with no duration on its row
and no session resumed or spawned. Slice 222 spent a second full test phase on a `clean` verdict
already on disk.

**The slice review, the doc phase and the test round a stop interrupted are finished before the plan
is read for a phase to run.** Where the round has a session to go back to, or its verdict is on disk,
it is ruled on first, as if nothing had stopped it, and docs whose writer was over are landed. What
the plan gained, over the stop or by that verdict, runs then, and the steps behind it again: a review
of its own, a run of the docs, a fresh test round. Were the phase first, the session would be taken
up again over work it never saw, and that work would count as reviewed or tested. A test round takes
the lease first, as any does. A round with neither a session nor a verdict is dispatched afresh when
the run gets to it, behind such a phase. Of a doc-writer's, nothing on the doc branch is kept: it is
cut anew then, and the resume first puts the primary repo back on its base and clears what the round
left uncommitted, there and in the siblings, which that phase would else commit. One whose history row says
that it was `done` when the driver was killed is not made again: its pages land.

**The answer to a slice review's question is carried out before all of these**, and before a phase that
the operator added with it: that phase gets a review of its own then, and the driver's own rebase at its
start passes for no rewrite of the history.

**A run that an older plugin took past its coding phases is not resumed here** (`tools/run_tail.py`).
Before the tail redesign the docs and the wrap-up came after the push and a completion consult before the test
phase, so the same records mean something else: `run_phase: docs` was a slice that is out, and is one
of which nothing was pushed. A state translated from the one to the other would be a guess. So a run
marks its state with `tail: 2` before its first step after the phases, and a resume that finds such a
step on record and no mark bails `protocol_failure`: a full test run, a slice review, a consult, a test
round, a run of the docs, a wrap-up, or the list for Pilot with one of them begun, each alone, since a
run stops between two writes.
- It stops before it looks at anything. No repo is touched and what the state had on record stands, the
  interrupted session among it, so the older plugin takes the run up as if this stop had not been.
- The bail names the plugin that ran the last round and says how the run is finished: with a copy of that
  plugin beside the installed one, or by hand where the project has a `[delivery]` table, which that plugin
  cannot read. It is never installed again for it, since the plugin home is one for every run.
- A run whose old tail appended a phase and codes it now is past its coding all the same, by what it has
  on record. One in the phases that refactoring appended is not: that step is what it was.
- A run still in its coding phases is resumed as any, and takes the steps after them here. So is the
  fixes pass over a run that an older plugin finished.

**What came in over a stop is told in one place, before anything runs** (`tools/over_a_stop.py`). A run
stands stopped for hours, each repo on the branch it had, and people work there. So a driver takes down how
it leaves each repo as it ends (`stood`), at a bail, an interrupt and a halt alike, and the first work of the
next one is to hold what it finds against that. After it each session, gate and install finds the repo as the
run left it.
- **An edit** is put aside (`tools/put_aside.py`), into the slice folder's `set-aside/`: a patch `git apply`
  takes, and copies of the new files. What the stopped session had left uncommitted stays for that session,
  and the edit alone goes. No later writer is told of it.
- **A commit** stays where it was made, and goes out with the slice. It is no part of a test-fixer's round
  that was open: the round is counted from behind it, where its session had committed nothing yet.
- **A commit on a detached head**, which no branch has, gets one, `aside/<slice>-stop`.
- **Another branch that is checked out** is somebody's own: the one the driver left checked out is again,
  and theirs stays as it is.
- **A base that somebody rewrote** has the driver's record of the slice's commits follow, with a ruling for
  it or without. Where the branch of a phase, a wrap-up or docs under way still holds a commit that they took
  off that base, the run stops (`blocked`) until the branch is taken along: its merge would bring it back.
- **After a driver that was killed nobody can tell** a session's half-done work from an edit. All of it is
  put aside, and the session that is taken up again is told where, since it knows its own.
- A phase's own branch is looked at for an edit alone, and not after a kill: what a dead round left there
  goes into the phase's `set-aside/` and its next writer is told of it, and a commit there is the phase's. A
  shared repo is passed over, whose tree and base are every session's.

**What a round is taken back for, and what it is not known to have made, is put aside too.** The wrap-up
starts over from its base, as the fixes pass does before its delivery, and a test-fixer's commits are taken
back. Before a branch is deleted, a base reset or a tree cleaned for that, the driver holds what is there
against what its own round is known to have left, which it reads as the round ends.
- **Commits** keep a branch, `aside/<slice>-<step>`, which nothing of the run's deletes. Where the
  round had committed nothing on the branch, one made there by hand is taken into the base instead, if
  that fast-forwards, and goes out with the slice; but on the branch of a fixes pass that starts over,
  which pushes its own alone. Once the pass is in its delivery, what is on that branch is the pass's.
- The log names each, and one event of the close-out report says what was put aside, from which repo
  and where it is. It comes to the operator, who alone knows whether it is theirs. A commit the wrap-up
  is taken off a base with is named in the event that it was left out.

**No run works in a checkout that stands on another run's branch.** A slice's fixes pass takes its branch in
the same checkouts, and stands on it while a test-fixer's round is open. A run stops there (`blocked`) at its
start, at a resume, before a phase and as often as its steps go round, with whose turn it is.

**A question nobody was asked is asked by the resume.** Where a driver was killed or interrupted with one on
record, in `bailouts`, before an exit 4 put it, the next start writes it to `bailout.json` again and exits 4
with it: a resume would else take the plan as it stands for the answer. It is `untold` until an exit 4 puts it,
over any number of starts that end before they come to it. One of the fixes pass's is marked the same at its
next start, so that a red build is asked about once more and not built again.

Some sessions are deliberately never reattached: **timed-out sessions**, whose `in_flight` record is cleared as soon as
the timeout fires — a stuck agent is a problem to surface, not to continue; **a phase gate's
test-fixer**, whose round is measured and dispatched afresh; and **the wrap-up**, in either of its
dispatches, whose stage starts again, unless its gates were green already.

A timeout reads the verdict file before it bails, though. Every dispatch unlinks that file first,
so one present when the timeout fires was written by this round: the agent finished its work,
committed it, and the turn wedged afterwards. The driver takes that verdict and counts the round
normally rather than discarding work already on disk — and because the verdict is the last step of
every role's protocol, a salvaged round is a complete one. The bail fires only when the verdict is
missing or unparseable. A session that ends with a non-zero exit — its send killed, the worker
interrupted — is read the same way: a valid verdict on disk counts whatever the exit code, and
only an invalid or missing one is the protocol failure. The commit nudge reads it the same way:
a round the driver had ruled `blocked` for a missing verdict is repaired — the history row and
the outcome the loop acts on — when the nudge that cleaned the tree also left a valid verdict
behind. The devlock is in-process (`flock`), so a crash releases it by construction.

**One driver per slice folder.** The run holds a `flock` on `<slice>/run.lock` from start to exit,
and a second driver on the same folder exits 2 naming the holder from the lock's note — its
KubeCoder environment, host, pid, start time and heartbeat — rather than joining in. The folder is
on the spec repo — the mount every environment shares — while the code repo each driver branches
is its own: two drivers therefore write one `log.txt`, one `state.json` and one `phases/**` while
working two different checkouts, and the second finds no phase branch where the record says work
is committed. Held in-process, so a driver that dies releases it and a `--resume` walks straight
in. A clean exit empties the holder note, so a note on a free lock is a driver that died: the
`--resume` that takes the lock logs it as killed from outside before writing its own. The file
stays, untracked, until close-out: `close_slice.py` deletes it from the folder it moves to
`slices/completed/`, and preflight's sync passes an untracked one over
([preflight.md](preflight.md) § Notes on the sync). The driver that takes the lock adds
`/slices/**/run.lock` to the spec repo's `info/exclude`, local to the checkout every session
there shares and to its worktrees, so a sweep's `git add -A` never tracks a lock and no pull or
stash puts one back. While it
holds the lock, a thread of the driver's rewrites the note's `heartbeat:` every 60 s through the
lock's own fd — in the note only, never in `state.json`, which the main thread alone writes. The
environments share the mount, so the flock reaches across them, but not their process tables:
`ps` in one pod cannot see a driver in another, and the note says which environment to look in.
The plan loop holds `plan.lock` the same way ([plan-loop.md](plan-loop.md)).

**The lock alone is not the test.** A run.lock put back under a live driver — a checkout, a pull
or a stash rewriting the file — is a new file the driver does not hold, and reads free: on
2026-12-03 two slices' sessions resumed a second driver that way, and one phase merged on the
second reviewer's signoff while the first held a blocking defect (AIWF-281). So a `run`, a
`--resume` and a fixes pass that take the lock read `state.json`'s `driver` before anything else,
and refuse with exit 2, naming the record and what they found, while it lives: on this host, a
process with its pid that is no zombie and started no later than its `started` (30 s slack), a
later one being a pid reused since. `wait` counts such a driver as running and `status` names it.
A driver recorded on another host is not checked — its pod's process table is not this one's,
and the flock alone speaks for it there.

**A phase's branch is reconciled against its record** before the driver resets or recreates it, and
again after every executor round. The commit the driver recorded on that branch — the gate's last
green (`gate_green_commit`) — must still be on it. Where one is not, the base branch decides first:
carrying it means the merge landed and the run died before the record caught up, so the resume
stamps the phase, with the range that was on record as `landing` before the merge, and moves on. Then the branch: one that carries the base's tip and has commits of
its own over it was rewritten onto its base — a writer's or a test-fixer's rebase onto a moved
base, on a ruling or on its own, or a reshaping of its commits — and the record follows it. The
gate's green is cleared, so the gate re-runs before the merge, and the slice review reads the
phase's whole landed range as it reads every phase's: the bar the driver's own rebase meets.
Before 0.10.150 such a branch bailed `lost_work`, and the two remedies the bail offered were
lossy. Anything else means the work is gone, and the run bails `lost_work` rather than rebuilding
the branch from base and spending a round redoing a commit it cannot account for: a branch that
does not carry the base's tip, and one reset back to its base, with no commit of its own. A `pending` phase whose branch exists
with commits the base has not got bails the same way — the `git branch -D` that would otherwise
clear the name takes them with it. Rounds spent before the first green gate are the one gap:
they leave no commit on the record to check. A base that moved under an unshared target's branch
by merge time is the one case the driver rewrites the record itself (a shared target merges
instead, [run-loop.md](run-loop.md) § The plan is the queue): the branch is rebased onto it, the phase's
diff proven identical before and after, and the gate's green cleared so it re-runs. When that rebase does not apply cleanly, or changes the
phase's diff, the driver bails `blocked` and hands the rebase to the operator, marking the phase
`rebase_requested`. A hand rebase leaves the recorded commit on neither branch nor base, the
`lost_work` shape, so the mark is what tells the resume the rewrite was asked for: a branch that
now carries the base's tip has the gate's green cleared the same way (the gate re-runs), and a
branch that does not yet carry it bails `blocked` again with the same request. Without the mark,
the branch is taken or refused as any rewrite is, above.
