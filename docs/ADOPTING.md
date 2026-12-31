# Adopting the `dev` plugin

The workflow is no longer a template you copy and fill in — it is a plugin you install once, plus a
small **project contract** each repo provides so the generic plugin can describe *this* project.
This guide covers both. The authoritative, preflight-enforced contract is
[`plugins/dev/docs/project-contract.md`](../plugins/dev/docs/project-contract.md); this is the
how-to.

> **Environment.** `dev` is kc-native: it targets the KubeCoder environment and expects `kc` on
> PATH (always true inside a KubeCoder pod). There is no non-`kc` fallback.

## 1. Install the plugin

From any Claude Code session:

```
/plugin marketplace add /work/AIWorkflow      # or the repo's git URL
/plugin install dev@aiworkflow
```

Installed into `~/.claude`, the plugin's skills resolve as `/dev:triage`, `/dev:plan-slice`,
`/dev:run-slice`, `/dev:refactor`, `/dev:onboard`, `/dev:arch-design`, `/dev:document-format` and
`/dev:writing`, and its agents as `dev:code-writer`, `dev:code-reviewer`, … . The run loop spawns
those agents by their namespaced name through `kc session create-headless --agent dev:<role>`, so the
kc-spawned headless sessions must see the same `~/.claude` install (they do — same home).

> **Iterating on the plugin itself?** `--plugin-dir` only reaches your own operator session, not the
> kc-spawned headless agents. A loop launched from such a checkout runs its own code and passes the
> version guard, logging the difference once, but every agent it dispatches is the installed one.
> Develop by adding this repo as a local marketplace, installing `dev`, and re-installing after
> edits.

## 2. Make a repo adoptable — the project contract

A repo becomes usable by the pipeline when it provides these. Preflight
(`${CLAUDE_PLUGIN_ROOT}/tools/preflight.py --for triage|plan|run`, which each skill runs as step
one) checks every item and, on failure, prints exactly what to add.

### 2a. `.kubecoder/project.yaml` — the component manifest

Declare the repo's components and their curated automation so `kc project list --output=json`
returns the project set + each component's effective cwd, and `kc project build|test|lint --project
<name>` runs the deterministic checks. This is the **only** source of the project map — the plugin
never hardcodes it. See `kc`'s `project-manifest.md` for the schema. Each plan phase opens with a
`Target:` line naming one of these components (or a sibling repo).

In a repository with several apps, name each component `<app>:<part>`, as in `shop:backend`. A slice's full
test run is then of the apps it changed and of those its plan names. A repository with no colon in its
names is one app, and every component of it runs
([`project-contract.md`](../plugins/dev/docs/project-contract.md#several-apps-in-one-repository-optional)).
`[apps] libraries` in `.aiworkflowrc` names a command that prints which libraries each app uses. With it,
what others push while a slice runs has only those of the slice's apps tested again that it touches
([§ The libraries an app uses](../plugins/dev/docs/project-contract.md#the-libraries-an-app-uses)).

### 2b. `.aiworkflowrc` (root of the target repo)

TOML, and the only file the pipeline reads the project's own contract from. Paths are absolute or
relative to the repo root — except `devlock.lease` and `refactor.spec_paths`, which are relative to the
spec repo:

```toml
spec_repo = "<path to the spec/planning repo>"
design_philosophy = "<path to the project's change-discipline doc>"

[test_phase]
strategy = "<path to the project's slice-test-plan doc>"

[doc_phase]
plan = "<path to the project's slice-doc-plan doc>"
```

- **`spec_repo`** — where slices and each run's `state.json`/`log.txt` live (a separate
  git repo). Required by all three profiles.
- **`design_philosophy`** — the change-discipline doc whoever writes or reviews the code and the plan
  is handed, and `/dev:plan-slice` reads before it commits a ruling. Required by `run`.
- **`test_phase.strategy`** — the project-owned deploy-verification procedure the run loop's
  Acceptance executes (nothing else names the doc). Required by `run`, unless the phase is off.
- **`doc_phase.plan`** — the project-owned doc procedure its doc phase executes, the same way.

**A project need not run every phase.** `[test_phase] enabled = false` and `[doc_phase] enabled =
false` switch them off (both default true, so nobody loses a phase by omission; a slice's acceptance
criteria are ruled either way, from the code and the suites where the first is off), `[push] enabled =
false` keeps a run's commits local, `[push] deploys = false` says a push deploys nothing (so no
run asks first while Pilot's auto pilot is off), and `[devlock] lease = "..."` names the occupancy
lease for a project that has one dev instance to contend over — off unless named. `[delivery]` names
the project's commands around a push, by which the driver follows the build and the rollout with no
session waiting.

The full schema, and what each switch changes in the loop, is in
[`project-contract.md`](../plugins/dev/docs/project-contract.md).

A good root `CLAUDE.md` (overview, repo structure, design summary, doc pointers) is still worth
writing — the pipeline just no longer reads it by machine. See
[`project-contract.md`](../plugins/dev/docs/project-contract.md#what-a-good-root-claudemd-contains).

### 2c. Host conventions (`~/.claude/CLAUDE.md`)

The skills reference the issue tracker and notifications **generically** ("file findings to the
issue tracker", "notify per the host convention", "this project's intake queue"). The concrete
wiring — which tracker, how a project's cards are told from another's, what realises each state
and disposition, the notify command — lives in the host's own instructions: its
`~/.claude/CLAUDE.md`, or a skill the host ships
([`project-contract.md`](../plugins/dev/docs/project-contract.md), section 3). Nothing to do
per-repo if the host already has it.

### 2d. The spec repo

Slices live in the spec repo under `slices/` (backlog → active → `completed/`), which needs a
specific layout — `/dev:onboard` scaffolds a new spec repo and brings an old one's tree into shape,
so run it rather than building the tree by hand. Slice numbers come from the plugin's own flock-guarded allocator
(`${CLAUDE_PLUGIN_ROOT}/tools/allocate-next-slice.sh <spec-repo>`), which `/dev:triage` calls; the
spec repo carries no copy. A spec repo whose own planning document numbers its rows before they are
filed keeps those numbers: triage asks the allocator for one with `--number NNN`. Where a slice must follow others, triage writes their numbers under
`needs:` in its `slice.md` front matter, and preflight refuses to plan it until each has completed.
Commit spec-repo artifacts early and often, staging **by name** (it is a shared working tree).

## 2e. Onboard a repo

`/dev:onboard` does all of section 2 as a guided pass — it inventories what a repo already has,
retires any in-repo copy of the pre-plugin workflow, settles the manifest's curated automation, adds
the `.aiworkflowrc`, and scaffolds or migrates the spec repo. It finishes when
`preflight.py --for run` exits 0.

## 3. Worked example

A repo `Kestrel` (components `api`, `worker`; spec repo `../KestrelSpecs`):

**`.kubecoder/project.yaml`** (sketch — see the schema for the real shape):

```yaml
projects:
  api:    { cwd: api,    build: [...], test: [...], lint: [...] }
  worker: { cwd: worker, build: [...], test: [...], lint: [...] }
```

**`Kestrel/.aiworkflowrc`**:

```toml
spec_repo = "../KestrelSpecs"
design_philosophy = "docs/conventions/change-discipline.md"

[test_phase]
strategy = "docs/operations/slice-test-plan.md"

[doc_phase]
plan = "docs/operations/slice-doc-plan.md"
```

**`Kestrel/CLAUDE.md`** (for the reader, not the driver):

```markdown
# Kestrel — build-log aggregator for distributed CI runs

Kestrel is a two-component service: an `api` and a `worker`.

## Design philosophy
- Clean breaking changes — fix callers, don't add shims.
- No tombstones — delete replaced code.
- Testability is critical — a feature without a test is incomplete.
```

Then, from the `Kestrel` repo, triage in chat:

```
/dev:triage            # puts its questions to you, then files slice folders in ../KestrelSpecs/slices/backlog/
```

Planning and the run are stages Pilot runs as work items in a Kestrel environment. Each work
item's brief opens with the stage's command, and the skill registers its asks as documents you
answer in Pilot ([`pilot.md`](../plugins/dev/docs/pilot.md)):

```
/dev:plan-slice 042    # grounds the slice, asks what is yours to rule, then plans it as an ordered phase queue
/dev:run-slice 042     # runs the loop: write→gate→merge per phase, then the full test run, the review,
                       # the docs, the push and acceptance; its continuation carries out your answers
                       # to the close-out
```

Without Pilot, the same commands run in a session of your own: each document's path is printed,
you write the answer lines into the file, and say `continue`.

If any contract piece is missing, the first skill's preflight tells you the check that failed, what
it found and the exact line or file to add — a new repo self-onboards from the error text.
