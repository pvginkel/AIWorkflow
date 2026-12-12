"""Files that crossed a line limit in a repo since a date: over the limit at HEAD, and at or
under it (or not yet there) at the last commit before the date. Counted as oversize.py counts.

    python3 crossed.py <repo> <limit> <date>
"""
import re
import subprocess
import sys
from pathlib import Path

EXT = (".py", ".ts", ".tsx", ".js", ".go", ".css", ".md")
EXCLUDE = re.compile(r"(^|/)(node_modules|dist|generated|alembic|migrations)/|_gen\.go$|\.d\.ts$")

repo, limit, date = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]


def git(*args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True)


then = git("rev-list", "-1", f"--before={date}", "HEAD").stdout.decode().strip()
crossed = new = 0
for f in git("ls-files").stdout.decode().split("\n"):
    if not f.endswith(EXT) or EXCLUDE.search(f):
        continue
    if sum(1 for _ in open(repo / f, "rb")) <= limit:
        continue
    old = git("show", f"{then}:{f}")
    if old.returncode != 0:
        new += 1
    elif old.stdout.count(b"\n") <= limit:
        crossed += 1
print(f"{repo.name}: since {date} ({then[:8]}), {crossed} files grew past {limit} lines "
      f"and {new} more were added or moved in over it")
