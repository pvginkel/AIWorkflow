"""What the suites over the diff files share, a slice review's and the docs': the stat and the
diff of a fake commit, the section that closes a file, the log's line on what no review read, and
a Secret's data as git shows it. Stdlib only.
"""

from run_prompts import REVIEW_OWN_COMMITS
from tail_prompts import OWN_COMMITS_HEADER
from testkit_slice import flat

SECRET_PATH = "secrets/ca.yaml"
SECRET_TEXT = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
               "type: Opaque\ndata:\n  ca.key: S3CRETKEYVALUE\n"
               "  password: aHVudGVyMg==\n")
SECRET_VALUES = ("S3CRETKEYVALUE", "aHVudGVyMg", "M1DKEYVALUE", "N3WKEYVALUE")


def secret_removal(text=SECRET_TEXT, path=SECRET_PATH):
    """git's diff of `path` deleted, `text` its blob before."""
    lines = text.splitlines()
    return (f"diff --git a/{path} b/{path}\ndeleted file mode 100644\n"
            f"index 1234567..0000000\n--- a/{path}\n+++ /dev/null\n"
            f"@@ -1,{len(lines)} +0,0 @@\n"
            + "".join(f"-{line}\n" for line in lines))


def secret_change(old_value, new_value, path=SECRET_PATH):
    """git's diff of the Secret's `ca.key` changed, and the blobs at either
    end — the hunk's context, as git's would, reaches neither the kind line
    nor the name."""
    old = SECRET_TEXT.replace("S3CRETKEYVALUE", old_value)
    new = SECRET_TEXT.replace("S3CRETKEYVALUE", new_value)
    diff = (f"diff --git a/{path} b/{path}\nindex 1111111..2222222 100644\n"
            f"--- a/{path}\n+++ b/{path}\n@@ -4,5 +4,5 @@ kind: Secret\n"
            "   name: ca-key\n type: Opaque\n data:\n"
            f"-  ca.key: {old_value}\n+  ca.key: {new_value}\n"
            "   password: aHVudGVyMg==\n")
    return diff, old, new


def assert_no_secret_on_disk(slice_dir):
    """No file the run wrote — state, log, bail, report, diffs — holds a
    value."""
    for path in slice_dir.rglob("*"):
        if path.is_file():
            text = path.read_text(errors="replace")
            assert not any(v in text for v in SECRET_VALUES), path


LEDGER_SUMMARY = "1 file changed, 1 insertion(+), 1 deletion(-)"


def one_line_diff(name):
    return f"diff --git a/{name} b/{name}\n@@ -1 +1 @@\n-x\n+y"


SHA_D = "d4" + "5e" * 19

OWN = OWN_COMMITS_HEADER


def own_commits(repo, *blocks):
    """The section closing a doc diff file, a block per (sha, who, stat,
    diff) — each sha's parent its first two hex digits repeated."""
    return f"{repo} — {OWN}\n\n" + "\n".join(
        f"commit {sha[:12]}, made by {who}: git diff {sha[:2] * 6}.."
        f"{sha[:12]}\n\n{stat}\n\n{diff}\n" for sha, who, stat, diff in blocks)


OWN_LINE = flat(REVIEW_OWN_COMMITS)
UNREAD = "no slice review read these commits"


def unread_lines(slice_dir):
    return [line.partition("] ")[2] for line in
            (slice_dir / "log.txt").read_text().splitlines()
            if UNREAD in line]
