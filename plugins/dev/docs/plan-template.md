# The plan template — plan.md and verification.json, mechanically

The concrete shape of a slice's `plan.md` and `verification.json`, settled so every author —
the `/dev:plan-slice` stage seeding the header, the plan-writer completing it, agents
appending phases mid-run, the operator editing at will — produces a doc `run_loop.py`'s parser
drives without nudges. Semantics (who writes which section, review charter, loop mechanics) are
[plan-loop.md](plan-loop.md) and [run-loop.md](run-loop.md); this doc is the shape. Sanity-check
a plan with `run_loop.py run <slice-dir> --dry-run` — it parses, resolves every `Target:`, and
prints the gates and the pushes, touching nothing but a `github:` target's scratch clone, which it
clones or syncs.
Run from the spec repo, it resolves the Targets in the one code repo whose `.aiworkflowrc` names
that spec repo, and stops with "run from the code repo" when none or several do.

## plan.md

```markdown
# Slice NNN — <one-liner: what ships when this slice is done>

## Requirements / rulings

<!-- Seeded by /dev:plan-slice's plan-preparer, the operator's rulings added as they
     come, in the operator's words; authoritative on intent.
     /dev:run-slice appends mid-run operator answers here. A ruling that corrects
     an earlier one REPLACES it in place — no correction-chains; the round
     history lives in plan_review_r*.md. -->

- R1–Rn: slice.md's numbered requirements, verbatim, by reference
- Ruling (YYYY-MM-DD): …

## Ordering constraints

<!-- Only what is genuinely ordered beyond "producers before consumers". Often empty. -->

## Push holds

<!-- Optional; almost always absent — omit the heading unless a ruling holds a push. One
     bullet per held repo, `- ../SiblingRepo — <why this run must not push it>`, target
     written as a phase writes its `Target:`. The driver does not push it and reports it
     held instead. -->

## Push order

<!-- Optional; omit the heading where the order of the pushes does not matter and the
     driver may make them. One bullet per repo, in the order they go out, every repo the
     slice pushes named, target written as a phase writes its `Target:`, and one more
     where a session has to make the pushes:
       - ../SiblingRepo — <why it goes before the next>
       - by hand — <why the driver cannot deliver this slice> -->

## Apps that run too

<!-- Optional; almost always absent — omit the heading unless this slice owes the tests of
     an app that it changes nothing of. One bullet per app, `- <app> — <what would break>`,
     one of another repo as `../<Repo>:<app>`. -->

## Driver rulings

<!-- Optional; almost always absent — omit the heading unless a ruling bends one of the
     driver's fixed rules. The machine-readable half of a ruling whose words stand in
     Requirements / rulings:
       - gate <target> — <substitute, or none> — <why>
       - accept <target> <lint|build|test> — <why>
       - prd <target> — <why>
       - proceed R<n> — <why>
       - rewrite R<n> <finding ids> — <why> -->

## Without a criterion

<!-- Optional; omit the heading unless a requirement goes without a criterion on a
     record other than a ruling. One bullet per requirement, or part of one, quoting
     its record:
       - R<n> — the preparer's Grounding: "<the line>"
       - R<n>, <the doc work> — the doc phase's: <doc plan path>, "<the line>" -->

### P1 — <title>

Target: <component>

<The phase: outcome, the few constraints the executor cannot figure out from the repo,
pointers into attachments/. Self-sufficient by reference — no inlined designs.>

### P2 — <title>

Target: ../<SiblingRepo>

<…>

## Not in scope

- …
```

The mechanical rules the parser holds every author to:

- **Every `###` heading is a phase heading** — `### P<id> — <title>` (em dash), id
  `[A-Za-z0-9]+`. Any other `###` line is a structure error the driver nudges back. All
  non-phase sections use `##`, and the driver parses exactly four of them — `## Push holds`,
  `## Push order`, `## Apps that run too` and `## Driver rulings` — each under a heading that may say
  more behind those words. Three more ride verbatim in every code-writer's digest —
  `## Requirements / rulings`, `## Without a criterion` and `## Not in scope` — and the rest it
  ignores.
- **A plan has phases,** but for `/dev:refactor`'s. That plan has none: the run's Refactoring
  appends them from its count, and the driver starts on a plan with no phases only where that
  count finds something ([run-tail.md](run-tail.md) § Refactoring).
- **Ids are free-form labels; document order is authoritative.** `P3a` inserted between `P3`
  and `P4` runs between them because of *where it sits*, not its name. Ids must be unique.
- **No phase delivers a change under the spec repo's `slices/**`.** The slice tree is never a
  phase's deliverable: the driver puts such a change back at the phase's merge
  ([run-loop.md](run-loop.md) § The plan is the queue), so a criterion resting on it can never be
  earned. A correction to the slice's own `slice.md` is made in planning, or left to the wrap-up.
  `--dry-run` flags a phase whose text names a `slices/` path.
- **`## Push holds` names the repos this run must not push** — one `- <target> — <why>`
  bullet each (em dash), target in the same vocabulary as `Target:` — a scratch clone no phase
  targets, such as a ledger phase's, is named `github:<owner>/<repo>`, and the driver never
  syncs a held clone. The plan loop enters one action per held repo in the close-out report at its
  exit 0. The driver pushes none of them, tells the acceptance session of them, and notes that entry (or
  writes it, for a hold added after planning; [run-loop.md](run-loop.md) § Driver rulings). A bullet in
  that section the parser cannot read is a structure error, not a skip — a hold missed silently is a repo
  the driver pushes. The section is absent from almost every plan.
- **`## Push order` is the order the slice's repos go out in**, where one has to be on `origin`, or
  its build over, before another: a deploy repo whose chart holds a key the app's build then pins, say.
  With no order the driver goes by path. It follows each push to its end before the next
  ([run-delivery.md](run-delivery.md) § Delivery).
  - One `- <target>` bullet each, in that order, with ` — <why>` after it where the reason is not plain.
    A repo's is any target in it; for the one the run starts from that is a component of its own (`root`
    where its manifest lists one).
  - It names every repo the phases target that no plan hold covers, and none that no phase targets but
    the one the run starts from, whose docs the run writes: `--dry-run` refuses any other list. A repo
    that only a phase added during the run touches goes last.
  - **`- by hand — <why>`** has the acceptance session deliver the slice, by the project's procedure
    doc, in place of the driver: a stage's first deploy, or pushes that interleave with something only a
    session can do. It needs `test_phase` on. It may stand beside an order, which the session then
    follows.
  - The driver reads the rows alone. **What it would read as another order than was written is a
    structure error**, as with holds: a bullet it cannot read, a row under another row, `by hand` said
    in prose or of one repo with no such row, a comment left open, and a section of prose alone.
- **`## Apps that run too` names the apps whose tests the full test run owes** beside those of the apps
  the slice changes ([project-contract.md](project-contract.md) § Several apps in one repository). The
  plan-writer names them, by its own rule on when ([plan-writer.md](../agents/plan-writer.md) § The plan),
  and so does a ruling that has one run.
  - One `- <app> — <what would break>` bullet each (em dash). An app of the repo the run starts from
    goes by its name, one of another repo as `<repo path>:<app>`, with the path as a `Target:` has it:
    `../SiblingRepo:core`. The root app is `root`. An app runs whole, so no bullet names a component.
  - Its repo is the one the run starts from, whether or not a phase works there, or one that a phase
    targets, and never the spec repo.
  - An app whose first component a phase has still to create (`Creates:`, below) can be named.
  - The driver reads the section again at each use, so an app added while the run goes counts.
  - In a repo of one app a bullet changes nothing, since that app runs whole.
  - **What would leave an app out with nobody told is a structure error**, as with holds: a list item it
    can't read, one with no reason among them, a section of prose alone, an app its repo doesn't have, a
    repo the run doesn't take in, and one app named twice. `--dry-run` prints each app it read.
- **`## Driver rulings` bends a fixed rule of the driver.** Each bullet has a fixed kind, then what it is
  about, then em-dash-separated fields. What each does in the run is [run-loop.md](run-loop.md) § Driver
  rulings and, for the last two, [run-tail.md](run-tail.md) § Slice review.
  - `- gate <target> — <substitute> — <why>` waives the driver's test gate for that target (`none` for
    no substitute);
  - `- accept <target> <verb> — <why>` has that red hold nothing up from the full test run on (verb
    `lint`, `build` or `test`);
  - `- prd <target> — <why>` authorizes Acceptance to run the promotion pipeline for it (a push needs no
    ruling, production included);
  - `- proceed R<n> — <why>` has the slice go on with slice review n's findings recorded, where the
    driver would otherwise ask the operator about them;
  - `- rewrite R<n> <finding ids> — <why>` says that those findings of review n, all in one bullet, were
    taken out of the commits that had them, so that none gets a fix phase.

  A target is written as in `Target:`. A sibling path or a `github:` target covers every component of
  that repo; a component name covers that component, and so does `<repo path>:<component>`, for one whose
  name another repo has too. The repo ends at the first colon after it, so `../SiblingRepo:core:backend`
  is the component `core:backend` of `../SiblingRepo`.

  **A `rewrite` and a `proceed` for one review stand beside each other**, a bullet each. The driver looks
  at the `rewrite` first, whatever the `proceed` says, and holds it against the commits: where the
  finding's repo still has all that the review read there, the run stops. The `proceed` then has the slice
  go on with the findings that are left. With the `rewrite` alone, those of them that the question named get
  one more fix round, and where the `rewrite` names all of these the slice goes on.

  A bullet the parser can't read (unknown kind, missing field, duplicate) or whose target doesn't resolve
  is a structure error, as with holds: a ruling missed silently is a gate the driver runs anyway. The
  prose ruling still goes in Requirements / rulings, in the operator's words; this is only its
  machine-readable half.
- **`## Without a criterion` quotes the record that lets a requirement go without one**, where
  that record is not a ruling (§ verification.json has them): one bullet per requirement, or
  part of one, the record's line quoted whole, even where it wraps in its source. The plan-writer
  writes it and the plan review holds each quote against its source, with whitespace and line
  breaks collapsed ([spec-tree.md](spec-tree.md) § Citing a line). The digests carry it to every
  executor and to the doc phase, beside the requirements/rulings ([run-phase.md](run-phase.md)
  § The per-phase round); the parser ignores it. The section sits before the phases and is absent from most plans.
- **`Target:` is the first line of every phase body** — a `kc project list` component name, a
  sibling repo path (`../SiblingRepo`), or `github:<owner>/<repo>` for a repo the environment
  does not check out: the driver clones it into `/work/scratch/<repo>` and from there it is a
  sibling path ([run-loop.md](run-loop.md) § The plan is the queue). A repo the environment
  checks out is refused in that form — name it `../Repo`. A `github:` repo without a
  `.kubecoder/project.yaml` has no gate, so its phases need a `gate` line under
  `## Driver rulings` — unless a phase declares that it adds the manifest (`Creates:`, below).
  A component name resolves in the repo the run starts
  from first, and there it shadows any sibling's same name (`root` is this repo's). A name this
  repo lacks is looked up in the sibling repos' own `kc project list`. A component of exactly one
  sibling lands in that repo and is gated there per component; one that several siblings have
  is a structure error, and the phase names the repo path instead. So is a component whose files
  another repo holds ([run-loop.md](run-loop.md) § The plan is the queue). The Target roots the
  executor's cwd, the driver's git operations, and the gate. Markdown decoration is tolerated
  (`**Target:**` with a backticked value), but the line carries nothing else. A phase without a
  resolvable Target is a structure error.
- **`Creates: <component>` declares that a phase registers a new component** — an optional
  line under `Target:` for a phase that adds a `kc project list` entry to the manifest. A phase
  that adds several, as one that generates a monorepo adds `root`, `backend` and `frontend`, has a
  line for each, or one line with the names between commas. The
  driver re-reads the component set at every plan parse, so the component is a valid `Target:`
  from the moment the creating phase merges; the declaration is what lets a *later* phase — or
  the creating phase itself — target the name before that: validation and `--dry-run` accept it
  on the declaration's word instead of failing against a manifest that does not hold it yet. A
  declarer stamped done whose component never appeared in the manifest is a structure error. A
  component registered in a sibling repo is declared on the phase that targets that repo
  (`Target: ../Repo` + `Creates: <name>`); later phases may name it the same way. A phase that
  gives a whole-repo Target (a sibling path or a `github:` clone) its first
  `.kubecoder/project.yaml` declares a component that manifest registers (`root` at least). The
  driver reads such a repo's gate from the phase's own tree at gate time, so the phase is gated
  by the manifest it adds whether it declares one or not. The declaration is what lets
  `--dry-run` print `gated once P<n> adds the manifest` for that phase and the later ones on the
  repo, and what lets a `github:` phase run without a `gate` ruling.
- **A declared name that another repo already has is not a `Target:`.** `--dry-run` fails on a phase
  whose Target is a component the plan declares with `Creates:` where a repo other than the one
  the declaring phase creates it in already has a component of that name, and names both paths.
  The phase would land wherever the name resolves, which need not be the repo it means. Nearly
  every repo has a `root`, so a new repo beside one meets this with its first phase. The way out is
  the path of the repo the phase means as its Target, this repo's own (`../<this repo>`)
  included. That phase is then gated by the repo's bare `kc project test`, and its `Creates:` line
  stays. This repo's own `root` is no such clash: `Target: root` means it, whatever `root` a phase
  creates in a sibling. Where the name is another component this repo already has, leaving it out
  of the sibling phase's `Creates:` does as well, since the bare name never reaches the sibling's.
  What the run itself does with such a plan is [run-loop.md](run-loop.md) § The plan is the queue.
- **`Review: <file>` declares a phase's review set outside its Target** — an optional line under
  `Target:` for a phase whose work lands where its Target's diff cannot show it, such as unpushed
  commits in `/work/scratch/<Repo>` clones kept in a ledger. The value is a path relative to the
  slice folder, to a file the phase writes as it commits: one clone and commit pair per line, the
  clone's absolute path and the commit's sha on the same line (a Markdown table row does), any other
  line ignored. **One sha per line:** a parent or base commit beside the phase's own makes the line
  ambiguous, and the driver hands neither on — it shows the line to the reviewer to sort out (slice
  055's ledger named each bump's parent). The slice review's diff carries the commits the phase
  added or changed in the file, and the review is told that the full test run did not cover those
  clones ([run-tail.md](run-tail.md) § Slice review). The name is the plan's; the driver knows no
  ledger file of its own. A commit or two beside a phase's own work, an edit in the spec repo say,
  needs no such file: the writer's verdict reports them, and the review reads them the same way.
- **`Never print: <paths>` marks material that never reaches a transcript** — an optional line under
  `Target:` for a phase whose diff carries what the slice or a ruling says is never printed: a key
  file, an encrypted key, a Secret holding the password to one. The value is one or more paths
  relative to the Target's root, comma- or space-separated. One in another repo that the phase
  commits in is written from that repo's root, never as `../<repo>/…`, which is refused.

  The driver holds them out of every diff it writes for the slice review, a gate's test-fixer and the
  doc phase, the phase's commits outside its Target among them. Those dispatches, and the wrap-up's,
  which is handed no diff, give the command shape that prints none of them: the diff with those paths
  held out, piped through `tools/redact_secrets.py`. A fix phase or a red phase the run appends on that
  Target carries the line too. A `kind: Secret`'s data needs no line: the driver stubs it in every diff
  it hands an agent ([run-tail.md](run-tail.md) § Slice review).
- **A skill the work keeps is named, never restated.** Where a convention a phase must keep is
  a skill's — a host style guide such as `kubecoder:jenkins-pipelines` — the phase names it as
  `` `<plugin>:<skill>` ``, or the requirements/rulings do for every phase. The roles have no
  skill listing; the driver hands the phase's writer and the slice review, and the plan loop
  the planners, the installed file for a name the plan carries
  ([agent-dispatch.md](agent-dispatch.md) § Spawning). A paraphrase of its rules drifts from it.
- **Another repository is cited as `github:<owner>/<Repo>`, never by a scratch path.** A
  `/work/scratch/…` or `../scratch/…` path names a clone in the environment that planned the
  slice, and the run may start in another environment that has no such clone. So a repo the
  environment does not check out under `/work` is `github:<owner>/<Repo>` everywhere in the plan:
  in a `Target:`, a push hold, a driver ruling and the prose. A file in it is cited as that and
  the file's path in the repo. The plan loop refuses a plan that cites a clone by either path
  outside its done phases; the scratch root named alone, or a `<placeholder>` where the clone's
  name goes, cites no clone ([plan-loop.md](plan-loop.md)). A done-record is not held to the
  rule, because it records the run's own scratch work.
- **`✅ DONE <date>` on the heading is the driver's stamp.** Only the driver writes it, after
  the merge lands. No agent ever stamps, and a done phase is skipped on every
  re-parse.
- **Done-records go under the phase's own heading** — appended below the phase text as plain
  paragraphs or lists, **never a new `###`** — in two parts, the summary first:
  1. a bold `**Done (P<id>).**` paragraph — what landed (the files and names that now exist)
     and the tests the writer ran on it (the phase gate is the driver's) — then a
     `Later phases:` line and **one contiguous list** of what a later phase must know: what is
     settled beyond the plan's text, the seams and harness it can use, what is owed or
     unexercised. About ten lines together.
  2. the record — the narrative, the witnessed reds, the fix rounds, the tests run — hard cap
     ~25 lines, settlements not narration.
  The run loop's phase digest hands later phases part 1 only; the doc phase's digest and the
  slice review read the whole record. Blank lines between the label and its list are skipped, and
  the list ends at the first one after that. A record without the `Later phases:` list, one with a
  bare label among them, rides in later dispatches whole (the driver's log names it), and a phase
  without the opener hands over its whole section.
  A find that affects a later phase is edited *into that phase*, where its reader will trip
  over it, not left in the done-record.
- **A phase is the gate, merge and rollback unit** — one branch, one gate run over every
  component the diff touches ([run-phase.md](run-phase.md) § The per-phase round), one merge,
  roughly PR-sized, and its size is the plan-writer's call. The review reads the whole slice at
  the loop's tail, not each phase. A phase *section* outgrowing ~a page overflows into
  `attachments/` (referenced, never inlined). No end-to-end
  testing phase and no auto-doc phase — the loop owns those; a phase's own tests ride the phase.
- **A doc task is a phase.** The loop's doc phase is auto docs only — the doc surfaces that
  already describe the changed behavior, brought up to date from the slice's diff — and it
  carries no slice task. So a requirement that *is* a doc change — a decision to close, a
  design fact to record, a page to correct — is a phase like any other work, with its own
  `Target:` (the spec repo resolves as a sibling, `../<SpecRepo>`), gated, merged and reviewed by
  the loop. A plan that hands such work to the doc phase is a defect the plan review flags — unless
  the project says otherwise: **where the project's slice-doc-plan doc (`.aiworkflowrc`'s
  `[doc_phase] plan`) gives a kind of doc work to the doc phase** — a decision ruled in the slice
  recorded as a row of the project's decision log, say — that kind is the doc phase's, as the doc
  plan says, and no phase writes it, but for a doc the run itself works from (the next bullet).
  It goes there on the doc plan's line, quoted under `## Without a criterion`, with no ruling,
  and the plan review does not flag it. The doc plan wins for the kinds it names and no others.
  When later phases cite a record's new id (a decision that supersedes another, cited by a
  supersession marker or a code comment), a phase targeting the spec repo, placed before every
  phase that cites the id, writes that record and allocates the id at append time. The later
  phases take the id from that phase's done-record, never from a number the plan names in
  advance.
- **A code phase may correct a doc the run itself works from.** Later roles of the run are handed
  or execute some of the project's docs: the `design_philosophy` doc, the slice-testing-strategy
  doc. Where the slice makes one of them wrong, the plan may give the correction to a code phase,
  ahead of the phase or the step that depends on it, Acceptance included, even where the doc plan gives
  that doc to the doc phase. The doc phase comes after the last code phase, the slice review and the
  wrap-up, and each of these would work from a stale `design_philosophy`. Acceptance comes after the
  docs, but it executes its doc as it stands, and no review reads what the doc phase wrote. The
  correction is part of the code phase's outcome, which names the doc and what it has to say, never
  drafted prose. A requirement that asks for it is earned by that phase like any other.
- **The plan carries no auto-doc content.** The doc phase writes from the slice's diff and the
  requirements/rulings — the rulings, in the operator's words, are the only steering it gets.
  A doc-deliverable section, drafted prose, or a doc-content attachment for it is a defect the
  plan review flags.
- **Rulings are living text.** A ruling that corrects an earlier one replaces it in place —
  never a correction appended after superseded wording. The same no-tombstone rule the code
  follows; git and `plan_review_r*.md` hold the history.

## verification.json

```json
{
  "items": [
    {
      "id": "V01",
      "area": "<subsystem or requirement cluster>",
      "description": "<outcome-level criterion, in the operator's wording>",
      "owed_after": "<optional: what the run cannot do that settles it — e.g. ../HelmCharts>",
      "owed_act": "<that act, as an imperative to the operator; none for a held push>",
      "owed_how": "<how they do it, and what shows it worked; none for a held push>",
      "owed_work": "<optional: the work after the act that settles it, and who or what does it>",
      "verdict": null,
      "rationale": "",
      "evidence": []
    }
  ]
}
```

- **Outcome-level, complete against slice.md's numbered requirements 1:1**, in the operator's
  wording. Add criteria freely; never drop or re-word a requirement without a ruling recorded
  in plan.md's rulings section. A premise that the plan-preparer's Grounding in the header
  settled as not holding is that record too: the requirement it leaves no work earns no
  criterion, and `## Without a criterion` quotes the Grounding line. A Grounding line that
  quotes a passage of the design record, or the operator's own words, putting part of a
  requirement on another slice is that record as well: the parts the line names earn no criterion
  here, quoted the same way, and a part it does not name earns one. A reading of the preparer's, said to be its own and not a ruling,
  is no record.
- **Evidence citations**, a path and the line quoted, never its number
  ([spec-tree.md](spec-tree.md) § Citing a line), where a criterion rests on a code fact the
  author verified this pass — the surviving anti-hallucination discipline. A planning-time
  citation goes in the criterion's `description`; `evidence` is the run's.
- **Coverage-preservation criteria are allowed** ("no coverage is lost; every deleted test has
  a named successor" — phrased as an outcome, never an inventory of paths). **Doc-truth
  universals are banned** (a criterion asserting prose claims hold everywhere).
- **A sentence about behaviour that the planning adds to a criterion says which cases it covers.**
  Acceptance rules a criterion by its text, on every case the words reach, a remote one too. So
  where "a", "each", "every" or "no" makes such a sentence speak of more than one case, it lists
  the cases it covers, those the phases name, or says which are left out. "A group that the
  session doesn't test again is told in its hand-back as not tested" reached every such group,
  where the phase meant those that a new rule spares: Acceptance failed it twice, and a run grew
  by four phases. A coverage-preservation criterion is no such sentence, since it is about the
  tests. The operator's own words are quoted as they are: a limit on those is a question to them.
- **A check compares a model's output exactly only on a ruling over its measured variance.** The
  plan-preparer measures how the output varies from run to run and puts the rates to the operator
  before the loop starts ([plan-preparer.md](../agents/plan-preparer.md), steps 2 and 3). A
  criterion, or a phase's own check, compares each field as that ruling says.
- **Every criterion is earned by the plan's phases.** One whose work no phase delivers — a doc
  change assigned to the loop's doc phase, which carries no slice task — is a planning defect
  the plan review flags, not a verdict Acceptance can write. Doc work the project's doc plan
  gives the doc phase (above) earns no criterion at all: that phase carries no slice task, and
  the doc plan's line, quoted under `## Without a criterion`, is its record.
- **`owed_after` marks a criterion the run cannot settle** because it waits on an action no role
  in the run may take: a push the plan holds (the hold's target exactly as `## Push holds`
  writes it, e.g. `../HelmCharts`), or, as free text, another operator action. Leave it out
  everywhere else, with the other `owed_` keys; almost every criterion has none. The plan loop
  seeds the close-out report's actions from it, so the operator's runbook carries them from
  planning on: the criterion goes in its hold's action, or in the one action of the act it waits
  on.
- **`owed_act` and `owed_how` are that action as the operator reads it**, seeded whole and written
  under `/dev:writing` (`${CLAUDE_PLUGIN_ROOT}/skills/writing/SKILL.md`). `owed_act` is its
  heading, in one line: what they do, and where, as an imperative ("Open a shared link on the live
  site in a private window"), with no criterion's id. `owed_how` is its body, in Markdown without a
  heading: what has to have happened first; the steps in their order, with the page, the job, the
  command or the commit each needs; what shows it worked, and what looks like a failure and is
  none; what to answer with. A criterion owed after a held push carries neither, since the loop
  words the push.
- **Criteria that one act settles share one `owed_after`, word for word**, and are one action. The
  first of them carries `owed_act` and `owed_how` for all. The same act worded two ways reaches
  the operator as two asks.
- **`owed_work` is for a criterion the act alone does not settle**: a run, a measurement or a
  commit has to follow it. It says that work and its vehicle, as a proposal does: "card: once
  production runs the slice, put the trial's five questions to production's data tools in fresh
  sessions, and settle V02 with the counts". It becomes the action's proposal. Without it, the
  action asks for the operator's word that the act has happened, and that word settles the
  criterion.
- **A criterion whose act nobody worded runs and settles all the same**, as those of every plan
  completed before 0.10.178 do: its action is headed by the `owed_after`
  ([close-out-template.md](close-out-template.md) § The document).
- **No other keys.** Both loops bail on an item key outside this schema.
- `verdict`/`rationale`/`evidence` stay empty at planning time — Acceptance checks items off
  (`pass`/`fail` with rationale and evidence), and the driver lets no slice past it with a criterion
  left without its verdict ([run-delivery.md](run-delivery.md) § Acceptance). A criterion marked
  `owed_after` whose offline half Acceptance has earned takes `owed` — never null, which reads as
  untested, and never free text — until the action it waits on settles it `pass` or `fail`. One without
  it is `owed` only between two acceptance rounds, while a push of the slice's is still to come.
- **A settled criterion keeps its `owed_after`**: it is the record that the criterion was proven
  after the run, not in it. Its `rationale` keeps what Acceptance wrote of the half it earned
  and ends with the sentence that names the action and the date it was settled
  (`Settled pass after ../HelmCharts, 2026-10-20.`); a rationale that was only a placeholder for
  what was owed (`Needs the display.`) gives way to that sentence. Its `evidence` carries, after
  Acceptance's, the operator's words or what was observed once the action had happened. The
  close-out session settles it with `close_out.py settle`, which writes the item in the file's
  own escaping and strikes the action that waited on it
  ([close-out-template.md](close-out-template.md) § The verbs); it never edits the item by hand.
