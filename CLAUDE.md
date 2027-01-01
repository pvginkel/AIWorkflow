# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

AIWorkflow is a **Claude Code plugin marketplace**, not an application — nothing is built or
deployed from here. It hosts the `dev` plugin (the slice pipeline: `/dev:triage`, the operator's
chat skill, then `/dev:plan-slice` and `/dev:run-slice`, the stages Pilot runs as work items,
with the close-out as the run's continuation, and `/dev:refactor`, the third stage, the ad hoc
refactoring run; plus `/dev:onboard`,
`/dev:arch-design`, `/dev:document-format`, the format of a document Pilot reads, and
`/dev:writing`, how what the operator reads is written), and it is the workshop where that
pipeline is measured and improved. The
plugin is **kc-native**: it targets the KubeCoder environment and expects `kc` on PATH, with no
non-`kc` fallback.

`README.md` is the map. Beside it, read before the work each is about:

- **`docs/architecture.md`** before touching a tool: every module and what it is for, the ideas
  that explain most design choices, and where a run's record is.
- **`docs/settled-rulings.md`** before proposing a change to how the pipeline works: the
  operator's decisions the code cannot show, each with its grounds.
- **`docs/AUTHORING.md`** before touching any agent, skill or contract doc.
- **`docs/change-discipline.md`** before changing the plugin: what every change obeys, in a slice
  or outside one.
- **`docs/rationale/`** for why each part is the way it is, with the evidence. It links to the
  contract docs rather than restating them.

This repo runs on its own pipeline: `.aiworkflowrc` is its contract, and its slices are in
`../AIWorkflowSpecs`.

All code the plugin distributes is **stdlib-only**. Scripts written purely for analysis and
research, those under `docs/research/`, may use more.

## Commands

```bash
# the plugin's suites, on four workers
kc project test        # cexec python uv run --with pytest --with pytest-xdist pytest -n 4
kc project lint        # cexec python uv run --with ruff ruff check .
```

- **The suites run on four processes at once,** a file's tests spread over them in no fixed
  order. A test writes only in a temporary directory of its own and rests on no other test
  having run.
- **One suite / one test:**
  `cexec python uv run --with pytest pytest plugins/dev/tools/test_run_loop.py -k <name>`
- **No toolchain, no pytest:** every suite also runs standalone —
  `python3 plugins/dev/tools/test_run_loop.py` (a stdlib `__main__` runner prints ok/FAIL per test).
- **No `build:` or `setup:` target, deliberately.** The plugin's scripts are **stdlib-only** so they
  run inside a KubeCoder pod's toolchain sidecar; pytest, pytest-xdist and ruff come from
  `uv run --with`, and `pyproject.toml` has no `[project]` table because this repo owns no venv
  and ships no package.
- **Research tools:** the readout scripts and the corpus fetchers under `docs/research/tools/`
  are catalogued in its `README.md`; read it before research work, not otherwise.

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

- **In a slice, the doc phase takes the version and writes the changelog entry**, once for the whole
  slice (`docs/slice-doc-plan.md`). The next two points are for work outside one.
- Bump `plugins/dev/.claude-plugin/plugin.json`'s `version` and add a newest-first entry to
  `CHANGELOG-workflow.md` for anything notable; commit subjects carry the version, e.g.
  `dev: fix rounds stop relitigating comments (0.4.2)`.
- **Pick the version from `origin/main`, not the local tree** — `git fetch origin` first. Unpushed
  local commits make the local number stale and two changes claim it (0.7.4 was taken twice). On
  a collision, renumber the later change and add the one-line "X, not Y: <the other change> took
  that version while this sat unpushed" note to its changelog entry and commit message.
- **A change to a file the labeller imports raises the labeller's own version too**
  (`docs/change-discipline.md` § The labeller's version).
- **Check before stating push state.** The operator pushes from this pod between turns, so a stale
  `origin/main` lies — `git fetch` (or `git ls-remote`) before saying what is or is not pushed.
- **Who writes what.** Prose — agents, skills, contract docs, the changelog — is written by the
  session's own model or a fork of it (prompt quality is where the plugin's value lives). For
  the rest: delegate a piece of work to a sub-agent when it is separable — an independent read
  or search, a component with a clean interface — big enough to repay a fresh session's reading,
  and able to hand back a compact result. Do the rest yourself. A sub-agent that writes code is
  an Opus one on disjoint files, briefed with the exact files and verify commands; review its
  diff before committing.
- Commit subjects are lowercase and scope-prefixed (`dev:`, `docs:`, `repo:`, `archive:`,
  `research:`), stating what changed rather than what was done.
- **The installed copy is what actually runs.** The loops execute
  the installed version's own folder, `~/.claude/plugins/cache/aiworkflow/dev/<version>/`, so an
  edit here reaches future runs only after push + § Releasing. `--plugin-dir` reaches your own session only, never
  the kc-spawned headless agents. Every environment shares this pod's home, so one marketplace
  update here makes a version live everywhere: there is no per-environment install, and no
  "installed here, not elsewhere". The same goes for `~/.claude/settings.json`.

## Releasing

A pushed version runs nowhere until it is installed on the shared home, from this pod:

```bash
claude plugin marketplace update aiworkflow
claude plugin update dev@aiworkflow
```

`claude plugin list` shows the installed version. New sessions pick it up, and a loop that runs goes
on from it at its next dispatch; a running session keeps the old one until it restarts.
