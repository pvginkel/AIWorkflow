#!/usr/bin/env python3
"""The read of the phase replay's runs, by the rule its plan set before the results were in.

`phase_replay.py` writes a row per run to `runs.csv`; this reads the valid rows (`failed` 0),
groups them by phase and setting, and prints Markdown: per measure, each setting's mean and runs
on both phases against `current`, with the plan's verdict (`replay-plan.md` § Step 3):

- shown: on both phases the mean moves the same way by 15 % or more against `current`'s, and
  every run of the setting lies on that side of every run of `current`;
- likely, not shown: the 15 % on both phases without that separation;
- not shown: anything smaller, or the phases disagreeing.

It is a separate file from `phase_replay.py` because the running sessions' hook imports that one.

    python3 docs/research/tools/phase_replay_read.py [--runs N]
"""

from __future__ import annotations

import argparse
import csv
import statistics
from pathlib import Path

DATA = Path("/work/PilotAppSpecs/research/phase-cost/evidence/replay")
PHASES = ("078-P2", "080-P6")
SETTINGS = ("current", "batching", "limit", "wording", "all-three", "as-0.10.136")
BAR = 0.15
VERDICT_MEASURES = (("cost_usd", "Cost to the first test", "${:.2f}"),
                    ("calls", "Calls to the first test", "{:.0f}"))
MECHANISM = (("reading_calls", "reading calls", "{:.0f}"),
             ("files_per_reading_call", "files per reading call", "{:.2f}"),
             ("distinct_files_read", "distinct files read", "{:.0f}"),
             ("first_edit_call", "first edit at call", "{:.0f}"),
             ("tok_output", "output tokens", "{:,.0f}"),
             ("ctx_at_stop", "context at the stop", "{:,.0f}"))


def load() -> tuple[dict, list[dict], list[dict]]:
    rows = list(csv.DictReader(open(DATA / "runs.csv")))
    valid = [r for r in rows if r["failed"] == "0"]
    cells: dict[tuple[str, str], list[dict]] = {}
    for r in valid:
        cells.setdefault((r["phase"], r["setting"]), []).append(r)
    return cells, rows, list(csv.DictReader(open(DATA / "anchors.csv")))


def values(cells: dict, phase: str, setting: str, key: str) -> list[float]:
    return [float(r[key]) for r in cells.get((phase, setting), [])]


def verdict(cells: dict, setting: str, key: str, runs: int) -> str:
    deltas, separated = [], []
    for phase in PHASES:
        s, c = values(cells, phase, setting, key), values(cells, phase, "current", key)
        if len(s) < runs or len(c) < runs:
            return f"incomplete ({phase}: {len(s)} runs, `current` {len(c)})"
        d = statistics.mean(s) / statistics.mean(c) - 1
        deltas.append(d)
        separated.append(max(s) < min(c) if d < 0 else min(s) > max(c))
    same_way = (deltas[0] > 0) == (deltas[1] > 0)
    if same_way and all(abs(d) >= BAR for d in deltas):
        way = "up" if deltas[0] > 0 else "down"
        return f"shown, {way}" if all(separated) else f"likely, not shown ({way})"
    return "not shown"


def cell_text(cells: dict, phase: str, setting: str, key: str, fmt: str) -> str:
    s = values(cells, phase, setting, key)
    if not s:
        return "–"
    mean = statistics.mean(s)
    runs = ", ".join(fmt.format(v) for v in sorted(s))
    text = f"{fmt.format(mean)} ({runs})"
    c = values(cells, phase, "current", key)
    if setting != "current" and c:
        text += f" {mean / statistics.mean(c) - 1:+.0%}"
    return text


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=int, default=3, help="valid runs a cell needs for a verdict")
    a = ap.parse_args()
    cells, rows, anchors = load()
    out = []
    for key, title, fmt in VERDICT_MEASURES:
        out += [f"### {title}", "",
                "| Setting | 078 P2: mean (runs) vs `current` | 080 P6: mean (runs) vs `current` "
                "| Verdict |", "|---|---|---|---|"]
        for setting in SETTINGS:
            v = "" if setting == "current" else verdict(cells, setting, key, a.runs)
            out.append(f"| `{setting}` | {cell_text(cells, '078-P2', setting, key, fmt)} "
                       f"| {cell_text(cells, '080-P6', setting, key, fmt)} | {v} |")
        real = "; ".join(f"{x['phase']} on {x['plugin_version']}: {fmt.format(float(x[key]))}"
                         for x in anchors)
        out += ["", f"The real runs: {real}.", ""]
    out += ["### How the writer read, the means", "",
            "| Setting | Phase | " + " | ".join(t for _, t, _ in MECHANISM) + " |",
            "|---|---|" + "---|" * len(MECHANISM)]
    for phase in PHASES:
        for setting in SETTINGS:
            ms = []
            for key, _, fmt in MECHANISM:
                s = values(cells, phase, setting, key)
                ms.append(fmt.format(statistics.mean(s)) if s else "–")
            out.append(f"| `{setting}` | {phase} | " + " | ".join(ms) + " |")
    failed = [r for r in rows if r["failed"] != "0"]
    versions = sorted({r["cc_version"] for r in rows if r["failed"] == "0" and r["cc_version"]})
    out += ["", f"Valid runs: {sum(len(v) for v in cells.values())}; failed rows: {len(failed)} "
            f"({', '.join(r['run_id'] + ' ' + r['stop'] for r in failed) or 'none'}). "
            f"Claude Code: {', '.join(versions)}."]
    print("\n".join(out))


if __name__ == "__main__":
    main()
