# Slice documentation plan

Which docs a slice of this repo brings up to date, and how. `.aiworkflowrc` names this page as
`doc_phase.plan`: the run loop's doc phase reads it and carries it out, from the whole slice's diff.
It runs after the slice review and the wrap-up and before the push, which takes its commits out with
the code.

Work the diff, not a checklist. Only the changelog and the version are owed by every slice that
changes the plugin; each other page is owed an update where the slice reached what it says.

## The surfaces

### 1. The version and the changelog

A slice that changes anything under `plugins/dev/` is one version of the plugin.

- **Take the version from `origin/main`** after a `git fetch origin`: `version` in
  `plugins/dev/.claude-plugin/plugin.json`, raised by a patch. A minor or a major is the operator's
  word, in the slice's rulings.
- **Add one entry at the top of `CHANGELOG-workflow.md`**, in the form of those below it. Its heading
  has the date, what changed in a line, the version and the slice's card. Its body says what a user
  of the plugin meets that they did not before, why, and what a project has to change, if anything.
  Where the labeller's version rose, the entry names it.
- **The changelog is a record.** It carries card ids and slice numbers, unlike every page below, and
  no older entry is edited.

A slice that changes nothing under `plugins/dev/` takes no version and no entry.

### 2. `docs/architecture.md`

The map of the plugin. A module, an agent, a skill or a contract doc that was added, removed, renamed
or given another job has its line changed. A module's line says what it is for, not how it works,
which is its docstring's.

### 3. `README.md` and `docs/ADOPTING.md`

`README.md` is the public face: what the pipeline does, step by step, and how many skills and agents
it has. `ADOPTING.md` is how a project takes the plugin up. A slice that changes a step, or what a
project has to provide, keeps both true.

### 4. `docs/rationale/`

Why the pipeline is as it is. A slice that adds, drops or turns round a design rule changes its
passage in `principles.md`, and one that changes a step for a reason worth keeping adds it to
`improvements.md`, marked measured, ruled or untested as that folder's `README.md` says.

### 5. `docs/settled-rulings.md`

A decision on how the pipeline works that the operator made in the slice's triage, planning or run,
and that the code cannot show, is entered with its date and its grounds, in their words. One that
replaces an earlier ruling rewrites it in place. Only what the operator ruled goes in.

### 6. `CLAUDE.md`, `docs/AUTHORING.md` and `docs/change-discipline.md`

Standing rules for whoever works here. This phase changes one only where the slice changed the rule
itself. `CLAUDE.md` stays at about a screen, since every agent loads it: what is new goes to a page
under `docs/`.

### 7. The agents, the skills and `plugins/dev/docs/`

The phases that changed a behaviour wrote these ([`change-discipline.md`](change-discipline.md) § The
prose is the product). This phase reads the diff against them and mends a passage that the slice made
false and nobody changed.

### Not touched

- `docs/research/`, `archive/` and `workflow-improvements/`: records of their day.
- Other repos. What a change means for Pilot, for the dashboard that runs the labeller or for a skill
  in KubeCoderConfig is an entry in the close-out report, with the file and the passage.

## How it is written

State the design as it is now, as shipped, checked against the merged tree. No "as of", no note of
what it was before; the changelog alone tells of the change. State each fact in one place and link to
it, by [`AUTHORING.md`](AUTHORING.md) § Single source of truth.

A page that this phase takes over the line limit of `.aiworkflowrc`'s `[refactor]` table is split
along its sections in the same pass, and every link and citation of a section that moved follows it.
The run counts the files before this phase, so a page left over the limit has the next slice's
planning refuse. The changelog is not held to the limit.

## Gates

```bash
python3 -m json.tool plugins/dev/.claude-plugin/plugin.json > /dev/null
kc project lint
```

Check that every relative link in a page you touched resolves. The driver runs the suites on what you
commit, so do not run them here. Commit, and push nothing.
