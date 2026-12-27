"""A spec repo with an origin to push to, and what either is moved by. Stdlib only.
"""

import subprocess
from pathlib import Path

from testkit_git import sh


def spec_with_origin(tmp, spec=None):
    """A bare origin, and the spec repo (`spec`, made if absent) holding what
    is there in one commit, its main tracking origin/main: (spec, origin)."""
    tmp = Path(tmp)
    origin = tmp / "origin.git"
    sh(tmp, "init", "-q", "--bare", "-b", "main", str(origin))
    spec = Path(spec) if spec is not None else tmp / "spec"
    spec.mkdir(parents=True, exist_ok=True)
    (spec / "README.md").write_text("spec\n")
    sh(spec, "init", "-q", "-b", "main")
    sh(spec, "add", "-A")
    sh(spec, "commit", "-qm", "init")
    sh(spec, "remote", "add", "origin", str(origin))
    sh(spec, "push", "-q", "-u", "origin", "main")
    return spec, origin


def spec_note(spec, name="note.md"):
    """A commit of the spec repo's own, as a loop's or a session's; its sha."""
    (Path(spec) / name).write_text(f"{name}\n")
    sh(spec, "add", "--", name)
    sh(spec, "commit", "-qm", f"add {name}")
    return sh(spec, "rev-parse", "HEAD")


def origin_main(origin):
    return sh(origin, "rev-parse", "refs/heads/main")


def diverge(tmp, origin):
    """Another session's commit pushed to origin's main, which the spec repo
    has not fetched."""
    other = Path(tmp) / "other"
    sh(tmp, "clone", "-q", str(origin), str(other))
    (other / "theirs.md").write_text("theirs\n")
    sh(other, "add", "-A")
    sh(other, "commit", "-qm", "theirs")
    sh(other, "push", "-q", "origin", "main")


SPEC_KEYS = {"tip", "ahead", "environment", "since", "error"}


def on_a_hand_branch(spec):
    """The spec tree left on a hand checkout: `hand`, tracking origin's main
    as a careless `--set-upstream-to` would, with a commit of its own; that
    commit's sha."""
    sh(spec, "checkout", "-q", "-b", "hand")
    sh(spec, "branch", "-q", "--set-upstream-to=origin/main", "hand")
    return spec_note(spec, "hand.md")


def in_origin(origin, sha):
    return subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"],
                          cwd=origin, capture_output=True).returncode == 0
