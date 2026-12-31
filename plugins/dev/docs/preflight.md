# Preflight — the pipeline's gate, expressed over `kc`

`${CLAUDE_PLUGIN_ROOT}/tools/preflight.py --for triage|plan|run` is one plugin-shipped,
**stdlib-only** script that `/dev:triage` and the two stages run at their start. The checks are `kc`
primitives plus the repo's `.aiworkflowrc` contract from
[`project-contract.md`](project-contract.md) — and three steps that act rather than check: removing
the spec-tree guard an older plugin installed in the spec repo (§ Notes on the spec-tree guard), the
sync that brings the environment's repos up to their origins (§ Notes on the sync), and the `kc
project setup` the run baseline runs before its build (§ Notes on the run baseline).

**Silent on success**, but for its notes. One says that it removed the spec-tree guard. The others are
`warning:` lines:

- under `plan`, each repo the sync passed over (§ Notes on the sync);
- under `plan` and `run`, each component of the target repo whose `cwd` lies outside it, which no phase
  can target ([run-loop.md](run-loop.md) § The plan is the queue);
- under `run`:
  - what the refactor check found (§ Notes on the refactor check);
  - each repo kc marks shared whose manifest declares a setup, which no phase worktree gets
    ([run-loop.md](run-loop.md) § The plan is the queue);
  - that the run loop takes a moved origin ([run-delivery.md](run-delivery.md) § Delivery) and no
    `[migrations]` table says what a migration is, since it then takes one whatever migrations both
    sides carry;
  - a baseline setup that went red or timed out with its build green (§ Notes on the run baseline).

It stops at the first check that fails, and the failure is data: the check, the fact it found and the
fix that makes it pass (§ Output). The run loop does **not** re-run preflight, so `/dev:run-slice` is
the gate.

## Output

A failure has four parts:

- **`check`** — the check that failed, by its name in the table below.
- **`fact`** — what the check found, naming the repo, the path or the line.
- **`fix`** — what makes the check pass, with the exact line or command where there is one, and
  the pointer to [`project-contract.md`](project-contract.md) where the contract is the fix.
- **`output`** — what a command the check ran said, verbatim: `git status`, a fetch's error, the
  setup's and the build's last lines. Often empty.

Without `--json`, the failure is one message on stderr, the fact, then the fix, then the output,
so a new repo self-onboards from it, and each note is its line on stdout. With `--json`, stdout
carries one object and stderr nothing, pass or fail:

```json
{"result": "fail", "profile": "run", "code": 1, "check": "clean_tree",
 "fact": "…", "fix": "…", "output": "…", "notes": []}
```

A pass is `{"result": "pass", "profile": …, "notes": [{"check": …, "note": …}]}`. The `run` profile's
adds what the stage has to know of the run to come, as [`project-contract.md`](project-contract.md) reads
the project's file. Each key but `push` is there only where it says something:

| Key | What it says |
|---|---|
| `"push": {"enabled": …, "deploys": …, "deploys_stated": …}` | the `[push]` keys, and whether the file sets `deploys` or the default stands, for the stage that asks before a push that deploys |
| `"phase_gate": {"selection": true}` | the phase gates run a selection of the project's tests |
| `"doc_gate": {"selection": true}` | the gates after the full test run do |
| `"devlock": {"take_origin": true}` | the run takes a moved origin in before it pushes |
| `"delivery": {"before": […], "push": […], "follow": […], "others": true}` | the repos `[delivery]` names each command for, a command it names nowhere left out, and whether it names checks for a repo that has no entry |

A stage runs `--json` and renders a failure into an `action` document ([pilot.md](pilot.md) § The
documents). The exit code is the same either way.

## Exit codes

| Code | Meaning | Who fixes it |
|:---:|---|---|
| `0` | pass (silent) | — |
| `1` | contract violation | the project (add a line, author the manifest, clean the tree, resolve a refused pull, fix the build) |
| `2` | environment broken | the environment (`kc` not on PATH, the control plane down, not in a git repo, a fetch that fails, a spec repo git dir the pod cannot write) |

## Profiles

| Check | Name | triage | plan | run |
|---|---|:-:|:-:|:-:|
| `kc` on PATH | `kc` | ✓ | ✓ | ✓ |
| Control plane healthy: `kc status` (worker daemon + controller) | `kc_status` | – | ✓ | ✓ |
| In a git repository: the target repo resolves | `git_repo` | ✓ | ✓ | ✓ |
| Manifest valid: `kc project list --output=json` returns ≥1 component, none of an app called `github` ([project-contract.md](project-contract.md) § Several apps in one repository) | `manifest` | – | ✓ | ✓ |
| `.aiworkflowrc` present, parses, names no unknown key | `config` | ✓ | ✓ | ✓ |
| `spec_repo` set, path exists (directory) | `spec_repo` | ✓ | ✓ | ✓ |
| The spec-tree guard removed: a pre-commit hook an older plugin installed in the spec repo | `spec_tree_guard` | ✓ | ✓ | ✓ |
| `design_philosophy` set, target doc exists | `design_philosophy` | – | – | ✓ |
| `test_phase.strategy` set + exists — only when the phase runs | `test_phase.strategy` | – | – | ✓ |
| `doc_phase.plan` set + exists — only when the phase runs | `doc_phase.plan` | – | – | ✓ |
| `devlock.lease` resolvable — only when one is named | `devlock` | – | – | ✓ |
| Each `migrations.paths` glob matches a file the repo tracks — only when `[migrations]` is set | `migrations` | – | – | ✓ |
| Each `[[component_paths]]` component is listed and runs from the repo root, and each of its globs matches a file the repo tracks — only when one is set | `component_paths` | – | – | ✓ |
| Each `[[delivery.repos]]` path is a git checkout — only with a `[delivery]` table | `delivery` | – | – | ✓ |
| `--slice` names a slice folder — only with `--slice` | `slice` | – | ✓ | ✓ |
| Declared Target repos cloned: no pending phase of the `--slice` plan targets a repo path `.kubecoder/config.yaml` declares and the pod has not cloned — only with `--slice` | `targets_cloned` | – | ✓ | ✓ |
| Clean working tree | `clean_tree` | – | – | ✓ |
| Synced with origin: fetch, then fast-forward or rebase the checked-out branch — the target repo, every checkout beside it, the spec repo; under `plan` only the target repo, the spec repo and the `--slice` plan's Target repos block | `synced` | – | ✓ | ✓ |
| Ready to plan: every slice the `--slice` slice's `slice.md` names under `needs:` has completed — only with `--slice` | `ready_to_plan` | – | ✓ | – |
| Nothing over the `[refactor]` table's bars: no file over its limit and, with `qlty = true`, no function over its complexity bar and no identical code — under `run` a `warning:` line, never a failure; only when the table is set | `refactor` | – | ✓ | ✓ |
| The command of `[apps] libraries` gives an answer that counts ([project-contract.md](project-contract.md) § The libraries an app uses) — only when one is named; run once, on the tree as the sync left it | `apps` | – | – | ✓ |
| No repo kc marks shared declares a setup in its manifest, by `kc project info` — a `warning:` line, never a failure | `shared_setup` | – | – | ✓ |
| Baseline: `kc project setup`, then `kc project build` (all components) | `baseline_build` | – | – | ✓ |

Checks run in that order (cheapest first, the baseline build last). `kc` is checked before anything
that shells out to it, and the two environment checks run before the repo is resolved — neither
needs it. The repo root and `.aiworkflowrc` are resolved from `git rev-parse --show-toplevel` at the
invocation cwd — so run the command from the target code repo.

A phase the project switched off is checked for nothing: its procedure doc is absent by contract
(the config refuses a phase that is off *and* names one), and gating on it would make an optional
phase mandatory again. See [`project-contract.md`](project-contract.md) for the schema.

## Notes on the control-plane check

- **`kc status` is an environment check (exit 2), not a contract violation.** It probes the worker
  daemon (one loopback `/healthz`) and the controller (the authenticated env self-read, which also
  proves the per-env token is accepted); it exits non-zero when either fails. A dead control plane
  means every `kc session` dispatch fails — nothing in the project is wrong, so the project is not
  the one asked to fix it.
- **Not in the triage profile.** Triage spawns no `kc` session and touches no `kc` surface; it
  is intake — its optional fact-checks are session-local sub-agents needing no control
  plane. Gating it on live controller reachability would fail work that needs none of it — the
  cost of the check there is a false gate, not the 20ms.
- Both probes are bounded by the CLI itself (5s daemon, 10s controller), so preflight adds no
  timeout of its own.

## Notes on the spec-tree guard

- **What it was.** Until 0.9.93 a phase targeting the spec repo checked its branch out in the
  shared tree, and `tools/spec-tree-guard.sh`, installed as the spec repo's pre-commit hook,
  refused everyone else's commit on it. A phase now works in a worktree of its own
  ([run-loop.md](run-loop.md) § The plan is the queue), and the hook would refuse that worktree's
  commits: hooks in the shared git dir run for every worktree.
- **The step.** At `git rev-parse --git-path hooks/pre-commit` in the spec repo (so a
  `core.hooksPath` is honoured), a hook carrying `# aiworkflow spec-tree guard` is deleted, in
  every profile, with one line saying so. Any other hook is left alone, and a spec repo that is no
  git repo is skipped. A git dir preflight cannot write is exit 2.
- **Why it stays.** The git dir is shared, and an environment still on an older plugin installs
  the hook again at its own preflight until it is updated.

## Notes on the Target clones

- **Why it exists.** A repo added to `.kubecoder/config.yaml` while the environment runs is cloned
  at the next pod start. Until then a phase targeting it as `../Repo` read as a wrong path:
  preflight passed, and the run loop nudged a session to fix a plan that was fine, then asked the
  operator (AIWF-73).
- **What it checks.** With `--slice`, every pending phase of the slice's `plan.md` whose `Target:`
  is a repo path (`../Repo` or absolute) with no checkout there. Only then is `kc env describe`
  asked: its repo list is config.yaml as it stands now, so it lists a repo the pod has not cloned.
  A declared one is exit 2, one line per phase, naming the fix: `kc env restart`, or a clone at
  the declared path plus `kc project setup` there. `/dev:plan-slice` and `/dev:run-slice` pass the
  slice; without `--slice` there is no plan to read, and the check passes.
- **What it leaves alone.** A missing Target config.yaml does not declare is the plan's to fix,
  and `kc env describe` not answering is no evidence: both pass, and the loop reports a Target
  that does not resolve, as before. A `github:` Target's scratch clone is the run loop's to make,
  and a component name is not looked up. A run that meets the same Target stops with
  `target_not_cloned` ([run-loop.md](run-loop.md) § The plan is the queue).

## Notes on ready to plan

- **Why it exists.** A slice that builds on another, or changes what another is about to change,
  is planned against the code that slice leaves behind. Planned earlier, its plan grounds on code
  that is about to move. The order is triage's call, and the operator's to change
  ([`/dev:triage`](../skills/triage/SKILL.md) step 7).
- **What it reads.** The `needs:` line of `slice.md`'s front matter, the block between a first
  line `---` and the next: slice numbers, comma- or space-separated, brackets allowed
  (`needs: 028, 031`). No front matter, no line, or an empty one is nothing to wait for, and a
  `needs:` in the body is prose. A value that is not a number fails, naming it.
- **What it checks.** Each slice named is a folder under `slices/completed/`. One that is still
  running, waits in the backlog, or is nowhere the check looks — deferred, cancelled, never filed
  — is a line of the failure, with where it is. Exit 1, and the fix names both ways out: plan
  once each has completed, or take it off the line where the order no longer holds.
- **When it runs.** Under `plan` alone, after the sync, so a slice completed in another
  environment reads as completed. A planned slice keeps its order to the run: nothing re-checks
  it there.

## Notes on the refactor check

- **What it counts.** What `.aiworkflowrc`'s `[refactor]` table holds to its bars
  ([`project-contract.md`](project-contract.md) § Refactor): the files over its limit, in the
  repo and in its spec repo, and with `qlty = true` the functions at or over its complexity bar
  and the identical code, in the repo's source. Preflight counts nothing itself: it acts on what
  `refactor_check.py` finds, the count the run loop's Refactoring acts on too. No table, nothing.
- **When it runs.** After the sync, under `plan` and `run`, so it counts the tree as pulled and
  reads the table as the pull left it.
- **Under `plan` it refuses** (exit 1). A run fixes what it grew ([run-tail.md](run-tail.md)
  § Refactoring); this is the catch-all for what grew outside its count: the fix phases, the wrap-up and
  the doc phase after it, the sessions between runs. The fact lists each finding with what was measured
  and its bar. The plan stage takes it as it takes any failure. The fix it names goes by what was found,
  and the slice is planned again after it:
  - **One or two functions over the complexity bar, and nothing else:** split them in a plain
    commit with the repo's gate green. A slice and its run cost more than that split.
  - **Anything more:** `/dev:refactor`, the ad hoc refactoring run that fixes them.
- **Under `run` it warns:** one `warning:` line with the count of each kind and its bar, and the
  run goes on. A planned slice runs as planned, and the run's Refactoring fixes what is over a bar.
- **A check that cannot count fails both** (exit 1), never a silent pass: a glob git refuses, a
  spec repo that is not there to count in, a `.aiworkflowrc` the pull broke. What git said is
  the output. With `qlty = true` there are four more:
  - **`qlty` is not on the PATH.** qlty comes with KubeCoder's dev image, so the fix says
    that the environment's image lacks it: `kc env restart` starts the environment on the
    image's latest build, and where that lacks qlty too, the image is to get it.
  - **qlty cannot run:** it exits non-zero, or prints what is not its findings. What it said is
    the output, and the fix is to run it the same way in the repo and read its error.
  - **Git tracks a `.qlty/`,** which the plugin writes itself.
  - **`kc project list` fails** in a repo that has a manifest, where the check looks for identical
    code: its components say which app a file is of. What `kc` said is the output.

## Notes on the sync

- **A step that acts.** The checks refuse and report; this one pulls. What decides
  is what a step could destroy: cleaning a dirty tree throws away the operator's work, so the
  clean-tree check refuses; fast-forwarding a clean checkout onto its origin throws away nothing
  (the reflog keeps the old tip), so the sync does it. It replaces the pull-every-repo the operator
  otherwise ran by hand before each plan and run.
- **Which repos.** The target repo, then every git checkout beside it — in a KubeCoder pod that is
  the environment's repo set under `/work/`, the layout `.aiworkflowrc`'s `spec_repo = "../…"`
  already assumes — then the spec repo if it lives elsewhere, then every clone under
  `/work/scratch/` that the run loop made or adopted for a `github:` Target (it marks them;
  a hand clone there is not the environment's and is left alone).
- **Which repos block, under `plan`.** The target repo, the spec repo, and every repo a Target
  of the slice's `plan.md` names — `/dev:plan-slice` passes the slice as `--slice <path>` (its number or its folder's name
  finds it too), and
  without a `plan.md` yet that is the first two. A `../Repo` Target is that sibling, a `github:`
  Target its scratch clone, a component the target repo (a component living in a sibling is not
  looked up). Every other repo is still synced, but a refusal there — any of the ones below — is
  one `warning:` line on exit 0, and the sync goes on: planning does not read or write it, and a
  stranger's repo (an unrebasable local commit, another process's pull, a live run's branch) is
  not the planner's to settle. The run profile refuses it until it is resolved. Two more cases
  are skipped under `plan` in any repo: one whose directory vanished mid-sync (silently — a
  transient clone under `/work`), and one whose GitHub origin answers `Repository not found`
  (one `warning:` line; the repo was deleted or moved, and for a marked scratch clone the line
  names the `git config --unset aiworkflow.scratchClone` that unmarks it). Under `run` both stay
  the failed fetch they are.
- **Which branch.** The checked-out one, against its upstream, because that *is* the base: the run
  loop records as a repo's base whatever branch is checked out the first time it sees that repo
  (`bases` in [`state-json.md`](state-json.md)). Detached HEAD → skipped. A run loop's
  `phase/<slice>-…` branch → refused (exit 1) first, upstream or not, in any repo of the set. It is
  usually a live run's, often another environment's: pushing it, tracking it or checking something
  else out would change that run's branch under it. So preflight never gives that advice for one. It
  looks the slice up in the spec repo (`slices/`, then `backlog/`, then `completed/`) and probes its
  `run.lock` without taking it. A held lock names the run by its holder note, and the message
  says to wait for the phase to merge, since the run checks the base back out itself. A free lock says a bail left the
  branch: commit any work on it, check the base back out, and retry. The clean-tree check refuses
  a phase branch the same way before it looks at the tree, because "commit or stash" must not
  reach a live run's writer. Any other branch with no upstream → refused (exit 1), naming the repo
  and the branch: a checkout preflight cannot fetch for would otherwise report green having
  synced nothing, and reach the run with its push checked against no tracking ref.
- **The rules.** Fetch the upstream's remote — up to three attempts when git reports `incorrect
  old value provided`, the ref-update race two sessions fetching one clone lose, not a network or
  credential fault; any other fetch failure is not retried. Not behind → nothing; ahead-only is left alone
  (unpushed commits are the operator's, and the run pushes once the slice is written). Behind and clean →
  fast-forward, or rebase when local commits sit on top — a rebase that conflicts is aborted and
  reported. Behind and dirty → refused: preflight never pulls over uncommitted changes, in any repo,
  the shared spec repo included. Before it refuses, it looks once more after two seconds, because
  another process's pull leaves a tree dirty for a moment: clean at the second look, the repo
  syncs on the second look's counts. Still dirty while git's `index.lock` was held at either look
  → refused with "wait for it to finish", never "commit or stash", which would capture that
  process's half-applied checkout. An untracked `run.lock` is not a change: a live run holds
  one in the spec repo, a clean exit leaves the emptied file until `close_slice.py` deletes it
  at close-out, and no pull writes it — so the dirty test passes it over, in both profiles. Any
  other untracked file, a tracked `run.lock` modified, or `plan.lock` still counts (AIWF-76).
- **Exit codes.** A fetch that fails is environment (exit 2). A refused dirty tree, a branch with no
  upstream or a rebase that does not apply is the operator's to resolve by hand (exit 1) — the
  session that ran preflight does not resolve it either. A repo on a phase branch is exit 1 too, but a
  live run's branch is waited out, not resolved.
- **Mid-run, the loop brings a base onto its origin itself**: at a fresh phase's start
  ([`run-phase.md`](run-phase.md) § The per-phase round, *Fetch*) and, where it takes a moved
  origin, before a full test run and a push ([run-delivery.md](run-delivery.md) § Delivery).
  Every other fetch of its own is refs-only. The pull that rebases the operator's own local commits
  onto origin is their call, made once here.

## Notes on the run baseline

- The baseline gates on **`kc project build` only, always on** (no skip flag). A baseline-broken suite
  screams on the first phase's gate run anyway, and a project that cares can put a cheap collect
  step in its manifest's `build` list. A manifest with no `build` statement passes: kc exits 3
  (nothing ran), and there is no baseline to break. Full `kc project test` is **not** a preflight
  step — it is the per-phase gate the run loop owns.
- **`kc project setup` runs first**, bare, from the repo root, capped at the run loop's 900 s
  setup timeout. Otherwise an install that is behind its lockfile reads as a red baseline. In
  PilotApp (2026-10-18), a template sync had added `pg` to `package.json` and the lockfile while
  `node_modules` was older. The frontend type-check failed with `TS2307 Cannot find module 'pg'`,
  and `kc project setup` made it green. Setup takes seconds on an install that is already current:
  0–8 s across the run loop's run-start setups. The build decides, as it does after the run
  loop's own setup ([run-loop.md](run-loop.md) § Protocol invariants, *The loop sets up its
  Target repos*). A repo that defines no setup (exit 3) passes. A red or timed-out setup with a
  green build passes, with a `warning:` line. A red build's failure message carries setup's
  outcome and its last lines, so it shows whether install state is the cause.
