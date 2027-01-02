# Settled rulings

Operator decisions the code cannot show, each with the grounds it rests on. They are here so that
a change is made on good grounds, not to stop one: a proposal that reopens a ruling cites its
record and brings grounds that outweigh it. Anthropic's own guidance on driving Claude outweighs
a ruling of ours, most of which were measured on older models; where that guidance contradicts
one, the ruling is rewritten to the new decision, never kept beside it with an exception.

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
  no plugin-owned Explore agent**, for the quality risk (rejected 2026-09-09,
  `docs/research/platform-cost-read-2026-09-09.md` § 4).
- **No Fable for any role** while Fable has its own quota: "once that goes away, I will start to
  consider it" (2026-09-09, the same read's S8). The refinement-writer, the one Fable role, moved
  to Opus at `xhigh` in 0.9.141 (2026-10-26), and went with the refinement page in 0.10.9. **The
  one exception is over:** from 2026-11-11 (0.10.55) the code-writer ran Fable 5.2 at `high` over
  Fable's limit resets, for the comparison material ("all of this is mostly my personal research"),
  switched off and on at the operator's word, the code-reviewer with it from 0.10.89. With the last
  reset spent, both went back to Opus at `xhigh` for good on 2026-11-20 (0.10.92). The larger build
  — a switch, Pilot's gold-bar line, the planning roles on Fable — was dropped
  (`PilotAppSpecs/design/proposals/fable-work-and-the-limit-resets.md`).
- **No context compression, auto-compact windows, turn or token caps, or history summarisation**
  for writers and reviewers (`docs/research/turns-plan.md` § Deliberately not in this plan). The
  turns plan itself is exhausted (`docs/research/readout-2026-09-01.md` § 7).
- **Fix rounds resolve blocking findings only**; advisory and comment-wording findings never drive
  a round (0.4.2 — "bickering on comments, beyond my patience"). The same taste applies to work in
  this repo: don't relitigate wording.
- **The doc phase is auto docs only** — existing surfaces updated from the shipped diff. A doc
  requirement (close a decision, correct a page) is a plan phase targeting the spec repo (0.9.2),
  except a kind of doc work the project's slice-doc-plan gives the doc phase: the project's doc
  plan wins for the kinds it names (2026-10-24), but for a doc the run's later roles are handed or
  execute, which a code phase may correct ahead of the phase that depends on it (2026-12-22).
- **No lanes, literal-edit bundles or no-research plan variant** in the plugin: the 2026-08-14
  lanes were a one-off board clear-out ("if I need this again, I'll ask for it directly").
  `apply the suggested edit` survives only as a triage scope ceiling.
- **No catch-rate or reviewer-recall work** — seeded defects, mutation-testing metrics, reviewer
  reading order or lens, plan pre-mortem, docs drafted in the plan loop — examined and closed
  (commit `dbd18a9`). The operator wants output quality, not defect-finding metrics.
- **One code review, of the finished slice, and the plan-writer sizes phases** (2026-12-11,
  `docs/research/unhobbling-read-2026-12-11.md` § H4 and § H6). No phase is reviewed on its own.
  Each is gated and merged, and one review reads the slice's whole diff, on a full test run that
  holds no red: "We need to be able to hand the slice reviewer a green suite before it starts"
  (2026-12-23). No completion consult stands behind it, after a green run or a red one. Its fix
  rounds are funded by the driver's rule, rounds 1 and 2, and what clears the bar after them is the
  operator's (0.10.140); a later round starts on the fix phases' own gates, "a limit test after
  test fixes". A phase is the unit the driver gates, merges and would roll back, and its size is
  the writer's call. The ground is Anthropic's harness article: a check of the finished work
  against its criteria, not a review partway through it. That outweighs the Opus 5.1 reads behind
  per-phase review and the split-the-largest rule (`docs/research/r1-blocking-2026-09-01.md`,
  `docs/research/risk-review-2026-08-27.md`).
- **What writes comes first, then the slice goes out once, and the project's build is the second
  full run** (2026-12-23; `docs/research/tail-redesign-plan-2026-12-23.md` § 9 has each ruling and
  its answer). The wrap-up and the docs come before the push, and there is one push. The suites run
  once before the review, whole in a repository with one app and by the next ruling in one with
  several: "If we have a sweep before the review, and then a limit test after test fixes, then the
  main build can be the second full sweep." What is written between the two has a gate over what it
  changed. The waits are the driver's ("If you can move waits to the driver, then by all means"), a
  session is dispatched for the acceptance alone, and what that session enters in the close-out
  report reaches the operator as written. A public repository's leak scan is the project's command,
  which the driver runs and whose hit holds the push, beside the slice review's read. The local
  live checks are Acceptance's. Every step stays a session of its own. The wrap-up took on work, so
  its minutes are read over the first slices on this tail, and the step is split if they grow.
- **Where a repository has several apps, the full test run before the review is every suite of each
  app the slice changed, and of each app its plan names** (2026-12-28, "Agree"). Anything more is
  asked for by name, and a change in the root app runs the root app's tests alone, one to a library
  that every app uses too: "I'm not convinced on this. I feel this needs an explicit request. The
  risk is that this starts happening often for some reason, and we're back to all tests running
  regularly" (2026-12-27). The price was put with the ask. An app that is left out is not tested
  before the push: PilotApp's build tests it, where something of it changed or a library it uses. A
  change in the root that is no library, and that breaks an app, shows the next time that app's
  tests run. Where changed libraries break too many apps in the build, the ruling turns, and the
  full test run takes in the apps that use the library: "if we find that it causes too many issues,
  like too much breakage because we didn't test the users of the library, we'll change direction."
- **After a merge, an app of the slice's is tested again only where the merge changed a file of its own or
  of a library it uses** (2026-12-31): "Can you make sure that a change in one app (component group
  really) doesn't require a full re-test if the merge pulled in changes of unrelated other component
  groups? I.e. not in the dependency tree?" A library counts for what a merge brings, and not for what
  the slice itself changes, which is the ruling above. **An app that a test suite only runs is no part
  of that tree** ("Libraries alone"), as in PilotApp's build, though the suites of its largest app run
  a real Core. The price was put with the ask: a break between the two shows in the build of the push,
  and in an app that the plan names and the slice didn't change, the next time its tests run. **A
  session that merges by hand goes by the same rule** ("Agree"), and not by every component that its
  rebase touched. It runs the tests itself on what it pushes, and never goes by a sub-agent's word that
  they are green, since a push on such a word once cost a red build.
- **A component's name says its app, `<app>:<part>`, and its `cwd` where it is** (2026-12-27). No
  setting stands beside it: "What I do think could work is that we create a naming scheme that AI
  workflow understands. … And then depend on the cwd for the real folder. The : is not ideal, but
  it is very very obvious." A dot was the second choice, and a `/` was not wanted, "because that
  could be interpreted as just being a folder reference". A name without a colon is the root app's,
  which is an app like the others. **For a file in an app's folder that is in none of its
  components a gate runs the app alone** (2026-12-28), and not the root's components beside it,
  though in PilotApp the root's lint was all that checked the links of such a page. A docs folder
  or a library is made a component of its own: "Docs and libraries get components in groups of
  their own, such as `docs:projects`."
- **The writer reads the phase digest, not the whole plan or `verification.json`** (0.9.7, T4).
  Rework was 9 % pooled with the consult counted apart (0.9.15), too little for a whole-plan read
  to pay for.
- **No `kc` verb for repo sync** (`kc project <verb>`, `kc env sync`, `kc repos`): preflight's own
  git sync (0.9.13) is the answer; the operator's editor entry point is a user-level task.
- **No two-stage doc phase, no hand-over stages, no prose sub-agent in the doc phase**: 0.9.14's
  coordinator + `doc-unit` split was read on nine slices and reverted (2026-09-05,
  `docs/research/doc-phase-read-2026-09-04.md` § 5–6) — about 2x per phase of shipped work at
  matched size, ≈ 1.5x per file, 22 % of its spend lost to waiting; a fresh session working from
  a hand-over brief re-orients regardless (the unit was that measurement), and
  `kubecoder:file-editor` nets ≈ 0 against the edit turn it replaces. The doc phase is the 0.9.13 single
  writer plus the reconcile step, the no-tool-call wait line and the unverified-claims
  self-report; batched page reads are the one open A/B, the operator's option.
- **The close-out report is triaged at the source** (0.9.57–0.9.59, ruled 2026-09-29;
  `docs/research/close-out-triage-plan-2026-09-29.md` § 5 has every decision): the author of an
  entry labels it and a table in `close_out_routes.py` routes it — no author and no agent picks a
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
- **A loop goes on from a newer installed plugin by itself, and no version is pinned for a run**
  (2026-12-31, as the Fieldnotes reconciler proposed it). A loop that finds a newer one "before a
  dispatch mid-run, with no round in flight, goes on from the installed version's path by itself, as at
  a resume, in both run_loop.py and plan_loop.py; its log names both versions, and it bails only when
  that relaunch fails". The ground: 28 reports from 8 repositories in ten weeks, each stop cleared by
  the same relaunch, and the run standing still until a session made it. Pinning is out "since the
  agents always load the installed plugin", whatever version the loop runs from.
- **A full test run stops at Pilot's halt, and the run picks up where it left off** (2027-01-01). The loop
  "looks for Pilot's halt file before a full test run and between its commands, as it does before a
  session", and "the greens of the commands that ran are kept, so the resume does not run them again", as
  the Fieldnotes reconciler proposed it. The operator added: "It's required that the run can pick up where
  it left off." So no origin is taken before that run goes on, which would cost what ran. The ground: a
  pause of PilotApp's slice 089 fell just before such a run, of 20 minutes to 2.5 hours, which was then
  interrupted by hand and left test databases behind.
- **A red that was measured as the phase's own stays one, though the gate is green on the resume**
  (2027-01-01): "where a resumed run's gate is green on the same tree on which the driver had measured a
  red as the phase's own, that red counts as a flake that was found, and the test-fixer gets it, with what
  was measured, before the phase is merged. Where the red was measured as older than the phase, it gets the
  close-out entry it gets today." The ground: a halt fell between the two on PilotApp's slice 115, which
  went out with a new test that failed in 1 of 5 runs, and mending that took a card, a session and a build
  of its own. A flake that only ever passed is still an accepted risk, by the ruling on a test-result
  cache below.
- **A build's red is the same one again by what it is red on** (2027-01-01): "a build's red is compared by
  its failed tests, or by its failed stage where it names none, before the run says that a phase was
  appended for it, in the ask and in the new phase's section of plan.md alike. A different red gets its own
  test-fixer round, and its phase the failing test's component as Target. The ask links the log of the run
  that ran those tests, not that of the first green component." The ground: three red builds in a row on
  PilotApp's slice 108, an image and two flaky tests. From the second on the run stopped, each time after
  half an hour of building, to say that its phase had not fixed "it". Reds of the full test run
  and of the gate before the push are still compared with one another by their suite.
- **The docs may be written on a base that lacks origin's commits, and the doc-writer is told**
  (2027-01-01): "where origin still holds commits that the doc branch's base lacks, the doc-writer's dispatch
  says how many, why the driver left them out, and which docs they changed, as the code-writer's and the
  acceptance session's dispatches do. Nothing else changes: no extra rebase and no stop." The ground:
  PilotApp's slice 104 wrote its docs 52 commits behind, its own doc plan changed on origin, and found out
  by chance. A base that falls behind while slices run side by side is how lanes work, and no fault to mend
  before the docs.
- **A sentence about behaviour that the planning adds to a criterion says which cases it covers, and the
  operator's own words are never narrowed for it** (2027-01-01): "a sentence about behaviour that the
  planning itself adds to a criterion, and that says 'a', 'each', 'every' or 'no', lists the cases it covers,
  those the phases name, or says which cases are left out. The plan-reviewer flags one that does neither. The
  operator's own words are quoted as they are: a limit on those is a question to them." The ground: one such
  sentence of AIWorkflow's slice 030 failed Acceptance twice, on cases the reviews had called remote, and four
  phases were appended for it.
- **A card asked for is looked up in the tracker by the run's own session, and the wrap-up gets no tracker**
  (2027-01-01): "before the report is rendered: for each entry that asks for a card, the session searches the
  tracker for its subject, open and closed cards both. The section the operator reads then names the card it
  found, with its state, or says there is none. Where a card already holds the fault, the proposal becomes a
  comment on that card. Where a card ruled the other way, the section says so. The project it names is one the
  tracker has. The wrap-up still gets no tracker." The ground: PilotApp slice 055's report asked for a card
  that slice 054's had already led to, and for a bigger volume, which another card had ruled out.
- **A card for something outside the slice and its repositories gets no parent, and where such a fault is
  urgent a Pilot project is offered for it** (2027-01-01). The parent, as the Fieldnotes reconciler proposed
  it: "docs/pilot.md § Cards parents to the brief's ticket the slice card and the cards for work that belongs
  to the slice or its repositories. A card for something outside them that the stage came across, such as an
  infrastructure fault filed in another project, gets no parent." The ground: a planning found production's
  Elasticsearch down, and the card for it became a subtask of an epic that it had nothing to do with. The
  operator added the project, and ruled when it is offered: "I'm not too interested in whether or not it's a
  large project. It's more about priority for me. If we're, rightly, saying that such a thing should not be
  solved in the project, but it is urgent, then offer the project. This is only about our ability to action
  something. If it becomes a card, we (the agent in that project) loose control over when it's actioned. If it
  creates a project, we have keep control. (Well, unless the operator refuses the project. If it's a small and
  straight forward thing, an unattended project would be fine. Maybe do offer this as a choice?)" That the
  stage recommends the unattended project where the fix is small and straightforward is Pilot's reading of
  their last two sentences, not their words.
- **Cross-session messaging in headless sessions is kc's switch**, off by default
  (`crossSessionInbound: refuse` + deny `ListAgents` only; `SendMessage` kept for a session's own
  sub-agents). The plugin passes nothing — no agent-frontmatter `disallowedTools`, no kc
  `--settings` pass-through.
- **A project's primary repo is never its spec repo** (2026-10-09). The run loop's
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
- **No test-result cache keyed on tree state in kc** (2026-10-24): "it will bite" — a suite's
  result rests on more than the tree (a database not reset), and nobody can tell why a suite did
  not run. The ruling is kc's, not the plugin's (the operator, 2026-11-04): inside a run the driver
  takes any green an earlier gate of the run recorded on the same tree, a `test` across a change of
  Markdown alone too, or of Python comments and formatting, or of docstrings in another component's
  files, and in the gates after the full test run (the wrap-up's, the one before the push and the
  fixes pass's) any green of a component none of whose files changed since that run. The writer's
  own run of a phase gate, which it took for a while, went with the gate's move out of the writer.
  A flake that passes there is an accepted risk, not a cost to design for: a second run can pass it
  just the same, and CI catches it.
