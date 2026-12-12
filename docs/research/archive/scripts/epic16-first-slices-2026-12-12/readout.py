"""Per-slice readout for the EPIC-16 first-slices read: cost by stage, shipped lines, rounds."""
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import slice_cost  # noqa: E402

REPO_FALLBACK = {}  # basename -> local clone


def top(c):
    while c.parent is not None:
        c = c.parent
    return c


def bucket(role):
    if role.startswith("orchestrator:plan") or role.startswith("plan-") or role == "plan-preparer":
        return "plan"
    if role == "code-writer":
        return "writer"
    if role == "code-reviewer":
        return "review"
    if role in ("test-agent", "test-fixer", "rebase-agent"):
        return "test"
    if role == "doc-writer":
        return "doc"
    if role == "wrap-up":
        return "wrapup"
    if role == "consult":
        return "consult"
    if role.startswith("orchestrator:run"):
        return "stage"
    return "other:" + role


EXCL = ("openapi-cache/", "openapi.json", ".lock", "lock.json", "lock.yaml", "/generated/", ".snap")


def lines(st):
    tot, miss = 0, 0
    for pid, p in (st.get("phases") or {}).items():
        ld = p.get("landed")
        if not ld:
            continue
        lds = ld if isinstance(ld, list) else [ld]
        for x in lds:
            cands = [x.get("root")] + list(REPO_FALLBACK.values())
            ok = False
            for r in cands:
                if not r or not Path(r).exists():
                    continue
                out = subprocess.run(["git", "-C", r, "diff", "--numstat", x["base"], x["head"]],
                                     capture_output=True, text=True)
                if out.returncode != 0:
                    continue
                for ln in out.stdout.splitlines():
                    a, d, f = ln.split("\t", 2)
                    if a == "-" or any(e in f for e in EXCL):
                        continue
                    tot += int(a) + int(d)
                ok = True
                break
            if not ok:
                miss += 1
    return tot, miss


def main(dirs):
    rows = []
    for d in dirs:
        d = Path(d)
        st = json.loads((d / "state.json").read_text())
        convs, warns = slice_cost.collect(d)
        b = Counter()
        sub = Counter()
        kinds = Counter()
        for c in convs:
            t = top(c)
            b[bucket(t.role)] += c.cost_usd
            if c.parent is not None:
                sub[bucket(t.role)] += c.cost_usd
        hist = st.get("history", [])
        for r in hist:
            kinds[(r.get("role"), r.get("kind"))] += 1
        ln, miss = lines(st)
        bail = st.get("bailouts") or []
        rows.append({
            "slice": d.name[:34], "ver": st.get("plugin_version"),
            "date": hist[0]["ts"][:10] if hist else "",
            "phases": len(st.get("phases") or {}),
            "appended": len(st.get("appended_phases") or []),
            "lines": ln, "unmeasured": miss,
            "cost": round(sum(b.values()), 1),
            **{k: round(v, 1) for k, v in b.items()},
            "w_sub": round(sub["writer"], 1), "r_sub": round(sub["review"], 1),
            "w_first": kinds[("code-writer", "first")],
            "w_gatefix": kinds[("code-writer", "gate-fix")],
            "w_reviewfix": kinds[("code-writer", "review-fix")],
            "w_other": sum(v for (r, k), v in kinds.items()
                           if r == "code-writer" and k not in ("first", "gate-fix", "review-fix")),
            "reviews": kinds[("code-reviewer", None)],
            "tests": kinds[("test-agent", None)], "fixer": kinds[("test-fixer", None)],
            "bailouts": len(bail),
            "bail_kinds": ",".join(sorted({str(x.get("kind") or x.get("reason") or x.get("exit"))
                                            for x in bail})) if bail else "",
            "warns": len(warns),
        })
    print(json.dumps(rows))


if __name__ == "__main__":
    for kv in [a for a in sys.argv[1:] if "=" in a]:
        k, v = kv.split("=", 1)
        REPO_FALLBACK[k] = v
    main([a for a in sys.argv[1:] if "=" not in a])
