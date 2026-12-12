"""Sweep every run record's sessions: compactions and peak context per session."""
import json, sys
from pathlib import Path

RUNS = Path.home() / ".claude/plugins/data/dev-aiworkflow/runs"
out = []
for proj in sorted(RUNS.iterdir()):
    for sl in sorted(proj.iterdir()):
        if not sl.is_dir():
            continue
        for fname in ("state.json", "plan_state.json"):
            f = sl / fname
            if not f.exists():
                continue
            try:
                st = json.loads(f.read_text())
            except Exception:
                continue
            seen = set()
            for r in st.get("history", []):
                t = r.get("transcript")
                if not t or t in seen:
                    continue
                seen.add(t)
                rec = dict(project=proj.name, slice=sl.name, file=fname, role=r.get("role"),
                           phase=r.get("phase"), ts=r.get("started_at") or r.get("ts"),
                           ver=r.get("plugin_version") or st.get("plugin_version"),
                           exists=Path(t).exists(), compactions=0, pre=[], peak=0, model=None,
                           dur=r.get("duration_s"))
                if rec["exists"]:
                    for line in open(t, errors="replace"):
                        if '"compact_boundary"' in line:
                            try:
                                d = json.loads(line)
                                m = d.get("compactMetadata") or {}
                                rec["compactions"] += 1
                                rec["pre"].append((m.get("trigger"), m.get("preTokens")))
                            except Exception:
                                rec["compactions"] += 1
                        elif '"type":"assistant"' in line and '"usage"' in line:
                            try:
                                d = json.loads(line)
                            except Exception:
                                continue
                            msg = d.get("message") or {}
                            u = msg.get("usage") or {}
                            ctx = (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                                   + u.get("cache_creation_input_tokens", 0))
                            if ctx > rec["peak"]:
                                rec["peak"] = ctx
                            if not rec["model"] and msg.get("model") and msg["model"] != "<synthetic>":
                                rec["model"] = msg["model"]
                out.append(rec)
json.dump(out, open(sys.argv[1], "w"))
print(len(out), "sessions;", sum(1 for r in out if r["exists"]), "with transcript")
