# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

AIWorkflow is a **Claude Code plugin marketplace**, not an application — nothing is built or
deployed from here. It hosts the `dev` plugin (the slice pipeline: `/dev:triage`, the operator's
chat skill, then `/dev:plan-slice` and `/dev:run-slice`, the stages Pilot runs as work items,
with the close-out as the run's continuation; plus `/dev:onboard`, `/dev:inbox`,
`/dev:arch-design`, `/dev:document-format`, the format of a document Pilot reads, and
`/dev:writing`, how what the operator reads is written), and it is the workshop where that
pipeline is measured and improved. The
plugin is **kc-native**: it targets the KubeCoder environment and expects `kc` on PATH, with no
non-`kc` fallback.

`README.md` is the map; `docs/AUTHORING.md` is required reading before touching any agent, skill,
or contract doc. `docs/rationale/` is the explanation layer — why each part is the way it is, with
the evidence — and links to the contract docs rather than restating them.

All workflow code is **stdlib-only**. That limitation does however not apply to that written
purely for analysis and research. E.g. the scripts in the `docs/research/` folder use
non-stdlib features. The **stdlib-only** limitation applies only to scripts we distribute
as part of the Claude plugin.

## Commands

```bash
kc project test        # cexec python uv run --with pytest pytest   (the plugin's suites)
kc project lint        # cexec python uv run --with ruff ruff check .
```

- **One suite / one test:**
  `cexec python uv run --with pytest pytest plugins/dev/tools/test_run_loop.py -k <name>`
- **No toolchain, no pytest:** every suite also runs standalone —
  `python3 plugins/dev/tools/test_run_loop.py` (a stdlib `__main__` runner prints ok/FAIL per test).
- **No `build:` or `setup:` target, deliberately.** The plugin's scripts are **stdlib-only** so they
  run inside a KubeCoder pod's toolchain sidecar; pytest and ruff come from `uv run --with`, and
  `pyproject.toml` has no `[project]` table because this repo owns no venv and ships no package.
- Research corpus: `docs/research/tools/fetch_articles.sh` converts the arXiv papers cited in
  `docs/research/research-2.md` into `docs/research/articles/` (already-fetched papers are
  skipped; needs pandoc + latexpand on PATH and uv, see the script header) and `fetch_pages.sh`
  mirrors the non-arXiv sources beside them. `docs/research/tools/context_profile.py <slice-dir>...`
  replays a slice's session transcripts into per-turn context profiles (research tooling, not
  plugin — but the replay and the turn classes it reads are the plugin's `turn_profile.py`, which
  it imports; the aggregate analyses are its own); `t4_readout.py {writers,slices,plan-reads,all}`
  beside it reads slices run on a new plugin version against that corpus (the turns-plan T3/T4
  before/after); `risk_readout.py extract|report` scores every completed slice's review
  findings, phase diffs and close-out dispositions against a path-risk map (the #715 research);
  `r1_blocking_readout.py` reads the round-1 blocking rate per phase before/after 0.9.6–0.9.8
  against phase size and the reviewer's and writer's transcripts (the #782 research);
  `writer_economics.py bands|eras|subs` (imports `t4_readout.py`) gives the size-band,
  token-class and sub-agent-attribution views; `plan_qa_readout.py table|stats|dump` reads the
  operator interaction of every interactive `/dev:plan-slice` session — each dialog, its options
  and what the operator answered (the plan-interview readout); `doc_ratio_readout.py
  [--first-delivery]` gives the doc phase as a share of each slice's round-1 code-writer spend,
  by era and phase band (the #716 re-read); `close_out_readout.py
  extract|report|snapshots|sessions|score|order` reads every close-out report of the given spec
  repos against what the operator ruled — each entry's fate, the report as it was handed over,
  the close-out chats digested, a sort of the reports scored against the rulings, and where in
  the reading order the operator's picks sit (the 2026-09-28 close-out read); its
  `focus|who|labels|improvements|tables|signal|appended|testgaps` are the cuts of the discussion
  that followed, from the committed label data, `table-check` holds the plugin's policy tables
  against them and `corpus-check` imports and renders every hand-over snapshot with the
  plugin's tool (`docs/research/close-out-triage-plan-2026-09-29.md`, built as 0.9.57–0.9.59;
  its § 12 is what the build decided and what to look at in the first live slices);
  `triage_readout.py runs|rulings|sessions|cost <spec-repo>...` reads the `/dev:triage` runs
  a spec repo's history holds — the status documents as presented and as ruled, every ruling
  classified from committed data, the operator's side of each session, the price — (the
  2026-09-29 triage read, `docs/research/triage-read-2026-09-29.md`);
  `quota_readout.py scan|weeks|hits|compare` prices every transcript under `~/.claude/projects`
  with `slice_cost`, sums it per subscription-quota week and holds it against the weekly limit
  hits and free resets (the 2026-11-05 quota read, `docs/research/quota-read-2026-11-05.md`).
  `turn_class_readout.py scan|report` replays a corpus of transcripts (a paths file or the
  cost dashboard's `conversations.json`) through `turn_profile` and shows where its classes
  go: what is `other` and why, which edits were only a redirect, what a fumble's failure
  text was (the AIWF-156 pass, 0.10.54).
  Run 1's corpus is frozen under `docs/research/archive/run-1/`.
- **Reading a run:** a slice's record is its folder in the project's spec repo
  (`slices/completed/NNN_slug/`): `log.txt` is the driver's narration, `state.json` is per
  `runner-state.md`, `phases/P*/` holds each round's review and result files, beside `plan.md`,
  `slice.md`, `verification.json` and the close-out report — `close-out.json`, the record, and
  the `close-out.md` rendered from it (Markdown only before 0.9.57; the document Pilot reads,
  with `close-out-record.md` beside it, from 0.10.2).
  `plugins/dev/tools/slice_cost.py <slice_dir>` prices it per role/phase/session; `close_out.py
  list|show|worklist <slice_dir|close-out.md>` reads the report; `state.json`'s
  `plugin_version` says which plugin ran it. A round whose session died
  without a verdict leaves no history row — `log.txt` shows `[result] Done` with no `→ verdict`
  line — so it is absent from the report and from `slice_cost.py`; price it from the transcript
  with `turn_profile.replay`.

## Architecture

- **`plugins/dev/tools/`** — the drivers, each with a `test_*.py` beside it. `run_loop.py` (~15k
  lines) and `plan_loop.py` carry most of the logic and most of the ~36k lines of suite; plus
  `asks.py` (the store of a stage's asks, rendered as the document Pilot reads, and the
  read-back of the answers Pilot writes into it), `close_out.py` (the close-out report: its
  store, the policy tables that route an entry from its labels, the rendering; imported by both
  loops), `checks.py` (an action's checks: the vocabulary the store holds a check to, and its
  evaluation, which the run loop runs on the actions owed before a run), `github_target.py`
  (the `github:` Target's scratch clone), `preflight.py`, `project_config.py` (the
  `.aiworkflowrc` schema and its read), `pilot_progress.py` (a loop's steps as Pilot shows
  them),
  `close_slice.py`, `slice_cards.py` (triage's check that every card a `slice.md` quotes in
  full matches the dump), `redact_secrets.py` (the `kind: Secret` stubbing of
  every diff the driver hands an agent), `spec_check.py` (the spec repo's phase gate),
  `long_run.py` (a long command run detached and waited on in chunks under the prompt cache's
  five minutes),
  `debrief.py` (a loop's debrief file: every dispatch's own account, an entry each, beside its
  state file, and the stage session's, handed to Pilot at the loop's end),
  `seed_run_records.py` (a run-once copy of old slices' state files, their facts
  (`slice.json`) and the history's groups into the run records, the loops' record of every run
  in the plugin's data folder,
  `runner-state.md` § The run records), `seed_timings.py` (a run-once send of a repository's
  past runs' step timings to Pilot's `seed_step_timings`, from its spec repo's completed
  slices, for the estimate's history; `pilot.md` § The progress), `labeller.py` (the command Pilot's analysis dashboard
  runs for the workflow's labels of every transcript, from the run records: its verbs, and
  `check`, the replay check over the home's transcripts; with `labeller_version.py`, its own
  version, `labeller_vocab.py`, `labeller_files.py`, `labeller_records.py`, `labeller_tools.py`,
  `labeller_engine.py` and `labeller_check.py`, `labeller.md`),
  `slice_cost.py` (with
  `turn_profile.py`, the transcript replay behind its turn table), `allocate-next-slice.sh`.
  Suites load their subject via `importlib.util.spec_from_file_location` (`tools/` is not a
  package) and fake sessions, git, `kc` and the gate — no agent is ever spawned by a test.
- **`plugins/dev/agents/`** (11) and **`plugins/dev/skills/<name>/SKILL.md`** (8) — the dispatched
  roles; the two stages Pilot runs and the operator's chat skills; `document-format`, which a
  session loads to write a document Pilot reads; and `writing`, which every writer for the
  operator loads.
- **`plugins/dev/docs/`** — the **canonical contract** for all of the above: `run-loop.md`,
  `plan-loop.md`, `runner-state.md`, `plan-template.md`, `agent-dispatch.md`, `close-out.md`,
  `close-out-template.md`, `project-contract.md`, `preflight.md`,
  `spec-tree.md`, `pilot.md`, a stage as a Pilot work item, and `labeller.md`, the labeller's
  contract with Pilot's collector. Behaviour
  changes here and in the code together; a doc that describes a loop the code no longer runs is a
  defect.

Four ideas span the files and explain most design choices:

1. **The plan is the queue.** One `plan.md` per slice holds phases as `### P<id> — <title>`
   headings opening with a `Target:` line (a `kc project list` component, a sibling repo path, or
   `github:<owner>/<repo>`, which the driver clones into `/work/scratch`).
   Document order is authoritative, ids are labels, every agent in the loop may edit the plan — and
   **only the driver stamps `✅ DONE`**.
2. **Files are durable, sessions are ephemeral; scripts drive, agents judge.** Deterministic work —
   gates, git, caps, stamping, parsing — stays in Python; judgment goes to a dispatched agent.
   Detecting a green suite needs no model, only fixing red does.
3. **Every agent is a headless `kc session`,** spawned through `run_loop.run_kc_session` (the plan
   loop calls it too). Opus at `xhigh` everywhere via explicit flags, except the always-Sonnet
   agents (`test-agent`, `test-fixer`, `rebase-agent`) which pin `model:` in their own definitions.
4. **The loops bail, they don't chat:** exit 3 = error, exit 4 = operator question, exit 7 =
   halted at Pilot's halt file. An exit 4 leaves a document the stage registers with Pilot
   (`plugins/dev/docs/pilot.md`). `state.json`, `bailout.json` and the exit code are the entire
   interface to the stage's session — loop stdout never reaches it. What an agent noticed about the work but the loop will not act on has one
   destination — the slice's close-out report (`plugins/dev/docs/close-out.md`), where its
   author labels it and a table routes it — never a tracker card per finding. What got in its
   way while working goes to Fieldnotes instead (the host's `~/.claude/CLAUDE.md`), which is
   why every dispatched role is spawned with that MCP server.

**Portability is the constraint on every change.** The pipeline is generic; each project describes
itself through `.kubecoder/project.yaml` and an `.aiworkflowrc` (TOML at the repo root: the spec
repo, the procedure docs, and which phases the project runs at all), both enforced by
`preflight.py`. Never hardcode a project's names, paths, tracker or tooling into the plugin, and
never parse the manifest directly — only `kc` reads it.

## Conventions

- **State every claim once** (`docs/AUTHORING.md`). Before adding prose, search for what already
  says it; duplication is a drift trap first and a token cost second. Agents don't restate skills,
  skills don't restate agents, neither restates a project's `CLAUDE.md`.
- **An agent without a `description` in its frontmatter is silently not registered** — dispatches
  fall back to `general-purpose` with no error. Check this first when an agent "isn't there".
- Skills live one per directory as `skills/<name>/SKILL.md` (the directory names the skill, and the
  frontmatter `name` must match it); reference plugin files as `${CLAUDE_PLUGIN_ROOT}/...`.
- ruff: `select = E,W,F,I,B,C4,UP`, line length 100, target py313.
- **`archive/` and `workflow-improvements/` are frozen record**, excluded from ruff — the retired
  quality capability and the R&D evidence trail. Don't reformat or tidy them.

## Changing the plugin

- Bump `plugins/dev/.claude-plugin/plugin.json`'s `version` and add a newest-first entry to
  `CHANGELOG-workflow.md` for anything notable; commit subjects carry the version, e.g.
  `dev: fix rounds stop relitigating comments (0.4.2)`.
- **Pick the version from `origin/main`, not the local tree** — `git fetch origin` first. Unpushed
  local commits make the local number stale and two changes claim it (0.7.4 was taken twice). On
  a collision, renumber the later change and add the one-line "X, not Y: <the other change> took
  that version while this sat unpushed" note to its changelog entry and commit message.
- **The labeller has a version of its own,** `plugins/dev/tools/labeller_version.py`'s `VERSION`,
  in semver. Pilot relabels every conversation when its major moves (`labeller.md` § Running it).
  - **Every change to the labelling logic bumps it**, beside the plugin's version, and the
    changelog entry names it. The labelling logic is what labels, vocabularies, stamps and file
    classes the labeller gives for the same input.
  - **Bump the major** where the labels already given are no longer right. Bump a minor or a
    patch where they stay right and what comes next is better.
  - **A minor keeps the checkpoint and the index too.** A change to what either holds, or to how
    the index derives it, also bumps its format, `CHECKPOINT_FORMAT` or `INDEX_FORMAT`.
  - **`test_labeller_version.py` fails the suite** while a file the labeller imports differs from
    where the tree left `origin/main` and the version has not risen. So a change that labels
    nothing differently still takes a patch.
- **Check before stating push state.** The operator pushes from this pod between turns, so a stale
  `origin/main` lies — `git fetch` (or `git ls-remote`) before saying what is or is not pushed.
- **Who writes what.** Prose — agents, skills, contract docs, the changelog — is written by the
  session's own model or a fork of it (prompt quality is where the plugin's value lives). Code and
  mechanical work — `tools/*.py`, tests, version bumps — goes to an Opus sub-agent on disjoint
  files, briefed with the exact files and verify commands; review its diff before committing.
- Commit subjects are lowercase and scope-prefixed (`dev:`, `docs:`, `repo:`, `archive:`,
  `research:`), stating what changed rather than what was done.
- **The installed copy is what actually runs.** The loops execute
  `~/.claude/plugins/marketplaces/aiworkflow/` — a GitHub clone — so an edit here reaches future
  runs only after push + marketplace update. `--plugin-dir` reaches your own session only, never
  the kc-spawned headless agents. Every environment shares this pod's home, so one marketplace
  update here makes a version live everywhere: there is no per-environment install, and no
  "installed here, not elsewhere". The same goes for `~/.claude/settings.json`.

## Settled rulings — don't re-propose

Operator decisions the code cannot show. Each was proposed, weighed and closed; cite the record
instead of reopening it.

- **No effort tiering, weaker model or Sonnet writer for the main roles** (plan-writer,
  plan-reviewer, code-writer, code-reviewer): the 0.7.0–0.7.2 step-down was withdrawn as "dead
  weight" (`docs/research/status.md` § A3, reverted in 0.7.3). Every Opus role runs one uniform
  effort, `xhigh`: 0.9.71's move to `high` was withdrawn the same day in 0.9.72 ("every time I
  try this, I get bitten", 2026-10-03, `docs/research/model-effort-read-2026-10-03.md`). Why
  `xhigh` (2026-11-11): the work is what the level is for — phases that run thirty minutes and
  more on millions of tokens, cut from large batches of vague asks, where the writer has to work
  out what right is and the checking a lower effort trims (a search, a self-mutation, a claim
  verified) is what keeps rework from the operator. The code-writer at `high` would save ≈ 6 % of
  the weekly quota, which one follow-up fix slice undoes: "if the gain is just 6 %, it's not of
  interest for me". A lower
  effort for the test-agent was rejected too (2026-09-09). Sub-agents and sub-sub-agents stay
  tunable (`docs/research/turns-plan.md` § T7) — except Explore: **no Sonnet or Haiku pin for Explore and
  no plugin-owned Explore agent**; the ≈ 2–3 % saving does not weigh against the quality risk
  (rejected 2026-09-09, `docs/research/platform-cost-read-2026-09-09.md` § 4).
- **No Fable for any role** while Fable has its own quota: "once that goes away, I will start to
  consider it" (2026-09-09, the same read's S8). The refinement-writer, the one Fable role, moved
  to Opus at `xhigh` in 0.9.141 (2026-10-26, AIWF-112), and went with the refinement page in
  0.10.9. **The one exception is over:** from 2026-11-11 (0.10.55) the code-writer ran Fable 5.2
  at `high` over Fable's limit resets, for the comparison material ("all of this is mostly my
  personal research"), switched off and on at the operator's word, the code-reviewer with it from
  0.10.89. With the last reset spent, both went back to Opus at `xhigh` for good on 2026-11-20
  (0.10.92). The larger build — a switch, Pilot's gold-bar line, the planning roles on Fable —
  was dropped for its price (`PilotAppSpecs/design/proposals/fable-work-and-the-limit-resets.md`).
- **No context compression, auto-compact windows, turn or token caps, or history summarisation**
  for writers and reviewers (`docs/research/turns-plan.md` § Deliberately not in this plan). The
  turns plan itself is exhausted (`docs/research/readout-2026-09-01.md` § 7).
- **Fix rounds resolve blocking findings only**; advisory and comment-wording findings never drive
  a round (0.4.2 — "bickering on comments, beyond my patience"). The same taste applies to work in
  this repo: don't relitigate wording.
- **The doc phase is auto docs only** — existing surfaces updated from the shipped diff. A doc
  requirement (close a decision, correct a page) is a plan phase targeting the spec repo (0.9.2),
  except a kind of doc work the project's slice-doc-plan gives the doc phase: the project's doc
  plan wins for the kinds it names (2026-10-24, AIWF-101).
- **No lanes, literal-edit bundles or no-research plan variant** in the plugin: the 2026-08-14
  lanes were a one-off board clear-out ("if I need this again, I'll ask for it directly").
  `apply the suggested edit` survives only as a triage scope ceiling.
- **No catch-rate or reviewer-recall work** — seeded defects, mutation-testing metrics, reviewer
  reading order or lens, plan pre-mortem, docs drafted in the plan loop — examined and closed
  (commit `dbd18a9`). The operator wants output quality, not defect-finding metrics.
- **No rework lever on cost grounds, and no restoring the writer's whole-plan or
  `verification.json` read**: rework is 9 % pooled with the consult priced apart (0.9.15, #720),
  and the round-1 blocking rise is phase size (`docs/research/r1-blocking-2026-09-01.md`). Fewer
  rounds come from phase sizing at plan time.
- **No `kc` verb for repo sync** (`kc project <verb>`, `kc env sync`, `kc repos`): preflight's own
  git sync (0.9.13) is the answer; the operator's editor entry point is a user-level task.
- **No two-stage doc phase, no hand-over stages, no prose sub-agent in the doc phase**: 0.9.14's
  coordinator + `doc-unit` split was read on nine slices and reverted (2026-09-05,
  `docs/research/doc-phase-read-2026-09-04.md` § 5–6) — about 2x per phase of shipped work at
  matched size, ≈ 1.5x per file, 22 % of its spend lost to waiting; a fresh session working from
  a hand-over brief re-orients regardless (the unit was that measurement), and
  `kubecoder:file-editor` nets ≈ 0 against a $0.12 edit turn. The doc phase is the 0.9.13 single
  writer plus the reconcile step, the no-tool-call wait line and the unverified-claims
  self-report; batched page reads are the one open A/B, the operator's option.
- **The close-out report is triaged at the source** (0.9.57–0.9.59, ruled 2026-09-29;
  `docs/research/close-out-triage-plan-2026-09-29.md` § 5 has every decision): the author of an
  entry labels it and a table in `close_out.py` routes it — no author and no agent picks a
  disposition, and the policy is one for every project. **No Focus lines, no Summary, no sheet
  or list over the entries** ("I don't read the summary"). The one-line `summary` in the front
  matter of the document Pilot reads (0.10.2) is not that Summary: it is the format's line that
  Pilot shows for the document, and it names the kinds of ask the document holds ("what is yours
  to rule or to do, the cards asked for"), never an entry or a ranking. **No switch for the
  wrap-up** ("I
  don't need the switch"); **no reviewer for what the wrap-up fixes**; severity keeps an entry
  from being closed and does nothing else ("I have no problem never knowing of an issue"). It
  is the wrap-up, never a sweep. The tracker as the operator's queue (the plan's § 11) is an
  idea, not ruled and not built.
- **No triage status document, rubric or labels** (0.9.60, ruled 2026-09-29/30;
  `docs/research/triage-read-2026-09-29.md`): the operator rules on one chat message, and
  nothing else in the process changed at their scoping ("the only thing that changes is the
  format"). The document decided almost nothing across twenty runs ("I hardly read them").
  The routes and the grouping rule were not reopened by it. Since 0.10.10 the message opens with
  the numbered questions, then a line per slice with what it `needs:`, read from the 41 runs of
  `docs/research/triage-answers-read-2026-10-30.md`; the Solution Known lane and its sweep are
  gone.
- **Cross-session messaging in headless sessions is kc's switch**, off by default
  (`crossSessionInbound: refuse` + deny `ListAgents` only; `SendMessage` kept for a session's own
  sub-agents). The plugin passes nothing — no agent-frontmatter `disallowedTools`, no kc
  `--settings` pass-through.
- **A project's primary repo is never its spec repo** (2026-10-09, AIWF-50). The run loop's
  branches for that layout were removed in 0.9.93. A gap that exists only in that layout is not
  a finding.
- **A shared repo is never branched in place; no lock, guard or multiple-writer mechanism for the
  shared tree** (2026-10-11). A phase targeting a repo kc marks `shared`, or the spec repo, works
  in a linked worktree under `/work/scratch/worktrees/`, and its merge is a merge, not a rebase and
  fast-forward. The in-place coping work — the spec tree's lease (0.9.36), the pre-commit guard
  and `DEV_PHASE_BRANCH` (0.9.86), `spec_commit.py` (0.9.88), the slice-folder commits before a
  checkout back (0.9.44) — was removed for it in 0.9.93
  (`docs/research/shared-repo-worktree-plan-2026-10-11.md`). Agents sweeping one another's
  uncommitted edits into a commit is accepted ("I have no problem one agent sweeping up a change
  of a different agent"); pristine commits in the shared tree are not a goal.
- **No test-result cache keyed on tree state in kc** (2026-10-24, AIWF-93): "it will bite" — a
  suite's result rests on more than the tree (a database not reset), and nobody can tell why a
  suite did not run. The ruling is kc's, not the plugin's (the operator, 2026-11-04): inside a
  run the driver takes any green an earlier gate of the run recorded on the same tree, a `test`
  across a change of Markdown alone too (AIWF-142); the writer's own run of a phase gate, which
  it took from AIWF-93 on, went with the gate's move out of the writer (AIWF-204). A flake that passes there is an accepted risk, not a cost to design for: a second
  run can pass it just the same, and CI catches it.