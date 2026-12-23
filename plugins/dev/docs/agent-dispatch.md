# Dispatching agents — session mechanics, models, and nested delegation

How the workflow's two scripts spawn the sessions that do the work, and the house rule any agent
follows when it delegates further. The loops themselves are [plan-loop.md](plan-loop.md) and
[run-loop.md](run-loop.md).

## Spawning

Both scripts go through `run_loop.py`'s `run_kc_session`, which maps one dispatch onto the
`kc session` verbs: `create-headless` assigns a session name, `send` runs the turn synchronously
(it owns the SSE stream and fires a worker interrupt when signalled), `status --output=json` reads
back the claude `sessionId` — the transcript locator and the crash-reattach handle — and `end`
tears the session down, always and best-effort, so no session outlives its dispatch. `kc` owns the
raw process and stream mechanics; the scripts keep only the loop, the caps, git, and verdict
validation.

- **`--agent dev:<role>`** for the dev, plan, test, doc and wrap-up agents — the definitions ship with the
  plugin (`${CLAUDE_PLUGIN_ROOT}/agents/`) and are dispatched **namespaced**, so the lookup cannot
  land on a same-named agent the target repo happens to ship. Consults run bare: no
  agent definition, the prompt is the whole protocol. `create-headless` does **not** validate the
  agent name — an unknown one spawns a plain SDK session that answers anyway — so both scripts
  assert their definitions exist before dispatching anything.
- **cwd** is the invoking repo's root for every dispatch but the driver's test-fixer, which runs
  in the tree it fixes (a phase's tree, or the repo a sweep ran in) — including phases targeting
  a sibling repo: the definitions resolve from the plugin regardless of cwd, and the dispatch
  prompt carries the sibling's path; the *driver's* git and gate operations root at the `Target:`
  repo — at its
  worktree, for a shared target ([run-loop.md](run-loop.md) § The plan is the queue).
- **`-e FORCE_PROMPT_CACHING_5M=1`** on every `create-headless`: ephemeral sessions must not pay
  the 1-hour cache-write premium; a long wait is chunked under the five minutes instead (§ Nested
  delegation, the chunked wait). **`-e CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`** and
  **`-e CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1`** beside it: a dispatched role never reads or writes
  the operator's auto-memory and never invokes a bundled skill, so neither listing rides in its
  prefix (≈ 3 k tokens of every turn). Project knowledge reaches a role through the project's
  `CLAUDE.md` and procedure docs, never through the operator's memory. The set lives once, as
  `SPAWN_ENV` in `run_loop.py`.
- **`-e NO_ORCHESTRATION=1`** on every `create-headless`, whatever env the caller passes
  (`LAUNCH_ENV`): the operator's session-start hook on the shared home tells every top-level
  session to delegate its jobs to sub-agents unless the variable is set, and a dispatched session
  does its work itself.
- **`--disable-slash-commands`** on every `create-headless`, and **`--strict-mcp-config`** on every
  one but the test-agent's — `kc` passes both through to the spawned claude, finishing the trim the
  env vars start. The first drops both plugins' skill listings from the prefix (a headless role
  invokes no skill; the plugin's *agents* are not skills and still register — `--agent dev:<role>`
  and the Agent tool's sub-agents are untouched). A skill the plan names still reaches the
  role that needs it, as a file: where a phase's section or the plan's text outside every phase
  names `` `<plugin>:<skill>` ``, the driver resolves it through
  `~/.claude/plugins/installed_plugins.json` and puts the installed `SKILL.md`'s path in that
  phase's executor and gate-fix dispatches, in a fix phase's (which carries the skills of the
  phases it fixes), and in the slice review's for every phase it reads — and the plan loop, from `slice.md` and
  `plan.md`, in the plan-writer's and the plan-reviewer's. A name no installed plugin carries is
  said so, so the role does not search the disk for it. The second keeps the operator's `~/.claude.json`
  servers out of a role's session: their instructions leave the prefix (their tool schemas were
  never in it — Claude Code defers them since 2.1.212), and with them a reach no role's contract
  ever gave it — a finding about the work goes to the close-out report, never to a tracker; CI is
  the test-agent's to drive. Strict keeps what arrives as `--mcp-config`, and in a `fleetAdmin`
  environment `kc` prepends the fleet adapter's registration that way, so every strict role also
  passes `--disable-fleet-admin`: no role's contract reaches other environments, and the flag drops
  the adapter's credential with its tools (`STRICT_FLAGS`). **The promoted servers are the
  exception**: `PROMOTED_MCP_SERVERS` in
  `run_loop.py` names them. `fieldnotes`, because what got in a role's way while it worked goes
  there and not into the report ([close-out.md](close-out.md#what-it-is--and-is-not)), and a role
  that cannot post cannot follow that rule. `gitblit`, the read-only mirror of the operator's
  repos, because a role — or a slice ruling it follows — may need the code of a repo the
  environment does not check out; it carries no token and reaches no tracker. `kubecoder-worker`,
  the environment's own worker, for its `notification` tool, so a ruling that asks a role to keep
  the operator posted works as written; its session header (`${KUBECODER_SESSION_NAME:-}`) is
  copied unexpanded and the spawned claude expands it. Pilot's own server is not promoted: the
  stage's session registers every document on the roles' behalf ([pilot.md](pilot.md)). The
  wrap-up alone keeps `jenkins` beside them (`ROLE_MCP_SERVERS`): it vets entries whose claim
  turns on a build — the failure an event names, the build an action waits on — and slice 030's
  wrap-up, without it, diagnosed a failed main build from the code alone. It reads builds and
  never starts one ([wrap-up](../agents/wrap-up.md)). The loop copies each named entry verbatim
  out of the user-level `mcpServers` of `~/.claude.json` into
  `~/.claude/aiworkflow-promoted-mcp.json`, and the wrap-up's set into
  `aiworkflow-promoted-mcp-wrap-up.json` beside it (each mode 0600, written atomically, once per
  process at the first dispatch that names it), and passes the role's path as `--mcp-config`
  beside `--strict-mcp-config`. An entry
  may carry a bearer token, which is why it travels as a file under the home and never on a command
  line, in the log or in a slice folder. A promoted server the operator's config does not hold is
  one line in `log.txt` and a role spawned without it, never a failed run. The test-agent keeps
  the operator's servers whole because it drives CI through Jenkins, a server the operator's config
  names and the plugin cannot. Sub-agents inherit the dispatching session's trim; a nudge resumes
  with the role's own flags, since a prefix that differs from the original's misses the cache. With
  the env vars, ≈ 7–8 k tokens off every turn's prefix — measured 2026-08-23 at `ctx1` 24.0–25.6 k
  per role against the corpus's 31–34 k, before a promoted server's instructions came back into it.
  Once, as `SPAWN_FLAGS` / `spawn_flags()` in `run_loop.py`.
- Session output goes to the loop's log file, never stdout (`-v` echoes it) — progress must not
  land in a calling session's context. The turn's text is read solely to detect the account's limit
  notices below and a nudge the harness swallowed: `send`'s `--response-file`, or, for a turn that
  failed, which `kc` writes no response file for, what it prints after the log. Outcomes come only
  from verdict files.

## Models — one config, explicit flags, no grading

**Everything runs Opus at `xhigh`**, set explicitly via `--model`/`--reasoning-effort` on every
outer dispatch from a single config per script (`MODELS` in `run_loop.py` / `plan_loop.py`):
code-writer, code-reviewer, doc-writer, wrap-up, plan-writer, plan-reviewer, and every consult.
Sub-agents
inherit from the dispatching session — the intended mechanism; ambient inheritance is the
*absence* of the explicit flags.

The only exceptions are the **always-Sonnet agents**, which additionally pin `model: sonnet` in
their own definitions so they stay Sonnet even as sub-agents: **test-agent** (the test phase)
and **test-fixer** (mechanical suite repair; the run loop also dispatches it itself,
`--model sonnet`, first on a phase gate's red, on a sweep's red where the phase gates select, and on a sweep
flake). Two Opus agents pin
their model too. The
**plan-preparer** pins `model: opus` and `effort: xhigh`: it grounds the slice and writes the
requirements asks the operator rules on, and that work does not inherit the model of the stage's
session ([plan-slice](../skills/plan-slice/SKILL.md)). The **wrap-up** pins `model: opus` too, though the driver is its one caller now
and passes the same flags: what fixes code unreviewed runs on Opus whoever dispatches it
([close-out.md](close-out.md#the-wrap-up)).

There is no per-task grading and no model routing by difficulty — the graded lane measured out:
the premium tier bought nothing on an inflated base, and "mechanical" routing produced Opus redos
whenever mechanical turned out to mean judgment.

## Timeouts

Run-loop sessions: code-writer, code-reviewer, doc-writer and wrap-up 7200s (the reviewer reads
the whole slice), test-fixer 3600s, consults 1800s, test-agent 14400s (it waits out a CI build). Plan-loop sessions:
plan-writer 7200s, plan-reviewer 3600s. Both scripts give a protocol nudge 900s, and the gate
subprocess 3600s. The doc gate's fix round is sent as a nudge into the doc-writer's session but
is a fix job, and runs under the doc-writer's 7200s. A timeout is a
bail, not a retry — a stuck agent is a problem to surface, not to mask; the wrap-up's is the one
that does not stop the run ([run-loop.md](run-loop.md) § After the last phase). On timeout the dispatch
interrupts the `send` (which posts a worker interrupt, so the turn is never stranded) and ends
the session.

**Every role is shown the limits it runs under**: a role cannot plan around a stop it is never
shown. `run_kc_session` closes every prompt it sends, in either loop, with the timeout that send
runs under, read from the value the call passes: "This session is stopped 2 hours after it
starts. There is no hurry inside that limit: use the time the work needs." A resumed session —
a nudge, a recovery, a reattach — is timed per turn, and its line says the turn: "This turn is
stopped 15 minutes after it starts." No prompt carries a clock or a count of what is left: the
measure is cost and quality, not latency. The round caps are shown the same way, each by the
prompt of the role it binds, with what happens at the cap:

- the code-writer's gate-fix round and the test-fixer's first take of a red gate say which
  gate-fix round this is of three, and that a gate still red after the last stops the run;
- the slice review's dispatch says which round of its cycle this is of three, which findings
  fund a fix phase at each, and what goes to the operator; a fix phase's writer names the review
  it answers and says what a finding still found at the last round comes to;
- the test-agent's dispatch, where the project pushes, says that the driver checks every repo
  the slice committed to is on origin, nudges at most twice, and then stops the run; each push
  nudge says which it is;
- the doc gate's fix round says which round it is of three, and carries the driver's measurement of
  the red where that gate runs a selection;
- the generation bar the completion consult and the test phase are given names the cap on
  follow-up generations.

A single nudge that is itself the repair (a verdict file, a commit, a hand-back) and the
recovery of a lost wait name no cap: they are no limit a role can plan around.

**The code-writer is also shown the project's line limit**, where the stage repo's
`.aiworkflowrc` sets a `[refactor]` table ([project-contract.md](project-contract.md)), read at
each dispatch, first round and fix rounds alike: a file it creates stays within the table's
`max_lines`. It speaks of new files only, and it is guidance, not a gate: nothing fails a phase
over it, and a file that lands over the limit, created or grown, is the run's split step's
([run-loop.md](run-loop.md) § After the last phase). Of the 60 PilotApp files that crossed
1,000 lines from 1 November, 37 were over it when they arrived
(`docs/research/file-size-plan-2026-12-12.md` § The writer is told the limit): a writer that
knows the limit writes two files where it would have written one, and the run spends no split
phase on it.

## Account usage limits are not an agent outcome

A session the account's usage limit rejects ends its turn failed, on the API's notice, at its start
or in the middle of its work. The driver looks for the notice only when the verdict is invalid, so a
completed session is never mistaken for one. No limit gets a consult, and no round is counted for
one.

- **The session limit is waited out.** At "You've hit your session limit · resets …" the driver
  records a `session_limit` history row, sleeps until the stated reset plus a five-minute grace —
  half an hour when the reset does not parse, and never more than twelve hours in one wait — and then
  **redispatches the same round**.
- **Any other limit is a halt** (AIWF-327): "You've hit your weekly limit · resets 11am
  (Europe/Amsterdam)", one of a model's own, "You're out of extra usage". It can hold for days, so the
  run exits **7**, as at Pilot's halt file ([run-loop.md](run-loop.md) § Protocol invariants), and
  `wait`'s `halted:` line names the limit and its reset. A nudge that ends on one halts the run the
  same way. Nothing is nudged and there is no history row: the round is still in flight, and the resume
  takes it up under its number, in the session that met the limit where its role reattaches
  ([runner-state.md](runner-state.md)).
- **The plan loop halts at every limit,** the session limit included, since it has no wait
  ([plan-loop.md](plan-loop.md)).

"Usage credits are required for this model." is neither: it names no reset, and only the operator can
lift it, so it stays a bail.

## Nested delegation

Every agent — including one a script spawned — can dispatch sub-agents of its own, and
**delegates by worth**: a piece of work that is separable, big enough to repay a fresh session's
reading, and able to hand back a compact result. The rest it does itself, and no role is told to
hand off a kind of work; each definition and skill that may delegate says so in one sentence, the
same in all of them. Every verdict, severity call, and write-back stays with the dispatching
agent. A stage's session keeps its context small over a stage that may run for days: the
`dev:plan-preparer` grounds a slice and writes its requirements asks, a large read — the slice
whole, a bail's logs — goes to a sub-agent pointed at the slice folder, and a small one — a
document's answers, one doc, a few tracker calls — the session does itself
([pilot.md](pilot.md)). The debriefs at its loop's end it always reads itself: its debrief is
its own account (pilot.md § The debrief). The doc phase's pages are not delegated:
a per-scope authoring sub-agent was built (0.9.14) and read on nine slices — about twice the cost
per phase of shipped work, a fresh session re-orienting on every hand-over brief — and reverted
(`docs/research/doc-phase-read-2026-09-04.md` § 5–6); the doc-writer may survey through
sub-agents, two `Explore` agents at most, and writes every page itself.

Sub-agents hand back **receipts and conclusions, never evidence**: evidence handed upward sits in
the caller's context for the rest of its session, which is exactly the cost the delegation exists
to avoid. `Explore` is the leaf — it cannot dispatch agents, so it is the terminal reader of
every delegation tree.

**Delegate, then yield.** The Agent tool is asynchronous: a sub-agent's report reaches the
dispatching session when the harness re-invokes it, which for a headless session means after it
ends its turn — `kc session send` keeps stdin open and resolves only on the terminal result, so
ending a turn with a sub-agent in flight is a wait, not a hand-back. A session that dispatches
and carries on does the delegated work itself meanwhile and then pays to carry a report it no
longer needs: in the doc-writer sessions read for the doc-phase rework
(`docs/research/doc-phase-plan.md` § 1), every survey report landed 18–49 turns after dispatch,
past the writer's first edit, at 15–21 % of the session. So a role that delegates ends the turn
with nothing else in flight; the doc-writer's contract says so in its own words, and the
plan-writer/plan-reviewer overlap (17–18 %) is the same pattern, not yet addressed. A stage's
own session, `/dev:plan-slice` or `/dev:run-slice` under Pilot, is no role and waits the other
way: a turn's end is its work item's, so it dispatches every sub-agent in the foreground
([pilot.md](pilot.md) § A turn's end is the run's end).

**Ending the turn is a reply with no tool call.** A no-op command — `true`, `echo waiting` — is
a spin, not a wait: every tool call re-invokes the model, and each return re-reads the whole
context from the cache. Slice 197's doc-writer wrote "ending the turn until they report"
354 times, each beside a `true`, and never ended it
(`docs/research/doc-phase-read-2026-09-04.md` § 5, finding 19). A role that has dispatched and
has nothing else to do replies in prose and stops.

**Every role is told it is not a sub-agent, and how to wait on a long command.** The managed
CLAUDE.md gives two rules: a session waits on backgrounded work by ending its turn, and a
sub-agent waits in the foreground, because its ended turn is its report. A role the driver
dispatches matches both descriptions, and a PilotApp code-writer that backgrounded a 4-minute
gate could not tell which was its own and built a waiter by hand (2026-10-23). So the first
prompt `run_kc_session` sends a fresh session, in either loop, opens with one line
(`HEADLESS_WAIT_LINE`). It says the role is its own headless session, and that a command which
may run past four minutes, however the role's instructions write it (a suite, a gate, a wait on
a CI build), runs detached and is waited on in chunks. The role starts it with `long_run.py
start --timeout <seconds> -- <command>` and runs the `next:` line that prints, a wait that
returns within four minutes, again at once while it says `running`. Every such wait is run with the
Bash tool's `timeout: 300000`: at the tool's default of two minutes the call is moved to the
background, the pattern the line forbids, and its notification reads as a failure while the command
still runs. `ended` brings the command's output and exit. That line is the waiter, so the role never
ends its turn on such a command, sleeps, tails a log or builds a waiter of its own.
A shorter command runs in the foreground under `timeout(1)`. A `kc project test` that its
timeout killed prints nothing, so the line points the role at kc's log under `/tmp/kc/project`,
and a run that only waited, with no test run, is run again rather than fixed.

**The chunks keep the 5-minute cache warm.** A call more than five minutes after the one before
it finds the cache expired and writes the session's whole context into it again, where a warm
call reads it back. Each return of a chunk is a warm call with a short result, at a gate's
median context of 218,000 tokens as at any other. In PilotApp's week of 2026-11-01 to 11-08 the
dispatched sessions missed the cache 208 times. 108 of the misses were code-writers waiting on
their phase gate, 5 to 10 minutes there, in the foreground or backgrounded alike, and 51 were
the roles' own test runs. A gate under
300 s never missed; from 300 s on, 108 of 118 did. The chunk is four minutes and not four and a
half: the five minutes run between API calls, and the model's latency eats the margin
(PilotAppSpecs `research/cache-misses/findings.md`). A session waiting on a sub-agent is not
reached: no script stands between them. A 1-hour cache, the other way to keep it warm, is
weighed against the chunks there and not used.

The wait has one race, the harness's, not the role's. A completion that lands while the session
is mid-turn is queued for its next turn, but the engine counts it delivered; a session that then
ends that turn to wait for the very task that has already finished ends the send, and the queued
report dies with the process — slice 198 P6's registry push, slice 201's fourth survey (its
report finished 13 seconds before the doc-writer's last turn ended). The first prompt into such
a session is consumed by the harness's stopped-task bookkeeping and never reaches the model. The
driver reads that no-op: a session that also owes its verdict is resumed with a recovery prompt
in place of the nudge it lost — the report is gone but the sub-agent's transcript is saved, and
the harness's notice says so — and recovers the report and finishes; the other nudges are sent
once more ([run-loop.md](run-loop.md) § Protocol invariants). The engine-side fix is KubeCoder's.
Nothing here changes what a role does: it ends the turn with nothing else in
flight, and when a resume brings one report of several, it ends the turn again.
