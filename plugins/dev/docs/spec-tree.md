# The spec tree: committing into it, citing from it

The spec repo is one working tree that every session in every environment commits into: the
loops and the sessions they dispatch, the operator's triage, the plan-slice and run-slice
sessions, and the operator by hand. This page is the rule for a commit there, and for a
citation in what is committed. A phase whose
`Target:` is the spec repo — or any repo kc marks shared — never commits into that tree: it works
in a worktree of its own, and the driver merges it ([run-loop.md](run-loop.md) § The plan is the
queue).

## Stage by name

Stage what you commit by name and commit by pathspec:
`git add -- <paths> && git commit -m "<message>" -- <paths>`. Never use `git add -A`, `git add .`
or `git commit -a`, which take every other session's work along — every running slice's folder,
the operator's edits. Files you create and the files of the slice folder your session works for
are committed this way. An uncommitted edit inside that folder belongs to the same slice: a
running slice's `plan.md` edits ride the driver's next stamp by design.

## Another writer's edit in the same file

Staging by name keeps other files out of a commit, not another writer's uncommitted hunk in a
file you also commit — the README's Pending list as another session files a slice, a page
someone is still editing. That hunk rides your commit, and that is accepted: the shared tree's commits are not
pristine, and an edit committed by someone else is not lost. Commit your change; do not defer it
for that, and do not take the other edit back out.

## Citing a line

What you write into the spec tree is read later by another session: the next round, the wrap-up,
the run a week after the plan. By then other phases, other slices and the doc phase have moved the
lines you saw. A line number is stale on arrival, and the reader spends a search re-finding it or
acts on the wrong line (AIWF-82: a design doc that had drifted 170 lines under a criterion, a
close-out entry the doc phase had shifted, a ruling citing lines 257–279 of a 200-line file).

So a citation is the path and the line quoted, never its number:

- the path, then the line itself, enough of it to be unique in its file: a function's signature,
  a heading, the sentence that is wrong;
- a sentence whole, even where it wraps in its file: a quote is compared with its source with
  whitespace and line breaks collapsed on both sides, so it makes no difference where either
  wraps. Nothing else is collapsed, so where every line of a passage opens with a marker, a
  blockquote's `>` or a comment's `#`, the quote stays inside one of them;
- a code line that holds double quotes in a backtick span, as it stands in the file —
  `<PackageReference Include="MQTTnet" Version="5.0.1.1416" />` — never as a double-quoted
  string: escaped, it holds backslashes no source line holds, and cut short at its first inner
  quote, it is not the line;
- a file of a slice's folder by the slice's number and the file's name, `slice 029's plan.md`: the
  folder moves from `slices/backlog/` to `slices/` to `slices/completed/`, and is found by its
  number (`<spec-repo>/slices/029_*` or `<spec-repo>/slices/*/029_*`);
- never `path:12` or `path:12-30`, nor "line 12 of";
- a command's output, quoted as evidence, keeps its numbers inside a fenced block: it is a
  record of what ran, not a pointer.

**One command makes that comparison**, for whoever writes a citation, follows one or checks one:
`python3 ${CLAUDE_PLUGIN_ROOT}/tools/find_quote.py <file> '<quote>'…` prints the lines each quote
stands on now, wherever it has moved, and exits 1 on a quote the file does not hold. With `-` in
place of the quotes it reads one from stdin, for a quote that is awkward in a shell. `grep -n` reads
one physical line at a time, so a quote it does not find may still be there, wrapped.

**Following a citation is reading the passage it opens, never the file whole**: from the quoted line
to where its subject ends, a card's or a page's section to its next heading. A triage dump holds
every card of its batch.

The CLIs of `close_out.py` and `asks.py` refuse, in an author's text, a line cited by its number
outside a fenced block, and, outside a backtick span too, a quote that holds an escaped double
quote (`\"`) or ends in an opening parenthesis or quote mark. Every artifact another session reads is held to the rule, the plan and its
criteria, a review, a done-record and a design among them.
