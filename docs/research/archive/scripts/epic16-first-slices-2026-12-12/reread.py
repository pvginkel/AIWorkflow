"""Tokens (chars/4) of tool results after the cut that re-read a file read before it."""
import json
from pathlib import Path
RUNS = Path.home()/".claude/plugins/data/dev-aiworkflow/runs"
for f in sorted(RUNS.glob("PilotAppSpecs/07[4-9]*/state.json")):
    st=json.loads(f.read_text()); seen=set()
    for r in st["history"]:
        t=r.get("transcript")
        if not t or t in seen: continue
        seen.add(t)
        lines=open(t).read().splitlines()
        if not any('"compact_boundary"' in l for l in lines): continue
        before=set(); after_cut=False; ids={}; reread=0; allres=0
        for l in lines:
            if '"compact_boundary"' in l: after_cut=True; continue
            try: d=json.loads(l)
            except Exception: continue
            c=(d.get("message") or {}).get("content")
            if not isinstance(c,list): continue
            for b in c:
                if b.get("type")=="tool_use" and b.get("name")=="Read":
                    p=b["input"].get("file_path")
                    if not after_cut: before.add(p)
                    else: ids[b["id"]]=p in before
                elif b.get("type")=="tool_result" and after_cut:
                    txt=b.get("content"); n=len(json.dumps(txt))//4
                    allres+=n
                    if ids.get(b.get("tool_use_id")): reread+=n
        print(f"{f.parent.name[:4]} {r['role']:11} P{r['phase']}: tool results after cut ~{allres//1000}k, of which re-reads of pre-cut files ~{reread//1000}k")
