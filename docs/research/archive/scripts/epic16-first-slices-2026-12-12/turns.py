import json,subprocess,sys
from pathlib import Path
for d in sys.argv[1:]:
    out=subprocess.run([sys.executable,'slice_cost.py','--json',d],capture_output=True,text=True).stdout
    t=json.loads(out)['turns']
    br=t['by_role']
    def g(r,k): return br.get(r,{}).get(k,'')
    print(Path(d).name[:26], 'cost/turn',t['cost_per_turn_usd'],'avoid',t['avoidable_share'],
          '| writer t',g('code-writer','turns'),'tool/t',g('code-writer','tools_per_turn'),'batch',g('code-writer','batchable_strict_turns'),'ctxmean',g('code-writer','ctx_mean'),
          '| reviewer t',g('code-reviewer','turns'),'tool/t',g('code-reviewer','tools_per_turn'))
