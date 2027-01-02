# The close-out template — the store, the document and the record, mechanically

The concrete shapes of a slice's close-out report: the store `close-out.json`, which is the
record, and the two files `${CLAUDE_PLUGIN_ROOT}/tools/close_out.py render` writes from it —
`close-out.md`, the document Pilot reads, and `close-out-record.md`, attached to it. No author
types any of them: the tool writes every entry, note, strike and ruling, and its verbs are
listed [below](#the-verbs). Semantics — what the report is for, the labels and the routes, who
writes what and when, the continuation and the lifecycle — are [close-out.md](close-out.md), and
an entry's words are `/dev:writing`'s; this doc is the shape.

## The store

```json
{
  "store": 2,
  "slice": "NNN_<slug>",
  "closed": null,
  "step": "T7",
  "entries": [
    {
      "id": "D1",
      "kind": "decision",
      "grade": null,
      "headline": "a component that declares no tests: keep kc's exit 3, or add an exit 8?",
      "body": ["<the body, one string per line>"],
      "consequence": "<what is experienced, and what has to happen for it to be reached>",
      "proposal": null,
      "evidence": "read",
      "author": "code-writer, P3",
      "by": "code-writer P3",
      "created_at": "2026-09-30T14:02:11.418203+02:00",
      "labels": {"trigger": "ordinary-condition", "impact": "degraded", "signal": "silent"},
      "notes": [{"by": "wrap-up", "date": "2026-09-30", "text": ["<one string per line>"]}],
      "wrap_up": null,
      "strike": null,
      "ruling": null,
      "options": [{"label": "Exit 3", "line": "In effect; nothing changes"},
                  {"label": "Exit 8", "line": "A kc release and every caller on 3"}],
      "recommend": "Exit 3"
    }
  ]
}
```

- **Entries stand in order of arrival**, and an id is never reused: the next number under a
  kind's letter counts every entry that carries the letter, struck ones included. **`spent`**, on
  the report, counts too: the highest number of each letter among a wrap-up's own entries that were
  taken out of the store again, there only where some were.
- **Text is kept as lines** — `body`, and the `text` of a note — so that a diff of the store
  reads like a diff of text.
- **`labels`** holds the labels of the entry's kind, by the names and values of
  [close-out.md](close-out.md#the-labels); `null` on an entry that has none yet. A correction
  (`relabel`) changes them in place and leaves a note that says what changed and why.
- **`proposal`** is what its author would do about the entry and why, in a sentence or two.
  `append --proposal` writes it; `propose` replaces it, the one before kept as a history note.
  `null` on an entry that has none, and on a decision, which carries its options in its place.
  **`proposal_by`** is who gave it with `propose`, absent on one the entry's author gave: the
  wrap-up's is not read for the files the entry names, which end a clearing note
  ([run-delivery.md](run-delivery.md) § Delivery).
- **`options`**, **`recommend`**, **`check`** and **`due`** are there only where given: a
  decision's options (`{label, line?}`, two or more) and the label it recommends; an action's
  options, the answers it asks for, and its check; any entry's `due` — `merge`, `test`, `push`
  or `close`, what it must land before, which the document never shows.
- **`settles`** is on an action the plan loop seeded: the ids of the criteria in
  `verification.json` it settles once it is done, `["V01", "V03"]`, empty for a push hold no
  criterion waits on. `settle` finds the action by it, whatever its headline says. An entry
  without the field, seeded before 0.10.178, is read by its words: the id in its
  `Settle <Vnn> after …` headline, or the rows of a push hold's body.
- **`by`** is the `--by` the entry was appended with, or `amend --by`'s, which corrects it; who
  amended an entry is in the amend's note. `author` is the provenance's own text. Neither is
  matched.
- **`notes`** stand in the order they were written, a date being a day's alone: what came after a
  note is what stands after it.
  - **One with a `history` key is the tool's own record of a change**, its `text` holding what a
    later write replaced or took off: `amend`, one per `amend`, by who amended it, opening
    `amended (<the fields>): <why>`; `note`, a note someone replaced, in its own place under its
    first writer and date, the note that replaced it standing last; `proposal`, `restated`,
    `wrap-up`, `strike` and the rest. So an entry was amended after a given note where a note with
    `"history": "amend"` stands after it.
  - **A relabel's has `relabel`**, each label it changed as `[old, new]`, and the record of an
    amend that changed some has `labels`, the same.
  - **Any other is what somebody wrote.** It has `clears`, `push` or `test`, where it clears the
    entry for that, or `unsettled`, with the same values, where it leaves it unsettled
    ([close-out.md](close-out.md#the-labels), *What is owed before the push*), and is shown opening
    `clears it for the push:` or `leaves it unsettled for the push:`. Of the two the last one
    counts, while no `amend` note stands after it; a replaced note loses the key.
  - **The run loop's note on an entry of a left-out wrap-up** (`"history": "wrap-up-dropped"`)
    carries an `unsettled` of the wrap-up's on. Its `cleared` lists what the wrap-up had cleared the
    entry for, and clears nothing.
- **`created_at`** is when the entry was appended, the process's wall clock, offset-aware; no
  later change touches it, and an entry of an older store has none. No rendering shows it.
- **`restated`** is the section the document shows for the entry, where someone gave it one
  (`restate`): `{"by", "date", "headline", "body", "consequence"?, "evidence"?, "author"?}`. It
  stands in place of the author's headline and body, and of the consequence and the provenance
  where it gives them; the author's stay in the entry, and the record shows them. A second
  restatement replaces the first, which stays as a history note, and keeps its consequence and
  its provenance where it gives none of its own.
- **`wrap_up`** is what the wrap-up did with an entry it did not strike: `{"outcome", "by",
  "date", "text"}`, the outcome being `card` (it asks for a card), `word` (it asks for the
  operator's word on an edit) or `left` (it looked and changed nothing). A second mark replaces
  the first, which stays as a history note.
- **`strike`** is `{"reason", "by", "date", "commit"}`, the commit where a fix resolved the
  entry; **`ruling`** is `{"answer_lines", "did", "date"}` — the answer lines Pilot wrote,
  verbatim (`answer`, `by`, `at`, `note`, `via`, `to`, `done`), and what the continuation did on
  them. A report from before 0.10 holds `{"words", "did", "date"}` instead.
- **`fix_now`** is the continuation's mark on a ruled entry the fixes pass makes: `{"by",
  "date", "change"?, "standing"?, "word"?, "carded"?}`, `change` the ruled change in the operator's
  words where the proposal does not say it. `standing`, on a request for the operator's word, is the
  words of Pilot's note that cite the operator's standing word, quoted. `word` is the answer in a
  later document, `{"ask", "answer", "by", "at"}`, `ask` its `asks/<n>-<slug>.md#<block>`, and the
  entry's fix is then signed as the ruling of whoever gave it; on an entry that had no ruling, that
  answer's lines are its `ruling` too. `carded` is the date a pass ended with a card for the entry,
  which no later pass then makes. A second mark replaces the first, which stays as a history note.
- **`left_out`**, on the run loop's event that a wrap-up's landing was left out, is what landing
  it takes: `branches`, each `{repo, branch, cut, head}`; `store` and `before`, the spec repo
  commits at which the store held what the wrap-up wrote and what it held without it; the store's
  `path` in that repo; and the `entries` it was given.
- **`closed`**, on the report, is `{"date", "by"}` once the continuation has closed it, `by`
  `null` where the close names no signer, as the continuation's does.
- **`step`**, **`summary`** and **`context`**, on the report, are the document's own fields,
  there where `render` was given them.
- **The route is not in the store**, and neither is the run header: the first is computed from
  the labels at every render, the second is `state.json`'s.

## The document

`close-out.md`, in `/dev:document-format`'s grammar, rendered by
`${CLAUDE_PLUGIN_ROOT}/tools/asks_document.py` from the asks `close_out.py` projects out of the
store:

````markdown
---
title: Close-out of slice NNN — <the plan's one-liner, else the folder name's words>
summary: "Slice NNN's close-out: what is yours to rule or to do and the cards asked for"
step: T7
---

## a component that declares no tests: keep kc's exit 3, or add an exit 8?

Shipped in P3 (4f1c2a9): `kc project test --project <component>` on a component without
`test:` statements exits 3, kc's "nothing ran" — the status a missing component gives too.

**Consequence:** a component whose tests were removed by mistake passes its gate until a
reviewer notices.

**Provenance:** read — code-writer, P3

```decision id=D1
options:
  - Exit 3: In effect; nothing changes
  - Exit 8: A kc release and every caller on 3
recommend: Exit 3
```
````

| the entry | its block |
|---|---|
| an action | `action`, its `options` and `check` |
| a decision with options | `decision`, its `options` and `recommend` |
| a card request the table made, the fix in a repo the slice did not touch | `decision`, `proposal: Card it for <repo>: …` where its author gave none |
| one for a slice planned or running | `decision`, `proposal: Add a phase to slice <N>'s plan, or rule on its run.` where its author gave none |
| one for a slice not created yet | `decision`, `proposal: Hold it for slice <N>, which is not created yet.`, the author's proposal after it |
| a card request the wrap-up made, or a request for the operator's word | `decision`, its one-line `proposal`, under the section it restated the entry to |
| any other with a proposal | `decision`, its `proposal` |
| any other without | `question` |

A block's id is the entry's, by which its answers come back to it.

The front matter carries a `summary` over more than one ask only, and `step` where `render` was
given the brief's. The asks stand in the order of their places — what comes to the operator, the
card requests, what no wrap-up reached (opening **Not reached.**), what nobody labelled (opening
**Unlabelled.**) — and inside a place by grade (`major`, `minor`, ungraded, `nit`, `cosmetic`),
then the kind in the order of [its table](close-out.md#the-labels), then the id. An entry that a
wrap-up left out of the landing had opens with the run loop's note in any place, **Reached, not
landed.** or **Not landed.** The heading is the section's headline, without the id or the grade.

**An action owed after the run** is known by its `**Settles:** V01, V03` line, which stands under
its consequence, before its provenance, on every one that settles a criterion, restated or not. Its
heading is the act, as the plan-writer worded it: "Open a shared link on the live site in a private
window". Only where the plan words no act is it `Settle <Vnn> (<its area>) after <owed_after>`, or
`Settle <Vnn>, <Vnn> after <owed_after>` for several. A push hold's is
`Push <repo> by hand when its hold lifts`. The stock proposal and consequence, the same on every
one, are left off; a proposal that names work after the act stays.

A line of an entry's text Markdown would read as a heading, outside a fence, is escaped. Answered,
the block carries Pilot's answer lines after its keys.

## The record

```markdown
# Close-out record — slice NNN — <the plan's one-liner, else the folder name's words>

Run: 2026-08-14 19:49 → 23:53 · 11 phases (8 planned, P9–P11 appended) · 2 bail-outs ·
wrap-up landed · doc phase done · 1 delivery · 1 acceptance round

**What shipped.** P1 <title>; P2 <title>.

**The wrap-up** fixed B3 and P2, a commit each.

Closed: 2026-10-30

## Ruled

### ~~D1 — a component that declares no tests: keep kc's exit 3, or add an exit 8?~~ — kept exit 3; struck by the operator's ruling

**Ruling:** answer: Exit 3 · by pvginkel · at 2026-10-30T12:00:00Z — kept exit 3

## Asked

### B4 — <the section's headline> · minor

**As its author wrote it:** <the author's headline>

<the author's body>

**wrap-up, 2026-09-30.** <a note, in full>

**wrap-up, 2026-09-30.** asks for a card: <its one-line proposal>

## Closed

### B7 — <headline> · nit

**Consequence:** <what goes wrong, and for whom>

**Triage:** defect · needs a fault · degrades · silent · fix is one edit · in KubeCoder
**Provenance:** witnessed — code-reviewer, P5 r1
**Route:** closed — it needs a fault

## Record

### E2 — The run stopped at P4 r2: the session hit its cap

### ~~B5 — <headline> · minor~~ — resolved by P4 (19640d9): suite re-run; struck by wrap-up

### ~~B8 — <headline> · nit~~ — closed with the report, 2026-10-30, as the table routed it: it needs a fault
```

The run header is one block of plain lines written from `state.json` when the slice folder
holds one — every piece present in the state, nothing guessed for the pieces that are not;
`Run: <not yet stamped>` without it. Under it stand what shipped, the phases `plan.md` stamps
done, and what the wrap-up settled, each where there is any: the run's account, which the
document does not carry. **Ruled** is every entry with a ruling, its heading struck
once it is carried out, the ruling on one line, never wrapped: the answer lines, then ` — ` and
what was done, and a `**Fix now:**` line under it where the continuation marked the entry for
the fixes pass; then its trail, as Asked has it. **Asked** is what the document asks and nobody
has answered, under the heading it is asked by, each with the trail its section leaves out: the
author's own text where a restatement took its place, then every note in order — a writer's, a
relabel's, an amend's, a replaced proposal or restatement — and the wrap-up's mark last. A card
its author asked for, where a close would have stood, carries its Route line under its heading, in
Ruled as in Asked: what the close rested on ("the table alone would close it: it needs a fault").
**Closed** is what the table closed, with the ground of the close. **Record** is the run's
events that describe no problem, then what was struck and not ruled on, each by id, a struck
one's reason up to its first `; ` (`show` has it whole); an entry the table closed and the
report's close struck keeps the route its labels took in that reason. A section with nothing in it is left
out.

## The verbs

Every verb but `labels` takes the slice directory or the report's path as its first argument.

| verb | whose | what it does |
|---|---|---|
| `init` | the loops | creates the store; an existing store is never touched |
| `labels` | an author | prints [the labels](close-out.md#the-labels) |
| `append` | an author | adds one entry with its labels and what its kind owes — a proposal, or a decision's options and the one it recommends; `--check`, `--due`; prints its id |
| `list` | an author, before it appends | ids, headlines and Consequence lines by kind, struck entries marked |
| `show` | the wrap-up, the continuation, a clarification | one or more entries in full — a restatement, then the author's body, notes, fields, labels, marks, ruling; without an id, every live entry; named in every dispatch, or a role reads the store's JSON by hand (AIWF-258); `--card`, the card each named entry files: the section's heading, then its body |
| `note` | anyone | adds a dated paragraph to one entry; `--replaces`, a passage of the one note it takes the place of, whose text stays as a history note — refused where no note somebody wrote holds the passage, or several do; `--left` is the wrap-up's mark that it looked and changed nothing; `--clears push` or `--clears test`, `--unsettled push` or `--unsettled test`, [what the entry holds up](close-out.md#the-labels) — either refused on a struck entry, on one not owed before that, and beside `--replaces` or `--left`, the second on an action too |
| `strike` | whoever resolved the entry | strikes it, with the reason and the commit, which is refused where it names no hash, or one that neither a repository of the slice's nor one beside them has |
| `unstrike` | a reviewer, whoever finds a strike that does not hold | puts the entry back, the strike kept as a history note with who took it off and what shows that it does not hold; refused on one the operator's ruling closed, on one that the run-slice session struck on their answer, but to that session, and on a closed report |
| `amend` | anyone, until the render | corrects a live entry: each field given replaces the entry's, or `--replace OLD NEW` one passage that stands exactly once in its headline, body, consequence, proposal, provenance, options and check, checked as `append` checks it; leaves a history note of who amended it (`--amended-by`), why (`--note`) and what stood there, the option lines and the author (`--by`) among it; the id and the kind stay |
| `relabel` | the wrap-up, a role offered it, `/dev:run-slice` | gives an entry its labels or corrects them, with a note of what it found; `--for none` clears a `for`; `--dry-run` prints the note and the route, and writes nothing |
| `restate` | the wrap-up, `/dev:run-slice` | gives an entry the section the document shows for it — the heading, the body, and the consequence and the provenance where given — in place of the author's text, which stays; the one before is kept as a note |
| `propose` | the wrap-up, an author, `/dev:run-slice` | gives an entry its proposal, one line of at most 300 characters, or replaces it — the one before is kept as a note; `--card` makes it a card request, `--word` a request for the operator's word on an edit, which brings the entry to them; both take an entry restated first |
| `fold` | the wrap-up, the continuation | appends an entry verbatim — its `show`, quoted, under a line naming the slice, the entry and the report — to the `slice.md` of the slice it is `for` (or `--into`), which has to be still to run and unplanned — or, as a bullet, to its `incoming_rulings.md` once its preparer seeded its `plan.md` with `## Requirements / rulings` and no phase — and stages that file; prints the strike that follows the commit. Refused on a struck entry, on the report's own slice, on a slice planned or running and on a fold the target holds already (`slice.md`; `incoming_rulings.md` or `plan.md`); writes neither the store nor the report |
| `worklist` | the wrap-up | what waits for the wrap-up, entry by entry, with what is asked of each; then what is owed before the push and before Acceptance, a row each under what is to be done with it; `--fixes`, what the fixes pass takes: every entry marked `fix now` whose ruling is not carried out, with the ruled change |
| `fix-now` | the continuation | marks a ruled entry as one the fixes pass makes, `--change` the ruled change in the operator's words where the proposal does not say it; `--standing` or `--word asks/<n>-<slug>.md#<block>` what the mark rests on where the ruling alone does not carry it, or where there is none ([close-out.md](close-out.md#the-continuation)); a second mark replaces the first. Refused on an entry struck or carried out |
| `render` | the run loop, `/dev:run-slice` | writes the record, and the document unless Pilot wrote it back; `--step`, `--summary` and `--context` set the document's own fields |
| `absorb` | the continuation | reads `close-out.md`, as Pilot wrote it back, into the store: each block's answer lines into its entry's ruling; `deferred` and an action's `done` close the entry; refused on a document whose blocks are no entries of the store |
| `rule` | the continuation | records what was done on an entry's ruling, which strikes it |
| `settle` | the continuation | settles a criterion owed after an operator's action: writes its `pass` or `fail`, rationale and evidence into `verification.json` in the file's own escaping, `owed_after` kept ([plan-template.md](plan-template.md) § verification.json) — the `Settled <verdict> after <owed_after>, <date>.` sentence goes after the rationale the criterion holds, replacing it only where it is empty or a one-sentence `Needs …` placeholder, and a settle again replaces the sentence an earlier settle wrote; `--rationale` replaces the whole rationale — and strikes the action that waited on it, found by its `settles` — one that settles several criteria takes a note until the last of them is settled; refused on a criterion without `owed_after`, or where it would change nothing |
| `close` | the continuation | closes the report: every entry still live is struck, but one whose ruling nobody carried out — that one stays, and the report stays open over it |

No verb renders: the store changes, and the files follow at the next `render`.
