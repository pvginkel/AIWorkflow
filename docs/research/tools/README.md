# Research tools

The scripts behind the reads in `docs/research/`. They are for analysis only and are not shipped
with the plugin, so the plugin's stdlib-only rule does not apply here: they run through `uv` from
this folder's own `pyproject.toml`. Run 1's corpus is frozen under `docs/research/archive/run-1/`.

## The corpus

- **`fetch_articles.sh`** converts the arXiv papers cited in `docs/research/research-2.md` into
  `docs/research/articles/`. Papers already fetched are skipped. It needs pandoc and latexpand
  on PATH, and uv; the script's header has the details. `arxiv_to_md.py` and `cleanup.lua` are
  its parts.
- **`fetch_pages.sh`** mirrors the non-arXiv sources beside them.

## The readouts

- **`risk_readout.py extract|report`** scores every completed slice's review findings, phase
  diffs and close-out dispositions against a path-risk map (the #715 research).
- **`r1_blocking_readout.py`** reads the round-1 blocking rate per phase before and after
  0.9.6–0.9.8, against phase size and the reviewer's and writer's transcripts (the #782
  research).
- **`plan_qa_readout.py table|stats|dump`** reads the operator interaction of every interactive
  `/dev:plan-slice` session: each dialog, its options and what the operator answered (the
  plan-interview readout).
- **`close_out_readout.py`** reads every close-out report of the given spec repos against what
  the operator ruled.
  - `extract|report|snapshots|sessions|score|order` give each entry's fate, the report as it was
    handed over, the close-out chats digested, a sort of the reports scored against the rulings,
    and where in the reading order the operator's picks sit (the 2026-09-28 close-out read).
  - `focus|who|labels|improvements|tables|signal|appended|testgaps` are the cuts of the
    discussion that followed, from the committed label data.
  - `table-check` holds the plugin's policy tables against those labels, and `corpus-check`
    imports and renders every hand-over snapshot with the plugin's tool.
  - The plan they served is `docs/research/close-out-triage-plan-2026-09-29.md`, built as
    0.9.57–0.9.59; its § 12 is what the build decided and what to look at in the first live
    slices.
- **`triage_readout.py runs|rulings|sessions <spec-repo>...`** reads the `/dev:triage` runs a
  spec repo's history holds: the status documents as presented and as ruled, every ruling
  classified from committed data, and the operator's side of each session (the 2026-09-29
  triage read, `docs/research/triage-read-2026-09-29.md`).
- **`phase_replay.py settings|run|world|measure|anchors`** replays a PilotApp code-writer phase
  from its transcript under a setting — the writer's definition and the dispatch prompt — on
  scratch clones of the repos as the phase found them, launched as KubeCoder's worker launches a
  writer, and stops it at its first test run (the PilotAppSpecs `research/phase-cost/
  replay-plan.md` experiment). Its settings and `runs.csv` live in that folder's
  `evidence/replay/`. It launches `claude` with the worker's own environment, so it runs on the
  dev container's `python3` (stdlib and the evidence's `sessions.py`), never through `cexec`.
- **`phase_replay_read.py [--runs N]`** reads `phase_replay.py`'s `runs.csv` by the rule the
  replay plan set before its results: each setting's mean and runs on both phases against
  `current`, cost and calls, with the plan's verdict, and the reading measures beside them, as
  Markdown for the plan's § Results.
- **`turn_class_readout.py scan|report`** replays a corpus of transcripts (a paths file or the
  cost dashboard's `conversations.json`) through `turn_profile` and shows where its classes go:
  what is `other` and why, which edits were only a redirect, what a fumble's failure text was
  (the AIWF-156 pass, 0.10.54).
