# The run loop's run record — state, bail-outs, and resume

What `${CLAUDE_PLUGIN_ROOT}/tools/run_loop.py` writes down, and how a run picks up where it stopped. A
`/dev:run-slice` session decides by this alone: the driver's stream never reaches it, so the exit code,
`state.json` and `bailout.json` are the whole interface. What the loop does while nothing stops it, and why,
is [run-loop.md](run-loop.md). The keys of `state.json`, and the files beside it in the slice folder, are
[state-json.md](state-json.md).

## The run records

What both loops keep of a run, as it goes, for a reader of every slice on the home at once: the
analysis dashboard's labeller, which its collector runs over the home's `~/.claude/plugins`, and
whose reading of these records is [labeller-rules.md](labeller-rules.md) § Work Units. They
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
| `…/gates/<role>_<n>.json` | the `doc-gate`, `delivery-gate` and `wrap-up-gate` runs, and an older run's `fixes-doc-gate` and `fixes-gate`, as a phase's gate, with `test_counts` over every test it ran |
| `…/sweeps/r<n>.json` | every full test run that was made, the record `gate_sweep` holds of the last |
| `projects/<repo>.json` | a project's file-class rules: `{"repo", "file_classes", "updated_at", "plugin_version"}`, its `.aiworkflowrc`'s `[[file_classes]]` in their order ([project-contract.md](project-contract.md) § File classes), `[]` where it states none; written whole by both loops at their start, so a removed rule reaches the labeller. `<repo>` is the project repository's name, as `<spec-repo>` is the spec repo's |
| `groups/<SpecRepo>.toml` | the history's groups: the seed's copy of the prototype's `adopted/*.toml` |

- **The keys.** `<spec-repo>` is the spec repo's name, the last component of its `origin`
  remote (else the checkout's directory name), and `<NNN_slug>` the slice folder's, which stays
  the same as the folder moves between `backlog/`, `active/` and `completed/`.
- **Whole files.** Every file is written to a temp file beside it and renamed into place, so a
  reader never sees half of one; a numbered record never replaces another.
- **`slice.json`.** `{"slice", "card", "title", "plan": {"phases", "acceptance_criteria"},
  "close_out": {"entries", "fixed", "carded", "closed"}, "updated_at", "plugin_version"}`, and the
  seed's two findings keys and `filing_commit` below; a key only where its fact is known. Every writer reads
  the file,
  puts its own keys over it, keeps the rest, and writes it whole. `card` is the `issue:` line of
  `slice.md`'s front matter as given and unchecked, null where it has none; `title` the text of
  its first `# ` heading. Both loops write them at their start; `plan` the plan loop at its clean
  end — `phases` as `parse_plan` counts plan.md's, `acceptance_criteria` the items of
  `verification.json` — and the run loop at its start where no plan loop wrote it, less the
  phases the run appended (`appended_phases`, `refactor`'s); `close_out` `close_out.py close`, once the
  report
  is closed.
- **The close-out's fates.** Every entry has one, the first that holds: **carded** where its
  strike hands it on, its reason opening `folded into` (a fold into another slice) or `deferred
  to` (Pilot's `deferred`); **fixed** where its strike names a commit, a change landed for it —
  the wrap-up's, the fixes pass's (`rule --commit` puts the commit on the strike)
  or a ruling carried out in a commit; **carded** where the ruling's `did`, or the strike's reason,
  holds the word card and a card id (`carded as P-12`), as the continuation records a filed card, or
  the link of a Pilot project (`started as the Pilot project https://…`), as it records one it started;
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
  [labeller-rules.md](labeller-rules.md) § Work Units). A fact the folder does not hold is left out, never
  guessed. It never replaces a record that is there, so a second run adds only what the first
  could not see — and `filing_commit`, alone, to a `slice.json` that has none. It runs in an environment
  holding the spec repos,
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
gate's red's (`GATE_FIXER_PROMPT`) and a full test run's or Delivery's red's (`SWEEP_FIXER_PROMPT`), never
in
`test-fixer.md`: Acceptance and the doc phase dispatch the test-fixer as a sub-agent, and a role's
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
| `passed` | a full test run's result: `true` green, `false` red, left out where nothing in it ran |
| `why` | on the first entry of a step that carries one: the why its round opened with ([run-loop.md](run-loop.md) § The steps Pilot shows) |
| `step` | the code of the step the dispatch ran under, the active one, which `section` and `round` are read off: in `progress`, or for the fixes pass's sessions in `close_out_progress`; the plugin's own |

Beside `entries`, the file holds `debrief`, the stage session's own account of the run, given at
the close-out and handed to Pilot with the entries, each less its `step`, and `figures`, the
loop's figures as `debrief.py input` printed them to that session, kept by `input` and handed with
them where Pilot takes them ([pilot.md](pilot.md) § The debrief). `/dev:run-slice` commits the file with the
folder at the
close-out.

## bailout.json and exit codes

```json
{"reason": "<enum>", "phase": "<id|null>", "details": "…", "question": false, "document": "<path|null>", "attach": ["renders/P3/<name>.png"], "ts": "…"}
```

Deleted as a run or a fixes pass starts, so its presence means the last of them bailed. `question` splits
the two bail classes: `true` exits 4 (only the operator can move it), `false` exits 3 (an error the
orchestrator diagnoses). A question's `document` is the one the driver rendered before it exited,
`asks/<n>-<slug>.md` in the slice folder, for the stage to register; null for an error, or where it could
not be written, which the log says. `attach` is what goes with it, a line of `wait`'s each: the images a
code-writer's `question` listed under `renders/P<id>/` and the driver kept (a regular file inside that
phase's folder with an image suffix; the rest is logged and dropped), the slice review, or the close-out
record.

The section that a row names says what the answers do. The `details` say what
the stop is on and what puts it right.

| Reason | Question? | Raised when |
|---|:-:|---|
| `operator_question` | ✓ | a code-writer or the doc-writer returned `question` |
| `run_action` | ✓ | a code-writer or the test agent returned `action`: an act outside the run ([run-phase.md](run-phase.md) § The per-phase round) |
| `review_question` | ✓ | the driver's rule sends a slice review's verdict to the operator: a finding that clears the bar at round 3 of its cycle or later, a `critical` at any round, from round 2 findings it cannot read, or funded findings that name no Target of the reviewed phases ([run-tail.md](run-tail.md) § Slice review) |
| `red_question` | ✓ | a row of the full test run, of the gate before the push or of a red build is red again after the red phase appended for it, or a suite's red at that gate is not settled by the test-fixer ([run-tail.md](run-tail.md) § A red full test run, [run-delivery.md](run-delivery.md) § Delivery). The details give the bullet that goes on over it |
| `delivery_hold` | ✓ | a check the project names before a push exited other than 0 on the range that push would carry. The resume runs it again whatever was answered, but for a person's `Retire it` ([run-delivery.md](run-delivery.md) § Delivery) |
| `delivery_red` | ✓ | the build of a commit the driver followed is red, and nobody made it the slice's, or its red phase left nothing to push in that repo and it is red again; or its fix is in another repo, beside commits that the plan's `## Push order` has go out after the red one ([run-delivery.md](run-delivery.md) § Delivery) |
| `owed_hold` | ✓ | a live close-out entry owed before the push or Acceptance is neither struck nor cleared as the slice is to go out. The resume reads the report again ([run-delivery.md](run-delivery.md) § Delivery) |
| `another_run` | ✓ | a push of this slice's would take out commits that another run left on the same base, one that is not over or whose plan holds that repo. A person's `Let them out` lets them go, and the resume looks again ([run-delivery.md](run-delivery.md) § Delivery) |
| `push_ask` | ✓ | the launch had no grant for a push that deploys, and a repo is to go out that the operator was not asked about. The resume names it with `--ask-push`, or the plan holds it ([run-delivery.md](run-delivery.md) § Delivery). In the fixes pass its command names it, or leaves the fixes out ([run-delivery.md](run-delivery.md) § The fixes pass) |
| `plan_doc` | ✓ | the plan doc is broken and no session could fix it on a nudge |
| `plan_unreadable` | – | `plan.md` cannot be read at all (the details give the OS error) |
| `generation_exhausted` | ✓ | a third follow-up generation of appended work is pending ([run-delivery.md](run-delivery.md) § The generation bar) |
| `prerun_action` | ✓ | at a start, before the actions owed before the run were all met: one whose check fails, struck or not, or one without a check the driver can run that nobody struck ([run-loop.md](run-loop.md) § Protocol invariants) |
| `missing_tools` | ✓ | a Target repo's manifest calls a `cexec <tool>` this environment does not run, at a start or at a phase gate that meets it ([run-loop.md](run-loop.md) § Protocol invariants) |
| `missing_services` | ✓ | the host's own `.kubecoder/config.yaml` declares a service this environment does not run, at a start ([run-loop.md](run-loop.md) § Protocol invariants) |
| `service_oom_killed` | ✓ | a command of any gate or of a full test run went red while `kc env describe` says a service the pod runs was `OOMKilled` since it began, or while cexec lost its tool container. No fix round is spent ([run-loop.md](run-loop.md) § Protocol invariants) |
| `rollout_failed` | ✓ | in the fixes pass alone, the rollout of a push failed or did not come ([run-delivery.md](run-delivery.md) § The fixes pass) |
| `fixes_setup` | – | a repo the fixes pass works in is gone or cannot be set up, with nothing carded ([run-delivery.md](run-delivery.md) § The fixes pass) |
| `target_not_cloned` | – | a pending phase's `Target:` is a repo path the environment's `.kubecoder/config.yaml` declares and the pod has not cloned ([run-loop.md](run-loop.md) § The plan is the queue) |
| `blocked` | – | an agent reported `blocked`, or its protocol failed after the nudge; a merge or a rebase conflicts; a checkout stands on another run's branch, or off the one the run needs; a repo stands on no branch that can be its base; a base was rewritten while a branch under way holds what was taken off it, or so that nobody can tell where a test-fixer's open round began; a `rewrite` ruling stands over a history nobody rewrote, or names an id the review did not find. In Delivery: a push that did not reach origin in three tries, a `follow` command that could not tell twice how the push ended, either of them ended at the driver's three hours, commits that came in behind three deliveries in a row, commits, or a branch, that somebody took off origin and that the push would put back, an `aiworkflow-checks.json` that does not read, or with `test_phase` off an origin the driver could not take in |
| `gate_red` | – | the gate stayed red through the gate-fix cap (three rounds, each a measurement, the test-fixer and, on its `issues`, a writer's round), or is red at the merge |
| `devlock_timeout` | – | the dev occupancy lease stayed held past the wait cap |
| `timeout` | – | a command of a phase's gate, of a full test run or of the gate before the push exceeded its limit, or an agent session did with no usable verdict on disk |
| `unverified` | – | after the one nudge a criterion in `verification.json` still has no verdict the driver accepts, or is still ruled `fail` with no phase appended for it ([run-delivery.md](run-delivery.md) § Acceptance) |
| `unpushed` | – | where the acceptance session delivers, `origin/<base>` still lacks commits of a repo of the slice's after the push check's nudges ([run-delivery.md](run-delivery.md) § Acceptance) |
| `redaction` | – | a diff the driver hands an agent could not be redacted (`tools/redact_secrets.py`): a manifest's Secret it cannot bound (JSON, flow style, a line that reads as `kind: Secret` but is not a block-style key, a comment included), a diff that does not match its blobs, or a blob it could not read. The details name the file, side and line, never a line of it. No agent is handed that diff |
| `plugin_version` | – | the installed plugin's version differs from the loop's own, at a start or before a dispatch, and the loop could not go on from it by itself ([run-loop.md](run-loop.md) § Protocol invariants) |
| `protocol_failure` | – | a git command failed; an agent left uncommitted changes, or work on another branch; the worktree was dirty at a merge; a shared target's merge failed five times over; the primary repo is shared, or `kc env describe` does not answer; a `CLAUDE.md` procedure-doc pointer is missing; `.aiworkflowrc` no longer loads; the refactor check cannot count; a `verification.json` item carries a key outside the schema; the close-out store or `verification.json` does not read where the run goes by it; or a resume finds a tail that an older plugin began |
| `lost_work` | – | a commit the driver recorded on a phase branch is not on it any more, and the branch is no rewrite of the phase's work onto its base, or a `pending` phase's branch carries commits the run has no record of ([below](#a-phases-branch-held-against-its-record)) |

Exit codes: **0** slice complete · **3** error bail · **4** operator question · **7** halted: Pilot's halt
file, met at a safe point, or a usage limit other than the session limit, which ended a session, each with
`state.json` current and the stop in `halts`; or the halt file at the start, with nothing run or recorded ·
**2** usage or precondition: a `state.json` that exists without `--resume`, a run resumed over its stopped
fixes pass, a slice another driver is running, a missing or unparseable `plan.md`, a missing
`verification.json`, a dirty tree at preflight, a missing agent definition · **130** interrupted · **1**
unexpected error. The fixes pass has the same ones, and [run-delivery.md](run-delivery.md) § The fixes pass
says which stops are its own.

**Detached.** `run … --detach`, what `/dev:run-slice` launches, puts the driver in a session of its own, off
any terminal, so no caller's cap on one command can kill it: the harness's background cap is 2 h, and on
2026-09-30 it killed three runs mid-flight. It returns once the driver holds `run.lock`, or with the
driver's own refusal and exit 2. It publishes the run's steps once before that, and `wait` from then on.

**`run_loop.py wait <slice-dir> [--for S]`** waits on the driver in the foreground, inside the session's
turn, since a turn's end is the work item's ([pilot.md](pilot.md) § A turn's end is the run's end). By
default it waits a minute under the Bash tool's cap on a foreground call, `BASH_MAX_TIMEOUT_MS`, which the
host's settings put in the session's environment, and at most 3300 s; 540 s, inside the tool's own ten
minutes, where no cap is set. Each return costs the session a model call, so the call is as long as the cap
lets it be, and while the driver runs a `--for` under that default is refused with exit 2 and the `next:`
wait to run instead: the full wait or none. What it answers is a signal, not a report:

- **0**, the run ended: `ended: exit <n>`. For a halt then where it stopped, `halted: before P3`, and at a
  usage limit its reset and notice too, `halted: in the [P4] [code-writer] session — the account's usage
  limit, resets 2026-12-10T11:00+01:00: You've hit your weekly limit · resets 11am (Europe/Amsterdam)`. For
  a bail its `reason:`, the `document:` to register where there is one, its `attach:` lines, and the
  `bailout:` file.
- **5**, still running: `running`, with the active step and the time in it where the state names them,
  `running: P4 code, 12m`, and the `next:` wait to re-arm with nothing read.
- **6**, no `exit` recorded: `gone`, and the `next:` relaunch.

Every `next:` names the installed plugin's script where that is newer, since the loop goes on from that one
([run-loop.md](run-loop.md) § Protocol invariants). One that names a wait is followed by a `timeout:` line,
the milliseconds the session's Bash call for it takes. A fixes pass's lines are its own
([run-delivery.md](run-delivery.md) § The fixes pass).
**`run_loop.py stop <slice-dir>`** sends the driver SIGINT, as Ctrl-C: the 130 path.

## Resume and crash recovery

`run_loop.py run <slice-dir> --resume` goes on from `state.json`. It runs no preflight: the caller owns the
state it resumes into. Each step is taken up by its own record. `run_phase` says one thing beside: a run
that stopped after its slice review makes neither the full test run nor the review again, but for a phase
that no review has read (before 0.9.28 the bail overwrote it, and slice 209 paid a second full test phase
for that).

A bail leaves each code repo on its base, but for one with uncommitted work or on a branch the run did not
make. An interrupt, a halt, a kill and a newer plugin's driver that takes over leave everything as it stood,
since a session may be gone back to.

### What a start does first

In this order:

1. **The lock**, and the driver that `state.json` records ([below](#one-driver-per-slice-folder)): exit 2.
   Then Pilot's halt file: exit 7, nothing recorded. Then a fixes pass that stands stopped, which its own
   command takes up: exit 2.
2. **The record becomes this driver's.** The log says where the one before left no `exit`. `exit` is
   cleared, `driver` written, the active step's clock runs on from what it banked, and `bailout.json` is
   deleted. The commits of an acceptance round whose verdict nobody had read are taken from it.
3. **What a killed driver left running is ended**: a command of the project's, since a wrapper would push on
   its own, which a start that the halt file refuses ends too; and a rebase or merge of the driver's own
   (`taking`), which is aborted. An edit in that tree is somebody's, since the driver rebases a clean one,
   and is put aside first.
4. **A tail that an older plugin began** stops the run (below).
5. **A question nobody was asked is asked.** Where a driver was killed or interrupted with one on record, in
   `bailouts`, before an exit 4 put it, this start writes it to `bailout.json` again and exits 4 with it: a
   resume would else take the plan as it stands for the answer. It is `untold` until an exit 4 puts it, over
   any number of starts that end before they come to it. One of the fixes pass's is marked the same at its
   next start, so that a red build is asked about once more and not built again.
6. **A newer installed plugin's driver takes over**, and begins this list anew. Then **what refuses a
   start**: a plugin version it cannot go on from, an action owed before the run, a checkout on another run's
   branch.
7. **What came in over the stop** is told from the run's own (below). Then the tools and services are
   checked, and the installs run.
8. **What the stop cut short after the phases is finished**, before the plan is read for a phase to run:
   were the phase first, a session would be taken up again over work it never saw, and that work would count
   as reviewed or tested. In turn a test-fixer's open round on a red of the full test run or of Delivery's;
   the wrap-up; the answer to a slice review's question, so that a phase the operator added with it gets a
   review of its own, and the driver's own rebase at its start passes for no rewrite of the history; and
   else the slice review, the docs or the acceptance round, where it has a session to go back to, its
   verdict is on disk, or the docs' writer was over. An acceptance round takes the lease first, as any does.
9. **The loop.** The plan is parsed again, so phases appended since run. Stamped ones are skipped, and one
   under way goes on from its last clean stage. What merged since the last review, docs or acceptance round
   has a new one of each.

### The steps after the phases

What a resume finds of each, and does with it. A split phase, a red phase or a fix phase on record that is
not `appended` gets its section.

- **Refactoring.** `refactor` is there: the first count is not taken again, the second only where `left` is
  null, and no finding is entered twice.
- **Full test run.** One that Pilot's halt stopped is `sweep_halted`, and goes on with the rows it has. One
  that any other stop cut short has no record, and is made under the next number, with the greens that stand
  ([run-tail.md](run-tail.md) § Full test run). A test-fixer's round with no `as` goes on under its number;
  one that never had a session starts from the base as it stands, so that a commit made there by hand is no
  part of what is taken back; and one whose history row says that it was over is ruled on alone. A red it
  finds to be a phase's goes on record at once, since the next run would not know what it measured.
  `red_question`: the answer's further phase is appended, or the run goes on over the row a ruling accepts.
- **Slice review.** An interrupted one goes back to its session, or its verdict is taken. `question`: the
  answer is carried out without reviewing again.
- **Wrap-up**, with no `outcome` yet. `green`, it lands. Any other is undone, its branches deleted and what
  it wrote in the store and `verification.json` taken back, and starts over when the run gets there. Where
  one of the two files does not read, as after a hand edit with one comma too many, the resume stops first
  and changes nothing in it.
- **Doc phase.** At `writer` the round goes on in its session, or its verdict is taken; one whose history
  row says that it was `done` is not made again, and its pages land. With neither, the doc branch is cut anew
  and the primary repo goes back on its base. What is uncommitted there and in the repos it `watched` is put
  aside, since a phase that runs first would commit it. At `landing` each repo, and the branch it `ended_on`,
  is looked at again, and the docs land with no second writer. With the phase switched off over the stop, docs
  whose writer was over land, and those of a writer that was cut short are put aside, since none will write
  them again.
- **Delivery.** An open round goes on, unless a phase merged since, which closes it as `back`. The answer to
  a red's question comes before anything runs. A gate's green stands on its tree and a check's pass on its
  range. Origin is asked whether a push went out, and one that did is not made again. A build whose end is
  not known is followed again on the same commit. After a round that ended `rollout_failed` and is not
  `tested`, Acceptance is next, but for a repo that holds an answer to it.
- **Acceptance.** An interrupted round goes back to its session, or its verdict is taken. Any other is
  dispatched afresh.

### A round that a stop cut short

When a run dies mid-agent (host restart, quota stop, Ctrl-C) or a usage limit halts it there, `in_flight`
lets the resume **reattach**.

- **The verdict file is read first.** Every dispatch unlinks it, so a valid one was written by the
  interrupted round, and the round is complete: counted from the file under the record's session id, with no
  duration on its row and no session resumed or spawned. Slice 222 spent a second full test phase on a
  `clean` verdict already on disk.
- **Else the session is resumed**, with a recovery prompt that says the interruption came from outside and
  is no outcome of its own: Ansible 034's doc-writer, reattached after a kill, read its cut transcript as
  one and handed back `blocked` within 18 seconds. It names each phase the plan has gained since the
  dispatch, which a `test-agent` would else find missing and append once more, and what was put aside of its
  tree.
- **The round keeps its number**, whatever its role, so caps do not re-fire, counters do not double-advance,
  and the verdict path the resume computes is the one the record names.
- **The record stays until the round is taken up again or dropped on purpose**, over any number of stops: a
  resume that is stopped before it gets there, by a missing tool, an updated plugin or a wait for the lease,
  leaves it to the next.
- **The session id is in it from the turn's first seconds**: the driver polls `kc session status` while the
  send runs rather than reading it after, because a send that hangs once the turn has ended never returns
  (slice 222's test agent). The same read logs the id and the transcript path.
- **Never reattached** are a session that timed out, whose record is cleared as the timeout fires, since a
  stuck agent is a problem to surface, not to continue; a phase gate's test-fixer, whose gate runs
  again first, and who is then dispatched afresh ([run-phase.md](run-phase.md) § The per-phase round); and
  the wrap-up, in either of its dispatches, whose stage starts over unless its
  gates were green already.

**A valid verdict on disk counts, whatever ended the session**, since it is the last step of every role's
protocol: a timeout, where the agent finished its work, committed it, and the turn wedged afterwards; a
non-zero exit, the send killed or the worker interrupted; and a commit nudge, which repairs a round ruled
`blocked` for a missing verdict, its history row and the outcome the loop acts on, where it also left a
valid one. Only a missing or invalid verdict is the timeout's bail or the protocol failure.

### What came in over a stop

A run stands stopped for hours, each repo on the branch it had, and people work there. So a driver takes
down how it leaves each repo as it ends (`stood`), at a bail, an interrupt and a halt alike, and the next
one holds what it finds against that (`tools/over_a_stop.py`). After it each session, gate and install finds
the repo as the run left it.

- **An edit** is put aside. What the stopped session had left uncommitted stays for that session, and the
  edit alone goes. No later writer is told of it. Where no session was open as the driver ended, nor had
  left something that the driver was still to settle, all that is uncommitted is an edit.
- **A commit** stays where it was made, and goes out with the slice. It is no part of a test-fixer's round
  that was open: the round is counted from behind it, where its session had committed nothing yet.
- **A commit on a detached head**, which no branch has, gets one, `aside/<slice>-<step>` as below.
- **Another branch that is checked out** is somebody's own: the one the driver left checked out is again,
  and theirs stays as it is.
- **A base that somebody rewrote** has the driver's record of the slice's commits follow, with a ruling for
  it or without ([run-delivery.md](run-delivery.md) § Delivery, *Whose a commit is*). Where the branch of a
  phase, a wrap-up or docs under way still holds a commit that they took off that base, the run stops
  (`blocked`) until the branch is taken along: its merge would bring it back. A test-fixer's open round is
  counted from the commit that took the place of the one it began behind, known by its author, date and
  subject. Where none has them, the run stops (`blocked`), and the operator names it as the round's
  `head_before` in `state.json`.
- **After a driver that was killed nobody can tell** a session's half-done work from an edit. All of it is
  put aside, and the session that is taken up again is told where, since it knows its own. That a base was
  rewritten is told by `base_left`, at every step alike: it was where something is gone of what stood there
  as the run last had it in hand, and a rebase, the driver's or a session's, takes nothing off it. A record
  with no `stood`, as an older plugin leaves, is read as a killed driver's, and one with no `base_left` by
  `base_seen`.
- **A phase's own branch** is looked at for an edit alone, and a commit there is the phase's. With no writer's
  session to go back to, what is uncommitted goes into the phase's `set-aside/`, and its next writer is told
  of it. Where the phase merges with no writer after that, the operator is, by the event below. The wrap-up's
  is not looked at: it starts over, and knows its own. **A shared repo** is passed over, whose tree and base
  are every session's.

**The run looks again as it comes to work in a repo** that no session shares: before it cuts a branch there,
a phase's, the wrap-up's or the docs', before a full test run, and as each pass of Delivery begins. A repo that
only a later phase takes up is first looked at then. No session of the run's is at work in it, so whatever is
uncommitted there is put aside and any branch but the base gives way, as over a stop. The suites read what is
checked out, and what goes out is the base.

**And before a red phase gate is fixed.** Nobody of the run's works on the phase's branch while its gate
runs, so what came in there since the gate began is put aside before the test-fixer's session or the
writer's starts, or as the driver stops in that gate, and the operator is told. What lay there before stays, a dead round's new files among it.
The project's own tests can leave files too, round after round, and nothing in a tree says whose one is. So
new files that an earlier gate of the run had left in that checkout as well are put aside with no word to
anybody. An edit of a file that git has is always told of, and so is anything new beside theirs.

**A repo's base is the branch it stood on as the run first saw it**, whatever somebody has checked out there
since. A `phase/…` branch, a detached head and a branch with no upstream are none. A phase that comes to a
repo on one of these stops the run (`blocked`) until its base is checked out, as preflight refuses the first
and the last at the start.

### What the driver takes out of a repo

People work in a checkout while a session is at work there too, and nothing in a tree says whose an edit is.
A test-fixer's round that is not `clean` is taken back, and so is what a wrap-up or a fixes pass that is
left out had not committed on its branch. A step that starts over goes back to its base: the wrap-up, a
doc-writer's round and a fixes pass before its delivery. All of it goes through one place
(`tools/put_aside.py`), before a branch is deleted, a base reset or a tree cleaned:

- **Nothing uncommitted goes without a copy**, whoever left it: a patch that `git apply` takes, and copies of
  the new files, in the slice folder's `set-aside/`.
- **No commit goes that the round's verdict does not list.** It keeps a branch, `aside/<slice>-<step>`, which
  nothing of the run's deletes. A round that was cut short has listed none. Where nothing stood on the
  branch as the round ended (`own`), a commit made there since is taken into the base instead, if that
  fast-forwards, and goes out with the slice; but on the branch of a fixes pass, which pushes its own alone.
  Once the pass is in its delivery, what is on that branch is the pass's.
- **The operator is told of each once.** What reports the round names the place: the event of a wrap-up that
  was left out, the card of a fix that did not land, the entry on a noted red, the question or the bail of a
  stop. What none of these names by the next dispatch has one event of its own, and it comes to the operator,
  who alone knows whether it is theirs. Where all of it stood there as a round was cut short it is most
  likely that round's own, and the event goes to the record and asks nobody.

A phase's own round that died is the one exception: only the phase works on its branch, and what it left
goes to its next writer (`set_aside`, `P<id>/set-aside/`).

**No run works in a checkout that stands on another run's branch.** A slice's fixes pass takes its branch in
the same checkouts, and stands on it while a test-fixer's round is open. A run stops there (`blocked`) at
its start, before a phase and as often as its steps go round, with whose turn it is.

### A tail that an older plugin began

Before the tail redesign the docs and the wrap-up came after the push and a completion consult before the
test phase, so the same records mean something else: `run_phase: docs` was a slice that is out, and is one
of which nothing was pushed. A state translated from the one to the other would be a guess. So a run marks
its state with `tail: 2` before its first step after the phases, and a resume that finds such a step on
record and no mark bails `protocol_failure` (`tools/run_tail.py`): a full test run, a slice review, a
consult, a test round, a run of the docs, a wrap-up, or the list for Pilot with one of them begun, each
alone, since a run stops between two writes.

- No repo is touched and what the state had on record stands, the interrupted session among it, so the older
  plugin takes the run up as if this stop had not been.
- The bail names the plugin that ran the last round and says how the run is finished. That plugin is never
  installed again for it, since the plugin home is one for every run.
- A run whose old tail appended a phase and codes it now is past its coding all the same, by what it has on
  record. One in the phases that refactoring appended is not: that step is what it was.
- A run still in its coding phases is resumed as any, and takes the steps after them here. So is the fixes
  pass over a run that an older plugin finished.

### A phase's branch, held against its record

Before the driver resets or recreates a phase's branch, and again after every writer's and test-fixer's
round, the commit it recorded there, the gate's last green (`gate_green_commit`), must still be on it. Where
it is not:

- **The base carries it**: the merge landed and the run died before the record caught up. The resume stamps
  the phase, with the range that was on record as `landing`, and moves on.
- **The branch carries the base's tip and has commits of its own over it**: it was rewritten onto its base,
  by a writer's or a test-fixer's rebase onto a moved base, on a ruling or on its own, or by a reshaping of
  its commits. The record follows it: the gate's green is cleared, so the gate runs again before the merge,
  and the slice review reads the phase's whole landed range as it reads every phase's. That is the bar the
  driver's own rebase meets. Before 0.10.150 such a branch bailed `lost_work`, and the two remedies the bail
  offered were lossy.
- **Anything else** means the work is gone, and the run bails `lost_work` rather than rebuilding the branch
  from base and spending a round redoing a commit it cannot account for: a branch that does not carry the
  base's tip, and one reset back to its base, with no commit of its own.

A `pending` phase whose branch exists with commits the base has not got bails the same way: the
`git branch -D` that would otherwise clear the name takes them with it. Rounds spent before the first green
gate are the one gap: they leave no commit on the record to check.

**The driver rewrites the record itself in one case**: a base that moved under an unshared target's branch
by merge time (a shared target merges instead). The branch is rebased onto it, the phase's diff proven
identical before and after, and the gate's green cleared. Where that rebase does not apply cleanly, or
changes the diff, the driver bails `blocked`, hands the rebase to the operator and marks the phase
`rebase_requested`, since a hand rebase has the `lost_work` shape. The resume takes a branch that then
carries the base's tip as the one asked for, its gate run again, and bails `blocked` again over one that
does not.

### The fixes pass

Its own command takes it up, by `fixes.stage`. At `cut` or `dispatch` it starts over from a clean slate, and
keeps `since`, `known`, `noted` and its branch's name. At `delivery` or `record` it goes on there, in the
round of `delivery` that stands open: a test-fixer's session is taken up again, the wrap-up's never. One
that was `done` when its driver was cut short begins no other pass.

### One driver per slice folder

The run holds a `flock` on `<slice>/run.lock` from start to exit, and a second driver on the same folder
exits 2 naming the holder from the lock's note, its KubeCoder environment, host, pid, start time and
heartbeat. The folder is on the spec repo, the mount every environment shares, while the code repo each
driver branches is its own. So two drivers write one `log.txt`, one `state.json` and one `phases/**` while
working two different checkouts, and the second finds no phase branch where the record says work is
committed.

- **It is held in-process**, as the devlock is, so a driver that dies releases it and a `--resume` walks
  straight in. A clean exit empties the note, so a note on a free lock is a driver that died, which the next
  logs as killed from outside.
- **A thread rewrites the note's `heartbeat:`** every 60 s through the lock's own fd, in the note only,
  never in `state.json`, which the main thread alone writes. The flock reaches across the environments, but
  `ps` in one pod cannot see a driver in another, and the note says which environment to look in.
- **The file is never tracked.** The driver that takes the lock adds `/slices/**/run.lock` to the spec
  repo's `info/exclude`, local to the checkout every session there shares and to its worktrees, so a sweep's
  `git add -A` never tracks a lock and no pull or stash puts one back. It stays until the close-out:
  `close_slice.py` deletes it from the folder it moves to `slices/completed/`, and preflight's sync passes
  an untracked one over ([preflight.md](preflight.md) § Notes on the sync).
- The plan loop holds `plan.lock` the same way ([plan-loop.md](plan-loop.md)).

**The lock alone is not the test.** A run.lock put back under a live driver, by a checkout, a pull or a
stash that rewrites the file, is a new file the driver does not hold, and reads free: on 2026-12-03 two
slices' sessions resumed a second driver that way, and one phase merged on the second reviewer's signoff
while the first held a blocking defect (AIWF-281). So a `run`, a `--resume` and a fixes pass that take the
lock read `state.json`'s `driver` before anything else, and refuse with exit 2, naming the record and what
they found, while it lives: on this host, a process with its pid that is no zombie and started no later than
its `started` (30 s slack), a later one being a pid reused since. `wait` counts such a driver as running and
`status` names it. A driver recorded on another host is not checked: its pod's process table is not this
one's, and the flock alone speaks for it there.

**The log is whichever file is at its path.** A `git stash` or a `git pull --rebase --autostash` of any
session in the spec repo's tree replaces a tracked `log.txt` too. So a driver looks before each line it
writes, and opens the log anew where the path has another file, or none (`tools/loop_log.py`). The stderr
of a detached driver, which is the log as well, goes by the same rule, and so does the plan loop's
`plan_log.txt`.
