# The close-out report — one record per slice for everything out of the loops' scope

Every plan and run agent puts what it notices but the loops will not act on in the slice's
close-out report: a bug it will not fix, a keystroke only the operator can make, an event that
deviated from an uneventful run, a choice that is the product owner's, an improvement. The
author of an entry says what it is, in labels the tool checks; a table in the tool routes the
entry from those labels — to the operator, to the wrap-up, closed, or to the record. At the
run's end the report is rendered once, as a document Pilot reads: the operator answers it in the
app, Pilot writes the answers back, and the run's continuation carries them out
([pilot.md](pilot.md)). Nothing from a run is carded per finding.

**The record is `<slice>/close-out.json`; at the run's end it is rendered into `close-out.md`,
the document Pilot reads, and `close-out-record.md`, the record attached to it**
([close-out-template.md](close-out-template.md) has the three shapes). An entry is data for its
whole life, from the plan loop's first append to the continuation's last ruling.
`${CLAUDE_PLUGIN_ROOT}/tools/close_out.py` is the one pen, and no agent edits any of the three
files by hand; its verbs are in [the template](close-out-template.md#the-verbs). Both loops import
the modules that do its work, `close_out_*.py` beside it, and every dispatch names the tool beside
the report's path — which it takes as its positional, the slice directory or the report itself, so
the first call works — with the labels each kind carries and how they pair, from the tables
`append` refuses by, and the arguments of `append`, `note` and `strike`, rendered from the tool's
own parser (`close_out.verb_usage`), so no `--help` turn or refused call is spent; `amend` is named
with the flags of its own, the rest being `append`'s.

**The write model.** Until the report is rendered at the run's end, the store is open to everyone
with the pen — an entry's appender, the reviewers, the wrap-up. `amend` corrects any live entry,
`relabel` its labels, `propose` its proposal, `note --replaces` a note someone wrote on it. No verb
takes a write back: what was written wrong is written again, and the entry's notes keep what it
replaced. So are a strike, what `rule --did` recorded and a criterion `settle` gave `pass` or
`fail`: the same verb on the same id replaces the first, on a closed report too; one that would
change nothing is refused. A strike that should not be there at all is the one exception:
`unstrike` puts the entry back, and keeps what the strike said as a note.

An `amend` gives a field whole, or with `--replace OLD NEW` one passage of a field, refused unless
OLD stands exactly once in the entry's fields; the result is checked as `append` checks it. Every
one says who amends (`--amended-by`) and why (`--note`), and its history note holds both and what
stood in each field it changed. `--by` is the entry's author, given only where that is recorded
wrong.

Nothing renders on a write; [when it is rendered](#who-writes-what-when) is the run loop's. After
the last render only the run's continuation writes, through `absorb`, `fix-now`, `rule`, `fold`,
`settle` and `close`, and the fixes pass it starts: the wrap-up's card requests, the driver's
entries and its record of what landed. A `close-out.md` that carries Pilot's answers is never
rendered over: a render writes the record alone.

## What it is — and is not

**Only for what is out of scope of the plan and run loops' own action.** Anything in scope
already has a home: the plan (phases, rulings, done-records), `verification.json`, the review
files, a `question` verdict that pauses the loop. The report is not a thinking scratchpad, not a
substitute for asking the operator when the run needs an answer (a `question` verdict pauses; a
report entry stops a run only where it says that something must land first), and not a place to
restate the plan. It is the release valve for everything an agent would otherwise have to decide
what to do with — the destination is fixed (put it in the report), the shape is fixed (the entry
and its labels), and the table routes.

**About the work, never about working.** The report holds what the operator needs to judge what
the slice hands over. What got in an agent's way while it worked — a tool the sidecar lacks, a
wait that hit a cap, a call the harness refused, an error that hid its cause, a plugin defect —
is the other channel's: the agent posts it to Fieldnotes with the `fieldnotes` MCP tool `post`,
which the host's `~/.claude/CLAUDE.md` describes and every dispatched role is spawned with
([agent-dispatch.md](agent-dispatch.md#spawning)). It reaches the operator curated and across
projects instead of once per slice, and it is what keeps a report at the length that gets read.
The line is the agent's to draw and is easy to draw: would the entry change what the operator
thinks of this slice's outcome? An event that did — a proof that could not be run because the
validator was down, so the criterion stays open — is the report's, as the event it was; the
outage itself is Fieldnotes'. An improvement of the workflow — the agents that build slices,
their suites and gates, CI, the tools they run — is Fieldnotes' too, posted as an `idea`: the
tool refuses it as an entry and says where it goes.

## The labels

An author says what it knows about the thing it reports, and is never asked where it goes: it
does not know the operator's bar, and a bar written into every role cannot be moved. What it
would do about it is a recommendation, its proposal (below), never a route.
The facts are the ones an entry states in prose already — what has to happen for the problem to
show, what is then experienced, whether it then says so itself, what is decided about the fix,
where the fix lives — given in a vocabulary the tool checks. `close_out.py labels` prints this
section.

**Where the author cannot tell, the label is `unknown`** — never a guess; the wrap-up then
looks. `trigger`, `impact`, `signal` and `fix` take it, as do `benefit`, `felt`, `change`,
`size` and `prevents`.

**The kind** says what sort of thing the entry is, and gives the entry its id: the kind's
letter and the next number in order of arrival. An id is given once; a kind corrected later
does not rename the entry.

| kind | id | |
|---|---|---|
| `action` | A | one thing only the operator can do, that something waits on — a criterion, a push, a run. It reads as an imperative ("Create the `IaC/ArgoCDTools` Jenkins job") |
| `decision` | D | the entry puts a choice that is the product owner's as a question: options to pick from, a convention to rule on |
| `event` | E | something happened to the run that an uneventful one would not have had: a bail-out, an appended phase, a blocked proof re-routed, a live run that exposed what the suite hid. A phase or a round that went right is not an event — the run header counts them |
| `defect` | B | the code, the configuration or the deployed system does something wrong today, however rarely |
| `prose` | P | text is wrong, stale or missing — a document, a comment, help text, a message — and the behaviour is not in question |
| `test-gap` | T | a test is missing, pins nothing or cannot fail, and the code it would guard is right today |
| `improvement` | I | nothing is wrong today: a guard against what does not occur with the code as it is, a cleanup, behaviour the product could have or have otherwise. Its headline is what it proposes, not the symptom |

**What is wrong, or could go wrong** — the labels of every kind but `improvement`:

| label | value | |
|---|---|---|
| `trigger` | `normal-use` | shows on a path ordinary use takes |
| | `ordinary-condition` | needs what ordinary operation produces now and then: a restart, a second environment, a slow dependency, an upgrade, a legitimate but particular input |
| | `fault` | needs a fault, a narrow timing window, a misconfiguration, a misuse, or several conditions together |
| | `future-change` | cannot show with the code as it is |
| | `none` | there is no problem that could show |
| `impact` | `severe` | data lost or corrupted, something exposed, or a failure that cannot be recovered without repair |
| | `broken` | a wrong result, or a flow that fails or stays stuck until somebody intervenes |
| | `degraded` | it works, and somebody is told something wrong or notices it is worse: a wrong message, status or document, a fault that corrects itself, a slowdown |
| | `none` | nobody would notice; what is cosmetic is here |
| `signal` | `loud` | when it happens it says so itself: an error, a crash, a refused request or deploy, a red gate, a flow that visibly stops — whoever meets it knows that something went wrong |
| | `silent` | nothing says so: a wrong result taken for a right one, a protection that does not protect, data lost or changed without a message, a step skipped and reported done, a status that states something false and reads as true |
| | `none` | the entry has no impact, so there is nothing to announce |
| `fix` | `one-edit` | the entry states the exact change, in one place |
| | `several-places` | known and mechanical, in more than one place |
| | `design` | a choice with consequences is open, or the change adds behaviour — a code path, a piece of state, a process, a gate |
| `area` | `plain` · `sensitive` | sensitive: the change touches concurrency or timing, the layout of stored data, a wire contract, or authentication and secrets |
| `repo` | a name, or none | the repository the fix lives in, by its directory name; `none` for a fix or an event that lives in no repository, such as a manual act, which no route that needs a repository takes |
| `for` | a slice, optional | the slice still to run that should take the entry, by its number — one a project's plan names that no folder holds yet among them; `relabel --for none` clears it |

**What could be better** — the labels of an `improvement`, which says what the change would
bring and what it would take:

| label | value | |
|---|---|---|
| `benefit` | `user` | somebody using the product is better off: what they see, can do, or have to do by hand |
| | `operations` | whoever deploys, runs, upgrades or recovers the system |
| | `workflow` | the agents that build slices, their suites and gates, CI, the tools they run. This is Fieldnotes', not an entry |
| | `code` | whoever maintains the code or the documentation |
| `felt` | `in-use` | as things are today, each time or on ordinary occasions |
| | `after-change` | only once somebody changes something, or something outside changes |
| | `after-incident` | only when something goes wrong first |
| | `not-observable` | nobody would notice the difference |
| `change` | `remove` | it takes something away: code, a duplicate, a step |
| | `adjust` | it changes what exists, in place |
| | `add` | it adds something: behaviour, a check, a gate, an alarm, state, a process, a document |
| `size` | `one-edit` · `several-places` · `design` | as `fix` above |
| | `investigate` | something is to be looked into before anything changes |
| `product-call` | `yes` · `no` | it changes what a user of the product sees or can do |
| `prevents` | `severe` · `broken` · `degraded` · `nothing` | the worst it would prevent, on the scale of `impact` |

`area`, `repo` and `for` are an improvement's as well.

**Which labels an entry carries:**

| kind | carries |
|---|---|
| `defect`, `test-gap` | `trigger`, `impact`, `signal`, `fix`, `area`, `repo` |
| `prose` | the same without `area`: prose has no sensitive area |
| `event` | `trigger`, `impact` and `signal`; with an impact other than `none` also `fix`, `area` and `repo` |
| `action`, `decision` | `trigger`, `impact` and `signal`; the others where the entry names a fix |
| `improvement` | `benefit`, `felt`, `change`, `size`, `product-call`, `prevents`, `area`, `repo` |

**The grade** is for an entry of any kind that has one: `major` (a wrong result or a broken
flow, unfixed) · `minor` (a real defect with a contained consequence) · `nit` (true, no
practical consequence today) · `cosmetic` (no behavioural or informational consequence — a
stale line pointer). The reviewer's own Blocker/Major/Minor never reaches the report: a Blocker
gets fixed.

**Where the line is drawn:**

- **Wrong today, or better tomorrow.** A defect, prose and a test gap say that something should
  be fixed; an improvement says that something could be better, safer or simpler. A hardening
  against what cannot occur with the code as it is, and a cleanup, are improvements.
- **A decision asks its question.** Its headline is the question; its body opens with what was
  chosen and whether it has shipped. Its options are fields, two or more (`--option`, the label
  and one line), the one in effect saying so, each line with what switching to it would cost — a
  revert, a migration, a changed contract, work redone — and the one its author would pick is
  `--recommend`, in place of a proposal. `Consequence:` is what is experienced while the choice
  in effect stands, as for every kind. An account of what the writer did, with the alternatives
  somewhere in a paragraph, is not a decision, and an entry that ends in "the operator's call"
  is what it was before that sentence. A ratification — a change already shipped, with no
  alternative but undoing it — says so in its first line, and its options are keep and revert.
- **An action is one thing to do, and nothing waits on a notice.** Its headline is the
  imperative, and its author can say who waits on it — a criterion, a push, the run. An "if"
  makes it a decision. A fact nobody has to act on — a surface that changed, a step that was
  taken, a convention the slice kept — is not an entry: what an owner might want to rule on is
  a decision put to them, the rest is nothing. An action whose `Consequence:` is none is a sign
  the kind is wrong.
- **An improvement says its change.** "Quiet the MCP SDK's INFO lines in the mcp log" is the
  headline; "the SDK's lines outnumber ours" is the body's first sentence. An improvement whose
  headline asks a question is a decision, with options: the tool refuses the question mark and
  says so.
- **A limit the plan chose is not a defect.** An entry that proposes to lift it is an
  improvement; one that only records it restates the plan and is not an entry.
- **Input for a later slice is `for`, beside the kind**: a defect that a later slice should
  take is still a defect.
- **An action, a decision or an event that describes a problem** carries that problem's
  trigger, impact and signal; one that does not carries `none` for each. An event whose findings
  are each entered elsewhere describes no problem of its own: its Consequence opens `none` and
  names the entry that carries each finding.
- **A test gap** carries the trigger, impact and signal of what it would prevent — as a rule
  `future-change`, and the signal of the fault as it would be met in use: a gate that stays
  green is what every test gap is.
- **Prose is labelled by what following the words does**: a procedure that fails when followed
  is `broken`, a stale pointer is `none`.
- **The signal is of the moment the problem happens**, not of how bad or how likely it is. A
  failure that destroys data under a stack trace is `loud`; a harmless wrong number that nobody
  questions is `silent`.
- **An error that follows by itself from the same act is `loud`**: a configuration that loads
  and then fails the pod's creation. What shows only through what follows from it — a disk that
  fills, a certificate that was never renewed — is `silent`.
- **A message that states something false is `silent`; an error whose cause is hidden or blamed
  on something else is `loud`.** Output that is visibly odd and no more is `loud`.
- **Of two outcomes, one of each, the signal is `silent`.**
- **What you fixed yourself is not an entry**; what is entered already and you fixed, you
  strike.

**The proposal.** Beside its labels an entry says what its author would do about it and why,
in a sentence or two (`append --proposal`), one line of at most 300 characters, which the CLI
refuses past: in Pilot it is the label of the one row that agrees, and the line the answered
block shows, so what it rests on goes into the body. An action and an improvement carry one from
their author, and a decision its options and the one it recommends in its place; the tool
refuses them without. A defect, a test gap or prose may carry one, and gets the wrap-up's where
the table brings it to the operator — a card request is a one-line proposal on the entry
restated as the card (`restate`, then `propose --card`); a risk gets one where its author gave
none or the code says otherwise (`propose`). A proposal is a recommendation, never a route: the
table decides who sees the entry, the operator what happens to it — but for one. A proposal that
opens `card:` or `card —` asks for a card, and an entry that carries one is not closed: it
comes to the operator as a card request ([below](#the-routes)).

**What must land first.** An entry whose fix must not wait for the run's end says what it must
land before (`--due`): the phase's `merge`, the `push`, Acceptance (`test`), or the report's
`close`.

**What is owed before the push** is every live entry due before it, whatever its kind, and every
one whose `area` is `sensitive`, except an improvement and one whose fix lives in a repository
that the slice cannot push. It can push every repository the run has a base branch of (`bases` in
`state.json`), those its phases landed in or target, and the spec repo. A `severe` impact alone owes
nothing: it says how bad the problem is, not that the push carries it (the operator's ruling on
AIWF-329). **What is owed before Acceptance** is every live entry due before it: one that says a
criterion is worded wrong, or an action, a precondition the operator sets up. The driver holds the
delivery on what is still owed ([run-delivery.md](run-delivery.md) § Delivery). Three things can be
written on such an entry:

- **A strike**, where it is resolved.
- **A note that clears it** (`note --clears push`, `note --clears test`), where it holds nothing up:
  the push does not carry what it describes, the criterion's wording stands, the precondition
  holds. It is the wrap-up's, or the run-slice session's on the operator's answer. An amendment of
  the entry ends it, and what else does is the hold's to say. A plain note clears nothing, since it
  may as well say that the push carries it.
- **A note that leaves it unsettled** (`note --unsettled push`, `note --unsettled test`), where it
  holds the slice up and is not one to fix first: an unpushed commit holds what the push must not
  carry, and none after it takes that out, or the slice falls short of a criterion worded right,
  which Acceptance fails. It is the wrap-up's, a code-writer's on what it met in a commit that a base
  has already, or once the wrap-up is over a phase's own role's. It clears nothing, and decides what
  the operator is recommended.

**An action's check.** An action whose being done shows in the tree or the pod says so as a fact
(`--check`, repeated for each): `env <NAME>` set in the pod that runs the slice, `file
<repo>:<path>` present, `origin <repo> <branch>:<path> contains <text>` after a fetch, `slice <NNN>
completed` — never a commit, which a push can rebase, nor an environment, which may not be the one
that runs the slice; `manual` where no check captures it.
`<repo>` is written as a `Target:` names one, since it resolves against the repo the run starts
from: `.` for that repo, `../<Repo>` for one beside it, as in `file ../PilotApp:package.json`. A
bare `PilotApp` would be a directory inside the run's own repo, where the check could never hold.
An action owed before the run carries one, which the run loop evaluates before it starts
([run-loop.md](run-loop.md) § Protocol invariants); that of one owed before the push or Acceptance
it evaluates at the hold. Its words call the environment it changes the run's environment, never by
an id: the planning environment's may not be the one that runs the slice (Ansible slice 066's A1
named the plan loop's for the run's restart). One that asks for an answer back names the answers
(`--option`).

**The tool refuses**, naming the flag, so that the author corrects in one turn:

- an action or an improvement without a proposal; a decision without two options or more and
  the one it recommends, or with a proposal; an improvement whose headline is a question;
- an option, a recommendation or a check on a kind that does not take it, a recommendation
  naming no option, a due that is no step of the run;
- a check outside the vocabulary, one naming a commit or an environment, one whose `<repo>` is no
  existing directory, `manual` beside another check; an action owed before the run without one;
- an entry without the labels its kind carries;
- a proposal naming a phase of the running slice that has not run yet, unless the entry is `for`
  another slice: a fix wanted from that phase goes into its section of `plan.md`, where its
  writer reads it;
- an impact other than `none` over a `Consequence:` that opens with "none", and the reverse;
- a `for` that names the slice being run, or one whose folder has left `slices/` and
  `slices/backlog/` — it has run, or was cancelled; on a relabel, only a `for` the call gives;
- an improvement whose benefit is `workflow`.

## The routes

**The author labels, the tool routes.** The policy is the operator's and is one table in
`close_out_routes.py`, the same for every project. A routing can always be explained from the
labels it rests on, and a readout can hold the labels against the rulings. The route is not stored:
`render` computes it, so a corrected label routes the entry again at the next render. Nothing
that comes to the operator is decided by anyone else.

What should be fixed — every kind but `improvement` — takes the first row that fits:

| | an entry that is | goes |
|--:|---|---|
| 1 | an action | to the operator |
| 2 | a decision | to the operator |
| 3 | an event that describes no problem | to the record |
| 4 | input for a slice that is still to run | to the wrap-up, to fold into that slice; to the operator, as an action, once that slice is planned or running; to the operator, to hold for it, while no folder holds it |
| 5 | fixable only in a repository the slice did not touch | to the operator as a card request when it shows and has an impact as row 8 says, or is `severe` or graded major; closed otherwise |
| 6 | prose; or fixed by one edit or in several known places, outside a sensitive area | to the wrap-up, to fix |
| 7 | anything else, with a trigger or an impact `unknown` | to the wrap-up, to look |
| 8 | anything else that has an impact and shows in normal use, or on an ordinary condition and is not `loud` | to the wrap-up, to fix within its bar or to ask for a card |
| 9 | anything else that is `severe`, or graded major | to the operator, as a risk |
| 10 | anything else: it needs a fault or a future change, it is `loud` on an ordinary condition, or it has no impact | closed |

An improvement takes the first of these that fits:

| | an improvement that | goes |
|--:|---|---|
| 1 | is input for a slice that is still to run | to the wrap-up, to fold into that slice; to the operator, as an action, once that slice is planned or running; to the operator, to hold for it, while no folder holds it |
| 2 | adjusts or removes, in one edit or in several known places, and is no product call | to the wrap-up, within its bar. In a repository the slice did not touch: to the operator as a card request when it prevents something `severe` or is graded major, closed otherwise |
| 3 | adds something, for a benefit that is not felt in use, and prevents something `severe` or is graded major | to the operator, as a risk |
| 4 | adds something, for a benefit that is not felt in use | closed |
| 5 | is anything else — a product call, a change that needs design or a look first, an addition felt in use | to the operator |

- **A `for` is read against the slice it names, at every render.** Unplanned, the entry folds
  into its `slice.md`. With its requirements put — a `plan.md` its preparer seeded with
  `## Requirements / rulings` and no phase, its `slice.md` read already — the entry folds into
  its `incoming_rulings.md` as a bullet, which its plan loop moves into that section before the
  writer's next pass, the first one included ([plan-loop.md](plan-loop.md)). Planned or running —
  a `state.json`, or a `plan.md` with a phase heading, a seeded one in the backlog too — its run
  never reads `slice.md` again, so the entry comes to the operator as an action, to add a phase or
  rule on that run. No longer
  still to run — it has run since — the entry routes as if it had no `for`. **Not created yet**
  — a number no folder under `slices/` holds, at any stage: a slice the project's plan names
  that triage has not filed — the entry comes to the operator, proposed to be held for that
  slice, and Pilot defers it to that slice's task: the workflow keeps nothing for it.
- **A card its author asks for is not closed.** An entry whose proposal opens `card:` or
  `card —` comes to the operator as a card request wherever either table would close it, and
  where the wrap-up looked and left it: "everything that passes the sweep phase, and is
  suggested for a card, can just become a card" (P-135, 2026-11-01). What the close rested on
  stays on its Route line in the record ("the table alone would close it: it needs a fault"),
  since a section carries no note. What the table sends the wrap-up still goes there first: a
  fix or a fold strikes the entry, and the strike stands.
- **Severity stands where the close would have been, and nowhere else** (row 9, and row 3 of
  the second table). What is severe is not closed for being unlikely; where the table would fix
  it or ask for a card, it does.
- **What is loud on an ordinary condition is closed**, as what is unlikely is closed: when it
  is hit, it will be very visible. Only `loud` closes — a signal that is `silent` or `unknown`
  leaves the entry in row 8; an easy fix is made whatever its signal (row 6); and what fails on
  a path ordinary use takes is met by everybody, loud or not, so it stays the wrap-up's.
- **An `unknown` is not taken for the value that closes.** A trigger or an impact that is
  `unknown` sends the entry to the wrap-up to look, and in row 5 counts as one that shows and
  has an impact; a benefit whose `felt` is `unknown` is not taken as unfelt.
- **Whether the slice touched a repository** is read from the run's record in `state.json`: the
  roots its phases landed in, the repositories its unfinished phases' `Target:` lines
  resolve to (`target_roots`), and those a phase committed in beside its Target
  (`outside_commits`). A phase counts from the moment the plan names it, so an entry
  for the repository of a phase still to run, or still to merge, routes as the slice's own.
  The spec repo is always the slice's own: the slice's folder is in it, and the doc phase and
  the wrap-up commit there. One the run has only a base branch of is not, as the primary repo is
  where every phase has another Target. Without a run record every repository is taken as the
  slice's own.
- **A `repo` is read by the last part of its path, whatever its case**, here and for what is owed
  before the push: `../Lib` and `lib` name Lib.
- **An entry without labels** — a report written before the labels existed — has no route. It
  waits, in a section of its own, until it is labelled.

**A card request** is an entry that comes to the operator with a card asked for: by the table where
the fix lives elsewhere (row 5), by the wrap-up where a likely problem is more than it can fix
responsibly (row 8, `propose --card`), by its author where it would otherwise be closed (a `card:`
proposal, which the wrap-up vets and marks with `propose --card`). `note --left` refuses an entry
the wrap-up marked a card request: it would replace the mark, and the entry, its proposal no longer
opening `card:`, would close. Its section is the card — the heading what the card would say, the
body the card's text with its `Consequence:` and `Provenance:` lines — and its proposal the line
Agree files it on; the continuation files the section. One for an urgent fault outside the slice
and its repositories becomes a decision, whose options offer a Pilot project beside the card
([pilot.md](pilot.md#an-urgent-fault-outside-the-slice)). At the run's end, before the operator
reads it, the run-slice session looks the request up in the tracker, and its section names the card
that holds the fault or ruled the other way, or says that there is none (`/dev:run-slice` § The
close-out). Nothing is filed before the operator's word: their Agree, `Card it` picked, or their
`fix now` on an entry the fixes pass could not land. **A request for the operator's word** is the
wrap-up's for an edit it would make but a rule of the project reserves for them (`propose --word`):
it comes to them whatever the table's route, the entry restated as the exact edit and the rule, its
proposal the line their assent makes it on, so that their assent is the ruling: a `fix now`, which
the fixes pass makes.

## The document and the record

`close_out.py render` writes two files from the store, both computed, neither ever edited. Their
shapes are the template's: [the document](close-out-template.md#the-document), with the block each
kind of entry gets and the order they stand in, and [the record](close-out-template.md#the-record).

**`close-out.md` is the document Pilot reads**, in `/dev:document-format`'s grammar, rendered
through `${CLAUDE_PLUGIN_ROOT}/tools/asks_document.py` — the format and the quoting are that
module's, and the refusals `asks_checks.py`'s. It holds one ask per entry the table brings to the
operator, per card request, and per entry that no wrap-up reached, whose wrap-up was left out of the
landing, or that nobody labelled, each said as what it is. An ask is the entry's section, the
current story told once — its headline as the heading, its body, an action's proposal, its
`Consequence:` and its `Provenance:` as prose, each the restatement's where the entry has one
(`restate`), else its author's — and its block last. No note stands in a section: every note is the
record's, and what a note changed, the wrap-up, which vets every entry that comes to the operator,
says by restating the entry. The document opens on its first ask, after the session's own context
where it gave one: the run, what shipped and what the wrap-up settled are the record's, and so are
the labels, the route and the grade. A report with no ask renders no document.

**`close-out-record.md` is the record**, attached to the document: the run's account; what was
ruled and what was done on it, the operator's words verbatim and an answer Pilot chose said as
Pilot's; what is asked and open, with the trail its section leaves out; what the table closed, with
the ground of the close, so that a close can be questioned from one line; and the run's events and
every entry struck.

## Who writes what, when

Both loops create the store if it does not exist — the plan loop first, so planning can already
write to it. All agents may append, through `close_out.py append` (`list` first shows what is
already there); an agent commits the store with its own commit, staged by name like every other
slice-folder artifact ([spec-tree.md](spec-tree.md)). What else is uncommitted in it, the driver's
own entries above all, the run loop commits before every dispatch, so that a role's commit holds
only what the role wrote ([run-loop.md](run-loop.md) § Protocol invariants).

- **plan-writer / plan-reviewer** — out-of-scope observations about the spec or the estate;
  events during planning. Their in-scope findings and questions keep their existing routes (the
  review's and the questions' hand-backs, which the loop renders as documents). An action only the
  operator can take that the run needs *before* it starts — a push the plan's tools wait on, a pod
  restart — is an action whose headline begins `Before /dev:run-slice:`, with the check that shows
  it done; the run loop strikes it when its checks hold and does not start while one is open
  ([run-loop.md](run-loop.md) § Protocol invariants).
- **the plan loop** — at its exit 0, one action per repo the plan's `## Push holds` holds,
  listing the criteria `verification.json` marks `owed_after` that push, and one per other act a
  criterion is owed after, which settles every criterion that shares it and is worded by the
  plan-writer ([plan-template.md](plan-template.md) § verification.json). Each is entered once, and
  a plan completed again corrects it.
- **code-writer** — anything out of the phase's scope it noticed; events in its session; a
  `note` naming the commit on an entry the phase's commit resolved — in a phase that runs after
  the wrap-up a strike, since nobody else is left to make it.
- **code-reviewer** (the slice review) — its advisory findings, each as an entry of the kind it
  is; the review file keeps the full finding and stays the evidence trail. An entry may state its
  fix — the fix label asks for it; "describe the problem, never the fix" governs review files, not
  the report. The same `note` as the writer's, or strike, on an entry the slice's diff resolved
  that no writer noted; and `unstrike` where a strike's commit does not do what it says.
- **the wrap-up** — what it makes of each entry ([below](#the-wrap-up)), and entries of its own.
- **doc-writer** — doc debt, every claim it could not verify among it; a strike on an entry its
  own commit resolved whole (the reason names the commit), a `note` on one it resolved in part,
  which stays live — what it fixed would otherwise reach the operator as open work.
- **test-agent** — below-bar findings; live-check events — what its pass met that an uneventful
  one would not have, never the record of a round that passed; and what it found of a rollout that
  failed, in the entry the driver made of that.
- **the run-slice session**, on an answer to a stop — the note that clears an entry on the
  operator's word, or the strike of one that is done or settled (`/dev:run-slice` § The
  continuation); and at the run's end, before its render, what the tracker holds on each card asked
  for, in the entry's section and its proposal or options (§ The close-out there).
- **the run's continuation** — what Pilot's answers say, what the fixes pass makes, what it did
  on them, and the close ([below](#the-continuation)).
- **the driver** — deterministic entries, each once whatever stops the run, below.

**What the driver enters**, by where the table then sends it. It chooses no route either: an event
it gives no labels describes no problem where its `Consequence:` opens with none, and else has its
trigger and impact `unknown`; an action goes to the operator; the labels of the others are fixed in
the driver. What each is about is in the section it names.

- **To the record**, events that describe no problem:
  - every stop of the run on an error or a question, by the resume that follows it: Pilot's halt and an
    interrupt are none ([run-loop.md](run-loop.md) § Protocol invariants);
  - a finding that a fix phase refuted, and one taken out of the history on the operator's ruling
    ([run-tail.md](run-tail.md) § Slice review);
  - a scratch clone it left for a `github:` Target ([run-loop.md](run-loop.md) § The plan is the queue);
  - a test-fixer that was `blocked` on a red of the full test run which then passed: the red has its
    own entry, or its phase ([run-tail.md](run-tail.md) § A red full test run);
  - a wrap-up left out with nothing to land, and the criteria that went back to their old words
    since the driver died with the wrap-up's session ([run-tail.md](run-tail.md) § Wrap-up);
  - what stood in a repo as a round of the run's was cut short, and is put aside
    ([runner-state.md](runner-state.md) § What the driver takes out of a repo).
- **To the wrap-up, to look**, events with trigger and impact `unknown`. One entered after the
  wrap-up reaches the operator, as one nobody looked at:
  - the findings a slice review leaves unresolved when the slice goes on, past its cycle's cap on
    the operator's `proceed` ruling or unfunded beside the ones it funded ([run-tail.md](run-tail.md) §
    Slice review);
  - a `gate`, `accept` or `prd` bullet of `## Driver rulings`, the first time it takes effect
    ([run-loop.md](run-loop.md) § Driver rulings);
  - a test-fixer that was `blocked` on a phase gate's red which then passed: the wrap-up looks
    whether what blocked it has its card ([run-phase.md](run-phase.md) § The per-phase round).
- **To the operator, as an action**:
  - a held repo's push, as a note on the plan loop's action where that is there, whose text on the
    project's checks it brings up to date ([run-delivery.md](run-delivery.md) § Delivery);
  - a rollout of the slice's that failed ([run-delivery.md](run-delivery.md) § Delivery);
  - a commit that a phase made outside its Target and that the run does not push
    ([run-delivery.md](run-delivery.md) § Delivery).
- **To the operator, as a card request**, each with a `card:` proposal:
  - a defect of a suite, one entry each, for a red that is not the work's in hand: a phase gate's,
    older than the phase ([run-phase.md](run-phase.md) § The per-phase round); the full test run's or a
    build's, older than the slice or placed nowhere ([run-tail.md](run-tail.md) § A red full test run);
    the wrap-up's gate's, neither its commits' nor a phase's ([run-tail.md](run-tail.md) § Wrap-up);
    Delivery's gate's, older than what it gates ([run-delivery.md](run-delivery.md) § Delivery); the
    fixes pass's gate's, there without the fixes too ([run-delivery.md](run-delivery.md) § The fixes
    pass);
  - an event, a test-fixer that was `blocked` on a red of Delivery's gate which then passed, since
    nobody is left to look ([run-delivery.md](run-delivery.md) § Delivery).
- **To the operator, as a risk**, events labelled `severe`:
  - work found in a repo that the run cannot tell for its own, put aside, and named by nothing that
    reports the round it was found behind
    ([runner-state.md](runner-state.md) § What the driver takes out of a repo);
  - a hit of a check before a push that an answer let out, a check that an answer retired, and the
    checks that the project's table lost or changed for the slices to come
    ([run-delivery.md](run-delivery.md) § Delivery);
  - in the fixes pass, what the project's push command found across a push that went out, and
    commits on a base that did not go out with the fixes ([run-delivery.md](run-delivery.md) § The fixes
    pass).
- **To the operator, as a decision**: what the split phases left over a bar of the project's
  `[refactor]` table, let stand by the table or done after all ([run-tail.md](run-tail.md) §
  Refactoring).
- **To the operator, as a `fix now`**: a wrap-up left out over commits it had made. Their assent has
  the fixes pass land them ([run-tail.md](run-tail.md) § Wrap-up).
- **Struck at the pass's end**: in the fixes pass, a rollout that failed, which the pass asks about
  at once ([run-delivery.md](run-delivery.md) § The fixes pass).

**On an entry that is there** the driver strikes an action whose checks hold, a precondition noted
as met once Acceptance has run on it, and a failed rollout's once that rollout came through; one of
these that somebody struck for a cure that was none, it puts back. It notes what became of a
scratch clone, a test-fixer's commit to a file that a cleared entry names, and what a left-out
wrap-up had done there. In the fixes pass it records each fix that landed, and makes a card request
of each that did not, unless the session has.

**When it is rendered.** The run loop renders after the wrap-up, before the doc phase, after the
fixes pass, whenever the run stops on an error or a question, and when it completes, so that a run
that stalls leaves a report that can be read. The document of a stop is of a run not over, and nobody
registers it. `/dev:run-slice` renders once more when it has closed the slice, with the brief's
`step` (`render --step`), and registers that. The plan loop renders nothing.

**Reading the report is never a license to act on it.** Phase agents write the report — an
entry, a note, a correction of what is wrong in one — and never do the work an entry describes:
otherwise the report becomes a new source of scope bleed, a writer "fixing while here" what an
earlier phase reported. Reconciling the report and fixing what the table sends it is the
wrap-up's, and only that; ruling is the operator's. A strike is for whoever resolved the entry, and
records work that was the striker's to do anyway; it never licenses the work.

## The wrap-up

One agent works on the report, `dev:wrap-up` — called the wrap-up, never a sweep: that is the full
test run's name in the code. It reconciles the report, the one pass that does, settles what is owed
before the push and before Acceptance, and on what the table gives it does what the operator used to
ask for by hand, "fix inline please": it fixes what is decided and safe, asks for a card where a
likely problem is more than it can fix responsibly, and the rest stays closed.
[Its definition](../agents/wrap-up.md) holds its bar and what it does entry by entry.

**It is the one exception.** For the entries the table sends it and those owed before the slice
goes out, and for fixing alone, the report is a license to act, before the operator has ruled.
Nothing else is: what the table closed stays live until the report is closed, what comes to the
operator is theirs, and no card is filed without their word — a `fix now` that did not land is filed
on that ruling.

**The wrap-up changes facts, never routes.** What it finds in the code it writes as a fix, a
corrected label or a card request, and the table routes again. Every entry it was given ends with
one mark:

| its mark | the entry then |
|---|---|
| a strike: fixed, resolved already, a duplicate, or folded into a later slice | is in the record |
| a card request (`propose --card`) | comes to the operator as one |
| a request for the operator's word (`propose --word`) | comes to the operator, whatever its route |
| that it looked and changed nothing (`note --left`) | is closed where the table had given it to the wrap-up, or a card request where its author proposes a card; any other route stands |
| on an entry it was given for a look, a corrected label that routes it elsewhere, with no note after it | goes where the table now sends it |

`close_out.py worklist` names what still waits. An entry that is owed as well is settled besides its
mark. An entry the operator has ruled on is theirs, whatever its route, and does not wait for the
wrap-up.

**No reviewer reads what it fixes.** A review of its diff would write advisory findings, those
are entries, and entries go to a wrap-up: the loop has no end, and fix rounds resolve blocking
findings only ([run-tail.md](run-tail.md)). Its assurance is its bar, the gate, and one commit
per entry — each can be read and taken back on its own.

**Two dispatches.** The driver dispatches it once the slice review is over, before the docs are
written and anything is pushed, and lands what it committed; it never fails a run
([run-tail.md](run-tail.md) § Wrap-up). Where it is left out, what it wrote in the store is taken
back, but for what has an entry owed, and an entry it had comes to the operator opening on what it
had done there. An entry for the wrap-up that the doc-writer or the test-agent makes after it, and
one it did not reach, comes to the operator said as what it is — an entry nobody looked at. The
second dispatch makes what the operator ruled `fix now`, after they answered: the fixes pass
([§ The continuation](#the-continuation), [run-delivery.md](run-delivery.md) § The fixes pass).

## Writing an entry

An entry's words are written under `/dev:writing`
(`${CLAUDE_PLUGIN_ROOT}/skills/writing/SKILL.md`): its headline, its proposal or its options and
its `Consequence:` are the lines the operator rules from, and the body is what a question about
the entry, the wrap-up and the card an entry may become work from. Those have only the store, so
the body quotes what they will need: the sentence that is wrong, the command and its output, the
file and the quoted line, never its number ([spec-tree.md](spec-tree.md) § Citing a line, which
the CLI enforces). Four rules are the store's own:

- **`Provenance:` opens with the claim's class** — `witnessed`, the author ran, measured,
  reproduced or mutated it and the command, the output or the probe is in the body, or `read`,
  inferred from code or text — then the author, phase and round. A strike's reason names the
  commit and what was re-run the same way.
- **A claim that rests on a CI build or a card's text quotes what it rests on**, whichever role
  writes it. From a build: the job and the build number, and from the build's test report the
  failing test's file and its line, quoted, with the assertion and the error as the report prints
  them, in a fenced block. From a card: its id, its words exactly, as a quote, and where and when
  they were read — the tracker or a copy of it, such as a `slice.md`, and the date. The wrap-up
  checks such a claim against the quote. It has no tracker, so a claim about a card that quotes
  none reaches the operator unchecked against its source.
- **One entry per thing, not per turn.** A later observation about an entry that already exists —
  its premise moved, its symptom was re-tested, a phase resolved it, a reviewer refuted it — is
  `close_out.py note <close-out.md> <id>`: a dated paragraph under that entry, never a new
  entry. A note that was wrong when it was written is replaced (`--replaces`, a passage only that
  note holds), not answered by another. Everything about B1 is under B1, in the record; what the
  operator reads in B1's section is the wrap-up's to bring up to date (`restate`).
- **In doubt, add it.** Nobody pre-dedups: every agent runs `list` before it writes, the wrap-up
  strikes the duplicates it is sure of, and the operator merges the rest by reading. What is left
  out on purpose is mechanical residue ([run-delivery.md](run-delivery.md) § The generation bar).

## The continuation

The run's continuation is the run-slice session resumed once Pilot has written the document's
answers back ([pilot.md](pilot.md) § The continuation). It reads them into the store
(`close_out.py absorb`): each block's answer lines become its entry's ruling, verbatim. An
answer `deferred` closes its entry as Pilot's, its `to` named, and nothing is kept to bring it
back; an action's `done` is what was done on it, which closes it. Then the session carries out
every other ruling, records what it did (`close_out.py rule <id> --did "…"`, `--commit` where
there is one), which closes the entry, and closes the report.

- **The operator's words travel verbatim**, quoted wherever the ruling is restated, never
  paraphrased or completed; a ruling Pilot chose (`by: agent`) is marked so on everything it
  produces.
- **A word of assent is a ruling for the proposal** — "agreed", "ok", "do it": carry out the
  proposal as it stands, and what you record as done names it.
- **`card [project]`** — one tracker card per entry, in the named project, else this one, its
  parent as [pilot.md](pilot.md#cards) § Cards has it: the card is the section the operator agreed
  to, as `close_out.py show <id> --card` prints it — its first line the title, the rest the body —
  then the report's path. Entries that are one fix are one card. Actions the operator wants carded
  go together, on one card in their action queue: a list they work from, not a card each.
- **A proposal, or an option picked, that opens `Comment on <id>`** — that card holds the fault
  already, so no new one is filed: what `show <id> --card` prints of the entry goes onto it as a
  comment, then the report's path. What you record says `commented on card <id>`.
- **`Start a project`**, or **`Start an unattended project`** — picked for an urgent fault outside the
  slice: started and recorded before anything else is carried out, the fixes pass included, as
  [pilot.md](pilot.md#an-urgent-fault-outside-the-slice) says. The section its brief holds is what
  `show <id> --card` prints, and its evidence opens on the report.
- **`fix now`** — marked here, made by the run's fixes pass. Which rulings are one is yours to
  read: an assent to a proposal that opens `fix now:`, a decision's option picked whose line opens
  `Fix now:`, an assent to a request for the operator's word, whose section writes the edit out,
  or the operator's own words asking for the fix. Mark each, `close_out.py fix-now <id> --by
  run-slice`, with `--change "<their words>"` where their words say the change and the proposal does
  not. It refuses an entry with no ruling, and one struck or carried out.
  - **An entry that a later document put to them**, as one the fixes pass entered, takes the answer
    there as its ruling with the mark (`--word asks/<n>-<slug>.md#<block>`). Pilot's answer counts
    there too, and is marked as Pilot's.
  - **A request for the operator's word** whose ruling Pilot chose is made on their word alone.
    Pilot's ruling is marked only where its note says the operator's standing word lets it accept
    the edit, those words quoted (`--standing "<Pilot's words>"`); else the request goes to them in
    a new document (below), and their answer there is marked, which `--word` refuses unless the
    block's `by` is a person's handle.

  Then `run_loop.py fixes` makes every marked entry, delivers it and records it
  ([run-delivery.md](run-delivery.md) § The fixes pass). It can stop on a question of its own
  (`/dev:run-slice` § A stop of the fixes pass). A fix that landed is ruled carried out, with its
  commit as the upstream holds it. One that did not, or of which a part did, is a card request, its
  section restated as the card and its proposal the line Agree files it on; file it as a `card`
  ruling is, with no second document, and record it. The pass runs before any card is filed, so
  every card is filed from the section as it stands after it.
- **`fold into <slice>`** — `close_out.py fold <id> --into <slice>` appends the entry verbatim as
  an ask to that slice's `slice.md`, or to its `incoming_rulings.md` once its requirements are
  put (§ The routes), and stages it; commit and push it, then record it with the `rule` it
  prints. It refuses a slice planned or running, whose run never reads `slice.md` again.
- **A commit is pushed before it is recorded.** A ruling carried out in a commit is pushed
  first — `git pull --rebase`, then `git push` — and `--did` and `--commit` name the hash it has
  on the upstream: a rebase rewrites a hash recorded before it. `rule --commit` refuses a hash
  that is not on the upstream of the branch checked out in `--repo`, the repo that holds the
  slice folder when omitted.
- **`close`** — nothing to do but record it; the operator's reason is part of their words.
- **An owed-after action, done** — the one whose section has a `**Settles:**` line:
  `close_out.py settle <Vnn> --verdict pass|fail --evidence "<their words, or what you observed>"`
  per criterion that line names, which writes it into `verification.json`. Where its proposal names
  work after the act, the `done` does not settle the criterion that work is for: carry the work out
  by the vehicle the proposal names, a card as a `card` ruling is but titled by the work, and the
  criterion stays `owed` until the work's result settles it.
- **What cannot be carried out as ruled** — a fold into a running slice, a `fix now` Pilot chose
  on a request for the operator's word without their standing word — is a new document with the
  alternatives as a decision, never a quiet substitute. Its answers are carried out as the
  close-out's are, a `fix now` among them by the fixes pass.
- **A record that turns out wrong** — a slip in `--did`, a verdict the operator reverses after
  the close — is written again with the verb that wrote it (§ The write model).
- **Neither `close-out.json` nor `verification.json` is edited by hand.** At the end,
  `close_out.py close`, without `--by`, so the close record names no signer, closes every
  entry still live, but one whose ruling nobody carried out;
  `render` writes the record under the answered asks; the session commits the store and the
  record by name.

**A question about an entry** — Pilot's clarification turn, or the operator's in chat — is
answered from the entry's body and `Provenance:` (`close_out.py show`), as `/dev:writing` has a
question back answered.

## Lifecycle

1. The plan loop creates the store at its first dispatch; planning agents append; the loop
   seeds the actions the plan already owes at its exit 0.
2. The run loop creates it if planning did not. The run's roles and the driver append throughout,
   and the wrap-up works on it after the slice review and before the docs and the push. So the
   close-out a run registers always comes after the wrap-up, and an entry it did not reach renders
   as that.
3. `/dev:run-slice` registers `close-out.md` with Pilot, attaches the record and the rest of
   the slice's evidence, and ends its turn. With no ask, there is nothing to register, and the
   continuation's end runs at once: the report closed, the record rendered and committed, the
   slice's card done.
4. Pilot's pass pre-rules what it can, the operator answers the rest, Pilot writes the answers
   back, and the continuation carries them out ([above](#the-continuation)); it moves the
   slice's card to done ([pilot.md](pilot.md) § Cards). Git in the spec repo holds the history.

Deliberately absent: dedup tooling (`render` orders, it never merges); a table of a project's
own, or a switch on any part of the routing or on the wrap-up — the policy is one and the
operator's; a reviewer for what the wrap-up fixes; a list, a summary or a ranking written over
the entries by anyone; a verb that takes a write back, but for `unstrike`; and a deferral of the
workflow's own — Pilot defers.
