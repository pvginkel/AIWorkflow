# Anthropic's audits over both plugins, 2026-12-11

The unhobbling read's P1 (`../unhobbling-read-2026-12-11.md`): `/claude-api prompt-audit` and
`/claude-api harness-audit`, run after the read's obvious batch landed (the `dev` plugin at
0.10.142, KubeCoderConfig at 0.19.0). Three reports, 38 findings. Six were echoes of the batch
in files its edits had not reached and are fixed in 0.10.143. The other 32 are proposals: none
is applied, and none was tested by the audit.

| Report | Over | Findings | High | Applied |
|---|---|---|---|---|
| [dev-prompt-audit.md](dev-prompt-audit.md) | the agents, the skills, the drivers' prompt constants, `docs/AUTHORING.md` | 17 | 1 | 6 (0.10.143) |
| [dev-harness-audit.md](dev-harness-audit.md) | `plugins/dev/tools/`, with the contract docs | 11 | 2 | 0 |
| [kubecoder-prompt-audit.md](kubecoder-prompt-audit.md) | the `kubecoder` plugin's skills and agent, its `CLAUDE.md` | 10 | 2 | 0 |

No harness audit ran for KubeCoderConfig: the plugin holds skills and one agent, no hooks and no
code that builds a request.

## What to rule on first

1. **The test-agent's reach** (harness 1, high). It is the one role started without
   `--strict-mcp-config` and `--disable-fleet-admin`, so it loads every MCP server of the home
   and, in a `fleetAdmin` environment, the fleet tools. The exception was made for Jenkins, and
   `ROLE_MCP_SERVERS` can give a role Jenkins alone. The report's hunk A does that.
2. **The push nudge runs under the nudge's 15 minutes** (harness 2, high), for a rebase, a gate
   run, the push, the CI wait and the live checks. 0.10.137 fixed the same defect for the doc
   gate. One argument, hunk B.
3. **A nudge resumes its session without `--agent`, `--model` or `--reasoning-effort`** (harness
   3), in both loops. Whether `kc` restores them is unknown; one nudged transcript tells. If it
   does not, the doc gate's fix, the verdict check and the push nudge run without the role's
   definition.
4. **`onboard` (KubeCoderConfig) tells a headless session to restart its pod and wait for an
   orchestrator to resume it** (kubecoder F1, high): September's fleet pass. The newer skills
   say a headless session does not come back.
5. **`onboard` says a headless session never backgrounds a wait; `track-build` says to
   background its waiter** (kubecoder F2, high). One ruling on which holds today fixes both.

## The `dev` plugin's prompts

Fixed in 0.10.143, each an echo of the batch: F1 (the plan-writer's dispatch prompt still asked
for the task-shape declaration), F2 (a funded fix round told to resolve "each blocking
finding"), F7 (capitals as emphasis in six dispatch prompts), F8 (the code-writer's "in one
message"), F9 (the plan-reviewer's "What to attack"), F12 (`/dev:onboard`'s list of agents).

Open, each with its hunk in the report unless marked a flag:

| | Severity | Finding |
|---|---|---|
| F3 | medium | `test-agent.md` rule 2: "the flaky-or-pre-existing call has been wrong every time it was made", against the plugin's own flake route |
| F4 | medium | `CONSULT_PROMPT`: "add if in doubt", against a report triaged at the source |
| F5 | medium | the plugin's own skill and agent descriptions are the feature lists the read's E6 trimmed in KubeCoderConfig |
| F6 | medium | `docs/AUTHORING.md` does not cover the drivers' prompt constants, about 2,000 lines; how F1 was missed |
| F10 | low | `wrap-up.md` names one project's record convention |
| F11 | low | `AUTHORING.md`'s example bound "run don't read" exists in no agent |
| F13 | low | "Judge honestly" in the completion consult's situation |
| F14 | low | flag: "keep gofmt honest where the change is Go" |
| F15 | medium | flag: `code-writer.md` rule 1 has grown by patch accretion |
| F16 | low | flag: dispatch prompts restate the contract their definition states |
| F17 | low | flag: `/dev:onboard` is the one skill the read's S6 did not reach |

## The `dev` plugin's harness

| | Severity | Finding | Action |
|---|---|---|---|
| 1 | high | the test-agent keeps every MCP server and the fleet tools | hunk A |
| 2 | high | the push nudge is a push job under 15 minutes | hunk B |
| 3 | medium | a nudge resumes without agent, model or effort | check one transcript, then hunk C |
| 4 | medium | a classifier refusal is nudged with the same prompt, then recorded as `blocked` | hunk D, a sketch |
| 5 | medium | a session cut by the usage limit is redispatched fresh onto its own leftovers, untold | hunk E, a sketch |
| 6 | medium | the completion consult's 30 minutes now also cover every criterion's verdict, with the test phase off | measure |
| 7 | medium | no timeout or cap carries a measurement on Opus 5.5 or Sonnet 5.5 | measure |
| 8 | medium | the test-fixer takes every red phase gate first; its 0.10.78 trial has no readout | measure |
| 9 | medium | delegation by worth loosened sub-agent use both ways, and nothing counts spawns | measure |
| 10 | low | the doc gate's fix always resumes a session whose cache expired | flag |
| 11 | low | a round-1 `issues` with no finding tagged blocking still funds a fix round | flag |

Findings 6 to 9 are measurements for the read of the batch's first slices.

## KubeCoderConfig's prompts

The trim of that day left no dated prompt text. What remains is ten places where the files
disagree with each other or describe September's harness, seven of them in `onboard`.

| | Severity | Finding | Action |
|---|---|---|---|
| F1 | high | `onboard`'s headless restart contradicts `bench` and `iotsupport` | hunk |
| F2 | high | `onboard`'s "never background a wait" contradicts `track-build` | ruling |
| F3 | medium | `kubecoder-env`'s restart omits the resume nudge | hunk |
| F5 | medium | `onboard`'s close-out condition refers to a state note removed that day | hunk |
| F6 | medium | `onboard`'s standing requirement keeps accreting one-run rules | hunk |
| F7 | medium | `youtrack-usage`'s missing-project gate stops the whole task | ruling |
| F4 | low | `onboard`'s security-read rule carries an incident instead of its mechanism | hunk |
| F8 | low | `CLAUDE.md` and `bench` name different homes for `controllerConfig` | ruling |
| F9 | low | `youtrack-usage` names `/triage`; the plugin's convention is `/dev:triage` | ruling |
| F10 | low | a fold made from another environment does not see the version-bump rule | ruling |

## How they ran, for the next model release

Each audit is a headless session on Opus that reads the repository and writes its report,
started from the repository's root with the prompt in `prompts/`:

```bash
claude -p "$(cat prompts/dev-prompt-audit.txt)" --model opus --add-dir <report folder> \
  --allowedTools Read Grep Glob Write "Bash(git log:*)" "Bash(git show:*)" "Bash(git blame:*)"
```

The home's `skillOverrides` list `claude-api` as user-invocable, which a headless session
honours. Each took under a quarter of an hour. Three limits of this run:

- **No git provenance for the `dev` audits.** The skill's own git commands needed an approval a
  headless session cannot give, so dates come from `CHANGELOG-workflow.md` and the research
  folder, and about ten limits in the harness report are marked "provenance unknown".
- **No Fieldnotes evidence.** P1 asks for the store as evidence; it has no search or list, so
  the audits ran without it.
- **The reports are as written.** The prompt report notes three slips of its own: two hunk
  headers and a heading that says "highest confidence first" over a list ordered by severity.
