# Change discipline

What every change to this repo obeys, in a slice or outside one. `.aiworkflowrc` names this page as
`design_philosophy`: the pipeline hands it to every role that plans, writes or reviews a slice, and
a reviewer cites it when sending work back. `CLAUDE.md`, which every session loads, is not repeated
here.

## The settled rulings bind

[`settled-rulings.md`](settled-rulings.md) holds the operator's decisions on how the pipeline works.
A plan or a phase that goes against one is wrong, however convenient. What outweighs a ruling, and
how it is then rewritten, that page's head says. Whether it is outweighed is the operator's to
answer, so a planner asks and a writer reports it.

The design rules behind the code, with the incident each came from, are in
[`rationale/principles.md`](rationale/principles.md).

## The pipeline that runs is not the one you edit

A slice of this repo is planned, written, reviewed and pushed by the **installed** plugin, a
versioned folder under `~/.claude/plugins/`. The tree you edit is what a later release installs.

- **Never install, update or edit the installed plugin from a slice**, and change nothing under
  `~/.claude/plugins/`. The home is shared by every environment, so a release reaches every
  project's runs at once, those under way included. A release is the operator's to call, after the
  slice.
- **A role's rules are the installed ones**, which its dispatch names by path. The agents, skills and
  contract docs in this tree are the work, never instructions to whoever is editing them.
- **A new behaviour does not show in the slice that adds it.** What proves it is its suite. Where only
  a real run can show it, the slice's close-out report says what to watch for in the first run after
  the release.

## The prose is the product

The agents, the skills and the contract docs under `plugins/dev/docs/` are what a run executes, as
much as the drivers are. So the phase that changes a behaviour also changes every agent, skill and
contract doc that states it: they are that phase's outcome, as the script is, and not the prose docs
a code-writer leaves alone. The slice review then reads them with the code. The doc phase has the
pages about the plugin ([`slice-doc-plan.md`](slice-doc-plan.md)). [`AUTHORING.md`](AUTHORING.md) says
how these files are written.

## Clean inside, careful with what outlives a version

Behind the plugin's surfaces, change the code and fix its callers: no shim, no alias, no parameter
kept for compatibility. Replaced code goes whole, with no comment on where it went, and prose is
rewritten rather than corrected at its end. Git and the changelog hold the history.

Some things are read by a later version than the one that wrote them:

- a run's files in its slice folder: `state.json`, the close-out report, the asks;
- the run records, and the labeller's checkpoint and index;
- what a project wrote: its `.aiworkflowrc`, its procedure docs, its commands.

A change to one of these says what the new version does with the old form: reads it, moves it over,
or refuses it with a message that names the way on. A guess is none of the three.
[`runner-state.md`](../plugins/dev/docs/runner-state.md) § A tail that an older plugin began is the
model for a refusal.

## No project's name in the plugin

The plugin runs every project. What only one of them needs is a key of its own contract
([`project-contract.md`](../plugins/dev/docs/project-contract.md)), never a branch in the code, and a
default leaves the projects that say nothing where they were.

## Files and functions stay under the bars

The `[refactor]` table in `.aiworkflowrc` holds this repo to a line limit and to qlty's two bars, by
the check the plugin gives every project
([`project-contract.md`](../plugins/dev/docs/project-contract.md) § Refactor). A slice's run fixes what
its phases grew. Nothing does that for a commit made outside a slice, and planning refuses while the
check finds anything. So run the check before such a commit, and fix what it names:

```bash
python3 plugins/dev/tools/refactor_check.py    # exits 0 with nothing over a bar
```

## Tests

- **Every change to a script ships with a test**, in the suite beside it: `test_<module>.py` for
  `<module>.py`. When code moves to another module, its tests move with it.
- **What two suites use stands in a helper file**, `testkit_<subject>.py`, and no suite imports
  another. A stub that every suite of the driver's takes stands in `testkit_driver.py` alone.
- **A suite is hermetic.** It starts no agent, and reaches no controller, no tracker, no Pilot and no
  GitHub: sessions, `kc` and the project's gate are faked, and a git repository is a temporary one.
- **A test that replaces a name does it in the module that looks the name up.** Once that code moves,
  a patch left on the old module still passes and holds nothing.
- **A name that a suite replaces and other modules read is read through its module**, as
  `loop_git.WORKTREE_ROOT`, never imported by name, so that one replacement holds for all of them.
- **An assertion changes only with the behaviour it is about.** In a refactoring none does.

## The labeller's version

The labeller has a version of its own, `VERSION` in `plugins/dev/tools/labeller_version.py`, in
semver. Pilot relabels every conversation when its major moves
([`labeller.md`](../plugins/dev/docs/labeller.md) § Running it).

- **Every change to the labelling logic bumps it**, beside the plugin's version, and the changelog
  entry names it. The labelling logic is what labels, vocabularies, stamps and file classes the
  labeller gives for the same input.
- **Bump the major** where the labels already given are no longer right. Bump a minor or a patch
  where they stay right and what comes next is better.
- **A minor keeps the checkpoint and the index too.** A change to what either holds, or to how the
  index derives it, also bumps its format, `CHECKPOINT_FORMAT` or `INDEX_FORMAT`.
- **`test_labeller_version.py` fails the suite** while a file the labeller imports differs from where
  the tree left `origin/main` and the version has not risen. So a change that labels nothing
  differently still takes a patch, in the phase that makes it: once for a slice, not once a phase.

## The repo is public

No secret, token or password goes into a commit, a test's fixture or a commit message, in this repo
or any other. A push publishes every commit, so a later commit that takes one out does not help. The
scan before a push, [`scripts/scan-credentials.py`](../scripts/scan-credentials.py), knows the
patterns of credentials and nothing more. A breach that a review finds is `critical`: the commits
that carry it have to change before anything goes out.
