"""For each compacted run session: context before the cut, after it, at the end, and the estimate
of what it would have needed uncompacted = pre + (end - first context after the cut)."""
import json
from pathlib import Path
RUNS = Path.home()/".claude/plugins/data/dev-aiworkflow/runs"
def ctx(u): return u.get("input_tokens",0)+u.get("cache_read_input_tokens",0)+u.get("cache_creation_input_tokens",0)
for f in sorted(RUNS.glob("PilotAppSpecs/07[4-9]*/state.json")):
    st=json.loads(f.read_text()); seen=set()
    for r in st["history"]:
        t=r.get("transcript")
        if not t or t in seen: continue
        seen.add(t)
        lines=open(t).read().splitlines()
        if not any('"compact_boundary"' in l for l in lines): continue
        segs=[[]]; pres=[]; turns_after=0
        for l in lines:
            if '"compact_boundary"' in l:
                pres.append(json.loads(l)["compactMetadata"]); segs.append([]); continue
            if '"type":"assistant"' in l and '"usage"' in l:
                d=json.loads(l); u=(d.get("message") or {}).get("usage") or {}
                c=ctx(u)
                if c: segs[-1].append(c)
        need=segs[0][-1] if segs[0] else 0
        need=max(need, pres[0]["preTokens"])
        for s in segs[1:]:
            if s: need += s[-1]-s[0]
        after=segs[-1]
        print(f"{f.parent.name[:4]} {r['role']:11} P{r['phase']}: cut at {pres[0]['preTokens']//1000}k -> {pres[0]['postTokens']//1000}k; "
              f"after cut {len(after)} API calls, ended at {after[-1]//1000 if after else 0}k; "
              f"would have needed ~{need//1000}k; {r['duration_s']//60 if r.get('duration_s') else '?'} min")
