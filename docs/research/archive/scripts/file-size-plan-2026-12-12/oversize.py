"""Files over a line limit in a repo, as the refactor step would count them: physical lines of
tracked source, test and Markdown files, generated code and migrations left out.

    python3 oversize.py <repo> [limit] [--list]
"""
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

EXT = (".py", ".ts", ".tsx", ".js", ".go", ".css", ".md")
EXCLUDE = re.compile(r"(^|/)(node_modules|dist|generated|alembic|migrations)/|_gen\.go$|\.d\.ts$")
TEST = re.compile(r"(^|/)(tests?|e2e)/|(^|/)test_|_test\.go$|\.(test|spec)\.[jt]sx?$")

repo = Path(sys.argv[1])
limit = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 900
files = subprocess.run(["git", "-C", str(repo), "ls-files"], capture_output=True, text=True,
                       check=True).stdout.split("\n")
over = []
for f in files:
    if not f.endswith(EXT) or EXCLUDE.search(f):
        continue
    n = sum(1 for _ in open(repo / f, "rb"))
    if n > limit:
        kind = "doc" if f.endswith(".md") else "test" if TEST.search(f) else "source"
        over.append((n, kind, f))
print(repo.name, f"over {limit}:", dict(Counter(k for _, k, _ in over)), "total", len(over))
if "--list" in sys.argv:
    for n, kind, f in sorted(over, reverse=True):
        print(f"{n:>6}  {kind:<6}  {f}")
