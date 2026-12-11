# kubecoder plugin: prompt audit

Audit of KubeCoderConfig at `307cdd7` (plugin `0.19.0`), 2026-12-11, run with
`/claude-api prompt-audit`. It is read-only: no file in the repository was
changed.

## Scope, targets and assumptions

- **Project root:** `/work/KubeCoderConfig`, the working directory.
- **Scope (from the request):**
  - every `kubecoder/skills/*/SKILL.md` (14 files);
  - every agent under `kubecoder/agents/` (one, `file-editor.md`);
  - any hook text the plugin injects;
  - the repo's `CLAUDE.md`.
- **Hook text:** the plugin injects none. `kubecoder/.claude-plugin/plugin.json`
  declares no `hooks`, and there is no `hooks/` directory. The SessionStart text
  that sessions on this host receive comes from outside this repository, so it
  was not audited.
- **Operator rulings, not findings:**
  - The three guide digests (`data-modelling`, `jenkins-pipelines`,
    `modern-app`) stay whole. They were inventoried, and searched only for
    conflicts with the other skills. They have none.
  - `data-modelling`'s write-up and options rules stay as they are.
- **Targets:**
  - **Claude Opus 5.5** for every file: the operator's interactive and headless
    sessions.
  - **Claude Sonnet 5.5** as well, for skills a `dev` plugin role loads.
  - **`file-editor`** pins `model: sonnet` and `effort: low`, so it is audited
    against Claude Sonnet 5.5 at `low`.
- **Group 1g** (who owns the code) applies only to Fable 5.2 and Mythos 5.2, so
  it was not run.
- **Git history:**
  - These checks passed: `.git` is a real directory the user owns, with no
    symbolic links in it and no `commondir`, `alternates` or `.mailmap`.
  - Two of the audit procedure's checks need approval that this session did not
    have, so they did not run: the `git config` key check and
    `git -c … --version`. The hardened `GIT_DIR=… git -c …` command forms did
    not run either, for the same reason.
  - Your request asked for `git log`/`git show`, so plain `git log`, `git show`
    and `git blame` were used instead.
- **Files outside the project were not audited:** the user-level and
  org-managed instruction files that load in these sessions. Several skills
  restate session-level procedures (the restart, waiting on background work).
  Whether they conflict with those files was not assessed. To cover that,
  re-run with those files named.
- **Paths not checked:**
  - Absolute or out-of-repo paths the skills name were not probed: for example
    `/work/.bench/serial.log`, `/etc/kubecoder/env.json`,
    `~/.local/bin/track_build.py`, `/work/DevGuides/tools/check_guide.py`,
    `~/.claude/plugins/installed_plugins.json`, KubeCoder's
    `charts/kubecoder/values.yaml` and KubeCoderDeploy's `chart/values.yaml`.
  - The in-repo paths and commands `CLAUDE.md` names do resolve. The
    `npm run format` and `format:check` scripts, `kc project lint` running the
    check, and `.prettierrc.json` holding `proseWrap: always` at 80 columns all
    match `package.json`, `.kubecoder/project.yaml` and `.prettierrc.json`.
- **Searches:** the signal searches used the Grep tool (ripgrep), with
  `node_modules/` excluded. No searches were skipped. The shell's `grep` on some
  builds skips files the `.gitignore` lists; here that is only `node_modules/`.
- **Files not read:** `.vscode/settings.json`, an editor settings file, and
  `node_modules/`.
- .env files, credential files, private keys, and a coding agent's settings and
  MCP files are outside this audit, so a prompt or model ID kept in one may not
  have been checked.
- No language in the request-code sense: the repository holds no code that
  calls the Claude API.

## Summary

Today's trim (`e3b068e`, `307cdd7`) left almost no dated Group 1 text. The
signal searches found:

- no booster capitals;
- no hedges;
- no reasoning scaffolds;
- no verification rituals;
- no delegation mandates;
- no update suppressors.

The skills' prohibitions all carry a reason, or are operator-agreed safety rules
(`iotsupport` § The rules, `keycloak-clients`, `youtrack-usage`).

What is left are places where the files disagree with each other, or still
describe a harness that has gone. Most of them sit in `onboard`, the oldest and
largest skill: 601 lines, 40 commits, about 20 of them titled "fold in
lessons…".

The three findings with the most effect:

1. **F1: `onboard` tells a headless session to restart its own pod and wait to
   be resumed.** It says the "orchestrator" will "resume the conversation id
   from outside". That orchestrator was September's fleet-pass harness. The
   newer `bench` and `iotsupport` skills say the opposite: "A headless session
   does not come back". `kubecoder-api` says prompt runs end their session.
   Opus 5.5 follows the instruction it loaded literally. A headless onboarding
   therefore ends its own session in the middle of the run.
2. **F2: `onboard` says a headless session must "never background a wait".
   `track-build`, added today, says to run its waiter "in the background".** The
   onboard rule came from one September incident under the fleet-pass harness.
   `pilot-usage`'s `turn_ended` shows the question still matters for Pilot work
   items. Only you can say which of the two is true today. One ruling fixes
   both files.
3. **F3: `kubecoder-env` never mentions `queue_resume_nudge`.** It is the skill
   whose description covers changing the environment, and the one `bench` and
   `iotsupport` cite for the restart. A session that loads only `kubecoder-env`
   to add a tool container restarts without queuing its own resume. Three other
   skills each carry their own copy of the restart procedure, and one copy has
   drifted (F1).

Counts:

- **By severity:**
  - High: 2 (F1, F2).
  - Medium: 4 (F3, F5, F6, F7).
  - Low: 4 (F4, F8, F9, F10).
- **By confidence:**
  - High: 2.
  - Medium: 5.
  - Low: 3.
- **By group:**
  - Group 1 (dated prompt text): 0 on its own. F6 also matches 1d, patch
    accretion.
  - Group 2 (skill and configuration files): 10.
  - Group 3 (tool descriptions): 0. The plugin defines no tools, and the
    skill and agent descriptions are trigger text that fits its job.
  - Group 4 (request config and architecture): not applicable, since there is
    no request-building code. The sub-agent roster check finds one agent and
    no redundancy.
- **By action:**
  - 5 have a proposed hunk: F1, F3, F4, F5, F6.
  - 5 are flags: F2, F7, F8, F9, F10. Each still shows the hunk it would
    take, conditional on your ruling.

Severity here is what goes wrong in a session if the text stays. Confidence
follows the audit rubric:

- **High:** the repository itself contradicts the text.
- **Medium:** the text matches a documented pattern.
- **Low:** heuristic, so the finding is flagged and not edited.

This audit did not run your code or prompts, so it has not measured what any
change does on your project. Test each change before you rely on it.

## Inventory (Step 1)

| File                                         | Lines | Loads                                            |
| -------------------------------------------- | ----: | ------------------------------------------------ |
| `CLAUDE.md`                                  |    55 | sessions working in KubeCoderConfig              |
| `kubecoder/agents/file-editor.md`            |    27 | dispatched sub-agent (Sonnet, `low`)             |
| `kubecoder/skills/onboard/SKILL.md`          |   601 | on trigger                                       |
| `kubecoder/skills/pilot-usage/SKILL.md`      |   261 | on trigger, before `pilot-projects` tools        |
| `kubecoder/skills/iotsupport/SKILL.md`       |   248 | on trigger                                       |
| `kubecoder/skills/data-modelling/SKILL.md`   |   221 | on trigger (digest, ruled out)                   |
| `kubecoder/skills/bench/SKILL.md`            |   218 | on trigger                                       |
| `kubecoder/skills/jenkins-pipelines/SKILL.md`|   205 | on trigger (digest, ruled out)                   |
| `kubecoder/skills/youtrack-usage/SKILL.md`   |   183 | on trigger; named by `dev` workflow skills       |
| `kubecoder/skills/modern-app/SKILL.md`       |   171 | on trigger (digest, ruled out)                   |
| `kubecoder/skills/kubecoder-api/SKILL.md`    |   164 | on trigger                                       |
| `kubecoder/skills/kubecoder-env/SKILL.md`    |   145 | on trigger                                       |
| `kubecoder/skills/keycloak-clients/SKILL.md` |   128 | on trigger                                       |
| `kubecoder/skills/dev-guides/SKILL.md`       |   102 | on trigger                                       |
| `kubecoder/skills/past-logs/SKILL.md`        |    33 | on trigger (new today)                           |
| `kubecoder/skills/track-build/SKILL.md`      |    24 | on trigger (new today)                           |

No skill has a `references/` directory. `plugin.json` and `marketplace.json`
carry one-line descriptions, and nothing else that reaches a model.

## Findings

Ordered by confidence, highest first. The hunks are against `307cdd7`. Every
hunk that touches `kubecoder/` needs the version bump at the end of this report,
in the same commit, as `CLAUDE.md` requires.

### F1: onboard's headless restart contradicts bench and iotsupport

- **Severity:** High.
- **Confidence:** High.
- **Action:** `rewrite`, proposed only.
- **Location:** `kubecoder/skills/onboard/SKILL.md:399-401`.
- **Evidence:**

  > **In a headless session the nudge does nothing**: skip it and the
  > notification, commit, restart, and expect the orchestrator to resume the
  > conversation id from outside.

  On the same point:

  > A headless session does not come back: commit, do what you can without
  > the board, and say in your report that the next start brings the bench.
  > (`kubecoder/skills/bench/SKILL.md:40-42`)

  The same sentence, with "IoT Support" and "the secret", is at
  `kubecoder/skills/iotsupport/SKILL.md:84-86`.

- **Pattern:** Group 2, instructions that contradict each other. It is also a
  Volatile-specifics claim about the harness.
- **Provenance:**
  - The onboard text was already there, in fuller form, before `36fa764`
    (2026-09-07, "fold in the wave-3 lessons from the sibling-tier runs"). That
    version said a headless session is one "driven from outside through the
    fleet MCP tools". It also said the orchestrator would be "reconnecting to
    the same conversation id and telling you to continue".
  - `e3b068e` (today) only rewrapped it, when it dropped the state note.
  - `bench` (`58073f7`, 2026-11-22) and `iotsupport` (`58aa852`, 2026-11-29) are
    newer.
  - `kubecoder-api.md:117-120` (2026-10-01) also says a prompt run "runs the
    prompt in a headless session … ends the session".
- **Why obsolete:**
  - The orchestrator it relies on was the September fleet pass. Commit
    `29a5e9c` records that every legacy repo has since been onboarded.
  - Today's headless sessions are Pilot work items and timer or prompt runs.
    The newer skills say those do not come back from a restart.
  - Opus 5.5 follows the instruction literally, so a headless onboarding
    restarts the pod and ends its own session in the middle of the run.
  - Direction assumed: the older passage, `onboard`, moves to the newer rule.
- **Hunk:**

```diff
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -398,7 +398,8 @@
    continue. Tell the operator the restart is coming and that the work resumes
-   on its own — do not ask them to reconnect. **In a headless session the nudge
-   does nothing**: skip it and the notification, commit, restart, and expect the
-   orchestrator to resume the conversation id from outside. A headless session's
-   reply is the text of the turn that ended, so never background a wait — run a
-   gate in the foreground under `timeout`, sized for it, and let the turn end on
-   the result.
+   on its own — do not ask them to reconnect. **A headless session does not
+   come back from a restart**, and the nudge does nothing for it: skip the
+   nudge, the notification and the restart, commit, finish what needs no
+   restart, and say in your report that the restart and step 5 are still owed.
+   A headless session's reply is the text of the turn that ended, so never
+   background a wait — run a gate in the foreground under `timeout`, sized for
+   it, and let the turn end on the result.
```

The last sentence is carried over unchanged. F2 decides whether it stays.

### F2: onboard's "never background a wait" contradicts track-build

- **Severity:** High.
- **Confidence:** High.
- **Action:** `flag`.
- **Location:** `kubecoder/skills/onboard/SKILL.md:401-404` against
  `kubecoder/skills/track-build/SKILL.md:10-11`.
- **Evidence:**

  > A headless session's reply is the text of the turn that ended, so never
  > background a wait — run a gate in the foreground under `timeout`, sized for
  > it, and let the turn end on the result.

  Against:

  > To wait on a Jenkins build you caused, run
  > `track_build.py <job> --hash <sha>` (in `~/.local/bin`) in the background.

- **Pattern:** Group 2, instructions that contradict each other. It is also the
  recency trap: one incident encoded as a permanent rule.
- **Provenance:**
  - The onboard rule came in with `36fa764` (2026-09-07), before Opus 5.5 went
    live on 2026-09-22. Its original wording names the incident: under the
    fleet-pass orchestrator, "a two-second afterthought was captured as the
    close-out, on HomelabTerraformProvider".
  - `track-build` came in with `307cdd7` (today), taking over a section of the
    home's instruction file.
- **Why flagged, not rewritten:**
  - One of the two is wrong for headless sessions.
  - Rewriting `onboard` to match the newer `track-build` would loosen a
    prohibition, which the audit leaves to you.
  - The question is still live. `pilot-usage.md:126-127` says a Pilot work item
    is done as `turn_ended` "that ended with its session's turn". A work item
    that ends its turn on a background wait may therefore be closed before the
    wait reports.
- **What you decide:** whether a headless session's final reply survives a
  background re-invocation today, for both Pilot work items and prompt runs.
- **Hunk if it does (option A):** drop the onboard sentence. It is shown against
  HEAD. If F1 is taken, drop the same sentence from F1's replacement instead.

```diff
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -401,4 +401,1 @@
-   orchestrator to resume the conversation id from outside. A headless session's
-   reply is the text of the turn that ended, so never background a wait — run a
-   gate in the foreground under `timeout`, sized for it, and let the turn end on
-   the result.
+   orchestrator to resume the conversation id from outside.
```

- **Hunk if it does not (option B):** `track-build` takes the headless
  exception.

```diff
--- a/kubecoder/skills/track-build/SKILL.md
+++ b/kubecoder/skills/track-build/SKILL.md
@@ -10,3 +10,5 @@
 To wait on a Jenkins build you caused, run `track_build.py <job> --hash <sha>`
-(in `~/.local/bin`) in the background.
+(in `~/.local/bin`) in the background. A headless session runs it in the
+foreground instead, under `timeout` sized for the build and its deploy, since
+its reply is the text of the turn that ended.
 
```

### F3: kubecoder-env's restart omits the resume nudge

- **Severity:** Medium.
- **Confidence:** Medium.
- **Action:** `add`, proposed only.
- **Location:** `kubecoder/skills/kubecoder-env/SKILL.md:73-78`.
- **Evidence:**

  > **You can change this environment yourself**: edit
  > `.kubecoder/config.yaml`, then `kc env restart`. … once it applies, it
  > restarts the pod, ending every session in it, including your own.

  There is no mention of `queue_resume_nudge`. The same procedure in the other
  skills:

  > Commit it, call the `queue_resume_nudge` tool, then run `kc env restart`
  > (`/kubecoder:kubecoder-env`).

  That is `bench.md:38-39`. `iotsupport.md:82-83` says the same, and so does
  `onboard.md:395-399`.

- **Pattern:** Group 2, duplicated information: duplicates drift apart, so the
  information belongs in exactly one place.
- **Provenance:**
  - The kubecoder-env paragraph dates from `dad8aea` and `2d1379d` (2026-07-16
    and 2026-09-06).
  - The three copies came later: `onboard` before 2026-09-07, `bench`
    2026-11-22, `iotsupport` 2026-11-29.
- **Why obsolete:**
  - Two skills point at `/kubecoder:kubecoder-env` for the restart: `bench`
    and `iotsupport`. Its description covers adding a tool container, a port or
    a secret.
  - Yet it is the one restart description without the nudge. A session that
    loads only this skill restarts without queuing its own resume.
  - The copies are not working redundancy (keep-list 8), because one of them
    has drifted (F1).
- **The edit:** it adds a tool call, which the three agreeing copies prescribe.
  Once F1 and F2 are ruled, the headless sentence belongs here too. `bench`,
  `iotsupport` and `onboard` can then point here instead of repeating it.
- **Hunk:**

```diff
--- a/kubecoder/skills/kubecoder-env/SKILL.md
+++ b/kubecoder/skills/kubecoder-env/SKILL.md
@@ -76,4 +76,7 @@
 candidate before stopping anything, and refuses an invalid `config.yaml` with
 the full composition error while the pod keeps running; once it applies, it
 restarts the pod, ending every session in it, including your own.
+Before you run it, commit the edit and call the `queue_resume_nudge` tool (the
+`kubecoder-worker` MCP server, no arguments): when the environment next starts,
+your session is resumed and told to continue.
 
```

### F5: onboard's close-out condition refers to the state note removed today

- **Severity:** Medium.
- **Confidence:** Medium.
- **Action:** `rewrite`, proposed only.
- **Location:** `kubecoder/skills/onboard/SKILL.md:596-598`.
- **Evidence:**

  > Fold the run's lessons into this skill (per the standing requirement's
  > filter) — unless the run is headless and its lessons are collected from
  > outside: then report them and do not edit this skill.

- **Pattern:** Group 2, Volatile specifics. It is also 1d, a fossil of the
  fleet-pass harness.
- **Provenance:**
  - Before today the line read: "Delete the state note after folding its
    lessons … — unless the run is headless and the note is collected from
    outside" (`e3b068e^`).
  - Before that it read "unless the run prompt says the note is collected from
    outside (a headless run)" (`36fa764`, 2026-09-07).
  - `e3b068e` removed the note but kept the condition, now with nothing to
    refer to.
- **Why obsolete:**
  - "Its lessons are collected from outside" names no mechanism the session
    can check.
  - Opus 5.5 will guess at it, so a headless run either edits the skill or does
    not, by chance.
  - Restoring the original test, that the run's brief says so, makes the
    condition decidable again.
- **Hunk:**

```diff
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -595,5 +595,5 @@
   the report and say so.
 - Fold the run's lessons into this skill (per the standing requirement's filter)
-  — unless the run is headless and its lessons are collected from outside: then
-  report them and do not edit this skill.
+  — unless the brief that started a headless run says its lessons are collected
+  from outside: then put them in your report and do not edit this skill.
 - The report leads with what is left to the operator — a secret to seed, a
```

### F6: onboard's standing requirement keeps accreting one-run rules

- **Severity:** Medium.
- **Confidence:** Medium.
- **Action:** `rewrite`, proposed only.
- **Location:** `kubecoder/skills/onboard/SKILL.md:57-62`.
- **Evidence:**

  > **Standing requirement**: fold what a run teaches back into this skill —
  > but only what changes the procedure for the next new repo.

- **Pattern:** Group 2, the recency trap. It is also 1d, patch accretion.
- **Provenance:**
  - The standing requirement dates from the skill's creation (`5ef0701`,
    2026-07-16). Its filter came with the slim rewrite `29a5e9c` (2026-10-15).
  - About 20 of the file's 40 commits are titled "fold in lessons from…", and
    most of them predate Opus 5.5.
  - Since the filter, folds still added one-run material:
    - `30d9bd4` (2026-11-21, one TQL onboarding) added the .NET desktop
      passages at L173-177 and L531-538.
    - `0479b28` added an npm `--no-audit` rule, and `f411ab5` removed it the
      same day.
- **Why obsolete:**
  - "Changes the procedure for the next new repo" is met by any lesson at all,
    since every lesson changes the next run.
  - The audit rule's test is whether a lesson would have helped most runs, or
    only the one that wrote it.
  - Nothing in the requirement removes a rule, so the skill only grows.
  - Candidates to test for removal, not deletions: L173-177 and L531-538 (.NET
    desktop), L500-502 (Astro's `allowedHosts`), L358-359 (Ruff 0.17).
- **Hunk:**

```diff
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -56,8 +56,10 @@
   read/write normalises line endings).
-- **Standing requirement**: fold what a run teaches back into this skill — but
-  only what changes the procedure for the next new repo. A hazard of one repo
-  goes into that repo's `preamble:`; friction with the tools goes to Fieldnotes;
-  neither belongs here. The installed plugin is the authority; a checkout of
-  KubeCoderConfig can be older than it, and is only where the fold gets
-  committed.
+- **Standing requirement**: fold what a run teaches back into this skill — but
+  only what would change the procedure for most new repos, not what this one
+  repo or this one run needed. A hazard of one repo goes into that repo's
+  `preamble:`; friction with the tools goes to Fieldnotes; neither belongs here.
+  A fold that adds a rule also looks for one the runs since have shown to be
+  unneeded, or that the new rule covers, and takes it out in the same commit.
+  The installed plugin is the authority; a checkout of KubeCoderConfig can be
+  older than it, and is only where the fold gets committed.
 
```

### F4: onboard's security-read rule carries an incident instead of its mechanism

- **Severity:** Low.
- **Confidence:** Medium.
- **Action:** `rewrite`, proposed only.
- **Location:** `kubecoder/skills/onboard/SKILL.md:22-25`.
- **Evidence:**

  > A summarising reader once inverted the one sentence that governs where
  > credentials may be written.

- **Pattern:** Group 2, history narratives.
- **Provenance:** `36fa764` (2026-09-07), from the wave-3 fold ("trusting the
  summary when the answer determines where a secret lands"). It predates Opus
  5.5.
- **Why obsolete:**
  - The rule's authority is the mechanism, not the incident: `WebFetch` answers
    with another model's summary of the page.
  - That mechanism still holds whatever the session model is, so the rule
    stays.
  - Only the archaeology goes.
- **Hunk:**

```diff
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -21,6 +21,7 @@
   process is found and stopped. This skill assumes it and does not repeat it.
-- **Read the raw markdown for any fact that decides security posture.** A
-  summarising reader once inverted the one sentence that governs where
-  credentials may be written. `WebFetch` saves the raw page to a local file;
-  grep that when the answer decides where a secret lands.
+- **Read the raw markdown for any fact that decides security posture.**
+  `WebFetch` answers with another model's summary of the page, and a summary
+  can invert the one sentence that decides where a credential may be written.
+  It also saves the raw page to a local file: grep that when the answer decides
+  where a secret lands.
 - **The repo is greenfield; the environment may not be.** A new repo has no
```

### F7: youtrack-usage's missing-project gate stops the whole task

- **Severity:** Medium.
- **Confidence:** Medium.
- **Action:** `flag`.
- **Location:** `kubecoder/skills/youtrack-usage/SKILL.md:52-55`.
- **Evidence:**

  > When the repo you want to file against — your own or another
  > environment's — has no project, **stop**: tell the operator there is no
  > project and do not continue.

- **Pattern:** Group 2, an approval or ask-first rule whose scope is wider than
  the action it gates.
- **Provenance:** `455a5a0` (2026-09-18, "youtrack-usage replaces
  trello-usage"). It predates Opus 5.5.
- **Why flagged:**
  - The gate is yours and deliberate ("Those are the operator's rulings"),
    with a reason: project keys are yours to choose. So it stays.
  - Its scope is the question. "Stop … and do not continue" reads, literally,
    as halting the whole task rather than the filing.
  - In a headless Pilot work item that wanted to file one follow-up card, that
    halts the work item.
  - `onboard.md:593-595` already handles the same case more narrowly: "list the
    findings in the report and say so".
- **What you decide:** whether "do not continue" means the filing or the task.
- **Hunk if it means the filing:**

```diff
--- a/kubecoder/skills/youtrack-usage/SKILL.md
+++ b/kubecoder/skills/youtrack-usage/SKILL.md
@@ -52,5 +52,6 @@
 there is no table of them, and many repos will never get one. When the repo you
-want to file against — your own or another environment's — has no project,
-**stop**: tell the operator there is no project and do not continue. Do not file
-the issue somewhere else instead. The operator then settles the name and the key
-with you. Three rulings stand: **KubeCoderConfig has no project and files in
+want to file against — your own or another environment's — has no project, do
+not file the issue, here or anywhere else: tell the operator there is no
+project, go on with the rest of your task, and put what you would have filed in
+your report. The operator then settles the name and the key with you. Three
+rulings stand: **KubeCoderConfig has no project and files in
```

### F8: CLAUDE.md and bench name different homes for `controllerConfig`

- **Severity:** Low.
- **Confidence:** Low.
- **Action:** `flag`.
- **Location:** `CLAUDE.md:15` against `kubecoder/skills/bench/SKILL.md:215-217`.
- **Evidence:**

  > snapshotting the `controllerConfig:` block in
  > `charts/kubecoder/values.yaml`.

  This was written 2026-07-27, in `75c4e0b`. Against it:

  > Whoever maintains KubeCoderDeploy copies it into `chart/values.yaml`, under
  > `controllerConfig.services.bench`

  This was written 2026-11-22, in `58073f7`.

- **Pattern:** Group 2, Volatile specifics: a hard-coded path with no check
  behind it.
- **Why flagged:**
  - Both paths are in other repositories, so the audit could not tell whether
    one has moved or both exist.
  - `CLAUDE.md`'s point, "don't snapshot the catalog", does not need the path.
- **Hunk if the path has moved:**

```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -12,6 +12,6 @@
 No skill here carries a copy of what the deployment offers. `kc catalog` reports
 the live services, toolchains, secret names and profiles straight from the
 controller, so a skill that needs them tells the session to run it rather than
-snapshotting the `controllerConfig:` block in `charts/kubecoder/values.yaml`.
+snapshotting the controller's `controllerConfig:` block.
 Deployment facts a skill does hold are the ones no command reports — pod
 behaviour learned the hard way, not catalog contents.
```

### F10: a fold made from another environment does not see the version-bump rule

- **Severity:** Low.
- **Confidence:** Low.
- **Action:** `flag`.
- **Location:** `kubecoder/skills/onboard/SKILL.md:60-62`, against
  `CLAUDE.md:19-28`.
- **Evidence:**

  > a checkout of KubeCoderConfig can be older than it, and is only where the
  > fold gets committed.

  Against:

  > **Required, in the same commit as the change**: bump `version` in
  > `kubecoder/.claude-plugin/plugin.json`.

- **Pattern:** none of the rows fits exactly. It is a gap between two files
  that do not load together.
- **Why flagged:**
  - An onboarding runs in the target repo's environment, and folds into a
    KubeCoderConfig clone, typically under `/work/scratch/`.
  - That repo's `CLAUDE.md` is not under the session's working directory, so
    it does not load.
  - A fold then lands without the bump, which `CLAUDE.md` says "sits in git and
    never reaches a session".
- **Hunk if wanted (independent of F6):**

```diff
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -60,3 +60,5 @@
   neither belongs here. The installed plugin is the authority; a checkout of
   KubeCoderConfig can be older than it, and is only where the fold gets
-  committed.
+  committed, with the plugin version bumped in the same commit, as that repo's
+  `CLAUDE.md` requires; that file does not load in a session working from
+  another repo's environment.
```

### F9: youtrack-usage names `/triage`; the plugin's convention is `/dev:triage`

- **Severity:** Low.
- **Confidence:** Low.
- **Action:** `flag`.
- **Location:** `kubecoder/skills/youtrack-usage/SKILL.md:78`.
- **Evidence:**

  > `/triage` pulls from Accepted, the pre-filtered batch, and from New only
  > when the operator says so

  This dates from `65cd4699`, 2026-10-08.

- **Pattern:** Group 2, Volatile specifics: a command name that may not
  resolve.
- **Why flagged:**
  - Every other cross-plugin reference in these skills writes `/dev:<skill>`:
    `/dev:onboard` and `/dev:document-format`.
  - The installed skill is `dev:triage`.
  - The command belongs to an installed tool, not to this repository, so the
    audit cannot call it contradicted.
- **Hunk:**

```diff
--- a/kubecoder/skills/youtrack-usage/SKILL.md
+++ b/kubecoder/skills/youtrack-usage/SKILL.md
@@ -78,2 +78,2 @@
-**Tasks.** Operator and sessions both file into New; `/triage` pulls from
+**Tasks.** Operator and sessions both file into New; `/dev:triage` pulls from
 Accepted, the pre-filtered batch, and from New only when the operator says so.
```

## Proposed diff

These are the medium- and high-confidence hunks with a concrete action: F1, F3,
F4, F5 and F6, plus the version bump `CLAUDE.md` requires.

- **Applying them:**
  - The line numbers in this combined form account for the earlier hunks in
    the same file.
  - Apply any subset with `git apply --recount`. The audit ran nothing, so the
    patch has not been applied or tested.
- **Before you commit:**
  - Run `npm run format`, since Prettier will rewrap the hand-wrapped lines.
  - Commit with `git commit -- <paths>`.
- **Flags:** F2 and F7 to F10 are not in this diff. Their conditional hunks are
  in their entries above.

```diff
--- a/kubecoder/.claude-plugin/plugin.json
+++ b/kubecoder/.claude-plugin/plugin.json
@@ -3,3 +3,3 @@
   "description": "Claude plugin for KubeCoder",
-  "version": "0.19.0",
+  "version": "0.19.1",
   "author": {
--- a/kubecoder/skills/kubecoder-env/SKILL.md
+++ b/kubecoder/skills/kubecoder-env/SKILL.md
@@ -76,4 +76,7 @@
 candidate before stopping anything, and refuses an invalid `config.yaml` with
 the full composition error while the pod keeps running; once it applies, it
 restarts the pod, ending every session in it, including your own.
+Before you run it, commit the edit and call the `queue_resume_nudge` tool (the
+`kubecoder-worker` MCP server, no arguments): when the environment next starts,
+your session is resumed and told to continue.
 
--- a/kubecoder/skills/onboard/SKILL.md
+++ b/kubecoder/skills/onboard/SKILL.md
@@ -21,6 +21,7 @@
   process is found and stopped. This skill assumes it and does not repeat it.
-- **Read the raw markdown for any fact that decides security posture.** A
-  summarising reader once inverted the one sentence that governs where
-  credentials may be written. `WebFetch` saves the raw page to a local file;
-  grep that when the answer decides where a secret lands.
+- **Read the raw markdown for any fact that decides security posture.**
+  `WebFetch` answers with another model's summary of the page, and a summary
+  can invert the one sentence that decides where a credential may be written.
+  It also saves the raw page to a local file: grep that when the answer decides
+  where a secret lands.
 - **The repo is greenfield; the environment may not be.** A new repo has no
@@ -56,8 +57,10 @@
   read/write normalises line endings).
-- **Standing requirement**: fold what a run teaches back into this skill — but
-  only what changes the procedure for the next new repo. A hazard of one repo
-  goes into that repo's `preamble:`; friction with the tools goes to Fieldnotes;
-  neither belongs here. The installed plugin is the authority; a checkout of
-  KubeCoderConfig can be older than it, and is only where the fold gets
-  committed.
+- **Standing requirement**: fold what a run teaches back into this skill — but
+  only what would change the procedure for most new repos, not what this one
+  repo or this one run needed. A hazard of one repo goes into that repo's
+  `preamble:`; friction with the tools goes to Fieldnotes; neither belongs here.
+  A fold that adds a rule also looks for one the runs since have shown to be
+  unneeded, or that the new rule covers, and takes it out in the same commit.
+  The installed plugin is the authority; a checkout of KubeCoderConfig can be
+  older than it, and is only where the fold gets committed.
 
@@ -398,7 +401,8 @@
    continue. Tell the operator the restart is coming and that the work resumes
-   on its own — do not ask them to reconnect. **In a headless session the nudge
-   does nothing**: skip it and the notification, commit, restart, and expect the
-   orchestrator to resume the conversation id from outside. A headless session's
-   reply is the text of the turn that ended, so never background a wait — run a
-   gate in the foreground under `timeout`, sized for it, and let the turn end on
-   the result.
+   on its own — do not ask them to reconnect. **A headless session does not
+   come back from a restart**, and the nudge does nothing for it: skip the
+   nudge, the notification and the restart, commit, finish what needs no
+   restart, and say in your report that the restart and step 5 are still owed.
+   A headless session's reply is the text of the turn that ended, so never
+   background a wait — run a gate in the foreground under `timeout`, sized for
+   it, and let the turn end on the result.
@@ -595,5 +599,5 @@
   the report and say so.
 - Fold the run's lessons into this skill (per the standing requirement's filter)
-  — unless the run is headless and its lessons are collected from outside: then
-  report them and do not edit this skill.
+  — unless the brief that started a headless run says its lessons are collected
+  from outside: then put them in your report and do not edit this skill.
 - The report leads with what is left to the operator — a secret to seed, a
```

## Checks for you (Step 7)

- **Before ruling F1, F2 and F5:** run one throwaway headless session, as a
  prompt run or a Pilot work item in a scratch project. Have it:
  - background `sleep 60 && echo done`;
  - end its turn;
  - then read what Pilot, or the prompt-run webhook's `result`, records as its
    reply.

  That settles F2. The controller's behaviour when a headless session's pod
  restarts settles F1 and F5. `kubecoder-api` already says prompt runs end
  their session.
- **F3:** in an interactive session that loads only `kubecoder-env` to add a
  toolchain, check that it queues the nudge before `kc env restart`.
- **F6:** nothing to measure now. Read the diff of the next onboarding's fold
  against the new test.
- **Out-of-band references:** a search of the project for the removed text
  found no other file that names it. The texts searched were "summarising
  reader", "orchestrator to resume", "collected from outside", "for the next
  new repo" and `charts/kubecoder/values.yaml`. A search beyond this
  repository is yours.

## Noticed outside the prompt scope

- `.kubecoder/project.yaml`'s comment calls `npm ci --no-audit` "load-bearing".
  The comment was written 2026-09-07.
- `f411ab5` (2026-10-23) says the dev base image has since set
  `NPM_CONFIG_AUDIT=false` for every container.
- The flag is harmless; the comment's reason may be stale.
