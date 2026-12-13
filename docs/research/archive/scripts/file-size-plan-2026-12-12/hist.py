"""Histogram of a repo's tracked source, test and Markdown files by line count, in 50-line
buckets; empty buckets past 2,000 lines are left out. Migrations and generated files are kept.

    python3 hist.py <repo>
"""
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

EXT = (".py", ".ts", ".tsx", ".js", ".go", ".css", ".md")
TEST = re.compile(r"(^|/)(tests?|e2e)/|(^|/)test_|_test\.go$|\.(test|spec)\.[jt]sx?$")

repo = Path(sys.argv[1])
files = subprocess.run(["git", "-C", str(repo), "ls-files"], capture_output=True, text=True,
                       check=True).stdout.split("\n")
buckets = defaultdict(Counter)
for f in files:
    if not f.endswith(EXT) or "node_modules/" in f:
        continue
    n = sum(1 for _ in open(repo / f, "rb"))
    kind = "doc" if f.endswith(".md") else "test" if TEST.search(f) else "src"
    buckets[n // 50][kind] += 1
total = Counter()
for c in buckets.values():
    total.update(c)
print(f"{repo.name}: {sum(total.values())} files ({total['src']} src, {total['test']} test, "
      f"{total['doc']} doc)")
print(f"{'lines':>13} {'src':>4} {'test':>4} {'doc':>4} {'all':>4}")
for i in sorted(buckets):
    c = buckets[i]
    a = sum(c.values())
    if i < 40 or a:
        bar = "█" * min(a, 60) + ("…" if a > 60 else "")
        lo = i * 50
        print(f"{lo:>6}–{lo + 49:<6} {c['src']:>4} {c['test']:>4} {c['doc']:>4} {a:>4} {bar}")
