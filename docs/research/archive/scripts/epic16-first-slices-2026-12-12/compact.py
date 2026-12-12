import json,sys,glob,collections
from pathlib import Path
for d in sys.argv[1:]:
    st=json.load(open(d+'/state.json'))
    c=collections.Counter(); n=collections.Counter(); seen=set()
    for r in st['history']:
        t=r.get('transcript'); 
        if not t or t in seen or not Path(t).exists(): continue
        seen.add(t); n[r['role']]+=1
        k=0
        with open(t) as f:
            for line in f:
                if '"compact_boundary"' in line or '"isCompactSummary":true' in line: k+=1
        if k: c[r['role']]+=1
    print(Path(d).name[:30], st.get('plugin_version'), 'compacted sessions:', dict(c), 'of', dict((k,v) for k,v in n.items() if k in ('code-writer','doc-writer','code-reviewer','wrap-up','test-agent')))
