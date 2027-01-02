# `dev` plugin — changelog

Notable changes to the `dev` slice-workflow plugin, newest first. Entries below the plugin rework
are retained as history — they document the template-era workflow this plugin supersedes (when the
workflow was copy-and-fill templates rather than an installed plugin).

## 2027-01-02 — A card for something outside the slice gets no parent, and an urgent fault there is offered as a Pilot project (v0.11.16, AIWF-442)

Every card that a stage filed went under the ticket in its brief. A planning found production's Elasticsearch
down on 2026-12-23, and the card for it became a subtask of the PilotApp v1.1 epic, which then counted work
that was not its own. And a card was all a stage could offer for such a fault, however urgent, so when it was
dealt with was up to the project that got the card. The operator ruled both changes on 2027-01-01.

- **A card gets the ticket as its parent only where its work belongs to the slice or lies in one of the
  slice's repositories.** The slice card always does. Any other card gets no parent.
- **Where a fault outside the slice is urgent, the ask about it also offers a new Pilot project,** one that
  the operator defines with Pilot or an unattended one, beside the card and `No`. Priority decides, never
  size, and the section says why the fault is urgent.
- **The unattended project is recommended where the fix is small and straightforward.**
- **The stage starts the project that the operator picks,** before it carries out any other answer, the
  fixes pass included. It records the project's link and files no card beside it.
- **In the close-out such an entry is a decision with options,** where a card request has one proposal. The
  run records count an entry that became a project as `carded`.
- **A fault that is not urgent is asked about as before,** and so is every fault where no project can be
  started, as without Pilot.

**What a project changes:** nothing.

`pilot.md` § Cards has the parent, and § An urgent fault outside the slice has the project.

## 2027-01-02 — A card asked for in the close-out is looked up in the tracker first (v0.11.15, AIWF-439)

The wrap-up asks for cards and has no tracker, by design, and nothing after it looked. So whoever answered the
report had to search first. PilotApp slice 055's asked for a card for a fault that P-482 had held for a month,
and for a bigger database volume, which ANS-390 had ruled out. IntercomServer slice 004's asked for one beside
TA-2, which was Done, and for one in a project that the tracker does not have. The operator ruled the change
on 2027-01-01.

- **Before the close-out is rendered, `/dev:run-slice` looks each card asked for up in the tracker,** open and
  closed cards both. These are the card requests, and each other entry whose proposal files a card, an
  action's work after its act included.
- **The section then names the card it found, with its state, or says that there is none.**
- **Where an open card holds the fault, the proposal becomes a comment on it,** `Comment on P-482, no new card:
  …`. The continuation puts the entry's section on that card and files nothing.
- **Where a card ruled the other way, the section opens on that,** and the proposal follows it.
- **A proposal names a project that the tracker has.**
- **Without a tracker the report goes out all the same,** and says at its head that no card was looked up.
- **The wrap-up still has no tracker,** and no longer guesses at what one holds.

**What a project changes:** nothing.

`/dev:run-slice` § The close-out has the step, `close-out.md` § The continuation what the answer does.

## 2027-01-02 — Onboarding a repo with no code writes engineering discipline alone (v0.11.14, AIWF-441)

`/dev:onboard` writes the three docs that every later plan, phase and review is held to. In a repo with no
code it had only the design to ground them in. PilotStatusMatrix's came out of a headless run on 2026-12-18
with the design's handover restated as rules. They settled questions that were open, kept a behaviour that
the operator had since dropped, and had three rules nobody had ruled. Catching it took a second round, and
the first stays in a public repo's history. The operator ruled the change on 2026-12-31.

- **In a repo with no code the `design_philosophy`, test strategy and doc plan docs hold engineering
  discipline,** and point at the design where it stands with its amendments. They restate none of it.
- **A question the design leaves open, and a live check, are left to the first slice's plan** to put to the
  operator. No default settles one, and a headless run records no assumption for it.
- **The first slice learns of them in three places:** the `design_philosophy` doc says whose they are, the
  strategy doc says that there is no live check yet, and the onboarding's report names each question.
- **A model doc from another repo gives the form alone,** and none of its product's rules.
- **A repo with code is onboarded as before,** its live check run before it is written down.

**What a project changes:** nothing. A repo onboarded before this keeps its docs as they are.

`/dev:onboard` § 4 has the rule.

## 2027-01-02 — A criterion's sentence about behaviour says which cases it covers (v0.11.13, AIWF-450)

Acceptance rules a criterion by its text, on every case the words reach. In AIWorkflow's slice 030 the
planning had added to one: "A group that the session doesn't test again is told in its hand-back as not tested
on what it pushed." The phase meant the groups that a new rule spares. Acceptance failed the sentence twice,
on cases that the reviews had called remote. Four phases were appended for it, and 3 hours and 37 minutes of
the run's 7 and a half came after the first fail. The operator ruled the change on 2027-01-01.

- **A sentence about behaviour that the planning adds to a criterion lists the cases it covers, or says which
  are left out,** where "a", "each", "every" or "no" makes it speak of more than one. The cases are those that
  the phases name.
- **The plan-reviewer flags one that does neither.** It is a `blocking` finding whose proposal says the cases,
  so it goes to the writer's fix pass. Where the phases leave open whether a case is meant, it has options and
  goes to the operator.
- **The operator's own words are quoted as they are.** A limit on those is a question to them.
- **A coverage-preservation criterion stays as it was,** "no coverage is lost; every deleted test has a named
  successor" among them.

**What a project changes:** nothing. A plan that is already written is not read again for this.

`plan-template.md` § verification.json has the rule.

## 2027-01-02 — A claim about another repository is read at its origin in planning (v0.11.12, AIWF-440)

The plan-preparer checks what a slice's requirements rest on. Nothing told it where to read a repository that
the environment does not check out. So it took the Gitblit mirror, which copies GitHub once a night and does
not say how old its copy is. On 2026-12-27 a PilotApp planning asked the operator for a fix in
ModernAppTemplate that had been made that same afternoon. The operator ruled the change on 2027-01-01.

- **What another repository holds today is read at its origin,** with `gh api` or after a fetch, and
  `grounding.md` names the commit it was read at.
- **The mirror, a checkout nobody fetched and a finished slice's diff are for finding things,** never the
  evidence.
- **An origin that can't be read leaves the claim unverified,** with what refused the read.
- **A sub-agent of the preparer's keeps the same rule,** which its brief gives it.

**What a project changes:** nothing.

`plan-preparer.md` step 2 has the rule.

## 2027-01-02 — The doc-writer hears which commits on origin its base lacks (v0.11.11, AIWF-438)

The driver takes a moved origin in before the full test run, and leaves it out where the rebase conflicts. A
code-writer and the acceptance session are then told. The doc-writer was not. In PilotApp slice 104 the take
failed three times on one test file, and the docs were written on a base 52 commits behind. Origin had
changed 28 doc files, the doc plan that the writer executes among them, and it found that out by chance. The
operator ruled the change on 2027-01-01.

- **The dispatch says how many commits its doc branch lacks, why the driver left them out, and which docs
  they changed.** It names the project's doc plan first, then pages of Markdown, reStructuredText and
  AsciiDoc, 20 paths in all and the number of the rest.
- **The reason is what came of the driver's last try,** at a phase's start too, with how many commits came
  in after it. With no try on record the dispatch says why there is none, such as a hold of the plan's or
  `take_origin` switched off.
- **Each other code repo of the slice has a line of its own,** since a doc edit there is committed on its base.
- **The driver fetches before it counts.** Nothing is rebased and nothing stops, also where the fetch fails.
- **A dispatch whose bases lack nothing reads as before.**
- **On record:** `origin_tried` in the run's state, the last try per repo. A run that an older version began
  goes on, and its reason is read from `test_origin`.

**What a project changes:** nothing.

`run-tail.md` § Doc phase has the rule, `state-json.md` the key, and `run_doc_origin.py` is the new module.

## 2027-01-02 — A `Later phases:` list behind a blank line reaches the next writer (v0.11.10, AIWF-445)

A writer's dispatch has, of each earlier phase, the `**Done (P<id>).**` paragraph and the `Later phases:`
list of its done-record. The driver read that list up to the first blank line. So one between the label and
the list, which is ordinary Markdown, left the next writer the bare label, and the log said nothing. In
AIWorkflow's slice 029 three phases in a row had it, and what they had to say of the new module and its test
fixtures was found only by opening the plan. Of 1,666 done phases in three spec repos 250 have that blank
line. The operator ruled the change on 2027-01-01.

- **Blank lines between the label and its list are skipped,** however many, with the label bold or plain.
- **A label with no list behind it is a record without a summary.** The whole record rides in the dispatch
  and the log names it. Other text behind the blank line is the record's own, and is not taken for the list.
- **A blank line inside the list still ends it there.**

**What a project changes:** nothing.

`plan-template.md` has the rule.

## 2027-01-02 — A red build is held against the one before it by what it is red on (v0.11.9, AIWF-444)

A suite that is red again after its red phase is the operator's question. A build mostly has one row with
no component, since its failing tests pass when the driver runs them alone. So an image that did not build
and a flaky test counted as the same red. PilotApp slice 108 had three red builds in a row, each on
something else. From the second on the run said that "P8 was appended for it" and that the build "is red on
it again", and it stopped for an answer each time, after half an hour of building. No test-fixer had looked
at the new red. The operator ruled the change on 2027-01-01.

- **Two builds are red on the same thing where they share a failed test,** or a failed stage where neither
  listed a test. A build that lists its tests and one that lists none are two reds. The red of a full test
  run, or of the gate before the push, is held against a build's the same way.
- **Another red gets its own round of the test-fixer and its own phase,** also in the second build of one
  round of Delivery, and in another build of the same code. That build is then no proof that the first red
  came back, and the question says so.
- **Where part of a red is new, the question and the phase name what no phase was for.** Where neither build
  named a test or a stage they count as one red, as before, and both say that nothing shows it.
- **The phase's Target is the failing test's component,** also where the test passes here. Where the listed
  tests ran in two components it is the repository, as before.
- **The question links the run of each component that ran the tests,** and no run that had none of them.
- **An answer on a build's red funds a phase for that build's red alone.**
- **The fixes pass goes by the same rule** for the test-fixer's round and for what its question recommends.
- **A run that an older version began goes on.** What it kept of a red is compared by the suite, as it was.

**What a project changes:** nothing has to. A `follow` command can name the failed stages of a red build in
the file that `DEV_FAILED_STAGES` gives, one a line. Without them, two builds that list no test are the same
red.

`project-contract.md` § `follow` has the variable, `run-delivery.md` § Delivery the rule, and `same_red.py`
is the new module.

## 2027-01-02 — A phase's measured red is fixed, though the gate is green on the resume (v0.11.8, AIWF-448)

A red phase gate is measured, and a red of the phase's own goes to the test-fixer. A resume runs the gate
again first, and where that passed, the run dropped the red and merged the phase. On 2026-12-30 Pilot's
halt fell between the two on PilotApp slice 115, whose new test failed in 1 of 5 runs. The gate passed by
chance, and the slice went out with the test in it. Mending it took a card, a session and a build of its
own. The operator ruled on 2027-01-01 that such a red counts as a flake that was found.

- **The test-fixer gets that red before the phase merges,** where the resume's gate began on the tree
  that was measured. It is told what was measured and that the gate has passed since. A red that nothing
  placed goes the same way, as it does without a stop.
- **The round keeps its number,** so a stop never costs one of the three.
- **What the test-fixer hands back is taken as on a red gate.** Its `issues` go to the code-writer, also
  where the next stop falls before that session. Its `blocked` stops nothing, since the gate has passed
  on that tree.
- **A red older than the phase gets its close-out entry, once.** A stop between the measurement and the
  entry lost it before. Where the re-gate had been red, the resume's green gate now settles it with the
  entry.
- **On another tree the green gate stands,** as before, and so it does for a round that an older plugin
  measured.

**What a project changes:** nothing.

`run-phase.md` § The per-phase round has the rule.

## 2027-01-01 — Pilot's halt stops a full test run, and the resume goes on with it (v0.11.7, AIWF-443)

The run loop looked for Pilot's halt file before a session and not before a full test run. On
2026-12-25 PilotApp slice 089 was paused while a test-fixer worked, and the run went straight into the
next one, 20 minutes to 2.5 hours long. It was interrupted by hand, which left test databases behind,
and a stop in the middle lost every green of the repository it was in. The operator ruled the change on
2027-01-01: "It's required that the run can pick up where it left off."

- **The halt file is looked for before a full test run and before each of its commands.** That holds
  wherever the run is made, in Delivery's wait for the devlock too. The command that runs finishes
  first. The `halted:` line names the run and the command that it stopped before.
- **The resume goes on with that run,** under its number and on its step in Pilot. What ran does not run
  again. A red met before the halt is still the run's red, and the time is that of both parts.
- **Origin is not taken before a halted run goes on.** It comes in before the push.
- **Once a repository moved meanwhile it is a new run,** which takes the greens that still stand and runs
  a red again.
- **Each green is on record as its command ends,** so an interrupt, a kill or a timeout costs the
  command that ran and no other green. The run after such a stop is a new one, as before.
- **A command that changes the tree costs the others no green.** Each is held against the tree it began
  on, where one such command had the whole repository's dropped.

**What a project changes:** nothing.

`run-tail.md` § Full test run has the rule, and `run_sweep_course.py` is the new module.

## 2027-01-01 — Both loops go on from a newer plugin by themselves (v0.11.6, AIWF-221)

Every agent a loop starts loads the installed plugin. So a release stopped each running loop at its
next dispatch, with a `plugin_version` bail, and a halt that outlasted one cost a second launch. The
relaunch was the same each time, and the run stood still until a session made it: on 2026-12-23
PilotApp slice 102's run stopped four times. The operator ruled on 2026-12-31 that the loop makes that
relaunch itself.

- **A loop that meets a newer plugin goes on from it,** at its start and before a dispatch. It is the
  run loop, its fixes pass and the plan loop alike. The installed copy of its script takes the same
  process over, with the options of the launch, and the log names both versions. A detached loop keeps
  its pid, so a session's `wait` goes on through it, and the `next:` line then names the newer copy.
- **It bails only where that fails,** and the bail says why: the installed plugin is an older one, its
  copy isn't there or says that it is another version, or the newer loop ended before it had the run.
  What that one said is then at the end of a detached loop's log.
- **With a round in flight it still bails,** which is where a session ended without its verdict or its
  commit and the loop was to go back to it. Where that bail falls is AIWF-212's.
- **The plan loop's pass that was about to begin keeps its number** over such a move, as it does over a
  usage limit.
- **A loop that runs from a checkout** stays on it, as before.

**What a project changes:** nothing. A loop that runs on an older version stops once more at this
release, and is relaunched as before.

`run-loop.md` § Protocol invariants has the rule, and `newer_plugin.py` is the new module.

## 2027-01-01 — A loop's log that another session replaced is opened anew (v0.11.5, AIWF-447)

Once a slice's folder is committed, its `log.txt` is tracked. A `git stash` or a `git pull --rebase
--autostash` by any session in the shared spec repo then puts a new file at its path, and a loop that
ran went on writing to the old one. PilotApp slice 110's log lost its last 46 minutes that way: the
push, the build, the roll and all of Acceptance. The operator ruled the change on 2027-01-01.

- **Both loops look before each line they write,** and open `log.txt` or `plan_log.txt` anew where its
  path has another file, or none. A detached driver's stderr, which is the same log, does so too. The
  new module is `loop_log.py`, and `runner-state.md` § One driver per slice folder has the rule.
- **Where the log can't be opened anew,** as in a folder that was moved, the line goes to the file that
  was open, and the loop goes on.

**What a project changes:** nothing.

## 2027-01-01 — The names of the environment's variables are listed with `compgen -e` (v0.11.4, AIWF-449)

The plan-preparer and the plan-slice skill told an agent to list them with `env | cut -d= -f1`. `cut`
prints a line without a `=` whole, so of a value of several lines nearly everything comes out. On
2026-12-30 a planning's sub-agent ran it in an Ansible environment, and two SSH private keys landed in
its transcript. `compgen -e`, a builtin of bash, prints the names alone. The operator ruled the change
on 2027-01-01.

- **`agents/plan-preparer.md`** step 2 and **`skills/plan-slice/SKILL.md`**, where the continuation
  checks what a restart brought, give `compgen -e`.
- **The `kubecoder` plugin's kubecoder-env skill** says the same from its 0.19.7, with the form for a
  tool container.

## 2026-12-31 — After a merge, only the apps it touches are tested again (v0.11.3, AIWF-436)

Where others had pushed after a slice's full test run, the driver made that run again before the push,
over every app of the slice's and each that the new commits had changed. In PilotApp the largest app
alone takes 16 to 25 minutes of it. A project can now say which libraries each of its apps uses. An app
of the slice's then runs again only where the merge changed a file of its own or of such a library.

**A project that says nothing has its tests run as before,** but for the fix under "Beside it".

**What a project changes:** nothing, unless it wants this. Then it names a command in `.aiworkflowrc`,
once this version is installed, since an older one refuses a key that it doesn't know:

```toml
[apps]
libraries = "python3 scripts/app-libraries.py"
```

- **The command prints the folders and files that each app uses outside its own,** as
  `project-contract.md` § The libraries an app uses has it. Preflight's `run` profile runs it, and
  refuses one that gives no answer.
- **It lists libraries, and no app that a test suite only runs.** A break that comes from such an app
  shows in the build of the push. The operator ruled so, and `docs/settled-rulings.md` has it.
- **A procedure doc that orders tests of its own after a rebase** is followed as before. So one that
  orders the whole gate there keeps an acceptance session from saving anything.

**In a repository whose project says it** (`run-tail.md` § Full test run):

- **An app that the merge doesn't touch isn't run again, and nothing takes it for green on the merged
  tree.** The log, the slice review and Acceptance have it as not tested there, with the run and the
  commit that its results are of, and `state.json`'s `gate_sweep` has it under `kept`. What the slice
  itself changed of it since is run by the gate before the push.
- **An app that the full test run left out stays out where only origin changed it,** at the later gates
  and in the fixes pass too. It ran whole there before. One that others alone added since stays out of
  the run made again as well.
- **The slice's own change counts where it is by then.** Others can move a file that the slice changed
  into another app, or list its folder as an app. That app then runs whole, though the full test run
  didn't have it.
- **Where the driver can't tell, all runs that ran before,** and the log says why: the command gives no
  answer, or origin's commits can't be told from the slice's.

**An acceptance session that rebases and pushes itself goes by the same rule.** Its dispatch has a
command for each repository, `rebase_gate.py`, which names what to test again and which of the slice's
apps are spared. The session still runs the tests itself, and its hand-back names each spared app as not
tested on what it pushed.

**Two more kinds of app are named the same way,** and the session doesn't run them whole:

- one that the full test run didn't have and a gate of the driver's ran later, since the docs, the
  wrap-up or a later phase changed or added it. That gate ran before the rebase;
- any other that holds a change of the slice's on what is pushed: others moved the change into it, or a
  commit of the session's own changed or added the app.

This replaces the scope that AIWF-262 gave that gate (v0.10.116), every component whose files the rebase
changed, and nothing else of that ruling. Without the key the command names those components, and no app
as not tested.

**A run that is under way goes by the new rule** once its project has the key. In one that began before
0.11.2 the driver spares no app.

**The labeller is 1.3.1,** for the description of one outcome alone: `left_out` is also that of a gate or
a full test run whose apps all stayed as an earlier run had them. The labels already given stand.

**Beside it:** a gate after the full test run knows a changed file with an accent in its name for the
component that names it in `[[component_paths]]`. That component's old green was taken before.

**Not yet read:** PilotApp's first merges on it, once it names its command. Whole runs of the driver went
through it on a made-up repository, and the suites keep them.

## 2026-12-28 — In a repository with several apps, a slice's full test run is of the apps it changed (v0.11.2, AIWF-431)

PilotApp holds several apps by now, their components named `<app>:<part>`, as `core:backend`. The
plugin ran such components but knew nothing of apps, so a slice on one app had the suites of all of
them run before its review: 27 minutes in slice 108, of which the smallest app's are under one. It now
reads the apps from the names and folders that `kc project list` gives, with no setting for it.

**A repository with no colon in its components' names runs as it did,** but for the two fixes under
"Beside it".

**In a repository with several apps** (`project-contract.md` § Several apps in one repository):

- **What stands before a name's first colon is its app,** and a name without one is the root app's. An
  app's folder is the nearest one that holds all its components' folders. A file is the innermost
  folder's, and one in no app's folder is the root app's, `.kubecoder/project.yaml` among them.
- **The full test run is of the apps that the slice changed, each of them whole,** and of those that
  its plan names. A change in the root app runs the root app's suites alone, one to a library that every
  app uses too. The operator ruled both, and `docs/settled-rulings.md` has them.
- **A plan names an app that runs too,** under `## Apps that run too`, as
  `- <app> — <what would break>`. The plan-writer does so where a change to a library, or to an app's
  API for the others, isn't backwards compatible, and where the slice changes an app's commands in the
  manifest and nothing else of it. An app named while the run goes counts too.
- **An app that is left out is on record as left out, and nothing takes it for green.** The log, the
  slice review and Acceptance have it by name. The later gates leave it out until something of it
  changes, and then it runs whole. A run made again never leaves out an app that the one before it ran
  there. Where the driver can't tell what the slice changed, every app runs, and the log says why.
- **A gate gives a file in an app's folder that is in none of its components to every component of
  that app,** and no longer to the root's. A `root` that declares no tests or no lint hands them to the
  root app's other components alone.
- **Identical code and new migrations are looked at within each app.** The refactor check finds copies
  only where one app has two or more of them, so an `identical` entry of `allow` names the files of one
  app (AIWF-429). Origin's commits are left to the acceptance session only where both sides add a
  migration in the same app.

**What a project changes:** nothing, unless it wants this. Then it names its components `<app>:<part>`.

- A library or a folder of docs inside an app gets a component in a group of its own, as `docs:core`,
  where a change in it need not run the whole app.
- No app can be called `github`, which preflight refuses, nor by a number alone.
- An app that is left out is not tested before the push. What meets a break in it is the project's
  build, if that tests the apps that use a changed library, or the next slice that runs that app.

**A run that is under way has every component in its full test run.** `state.json` has `by_app` from a
run's start, and a run without it leaves no app out.

**The labeller is 1.3.0.** It reads a component's name with a colon in the output of a whole
`kc project test`. The counts of such a component went to the one without a colon above it, or nowhere,
and `kc`'s `[FAILED]` was lost for it (AIWF-428). A gate or a full test run that left every app out has
an outcome of its own, `left_out`. The labels already given stand.

**Beside it:**

- **A driver ruling can name any component of another repository,** as `../Repo:core:backend`: the
  repository ends at the first colon after it. The plan loop's check of the tools reads such a ruling
  as the run does. It held a repository that was waived a component at a time to its tools all the same.
- **`## Push holds` and `## Driver rulings` count whatever their heading says behind those words,** as
  `## Push order` does. With more in the heading the section was passed over, and a held repository was
  pushed with nobody told.

**Not yet read:** PilotApp's first run on it. Whole runs of the driver went through it on a made-up
repository, with the real `kc` too, and the suites keep them (`test_apps_whole_run.py`).

## 2026-12-28 — Every file and function of the plugin under the refactor check's bars, the run loop a class made of a module per step (v0.11.1, AIWF-426)

`run_loop.py` had 23,302 lines and its suite 35,692, so no session could read either whole. The
refactor check, tried on this repo, found 31 files over 1,000 lines and 44 functions at or over
qlty's complexity bar. They are all cut, and the check is on for this repo.

**A user of the plugin meets nothing new.** Every command keeps its path, its options and its exit
codes, and what a run writes and asks reads as it did. No assertion of the suites changed but for
the names of modules in it.

**What a project changes:** only what cites the plugin's own files.

- **A section of three contract pages may stand on another page now.** `run-loop.md` keeps the plan
  as the queue, the driver rulings, the close-out report and the steps Pilot shows. A phase's round
  is in `run-phase.md`, the steps from Refactoring to the docs in `run-tail.md`, and Delivery,
  Acceptance and the fixes pass in `run-delivery.md`. The keys of `state.json` went from
  `runner-state.md` to `state-json.md`, and how each label is decided from `labeller.md` to
  `labeller-rules.md`.
- **A script that imports the plugin's modules may find a name in another one.** The transcript
  replay is `turn_replay.py`'s, a Bash command's reading `turn_shell.py`'s, and the ops of a step
  `turn_steps.py`'s, all of them `turn_profile.py`'s before. Nothing hands a moved name on.

**Where things stand:**

- **`run_loop.py` is the command and `RunLoop`,** which inherits a class for each step and subject,
  each in a module of its own, `run_*.py`. `plan_loop.py` and `PlanLoop` are made the same way, of
  `planning_*.py`. No module imports either driver.
- **Delivery, the fixes pass's delivery, the close-out report's tool, preflight, the asks, the
  prompts, Pilot's steps, the labeller and the turn classifier** are each cut by subject too.
  `docs/architecture.md` has a line for every module.
- **The suites follow the modules.** What several of them use stands in `testkit_*.py`, and the
  driver is loaded once a process, with its stubs in one place.

**The labeller is 1.2.1** and labels as 1.2.0 does: both gave the same answer, byte for byte, over
1,200 transcripts of the home.

**This repo's own rules:** planning refuses while the check finds anything here, and
`docs/change-discipline.md` says how a commit outside a slice is checked. The doc phase splits a
page that it takes over the limit. The changelog and the folders of records are held to nothing.

**Not yet read:** the first real slice through it.

## 2026-12-25 — The run after its coding, redesigned: one green suite, one push the driver follows to its end, one session that rules the criteria (v0.11.0, AIWF-346)

After its last coding phase a run took 160 minutes at the median over PilotApp's 78 slices, ran the
test suites whole about five times and pushed twice, the second time with nothing reading the build.
Now everything that writes comes first, on a suite that was green before the review read it, and the
driver delivers alone. The order: Refactoring, Full test run, Slice review, Wrap-up, Doc phase,
Delivery, Acceptance, close-out. The rule under all of it: what a command and its exit code decide is
the driver's, and a session is dispatched only for a judgment. The account of the run is
`run-loop.md`, what a project writes is `project-contract.md`, and the specification with its rulings,
its reviews and the 17 runs of its rehearsal is `docs/research/tail-redesign-plan-2026-12-23.md`.

**A run that an older plugin took past its coding phases is refused** (`protocol_failure`,
`run_tail.py`), with nothing of it touched. The stop says how it is finished, and that is never by
installing the older plugin again. One still in its coding goes on, with the new steps after it.

**What a project changes:**

- **`[delivery]` in `.aiworkflowrc`** names the commands that check a push, make it and follow its
  build. Without a `follow` the acceptance session pushes and waits as the test phase did. The table
  needs `[devlock] take_origin = true`, which needs no lease and no test phase any more.
- **A component whose `cwd` lies outside its repo is no `Target:` any more** (AIWF-337). Take it out
  of the manifest, give the other repo a manifest with its commands, and target `../<Repo>`.
  Preflight warns, the dry run says what to write, and `/dev:onboard` puts none there. Until it has
  moved, its suites and its greens stand with the repo that holds its files (`held_elsewhere.py`).
- **A plan can give the order of the pushes, or a delivery by hand** (`## Push order`), which the dry
  run validates.

**The full test run** is the gate sweep, and the completion consult behind it is gone.

- **The driver routes a red itself** (`red_run.py`). A red suite goes to the test-fixer, whose verdict
  says where it belongs. The slice's own red, a red lint and a red build become a phase, one a command
  at most, which spends no generation. What is older than the slice is noted with a card request, and
  the run goes on. A command red again after its phase is the operator's question (`red_question`).
- **The slice review starts on a full run with no red, and that run stands.** No later commit has the
  suites run whole again, only origin's commits taken in since, in the repos they came into. The
  reviewer also holds the done-records, and what each phase depends on, against the diff.
- **A test-fixer that is `blocked` on a red which passes on the same tree stops no run** (AIWF-335).
- **What a phase commits outside its Target is the slice's in every way** (AIWF-342): tested, gated,
  pushed, and handed to the review and the doc phase.

**The wrap-up and the docs come before the push.**

- **The wrap-up has the consult's jobs**: it reconciles the close-out report, fixes mechanical residue,
  and settles what is owed before the push, each entry fixed, cleared (`close_out.py note --clears`)
  or left to the operator (`--unsettled`). Its commits are gated on branches of their own, tests in a
  sibling repo too. A red there is held against a run on the base without them, and leaves the wrap-up
  out where it is theirs.
- **What is still owed when the slice would go out stops the run** (`owed_hold`, `owed.py`), but for
  an action whose check holds. That is an entry due before the push or in a sensitive area, and no
  longer every `severe` one.
- **The doc phase** writes from the wrap-up's commits too and is merged locally, with no gate, push or
  lease of its own. It runs again for every phase that merges later.

**Delivery** (`delivery.py`) gates every repo of the run over what was written since the full test run,
runs the project's checks over the range to be pushed, takes origin in, takes the dev lease, and pushes
one repo at a time, following each build and rollout to its end with no agent waiting.

- **A check that fails holds the push** (`delivery_hold`). `Accept it` answers a hit that is none, and
  the check itself reads the answer. A commit that must not go out is taken out of the history
  (`history_rewrite.py`), and the driver's record follows the rewrite.
- **A slice cannot take a check off its own pushes** (`check_table.py`). The checks are those of
  origin's last commit beside today's, and what a slice leaves unpushed keeps its own. `others` are the
  checks of a repo with no entry, and a push that no check reads is said to be one.
- **A red build is routed as a red full run is**, and one nobody settles is the operator's question
  (`delivery_red`). A build is made again by an empty commit that the driver pushes, never by hand.
- **After a failed rollout only what answers it goes out**, until acceptance has looked at it. One that
  is still broken as the run ends is an action of the operator's in the close-out.
- **Every commit that reaches origin is followed to the end of its build**, whoever pushed it, but for
  what an acceptance session pushes itself.
- **Asked before anything goes out**: commits that another run left on a base (`another_run`), and, in a
  run started with `--ask-push`, each repo whose push deploys and that nobody was asked about
  (`push_ask`). `/dev:run-slice` passes it with auto pilot off.
- **Never put back**: a commit or a branch that somebody took off origin. An action to push by hand
  has the checks that have not read those commits, as lines to paste (`by_hand.py`).

**Acceptance** is the test phase without its push and its wait, and every project has it.

- **A project with no test phase has its criteria ruled too**, from the code and the suites, in the
  consult's place. Nothing of a slice ends without a verdict.
- **It is told what was delivered and by whom**, a failed rollout first. A criterion that needs a repo
  still held back is `owed` to its push.
- **The dev lease is let go while a phase that acceptance found is written**, reviewed and documented.
  Such a phase goes through the review, the docs and a delivery of its own, and `run_phase` says
  `acceptance` where it said `test`.

**The fixes pass delivers as a run does** (`fixes_delivery.py`): one gate, the same checks, one push a
repo, followed to its end. What cannot go out is left out and carded, with the branch that keeps it. It
stops with exit 4 and a document on a check, an owed entry, a red build and a failed rollout, and the
same command takes it up. The fixes stand on `phase/<slice>-fixes` until they are out.

**Stops, resumes and what is not the run's.**

- **Nothing is thrown away.** What a driver takes out of a repo that no verdict lists gets a branch
  `aside/<slice>-<step>` or a copy in the slice folder's `set-aside/`, and the report says where
  (`put_aside.py`). A wrap-up that is left out has only its own writes taken back (`take_back.py`).
- **What came in over a stop is told in one place** (`over_a_stop.py`), before anything runs: an edit is
  put aside, a commit stays, a detached one gets a branch, and a base that was rewritten is a stop.
- **A commit is known by its author, second and subject** (`slice_commits.py`), so a rebase makes none
  of the slice's a stranger's.
- **A question nobody was asked is put by the next start that can**, and a round that a stop interrupted
  is finished before a phase added over the stop runs.
- **A project's command ends with every process it started** (`project_command.py`), one that a killed
  driver left behind included. The contract's `trap` exits 143 and no longer 1, by which a `follow` that
  somebody killed read as a red build.
- **A stage pushes no code repo's commits to a topic branch.** What is not out when a turn ends is kept
  as a git bundle in the folder Pilot's brief names, and the slice's next start takes it back in
  (`pilot.md` § Commits that are not out).

**Beside it.** The steps have the operator's names in Pilot's list, the log, the stops and the report,
and Delivery and Acceptance are new kinds whose estimates start empty. The labeller is 1.2.0: it reads
the new order, and an older run's labels stay as they are. The prompts are a module of their own
(`run_prompts.py`), `Bailout` and `Halted` another (`loop_errors.py`). The report's tool has `unstrike`,
and refuses a strike on a commit no repository has. A secret that a writer meets comes out of its own
commit, or stops the run where a base has it. The wrap-up, the test-fixers, the fixes pass and
Acceptance are told of the project's change-discipline doc, since no review reads what they commit.

**Cards**: AIWF-322, AIWF-329, AIWF-335, AIWF-337, AIWF-342, AIWF-347.

**Not yet read:** the first real slice through it.

## 2026-12-23 — A phase that merges origin is gated and reviewed on the slice's own work (v0.10.187, AIWF-358)

PilotApp slice 091's last phase merged 60 commits of origin's. Its gate selected 5,491 backend and
1,047 browser tests by the 231 paths those commits had changed, ran them all as one command, took 59
minutes, and was cut off at the hour on its second run. No test showed a fault in the slice.

- **A phase whose branch merged origin's commits selects by the slice's own changes.**
  `DEV_CHANGED_FILES` lists what differs between the origin commit the branch took in and its head:
  76 paths for that phase, by a replay of its merge. Every other phase's list is as it was. The full
  suites run on the merged tree at the sweep, and catch what this leaves out.
- **Where `root` declares no tests, a `Target: root` gate runs each component's tests as a command
  of its own,** each with its own hour, its own list of failing tests and its own entry in
  `gate_projects`. It was one bare `kc project test`. A re-gate runs the red components alone, the
  measurement on the merge base runs those and nothing else, and the sweep takes the green ones on
  the same tree. A `gate` ruling on one component now holds there too.
- **Root's lint still falls back to the bare `kc project lint`.** It takes minutes, and no gate has
  met the hour over it.
- **The slice review reads what such a phase did itself.** Its section was the whole landed range:
  172 files for slice 052's P19, of which 22 were the phase's. It is now the phase's head against
  git's own merge of the two sides, so the conflict resolutions and the phase's own edits. Both
  sides of a conflict are on the removed lines, git's list of the conflicts stands above, and the
  section says that origin's commits are left out. A phase already landed keeps the whole range.
- **The redactor reads a file with conflict markers in it.** Such a diff can hold a conflicted
  `kind: Secret`, and the markers hid its data lines from the redactor. Each side of a conflict is
  now read as a file of its own.
- **The contract no longer has a selection run on one process.** How many workers it takes is the
  project's choice, and a project whose full suites take a lock has its selection take it too. The
  operator: "Single worker runs circumvent the lock. The lock is there to manage load on the
  system." A run of the listed failing tests, `DEV_RERUN_TESTS`, stays on one process.

## 2026-12-23 — The dry run fails on a created Target another repo already has (v0.10.186, AIWF-332)

3DHouse slice 001's P1 was to generate the app and its `root`, and the deploy repo beside it already
had a `root`. The dry run resolved P1, P2 and P5, all of them app work, to the deploy repo and exited
0. Reading its lines by hand caught it.

- **`--dry-run` fails on a phase whose Target the plan declares with `Creates:` while another repo
  has a component of that name.** The message names both paths, and the Target to write for each
  repo: its path, this repo's own included. What counts as another repo is held against the one the
  declaring phase creates the component in.
- **Several siblings with the name fail it like one.** That plan used to pass as `created by P<n>`.
- **`Target: root` keeps meaning this repo's `root`,** so a plan whose phase gives a sibling its first
  manifest, `Creates: root` in it, passes as before.
- **The run stops only on what would land in a sibling it should not.** Where the creating phase
  merged without registering its component and a sibling has one of that name, the next phase on it
  ran in the sibling; the run now stops on the plan first. It goes on where the name will be this
  repo's own when the phase runs.
- **A phase may declare several components,** a `Creates:` line for each or one line with commas. Only
  the first line was read, so a phase that generated a monorepo could declare `root` or `frontend`,
  and a later phase could not target the other.
- **A phase on this repo's own path is no longer told that it works in a sibling repo.**

## 2026-12-23 — `slice.md` quotes the operator's words and the requirements, and cites the rest (v0.10.185, AIWF-330)

A `slice.md` that quoted the record whole was every planning role's heaviest read, and it grew while
the slice waited. PilotAppSpecs slice 079's was 106 KB, about 70 KB of it design pages copied from
the same repo, and its preparer alone spent 269k tokens. RecipeImportServerSpecs slice 003's was 74
KB for a thin ask.

- **`/dev:triage` quotes only the operator's own words and the requirements.** The rest of the
  record is cited by its file and a quoted anchor line: a design page, a card's diagnosis and
  comments, triage's research. Ruled wording the decision record holds is still cited by its id and
  commit (0.10.133), and a page still being edited is cited with its commit too.
- **What is cited stands in a committed file the slice's roles can open.** What no such file holds
  goes into the raw dump first, triage's own research comments among it.
- **The dump stays where a `slice.md` cites it.** It was deleted once its batch was filed, and
  PilotAppSpecs wrote `triage_2026-12-04_raw.md` four times. A second run on a day now takes a name
  of its own.
- **`find_quote.py` checks the anchors and the quoted passages before the commit.** `slice_cards.py`
  still checks a card quoted in full, which is now one that holds nothing but the operator's words.
- **A stage session that rules on another backlog slice does the same**, in that slice's `slice.md`
  and in `incoming_rulings.md`: the operator's answer, what it requires and the card's ask are
  quoted. The ruling, its ask and the rest of the card are cited, the card from `card_<ID>.md`,
  which the session writes into its own slice's folder.
- **The preparer, the plan-writer and the plan-reviewer open a cited source at its line** where they
  need its words, and never the file whole. `spec-tree.md` § Citing a line says how a citation is
  followed, and that a file of a slice's folder is cited by the slice's number.
- **`close_out.py fold` still appends its entry whole:** the entry is the ask itself.

## 2026-12-23 — A sentence that wraps in its source is quoted whole (v0.10.184, AIWF-334)

A citation had to be a fragment that sits on one physical line of its source, since the roles search
with `grep -n`, while prose wraps at about 100 columns. All three planning roles of KubeCoder slice
259 named the cost, a MyDownloads code reviewer rewrote its review twice into fragments, and
`plan-template.md` asked for "the record's line quoted whole". This replaces the one-physical-line
half of 0.10.127's rule. The other half stands: a code line holding double quotes goes in a backtick
span.

- **A quote is compared with its source with whitespace and line breaks collapsed on both sides**
  (`spec-tree.md` § Citing a line). Nothing else is collapsed: a blockquote's `>` or a comment's `#`
  at the start of a line still counts.
- **`find_quote.py <file> '<quote>'…` is the check**, for the author of a citation, whoever follows
  it and the plan reviewer. It prints the lines each quote stands on now and exits 1 on one the file
  does not hold. A tool and not a command in the rule: `grep` reads one line at a time, and a
  pipeline that joins the lines first can no longer say where the quote stands.
- **The code-writer finds a cited line with it,** and the plan reviewer holds the quotes under
  `## Without a criterion` against their source the same way.
- **The CLIs of `asks.py` and `close_out.py` read a quote over the author's own line breaks,**
  inside its paragraph, list item or table row. They paired quote marks a line at a time, so a
  sentence quoted whole over two lines could be refused for the text between it and the next quote.
  An escaped or cut-short quote that wraps is now refused as well.
- **The labeller is 1.1.1:** a Call that runs `find_quote.py` is a read. Nothing is relabelled.

## 2026-12-23 — A planning with nothing to ask says what it cut and moved (v0.10.183, AIWF-339)

A planning whose preparer has nothing to ask registers no document, and its last message was one line,
so what the plan left out reached only `plan.md`'s readers. RecipeImportServerSpecs slice 006 left out
three things and pulled three forward from slice 005, and Pilot found it by opening `plan.md` by hand.

- **A `/dev:plan-slice` planning that registered no document in any turn closes its last message with
  one paragraph.** It names what `## Not in scope` cuts and what the plan took from or gave to
  another slice, each with its ground. Where there is neither, it is one sentence saying so.
- **The line with the plan's path and its phases stays first, whole and on its own.** The paragraph
  comes under it, after a blank line.
- **Every other turn of a stage still ends on its one line.**

## 2026-12-23 — Planning asks for its environment's restart after a config change (v0.10.182, AIWF-331)

`/dev:plan-slice`'s continuation pushed an environment change and said a restart was never the route,
while the plan loop's check at GO holds the planning's own pod to that change. 3DHouse slice 001's
planning wrote and reviewed its whole plan, bailed `missing_tools`, and needed an action, a restart
and a third turn. A change of secrets alone was not checked at all: in RecipeImportServer slice 003
the plan-writer found three unset ones by running `env`.

- **A pushed change that brings a tool, a service, a secret or a checkout ends the turn on an
  `action`: restart this environment.** The loop is launched by the continuation after it, once it
  has seen that what the change brings is there. A stage never restarts its own environment, since
  that ends its session. The operator or Pilot does it. This replaces 0.10.130's "never the route".
- **`kc env check` passes the config before it is pushed,** so that the restart is not refused.
- **The plan loop's check at GO bails `missing_secrets`** where the host's `config.yaml` declares a
  secret the pod lacks: a variable of `secrets:` that is not set, a file of `secretFiles:` that is
  not there. It goes by the name and the path, and reads no value. It holds whatever the plan
  targets, and a waiver of all the host's gates lifts it, as for tools and services.
- **The run loop does not check secrets,** at its start or in `--dry-run`: the run's environment is
  made from the branch that declares them.
- **The seed of a new deploy repo is proved by its chart's type:** `helm template` for an application
  chart, `helm show chart` for a library chart, which helm refuses to template. A seed whose tool the
  planning's environment does not run yet is proved after the restart.

## 2026-12-23 — The commit that records a ruling keeps to the project's change discipline (v0.10.181, AIWF-320)

A project's change-discipline doc can say what has to move in the same commit as a planning ruling,
as PilotApp's does for a ruling that splits a feature. The plan loop's dispatches name that doc, but
the step of `/dev:plan-slice` that writes the ruling did not. In PilotApp's slices 031, 054 and 077 the
plan-writer found the missed move later, and in two of them it was first given to the doc phase.

- **Whoever carries the operator's rulings into `plan.md` reads the doc first,** the session or the
  sub-agent a large ruling goes to. It is the file `.aiworkflowrc`'s `design_philosophy` names.
- **What the doc says a ruling moves with it is done in the ruling's own commit,** never left to the
  plan-writer or the doc phase.
- **A project that names no doc plans as before.** Only the run's preflight requires the key.

## 2026-12-23 — A weekly limit halts the loop and names its reset (v0.10.180, AIWF-327)

The weekly limit ended the code-writer of PilotApp slice 074's P4 before Pilot had written its halt
file. The driver knew the session limit alone, so it spent the nudge and two recoveries on the same
rejection, bailed `blocked` and had the stage diagnose it.

- **A session that ends on any usage limit but the session limit halts the run:** exit 7, with no
  bail and no nudge. The `halted:` line names the limit and its reset, `resets 2026-12-10T11:00+01:00`.
  A nudge that ends on one halts the run too.
- **The same command resumes it.** The round keeps its number and nothing is counted. A role that
  reattaches carries on in the session that met the limit. A resume before the reset halts again.
- **The plan loop halts at every usage limit,** the session limit included, since it has no wait. The
  pass gives its round back, and what it left uncommitted does not refuse the rerun.
- **The session-limit wait sees its notice again.** `kc` writes no reply for a turn that failed, so a
  rejection reached the driver as an empty text and that wait could not start either. The driver now
  reads what `kc` prints for the failed turn. The wait itself is unchanged.
- **A reset with a date is read,** `resets Dec 3, 11am`, the form the API uses for one over a day away.
- **The run's debrief counts these halts apart** from those at Pilot's halt file.

## 2026-12-23 — A base run that ran no test, or went red on other tests, makes no red older (v0.10.179, AIWF-340)

A red phase gate that cannot be measured on its failing tests alone is measured by a full run on the
merge base, and any red exit there counted as the gate's own red. RecipeImportServer's `golden`
suite reads a checkout beside its repo, which the base's worktree has not got, so it exited before
its first test. In slices 003 and 004 the close-out report then called a new defect older than the
phase.

- **A full run on the base with no sign of a test is `no_test_ran`, which is no measurement.** The
  sign is the `DEV_FAILED_TESTS` list, which that run is now asked for too, or the count of tests in
  the runner's output. The output is read as the gate's `test_counts` are, so a project that lists
  nothing gets this as well.
- **A full run on the base compares which tests failed.** Red without one of the tests the gate went
  red on, it is `other_red`: the phase's red. PilotApp had this in 5 of 36 full re-runs.
- **Only `red` still makes a red older than the phase.** The other two go to the test-fixer with a
  sentence that says which it was, and enter nothing in the close-out report.
- **The doc gate's measurement reads its base run the same way,** by the lists.
- **A suite whose runner the driver cannot read, and that lists nothing, is measured as before,** by
  the exit code. Gradle's is one.

The runs of the failing tests alone have worked this way since 0.10.162, and the sweep's since
0.10.165.

## 2026-12-23 — An owed-after action says what the operator is to do, once per act (v0.10.178, AIWF-326)

The plan loop headed each action for a criterion owed after an operator's act `Settle Vnn after …`,
cut at 90 characters, with nothing on how to do the act and one action per criterion. In seven slices
from six repositories the wrap-up rewrote every one, and MyDownloads slice 003 asked three times for
one check on a phone.

- **The plan-writer words the act.** A criterion with an `owed_after` takes `owed_act`, the act as an
  imperative in the operator's terms, and `owed_how`, how to do it and what shows it worked. Where
  settling it is work after the act, a run or a measurement, `owed_work` names that work and who or
  what does it.
- **The plan loop seeds the close-out action from those words, whole.** Criteria that share one
  `owed_after` get one action. The proposal is the work after the act where there is some, and asks
  for the operator's word where there is none.
- **An act nobody worded goes back to the writer once.** What is still missing is logged and never
  stops the plan.
- **`close_out.py settle` finds its action by a field, `settles`,** the criteria's ids, and no longer
  by the headline. An action that settles several is struck with the last of them.
- **An owed-after action shows a `**Settles:** V01, V03` line** in `close-out.md`, the record and
  `show`, since its heading is now the act. The run's continuation settles from that line, and leaves
  a criterion `owed` while the work after the act is still to be done.
- **A plan completed again brings its action up to date:** a criterion added, an act reworded. It used
  to enter a second action, or to leave a new criterion out of a held push's.
- **Plans and stores from before this version still run and settle.** A criterion that words no act is
  headed by its whole `owed_after`, and an entry without the field is read by its headline or its rows.

## 2026-12-23 — A correction of a close-out entry keeps the old text (v0.10.177, AIWF-323)

`amend` overwrote whatever it was given: a whole body for one figure, a decision's option lines, and
with `--by` the author. It left no note, and a note could not be corrected at all. In nine reports
from five repositories, agents retyped whole bodies, put authors back by hand, and copied option
lines into a note before each `amend`.

- **Every `amend` leaves a history note.** It says who amended the entry (`--amended-by`), why
  (`--note`) and what stood in each field it changed, a decision's option lines among them. Both
  flags are required. `--by` stays the correction of the author.
- **`amend --replace OLD NEW` changes one passage of a field.** It is refused unless OLD stands
  exactly once in the entry's headline, body, consequence, proposal, provenance, options and check
  together. It can be repeated, and what it makes of a field is checked as `append` checks it.
- **`note --replaces PASSAGE` writes a note again,** the one note that holds the passage. The old one
  stays in its place, under its writer and date, as a history note.
- **The store shows whether an entry was amended after a given note.** The notes stand in the order
  they were written, and an amend's has `"history": "amend"`.
- **Every dispatch that names the report gives `amend`'s new form.**

## 2026-12-23 — A check names a repository that is there (v0.10.176, AIWF-324)

An action's check written `file RecipeImportClient:<path>` resolves inside the run's own repo, so it
could never hold, and the run stopped as if the fact were missing. Seven reports from five
repositories told of it. One run stopped on photos that had been on the spec repo's `main` for an
hour.

- **`close_out.py append` and `amend` refuse a `file` or `origin` check whose repo is no existing
  directory.** The refusal says what the repo resolved to and how to write it: `../<Repo>` for a
  sibling, by name where that sibling is there, and `.` for the run's own repo. An `amend` that gives
  no `--check` leaves the entry's own check alone.
- **The repo is resolved against the repo the run starts from,** wherever the author's shell stands:
  the checkout beside the spec repo whose `.aiworkflowrc` names that spec repo.
- **The `--check` help, `close-out.md` and the plan-writer's definition show the sibling form.** The
  help is also in every dispatch that names the report.
- **A check stored before this version says the same when the run evaluates it,** in place of
  reporting the file as missing.

## 2026-12-23 — A model's output is measured before a check compares it exactly (v0.10.175, AIWF-341)

RecipeImportServer's slice 003 held a recipe page's draft card to an exact comparison with a kept
card, as its design record asked. Nobody measured how much a translated draft varies from run to
run. The run stopped three times on that one question: the ingredient lines, a tip heading, the
title. The rate the second ruling rested on, one in fifty, was one in eight once whole drafts were
measured.

- **The plan-preparer measures first.** Where a check is to compare a model's output exactly, it runs
  each case a few dozen times and counts for each field how often it differs. Where the slice is what
  writes the prompt, it uses a throwaway one.
- **The measured variances are one requirements ask before the run,** even where the record calls for
  the comparison. The recommendation covers every field the model words, because a few dozen runs miss
  a rare difference: that slice's title was steady in 24 drafts and then was not.
- **The template and the plan-writer hold the plan to that ruling.** A writer that would compare a
  model's output exactly with no such ruling in the plan measures it and asks in its first pass.

## 2026-12-23 — Moving part of a requirement off the slice, or onto it, is asked (v0.10.174, AIWF-328)

The plan-preparer settled such moves itself, as its reading or as a `Grounding:` line. The
plan-writer is held to each requirement whole, so the loop stopped on the move a round later:
RecipeImportServer's slice 002 on three pieces left to later slices as a reading, its slice 001 on a
part that a broad `Grounding:` line did not name, and PilotApp's slice 077 on parts that the feature
ledger placed there only with their whole feature.

- **The preparer puts every such move as a requirements decision** with its recommendation, unless a
  passage of the design record or the operator's own words puts that part there. What triage wrote in
  another slice's `slice.md` is no such ruling, and neither is a passage that places the whole
  requirement where `slice.md` leaves the split to planning.
- **A move the record does rule stays a `Grounding:` line,** which quotes the passage and names each
  part it moves. The template, the plan-writer and the plan-reviewer now take that line as the record
  for the parts it names and no others. Until now their pages took a `Grounding:` line only for a
  premise that does not hold.

## 2026-12-23 — A plan refers to its slice's requirements in one line (v0.10.173, AIWF-325)

The plan-preparer seeded `plan.md` with a line per unchanged requirement, `- R1: slice.md requirement
1, verbatim`, which was letter for letter the template's own line. Six reports from plan-writers took
the lines for placeholders nobody had filled in. On PilotAppSpecs slice 094 the writer pasted
`slice.md`'s text into the plan and needed a second commit to put the pointers back.

- **The preparer seeds one line for them all,** `- R1–Rn: slice.md's numbered requirements, verbatim,
  by reference`, with a requirement that is not left unchanged kept out of the range. The template
  has the same line.
- **The plan-writer's definition says what the line is:** the intended pointer, complete as it
  stands. The writer leaves it and pastes none of `slice.md` into the plan. That goes for the older
  line per requirement too, which a plan seeded before this version still holds.
- **The plan-reviewer and `plan-loop.md` name the new form.**

## 2026-12-23 — Preflight sends one or two complex functions to a plain commit (v0.10.172, AIWF-343)

Preflight refuses to plan while the refactor check finds anything over a project's bars, and it
always named `/dev:refactor` as the fix. A direct commit took `main` in PilotApp's
`scripts/roll-check.py` to complexity 37 against a bar of 35. The planning of an unrelated slice
stopped, and the fix named was a slice and a run for one function.

- **Where the check finds one or two functions over the complexity bar and nothing else,** the fix
  is to split them in a plain commit with the repo's gate green, then plan again.
- **Anything more keeps `/dev:refactor`:** a third function, a file over its line limit, identical
  code.
- **Preflight refuses as before.** The check, its exit code, the findings it lists and the warning
  before a run do not change.

## 2026-12-23 — A code phase may correct a doc the run itself works from (v0.10.171, AIWF-321)

The doc phase runs after the code and test phases. So a doc those phases are handed or execute
stays stale through the run when the slice changes what it says. SonosController's and
PilotStatusMatrix's first slices each met it, and both plans put the correction in the phase that
needed it, against the template's "no phase writes it".

- **`plan-template.md` allows it:** a code phase may correct the `design_philosophy` doc or the
  test strategy ahead of the phase that depends on it, even where the project's slice-doc-plan
  gives that doc to the doc phase. The correction is part of that phase's outcome.
- **The planning roles follow it.** The plan-writer may place such a correction, the plan-reviewer
  does not flag it, and the plan-preparer leaves the choice to the plan-writer.
- **`/dev:onboard`'s test strategy for a repo that nothing builds yet** says so in its push step,
  and says that the slice that adds the first build rewrites the step in a code phase.

## 2026-12-23 — Onboarding no longer says `kc project` prints only on failure (v0.10.170, AIWF-336)

`/dev:onboard`'s step 4 said `kc project` verbs buffer their output and print it only on failure.
They print it on success too, under each component's `[  OK  ]` line, and name the full log under
`/tmp/kc/project/`. PilotStatusMatrix's onboarding copied the claim into its `slice-test-plan.md`
and had to rewrite it.

- **The claim is gone from the skill.** The advice it stood in stays: `$?` after a pipe is the
  pipe's status, so a recipe reads `${PIPESTATUS[0]}` or does not pipe.

## 2026-12-23 — A person is they/them until their pronouns are stated (v0.10.169, AIWF-333)

A requirements ask of MyDownloads' slice 002 called a user "her" because of a username. The
stage's session caught it before the ask was registered, but no rule of the plugin's forbade it.

- **`/dev:writing` says it,** under what an ask rests on: anyone whose pronouns are not stated is
  they/them, since a name, a username or a handle says nothing about them. Every role loads that
  skill before it writes something the operator reads, so the line stands there alone.

## 2026-12-23 — The doc gate can run a selection of the project's tests (v0.10.168, AIWF-345)

The doc gate ran the whole suite of every component the doc phase's and the wrap-up's commits
touched: in PilotApp 10 to 13 minutes under the suite lock, for a change that is docs and a
docstring. A project whose test statements select for a phase gate can now have them select here.

- **`[doc_gate] selection = true` in `.aiworkflowrc` turns it on.** It is off by default, and off
  changes nothing. It is a switch of its own and needs `[phase_gate] selection` no more than that
  one needs it. The table is not `[doc_phase]`'s, since a project with no doc phase runs this gate
  over the wrap-up's commits, and the fixes pass runs it.
- **On, the gate's `kc project test` runs with `DEV_CHANGED_FILES` and `DEV_NAMED_TESTS`,** as a
  phase gate's does. The first holds the paths changed since that suite's last full green, the
  second is empty. Which components run, and their `lint` and `build`, do not change.
- **A suite with no full green since the last sweep runs whole,** and its green is recorded.
- **A selection's green lets the landing go on and is no green of the suite.** Only a later run of
  the same gate on the very same tree takes it.
- **The closing line says what ran:** `backend test (a selection, by 3 path(s) changed since sweep
  r2)`, or `(whole: …)` with the reason.
- **A red over a selection is measured before the doc-writer's fix round,** as a red phase gate's
  is: its failing tests alone, on the gate's tree and on the tree of the last full green. A red
  older than the commits, green on the gate's second run, spends no fix round, and asks for a card
  in the close-out report.
- **The wrap-up is told** that no full run follows its fixes before the push. Its gate's run
  without its commits, after two reds, covers the red run's paths too.
- **It holds for the doc gate alone,** on the doc, wrap-up and fixes branches of the project's own
  repo. The sweep and the wrap-up's gate in another repo keep the full suites.

No sweep follows the doc gate, so what its selection misses reaches `origin` and shows in the
project's CI. The switch is for a project whose red build moves nothing.

## 2026-12-22 — The driver can take a moved origin and gate it before the dev lease (v0.10.167, AIWF-319)

A slice's test phase holds the project's dev lease while the test agent rebases onto what other
slices pushed and runs the whole gate on the rebased tree. The next slice queues behind work
that needs no lease: PilotApp slice 094 waited 69 minutes for the lease with the other slice's
push already on origin, and its own 41-minute gate would have fitted inside that wait.

- **`[devlock] take_origin = true` in `.aiworkflowrc` turns it on.** It is off by default, and
  off changes nothing. It takes effect beside a lease, a test phase and a push.
- **Before the test phase's sweep, the driver fetches and takes a moved origin** into each code
  repo the run works in, as a fresh phase does at its start: a rebase in a repo of its own, a
  merge in a shared one. The sweep then runs on the head that will be pushed.
- **It does the same while it waits for the lease,** every five minutes: a moved origin is
  taken and swept before the polling goes on. A free lease is still taken at once.
- **It leaves a repo to the test agent** where the rebase conflicts, and where origin's new
  commits and the slice's own both add migrations, which it knows by `[migrations]`'s `paths`.
  A project whose migrations need renumbering after a rebase declares that table first;
  preflight prints a warning where the switch is on without it.
- **The test agent is told, per repo,** that the driver took origin at a commit and swept the
  result, or that it left origin and why. The rebase and the gate its procedure orders are owed
  only where origin has moved since (`test-agent.md` rule 4).
- **A repo that took origin is set up again** before the sweep, since origin's commits may
  change what it installs.
- **On record:** `test_origin` in the run's state, a row per take and per repo left.

The project's own rebase under the lease stays as the backstop for an origin that moves in
between. Fixed beside it, in every project: an interrupt during the wait for the lease deleted
the other holder's `dev-holder` note.

## 2026-12-22 — The slice review reads the commits the run made outside its phases (v0.10.166, AIWF-318)

A run commits on the base branches outside its phases: the completion consult, a test round, and
the test-fixer on a red of the sweep. The slice review read the phases' ranges and none of these.
Since 0.10.164 the test-fixer can change what a test asserts before the first review runs, and
only the doc phase's diff showed that commit.

- **A review's diff files close with the run's own commits,** as the doc phase's do: a block
  per commit, headed by the commit and its maker, redacted and with the `Never print:` paths
  held out. A repo with such commits and no phase section gets a file for them.
- **Each review gets those no earlier review was handed.** The run keeps them on the review's
  record as `own_commits`. A review dispatched again under its number gets the same ones.
- **The reviewer is told what the section is** (`code-reviewer.md`, the dispatch): its commits
  are reviewed like the phases' work, and a test-fixer's changed expectation is held against
  the plan line it rests on.
- **Such commits alone start no review.** Where one stays unread, because the consult or a test
  round committed after the last review, the log names it as the doc phase starts.
- **A reported commit the driver cannot diff is a row saying so,** as in the doc phase's files.

Unchanged: the doc phase's diff files, and everything in a run that made no such commit.

Known limit: a finding on such a commit is funded into a fix phase of a reviewed phase's
Target, also where the commit is in another repo.

## 2026-12-22 — The sweep re-runs a red suite's failing tests alone, and a stage's wait is the full wait or none (v0.10.165, AIWF-314, AIWF-317)

A red suite at the loop-tail sweep was run again whole, to tell a flake from a red that
reproduces: 14 such re-runs took 121 minutes in PilotApp. A project that lists its failing tests
(`project-contract.md` § The tests that failed) now has them run alone first. A project that
lists none is re-run whole as before.

- **Every sweep `test` command runs with `DEV_FAILED_TESTS`,** in every repo, as a phase gate's
  does.
- **A red one with 1 to 25 listed tests runs those alone,** with `DEV_RERUN_TESTS`, on the same
  tree. Where one goes red again, that is the row's re-run, and the whole suite does not run
  again.
- **Those tests then run on the commit before the slice,** in a worktree of its own. Each is
  placed: red there too (older than the slice), red on the tree alone (the slice's), or red in
  neither. The consult is told where every test of a red row is older than the slice.
- **Where none goes red alone, the whole suite still runs again,** and its outcome marks the
  row as before. A pass of the tests alone is never the row's re-run: a red can show only with
  the other tests beside it, and a flake settled on that pass could leave a tree on which the
  suite never went green.
- **The whole re-run lists its reds too.** A suite can go red again on another test, so the
  mark and the row's lines say which tests were red in both runs, in the first only, or only in
  the re-run.
- **The test-fixer gets the driver's measurement at the sweep** as it does on a phase gate, in
  both of its sweep dispatches, and takes a placement the driver made without repeating it
  (`test-fixer.md` rule 4).
- **All three test-fixer dispatches say how to run a list of tests,** where the driver's own
  run of one worked: `DEV_RERUN_TESTS=<file>` before the command. Its repeats go that way.

**A stage's `wait` takes the full wait or none** (AIWF-317). `run_loop.py wait` and
`plan_loop.py wait` refused a `--for` under nine minutes while the loop runs. They now refuse
one under the default wait, 55 minutes where the host sets the cap for it, so a session a
reminder hurries cannot settle on six short waits in place of one. No skill passes `--for`.
The background wait AIWF-317 first proposed is not built: a turn that ends with nothing left
running is the work item's end. `pilot.md` § A turn's end is the run's end no longer says that
a document registered after a background task's notification is refused. KubeCoder's worker
holds such a turn open.

## 2026-12-22 — Where the phase gates select, a sweep's red goes to the test-fixer first (v0.10.164, AIWF-318)

With the full suites run once a slice, the sweep is where a test that still asserts the old
behaviour first goes red. That was seven of the eight real reds over 22 PilotApp slices. Until
now the completion consult could only append a phase for it, about half an hour for an edit to
one test. Nothing changes in a repo whose `[phase_gate] selection` is off.

- **A sweep `test` row that its re-run reproduced goes to the test-fixer before any consult.**
  It works in the row's repo on the base branch the sweep ran on, and gets the red command, both
  runs' logs, the tests the run listed, every phase's handover and the range each phase landed.
- **Its dispatch says what each placement comes to.** A test that still asserts what the slice
  changed on purpose is the fixer's to bring along, on the plan line it quotes. A red no plan
  line asks for is the slice's bug: `issues`, nothing edited.
- **`clean` with a commit has the sweep run again,** before the review and the consult. No
  phase is appended and no generation spent.
- **`issues` goes on to the consult as before,** which reads the fixer's summary under the red
  row. What the fixer committed is taken back first, and the log keeps the tip.
- **`blocked` stops the run.** The resume sweeps again, and a suite still red there has its
  round then.
- **One round a suite a run.** A suite red again after its fix is the consult's.
- **A stop inside the round is finished first by the resume,** under the same round number: its
  session is reattached or its verdict taken, and a round already ruled on is not run again.
- **The record:** a `test-fixer` entry in the state's `base_dispatches`, so the doc phase's diff
  credits its commits, and `fixer` on the red's entry in `selection_reds`.

Unchanged: a flaky red (its re-run passed), a killed or timed-out row, a lint or a build, and
every red in a shared repo, where taking a commit back would take other sessions' work too.

Known limit: the slice review reads the phases' ranges, so it does not yet read a commit this
fixer made. The doc phase's diff does.

## 2026-12-22 — A phase gate can run a selection, the full suites once at the sweep (v0.10.163, AIWF-318)

In PilotApp a phase gate runs both full suites, about 10 and 13 minutes, under a lock every
environment shares. Over 22 slices, 261 gate runs found eight real reds, seven of them tests that
still pinned the old behaviour. The operator ruled that a phase may merge on a selection that
runs on one process, with the full suites once a slice at the sweep.

- **`[phase_gate] selection = true` in `.aiworkflowrc` turns it on.** It is off by default, and
  off changes nothing: no variable set, no state key, no log line.
- **The gate's test commands then get two files,** in `project-contract.md` § A selection at the
  phase gate: `DEV_CHANGED_FILES`, the paths the phase changed, and `DEV_NAMED_TESTS`, the
  tests its code-writers named. The project's own test statement selects from them.
- **The code-writer's verdict gains `tests`,** and its dispatch says so where the gate selects:
  every existing test its change can break, so that it runs at the gate.
- **A selection's green is no green of the suite.** It lets the phase merge, and is never
  recorded for the sweep, the doc gate or the wrap-up's gates, which run in full as before.
- **A red selected gate is measured as it ran:** the failing tests alone, as in 0.10.162, and
  where that falls back to whole runs, the same selection on the tree and on the merge base.
- **A sweep red is put on record** in the state's `selection_reds`, with its tests and the gates
  that ran a selection of that suite. The operator's bar for reopening the choice is a red that
  shows first at the sweep in more than one slice in three.

Still as it was: what the sweep does with a red. Sending it to the test-fixer before the consult
is the next step.

## 2026-12-22 — A red gate is measured on the tests that failed (v0.10.162, AIWF-314)

A red phase gate was measured by two more full runs of the red command, on the tree and on the
commit before the phase. In PilotApp that took 16 to 25 minutes a red and 133 minutes in slice
082. Of the 36 measurements on record, 21 were over one flaky test, and in 5 the second run went
red on a different test than the gate's, which made the comparison answer wrongly.

- **Two environment variables are the contract,** in `project-contract.md` § The tests that
  failed. `DEV_FAILED_TESTS` names a file where a test run lists every test that went red, a
  flaky one included. `DEV_RERUN_TESTS` names such a list, and the run executes those tests
  alone, on one process. The driver sets the first on every `kc project test` of a phase gate.
  A project that reads neither is measured as before. The earlier try at this (0.9.134) stalled
  on how to hand a project the list, since `kc project test` takes no arguments.
- **A red test command that listed its failing tests runs on that list alone,** on the tree and
  then on the merge base. Each test is placed: red on the base is older than the phase; red on
  the tree alone is the phase's; red in neither is red only in the whole suite, and goes to the
  test-fixer as any red does. A command is older than the phase only where every one of its
  tests is.
- **These runs are never a green.** They record nothing in `gate_greens`. Where they place
  every red before the phase, the gate runs whole once more on the tree, and only its green
  ends the round.
- **Full runs still measure** a red lint, a red with no list or an empty one, a list over 25
  tests, and a run of the list that timed out, left no list or went red on none of its tests.
  Each reason is logged and kept in the measurement's `full_runs`; `reruns` holds each test and
  its placement.
- **The test-fixer takes the driver's placement of a test** and does not repeat it, and the
  close-out entry for an older red names the tests.

The sweep's re-run and the test-fixer's own repeats still run as they did.

## 2026-12-22 — A failed criterion is no clean pass, and the roles' experiments are bounded (v0.10.161, AIWF-315, AIWF-316)

From the read of the loop's roles on Opus 5.6 and Sonnet 5.6 (36 and 2 sessions against 39 on
5.5). Two answers went through that contradicted themselves, and a few habits cost wall time or
left something behind.

- **A test round is not clean while a criterion is `fail`.** PilotApp slice 094's test round
  ruled two criteria `fail`, left them as close-out entries, answered `clean`, and the slice went
  on. The driver now refuses that answer: the round's session is nudged once, with the failed
  criteria and their rationales. A phase it appends takes the findings route; an `action` or a
  `blocked` stops the run; a verdict it corrects lets the round go on, as does a criterion it
  rewords to a ruling the plan already holds, entered in the close-out report. Still `fail`
  after the nudge, the run bails `unverified` and the stage puts it to the operator. The
  dispatch and the test agent's rules say that a failed criterion clears the generation bar in
  every generation. The round's history row gains `failed_criteria`. With no test phase the
  completion consult's `fail` is not checked this way yet.
- **A Major or a Blocker on `failing-test` or `coverage-gap` counts as tagged blocking,** whatever
  its tag, at every round and under a `signoff`, unless its category is `comment-prose`. The
  same slice's reviewer anchored a Major on a test it saw fail and tagged it advisory, so no fix
  round was funded; of that project's 64 Majors on the anchor, 60 were tagged blocking. The
  review file keeps the reviewer's tag, and the review's history row gains `raised`. The
  `contradiction` anchor is left to the reviewer's tag.
- **The test-fixer's repeats have a ceiling.** "Five times or more" let one fixer run a flaky test
  150 times on each of three trees until its limit killed it. Now five a tree on one process,
  up to twenty where five show no red, and a red that twenty do not show is one it could not
  measure.
- **The reviewer does not repeat the writer's mutations.** The writer lists the mutations it ran
  in its done-record, and the reviewer spends its own on what that list leaves out.
- **An experiment is bounded and leaves nothing behind,** in the code-writer, the reviewer, the
  test agent and the wrap-up: on one process, a handful, under `timeout(1)`; what it started is
  stopped and what it made is removed, and a stop the environment refuses is not worked round.
  Three sessions had left processes, databases or a file.
- **Three lines on Bash calls in every role's dispatch:** one wait a message; a foreground
  command's Bash `timeout` set past its own limit, so that the call does not fall to the
  background; and the tool shows about 30,000 characters of an output, so a long one is sized
  first.
- **`long_run.py wait` refuses a `--for` under 180 seconds while its command runs,** with exit 2
  and the line to run instead, as the loops' `wait` does since 0.10.159. Its default stays 240
  seconds, short on purpose for the five-minute cache. Both stage skills now list exit 2 among
  `wait`'s signals.

## 2026-12-22 — A slice's tail runs each suite once (v0.10.160, AIWF-313)

The step after the doc phase, the wrap-up with the gate behind it, took a median of 45 minutes
in the 13 PilotApp runs of 2026-12-06 to 12-22 whose wrap-up changed code, and 130 in slice 082.
Three repeats in the tail were the plugin's.

- **The wrap-up and the fixes pass run no suite.** In 13 of 13 wrap-ups the session ran a
  component's whole gate, 13 to 21 minutes, and the driver then ran the suites again. Its own
  gate went red twice, each time on one flaky test, never on a fix. The dispatch now names the
  targeted tests of what a fix changed, in one process, and `kc project lint` and `build`; the
  driver's gate after the hand-back is the one full run. What that gate does with a red is as
  it was: once more on the same tree, and after a second red nothing of the stack lands and an
  event asks the operator for each fix as a `fix now`. What went with the session's own gate:
  it no longer tells a flake from its fix's red or gates a persisting red per entry, so one bad
  fix takes the stack out. None of the 13 had one.
- **The doc gate, and the gate on a wrap-up's or the fixes pass's commits, run what changed.**
  They ran the bare verbs, whose green stood for the same tree of the whole repository alone:
  slice 082's ran the backend in full after three commits to the frontend. They now run a
  command per component, and a component none of whose files changed since the last sweep, or
  since a gate after it, keeps that green, for every verb. Files are mapped as a phase gate maps
  them, `[[component_paths]]` included. What the driver cannot attribute runs in full: a change
  to the manifest, a file no component takes, a component outside the repo, a tail no sweep
  came before. A re-run after a red or a timeout takes the commands that were green. The
  gate's closing log line lists what ran and whose green stood for the rest.
- **A docstring runs its own component's suite alone.** A consult's formatting commit started a
  second full sweep in 7 of 14 slices; slice 088 swept every suite for 34 minutes over two
  re-wrapped docstrings. A docstring stays a change, since an endpoint's is its OpenAPI text
  and a test pins it, but only for the component that holds the file. This holds at a phase
  gate too. A TypeScript comment still runs every suite.

**What it gives up.** A fix in one component is no longer run against another component's
suite before it lands: a backend fix by the wrap-up does not run a frontend suite that boots
that backend. A phase gate has the same reach, with the sweep behind it; the tail has the
project's CI behind it. `wrap-up.md` has the session run the other suite's tests of what it
changed where a fix reaches across.

State: `gate_sweep.trees`, the tree of each repository a sweep took in, and `gate_greens[].sweep`,
the sweep a green was recorded at or after. A run resumed across the upgrade has neither, so
its tail runs in full.

## 2026-12-22 — A stage's session keeps its long waits (v0.10.159, AIWF-312)

Claude Code 2.1.354, which came with Opus 5.6, tells a session after a long command to "make slow
commands finish sooner". A stage's session took that for its wait on the loop: PilotApp's slices
094 and 091 went from the 55-minute wait to `--for 10` within half an hour of the first reminder,
over 850 waits each. Every wait is a call that reads the whole conversation again, so 094's
waiting was about $73 of its $94.

- **The run-slice and plan-slice skills say that the wait stays as it is.** Neither that reminder
  nor "the user hasn't heard from you in a while" is about it: the loop runs on its own, so a
  shorter wait finishes nothing sooner. `/dev:refactor` waits by run-slice's section.
- **`run_loop.py wait` and `plan_loop.py wait` refuse a short `--for` while the loop runs,** with
  exit 2 and the `next:` and `timeout:` lines to run instead. Short is under 540 s, or under the
  default wait where the host's cap makes that shorter. The wait is refused and not raised,
  because the session gives its Bash call a `timeout` to match the short wait, and a longer one
  would run past it into the background. On a run that ended or is gone, any `--for` answers.
- **`long_run.py` is unchanged.** The roles the loops dispatch never got the slow-command reminder
  in that morning's sessions on Opus 5.6, and their four-minute waits held.

## 2026-12-19 — The batching rule comes back to the eight agents it left (v0.10.158, AIWF-299)

0.10.138 took "Batch independent tool calls into one message" out of eight agents as a hypothesis
to measure: "a rule whose loss shows comes back". Its ground was the unhobbling read's R2, "Opus
5.5 batches unprompted", against a basis measured on Opus 5.1. The loss shows. PilotApp's writer
phases took about 26 % more calls from slice 078 on, the first slice on the batch
(`PilotAppSpecs/research/phase-cost/findings.md`). A replay of two of those phases on Opus 5.5,
three runs of each setting, put the step on this rule
(`PilotAppSpecs/research/phase-cost/replay-plan.md` § Results):

- **With the rule back in its definition, the code-writer made 37 % and 25 % fewer calls to its
  first test run,** every run below every run without it, at 29 % and 17 % less cost. It read
  more files per call, made its first edit about ten calls sooner, and went from that edit to
  its first test in far fewer calls.
- **Nothing else in the batch moved the writer.** The prompt's limit and no-hurry line, the old
  wording and emphasis, and the review's wording stay as they are.

What changes:

- **The code-writer gets rule 11 back word for word,** the text the replay measured; the commit
  rule is 12. A shorter form would be unmeasured.
- **The other seven get their own sentence back where it stood:**
  - the code-reviewer's rule 11;
  - the doc-writer's rule 9, with the doc-debt rule now 10;
  - the test-fixer's rule 9;
  - the test-agent's rule 7, which opens with it;
  - a sentence each in the plan-writer's, the plan-reviewer's and the wrap-up's definitions.

  Only the code-writer's was measured. The doc writer and the wrap-up showed the same step, and
  the rule left all eight together.
- **What stays out:**
  - The lint line's "collecting every violation and fixing all of them in one message" was part
    of the wording the replay found no effect for.
  - The plan-preparer is newer than the rule and never had it.

The next PilotApp slices are read against 078 to 080 with the findings' `trend_or_step.py` and
`read_batching.py`. That covers what the replay stopped short of: the rest of each session after
the first test, and the other roles.

## 2026-12-17 — the refactor check runs qlty from the PATH, not through cexec (v0.10.157, AIWF-306)

The operator ruled on 2026-12-16 that qlty belongs in KubeCoder's dev image, kube-coder-dev, not
in a catalog toolchain, and that it floats there at its latest release: "I generally tend to
float these type of tools." A KubeCoder slice puts it into the image and removes the catalog's
`qlty` toolchain. 0.10.156 called qlty through `cexec qlty qlty …` and failed preflight where the
environment ran no `qlty` tool container, its fix naming `- use: qlty`.

- **The check runs `qlty smells --all --json --no-snippets --quiet` from the PATH,** from the
  repo root as before, with no `cexec`. It no longer asks `kc env describe` for the pod's tool
  containers.
- **Preflight fails where the `[refactor]` table asks for qlty and `qlty` is not on the PATH.**
  The fix says that the environment's image lacks qlty: `kc env restart` starts the environment
  on the image's latest build, and where that lacks qlty too, the image is to get it. Nothing
  names a toolchain. Where qlty cannot run, preflight fails as before.
- **No qlty version is pinned or checked.** qlty floats with the image.
- **The suites fake qlty on the PATH,** or hold a PATH with none. `run-loop.md`,
  `project-contract.md` and `preflight.md` say where qlty comes from.

## 2026-12-16 — qlty's two smells as kinds of finding inside the refactor check (v0.10.156, AIWF-305)

The plan's card 11 (`docs/research/file-size-plan-2026-12-12.md` § Qlty). The refactor check
found one kind, a file over the line limit. With `qlty = true` in the `[refactor]` table it
finds two more in the repo's source, which qlty measures: a function at or over the
`function_complexity` bar, and identical code. No caller changed how it acts: a run fixes these
findings and planning refuses on them, as for a file over the limit.

- **The table's new keys** (`project-contract.md` § Refactor):
  - `qlty`, default `false`;
  - `function_complexity`, default 35, qlty's cognitive complexity;
  - `identical_code`, default `true`;
  - `test_patterns`, the tests qlty leaves out, by default the rule set's;
  - `allow`, the allowance.

  The defaults are the rule set of the operator's qlty read (`qlty.toml` beside the plan's
  scripts). Every other smell is off.
- **The plugin manages qlty.** Before each count the check writes `.qlty/qlty.toml` from the
  table, with `/.qlty/` in the repo's info/exclude first, so the tree stays clean. It then runs
  `cexec qlty qlty smells --all --json --no-snippets --quiet` from the repo root.
  - The excludes are the migrations' paths and the `generated` file class.
  - Of qlty's findings the check keeps the files the line count would take: tracked, no
    migration, not generated.
  - A group of identical code is one finding, kept while two or more of its copies remain.
- **It cannot count, and preflight fails,** in three cases:
  - the environment runs no `qlty` tool container, asked through `kc env describe`. The fix
    names `- use: qlty` under `tools:` in `.kubecoder/config.yaml`.
  - qlty exits non-zero or prints no list.
  - git tracks a `.qlty/`.

  A `CheckError` carries its own `fix` now, which preflight's failure and the run loop's bail
  both show.
- **Each kind carries its brief, its words and its decision.**
  - A Target's split phase lists its findings by kind, each with its brief.
  - Its title names what the phase does for each kind it holds: "Split the files over 1,000
    lines, cut the functions at complexity 35 or over and merge the identical code in
    <Target>".
  - A function the writer leaves whole, or identical code it leaves, is asked about once, as a
    file left whole is. Allowing it is recommended, and the waiver names the `allow` entry to
    add.
  - A decision's headline carries the line, so two functions of one name in one file, or two
    groups of copies in the same files, are asked about apart.
- **`allow` covers identical code too,** which the card left open: an entry names the copies'
  files, and a copy in another file is a new finding. Without it, keeping one duplicate a writer
  argued for would take switching `identical_code` off for the whole project.
- **A finding keeps every field across a resume.** `Finding` gains `function`, `line`, `end` and
  `others`, and `state.json`'s `refactor` record holds them. The check's `record` and
  `of_record` write and read the record, and a record of 0.10.155 still reads.
- **Wording that spoke only of files** now speaks of findings: in preflight's refusal and its
  warning before a run, the run loop's log lines, the debrief's split-step line, and
  `/dev:refactor`'s slice, its first requirement included. `slice.md` shows the table's new keys.
- **The labeller is unchanged:** no file it imports changed.
- **Docs:** `run-loop.md` § After the last phase, `project-contract.md` § Refactor and
  `preflight.md` § Notes on the refactor check describe the two kinds. `runner-state.md` gives
  the record's new keys. `pilot.md`, the `refactor` skill, `README.md` and `CLAUDE.md` follow.

## 2026-12-16 — `/dev:refactor`, the ad hoc refactoring run, a third stage (v0.10.155, AIWF-303)

The plan's card 2 (`docs/research/file-size-plan-2026-12-12.md` § Part 1, "The ad hoc refactoring
run"). Preflight refuses planning while the refactor check finds a file over a project's line
limit, and names `/dev:refactor` as the fix. From this version the fix exists.

- **`skills/refactor/SKILL.md`, a stage skill.** Its brief's first line is `/dev:refactor` alone,
  since the stage writes its own slice. It writes the slice, files the slice card as planned, and
  then loads `/dev:run-slice` and follows it from its start's step 2. Every later turn is
  run-slice's, unchanged. The skill itself counts, plans and splits nothing.
- **`tools/refactor_slice.py` writes the slice.** `write` counts through `refactor_check.check`.
  Where it finds something, it allocates the number and writes `slices/<NNN>_refactor/`:
  - a `slice.md` with the findings and the table;
  - a `plan.md` with no phases;
  - a `verification.json` with the two criteria: nothing over a bar, but a file a writer leaves
    whole for the operator's decision, and every suite green.

  It adds the README's Pending line and commits by name. A failed write leaves the spec tree as
  it found it. `issue` writes the card's id into `slice.md`. The words are the same for every such
  run and take each kind's noun from the check, so qlty's kinds (card 11) change nothing here.
- **The driver starts on a plan with no phases where the check finds something,** and the split
  step plans the whole run from its own count. Where the check finds nothing, or cannot count,
  that plan is refused as before. On such a plan, `--dry-run` prints the split phases the run
  would append, each with its `target=` line, so run-slice's push ask names their repos. The
  card's fallback, the skill calling the split step's append before the run, was not taken, for
  two reasons. The append is `RunLoop`'s private methods. And phases written before the run would
  count as the plan's own, so the driver's split step would give a file a writer left whole a
  second split phase before asking about it.
- **`refactor_check.py` gains a command,** `python3 refactor_check.py [--root <repo>]`, which
  prints what is over. The first criterion names it, as the test phase's evidence.
- **The labeller is unchanged.** A refactoring run's session is tied by the run's state file, as
  any run's is, and no file the labeller imports changed.
- **Docs:**
  - `pilot.md` names the stage: its head, the turns, the brief and the cards;
  - `run-loop.md` § After the last phase and `plan-template.md` describe the plan with no phases;
  - `README.md`, `docs/AUTHORING.md` and `CLAUDE.md` list the stage.

## 2026-12-16 — A project's line limit: one check, which a run splits and planning refuses on (v0.10.154, AIWF-302)

The plan's card 1 (`docs/research/file-size-plan-2026-12-12.md` § Part 1). A code repo whose
`.aiworkflowrc` has a `[refactor]` table holds the files it names to its limit; with no table,
nothing changes.

- **`[refactor]`** (`project_config.py`): `max_lines` and `paths`, with optional `exclude` and
  `spec_paths`, the last relative to the spec repo.
- **`tools/refactor_check.py`, the one check.** `check(root)` reads the table when called and
  returns findings: the file, the kind, the measured value and the bar. Its one kind is a tracked
  file over the limit, in the repo or the spec repo, with the `generated` file class left out.
  A kind carries its own text: the split phase's title and brief, and the decision on a file left
  whole. So qlty's kinds (card 11) come in there and change no caller.
- **Preflight's `refactor` check**, after the sync. Under `plan` a finding fails it, its fact the
  files with their counts and its fix `/dev:refactor`. Under `run` it is one `warning:` line. A
  check that cannot count fails both.
- **The run loop's split step.** Once the plan's last phase has merged, and before the loop-tail
  sweep, the driver counts.
  - Each Target holding a file over the limit gets one split phase, committed in the spec repo as
    a review's fix phase is. It spends no generation and runs like any phase.
  - Once the split phases have merged, the driver counts again. Each file still over the limit is
    a close-out decision: exclude it from the table (recommended) or split it, each option a
    `fix now`.
  - The step's record is `state.json`'s `refactor`, not `appended_phases`.
  - A run whose loop tail began on an older plugin is not counted.
- **The code-writer's dispatch** says that a file it creates stays within the limit. It is
  guidance, not a gate.
- **The labeller was checked, and nothing changes there.** A split phase's code-writer rows keep
  their kinds, `first` and `gate-fix`, and its id stays out of `appended_phases`, which the
  labeller reads as rework. So the labeller's version stays where it is.
- **Docs:** `run-loop.md` § After the last phase, `project-contract.md` § Refactor, `preflight.md`
  § Notes on the refactor check, `agent-dispatch.md`, and `runner-state.md`. `close-out.md` names
  the driver's decision, and names a picked option whose line opens `Fix now:` among the `fix now`
  rulings.
- **Not done: `/dev:refactor`,** which is card 2. Until it ships, the plan refusal's fix names a
  skill that does not exist yet. The driver still refuses a fresh run on a plan with no phases
  (`RunLoop.preflight`), which card 2 has to meet.

## 2026-12-13 — A document Pilot reads names a thing of its project by its link (v0.10.153, AIWF-301)

From PilotApp's slice 081, in production since 2026-12-13, every worker's brief carries the line
`The project's link: https://<stage>/projects/<folder>/`, and the app draws a link of Pilot's as
the thing it names. A worker now names a task, an item, a block, a note or an attachment that way,
as the brain does under PilotProjects' `CLAUDE.md` § Writing. The record is PilotAppSpecs
`design/proposals/the-ruled-mockups.md` §3.9 and `design/features.md` F185.

- **`/dev:document-format`** gains § References: the project's link the brief gives, then the
  thing's path with its ids alone, and `[D2](#D2)` for a block of the document being written. No
  name goes beside it, and the address is never composed. It goes in prose and a block's text
  values, never in an option's label or a code span. The front matter's `step` stays the task's
  id. A card, a commit, a slice number and a run's own ids stay as written. A brief with no link
  names things as before.
- **`/dev:writing`**'s "no bare id" counts a link of Pilot's as none, in a document Pilot reads.
- **`docs/pilot.md`** § The brief lists the project's link among Pilot's lines.
- **Not done: the tools.** `tools/asks.py` writes no reference to another document's block, and
  `tools/close_out.py` writes one, `fix-now --word`'s `asks/<n>-<slug>.md#<block>`. Its link would
  be `items/<number>/blocks/<block>`, and no worker is told the number of a document it
  registered: `register_document` answers the item's UUID, which only an item's address takes.
  Both tools write what they wrote before. The operator dropped that part on 2026-12-13: the
  reference shows only in the attached record and in `close_out.py show`.

## 2026-12-12 — From review round 2, any blocking finding on an anchor funds a fix phase, whatever its severity (v0.10.152, AIWF-299)

The first slices after EPIC-16 showed that 0.10.140's round-2 bar never fires. From round 2 that
rule funded only a finding graded Blocker. Reviewers grade almost no finding that way: 3 of the
176 blocking findings in PilotApp's reviews, and 0 of 16 in IntercomServer's. So the loop funded
round 1 alone. PilotApp slice 079 (0.10.151) showed the cost. Its first fix phase introduced a
new defect, and review 2 found it as a Major/blocking finding with a failing test. The rule
left it unfunded, and it shipped to the close-out report as B6. The consult the rule replaced
applied a blocking-only bar at round 2 and moved to Blocker-only at round 3. 0.10.140 put round
2 one tier early. The read is `docs/research/epic16-first-slices-read-2026-12-12.md`.

- **The bar (`REVIEW_BAR`, `clears_review_bar`)** is now a finding tagged blocking on an anchor
  other than `none`, whatever its severity. Round 1 is unchanged: every finding tagged blocking
  funds a fix phase. Round 2 funds the findings that clear the bar, and those alone.
- **Round 3 is still the last the loop funds on its own.** A finding that clears the bar there
  goes to the operator as `review_question`, as before. The bar is now lower, so that question
  can come where the old rule went on. How often it does is AIWF-299's to watch.
- The reviewer and the fix phase's writer are told the new bar through the same lines
  (`reviewer_round_line`, `writer_round_line`). The reviewer's contract already says to tag a
  finding as what it is, never for where the tag sends it.
- **`tools/run_loop.py`**, **`tools/test_run_loop.py`**, **`docs/run-loop.md`** (§ After the last
  phase), and `docs/rationale/principles.md`, whose stale pointer to § The per-phase round now
  names § After the last phase.

## 2026-12-11 — A sweep red the flake fixer places in the slice owes a phase, not a card (v0.10.151, AIWF-294)

Ruled 2026-12-11: the measurement wins. AIWF-155 said a red is "the phase's bug until a
measurement shows otherwise", and AIWF-141 said "a flake the fixer cannot settle becomes a card,
not a phase". Where the test-fixer measures a sweep red as the slice's own, the first now
outweighs the second. On PilotApp slice 039 (0.10.40) a consult ruled a product regression a
flake, the fixer traced it to the product and handed back `issues`, and the red became a card
request that was never filed. The row read as a noted flake, so the branch went out with the
bug.

- **The fixer's verdict says where its measurement put the red:** `placed` is `before_slice`,
  `in_slice` or `unplaced`. `FLAKE_FIX_PROMPT` asks for it, and `test-fixer.md`'s hand-back
  names it.
- **`in_slice` is no flake.** No close-out entry is written and the row is not marked. The
  consult's `flake` record is dropped, and a fresh completion consult is handed the sweep with
  that row red and the measurement under it (`SWEEP_IN_SLICE_NOTE`). It appends the phase, which
  spends a generation as any `appended` does. `flake` is not offered on that suite again in the
  run: the fixer has one round per suite, so a later `flake` would rest on no measurement.
- **`before_slice`, `unplaced`, or a verdict without the field is today's card request,**
  unchanged, so a run resumed from an older plugin goes on as it did.
- `state.json`'s `flakes` records carry `placed` (`runner-state.md`).

## 2026-12-11 — A writer's rewrite of its phase branch is taken, and the gate re-runs (v0.10.150, AIWF-295)

The ruling: a writer may rewrite a phase branch, a rebase onto a moved base on a ruling among
them, and the proof is a re-run of the gate and a full review, the bar the driver's own rebase
meets. The gap AIWF-104 left. The driver checks after every writer and test-fixer round that the
gate's recorded green is still on the branch. After a rebase it is not, and the run bailed
`lost_work`, offering only to restore the branch or clear the record. Only a rebase the driver
had asked for (`rebase_requested`) was taken. It has not happened yet: writers rebased three
times, each before anything was recorded.

- **A branch rewritten onto its base is taken** (`_take_rewritten_branch`, which replaces
  `_take_requested_rebase`). It carries the base's tip and has commits of its own over it, while
  the base carries none of the record's commits. The gate's green is dropped, so the gate re-runs
  before the merge, and the log says so. The writer's and the test-fixer's rounds take it, and so
  does a resume.
- **The full review is the slice review, unchanged.** The card's second half, clearing the
  phase's `reviewed_head` so its review reads the whole range, went with the per-phase review in
  0.10.145: the slice review reads every phase's whole landed range.
- **Still `lost_work`:** a branch that does not carry the base's tip, and a branch reset back to
  its base, which keeps no work of its own. A requested rebase not yet done still asks again.

## 2026-12-11 — A phase worktree's missing setup is recorded, and preflight warns on it (v0.10.149, AIWF-296)

The operator's ruling: record the limit rather than build worktree setup ("it's fine if this
only works for specs repos"). The run loop runs `kc project setup` in a shared repo's own
checkout, and a phase on that repo works in a linked worktree that gets none. A shared repo
whose gate needs what setup installs would go red there on code that is fine. It has not
happened: every repo kc marks shared is a spec repo, with no manifest, gated by the stdlib spec
check, and 16 completed slices with spec-repo worktree phases had no red gate among them.

- **`run-loop.md` says it**: a phase worktree gets no `kc project setup`, so a shared repo's
  gate must need none.
- **Preflight warns under `run`** (`shared_setup`) for each repo kc marks shared whose manifest
  declares a setup, read from `kc project info`. A `warning:` line, never a failure.

## 2026-12-11 — The fixes pass's card carries its entry whole (v0.10.148, AIWF-293)

When a `fix now` did not land in the fixes pass, the run loop restated the entry as a card and
cut it to 200 words, dropping body lines from the end. It fired once, on PilotApp slice 059: the
cut took the entry's whole 206-word body, and the continuation rewrote the card by hand.

- **The card is the entry, whole.** It is an agreed section of a workflow document, which
  `youtrack-usage` files verbatim at the length it has since the word caps left it (KubeCoderConfig
  0.18.10). `FIXES_CARD_WORDS_MAX`, `FIXES_CARD_REST` and `_fit_card` go from `close_out.py`, and
  `fixes_card` returns nothing.

## 2026-12-11 — The doc phase holds `Never print:` paths out of its diffs (v0.10.147)

A leak older than the slice review, found while building it. The doc phase's diff files took
their pathspec from the spec repo's `slices/` hold-out alone, so a file a phase marks
`Never print:` (a key file, an encrypted key, a Secret holding the password to one) went to the
doc-writer in full. Only its `kind: Secret` data was stubbed. The slice review and the gate's
test-fixer already held those paths out.

- **Each repo's file now holds out every `Never print:` path of the phases that landed there**,
  in every section: the landings, the ledger commits and the slice's own reported commits. A
  later phase, the consult or a test round may touch the same file without the line.
- **The row names the held-out paths** and tells the writer to print none of them from git or
  the tree. `plan-template.md` and `run-loop.md` say the doc phase holds them out too.

## 2026-12-11 — The wrap-up's second looks at closed entries go (v0.10.146, AIWF-290)

The unhobbling read's H7. The close-out table's `check` and `recheck` rows gave an entry the
table had closed a second look by the wrap-up before it stayed closed. `check` fired on a broken
entry closed on one label, and `recheck` on one someone noted after the table closed it.

- **Over the 37 slices of 2026-11-11 to 2026-12-11 neither fired once.** In the whole PilotApp
  corpus since 2026-09-29 three fired, and none changed a label. The readout rebuilt each
  entry's state before the wrap-up and asked the plugin's own `_asked` of it.
- **A closed entry now waits for nobody**, whoever notes it. The two rows go from
  `close_out.py`'s worklist, from the wrap-up's table and from `close-out.md`. The article's
  ground is a review step that duplicates what is already decided.

## 2026-12-11 — One review of the finished slice in place of one per phase (v0.10.145, AIWF-290)

The unhobbling read's H4 (`docs/research/unhobbling-read-2026-12-11.md`), with no switch: the
operator wanted it "not behind a flag, so no opt-in or opt-out". Labeller 1.1.0.

- **A phase is writer → gate → merge → `✅ DONE`.** The per-phase review, its fix rounds, its
  question and the phase's `review` stage go. A phase merges straight after a green gate.
- **The loop's tail is sweep → slice review → completion consult → test → docs.** Round 1 reads
  the whole slice: each phase's landed range per repo and the commits its `Review:` ledger gained,
  written to `<slice>/review/diff_r<N>/<repo>.diff` with every `kind: Secret`'s data stubbed and
  every `Never print:` path held out. A range the redactor cannot redact still bails `redaction`.
  The sweep's report is given as fact. A red no ruling covers goes to the consult first, and the
  review runs once a `complete` or the `flake` fixes stand. Where nothing ran, the review is told
  the work is unverified. The reviewer checks against `verification.json`, the rulings and the
  repos' conventions, may delegate, and names each finding's Target in a `target` field.
- **Fixes are phases the driver appends,** one per Target, `### P<id> — Resolve slice review N's
  findings in <target>`, spending no generation. Each carries the reviewed phases' `Review:`,
  `Never print:` and skills. Its writer runs under the review-fix contract, failure-first with
  refutation. Then the tail runs again: the sweep, and the cycle's next round over the fix phases.
  The funding rule is the one the phase review had: round 1 funds every blocking finding, round 2
  on an anchored Blocker alone, round 3 is the cap. Work that lands after a cycle closed, such
  as a consult's appended phase, gets a cycle of its own at round 1.
- **The question has three courses:** fix once more, go on, or stop. Going on is the ruling
  `- proceed R<N> — <why>` under `## Driver rulings`, which also answers the question before it
  is asked. The old `merge P<id>` ruling is a structure error. Findings the slice goes on with,
  and those a round left unfunded beside the ones it funded, become one close-out entry per
  review. A funded finding that names no Target of the reviewed phases is nudged for once, then
  asked; fix once more puts it in a fix phase on every Target.
- **The reviewer's timeout is 2 hours.** It reads the slice, not a phase.
- **What Pilot shows:** a phase is its code step alone. `review` / `review-N`, "Slice review", is
  a step of no phase after the sweep. The debrief has a `Slice review` section and figure.
- **The record:** `state.json`'s `review` holds the reviews, cycles, fix phases, funding and
  question. Its review files are in `<slice>/review/`. A code-reviewer history row has no phase,
  its `round` the review's number and `cycle_round` its round in the cycle. Every writer round of
  a fix phase is kind `review-fix`.
- **A run begun on an older plugin resumes.** A merged phase with a review round on record is
  taken as read. A phase left in its review merges at its gate, and the slice review reads it.
- **Labeller 1.1.0** recognises the slice review's prompts as the code-reviewer's (R3), and
  takes a fix phase's writer as occasioned by the slice review before it.

## 2026-12-11 — The plan-writer sizes phases; the split-the-largest rule goes (v0.10.144, AIWF-290)

The unhobbling read's H6 (`docs/research/unhobbling-read-2026-12-11.md`). A phase is now what the
driver gates and merges together, roughly PR-sized because it is the unit the driver gates,
merges and would roll back, and its size is the plan-writer's call.

- **The rule that the plan's largest or riskiest phase is split, or says why it lands whole,
  goes** from the plan-writer and the plan-reviewer, and so does the reviewer's blocking finding
  for a breach. "Opus 4.5 needed long builds split into sprints to stay coherent", the article
  says, and that need is gone. On Opus 5.5 writer and reviewer spend per 100 lines falls as
  phases grow, and the fix-round rate by size does not rise steadily
  (`docs/research/session-size-read-2026-10-27.md`).
- **"Independently reviewable" goes as a reason for a phase's size**, from the plan-writer, the
  plan-reviewer and `plan-loop.md`. From 0.10.145 the code review reads the finished slice, not
  each phase, so a phase's size buys no extra review.
- **`plugin.json` says the plugin ships 9 agents**, not 11.

## 2026-12-11 — Six places the batch's edits had not reached, found by the prompt audit (v0.10.143, AIWF-289)

Anthropic's prompt audit, run over the plugin after the batch AIWF-289 (the unhobbling read's
P1), found six places where 0.10.137–0.10.142 changed a rule in one file and left its echo in
another. Each is now as the batch meant it.

- **The plan-writer's dispatch prompt no longer asks for the task-shape declaration**
  (`plan_loop.py`'s `WRITER_INITIAL_PROMPT`), which 0.10.138 took out of its definition, the
  reviewer's list and the plan template. The prompt was the one place still asking, so the
  writer would have gone on writing one.
- **A funded review-fix round is told one thing.** `EXECUTOR_REVIEW_FIX_PROMPT` named the
  findings the round is funded for and then said "Resolve each blocking finding failure-first",
  which takes in a blocking finding the round is not funded for. It now says "each of them".
- **Capitals as emphasis leave the dispatch prompts**, as the bold left the agents: "FIRST
  failing statement" twice, "NOT yours to fix", "NOT part of this phase", "BLOCKING work only",
  and the gate that "ran GREEN". The `RED` and `GREEN` of a sweep's rows are labels and stay.
- **The code-writer's lint line loses its batching clause** ("collecting every violation and
  fixing all of them in one message"); "the linter once" stays.
- **The plan-reviewer's list is headed "What to check"**, not "What to attack".
- **`/dev:onboard` lists `rebase-agent` and `arch-design` among the retired agents** a
  pre-plugin copy may hold, each with what replaced it.

## 2026-12-11 — The rebase-agent is removed: the test-agent rebases itself (v0.10.142, AIWF-289)

The last of the batch AIWF-289, the code side of the unhobbling read's R4
(`docs/research/unhobbling-read-2026-12-11.md`). The `rebase-agent` was a Sonnet sub-agent the
Sonnet test-agent dispatched for a rebase its procedure required: a hand-over to a fresh session
of the same model, for work whose rules fit in a paragraph. 0.10.138 put those rules in the
test-agent's own definition — rote conflicts resolved, a semantic one aborted and reported as a
finding, the gate re-run on the head it pushes.

- `agents/rebase-agent.md` is deleted, and the run loop no longer requires it of an installed
  plugin (`REQUIRED_AGENTS`).
- The plugin ships nine agents; `test-agent` and `test-fixer` are the two always-Sonnet ones
  (`agent-dispatch.md`, `run-loop.md`).

## 2026-12-11 — Every acceptance criterion has a verdict before the slice lands (v0.10.141, AIWF-289)

Only the test-agent recorded a verdict per criterion in `verification.json`, the driver read the
file's keys and never its verdicts, and a project with the test phase off landed its slices with
every criterion untouched: "nothing marks them verified", as `run-loop.md` had it. The unhobbling
read's H3 (`docs/research/unhobbling-read-2026-12-11.md`) asks for the check, and the batch
AIWF-289 takes it.

- **The verdict check.** Before the push check and the doc phase the driver holds every
  criterion to a verdict: `pass` or `fail` with a rationale and at least one evidence entry, or
  `owed` with its `owed_after` and a rationale. It runs on the test phase's `clean`, and on its
  `findings` that appended no phase.
- **With the test phase off, the completion consult records the verdicts,** and its prompt says
  so in that case only: a project that runs a test phase dispatches the same consult prompt as
  before. The check then runs on the consult's `complete`, its `flake`, or an `appended` that
  left no phase, before the `complete` is recorded.
- **One nudge, then a bail.** A criterion without its verdict goes back to the round's own
  session once, named with what it lacks, under the role's own timeout. Still without one, the
  run stops on a new error bail, `unverified` (exit 3), and the resume runs the round again.
- **A `fail` is a verdict.** The check is of completeness: what a failed criterion becomes, a
  phase or a close-out entry, stays its author's call under the generation bar. Nine completed
  slices hold a `fail` their run rightly went on from.
- **What it would have caught.** Over the completed slices' final files, 4 of the 116 since
  2026-10-01 would have been nudged, each for a `pass` with no evidence, and none of the 51
  since 2026-11-01. A run with the test phase off had no verdict at all.
- The test-agent's definition names the verdict's values and the check. `run-loop.md`
  § After the last phase, `runner-state.md`, `plan-template.md` and `plan-loop.md` are updated.

## 2026-12-11 — The review's funding is the driver's rule: three rounds, then the operator; the funding and budget consults go (v0.10.140, AIWF-289)

From review round 2, and on any `critical` verdict, a bare Opus session read the review and
decided whether its findings funded another fix round, against a bar its prompt raised by tier:
a reviewer of the reviewer, about 4 % of a slice's spend. At round 5 a second consult chose
between merge and bail. The unhobbling read's H2 (`docs/research/unhobbling-read-2026-12-11.md`)
puts that bar in code, and the batch AIWF-289 takes it.

- **The rule.** Round 1's fix is automatic, as before. From round 2 on only a finding of
  severity Blocker, tagged blocking on an anchor other than `none`, funds a fix round, and the
  round resolves the funded findings alone, named by id to the writer and to the next reviewer.
  With none, the phase merges and its findings are recorded in the close-out report, as a
  merge's always were.
- **Round 3 is the last the loop funds on its own.** A finding that clears the bar there goes to
  the operator as a question, a new bail `review_question` (exit 4). So does a `critical`
  verdict at any round, and from round 2 a verdict whose findings the driver cannot read. The
  cap was 5.
- **The question** offers one further fix round, the merge with the findings recorded, or the
  slice stopped. "Fix once more" lands as a ruling and the resume goes to the writer without
  reviewing again; the review after it asks again where a finding still clears the bar. "Merge"
  lands as a new `## Driver rulings` kind, `- merge P<id> — <why>`, which the resume reads; one
  already in the plan answers the question before it is asked.
- **Gone**: the review-funding and review-budget consults with their prompts, the prose-only
  step that raised the bar early, and the consult's `entries` map of findings to close-out
  entries. A merge's entry now always takes `unknown` for its trigger and impact, so the wrap-up
  looks at it. The completion consult is the one consult left; its prompt is unchanged.
- **A run resumed from an older state** with review round 4 or 5 in flight rules that round as
  one past the cap: it asks or merges.
- **`tools/run_loop.py`** (`review_call`, `REVIEW_ROUND_CAP = 3`, the phase keys
  `review_question`, `funded` and `unfunded`), **`tools/plan_loop.py`** (its plan check takes
  the `merge` kind); **`agents/code-reviewer.md`**, **`skills/run-slice`** (the continuation
  writes the `merge` bullet); **`docs/run-loop.md`**, **`docs/runner-state.md`**,
  **`docs/plan-template.md`**, **`docs/close-out.md`**, **`docs/agent-dispatch.md`**, the README
  and `docs/rationale/principles.md`.

## 2026-12-11 — The stage sessions read small things themselves, and one `progress` call starts a stage step (v0.10.139, AIWF-289)

The stage skills' part of the batch AIWF-289 takes from the unhobbling read
(`docs/research/unhobbling-read-2026-12-11.md`, S1 and S5).

- **The stage sessions keep their context small, and say why (S1).** `/dev:plan-slice` and
  `/dev:run-slice` said "the session coordinates; it never reads the slice" and sent every read
  to a sub-agent: a bail's diagnosis, the answers of a document, the tracker's update, a
  clarification. That was 13 mandated hand-offs, each a fresh Opus session that found its way
  around the slice again for jobs as small as one read. Both now carry the delegation sentence
  of 0.10.138: a read that is large, the slice whole or a bail's logs, goes to a sub-agent
  pointed at the slice folder, and a small one, a document's answers, one doc or a few tracker
  calls, is the session's own. The plan-preparer stays the reader of the slice. The debriefs
  stay the session's own reading.
- **One call starts a step (S5).** `plan_loop.py progress <slice> --ground start` lists the
  grounding and starts it, two publications in that order, and notes the preparer's start;
  `--ground done` makes the preparer's entry in `plan_debrief.json` and ends the step. They
  replace five calls at exact points: `--ground pending`, `--ground active` in a call of its
  own, `debrief.py ground --start`, `debrief.py ground --end`, `--ground done`.
  `run_loop.py progress <slice> --close-out start` does the same for the close-out's
  continuation. `pending`, `active` and `debrief.py ground --start|--end` are still taken, so a
  session running on the old skill text keeps working.
- **`tools/plan_loop.py`**, **`tools/run_loop.py`** (`PROGRESS_START`), **`tools/debrief.py`**
  (its docstring); **`skills/plan-slice`**, **`skills/run-slice`**; **`docs/pilot.md`**,
  **`docs/plan-loop.md`**, **`docs/run-loop.md`**, **`docs/runner-state.md`**.

## 2026-12-11 — The agents and the chat skills state outcomes and say when delegation pays; rituals, mandates, caps and the batching rule go (v0.10.138, AIWF-289)

The prompt half of the batch AIWF-289 takes from the unhobbling read
(`docs/research/unhobbling-read-2026-12-11.md`; the ids below are its own). Each change is "a
hypothesis to measure": AIWF-299 reads the first five slices on the batch against the month
before, and a rule whose loss shows comes back in its minimal form.

- **Comments match the surrounding code (R1).** The code-writer's rule 6 and the code-reviewer's
  rule 4 measure comments against the file's own density, naming and idiom, where they said
  sparse is correct. Never narrating change history and never citing an id local to the slice
  stay.
- **The batching rule goes (R2)** from the code-writer, code-reviewer, test-agent, test-fixer,
  doc-writer, plan-writer, plan-reviewer and wrap-up. Its basis, 1.07 calls per turn, was
  measured on Opus 5.1.
- **Delegation by worth, in one sentence (R3).** "Delegate a piece of work to a sub-agent when
  it is separable — an independent read or search, a component with a clean interface — big
  enough to repay a fresh session's reading, and able to hand back a compact result. Do the rest
  yourself." It replaces the test-agent's "delegate mechanical repair; do not absorb it", the
  doc-writer's surveys and suite repair as a sub-agent's job, the plan-writer's wide survey as a
  sub-agent's job, and the plan-preparer's sub-agent counts by requirement count. The
  doc-writer's ceiling of two `Explore` agents, which was measured, and its wait line stay.
  `docs/AUTHORING.md` holds the sentence for whoever writes the next role.
- **The test-agent rebases itself (R4, the prose half)**, under the rote-or-semantic rules that
  were the rebase-agent's: a semantic conflict is aborted and is a finding. The agent's file
  leaves with the driver's change.
- **The task-shape declaration goes (R5)**: the plan-writer's "declare the task shape first",
  the plan-reviewer's item that checked it, and `## Task shape` in `docs/plan-template.md` and
  `docs/plan-loop.md`. The writer spends planning effort in proportion to what `slice.md` leaves
  open. No tool read the section; a plan that still carries one is unaffected. The reviewer's
  items after it move up by one.
- **Self-checks become properties of the finished work (R6).** A load-bearing claim "carries its
  citation", without "verified this pass"; the plan-reviewer's independent derivation goes; the
  plan-preparer's three checks before each append are three ways an ask holds against
  `grounding.md`; the doc-writer's named reconcile pass is the criterion that a fact says the
  same on every surface that states it.
- **Stance, emphasis and restatements (R7).** The code-reviewer no longer opens "adversarially"
  or says "assume wrong until proven"; "a second opinion, not a prosecution" and the list of
  what to stress stay. Bold that stressed words inside a sentence is plain text across the
  agents. The wrap-up's "What you never do" keeps only what the file does not say earlier.
- **Caps become outcomes (R8).** The done-record is "what a later phase needs and no more",
  where it had a hard cap of about 25 lines; the test-agent keeps suite output short enough to
  read, where it was told to run suites `-q`.
- **Triage (S1, S2).** The session fetches the cards itself, reads a small decision record
  itself, and settles a fate's one fact with a look of a few calls, each through a sub-agent
  only where the sentence above says a hand-off pays. The spot checks of delegated tracker work
  are one query of the batch's cards against the rulings at the end. "Stop means stop" is said
  once.
- **The writing skill (S3).** The heading and the paragraph under it carry the ruling alone,
  where the rule gave about twelve and about sixty words; "structured, never dense" drops its
  counts; the finding-number tuples that closed every rule are out of the prompt (the skill at
  0.10.137 has them). `/dev:document-format` and the plan-reviewer drop their copies of the
  twelve words.
- **`/dev:arch-design` does the design itself (S4).** The `dev:arch-design` agent is removed and
  its bounds and document shape are the skill's. The skill is the goal and two orderings:
  requirements before design, approval before a plan cites it.
- **`docs/AUTHORING.md` (S6).** A skill says what it achieves and when it is done, with numbered
  steps only where their order is a protocol.
- **`CLAUDE.md` (E3).** "Who writes what" keeps who writes the prose and says the rest by the
  delegation sentence; the catalogue of research scripts moves to
  `docs/research/tools/README.md`.
- **`docs/agent-dispatch.md`** § Nested delegation, **`docs/run-loop.md`** (the doc phase) and
  two lines of `docs/rationale/` follow.

## 2026-12-11 — Every role is shown the limits it runs under: its timeout, and its round of the cap (v0.10.137, AIWF-289)

The first change of the batch AIWF-289 takes from the unhobbling read
(`docs/research/unhobbling-read-2026-12-11.md`, H1). No role was shown its session timeout, and
the round caps were hidden from the roles they bind: a role cannot plan around a stop it is
never shown.

- **The timeout.** `run_kc_session` closes every prompt it sends, in either loop, with the
  timeout that send runs under, read from the value the call passes: "This session is stopped 2
  hours after it starts. There is no hurry inside that limit: use the time the work needs." A
  resumed session, a nudge, a recovery or a reattach, is told its turn's limit. No clock and no
  count of what is left.
- **The caps.** The gate-fix round (the writer's and the test-fixer's) says which round it is of
  three and that a gate still red after the last stops the run. The reviewer's dispatch says
  which review round it is of at most how many, and the writer's fix round names the review
  round it answers. Where the project pushes, the test-agent's dispatch names the push check,
  its two nudges and the stop after them, and each push nudge says which it is. The generation
  bar names the cap on follow-up generations.
- **Two defects of the doc gate's fix round.** Its prompt had no place for the round and the cap
  the driver passed, and it ran under the nudge's 15 minutes although it is a fix job. It now
  says its round of three and runs under the doc-writer's two hours.
- **`tools/run_loop.py`** (`timeout_line`, `duration_words`, `PUSH_CHECK_LINE`; `_nudge` takes a
  `timeout`), **`docs/agent-dispatch.md`** § Timeouts, **`docs/run-loop.md`**. The lint's red on
  `import stat` shadowed by a loop variable is fixed with it.

## 2026-12-05 — The doc phase's diff file credits a commit to a role only by the sha the role reports, and closes on the slice's own commits after its phases (v0.10.136, AIWF-285)

AIWF-285 comes from two Fieldnotes reports from PilotApp, dated 2026-12-04, on dev 0.10.123. Since
AIWF-260, the diff file gave a section to every commit in the range from a round's starting HEAD
to its ending HEAD. In PilotApp slice 072 that range ran over PilotAppSpecs, a spec tree other
sessions commit to. It credited two Pilot tasks' design-record commits, about 3,200 lines, to the
completion consult and the test agent. In slice 069 the test agent's rebase-agent rebased main
onto origin/main. That rewrote the range, and the commit renumbering the slice's alembic
revisions and two test fixes were left out of every section. The operator's ruling of 2026-12-05:
"doc_phase/<Repo>.diff credits a commit to a role only by the SHA the role reports in its result
file, never from a range or time window over a tree other sessions commit to, and ends with a
section for the slice's own commits on the branch after its last phase (a rebase, fixes)." A
range over the branch could not have served the closing section: slice 069's rebase brought in
origin's 34 commits by others.

- **The reports.** The completion consult's, the test agent's and the sweep-flake test-fixer's
  result files gain `commits`, each entry a `{repo, sha}`. The test agent's list includes the
  commits its sub-agents made. The rebase-agent's hand-back names the commits that are more than
  a replay: its own commits, and each replayed commit whose conflict it resolved. The
  test-fixer's hand-back names each of its commits by sha. The push check's nudge asks for a
  commit it brings about to be added to the verdict file.
- **`tools/run_loop.py`**: a `base_dispatches` record holds the round's reported `commits`, not
  HEAD ranges, and a `flakes` record takes `commits` too. `_write_doc_diffs` closes each repo's
  file with one section of the reported commits, each headed by the commit and its maker and
  diffed from its parent. No range and no HEAD is read for them. A reported commit that a later
  rebase rewrote is still credited. A merge commit, a commit its repo lacks, an unreadable entry
  and a round with no `commits` on record are each named in the dispatch as missing from the
  files. The consult (on the base only), flake-fix, push-nudge and doc-phase prompts say so.
- **`agents/test-agent.md`**, **`agents/rebase-agent.md`**, **`agents/test-fixer.md`** and
  **`agents/doc-writer.md`** rule 1; **`docs/run-loop.md`** and **`docs/runner-state.md`**.

## 2026-12-05 — The plan-reviewer's charter says a requirement cited by its number alone is the intended form, and drops "nobody downstream reads slice.md again" (v0.10.135, AIWF-284)

The plan reviews of IntercomServer slice 007 and FieldnotesApp slice 007 both nearly raised the
number-only requirement lines of `plan.md` (`R1: slice.md requirement 1, verbatim`, as the
plan-preparer seeds them) as a blocking gap, and settled it only by reading plan-preparer.md's
step 5. The charter told them nobody downstream reads `slice.md` again, while the preparer says a
role that needs a requirement's words opens it. The operator's ruling of 2026-12-05: "the
plan-reviewer's charter says number-only requirement lines are the intended form and a role that
needs the words opens slice.md, and its line "nobody downstream reads slice.md again" goes."

- **`agents/plan-reviewer.md`**: the line goes; the inputs say a requirement `slice.md` holds
  unchanged is cited by its number alone, that this is the intended form and not a finding, and
  that a role that needs its words opens `slice.md`. The reviewer is still the only check of the
  plan against `slice.md`.
- **`docs/plan-loop.md`**, **`tools/plan_loop.py`**'s docstring, **`skills/plan-slice/SKILL.md`**
  and **`docs/rationale/principles.md`** said the same thing and now don't: the loop's review is
  the only check of the plan against `slice.md`, and the skill has nobody downstream read
  `slice.md` except for a requirement's words.

## 2026-12-05 — A red gate's run on the merge base is measured in a worktree of its own, and the writers' prompts say a preview-mode Playwright run needs a build of the tree (v0.10.134, AIWF-283)

PilotApp slice 072 P4's gate went red, and the driver ran the red on the merge base by checking it
out in the phase's own tree. The frontend's test command built `dist/` from the base, and that
build stayed when the branch was checked back out. The test-fixer's "green alone on the tree" was
a preview-mode Playwright run, which serves `dist/` and builds nothing, so it ran against the
base's frontend. The next code round, 1 h 25 m of a 2 h 55 m phase, went largely on rebuilding and
measuring both trees. The operator's ruling of 2026-12-05: "after measuring a gate on the merge
base, run_loop.py leaves no build output of the base in the tree (it measures in a worktree, or
rebuilds on the phase branch before anything else measures), and the test-fixer's and
code-writer's prompts say a preview-mode Playwright run needs a build of the tree."

- **`tools/run_loop.py`**: `_base_run` adds a linked worktree at the merge base under the scratch
  root, runs `kc project setup` there and then the red commands, and removes it whatever happened.
  The phase's tree is never checked out to the base. A worktree that cannot be added or set up is
  no measurement (`not_run`). The worktree rather than a rebuild on the branch, because a
  project's `build` target need not make what its test command builds: PilotApp's test builds
  `VITE_TEST_MODE=true pnpm build-fast`, its `build` runs `pnpm build`. The test-fixer was already
  told to measure the base in a worktree of its own.
- **`agents/test-fixer.md`**, **`agents/code-writer.md`**: a Playwright run in preview mode serves
  the build on disk and builds nothing, so the tree is built first, the way the gate's test
  command builds it.
- **`docs/run-loop.md`**: the measurement's run on the merge base as it now runs.

## 2026-12-05 — Triage cites by its id the ruled wording the decision record already holds (v0.10.133, AIWF-282)

PilotAppSpecs slice 075's `slice.md` ran to 68 KB, a third of it a proposal quoted whole from
history after `design/` had absorbed it as F173, beside F173 itself and the operator's note three
times over; the plan preparer read it twice and the plan writer and plan reviewer once each, and
all three named it the stage's main cost. The operator's ruling of 2026-12-05: "dev:triage quotes
a slice's ruled wording whole only where design/ does not hold it yet; a passage already absorbed
into the record is cited by its id (feature or decision number) and the commit that absorbed it."

- **`skills/triage`**: step 2's read of the decision record also reports each passage of an
  item's ruled wording the record already holds, by its id and the commit that absorbed it; step
  7 puts such a passage into `slice.md` as that citation (`F12.3, absorbed in 1a2b3c4`), a
  requirement it covers keeping its line on the list, and quotes whole only what the record does
  not hold yet. The description says it too.

## 2026-12-05 — No driver starts beside a live one whatever run.lock says, and run.lock is ignored by git (v0.10.132, AIWF-281)

On 2026-12-03 and 04 a `git add -A` in a shared spec tree tracked two running slices' `run.lock`,
and another session's `git pull --rebase --autostash` wrote the files back: new files the live
drivers did not hold, so the flock read free, `wait` said `gone`, and both stage sessions resumed
a second driver. In PilotApp slice 069, P4 merged on the second reviewer's signoff while the
first held a blocking defect. The operator's ruling of 2026-12-05: "run_loop.py never starts or
resumes a driver beside a live one. Besides the run.lock flock, it checks the driver that
state.json records and refuses with what it found, so a lock recreated under a live driver no
longer reads as gone. A slice's run.lock is ignored by git, so a sweep commit in a shared spec
tree cannot track it."

- **`run_loop.py`**: `run`, `run --resume` and `fixes`, once they hold the lock and before
  anything is read or written, read the driver `state.json` records and refuse with exit 2 while
  it lives, naming the record and what they found (`recorded_driver_live`): on this host, a
  process with its pid that is no zombie and started no later than the record's `started`, with
  30 s of slack, a later one being a pid reused since. A driver recorded on another host is not
  checked: its pod's process table is not this one's, and the flock alone speaks for it there.
  `wait` counts such a driver as running, the plan loop's `wait` the same from `plan_state.json`,
  and `status` names it.
- **`run_loop.py`**: the driver that takes the lock adds `/slices/**/run.lock` to the spec repo's
  `info/exclude` (`ignore_run_lock`), local to the checkout that every session there shares and
  to its worktrees, never a commit; one it cannot write is a warning and the run goes on.
- **`docs/runner-state.md`** § Resume and crash recovery says both, and **`skills/run-slice`**
  step 5 waits on a refusal for a recorded live driver as on a held lock.

## 2026-12-05 — The plan preparer cites what it checked for an access it says is missing (v0.10.131, AIWF-280)

PilotApp slice 070's preparer grounded "this environment holds no credential for production's
database" and built requirements decision D3 on it, though every PilotApp environment carries
`PILOTAPP_PRD_DB_*`; the operator had to ask Pilot's chat before ruling. The operator's ruling of
2026-12-05: "plan-preparer.md says a grounding that the environment lacks an access (a
credential, a tool, a service) cites what it checked: kc env describe, the repo's
.kubecoder/config.yaml secrets and env entries, and the variable names set (env | cut -d= -f1)."

- **`agents/plan-preparer.md`** step 2, Ground it, says it beside the premise a command settles:
  a grounding that the environment lacks a credential, a tool or a service cites `kc env
  describe`, the secrets and env entries of the repo's `.kubecoder/config.yaml` and the names of
  the variables set (`env | cut -d= -f1`, never a value), and an absence that cites nothing it
  checked is no grounding.

## 2026-12-05 — An environment change the run needs is pushed to the default branch first (v0.10.130, AIWF-279)

IntercomServer slice 006's planning gave the run an OpenAI key by committing a `secrets:` line to
the repository's `.kubecoder/config.yaml` in its own environment, not pushed, and asked the
operator to restart that environment after planning and before the run. Under Pilot the run gets
an environment of its own, made from the default branch, so neither the line nor the restart
would have reached it, and the ask had to be re-ruled. The operator's ruling of 2026-12-05:
"docs/pilot.md and plan-slice's continuation section say that under Pilot each stage runs in an
environment Pilot makes from the repository's default branch, so an environment change the run
needs (a secret, a tool, a port) is pushed before the run starts, and restarting the planning's
environment is never the route."

- **`docs/pilot.md`** § A turn's end is the run's end says it: each stage runs in an environment
  Pilot makes for it from the default branch, a stage's later turns come back to it, KubeCoder
  reads `.kubecoder/config.yaml` there as it starts, and so what the run's environment needs is
  pushed to the default branch before the run starts, never a restart of the planning's.
- **`skills/plan-slice/SKILL.md`** § The continuation carries it out: an environment change the
  run needs is committed and pushed to the default branch before the loop runs where the grants
  pre-approve the push, comes back as an ask where they do not, and is never a restart of the
  planning's environment or an action asking the operator for one.

## 2026-12-05 — The fixes pass sets up its repos and bails, uncarded, where it cannot (v0.10.129, AIWF-278)

IntercomServer's fixes pass met `/work/scratch/Architecture`, the scratch clone its run's end had
removed. It raised `FileNotFoundError`, which the pass took for a soft failure: it landed
nothing, carded every fix-now entry untried, one in IntercomClient, a repo that was there,
included, and exited 0. Cloned by hand, the same pass landed both fixes. The operator's ruling of
2026-12-05: "run_loop.py fixes sets up every repo its fix-now entries target, re-cloning a
scratch repo the run's end removed as the run's setup does; a setup failure is a bail that leaves
the fix_now marks on, never carded."

- **`tools/run_loop.py`** `_fixes_setup` runs first in the pass, before the store is committed.
  It takes the repos the pass works in from the run's record: the primary, every code repo in
  `bases` and every merged phase's root. A gone one that is the clone of a `github:` target the
  plan names, a phase's or a push hold's, is cloned again unowned and put on its recorded base.
  Then `kc project setup` runs in each, as at a run's start, a red still a warning. A repo it
  cannot bring back, or a setup that raises, is `FixesSetupFailed`, which `_fixes_pass` lets
  through. `_fixes` then writes `bailout.json` with reason `fixes_setup`, a line per repo, and
  exits 3. Nothing is carded, the store is untouched, and every mark stays on. A pass deletes a
  stale `bailout.json` as it starts, and `wait` gives the bail's `reason:`, `bailout:` and the
  pass's own command as `next:`.
- **`docs/run-loop.md`** § The fixes pass and **`docs/runner-state.md`** § bailout.json say it,
  with the `fixes_setup` row.
- **`tools/test_run_loop.py`** covers the setup in each repo, a removed clone cloned again with
  its fix landing, the bail with every mark on and the relaunch that lands the fixes, and the
  stale `bailout.json`.

## 2026-12-05 — The line-number check passes a container image's tag (v0.10.128, AIWF-277)

The citation check of `asks.py` and `close_out.py` read `dotnet/aspnet:9.0` as the line citation
`dotnet/aspnet:9`, and refused it. Two authors in IntercomServerSpecs and IntercomServer had to
reword a close-out body without the image `mcr.microsoft.com/dotnet/aspnet:9.0`. The operator's
ruling of 2026-12-05: "the line-number citation check in asks.py and close_out.py skips a
name:digits.digits that reads as an image tag (a registry/name:tag reference), and a test covers
dotnet/aspnet:9.0."

- **`tools/asks.py`** `_LINE_CITATION` no longer matches a `:<digits>` followed by `.<digit>`, so
  `name:9.0` and `name:9.0.1` pass. `path:12.` at a sentence's end is still refused.
- **`tools/test_asks.py`** and **`tools/test_close_out.py`** cover `dotnet/aspnet:9.0` passing the
  check, the second through `close_out.py append`.

## 2026-12-05 — A citation quotes one physical line, a code line with double quotes in a backtick span (v0.10.127, AIWF-276)

Two kinds of quote defeated § Citing a line's `grep -n`. A sentence quoted whole from prose wrapped
at about 100 columns spans two lines: a plan reviewer of IntercomServer slice 005 got no match for
two correct quotes. A code line holding double quotes was written as a backslash-escaped string,
which no source line holds, or cut short at its first inner quote: the plan-preparer's seeded
Grounding did it, and the plan writers of IntercomServer slices 001 and 005 redid their
citations. The operator's ruling of 2026-12-05: "spec-tree.md § Citing a line, and the
plan-preparer's and plan-writer's instructions, say a quote is a fragment on one physical line and
a code line holding double quotes is quoted in a backtick span; the citation checks of asks.py and
close_out.py flag an escaped quote inside a quoted citation and a quote that ends in an opening
parenthesis or quote."

- **`docs/spec-tree.md`** § Citing a line says both, and that the CLIs refuse the two faults.
- **`agents/plan-preparer.md`** step 4 and **`agents/plan-writer.md`** § Method say it where they
  ask for a quoted line. The writer's line adds that verification.json's JSON escaping is the
  file's, not the quote's.
- **`tools/asks.py`** `citation_problems` also flags a double-quoted span that holds `\"`, or that
  ends in `(`, `‘`, `“`, or a `'` or backtick that opens. Fenced blocks and backtick spans are
  exempt, so a code line quoted as it stands always passes. Every author's CLI of `asks.py` and
  `close_out.py` refuses it, and the loops' API stays unchecked.

## 2026-12-05 — The code writer and the code reviewer note an entry the phase resolved (v0.10.126, AIWF-275)

A close-out entry that a phase's commit resolved reached the wrap-up as live, and the wrap-up had
to find out again that it was fixed. The code-writer's rule 1 called the report "append only", and
the code-reviewer's rule 9 allowed only `append` and `relabel`. Their dispatch lists `append`,
`note`, `strike` and `amend`. In PilotApp slice 071 P3, the commit under review resolved entry P2,
and the reviewer could say so only in its review file. The operator's ruling of 2026-12-05: "the
code-writer's and code-reviewer's instructions say a close-out entry the phase's commit resolved
is noted (close_out.py note, naming the commit), by the writer or else by the reviewer, and each
role's rule lists the same verbs as its dispatch."

- **`agents/code-writer.md`** rule 1 and **`agents/code-reviewer.md`** rule 9 list their
  dispatch's verbs, each with what it is for in that role. `note` marks an entry the phase's commit
  resolved and names the commit: the writer notes it, or the reviewer where the writer did not.
  `amend` corrects an entry's text, and `relabel` stays the reviewer's. Neither role uses `strike`:
  striking what a phase resolved stays the completion consult's job, and the note tells the consult
  to do it.
- **`docs/close-out.md`** § Who writes what, when has the same note under each role.

## 2026-12-05 — A `fix now` on the operator's word: Pilot's on their standing word, theirs from a later document (v0.10.125, AIWF-237)

The fixes pass refused every `fix now` Pilot chose on the wrap-up's request for the operator's
word (`propose --word`), and the continuation asked again in a new document. Two dead ends came of
it. The operator lets Pilot accept a correction of PilotApp's `design/database.md` to what was
built (2026-11-07, 2026-11-15), and PilotProjects' rules have Pilot answer it `Agree`, its note
citing that standing word. That `Agree` came back to them all the same, in slice 065. When the
operator answered the new document themselves, `fix-now` still refused: it read only the entry's
own ruling, Pilot's. The operator's ruling of 2026-11-26: "fix-now also takes the operator's
answer from a later asks document (fix-now --word asks/<n>-<slug>.md#<block>), refused unless
that block's by is a person's handle, so an edit a rule keeps for the operator is made on their
own answer after Pilot's was refused."

- **`close_out.py fix-now --standing "<words>"`** marks Pilot's ruling of a request for the
  operator's word when the words are quoted from its note, where the note says the operator's
  standing word lets Pilot accept the edit. The plugin names no project and no file: which edits
  the operator delegates is Pilot's rules', and the note is where Pilot says it used them. Every
  other edit a rule keeps for the operator stays on their own word.
- **`close_out.py fix-now --word asks/<n>-<slug>.md#<block>`** marks an entry on the operator's
  own answer in a later document. It is refused unless that block's `by` is a person's handle.
  The fix it makes is signed as their ruling, not Pilot's.
- **`docs/close-out.md`** § The continuation and **`docs/close-out-template.md`** (the `fix_now`
  mark's `standing` and `word`, the verb's row) say both. **`/dev:run-slice`** § The close-out
  answered reads a document the close-out's continuation registered by the same steps, so a
  `fix now` answered there reaches the fixes pass.

## 2026-12-04 — `/dev:inbox` goes (v0.10.124)

The operator ruled on 2026-12-04 that the inbox skill goes entirely (ruling 4 of FieldnotesAppSpecs'
`handovers/submit-starts-a-pilot-project_2026-12-04.md`). After a Fieldnotes submit, the actioner
routes each card it files: a slice-sized one goes to the pre-filtered state, its repository's
`/dev:triage` batch, and the rest go into an unattended Pilot project. The rest of the intake
queue waits for the sweep-up projects. The skill stayed until FieldnotesApp's Inbox screen, which
ran it, had left production.

- **`skills/inbox/`** is removed.
- **`/dev:triage`** step 1: the pre-filtered batch is what the actioner routes there and what the
  operator moves there by hand; the rest of the intake queue waits for the sweep-up projects.
- **`docs/project-contract.md`** § 3: a card reaches the pre-filtered state by the host's own
  intake or by the operator's hand. The unattended pass, the hand-back mark and the night-shift
  mark go: they came with the inbox in 0.9.81 and nothing else in the plugin reads them.
- **The plan-preparer**, **`docs/pilot.md`**, `plugin.json`'s description, `README.md`,
  `CLAUDE.md`, `docs/ADOPTING.md` and `docs/rationale/overview.md`: the skill is no longer named,
  and the overview loses its Inbox row and the operator's inbox touch point.

## 2026-12-04 — Every dispatched session is started with `NO_ORCHESTRATION=1` (v0.10.123)

The operator wants every top-level session to delegate its jobs to sub-agents by default. A
session-start hook on the shared home injects that prose into every session unless
`NO_ORCHESTRATION=1` is set. The sessions the loops start do their work themselves, so the
launcher sets the variable on each of them. The variable is harmless without the hook, so this
version installs first and the hook is registered after it.

- **`tools/run_loop.py`**: `run_kc_session` passes `-e NO_ORCHESTRATION=1` (`LAUNCH_ENV`) on every
  `create-headless`, for a role, a consult with no role and a resume alike, beside the caller's
  `extra_env`.
- **`docs/agent-dispatch.md`** § Spawning: the variable and why.
- **`tools/test_run_loop.py`**: the pair on every create.

## 2026-12-04 — A run role hands back an `action` mid-run (v0.10.122)

AIWF-266 comes from four Fieldnotes reports from PilotProjects and IntercomServer. A run that
waited mid-run on an act outside it — someone runs a step and pastes back its output, or Pilot
runs a Terraform plan Job through a work item — had no role that could hand back an `action`.
The act reached Pilot as a question, which Pilot's claim route cannot take (Ansible slice 066),
or as a test agent's `blocked`, an error that cost a diagnosis round each time (IntercomServer
slices 002 and 005). The operator ruled the scope on 2026-12-04: the existing question stop,
with an `action` for its ask, for the code-writer and the test agent alone. No checks before a
phase as the actions owed before a run have, and no action handed back while the run goes on.
P-283, Pilot claiming a question instead, goes to slice 071's D2.

- **`tools/run_loop.py`**: the code-writer and the test agent may hand back `action`, its
  `summary` what to do and an optional `paste_back`. The driver bails `run_action` (exit 4) on a
  document whose ask is an `action`, and resumes as after a question: a writer at the review
  stage goes straight back to a writer round, its review file tagged with the action (the phase's
  `run_action`), and the test phase runs again. The resumed round's why, "Follows what was pasted
  back on the action the run stopped on"; the close-out's event for the stop names an action.
- **`tools/labeller_records.py`** (labeller 1.0.3): an `action` takes the `question` outcome
  label, the round after it is its continuation, never rework, and a test agent's resumed round
  links to its action as a writer's does to its question.
- **`agents/code-writer.md`**, **`agents/test-agent.md`**: the `action` outcome; the test agent
  reads the rulings for a paste-back before it asks for one again.
- **`agents/plan-writer.md`**: an act the run needs part-way is planned as the stop of the role
  that needs it, handing back `action`, never as a `blocked` or a `question`.
- **`skills/run-slice/SKILL.md`**: § The continuation puts an action's Done note, the paste-back,
  into `plan.md`'s rulings before the resume.
- **`docs/run-loop.md`**, **`docs/runner-state.md`**: the outcome, the `run_action` reason and
  phase marker, the resume's why.
- **`tools/test_run_loop.py`**, **`tools/test_labeller_records.py`**: the cases.

## 2026-12-04 — A card request's section has no word limit (v0.10.121)

AIWF-269 comes from four Fieldnotes reports, from SonosDisplay, Ansible, PilotApp and
IntercomServerSpecs. The tracker's 200-word limit no longer applies to a card filed verbatim
from a close-out section (`kubecoder:youtrack-usage`, KC-238). The operator ruled that the
models already keep a card short, so no hard limit is needed.

- **`tools/close_out.py`**: `propose --card` and `restate` no longer refuse a card request's
  section over 200 words. `restate` no longer prints the section's word count, and the
  `card:author` worklist line no longer names a limit. The run loop's own card on an entry
  the fixes pass did not land is still cut, as before (`fixes_card`). Its limit is now
  `FIXES_CARD_WORDS_MAX`, renamed from `CARD_WORDS_MAX`.
- **`agents/wrap-up.md`** and **`docs/close-out.md`**: the rule to cut a card request to 200
  words is gone.
- **`tools/test_close_out.py`**, **`tools/test_run_loop.py`**: the tests and asserts that held
  a card request to the limit are gone. Those that pin the run loop's cut stay.

## 2026-12-04 — `close_out.py fold` prints the `rule` a ruled entry's fold is recorded with (v0.10.120)

AIWF-268 comes from two Fieldnotes reports from PilotApp and PilotAppSpecs. In a run's
continuation, `fold` printed `strike … --by <you>` as its next step. But § The continuation
records every ruling with `rule --did --commit`. So a session that followed the printed line
struck the entry and left its ruling with nothing recorded as done.

- **`tools/close_out.py`** `fold`: for an entry that holds a ruling, it now prints `commit and
  push it, then: close_out.py rule <report> <id> --did "folded into slice NNN" --commit <sha>`.
  An entry without a ruling, which is the wrap-up's fold, still gets `strike … --by <you>`. The
  help and the docstring say so. The same next step appears where staging fails.
- **`docs/close-out.md`** § The continuation, the `fold into <slice>` bullet: commit and push the
  fold, then record it with the `rule` that `fold` prints.
- **`tools/test_close_out.py`**: a new test folds an entry the operator ruled, checks the printed
  `rule`, and runs it once the fold is pushed.

## 2026-12-04 — `labeller.md` lets a collector ask appended once more on a `calls` answer (v0.10.119)

AIWF-265 comes from entry I3 of PilotApp slice 052's close-out. The labeller reads a transcript
as it stands, so a file that gained a Call between the collector's reading and the labelling
answers `whole` with `why` `calls`, though its checkpoint is still good. The page said a `whole`
answer is labelled whole in the same walk, so a collector built from it read, labelled and sent
whole every transcript that grew mid-labelling, and PilotApp's planned retry (P-492) departed from
the contract as written.

- **`docs/labeller.md`** § The label request and answer, "The answer `whole`", says so in one
  sentence: on `calls` the collector may read the file again and ask once more appended, from the
  same `from` and checkpoint, and goes whole only if that is answered `whole` too. The labeller's
  code and its version, 1.0.2, are unchanged.

## 2026-12-02 — `labeller.md` says Pilot holds no Call for a `<synthetic>` line (v0.10.118)

AIWF-264 comes from entry P4 of PilotApp slice 052's close-out. § Names both sides compute counts
a `<synthetic>` model line as a Call, and says the collector hands its Calls and the labeller
labels exactly those. Pilot's collector holds no Call for that line: it reads it as an
`api_error` Event. It hands the labeller the line's id beside its Calls, and publishes none of its
labels. The page did not say so. A collector written from it that handed only the Calls Pilot
holds would get `calls_mismatch`, and no labels, for every transcript holding a request that
failed for good.

- **`docs/labeller.md`** § Names both sides compute says so, in one sentence. The labeller's code
  and its version, 1.0.2, are unchanged.

## 2026-12-02 — the labeller lists each driver Test Run's suite in `test_suites` (v0.10.117, labeller 1.0.2)

AIWF-263 comes from entry B1 of PilotApp slice 052's close-out. A label answer's `test_suites`
holds each suite a Test Run names, but the labeller listed only the suites of the Tool Calls' runs.
A run stage's anchor also carries the driver's Test Runs, whose suite, `<repo>/<component>/test`,
it never listed. Pilot refuses a labelling whose Test Run names a suite the call does not list. So
production's collector, under the labeller 1.0.1, published every run stage's anchor transcript
with its facts and no labels.

- **`tools/labeller_engine.py`** adds each driver Test Run's suite to `test_suites`, named as a
  Tool Call's run names it, `Repo backend test`. A suite a Tool Call's run already names is listed
  once.
- **The labeller is at 1.0.2**, a patch: the labels Pilot holds stay right. The collector keys a
  refusal on the labeller's version, so the anchors Pilot refused are labelled again whole once
  1.0.2 is installed.
- **`docs/labeller.md`** § Test Runs and CI Builds gives a Work Unit's Test Run's suite its name.

## 2026-12-02 — the test agent pushes after a rebase only on a gate it ran itself (v0.10.116)

AIWF-262 comes from one Fieldnotes report from PilotApp, dated 2026-11-23. In PilotApp slice
053's test phase the rebase-agent reported the rebased branch green. The test agent pushed on that
report without running the whole backend suite, and Build-Main built red: a 38-minute CI round
before the fix. The test agent's own debrief: "The rebase agent's report of green was wrong ... I
should have run the whole backend suite myself before pushing." The operator ruled the fix on
2026-11-26 and confirmed its readings on 2026-12-02.

- **`agents/test-agent.md`** rule 3: a push after a rebase rests on a gate the test agent ran
  itself on the head it pushes. The gate covers every component whose files differ between the
  head before the rebase and that one. A sub-agent's report of green, the rebase-agent's or the
  test-fixer's, never stands in for it: the gate the rebase-agent runs decides only whether its
  rebase is clean.

## 2026-12-01 — the wrap-up's fixes pass lands the design-record change a fix now ruling makes (v0.10.115)

AIWF-261 comes from one Fieldnotes report from PilotApp, dated 2026-11-23. In PilotApp slice
066's fixes pass, entry I2 was ruled `fix now` over a passage of the design record (F156.13). The
wrap-up's fixes pass said a fix covers the tests and the doc lines that state the old behaviour,
and nothing about the record. The agent found what to do — a `decisions.md` row (D277) and the
passage's `(→ D277)` mark — only by searching git history for slice 059's precedent. The doc
phase has run by the fixes pass, so a record change left for later leaves the record
contradicting the code. The operator ruled the change on 2026-11-26 and confirmed on 2026-12-01
that the wrap-up finds the record's convention through the spec repo's `README` or `CLAUDE.md`.

- **`agents/wrap-up.md`** § The fixes pass: a ruling that overrules a passage of the project's
  design record lands the record's change in the same pass, in the spec repo, as the project's
  own convention for its record says.

## 2026-12-01 — the doc phase's diff file gives a section to every commit the run made on the base outside a phase (v0.10.114)

AIWF-260 comes from one Fieldnotes report from PilotApp, dated 2026-11-23. In PilotApp slice 066
the completion consult committed on main: it reworded a schema, a docstring and the OpenAPI
cache. The doc phase's diff file had a section per merged phase and per ledger commit, and none
for that commit. The doc-writer found it only by running `git log` beside the file. The operator
ruled the fix on 2026-11-26 and confirmed its readings on 2026-12-01: the sections cover this
run's own dispatches only, and the test phase's commits are among them.

- **`tools/run_loop.py`**:
  - **The record.** The completion consult and each test-agent round record every `bases`
    repo's HEAD before the spawn and after the round (`state["base_dispatches"]`). A reattached
    test round keeps its record. A consult the driver died in has no `after`, so its range ends
    where the next record's begins. The test-fixer on a sweep flake already had its range in
    `state["flakes"]`.
  - **The sections.** `_write_doc_diffs` gives every commit in those ranges a section of its
    own, after its repo's landed and ledger sections. The section is headed by the commit and
    the role that made it. A commit a section above already carries, a merge, and a commit
    only to `slices/` get none. A commit made outside those rounds — another run's merge, a
    hand commit — stays out of the file, as 0.9.16 intended. Another run's work
    fast-forwarded onto the base during a round still reads as that round's: the range
    cannot tell it apart.
- **`docs/run-loop.md`**: the doc phase's dispatch covers the new sections.
- **`docs/runner-state.md`**: covers `base_dispatches` and the flake record's `head_before`.
- **`agents/doc-writer.md`**: rule 1 names the new sections.

## 2026-12-01 — the kill check covers the sweep, the doc gate, the wrap-up gate and tool containers (v0.10.113)

AIWF-259 comes from two Fieldnotes reports from PilotApp, dated 2026-11-23. In PilotApp slice 066
the loop-tail sweep handed the completion consult `PilotApp/frontend test → RED (reproduced)` as a
failing suite. No test had failed: the modern-app tool container had died at its 8Gi limit, and
both runs ended on cexec's line `the connection to the modern-app tool container was lost while
the command was running`. AIWF-139 (0.10.61) checked for a kill only in the phase gate, and only
for services. The operator ruled the fix on 2026-11-26 and confirmed its readings on 2026-12-01.

`kc env describe` reports no last termination for a tool container. So a tool's row says that the
container was lost, not that memory killed it, nor at what limit.

- **`tools/run_loop.py`**:
  - **Reading a kill.** `lost_tool` reads cexec's lost-connection line from a command's output.
    `killed_containers` returns the services kc says were OOM-killed since the command began,
    plus the tool container that line names. Where kc does not answer, the tool is still read
    from the log.
  - **The gates.** The phase gate, the migration check, the doc gate (`_doc_gate_cmd`) and the
    wrap-up's gates (`_wrap_up_sibling_gate`, and its primary run through the doc gate) bail
    `service_oom_killed` on either kind of kill. The bail's details and ask name a tool
    container's entry under `tools:`.
  - **The wrap-up.** `_wrap_up` lets that one bail past, as it does an interrupt: no leave-out,
    and the resume starts the stage over. The fixes pass leaves its fixes out, with the kill as
    the reason.
  - **The sweep.** A red row with a kill keeps `killed`, is not re-run, and reads
    `RED: <name> OOMKilled at <limit>` or `RED: <tool> tool container lost mid-run`.
    `SWEEP_KILLED_NOTE` tells the completion consult and the test phase that it is no test
    failure and that the memory is the operator's. `flake` is not offered while such a row
    stands.
  - **The merge base.** In a red gate's measurement, a lost tool makes the run `oom_killed`.
- **`docs/run-loop.md`**: § Protocol invariants covers both kinds of kill and every gate.
  § After the last phase covers the sweep row and the wrap-up's pass-through.
- **`docs/runner-state.md`**: covers the sweep row's `killed` and the wider
  `service_oom_killed` row.

## 2026-11-30 — the dispatch line names `show` beside `list` (v0.10.112)

AIWF-258 comes from one Fieldnotes report from AIWorkflow, dated 2026-11-23. A completion consult
that strikes or merges entries needs their bodies, proposals and notes, and `list` prints only
each entry's id, headline, severity and Consequence line. `show` prints all of it, read-only, but
the dispatch line, the one text a bare consult is sure to read, named only `list` and forbade hand
edits. So a consult read `close-out.json` with a python one-liner. The operator ruled the fix on
2026-11-26.

- **`tools/close_out.py`**, `DISPATCH_LINE`: `list` is followed by `show <id>…`, an entry in full,
  read-only (body, notes, proposal, options), so every dispatch, a consult's among them, reads an
  entry through the tool, not the store's JSON.
- **`docs/close-out.md`**: the paragraph on `show` names a consult among its readers, and says
  that this is why the dispatch line names it.

## 2026-11-30 — the wrap-up's first pass searches the suites before a fix (v0.10.111)

AIWF-256 comes from one Fieldnotes report from AIWorkflow, dated 2026-11-20. In PilotApp slice
050 the wrap-up's first pass dropped a safe fix (entry B3): a later phase's walk test made a read
fail by putting a folder where the reader opens a file, which is the very case the fix took as a
file gone. The backend gate went red, and the first pass had no rule but to take the fix back.
That cost a backend run of about five minutes and a rebase of four later commits, and the fix
then waited on a ruling. The fixes pass, by contrast, already changes the tests that state the
old behaviour. The operator ruled the fix on 2026-11-26 and confirmed its two readings on
2026-11-30.

- **`agents/wrap-up.md`**, A fix, step 3: before the edit, search every suite, not only the one
  the targeted test is in, for the tests that pin the behaviour the entry calls wrong. A test
  whose only role is to inject the fault the fix removes changes in the fix's commit, with
  another fault of the same kind as its injection. A test that states the old behaviour as wanted
  puts the fix beyond the bar: a card request or a `note --left` naming the test, with no edit
  and no gate run.
- **`docs/close-out.md`**, the wrap-up's table: the "within its bar" row says the same.

## 2026-11-30 — plan-slice names `run_in_background: false` for its sub-agents (v0.10.110)

AIWF-255 comes from one Fieldnotes report from AIWorkflow, dated 2026-11-19. Claude Code's Agent
tool runs a sub-agent in the background by default. A stage session that ends its turn while its
agent runs in the background has ended its run. run-slice's skill and `pilot.md` name the flag;
plan-slice's skill did not, and slice 065's planning session dispatched its preparer in the
background, catching it within seconds. The operator ruled the fix on 2026-11-26.

- **`skills/plan-slice/SKILL.md`**: the sub-agent bullet names `run_in_background: false`, in
  run-slice's wording, and step 3's dispatch of `dev:plan-preparer` says it again at the call.
  The other sub-agent calls in the skill are left to the bullet.

## 2026-11-29 — a merge event names the entry that carries each finding (v0.10.109)

AIWF-254 comes from one Fieldnotes report from AIWorkflow, dated 2026-11-19. When the
review-funding consult merged a phase with unresolved findings, it added the event "P<n> merged
with unresolved review findings after r<k>" with trigger, impact and signal all `unknown`, so the
wrap-up got it as a `look`. Each of those findings was already an entry of its own, and every
label the wrap-up could give the event sent it somewhere wrong. In PilotApp slice 063, F1 was test
gap T1 and F2 was improvement I2; the wrap-up spent several minutes on dry-runs, then gave the
event F1's labels and struck it on T1's commit. The operator ruled the fix on 2026-11-26.

- **`run_loop.py`'s `_review_funding_consult`**, at the funding and the budget site alike, asks
  the consult that merges for `entries` in its verdict: the entry that carries each unresolved
  finding, which the consult enters itself where none does yet. When every finding names a
  live entry (`close_out.py`'s new reader), the event's Consequence reads "none — each finding
  is an entry of its own: F1 is T1, F2 is I2.", and the tool labels it none/none/none. Where any
  finding does not map, the Consequence stays as it was and the labels stay `unknown`.
- **`close-out.md` § The labels** says an event whose findings are each entered elsewhere
  describes no problem of its own. **`run-loop.md`** says when the merge event is such an event.

## 2026-11-29 — the plan loop's scratch check refuses only a clone's path (v0.10.108)

AIWF-252 comes from three Fieldnotes reports from PilotApp, AnsibleSpecs and AIWorkflow, dated
2026-11-16 to 2026-11-21. The check AIWF-162 added (v0.10.63) was a plain substring match for
`/work/scratch` and `../scratch/`, so it bailed `plan_doc` on any line holding them, including
lines that cite no clone. PilotApp slice 050 could not quote its own subject ("`/work`,
`/work/scratch`, `/tmp`"). AnsibleSpecs slice 073 could not quote Ansible's `CLAUDE.md` rule with
its `/work/scratch/<Repo>` placeholder. In PilotAppSpecs slice 052, the preparer seeded such a
line in the header the writer keeps. The operator ruled the fix on 2026-11-26.

- **`plan_loop.py`'s `scratch_citations`** matches `/work/scratch/` or `../scratch/` followed by
  a clone's real name, with or without a path in the clone after it. AIWF-162's
  `/work/scratch/Notifications` is still refused. The scratch root named alone, prose about it,
  and a `<placeholder>` or an ellipsis where the name goes pass. The nudge and the bail say what
  is refused.
- **`plan-preparer.md`, `plan-writer.md`, `plan-loop.md` and `plan-template.md`** say what the
  check refuses and what it lets through.

## 2026-11-28 — the preparer cites an unchanged `slice.md` requirement by number (v0.10.107)

AIWF-251 comes from six Fieldnotes reports from PilotAppSpecs, AnsibleSpecs, PilotProjects and
Ansible, dated 2026-11-12 to 2026-11-21. Step 5 of the preparer quoted every `slice.md` requirement
whole a second time in `plan.md`'s `## Requirements / rulings`, and the run loop's digest carries
that section into every executor round. PilotApp slice 041's header ran to about 1400 of
`plan.md`'s 1552 lines, so each of its 14 phases took about 120 KB before reaching its own
section. Ansible slices 071 and 073 had headers of 700 to 890 lines, and the Read tool's
25k-token cap cut them off before the phases. Each rulings block also opened with two lead-ins:
the preparer's, then `slice.md`'s own, saying nearly the same thing. The operator ruled the fix
on 2026-11-26.

- **`plan-preparer.md` step 5** cites each `slice.md` requirement it leaves unchanged by its
  number, a line each (`R7: slice.md requirement 7, verbatim`). It quotes whole only what adds
  to `slice.md`: a card's requirement, a ruling, its groundings and its readings. A block opens
  on one lead-in, never the preparer's and then the source's. A role that needs an unchanged
  requirement's words opens `slice.md`.
- **`plan-template.md`'s example** shows the requirement line in the cite form.

## 2026-11-28 — `plan-writer` keeps only the operator's words in the seeded header verbatim (v0.10.106)

AIWF-250 comes from six Fieldnotes reports from PilotAppSpecs, SonosDisplaySpecs and PilotApp,
dated 2026-11-06 to 2026-11-20. The plan-writer's contract said to keep `plan.md`'s seeded
header verbatim, but not which text in it is the operator's, so writers and fix passes guessed.
Some kept the preparer's Ordering constraints and Not in scope as protected, others rewrote
them. A plan review's blocking gap on a gloss that Pilot's answers carrier wrote, or on a
preparer's line inside Requirements / rulings, could not be closed without breaking the
contract. Correcting that text in place got past the review every time. The operator ruled the
fix on 2026-11-26.

- **`plan-writer.md`** says only the operator's words in the seeded header are verbatim. The
  preparer's `## Ordering constraints` and `## Not in scope` are drafts the writer completes.
  Inside `## Requirements / rulings`, a carrier's gloss or a preparer's `Grounding:` or reading
  line is corrected in place, relabelled where it is no longer the preparer's, and corrected the
  same way in `grounding.md`.
- **The writer's dispatch and `plan-loop.md`** no longer say the whole section is preserved
  verbatim: the dispatch says to keep the operator's words in it verbatim, and `plan-loop.md`
  points at the writer's contract for the rest.

## 2026-11-28 — `spec_check.py` takes `--paths`, and the doc-writer checks its own files (v0.10.105)

AIWF-249 comes from three Fieldnotes reports from AnsibleSpecs, dated 2026-11-06 to 2026-11-21.
`spec_check.py --base <rev> <repo>` checked every file that differed from the base, untracked
ones included, and took no path filter. In the spec repo's tree during a run it never came back
clean: other slices' uncommitted files made it red, and in slices 071 and 073's doc phases the
running slice's own untracked logs did, with no other slice running. Every doc writer that ran
it filtered its output by hand. The operator ruled the fix on 2026-11-26.

- **`spec_check.py --base <rev> [<repo>] --paths <path>...`** checks only the change inside the
  paths given: absolute, or relative to the repo's top, a directory covering the files under
  it, and a path outside the repo a usage error. `--paths` goes after the repo. Without it the
  check and its output are as before, and so the driver's phase gate, which runs in the phase's
  own worktree, is unchanged.
- **The doc phase's dispatch gives the writer the command** for a doc edit in the spec repo,
  with `--paths <each file you changed there>`, against the spec repo's HEAD at the writer's
  first dispatch, kept in `doc_phase.spec_base` so a resume checks against the same base. The
  wrap-up's prompts are unchanged.

## 2026-11-27 — `plan-slice` says `asks.py init` takes `--step` (v0.10.104)

AIWF-248 comes from three Fieldnotes reports, from AIWorkflow and the Pebble rehearsal checkout,
dated 2026-10-31 to 2026-11-21. The skill's line said a store is kept "through `asks.py`,
`--step <task>`" and named no subcommand. So plan-slice sessions briefed their sub-agents to
pass `--step` to every `asks.py` call, and `append` and `absorb` refused it with
`unrecognized arguments: --step`. The operator ruled the fix on 2026-11-26.

- **`plan-slice`'s ask line** now says the store is made with `asks.py init … --step <task>`,
  that the store records the step once, and that `append` and `absorb` take no `--step`.

## 2026-11-27 — `plan-slice` says the close-out report is the loop's (v0.10.103)

AIWF-231 comes from the debrief of SonosDisplay slice 007's plan stage (2026-11-18). The
coordinating session found `close-out.json` in a backlog folder and stopped to check it,
because nothing it reads says the loop seeds that file. `plan_loop.py` and `plan-loop.md` both
said so, but the skill did not.

- **`plan-slice` § The loop** now says that the loop creates the slice's `close-out.json` and
  commits it before its first dispatch, and that at exit 0 it seeds the report's actions from
  the plan. A slice that has not run yet already holds the file, and the session leaves it
  alone.

## 2026-11-27 — A gate's `test` takes an earlier green across Python comments and formatting (v0.10.102)

AIWF-223, from the debrief of PilotApp slice 060's run stage (2026-11-16): the completion
check's second sweep ran the whole suite for 15 minutes over a docstring re-wrap. The operator
ruled on 2026-11-26 to reuse a green across comment and formatting edits only, not docstring
edits, because a re-wrapped PilotApp endpoint docstring is its OpenAPI text. The done-when is
"a comment-only edit".

- **`markdown_only` is now `behaviour_unchanged`.** Besides Markdown, it passes a `.py` file
  present on both sides, a regular file with the same mode, whose `ast.dump` is the same on
  both. So a comment, a blank line or a line break inside brackets no longer re-runs a `test`
  that an earlier gate of the run ran green. This holds at every gate that takes one: the phase
  gate, the sweep, the doc gate and a wrap-up gate.
- **Still a change:** a docstring edit, a Python file added, deleted, changed in mode or not
  parsed by the driver's Python, and a comment in any other language. TypeScript and the rest
  would take a parser each.
- `lint` and `build` take an earlier green on the same tree only, as before, since a comment
  can be a `# noqa`.
- `run-loop.md` (§ The per-phase round, its Gate) and `CLAUDE.md`'s settled ruling on the
  test-result cache say so.

## 2026-11-26 — The plugin prices nothing: `slice_cost.py`, the debrief's and the close-out's cost and the cost reasons in the instructions removed, the labeller kept (v0.10.101)

AIWF-242, from the operator in the PilotApp analysis dashboard project's chat (2026-11-21):
"There's quite some stuff for price calculation in the ai workflow code. I get regular mentions
of it. This needs to be removed completely." Narrowed on 2026-11-22: "The immediate goal is to
stop the agent from bothering itself with it, and reporting on it. It's noise." Pilot computes
every cost itself, from the transcripts' token counts and PilotApp's price file (P-432).

- **`slice_cost.py` and its suite are gone**: the price table, the cost report, and the `cost`
  block `--write-state` put into `state.json`. Nothing writes that block now. A run closed
  before this release may still carry one, and nothing reads it (`runner-state.md`).
- **`turn_profile.py` is the replay and the turn classifier, and no more.** `analyse`,
  `prefix_breaks` and every metric only they computed went: cost, tokens, context, cache breaks,
  and the orientation, retry, fumble and batchable counts. `Replay`, `replay`, `TurnClassifier`,
  `classify_turns`, `first_edit_turn` and the shell reading stay as they were. `turn_flags(role)`
  moved here from `slice_cost.py`; it says, per role, whether reads are the work and whether a
  plan edit is an edit.
- **A stage reads no cost.** The debrief has no `Cost:` line, so the loop's figures are phases,
  rounds, consults, durations and stops. `STAGE_PROMPT`, the operator's words to the stage
  session, loses "cost" from its list of figures. The close-out's `Run:` header keeps its
  timings without the cost. `/dev:run-slice` no longer runs `slice_cost.py --write-state`, and
  its steps renumber 1 to 6. Its re-render after `close_slice.py` stays, since it also sets
  `--step` and renders at the folder's new path.
- **No instruction gives cost as a reason.** The code-writer batches its calls because every
  extra turn re-reads its whole context. Triage's slice size, ten to twelve phases the target
  and fourteen the ceiling, rests on the fixed overhead every slice carries. The contract docs'
  dollar figures, the cost attribution in `run_loop.py`'s comments, and `README.md`'s and
  `docs/rationale/`'s accounts of the pricing went with them.
- **The labeller labels as before, at its version 1.0.1**, a patch. 160 real transcripts gave the
  same labels, rows, boundaries and stamps from 1.0.0 and 1.0.1, and their checkpoints differ
  only by the version they carry. The consult's description in the vocabularies reads "counted
  apart from rework" now, not "priced". The classifier still reads an old transcript's
  `slice_cost.py` call as it did.
- **The research tooling's price code is gone.** These went: `quota_readout.py`,
  `writer_economics.py`, `doc_ratio_readout.py`, `doc_split_whatif.py`, and `context_profile.py`
  and `t4_readout.py`, which rested on `analyse`. With them went the archive scripts that
  imported `slice_cost`, the quota read and its data, the two context profiles, and
  `workflow-improvements/`'s `digest.py`, `ORCHESTRATOR-COST.md` and orchestrator deep dives.
  `triage_readout.py` lost its `cost` verb, and `turn_class_readout.py` counts turns without
  dollars. The reads behind standing rulings stay as written, the phase-count read behind
  triage's size rule among them. Git holds the rest (`fc33dc2`).
- **`CLAUDE.md`'s rulings rule what they ruled.** Explore's pin is rejected for the quality risk,
  without its saving, and the larger Fable build "was dropped", without "for its price". "No
  rework lever on cost grounds" keeps its words, since dropping them would widen the ruling. It
  is put to the operator.

## 2026-11-26 — The labeller has a version of its own, in semver, and only a new major of it relabels (v0.10.100)

AIWF-246, from the operator in the PilotApp analysis dashboard project's chat (2026-11-24). The
ruling: "Yes on giving the labeler its own version number, but: a breaking change is a change
that is not backwards compatible. In this context that means that the old data is invalidated.
So we say that a major change means a relabeling, and anything else means we can keep the old
data, but 'something' is improved." It replaces the ruling of 2026-11-10 that a new plugin
version relabels everything. Pilot's half is P-455.

- **The labeller answers a version of its own, 1.0.0.** `labeller_version.py` holds it, and every
  verb answers it as `version` in place of the plugin's. A plugin release that leaves the
  labeller as it was moves nothing Pilot keys a relabel on. It starts at 1.0.0 for two reasons.
  Semver lets anything change under major 0, which the major rule cannot work with. And every
  label given so far carries the plugin's version, whose major is 0, so the rule relabels it once.
- **Pilot relabels a conversation whole only when the labeller's major differs** from the one it
  was labelled under, and keeps the labels under a new minor or patch (`labeller.md` § Running
  it).
- **The labeller's own state follows the major.** A checkpoint still names the version it was
  made under, and any version of the same major reads it. The index is marked with the major,
  and `file_rules` digests the major in place of the version. A checkpoint or an index made under
  a plugin version is dropped once, at this release.
- **The rule is in `CLAUDE.md` § Changing the plugin.** Every labelling change bumps the
  labeller's version beside the plugin's: a major where the labels already given are no longer
  right, else a minor or a patch. A change to what the checkpoint or the index holds bumps its
  format too, since a minor keeps both.
- **`test_labeller_version.py` is the check.** It finds the labeller's code by following
  `labeller.py`'s imports among the tools, `turn_profile.py` and `slice_cost.py` among them. It
  fails the suite while any of those files differs from where the tree left `origin/main` and the
  version has not risen.

## 2026-11-24 — `close_out.py settle` keeps the rationale the test phase wrote and puts its Settled sentence after it (v0.10.99)

AIWF-245, from one Fieldnotes report from SonosDisplaySpecs (2026-11-17). The ruling: "close_out.py
settle without --rationale appends its Settled sentence to the criterion's rationale (an owed
placeholder such as 'Needs the display.' is replaced); --rationale stays the full replacement,
and its help says so."

- **A settle without `--rationale` no longer wipes the rationale.** It replaced the whole of it
  with `Settled <verdict> after <owed_after>, <date>.` On slice 005's V04 that erased the offline
  half the test phase had already proven ("Offline: present() calls draw_bitmap then waits on
  on_frame_buf_complete …"), and putting it back took a hand edit of verification.json. The
  sentence now goes after the rationale the criterion holds. It replaces the rationale only where
  that is empty or a one-sentence placeholder beginning "Needs …", the narrow rule the operator
  confirmed: "Needs the display." gives way, "Only a display shows it." keeps its place.
- **A settle again replaces its own sentence.** A reversed ruling takes out the Settled sentence
  the earlier settle wrote before it adds its own, so the sentences do not stack, and the same
  settle repeated is still refused as changing nothing.
- **`--rationale` is the full replacement,** as before, and its help now says so.

## 2026-11-24 — An operator action due before the test phase is a precondition the completion consult asks about, and the wrap-up strikes it once a criterion records it met (v0.10.98)

AIWF-244, from two Fieldnotes reports from SonosController and PilotProjects (2026-11-16). The
ruling: "the completion consult lists close-out actions due before the test phase under their
own heading (operator preconditions for the test phase) and asks whether each holds now; after
the test phase the wrap-up strikes an open action whose purpose a criterion records as met,
citing that criterion."

- **The consult reads a due-before-test action as a precondition.** It used to list every entry
  due before the test phase as one that says a criterion is worded wrong, and offer a reword, a
  phase or a note. In SonosController slice 002 the one entry was A1, "Put the Garage at the
  first or last track of its queue, stopped": the live suite's precondition on a real speaker,
  with no criterion to reword. Actions now ride under "Operator preconditions for the test
  phase", each with its check where it has one. The consult reads whether each holds now,
  changing nothing. Where it holds, it notes that on the entry and strikes nothing. Where it
  does not, it answers `bail` with the question, since the action is the operator's. Every
  other kind keeps the old block.
- **The wrap-up strikes an action the test phase met.** A1 reached Pilot still open after
  verification.json V16 had recorded "Live suite 79 passed in 90s on the Garage", asking for a
  trip to the Sonos app that no longer mattered. The wrap-up now strikes an open action only
  where a criterion's `pass` carries evidence that shows the action's purpose met. The strike
  names that criterion and quotes its evidence. An action whose purpose reaches past what a
  criterion records stays the operator's. Where the project runs a test phase, the wrap-up's
  dispatch names verification.json.

## 2026-11-24 — The phase gate gives a root file to root and to each component that runs from the root, and a root component can name its paths (v0.10.97)

AIWF-243, from four Fieldnotes reports from KubeCoder and DockerImages (2026-11-12 to
2026-11-17). The ruling: "run_loop.py's touched_components gives a file outside every deeper
component to root and to each component that shares root's cwd, as its docstring says, so a
diff in KubeCoder's controller/ gates root beside manual; and a component whose cwd is the repo
root can name the paths it owns, so a diff to DockerImages' git-sync/architecture.yaml gates
architecture beside git-sync."

- **A file outside every deeper component gates root and every component that runs from the
  repo root.** The deepest directory used to win outright, and a component whose cwd is the
  repo root counted as the deepest for every file outside the deeper ones. KubeCoder's `manual`
  runs from the root beside `root`, so slice 256 P1's change to `controller/tests/` gated the
  MkDocs build and never root's 5133 tests, and the gate said GREEN. That phase now runs both.
- **`[[component_paths]]` in `.aiworkflowrc`** names the files a component that runs from the
  repo root owns, as git glob pathspecs. Such a component takes exactly the files of the diff
  those paths match, wherever they sit, beside the component whose directory holds them, and
  leaves the root catch-all. With `component = "architecture"` and
  `paths = ["*/architecture.yaml"]`, a change to DockerImages' `git-sync/architecture.yaml`
  gates `architecture` beside `git-sync`. Slice 070's plan had to name that component by hand
  for P3. The run loop reads the entries from the phase's tree. A file that does not load
  leaves the gate without component paths and a line in the log, never a bail. `root` names
  none, and each component is named once. Preflight's run profile checks that each component
  is listed, runs from the repo root, and that each glob matches a tracked file.
- **A file no component takes** is logged as one no gate covers. Before, only a file outside
  every component of a manifest without root was logged.
- **Tests** cover KubeCoder's and DockerImages' manifests as fakes, the gate reading the entries
  from the phase's tree, the schema and the preflight check.

## 2026-11-23 — plan_loop.py's uncommitted-changes refusal prints each path whole (v0.10.96)

AIWF-241, from one Fieldnotes report from IoTSupport (slice 001's planning continuation,
2026-11-15). The ruling: "plan_loop.py's uncommitted-changes refusal prints each path whole
(today it drops the first character)." The card's other half, the continuation committing the
answered asks document, shipped as 0.10.81 (AIWF-206).

- **The slice folder's dirty paths are read from git's porcelain as git wrote it.** `PlanLoop.git`
  strips its output, and the strip took the leading space of the first `--porcelain -z` entry
  whenever its index column was blank (a change in the work tree alone), so that entry's path
  lost its first character: `lices/backlog/…` for `slices/backlog/…`. `_slice_dirty_paths` now
  goes through `git_raw`, a `git` that does not strip, and every refusal over an uncommitted file
  of the slice folder names it whole. Which files counted as dirty never changed: the check
  reads a path's name, which the cut never reached.
- **A real-git test** commits a slice folder, edits a tracked file in it, and holds both the
  dirty paths and the start's refusal to the whole path. The scripted fakes returned porcelain
  unstripped, which is why the suite never saw the cut.

## 2026-11-22 — A first-time flake at the wrap-up's stacked gate keeps the fixes, recorded as a flake event (v0.10.95)

AIWF-240, from three Fieldnotes reports from PilotApp and AIWorkflow (2026-11-14). The ruling:
"wrap-up.md step 4's exception also covers a red no close-out records yet: a red on a test
outside every file the stacked fixes touched, whose spec file goes green when re-run under the
gate's workers, keeps the fixes, and the wrap-up records that test as a flake event in the
close-out; a red that persists is gated per entry, so only the fix it follows is taken back." In
the wrap-ups of PilotApp slices 042 and 043, ten correct fixes were reset over four tests that
none of them touched. Each test was green when run alone, and eight entries went back to the
operator unfixed.

- **A red on a test no close-out records yet takes no fix back**, when the test is outside every
  file the fixes on that gate touched and its spec file goes green when run again with the
  gate's own worker count. The wrap-up records the test as a flake event
  (`append --kind event`), labelled `ordinary-condition`, `degraded`, `loud`, `design`,
  `sensitive`, which the table closes into the record. Each strike names that event, and a
  later red on the same test is then the recorded-flake exception that 0.10.59 added
  (`agents/wrap-up.md` § A fix, step 4, and the row in `docs/close-out.md` § The wrap-up).
- **A red that persists is gated per entry.** The wrap-up resets the stack, puts the fixes back
  one at a time with the gate after each, and takes back only the fix whose gate goes red.
  Until now a red on the stacked gate was charged to every fix on it.
- **The fixes pass names such a flake in its report and appends nothing.** By then the report
  is rendered, and that pass writes only card requests to it. The exceptions are still the
  wrap-up's only, and the code-writer's rule that a test passing on its own is no proof of a
  flake is unchanged. So is the driver's own gate after the wrap-up: a red there on two runs
  still leaves every wrap-up commit out.

## 2026-11-22 — A card its author asks for keeps its card mark (v0.10.94)

AIWF-239, from one Fieldnotes report from PilotApp: slice 045's wrap-up, on dev 0.10.56.

- **The wrap-up marks a vetted entry whose author proposed `card:` with `propose --card`,
  written last, never with `note --left`.** That is what `wrap-up.md`'s `vet` row now says. Until
  now the row said to mark every vetted entry `note --left`, and the card-request passage had
  `propose --card` write the line Agree acts on. An entry holds one wrap-up mark, so the
  `note --left` written after replaced the card mark. The wrap-up's line ("Card it in …") does
  not open `card:`, so the author's card request stopped counting, and the entry closed as "it
  needs a fault" with no warning. The `propose --card` mark needs the entry restated first, as
  before, so the vet row now always restates it as the card.
- **`close_out.py note --left` refuses an entry whose wrap-up mark is `card`**, and its message
  says `propose --card` is that entry's mark. A `propose --word` mark is not covered.

## 2026-11-22 — A red phase gate keeps what its failing tests left in `test-results/` (v0.10.93)

AIWF-238, from three Fieldnotes reports from PilotApp between 2026-10-30 and 2026-11-14.

- **A gate run's red `kc project test` has its `test-results/` copied into the phase's outputs**,
  as `phases/P<id>/gate_r<N>_<component>_test-results/`, right after it ran and before anything
  runs the suite again. A bare `kc project test` copies every component's. Until now the phase gate
  kept only the reporter's text, `gate_r<N>.log`. The measurement's re-gate and the test-fixer's
  first targeted run then emptied the folder: at PilotApp slice 043 P2's gate, a `--repeat-each`
  run cleared `tests/shell/beat.spec.ts`'s trace and `backend.log` before anyone read them.
  The copy uses the sweep's helper (AIWF-94, AIWF-170): a failed test's folder first, under the
  50 MB cap, in a folder that ignores itself. A copy that fails is logged and changes no outcome.
  The measurement's run on the merge base keeps none.
- **The copies are on the record and in both gate-fix dispatches.** Each one is listed as the
  `gate_projects` entry's `artifacts`, and the measurement's `copied` holds the red gate's and
  the re-gate's. The test-fixer's dispatch and the executor's gate-fix round name them, and say
  that later runs empty `test-results/` while the copies stay.

## 2026-11-20 — The code-writer and the code-reviewer are back on Opus at `xhigh` for good (v0.10.92)

The operator's Fable run is over: the last limit reset is spent and no more are expected.

- **The code-writer and the code-reviewer run `("opus", "xhigh")`.** Those are their `MODELS`
  entries in `run_loop.py`; every role now runs as `agent-dispatch.md` § Models says, and the
  toggle's wording is gone from it, from `run_loop.py` and from `CLAUDE.md`. The next writer and
  reviewer dispatched after this release run Opus, while a loop already running keeps the models
  it imported. `slice_cost.py` keeps its Fable 5.2 price, for the transcripts of the run.

## 2026-11-20 — The published steps: kind, conversations, duration and mark, and the seed (v0.10.91)

The workflow's half of the time a running work item still takes (PilotApp slice 049, in
production since 2026-11-20, P-314): every step the loops publish to Pilot carries what its
estimate is built from, and a seed sends a repository's past runs. AIWF-184, AIWF-188, AIWF-196,
AIWF-198, AIWF-199, AIWF-200 and AIWF-203; the operator's rulings of 2026-11-20 are PilotAppSpecs
`tools/cost-dashboard/asks/t24-published-steps.md` (D263 in its decision index for D2).

- **Each step carries its kind** (AIWF-184), one map in `pilot_progress.py` for the live
  publications and the seed: the run's `code-writer`, `review`, `sweep`, `consult`, `test`,
  `docs`, `wrap-up`, `fixes`, `close-out`, the plan's `plan-grounding`, `plan-writer`,
  `plan-review` (the record's `database.md` Step Kind, and D1). The codes are unchanged.
- **Each step carries its conversations from the round's start** (AIWF-184, AIWF-188): every
  session a loop spawns goes on the active step as it is noted, the plan loop's held in a new
  `in_flight` record in `plan_state.json`; the first 100 kept, an id past 64 characters left out
  (D5).
- **A done step carries its whole duration** (AIWF-198): a step clock banks what it ran, is
  paused through the usage-halt sleep, banked at every exit and, after a kill, up to the stopped
  driver's last log line, so a reattached round counts whole. A step finished unrun carries none.
  History rows' `duration_s` are unchanged.
- **The sweep and the consult are listed from the run's start** (AIWF-199), and finished unrun
  where the run passes them over.
- **A code round is marked once its gate runs pass a threshold** (AIWF-203): the driver's phase
  gate, re-gate and merge-base runs inside the round, the running one counted as it goes; 40
  minutes by default (D3), a repo's `[progress] gate_mark_minutes` in `.aiworkflowrc` over it;
  the mark stays set into the done publication, which Pilot's timing records.
- **A step is listed before it starts** (AIWF-200 and its comment from slice 049's close-out): a
  fresh run's or plan loop's launcher publishes the list with every step `pending` before it
  hands back, a resume's the list as it stood; the plan stage's grounding goes `--ground pending`,
  then `active`, then `done` with its duration (`grounding.json` in the run records holding its
  start). A continuation's running step stays unknown to Pilot, as meant.
- **The close-out's continuation publishes its own steps** (AIWF-200, D2): `run_loop.py progress
  <slice> --close-out pending|active|done` gives the step `close-out`, and the fixes pass's
  launcher adds `fixes` pending, both in `state.json`'s new `close_out_progress`, never the run's
  list, `fixes` leaving `progress`, which stays the run's own record; `close-out`'s clock stands
  still while the fixes pass runs, and a pass that never runs finishes `fixes` unrun. The run-slice skill's "The
  close-out answered" runs them and commits `state.json` after `done`.
- **`seed_timings.py [<repo-root>] [--dry-run] [--json]`** (AIWF-196) sends a repository's past
  runs' timings through Pilot's `seed_step_timings`, one per round of each finished step, from
  its spec repo's completed slices, a slice published live passed over; the duration is the sum
  of the round's recorded parts (D4); listed ahead where a run of today would list it. Built and
  released here, not run: a work item per repository runs it (P-323). Its dry run on PilotApp
  reads 48 slices into 1,504 timings.
- **The new fields go to every Pilot**, with no `tools/list` check: both of Pilot's stages take
  them. Every limit Pilot refuses a whole list over is held on this side (`sanitize`).

## 2026-11-19 — The debrief hands Pilot the loop's figures (v0.10.90)

AIWF-230, the plugin's half of P-410 (PilotAppSpecs F92.15, `database.md` decision 85): Pilot's
pass after a stage's turn reads the loop's figures with the debrief, so that its account of the
slice does not rest on the stage session's words alone.

- **`debrief.py input` keeps the figures it prints in the debrief file as `figures`**, the text
  after "The loop's figures:", one function giving both the printed and the kept text. The `give`
  or `hand-off` that follows sends that text, cut to 8,000 characters, as `register_debrief`'s
  `figures`; a file without it sends none. No field carries a stage's time: Pilot takes it from
  its own work items.
- **The field goes only to a Pilot that lists it**: `pilot_progress.discover` reads whether
  `register_debrief`'s input schema has `figures` (`Takes.figures`), apart from `subject` and
  `completes`, and `hand_off_debrief` sends it only there. Today's production Pilot does not list
  it and gets the call as before; Pilot's half, the slice "Notable events over a project
  journal", turns it on. The stage session's own debrief and its prompt are unchanged.

## 2026-11-18 — The code-writer and the code-reviewer run Fable 5.2 at `high` (v0.10.89)

The operator's last Fable run: the code-writer alone did not use up the Fable budget last time, so
the code-reviewer runs Fable with it.

- **The code-writer and the code-reviewer run `("claude-fable-5-2", "high")`.** Those are their
  `MODELS` entries in `run_loop.py`; every other role is unchanged. The next writer and reviewer
  dispatched after this release run Fable, while a loop already running keeps the models it
  imported.

## 2026-11-17 — The test-agent reads a failed poll before it polls again (v0.10.88)

AIWF-224, from the debrief of PilotApp's slice 060 run: the test-agent polled a testing route
sixty times with a misnamed field in its body, its loop waiting for a 201 alone, before it read
the 400.

- **`test-agent` rule 7: a polling loop names the endpoint's documented "not yet" answer and
  waits through it only**; on any other answer it stops, and the agent reads the status and body
  before it polls again. A 400, or any 4xx the endpoint does not use for "not yet", means the
  request is wrong and ends the wait. Not every 4xx: slice 060's own route answers 403 (no turn
  running) and 409 (no environment yet) while the state it waits for comes.

## 2026-11-16 — A slice.md that cannot be read names no subject (v0.10.87)

PilotApp's slice 060 close-out, B2.

- **`debrief.slice_title` takes a `slice.md` it cannot read or decode as one with no title**, as
  `run_loop.slice_card_and_title` does (`OSError`, `UnicodeDecodeError`, read as UTF-8). Such a
  folder names no subject, and `give` and `hand-off` hand the debrief over without it, where
  0.10.86 stopped them with an error and the debrief stayed in the folder.

## 2026-11-16 — The stages name the slice as their debrief's subject (v0.10.86)

PilotApp's slice 060, the debrief as an open notice (P-363, F92.14): Pilot places one notice per
slice at its run's end, carrying the planning's debrief and the run's, and the plugin names the
slice so that the two come together.

- **`debrief.py give|hand-off` hands the slice over as the debrief's `subject`**, `Slice <number>
  · <title>` from the folder's number and `slice.md`'s `# ` title, cut to 120 characters, the same
  at both stages, with `completes` false at the planning and true at the run (`subject_of`,
  `COMPLETES`). A folder with no number opening its name or no title in `slice.md` names no
  subject, and sends neither field.
- **The two fields go only to a Pilot that lists them**: `pilot_progress.discover` reads whether
  `register_debrief`'s input schema has both `subject` and `completes` (`Takes.subject`), as it
  reads a step's `why` off `set_progress`, and `hand_off_debrief` sends them only there. A Pilot
  before the notice stores the debrief as before. No skill changes: the stages run the same
  commands.

## 2026-11-16 — The code-writer is back on Opus at `xhigh` (v0.10.85)

The operator switched the code-writer's Fable run off again.

- **The code-writer runs `("opus", "xhigh")`.** That is its `MODELS` entry in `run_loop.py`;
  every other role is unchanged. The next writer dispatched after this release runs Opus, while a
  loop already running keeps the model it imported.

## 2026-11-16 — The labeller: the workflow's labels for the analysis dashboard, whole or appended, and the run records it reads (v0.10.84)

AIWF-157, AIWF-189, AIWF-190, AIWF-191, AIWF-192, AIWF-193, AIWF-194, AIWF-195 and AIWF-202, the
labeller batch of the analysis dashboard (P-278, EPIC-12). The workflow's knowledge in the cost
dashboard's prototype moves into the plugin, as a command PilotApp's collector runs over a batch of
transcripts on the home; Pilot's code names no label and no list. The operator's rulings are in
PilotAppSpecs `tools/cost-dashboard/asks/t17-labeller.md` (D1–D4) and `t17-labeller-2.md`
(D5–D10). The contract is the new `docs/labeller.md`, which PilotApp's slice 052 builds against.

- **`labeller.py`** (with `labeller_vocab.py`, `labeller_files.py`, `labeller_records.py`,
  `labeller_tools.py`, `labeller_engine.py`, `labeller_check.py`): the verbs `info`,
  `vocabularies`, `stamps`, `label`, `classes` and `check`, JSON on stdin and JSON Lines out, each
  request carrying `contract: 1`.
  - **Labels** for every entity the record gives the labeller: the Call's wait cause, Segment, call
    class, avoidable kind and batchable condition; the Segments; the Tool Call's command class,
    effects and rule breaches; the labeller's Events and digest sections; Work Units with their
    keys, nesting, outcomes, rework and measures; Test Runs; CI Builds and Waits; the adopted
    groups; the Documents' ask category. Every list they take is declared with its codes, names,
    descriptions and positions.
  - **Whole or appended** (AIWF-157): a transcript that grew is labelled from its boundary on with
    the checkpoint handed back last time, or answered `whole`; labelling in parts, cut after any
    Call, gives what labelling whole gives. `check` holds that over real transcripts on a home.
  - **The stamp** (AIWF-191): all the labeller read besides the file; `stamps` names it now for
    every transcript in one call, without reading one, cheap enough for the collector's 30-second
    walk.
  - **The run records** (AIWF-190): the driver's records and the history's groups, a group's key
    stable across a rename, the adopted slices and their sessions.
  - **CI Builds** (AIWF-195): read from a session's `track_build.py` wait, its queued, started and
    ended times included since the host's tool prints them (DI-42).
  - **File classes** (AIWF-202): six, generated and record counted in no figure, by repository and
    path; a project's own rules first, then the starting list, AIWorkflow's `plugins/` rule in it.
- **The run records gain** (AIWF-192, AIWF-193, AIWF-194; D1): each slice's `slice.json` — its
  card from `slice.md`'s `issue:`, its title, its plan's size, the close-out's entries by fate
  (fixed, carded, closed) — written by the loops and the close; the plan-reviewer's history row
  carries its `findings`; every gate and sweep result keeps its suites' test counts (D7);
  `projects/<repo>.json` holds the project's file-class rules (D2).
- **`.aiworkflowrc`** takes `[[file_classes]]`, a project's own file-class rules
  (`project-contract.md`). An older plugin refuses the key.
- **`seed_run_records.py`** also writes each old slice's `slice.json` from its folder, its filing
  commit included (D8), never replacing one.
- **`turn_profile.py`**: `classify_turns` gives each read-class turn its `batchable_why`, the
  condition that made it batchable or not (AIWF-189), and runs on a resumable `TurnClassifier`
  and `Replay`, unchanged in its results.

## 2026-11-16 — A ruling folded into a slice whose requirements are open reaches its plan (v0.10.83)

AIWF-211, found by the consistency review after the AIWF-209 handover. A slice has no
`plan_state.json` before its plan loop's first run, so while its requirements document was open,
a ruling another slice's planning sent it, or an entry another slice's close-out folded into it,
was appended to its `slice.md`. Its preparer had already read that file, and nothing carried the
appended text into `plan.md`'s `## Requirements / rulings`, so the plan could be written past it.

- **`close_out.py`** has a third stage for a slice still to run, `planning`: no `state.json`,
  and a `plan.md` its preparer seeded with `## Requirements / rulings` and no phase. It routes as
  `unplanned` does, to the wrap-up's fold. `fold` writes into such a slice's
  `incoming_rulings.md` rather than its `slice.md`: one bullet naming the sender slice, the entry
  and the report, with the entry's `show` quoted under it as a blockquote indented two spaces.
  It refuses a repeat of the fold found in that file, or in `plan.md` after the loop has moved
  the file's text there.
- **plan-slice § A ruling that changes another slice** counts a slice as being planned from the
  moment its preparer seeds `plan.md`, so a sibling's ruling goes to `incoming_rulings.md` there
  too. The plan loop already folds that file before every writer pass, the first one included.
  plan-loop.md, close-out.md, close-out-template.md and the wrap-up's table say the same.
- **Left on their routes, as ruled.** "Requirements open" is read literally. While the preparer
  is still at work, no `plan.md` is seeded yet, and a fold still lands in `slice.md`, possibly
  after the preparer has read it. A slice in the backlog whose `plan.md` already has phases stays
  `planned`, and an entry for it comes to the operator as an action, as before.

## 2026-11-16 — The plan-writer asks for a fake the testing rules leave to the operator on its first pass (v0.10.82)

AIWF-207, from the debrief of IoTSupport slice 001's planning. Its writer planned P3's proof on
an extension of the esptool-js mock that fakes the USB port, with no ask, and the reviewer found
that no ruling approved it under TEST-1 ("No mock or fake without the operator's approval"). The
reviewer had raised the same ask on PilotApp slice 029.

- **plan-writer § Method** now says that a phase whose proof needs a new or extended mock or
  fake, where the project's testing rules ask the operator's approval for one, is a question of
  the writer's first pass, put up through the `questions` verdict. An extension counts as new
  where it fakes something its approval does not name. A fake that a ruling in plan.md or the
  design record already approves needs no ask; the phase cites the approval instead.
- **plan-writer § Hand-back**'s `questions` bullet names such an approval among what only the
  operator rules on. The plan-reviewer is unchanged, and its check stays as the backstop.

## 2026-11-16 — A continuation commits the documents Pilot wrote back with the ruling (v0.10.81)

AIWF-206, from the debrief of IoTSupport slice 001's planning. Its continuation sub-agent
committed `plan.md` and the store but not the document Pilot had written back. `plan_loop.py`
refuses a launch over any uncommitted file in the slice folder, so the first relaunch was refused
until that file was committed.

- **plan-slice § The continuation** now lists what the ruling's commit stages by name. Beside
  `plan.md`, that is each document Pilot wrote back and the store its `absorb` updated
  (`asks/<n>-<slug>.md` and `.json`).
- **pilot.md § The continuation** states the same step once, for every stage that shares it: each
  answered document is committed by name, as Pilot wrote it back, in the commit that lands its
  rulings. run-slice reads that section and does not restate it.

## 2026-11-15 — The run records: every run kept as it goes in the plugin's data folder, every history row says when it began and on what, every gate and sweep kept, a seed for the old slices (v0.10.80)

The workflow's run records batch for the analysis dashboard's labeller (EPIC-12, P-278):
AIWF-183, AIWF-185, AIWF-186, AIWF-187 and AIWF-197. `runner-state.md` § The run records is the
contract.

- **The run records** (AIWF-183). Both loops keep their state file whole, at every save and at
  the exit record, in the installed plugin's data folder:
  `~/.claude/plugins/data/dev-aiworkflow/runs/<spec-repo>/<NNN_slug>/`. Every slice of every
  project on the home is kept there, for the labeller the collector runs over `~/.claude/plugins`.
  - The folder is Claude Code's `${CLAUDE_PLUGIN_DATA}`. That variable reaches no Bash command,
    so the loops compute it from the installed key (`plugin_data_dir`). A run from a checkout
    keeps its records in the installed plugin's folder too.
  - The folder was tried on this home first, with a probe plugin installed from a local
    marketplace. It was created at the first reference and kept across an update. It was
    deleted on uninstall.
  - Each file is written whole and renamed into place. A failed write is one log line for the
    run and never stops it.
- **History rows** (AIWF-185). Every row of both loops records `started_at`, `plugin_version`,
  `model` and `effort`, a consult's `site`, and a round's `kind`:
  - code-writer: `first`, `gate-fix`, `review-fix` or `ruling`;
  - wrap-up: `first` or `fixes`;
  - plan-writer: `first`, `review-fix` or `fold`.

  `in_flight` carries them, so a reattached round's row keeps the interrupted round's.
- **When an ask was put, and an entry created** (AIWF-186). `asks.py append` stamps `put_at`,
  and every close-out entry gets `created_at`.
  - Both use the loops' offset-aware wall clock.
  - Both are kept through every later change, and neither is rendered.
  - An older store loads unchanged.
- **Every gate and every sweep** (AIWF-187). Each gate run the driver makes is kept in `gates/`,
  each under a name that says what ran it:
  - the phase gate, `P<id>_gate_<n>`;
  - the re-gate of a red, `P<id>_regate_<n>`;
  - a red's run on the merge base, `P<id>_merge-base_<n>`;
  - the doc, wrap-up and fixes gates.

  Every sweep that ran is kept as `sweeps/r<n>.json`. `gate_sweep` still holds the last.
- **The seed** (AIWF-197). `seed_run_records.py [--groups DIR] [--data-dir DIR] [--dry-run]
  SPEC_REPO…` copies the state files of every slice folder of the spec repos it is given into
  the same places. It also copies the prototype's `adopted/*.toml` groups, checked first, into
  `groups/`.
  - It never replaces a record that is there, so a re-run adds only what the first run could
    not see.
  - When and where it runs is put to the operator (PilotAppSpecs
    `tools/cost-dashboard/asks/t16-run-records.md`).
  - Its dry run over PilotAppSpecs found 38 slices and the 8 group files.
- The plan loop's suite now refuses a test that reaches the real `run_kc_session`. A test
  written for this batch drove the session loop directly and dispatched two real plan-writer
  sessions against `/tmp` slices.

## 2026-11-15 — The plugin read whole after the handover: what no longer added up (v0.10.79)

The consistency review of AIWF-209. Five readers on Fable 5.2 at `high` read the plugin's agents,
skills and docs whole against the code after 0.10.72–0.10.78 — the run loop's docs, the phase
agents, the close-out, the planning side, the chat skills and the project contract — and their
findings were confirmed against the source before any was fixed.

- **Prompts and behaviour.**
  - The plan-writer writes its verdict, and any questions file, before its one commit; it
    committed first and left the verdict untracked, which drew the commit nudge every pass
    (PilotAppSpecs slices 042–046).
  - A red gate's measurement no longer calls an older red "the fixer's (rule 4)": the same text
    reaches the code-writer's fix round, whose rule 4 is another rule.
  - The review-fix prompt asks for the handover, as the other executor prompts do.
  - The gate's test-fixer is told what confirms a fix to a red lint or check, and of the services
    the tree declares that the pod does not run, as the executor's fix round was.
  - The doc-writer's prompt runs the doc gates once, as its definition says, not "as you work".
- **Agents.**
  - Code-writer rule 1's older-flaky-red exception covers the red that reached its fix round;
    the driver enters the one its re-gate passes.
  - The code-reviewer may `relabel`; the test-agent's "never flaky or pre-existing" yields to a
    measurement.
  - The plan-reviewer's blocking finding carries a proposal or options, never both.
  - The preparer's ad-hoc prose-nit branch is gone; its `Grounding:` label and the requirements
    store's numbered path are named.
  - The wrap-up's word request is a `fix now` the fixes pass makes.
- **Docs.**
  - run-loop.md, runner-state.md and agent-dispatch.md now cover the fixes pass and the gate's
    move throughout: history roles, files, debrief placement, the wait's `timeout:` line, what is
    never reattached, the test-fixer's cwd and timeout, and the state keys the docs never listed.
  - close-out.md and the template: `fix-now` in the verb lists, the driver's two defect entries,
    the `fix_now` and `left_out` fields, the unsigned close, and `settle`'s refusal.
  - The plan template is the one statement of which `##` sections the driver reads, and
    plan-loop.md's reviewer charter is a pointer.
  - The onboard skill, project-contract.md, preflight.md and the README match the code and one
    another.
  - Real tracker keys and slice numbers are gone from the agents' and skills' examples.
- **Left as found.** Restatements that have not drifted (the stage skills restating pilot.md,
  the plan-writer the template). A sibling's ruling meant for a slice whose requirements document
  is still open goes into its `slice.md` after the preparer read it, and nothing carries it into
  `plan.md`: a behaviour gap, not a prose one.

## 2026-11-15 — The gate moves out of the code-writer: the driver gates, measures a red, and the test-fixer takes it first (v0.10.78)

AIWF-204, phase 2 of the cache-miss plan (PilotAppSpecs `research/cache-misses/findings.md`), from
the handover AIWF-209; its fourth ask, the reviewer on a test rewrite that drops coverage, shipped
in 0.10.76. **This is the version where the gate leaves the writer**, for the Fable comparison: the
code-writer has run Fable 5.2 at `high` since 0.10.71, so slices from 0.10.71 to 0.10.77 are the
writer gating itself on Fable, and from 0.10.78 on Fable without the gate.

- **The writer hands over and stops gating.** Every executor prompt — the first round, a review-fix
  round, a gate-fix round — tells it to run the tests its change touches and names the gate the
  driver runs after it; the `gate` wrapper, its detached pair, its record and the driver's reuse of
  the writer's green are gone, with `gate_spec.json`, `writer_gate_r<N>.json`, `gate_run/` and the
  wrapper's `gate_oom.json` (the driver's own bail on a service killed for memory stays). A `done`
  verdict carries a `handover`: each behaviour changed on purpose with its plan line, and each
  existing test expected to break. The driver keeps it as `handovers`, and logs a verdict with none
  without refusing it. Code-writer rule 7 is rewritten for it.
- **The driver measures a red before anyone edits it.** Each red banks a gate-fix round (cap 3, as
  before), then the driver gates the tree again, running the red commands alone, and runs each red
  `kc project` command once on the merge base, checked out detached in the phase's tree
  (`measure_r<N>_base.log`); the spec and migration checks have no base run. A red the re-gate
  passes that is red on the base too is older than the phase: no fixer runs, the re-gate's green
  stands, and the close-out report gets a defect entry per suite with a card request. The record
  is `measurements`.
- **Any other red goes to the test-fixer first**, on Sonnet, with the measurement, the phase's
  section, the handovers and the diff; it runs the failing tests, never the gate. Its verdict is
  held against its commits: a `clean` with nothing committed, a dirty tree after the nudge, a
  branch left or no valid verdict is `issues`, and whatever is not `clean` has its commits reset
  and its edits discarded. `clean` is gated again with no executor round spent; `issues` goes to
  the Opus gate-fix round, which reads the measurement and the fixer's summary; `blocked` bails.
  The fixer is no Pilot step of its own. Test-fixer rules 1, 4, 5 and 8 take the phase-gate case.
- **What to read in its trial** (the plan's list): gate-fix commits that touch a timeout, an
  assertion or a spec the phase did not touch; the reds that go on to the Opus round; gate-fix
  rounds and bails per phase; the reviewer's findings on gate-fix commits; the cost per red, now
  with the fixer's row and the measurement's base run beside it.

## 2026-11-15 — A `fix now` is made in a fixes pass: the wrap-up's second dispatch, gated, landed and recorded (v0.10.77)

AIWF-171 and AIWF-176's landing route, from the handover AIWF-209.

- **The fixes pass** (AIWF-171). A `fix now` the operator ruled was made by the continuation
  itself, and only where the project's `CLAUDE.md` classed it as ad hoc work: no gate, no
  branch, by a session whose bounds forbid code work otherwise. Now the continuation marks
  each ruling that is one (`close_out.py fix-now <id> --by --change`, the ruled change in the
  operator's words where the proposal does not say it; refused on an entry with no ruling, one
  struck or carried out, and on Pilot's ruling of a request for the operator's word), and
  `run_loop.py fixes <slice> [--detach] [--spec-push]` makes them. One more `dev:wrap-up`
  session works on `phase/<NNN>-fixes` in each code repo the slice touched and the plan does not
  hold, over `worklist --fixes`; it strikes nothing, and a fix that goes red or reaches past the
  ruling it takes back as a card request. The driver gates the stack once, as the first
  wrap-up's (each gate once more on the same tree), lands and pushes under the run's grants,
  holds and devlock, and records each entry: `rule --did --commit` with the hash as the upstream
  holds it, or a card request — the session's, or the driver's, the section restated as the card
  with the reason and cut to its 200 words — that the continuation files with no second
  document. A soft failure lands nothing and cards every entry; the pass never stops the
  continuation. It takes `run.lock`, records `exit.pass: fixes`, and `wait` prints `landed:`
  and `carded:` lines at its end and the pass's own relaunch when its driver is gone;
  `state.json`'s `fixes` is its record, and Pilot's tile gets a `fixes` step (a new step kind).
  It runs on a folder in `slices/completed/` too. run-slice's § The close-out answered is now
  three steps: absorb and mark, the pass and its wait, then every other ruling, the pass's card
  requests among them, and the close. The `fix now` exception in its bounds is gone, and so is
  the `CLAUDE.md` condition in close-out.md and in PilotProjects' `rules/stages.md`.
- **A left-out wrap-up's work can land** (AIWF-176). A wrap-up whose landing was left out lost
  its commits to branches nobody merged, and its store writes with them (slice 038). Where it
  left commits, the left-out event now carries the proposal `fix now: land the wrap-up's
  branches — …` and a `left_out` record: each branch's cut and head, and the spec repo commits
  holding the store before the wrap-up and as it left it, committed before it is taken back.
  Agree is a `fix now`: the fixes pass cherry-picks those commits onto its branches, gates them
  with the rest and lands them, then brings back what the wrap-up wrote to the store — on an
  entry nobody has ruled on since, its restatement, labels, proposal, mark and strike (the
  commit remapped to the one that landed); on one ruled since, its restatement alone, so a card
  filed from it is the wrap-up's text. A commit that does not pick cleanly cards the event.

## 2026-11-15 — A sibling's ruling folded into a plan, renders on a question, a timed-out wrap-up gate retried, the wait's timeout named (v0.10.76)

AIWF-169, AIWF-167, AIWF-176's driver half, AIWF-132's review and AIWF-204's fourth ask, from the
handover AIWF-209.

- **A planning ruling that changes a slice being planned is folded in, never edited in**
  (AIWF-169). PilotAppSpecs slice 038's plan review sent a change to slice 037 while 037's plan
  loop ran; editing 037's `plan.md` would have raced its writer, and the only route left held 038
  on a question about 037. plan-slice's *A ruling that changes another slice* now routes by where
  the other slice stands: being planned (a `plan_state.json` whose `phase` is not `done`), the
  ruling goes as a bullet into its `incoming_rulings.md`, committed by name; unplanned, into its
  `slice.md` as before; planned or running, back as an ask. `plan_loop.py` folds a committed
  `incoming_rulings.md` into the end of `plan.md`'s rulings section before every writer pass and
  once more at the end, deletes it and commits the two paths alone (`folded_rulings` in
  `plan_state.json`, printed by `status`). A fold at the end takes one more writer pass,
  unreviewed, as the fix pass after a ruled review is. A file still being written is left for the
  next fold and trips none of the loop's cleanliness checks; a heading in it, which would break
  the plan's sections, bails `protocol_failure`. The promotion relaunches the loop for a file that
  lands after its last fold.
- **A phase's question can carry renders** (AIWF-167). Slice 037 had two rulings to be shown in a
  render before they landed, and a run's only route was after the merge. The code-writer's
  `question` verdict takes an optional `renders`, image files under the slice folder's
  `renders/P<id>/`; the driver keeps those that are regular image files inside that phase's
  folder, logs the rest, names them in the question's body, and writes them into `bailout.json`
  and the `bailouts` row as `attach`. `wait` prints an `attach:` line each, and run-slice attaches
  and commits them with the document. Pilot needed nothing: `attach_file` takes images and its
  viewer shows them.
- **A wrap-up whose doc gate timed out is retried once** (AIWF-176, its driver half). Slice 038's
  wrap-up gate exceeded 3600 s, and a timeout raised past the re-run a red gets (AIWF-143): one
  run, and five fixes left out. A timeout on the wrap-up branch now counts as a red for that
  re-run. The sibling repos' wrap-up gates already did. The continuation's route that lands a
  left-out wrap-up's branch comes with AIWF-171.
- **A stage's `wait` line is followed by `timeout: <ms>`** (AIWF-132's review), the Bash call's
  timeout for it, read from `BASH_MAX_TIMEOUT_MS` (600000 where it is unset), and both stage
  skills point at it. Since 0.10.39, 12 of 221 stage waits passed `timeout: 600000` on a host
  that allows 3,600,000, ran past it and were moved to the background. The review's count: a run
  stage's waits fell from at most 67 to at most 23, what is left being 10- to 20-hour runs at
  one wait about every 55 minutes, which the Bash cap allows no fewer of, so the setting stays.
- **The code reviewer blocks a test rewrite that drops coverage** (AIWF-204's fourth ask, which
  does not wait on the gate's move): an existing test rewritten or removed so that a behaviour it
  checked, which no plan line changes, is no longer checked is a `coverage-gap`, blocking, never
  advisory.

## 2026-11-15 — Small edits to the roles: grounding sized to the slice, comments without slice ids, waits at 300 s, the consult's approach checked, the largest phase split (v0.10.75)

AIWF-172, AIWF-174, AIWF-178, AIWF-179, AIWF-180 and P-258's item 5, from the handover AIWF-209.
Prose and prompt text; no behaviour of the drivers changes.

- **The preparer's grounding is sized to the slice** (AIWF-172): inline where the code and
  record the requirements rest on fit in a handful of reads, one read-only sub-agent otherwise,
  and one per area of the code past about a dozen requirements, each reporting per requirement.
  Both preparers that met the old one-sub-agent rule departed from it and said so: Pebble's
  rehearsal rested on about 25 lines, PilotApp slice 041's 40 items were split four ways.
- **The completion consult checks an approach it offers an appended phase** against the
  project's design record and cites what constrains it, or states the outcome without an example
  (AIWF-174). An appended phase gets no plan review: slice 038's consult 3 gave P10 an
  advisory-lock example the record forbids under PgBouncer's transaction mode, and only the
  code review caught it.
- **A chunked wait runs with the Bash tool's `timeout: 300000`** (AIWF-178), in the dispatch's
  headless-wait line, the gate hint, `agent-dispatch.md` and the test-fixer's definition. At the
  tool's two-minute default the call goes to the background, and its notification read "failed,
  exit code 5" while the gate still ran.
- **A code comment cites a requirement by the design record's id or says the rule in words**,
  never by a slice-local id (`W2`, `D1`, "slice 037's"), in `code-writer.md` (AIWF-179). Slice
  037 added about 73 such comment lines, which the wrap-up then paid to remove.
- **plan-slice's step 3 says the preparer commits nothing**, step 4 committing its files, and
  the sub-agent receipt asks for "the commits, if it made any" (AIWF-180). A session's dispatch
  had told the preparer to commit.
- **The plan's largest or riskiest phase is split, or says in one line why it lands whole**
  (P-258's item 5, ruled 2026-11-15), in `plan-writer.md`; the plan reviewer holds it to that as
  a blocking gap, never as advice. Slice 032's reviewer named P4 the largest and predicted its
  rounds as advice; it stayed whole and took three.

## 2026-11-15 — An option's line starts with a capital; a finding outside the project is its own ask (v0.10.74)

AIWF-208 and AIWF-177, from the handover AIWF-209. Prose and help text; no behaviour changes.

- **A decision option's line reads as a sentence of its own, with a capital** (AIWF-208). The
  operator on P-248: Pilot now shows the line under the option's label, not after it. No text
  asked for a lower-case start; the examples did. `dev:document-format` says it and its examples
  follow, as do `close-out-template.md`'s and the `--option` help of `asks.py`. PilotProjects'
  skills hold no such guidance.
- **A finding outside the document's own project is an ask of its own** (AIWF-177): a section
  whose heading names it and its project, a `decision` block offering `Card it` and `No`, never
  a sentence in another ask's prose, since Pilot's pass routes blocks only. A worker's note that
  another system's backup login was dead sat as one sentence in a document read for another
  decision. `dev:document-format` has the form, `dev:writing` the rule.

## 2026-11-15 — No phase delivers under `slices/`; a failed test's files are copied first; the stop tests' race (v0.10.73)

AIWF-168, AIWF-170 and AIWF-182, from the handover AIWF-209.

- **No phase delivers a change under the spec repo's `slices/**`** (AIWF-168). PilotApp slice
  037's plan gave a spec-repo phase an edit of its own `slice.md`, under a criterion no run could
  earn, since the driver puts such a change back at the merge; only the plan review caught it.
  The rule was only in `run-loop.md`, which the writer does not read. `plan-template.md`'s
  mechanical rules and `plan-writer.md`'s Target rules now say it: a correction to `slice.md` is
  made in planning or left to the wrap-up. `run_loop.py run --dry-run` lists a pending spec-repo
  phase whose text names a path under `slices/` (opening a path or after the spec repo's name,
  never after another directory, never a `path:line` citation) as a plan problem. Across 91
  spec-repo phases in five spec repos it hits the three real `slices/DAG.md` deliveries and
  nothing else. It does not match a bare `slice.md`, which 10 of the 91 name as a thing they
  read, so 037's own phase is caught by the writer's rule and the review, not by the dry run.
- **A red row's `test-results/` copy takes a failed test's folder first** (AIWF-170), one
  holding Playwright's `error-context.md`, smallest first, then the rest in what is left of the
  50 MB cap. PilotApp slice 038's sweep r2 copied 780 files and left 405 (505.9 MB) out, the
  failing test's `backend.log` among them, and the completion consult judged flake vs product
  without it. The cap's comment no longer blames video and traces, off in the frontend template
  since v0.21.0.
- **The stop tests' child prints `ready` inside its `try`** (AIWF-182), in `test_run_loop.py`
  and `test_plan_loop.py`, so a SIGINT sent the moment the parent reads it is caught and the
  child exits 130. Under the full suite's load it could die of the signal, `assert -2 == 130`.

## 2026-11-15 — close_out.py: `--repo none`, a card request's count in `restate`, a restatement's lines kept (v0.10.72)

AIWF-166, AIWF-173 and AIWF-181, from the handover AIWF-209.

- **`--repo none` is no repository** (AIWF-166). AnsibleSpecs slice 067's E5, an event whose fix
  was a manual act on a phone, was written with `--repo none`, and row 5 asked for a card in a
  repository called "none". `none`, in any case, is now stored as such: no route that needs a
  repository fires for it, the entry routes as the slice's own, and the label's help says when to
  use it.
- **A card request's 200 words count its `Consequence:` and `Provenance:`** (AIWF-173), as
  `_card_text` always has. The refusal and `wrap-up.md` now say so. `restate` prints the
  section's word count every time and refuses a card request over 200, as `propose --card` does,
  for every entry the routes make one (row 5, a `card:` proposal, the wrap-up's card). Before, it
  checked only the wrap-up's own card mark: seven wrap-ups restated and recounted by hand, and
  P-236 reached the tracker over the limit.
- **A second `restate` keeps the first one's consequence and provenance** where it leaves
  `--consequence` or `--provenance` out, and says which it kept (AIWF-181). KubeCoder slice
  254's T1: a shorter second restate, forced by the limit, silently brought back an author's
  Consequence and Provenance the facts had disproved.

## 2026-11-15 — The code-writer runs Fable 5.2 at `high` again (v0.10.71)

The operator used a weekly limit reset and switched the code-writer's Fable run back on.

- **The code-writer runs `("claude-fable-5-2", "high")`.** That is its `MODELS` entry in
  `run_loop.py`; every other role is unchanged. The next writer dispatched after this release
  runs Fable, while a loop already running keeps the model it imported.

## 2026-11-15 — run-slice merges a spec-repo conflict the plan resolves, then resumes (v0.10.70)

AIWF-165. Ansible slice 067 (2026-11-06): P5's merge into AnsibleSpecs conflicted on one line of
`secret-rotation/catalog.md` with slice 066, running in parallel. P5's done-record had already
said to keep both clauses, yet the error diagnosis asked for a hand merge through a decision
document. Prose only; no code changes.

- **run-slice § An error** gains a case before *Anything else*: the driver's `blocked` "does not
  merge cleanly" bail on the spec repo, where `plan.md` — a done-record's `Record.` or a ruling —
  says how every hunk of every conflicted file resolves. The sub-agent merges in the shared tree
  in one sitting, resolves each hunk as the plan words it, stages only the conflicted files,
  commits with the plan line behind each hunk named, and the session resumes. A hunk the plan
  does not resolve aborts the merge and goes to a decision, as before.

## 2026-11-15 — run-slice strikes a manual pre-run action it can show done, then resumes (v0.10.69)

AIWF-164. Ansible slice 066 (2026-11-06): the run bailed `prerun_action` on A1, `check: manual`
— ship ANS-374's aac-tools and restart onto it — which an earlier Pilot task had already done,
and the exit-4 row would have sent it to the operator for nothing. A1's words also named the
plan loop's environment for the restart, not the run's. Prose only; no code changes.

- **run-slice's exit-4 row** sends `reason: prerun_action` to a new § The actions owed before
  the run: a sub-agent reads each open action whose check is `manual` or absent — the tracker, a
  tool container through `cexec`, the registry, origin; it never does the action — and strikes
  what it can show done, `--reason "checked: …" --by run-slice`. With any struck the session
  resumes, and the driver's next bail, holding only what is left, is registered without a second
  check; with none struck the document is registered as before. An action with a check the
  driver can run stays the driver's.
- **A pre-run action names the run's environment as such**, never by an id
  (`close-out.md` § The labels, *What must land first*; `plan-writer.md`).
- `run-loop.md` § Protocol invariants: a manual action is met once struck on the operator's
  word or by the run-slice session that read it done.

## 2026-11-15 — A second strike, rule or settle replaces the first, kept as history (v0.10.68)

AIWF-163. Three reports on 0.10.40–0.10.47 (PilotAppSpecs, AnsibleSpecs): a shell-quoting slip in
a recorded `--did`, a wrong clause in a wrap-up's own strike reason, and a verdict the operator
reversed after the close — the first two could only get a correcting note, the third took a hand
edit of `verification.json`. The wrap-up's definition already promised the opposite.

- **`strike`, `rule --did` and `settle` take an entry or criterion already marked**: the second
  mark replaces the first, and the store keeps the first as a history note on the entry. `rule`
  rewrites the strike it (or the read-back) wrote and checks a new `--commit` on the upstream;
  `settle` replaces a criterion's `pass` or `fail`, adds the new evidence after the old, and
  rewrites the strike a settle wrote on its action — on a closed report too.
- **Still refused**: a repeat that would change nothing, a `settle` of a verdict it did not
  write (`proven offline`) or of a criterion without `owed_after`.
- `close-out.md` § The write model says it; § The continuation points a record that turns out
  wrong there instead of to a hand edit.

## 2026-11-15 — The debrief's docs say what the loops do (v0.10.67)

PilotApp slice 043, the debrief, its doc phase. Docs and the stage skills' wording only; no code
changes.

- **The turn that gives the debrief** is named by what it is: the one the loop completes in,
  run-slice's close-out whether or not it ends on the report's document. A turn that hands back
  before that, on the plan's requirements, a question, an error's diagnosis, a halt or a stop,
  gives none (run-slice, plan-slice, `pilot.md`), where the words "a turn that ends on a
  document" also took in the close-out's own.
- **An invalid verdict's entry keeps its debrief** as its words, as the loops write it; only a
  dispatch that timed out, wrote no verdict or gave no debrief has an entry with neither
  (`runner-state.md`, `plan-loop.md`).
- **A stop replaces the why waiting for the next round** with its own line, as the run loop does;
  a halt or a resume keeps it (`run-loop.md`). A round can open at a phase's review, where a resume
  after a stop starts it there.

## 2026-11-14 — The stage session gives the loop's debrief, and Pilot is handed the whole (v0.10.66)

PilotApp slice 043, the debrief, its phase P9. The operator: "Something like 'report on how you
felt it went; this is what the rest said; review the run and the report and give your own
experience'." This release closes the plugin's half of the debrief.

- **The stage session gives its own debrief when its loop completes**: run-slice at its
  close-out, once the cost is in `state.json`, and plan-slice at its promotion. `debrief.py
  input` hands it the operator's ask, word for word ("The loop has ended. Below are the debriefs
  of every agent it dispatched, in order, and the loop's own figures …"), every agent's debrief
  in order, and the loop's figures. A run's are its phases, rounds, consults, durations and cost.
  The plan's are its rounds, its durations and the cost `slice_cost.py` gives the folder. The
  session reads them itself and gives its own through `debrief.py give`, which keeps it as the
  debrief file's `debrief`. A turn that ends on a document, an error or a halt gives none.
- **Pilot is handed the whole**, the session's words and every entry, through `pilot-work`'s
  `register_debrief`, once, and only where that Pilot's own `tools/list` names the tool. The
  plugin keeps within Pilot's limits itself: a text past its limit is cut with an ellipsis, and
  past 500 entries the first 500 go. What came of it is one `[debrief]` line in the slice's log.
  Against a Pilot without the tool, production's today, the debrief stays in the folder, and
  the stage runs and ends as it did.
- **The plan preparer gives a debrief too**, at its hand-back, as every role does. The plan-slice
  session notes its start and its end around the dispatch, and its entry, `The grounding`,
  stands first in `plan_debrief.json`, waiting there across work items until the loop completes.
- **Each half runs on its own**, over a slice folder, with the environment's `PILOT_TOKEN` and
  `PILOT_MCP_URL`: `debrief.py hand-off` hands a folder's debrief over, and `pilot_progress.py
  publish` sends its steps once, as `wait` does, each printing what came of it.

## 2026-11-14 — Every role the loops dispatch gives a debrief, each round's an entry of its own (v0.10.65)

PilotApp slice 043, the debrief, its phase P8. The operator: "When I wa running the workflow
manually I would ask how the agent felt it went. It would write a summary I found very
valuable." And of the rounds: "every round gets its own. Not collected into a single field with
prefixes."

- **Every role is asked at its hand-back**, in the operator's words: "Before you hand back, add
  a debrief: a few lines, in your own words, on how you feel this went for you." It is the
  verdict's `debrief`. The run's code-writer, code-reviewer, consult, test agent, doc writer,
  wrap-up and a sweep's test-fixer are asked, and so are the plan's writer and reviewer. The
  test-fixer is asked in the sweep's dispatch, not in its agent file: the test and doc phases
  dispatch it as a sub-agent, and a role's own sub-agents give none.
- **Each dispatch's debrief is an entry of its own**, in the order dispatched: in `debrief.json`
  beside `state.json`, and in `plan_debrief.json` beside `plan_state.json`
  (runner-state.md § debrief.json). It is never a field of the history row. Each entry carries
  the section and the round the full debrief in Pilot groups it by, read off the step in
  Progress it ran under. A phase's entries go under its first step's label, its code, review and
  review consult together. The completion check holds its sweeps, its consults and a sweep's
  test-fixer. The test phase, the doc phase, the wrap-up and the plan have a section each. The
  entry that opens a round past the first carries its step's why.
- **A gate sweep has an entry** with its result, pass or fail, or neither where nothing ran. No
  other gate row has one. A dispatch that timed out, or left no debrief or no valid verdict, has
  an entry with neither words nor a result.
- **Both files are committed with the slice's folder.** Plan-slice's promotion and run-slice's
  close-out name them, and the plan loop's cleanliness checks treat `plan_debrief.json` as its
  own file.
- The stage session's own debrief, the plan preparer's and the hand-off to Pilot are not in this
  release.

## 2026-11-14 — A repeat round's step says why the round before did not settle it (v0.10.64)

PilotApp slice 043, the debrief, its phase P7. The operator, of the Progress list in Pilot: "I
see a slice get slow, or maybe too many consult runs, but I have no idea why." The slice's Pilot
half shows a step's `why` under its label, a size down and muted; this release has both loops give
one.

- **The step that opens a round past the first carries a `why`**, one line of at most 120
  characters saying what the round before left unsettled (run-loop.md § The steps Pilot shows).
  It goes on a phase's code round, the completion check's sweep or, where the sweep is reused,
  its consult, the test phase's next round, and the plan loop's next pass. A review after its
  code round and a consult after its sweep carry none, and nor does a round dispatched again
  under its number.
- **The words are the role's where one ruled, and the loop's where none did.** A review's
  blocking findings give their own summaries; the review-funding and completion consults and the
  test agent give a `why` line in their verdicts, which they are now asked for; a red gate, a
  consult's commit that makes the sweep run again, and a stop the resume follows are worded by
  the loop. The plan loop gives the review's findings' headlines, or says the pass follows the
  operator's answers or a stop.
- **The why waits in the state file**, `why_next` in `state.json` and `plan_state.json`, from the
  moment a round ends unsettled until the step that opens the next one takes it, so a stop, a
  halt or a resume in between loses none. The step keeps it in `progress`.
- **A why goes only to a Pilot that takes it** (pilot.md § The progress). Production's Pilot
  refuses the whole list over a field it does not know, so a step with a why would freeze its
  progress. Where a step has a why to send, the publisher first asks the Pilot's own `tools/list`,
  once per `wait`, and sends whys only where `set_progress`'s steps list the field. The same
  answer says whether the Pilot lists `register_debrief`, which the debrief's hand-off will use.
  A list with no why is sent as it always was, with no `tools/list` before it.

## 2026-11-14 — A plan that cites a scratch clone is refused, and another repo is cited as `github:<owner>/<Repo>` (v0.10.63)

AIWF-162, ruled 2026-11-12: "I think it's a bug if a plan has a reference to a /work/scratch
folder. My preference is that we check for this." The digests of AnsibleSpecs slices 066 and 067
cited `/work/scratch/Notifications` and `/work/scratch/NotificationsSpecs`. The run's environment
had neither: 066 was planned in one environment and ran in another.

- **The plan loop scans `plan.md` for `/work/scratch` and `../scratch/`** after every writer
  pass that completes the plan, and again at GO (plan-loop.md § A plan cites no scratch clone).
  The bodies of done phases are skipped, because their done-records record the run's own scratch
  work. A hit after a writer pass goes back once to the writer's session, with the lines. A hit
  that survives the nudge, and any hit at GO, bails `plan_doc` with the lines.
- **Another repository is cited as `github:<owner>/<Repo>`**, and a file in it as that and its
  path in the repo (plan-template.md). The plan-writer and the plan-preparer are told so. The
  `../scratch/<Repo>` and `/work/scratch/<Repo>` aliases for a push hold or a scratch clone are
  gone from plan-template.md and the plan-reviewer.
- **Not in scope, as ruled:** the run loop still clones only the repos that plans name as
  Targets. Plan edits that code-writers make during a run are not scanned.

## 2026-11-14 — The close-out continuation records a commit only once it is on the upstream (v0.10.62)

AIWF-161, ruled on PilotAppSpecs slice 036's close-out (2026-11-05). Its continuation recorded
the correction's commit as 24231c0, and then its push was refused. The `git pull --rebase`
before the second push rewrote the commit to 72c2226. The only repair was a `close_out.py note`
on each of the three entries, a re-render and another push.

- **The continuation pushes a commit before it records it** (close-out.md § The continuation).
  It runs `git pull --rebase`, then `git push`, and `--did` and `--commit` name the hash the
  commit has on the upstream.
- **`close_out.py rule --commit` refuses a hash that is not on the upstream.** It resolves the
  hash in the repo `--repo` names, which defaults to the repo holding the slice folder. The hash
  must be an ancestor of `@{u}`, the upstream of the branch checked out there. A hash git does not
  know is refused, and so is a branch with no upstream. The refusal says the hash is not on the
  upstream and names the push. `rule` without `--commit` runs no git. `strike --commit` is
  unchanged.
- **Known limit, as ruled:** a commit whose push is held, or that sits in a project with
  `push.enabled = false`, cannot be recorded with `--commit`. There is no exemption and no route
  to a new document for it: the refusal stays loud.

## 2026-11-14 — A gate red while a service was OOM-killed bails with the cause named (v0.10.61)

AIWF-139, from session review 2, change 6, which the operator ruled on 2026-11-04: "In full."
In PilotApp slice 036, postgres was OOM-killed at its 512Mi limit during 4 of P2's 5 gate runs.
P2's writer spent 46 to 96 minutes treating the dropped connection as a code regression. P4's
gate died in 4 of its 5 runs, and the phase bailed after 77 minutes. Seven kills cost about $25
and 3 hours. KC-213 made this checkable: `kc env describe` now gives each service's last
termination and memory limit.

- **The driver's phase gate bails `service_oom_killed` (exit 4) on a red while a service was
  killed.** After a red kc command or migration check, the driver asks kc whether a service
  the pod runs was `OOMKilled` since that command began. If one was, no fix round is banked. The
  document's action names the service, the limit it died at and the `resources:` line in the
  host's `.kubecoder/config.yaml` that raises it, then `kc env restart`. Every red is checked,
  whatever its log says. A kill older than the command counts for nothing, and when kc does not
  answer the red takes its fix round, as before.
- **The writer's `gate` wrapper makes the same check over its run.** On a kill it writes
  `gate_oom.json` beside the spec, and its RED line names the cause and tells the writer to
  change no code. Once the round's session is back, the driver bails on that file whatever the
  writer handed back. A fresh round removes the file first, so a resume does not stop on it
  again.
- **The sweep, the doc gate and the wrap-up's gate are not checked,** as ruled.

## 2026-11-13 — The code-writer is back on Opus at `xhigh`; its Fable run is toggled (v0.10.60)

The operator paused the code-writer's Fable run on 2026-11-13. A limit reset gives back up to
half the week's quota, but only by clearing the Fable usage. After a reset, the normal quota has
to be run out before Fable is used again. So the run is switched off and on at the operator's
word for the coming weeks, and stays off until they ask.

- **The code-writer runs `("opus", "xhigh")` again.** That is its `MODELS` entry in
  `run_loop.py`. The next writer dispatched after this release runs Opus.
- **The docs no longer state which model runs.** `agent-dispatch.md` § Models and `CLAUDE.md`
  say the code-writer can run Fable 5.2 at `high`, and that its `MODELS` entry says which runs.
  A later toggle then changes only that entry, its test's assertion and the changelog.
- **Fable 5.2 stays priced in `slice_cost.py`,** so the phases already run on it keep their
  cost.

## 2026-11-13 — The wrap-up keeps a fix over a recorded flake's red, and may gate its stack of fixes once (v0.10.59)

AIWF-160, ruled by the operator: "wrap-up.md says a red on a test the close-out already records
as flaky, outside every file the fix touched and green when that spec runs alone, does not take
the fix back, and the strike names it; and the component gate may run once over the stack of
one-commit-per-entry fixes, each first verified by its targeted test." The evidence is PilotApp
slice 036's wrap-up (2026-11-05). Its 7-minute Playwright gate went red twice on
`stop-resume.spec.ts`, a flake that entries B6 and T6 record. No fix touched that spec, and it
passed 27/27 alone. A gate per entry would have cost about 45 minutes for six entries.

- **A recorded flake's red does not take a fix back.** All three conditions must hold: the
  close-out already records the test as flaky, the test is outside every file the fix touched,
  and it is green when its spec runs alone. The fix then stays, and its strike names the test,
  the entry that records it and the run alone (`agents/wrap-up.md` § A fix, step 4, and the row
  in `docs/close-out.md` § The wrap-up). The exception is the wrap-up's only. The code-writer's
  rule that a test passing on its own is no proof of a flake is unchanged.
- **One component gate over the stack of fixes.** Each entry's edit is verified by its targeted
  test and committed on its own. The gate the dispatch names may then run once over the stack
  of one-commit-per-entry fixes in a component, instead of once per entry (step 3). The driver's
  own gate after the wrap-up is unchanged: a red there on two runs, with the commits, still
  leaves all of them out.

## 2026-11-13 — The loops push the spec repo with each commit (v0.10.58)

AIWF-159, ruled 2026-11-12: "No git tool. AIWF card: the loops push the spec repo with each
commit, and a run that cannot push records its environment and unpushed tip in the slice's
status." Four reports had needed commits only another environment held, among them a close-out
a day ahead of GitHub (AIWF-34) and a NotificationsSpecs commit no clone could find. The spec
repo was pushed once, by the stage's session at its end.

- **Both loops push the spec repo after every commit.** The run loop pushes after a phase's
  stamp, the close-out report's creation and every commit of the report's store. The plan loop
  pushes after its own commits. Both also push after each session they dispatched returns,
  including a round that bails. Each is a plain push of the spec repo's base to its upstream,
  whatever the tree has checked out: never forced, no prompt, a two-minute timeout. A base with
  nothing to push is left alone.
- **A run that cannot push records it.** A refused push, a branch with no upstream, or a push
  that is not permitted becomes `spec_unpushed` in `state.json` or `plan_state.json`: `tip`,
  `ahead`, `environment`, `since` and `error`. The log names it when it first appears or its
  reason changes. The next commit tries again, the push that lands clears it, and both loops'
  `status` print it. A failed push never stops a run.
- **A push is permitted only where it already was.** `push.enabled = false`, or a loop launched
  without the new `--spec-push` flag, skips the push. Such a run counts as one that cannot push,
  and its `error` says push is disabled or not granted. `/dev:run-slice` and `/dev:plan-slice`
  pass the flag at every launch where the brief's grants pre-approve a push of the spec repo.
  The flag is per launch: a resume without it has no grant. The stage's push at its end stays,
  as the backstop for the session's own commits.
- **The diverged-base log line says why the spec repo is left.** It used to say "the spec repo's
  commits land at close-out", which is no longer true. It now says the run never rebases or
  merges the spec repo, pushes it after each commit, and records a push it could not make as
  `spec_unpushed`. Code repos are not part of this change.

## 2026-11-13 — A plan-slice work item shows ground, write and review from its start (v0.10.57)

AIWF-158 (moved from PilotApp's triage, 2026-11-12): a plan-slice work item's tile stayed empty
for the whole grounding, often its longest stretch. Only `wait` publishes a loop's steps, and the
preparer runs in the stage's session before the plan loop exists, so there was no list to send and
no `wait` to send it.

- **`plan_loop.py progress <slice> --ground active|done`** sends the work item a fixed list,
  `ground` "Plan · ground" in the state given, then `write` and `review` `pending`. The session
  runs it with `active` before it dispatches the preparer, and with `done` before it ends a turn
  on the requirements. Like `wait`, it is the session's own process, so its token is the live
  one. It keeps no state, takes no lock, prints nothing and exits 0. What it could not send goes
  to `plan_log.txt`, as a `wait`'s misses do.
- **The loop's list starts with `ground` `done`.** A fresh run, a reset re-plan and an older
  plugin's state all seed it first, so the loop's first `wait` carries the three steps on.
  `ground` joins the plan's kinds in `pilot_progress.py`. A continuation's tile still starts
  empty until its loop's first `wait`, which the card left as it is.

## 2026-11-11 — A read of the file the last turn read or searched is not strictly batchable (v0.10.56)

`batchable_strict` counted a read as independent when every file it opened had already been in
context before the previous turn's result. That check is about paths, so a follow-up read of a
known file passed it, even when the previous result had shown where to look. The operator found
the case in a PilotApp writer: a `grep -n` on `test_relay_service.py` showed a test at line
2489, and the next turn's `sed -n 2470,2520p` of the same file was counted as strictly
batchable.

- **A read turn is no longer independent when it opens a file the turn before it read or
  searched.** That covers Read, `cat` and `sed -n`, a Bash `grep` naming the file, and a Grep
  or Glob call whose path is the file. An absolute path and a relative one with the same
  basename count as one file. The one-turn lag on paths a result named stays as it was.
- **Over the last 400 transcripts, strictly batchable turns drop from 344 to 133.** Loose
  `batchable` stays at 3,070. `slice_cost`'s `avoidable` (retry + fumble + strict batchable)
  falls with it. Earlier readouts of `batchable(strict)`, such as the 8.1 % in
  `docs/rationale/measurement.md`, overstated it.

## 2026-11-11 — The code-writer runs Fable 5.2 at `high` (v0.10.55)

The operator ruled it on 2026-11-11, in place of the larger build in PilotAppSpecs'
`design/proposals/fable-work-and-the-limit-resets.md`. The aim is comparison material: about
270 writer phases on Fable 5.2, each reviewed by the unchanged Opus `xhigh` reviewer, to hold
against the Opus baseline. It lifts "No Fable for any role" for this role alone, until the
three limit resets are spent.

- **The code-writer runs `claude-fable-5-2` at `high`.** That is its `MODELS` entry in
  `run_loop.py`, by the model's full id, because Claude Code 2.1.319's `fable` alias means 5.1.
  The writer's sub-agents inherit it. The test-fixer stays on Sonnet, and every other role stays
  on Opus at `xhigh`.
- **Fable 5.2 is priced:** $8/$40, with cache reads at $0.20/MTok. `FAMILY_DEFAULTS` moves
  `fable` to 5.2. Until now `slice_cost.py` priced 5.2 as 5.1, about 25 % too high.
- **Nothing changes for Fable's cap.** As read from the code, a writer refused at the cap ends
  with no verdict. The loop rules that a protocol failure, so the run exits 3. The run-slice
  session then registers a decision document, and "retry" after a reset resumes the run. Nobody
  has seen this happen yet: the first cap is the test. If the work does not pause there, the fix
  is to recognise Fable's notice where the loop already recognises the session-limit notice.
- **Reverted at the first weekly turn after the third reset**, back to `("opus", "xhigh")`.

## 2026-11-10 — The transcript replay counts what a turn did, and every output token (v0.10.54, AIWF-156)

AIWF-156 asked for three gates the turn classes missed: pnpm and Playwright runs, a gate
redirected to a log, and `run_loop.py gate`. The operator asked for a wider pass. A turn-by-turn
read of eight recent PilotApp sessions found 174 of 576 turns misclassed. A replay of the cost
dashboard's 8,369 transcripts sized each cause (`docs/research/tools/turn_class_readout.py`).
`other` held $2,984 of $20,159, 15 %. It now holds $719, 3.5 %. Of the 174 turns, 153 are now
right; the other 21 are either the operator's rulings or project scripts no table names.
`TURN_CLASSES` is unchanged.

- **A Bash step is classed by the program it runs.** The parser peels off `timeout`,
  `cexec <tool>` and `sh -c '…'`, and follows assignments and `$(…)` substitutions into the
  steps that use them, so `T=…/close_out.py; python3 $T append` is a record write. A program
  that only reads is a read, whatever its quoted arguments say: `grep "go test"` is no gate,
  `which track_build.py` no wait, `git merge-base` no commit. Only the remaining steps are
  tested for a gate, a wait or a git mutation, on their text with quoted strings blanked.
- **Heredocs no longer hide the rest of the command.** The placeholder that stood in for a
  heredoc body matched the heredoc pattern again, so everything after the first heredoc was
  dropped as unterminated. That cut 70 of the 80 heredoc calls in the sample, and with them the
  gates, `close_out.py append` and `asks.py append` steps behind them.
- **Gates:** pnpm, npx and npm test/lint/build, `playwright test`, eslint, vitest and knip,
  `run_loop.py gate` (with `--detach` and `--wait`), `spec_check.py`, a direct `test_*.py`,
  `go vet`, shellcheck, `bash -n`, helm lint and `terraform validate`.
- **The workflow's own scripts go by their verb:**
  - `close_out.py` and `asks.py`: a read verb is a read, every other verb a record.
  - `run_loop.py`/`plan_loop.py`/`long_run.py`: `wait` is a wait, `status` a read and
    `run --detach` a dispatch.
  - `preflight.py` and `slice_cost.py` are reads.
- **More tables:**
  - Reads: awk, sort, cut, the hashes, more git reads (grep, ls-tree, merge-base, fetch…), and
    read-only probes (kubectl get/logs, a curl GET, `gh … view`, helm get, `bao kv get`).
  - Reads too: an inline python or node script that reads and writes nothing.
  - `git checkout|restore <paths>` is an edit.
- **Tools other than Bash, all `other` before ($842):**
  - Skill and ToolSearch are reads.
  - Monitor and TaskOutput are waits.
  - SendMessage and the fleet's session starts are dispatches.
  - An MCP tool goes by the verb in its name: get and search are reads, create, post and
    register are records.
- **Records:** a review round (`code_review_r1.md`), `verification.json`, an ask and
  `close-out.json` are records, not edits. A turn that writes a record and a code edit is an
  `edit`, as the docstring always said; it was a `record`.
- **Not every redirect is an edit.** One into `/tmp`, `/dev` or a `mktemp` file is no edit, and a
  `>` inside a quoted string is no redirect. A false edit also ended orientation early.
- **Fewer false fumbles and retries.** A retry has to repeat the same file, not just the same
  program, and a `--help` is a fumble only after a failed call of the same program. These are
  answers, not failures:
  - grep's exit 1 with no diagnostic;
  - a probe's `No such file`;
  - a loop wait's exit code;
  - `Traceback` on a grep `path:NN:` line;
  - the operator refusing a call.
- **A tool-less turn** is `think`, except two (operator, 2026-11-10). A session's last one, its
  hand-back, is a `record`. One that waits on work it left in the background is a `wait`.
- **The role's view, by flag** (operator, 2026-11-10). `analyse()` takes `reads_are_work` (no
  orientation: every read is the work) and `plan_is_edit` (plan.md is an edit; a done-record
  still a record). turn_profile still knows no roles. `slice_cost.turn_flags()` sets the first
  for the reviewers and the second for the plan authors. A cache rebuild after a long call stays
  billed to the turn that paid it (operator, 2026-11-10): it is its own measure, the break.
- **Every output token.** A sub-agent transcript logs one message in several records, and its
  `output_tokens` grows from record to record. `replay()` and `slice_cost.scan_transcript` kept
  the first record's count. Both now take the most any record reports: 23M output tokens, $407
  (2 %) of the corpus, uncounted until now.
- **Operator prompts** no longer count task notifications, skill bodies, local commands,
  interrupts or compaction summaries, which were 6.2k of about 17k. `<synthetic>` messages are no
  longer turns.

## 2026-11-08 — Long waits in chunks under the cache's five minutes, and a test-fixer that measures first (v0.10.53)

Phase 1 of the operator's ruling of 2026-11-08 on PilotAppSpecs
`research/cache-misses/findings.md`. Every dispatched role runs on the 5-minute prompt cache,
and a call more than five minutes after the one before it writes the session's whole context
again. In PilotApp's week of 2026-11-01 to 11-08 that happened 208 times, $173 of the $1,680
the 5-minute sessions cost. 108 of the misses, $115, were code-writers waiting on their phase
gate, which takes 5 to 10 minutes there, and 51 were the roles' own test runs. Now:

- **`long_run.py`, a small detached runner.** `start --timeout <s> -- <command>` runs the
  command in a process of its own and returns at once with a `next:` line. `wait <dir>` returns
  within four minutes, `running` or `ended` with the command's output and exit. Each return is
  a cache read, about 5 cents at a gate's context against $1.06 a miss.
- **`run_loop.py gate --detach <spec>` and `gate --wait <spec>`** do the same for the writer's
  gate, its job in `phases/P<id>/gate_run/`. Every gate hint names the pair, and code-writer
  rule 7 says to run the wait again at once until it ends. The record and the driver's reuse of
  a green are unchanged.
- **The headless wait line makes room for it.** A command that may run past four minutes, a
  suite or a CI build's wait included, however the role's instructions write it, runs through
  the runner and is waited on in chunks. It is never backgrounded with the turn ended on it, so
  "Never poll it, and never build a waiter" gives way to the runner's own line. A session
  waiting on a sub-agent is unchanged: no script reaches it.
- **The test-fixer is tightened on every path that dispatches it**: the test and doc phases,
  and the sweep's flake path. It measures before any edit: the failing tests five times or more
  on its tree and on the commit before the slice, the latter in a worktree of its own, never by
  swapping base files into the shared tree. A brief's or a consult's reasoning is no
  measurement. It raises no timeout at all, one assertion's wait included. It adds no skip,
  retry or worker-count change. It changes an existing test's expectation only on a plan line
  it cites, restoring the test's premise before its assertion. It commits only once the fix
  holds, and a hand-back that is not `clean` leaves nothing committed. Slice 039's fixer, on a
  consult's "flake or a test race" that was a product regression, edited after 13 seconds,
  raised a spec's waits from 10 to 30 seconds and left the commit on main.
- **The commit before the slice reaches the fixer.** The flake-fix dispatch names it, the base
  of the slice's first landing in that repo, and the test and doc phases' dispatches list it
  per repo for the fixers their sessions dispatch.
- agent-dispatch.md, run-loop.md, runner-state.md and docs/rationale/measurement.md say so.

Not in it, as ruled: a 1-hour cache, which saves about $65 a week for the waiting roles against
the chunks' $150, and costs $80 more for every role; and phase 2, the gate out of the writer,
which waits for this trial.

## 2026-11-08 — A `Target: root` phase gates every other component its diff touches (v0.10.52)

AIWF-154, from KubeCoder. A root phase there (2026-11-03) changed Go code under `worker/` and
gated green on `kc project test --project root` alone, though its plan said the worker would be
gated. `_gates_touched` left root out because root was taken to gate the whole repo, and where
the manifest declares other components it does not. Now:

- **A root phase gates the components its diff touches**, as any other component Target does
  (AIWF-91): each one's `kc project test --project <c>` and its lint after root's own, in the
  driver's gate and in the writer's `gate` wrapper alike. `gate_spec.json` names root's touched
  set. Only a sibling repo path or a GitHub clone gates a repo whole.
- **A verb root ran bare is not run twice.** Where `--project root` ran nothing and the gate fell
  back to bare `kc project test` or `kc project lint`, that verb has run every component already.
  A touched component's step for it is not run, and `gate_projects` records it as `covered`, a
  new outcome that is neither red nor green. The reviewer's covers line names the component
  where the bare test went green. The test and the lint are decided apart, and a bare lint an
  accept ruling kept from running covers nothing. The writer's run stays reusable because the
  wrapper skips the same steps.
- run-loop.md § The per-phase round and runner-state.md say so.

## 2026-11-08 — The slice allocator mints a number the spec repo's plan already gave (v0.10.51)

AIWF-152, from PilotApp. PilotAppSpecs' implementation plan numbers its rows before they are
filed. `allocate-next-slice.sh` only ever handed out the next number past the highest on disk.
At the UI sweep's triage (2026-11-02) that next number was 034, which another unfiled row
already carried, and 031 and 032 were free but out of its reach. The session made three folders
with a hand `mkdir`, past the counter, and the helper's next became 038. Now:

- **`allocate-next-slice.sh <spec-repo> --number NNN` grants a number asked for, under the same
  flock.** It refuses with exit 1 when an `NNN_*` folder exists anywhere under `slices/`. On a
  grant it persists `.next-slice` as max(counter, NNN+1), so a parallel plain allocation cannot
  hand the number out before the caller's `mkdir`. A bad value exits 2. The plain path is
  unchanged.
- **`/dev:triage` step 7 passes `--number`** where the project's own planning document in the
  spec repo already gives the row a number, never a hand `mkdir`. ADOPTING.md § 2d says so.
- **`test_allocate_next_slice.py`**, the allocator's first suite.

## 2026-11-08 — A fix wanted from a later phase goes into that phase's plan text (v0.10.50)

AIWF-151, from PilotApp slice 033. P3's code reviewer entered B2 with the proposal "Fix now in
P4, which edits the lift anyway". Nothing carries a proposal into a phase. P4 edited the same
function and never took the fix, and the completion consult found it still open. Now:

- **code-reviewer.md rule 9: a fix the reviewer wants from a later phase of the run is a fact
  later phases must see.** It goes into that phase's section of the plan, in place, where its
  writer reads it.
- **`close_out.py` refuses a proposal that names a phase of the running slice that has not run
  yet**, on `append`, `amend --proposal` and `propose`. A running slice is one with a
  `state.json`. A phase that has not run is `pending` there, or not yet in it, and has no
  `✅ DONE` stamp in `plan.md`. The phase under review is spared, and so is an entry `for`
  another slice. The error points at the plan edit. close-out.md lists it with the tool's other
  refusals.

Left alone: the plan loop's appends, made before any run, and phase names in an entry's
headline or body. Only the proposal is checked.

## 2026-11-07 — A red that begins at a phase is that phase's bug until a measurement says otherwise (v0.10.49)

AIWF-155, from PilotApp slice 038. P7 put a deadlock in the database pool that showed as
ten-second timeouts in the frontend suite: red in 7 of 14 full runs after P7, in none of 5
before. Three roles read it as load. P7's code-writer saw 2 of 5 gate runs red and the test
green on its own, re-ran to green and entered it in the close-out report. Completion consult 2
answered "flake … under load". The test-fixer raised the template-owned `waitTestEvent` timeout
from 10 to 30 seconds, which hid it. Consult 3 counted the reds per phase, instrumented the pool
and found it, and P10 fixed it and reverted the timeout. The detour cost about three hours of a
9.5-hour run. Now:

- **code-writer.md rule 7: a red in the writer's gate is its phase's bug until a measurement
  shows otherwise**, whatever its rate and even in a test older than the slice. A run that went
  green afterwards, or the test passing on its own, is not that measurement. The measurement is
  the failing tests run as many times on the commit the phase branch started from as on the
  writer's tree, with the red rates compared, or a cause the failed run's own output shows. A
  red put down to load or to a flake names that evidence in the done-record. Rule 1's flaky-red
  exception of 0.10.48 now holds only for a red the measurement places before the phase. The
  phase it appends carries the measurement.
- **The completion consult's `flake` route carries the same presumption.** A re-run that
  passed, a pass on its own, or a done-record or close-out entry that met the failure earlier no
  longer counts as evidence of a flake. An entry a phase of the slice wrote shows where the red
  began. The measurement is the red rate before and after the phase, counted in the slice
  folder's gate logs or run on both trees, or a cause the kept files show. A `flake` names it in
  the summary, and so does a red put down to load.
- **test-fixer.md rule 4 holds the presumption** and escalates a red it cannot place. **A new
  rule 5 forbids raising a timeout the tests share, or one a template owns, to make a red
  pass.**
- **run-loop.md § After the last phase states the presumption** for the `flake` route, with
  slice 038 as the incident.

Left alone: the route the sweep takes for a flake the test-fixer hands back unsettled. It
becomes a card request in the report, and the push goes on.

## 2026-11-07 — A flaky red from an older test in the writer's gate is the slice's to fix (v0.10.48)

AIWF-153, from a Fieldnotes report of 2026-11-03 on PilotApp's `create-project.spec.ts`, whose
cause could be read in `backend.log`. A code-writer whose gate met a flaky red from a test older
than the slice entered it in the close-out report and re-ran the gate until it went green. The
loop-tail sweep then made the slice own the test anyway, later and at more cost: a phase before
0.10.36, and since then a test-fixer round and a second sweep. The ruling (the operator,
2026-11-05) was that the writer fixes such a red, or hands it back for a phase at once, and
never only parks it. Now:

- **code-writer.md rule 1 names it as the second exception to "your phase only"**, after what
  must not be pushed. A fix that is small and spec-side (the test, its fixtures, its helpers) is
  made in the phase and named in the done-record.
- **Otherwise the writer appends a phase for it, right after its own**, with an id the plan does
  not use, its `Target:`, and the failing test, the run that showed it and what was seen of its
  cause. The done-record's `Later phases:` names it. An entry in the close-out report and a
  re-run to green are never enough on their own.
- **run-loop.md § The plan is the queue lists the executor's flaky-test phase among the appends**,
  and says such a phase spends no generation: only a consult's or the test phase's own append
  does. The driver already picked up any new phase at its next parse, so the code is unchanged.

Left alone: AIWF-155, a red that begins at a phase being that phase's bug, and the sweep's
`flake` route of 0.10.36.

## 2026-11-07 — An entry resting on a CI build or a card's text quotes it (v0.10.47)

AIWF-150, from PilotApp slices 030 and 034 (both run on 0.10.22): the wrap-up is told to check
that a claim still holds, and it has no tracker. Slice 030's wrap-up labelled a flaky spec from
the code, without the line that failed. Slice 034's A1, about what card AIWF-128 says, reached
the operator unchecked. Now:

- **close-out.md § Writing an entry has a fourth rule of the store's own.** For any role, an
  entry whose claim rests on a CI build quotes the job and the build number, and from the
  build's test report the failing test's file and line, its assertion and its error. An entry
  whose claim rests on a card's text quotes the card's words exactly, with its id and where and
  when they were read.
- **The test-agent's rule 5** asks for that quote on a failure seen in CI.
- **The wrap-up's vetting** checks such a claim against the quote and says so in its mark.
  Where the entry quotes nothing, it reads the build itself, with the read-only Jenkins it has
  had since 0.10.27. A card, or a build no longer kept, leaves the claim unchecked against its
  source, and the entry's `Provenance:` says so. The wrap-up gets no YouTrack, and its Jenkins
  is unchanged.

## 2026-11-07 — The continuation closes the report without `--by` (v0.10.46)

AIWF-149: `close_out.py close`'s `--by` was documented only as "who closes", and nothing said
what the continuation passes. A session passed the operator's name, so the record said the
operator had closed the slice, and since nothing undoes a close it had to throw the close away
and redo it. The `--by` help and close-out.md § The continuation now say the continuation omits
`--by`, so the close record names no signer. The no-ask close-out step follows that section too.
`--by` stays in the CLI.

## 2026-11-07 — An absorbed card whose ask the plan does not carry flips to Won't Do (v0.10.45)

AIWF-148: `/dev:plan-slice`'s promotion step 3 (0.10.22) kept a card triage had already closed
as absorbed in its state when the plan ruled its ask out, with a comment and nothing else. The
host's youtrack-usage convention flips such a card to `Won't Do`, because `Absorbed` says the
slice delivers it. Step 3 now says what the convention says: the card flips to `Won't Do` with a
comment quoting why and stays the slice's subtask. A card still open is handled as before.

## 2026-11-06 — A role sizes a gate within the Bash tool's hour, not ten minutes (v0.10.44)

The line that opens every role's first prompt (`HEADLESS_WAIT_LINE`) told the role to run a gate
in the foreground when it fit the Bash tool's 10-minute cap. KubeCoder's cap on one call is an
hour (`BASH_MAX_TIMEOUT_MS`), and PilotApp's Playwright suite now waits its turn behind another
environment's run, so a UI gate can outrun ten minutes. Now:

- **A gate runs in the foreground under `timeout(1)`, sized within the cap the Bash tool's own
  description gives**, an hour on KubeCoder. Background stays for what outruns that.
- **A `kc project test` its timeout killed printed nothing**: the line points the role at kc's
  log under `/tmp/kc/project`, and a run that only waited, with no test run, is run again, never
  fixed.
- `plan_loop.py`'s docstring no longer says its `wait` runs under ten minutes; `wait_default`
  already read the cap.

## 2026-11-06 — A requirement goes without a criterion on the preparer's Grounding or the doc plan's line (v0.10.43)

AIWF-147: the plan-writer keeps plan.md's header verbatim and makes `verification.json` 1:1 with
the requirements, and the only record that let a requirement go without a criterion was a
ruling. The preparer's header writes neither rulings nor anything a writer could take for one.
That left three cases unresolved: a premise the preparer found false, a reading written against
an ask still pending, and a requirement's doc half that the project's slice-doc-plan gives the
doc phase. Now:

- **A premise the preparer's Grounding settled as not holding is a record.** The requirement it
  leaves no work goes without a criterion, and the writer quotes the Grounding line under a new
  optional `## Without a criterion` section of plan.md. A reading the preparer says is its own
  stays no record.
- **Doc work the slice-doc-plan names for the doc phase goes there on that line**, quoted under
  the same section, with no ruling. The preparer asks only where the doc plan does not name the
  surface.
- **A ruling carried into plan.md rewrites the preparer's readings that depend on it** to the
  branch that was ruled, in the same commit (`/dev:plan-slice` § The continuation).
- The plan reviewer holds each quote against its source. The executor's and the doc phase's
  digests carry the new section beside the requirements/rulings and not-in-scope.

## 2026-11-06 — A planning ruling that sends a card to another slice writes it into that slice's slice.md (v0.10.42)

AIWF-146: when a `/dev:plan-slice` ruling sent a card to another slice, only the tracker recorded
the move, and the roles of a run cannot reach the tracker (they are spawned with
`--strict-mcp-config`). The consult at the end of one slice's loop could not tell whether a card
its planning had sent on had reached the later slice, and it filed a close-out entry to carry
it. Now the continuation's sub-agent appends the card to the receiving slice's `slice.md`, in the
commit that lands the ruling in `plan.md`. The card sits under a heading of its own, whose one
line names the ruling slice's `plan.md` line, and is quoted as triage quotes a card (0.10.41): a
`### <ID> — <title>` heading and one blockquote. The receiving slice is one `close_out.py fold`
would take, still to run and unplanned. A planned slice, or one not filed yet, comes back as an
ask. Roles keep no tracker access, and the promotion's tracker comment stays as it was.

## 2026-11-06 — Triage quotes a card as a blockquote and checks every one whole (v0.10.41)

AIWF-145: `/dev:triage` wrapped each card in a fence, in its dump and in `slice.md`. A card body
holding a fence or a heading of its own ends that fence early — a close-out card request carries
`### B<n> — …` — and PilotAppSpecs slice 023's `slice.md` lost most of P-47 and all of P-49
without a word. `slice.md` is the planner's and the plan reviewer's only copy of a card. Now:

- **A card is a heading and one blockquote**, in the dump and in `slice.md` alike:
  `### <ID> — <title>`, then the card's marks, description and comments with `> ` on every line.
  Nothing in a quoted body can end it. This run's research comments go under their own heading.
- **`slice_cards.py <dump> <slice-dir>...`** runs beside `close_slice.py --check` before triage
  commits its slices. It holds every card a `slice.md` quotes in full against the committed
  dump's copy, the reference since the tool has no tracker, and names each card cut short,
  changed or broken out of its blockquote. Its suite runs on slice 023's own cards.

## 2026-11-04 — Strict roles give up the fleet tools explicitly (v0.10.40)

KubeCoder D300 decouples `--strict-mcp-config` from the fleet: strict now keeps the `fleetAdmin`
registration `kc` prepends as an `--mcp-config`, where it used to drop it. Every role spawned
strict therefore also passes `kc`'s `--disable-fleet-admin` (`STRICT_FLAGS` in `run_loop.py`), so
a role in a `fleetAdmin` environment still has no fleet tools, and now no adapter credential
either. The test-agent is unchanged. `agent-dispatch.md` § Spawning says why.

## 2026-11-04 — A phase start takes a moved origin, and a migration collision is red at the phase (v0.10.39)

AIWF-140 (session review 2 of Pilot in production, change 6; the operator: "In full"):

- **A fresh phase's diverged base takes origin at its start.** Where the slice's earlier phases
  sit unpushed on the base and `origin/<base>` has moved, the driver rebases the base onto it (a
  shared repo's: merges, never rebases) before it cuts the phase's branch, and every writer
  round of the phase is told. PilotApp slice 036 diverged at P3 and its test phase rebased for
  18 minutes over conflicts in 15 or more files; slice 031's took 29. Left as it stands, with a
  log line: the spec repo, a project or repo that does not push, a dirty tree, a base checked
  out elsewhere, and a rebase git does not finish — the test phase's rebase-agent stays the
  backstop for conflicts. A failed fetch at a phase start is logged and the phase goes on.
- **`[migrations]` in `.aiworkflowrc`** — `paths`, the globs a migration file matches, and
  `check`, the project's command that exits 0 while the migrations have one head. The check
  closes the gate of a phase that adds a file under `paths`, or whose start took origin over the
  slice's own migrations, in the gate and the writer's wrapper alike; red takes the fix round.
  Slice 036's migrations reused revision ids origin's had, and nothing said so until the push.
  Preflight's run profile checks each glob matches a tracked file.

## 2026-11-04 — A gate takes a green the run already has on the same tree (v0.10.38)

AIWF-142 (session review 2 of Pilot in production, change 6; the operator: "In full", and on
2026-11-04 that AIWF-93's ruling against a cache was about kc, not the plugin):

- **Every driver gate records its greens** — each `kc project` command that went green or ran
  nothing, with the content hash of the tree it ran on (AIWF-93's), in `state.json`'s
  `gate_greens`. A later gate, the phase gates, the sweep after a consult, the doc gate and a
  sibling's wrap-up gate among them, takes a record of the same command on its tree in place of
  running it; the row's `reused` maps each to its run. A red is never recorded.
- **A `test` also takes one across a change of Markdown files alone.** Slice 034's doc gate ran
  lint, build and test for 575 s over a docs-only diff, minutes after the sweep had run them
  green; now its `test` is taken, and `lint` and `build`, which read those files, still run.
- Left out: a code comment is a change to code (slice 033's comment edit still sweeps again),
  and a suite that reads Markdown files is not run again after a change to them alone.
- `CLAUDE.md`'s settled ruling now says the no-cache ruling is kc's.

## 2026-11-04 — A red wrap-up gate runs again before the landing is left out (v0.10.37)

AIWF-143 (session review 2 of Pilot in production, change 6; the operator: "In full"):

- **Red with the wrap-up's commits runs once more on the same tree**, in the primary repo and in
  a sibling, and green there keeps the landing. PilotApp slice 031's doc gate went red on one
  test of 497, a timeout; the loop ran the tree without the commits, got green and left the
  landing out on that one sample. The continuation then redid the five fixes, about $10 and 55
  minutes, and a second promotion followed.
- **A left-out landing's entries say what the wrap-up did.** The run loop notes on each entry
  the wrap-up was given what it did there, read off the store as it left it — fixed in a commit
  that stays on its branch, struck, folded, marked, relabelled — why the landing was left out,
  and that the entry is back as it stood. The section opens **Reached, not landed.** (or **Not
  landed.** where it left no mark), never **Not reached.**: 031's close-out said "nobody has
  looked at it since its author" of seven entries the wrap-up had fixed.

## 2026-11-04 — A sweep flake goes to the test-fixer, not to an appended phase (v0.10.36)

AIWF-141 (session review 2 of Pilot in production, change 6; the operator: "In full"):

- **The completion consult may answer `flake`.** Offered only where every red row of the sweep is
  a `test` row, it is a `complete` whose reds are the tests' own timing, order or shared state,
  and its summary names the failing tests and the race. PilotApp slice 027's consult found "a
  test race, not a product bug" and appended P9 for it: two writer and review rounds and a
  second sweep, $8.98 and 72 minutes. A re-run cannot decide it alone: in 027 both runs failed
  on the same test.
- **The driver dispatches the test-fixer** on each such suite, on the branch the sweep ran on,
  inside the consult's step, one round per suite per run, and sweeps again on its commit.
- **A flake the fixer does not settle becomes a card request**: a defect entry in the close-out
  report with a `card:` proposal, its row `RED, an unsettled flake (close-out <id>)`, accepted on
  that commit only. No phase is appended and the push is not held.
- Left as it was: the phase gate's own red (027's P2), which the writer already fixes inside the
  phase; and a deterministic test broken by a product change (030's P5), which is no flake.

## 2026-11-04 — `wait` says where the run is and for how long (v0.10.35)

AIWF-144 (session review 2 of Pilot in production, change 6; the operator: "In full"):

- **The `running` line names the active step and the time in it**: `running: P4 code, 12m`,
  `running: P4 review r2, 1h05m`, `running: wrap-up, <1m`, the plan loop's `running: write r2,
  3m`. Each return used to read only "running", and that is what the operator reads in the
  session log. A gate shows as the code round it belongs to, as the steps group it.
- **A step carries `started`**, set when it goes active and restarted on a resume, so the time a
  run stood stopped is not counted. Pilot is never sent it. A state from an older loop prints
  the step without a time, and one with no active step prints a bare `running`.

## 2026-11-04 — `wait` waits as long as the Bash tool's cap lets it (v0.10.34)

AIWF-132 (the operator, 2026-11-01, on slice 030's run: "It's not acceptable"; kept for the turn
count only, 2026-11-04):

- **`wait`'s default is a minute under the cap.** A run stage made 22 to 134 `wait` calls per
  run, each a model call, because `wait` returned after 540 s to stay inside the Bash tool's ten
  minutes. The host's shared `~/.claude/settings.json` now sets `BASH_MAX_TIMEOUT_MS` to an
  hour, which Claude Code puts in a session's environment. Both loops' `wait` default to a
  minute under that cap, at most 3300 s, and to 540 s where it is unset or unusable; `--for`
  still overrides.
- **The stage skills** run `wait` with the Bash call's `timeout` at the tool's maximum, which its
  description states. A plain call would be cut at the tool's two-minute default.
- The review is owed a week after this is installed: the `wait` calls per stage since, and any
  `wait` that outran its call (AIWF-132).

## 2026-11-04 — What the record decides is not asked, and an ask is ruled from its first sixty words (v0.10.33)

AIWF-136 and AIWF-138 (session review 2 of Pilot in production, changes 1 and 5; the operator:
"In full"). The read's findings are § 7.2–7.6 of `docs/research/operator-reading-synthesis-2026-10-30.md`.

- **What the record decides is not asked** (`/dev:writing`, the plan-preparer, the
  plan-reviewer, for which such a fix is a gap). Twelve of the
  seventeen option choices restated what the design record or the operator's words already
  decided. What a passage or their words decide goes into `plan.md`'s rulings with a one-line
  cite; where the record speaks to a choice, the one ask left is an option that would overrule
  a passage, as a single line to confirm or reject.
- **A heading is about twelve words, and the ruling is whole in about sixty** (`/dev:writing`,
  `/dev:document-format`, the plan-reviewer's headline). Headings averaged 18.7 words and
  close-out titles ran 30 to 47.
- **An ask is put in what the user sees**, the model left to the planning that models it.
- **Corrections to the record are one ask**, a list and one proposal: four corrections of one
  decision came as four blocks, answered in three minutes.
- **The plan review's document opens on its first ask.** The 62-word paragraph that opened every
  review is gone, and a document of one ask carries no summary ("waits on 1 rulings").

## 2026-11-04 — A plan review's gap goes to the writer, not to the operator (v0.10.32)

AIWF-137 (session review 2 of Pilot in production, change 1; the operator: "In full"):

- **A gap skips the operator.** A plan-review finding that is `blocking` with a proposal and no
  options needs no product choice. It is left out of the review's document and goes to the one
  writer fix pass with the rulings. Slice 032's plan review raised one such gap, "a sentence or
  two in P11", and it cost an exit 4, an orchestrator turn, Pilot's pass and a second writer
  round, with a "waits on 2 rulings" document in front of the operator.
- **A review of gaps alone goes straight on** to the fix pass, with no exit and no document;
  `plan_state.json`'s `review_ruled` is false, and the fix prompt opens by saying the findings
  are gaps that come with no ruling. A finding with options, or an operator-decidable one,
  still pauses the loop, now with only those findings in the document.
- **The plan-reviewer** gives a blocking finding options only where the fix is a choice the
  operator could make either way. No field was added to its hand-back: the class and the options
  already tell the two apart.

## 2026-11-04 — A red gate in another repo is an ordinary red (v0.10.31)

AIWF-133 (the operator, 2026-11-04: no `needs:` key in KubeCoder's manifest):

- **No `missing_services` bail on a red gate.** A phase gate that went red in a Target repo whose
  `.kubecoder/config.yaml` declares a service the pod does not run bailed with no fix round. A
  missing service leaves no fixed line in the log, so the bail fired on every red in a repo that
  merely declared one: PilotProjects' gate never uses its `pilot-sync` (PilotApp slice 030). The
  red now takes fix rounds like any other.
- **The fix round is told.** Its gate hint names the services the phase's tree declares and the
  pod does not run, so the writer hands back `blocked` naming one on its first round when it is
  the cause. kc is asked only when the tree declares a service.
- The host's own check, at the start and at the plan loop's GO, is unchanged.

## 2026-11-04 — `slice_cost.py` prices a slice as it was billed (v0.10.30)

AIWF-134:

- **A transcript is split on `\n` only.** `splitlines()` also cut a line at a U+2028 or U+2029
  inside a JSON string, and that line's message was dropped: PilotApp's slice 002 priced $0.11
  low. `turn_profile.replay` reads with `newline="\n"` for the same reason (it broke on a lone
  `\r`).
- **A cache write is priced by its TTL.** The 1-hour part of a usage record
  (`cache_creation.ephemeral_1h_input_tokens`) is priced at 2× input, the rest at the 5-minute
  1.25×; a record with no breakdown is priced as before. The stage's own sessions are not
  spawned under the loop's 5-minute TTL, and 61 % of Opus 5.5 cache writes in prd's Pilot
  sessions are 1-hour writes. The turn block splits the same way, so it agrees with the bill.
- **Sonnet 5.5 reads cache at $0.10/MTok** (0.05×), as the pricing page lists it, not the default
  0.1×.

Slice 002 now prices $102.25 (was $101.34) and slice 034 $56.60 (was $57.37).

## 2026-11-03 — The loops publish their steps to Pilot from `wait` (v0.10.29)

AIWF-128 (PilotAppSpecs F92.7, F145; Pilot's side shipped as PilotApp slice 034):

- **Each loop keeps its steps in its state file.** `progress` in `state.json` and
  `plan_state.json` is the list of steps a work item's tile shows on its donut, each a `code`, a
  `label` and a state, `pending`, `active` or `done`. The code is `[<phase>.]<kind>[-<round>]`,
  from a fixed set of kinds: the run's `code`, `review`, `sweep`, `consult`, `test`, `docs` and
  `wrap-up`, the plan's `write` and `review`. The list is seeded at the start from the plan, a
  round past the first is a step of its own, and a phase the plan gains gets its steps
  `pending`. What fits no kind is folded into the step it happens in: the gate into the code
  round, the review-funding consult and the merge into the review round, the doc gate and the
  landing into the wrap-up. A stop leaves the active step active, so a stopped run's tile says
  where it stopped. `docs/run-loop.md` § The steps Pilot shows has the mapping, and
  `docs/plan-loop.md` and `docs/runner-state.md` the plan's steps and the field.
- **`wait` publishes the list.** The drivers call nothing. `wait_on_driver` sends the whole list
  through `pilot-work`'s `set_progress` at its first probe, at each probe where it changed and
  once more as it returns. The waiting process is the Pilot session's own, so its token is the
  live one. The new `tools/pilot_progress.py` is the stdlib client, one `tools/call` POSTed to
  `$PILOT_MCP_URL` with both headers the server requires and no `initialize`, its answer read
  from the event stream's `data:` line, and three seconds at most a call. It holds the list to
  Pilot's limits before it goes. It is best-effort and silent: no credentials, no answer and a
  refusal each go to `log.txt` or `plan_log.txt`, once per kind per `wait`, and `wait`'s output
  and exit codes are unchanged. A state file from an older plugin, with no list, publishes
  nothing. `docs/pilot.md` § The progress has the contract and points at PilotApp's
  `docs/mcp.md` for the tool.

## 2026-11-03 — A gate log keeps the head and the tail of a long kc output (v0.10.28)

From slice 030's run (PilotApp; AIWF-131, item 4):

- **kc's full output is capped where a gate log inlines it.** Slice 030's backend gate logs,
  committed whole to the spec repo with the slice's folder, were 35 MB each, almost all of it
  the file kc keeps under `/tmp/kc/project`. The cause was a PilotApp test id, carded in that
  project. `_inline_kc_full_output` still inlines output of up to 1.25 MiB verbatim. Past that it
  keeps the first 256 KiB and the last 1 MiB (`FULL_OUTPUT_HEAD`, `FULL_OUTPUT_TAIL`), with a
  line between them: `=== … <N> bytes of kc's full output cut here: the first 256 KiB and the
  last 1 MiB are kept ===`. The tail ends on the output's own last line, a test runner's summary.
  The cut changes no outcome: a command is classified before its output is inlined.
  `docs/runner-state.md` says so where it describes `gate_r<N>.log`.

## 2026-11-03 — The wrap-up reads Jenkins (v0.10.27)

From slice 030's run (PilotApp; AIWF-131, item 3):

- **The wrap-up keeps the Jenkins MCP server.** Every role except the test-agent spawns under
  `--strict-mcp-config` with the promoted servers alone (fieldnotes, gitblit, kubecoder-worker).
  Slice 030's wrap-up vetted E1, a switch-warning spec that failed once in Build-Main #116, "with
  no Jenkins tool" and diagnosed it from the code alone. The test-agent in the same run had
  rebuilt that build. `ROLE_MCP_SERVERS` in `run_loop.py` now gives the wrap-up `jenkins` beside
  the promoted three, copied the same way into a config of its own,
  `~/.claude/aiworkflow-promoted-mcp-wrap-up.json`. The shared file and every other role are as
  before. `agents/wrap-up.md` says CI is read, never driven: read builds, never trigger,
  rebuild, replay or update one. `docs/agent-dispatch.md` § Spawning gives the why.

## 2026-11-03 — Another Target repo's services are not read at start (v0.10.26)

From slice 030's run (PilotApp; AIWF-131, item 2):

- **No `services not held` warning at every start.** `run_loop.services_check` now reads the
  host's `.kubecoder/config.yaml` alone. Since 0.9.113 it also logged a `warning:` line for every
  other Target repo whose config declares a service the pod does not run, at each plan loop GO,
  each run loop start, fresh and `--resume`, and in `--dry-run`. Slice 030 logged PilotProjects'
  `pilot-sync` every time, and PilotProjects' gate never needs it. kc is now asked only when the
  host declares a service and the rulings do not waive the host whole. The host's check and the
  backstop are unchanged: a phase gate that goes red in any repo whose declared services the pod
  does not run still bails `missing_services`. That bail's reason can mislead, as it would have
  for PilotProjects. A fix needs a `needs:` key in kc's manifest naming the services a gate
  uses, and that is outside this plugin. `docs/run-loop.md` § Protocol invariants,
  `plan-loop.md`'s exits and `runner-state.md`'s bail table say so.

## 2026-11-03 — A fix in the spec repo is the slice's own, and the Provenance count follows the document (v0.10.25)

From slice 030's run (PilotApp; AIWF-131, item 1). Its summary read "card requests 1 · … · 2
entries without a Provenance line". The report held no card request as the operator saw it, and
one of the two entries showed a Provenance:

- **The spec repo counts as touched.** `close_out.touched_repos` read only `state.json`'s roots,
  and no phase lands in the spec repo, though the slice's folder is there and the doc phase and
  the wrap-up commit there. So P1, a one-edit fix to PilotAppSpecs' `decisions.md`, routed
  `card:table` ("the fix lives in PilotAppSpecs, which the slice did not touch") where the table
  gives such a fix to the wrap-up. The spec repo's name now joins the roots whenever the run
  record names any. A state that names none still means every repository is the slice's own.
  `docs/close-out.md` § The routes says so.
- **An entry lacks a Provenance line only where the document shows none.** The count read the
  author's `evidence` and `author` alone, but the document renders the wrap-up's restated
  Provenance first. A1 carried its Provenance only in the restatement. Slice 030 would now read
  1 (P1, whose author gave none), not 2.

## 2026-11-03 — A product choice names the record it would overrule (v0.10.24)

From the operator's rule of 2026-11-01 after slice 030 (PilotApp; AIWF-130):

- **An ask that puts a product choice ends on a `Record:` line.** This covers a requirement, a
  plan review's question and a close-out decision. For the recommended option and each other
  one, the line names the passage of the project's design record, or the decision, that the
  option would overrule, or says `none`. Pilot's pass may rule such a requirement only on the
  operator's own words for that very change. A side effect that lands on another passage is the
  operator's to rule: "the decision record pins the y, like a unit test". Slice 030 said this for
  one option in a sentence of prose, which the pass could not read as a line. `none` means the
  record was read. An author who did not read it writes `Record: not checked`. The line is body
  text, since Pilot refuses a block key the kind does not take. The rule is stated once, in
  `/dev:writing` § What an ask rests on. The plan-preparer's grounding now reports what the
  record pins for each requirement, and a third check before each `append` asks for the line.

## 2026-11-03 — A card its author asks for is a card request (v0.10.23)

From slice 030's close-out (PilotApp, the first through Pilot; AIWF-129, P-135):

- **An entry whose author proposes a card is never closed.** Slice 030's B1 and B2 were minor
  defects. Each author's proposal opened "card", yet the table's row 10 closed both as "it
  needs a fault", so they never reached Pilot, which would have carded them. The operator had
  asked otherwise in P-135 and restated it on 2026-11-01: "everything that passes the sweep
  phase, and is suggested for a card, can just become a card. I quite explicitly requested
  that." A proposal that opens `card:` or `card —` now makes a card request (`card:author`)
  wherever a close would have stood: every close of both tables, and the wrap-up's
  `note --left`. The close's ground stays on the record's Route line ("the table alone would
  close it: it needs a fault"). A fix or a fold still strikes the entry first. The wrap-up vets
  such a request and holds its section to the card's 200 words. `--proposal`'s help names the
  `card:` opening.

## 2026-10-31 — What an ask carries, and the stages' pushes (v0.10.22)

From the end-of-E1 reading of the rehearsal's documents, and its findings list (P-111):

- **An answer that takes an option takes the whole option.** At triage, slice 003's answer
  took the option that carried "the refusal path plus a second way of reading files". Triage
  recorded the answer as a ceiling and wrote the refusal up as open, so planning asked it
  again. Triage now records the option's own text beside the operator's words, and what the
  option carried is ruled with it.
- **The preparer checks a "never" against its grounding.** D1's heading said `pebble top`
  "never" prints a wrong list. Its own grounding said the check holds only where the text has
  an ASCII character, and close-out B2 was that hole. A "never", "always", "every" or "only" in
  an ask holds over every case the grounding found, or says its bound.
- **The neighbouring case goes into the ask.** The grounding had witnessed that a UTF-8 file
  with a BOM reads as today. The ask left it out, and the rehearsal's one clarification asked
  exactly that. Where the grounding witnessed the case a reader asks about next, the ask carries
  it in a line.
- **A left-out matter says its fate.** "Left out of this slice" showed a missing FILE's
  traceback, and the table later closed it with no card, so that line was the operator's last
  sight of it. An out-of-scope line now ends on closed-and-why or the slice that holds it. A
  matter worth a card is an ask, a `card:` proposal the continuation files on Agree.
- **A card request whose fix is a choice names its pick.** Slice 002's B1 offered two fixes
  and picked none, so triage had to supply the recommendation. The wrap-up's card text now says
  which way it would go, and why.
- **The clarification is written for the operator.** The answers stand beside the blocks, but
  their writer loaded no writing rules and argued from "grounding.md, 'Found in passing'". The
  answering sub-agent now loads `/dev:writing`, quotes the words rather than naming their file,
  and takes a position on what it leaves open.
- **The tests figure is labelled.** The size line read "About 2 phases, over Pebble and
  PebbleSpecs. None: every existing test …". The existing tests that change now stand under a
  run-in head of their own.
- **The push ask says why a push deploys.** Pebble has no pipeline, and its push counted as
  deploying only by the default. Preflight's run pass now reports `deploys_stated`. The ask's
  body says whether the file or the default made the push a deploying one, and what a push is
  known to reach, or plainly that nothing names a pipeline.
- **The spec repo is pushed at the stage's end.** No stage pushed it, though both of Pilot's
  grant texts pre-approve it, and PebbleSpecs stood 29 commits ahead of its origin after slice
  003. `pilot.md` § The brief now has a stage push it once over, after its last commit, never
  forced, a refused push named in the last message. Without the grant nothing is pushed.

## 2026-10-31 — The close-out opens on its asks, and a closed entry keeps why (v0.10.21)

From the end-of-E1 reading of the rehearsal's documents (P-111):

- **The document opens on its first ask.** Its opening carried the run in a line, what shipped
  and what the wrap-up fixed ("**The run.** … **What shipped.** P1 … **The wrap-up** fixed T1"),
  the account the operator does not read (synthesis 1.4, 6.5), with a bare id among it. The
  document now holds only the session's own context, where it gives one, before its first ask.
  What shipped and what the wrap-up settled stand under the record's run header.
- **An entry the table closed keeps its route.** A report with nothing to ask is closed at once,
  and the close struck every live entry "closed with the report". Struck, an entry has no route,
  so the record showed slice 003's B2 — a silent wrong count, the very harm its slice was ruled
  against — as "· nit~~ — closed with the report" and nothing else. The close's reason now ends
  on the route its labels took: "as the table routed it: it needs a fault".
- **The report commit's log line names what it took.** It read "committed close-out.md" for a
  report with no ask, which has no `close-out.md`. It now names the files committed.

## 2026-10-31 — What the rehearsal's stages got wrong in passing (v0.10.20)

Five fixes, each seen in the rehearsal's two slices (P-111, E1):

- **A stage's last message is one line.** Every stage turn ended on a report. Sessions retold
  the document, listed findings, and offered or asked things in chat: "Shall I push it?",
  "reopen it if you'd rather", "Two cases you haven't seen". `pilot.md` § The turns now says
  that the line is the whole message: where the stage stands, the documents it waits on by
  path. Both stage skills say it in their bounds, and every turn end they name reads "last
  message" where it said "last line".
- **Triage's close names no next command.** Both closes ended on "the next step is
  `/dev:plan-slice 00N`". § 8's "planning is the operator's next move" invited the pointer.
  The closing message is the receipt alone.
- **`--slice` takes the folder's name.** The skills define `<slice>` as the slice folder. The
  sessions passed the folder's name, and preflight took a number or a path but not a name. Every
  session failed once and filed a fieldnote. Preflight now finds a folder by its name too, and
  both stage skills define `<slice>` as the folder's path, which every tool takes.
- **The plan loop renders no report.** It rendered `close-out-record.md`, and `close-out.md`
  where there was an ask, at every exit. Nothing registers those files at planning, and the
  promotion found them untracked: the first slice's session deleted a stub it took for the dry
  run's. The report is the run's to render. The plan loop creates and seeds the store and
  nothing more.
- **An absorbed card keeps its state.** The promotion's tracker step assumed the cards routed
  to the slice were open. Triage had already closed them as absorbed, so a card whose premise
  the grounding found false went from Absorbed to Won't Do. Such a card now takes a comment
  quoting why, and nothing else.
- **The close-out is titled by the plan's one-liner.** Its title used the folder name's words
  ("marks last line common words"), and its opening repeated `slice.md`'s title. Where planning
  had moved the scope, that title was stale ("the last line counted"). The title and the
  record's heading now come from `plan.md`'s `# Slice NNN — <what ships>`. Run-slice's render
  passes no context describing the slice.

## 2026-10-31 — A push that deploys asks first while auto pilot is off (v0.10.19)

Pilot's grants pre-approve the spec repo's push and hold back "a push that deploys" while auto
pilot is off. Nothing in a run asked: the test phase pushed on the project's standing
`push.enabled`, which for PilotApp rolls pilot-dev. In the rehearsal (P-111, E1) the session
asked "Shall I push it?" in chat at the run's end instead. The operator ruled that the run asks
once, before it launches.

- **`push.deploys`** in `.aiworkflowrc`'s `[push]`, default true: a push not known to be
  harmless counts as one that deploys. False says the push reaches `origin` and nothing else.
  It is refused beside `enabled = false`.
- **Preflight's `run` pass** reports `"push": {"enabled", "deploys"}`, for the stage.
- **`/dev:run-slice`'s start, step 3.** The brief's grants may not pre-approve a push that
  deploys, which is Pilot's text with auto pilot off. If so, and the run pushes a repo that
  deploys, the session puts the run's pushes as one decision before it moves the card or
  launches. The repos come from the dry run's targets, less the plan's holds; the spec repo's
  push is not asked. Agree launches. Any other answer holds each repo under `## Push holds`, in
  the operator's words, and the run launches without pushing them, so the close-out carries each
  held push as an action. Deferred, the run does not start.
- **A decision with a proposal, not a confirmation.** The document format reserves `type:
  confirmation` and `because` for Pilot. A work item names the act in a proposal, and Pilot's
  pass asks.

## 2026-10-31 — A card request's section is at most 200 words (v0.10.18)

The rehearsal's second close-out (P-111, E1) filed its card request, AIWF-122, as its section
word for word, as 0.10.16 has it: about 400 words. The tracker's convention caps a card an agent
writes at 200. The first close-out's continuation had trimmed its card to fit, so the operator
had agreed to text the card no longer held. The operator ruled that the section gives way.

- **`CARD_WORDS_MAX`, 200 words, heading and body counted.** The card counted is the one
  `show --card` prints: the heading, then the body, the consequence and the provenance.
  `propose --card` refuses a longer section, and so does a restatement of an entry that is
  already a card request. The error says to restate it shorter and leave the detail to the
  record, where the author's text and every note already are.
- **The wrap-up** writes a card request's section within the bound (`agents/wrap-up.md`), and
  `close-out.md` § The routes says so where it defines a card request.

## 2026-10-31 — The requirements document holds no settled picks, and its opening is data (v0.10.17)

The rehearsal's second slice (P-111, E1) put its requirements to the operator with three free
paragraphs ahead of the two asks. They carried a corrected premise with its witnessed runs, an
out-of-scope finding, the size, and four of the preparer's own calls under "Settled while
preparing; a note overrules any of them". Those calls were decisions with no block to answer
them in. The first slice's preparer had settled four more with no ask at all. The operator
ruled: a pick they could rule the other way is an ask, a plain reading of their words stays off
the page, and the opening is built from typed fields, as the close-out's is.

- **The store types the opening.** `asks.py` stores `premises` (each what the slice holds, what
  is true, what that changes), `out_of_scope` (a line each) and `size` (the phases, the
  repositories, and the existing tests that change). `init` and `amend` take them as
  `--premise`, `--out-of-scope`, `--phases`, `--repo` and `--tests`; `amend` keeps the rest of a
  size given in part, and `--clear` takes `premises`, `out-of-scope` and `size`. The render
  builds the opening from them, after the context: each under a run-in head, a list where there
  are several.
- **An author's context is a line.** The CLI refuses a context of more than one line, and any
  line of the opening over 300 characters (`asks.OPENING_MAX`): the evidence is
  `grounding.md`'s. The loops' own context paragraphs, which they write in code, are not
  bounded.
- **The plan-preparer** puts every pick as an ask or as its reading. A reading is off the page,
  and in `plan.md`'s rulings section it is marked as the preparer's and not the operator's. Its
  store is the typed opening with no `--context`. The writing skill's settled-item rule now says
  the same: a pick is an ask or off the page, nothing between, with the rehearsal's read added
  to the synthesis as finding 7.1. The refinement rationale and the P-111 plan's §9 record the
  ruling.

## 2026-10-31 — The close-out tells each ask once: the section is the card (v0.10.16)

The rehearsal's first close-out (P-111, E1, slice 001 of a throwaway project) put one bug to the
operator four times in one section. The reviewer's first, narrower reading was in the heading
and the opening lines. The consult's note and the wrap-up's correction came next, and the
correction overturned it. The card text was last, as the block's proposal: 1,400 characters on
one line. In Pilot a proposal is the label of the decision's one Agree row, and the line the
answered block shows. Read on a phone, the block ran off the screen. The operator ruled: tell it
once, the section is the card.

- **`close_out.py restate`** gives an entry the section the document shows for it: the heading,
  the body, and the consequence and the provenance where given. They stand in place of the
  author's text, which stays in the entry. A second restatement replaces the first, which is
  kept as a history note. `propose --card` and `--word` refuse an entry not restated first:
  Agree carries out the section, whether that is the card's text or the exact edit.
- **The section shows no note.** It is the entry as it stands, told once: the restatement's
  heading, body, consequence and provenance where there is one, else the author's.
  `close-out-record.md` keeps the trail under each asked entry, and under each ruled one: the
  author's own text where a restatement replaced it, every note in order, the wrap-up's mark
  last.
- **A proposal is a line.** The CLIs of both `close_out.py` and `asks.py` refuse a proposal
  longer than 300 characters (`asks.PROPOSAL_MAX`). `asks.py` also refuses one that runs over
  several lines, and `close_out.py` collapses one first. Across every completed close-out, the
  wrap-up's card requests ran 600 to 1,400 characters and the other proposals had a median of
  128. The functions the loops call are not bounded.
- **`show --card`** prints the card an agreed card request files: the section's heading as the
  title, then its body. The continuation files the card from it, in place of the entry's
  headline and its `show`.
- **The wrap-up** restates an entry when what it found changes the story: a card request, a
  word request, a risk's reach and fix, a claim fixed since. It puts what it checked in its
  `note --left`, which goes to the record. Its dispatch names `restate`. `close-out.md`,
  `close-out-template.md` and `wrap-up.md` are brought to the new shape.

## 2026-10-31 — The documents escape an author's `<` outside code, so no viewer reads it as a tag (v0.10.15)

Close-out reports render an author's words as Markdown, and in slices 028 and 029 a `<` in them,
in `The turn ended · <time>` and `as of <time>`, read as an HTML tag. VSCode's and GitHub's
viewers pass HTML through, so they swallowed the word. Pilot draws a `<` as text, so its view was
right, but the files in the spec repo are read in those viewers too.

- **`asks.py`** gains `escape_tags`: every `<` in an author's Markdown becomes `\<`, which every
  viewer, Pilot included, draws as `<`. Left as written: fenced blocks, code spans (across a
  paragraph's line breaks too), autolinks and backslash escapes, so a second pass changes
  nothing. The render applies it to each ask's heading, body and notes and to the context
  paragraphs. The close-out document gets it through that render.
- **`close_out.py`** applies it to everything `close-out-record.md` and `show` give for an entry,
  so a fold into `slice.md` carries it too, and to the record's run header and closing words,
  the header's own `Run: <not yet stamped>` included.
- **Left alone:** the front matter and every block value (options, recommend, proposal,
  default, check, the answer lines), which Pilot draws as plain text, where a backslash would
  show; `>`, which makes no tag; a single `~`, which strikes text in GFM viewers and Pilot alike
  and is Pilot's to stop (P-139); and `$`, which only a viewer that renders math reads. An
  indented code block is not told from prose: a `<` in one is escaped too.

## 2026-10-31 — The 0.10 line: the `dev` plugin re-envisioned for Pilot running it (v0.10.14)

Pilot, the project manager, now runs the workflow's two stages. `/dev:plan-slice` and
`/dev:run-slice` are each a work item: Pilot starts a headless session whose brief opens with the
command, the skill puts every ask it has into a document and registers it, the operator answers
in the app, and Pilot writes the answers back and continues the session. `/dev:triage` stays the
operator's chat skill. This entry tells the redesign once (P-111,
`docs/research/pilot-redesign-plan-2026-10-30.md`); the entries below it, 0.10.0 to 0.10.13,
are its detail, one item each.

**Why.** The plan read the 91 changes from 0.9.57 to 0.9.147 as a whole, and none had touched the
core loop. Four mechanisms had been rebuilt one patch at a time: the close-out's write model, the
loop's hosting under a chat session, the homes for work meant for later, and the operator acts a
run waits on. The redesign replaces them instead of porting them. The research leads
throughout: what an ask shows, and how it is worded, is cut to what the reads of the operator's
own answers show they use.

**What changes for the operator.**

- **Every ask is a document in Pilot:** the requirements, a plan-writer's question, a review's
  finding, a run's question or the action it waits on, and the close-out. Nothing is asked in
  chat, and no word accepts everything.
- **The close-out is the run's continuation.** The answers are the operator's review of the
  slice; the run carries them out and moves the slice card to done. `/dev:close-out` and its card
  are gone.
- **Triage opens with its questions,** and the slices follow as their consequence, each with the
  slices it `needs:`.
- **What they read is written under one skill,** `/dev:writing`, every rule resting on a finding
  of how they read and answer.

**What changes underneath.**

- **One store for every ask.** `asks.py` renders it as the document Pilot reads and reads the
  answers back (0.10.1). The close-out store sits on it and renders once, at the run's end
  (0.10.2).
- **A stage waits inside its turn.** Pilot ends a work item at any turn's end, so a stage waits on
  its loop in the foreground (0.10.0, ruled). Both loops run detached with a `wait` and leave a
  document at every exit 4 (0.10.4, 0.10.5); both stop at Pilot's halt file with exit 7
  (0.10.3); the run loop checks the actions it waits on as facts (0.10.4, AIWF-88).
- **The stage sessions stay small.** What has to be read goes to a sub-agent in the foreground,
  the `plan-preparer` for planning (0.10.8, 0.10.9).
- **Preflight's failure is data** a stage renders as an action (0.10.6), and a citation is a
  quoted line, never a line number (0.10.11).

**What went** (0.10.8 to 0.10.13): `/dev:close-out`, `/dev:slice-dag`, the refinement page and
its writer, the residual sweep and the Solution Known lane, the 55-minute check, the take-back
verbs and the `Disposition:` read-back, the blanket accepts and the by-hand hints, and the code
nothing called after them.

**The docs, in this version.** The README, this repo's `CLAUDE.md`, `docs/ADOPTING.md` and the
marketplace's description describe the pipeline Pilot runs. In `docs/rationale/`, the overview
walks the new flow, the history has the 0.10 era and its three reversals, `reporting.md` and
`plan-refinement.md` each gain the section on how the report and planning work in Pilot with
their earlier sections kept as the record, and `principles.md` § Git and gates states the gate
0.9.145 built. `run-loop.md` no longer calls the phase gate test-only.

**Not yet read:** the rehearsal, and the first slices through Pilot.

## 2026-10-30 — The code the redesign left with no caller goes (v0.10.13)

Item C4 of the P-111 plan: the dead code in `plugins/dev/tools/`, each piece checked against the
agents, skills, docs and research tools before it went, with its tests brought to what stays.

- **`close_out.py`** loses the `stamp` and `counts` verbs, whose one caller was the run-slice
  skill before 0.10.8 rewrote it and the close-out skill it deleted. The driver keeps calling
  `stamp_header`, `entry_counts` and `counts_line` itself. Also gone: the `request_card` and
  `request_word` wrappers of the verbs 0.10.2 removed (`propose --card`/`--word` stay),
  `slices_to_run`, which nothing called (`slice_stages` gives the same map, and its test now
  reads that), and the unused `SECTION_LETTERS` and `ASK_FIELDS`. The template's verb table
  drops the two rows.
- **`run_loop.py`** loses `open_prerun_actions`, which 0.10.4's evaluated checks replaced. Its
  usage line drops `wait --from OFFSET`, a flag that never existed, and gains `run --step`.
  The `wait` and `stale_plugin` docstrings now say what each does today.
- **The close-out suite** loses eight helpers no test called after 0.10.2: the old Markdown
  report fixture, a store-commit helper, the hash, edit and section helpers, and the
  `owed_before_test` scaffolding.
- **The research tools** keep their code. `close_out_readout.py`'s header says its
  `corpus-check` imports snapshots through `close_out.py import`, which 0.10.2 removed, so it
  runs against a plugin from before the redesign.
- **Kept on purpose:** `append`'s hidden `--section`, a shim for an author that names a section
  instead of a kind, which predates the redesign. `TEMPLATE_DOC` and `github_target.reset_cache`
  are the suites' seams. `turn_profile.py` still counts `stamp` as a close-out write, because it
  replays old transcripts.

## 2026-10-30 — No word approves the lot in the inbox, and the chat skills stop pointing at the next command (v0.10.12)

Item C3 of the P-111 plan: the blanket-accept scan and the trims of `inbox`, `onboard` and
`arch-design`, as the plan's decisions 6 and 7 and the operator's point 11 have them: "I don't
want to make it 'easy' … to accept the default. It has to look."

- **The scan** read every skill, agent, contract doc and string a tool prints for wording that
  offers or invites a one-word accept-all. One was left, the inbox's "**go** approves the scheme
  as it stands", which goes. Triage lost its "go" in 0.10.10, and `pilot.md` already forbids the
  word to a stage. A one-word answer to one entry, such as `Agree` to a proposal, is not one.
- **The inbox** reads its reply as triage does: a word on a card moves it, a card left untouched
  stands as its line showed it, and a question left unanswered leaves its card as it was for the
  next sitting. The message offers no word that approves the lot. The close-out marker cards and
  the `/dev:close-out` pointer go, since 0.10.8 removed both.
- **The by-hand hints go.** The inbox's "run /dev:triage in <project> when ready", triage's "Run
  /dev:plan-slice on a slice when ready" and onboard's closing "hand off to /dev:triage" are
  dropped; each notification keeps its facts. Onboard's quality-archive step stays: it preserves
  the drifted copies, not the workflow.
- **`arch-design`** had nothing to trim.
- **The writing skill's batch rule** states what an item is on its line, its id and its ask, and
  leaves where the lines sit to the skill that puts the batch. "Under its fate" was the inbox's
  layout, and triage now puts its cards on the line of the slice they are filed into.

## 2026-10-30 — A citation another session reads is a path and a quoted line, never a line number; the stores refuse one (v0.10.11)

AIWF-82, as decision 8 of the P-111 plan has it. A line number in what one session hands
another has moved by the time it is read: a design doc had drifted 170 lines under a criterion,
the doc phase had shifted the close-out entries before the wrap-up read them, and a ruling cited
lines 257–279 of a 200-line file. A quoted line is easier to resolve, to detect and to read.

- **The rule** is `docs/spec-tree.md` § Citing a line, a page every writer already loads, since
  the cause is that tree: every artifact in it is read later, after other sessions moved the
  lines. A citation is the path and the line quoted, enough of it to be unique. A command's
  output keeps its numbers inside a fenced block. The page is retitled for it.
- **The prompts point at it.** The plan-writer, the code-reviewer, the code-writer's
  done-record, the plan-preparer's grounding and seeded header, the arch-design surveys, the
  test-agent, the plan template, the plan loop's contract and `close-out.md` § Writing an entry
  no longer ask for `file:line`. The writing skill's citation line points at the page, and the
  format skill reaches it through the writing skill.
- **The stores refuse one.** `asks.citation_problems` finds a line cited by its number
  (`path:12`, `path:12-30`) outside a fenced block. A host and its port, a clock time and a
  ratio pass. The CLIs refuse it in an author's text: `asks.py` `init`, `append`, `amend` and
  `note`, and `close_out.py` `append`, `amend`, `note` and `propose`. An amend is checked on
  the fields it changes. The functions the loops call are not checked, since a driver's text
  quotes tool output.
- **The plan-reviewer flags one.** Every line-number citation in a plan, an attachment or a
  criterion is one blocking finding together, whose disposition is the quoted form. A ruling in
  the operator's own words stays as written.

## 2026-10-30 — Triage puts the questions first and the slices as their consequence; the Solution Known lane, the sweep and `/dev:slice-dag` go, and `needs:` orders the slices (v0.10.10)

`/dev:triage` stays the operator's own chat skill: in Pilot, triage is the definition chat's. Its
message is redesigned from the read of the operator's answers since 0.9.60
(`docs/research/triage-answers-read-2026-10-30.md`, 41 runs). The questions were what they
answered, 40 % of their turns and nearly every typed one, while the scheme drew one regrouping in
63 turns and no letter, estimate, Close or Later was ever disputed.

- **The message** opens with the numbered questions, each a decision with its recommendation and
  the standing decision quoted where it collides. Then comes one line per slice, with each card
  and what it is for in a few words and the slices it must follow. Every other fate follows only
  where an item has one, and nothing is printed empty.
- **What goes from the message:** the template, the phase estimate, "go", the fixed answer forms,
  the offered regroupings and the made-up headings. A run born of a conversation that already
  decided files and says so in a line, without putting the scheme to be agreed again.
- **Reading the reply.** An answer rules its question, a word on an item moves that item, and
  the rest stands as shown. A question back is answered in prose before anything is asked again,
  and a continuation is about that one question. The kinds of ruling the answer forms named —
  close, later, a literal-edit ceiling, a split, superseded, a ruling that waits on a fact — are
  read from the operator's own words.
- **The handover dump's `## Rulings`** goes. A run that stops before filing files nothing, and
  the next run reads every card afresh.
- **`needs:`.** Triage now orders the slices: `slice.md`'s front matter carries `needs:` with the
  numbers of the slices that must be done before it is planned. Preflight's plan profile has a
  new check, `ready_to_plan`. It runs after the sync and refuses a slice until each slice it
  needs is under `slices/completed/`, naming where each one is. This is what survives of the DAG
  the operator asked for after filing in five of eight multi-slice runs.
- **What is deleted.** The Solution Known lane was used in 3 of 41 runs. It goes with
  `sweep_slice.py` and its tests, `docs/residual-sweep.md`, and the `/dev:slice-dag` skill.
- **The litmus moves.** The wrap-up's bar was the residual sweep's litmus, and it now lives in
  the wrap-up's own definition.
- **Smaller fixes.** The triage skill no longer takes close-out marker cards as items and no
  longer calls planning "the refinement session". What the run writes for the operator, the
  sub-agents' cards and comments included, is written under `/dev:writing`.
- **References brought along:** `close-out.md`, `project-contract.md`, the DAG sentence in
  `spec-tree.md`, the inbox skill's line on the lane, and the onboard skill, where `slice-dag`,
  `sweep_slice.py` and `residual-sweep.md` are now retired names.

## 2026-10-30 — Plan-slice is planning's stage in Pilot, a small coordinator; the plan-preparer grounds the slice and the refinement page goes (v0.10.9)

`/dev:plan-slice` is rewritten as the turns Pilot sends a stage (`docs/pilot.md`), in the shape
run-slice took in 0.10.8. The session never reads the slice. It launches, waits, registers,
carries out and commits, and every read goes to a sub-agent in the foreground, so its context
stays small over a planning that may run for days.

- **The start** reads the brief and runs preflight with `--json`; a failure is an `action`
  document. Then the new **`plan-preparer`** agent, Opus at xhigh in the refinement-writer's
  place, absorbs `slice.md` and the cards routed to the slice, grounds what each requirement
  rests on, writes `grounding.md`, seeds `plan.md`'s header and appends the requirements asks to
  `asks/1-requirements.json`. The session renders the document, registers it with
  `grounding.md` and `slice.md` attached, commits, and ends the turn. A slice with nothing to ask
  goes straight to the loop.
- **The loop** is launched with `run --detach --step` and waited on in the foreground, as the
  run's is. Exit 4 registers the document the loop rendered, with the plan and the review's
  prose attached. Exit 3 goes to a diagnosis sub-agent, and exits 7 and 130 end the turn for the
  nudge to rerun.
- **The continuation** has a sub-agent write each ruling into `plan.md`'s requirements and
  rulings in the operator's words, with its `## Push holds` or `## Driver rulings` bullet. A
  hedged answer is not a ruling until its condition is checked, and a note that asks back is
  answered in a new document. A deferred answer goes under not-in-scope. A repository the
  slice creates is created here, once ruled; an arch design first, or a cancelled slice, stops
  planning.
- **At exit 0** the dry run, the promotion out of `slices/backlog/` and the commit stay as they
  were. A sub-agent moves the card to planned and closes the absorbed cards the plan carries.

What the interactive session did in chat goes: the walkthrough, agree-or-comment, the blanket
"agree", the sanity-read after the loop and `--fixes-applied`, which 0.10.5 had
already dropped from the loop. `docs/refinement.md` and `agents/refinement-writer.md` are deleted. Their rules have a
home in the writing skill, the plan-preparer or pilot.md, or were superseded by the documents;
the record of how the refinement page came to be stays in `docs/rationale/plan-refinement.md`.
`plan-loop.md`, `plan-template.md`, `agent-dispatch.md`, the plan-writer and `plan_loop.py`'s
messages speak of the stage and its preparer, not an interactive session.

## 2026-10-30 — Run-slice is the run's stage in Pilot, and the close-out is its continuation; `/dev:close-out` goes (v0.10.8)

`/dev:run-slice` is rewritten as the turns Pilot sends a stage (`docs/pilot.md`): the start, the
continuation, the clarification and the nudge. The four jobs and the chat are gone, and so are
the 55-minute check, the status updates and the notifications.

- **The start** reads the brief: the slice, its `Ticket:` and the plan task as `--step`. A
  preflight failure (`--json`), or a refusal of the run, is an `action` document. A failure
  with no slice folder to hold one ends the turn with what failed and what fixes it.
- **The wait** runs inside the turn: `wait` in the foreground, re-armed on 5 with nothing read,
  a relaunch on 6, the run's exit acted on at 0.
- **Exit 4** registers the document the driver rendered, attaches the plan and the phase's
  review, and commits `asks/`. **Exit 3** goes to a diagnosis sub-agent. It fixes what is the
  workflow's, or writes a decision with retry, change the plan and stop here. **Exit 7** and
  **130** end the turn, and the nudge resumes the run.
- **The continuation** writes each ruling into `plan.md` verbatim, with its `## Push holds` or
  `## Driver rulings` bullet, and resumes. A manual pre-run action answered done is struck.
  *Stop here* leaves the run stopped and resumable, with nothing registered for its close-out.
- **At exit 0** the session runs `slice_cost.py` and `close_slice.py`, renders the report with
  the slice in two lines and the step, commits, moves the card to delivered, and registers
  `close-out.md` with the record, the plan and `verification.json` attached. Its continuation
  carries out close-out.md § The continuation and moves the card to done. A report with no ask
  goes straight to that end.

What has to be read goes to a sub-agent, run in the foreground with `run_in_background: false`,
so the session stays small and its turn never ends on a background task. `pilot.md` now says
so, for both stages. It also says that a brief without a ticket is noted in the document whose
answers would file a card, which for the run is the close-out.

The close-out skill is deleted. Each of its rules has the home the P-111 plan's §5.1 gives it,
in the driver, `agents/wrap-up.md` or close-out.md § The continuation. The close-out card and
its mark are gone with it: `project-contract.md` says the continuation moves the card to done.
`run-loop.md`, `runner-state.md`, `agent-dispatch.md` and `spec-tree.md` no longer speak of a
close-out session or a close-out card. Pilot's server is not promoted to the roles, and the
wrap-up's left-out event no longer points at a close-out session.

## 2026-10-30 — What the operator reads is written under one skill, `/dev:writing`, every rule with its finding (v0.10.7)

The writing skill, P-111's A7 (the plan's §5.7).

**One skill for the words.** `/dev:writing` says how a close-out entry, a plan question, a
review's finding, a requirements ask, a card request, a proposal and the line of a triage
message are written. What is read, in what order: the first lines carry the ruling, what must not
be missed opens the ask, nothing is restated. The shape: one point to a paragraph and three to a
list, code only where it is what is ruled on, self-contained for a cold reader. What is asked:
only what the operator could rule the other way, every ask with its recommendation and only
live alternatives, an entry that takes a position, a settled item in one sentence, a card
request as a line and a card, a batch as one line per item. What it rests on: a premise as a
claim with its class, a problem priced. And a question back answered in prose, not re-asked.
Fifteen rules, each ending with the findings it rests on in
`docs/research/operator-reading-synthesis-2026-10-30.md`; a rule no finding supports is not in
it, and a rule changes on a read, never on taste (the operator, 2026-10-30: the research leads,
and rich prose is a must).

**Every writer loads it, and no prose rule stands twice.** The code-writer, code-reviewer,
doc-writer, plan-writer, plan-reviewer, test-agent, wrap-up, refinement-writer and arch-design
point at it for what they write for the operator, as do `plan-slice`, `triage`, `inbox`,
`close-out` and `refinement.md`; each keeps its own mechanics and loses its copy of the rules.
`close-out.md`'s "Entry rules" section is gone: its prose went into the skill, the grade into
§ The labels, and the store's own rules — the provenance class, one entry per thing, in doubt add
it — into a short § Writing an entry that points at the skill. `/dev:document-format`'s "An ask"
section is gone with it: the format skill is the grammar and the writing skill the words, and
neither restates the other. What that section carried with no finding behind it — the lead per
kind of ask, the tool that exists already, the handbook's preferences applied — is the host's
standing instruction and the brief `pilot.md` describes, which the plugin does not restate.
`pilot.md` names the skill beside the format, and `docs/AUTHORING.md` carries the rule that
keeps it the one home.

## 2026-10-30 — Preflight's failure is data, its stale-plugin line is gone, and a `--plugin-dir` run passes the version guard (v0.10.6)

Preflight's side of a stage that renders every ask as a document, P-111's A6.

**A failure is data.** Every check now stops with four parts: the `check`, by its name in
`preflight.md`'s Profiles table; the `fact` it found; the `fix` that makes it pass; and the
`output` a command it ran gave. Without a flag, they read as one message on stderr, the fact
first, so a new repo still self-onboards from it. With `--json`, stdout carries one object and
stderr nothing, pass or fail, with the notes a pass makes (the guard's removal, a repo planning
passed over, a red setup under a green build) as entries of `notes`. A stage renders a failure
into an `action` document. The checks themselves and the exit codes are unchanged.

**The stale-plugin line is gone.** Preflight no longer compares the session's plugin copy with the
installed one or names the installed loop to launch: a session Pilot starts loads the plugin as
installed. `/dev:plan-slice` and `/dev:run-slice` no longer read that line.

**A `--plugin-dir` run passes the version guard.** A loop that runs from outside
`~/.claude/plugins/` runs from a checkout, such as a branch a session was given with
`--plugin-dir`. A `kc session` takes no plugin directory, so its agents load the installed plugin
whatever the loop runs. For such a loop the version difference is the run's premise, not a stale
copy: neither loop bails `plugin_version` for it, and the log says so once, naming both versions.
A loop run from an installed copy still bails as before. That is how the rehearsal (decision 10)
runs the branch.

## 2026-10-30 — The plan loop puts its questions and findings as documents, runs detached, and always runs the fix pass (v0.10.5)

The plan loop's side of a stage that waits inside its turn, P-111's A5.

**The planners hand back JSON.** A plan-writer with `questions` writes `plan_questions_rN.json`,
and a review that does not `go` writes `plan_review_rN.json` beside its prose review, each shaped
by the agent's hand-back section. The loop checks a hand-back as `asks.py` will render it. One
with faults goes back once to the session that wrote it, with the faults, and then the loop
bails `protocol_failure`.

**Every exit 4 leaves a document.** The loop renders the hand-back into the slice's
`asks/<n>-plan-questions.md` or `asks/<n>-plan-review.md` through `asks.py` and exits 4. The path
is printed on stdout and kept in `plan_state.json`'s `exit`, for the stage to register:
- A question with options becomes a decision with its recommendation, and one without them a
  question.
- A blocking finding becomes a decision on the reviewer's disposition, its `proposal`.
- An operator-decidable finding becomes a decision on its options, with no winner unless the
  reviewer has grounds, or a question.
- An advisory note stays in the prose review.

The loop commits none of it: the session commits what it registers. `run --step <id>` gives the
plan task from Pilot's brief, which `plan_state.json` keeps and every document carries.

**The fix pass always runs.** `--fixes-applied` is gone. After a ruled review the rerun
dispatches the one writer fix pass, and nobody reads the plan after the loop to catch a skipped
fix.

**`run --detach` and `wait`, as the run loop has them.** The plan loop now records every exit in
`plan_state.json`'s `exit`, with an exit 4's `reason` and `document`, a bail's `reason` and a
halt's stop. `plan_loop.py wait` waits on it in the foreground and answers the run loop's
signal. Both loops share `wait_on_driver`, `run_detached` and `render_asks_document`, which
`run_loop.py` now exposes. `plan-loop.md` no longer says a refused exit-0 seed exits 4: it is
logged and left out, as the code does.

The plan-slice skill still runs the loop backgrounded and reads the old exits until its rewrite
(B2).

## 2026-10-30 — The run loop puts every operator question as a document, checks what it needs before it starts, and waits in the foreground (v0.10.4)

A stage now waits on its run inside its turn, because Pilot ends a work item at a turn's end.
The run loop's side of that is P-111's A4.

**Every exit 4 leaves a document.** Before it exits, the driver renders the question into the
slice's `asks/<n>-<slug>.md` through `asks.py`, and `bailout.json` names it as `document` for the
stage to register. A writer's question becomes a decision when its verdict gives `options`, with
the `recommend` it gives; `code-writer` and `doc-writer` now say when to give them. Otherwise it
is a question. Options that `asks.py` refuses are said in the body, never dropped. A plan
problem and an exhausted follow-up generation become decisions with the driver's proposal. A
missing tool container or service becomes an `action`. A document that cannot be written is
logged, and the stop stands. `run --step <id>` gives the plan task from Pilot's brief, which
`state.json` keeps and every document carries, the close-out included.

**The actions owed before a run carry checks (AIWF-88).** An action's `--check` is now a fact in
a fixed vocabulary, in the new `checks.py`: `env <NAME>`, `file <repo>:<path>`, `origin <repo>
<branch>:<path> contains <text>`, `slice <NNN> completed`, or `manual`. `--check` may be
repeated, and the checks are kept joined by `; `. A commit or an environment id is refused,
because slice 018's commit was rebased on push, and slice 007 named the wrong pod. An action
headed `Before /dev:run-slice:` must carry a check. At startup the run loop evaluates the checks:
- If they hold, the driver strikes the action.
- If one fails, the action stays open even when struck, which is slice 007's case.
- An action with `manual` or no check counts as done once a person strikes it.

Any open action stops the run with an `action` document. Once every action is met, the ids go
into `prerun_held` and are never evaluated again. The design's D1 to D5 are built as recommended.

**`wait` is a signal.** It waits in the foreground, 540 s by default, within the Bash tool's ten
minutes, and prints only what the session acts on:
- `running` and the wait to re-arm
- `ended: exit <n>` with the reason, the `document:` and the `bailout:` file
- `gone` and the relaunch

The log digest, the narration and `--from` are gone.

**The driver removes its scratch clones.** At the run's end, the driver removes a `github:`
Target's clone when its tree is clean, it holds no stash and every commit on its branches is on
a remote. It notes this under the clone's event, or notes what it found and leaves the clone.
The close-out session did this before.

## 2026-10-30 — Both loops stop at Pilot's halt file and exit 7; the plan loop gets `stop` (v0.10.3)

Pilot writes `/work/.quota-limit-halt-requested` while a usage halt or the project's pause holds.
Until now a loop ran on through it, and the session limit it hit was waited out in one sleep of
up to twelve hours. Now both loops look for the file at their safe points, where nothing is in
flight, and exit 7, `halted`, with their state current. The nudge after the halt lifts resumes
them.

- **The run loop** looks at each iteration of the phase loop, at every dispatch, at every consult
  and before every push. It also looks at every poll of the devlock wait, and every minute of the
  session-limit sleep, which ends early. A dispatch looks once the round's number is drawn and
  its in-flight record written. The resume then dispatches that round fresh under the same
  number, as after an interrupt at that point. A consult looks before its number is drawn.
- **On a halt** the run releases the devlock, records the stop in `state.json`'s new `halts` and
  exits 7, leaving `run_phase` where `--resume` re-enters. It writes no `bailout.json` and nothing
  for the close-out report. `wait` reports where the run stopped.
- **The halt passes the wrap-up's leave-out**, as an interrupt does. A resume into that stage
  starts it over.
- **The plan loop** looks before each pass, before the round is drawn, so the rerun takes the
  next pass under the round it would have had. It gets `plan_loop.py stop`, the run loop's
  SIGINT-and-wait, now shared as `stop_driver`.
- **At the start**, either loop refuses with exit 7 and records nothing, so the start after it is
  the same command.

The P-111 plan's §5.5, item A3. The contract is `run-loop.md` § Protocol invariants, with
`runner-state.md` and `plan-loop.md` for the codes.

## 2026-10-30 — The close-out report is rendered once, as the document Pilot reads, and its answers read back (v0.10.2)

`close_out.py` now sits on `asks.py`, as the P-111 plan's §5.1 sets out (item A2). At the run's
end the store renders into two files. `close-out.md` is the document Pilot reads: one ask per
entry that comes to the operator, is a card request, or waits for a wrap-up that never reached
it. `close-out-record.md` is the record attached to it: the rulings, what the table closed, the
run's events and every strike. `absorb` reads Pilot's answers back into the store, where the
run's continuation carries them out.

- **The fields.** A decision carries its options and the one it recommends, in place of a
  proposal. An action may carry a check and options, the answers it asks for. Any entry may
  carry `due`, what it must land before: the phase's merge, the test phase, the push or the
  report's close. The run loop's hand-offs to the completion consult read `due` now, where they
  matched prose such as "before the push". The tool refuses an improvement whose headline is a
  question: that is a decision, with options.
- **The write model.** The store is open to every author until the render, and nothing renders
  on a write. `amend` corrects any live entry. Removed: the take-backs (`unnote`, `unstrike`,
  `unpropose`, `unmark`, `unrule`), `held`, `import` and the old Markdown parser, the
  `Disposition:` read-back, `rule --words`, `close --words`, the report's hash, `--overwrite`
  and the run loop's `report_edited` stop. The wrap-up's marks are `propose --card`,
  `propose --word` and `note --left`.
- **The routes.** An entry for a slice not created yet comes to the operator, proposed to be
  held for that slice, for Pilot to defer. The wrap-up's work list now names every entry that
  comes to the operator, as `vet`. The wrap-up checks the claim still holds, gives a proposal
  where there is none, and makes sure the proposal has a vehicle after the run.
- **The rules of the close-out skill** move to their homes. The continuation's rules go to
  `docs/close-out.md` § The continuation, the vetting to `agents/wrap-up.md`, and the driver's
  two to § Lifecycle. The skill itself goes with run-slice's rewrite.

Every one of the 68 close-out stores in six spec repos renders as a document that PilotApp's
own `pilot_dsl` parses and validates without a fault: 1,044 blocks, with the strikes and rulings
cleared so that every entry is asked. Each answered copy, written with `pilot_dsl`'s writer,
absorbs back into rulings.

## 2026-10-30 — One store for every ask, rendered as the document Pilot reads and read back from its answers (v0.10.1)

`plugins/dev/tools/asks.py` is the module the P-111 plan's §4 names. A stage's asks are entries in
a store, `asks/<n>-<slug>.json` under the slice folder. The tool renders the store as the
document beside it, and `absorb` reads the answer lines Pilot writes back into that document.
Nothing uses it yet: the loops, `close_out.py` and the skills move onto it in the items that
follow.

- **The store.** An entry's kind is its block's: a decision with options or a proposal, a
  question, an action. `append` refuses an entry that lacks what its kind carries, naming every
  fault. An action's `due` stays in the store for the driver, because no block takes it.
- **The render.** It writes the format skill's grammar. Values are quoted where YAML would
  misread them, and a value of several lines becomes a literal block. The render refuses what
  Pilot would refuse, and a heading or a block in the prose. It never writes over a document
  that already carries answers.
- **The read-back.** It reads only the answer lines, with a parser of the subset Pilot's
  record writes. It refuses a document whose blocks are not the store's asks.

The suite pins the render against the skill's own example, which it reproduces byte for byte,
and against the skill's quoting rules. It pins the read-back against answer lines captured from
PilotApp's `pilot_dsl` writer. A run against `pilot_dsl` itself read 238 rendered blocks back as
stored, with no fault. It also read every answer Pilot's writer wrote, including Done with the
recommendations and Undo, exactly as Pilot reads them.

## 2026-10-30 — A stage of the workflow as a Pilot work item, on one page (v0.10.0)

The first commit of the 0.10 line, the `dev` plugin re-envisioned for Pilot running it (P-111,
`docs/research/pilot-redesign-plan-2026-10-30.md`), built on the branch `pilot-redesign` until
the cutover. Nothing runs differently yet: the skills are brought to the page later on the
branch.

`plugins/dev/docs/pilot.md` is the contract every stage skill follows when Pilot runs it as a
work item. It covers the brief whose first line is the stage's command, the four ways a turn
opens, the documents rendered by `asks.py` and registered, the continuation and its three fixed
readings, the clarification answered by a sub-agent, the nudge, the halt file, the cards
parented to the brief's ticket, and the fallback without Pilot. `docs/AUTHORING.md` gains the
rules for writing a stage skill, pointing at the page.

The page follows Pilot as built where the plan's §3 left it open. Pilot takes a turn's `result`
as the work item's end, and its tools refuse a session between turns. So a stage never ends its
turn to wait for a loop of its own, and waits on it inside the turn. A registered file's folder
does not move while the document is open, since the write-back writes to the registered path.

## 2026-10-27 — Triage aims a slice at about ten to twelve phases, with fourteen as the ceiling (v0.9.147)

Step 6 of `/dev:triage` aimed a group at about seven phases, with ten as the ceiling. Seven came
from a measurement of the per-slice overhead taken on Opus 5.1 (0.9.37). A re-measurement on
81 Opus 5.5 slices found no sweet spot at seven. The cost per 100 changed lines falls from $2.22
at 5–7 phases to $1.60 at 8–10 and $1.27 at 11–14. At a matched phase size, a 12–14-phase slice
costs 6–13 % less per phase than a 7-phase one. Of the costs measured, only the wrap-up rises
with slice size, and only a little.

Step 6 now aims at about ten to twelve phases and sets the ceiling at fourteen, the largest size
measured. The residual sweep's generator sizes a sweep like a slice, so it now refuses more than
fourteen phases instead of ten (`sweep_slice.py`'s `MAX_PHASES`, `residual-sweep.md`). The
evidence is in `docs/research/phase-count-read-2026-10-27.md`. AIWF-113.

## 2026-10-27 — Every role is told it is a headless session, not a sub-agent (v0.9.146)

A code-writer the run loop dispatched backgrounded a 4-minute gate and could not tell how to wait
for it (PilotApp, 2026-10-23). The managed CLAUDE.md gives two rules. A session waits on
backgrounded work by ending its turn. A sub-agent waits in the foreground, because its ended
turn is its report. A role the driver "dispatches" matches both descriptions, so it hand-built
a waiter.

`run_kc_session` now opens the first prompt of every fresh session, in both loops, with
`HEADLESS_WAIT_LINE`. The line says the role runs as a headless session of its own, so a command
it backgrounds re-invokes it. It runs a gate in the foreground under `timeout(1)` when the gate
fits the Bash tool's 10-minute cap, backgrounds only what can outrun that, and waits by ending
its turn, never by polling or a waiter it builds. A resumed session's prompt (a nudge, a
reattach) is sent as given, because the line is already in its history. agent-dispatch.md says
so. The operator took the line and left the proposal's KubeCoder managed-CLAUDE.md line for
later ("let's start with the added line"). AIWF-102.

## 2026-10-27 — The phase gate lints what it tests (v0.9.145)

The run loop's phase gate ran only `kc project test` for each project it gated, Playwright for a
frontend. So a frontend's `pnpm check` (eslint, `tsc -b`, knip) was not in it. Plans said "tsc
is green at this phase's gate", and the code reviewer's dispatch said the gate ran GREEN and was
not to be re-run. So a reviewer ran lint by hand, or static errors waited for the loop-tail
sweep (PilotApp slices 008 P10 and 020 P9, whose gate logs show only the Playwright run).

Beside each `kc project test` it runs, the gate now runs the same project's `kc project lint`,
into the same log. That covers the Target and every touched component. `Target: root` takes
root's two steps, decided apart from the test's. A whole-repo sibling, and a spec repo that
carries a manifest, run a bare lint after their test. A red lint is the gate's red and a fix
round. A lint that ran nothing is skipped: it neither reds the gate nor makes a gate green whose
tests ran nothing. An `accept` ruling on a component's lint, which is how a repo whose
environment cannot run that lint already gets past the sweep, keeps the lint from running at
the phase gate. It is recorded `accepted` and entered once in the report, and an `accept` still
never covers tests there. `gate_spec.json` carries the lint commands, so the writer's `gate`
wrapper runs them and the AIWF-93 reuse holds.

`gate_projects` gives each entry a `lint` slot, and a whole-repo Target now records its one
entry. The reviewer's green paragraph says the lint is clean only where a lint ran green, and
it names a lint an `accept` ruling kept from running. The fix round's prompt, the gate hint and
the reuse hint no longer speak of tests alone. run-loop.md, runner-state.md and the
code-reviewer's definition say so. AIWF-105.

## 2026-10-26 — Reviewers and consults may relabel, and a note on a closed entry comes back to the wrap-up (v0.9.144)

In PilotApp slice 008, a P15 reviewer found that B16's labels were wrong. Its impact was `none`,
so the table had closed it. The reviewer's dispatch offered `append`, `note`, `strike`, `unnote`
and `unstrike`, but not `relabel`, which the tool has. Its note left the entry routed by the old
labels, so `worklist` never showed it to the wrap-up. The reviewer worked around it with a
near-duplicate entry.

`dispatch_line` takes `relabel=True`, which offers `relabel` with its arguments and says the
tool routes an entry from its labels, never from a note. The code-reviewer's dispatches (first
round and delta) and every consult's carry it. The other dispatches render as before. And an
entry the table closed now comes back on the wrap-up's worklist as `recheck` when someone other
than the wrap-up has noted it since its labels last changed. A relabel settles the notes before
it, and the tool's own history notes don't count. `check` keeps precedence on a closed entry that
breaks a flow. The wrap-up's definition gives `recheck` its row, and it signs every write `--by
wrap-up`, which is how the tool tells its notes apart. close-out.md and run-loop.md say so.
AIWF-106.

## 2026-10-26 — A completion consult's `complete` stands, and its residue commit is swept once (v0.9.143)

In PilotApp slice 008, consult 2 answered `complete` after committing a one-line CSS comment
fix, as the residue rider tells it to. The driver was killed in the re-sweep that followed. The
resume re-entered the consult stage, ran a full nine-minute sweep, and dispatched a third consult
on the same plan, which reached the same `complete`. Where the project ran no test phase, the
residue commit was not swept at all: `_test_phase_under_lock` sweeps only where there is a test
phase, so the driver pushed the commit unswept. The doc gate, which runs in the primary repo
alone, was the first to see it, after the push.

The driver now records a `complete` in `state.json` (`consult_complete`) before anything else
runs. A resume that finds it, with the plan's phase ids unchanged, dispatches no consult. Where
the consult's session moved a swept HEAD, the driver sweeps again before the test phase or,
with none, before its push and the doc phase. Green, or nothing ran, goes straight on with no
new consult. Red goes to a fresh completion consult handed the red, the path a red loop-tail
sweep takes; before, that red went to the test agent. No generation is spent either way, so
that consult's bar is the one before it. A phase appended since, by a consult, the test phase or
the operator, drops the record. run-loop.md and runner-state.md say so. AIWF-107.

## 2026-10-26 — `close_out.py unrule` takes back words recorded wrong, and `render -h` says what it reads back (v0.9.142)

`close_out.py` had `unnote`, `unstrike`, `unmark` and `unpropose`, but nothing took back words
recorded with `rule --words` or `--did` while they were still uncommitted. `--replace` kept the
wrong words as a "ruled earlier" note. A PilotAppSpecs session hand-edited `close-out.json`
instead, and the next `render` undid the edit without warning: it read close-out.md's
`Disposition:` lines back into the store and added spurious "ruled earlier" notes. The repair
took four steps.

`unrule <slice> <id>` withdraws the ruling while HEAD's store does not hold it, and leaves no
note. Words a `--replace` put in place give back the ones its note kept, and the note goes.
Other words give back the committed ones, or none. A strike the `--did` made goes with it. It
takes no `--by`, because `rule` records none. It is refused on a committed ruling, on the words
of the report's `close`, and on a `Disposition:` line the same write's read-back just took,
which is the operator's. `rule`'s refusal of an entry that holds words now names `unrule`. Every
verb's `-h` now prints its line, and `render`'s says it reads the Disposition lines back into
the store, undoing a hand edit of `close-out.json` they contradict. close-out.md,
close-out-template.md and the close-out skill say the same. AIWF-108.

## 2026-10-26 — The refinement writer runs on Opus at xhigh (v0.9.141)

The `refinement-writer` pinned `model: fable`, the one role outside Opus and the always-Sonnet
three. It now pins `model: opus` and `effort: xhigh`, the uniform setting of every Opus role. It
keeps its own pin because it is a sub-agent of the interactive plan-slice session, which runs
whatever model the operator chose. agent-dispatch.md and refinement.md say so, and the repo's
settled ruling is now "no Fable for any role". AIWF-112.

## 2026-10-26 — The consult fixes residue already in the report, and a flaky old test owes its fix (v0.9.140)

The completion consult's prompt said mechanical residue is fixed in the session, neither reported
nor appended. It was silent on two cases a consult met in PilotApp slice 020 and settled on its
own judgement. The first was residue a reviewer had already entered in the close-out, which the
table routes to the wrap-up to fix. The second was a flaky RED row from a test older than the
slice, which the plan never names.

The prompt now settles both. Mechanical residue that is already an entry is fixed in the session
like any other, and its entry struck as resolved by the consult's commit. The red stance says a
test older than the slice, which no phase names, is no exception: a flaky RED row from it owes the
phase that fixes the test. run-loop.md says the same. AIWF-111.

## 2026-10-26 — A phase's merge base is re-taken at every read, so a writer's rebase moves its range (v0.9.139)

The driver took a phase's merge base once, when it entered the phase, and re-took it only after
a rebase it made itself. A writer that rebased the branch onto a moved base inside its round left
the driver on the old one, and `{merge_base}..HEAD` then carried the base's commits as the
phase's. In PilotApp slice 020, P3's writer rebased onto `main`'s 9fab4cb as the operator's ruling
on its question asked. The range from before the rebase took in main's commit, which touched the
frontend, so the gate pulled in the frontend suite, red on specs P6 was planned to fix. The writer
handed back blocked. When the base's suites are green, which is the ordinary case, nothing shows:
the review reads the base's commits as the phase's work, and so do the spec check and the
`landed` record that later phases' digests and the doc phase's diffs read.

The driver now runs `git merge-base <base> <branch>` again at every read. That covers each
code-writer dispatch's gate spec and gate hint, each pass of the gate loop and the review loop,
and the merge's `landed` record, which is taken before the merge into the base. When the merge
base moves, the log says so. The gate spec carries the base branch, not a sha. The `gate` wrapper
takes the merge base itself when its run begins, both for the touched components and for a
spec-repo phase's spec check, so a rebase earlier in the round is the range the writer gates.
Each review records the merge base it read as `reviewed_base`. When that base has moved by the
next round, the round reads the whole range and not the fix range, because the fix range would
carry the base's commits too. A phase begun on an older plugin has no `reviewed_base` and keeps
the fix range. A writer's rebase after a review or a green gate still bails `lost_work`, as before:
the record's commits are gone from the branch. AIWF-104.

## 2026-10-26 — The format of a document Pilot reads is a skill, /dev:document-format (v0.9.138)

Pilot is the project manager PilotApp builds. It puts the documents its work items register to
the operator, and its brain writes items and answer lines in its store. Both are Markdown, and
Pilot's record reads their front matter and their fenced decision, question and action blocks. A
text that breaks the grammar is refused at `register_document` or held at the save. No skill said
how such a document is written. The grammar was PilotApp's `docs/block-dsl.md`, which a session
in another environment does not have.

`/dev:document-format` is that skill. It gives the front matter, the blocks and their answer
lines, the faults, and what a person's answer freezes. It says how an ask is written: the lead
first, the shape the operator asked for, and one ask to a heading section in a document of more
than one, so that Pilot can collapse a settled one to its heading. It names `reference.json` for
every closed list and lists no value, so the skill and the record cannot drift. Its examples parse
clean under Pilot's own reader. The skill is in the plugin and not in Pilot's store because a work
item runs in its own project's environment, where it sees the plugin but not the store (PilotApp
D051). It is the plugin's first Pilot-specific content: Pilot's standard becomes the plugin's own
when the workflow is reworked to it (PilotApp D057). Until then its `description` limits it to
documents Pilot reads, so sessions in other projects never load it. Nothing in the loops changes.
PilotApp slice 021 (P-65).

## 2026-10-25 — Planning knows a phase's gate runs every component its diff touches (v0.9.137)

Since 0.9.125 (AIWF-91) a phase's gate has also run `kc project test` for every component its
diff touches, but only run-loop.md said so. PilotApp slice 020 was planned the old way: "Each
phase is gated on its own Target; the frontend is green again from P6 and P9". Its P3 was a
backend phase. It regenerated the committed OpenAPI cache under `frontend/`, so the frontend
suite was pulled into its gate. That suite went red on specs P6 was planned to fix, and the run
paused on an operator question. PilotApp fixed its side by moving the cache into `backend/`.

The plan-writer is now told that a phase's gate runs every component its committed files touch,
generated and cached files included. So the first phase whose diff reaches a consumer after a
wire change is the one that adapts it. Where all that reaches across is a generated or cached
file kept in another component's directory, the writer prefers moving that file into the
component that generates it, as a phase of its own or inside the phase that would otherwise
reach across. The plan-reviewer flags as blocking an ordering note or a phase that expects a
suite the phase touches to stay red until a later phase. The plan loop's reviewer charter
carries the same check, and plan-template.md's "one gate run" now points at the rule. Nothing
in the driver changes. AIWF-103.

## 2026-10-24 — Every spec-repo phase is gated by the plugin's spec check (v0.9.136)

A spec repo had no manifest, script or CI. So a phase targeting it had no deterministic gate: its
writer wrote a throwaway check, and the driver's re-run had nothing to run (AnsibleSpecs,
2026-10-10). The plugin now ships `tools/spec_check.py --base <rev> [<repo>]`. It checks what
changed since the base, committed, staged, unstaged and untracked alike, and lists each problem
as `path:line: what`: whitespace errors and leftover conflict markers on added lines (`git diff
--check`), ragged Markdown tables, unclosed code fences, and JSON that does not parse. Problems
that predate the change in a file the phase touched are not its red: a table is checked only
when one of its lines changed, and a fence or a JSON file only when it was sound at the base.

Every phase whose Target is the spec repo is gated by `python3 <tools>/spec_check.py --base
<merge-base> <the phase's worktree>`. The merge-base is the one the review reads. The gate then
runs `kc project test` there when the spec repo carries a manifest of its own, which is where a
project's own spec-repo rules (AnsibleSpecs' ruling ids) go. Either command red is the gate's
red. The writer's gate wrapper runs the same commands, so 0.9.127's reuse holds. The dispatch
names the check in place of "gate per that repo's own conventions", and the reviewer is told the
check proves the shape of what changed and nothing of what it says. `gate_spec.json` gains
`check`, and `gate_projects` lists `spec_check` first. The operator ruled the check is the
plugin's (2026-10-24), so there is nothing to copy into each spec repo. The wrap-up's and the doc
phase's commits in the spec repo stay ungated, because neither cuts a branch there. AIWF-68.

## 2026-10-24 — A close-out entry can be for a slice triage has not created; it is held, and /dev:triage carries it in (v0.9.135)

`close_out.py append --for 011` refused a slice that a project's plan names but triage has not
created, because it has no folder: "no other slice still to run has that number". The author
dropped `--for`, and nothing carried the entry into 011's `slice.md` when 011 was filed. This
happened twice in PilotApp: a planner's ruling for 011, and a code reviewer's entry for row 020.

Now a `for` naming a number no folder under `slices/` holds, at any stage, is taken as a slice
not created yet, zero-padded to the width the spec repo's folders use. `relabel` and `amend` take
it the same way. Such an entry routes to a new report section, **Held for a later slice**
(count `held`), and waits for nobody in its report: `close` leaves it live and the report
closes over it. When triage creates the slice, `close_out.py held <spec-repo> --for <N>` lists
what every report under `slices/` holds for it. `close_out.py fold` appends each entry to the new
`slice.md`, `fold` and `strike` work on a closed report, and the triage skill (step 7) gives each
a line on the numbered requirements and strikes it in its own report after the commit. Once the
folder exists, the entry routes as an ordinary fold. Refused as before: the slice being run, and
a number whose folder has left `slices/` and `slices/backlog/`.

The operator ruled the rule (2026-10-24): any unused number is accepted, because `close_out.py`
cannot read a project's plan. A mistyped number waits unseen, listed only by `held`. The counts
line gains `held`. `route()` and `table_route()` take a stage map (`slice_stages`) in place of
`slices_to_run()`. AIWF-96.

## 2026-10-24 — The loop-tail gate sweep keeps what a red test row left, and reruns it once to mark it reproduced or flaky (v0.9.134)

A red sweep row gave the consult too little to judge it. The row said only kc's summary line.
Two suites writing one `test_results.md` at the repo root left only the second's cause: an
ElectronicsInventory sweep lost the backend's `S3 storage is not reachable`. A consult's own
rerun deleted Playwright's `test-results/`, and with it the logs that showed the cause (PilotApp
slice 010, about 30 runs to rebuild it). And nothing said whether the red reproduced: a phase was
appended for an apparent flake that was a real bug in the template's test setup.

Now, right after each component's test command, the driver copies the `test_results.md` that run
wrote into `sweeps/r<N>/` as `<Repo>_<component>_test_results.md`. It looks in the component's
directory first, then the repo root, and takes only a file the command changed. On a red run it
also copies the files that run wrote into the component's `test-results/`, smallest first under
a 50 MB cap, into a folder that ignores itself, so videos and traces never reach the spec repo.
Then it reruns the same `kc project test --project <c>` once, into `…_test_rerun.log`, and keeps
that run's files the same way. The row stays red and is marked `RED (reproduced)` or `RED
(flaky: passed on re-run)`. A flaky row is still reported and still the consult's to judge.

The operator ruled the whole-component rerun (2026-10-24): `kc project test` takes no extra
arguments and the plugin never reads a manifest, so `pytest --lf` and `playwright
--last-failed` are out of reach. A rerun that times out is recorded as its outcome, not a bail.
Lint, build and waived rows are not rerun. The red rows in the consult's and the test phase's
sweep block list the rerun log and the copies, under one shared note. Rows gain `artifacts` and,
when red, `rerun` (`runner-state.md`), and rows recorded before this render as before. AIWF-94.

## 2026-10-24 — A wrap-up mark that hands an edit reserved for the operator's word to them: close_out.py request-word (v0.9.133)

The table sends every prose entry to the wrap-up to fix (row 6), even one a project's rule
makes only on the operator's word. PilotApp slice 010's P3 is an example: a design-record
correction that the project's D015 reserves for the operator's word. The wrap-up may not give
that word, and none of its marks fit. A strike bypasses the word. A card request misstates a
one-line correction. A `leave` closes the entry, so the ask never reaches the operator.
`close_out.py request-word <close-out.md> <id> --by --text` is a fourth mark (outcome `word`).
Its text is the exact edit and the rule that reserves it, and it becomes the entry's proposal.
The entry comes to the operator under Comes to you whatever the table's route, so their assent
is the ruling the close-out session makes the edit on. The wrap-up makes no edit itself.
`unmark` takes it back like the other marks, and `unpropose` refuses its proposal. One `MARKS`
table in `close_out.py` now names each outcome's verb and words. The wrap-up's verdict gains a
`words` list, which the driver copies onto the history row with the others. Changed:
`agents/wrap-up.md` (the mark, the rule it is the one exception to, the verdict),
`docs/close-out.md` § The wrap-up and § The routes, `close-out-template.md` (§ The verbs, the
section table, and the store's `wrap_up` and `proposed` keys, which 0.9.132 had left
undocumented), and `/dev:close-out` step 3. AIWF-99.

## 2026-10-24 — The wrap-up takes back its own uncommitted mark or proposal: close_out.py unmark and unpropose (v0.9.132)

`unnote` refused an uncommitted `leave`, because a mark is not a note. So a wrap-up that got a
mark wrong could only add a second one, and the report carried both versions (PilotApp slice
006's wrap-up, twice). Two new verbs carry `amend`'s guard: only on the writer's own `--by`, and
only while `HEAD`'s store does not hold the write.
- `close_out.py unmark <close-out.md> <id> --by` withdraws the wrap-up's mark (a `leave` or a
  card request). The mark it replaced comes back, and a card request's proposal gives way to the
  proposal before it, or none.
- `close_out.py unpropose <close-out.md> <id> --by` withdraws a proposal `propose` set, and the
  one it replaced comes back. It refuses the appender's own proposal, which `amend` corrects,
  and a card request's, which goes with its mark.

Neither leaves a note: a write and its withdrawal leave the store and the report as they were.
To make that exact, the store now records what each write replaced. A mark carries `prior` (the
mark before it) and `set_proposal`. An entry whose proposal `propose` or `request-card` set
carries `proposed` (who, when, which verb, the proposal replaced, the record before). A store
written before this has neither: `unmark` drops such a mark and says what it could not restore.
When `amend` changes an entry's proposal, the `proposed` record goes, because the proposal is the
appender's again. The wrap-up's dispatch names both verbs, and its brief says to take a wrong mark
back rather than mark twice. Also: 0.9.131's entry quoted the fold line inside backticks it
contains. AIWF-95.

## 2026-10-24 — close_out.py fold appends an entry verbatim to a later slice's slice.md and stages it (v0.9.131)

The wrap-up's `fold` row said to append the entry verbatim as an ask to the named slice's
`slice.md`, but `close_out.py` had no verb for it. Each wrap-up found the target path, copied the
house format from earlier folds and piped `close_out.py show` through sed (PilotAppSpecs slice
005's wrap-up built the append by hand four times). `close_out.py fold <close-out.md> <id>
[--into <slice>]` now appends the entry in that established format and stages the file: a line
naming the slice, the entry and the report ("Slice NNN's close-out, entry X, verbatim
(`close_out.py show`, <date>; report `<path>`):"), then `show`'s output quoted. It prints the
strike to run once the wrap-up has committed. The target is the entry's `for`, or `--into` for
the close-out session executing an operator's "fold into 009". It has to be a slice still to run
and unplanned. A planned or running one is refused, since its run never reads `slice.md` again.
So are the report's own slice, a struck entry and a fold the target already holds; the match
finds a fold made before the report moved to `completed/`. `fold` writes neither the store nor
the report. The wrap-up's dispatch names it, and `agents/wrap-up.md`, `docs/close-out.md`,
`close-out-template.md` § The verbs and `/dev:close-out` step 7 use it. AIWF-97.

## 2026-10-24 — A project's doc plan that gives a kind of doc work to the doc phase wins over "a doc task is a phase" (v0.9.130)

`plan-template.md` said that a requirement which is a doc change, such as a decision to close,
is a phase with its own Target, and the plan review flagged a plan that handed it to the doc
phase. A project's slice-doc-plan can give a kind of doc work to the doc phase instead: PilotApp's
records every decision ruled in a slice as a row of its decision log. Slice 008's planning
followed that doc plan and expected the review to flag it. Now the doc plan wins for the kinds of
doc work it names, and no others. The ruling that sends such work to the doc phase cites the doc
plan's line, the work earns no criterion (the test phase runs before the doc phase), and the plan
review does not flag it. It does check that the doc plan gives the doc phase that kind of work.
Changed: `plan-template.md`, `agents/plan-writer.md`, `agents/plan-reviewer.md` items 1 and 5,
`run-loop.md` § the doc phase, and the CLAUDE.md settled ruling on the doc phase. AIWF-101.

## 2026-10-24 — /dev:plan-slice reads the tracker for cards routed to the slice after triage (v0.9.129)

`/dev:plan-slice` read only the slice folder for its asks, so a card the inbox routed to a
slice's planning through the tracker never reached the refinement. In PilotApp, P-23 and P-24
were Accepted with an inbox comment saying they were decided with slice 008, its first
refinement missed them, and the plan loop ran again. Step 1 now also reads the open cards that
link to the slice's card or mention it, by id or by the slice's number, as the host convention
queries them. Each is input as `slice.md` is: its ask comes into the refinement in its card's
words, and its claims are unverified input for the premise check like the slice's own. A card
the plan carries is closed as the convention closes an absorbed task. One the operator rules out
of the slice stays open, with a comment that says so. AIWF-100.

## 2026-10-24 — The close-out session checks each proposal's vehicle, and replaces one that names a shipped slice (v0.9.128)

A close-out entry raised mid-run can propose "fold into <slice>" for the report's own slice, or
for one that has shipped by the time the close-out runs (PilotApp slice 005's D2 said "fold into
005"). The operator's assent executes the proposal as worded, and such a proposal cannot be
carried out. `/dev:close-out` step 4 now checks every proposal's vehicle as it checks the
entry's claim. Where a proposal names a slice that is no longer to run, the session proposes a
replacement with the reason before presenting the report: usually `fix now`, `card` where the
work is more than a fix, or a slice still to run where one fits. `propose` keeps the old
proposal as a note. AIWF-98.

## 2026-10-24 — The phase gate takes the writer's own green run when the tree has not changed (v0.9.127)

Each round ran the full suite twice on one tree. The code-writer ran the gate, as its prompt
told it to, and then the driver ran it again. Across ten PilotApp slices, 93 of 124 driver gates
(133 of their 170 minutes) re-ran a green the writer had just seen on an unchanged tree. On
slice 008 it was 42 of 56 minutes. The cost grows with suite size, and with 0.9.125's gate over
every touched component.

The writer now runs the gate through `run_loop.py gate phases/P<id>/gate_spec.json`, a spec the
driver writes at every code-writer dispatch. The wrapper runs the driver's own gate commands:
the Target's, root's fallback, and every touched component the gate would run. It records the
run in `writer_gate_r<N>.json`: each command's exit code and output, and the tree's content
hash when the run began and when it ended. At gate time the driver takes the latest round's
record instead of running the suites, on three conditions: its commands are the ones the driver
would run now, none went red, and the tree's hash now equals the hash at both ends of the run.
It replays the record through the gate's own code. The log says so at its top and the history
row names the record (`reused`); everything else reads as after a run. In any other case the
driver gates as before, and its log says why it did not take the record. The content hash is
git's tree id for the working tree, staged into a throwaway copy of the index, so committing
after the run changes nothing. The first-round, gate-fix and review-fix dispatches name the
wrapper and say what a green last run on the handed-back tree buys. The gate-fix round is now
told to run the gate as well.

Ruled with it (CLAUDE.md § Settled rulings): there is no test-result cache keyed on tree state,
in kc or in the plugin, and a flake that passes the writer's run is an accepted risk. AIWF-93.

## 2026-10-24 — A relabel that routes a look entry away from the wrap-up is its mark (v0.9.126)

The wrap-up's brief demanded a strike, a card request or a `leave` of every entry, so a `look`
entry it relabelled out of its own route still got a `leave`. That `leave` became the newest
note, and the report shows only the newest note: the relabel's reasoning left the operator's
page. The brief (`agents/wrap-up.md`, the mark and the `look` row) and the contract
(`docs/close-out.md` § The wrap-up) now say that on a `look`, a relabel after which `worklist`
no longer names the entry is its mark, with no `leave` after it. No code changes:
`close_out.py worklist` already stopped naming such an entry. AIWF-92.

## 2026-10-24 — The phase gate also runs every kc project the phase's diff touches, and the reviewer is told which it covered (v0.9.125)

A component Target's phase gate now also runs `kc project test --project <c>` for every other
component the phase's diff touches. It runs them after the Target's own, into the same
`gate_r<N>.log`, and runs all of them so that every red is known. The touched files come from
the diff the reviewer reads, `git diff --name-only <merge-base>..HEAD` from the same merge-base.
A file belongs to the component whose directory holds it most deeply, and a file no other
component holds belongs to `root`, where kc lists one. Any red is the gate's red, and the fix round's prompt names
the red commands. A touched component that runs nothing (kc's exit 3, a `root` with no `test:`
among them) is not red. Neither is one a `gate` ruling covers: it is not run. The reviewer's gate
paragraph names the projects the green covers, and each touched project it does not cover with
the reason. The code-writer's gate hint says the driver gates the touched components too.
`state.json` records each run's projects as the phase's `gate_projects`. A waived Target still
runs nothing, and whole-repo Targets and review-set clones are unchanged.

Why: in PilotApp (2026-10-19), a `Target: frontend` phase's commit also added a backend endpoint
and its tests. The reviewer was told the gate was GREEN about the frontend suite alone, and it
re-ran the backend tests only because it noticed. (AIWF-91)

## 2026-10-24 — `close_out.py amend` lets an entry's appender correct it while it is uncommitted (v0.9.124)

`close_out.py amend <close-out.md> <id> --by <who>` corrects an entry in place. Each content flag
it is given (any of `append`'s flags except `--kind`) replaces that field. The result goes
through `append`'s label and proposal checks, and no note is left. The guard is `unstrike`'s:
`amend` refuses an entry that `HEAD`'s `close-out.json` holds in any version, and an entry whose
appender is not the same `--by`. `append` gains an optional `--by` that records the appender as
the entry's `by`. Passing it is what makes an entry amendable. An entry appended without it,
including every entry the loops enter, has no appender, and nobody amends it. Every existing
`append` call works unchanged. The dispatch line names `amend`, and close-out.md and
close-out-template.md document it and the `by` field.

Why: nothing could edit or withdraw an `append`. In PilotApp (2026-10-19), an entry had just
been appended and not yet committed when its author found two off-by-one line references in it.
The only fix was a `note`, so the report carried the wrong body plus a correction for the
operator to read cold. (AIWF-90)

## 2026-10-23 — The plan-writer gives a criterion owed after an operator action its `owed_after` key (v0.9.123)

The plan-writer's definition now names `owed_after`. A criterion that slice.md, a ruling or an
adjudicated finding makes owed after a held push or another operator action carries that as its
`owed_after` key, per plan-template.md § verification.json, and never only in its description.
This holds on the initial pass and the fix pass alike. The shape the agent quotes gains the
optional key.

Why: the key lived only in plan-template.md, and the agent's own shape left it out. In PilotApp
(2026-10-19), an adjudicated ruling made V21 and V22 owed after the operator's first sign-in in
production. The fix pass wrote that into their descriptions with no key, so `plan_loop.py` exited
0 without seeding a `Settle Vnn after …` action, and the operator's runbook would not have
carried it. The session caught it on its own sanity read. (AIWF-89)

## 2026-10-21 — The run loop commits its own close-out entries before a dispatch (v0.9.122)

Before every dispatch and every nudge, the run loop now commits the slice's close-out store when
`close-out.json` shows a change. The commit is `slice NNN: close-out report before …`, with the
store and `close-out.md` staged by name. A `close-out.md` changed alone makes no commit. A commit
that fails is logged and the dispatch goes ahead, so the entries ride the role's commit as
before. The wrap-up's own commit before it starts is unchanged. run-loop.md § Protocol
invariants and close-out.md § Who writes what, when say so, and so do run_loop.py's docstrings.

Why: the driver writes its own entries between sessions and left them for the report's next
commit, which is usually the next role's. A role appends with `close_out.py append` and commits
the store, staged by name, and a JSON store cannot be staged in part. In PilotApp (2026-10-18),
slice 002's P9 code-reviewer appended T6, and its commit 2a5ed4f also carried the loop's E1 and
a header bump. The loop's commit can also take along appends an earlier session left
uncommitted, which is accepted. This is a narrow exception for the store, not a change to the
shared tree's rule that another writer's hunk may ride your commit. (AIWF-87)

## 2026-10-21 — Preflight runs `kc project setup` before its baseline build (v0.9.121)

`preflight.py --for run` now runs a bare `kc project setup` from the repo root before its
baseline `kc project build`, capped by the run loop's 900 s setup timeout. Exit 3 means the repo
defines no setup, and passes. The build still decides, as it does after the run
loop's run-start setup. If setup goes red or times out and the build is green, preflight passes
and prints a `warning:` line. A red build's failure message also carries setup's outcome and last
lines. preflight.md (the profile table, the success output, § Notes on the run baseline), the
script's docstring and the onboard skill's `build:` step say so.

Why: an install behind its lockfile read as a red baseline. In PilotApp (2026-10-18), a template
sync had added `pg` to `package.json` and the lockfile while `node_modules` was older. The
frontend type-check failed with `TS2307 Cannot find module 'pg'`, and preflight answered "Baseline
`kc project build` failed — the suite must be green before a slice runs". `kc project setup` made
it green. On an install that is already current, setup takes seconds: 0–8 s across the run loop's
logged run-start setups. (AIWF-86)

## 2026-10-21 — A phase gate's `gate_r<N>.log` carries kc's full output (v0.9.120)

The run loop now copies kc's full-output log into the phase gate's `gate_r<N>.log`. It reads the
`full output: /tmp/kc/project/…` line that `kc project test` ends on and appends that file's
contents, uncapped, below kc's own lines. If the file is gone, it appends one line saying so. Each
step of a `root` two-step gate gets its own copy. This happens after the red-outcome scans, so the
missing-tool and missing-service checks still read only kc's lines, and the same holds on the
bailout paths. The history row's summary is still kc's own last line. The doc gate and wrap-up
gate logs are unchanged.

Why: kc prints only the last lines of a passing command, and `/tmp/kc/project` keeps 20 runs and
does not survive a restart. The reviewer dispatch called the gate log the full output, but in two
reviews (KubeCoder and PilotApp, 2026-10-18) the reviewer had to open the /tmp log to see that
the code under review had been tested. (AIWF-85)

## 2026-10-20 — `close_out.py settle` settles an owed-after criterion and strikes its action (v0.9.119)

The new verb `close_out.py settle <slice> <Vid> --verdict pass|fail --evidence "…"` settles a
criterion owed after an operator's action. It writes the verdict into `verification.json`, adds
the evidence after the test phase's, and keeps `owed_after`. The rationale defaults to
`Settled <verdict> after <owed_after>, <date>.`, and `--rationale` replaces it. In the same call
it strikes the `Settle <Vid> after …` action. A push hold's action that lists several criteria
gets a note until the last of them is settled, and is then struck. The verb refuses a criterion
that has no `owed_after`, or whose verdict is anything other than `owed` or null. A refusal
writes nothing, and neither does a store write that `ReportEdited` refuses. `verification.json`
keeps its own escaping and indent: the verb uses whichever `ensure_ascii` and indent setting
reproduces the file as it was read. plan-template.md § verification.json now says what a settled
criterion looks like. The close-out skill settles an owed-after action with this verb, and
close-out.md and close-out-template.md list it.

Why: until now the close-out session settled such a criterion by editing `verification.json` by
hand, and plan-template.md said only "settles it `pass` or `fail`". The first JSON round-trip
in PilotAppSpecs (2026-10-15, dev 0.9.93) rewrote every escape in the file: a 37-line diff for a
3-line change. Slice 004 (2026-10-19) did the same the other way round, because that file holds
`—` literally. (AIWF-83)

## 2026-10-20 — The run loop re-reads `push.enabled` at the push check and the doc landing (v0.9.118)

`run_loop.py` now reads `.aiworkflowrc`'s `push.enabled` fresh at each push point instead of from
the `cfg` it caches at the run's start. Those points are the push check after the test phase
(`_assert_pushed`), the driver's own push for a project with no test phase (`_settle_push`), and
the doc landing for the primary repo (`_land_doc_branch`) and the siblings
(`_push_doc_siblings`). Every other setting is still read once. A phase that switches push on now
takes effect in the same run. If `.aiworkflowrc` no longer loads at one of those points, the run
bails `protocol_failure`, and it resumes once the file is fixed. A file broken at the run's start
is still exit 2. project-contract.md, run-loop.md and runner-state.md say so.

Why: every project's first deploy slice is the one that switches push on. PilotApp slice 001
(2026-10-14) had push off when it started, so its run skipped the push check, and the doc phase
landed without pushing the primary or the siblings. The plan had to carry a "push what is left"
action for the operator to do after the run. (AIWF-80)

## 2026-10-19 — run-loop.md says a `github:` Target's clone is set up at run start (v0.9.117)

Documentation only. run-loop.md's `Target: github:` paragraph now says the clone is set up at run
start like every Target repo, and points at § Protocol invariants, *The loop sets up its Target
repos*. Behaviour is unchanged. Since 0.9.74 `_setup_targets` resolves each pending Target through
`_resolve_target`, which clones or adopts a `github:` repo first, and then runs a bare `kc project
setup` there.

Why: a planner in PilotAppSpecs (2026-10-14) read the `github:` paragraph as "cloned and gated,
never set up" and asked for the setup the loop already runs. The slice's own `log.txt` shows
`[setup] Architecture → GREEN` for `/work/scratch/Architecture`. (AIWF-79)

## 2026-10-19 — slice_cost.py prices Haiku 5.5, and an id missing from its table falls back to its family's price (v0.9.116)

`PRICES` now carries `claude-haiku-5-5` at $0.10/$0.50, with cache reads at the default 0.1×. A
message whose prompt (input + cache read + cache write) is over 100K tokens is billed at
$0.50/$2.50. The tier is per request, so `scan_transcript` now prices each message as it reads it
(`Conv.cost()` returns that sum), and `turn_profile.py`'s per-turn costs pass the turn's prompt
size too. An id missing from the table is resolved by `resolve_model` in three steps: the exact
id; then the id it is a dated snapshot of (`<id>-YYYYMMDD`); then its family's newest model
(`FAMILY_DEFAULTS`: Fable 5.1, Mythos 5.1, Opus 5.5, Sonnet 5.5, Haiku 5.5). Only an 8-digit date
counts as a snapshot, so `claude-opus-5-6` is priced as Opus 5.5 and not as `claude-opus-5`.
Every fallback draws a warning naming the id it was priced as. An id with no family keeps the
old warning and still costs $0.

Why: in AnsibleSpecs slice 065 (2026-10-14), two Haiku 5.5 Explore sub-agents spent 1,685,686
tokens that went unpriced, so the committed cost line ($59.93) is too low. The close-out session
could not fix the table, because it sits in the plugin cache. A model that ships after the table
was last edited now costs its family's price instead of nothing. (AIWF-78)

## 2026-10-19 — A whole-repo Target's gate is read at gate time, and the dry run names the phase that adds its manifest (v0.9.115)

`ResolvedTarget.gate_argv` is now a property for a whole-repo Target (a sibling path or a
`github:` clone). It looks for `.kubecoder/project.yaml` in the phase's own tree (the repo, or a
shared repo's worktree) each time the gate is read, not once when the Target resolves at phase
start. The phase that adds the manifest is therefore gated by it: the gate, the merge's re-gate
and the reviewer's gate line all see it. The writer's dispatch says so up front.
`--dry-run` reads a `Creates:` declaration on a phase of a repo that has no manifest as that
phase writing it. That phase and every later pending one on the repo print `kc project test
(gated once P<n> adds the manifest)` instead of `(no deterministic gate)`. A `github:` phase that
declares `Creates:` needs no `gate` ruling, before the writer or in the dry run. Its gate holds it
to the claim: a clone that still has no manifest there stops the run on the same `plan_doc`
question, so nothing passes unverified. `docs/plan-template.md`'s `Target:` and `Creates:`
bullets and `run-loop.md` § The plan is the queue carry it.

Why: in Notifications slice 002 (2026-10-14), P2 created NotificationsDeploy's manifest and ran
ungated, and its reviewer was told the state was unverified. The dry run showed P2 to P5 ungated,
though the run gated P3 to P5. Every new deploy repo has such a bootstrap phase. (AIWF-77)

## 2026-10-18 — Finished runs no longer leave an untracked run.lock behind (v0.9.114)

`close_slice.py` now deletes the run loop's `run.lock` from the folder it `git mv`s to
`slices/completed/`, the same way `/dev:plan-slice`'s promote step drops the emptied `plan.lock`
(AIWF-47). The loop has exited by close-out, and nothing resumes a completed slice. A deleted lock
gets an action line. Preflight's sync (`_sync_repo`, so both `plan` and `run`) passes untracked
`run.lock` lines over before its dirty test: a live run holds one in the spec repo, and no pull
writes it. Any other untracked file still counts, and so do a tracked `run.lock` that was
modified and `plan.lock`. `docs/preflight.md` § Notes on the sync, `runner-state.md`'s lock
paragraph and `/dev:run-slice` job 4 carry it.

Why: a close-out moved the emptied lock along with the folder, and the spec repo stayed dirty for
good. Preflight refused to pull it once it fell behind, and the nightly card pass stopped at
`checkout: dirty`. That refused AnsibleSpecs' SR cards five nights running (2026-10-11 to
2026-10-13 reports). The stale locks already in AnsibleSpecs are an Ansible session's to delete.
(AIWF-76)

## 2026-10-18 — Another Target repo's environment services are a warning, not a plan problem (v0.9.113)

`run_loop.services_check` now holds only the host repo to the services its `.kubecoder/config.yaml`
declares. A service the host declares and the pod does not run still bails `missing_services`
(a restart owed). For any other Target repo (a sibling, a `github:` clone, a code repo the run's
`bases` hold), the services it declares that the pod does not run become one line in the log:
`warning: services not held — <repo>/.kubecoder/config.yaml declares …`. The run then goes on. A
repo the rulings waive whole is not warned about. This applies at run start, fresh and
`--resume`, in `--dry-run` (a warning, not a plan problem) and at the plan loop's GO, which all
call the one function. The backstop is unchanged: a phase gate that goes red in any repo whose
declared services the pod does not run bails `missing_services` with no fix round, so Ansible
slice 036's case still stops before a fix round that could only return `blocked`. `--dry-run` no
longer doubles the prefix of a message already worded as a warning. `docs/run-loop.md` §
Protocol invariants, `plan-loop.md`'s exits, `runner-state.md`'s bail table and `/dev:run-slice`
carry it.

Why: KubeCoder slice 244 (2026-10-11) stopped in planning over Ansible's
`terraform-backend-git`, for a phase editing one sentence of Ansible's docs. None of Ansible's
gates touches that service. Both ways out needed a ruling: add a sidecar nothing uses, or waive
Ansible's whole gate. A `needs:` key on the component in `project.yaml`, naming the services a gate
uses, is left for later. (AIWF-75)

## 2026-10-18 — The completion consult is handed the close-out entries to fix before the test phase (v0.9.112)

`close_out.owed_before_test()` sits beside `owed_before_push()`. It picks every live prose, defect
or test-gap entry whose headline or proposal names `verification.json` and one of this slice's
criterion ids (`V1` names V01), and names no other slice's number (`slice <n>`, or a number or
`NNN_slug` folder just before `verification.json`). Where the project runs a test phase, the run
loop hands those entries to the completion consult as `TEST_OWED_BLOCK`, "Fix before the test
phase", after the push block. The consult rewords a criterion the plan and its rulings show worded
wrong, no further, commits and strikes the entry. Where the wording is right and the slice falls
short, that is outstanding work; otherwise it notes why. Without a test phase no block is built
and the store is not read. `route()` is unchanged: an entry the consult leaves still goes to the
wrap-up. `docs/run-loop.md` § After the last phase carries it.

Why: in AnsibleSpecs slice 058 (2026-10-11), P3 said V15 could not hold under ruling D2, and it
routed to the wrap-up, which runs after the test phase. The test phase checks every criterion as
worded and would have failed V15, spending a round on wording. Consult 1 reworded it only because
it happened to read the entry. Slice 045's P10 had the same shape. (AIWF-74)

## 2026-10-17 — Preflight and the run loop name a Target config.yaml declares but the pod has not cloned (v0.9.111)

`preflight.py` takes `--slice` under `--for run` as well as `--for plan`, and `/dev:run-slice`
step 1 now passes it. A new check in both profiles looks at every pending phase of that slice's
plan whose `Target:` is a repo path with no checkout. When `kc env describe` lists that path among
the repos `.kubecoder/config.yaml` declares, preflight exits 2 with "declared but not cloned" and
the fix: `kc env restart`, or a clone at the declared path plus `kc project setup` there. In the
run loop, `_repo_path_target` raises `TargetNotCloned` for such a Target. `_load_plan` stops with
the new bail `target_not_cloned`, an error (exit 3), not an operator question, and nudges no
session. kc's list is the file as it stands now, so it names a repo added after the pod started.
A missing Target the file does not declare, or a `kc env describe` that does not answer, gets
today's messages, and kc is asked only for a Target that missed. `docs/preflight.md` § Notes on
the Target clones, `docs/run-loop.md` § The plan is the queue and `docs/runner-state.md`'s bail
table carry it.

Why: two reports from Ansible environments (2026-10-07, slice 054; 2026-10-14, two deploy repos).
A repo added to config.yaml while the environment ran is cloned only at the next pod start.
Preflight passed, and the run bailed `plan_doc` with `question: true` ("Target `../SecretRotator`
is not an existing directory") over a plan that was fine. (AIWF-73)

## 2026-10-17 — Dispatched roles keep the `kubecoder-worker` MCP server (v0.9.110)

`PROMOTED_MCP_SERVERS` in `run_loop.py` now names `kubecoder-worker` beside `fieldnotes` and
`gitblit`, so every role spawned under `--strict-mcp-config` has the worker's `notification` tool.
The entry is copied verbatim out of `~/.claude.json` like the others, its
`${KUBECODER_SESSION_NAME:-}` header included, for the spawned claude to expand. Jenkins stays the
test-agent's. `docs/agent-dispatch.md` § Spawning says why it is promoted.

Why: four reports from SecretRotator, Ansible and AnsibleSpecs (2026-10-05 to 10-11). A ruling
that asked a role to keep the operator posted could not be followed: only the test-agent had the
tool, and the way round was a hand-made call to the worker's unauthenticated loopback endpoint. In
AnsibleSpecs slice 059 a plan-writer pass went to working out whether the code-writer could notify
at all. (AIWF-72)

## 2026-10-17 — `preflight --for plan` blocks only on the repos the slice plans in and warns on the rest (v0.9.109)

`preflight.py --for plan` takes `--slice <N|path>`, which `/dev:plan-slice` step 0 now passes.
Only the target repo, the spec repo and the repos the slice's `plan.md` Targets name can stop
planning. Every other repo the sync covers is still synced. A refusal in one of them (an
unrebasable commit, a dirty tree, a live run's phase branch, no upstream, a failed fetch) is now
one `warning:` line on exit 0, which the skill relays before carrying on. Under `plan`, a repo
whose directory vanished mid-sync is skipped silently, in any repo of the set, and so is one whose
GitHub origin answers `Repository not found`, with one warning line. In both profiles, a tree
that is behind and dirty gets a second look two seconds later before it is refused. If git's
`index.lock` was held, the refusal says to wait for the other git process, not to commit or
stash. `--for run` is otherwise unchanged and still refuses every repo. `docs/preflight.md`
§ Notes on the sync says so.

Why: four sessions in Ansible and KubeCoder (2026-09-25 to 10-15) had planning stopped by a repo
the slice never touched. One was a sibling with an obsolete local commit, one a transient `/work`
clone that vanished mid-fetch, and one a sibling caught mid-pull, where "commit or stash" would
have stashed the other process's half-applied checkout. The last was a set of scratch clones and
a declared sibling whose GitHub repos had been deleted, reported one per run. (AIWF-71)

## 2026-10-16 — The doc phase's diff files carry the commits a phase's `Review:` ledger lists outside its Target (v0.9.108)

`_write_doc_diffs` now writes a section for each commit a merged phase's `Review:` ledger gained
since the phase began, the same set its reviewer was handed. The section is `git diff --stat`
and then the diff, over the commit's parent to the commit, with the bookkeeping pathspec and the
Secret redaction a landed section gets. It sits in its repo's `<repo>.diff` after that repo's
landed sections. A commit that a landed range of the same repo already carries is left to that
range's section. A repo no phase targets still gets a file, and its dispatch row says the driver
pushes no doc edit there, so a doc it needs goes in the close-out report. A ledger line the driver
cannot diff gets its own row in the dispatch as missing from the files, as a phase merged with no
range on record does. That covers a clone that is no checkout, a sha the clone does not have, a
root commit, and a line naming more than one commit. The doc-writer's dispatch, its rules 1 and
8, `run-loop.md` and `runner-state.md` say so.

Why: in Ansible slice 057, P6 and P7 each corrected a runbook in `/work/Ansible` and listed the
commit in their ledger. Both corrections were on the doc branch but in no section of
`Ansible.diff`, which carried only P3's landed range. Ansible slices commit outside their Target
routinely, and what the file leaves out goes undocumented with no sign. The writer is told to
write from the file and not to re-run `git diff`, so pointing it at the ledgers would bring back
the cost the file exists to save. (AIWF-67)

## 2026-10-16 — The plan-reviewer compares a step an ordering constraint shares with a sibling slice against that slice's plan (v0.9.107)

Sometimes an ordering constraint names another slice for a step both plans carry ("whichever
runs first builds it, the other takes it as found"). The plan-reviewer now opens that slice's
`plan.md` and compares its version of the step with the outcome of this plan's phase. A sibling
that has already run is compared too, with its done-record read alongside the plan. Each
difference is an operator-decidable finding, so the verdict is `questions`. The finding says
what each plan specifies and does not pick a winner. This is item 10 of the agent's attack list,
and `plan-loop.md` § The reviewer's charter has a clause for it.

Why: AnsibleSpecs 060 and 061 were planned in parallel, and both specified the SecretRotator
dev-VM start/stop step pair. The two plans differed on two behaviours, and this was caught by
chance. The slice that ran second would have silently changed what the first one shipped. A
single attachment that both plans reference would be cleaner, but the plan layout has no shared
place to keep one. (AIWF-66)

## 2026-10-16 — The missing-tools scan treats both halves of a quoted `'! cexec X true || cexec X …'` as guarded (v0.9.106)

`manifest_tools` strips a quote from the token before a `cexec`, so a YAML-quoted statement's
`'!` reads as the `!` guard. It also scans a manifest line one statement at a time, a statement
ending at the next `;` or `&&`. A `cexec X` after `||` in a statement that opened with `! cexec X`
counts as guarded. A different tool after the `||` is still required. `run-loop.md` says which
calls do not count.

Why: DockerImages guards every statement as `'! cexec <tool> true 2>/dev/null || cexec <tool> …'`.
The scan used to return `{iac, document-conversion, go, aac-tools}` for it, so any phase that
targeted DockerImages from an environment without `go` bailed `missing_tools` at GO. The only
way round it was to waive that repo's whole gate, including its arch-validate row. Two DHCPApp
reports, 2026-10-09. (AIWF-64)

## 2026-10-15 — Close-out routing counts the repos the plan's Targets name as touched, not only the landed ones (v0.9.105)

`_load_plan` now records `state["target_roots"]`: the repo root that each unfinished phase's
`Target:` resolves to, taken from the resolution `_plan_targets` (formerly `_target_errors`)
already makes. The record is replaced at every load, and a dry run writes none. `close_out.py`'s `touched_repos()` counts
those repos' basenames alongside the `landed` roots. As a result, an entry for the repo of a
phase still in review, or not started yet, routes as the slice's own. A `state.json` without
the key routes as before. `close-out.md` § The routes and `runner-state.md` say so.

Why: a phase's root reached `state.json` only at its merge. Before then, every review round of
that phase rendered an entry for its own repo as "closed — the fix lives in <Repo>, which the
slice did not touch", and those rounds are when reviewers and consults read the routes. Ansible
slices 055 (P7, targeting AnsibleSpecs) and 049 (P9, `Target:
github:pvginkel/ElasticsearchDeploy`) were both affected, and in 049 the reviewer misread its own
appended Route on every round. (AIWF-63)

## 2026-10-15 — A `Review:` ledger line naming two distinct commits is flagged to the reviewer, not guessed (v0.9.104)

`review_set_pairs` used to take a line's first absolute path with its last sha. A line whose shas
name two or more distinct commits now yields no pair. A short and a full form of one commit count
as one, and the longer form is kept. `review_set_ambiguous` lists those lines, and the phase-start
snapshot records them as `review_set_ambiguous_start` so that a line an earlier phase wrote is not
flagged again. The reviewer's dispatch shows each new such line with its shas
(`REVIEW_SET_AMBIGUOUS_NOTE`) and asks the reviewer to find the phase's commit and say which it
took. The gate line counts those lines' clones among the review set's repos. A file holding only
such lines no longer reads as "no new pair". The run log names the lines. The run carries on.
`plan-template.md` § `Review:` now says one sha per line, and `run-loop.md` § The per-phase round
says what the driver does with a line that names two.

Why: the rows of Ansible slice 055 P6's `canary-ledger.md` named each bump's parent commit after
the bump. The code reviewer was handed four older commits from slices 052 and 053 instead of the
phase's bumps, nothing warned, and the reviewer noticed only by chance. (AIWF-62)

## 2026-10-15 — The run loop fast-forwards a phase's stale base before cutting its branch, and tells the writer when origin has diverged (v0.9.103)

`_run_phase`, on a fresh phase, runs `_sync_base` after the fetch and before either cut, the
in-place branch or a shared repo's worktree. A local base that is a plain ancestor of
`origin/<base>` is fast-forwarded: by `merge --ff-only` where it is checked out (a shared
checkout included) and by `update-ref` against the sha it was read at where it is checked out
nowhere. A base checked out in another worktree, or a fast-forward git refuses over a dirty file
the commits touch, is left with a log line, never a bail. A base with commits of its own is never
moved. Wherever origin still holds commits the base lacks (diverged, left, or a resume after
origin moved), every code-writer dispatch of the phase, first round and fix rounds, carries
`ORIGIN_AHEAD_LINE`: both sides' counts, and those of origin's changed paths that the phase's own
plan section names word for word. The reviewer and the consults do not get it. `run-loop.md`
§ Fetch and `preflight.md`'s mid-run rule say the same.

Why: two Ansible slices cut phases from a stale `main` and edited
`docs/runbooks/secret-rotator-go-live.md` under another slice's commits on origin. Slice 047 P9's
bases had diverged by one commit each. Slice 049 P10's `main` was a plain ancestor ten commits
behind, slice 052 had edited the same anchors, and the push needed a hand merge. (AIWF-61)

## 2026-10-14 — `/dev:plan-slice` gets the in-phase push ruling at seeding when a later phase consumes what an earlier one publishes (v0.9.102)

§3 of the skill, beside the ordering constraints the seeded header carries: a constraint where a
later phase consumes what an earlier one publishes — a chart release, an image build number, an
artifact deployed and verified live — needs a push no phase makes, so the session puts the
in-phase push to the operator then, as agree-or-comment (which phase's executor pushes which
repo, and after what), and records the ruling in the requirements/rulings section in their
words. AIWF-40's project hook stays deferred; this takes nothing from it.

Why: Ansible slices 055 and 056, planned on 2026-10-09, both stopped their plan loops on a
questions round for that push; each seeding session had written the ordering constraint down
without asking for the ruling. (AIWF-60)

## 2026-10-14 — A resume sets a dead round's uncommitted work aside before it resets the phase branch (v0.9.101)

`run_loop.py --resume`, over a phase tree a dead round left dirty, saves the work before
`_reset_tracked` drops it — at both resume sites, a code repo's tree and a shared or spec repo's
worktree; the wrap-up's discard is unchanged. `_set_aside` writes `git diff HEAD --binary` as
`phases/P<id>/set-aside/r<N>.patch` (`N` the phase's last code-writer round; a name already
taken gets `r<N>-2`, …) and copies the untracked files into `r<N>-untracked/` — they stay in the
tree, as the reset leaves them. The folder ignores itself, as `doc_phase/` does, because the
patch is unredacted. The log names the paths, `ps["set_aside"]` records them, and the phase's
next code-writer, whatever stage the round died in, is given them with a line warning that the
dead round's done-record in `plan.md` may describe the patch rather than the tree; the record is
cleared once that session returns. A save that fails bails `protocol_failure` before anything is
reset. The bail line for such a tree reads `with uncommitted work — set aside at resume` instead
of `— not touched`. The reset itself stays: a fresh round should not build on half-applied edits
without knowing it.

Why: SecretRotator slice 051's P12 code-writer hit the 7200 s cap, the resume reset its test
edits away, and the next writer rebuilt them from the dead session's transcript. (AIWF-58)

## 2026-10-14 — An entry for a slice already planned or running comes to the operator; `relabel --for none` (v0.9.100)

`close_out.py` reads a `for` against the slice it names, at every render. `slices_to_run()`
carries each slice's stage: planned when its folder holds a `state.json`, or a `plan.md` with a
`### P<id> —` phase heading (a seeded one in the backlog too), unplanned otherwise. An entry for
an unplanned slice folds as before. One for a planned or running slice is an `operator:action`
— "to you — an action: slice 051 is planned or running and its run never reads slice.md; add a
phase or rule on its run" — and the worklist asks no fold of it. One whose slice is no longer
still to run routes as if it had no `for`. `append --for` a planned slice is accepted, with no new
refusal; `FOR_RULE` and the `--for` help say where such an entry goes. `relabel --for none`
clears the label, its note records `for: 048 → —`, and `unnote` puts it back. A relabel checks
`for` only when the call passes one, so a stored `for` whose slice has run since no longer
refuses every relabel of the entry.

Why: the fold put the ask in a `slice.md` the running driver never reads again (AnsibleSpecs
slice 046's P1, `--for 051` while 051 ran P6–P11), and a `for` outlived its slice — slice 060's
I1 still routed "fold into slice 048" after 048 had completed, and every relabel of it was
refused. (AIWF-57)

## 2026-10-13 — An author takes back their own uncommitted note or strike; `relabel --dry-run` (v0.9.99)

`close_out.py` gains `unnote <id> --by` and `unstrike <id> --by`. `unnote` withdraws the latest
note the author wrote with `note` or `relabel`; a relabel's note puts back the kind and labels it
changed, and is refused once a later relabel changed one of them again (or either changed the
kind). `unstrike` withdraws the author's strike, the entry live again. Both refuse what `git show
HEAD:./close-out.json` in the slice folder already holds, and what another `--by` signed; a
strike made without `--by`, or by the operator's ruling, has nobody to take it back, and the
refusal says so. Amending is withdrawing, then writing again. A second `strike` names the way
back. The notes the tool writes to keep history — a replaced proposal, an earlier wrap-up mark,
an earlier ruling — now carry a `history` key, and `unnote` never takes them. `relabel
--dry-run` runs every check `relabel` runs, prints the note and the route the entry would take,
and writes nothing; the Consequence-pairing check stays off for a relabel, as before. Both verbs
are in every dispatch's verb block.

Why: a wrong note could be corrected only by a second note, a second strike was refused, and a
relabel run to see whether it would be refused wrote the labels. The one way back was a `git
checkout` of the store, which in the shared spec tree drops every other writer's uncommitted
entries too (AnsibleSpecs, slice 047's wrap-up; FieldnotesApp, slice 004's). (AIWF-55)

## 2026-10-13 — The run loop stubs `kind: Secret` data in the diffs it hands agents; `doc_phase/` ignores itself (v0.9.98)

New `tools/redact_secrets.py` replaces every diff line inside a `kind: Secret`'s `data:` or
`stringData:` — removed, added and context lines alike — with one `[Secret <name>: N data lines]`
stub per run. It reads each touched manifest (`.yaml`, `.yml`, `.json`, `.tpl`, `.j2`, `.jinja`,
`.jinja2`) whole at both ends of the range, so a changed value with no `kind:` line in its hunk's
context is still found, and checks every hunk line against those blobs. It is fail-closed: a
Secret it cannot bound (JSON, flow style, a line that reads as `kind: Secret` but is not a
block-style key), a diff that does not match its blobs, or a blob it cannot read is no output at
all. The driver imports it; as a CLI it filters a piped `git diff` for an agent.

The doc phase's `doc_phase/<repo>.diff` sections are redacted, and the folder gets a `.gitignore`
of `*`, so a `git add -A` in the spec repo never commits a diff. A review round whose range
touches a manifest is diffed and redacted; when anything was stubbed, the reviewer gets
`phases/P<id>/review_r<N>.diff` (`--stat`, then the redacted diff of each range it names) and is
told to read that instead of running `git diff`. A new optional phase line, `Never print:
<paths>`, holds those paths out of the driver's review diffs and gives the reviewer the safe
command shape: `--stat` first, then the diff with them held out, piped through the redactor. A
diff the redactor refuses stops the run with the new exit-3 reason `redaction` before any agent
gets it.

Why: slice 050 removed five Secrets from StepCaDeploy (encrypted CA keys and the passwords that
decrypt them) and `stringData` passwords from NewsfilterDeploy. The reviewer's dispatched
`git diff` printed them before it knew what the diff held, and the doc-writer kept them out of its
transcript only with a grep filter of its own. (AIWF-51)

## 2026-10-13 — Two slices holding pushes in one scratch clone are an ordering edge; plan review sees the other slices' holds (v0.9.97)

`/dev:slice-dag` reads every pending plan's `## Push holds` on every run, never from its cache,
and gives the inventory a Holds column: the scratch clones a slice holds, `github:<owner>/<Repo>`,
`../scratch/<Repo>` and `/work/scratch/<Repo>` alike. Two slices holding the same clone get a hard
edge, lower number first unless a `needs` runs the other way, drawn dotted in the graph, and the
later slice a gate, `hold: <earlier> → <Repo>`, that a re-run drops once the earlier slice has left
the pending set and the clone holds nothing its upstream lacks. The plan loop's reviewer dispatch
lists the push holds every other plan under `slices/` and `slices/backlog/` declares, and the
plan-reviewer reports a phase `Target:` or a hold on such a clone with no ordering constraint
after that push as an operator-decidable finding.

Why: a `github:` Target's clone is one per repo, used by every slice that targets it. AnsibleSpecs'
DAG put slices 050 and 053 in one wave with held commits in the same three clones; the second
slice's github: phases were refused for the first one's commits, and the refusal's two ways out —
push them or delete the clone — both break the first slice. Since 0.9.96 a second slice that holds
the clone itself is not refused but builds on those commits. (AIWF-49)

## 2026-10-12 — A push hold resolves its `github:` clone as the run's own, never syncing it (v0.9.96)

`_resolve_target` takes `held`, which `_push_holds` and the dry run's hold listing pass: a held
`github:<owner>/<repo>` whose scratch clone exists is checked as the run's own (`ensure_clone`'s
`owned`) and never synced, whether or not it is in `state["bases"]`. A held clone that does not
exist yet is cloned, as before; a phase's Target resolves as before, held or not.
`plan-template.md` says a scratch clone no phase targets may be held either as `github:` or by
its path.

Why: only Targets fill `bases`, so a `github:` hold on a clone no phase targets, such as a ledger
phase's `/work/scratch` clones, was synced at every plan read. Once the phase had committed
there, the sync refused the clone for commits origin lacks, the hold became a plan structure
error, and the run bailed. AnsibleSpecs slice 053 got past it by writing its 52 holds as
`../scratch/<Repo>` paths. (AIWF-48)

## 2026-10-12 — The loops name their environment, host and pid with a heartbeat; a second plan loop on a slice is refused (v0.9.95)

`run.lock`'s note names the driver's KubeCoder environment (`KUBECODER_ENVIRONMENT_ID`, `(unset)`
outside KubeCoder), host, pid and start, with a `heartbeat:` that a thread of the driver's
rewrites every 60 s through the lock's fd while it holds it. `state.json` records the same as
`driver`, and a `--resume` writes its own over it; `status` prints it beside the lock's liveness
and heartbeat, and `stop`'s other-host refusal names the environment. The plan loop now holds
`<slice>/plan.lock` the same way, with `driver` in `plan_state.json`: `plan_loop.py run` exits 2
before it reads or writes anything while another plan loop holds `plan.lock` or the slice's run
loop holds `run.lock`, naming the holder from its note. `/dev:plan-slice` and `/dev:run-slice`
say that a loop is dead only when its log has gone quiet, never on `ps`, and the promote drops
the emptied `plan.lock` with a stale `plan_bailout.json`.

Why: a project's environments share the spec repo and `~/.claude` but not their process tables.
On 2026-10-06 a second `/dev:plan-slice 053` in another Ansible environment saw no plan loop in
its `ps`, reverted the live writer's `plan.md` and ran a second loop: two writers on one plan
for about 8 minutes. On 2026-10-07 slice 050's plan loop guessed which environment ran 053 and
wrote a pre-run action that bailed 050's run. The heartbeat stays in the lock notes: a thread
writing the state files would race the main thread's saves. (AIWF-47)

## 2026-10-12 — `close_out.py relabel --kind` drops the labels the new kind does not carry, and names them in its note (v0.9.94)

A new table, `CARRIES`, holds the labels each kind carries at all — `close-out.md`'s "Which labels
an entry carries", with `for` on every kind. A relabel that changes an entry's kind drops every
old label the new kind does not carry, unless the call gives it again, and the note says so after
its change list: `relabelled (kind: defect → prose, area: sensitive → —; dropped area, which a
prose does not carry): …`. An event keeps `fix`, `area` and `repo` whatever its impact, and an
action or a decision keeps the labels of a fix it names. Between the fix and improvement families
the drop is what it was; prose losing `area` is the new case. `append --kind prose --area …` is
unchanged.

Why: the drop used to happen only across the two families, so a defect relabelled prose kept
`area: sensitive`, and its Triage line said "sensitive area" on a prose entry (AnsibleSpecs,
2026-10-06). Refusing the change instead would leave the wrap-up stuck: relabel has no way to
clear a label. (AIWF-46)

## 2026-10-11 — A phase targeting a shared repo works in a worktree; the lease, the guard and spec_commit.py are gone (v0.9.93)

A phase whose `Target:` resolves to a repo kc marks `shared` (`kc env describe --output=json`,
`repos[].shared` — the spec repo, in every onboarded project), or to the spec repo whether kc
marks it or not, works in a linked worktree,
`/work/scratch/worktrees/<Repo>/<NNN>-P<id>`, on its phase branch; the shared checkout never
leaves its base. The worktree is added locked, so another environment's `git gc` cannot prune a
registration whose path it cannot see; a resume reuses it, or re-adds it from the branch after
unlocking and pruning a stale one. The dirty checks, the resume reset, the gate and the review
run there; `bases`, `landed.root`, the pushes and the doc diffs keep the shared repo. The merge
is `git merge` on the base in the shared tree — a fast-forward when the base stood still, a
merge commit when it moved, never a rebase; a file another writer left uncommitted that the
merge would overwrite is swept into a commit of its own first; a conflict is aborted and bails
`blocked` for a hand merge, which the resume then stamps. In the spec repo, a change under
`slices/**` on the branch is put back to the branch's merge base in one commit before the merge.
A shared primary repo is refused. `state.json` records `shared_repos` (read back on a resume) and
each phase's `worktree`.

Removed, as the coping work for a tree that is no longer branched in place: the spec tree's
lease (`SpecTreeLock`, `spec_tree_timeout`; 0.9.36), the pre-commit guard and
`DEV_PHASE_BRANCH` (0.9.86), the `spec_branch` through every dispatch and consult, the
slice-folder commit before a checkout back and the run-record untracking (0.9.44), the bail's
render condition, `spec_commit.py` with the snapshot steps in the wrap-up, the planners, triage
and close-out (0.9.88), and the branches for a primary repo that is its own spec repo. The spec
repo on its base is still asserted before the driver's commits and dispatches — a hand checkout
is the one way it moves now. `docs/spec-tree.md` keeps *stage by name* and says that another
writer's hunk riding your commit is accepted. Preflight's guard step now deletes the hook an
older plugin installed, in every profile.

Why: the shared tree was branched in place for hours per phase, and every layer that coped with
it — restored bases, the lease, the guard, the slice-folder commits — moved the bails to the
next edit someone left in the tree (AIWF-52, AIWF-69, AIWF-70, each a hand recovery in
AnsibleSpecs). The operator's ruling: no mechanism for pristine commits or multiple writers in
the shared tree; agents sweeping one another's edits is fine. Design, rulings and inventory:
`docs/research/shared-repo-worktree-plan-2026-10-11.md`.

Upgrade: push and update every environment that shares a spec repo before any of them runs a
spec-repo phase. A run loop older than 0.9.93 still branches the shared tree in place and takes
a lease this version ignores; this version's base check bails `blocked` rather than commit onto
such a branch. The first preflight on this version removes the guard hook from the shared git
dir; an older environment's preflight re-installs it until that environment is updated. The
lease files (`dev-spec-tree.lock`, `.intent`, `.holder`) left in the git dirs are inert.

Cards: AIWF-52, AIWF-69 and AIWF-70 are superseded; AIWF-58, AIWF-61, AIWF-68 and AIWF-47 stand,
each with a note on what changed under it.

## 2026-10-11 — A skill the plan names reaches its roles as the installed file (v0.9.92)

Where a phase's section of `plan.md`, or the plan's text outside every phase, names a skill as
`` `<plugin>:<skill>` ``, the driver resolves it through `~/.claude/plugins/installed_plugins.json`
and adds one line to that phase's executor, fix-round and reviewer dispatches: the session has no
Skill tool, and the skill is this `SKILL.md`, to read before the work it governs. The plan loop
does the same from `slice.md` and `plan.md` for the plan-writer and the plan-reviewer. A name
whose plugin is installed but has no such skill is said so, so the role does not search for it;
backticked text whose plugin is not installed, and the dev plugin's own names, are not skill
references. The spawn trim stays: `--disable-slash-commands` still keeps the Skill tool and the
≈ 5 k-token listing out of every role. `/dev:plan-slice` and the plan template say to name a skill
the work keeps rather than restate it.

Why: host conventions now ship as skills (`kubecoder:jenkins-pipelines`), and plans that named
one sent their code-writers and a plan-writer searching a cache that holds several kubecoder
versions side by side, one without the skill; no reviewer looked for it. The options and the
operator's rulings are `docs/research/role-skills-2026-10-11.md` (AIWF-56).

## 2026-10-11 — No write to the close-out report drops what the operator wrote there, and `rule --words` no longer replaces their words unasked (v0.9.91)

The store keeps `rendered`, the sha256 of `close-out.md` as `close_out.py` last wrote it. A write
that finds the file changed since, and would drop a line neither the store's render before it
nor after it holds, writes nothing: it prints those lines and the `Disposition:` lines it takes,
and goes through once repeated with `--overwrite`. An edit of the `Disposition:` lines alone is
read back as before, and the run header, which follows `state.json`, is never counted. A store
without the hash is clean once and takes one. `rule --words` refuses an entry that holds other
words: `--append` adds the session's record of what the operator said after them, `--replace`
puts the new words in their place, the old kept in a note. The read-back of the operator's own
line still replaces.

The run loop checks the report before every dispatch and at its own writes mid-run, and bails
`report_edited` (exit 4) with the lines; the render at a bail, the wrap-up stage and the stamp at
completion only log the refusal. A role whose write is refused never overwrites: it says what it
meant to write in its verdict. The plan loop stops its exit-0 seed on the refusal with exit 4,
and the rerun seeds what is left. The report's head comment says so.

Why: the operator rules on the report as well as in the session, and edits it after delivery;
the sessions copying those rulings into the store now and then forgot, and the next render
overwrote them. In Ansible slice 051 a session recorded the chat line "The rest is agreed" with
`rule --words` on four entries the operator had ruled on in the file, replacing their words.

## 2026-10-11 — What must not be pushed is fixed in the executor's own phase; the completion consult is handed what may have to land before the push (v0.9.90)

The code-writer fixes a secret, or production data in a repository that is or may become public,
found in what the slice has committed and not yet pushed, in its own phase — whichever phase put
it there — and never leaves it to the close-out report. As a backstop, the driver hands the
completion consult, as owed, every live entry that may describe what the push after it must not
carry: an impact of `severe` in a repo the slice touched or that names none, or a proposal that
lands its fix "before the push". Where the push would carry it, the consult appends a phase that
removes it or bails, as for a red sweep row; where it would not, it says why in a note on the
entry. The trigger is `close_out.owed_before_push()`; no label was added.

Why: the report is worked by the wrap-up after the doc phase, and the push comes before that. In
DHCPApp slice 001 a code-writer entered production IP addresses in a public repo's tests as B3,
"fix now, before the push", and only the completion consult's own reading kept them from being
published.

## 2026-10-09 — /dev:inbox holds a *yours* card as a task under the hand-back mark, and moves only a card the operator's act alone resolves to their action queue (v0.9.89)

A card ruled *yours* waits on an act only the operator can perform before a session can take
it, so it stays a task where it is: the hand-back mark that says the pass cannot do it goes on,
or stays, and the needing-clarification mark, if it carried one, comes off. The option to send
such a card to the operator's action queue is gone. A card whose whole ask *is* the act — it
tells the operator to do something and leaves nothing for a session — is an action of theirs:
*yours* retypes it to the action queue and moves it to the pre-filtered state, which the inbox
does not read, and the message gives it its own line under *Yours*. A kept action of theirs is
left as it is.

Why: the skill said "the mark stays, or goes on" without saying which, and offered the action
queue for a card that still has work after the operator's act. The action queue is for what the
operator's act resolves on its own. A *yours* card that came in under the needing-clarification
mark kept it, so a search for the cards waiting on the operator missed it. A card retyped to the
action queue kept the intake queue's state, so the next sitting read it as a new action.

## 2026-10-09 — A spec-tree file outside your slice folder is committed through spec_commit.py, which commits your change and leaves another writer's uncommitted edit (v0.9.88)

`tools/spec_commit.py` commits a session's own change to a file in the shared spec tree and
leaves another writer's uncommitted edit in that file where it was. `snap <path>...` stores each
file as a blob before the first edit and prints a `<path>@<snapshot>` token. `commit -m <msg>
<path>@<snapshot>... [<path>...]` applies each file's change since its snapshot onto HEAD's
version with `git merge-file`, and takes plain paths whole. It builds the commit in a temporary
index and never writes the working tree, so neither what another session staged nor the other
writer's edit comes along. It holds the spec tree's lease shared, runs the pre-commit guard, and
moves HEAD by compare-and-swap, so a commit that lands meanwhile is merged against, never
reverted. A change on the other edit's lines, or on the lines next to them, commits nothing
(exit 3) and shows both edits.

The rule has one home, the new `docs/spec-tree.md`. Stage by name and commit by pathspec. A file
outside the slice folder your session works for is snapshotted before your first edit and
committed through the helper. `/dev:slice-dag`, which carries the operator's ticks forward on
purpose, and a spec-repo phase's writer stay on staging by name. Every "stage by name" statement
in the agents, skills and contract docs points to the page. The wrap-up `leave`s an entry whose
fix meets another writer's edit. Triage snapshots the README before adding its Pending lines, and
close-out snapshots a backlog slice's `slice.md` before a fold.

Why: staging by name keeps other files out of a commit, not another writer's hunks of the same
file, and `git add -p` is interactive. The operator leaves `slices/DAG.md` lane ticks
uncommitted. A wrap-up in AnsibleSpecs had to build a patch against `git show HEAD:` by hand to
keep them out of its DAG fix, and a plan-writer had deferred the same fix for that reason
(AIWF-53). A 3-way merge refuses only an edit on or next to the other writer's lines. The card's
`git apply --cached` sketch would also have refused one within its three lines of context.

## 2026-10-09 — /dev:inbox marks a card it leaves for the pass and does not put it again; the *pass* fate is *night shift* (v0.9.87)

A card the inbox rules *night shift* — the fate, the operator's word for it and the notification's
count, all *pass* until now — stays in the intake queue under the **night-shift mark**, and any
other ruling takes the mark off. Collect pulls the intake queue without the marked cards; a
hand-back mark on one still brings it back, and so does the operator naming it. The message's
project header counts the rest — `S on the night shift since <date>`, the date of the oldest
ruling among them. The mark is the inbox's own label, not a gate: the pass reads the whole queue
and needs no change. `project-contract.md` § 3 has the host convention name the mark.

Why: a card ruled *pass* stayed in the queue Collect pulls in full, and the card pass takes at
most ten cards a night, three per project. So the next sitting put already-ruled cards to the
operator again as new, wrote a second `Inbox <date>:` comment on them and counted them twice in
the notification (AIWF-59).

Companion change outside this repo: youtrack-usage 0.10.12 (KubeCoderConfig) names
`Night Shift Candidate` as the mark among the tags that carry meaning, with the queries for the
marked cards and for the intake pull without them.

## 2026-10-09 — A pre-commit hook in the spec repo refuses a commit onto a running phase's branch; preflight installs it (v0.9.86)

Preflight installs `tools/spec-tree-guard.sh` as the spec repo's pre-commit hook in every profile,
at `git rev-parse --git-path hooks/pre-commit`. Its version marker decides what happens: no hook
is installed, an older guard is replaced, a same-or-newer one is left alone, and a hook without
the marker fails preflight naming the file. The hook refuses a commit on a `phase/*` branch unless
`DEV_PHASE_BRANCH` names that branch. The run loop sets the variable on every session it
dispatches or nudges onto a branch of its own in the spec tree, and on its own commits there.
A refused session is told to wait outside the hook while a phase holds the tree: unstage, then
commit again in the background under `flock -s` on the spec-tree lease. When no run holds the
tree, it is told to stop and tell the operator.

Why: the lease covers only the loops' own sessions. In AnsibleSpecs, slice 050's review
adjudication landed on `phase/053-P1` (2026-10-06), and a run-slice session for 050 in another
environment committed twice onto `phase/054-P1` while 054's driver held it (2026-10-07)
(AIWF-50).

Upgrade: every environment that shares a spec repo needs 0.9.86 before any of them runs preflight
on it. A run loop older than 0.9.86 sets no `DEV_PHASE_BRANCH`, so once the hook is in the shared
git dir, that loop's spec-repo phase has its writer refused on its own branch and told to wait
for the lease its own driver holds.

## 2026-10-09 — Every close_out.py write renders close-out.md, reading the Disposition lines back first (v0.9.85)

Every verb that changes the store — `append`, `note`, `strike`, `relabel`, `propose`,
`request-card`, `leave`, `rule`, `close`, and the loops' own appends — takes the report's
`Disposition:` lines back into the store, makes its change, saves, and writes `close-out.md`
from the result under the same lock. `render` and `rule` without an id are that write with the
render forced. The plan loop's exit render keeps its base-branch check, the one render with no
store write behind it; its exit-0 seed no longer renders before its commit, since the appends
have. Dispatches are unchanged: an agent commits the store, and the `close-out.md` its write
rendered waits for the next commit of the report.

Why: no writing verb rendered, so the page lagged its store. After `rule <id> --words`, the
next `render` read the stale `Disposition:` line back as the operator's and put the old ruling
back on the entry; after `append` or `note`, a role committing the report committed a stale
`close-out.md`. Two reports from AnsibleSpecs, 2026-10-04 to 06, the second from slice 050 on
dev 0.9.79 (AIWF-45).

## 2026-10-09 — Every dispatch prints what close_out.py enforces: the labels each kind carries, how they pair, and note's and strike's arguments (v0.9.84)

The close-out dispatch line every role gets — executor, reviewer, consult, test agent, doc
writer, wrap-up, plan writer and plan reviewer — prints the labels each kind carries, rendered
from the tables `append` refuses by, the one line on how `--consequence`, `--impact` and
`--signal` pair, and the arguments of all three verbs it names (`append`, `note`, `strike`)
from the tool's parser, where it printed `append`'s alone. The doc-phase and wrap-up prompts no
longer repeat `note` and `strike` under it, and the completion consult keeps its `--reason`
and `--by` words but no hand-typed command shape. `--for` says in its help and its refusal
that it names another slice still to run, never the slice being run, and the refusal names the
running slice as that.

Why: four refusals in four runs, KubeCoder and AnsibleSpecs, 2026-10-03 to 06 (dev 0.9.78 and
0.9.79 among them), each a call the printed usage made look fine — `--for` naming the slice
being run, a decision without the labels its kind carries, `--signal none` over `--impact
degraded`, and `note` without `--by` from both the executor dispatch and the consult prompt.
`strike`'s `--by` stays optional; the line prints it as `[--by BY]` (AIWF-44).

## 2026-10-09 — /dev:plan-slice creates a slice's new repo with a seed manifest in its first commit (v0.9.83)

A repo the slice creates is created by the planning session before the plan loop runs, on the
operator's go: its first commit is built locally in `/work/scratch/<Repo>` — the README and a
seed `.kubecoder/project.yaml` whose `test` needs no file in the repo, proven with `kc project
test` — and pushed with `gh repo create <owner>/<repo> --private --source . --push`. The clean
clone is the one the driver adopts; the phase that builds the repo replaces the seed.

Why: a session that ran `gh repo create --private --add-readme` left a README-only repo, and
`run_loop.py run --dry-run` refused its `github:` phases — "no deterministic gate, and no
driver ruling waives one". Planning paid a question round or a pre-run operator action for
the seed (AnsibleSpecs slices 034 and 053), and the other way out, a repo-wide `gate` ruling,
drops the repo's tests from the run's sweep. 053's seed, a `helm template` of the pinned
upstream chart, is the shape. A phase declaring the repo it creates, so the driver resolves it
at phase start, is not part of this (AIWF-43).

## 2026-10-08 — /dev:inbox reads the operator's new actions; /dev:triage takes the pre-filtered batch by default (v0.9.82)

`/dev:inbox` pulls the operator's actions still in the intake queue's state, not every open
action whatever its state; one in any other state is read only under a hand-back mark. A kept
action is left as it is — it no longer moves into an accepted state — so the next sitting shows
it again. `/dev:triage`'s default batch is the project's pre-filtered state; the whole intake
queue is the batch only when the operator says so.

Why: operator actions are filed into `New` like any card; the convention's "`Type: Operator
Action` in State `Accepted`" was a rule nobody filed by. The operator moved every open action to
`New` and asked that the inbox look only at those, "for now". The triage default follows the
inbox: the intake queue is the card pass's, and what is slice-shaped reaches triage as the
pre-filtered batch — the operator names the batch at every run anyway ("Everything in New",
"Everything in Accepted").

Companion change outside this repo: youtrack-usage 0.10.10 (KubeCoderConfig) gives the action
queue no state, has `/triage` pull from `Accepted` by default, and drops `Type: -{Operator
Action}` — which lets slices and epics through a pull by state — for the rule that such a pull
names its type.

## 2026-10-08 — /dev:inbox: every project's tracker inbox sorted with the operator, ahead of triage (v0.9.81)

A new skill, tracker-only and project-less: no preflight, no spec repo, runs from any
environment. It pulls every project's intake queue, every open card the host's unattended pass
handed back under a mark, and the operator's own action queue; reads them as written; and puts
them to the operator in one chat message in triage's shape — each card on a line under where it
goes next: left for the pass, pre-filtered for a slice, theirs, closed, deferred — with the one
act or answer each held-back card waits on. Their rulings go onto the cards as dated comments,
and the moves with them; nothing else is written: no slices, no code, no Solution Known mark
(ruled "forget about Solution Known for now" — the mark and the sweep stay triage's).

Why: the nightly card pass (`pvginkel/Automation`) had tagged 22 cards `Requires Operator` in
eleven nights, 10 still open, and the inbox held 50 `New` tasks across thirteen projects the pass
had not judged. Read against their hand-back comments, the held-back cards were not mislabelled:
one waited on a blocker that had since closed (FN-14), two on a token only the operator can mint
(ANS-251, ICOMSRV-2), one on a word from the operator (ANS-196), the rest were slice-sized or
theirs — but the mark is terminal by design ("the operator clears only to overrule the pass"),
nothing names what would bring a card back, and nothing re-reads one. The operator's action queue
(25 open, 23 of them `Accepted`) goes through the same sitting: "a lot in there is just stuff I've
delayed; good chance it can be actioned if I have some time."

The states after a sitting, settled with the operator: `New` is the pass's queue — a card the pass
can take stays there, its mark off, the ruling on it; the pre-filtered state is slice input, the
project's `/dev:triage` batch, which the pass does not read; a mark means *waits for the
operator*, and the inbox sets or clears one on their ruling. No new tag: a card in `New` without a
mark is the pass's already. Not Solution Known: none of the held-back cards failed on that
litmus's axes — they failed the pass's (a secret, a blocker, two environments) — so writing
criteria would have moved none of them.

With it: `project-contract.md` § 3 gains the unattended pass and the hand-back mark as workflow
words; `/dev:triage` step 1 names the inbox as how a batch gets pre-filtered. Companion changes
outside this repo: the card pass's hand-back now ends with what has to happen before it can take
the card (`in the lane once …` / `waits on <card>` / `not for this pass: …`) and reads an inbox
ruling as part of the ask; youtrack-usage says who sets and clears a mark, where the pass's lane
is written, and that the inbox is the one session that presents operator actions.

## 2026-10-07 — the prompt audit re-run on Opus 5.5 and Sonnet 5.5 (v0.9.80)

AIWF-42. The `prompt-audit` re-run the model change owed: the `opus` alias now resolves to
`claude-opus-5-5` (since 2026-09-22) and `sonnet` to `claude-sonnet-5-5` (since about
2026-09-30); `fable` is `claude-fable-5-1`, unchanged since the 2026-09-09 run
(`docs/research/platform-cost-read-2026-09-09.md` § 3.2, applied in 0.9.33). Nothing in the
plugin was written for the old models' behaviour: no laziness or thoroughness boosters, no
tool-discouraging text, no self-check scaffolding, and 0.9.33's length lines and delegation
bound still hold on 5.5. What the audit found is drift since 0.9.33, five places where a
prompt says something the contract no longer does:

- the plan-reviewer's `Target:` rule and the plan-doc nudge list the Target forms without
  `github:<owner>/<repo>` (0.9.54), so a literal reader could flag or "fix" a valid one;
- the close-out dispatch line and `close-out.md` § The labels said an author never states what
  should happen to an entry, while `append` requires a proposal from an action, a decision or
  an improvement (0.9.70); they now say an author never says where an entry goes, and that
  what it would do is its proposal;
- the executor prompt and `plan-loop.md` described the done-record in its one-part form; both
  now point at the plan template's two-part shape with the `Later phases:` list the digest
  reads (0.9.17);
- `/dev:slice-dag` dispatched its Explore agents "on Sonnet", against the standing ruling of no
  model pin for Explore; the pin is gone.

Not applied, by ruling: the incident stories in `run-loop.md`, `/dev:plan-slice`'s two leftover
capitalised MUSTs, and the consult's `summary` field asking for "your reasoning".

## 2026-10-06 — the doc phase rebases its own sibling commits onto a moved origin before pushing (v0.9.79)

AIWF-41. When the doc phase pushes the commits it left in the slice's other repos, a base that
has diverged from its origin is now rebased onto `origin/<base>` and pushed, instead of bailing
`blocked`, when every commit only the local base carries is the run's own. The ladder records
each such repo's base when it begins (`doc_phase.sibling_heads`), so the doc-writer's commits and
any the wrap-up landed there count as the run's. Origin carrying the recorded commit proves
nothing else local is among them. The base must also be checked out there, on a clean tree, and
nothing is gated again, the same as the primary's landing. Any other divergence, a run whose
record predates this, and a rebase that conflicts (aborted first) still bail `blocked`. A push
that loses another race with CI fails as git's own error, and `--resume` runs the stage again.
The rebase sits at push time because CI's write can land after the writer starts. Ansible slice
040 hit it: the test phase pushed DockerImages, the image-pin bot committed to
ElasticsearchDeploy's main, and the docs commit on the stale local main needed a hand rebase and
a resume. It recurs on every slice that pushes an image and documents the deploy repo it pins
into.

## 2026-10-05 — the close-out skill and contract describe the page 0.9.73 renders (v0.9.78)

AIWF-39. 0.9.73 put an entry's body, newest note, `Triage:` and `Provenance:` back on the page,
and two places still described 0.9.70's three-line page. `/dev:close-out` step 5 now presents
each entry that comes to the operator whole, as the report shows it, with nothing left out and
nothing summarised; `close_out.py show` stays the answer for every note and mark.
`plugins/dev/docs/close-out.md` says the same in its opening, in § The report (which also gives
a closed entry its consequence, labels and evidence and a struck one its reason, as 0.9.73
renders them) and in its entry rules, where the headline, the proposal and the consequence
still lead the entry and must stand without the body. Prose only; the rendering is unchanged.

## 2026-10-05 — a run refuses to start without the services its Targets' environments declare (v0.9.77)

AIWF-38. The same check as 0.9.68 carries over from tool containers to services. At startup, fresh
or `--resume`, right after the tool check and before setup, the run loop reads the `services:`
list of each Target repo's own `.kubecoder/config.yaml` (`- <service>` and `- use: <service>`,
line-scanned). It holds those against the services `kc env describe` says the pod runs. A service
missing bails `missing_services` (exit 4), naming each service, the config.yaml that declares it
and the `- <service>` line to add under the host's `services:`, or, if the host already declares
it, that `kc env restart` applies it. Every declared service counts, and the per-verb waiver
exempts a repo as it does for tools. The plan loop checks at GO, `--dry-run` lists it as a problem,
and a phase gate that goes red in a repo whose declared services the pod does not run bails with
no fix round. A missing service leaves no fixed line in a gate log, so the declaration is the
test. Ansible slice 036's P14 targeted ElectronicsInventory from an environment without its
`postgres` and `s3storage`. Setup and tests failed on `localhost:5432` and `:9000`. The executor
handed back `done` saying the gate could not run there, the driver ran it again, and it
dispatched a fix round that could only return `blocked` (`plugins/dev/docs/run-loop.md` §
Protocol invariants).

## 2026-10-05 — the reviewer dispatch lists a phase's declared review set, flags an empty one, and names where its gate ran (v0.9.76)

AIWF-37. A phase may declare `Review: <file>` under its `Target:`: a slice-relative file of
clone and commit pairs, one per line, for work its Target's diff cannot show. The driver records
the file's pairs when the phase starts, and the code-reviewer dispatch lists those the phase
added or changed as `git -C <clone> show <sha>`, one each. An empty Target range with no
`Review:` line, and a `Review:` file that yields no new or changed pair, are stated to the
reviewer as such rather than handed on as a range. The gate paragraph names the suite and the
repo it ran in, and with a review set adds that no suite ran in the review set's repos. Ansible
slice 036 (Target: root, the work unpushed commits in 13 `/work/scratch` clones kept in its
`migration-ledger.md`) sent P4 and P8 the empty range `3f277a5..HEAD`; the reviewer found the
work only through `state.json`, the plan and its attachment, and P8's dispatch said the gate
"ran GREEN on this exact commit" about Ansible's root suite, which the phase did not touch
(`plugins/dev/docs/plan-template.md`, `plugins/dev/docs/run-loop.md` § The per-phase round).

## 2026-10-04 — preflight names the installed loop when the session's plugin copy is stale (v0.9.75)

AIWF-33. `preflight.py --for plan` and `--for run` compare the plugin copy they run from with the
installed one, as the loops' own guard does (`run_loop.stale_plugin`, shared now). On a
difference they still pass, and print last one line naming the installed `plan_loop.py` or
`run_loop.py`; `/dev:plan-slice` and `/dev:run-slice` launch and relaunch from that path for the
rest of the session. Unknown versions print nothing. Two Ansible launches had passed preflight
from 0.9.60 and bailed `plugin_version` at once against 0.9.61 and 0.9.62, each a wasted launch
and a notification round-trip. The plan loop's relaunch needs no hand cleanup: it already
clears `plan_bailout.json` at startup and passes it in its cleanliness checks — a suite test
now holds that, and plan-slice says so (`plugins/dev/docs/preflight.md` § Notes on the plugin
check).

## 2026-10-04 — the run loop sets up each Target repo before the first dispatch (v0.9.74)

AIWF-32. At startup, fresh or `--resume`, right after the tool check, the run loop runs a bare
`kc project setup` once in each Target repo that carries a `.kubecoder/project.yaml` (the repos
the tool check holds), output in the slice's `setup/<repo>.log`. A red setup, or one past its own
900 s timeout, warns and the run goes on — the gate decides. Two runs had met a gate red on
install state, not on the change: Architecture slice 034 P11 (`No module named 'click'`, a
sibling Target never set up) and KubeCoder slice 238 P1 (`No module named 'croniter'`, a venv
behind its lockfile); `kc project setup` fixed both in about a minute
(`plugins/dev/docs/run-loop.md`).

## 2026-10-03 — an entry that comes to the operator carries its body, its newest note and its evidence (v0.9.73)

0.9.70's three lines were too few to rule from: on Ansible slice 036 the operator could not
tell what "A4 — Settle V25 after each job's next scheduled run" was, its Consequence and
Proposal were the plan loop's boilerplate, and the note saying A3 was already settled was not
on the page. Rendering only; nothing changes in what authors write
(`docs/rationale/reporting.md` § Triage at the source).

- **The ask form** (Comes to you, Card requests, For the wrap-up, Unlabelled) shows, under the
  heading, the body whole, the Proposal, the Consequence, the newest note as `**Latest**` (who,
  when, how many notes), then `**Triage:**` and `**Provenance:**` again, the Route and the
  Disposition line.
- **An owed-after action** is headed `Settle <Vnn> (<area>) after <owed_after>` from
  `verification.json`, the wait in full; its Consequence and Proposal, the same on every one,
  stay in the store.
- **A Route that only names the kind** (`to you — an action`, `— a decision`, `— an
  improvement`) leaves the page; a risk's, which says why it came, stays.
- **A closed entry** shows its Consequence unless it says none, and its Triage and Provenance.
- **A struck entry** in the Record shows its reason up to the first `; `, at most a couple of
  lines; `show` prints it whole.

## 2026-10-03 — every Opus role runs at `xhigh` again (v0.9.72)

0.9.71 is withdrawn: the dispatched Opus roles — plan-writer, plan-reviewer, code-writer,
code-reviewer, doc-writer, wrap-up and every consult — run at `xhigh` again, set explicitly
from the `MODELS` tables in `plan_loop.py` and `run_loop.py`. `high` ran four slices (Ansible
038, 040, 041, KubeCoder 240) and the operator's tests of the results were not positive: "top
model + xhigh is the sweet spot" (`docs/research/model-effort-read-2026-10-03.md`). The effort
stays uniform; nothing else changes.

## 2026-10-03 — every Opus role runs at `high` effort (v0.9.71)

The operator's ruling: the dispatched Opus roles — plan-writer and plan-reviewer in the plan
loop; code-writer, code-reviewer, doc-writer, wrap-up and every consult in the run loop — run
at `high` instead of `xhigh`. One uniform effort still, set explicitly on every dispatch from
the `MODELS` tables in `plan_loop.py` and `run_loop.py`; no tiering by round, phase or shape.
The test-agent is unchanged (Sonnet, no effort passed), and sub-agents still inherit from the
session that dispatches them.

## 2026-10-02 — what reaches the operator is the ask, the proposal and the consequence (v0.9.70)

A close-out entry that came to the operator was shown in full — body, every note, `Triage:`,
`Provenance:` — and the ask was buried: FieldnotesApp slice 003's I1 reached them under four
paragraphs from three authors with its question in none of them, and its A1 was an action with
`Consequence: none` and nothing to do. Across the eight reports since 0.9.57, 11 of the 23
actions that reached them ended with nothing for them to do (AIWF-34;
`docs/rationale/reporting.md` § Triage at the source has the read). The operator's direction:
drop the evidence and the prose and get to the point, as the Fieldnotes triage card does; the
evidence stays in the store.

- **An entry carries a `proposal`**: what its author would do about it and why, in a sentence
  or two, in a ruling's words — `append --proposal`, required for an action, a decision and an
  improvement (the tool refuses them without). `propose` gives or replaces one, the one before
  kept as a note; `request-card`'s text becomes the entry's proposal. The wrap-up gives a risk
  its proposal where the author gave none or the code says otherwise; the close-out session
  gives one to whatever comes to the operator without.
- **The report shows three lines.** What comes to the operator is its heading (the ask), its
  `Proposal:`, its `Consequence:`, the `Route:` and the `Disposition:` line — no body, no notes,
  no `Triage:`, no `Provenance:`, no folds. A closed entry is its heading and the ground of the
  close; the record is headings. `/dev:close-out` presents the same three lines and nothing
  else, and a word of assent on an entry is a ruling for its proposal.
- **`show <id>` prints an entry in full** — body, notes, labels, marks — and is how the wrap-up,
  the close-out session and a card filing read one. The report is written for the operator
  alone; the store is the record, as it was.
- **The headline is the ask for every kind**: an action is one imperative that something waits
  on — an "if" is a decision, a fact nobody has to act on is not an entry; an improvement's
  headline says what it proposes, not the symptom (`docs/close-out.md` § The labels, which
  `close_out.py labels` prints to every author).
- **The driver's scratch-clone entry is an event in the record**, not an action: the close-out
  session removes a clean, level clone itself. The plan loop's seeded actions carry proposals.
- Ratifications — a decision with no consequence either way, nine of the fourteen decisions in
  those reports — keep coming to the operator, on their word: "Bring them to me. I'll come back
  if it bothers me."

## 2026-10-01 — the run loop runs detached; the session checks on it every 55 minutes (v0.9.69)

`/dev:run-slice` launched `run_loop.py` with the Bash tool's `run_in_background`, which the
harness kills at 2 h whatever the session asks. Three runs met it on 2026-09-30: Ansible 034 mid
doc phase, KubeCoder 237 ten seconds into its test phase after 28 minutes on the devlock, Ansible
035. A kill left no exit code and no `bailout.json`, a `run.lock` note naming a dead pid, and an
in-flight session for the resume to reattach — Ansible 034's doc-writer read its cut transcript
as its outcome and handed back `blocked` within 18 seconds, losing ten minutes of survey to an
extra bail (AIWF-29; the plan and its rulings are
`docs/research/detached-loop-plan-2026-10-01.md`).

- **`run … --detach`**: the driver detaches itself and returns once it holds the slice, with its
  pid and the `wait` command to run next — or with the driver's own refusal and exit 2. The run
  is unchanged.
- **The exit lands on disk**: every exit writes `state.json`'s `exit` (`code`, `ts`) last, after
  `bailout.json`; a `--resume` clears it. A run gone without one was killed from outside, and the
  resume logs that, with the dead driver's pid and start, before it takes the lock.
- **`wait <slice> [--for S] [--from OFFSET]`**: blocks up to 3 300 s — inside the hour the
  session's prompt cache lives — and answers 0 ended (the run's code; the bail's reason,
  question and details), 5 still running (stage, the session in flight against its cap, the
  log's last-line age) or 6 gone with no exit. Each answer carries the driver's own log lines
  since the previous check, at most 40, the in-flight session's latest narration, and the next
  command. Liveness is the `flock`, never the pid.
- **The session gives the operator a status update at every check** — a few lines in chat, not a
  notification — and re-arms; it reads `log.txt` only when the log has been silent for over an
  hour with nothing in flight. Exit 6 relaunches `--resume --detach`.
- **`stop <slice>`** sends the detached driver SIGINT — exit 130, leases released, the in-flight
  session left for the resume. The loop outlives the session that launched it; stopping the
  `wait` stops only the wait.
- **The reattach prompt** says the interruption came from outside and is not an outcome: what the
  transcript and the tree hold stands, and `blocked` is never the answer to having been stopped.
  A driver-side guard against a fast `blocked` after a reattach waits until the pattern returns.

## 2026-10-01 — a run refuses to start without the tool containers its Targets' manifests call (v0.9.68)

FieldnotesApp slice 001's P6 (a FieldnotesDeploy chart change) ran in an environment without
`aac-tools`: `kc project test` failed at `cexec aac-tools gen-architecture` after ten minutes of
writer work, the phase handed back `blocked`, and the fix — a `- use:` line in the host's
`.kubecoder/config.yaml` and `kc env restart` — ended the session that would have resumed the run.
Ansible slice 033 bailed at the loop-tail sweep on KubeCoder's lint and build rows for missing
`python`/`frontend` and needed `accept` rulings; slice 034 met the same at plan time (AIWF-24,
six reports).

- **Both loops check before they start**: the run loop at startup, fresh or `--resume`, once
  the plan's Targets resolve and before any dispatch (the repos in `state.json`'s `bases`
  included on a resume); the plan loop at GO; `--dry-run` lists it as a problem. Each Target
  repo's `.kubecoder/project.yaml` is scanned for `cexec <tool>` calls — a text scan, never a
  parse of the manifest; a call guarded by `! cexec … ||` or `if cexec …` does not count — and
  held against the tool containers `kc env describe` says the environment runs. A tool missing
  bails `missing_tools` (exit 4 — the operator's, since the restart ends the session), naming
  each tool, the manifest that calls it and the `- use: <tool>` line to add — or, where the host's
  config.yaml already declares it, that the pod predates that commit and `kc env restart`
  applies it. A `kc env describe` that fails passes with a warning: the check never holds a loop
  up on its own bookkeeping.
- **Waivers hold**: a repo whose gate the plan's `## Driver rulings` waive for every sweep verb
  on every component — `gate` for test, `accept` for lint and build — is not held to its tools.
- **Met mid-run anyway** (`cexec: tool "X" is not available` in a log): a sweep row or a
  doc-gate verb is `unrunnable` — not red, like a row that ran nothing — and a phase gate bails
  `missing_tools` instead of spending fix rounds against a tool that is not there.

## 2026-10-01 — `Target: root` gates the whole repo, once; dispatches say what kc's exit 3 means (v0.9.67)

- **A root phase's gate is two steps**: `kc project test --project root`, and when that ran
  nothing (exit 3, a root that declares no `test:`) bare `kc project test` from the same repo
  root — every component once — whose outcome stands. Root's own `test:` is what a manifest's
  author made the whole-repo gate (KubeCoder's `root` is the uv workspace; bare there would also
  run the Go and TypeScript suites for a Python-only phase); a root without one (FieldnotesApp,
  on purpose — its CI runner runs both component suites itself) passed every root phase
  unverified. No suite runs twice either way (AIWF-26). `state.json`'s phase record gains
  `gate_cmd`, the command whose outcome stands; the reviewer's gate line and a fix round's
  prompt name it; the second run appends to the same `gate_r<n>.log`.
- **Every dispatch that names a `kc project … --project <component>` gate** — the executor's
  gate hint, the wrap-up's repo rows — says that exit 3 is kc's "nothing ran", not red: the
  component declares no statement for the verb, and the agent says what it checked instead.

## 2026-10-01 — pushing to production is the slice's; running a promotion pipeline is the operator's (v0.9.66)

The test-phase dispatch carried a fixed `prd stays operator-gated; nothing here touches it`,
which contradicted every project whose only deployment is production (FieldnotesApp slices 001
and 002 met it, AIWF-28). The operator's rule, written down as they put it: a slice is expected
to push to production wherever the project's deploy path is a push; what is operator-gated is
running a promotion pipeline — assume a project has one wherever it has more than one stage,
unless its deploy-operations doc says the stages are separate environments with nothing
promoted between them (Keycloak's two are two environments, not a promotion).

- `run_loop.py`'s `PRD_LINE`/`PRD_RULINGS_LINE` state that rule; a `- prd <target> — <why>`
  driver ruling now authorizes the test phase to run the promotion pipeline for the target — a
  push never needed one. `docs/run-loop.md`, `docs/plan-template.md`, the run-slice skill's
  note and the plan-slice skill say the same; the doc-writer's "prd is never yours" is gone
  (it never pushes anything, which rule 8 already says).

## 2026-10-01 — `close_out.py`'s usage lines lead with the report (v0.9.65)

- The usage lines every dispatch carries (`close_out.verb_usage`, rendered from the parser) put
  the positionals right after the verb, by their metavars: `close_out.py append <close-out.md>
  --kind {…} --headline …`, `close_out.py strike <close-out.md> <id> --reason …`. argparse's
  positionals-last order ended every line in a bare `slice`, and five reports from four roles
  on 2026-09-30 had agents type `slice` or a trailing `033` literally (`error: unrecognized
  arguments`) or put the id first (`Error: slice directory not found: P1`) (AIWF-27). The
  reordering is the parser's own usage, so `--help` and argument errors read the same way.
- The completion consult's prompt spells its strike example out in full — `strike <close-out.md>
  <id> --reason … --by …` — and `docs/close-out.md`'s `note` example names the report too.

## 2026-10-01 — a spec-repo phase survives the reviewer's `git add -A` and its own resume (v0.9.64)

KubeCoder slice 238 P5 and Ansible slice 035 P5, both with the spec repo as `Target:`, bailed
`protocol_failure` four and two times over one cascade (AIWF-30): the code-reviewer's commit
swept the driver's run record (`phases/P5/code_review_r1.md`, `review_result_r1.json`) onto the
phase branch with its close-out entry, the driver bailed on finding it there and told the
operator to rewrite the branch, the bail's `git checkout <base>` unlinked the live record, and
then every `--resume` appended its stop event to the base's working-tree `close-out.json` before
checking the phase branch out — refused by git while the branch's copy differed. Recovering took
hand `commit-tree`/`update-ref` rewrites, and a rewrite moved the content commit's sha so the
next resume bailed `lost_work` on `reviewed_head`.

- **The fence rides every dispatch that commits into the tree holding the record**: the
  reviewer prompts and the consult prompt carry the executor's bookkeeping note (stage by name,
  never `git add -A`) when the phase branches the spec repo.
- **A record found committed on the phase branch is taken back out, not bailed on**: `git rm
  --cached` of the swept paths and one removal commit by pathspec, before the checkout at the
  merge and at a bail — the branch's commits keep their shas, the untracked files survive the
  checkout, and history carries a snapshot of the record under the merge, which is harmless.
- **The stop events are entered at the resume's first dispatch**, once the spec tree is on the
  branch that dispatch works on (and once more at completion for a resume that dispatches
  nothing), so in a spec-repo phase they ride the phase branch and `_commit_slice_edits` commits
  them with the phase; appended at startup they refused the branch's checkout.

## 2026-10-01 — a close-out decision entry asks its question (v0.9.63)

- `docs/close-out.md` § The labels: the one rule a decision had, "a decision states its
  choice", let three entries in one report be written as accounts of what the writer did, with
  the alternatives somewhere in a paragraph and `Consequence: none` under each — the operator
  had to ask "what's the decision?" on each (AIWF-31). The rule now gives the shape: the
  headline is the question; the body opens with what was chosen and whether it has shipped,
  then the options one line each, the one in effect marked, each with what switching to it
  would cost; `Consequence:` stays what is experienced while the choice in effect stands. A
  ratification says so and offers keep or revert. `close_out.py labels` prints the section, so
  every author reads it before their first append; `append --headline`'s help says the same in
  a clause, and `docs/close-out-template.md` § The entry shows a decision in full.

## 2026-10-01 — planning-time `file:line` citations go in the criterion's description (v0.9.62)

- `agents/plan-writer.md` and `docs/plan-template.md` § verification.json now say where a
  `file:line` citation the plan-writer verified goes: the criterion's `description`, with
  `evidence: []` left for the test phase. The contract asked for the citation and shaped an
  `evidence` array while saying `evidence` stays empty at planning time; one plan-writer
  rewrote verification.json over it (AIWF-25).

## 2026-09-30 — `slice_cost.py` prices Claude Sonnet 5.5 (v0.9.61)

- `PRICES` gains `claude-sonnet-5-5`: $2 input / $10 output per MTok, cache reads $0.20 (the
  default 0.10×), cache writes at the usual 1.25×. Sessions on it — the `sonnet` alias the
  always-Sonnet agents pin now resolves to it — priced $0 and were flagged unpriced before.

## 2026-09-30 — the triage status document is one chat message (v0.9.60)

The status document `/dev:triage` wrote for the operator's pass — one block per item with its
label, the justifying quote, a `Note:`, the card's text inlined, a `Ruling:` line to write on,
grouped by verdict — is gone. Read across the last twenty runs
(`docs/research/triage-read-2026-09-29.md`): of 181 items the operator wrote a bare "Agree" or
nothing on 89 of the 109 that carried no question; every substantive ruling answered a question
or moved an item between fates; the labels predicted nothing about what was culled (2 of 12 nit
picks, 2 of 12 majors); the 12.7k-word document was ruled within 28 minutes of its commit; the
slice scheme, the one thing the operator steered in half the runs, was never in the document.
Their own read: "I hardly read them."

- **One chat message carries what the document held**, however long the queue: every item on
  one line under its proposed fate (a slice, Solution Known, operator actions, close, later —
  the fates the skill already had), the questions numbered with the fact each turns on and a
  recommendation, the proposed slices with a phase estimate. No card text, no label, no note:
  the operator opens a card when they want it. "Go" approves the scheme; the rest is answered in
  their own words, and those words ride into `slice.md` verbatim as before.
- **Gone with the document:** the rubric and its five rules, the justification quotes, the
  `Note:` lines, the label half of the ruling vocabulary (`answer` / `override` / `remark`), the
  two-half seam with its pass-boundary commits, the per-group composition sub-agents and the
  verdict-line diff, and `triage_verbatim.py` with its suite — it repaired what the operator's
  editor did to the document on save, and nothing is edited now. A run that stops before filing
  appends the rulings it has to the dump, under a `## Rulings` heading; the next run reads them
  there, and the tracker still carries no verdict.
- **Unchanged, at the operator's scoping** ("the only thing that changes is the format"): the
  collection and the verbatim dump (the archive `slice.md` quotes from), the standing-decisions
  check (now a numbered question), the questions-from-memory rule, the research sub-agents, the
  routes, the seven-phase grouping rule, the Solution Known litmus and the sweep floor, the
  filing and the close-out. The guard on `Invalid` survives as a guard on a proposed close: the
  source's words, an operator ruling or a research verdict, never the session's belief.
- The read's tool is `docs/research/tools/triage_readout.py`, its classification
  `docs/research/data/triage-rulings-2026-09-29.json`.

## 2026-09-29 — the driver dispatches the wrap-up, and it never fails a run (v0.9.59)

The third of the three versions of `docs/research/close-out-triage-plan-2026-09-29.md`. With
it the wrap-up runs in every slice, in every project. It has no switch.

- **The wrap-up runs after the doc-writer's session and before the gate sweep**, so one
  landing carries both. When nothing waits for it, it is skipped. A project that runs no doc
  phase still runs it.
- **Its commits sit on a branch of their own**, `phase/<NNN>-wrap-up`, in every code repo the
  slice touched and the plan does not hold. The driver gates what it committed: the primary
  repo in the doc phase's sweep, every other repo with the gate a phase there gets.
- **It never stops a run.** A timeout, a missing verdict, a `blocked`, or a gate that is red
  with its commits and green without them leaves all of its commits out of the landing, takes
  the store back to where it stood, enters the failure in the report as an event, and the run
  goes on. The close-out session then finds the entries waiting and dispatches it.
- The session leaves a `history` row whatever its outcome, so `slice_cost.py` prices the
  role. The run header says whether the wrap-up landed or was left out.
- **Its first run against a repository is the first live slice.** The suites fake every
  session. The first slice is looked at before the second runs: its commits, what it asked to
  card, what it took back on a red gate, what it left, its price. If that look goes wrong, the
  remedy is a fix, or this version reverted, pushed before the next slice runs.

## 2026-09-29 — the wrap-up: what is decided and safe is fixed, the rest asked for or left (v0.9.58)

The second of the three versions of `docs/research/close-out-triage-plan-2026-09-29.md`.

- **A new agent, `dev:wrap-up`, works on what the table gives it.** It does what the operator
  asked for by hand, "fix inline please". It fixes what is decided and safe: the edit, the
  gate, one commit for the entry, a strike naming the commit. It asks for a card where a likely
  problem is more than it can fix responsibly. It gives the label an author could not, and the
  labels of an entry that has none. The rest it leaves, and says why.
- **Its bar is the residual sweep's litmus**, calibrated on the same class of work: fully
  decided, corrected in place, no added behaviour, nothing on timing, stored data, wire
  contracts or secrets. A fix whose proof needs a deploy is not its to make, and a repository
  the plan holds is not its to touch.
- **It is the one exception to "append only"**, for the entries the table sends it and for
  fixing alone. What the table closed stays live until the operator closes the report. No card
  is filed without their word.
- **Before a close stands on an entry that breaks a flow, it checks the label the close rests
  on** in the code: the trigger, or the signal. Under a risk that comes to the operator it
  notes what the code shows.
- **No reviewer reads its fixes.** A review would write advisory findings, and those are
  entries for a wrap-up. Its assurance is the bar, the gate, and one commit per entry.
- **`/dev:close-out` dispatches it when entries wait**: a run that stopped before its end, a
  report an older plugin wrote. It presents what comes to the operator meanwhile.
- It is pinned to Opus in its definition, so a close-out session on another model cannot move
  it. The plugin ships eleven agents.

## 2026-09-29 — the close-out report is triaged at the source: labels, a table, a store (v0.9.57)

The first of three versions that build `docs/research/close-out-triage-plan-2026-09-29.md`,
ruled by the operator on 2026-09-29 and pushed together. The plan has their words, the evidence
and the decisions; `docs/rationale/reporting.md` § Triage at the source has the why.

- **The author of an entry says what it is.** Every entry carries labels: its kind, what has to
  happen for the problem to show, what is then experienced, whether it then says so itself,
  what is decided about the fix, and where the fix lives. An improvement has labels of its own:
  who is better off, when that is felt, whether it adds, adjusts or removes. `close_out.py
  append` takes them and refuses an entry without them, or with an impact that contradicts its
  own `Consequence:` line. `close_out.py labels` prints what each label means. In doubt the
  label is `unknown`.
- **A table in the tool routes every entry from its labels**: to the operator, to the wrap-up,
  closed, or to the record. No author chooses a disposition. An action and a decision always
  come to the operator. What is severe or graded major is not closed for being unlikely. What
  fails loudly on an ordinary condition is closed. An improvement of the workflow is refused as
  an entry and goes to Fieldnotes. The policy is the operator's, one for every project.
- **The record is `close-out.json`; `close-out.md` is rendered from it.** The route is computed
  at every render, so a corrected label routes the entry again. Both files are committed. A
  report written before the store existed is imported on first touch; its old Bugs and
  Suggestions have no labels until somebody gives them.
- **The report is ordered by what is asked of the operator**: what comes to them and the card
  requests in full, what the table closed with its body folded and its labels in view, the
  record last. Every entry shows its labels in words (`Triage:`) and where the table sent it
  (`Route:`). Ids carry the kind's letter: `A` action, `D` decision, `E` event, `B` defect,
  `P` prose, `T` test gap, `I` improvement.
- **The Focus lines and the Summary are gone**, with the sheet at the head of the report and
  in the close-out card's body: the operator read none of them. The doc-writer writes nothing
  over the entries; the card's body is the report's path and its counts.
- **The operator rules in the session or on the `Disposition:` lines, both.** The session
  records their words with `close_out.py rule`; what they wrote in the file is read back by the
  entry's id, and a render never loses it. `close_out.py close` closes the report on their
  word.
- **`/dev:close-out` is rewritten around what comes to the operator.** It presents those
  entries in full and one line of counts for the rest. The handed-over triage and its sheet
  (0.9.38) are gone: the table sorts. `/dev:triage` takes from a report what came to the
  operator and is not ruled, and what they deferred.
- Both loops render the report when they stop, for whatever reason, and when they complete.
  The five section names the loops' own calls pass are taken as kinds, and the tool labels what
  a loop enters.
- Every environment updates its marketplace copy before its next slice is planned: an older
  `close_out.py` knows no store.

## 2026-09-29 — whoever fixes an entry strikes it; a round that passed is not an event (v0.9.56)

From the read of 99 close-out reports (`docs/research/close-out-read-2026-09-28.md`, R2 and
R3). The plan it was the first version of was replaced the same day; what follows it is
`docs/research/close-out-triage-plan-2026-09-29.md`.

- **The doc-writer strikes what its own commit resolved whole.** 58 live entries in 25 reports
  were already fixed when the report was handed over, 48 of them by the doc phase. It runs
  after the last consult, and only the consult could strike, so the entry carried a note
  ("Fixed in 1672029") and reached the operator as open work. They ruled "fix inline" on 13 of
  them. The reason on the strike names the commit. An entry the commit resolved in part keeps
  a note and stays live: four of the 58 were carded or folded for the half that was left. The
  doc-writer's dispatch carries `strike` among its verbs.
- **A round in which everything passed is not a Notable event.** About 40 of the 140 Notable
  events the operator ruled on were records of something going right, in a section that is
  progressed at 6 %. The test-agent's register and the section's charter now say so. The run
  header counts the rounds.
- A strike records a fix that was the striker's own work. It does not make the report a work
  list: phase agents still append only.

## 2026-09-29 — `/dev:close-out` leaves the slice card alone (v0.9.55)

- **The skill no longer offers to close the slice card.** The slice card stays where the run
  left it; moving it on is the operator's, after a review of their own. The skill leaves it
  silently. The close-out card is unaffected.

## 2026-09-28 — `Target: github:<owner>/<repo>` clones the repo into `/work/scratch` (v0.9.54)

AIWF-22 (the operator's idea, 2026-09-27; ruled 2026-09-28).

- **A phase can land in a repo the environment does not check out.** A sibling `../Repo` has to
  exist under `/work`, which meant a `repos:` entry in `.kubecoder/config.yaml`: the repo in every
  environment of the project for one slice. Ansible's slices 026 and 031 got around this with a
  hand clone and `Target: ../scratch/<Repo>`. Now `Target: github:<owner>/<repo>` has the driver
  clone the repo into `/work/scratch/<repo>`. From there it is a sibling path, gated by `kc project
  test` when the clone has a manifest. One helper, `tools/github_target.py`, serves the phase, the
  dry run (so planning clones it), the plan loop's held-repo name and preflight's sync. The sync
  covers the clones the workflow marked and leaves hand clones alone.
- **An existing clone is adopted only when origin holds all of it.** It is fetched and
  fast-forwarded. A dirty clone, a clone ahead of origin, a detached HEAD, a `phase/` branch, no
  upstream or a different origin is refused. A clone the run already records as one of its repos
  is only checked, so a resume over merged but unpushed phases works.
- **Refused:** a repo some `/work` checkout already has as its origin (use `../Repo`), and a
  manifest-less clone with no `## Driver rulings` gate line (a plan problem in the dry run, a
  `plan_doc` question at the phase). No `kc` verb lists an environment's declared repos, so the
  first check compares `origin` URLs rather than reading the manifest.
- The run leaves one Outstanding action per clone suggesting the operator delete it once the
  slice is on origin. The plan-writer uses the form only for a repo the environment does not
  check out, and says so in the phase.

## 2026-09-28 — the run loop will not start over an open pre-run action (v0.9.53)

AIWF-17 (a Fieldnotes report from JenkinsPipelineUtils, 2026-09-25; the operator's ruling on
2026-09-28: "Refuse to run a slice if it has pending actions").

- **A run waits for the operator's pre-run actions instead of finding them through a blocked
  phase.** Slice 027's first executor was dispatched while its close-out's A1 (push two toolchain
  commits, restart the pod) was still open. It failed its first `cexec` and handed back
  `blocked`. At startup, fresh or `--resume`, the run loop now reads the slice's own
  `close-out.md` and bails `prerun_action` (exit 4) on any live Outstanding action whose headline
  begins `Before /dev:run-slice`. The run-slice session puts the action to the operator, strikes
  the entry once it's done, and resumes. After-run entries, such as the plan loop's held pushes
  and owed criteria, don't stop a run. `--dry-run` lists the open entries without failing.
- The plan-writer and `close-out.md` now name that headline as the marker, which the 027 planner
  had only written by chance.

## 2026-09-28 — preflight retries git's ref race, roles get gitblit, `owed` is a verdict (v0.9.52)

AIWF-18, AIWF-19, AIWF-20 (Fieldnotes reports from Ansible, 2026-09-25; the triage's "yes" on
2026-09-26).

- **Preflight retries a fetch that loses git's ref-update race.** Parallel sessions in one pod
  fetching the same `/work` sibling hit `incorrect old value provided` four times in one day, and
  preflight called it "the environment's fault", sending the agent to check network and
  credentials. That error now gets three attempts (1 s, then 2 s apart). If it persists, the
  message names the race and says a rerun clears it. Other fetch failures are not retried and no
  longer assign fault.
- **Every dispatched role can search the estate's code.** `gitblit`, the read-only GitHub mirror,
  joins `fieldnotes` in `PROMOTED_MCP_SERVERS`. A slice ruling that says to use gitblit's
  `find_files` can now be followed as written; the Ansible plan-writer had fallen back to raw
  JSON-RPC against its HTTP endpoint.
- **A criterion owed after an operator action has a verdict of its own.** Once the test phase has
  earned what the run can prove of an `owed_after` criterion, its verdict is `owed`: not null,
  which reads as untested, and not the free text slices had been writing (`"owed to operator"`).
  The rule is in `plan-template.md`, and the test-agent follows it.

## 2026-09-28 — the close-out card carries a close-out mark (v0.9.51)

- **The reports still to work through are one query.** `/dev:run-slice` now gives the
  `[NNN] close-out: <slice title>` card the **close-out** mark, a flag like Solution Known that
  `project-contract.md` § 3 names and the host convention realises (the `Close-out` tag on this
  host). The mark stays when the card closes, so the open marked cards are the reports the
  operator has not finished.

## 2026-09-28 — operator rulings that bend the driver's rules, read from `## Driver rulings` (v0.9.50)

AIWF-23, with AIWF-21 folded in (Fieldnotes reports from ElectronicsInventory, Ansible and
AnsibleSpecs on 2026-09-26; the triage's "yes", refined with the operator on 2026-09-28 to key
the gate override per target).

- **A plan can now waive a gate, accept a red, or authorize prd.** In Ansible slice 030 the
  operator ruled "the Jenkins build is the gate" for a sibling whose suites need Postgres and
  MinIO, which that environment doesn't declare. Jenkins went green, but the driver's own gate
  spent three fix rounds that could only answer `blocked`, and the test phase's "a red row does
  not leave the machine" deadlocked against the same ruling. The ruling was prose, and the
  driver doesn't read prose. A new optional `## Driver rulings` section in plan.md is the
  ruling's machine-readable half, with a fixed vocabulary:
  - `gate <target> — <substitute> — <why>` waives the per-phase test gate, and the target's
    test rows in the sweep and doc gate. It is keyed per target so one bullet covers the phase
    gate and the sweep.
  - `accept <target> <verb> — <why>` makes a red sweep or doc-gate row non-blocking.
  - `prd <target> — <why>` lifts "prd stays operator-gated" for that target in the test
    phase's dispatch.

  Rulings are re-read at every point of use, and the sweep's red is worked out when a dispatch
  renders it. A ruling written at a bail therefore holds on resume, even over a sweep that ran
  before it. Each ruling becomes one Notable-events entry the first time it takes effect. A
  bullet the parser can't read is a structure error. `/dev:plan-slice` and `/dev:run-slice`
  write the bullet beside the prose ruling, as they already do for `## Push holds`.

## 2026-09-28 — the loops refuse to run under a different installed plugin version (v0.9.49)

AIWF-16 (a Fieldnotes report from KubeCoder slice 233's plan review; the Fieldnotes triage of
2026-09-25, "yes").

- **A loop no longer drives agents from another plugin version.** A loop keeps the version it
  was launched from, but the agents it spawns load the installed plugin. A 0.9.43 plan loop drove
  a 0.9.47 plan-writer, ignored the `owed_after` it wrote, and never seeded the Outstanding
  action the plan promised. Both loops now compare their manifest's version with
  `~/.claude/plugins/installed_plugins.json` at startup and before every dispatch. On a
  difference they bail `plugin_version` (exit 3) and name the installed `tools/` path to relaunch
  from, because the launching session's `${CLAUDE_PLUGIN_ROOT}` is the stale copy. A missing
  file or entry passes.
- **Unknown `verification.json` keys bail.** An item key outside plan-template.md's schema is a
  `protocol_failure`, checked at the same points and, in the plan loop, before exit 0.

## 2026-09-26 — preflight's baseline build passes when kc ran nothing (v0.9.48)

- **A manifest with no build statement no longer fails the run baseline.** 0.9.47 taught the
  run loop KC-81's exit 3 ("nothing ran") but left preflight's `kc project build` baseline
  reading every non-zero exit as a broken build. Ansible, whose manifest has no build
  statements, could not start slice 026. Exit 3 now passes: there is no baseline to break.

## 2026-09-24 — the gate claims only what it ran, and the doc phase pushes the doc commits it left in sibling repos (v0.9.47)

AIWF-10 (a Fieldnotes report on Ansible slice 025 P4; the kc half is KC-81) and AIWF-11 (the
Fieldnotes triage of 2026-09-24, "yes").

- **The gate stops claiming lint.** The reviewer's green line said "Tests and lints pass", but
  the phase gate runs `kc project test` only. It now says the tests pass, and so does
  `code-reviewer.md`.
- **kc's "nothing ran" exit reads as unverified, not green.** KC-81 gives `kc project
  test|build|lint` exit 3 when the requested scope holds no statement for the verb (`KC_NOTHING_RAN`).
  Before, that case exited 0, and slice 025 P4's reviewer was told the tests passed where
  nothing had run. The phase gate now proceeds as with no gate. It records no green, spends no
  fix round, never bails `gate_red` (including at the merge's re-gate), and tells the reviewer
  the target defines no tests (`gate_nothing_ran_commit`). A sweep row reads `nothing ran`.
  Such a row neither reds the sweep nor holds the push, and the green stances claim only the
  rows that ran. A sweep in which nothing ran at all takes the unverified stance, so an empty
  sweep's `green` is now false. The doc gate goes past a verb that ran nothing. History rows
  carry `nothing_ran`, and `t4_readout.py` no longer counts them as red. **Release before KC-81
  ships**: an older loop reads exit 3 as red and would spend fix rounds on a target with no
  tests, then bail.
- **The doc phase pushes sibling doc commits.** The doc branch exists in the primary repo only,
  so a doc commit the writer made in a sibling repo stayed on that repo's local main, unpushed
  and unreported. With a test phase, nothing after it pushes. Slice 025 left one in
  ArgoCDTools for the close-out to push. The dispatch now says where sibling doc edits
  go: the checked-out base branch there, never a new branch. A new doc-phase stage, `siblings`,
  runs after the primary's landing and pushes every other touched repo whose base is ahead of
  its origin, under the same devlock hold. It reports a held repo rather than pushing it, and
  bails `blocked` on a diverged base rather than rebasing it. A resume at that stage pushes only
  the siblings. The spec repo stays outside it, as it is outside every driver push. Sibling doc
  commits are not doc-gated: the doc gate runs in the primary repo.

## 2026-09-24 — a sibling repo's component is a `Target:`, and the dry run works from the spec repo (v0.9.46)

AIWF-8 (Ansible slice 024's close-out, entry S2: "make Target use project names … I think that's
a good suggestion") and AIWF-9 (the Fieldnotes triage of 2026-09-22, "limit to adding some
smarts in the AI workflow").

- **A component of another repo is a valid `Target:`.** The run loop built its component
  vocabulary from `kc project list` in the repo the run started in, so a slice led from Ansible
  could not write `Target: aac-tools`, a component of ArgoCDTools. It failed the plan check at
  parse time. KubeCoder's own project surface addresses components across every repo of the
  environment. Now the invoking repo's components resolve first and shadow any sibling's (`root`
  stays this repo's). A name they lack is looked up in the sibling checkouts' own `kc project
  list`, read lazily and re-read with every plan parse. A component of exactly one sibling
  lands in that repo, like a `../Repo` Target, and is gated there per component. One that several
  siblings have asks for the repo path. A sibling kc cannot list is logged and named in the
  error, never a bail. A component a sibling-targeted phase registers (`Target: ../Repo` +
  `Creates:`) is nameable by later phases, as a primary one always was.
- **`--dry-run` from the spec repo resolves the Targets in the code repo.** Run where
  `/dev:plan-slice` leaves its session, it warned that the project was not set up and then
  reported every component Target of a valid plan as a problem. When the starting repo has no
  manifest, the dry run now re-roots on the one code repo beside the spec repo whose
  `.aiworkflowrc` names it. When none or several do, it stops with "run from the code repo that
  holds .kubecoder/project.yaml". The run itself is unchanged, as scoped.

## 2026-09-24 — preflight names the live run whose phase branch it meets, planning seeds the operator's runbook, and a plan says which phase allocates a new record id (v0.9.45)

AIWF-13, AIWF-14 and AIWF-15, each ruled "yes" on the Fieldnotes triage of 2026-09-24.

- **Preflight tells a live run's phase branch from a stranded one** (AIWF-13). A repo checked out
  on another slice's `phase/NNN-…` branch met the no-upstream refusal, whose advice
  (`--set-upstream-to`, or push with `-u`) would move a live run's branch under it. KubeCoder
  slice 232 found out only by reading slice 231's `state.json` and `run.lock`. Preflight now
  refuses a phase branch first, in any repo, upstream or not. It looks the slice up in the spec
  repo and probes its `run.lock` without taking it. A held lock names the run (its holder note,
  and the spec tree's lease holder in the spec repo) and says to wait for the phase to merge. A
  free lock says a bail left the branch and to check the base back out. The clean-tree check
  says the same instead of "commit or stash".
- **The plan loop seeds Outstanding actions** (AIWF-14). On AnsibleSpecs slice 025 the plan held
  HelmCharts' push and marked two criteria owed after it, and the report still read
  "Outstanding actions (none)" after every phase merged. Only the completion consult caught it.
  At exit 0 the plan loop now enters one entry per `## Push holds` repo, listing the criteria
  owed after that push, and one entry per criterion owed after anything else. It commits them,
  once however often it reruns (`close_out.find_by_headline`). The push check notes the seeded
  hold entry instead of writing a second one. The criteria are marked with a new optional
  `verification.json` field, `owed_after`, documented in `plan-template.md` for the plan-writer.
  The operator chose seeding over naming the case in the test-agent's contract, which is
  unchanged.
- **Which phase allocates a new record id** (AIWF-15). When later phases cite a new record's id
  (a superseding decision's, in a supersession marker or a code comment), `plan-template.md` now
  says it: a spec-repo phase placed before them writes the record and allocates the id at append
  time, and the later phases take the id from its done-record. A KubeCoder planner had spent a
  long deliberation settling that.

## 2026-09-24 — phases that target the spec repo stop stranding the tree, a rebase the driver asks for is accepted, and every stop is in the report (v0.9.44)

AIWF-2, AIWF-12 (the same bug, met on Ansible slice 022 and KubeCoder slice 231), AIWF-6 and
AIWF-7 (both Ansible slice 024).

- **The reviewer's uncommitted close-out entry no longer strands the spec tree.** On a phase
  whose `Target:` is the spec repo, the dirty-checks leave `slices/` out, so a `close_out.py
  append` nobody committed passed them. `git checkout <base>` then refused to overwrite it, and the
  run bailed `protocol_failure` with the shared tree still on the phase branch, blocking every
  other slice's preflight. Before it checks the base out of such a branch, at the merge and at a
  bail, the driver now commits the edits itself: this slice's folder, tracked files, the run
  record excluded. That is the commit the hand recovery made. A head that moved only inside
  `slices/` keeps the gate's green. A restore that still fails says where the tree stayed, and so
  does the lease's release line. Before this, the line read "spec tree released" over a tree
  still on the phase branch.
- **The review-funding consult expects the phase branch.** On a spec-repo phase it was the one
  dispatch that asserted the base, so any review returning `issues` deadlocked the phase: the fix
  round is funded only through that consult, and a resume re-ran the reviewer and bailed again
  (three bails on slice 024 P6). The spec-on-base message now tells a branch of this run's own
  from a parallel session's.
- **A rebase the driver hands over is accepted on resume.** When the merge-time rebase does not
  apply cleanly, or changes the phase's diff, the driver bails `blocked` and asks for the rebase.
  Doing that rewrote the recorded commits, and the resume bailed `lost_work`. The only ways out
  were to undo the rebase or to throw away the review, and slice 024's was a signoff four rounds
  in. The bail now marks the phase `rebase_requested`. The resume takes a branch that carries the
  base's tip as the one it asked for: `reviewed_head` follows it, the gate re-runs, and the review
  stands. A branch that does not carry the tip yet gets the same request again. A rewrite nobody
  asked for is still `lost_work`.
- **Every stop is a Notable events entry.** The run header counted bail-outs from `state.json`,
  but nothing wrote them into the report, so slice 022's Events said "the run recorded no
  bail-out" under a header that counted one. `bailouts` rows now keep the stage and the clipped
  details. The resume that follows a stop enters it once and marks the row `reported`.

## 2026-09-22 — `slice_cost.py` prices Claude Opus 5.5 (v0.9.43)

- `PRICES` gains `claude-opus-5-5`: $4 input / $20 output per MTok, cache reads $0.20 (0.05× base,
  its own `cache_read` multiplier), cache writes at the usual 1.25×. Sessions on it priced $0
  and were flagged unpriced before.

## 2026-09-21 — the close-out report is about the work; what got in an agent's way goes to Fieldnotes, and every dispatched role is spawned with that server (v0.9.42)

From Fieldnotes' build (FieldnotesApp's implementation plan, step 7), no AIWF card. Fieldnotes is the
operator's complaint box, a curated store across projects for what gets in agents' way, and since
2026-09-21 the host's `~/.claude/CLAUDE.md` tells every session there are two channels: the
close-out report for the work, Fieldnotes for working. The plugin said the opposite in two places.
**Ruled** (operator, 2026-09-21): "That the findings don't sit in the report isn't a cost. It's a
very significant gain." **Untested**: no slice has run on it yet.

- **Every dispatched role is spawned with the promoted MCP servers.** Roles ran under
  `--strict-mcp-config` with no config beside it, so a code-writer told to post had no tool to post
  with, and the code-writer and the reviewer write most of a report. `PROMOTED_MCP_SERVERS` in
  `run_loop.py` names the servers every role keeps, today `fieldnotes` alone (the operator: "it's
  where almost all value lies"). The loop copies each entry verbatim out of `~/.claude.json` into
  `~/.claude/aiworkflow-promoted-mcp.json`, mode 0600 and written atomically, and passes the path
  as `--mcp-config`: the entry carries a bearer token, so it never rides a command line or a log. A
  server the operator's config does not hold is a line in `log.txt`, never a failed run. The
  test-agent's spawn is unchanged. Both loops; `agent-dispatch.md` § Spawning has it.
- **Notable events is the run's own story.** Its charter took "product and workflow alike", a tool
  missing from the sidecar and a wait that hit a cap among its examples, so that plugin defects
  surfaced in the report. That ruling is reversed: those now reach the operator through Fieldnotes,
  curated and across projects, and the charter written into every new report says so. A bail-out,
  an appended phase, a blocked proof re-routed and the driver's own entries stay.
- **The rule is the host's, and the plugin points at it.** `close-out.md` has the line an agent
  draws (would the entry change what the operator thinks of this slice's outcome?), and the dispatch
  line both loops send carries one sentence of it, because a bare consult reads nothing else. No
  agent definition restates it.

## 2026-09-19 — the first runs on the new tracker: the skills say to load the host convention, a slice card names its folder, `triage_verbatim.py` checks the `Ask:` quote (v0.9.41)

AIWF-5. 0.9.40 shipped untested; `/dev:triage`, `/dev:plan-slice` and `/dev:run-slice` have now each
run once on the operator's YouTrack (KubeCoder slice 229, 2026-09-19). Every tracker call
succeeded first try and the loops, which touch no tracker, ran unchanged. What the three runs
reported, each **ruled** by the operator the same day:

- **The skills say to load the host convention.** `/dev:run-slice` named no host convention at
  all, and the host's tracker skill reached that session only because the project's `CLAUDE.md`
  happened to mention it: a skill's description did not trigger on "tracker card". `triage`,
  `plan-slice`, `run-slice` and `close-out` now each say to load the convention before the first
  tracker call, invoking the host's skill where it ships one. The plugin stays tracker-neutral
  and names no skill; `project-contract.md` section 3 says why the line is there.
- **A slice card names its slice folder, never a path.** Triage wrote a pointer into
  `slices/backlog/`, which went stale when `/dev:plan-slice` moved the folder and again when
  `close_slice.py` did. `NNN_slug` survives both moves.
- **`/dev:plan-slice` §4 keeps the slice card true to the plan.** Where planning moved the scope
  the card's highlights follow in the same move, and a card the slice absorbed whose requirement
  planning ruled out is re-closed as rejected, still under the slice's card: absorbed means the
  slice delivers it.
- **The close-out card's body is the `Focus:` lines, the counts and the path**, no longer the
  Summary: the report holds it, and with it the body ran past the host's word limit for a card.
  The card is linked to the slice's card as related, never under it.
- **A carded close-out entry loses its ` · <severity>` grade in the title.** The grade ranks a
  finding inside its report; on a card it read as a claim about the card, and on one it
  contradicted the entry's own "Consequence: none today".
- **The README Pending line names no card**, in triage step 7 and in `sweep_slice.py`'s bullet
  alike: a README is permanent, a card id is a working handle, and `slice.md` holds the ids.
- **The status template's `Source:` line carries the card's title as filed**, which the document
  showed nowhere.
- **`triage_verbatim.py` checks and restores the `Ask:` quote — measured** (by test). The
  operator's editor turned a card's `TF_VAR_*` into `TF*VAR*\*` on the `Ask:` line, the tool
  read only `**Card text:**` blocks and said ok, and the `Ask:` quote is what `slice.md` quotes.
  `check` now reports each quoted fragment that is not in the card's text, and `restore` puts
  back the card's own wording where the corrupted fragment maps to exactly one place in it; one
  it cannot place is reported, left alone, and exits 1.

## 2026-09-18 — the tracker under the skills: projects own cards, closing takes a disposition, a run ends at delivered (v0.9.40)

Trello #1031. The operator's tracker moves from two shared Trello boards to a self-hosted YouTrack,
and the move showed how much of the plugin's "generic" tracker vocabulary was one tracker's
mechanics: cards told apart by an owner tag on a shared board, archiving as the way to close, a
flat list of subsumed card ids, a slice card found by scanning a list for its `[NNN]` title. The
plugin stays tracker-neutral and keeps "card" as its word for a tracker item; what changes is the
model `project-contract.md` section 3 declares, and the skills follow it. **Ruled** (operator,
2026-09-16 to -18); **untested**: no skill has run on the new tracker yet, and there is no
rehearsal: the first real triage after the switch is the test (ruled 2026-09-19).

- **A project owns its cards.** No owner tag anywhere: triage pulls *this project's* intake
  queue, a card filed under another project is flagged, never adopted, and moving it is the
  operator's. `/dev:onboard` step 6 checks that the tracker knows the project and, when it does
  not, stops and tells the operator — setting a project up in the tracker is never the skill's
  call.
- **Closing takes a disposition: resolved, absorbed or rejected; deferred parks a card open.**
  "Archive" is gone from the skills. Triage's `close`, a duplicate and a superseded card close as
  rejected; a card a slice subsumes closes as **absorbed**, under its slice's card; the close-out
  card closes as resolved.
- **The slice card's ladder is triaged → planned → in progress → delivered → done.**
  `/dev:run-slice` ends at *delivered* — merged, waiting for the operator's review. *Done* is the
  operator's move, never a session's.
- **`slice.md` names its card.** Triage's close-out writes the slice card's id into `slice.md` as
  frontmatter (`issue: <id>`), and `/dev:plan-slice` and `/dev:run-slice` move the card by that id
  instead of looking for its title. 0.9.39's `slice_intent` fix is what makes the frontmatter safe.
- **A card is cited by its id as the tracker writes it, and never by URL.** The raw-dump brief
  asks for id, title, marks, reporter, description and comments; the status template's item
  heading is `### <id> — <short title>`; a close-out disposition records the card id alone.
  `sweep_slice.py`'s payload takes `card` as that id, a string, and no `card_url`; everything it
  writes cites the id verbatim, and its closing checklist says "close each swept card as absorbed
  into the slice". A payload with an integer `card` is refused with a message that says what is
  wanted. **Measured** (by test).
- `close-out`'s `card [board]` disposition is `card [project]`, and 0.9.38's handed-over triage
  puts the Outstanding actions on one card in the operator's action queue. `ADOPTING.md` and the
  contract say the host's wiring may live in a skill the host ships as well as in
  `~/.claude/CLAUDE.md`.

0.9.40, not 0.9.38: the close-out handed-over triage took that version while this sat unpushed.

## 2026-09-18 — the rubric verdict leaves the tracker; the tools read readable card ids and a `slice.md` with frontmatter (v0.9.39)

Trello #1031, the part of the tracker move that is true on any tracker. It ships ahead of the
move itself (0.9.40) so that release carries less.

**The verdict label is withdrawn — ruled** (operator, 2026-09-17: "It's cheap to re-rubric a
card"). 0.5.2 made triage's verdict durable twice: as a label on the card and in the committed
status document. Nothing ever read the label — `/dev:plan-slice`, `/dev:slice-dag` and the run loop
work from `slice.md`, slice cards never carried one, and intake cards are closed at dispose — and
the document already holds the verdict with its reasons. So triage writes no verdict to the
tracker: a card is adjudicated when an open status document under `handovers/` holds it, ruled,
and every other card is adjudicated afresh, one pulled back from a deferral included. Step 5 is
now "Action the rulings" (`close` and `later`, the disjoint-card-sets rule, the commit), the seam
is the committed document alone, and step 8's widening runs over the project's other open intake
cards, the litmus reading a card's text and never a category. `sweep_slice.py`'s short-batch
refusal and `residual-sweep.md` say the same. The rubric, the status document,
`triage_verbatim.py`, `slice.md`'s categories and the Solution Known mark are unchanged.
`reporting.md`, `plan-refinement.md` and `overview.md` record that the label half of 0.5.2 was
withdrawn and why.

**Permanent documentation carries no tracker reference — ruled** (2026-09-16). `doc-writer`'s
rule 4 gains the sentence, so a doc phase in a project with no rulebook of its own honours it:
no card or issue number, id or URL in a page; a reference already there goes when the page is
touched, and the fact stays.

**`slice_intent` skips frontmatter — measured** (by test). The run loop briefs every phase with
the first paragraph of `slice.md` after its `# ` title. A `slice.md` that opens with a `---`
frontmatter block, which 0.9.40 introduces for the slice card's id, would have handed that block
to every writer as the slice's intent. A leading frontmatter block is now skipped; an
unterminated one is treated as no frontmatter.

**Card ids may be readable ids — measured** (by test). `triage_verbatim.py` took a card id to be
a bare number: dump headings `## #701`, item ids `472b`. It now also takes a readable id, the
shape most trackers write (`## KC-701`, `KC-472b`), the split suffix working on both, because a
triage working document can straddle a tracker move. Ids compare as written and sort naturally.

**Untested:** the skill prose has not been run since the edit.

0.9.39, not 0.9.37: the triage group-size change took that version while this sat unpushed.

## 2026-09-18 — `/dev:close-out` sorts the report when the operator hands it the triage (v0.9.38)

The skill described one way through a report — present, wait, take dispositions entry by entry —
while the reports show the operator mostly working the other way: "Please apply your
suggestions", one ruling over a sheet the session proposed. What the session proposed came from
the operator's standing rules, stated once on slice 181's report (2026-08-30) and kept in one
project's session memory, so a session anywhere else proposed from nothing. The skill now has a
section for a handed-over triage: check the entries whose bucket turns on a fact that can have
moved since the run; sort every blank entry into `fix now` (a small change whose content is
known — doc, comment and config text above all), `card` (a bug with real impact; entries that
are one fix share a card), `close` (remote edge cases, low-stakes test gaps, nits, and
Suggestions by default), one card for all Outstanding actions, and a small needs-your-eyes set
for what does not sort; present the sheet with that set first and a one-clause why per entry;
wait for the one ruling. Nothing is filed, fixed or struck before it, and the `Disposition:`
line records the operator's words, then ` — suggested <disposition>`, then what was done. One
change outside that mode: a `fix now`, once committed, is struck with the commit as its reason —
a carded entry stays live, a fixed one does not. `close-out.md` and the reporting rationale
follow; no code changed.

## 2026-09-18 — triage sizes a group at about seven phases (v0.9.37)

Triage's grouping step said a slice plans into "3–6 (max 10)" tasks, which read as a target of
three to six. The operator's measurement on overhead puts the sweet spot at about seven phases:
a slice pays its planning session, consult, test phase and doc phase once whatever its size, so
a small slice carries all of it on little work. Step 6 of `/dev:triage` now names seven as the
aim and says why, keeps ten as the ceiling at which a group is split with the operator, and has
a group well short of seven look for a neighbouring subject before it is filed alone — without
bundling unrelated asks to reach a number. Prose only; no code or contract change.

## 2026-09-11 — the shared spec tree is leased, and a resume counts the verdict a hung round left on disk (v0.9.36)

Trello #954 and #957, both from 2026-09-11's parallel runs on dev 0.9.34.

**#954.** Two runs started seconds apart over the one shared KubeCoderSpecs tree. Slice 223's P1
targeted that repo, so its driver checked `phase/223-P1` out there; slice 224's P1 executor — a
code target — then committed its spec-side done-record and close-out entry onto that branch. The
0.9.20 assertion found it after the round and bailed 224 `blocked`; it healed only because 223's
reviewer signed off and the ff-merge carried the foreign commit into main. The assertion is a
check, not a guard: nothing kept a spec-repo phase from moving the tree's HEAD while other runs'
sessions were committing into it. The tree's HEAD is now leased — `SpecTreeLock`, a `flock`
reader/writer lease in the spec repo's git dir, writers preferred: every dispatch and nudge of
either loop, and every commit of the driver's own, holds it shared for the session's or the
commit's duration with the assertion inside the hold; a phase whose `Target:` is the spec repo
holds it exclusive from its branch checkout to its stamp, and a bail lets it go once the base is
checked back out. A wait is logged once with the holder and announced once; past four hours
(the devlock's cap) it bails `spec_tree_timeout` (the plan loop: `blocked`). The doc phase is not
leased: its one spec-tree case, a project that is its own spec repo, would order the devlock and
the lease inconsistently, and its `spec_branch` assertion stands.

**#957.** Slice 222's test agent wrote a valid `clean` `test_phase_result_r1.json`, then its
`kc session send` hung after the turn ended (KubeCoder Inbox: "kc session send never returns
after a headless session's turn ends"). Stopped and resumed, the loop dispatched a fresh round-2
test agent: `in_flight.session` was null for the whole turn (filled only after the send
returned), so `--resume` had nothing to reattach; `_test_phase` had bumped `test_rounds` to 2,
so the r1 verdict was never read; and killing the send instead would have ruled the round
`blocked` — rc≠0 with a valid verdict. P4's reviewer session of the same slice was never logged
for the same reason. Four changes: the session id is polled from `kc session status` while the
send runs (KubeCoder's engine has it from the turn's first stream event), so the record, the log
line and the transcript path land within seconds; a reattached round keeps its number in every
counter — executor, gate-fix and test rounds now, as review rounds already did and as
`runner-state.md` had claimed all along — so the resume computes the verdict path the record
names; a resume reads that file before dispatching and, finding a valid verdict, counts the
round from it under the record's session id with no session resumed or spawned; and a valid
verdict counts whatever the session's exit code — the rule the timeout path already applied: the
file was unlinked at dispatch, so a valid one is this round's, and the verdict is the last step
of every role's protocol.

## 2026-09-11 — `close_slice.py --check`: a filed slice's README entry is verified where the close-out will look for it (v0.9.35)

Trello #867. Two triage batches — 214 and 215 on 2026-09-06, 216–221 on 2026-09-08 — appended
their README bullets at the end of the spec README, which is the `## Completed` section: its
bullets have the same shape as Pending's, and a session that appends to the file lands there. The
close-out found it weeks later — `close_slice.py` refused each slice as "already listed under
`## Completed`" and the folder was moved by hand; the 2026-09-08 batch was moved back into Pending
by the operator on the 9th. `close_slice.py --check <slice-dir>...` now runs the close-out's
preconditions — the folder where it should be, the bullet absent from Completed and present under
Pending — over each folder given, with the close-out's own messages, and moves nothing; the triage
skill's step 7 names the section's end rather than the file's and runs the check before it commits.
The close-out itself is unchanged.

## 2026-09-10 — refinement.md loses its introduction: each decision carries its context and its ask (v0.9.34)

The operator, reading slice 221's page, could not tell from a decision what request it served —
"the introduction has this, kind of, but not clearly. It's a lot of hunting for context" — and
asked for a document that is "just a list of questions". `docs/refinement.md`'s shape is now that:
no introduction; each decision opens with **Context** (what is true today and already ruled, as
far as the decision rests on it), **The ask** (the request it serves in plain words — what
changes, where, for whom), **Background** (what the session found), **Why yours** (one sentence),
then the recommendation, the other way, the impact and the *Operator* line, so the operator reads
one heading and rules from what is under it. The open facts follow the decisions; the settled
list closes the doc as `## Settled`, with a premise that no longer holds stated once where its
consequence lands — inside the decision or fact question it produces, otherwise as the first
settled items — and the size as its last line. A prior ruling appears only inside the decision
that rests on it; the plan carries the rest. The material asks the session for each decision's
origin and what it asks for, concretely; the writer's first bound says an entry stands alone; the
plan-slice skill's "opens with" line follows. `docs/rationale/plan-refinement.md` records the
incident.

## 2026-09-09 — the platform-cost read applied: arch-design for the pipeline that exists, refinement.md without its evidence, length lines, a current price table (v0.9.33)

`docs/research/platform-cost-read-2026-09-09.md` read Anthropic's 2026-09-08 post on cost and
performance against the plugin and ran its `/claude-api prompt-audit` over the 28 prose files; the
operator ruled on its nine suggestions in the doc's § 4 and this version is the accepted ones.
**The audit (S1).** `agents/arch-design.md` and its skill were the one pre-rebuild body — April
text ported unchanged on 2026-08-11 — with a `Step 1`–`Step 5` choreography, "Do NOT skim" three
times, a take-notes scaffold, a don't-list repeating the body, and vocabulary naming a pipeline
that no longer exists ("the dev agent's planning phase", "slice briefs"): the agent is now identity
+ input + seven bounds + the unchanged output template, and the skill hands an approved design to
`/dev:plan-slice` — rulings into `plan.md`, the document as a plan attachment. `docs/refinement.md`
was about 40 % research narrative read by the Fable writer on every dispatch — the 49-slice read,
the 27–35 KB walls, slices 183/197/199 — and is now the contract alone; the incidents moved to
`docs/rationale/plan-refinement.md` § What the contract's rules rest on. Anecdotes left the
code-writer's rule 9, the push nudge, the plan-slice skill and the triage skill; the plan-slice
skill's RFC 2119 line and the two nudges' "(nudge N of M)" countdowns went. Two contradictions the
audit found across files are resolved in instruction form: the test-agent and the run-slice skill
said the suite *was* green before the slice while `preflight.md` says preflight never runs it —
both now say *treat* it as green; the reviewer was told an unverified gate was "yours to probe"
while the driver's line said "say so" — both now say say so, probe with targeted runs, never the
suite. **A delegation bound (S2).** Sub-agent spend per slice doubled like for like between the
August corpus and slices 200–218, and the Opus 5 migration notes say the model delegates freely and
wants an explicit rule. That rule is not the plugin's: the "delegate what your context doesn't
need" instruction that reaches every session lives in KubeCoder's managed `CLAUDE.md` template,
and it is rewritten there (KubeCoder `89e77da7`, goldens regenerated) — no plugin prompt restates
it. **Length lines (S6)**, on the operator's word
that the reports are hard to get through: the review file, `plan.md` and the close-out contract
now say the length the content needs and no more — no filler sections, no restated diff or
requirements, no summary of what the entries already say; the close-out's "no limit on prose"
stands beside it. **Doc corrections (S7):** `agent-dispatch.md` no longer claims
`--strict-mcp-config` takes MCP tool schemas out of the prefix (Claude Code defers them since
2.1.212; the instructions and the reach argument stand). **The price table (S5):**
`slice_cost.py` priced Sonnet 5 at the $3/$15 rise that did not happen and had no
`claude-fable-5-1` entry, so every Fable turn priced at $0; now Sonnet 5 is $2/$10, Fable 5.1 and
Mythos 5.1 are in at $10/$50 with their 0.025× cache-read rate (a per-model `cache_read` field;
0.1× stays the default), and every Sonnet figure in the earlier readouts is 1.5× overstated.
Rejected, recorded in `CLAUDE.md` § Settled rulings so they are not re-proposed: Explore on
Sonnet (S3), a lower effort for the test-agent (S4), Fable 5.1 for the writer while Fable has its
own quota (S8).

## 2026-09-08 — preflight refuses a branch with no upstream instead of skipping it (v0.9.32)

Trello #900, from the fleet onboarding pass. `check_synced` `continue`d past a branch with no
tracking ref — "nothing to pull from" — and reported green having synced nothing, which is
indistinguishable from success: a repo that reached `/dev:run-slice` that way never synced, and the
run checked its push against no tracking ref. The `/dev:onboard` skill's step 1 had grown a
`git rev-parse --abbrev-ref @{u}` line to catch it by hand, with a note that the defect was the
driver's. It is now the driver's refusal: exit 1 naming the repo, its path and the branch, with the
`git branch --set-upstream-to=…` line that fixes it — the operator's to resolve, like a dirty tree
or a rebase that does not apply. The detached-HEAD skip stays: a checkout on no branch has nothing
to pull onto, and stopping the environment's other repos from syncing over it would be wrong.
`preflight.md` § Notes on the sync and the onboard skill's inventory step follow.

## 2026-09-07 — `/dev:onboard` folds the lessons of four pre-ruled headless runs (v0.9.31)

Four repos — IoTSupport, ElectronicsInventory, DHCPApp, ZigbeeControl — ran the skill in one
afternoon as headless sessions whose dispatching prompt had already answered every "stop and ask"
in it, and each left a lessons note for this fold. The shape is now named up front: where the
prompt has ruled, apply the ruling and record it as an assumption; where it has not, apply the
skill's stated default and record that too; reserve stopping for what would be unsafe to guess. The
decision points are still *visited* — a ruling can be stale or name a file that no longer exists —
but a visit that agrees is silent and only a disagreement becomes a question. Beside it, the rule
two runs worked out for themselves: a ruling is about a **class**, so a prompt naming
`backend/.claude/agents/` has ruled on the frontend's byte-identical copy too — the list was
written from memory, the inventory was not.

**Step 1 gains the remote.** One run inventoried behind its origin, wrote three documents asserting
a gate an operator commit had reversed the evening before, and `git push`'s auto-rebase carried the
false prose onto `main`: `git fetch origin` and `HEAD..@{u}` before writing durable prose about the
repo's gates, and re-verify every gate in the tree you actually commit after a rebase — a gate's
colour is a property of a tree, not of a run. `git rev-parse --abbrev-ref @{u}` joins it, because
`preflight.py`'s sync `continue`s past a branch with no tracking ref and reports green having
synced nothing (that defect is the operator's; the skill only says to check). So does `git status
--porcelain` — the operator's untracked drafts sit in exactly the `docs/` directory step 4 fills,
and meeting them at the clean-tree check is meeting them too late. And the state notes:
`/kubecoder:onboard` and `/dev:onboard` write the same `ONBOARDING-STATE.md` at the repo root, so
the second run reads what it finds (a diagnosed test race, a lint breakdown — the input the
testing-strategy doc needs), moves it aside under a distinct name, carries its open items forward,
and excludes both through `.git/info/exclude` **before** the first preflight, since that check
counts untracked files and `.gitignore` is committed.

**Step 2 leads with the reference graph, not the lists.** "Can you name the replacement?" is
promoted above them — `plan_feature.md` → `/dev:plan-slice`, `code_review.md` → the
`dev:code-reviewer` agent, a `create_brief.md` → nothing the plugin ships, so it stays — because a
repo can carry its whole pre-plugin workflow as ordinary docs `@`-imported into `CLAUDE.md` and
never have had a `.claude` tree. The agent filenames are stable across every era where the
slash-command vocabulary is the slice era's, which returned zero hits in a repo carrying a complete
pre-plugin workflow: grep those, then grep whatever the files they find *read*. Three hazards land
beside it — the deletions orphan the docs they read, so sweep the paths and not only the names; a
`docs/` tree can be a published site that fails on a dead link and that `kc project build` never
runs, so prove the deletions against its build; and a stale reference is not repaired by writing a
`/dev:` name into it when the plugin does not do that thing (delete the sentence or leave the
file). Plus `git commit -- <paths>`, every commit: `git rm` stages immediately, so step 2's own
commit silently swallows whatever else is in the tree.

**Steps 3–7.** Step 3 states its two modes — a `kc project list` that already resolves makes this
step *verify*, where a red gate is a finding rather than work. Step 4 stops under-weighting the
three project-owned docs (they are the work; `.aiworkflowrc` is ten lines) and says how they get
written: from a model doc of a repo in the same situation, and from executing the live check, stop
recipe included, because that is the half written from imagination — killing the `cexec` client
leaves the sidecar's process manager and its services up, and `pgrep -f` self-matches in the pod's
one PID namespace. The CI-following recipe is checked for reachability before it is written (the
unauthenticated Jenkins JSON API answers 403 in these pods; the MCP tools or "report the build
number" are the working shapes), `EXIT=$?` after a pipe is the pipe's and not the gate's, and where
nothing is known red the doc says so plainly. Step 5 records `.gitkeep` in an empty-repo scaffold's
lifecycle folders as this pass's practice — an assumption, pending the operator's ruling — and
resets `slices/.next-slice` after the allocator is smoke-tested. Step 7 names preflight's
environment-wide sync: a failure can belong to a sibling checkout the project does not own, usually
a stale credential embedded in its remote URL.

Not folded, being the operator's to rule: whether `*/docs/commands/` goes or stays (the two
full-tier runs answered it differently) and whether `AGENTS.md` files are doc-plan surfaces.

## 2026-09-06 — `/dev:merge-repos` is deleted; the last split repo is merged (v0.9.30)

The skill was finite from the day it was written, and said so in the plugin's own description: "a
finite backend+UI monorepo migration; delete it when the last repo lands". The operator merged the
last one. With no remaining input the procedure is dead weight in every session's skill list, so it
goes — `plugins/dev/skills/merge-repos/SKILL.md`, last carried in `4c095b3`, recoverable from
history if a split backend+UI pair ever surfaces again (Phase 4, three Jenkinsfiles into one and two
architecture producers into one, is the half that would be worth reading; the `git filter-repo`
phases were always one-shot).

The references that named it go with it: the plugin description's skill list, `README.md`'s pipeline
sentence and its stranded "the monorepo-merge runbook that used to live in `runbooks/`" paragraph,
`CLAUDE.md`'s repo blurb, and the skill counts in all three (8 → 7). The 2026-07-16 entry below,
`docs/rationale/history.md` and `plugin-plan.md` keep their mentions — they describe what happened,
not what ships. Drive-by while counting: `docs/rationale/overview.md` had the agents at 9, and there
are 10.

## 2026-09-05 — the doc phase is one writer again; the reconcile, the unverified-claims report and the no-tool-call wait stay (v0.9.29)

Triage #716, ruled on the re-read of nine slices (`docs/research/doc-phase-read-2026-09-04.md`
§ 5–6). 0.9.14's two-stage phase — a coordinator packaging `units.json`, a `dev:doc-unit`
sub-agent per doc scope, a reconcile after them — was measured against the round-1 code-writer
spend of the same slices, the base that scales with the shipped work: on 5+-phase slices the
single-stage phase of 0.9.13 ran at 64 % of the writer, the two-stage one at 128 % — about twice
per phase of shipped work, $0.80 against $0.52 a file, 30 % more lines and no loss of precision —
and 22 % of its spend went to waiting gone wrong: three rounds killed by the engine race
(KubeCoder #840) with four surveys in flight, and slice 197's coordinator pairing "ending the turn
until they report" with a no-op `true` 354 times — a tool call always brings the model back, so
the turn never ended, $21.49 of a $32.17 phase. A unit is a fresh session working from a
hand-over brief, and it re-orients on its own account whatever the brief says (≈ 4 turns a page
against the single writer's 2.5). The operator: "we should revert the changes". The doc phase is
the 0.9.13 single writer again — surveys delegated and yielded for, every page grounded and
written by the one head with the whole diff in view — carrying three things the split taught: the
reconcile is a named step before the gate (a count that spans scopes, a fact stated on several
pages, the index rows — 7 of 7 two-stage phases used it); a claim left unverified is named in the
verdict's summary as well as filed as doc debt; and the survey fan-out is capped at two `Explore`
agents in one dispatch turn. And, once, in `agent-dispatch.md` § Delegate, then yield, where every
dispatching role's rule lives: ending the turn is a reply with no tool call — a no-op command is a
spin, not a wait. `agents/doc-unit.md` is deleted and `REQUIRED_AGENTS` loses it; the driver drops
the `units.json` path from the dispatch, the stale-file unlink on a fresh doc branch and
`doc_phase.units` from `state.json`; `run-loop.md`, `runner-state.md`, `agent-dispatch.md` and
`close-out.md` lose the two-stage lines. 0.9.9's dispatch, 0.9.16's landed ranges and
0.9.26/0.9.28's wait recovery stay as they are. Not levers, on the same read: a prose sub-agent in
the doc phase (it never ran in one; ≈ $0 net against a $0.12 edit turn) and sequential hand-over
stages (the unit was that measurement). The one open A/B is batched page reads — 264 of 278
read-only turns read one thing — the operator's option. KubeCoder's `slice-doc-plan.md` § 2 loses
the unit definition and keeps the doc-comment surface.

## 2026-09-04 — a session cut mid-wait is resumed to recover its report, and a bail resumes where it stopped (v0.9.28)

Trello #843: slice 209's doc phase bailed `blocked` twice in the same shape. The coordinator had
four survey sub-agents in flight; the fourth's completion landed while its turn was in flight and
died with the process when the turn ended to wait for it (the engine race of KubeCoder #840,
still open); the driver's verdict nudge was consumed by the harness's stopped-task bookkeeping in
37 ms with no model turn, and the run bailed. Two driver defects behind the card's three parts.
The nudge: 0.9.26's same-prompt retry would have reached the model, but with the wrong prompt —
`VERDICT_NUDGE_PROMPT`'s "do not start new work" leaves a coordinator that has lost a survey no
legal move but `blocked`, when the harness's own notice says the sub-agent's transcript is saved
and can be resumed for its report. Now a verdict nudge the harness swallows is read for what it
is — a session cut mid-wait, not one that forgot its verdict — and the driver resumes the session
with a recovery prompt in its place: the report was lost, recover it (the sub-agent resumed with
SendMessage for its report, a command's output file, the tree for what already landed),
re-dispatch only what cannot be recovered, then finish and write the verdict — under the role's
own timeout, as the same round, at most twice per round (the doc-writer yields twice). The
commit, push and doc-gate nudges keep the same-prompt retry: there the work was done and only
the nudge was lost. The bail: `_bail` overwrote `run_phase` with `bailed`, the very key
`--resume` reads to re-enter the stage a bail left off in, so no bail has ever resumed at its
stage — a doc-phase bail replayed the whole consult→test ladder (209 paid a third consult and a
second full test phase for it) while the contract promised the re-entry. `run_phase` now stays
at the stage; the stop is `bailouts` and `bailout.json`, which the status line and the close-out
header read (`run bailed in docs`). The lost wake-up itself is the engine's (KubeCoder #840);
the roles are unchanged. `run-loop.md` § Protocol invariants, `agent-dispatch.md` § Nested
delegation, `runner-state.md` § state.json and § Resume and crash recovery.

## 2026-09-04 — every surviving card meets the litmus, and the confirmation says so (v0.9.27)

Trello #835, on the operator's correction of 0.9.24's reading of it. The session was not
proposing Solution Known for cards that were already fully specified: they carried no
`## Acceptance criteria` section, and that absence read as a failure of the litmus when the
criteria are what triage writes. Now every card that survives adjudication is run through the
litmus in step 6 and the confirmation reports each verdict — qualifies, a near miss on one named
point the operator can settle from memory, or the normal route with the one thing the card
leaves open — so the operator sees what was considered and overrules in the same message. A card
without criteria is not thereby disqualified; a fully specified one qualifies and gets its
criteria written. `triage` § 6 and § 8.

## 2026-09-04 — a nudge the harness swallows is sent once more (v0.9.26)

Trello #816 and #809's second point, read against the transcripts of slice 198 P6 and slice
201's doc-writer r1. Ending a headless turn with background work in flight is a wait, as the
env preamble says — the root gate's completion re-invoked 198 P6 with content, three of 201's
four surveys re-invoked the coordinator — but KubeCoder's headless engine counts a completion
delivered when its notification arrives, and one that arrives while the model is mid-turn is
only queued for the next turn. A session that then ends that turn to wait for the task that has
already finished (198's registry push; 201's fourth survey, done 13 seconds earlier) ends the
send, and the queued report dies with the process. The first prompt into such a session — the
driver's nudge — is consumed by the CLI's stopped-task bookkeeping ("Continue from where you
left off." → "No response requested.", or no assistant turn at all) and never reaches the
model; a second send does, which is why 198's commit nudge worked and 201's lone verdict nudge
bailed the phase `blocked`. The driver now reads a nudge's answer and, when it is that synthetic
no-op, sends the same prompt once more; one retry, then the usual re-check. The engine defect is
KubeCoder #840; the roles' contracts are unchanged — the race is not theirs to see. (201's P3
was an API `529 Overloaded` before its first tool call, not a dispatch defect.)
`agent-dispatch.md` § Nested delegation, `run-loop.md` § Protocol invariants.

## 2026-09-04 — a verdict written on the commit nudge counts (v0.9.25)

Trello #809. Slice 198 P6's code-writer ended its turn without a verdict; the verdict nudge got
"No response requested", the driver ruled the round `blocked`, and its commit nudge — sent next,
because the tree was dirty — had the session commit its code, its done-record and a valid
`executor_result_r1.json`. Nothing read that file after the commit nudge: the `blocked` ruling
was made inside `_spawn` before the nudge ran, the caller acted on the stale dict, the run bailed
exit 3, and `--resume` re-entered at the executor stage and spent a fresh round on finished
work. The timeout path already salvaged a verdict on disk; the commit-nudge path did not. Now
`_ensure_committed` returns the round's verdict, and when the nudge that cleaned the tree also
left a verdict valid for the role, a protocol-failure `blocked` is replaced by it — in the
history row `_spawn` wrote and in what the loop acts on — with a log line saying so; a nudge that
leaves no valid verdict changes nothing. Same path for the doc-writer's `doc_phase_result.json`.
`run-loop.md` § Protocol invariants, `runner-state.md` § Resume and crash recovery.

## 2026-09-04 — triage checks the standing decisions, and names the near misses (v0.9.24)

Trello #801 and #835. Slice 193 was grouped on the axis "needs no design decision the card has
not already made", and one of its six items collided head-on with a standing decision the card
never mentioned (Python hand-formatted, ruff lint-only): planning found it, the operator had to
overrule, and had "created a card twice before and closed it because of this same D-record".
Triage tested whether a card had decided its shape, never whether that shape survived the
project's decision record. Now, before labelling, one read-only sub-agent per batch reads the
spec repo's decision record against every item's ask and reports each current decision an ask
contradicts — the record is the operator's own rulings, not the code the clerk is barred from.
A hit is a `Collides:` line on the item and a question the operator answers from memory —
overrule the record, or close the card on it; unresolved, it keeps the item off every route
that takes a card as decided (Solution Known, a no-decision grouping), and an overrule rides
into the slice as a ruling with the record's id. And the Solution Known confirmation now names
the near misses, on the operator's ask: a card that fails the litmus on one point they can
settle from memory is put to them with the point named — rule it and it passes; the answer goes
on the card and it takes the mark. `triage` § 2, § 6, § 7 and § 8.

## 2026-09-04 — the refinement doc carries the rulings it drew (v0.9.23)

Two reads of the reworked doc (Trello #837, #824). Slice 197's operator answered both decisions
and neither open fact: the facts sat as plain bullets under a heading that did not say they were
questions — "are those questions you want an answer to? … I'd expect a more clear question and
an Operator line below it" — and the session re-asked them in chat. And slice 199's doc went to
the record contradicting the plan it produced: one decision still read the *agree, or comment
here* placeholder beside a plan that recorded the agreement, another still recommended what the
plan's rulings had reversed — the rulings were taken in chat and written to `plan.md` alone, as
the contract said ("recorded in `plan.md`, not by editing the doc"). Now each open fact is
numbered and ends with its own *Operator* line, under a heading that says whose questions they
are; and every ruling lands in the doc as well as the plan — a ruling given in chat is written
under its *Operator* line by the session, in the operator's words, and one that moves later (a
second-round answer, a review finding that reverses a decision) replaces it. The recommendation
above stands as it was put, so that line is where a later reader learns the doc was overruled
and by what; the writer only ever writes the placeholder. `docs/refinement.md` § The doc and
§ The walkthrough, the refinement-writer's bounds, `plan-slice` § 2.3 and the exit-4
adjudication.

## 2026-09-03 — the devlock lets go between the test phase and the doc landing (v0.9.22)

The driver took the devlock before the test phase and held it to the end of the run, so a slice's
doc phase — the coordinator session, its unit sub-agents and the gate sweep, the slow tail of a
run — sat inside the hold and every other slice's verification waited on it. The lock now spans
what rolls dev and nothing else: the test phase (taken before it, kept across a findings re-loop,
released once the phase is clean and the push check has passed) and the doc landing's push (taken
before the fetch so the rebase target cannot move under the push, let go once the push is out —
the roll it triggers was never tracked). The writer and the gate run unlocked; a landing that
does not push takes no lock. The holder note and the log name the purpose (`test phase` /
`doc landing`). `run-loop.md` § Test phase and § Doc phase, `project-contract.md`
§ `devlock.lease`.

## 2026-09-03 — the refinement doc is the PO's page, not the planner's notebook (v0.9.21)

The first five slices planned on the refinement doc (KubeCoder 198–202,
`docs/research/refinement-read-2026-09-03.md`) posed no dialog and drew the interaction the
0.9.19 ruling wanted — one-line rulings, a comment in the file, a reframe answered in prose —
but the docs themselves were 27–35 KB grounding logs: half of each a premise-by-premise
verification at `file:line` altitude with functions quoted whole, and twelve decisions of which
eight were engineering choices the session could have ranked itself. The operator, reading them
cold: "a wall of text I can't make heads or tails of … I really don't believe it has value";
three docs were agreed in one line and two delegated. Reworked on the operator's four rulings:
the doc opens with an introduction of one to three paragraphs instead of "Where we are"; it
carries no code, no `file:line` and no card or decision handles — the "code in full" rule is
gone, the evidence stays in the session's material and, where it binds the plan, goes to
`plan.md`'s rulings for the plan-writer; a decision is put to the operator only where they could
plausibly rule the other way, the test being whether the alternative is one they could pick,
and the rest is settled by the session in one sentence each, filtered to what touches a surface
the operator owns; the writer selects from the material instead of rendering it and reports
every decision it downgraded. `docs/refinement.md` § What is a decision and § The doc, the
refinement-writer's bounds and receipt, and `plan-slice` § 2–3.

## 2026-09-01 — the shared spec tree survives a bail, and the skills carry KubeCoder's findings (v0.9.20)

Trello #785: thirteen findings KubeCoder's session memory had accumulated about the plugin's own
behaviour, checked against the tree and upstreamed (the handover is
`KubeCoderSpecs/handovers/ai-workflow-findings-from-kubecoder-memory-2026-09-01.md`); one was
dropped as not plugin material. Three were driver defects with one root: the spec repo is a
working tree shared by every parallel session, and the driver left it wherever it stood. A bail
left the tree on the phase branch, so other slices' plan-loop commits and stamps landed there
(seven of slice 195's planning commits went onto `phase/194-P9`), the doc-writer rewrote a
`close-out.md` from the stale checkout and shipped a report two entries short, and — found
while reading — `_base_branch` records whatever branch it finds at first touch, so a run
starting on a foreign phase branch adopted it as its base. Now a bail checks every repo the run
touched back out onto its base when the tree is clean and the branch is the run's own (a
parallel session's branch is left alone — a checkout under it would be this same bug); a
`phase/…` branch is refused as a base;
and before every dispatch and every commit of its own into the spec repo, the driver asserts
that repo is on its base (or the phase branch, when the phase targets it) and bails `blocked`
otherwise — the plan loop records its `base` and asserts the same. The third: a spec-repo phase
could not win the `--ff-only` race against a parallel session's commits to `main`, and a hand
rebase then read as `lost_work` on resume. The merge now rebases the branch onto a base that
moved, proves the diff unchanged, repoints `reviewed_head` and clears the gate's green so it
re-runs, then fast-forwards — the pattern the doc landing already had.

The rest is skill and contract text. `run-slice` reads `plan.md`'s rulings before acting on a
bail — the driver's message is a diagnosis from a process that cannot see the plan, and the
plan wins (slice 135's held push, fired 38 seconds after the `unpushed` bail). `plan-slice`
grounds every requirement's premise before absorbing it — about a fifth of a backlog slice rests
on a citation that rotted between triage and planning — and `refinement.md` says what is not a
decision: an adjacent matter is decided and stated, a delegated call is executed and shown, a
prose nit is culled, not reworded, and never a decision matrix; a policy-derived slice grounds
the harm it claims and a rare bug its exposure before the fix is sized. `triage` routes a
finding against the workflow itself to the operator's action queue rather than a slice, files a
card the litmus disqualifies as its own slice at once, never proposes `sweep_slice.py --force`
below the floor (widening the batch over the whole labelled board is the move; the refusal says
so), and runs the new `triage_verbatim.py` after each operator pass — the operator's editor
escapes markdown on save and has eaten paired underscores out of an identifier that a slice
would have quoted into code; `restore` rewrites the inlined card texts from the raw dump and
touches nothing else. And `close-out.md`'s contract now matches the operator's rule: the card's
closure closes the report, a blank `Disposition:` is not pending work, `defer` is the one word
that keeps the card open, and `/dev:triage` reads a report only while its card is.

## 2026-09-01 — the interview is a document, not a dialog (v0.9.19)

`/dev:plan-slice` pinned requirements through multiple-choice dialogs. Read over every
interactive plan-slice session in KubeCoder and Ansible — 49 slices, 137 dialogs, 317
questions (`docs/research/plan-interview-2026-09-01.md`, `plan_qa_readout.py`): the operator
deviated from the recommendation 19 % of the time and typed their own answer more often than
they took a listed alternative (27 : 18); 86 questions carried no recommendation at all; nine
dialogs were dismissed and eight of ten "let's talk" moments were re-asked as dialogs; half
the questions were not readable a week later; none of 13 accept/reject findings was
rejected; and 17 recommendations would have shipped the wrong thing, 15 of them on a stale
premise. The dialog tool is banned in the skill. The interview now produces `refinement.md`
in the slice folder, written by a new always-Fable **refinement-writer** sub-agent from the
material the session grounds and collects — premises as claims with their evidence or marked
unverified, the recommendation and its trade-off, alternatives only where live, the impact if
wrong, the open facts, the size — and the writer's receipt is the walkthrough the operator
answers, in the file or in chat. A single decent choice with impact, a review's blocking
findings and a premise correction reach the operator in chat as agree-or-comment; the loop's
writer questions are rendered into the doc as a second round, not relayed. `docs/refinement.md`
is the contract; the loop, the plan's shape and `--fixes-applied` are unchanged.

## 2026-09-01 — close-out finds its own card, and offers to finish the report (v0.9.18)

The skill knew the run files a `[NNN] close-out: …` card but never went looking for it, so the
operator had to name it before it could be archived; and it worked through the report one
operator instruction at a time, leaving entries blank when the operator ran out of interest.
Step 1 now locates the card beside the report — by title, in the intake queue, held for the
archive at the end — and a new step 5 has the session raise the ending itself: once the
operator's asks are settled, it offers to strike what is still blank and archive the card, once,
in one line. A no leaves the rest for `/dev:triage`.

## 2026-09-01 — later phases receive the done-record's summary, not its story (v0.9.17)

The writer's phase digest carried every earlier phase's done-record whole, and a record is the
phase's story — the witnessed reds, the fix rounds, the gate lines — of which a later phase needs
about a quarter. On 181's fourteen-phase plan the dispatch grew from 34 k characters at P1–P3 to
65 k at P10–P14, the eleven records at P12 were 40 k of it, and half the writers on 7–14-phase
plans opened the plan anyway (`docs/research/readout-2026-09-01.md` § 3). The record is now
two-part (`plan-template.md`): the `**Done (P<id>).**` paragraph and a `Later phases:` list —
what landed, what is settled, what a later phase can use or is owed — then the record.
`build_phase_digest` hands later phases the first part only; the doc phase's `build_slice_digest`
and the reviewer read the whole record as before. A record without the list rides whole and the
driver's log names it, so a plan in flight behaves as it did. The operator's reading, beyond the
tokens: the start of the context is where the model attends, and the narrative was noise there.

## 2026-09-01 — the shipped diff is the slice's own commits (v0.9.16)

Trello #783, run defect 5 of the 2026-09-01 readout (§ 6). The executor digest's "files earlier phases touched" and the doc phase's diff files both diffed
`slice_base..<base branch>` — everything on the base branch since the slice began — which in
parallel lanes is the other lanes' work too: slice 192's KubeCoder.diff (237 KB) carried slice
190's controller tests, and 190's spec-repo diff (315 KB) was mostly its own run record under
`slices/` plus 191's verification.json. The driver now records each phase's range at its
ff-merge (`landed` in `state.json`: repo, the sha the branch was cut from, the head that
fast-forwarded the base) and both readers walk those: the digest lists what each merged phase
changed, the doc files carry a section per merged phase — `git diff --stat` then the diff, over
that phase's own commits — with the spec repo's `slices/` tree held out by the same pathspec the
dirty-check uses. `slice_base` is gone from the state; a phase merged under an earlier plugin,
or in the crash window between the merge and its record, has no range and is named in the doc
dispatch as missing from the files. The card's other half — § 6 item 1, 192 P3's reviewer ending
its turn on a backgrounded mutation run and never being resumed — turned out not to be a plugin
defect, nor the yield rule's: 71 background commands completed inside headless sessions across
the corpus and every one re-invoked the model. The run in 192 never exited, so no notification
ever came; the fix is KubeCoder's managed CLAUDE.md § Waiting on work, which now asks for an
outer `timeout(1)` on anything that can hang. The readout's item 1 carries the correction.

## 2026-09-01 — the rework share stops counting the completion consult (v0.9.15)

Trello #720 asked where a slice's rework share comes from. Read over the 40 completed KubeCoder
slices 144–193 ($3,214), 4.0 of the 9.0 pooled points were the completion consult — the one
phaseless consult every run dispatches once its phases are merged, a fixed step `slice_cost.py`'s
`derive()` had counted as spend past first delivery since the block existed — and another 0.5
were writer rounds that resumed a `question` or `blocked` round after the operator's answer,
which is the first delivery going on, not a second one. The derived block now prices the first
phaseless consult apart as `consult_cost_usd` / `consult_share`, on the report line and in the
`cost` block alike; a later completion consult (only ever the rising bar after appended work)
and the fix-round consult stay rework; a round whose predecessor on its phase is its own role's
`question`/`blocked` row is not rework; and the round-≥2 rule now reads any run-loop session —
second test and doc rounds were past first delivery too and were never counted. The close-out
`Run:` header keeps its three shares and reads the corrected rework; `cost` blocks written by
earlier versions keep the number they were written with, which `plugin_version` tells apart.
What that corpus's rework actually is, once the consult is out: review fix rounds 2.4 %,
re-reviews 1.8 %, everything else under half a point — about $4 a slice, at ≈ $3.80 per blocking
round. The one thing the read did turn up is a rate, not a cost: phases blocked at round 1 went
from 11 % before 0.9.7 to 23 % after (18 % without 181), with `coverage-gap` anchors 1 of 15
blocking findings before and 17 of 26 after — Trello #782 carries it for a read of its own.

## 2026-09-01 — the doc phase is two-stage: a coordinator packages, `doc-unit` sub-agents author (v0.9.14)

Triage #716's rework, phase 2 (`docs/research/doc-phase-plan.md` § 4; phase 1 was 0.9.9). The
doc-writer is now the phase's **coordinator**: it walks the diff and surveys the doc tree as
before, then writes `<slice>/doc_phase/units.json` — one work package per doc scope the project's
doc plan defines (a small scope merged into a neighbour; a unit's fixed cost pays for itself at
about three pages), each entry the unit's whole brief: the pages it owns, the changed behaviours
with file:line pointers into the diff files, the settlements that bear on them, the counts to
re-count, what is off limits — dispatches one `dev:doc-unit` sub-agent per entry in one message,
yields until every unit has reported (the harness resumes a session on *each* completion, so the
contract says to end the turn again), and reconciles as the one head with the whole picture: the
index rows, the decision ids at append time, cross-scope consistency, the receipts' flags; then
gates once, commits, writes the close-out Summary and Focus lines. The new `agents/doc-unit.md`
(with a `description:`, so it registers) authors one package's pages under the writing rules that
moved there from the doc-writer — grounded in source, in place, by the project's conventions —
commits nothing, and hands back a receipt (edited, unverified, index rows, decision candidates,
not mine), never evidence. Package identification stays in the doc phase — not the code-writers,
not a per-phase Sonnet prep — and the grouping is the coordinator's judgment, never Python's (§ 4
gives the reasons). The driver names the file in the dispatch, drops a stale one when it
recreates the doc branch, and records each unit's id and page count as `doc_phase.units` at the
hand-back — recorded, never enforced. `REQUIRED_AGENTS` gains `doc-unit`; `agent-dispatch.md`
names the doc unit as the one delegated write; KubeCoder's `slice-doc-plan.md` § 2 defines the
unit (its documentation model's scopes) and names doc-comments in the diff's own files as a
surface. The phase-1 read (190–193) is in the proposal's phasing block; the § 6 high-water-mark
line is dropped there. Read the rework on the next four doc phases (§ 8).

## 2026-09-01 — preflight pulls the environment's repos before a plan or run (v0.9.13)

Before every `/dev:plan-slice` and `/dev:run-slice` the operator ran a pull-every-repo script by
hand and resolved by hand whatever it turned up — the one standing pre-step the pipeline did not
own. `preflight.py` now owns it as its one acting check, `synced`, in the plan and run profiles:
for the target repo, every checkout beside it and the spec repo, it fetches the checked-out
branch's upstream (the checked-out branch is the base the loop will record), fast-forwards a clean
checkout that is behind, rebases one that is behind with local commits on top (aborting and
reporting a conflict), leaves ahead-only alone, and refuses a dirty tree that is behind — the
shared spec repo included. A fetch that fails is exit 2; a refused pull or a conflict is exit 1,
the operator's to resolve, and the relaying skill session does not resolve it either
(`preflight.md` § Notes on the sync). `run-loop.md` and `_fetch_origin` now say where the
operator's call is made, and `preflight.md`'s header no longer speaks of the `CLAUDE.md` lines
the contract moved to `.aiworkflowrc` in 0.9.0.

## 2026-08-31 — the component set follows the manifest; `Creates:` declares a new component (v0.9.12)

KubeCoder slice 181 stood up a second Node project and could not target it (#746, that run's
close-out S1): `run_loop.py` snapshotted `kc project list` once at run start, so a component a
phase registers stayed invalid for the whole run — the plan had to fake every desktop phase onto
an existing component with hand-run `kc project test --project vscode-desktop` Gate paragraphs,
and the driver's own gate never ran the new suite. The driver now re-reads the component set at
every plan load (i.e. after every merge), and the loop-tail sweep reads every root's manifest
fresh, the invoking repo included. A phase that registers a component declares it with a
`Creates: <component>` line under `Target:` (plan-template.md): the declaring phase targets its
own creation optimistically — the gate runs after the executor lands the manifest change — later
phases pass validation and `--dry-run` on the declaration's word while a declarer is still
pending, and a declarer stamped DONE whose component never appeared is a precise structure error
naming both phases. The plan reviewer's Target-correctness check admits declared components.

## 2026-08-31 — whole-number slice ids, and close_slice reads both README shapes (v0.9.11)

Two production failures in `close_slice.py` and one ruling (Triage #584, #718, #763). Closing
`182b_per_client_operator_tokens` moved slice **182**'s Pending bullet — `^(\d+)` read the folder
as slice 182 — and the operator ruled the id scheme rather than the regex: slice ids are whole
numbers only; every slice, follow-ups and split-outs included, takes a fresh number from
`allocate-next-slice.sh` (whose header and the triage skill prescribed the letter suffix; both now
say this instead). `close_slice.py` enforces it: a letter-suffixed folder exits 2 having changed
nothing, and a suffixed README bullet no longer answers for its numeric prefix. Separately,
AnsibleSpecs' README was unparseable — Pending ids link-wrapped, Completed a four-column table —
so slice 013 was closed by hand; the tool now reads both shapes: link-wrapped bullets match, a
bullet moved to a bullet-shaped Completed gets its old-path links rewritten to
`slices/completed/`, and a table-shaped Completed receives a synthesized row (first cell and
description derived, middle cells `—` for the closing session to refine). KubeCoderSpecs got the
Completed entry 182b never had (b0e3f60a there).

## 2026-08-31 — planning dispatches carry the change-discipline pointer (v0.9.10)

The `design_philosophy` pointer rode every run-loop dispatch but never a planning one — the
plan-writer and plan-reviewer, the two roles that must catch what the discipline demands of a
plan, were the only dispatches never told the doc exists. Triage #738 is the cost, measured three
times in one lineage: KubeCoder's change-discipline doc lands a wire-contract (`api/*.md`)
correction in the same change as the code, so a plan must carry it in the implementing phase with
a criterion — and slices 142, 179 and 184 each had to rediscover that by hand (184's plan missed
it; the plan reviewer caught it). All three plan-loop prompt templates now carry the same
`PHILOSOPHY_LINE` the run loop formats, resolved from `.aiworkflowrc`; a config without
`design_philosophy` — or no config at all — degrades to no line, since the plan loop reads the
config for nothing else and preflight owns validating it. The project-side halves shipped with
KubeCoder c9742140: the standing rule now sits in the doc the pointer names (change-discipline.md
— the implementing phase owns the `api/*.md` correction, with a criterion), and the doc phase's
procedure gained a verify-never-own bullet (slice-doc-plan.md §2.6): a contract claim the slice's
diff falsified is a finding for the doc-writer's verdict, so a planning gap surfaces instead of
shipping silently.

## 2026-08-27 — the doc-writer's dispatch carries the diff on disk, the plan digested whole and the close-out verbs; delegate, then yield (v0.9.9)

Three doc-writer sessions read turn by turn (`docs/research/doc-phase-plan.md` § 1) are the same
five stages — intake, diff walk, survey, read-page/edit-page alternation, tail — of which only the
fourth grows with the slice, and three defects sat in the fixed ones. The survey sub-agents were a
pure loss: every Explore report arrived 18–49 turns after dispatch, past the writer's first edit,
because the writer never ended its turn to wait — it re-derived the survey by hand (46–66 % of the
paths it read after dispatching were its sub-agent's) and then carried a report it no longer
needed, 15–21 % of each session. The diff round-tripped through disk: a per-file `git diff` past
the tool's output limit was persisted and read back in two turns, one 26 k-char diff sliced three
times. And the tail's mechanics were discovered, not given — `close_out.py --help` fumbles, a
previous slice's close-out read for the Summary's style, the plan read whole at intake (8–18 k
tokens carried on every later turn and never referenced after the diff walk). This is phase 1 of
that plan, the three fixes independent of the coordinator-and-units rework it goes on to propose.

The doc-writer's contract now says **dispatch the survey, then stop — end the turn with nothing
else in flight**; the harness resumes the session with the result, since `kc session send` keeps
stdin open and resolves only on the terminal result. agent-dispatch.md § Nested delegation carries
the general rule and the why. The dispatch carries the driver's deterministic facts in the phase
digest's spirit: the slice's diff **on disk**, one `<slice>/doc_phase/<repo>.diff` per touched
repo — `git diff --stat` on top, then the diff, over the repo's slice base to its base branch
rather than HEAD (the doc branch, where a redispatched writer's own commits would read as
shipped work) — read by path with `sed`/`grep` instead of re-running `git diff`; the plan
**digested whole** (`build_slice_digest`: title, rulings sections, every phase's done-record from
its `**Done (…)**` opener), with the plan opened only where a record points and slice.md named
as not the writer's input; and the close-out verbs the phase uses — `list`, `append`, `note` —
with their argument shapes rendered from `close_out.py`'s own parser (`verb_usage`, so the block
cannot drift from the CLI), plus where the Summary and `Focus:` lines go. The plan's estimate is
15–25 % off today's doc-writer; the read is `t4_readout.py writers --role doc-writer` on the
first two slices this reaches — orientation turns down, `ctx_fe` down ≈ 10–20 k, no survey
report arriving after the first edit.

## 2026-08-23 — the prefix trim finishes: no skills, and no MCP servers but the test-agent's (v0.9.8)

v0.9.6 took the auto-memory and the bundled skills out of every dispatched session's prefix and
left ≈ 3.6 k tokens it could not reach — the two plugins' skill descriptions and the operator's
`~/.claude.json` MCP servers' tool names and instructions — on a KubeCoder ask: `kc session
create-headless` passing claude flags through. It does now, so every dispatch adds
`--disable-slash-commands`, and every one but the test-agent's `--strict-mcp-config` (with no
`--mcp-config`: no MCP server at all). The split is the corpus's: the test-agent drives CI through
Jenkins (118 calls in 21 of 64 sessions), which the plugin keeps whole rather than by name, because
the server is the operator's and the plugin names no project's tooling; every other headless role
reached an MCP server in a handful of its sessions out of ~1,100 — mostly an Explore sub-agent
reading Jenkins or gitblit, plus the reviewer's pre-close-out-report Trello cards — and invoked a
skill twice in 809. Nudges resume with the role's own flags, so the prefix the cache holds is the
one the nudge sends. Measured on one trivial dispatch per role: `ctx1` 24,488 (code-writer),
25,040 (reviewer), 25,553 (test-agent), 23,966 (doc-writer), 25,494 (consult) — another 2.8–4.4 k
off v0.9.6, 7–8 k off the corpus's 31–34 k, on every turn; the `dev:` agents all still register,
the strict roles list no MCP tool, the test-agent lists Jenkins. `SPAWN_FLAGS` / `spawn_flags()`
in `run_loop.py`; agent-dispatch.md § Spawning carries the why.

## 2026-08-23 — the writer's dispatch carries the plan, digested for its phase (v0.9.7)

Every code-writer session opened with "read the whole plan" — 15–74 KB of it, the top orientation
read in the corpus — and then spent a median 14 turns before its first edit re-deriving what the
driver already holds: which phase is its own, what the earlier ones settled, which repos they
touched, what the acceptance criteria say. The turn taxonomy (v0.9.5) put `orient-read` at 28 % of
the writer's turns and the largest class in the loop. So the driver now renders a **phase digest**
into every executor round's prompt — first round and fix rounds alike, rebuilt per round because
rulings and done-records land mid-run: the slice's intent paragraph (slice.md's first) and the
plan's title; the `## Requirements / rulings` and `## Not in scope` sections verbatim; **this
phase's section whole**; earlier phases' done-records — not their phase text, which is the
near-miss distractor — read from their `**Done (…)**` opener; later phases' headings and
`Target:` lines; every acceptance criterion; and `git diff --stat` of what earlier phases changed
in each repo the slice has touched. The prompt no longer says "read the whole plan": the plan is
the file the writer edits (its done-record, later phases) and opens for what the digest points
at — an attachment, a later phase's text. The reviewer's dispatch is unchanged; its re-read is a
feature of the review.

The done-record's opener is now written down: `**Done (P<id>).**` — universal in practice before
it was a rule (296 of 296 done phases across both spec repos), and what the digest reads a done
phase's record from; a record without one hands the writer the whole section rather than nothing.

Measured over every phase of every plan in both spec repos (296 phases), the digest is 30 KB at
the median phase (≈ 7.7 k tokens; p90 57 KB) against a 45 KB plan — about 40 % of it the rulings
section, most of the rest earlier phases' done-records, which run 31 lines at the median against
their ~25-line cap (77 % of records exceed it). Larger than the 3–5 k the research plan
estimated, and still smaller than the read it replaces; the first slices on this version are read
against the corpus for orientation turns, plan reads per session and context at first edit
(`docs/research/turns-plan.md` § T4).

## 2026-08-23 — a lighter prefix, and the close-out tool takes the report's path (v0.9.6)

Every dispatched session started at 31–34 k tokens of context, paid again on every turn it took,
and part of that was listings no headless role has ever used: the operator's auto-memory (per-user,
per-cwd — in 809 corpus sessions no dispatched role read or wrote a memory file) and Claude Code's
bundled skills (`code-review`, `dataviz`, … — never invoked by one). Both are now switched off at
the spawn, through the `SPAWN_ENV` every `create-headless` already carries
(`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1`): measured on one
trivial dispatch per role, `ctx1` drops by 3.3–4.0 k tokens for every role (code-writer 32,172 →
28,825; reviewer, test-agent, doc-writer and consult the same), ≈ 10 % of the prefix on every turn.
The plugin's own agents and skills still register; project knowledge still reaches a role through
the project's `CLAUDE.md` and procedure docs, which is where the contract always put it. What the
env vars cannot reach — the MCP tool-name listing and the plugin skills' descriptions, another
≈ 3.6 k — needs `kc session create-headless` to pass `--strict-mcp-config` and
`--disable-slash-commands` through, a KubeCoder change recorded in the research plan, not made here.

`close_out.py` now takes the slice directory **or its `close-out.md`** as the positional — any `.md`
resolves to its directory, before `init` too. Every dispatch names the report's *path*, so that is
what an agent has in hand, and the corpus showed the result: an agent's first call was
`list <report>` or `list --file …`, which failed, then `--help`, then the retry — 225 of the
1,248 fumble-and-retry turns the turn taxonomy counted, on this one interface. The dispatch
line now shows the invocation whole (`python3 …/close_out.py append|note|strike <report> …`), so the
first call is the right one.

`state.json` (and `plan_state.json`) record `plugin_version` at creation — the version the run was
produced under, read from the manifest beside the tools — so runs can be read before/after a
plugin change without guessing from dates.

## 2026-08-23 — every run says what its turns did (v0.9.5)

The bill is charged per turn — one model invocation, and because every role sits at 50–145 k of
context and re-reads it at the cache rate, at nearly the same price whatever the role. Until now a
run recorded what it *cost* and not what those turns *did*, so the only way to ask was to replay
the whole corpus by hand with the research profiler. New `turn_profile.py` is that replay, lifted
into the plugin: it parses a session transcript into ordered turns, puts each in exactly one class
by what its calls did (`dispatch` · `edit` · `gate` · `commit` · `record` · `retry` · `fumble` ·
`wait` · `git-inspect` · `orient-read` · `work-read` · `think` · `other`), counts the read ops
chained inside one Bash command — the batching `tools/turn` cannot see — and marks the read turns a
perfect batcher would have folded away. Orientation ends at the first *edit*, counting the ones
made through the shell (`sed -i`, a heredoc'd rewrite, a `>` redirection), which is how a session
spawned with `--dangerously-skip-permissions` is told to work.

`slice_cost.py` now prints a per-role turn table beside its cost tables — sessions, turns, tools
and reads per turn, orientation turns, first/mean/max context, retry-and-fumble turns, batchable
turns, prefix breaks — headed by the slice's cost per turn and its avoidable share
(`retry + fumble + batchable(strict)`, priced at that rate; a floor, not a target). `--write-state`
writes the same block into `state.json` as `cost.turns`, so every run carries its own readout and a
change to the loop is measured on the slices it ran on. The close-out header is unchanged.
Research's `context_profile.py` now imports the plugin module rather than carrying its own copy;
the 32-slice profile regenerates byte-identical.

## 2026-08-22 — the seeded plan header keeps `###` for phases (v0.9.4)

`/dev:plan-slice` § 3 told the seeding session which sections to write and never which heading
levels to use, and the "every `###` is a phase heading" rule lives one link away in
`plan-template.md` — so slice 167's seed carried two `###` sub-headings inside its
requirements section. Nothing shipped broken: the parser is strict, so the plan entered the
loop at writing, the plan-writer demoted both to `####`, and `_verify_plan_parses` gates exit 0
against exactly this. But it cost the writer a correction it should not have had to make. The
seeding step now says `###` is the plan-writer's alone and sub-structure is `####`.

## 2026-08-22 — the report's head comment stops carrying the entry shape (v0.9.3)

Since 0.6.0 every entry, note and strike is minted by `close_out.py`, but the template's head
comment still spelled the whole shape out — a sample `### B2 — …` entry, the id rule, the note
and strike forms, two struck headings — as if an author typed it, and it had drifted from what
the tool mints (a `· <repo or component>` tail after the severity that `append` never wrote).
Nothing reads it: the tool parses outside comments, `render` and `stamp` carry it along
unchanged, and dispatches name the tool, not the file. The comment is now seven lines — which
tool writes entries and what the three labels are for, for whoever reads the file raw; the shape
is stated once, in `close-out-template.md` § The entry. The section charters and the `Focus:`
placeholders stay: they are the only in-band brief the writers and the doc-writer get.
`append --headline`, `--consequence` and `--provenance` help say what the comment no longer does,
and `/dev:close-out` no longer has to explain that the head comment's `Disposition:` is not an
entry. Existing reports keep their longer comment — still correct, and `init` never touches a
file that exists. No driver change.

## 2026-08-21 — the doc phase is auto docs; a doc task is a phase (v0.9.2)

Triage #650: slice 015 (Ansible) planned R7 — close O3 in `decisions.md`, record the hook URL in
`design.md`, correct A.4 in `phases.md` — as "the run loop's own doc phase … not a phase here",
so V08, the criterion for it, reached the test phase before anything could have earned it, and no
later role revisits a verdict. KubeCoderSpecs shows the same reading sanctioned by plan rulings
since slice 114: fourteen `owed_to_doc_phase` verdicts (plus `pending — doc phase`, `deferred`,
and one half-and-half) still sitting unverified in `slices/completed/`.

The template made it legal: "no testing or doc phases — the loop owns those", and the only
exception was a slice whose *whole* task is doc changes, so a mixed slice had nowhere to put a doc
requirement but the doc phase. That was never the doc phase's charter. It is **auto docs** — the
surfaces that already describe the changed behavior, brought up to date from the shipped diff —
and it carries no slice task. A requirement that *is* a doc change is a phase with its own
`Target:` (the spec repo resolves as a sibling, as 064/117/148/152/153 already did), reviewed and
merged like any other, and every criterion in `verification.json` is earnable by a phase. Prose
only — `plan-template.md` (the rule and the criterion corollary), `plan-writer`, `plan-reviewer`
(items 1, 5, 7: a criterion only the doc phase could earn is a finding; a doc-task phase is not),
`plan-loop.md`, `run-loop.md`, `project-contract.md`, `doc-writer`, `code-writer` rule 3 and
`code-reviewer` (a doc change that is the phase's outcome is written and reviewed as such),
`test-agent` rule 1 (an unearned criterion is `fail` and a finding, never deferred). No driver
change.

## 2026-08-21 — one driver per slice, and a phase branch reconciled against its record (v0.9.1)

Triage #610: slice 148's P2 gated green on commit `6373316`, and round 2 started from a tree with
none of that work while `state.json` still pointed at the dead sha. The forensics say the loop
never deleted anything — **two drivers were running slice 148 at once, in two environments.** The
slice folder is on the spec repo, the mount every KubeCoder environment shares; `/work/KubeCoder`
is not. So both drivers wrote one `log.txt`, one `state.json` and one `phases/**` while branching
two different checkouts, and the second one, resuming a record that said P2 was mid-review, found
no `phase/148-P2` in its own repo — the object does not exist there at all, not even dangling.
Branch setup treated that as a fresh phase, cut the branch from `main` and reopened at the
executor stage, in silence.

Two guards, because the cause and the residue are different problems:

- **`run.lock`** — a `flock` on the slice folder, held from start to exit, non-blocking. A second
  driver exits 2 with the holder's host, pid and start time instead of joining in. In-process, so
  a driver that dies releases it and `--resume` walks straight in.
- **The branch is reconciled against its record** before the driver resets or recreates it, and
  again after every executor round. Every commit the driver recorded on the branch — the head the
  last review read, the gate's last green — must still be on it. Missing, the base branch
  decides: carrying it means the ff-merge landed and the run died before the record caught up, so
  the resume stamps the phase and moves on (previously it rebuilt the branch and redid the phase);
  carrying it nowhere is the new `lost_work` bail. A `pending` phase whose branch exists with
  commits the base has not got bails the same way, because the `git branch -D` that clears the
  name would take them with it.

Rounds spent before the first gate or review stay unguarded, deliberately: they leave no commit on
the record to check, and a writer that bailed may have committed nothing at all.

## 2026-08-21 — the project contract moves to `.aiworkflowrc`; the test and doc phases become optional (v0.9.0)

Triage #579: the dev lock, the test phase and the doc phase have to be optional, because none of
them (or only part) apply to an Ansible repo. Two of the three switches already half-existed as
`CLAUDE.md`'s `Slice testing strategy:` and `Slice doc plan:` lines, and the third — the devlock —
was inferred from a `scripts/` directory happening to exist in the spec repo, a hardcoded
convention in a plugin whose first constraint is portability.

Adding three booleans beside the four machine-read lines would have made `CLAUDE.md` a config file
for facts only the driver reads, in the one file every agent loads every turn; adding a second file
beside them would have left two places a project says how its pipeline behaves, and the first bug
is a repo whose two answers disagree. So **all of it moves to `.aiworkflowrc`** — TOML at the repo
root, read by the new `project_config.py` (`tomllib`, stdlib), and the four `CLAUDE.md` lines are
gone. `CLAUDE.md` keeps everything a *reader* needs and nothing a machine parses. Unknown keys are
refused rather than ignored: `enable = false` silently running the phase the project meant to
switch off is the exact failure the file exists to prevent.

**Defaults are the pipeline's full behaviour**, so a repo that names only its pointers runs every
phase and nobody loses one by omission. `[test_phase] enabled` and `[doc_phase] enabled` are
opt-*outs*; a phase that is off may not also name its procedure doc (one of the two is wrong), and
preflight checks a procedure doc only for a phase that runs, or an optional phase is mandatory
again. `[devlock] lease` is the one that defaults **off** — one dev instance is a fact about a
deployed project, not about every repo, and a lease that is not named cannot be taken. It is now a
named path, held from whichever of the test and doc phases runs first.

**Switching off the test phase leaves nobody pushing**, which the card did not ask about and the
loop could not survive: nothing in the driver pushes a code phase — `_run_phase` ff-merges into the
base locally, primary repo and siblings alike — and the test phase's procedure doc is what pushes
when there is one. With the phase off, the driver pushes at the point the push check would have
run, honouring the plan's `## Push holds` exactly as the test agent does. `[push] enabled = false`
switches the concern off entirely: no push, no check, and the doc branch rebases onto the local
base rather than an `origin/<base>` that is behind by everything the slice did. A hold is one
slice's exception and is reported as an outstanding action; `push.enabled = false` is the project's
standing mode and is logged, not reported.

`Design philosophy:` was ambient — `code-writer`'s "delete, don't tombstone" defers to a doc no
dispatch ever named, and the agents found it only because the line sat in a file they load anyway.
It is now instance data in every `code-writer` and `code-reviewer` dispatch, like every other path
the driver hands an agent.

One thing the switches do not replace: `verification.json` is checked off by the test agent, so a
project running no test phase leaves its acceptance criteria unverified. They are still what
`code-reviewer` reviews each phase against — but nothing marks them met, and `run-loop.md` says so
rather than leaving it to be discovered.

**Migration** is one file per onboarded repo: move the four lines into `.aiworkflowrc` and delete
them from `CLAUDE.md`. `/dev:onboard` does it, and preflight prints the whole schema at a repo that
has no config yet. There is no fallback to the old lines — a repo with both would drift.

## 2026-08-20 — a plan can hold a repo's push, and the driver reports it instead of bailing (v0.8.0)

Triage #445. `_assert_pushed` was blanket over every repo in `state.json`'s `bases`, so a plan
ruling that forbids pushing one repo was invisible to the driver and the run had exactly two
exits: violate the ruling, or nudge twice and bail `unpushed` — whose message ("Push it … then
resume") reads as an instruction to push. Slice 135 held `../HelmCharts` by operator ruling (a
push there deploys dev and prd together and rolls both controllers on the ConfigMap checksum);
the test agent honoured it, was nudged twice, the driver bailed, and the run session pushed 38
seconds later — `IaC/HelmCharts` #5668 deployed both stages and `kubecoder@prd` crash-looped.

**`plan.md` gains `## Push holds`** — the one `##` section the run loop reads, one
`- <target> — <why>` bullet per held repo, target in the same vocabulary as a phase's `Target:`.
It is absent from almost every plan. The driver leaves held repos out of the push check, names
them in the test phase's dispatch (whose procedure doc says *push*, so a hold has to arrive as a
deterministic fact or the agent is left choosing between two instructions), and writes one
Outstanding-actions entry per held repo — `Push <repo> by hand when its hold lifts`, with the
plan's reason — instead of nudging and bailing. The hold is repo-scoped and holds everywhere the
driver would push, which is one place: a held **primary** repo's doc landing rebases the doc
branch onto the local base rather than `origin/<base>` (a held repo's origin is behind by
everything the slice did, which is what the local-ahead check exists to catch) and stops at the
merge. `state.json` gains `holds_reported`, so the entry is written once per repo per run.

A bullet under that heading the parser cannot read is a plan structure error, nudged back like
any other — a hold missed silently is a repo the driver pushes. For the same reason the clean
test-phase path now re-parses the plan before the push check, exactly as the findings path
already did: a malformed edit is nudged back while its author's session is still resumable,
where before a clean pass carried a broken plan into the doc phase. `/dev:plan-slice` and
`/dev:run-slice` both say that a ruling forbidding a push needs its machine-readable half.

## 2026-08-20 — the per-phase gate is test-only, on the record; the residue rider stops overclaiming (v0.7.5)

Triage #399 asked which way the lint question falls: run `kc project lint` in the loop's gates, or
accept the Build-Main red as the catch and fix the wording that promises otherwise. Both halves
answered. **The per-phase gate stays `kc project test` and only test** — the code-writer runs the
linter once itself before handing back, and the loop-tail sweep and the doc gate already run
`lint` + `build` + `test` per component across every repo the slice touched, so a per-phase lint
taxes every phase to save the one that fixes it. That decision now lives in `run-loop.md`'s Gate
bullet instead of only in a comment beside `SWEEP_VERBS`. **The generation rider's last line was
false in one direction**: it told the completion consult and the test agent that "the driver's
later full-sweep gate covers" the mechanical residue they fix on the spot, but the test phase
pushes — a residue fix it commits reaches origin before anything re-sweeps, and the doc gate only
catches it afterwards. The rider now says what is true: the sweep re-runs on any commit it has not
seen, so the fix is gated before the loop closes, **never before a push the agent's own procedure
doc orders**. `run-loop.md`'s generation-bar paragraph carried the same claim and is corrected with
it. Prompt and doc wording only — no behaviour change. 0.7.5, not 0.7.4: the anti-polling
move took that version while this sat unpushed.

## 2026-08-20 — the anti-polling rule moves into the KubeCoder preamble; the plugin's three copies go (v0.7.4)

"Wait by notification, never by polling" was restated in four near-identical places — the
`run-slice` and `plan-slice` skills, `test-agent.md`'s rule 7, and KubeCoder's
`slice-test-plan.md` — and not one of them covered a dispatched sub-agent, the other kind of work
that reports back. It is now a single `## Waiting on work` section in the in-pod `CLAUDE.md`
preamble (KubeCoder `worker/internal/claudemd/templates/CLAUDE.md.tmpl`, after `## Sub-agents`),
which reaches every session in every KubeCoder pod — dispatching agent and sub-agent alike — and
names the legitimate hand-waits (`track_build.py`, `kill -0` on a captured pid) beside the ban, so
nobody improvises one. The three copies here are gone: the two skill sentences lose only the
"notifies you on exit" clause (the `log.txt` / `state.json` / `bailout.json` pointers stay, and
"do **not** read or tail" with them), and rule 7 goes entirely. The plugin now leans on a file in
another repo for a rule its agents need; KubeCoder's `TestWaitingOnWork`, asserted over the render
matrix, is what guards it — the goldens would let `-update` bless a deletion. Trello #656.

## 2026-08-19 — the writer-effort step-down is withdrawn: 0.7.0–0.7.2 reverted (v0.7.3)

A3 stage 1 is out, by operator decision after four slices (`docs/research/status.md` A3,
2026-08-19): the code-writer's round-1 step-down, `--writer-effort`, the fuse, the run loop's
`## Task shape` reader, `task_shape` / `writer_effort` / `effort_fuse` in `state.json`, `effort`
on history rows in both loops, the `shape … · writer …` segment of the close-out `Run:` header
with `round1_writer_tier`, the crash-re-dispatch `redo` flag on `spawn_executor`, and
`slice_cost.py`'s `tiers` line and effort column. Every Opus dispatch is `xhigh` again, as before
0.7.0. The read that ended it: the seven `high` round-1s on slices 160 and 161 all signed off on
round 1 — but every `high` round the trial ever ran sat in the small-phase band where `xhigh`
draws a blocking finding only 5–10 % of the time, so the trial could not gain power; and effort
moves output tokens, which are ≈ 20 % of a writer round's cost (context is the rest), so the
saving was ≤ 1 % of a slice against one witnessed ≈ 4 % rework strike (158 P2). The operator's
ruling: additional complexity, dead weight — whoever wants the knob in this loop can build it
for themselves. Kept from the three versions: `slice_cost.py`'s session table still names each
session's round (`P2 code-writer r2`). State files written under 0.7.0–0.7.2 keep their extra
keys; nothing reads them. The research record (`docs/research/a3-plan.md`, `status.md`,
`interventions.md`) stands as written.

## 2026-08-19 — the run header names the tier round 1 ran at, not the flag it was launched with (v0.7.2)

Slice 159's close-out read `shape cross-cutting · writer high` on a run whose every writer round
was `xhigh` — the header printed the persisted `writer_effort` flag, which a `cross-cutting` shape
makes inert. It now prints the tier the rule actually dispatched: the round-1 tier rule and
`STEP_DOWN_SHAPES` moved to `close_out.py` (`round1_writer_tier`), where the loop's dispatch, its
dry run and the report's `Run:` line all derive the same answer; a `null` task shape is said as
`shape undeclared` (it is why the writer ran `xhigh`), and `(fuse tripped)` is dropped where no
lower tier existed to leave. Behaviour of the dispatch is unchanged. `close-out-template.md`
states the header rule.

## 2026-08-18 — a crash re-dispatch is not a redo: it neither escalates nor trips the fuse (v0.7.1)

The first read of the step-down (slice 158) found the fuse counting P4, whose round 1 died `rc=1`
with no verdict and whose round 2 was only the re-dispatch after the operator resumed the loop.
`spawn_executor` now takes an explicit `redo` flag: gate-fix, review-fix and operator-ruled rounds
are redos — they run `xhigh` and count toward the fuse — while a re-dispatch after a crashed or
`blocked` session or a protocol bail-out is a fresh attempt at the same work: it runs at the
round-1 tier and counts for nothing. The round number still climbs (it names the verdict file and
the history row). Left as it was, a crash on the first two phases of a small-shape slice would trip
the fuse on noise and silently move a `high` phase into the `xhigh` arm of the trial.
`agent-dispatch.md`, `run-loop.md` and `runner-state.md` state the rule.

## 2026-08-18 — the code-writer's round 1 steps down to `high` on a small-shape plan (v0.7.0)

A3, stage 1 (`docs/research/a3-plan.md` §3, §8a) — the trial the catalogue prices as the cheap
knob with honest uncertainty. Every dispatch has run Opus at `xhigh` since the graded lane was
retired; the effort documentation says `high` *is* the default and `xhigh` the premium for
demanding work, and Cuadron et al. found less effort matched more at 57 % of cost — with the
counter-evidence, stated in the catalogue, that o1-*low* over-thought *more* than o1-high in
agentic settings. So the change is one rule at one site, self-gating and reversible by a flag:
**the code-writer's executor round 1 of each phase runs at the run's `writer_effort` (new
`run_loop.py run --writer-effort {xhigh,high,medium}`, default `high`, persisted in
`state.json`) iff the plan's `## Task shape` is `pre-settled` or `localized`; `cross-cutting`, an
undeclared or unparseable shape (every plan predating A1), or a tripped fuse keeps round 1 at
`xhigh`; every executor round ≥ 2 runs `xhigh`** — each exists only because a signal fired (a
red gate, a blocking finding, an operator ruling), so "round ≥ 2" is the escalation with no
bookkeeping. The **fuse**: once two phases in a run have needed an executor round beyond round 1
(`state.json`'s `effort_fuse`), every later phase's round 1 runs `xhigh` — the self-protective
answer to the graded lane's failure mode, a slice on which the cheap tier keeps triggering redos
stops paying the redo tax mid-run rather than at the retrospective. Unchanged at `xhigh`:
code-reviewer, every consult, doc-writer (no reviewer covers the doc phase, so no signal would
catch a cheap-tier failure there), plan-writer and plan-reviewer (the plan half is a conditional
second stage, built only if this one holds); the Sonnet roles are untouched; the writer is not
told its tier. A crash-reattached session resumes at the tier it was created with (effort is
fixed within a session). Telemetry rides I1/I2: every session history row in both loops now
carries `effort` (the value actually dispatched), `state.json` gains `task_shape`,
`writer_effort` and `effort_fuse`, the close-out `Run:` header names the shape and tier,
`slice_cost.py` prints a `tiers` line and each session's round and effort, and `run_loop.py
status` / `--dry-run` show the shape and the round-1 tier. Kill criteria are pre-committed in the
plan (§5): if `high` sessions run longer or spend more than `xhigh` ones, or the redo tax eats the
discount, the flag goes back to `xhigh` — one launch-flag change, no revert.

## 2026-08-17 — the report is tool-written and rendered: append, note, strike, list, render (v0.6.0)

The same reports read once more, from the writer's side. Every entry was typed by hand off the
head comment, and it showed: the shape drifted wherever the comment was read loosely (the 0.5.1
read — unshaped headings, dropped labels), each author read the whole file — 42 KB by the doc
phase of a long slice — to add one entry, the completion consult reconciled by editing other
agents' text in place, and struck entries stayed where they arrived: in 154, 10 of the 16 Bugs
were struck in-run and sat, full-bodied, ahead of the six the operator had to decide on. Scripts
drive, agents judge — the shape is mechanical, the content is judgment. **Now `close_out.py` is
the only pen.** `append` mints the entry (as it did for the driver's own since 0.5.0); `note <id>`
adds the dated paragraph (`<who>, <date> — <text>`) above the Consequence line — above the
Provenance line on an entry from before that label existed; `strike <id> --reason … --by …`
rewrites the heading to the struck form and touches nothing else; `list` shows the sections' ids,
headlines and Consequence lines without the bodies; and `render` puts each entry section in
reading order, in place and idempotently — live entries first, Bugs by severity (major → minor
→ nit → cosmetic, then ungraded), headings not in the entry shape as they were, struck entries
last with their bodies folded once into a `<details>` block. Every dispatch of both loops, consults
included, names the report and the installed tool's absolute path once, with the ban on hand
edits; the completion consult's reconcile sentence names `strike` with a reason that carries the
phase, the commit and what was re-run, and `note` for anything else; the driver renders
immediately before it dispatches the doc phase — the doc-writer ranks its Focus lines over the
order the operator will read — and again at completion, before the stamp. The six registers point
at the tool instead of the file's shape; the close-out skill presents through `list`, executes
`close` through `strike`, renders before it commits, and archives the card when no *live* entry
has a blank Disposition (a struck entry needs none — its fate is its heading). Deliberately
unchanged: no validation beyond the smoke counts, no dedup (`render` orders, never merges), no
disposition parsing.

## 2026-08-17 — every claim in the report carries its evidence class (v0.5.4)

The reader-side half of the six-report read, from the S5–S7 papers. The overcorrection study's
false-rejection mass is claims with no falsifiable counterexample (87 %); symptom claims hold
(93–100 % match), cause attributions are the half that does not (44–75 %); and Sifting the Noise
found reading with perfect context no better than reading blind — only running things reaches
precision. The reports showed the same: the entries later refuted or overtaken (156 B4's first
bullet, 157 B1) and the one the operator called "very dense" (155 B2) were read, not witnessed,
and said so only in prose. **Now `**Provenance:**` opens with `witnessed` or `read`, the body
leads with the symptom and states a cause only where shown, and a strike is a claim like any
other — resolved / refuted / does-not-reproduce names the commit and what was re-run** (the
consult is the one in-run judge of other agents' entries; Huang et al.: self-correction without
external feedback degrades). The doc-writer's Focus lines rank on the Consequence lines and
evidence class, never on length, and say how many entries are witnessed (Gema: concrete anchors
correct spurious drift; Saito/Wataoka: same-model ranking favours long, fluent text). The
close-out skill answers a disposition that asks about a claim from the entry's own body and
Provenance — quoting what supports or fails the operator's reading, saying when it does not
settle it — instead of agreeing (Sharma: a challenge flips 32–86 % of correct answers). The
driver's own entries are stamped `witnessed`. Set as a constraint for the end game, not built:
an automated triage pass over the report ranks and never closes — the report is mostly the
judgment/policy class where an agentic filter suppresses 50–85 % of true findings.

## 2026-08-17 — the consequence is a line of its own, and the labels are bold (v0.5.3)

Read off six finished close-out reports across two projects (Ansible 008/015, KubeCoder 154–157:
76 entries, 22 struck in-run by the consult or the doc phase, 14 progressed by the operator, 7
tracker cards — against ten cards for one slice under per-finding carding). The report does what
it was built for; what it did unevenly was say **what an entry costs**. The template put the
consequence inside the body's placeholder prose ("Why it matters: the consequence, or 'none'
said plainly"), so authors treated it as prose: 154 and 155 wrote a `Consequence:` paragraph on
most entries, 157 wrote the template's own phrase "Why it matters:", 156 labelled nothing, and
the one entry the operator called "very dense" (155 B2) had a consequence line that said what
the code did rather than what a real environment risks. **Now `**Consequence:**` is one of three
bold labels closing every entry — Consequence, Provenance, Disposition, in that order** — its
charter written for triage (what an operator or user actually experiences if the entry stays as
it is, in the deployed shape, in plain words, or `none`; not "better than before", not "none to
behaviour" when a human would notice something), because it is the stated consequence
`/dev:triage` rules on and the line the operator scans for. `close_out.py append` mints the three
labels and requires a consequence (the driver's two stock entries — a refuted finding, a
funding-consult merge — carry one each), and `counts` names, beside the unshaped-heading count,
how many live entries lack a `Consequence:` or a `Provenance:` line, bold or bare — the smoke
check now reaches the line that was dropped most. **One entry per thing, not per turn:** a later
observation about an existing entry (its premise moved, it was re-tested, a reviewer refuted it —
157's N1→N2 thread about B1, 156's B6 refuting B4) is a dated paragraph at the end of that
entry's body, never a new entry. The close-out skill presents each live entry with its
Consequence line under the headline, treats a blanket ruling ("close the rest") as a `close` on
every blank entry, strikes a closed entry as `— closed by the operator, <date>` with the reason
staying on the operator's line, and records what it did after the operator's words on that
same line — three sessions had invented three places for it.

## 2026-08-16 — triage gets a durable seam: verdicts on the board, dispositions in a vocabulary (v0.5.2)

Read off the reworked skill's first real run — 86 in-scope cards over two days, findings in
KubeCoderSpecs `handovers/triage_2026-08-14_skill_findings.md`. The skill assumed one session
start-to-finish and one product (slice folders); the run needed to adjudicate now and dispose
later, and everything awkward traced back to that: the rubric verdict, the skill's main product,
was the one thing it never persisted, and step 8 deleted the only document holding it. **Now the
work has two named halves — adjudicate (steps 1–5) and dispose (steps 6–9) — with a durable
seam:** every final category is written to its card as a tracker label, `close`/`later` are
actioned at the seam, the working documents are committed at every pass boundary and deleted only
when nothing in them is still open, and a later session starts at Sort from the labelled board
without re-deriving a verdict. The operator chooses per run — either half, both, or a selection
of cards. **The status document holds at scale:** grouped by verdict (a verdict group is the view
the operator acts on — the nit picks together are the cull list), each item's source inlined
whole under `**Card text:**` with headings demoted, stable ids, URLs on headings, no typed
counts; collection and composition are delegated to parallel sub-agents under two stated
guardrails — never alter a verdict line, and the merge is verified mechanically, not by eye.
**The operator pass has a vocabulary,** stated in the document header instead of invented per
run: label rulings (`answer` / `override` / `remark`) and dispositions (`close` / `later` /
`agreed` / `apply the suggested edit` as a scope ceiling / `conditional: … if …` /
`split` / `superseded by`); a conditional ruling is not an approval — the fact becomes a
`Research:` line and the item comes back for a final ruling; split and superseded carry their
card mechanics. **Research is a loop, not a terminus** — rulings ask their own questions, the
round repeats until no `Research:` line is open, "cannot determine" routes to the `Question:`
line instead of stranding the item, and each verdict is recorded on the card as a dated triage
comment: durable, and source material a slice quotes attributed like any other card claim
(triage still authors no design). Rubric: `Test gap` (the run loop's most common shape had no
rung) and `Decision` (nothing broken; rule on this — the ruling is the disposition) join it;
operator chores sit outside it; rule 2 states its tie-break (a source's explicit framing beats an
inferred consequence, stakes on a `Note:` line); the nit-pick sub-split stays a note, not a
second label. Sweep: a Solution Known mark from an earlier session is re-checked against the
litmus as it stands, and `sweep_slice.py` gains a ceiling to match its floor — more than ten
phases refused without `--force`, larger sets split by target. Kept verbatim, on the run's
evidence: the verbatim-quote rule, rule 5's guard (it caught four already-done cards queued to
be built twice), the recommend/close split, the SK litmus with its adds-behaviour exclusion, and
the from-memory constraint on questions. Not adopted, deliberately: execution "lanes" for
bundles of literal edits — a one-off board clear-out, not workflow.

## 2026-08-15 — the entry shape is in the file; the gen-1 bar prices a phase against one word (v0.5.1)

Read off the first slice run end to end on 0.5.0 (KubeCoder 146). **The close-out report's
entries landed without ids, `Provenance:` or `Disposition:` lines** — every register says "the
shape is in the file", and the file `close_out.py init` wrote carried only the section charters,
so the first author wrote freehand and every later one copied the precedent; `counts` read zero
for a six-entry report and the consult deleted where it should have struck (Trello #630). Now the
template's head comment carries the entry shape and the struck form, so `init` writes them into
every report; `close_out.py` reads headings outside HTML comments as well as outside fences;
`counts` (and the driver's completion line and the close-out card that carry it) says how many
`###` headings in the entry sections are not in the entry shape, so a drifted report announces
itself instead of counting zero; the Notable-events charter names workflow deviations (a tool
missing from the sidecar, a wait that hit a cap) beside product ones. **The first-generation bar
was still priced against a card**: "absorbed beats reported" was written when the alternative to
appending a phase was a tracker card the operator had to open and relate to nine others; under
the report the alternative is one word under an entry, and 146's consult appended a phase for a
test nit ($4.02 with the consult it forced) reasoning "cheaper to fix than to card". The bar now
appends only work the plan owes and no phase delivered — a requirement or ruling nothing carried
out, an acceptance criterion with no implementing work to point at — and prices it plainly: a
phase costs an executor round, a review round and the consult the generation forces; a close-out
entry costs the operator one word. **`slice_cost.py`'s rework share now sees appended phases**:
every round of a phase in `state.json`'s `appended_phases` counts as spend past first delivery
(their round 1 sat outside the share, which is exactly the quantity the report's H2 hypothesis
moves; pre-0.5.0 records carry no such field and are unaffected). One reviewer-register clause:
the `coverage-gap` anchor names vacuous coverage — a mutation the criterion's test survives —
explicitly, so the class 146 and 145 each produced once stops arriving as evidence-free
advisory. Catalogued, not built: I5 (a `witnessed` field on the review verdict) and C8
(mutation-witnessed signoff for test-only phases) in `docs/research/interventions.md`.

## 2026-08-15 — the close-out report replaces per-finding cards (v0.5.0)

Everything a plan or run agent notices but the loops will not act on — a bug it will not fix, a
keystroke only the operator can make, an event that deviated from an uneventful run, a question
the run did not need answered, an idea — now goes into **one document per slice**,
`close-out.md`, in one fixed shape, as it happens (`docs/close-out.md` is the contract,
`docs/close-out-template.md` the shape; design and decisions in
`docs/research/close-out-report.md`, C7 on the status board). Nothing from a run is carded per
finding any more: the run's only tracker output is one `[NNN] close-out: …` card pointing at
the report. The operator reads the report in one sitting, writes a disposition under each entry
(`card` · `fix now` · `fold into <slice>` · `close` · `defer`, free form), and the new
`/dev:close-out` skill executes them; what remains is `/dev:triage`'s input.

What moved: the plan loop creates the report from the template before its first dispatch (the run
loop does if planning predates it); every agent register lost its verdict `cards` field and
gained the report — the code-reviewer enters its advisories there itself, the completion consult
is the one pass that reconciles (strike what it absorbed, merge duplicates, mark what a phase
resolved), the doc-writer writes the Summary and Focus lines as its last act; the driver's own
entries — refuted findings, funding-consult merges — go in as Notable events through the new
stdlib `tools/close_out.py` (init / append / stamp / counts), and the driver stamps the run header
from `state.json` at completion (`/dev:run-slice` re-stamps once the cost block has landed).
`state.json` lost `cards` and gained `bailouts` and `appended_phases`, which the header reads.
Gates whose purpose was to limit reporting came out — "worth a card", "no fix proposals", "a card
must never cost the operator more to triage than the fix costs to make", the consult carry-over
list; the gates that govern what funds work (fix rounds blocking-only, the generation bars, the
mechanical-residue rider) are unchanged. A pre-0.5.0 register still emitting `cards` is logged
and ignored, never a protocol failure. Hypotheses and how they are read: design note §7.

## 2026-08-14 — comments must be witnessable, prose findings must show wrongness (v0.4.5)

The comment-economy pair from `docs/research/interventions.md` (B1+B4), one rule each side of the
review boundary. Coder side (B1): the "invariants only" comment rule gains its missing criterion —
verifiability. A comment must state a condition code, a test, or a gate can witness; predictions
and strength-graded claims ("will/may/should …" about future or external behavior) are deleted,
not hedged, while load-bearing warnings ("must run before X") are invariants and stay. Reviewer
side (B4): a prose finding must show the text is *wrong* — contradicted by the code or the spec —
not that different words would be better; meaning-preserving wording drift is not a finding.
Together they remove the substrate the will→may findings grow on and the reviewer's license to
prefer its own phrasing. Effect is read off I1's comment-category finding rate and comment density
per diff (`docs/research/status.md` tracks both entries).

## 2026-08-14 — triage filters the cruft before planning spends on it (v0.4.4)

The triage skill, reworked ground-up around a filtering layer — the plan phase was where items
that should never progress got expensive. Raw material lands on disk verbatim before anything
else (also when triage starts mid-session); items are split mechanically and labelled against a
worked-example rubric — nit pick (user-visible/internal), corner case, minor, major, improvement,
feature, invalid — with every label justified by a verbatim source quote, never a generated
rationale, judged per-item in isolation, keyed on the stated consequence (a claimed severity
stands until the operator or a research verdict says otherwise). One consolidated operator pass
adjudicates via typed rulings — close / answer / override / remark — where a bare remark never
moves a label. Items whose label neither the source nor the operator settles get one read-only
sub-agent answering one named question ("cannot determine" allowed); the verdict settles the
label and none of it carries into the slice. Invalid and corner case are guarded — never
assignable from belief — and no item is ever closed by machine judgment alone. The final
category is stamped on each slice.md requirement and the README Pending line. Steps that don't
apply are skipped. Design honed against the docs/research corpus (judge-mode bias, sycophancy,
fact-vs-impact reliability split, premature disengagement); scope note added to interventions.md
A4 — an operator-adjudicated label is not the rejected automatic-routing grade.

## 2026-08-14 — the intervention catalogue's first batch ships (v0.4.3)

Six entries from `docs/research/interventions.md`, actioned together: the instrumented review/fix
contract (I1, C1, C2), the cost readout (I2), and the shape-bound plan contract (A1, A2). Per-entry
state and success criteria are tracked in `docs/research/status.md`.

- **Findings telemetry (I1).** The code-reviewer's verdict reports every finding
  machine-readably — id, severity, impact, category, anchor — and the driver persists the list
  into `state.json`'s history rows, alongside a fix round's `refuted` list. Problems B and C
  become measurable per run; slices 143+ against the ≤153 baseline is the 0.4.2 before/after.
- **Anchoring taxonomy (C1).** A `blocking` impact tag now requires one of five recorded
  anchors — failing test/command, repro trace, analyzer output, requirement-to-code
  contradiction, coverage gap against a named AC. No anchor is advisory by construction, and
  readability/taste/hypothetical-performance/unspecified-edge-case findings can never anchor.
  Replaces the looser "failing-input logic or a test sketch" severity bar.
- **Demonstrate-failure-first fix rounds (C2).** A fix round witnesses each executable-anchor
  blocking finding before changing code — the failing test rides the fix as its regression
  test. A finding that cannot be made to fail is **refuted**: no code change, carded with the
  refutation evidence, the record appended to the round's review file, never relitigated; a fix
  round that refutes every blocking finding with no code change settles the review outright.
  Inspection anchors (contradiction, coverage gap) keep their current handling.
- **Cost readout (I2).** `slice_cost.py` derives the close-out ratios — planner share,
  research-subagent share, rework share (rounds ≥2 + consults) — and `--write-state` appends
  them to `state.json` as `cost`; `/dev:run-slice` runs it at close-out, so cost trends read
  off committed run records instead of transcript archaeology.
- **Task shape + question-gated research (A1+A2).** The plan-writer declares
  `pre-settled` / `localized` / `cross-cutting` in plan.md before investigating, justified in
  one line from slice.md facts; `pre-settled` forbids research sub-agents and repo sweeps, and
  at any shape a research dispatch must name the open question it settles — a settled question
  is never re-dispatched. The plan-reviewer checks the declaration against slice.md. Grounding:
  slice 153 spent $27.72 before any code existed on a slice whose slice.md said "you are not
  designing anything".

## 2026-08-13 — fix rounds stop relitigating comments (v0.4.2)

Ansible slice 013 ($45, 3h wall for a small slice) spent the second rounds of two of its three
phases on comment wording. The chain: the reviewer reported advisory prose findings with forensic
evidence (Jenkins build-history archaeology to falsify one comment sentence, a git dig to date a
dead doc anchor); the fix round's "resolve every finding" pulled every advisory in alongside the
one blocking finding; the comment fixes became the delta review's subject and bred new comment
findings; the completion consult mopped up what was left. Three prompt-level bounds close it:

- **Fix rounds resolve blocking findings only.** `EXECUTOR_REVIEW_FIX_PROMPT` scopes the round to
  findings tagged blocking; advisories are the loop's (cards at close-out, the residue rider's
  in-place mop-up for mechanical comment fixes at loop tail — the cheap path that already
  existed). An advisory fixed mid-loop widens the next re-review to everything the fix touched.
- **Delta reviews verify blocking resolutions and stop re-deriving the world.** Unfixed
  advisories are the protocol working, not a gap to re-report; premises the prior round proved
  (live registry state, sibling-repo behavior) are re-derived only where a fix commit touches
  them.
- **Comment and prose findings are advisory by default and earn one sentence, not research.**
  Reviewer rule: harm from following the words is what promotes one to blocking; a comment claim
  that takes live-system or history archaeology to falsify was not worth the archaeology; one
  report is the finding's whole lifecycle. Verdicts now hinge on the impact tag — `signoff` =
  nothing blocking — matching what the better reviews already did in practice.

## 2026-08-11 — the prose keeps the portability the contract promises (v0.4.1)

Triage #564, both items; commit `ba49d3f`, the same day as 0.4.0 and until 2026-09-02 recorded only
there. The skills, the sweep tooling and `residual-sweep.md` drop the tracker-tool vocabulary —
Trello, board and list names — for the workflow's own roles and states: intake queue, operator's
action queue, deferred/rejected, one slice card advancing triaged → planned → in progress → done;
`project-contract.md`'s host-conventions section (then § 6, now § 3) names that vocabulary plus the
Solution Known mark as what the host convention maps onto its concrete tracker. KubeCoder incidents cited as rationale (slices 070/125/152,
card #469, `../HelmCharts`) become anonymous incidents with the same teeth, and slice-dag's worked
example is rebuilt from a fictional project.

## 2026-08-11 — the phased-plan rebuild comes home (v0.4.0)

KubeCoder vendored 0.3.1 back onto its `main` on 2026-07-31 and rebuilt the pipeline there
(`KubeCoderSpecs/ai-workflow-redesign/`), against a design that replaces the task-folder model with
a **phased plan**. Four pilot slices ran it end to end — 114, 125, and the parallel pair 104/107 —
at $56–164 each, with the pathologies the redesign targeted staying dead all four times. This
release is that rebuild ported home, and KubeCoder's copy is deleted in the same change: the
workflow has one home again.

**The plan is the queue.** `task_runner.py` becomes **`run_loop.py`**, driving one `plan.md` of
`### P<id>` phases instead of `tasks/NN_slug/` folders. Each phase opens with a `Target:` line (a
`kc project list` component *or a sibling repo* — cross-repo phases are first-class now), document
order is authoritative, and only the driver stamps `✅ DONE`. Every agent in the loop may edit the
plan; appending a phase is how work grows, bounded by a **generation bar** that folds small in-scope
touch-ups in early and cards the rest at close-out.

**The loop owns the whole slice, not just the merges.** After the last phase: a loop-tail
`lint`+`build`+`test` sweep across every touched repo, a completion consult, then a **test phase**
and a **doc phase**, each "read the project's doc and execute it". The driver holds the spec repo's
devlock across both, and under that hold pushing and rolling dev for verification is
pre-authorized — prd stays explicitly operator-gated. Two new agents serve them: **`doc-writer`**
(diff-based over the whole shipped slice) and **`rebase-agent`** (mechanical rebases onto a moved
base, on Sonnet). A fourth `CLAUDE.md` contract line, **`Slice doc plan:`**, is what the doc phase
resolves through.

**The plan loop is one structural round.** `plan_loop.py` no longer iterates: a writer pass, a
reviewer pass, and exit — findings go to the operator for adjudication, whose rulings land in
`plan.md` and drive exactly one fix pass. The review is not optional; exit 0 is refused without a
reviewer verdict on file.

**The grounding ledger is gone** — `grounding_check.py`, `grounding_dispatch.py`, the
`slice-grounder` agent and `grounding-ledger.md`. Grounding survives as evidence citations in
`verification.json`, whose acceptance criteria are outcome-level. Also retired: `plan-briefer`,
`plan-scribe`, `slice-verifier`, and the `write-task` skill (a plan phase is a heading, not a
folder to author).

**New: the residual-sweep lane** (`sweep_slice.py` + `residual-sweep.md`). Cards whose acceptance
criteria triage can write from the card text alone batch into a mechanically generated slice that
skips `/dev:plan-slice` entirely and runs on the ordinary loop.

**This repo gains a gate.** `kc project test|lint` now run the plugin's ~4,700 lines of suite here
(159 tests) — before, nothing in AIWorkflow could run them, which was survivable only while
KubeCoder held a copy. `tools/analysis/` retires with the move: `slice_cost.py` ships in the plugin
and prices a slice from the run's own state records, superseding `slice_costs.py`, which guessed a
session's slice by regex over raw transcripts and hardcoded a `-work-KubeCoder` project map;
`runner_sessions.py` read a `task` key `run_loop.py` no longer writes.

Not ported, deliberately: KubeCoder's `update-docs` skill and `track_build.py` stay project-owned —
the first because a project's documentation model is its own, the second because it is CI tooling
that never belonged to the pipeline.

## 2026-07-29 — `kc status` joins the preflight (v0.3.1)

Preflight's v1 note said "no daemon-reachability check — the first `kc session create-headless`
failure is the signal". `kc status` now exists (worker daemon over loopback `/healthz`, controller
reachable *and* authenticated), so the signal moves to step one: **`--for plan` and `--for run` gate
on it**, as an environment failure (**exit 2**, alongside the `kc`-on-PATH check) — a dead control
plane means every dispatch fails, but nothing in the project is wrong, so the project is not the one
asked to fix it. The check runs before the repo is resolved and relays `kc status`'s own report,
whichever stream it came out of.

**`--for triage` is deliberately exempt.** Triage dispatches nothing and touches no `kc` surface —
it is intake, doable without the repo. The cost of the check there is a false gate, not the 20ms.

`preflight.py` gains its first suite (7 tests) covering the check, its exit code, its position in
the sequence, and the profile split.

## 2026-07-29 — the last KubeCoder sync (v0.3.0)

KubeCoder — the repo the workflow was developed and validated in — now runs inside a KubeCoder
environment and installs this plugin like every other repo. This sync ports everything its vendored
copy learned since the 2026-07-16 baseline (KubeCoder `912da03`, 35 commits), after which the
vendored copy is deleted and **the plugin is the workflow's only home**: improvements land here
first from now on, there is no upstream left to sync from.

Five sub-syncs, each its own commit:

- **The grounding ledger** (`grounding_check.py` + `grounding_dispatch.py`, suites,
  `grounding-ledger.md`). Claim→source ledgers with mechanical drift checking: the checker
  re-greps every entry's anchor, `--repair` fixes `MOVED` lines with no model involved, and
  tiered handling routes real drift to a scoped re-grounding pass — only a falsified load-bearing
  claim reaches the operator. Both scripts derive the repo root from `git rev-parse
  --show-toplevel` at the caller's cwd (the vendored copies hardcoded their repo).
- **The runner.** The review loop's economics replace the cap-3-plus-2-grants scheme: round 1's
  fix is automatic, every later `issues` verdict goes to a funding consult that judges the
  findings against a bar that rises each round, and the old cap survives only as a backstop (5)
  at which funding is withheld. Rounds bank on a verdict, not on dispatch; rounds 2+ are
  delta-scoped to the fix range; every round is told the gate's verified state. D177 graded
  writer routing lands (`task.json`'s `grade` picks round 1's model — `mechanical` → Sonnet,
  `standard` → Opus, `gnarly` → Fable; every later round runs Opus, and a Sonnet round 1 licenses
  the fix round to redo rather than patch). Fix rounds are fresh sessions (a resumed round's
  accumulated context cost ~2.2× per turn). Account session-limit windows are waited out and the
  round redispatched — never nudged, consulted, or counted. Grounding freshness rides every
  initial writer dispatch, and the checkpoint consult gets a whole-ledger drift summary as
  deterministic input.
- **The plan loop** (`plan_loop.py` + suite, `plan-loop.md`) — `/dev:plan-slice`'s mechanical
  half, which previously had none: fresh plan-writer/plan-reviewer rounds against a stored review
  budget (4, `--grant` extends, `--reopen` re-enters a done loop), `questions` verdicts that pause
  the loop for operator rulings, delta-scoped re-reviews, grounding `--repair` before every
  dispatch and `--prune` at GO, then hygiene, cross-reference lint, and deterministic
  `verification.json` seeding. Three new agents — `plan-briefer`, `plan-scribe`,
  `slice-grounder` — and the `plan-slice` skill rewritten around the loop: the coordinator holds
  decisions, not documents.
- **Close-out and the remaining prose** (`close_slice.py` + suite): the mechanical half of
  `/dev:run-slice`'s close-out — README entry Pending → Completed, folder to `slices/completed/`,
  staged by name, commit left to the session. Run-slice gains a grounding preflight
  (whole-ledger `--repair`; tier 2 dispatches a scoped re-grounding, tier 3 stops before the
  runner starts). The nested-delegation house rule lands — delegate the reading, keep the
  judgment — and `slice-verifier` / `arch-design` fan their per-item reads out under it.
- **The contract docs** reconcile into topic docs, one home per claim: `task-workflow.md` keeps
  the shared contract; `task-runner.md`, `runner-state.md`, and `agent-dispatch.md` (re-authored
  around the `kc session` seam) take the mechanics. `/dev:onboard`'s delete-list now names
  everything the plugin supersedes — eleven agents, five scripts, six contract docs.

Not ported, deliberately: `PROJECT_DIRS` and its `mcp-server` fix (the manifest is the component
source here, so the bug cannot exist); KubeCoder-specific prose — the hardcoded project list in
`plan-writer`, the `cross-repo-tasks.md` required-reading pointer, the `../KubeCoderSpecs`
decision-index path, and `task-workflow.md`'s board-states section (tracker wiring is
host/project business); `update-docs`'s fan-out half (it belongs to the unbuilt `upkeep` plugin);
and `track_build.py`, which is CI-wait tooling, not workflow, and stays with its project.

## 2026-07-16 — the merge runbook becomes `/dev:merge-repos`

`runbooks/MERGING.md` → `plugins/dev/skills/merge-repos/SKILL.md`. Not a move: the runbook was
written against the template era and three of its load-bearing claims had rotted.

- **Phase 3 pointed at a source of truth that no longer exists** — "execute `AIWorkflow/ADOPTING.md`,
  apply its Step 1 copy-map and Step 2 variable substitution", at an absolute path predating `/work`.
  The plugin rework deleted the copy-map, the Jinja vars, and all of `scripts/`. Phase 3 is now two
  halves: project scaffolding sourced from `../DesignAssistant` (which still has it), then
  `/plugin install` + `/dev:onboard`. `build-all.py` and `run-suite` stop being copied scripts and
  become the manifest's `build:`/`test:` statements — the runner gates on `kc project test`, so that
  is where they belong.
- **One baked-in decision inverted.** The runbook said the four per-stack dev agents "stay
  per-subproject in `backend/.claude/agents/` + `frontend/.claude/agents/`". `/dev:onboard` deletes
  exactly those now. The skill says to leave them for onboard to sweep rather than hand-delete.
- **Learning #4 (the `orchestrator/pyproject.toml` Jinja vars) is gone** with the templates it
  described. The other eight survive; their sources re-point from the dead template to
  DesignAssistant.
- **Per-repo status moved to the issue tracker** (cards #234–236, one per remaining repo). Work
  state does not belong in a procedure that rewrites itself after every run. IoTSupport's run
  history is dropped — it is done, and git has it.
- `code_health` is not copied into new merges; the runbook was seeding the fork the archive is
  removing.

The skill is **finite**: DHCPApp, ElectronicsInventory, ZigbeeControl, then delete it. Its own
frontmatter and card #236 both say so.

## 2026-07-16 — `/dev:onboard`, and the allocator moves into the plugin

A seventh skill: `/dev:onboard` brings a repo onto the pipeline. In the template era onboarding was
mostly copying — skills, agents, scripts. The plugin ships all of that, so what is left is the parts
a plugin *cannot* provide: the project describing itself, and the cleanup of whatever it used before.

- **Retiring the old in-repo workflow** is by name, not by folder, and sweeps **every** `.claude`
  found recursively (older layouts put agents per-subproject). It deletes only what `dev`
  supersedes — including a `docs/**/task-workflow.md`, which the plugin now owns and which would
  otherwise sit there as a second, drifting contract. The four `upkeep`-era commands (`update-docs`,
  `refactor-audit`, `quality-*`) are explicitly **left**: `upkeep` is not built, so deleting them
  removes capability nothing restores.
- **The manifest's `test:` statements are the onboarding decision**, now that the runner gates on
  `kc project test`. A component that declares none is green by definition — right for a docs-only
  component, and the skill says so rather than inventing a gate.
- **The spec repo is scaffolded or reshaped, not assumed.** Preflight only checks the path is a
  directory, so a repo can pass preflight and still die at `/dev:triage` on a missing allocator or
  `slices/backlog/`. The bar is **shape, not contents**: the tree and its lifecycle folders, the
  `.gitignore`, the README `## Pending` list — plus whole superseded eras archived wholesale.
  Old-format slice *bodies* are explicitly left alone: `/dev:plan-slice` reads one and deals with it
  when it plans it, and reworking a slice nobody is planning is speculative effort spent without the
  context the planner will have. Numbers are never recycled or renumbered.
- **Done is machine-checkable:** `preflight.py --for run` exits 0.

**`allocate-next-slice.sh` moves into `plugins/dev/tools/`** and takes the spec repo as an argument
instead of deriving it from its own location. `/dev:triage` calls the plugin's copy, so a spec repo
carries none: N copies across N spec repos were N chances to drift, and the numbering space is the
project's while the algorithm is the workflow's. The repo's template-era `specs/` reference tree
(the last of the Jinja placeholders — `{{ project_short }}`, `{{ specs_repo_path }}`) is deleted
with it.

## 2026-07-16 — the six commands become skills

`plugins/dev/commands/<name>.md` → `plugins/dev/skills/<name>/SKILL.md`, one directory per skill,
each with a mandatory `name:` matching its directory. **Nothing about invocation changes:**
`/dev:triage`, `/dev:run-slice`, … resolve exactly as before, and every `${CLAUDE_PLUGIN_ROOT}`
reference, `argument-hint`, and `write-task`'s `allowed-tools` carry over untouched. Claude Code
loads skills and commands into one registry — the move is a layout change, not a behavior change.

The motivation is that `commands/` is the legacy path: Claude Code 2.1.211 tags it
`loadedFrom: "commands_DEPRECATED"` internally while skills load as `"skills"`. Skills also unlock
per-skill supporting files and `context: fork` if the pipeline ever wants them.

Verified against the running build rather than the docs (the network here resolves them to a
captive redirect): the binary's own strings confirm plugin-sourced skills are both user- and
model-invocable, `name`/`description` are the only required frontmatter, and `version:` is **not**
required. A widely-cited GitHub issue (#41842) claiming plugin `skills/` never register as slash
commands does **not** hold for this build — Anthropic's own `example-plugin` ships a skill whose
body states the two formats are "functionally identical … only the file layout differs."

## 2026-07-16 — the runner runs the gate; the tester becomes a fixer

Syncs the workflow changes KubeCoder validated after the plugin rework (its commits `ca1d5c1`,
`2d7c320`, `6f8a9c2`, `8b1d6b6`, `c88c3d8`, `d08d5ea`). The rework of 2026-07-12 migrated from
KubeCoder's `.claude/` + `tools/`, so that is this sync's baseline; everything KubeCoder changed
since is either here, or recorded below as deliberately not ported.

- **The runner runs the gate.** The `code-tester` agent is gone. Detecting green is deterministic —
  no session is spawned to learn the gate's color — and only fixing red needs a model, so a
  `test-fixer` spawns on red and its `clean` is confirmed by a gate re-run, never trusted. **A red
  gate cannot merge** (new bail reason: `gate_red`); red can stall a task, never ship it.
- **The gate is `kc project test --project <name>`, not a script path.** KubeCoder's
  `<project>/tools/run_tests.py` is a stopgap for exactly this by its own docstring, and
  `project-contract.md` already declared the seam — so the contract ported, not the path. It runs
  from the repo root: `kc` resolves `.kubecoder/project.yaml` against its own cwd with no upward
  walk. What "test" means for a component is the operator's call, declared in the manifest; a
  component that declares no statements is green by definition, and that is a valid answer, not a
  gap for the runner to second-guess. `kc` rejecting the component *name* is different — that is
  `protocol_failure`, since the name came from `kc project list`.
- **`grounding.md` replaces `focus_notes.md`.** The writer keeps a claim→source ledger for
  behavior-describing prose; the reviewer verifies citations instead of re-deriving every claim
  (slice 084: each fix round minted new false claims — a vague sentence sharpened into a precisely
  false one).
- **The review cap becomes a budget** (2 → 3, extendable by 2 grants to 5). A finding raised in the
  final round had its fix written but never re-reviewed; `another_round` buys the confirming round
  instead of merging it unseen (slice 082: 4 of 11 tasks, every one a real defect).
- **The plugin has tests.** KubeCoder's runner suite ports (23 tests), with the `kc` seams stubbed.
  It caught a real port defect immediately: `_task_state` must back-fill keys missing from states
  written before those keys existed, or any resume across this change dies on `KeyError gate_runs`.

Not ported, deliberately: `af72dfc` (adds `RETEST_PROMPT`, which `d08d5ea` then deletes — the
plugin never carried it); KubeCoder's `CLAUDE.md` changes (project facts with no plugin
destination — the plugin cannot ship a `CLAUDE.md` by design); and KubeCoder's `slice-dag.md`, where
the plugin is the fresher copy. `run-slice.md`'s `gate_red` route was authored here — KubeCoder's
own copy never grew one.

## 2026-07-12 — the workflow becomes the `dev` plugin (v0.1.0)

The slice workflow stops being templates you copy into a repo and becomes an installable Claude Code
plugin, `dev`, hosted in this repo's marketplace (`.claude-plugin/marketplace.json`). Instead of
copy-and-fill, a repo describes itself: everything that was a Jinja blank or a hardcoded per-repo
constant is now either a `kc` call or a short `CLAUDE.md` entry.

- **kc-native runner.** `task_runner.py`'s three project-specific seams collapse into `kc`:
  `PROJECT_DIRS` → `kc project list --output=json`; the `claude_session.py` wrapper (retired) →
  `kc session create-headless|send|status|end`; `FORCE_PROMPT_CACHING_5M=1` → `-e` on
  create-headless. `REPO_ROOT` now comes from `git rev-parse --show-toplevel` (the runner no longer
  lives in the target repo). Agents spawn namespaced as `dev:<role>`; consults spawn bare. Verified
  against the actual kc surface (KubeCoderSpecs slice 079): the flag is `--output=json`, and the
  status snapshot carries `sessionId` (empty until the first turn).
- **Plugin surface.** 6 commands (`triage`, `plan-slice`, `run-slice`, `write-task`, `slice-dag`,
  `arch-design`) → `/dev:*`; 8 agents; `task_runner.py` + a new stdlib-only `preflight.py`; contract
  docs (`task-workflow.md`, `project-contract.md`, `preflight.md`). All plugin-internal paths use
  `${CLAUDE_PLUGIN_ROOT}`.
- **Project contract.** `.kubecoder/project.yaml` + three machine-checkable `CLAUDE.md` lines
  (`Spec repo:`, `Slice testing strategy:`, `Design philosophy:`), enforced by preflight (profiles
  `--for triage|plan|run`). Issue-tracker + notification wiring is referenced generically; the
  concrete form lives in the host `~/.claude/CLAUDE.md`.
- **Repo rework.** `orchestrator/`, `project/`, `EXAMPLE.md`, and the retired `tools/ai_workflow`
  scripts are deleted; `MERGING.md` moved to `runbooks/`; `README`/`ADOPTING`/`AUTHORING` rewritten;
  the auxiliary commands + `documentation-model.md` parked under `plugins/upkeep/` as backlog for a
  planned second plugin.

Not yet live-tested against `kc` (no `kc` in the authoring env) — the operator validates on a real
slice. See `plugin-plan.md` for the full plan and open items.

## 2026-07-10 — #175: the task-runner workflow (developed in KubeCoder, not yet synced here)

The workflow's execution core moved from LLM-driven skills into a script. Developed and validated
in `../KubeCoder` first; this repo's templates (`orchestrator/`, `project/`, `tools/`) sync after
the validation slices. An adopting repo replays:

**New pipeline.** `/triage` → `/plan-slice` → `/run-slice` + `tools/ai_workflow/task_runner.py`.
Canonical contract: the target repo's `docs/conventions/task-workflow.md` (folder layout, verdict
schema, bounded loops, escalation ladder, session mechanics).

**Skills.**
- `/write-slice`, `/major-change`, `/minor-change` — **deleted.** Triage's output folder *is* the
  slice (`slices/NNN_slug/slice.md`; triage allocates the number, opens the Kanban card, archives
  source cards, adds the README Pending line). The major/minor distinction no longer exists —
  planning is slice-level, execution is uniform per task.
- `/plan-slice` — **new**: interactive session that dispatches plan-writer/plan-reviewer to break a
  slice into 3–6 ordered, project-local tasks (10 the hard limit — the cap is per slice, not per
  project as pre-#175); verifies requirement fidelity itself; seeds `verification.json`. Task
  folders are `tasks/NN_slug/` — two-digit ids, visually distinct from three-digit slice numbers;
  a letter suffix (`04a`) inserts a task between existing ones mid-run.
- `/run-slice` — **rewritten thin**: preflight → launch the runner as a background shell → handle
  bail-outs (`bailout.json` reasons → `/write-task` + `--resume`, or defer to operator) →
  close-out. It never drives the dev loop.
- `/write-task` — **new**: author one task folder from a findings / missing-task write-up.
- Every skill carries a self-sufficient `description:` frontmatter (the root CLAUDE.md skill list
  is gone).

**Agents.** All dev agents rewritten to the thin shape (identity + output contract + bounds); the
output contract is literally the verdict-file schema. `code-tester` (Sonnet, fresh per round,
fixes-and-closes trivial issues) and `test-agent` (Sonnet, verification handovers) are new;
code-writer loses testing (keeps lint); reviewers describe problems and never prescribe fixes;
tester and code-reviewer receive `slice.md` and the task's `plan.md` as requirements — framed, not
raw: the tester mines the plan for coverage but never treats it as verified truth, the reviewer
judges outcomes rather than approach (plan deviation that meets requirements is not a finding;
missed planned edge behavior, broken pinned interfaces, and silent substitutions against
`slice.md` are), and both are scope-guarded (the slice spans tasks; only this task is under
test/review). The plan-writer's companion JSONs
(`requirements.json`, `file_map.json`, `test_plan.json`) are gone. The external-surface-probe /
substitution-test blocks are deleted in favor of a one-line grounded-claims rule. "Never work
around environmental problems — report `blocked` and stop" is now a bound in every agent.
`slice-verifier` (the `/run-slice` close-out check, on probation) keeps its evidence discipline
unchanged but is reframed for the new pipeline: the log is seeded by `/plan-slice`, not maintained
by an orchestrator, and its artifact blindness now names the current slice-folder files — it
deliberately does NOT read `slice.md`/`plan.md` (unlike the dev-loop tester/reviewer), staying the
one check with no shared framing.

**Tools.** `claude_session.py` gains `--cwd`, `--agent`, `--model`, quiet-by-default stderr
(`-v` restores) and a `run_claude()` library entry; `task_runner.py` is new (spawns fresh
`claude --agent` sessions with `FORCE_PROMPT_CACHING_5M=1`, cwd = the task's project);
`track_build.py` gains `--diagnose`. A session that ends without its verdict file or with
uncommitted changes gets **one resume-nudge** to finish its protocol; after that a missing verdict
is `blocked` and a dirty tree bails — the runner never `git add -A`s an agent's leftovers.
Runner output goes to `<slice>/log.txt`, never stdout (`-v` echoes it) — the orchestrator reads
exit code + `state.json`/`bailout.json`, so no progress stream ever floods its context. A crashed
run (host restart, quota stop, Ctrl-C) reattaches on `--resume`: `state.json` tracks the in-flight
session id and the worktree is preserved for it (consults and timed-out sessions never reattach).
The post-task checkpoint consult is unconditional (`--no-checkpoint` removed), and preflight fails
hard (exit 2, both in the runner and `scripts/preflight.py`) on a dirty working tree.

**CLAUDE.md set.**
- Root: stripped to a generic project brief (orchestrator guidance, skill list, agent management,
  deploy/cexec mechanics, Trello/notification detail all removed). Keep: slice-workflow pointer,
  specs layout, commit discipline + the push-green-light hard rule, design philosophy summary,
  conventions, issue-tracking pointer.
- Deploy happy path → `docs/operations/deploy-operations.md`; cexec was already in worker docs.
- Two-board Trello model + MCP ids + card conventions + push-notification rule →
  `~/.claude/CLAUDE.md` (host-global; cross-project by design). **Deferred:** the same content
  into the env-pod CLAUDE.md template (worker `internal/claudemd` — application code, needs a
  task).
- Subproject CLAUDE.mds: Design-philosophy → `docs/conventions/change-discipline.md` (now with the
  internal-vs-external boundary), Decision-making sections deleted, testing policy notes → each
  project's `docs/testing.md`, worker's VS-Code packaging → `worker/docs/vscode-extension.md`.
- "Never dismiss failures as flaky" lives in code-tester/test-agent definitions + a run-slice
  note, not CLAUDE.md.

**Docs.** `documentation-model.md`: diet rule ("state every fact exactly once; no recap
sentences; 100 lines is big") + primary doc keeper is `/plan-slice`.

**Deploy verification → a project slice test plan.** `/run-slice`'s close-out no longer hardcodes
the push/CI/live-test dance. The skill is repo-agnostic (this repo owns it; targets hold a copy), so
its deploy-verification section is now a **bare pointer**: run the project's slice test plan once the
tasks are merged. All testing-strategy detail — whether it pushes, what it checks, how findings
resolve — lives in the **project-owned** `docs/operations/slice-test-plan.md`. An adopting repo
**authors its own** such doc and repoints the deploy-verification line in
`docs/conventions/task-workflow.md`. KubeCoder's plan (the worked example, because it has no isolated
per-slice test environment): one operator gate → fetch/rebase/push/CI → live tests on prd, findings
fixed in-slice only on significant breakage (minor/cosmetic defer to a related slice; doubt to the
operator), so each in-slice fix means another push-and-test gate.

**Known open items.** Skill-vs-agent-type naming collisions (`arch-design`, `update-docs` vs
`update-architecture`) unresolved; Trello **Accepted** list is vestigial (triage now archives
source cards directly); docs-diet splitting of oversized topic docs (`config-model.md` etc.) not
yet done; env-template CLAUDE.md addition deferred (above).
