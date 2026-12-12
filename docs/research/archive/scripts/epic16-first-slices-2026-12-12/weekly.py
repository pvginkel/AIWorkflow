import json, sys, collections, datetime as dt
rs = json.load(open("sessions.json"))
def week(ts):
    d = dt.datetime.fromisoformat(ts)
    y, w, _ = d.isocalendar()
    mon = (d - dt.timedelta(days=d.weekday())).date()
    return str(mon)
roles = sys.argv[1].split(",") if len(sys.argv) > 1 else None
since = sys.argv[2] if len(sys.argv) > 2 else "2026-09-01"
n = collections.Counter(); c = collections.Counter(); peaks = collections.defaultdict(list)
by_role = collections.defaultdict(collections.Counter)
for r in rs:
    if not r["ts"] or r["ts"][:10] < since: continue
    if roles and r["role"] not in roles: continue
    w = week(r["ts"]); n[w] += 1; peaks[w].append(r["peak"])
    if r["compactions"]: c[w] += 1; by_role[w][r["role"]] += 1
for w in sorted(n):
    p = sorted(peaks[w]); med = p[len(p)//2]; p90 = p[int(len(p)*0.9)]
    over200 = sum(1 for x in p if x > 200_000)
    print(f"{w}  sessions {n[w]:4}  compacted {c[w]:3} ({100*c[w]/n[w]:4.1f}%)  peak med {med/1000:5.0f}k p90 {p90/1000:5.0f}k  >200k {over200:3}  {dict(by_role[w])}")
