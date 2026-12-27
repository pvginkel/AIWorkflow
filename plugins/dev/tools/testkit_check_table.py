"""A project whose checks change under a slice, and what the operator is asked and
told of it. Stdlib only.
"""

import copy
import json
import re
from pathlib import Path

import delivery_rounds
from testkit_delivery import SCAN, SCANNED, conf
from testkit_driver import PROJECT
from testkit_git import local_commit, sh

LICENCES = "licences"
TWO = SCANNED.replace(f'["{SCAN}"]', f'["{SCAN}", "{LICENCES}"]')
BARE = conf()

HOLD = "## Push holds\n\n- app — waits for a word"
WAITING = ".git/aiworkflow-checks.json"


def checks(loop):
    """The project's checks the loop ran, in order."""
    return [step for step in loop.did
            if step.split()[0] in (SCAN, LICENCES)]


def edits(root, config, subject="the table, edited"):
    """The project's file as `config`, committed on the base of `root`."""
    (root / ".aiworkflowrc").write_text(config)
    sh(root, "commit", "-qam", subject)
    return sh(root, "rev-parse", "HEAD")


def lands(d, pid, root, base):
    """What `root` has since `base` is phase `pid`'s."""
    d.r.state["phases"][pid] = {
        "status": "merged", "target": PROJECT,
        "landed": {"root": str(root), "base": base, "head": d.head(root)}}
    d.r._save_state()


def beside(d):
    """Another slice in the clones of `d`, with a record of its own and nothing
    made yet."""
    two = copy.copy(d)
    two.slice_dir = d.slice_dir.with_name("075_another_slice")
    two.slice_dir.mkdir()
    for name in ("plan.md", "verification.json"):
        (two.slice_dir / name).write_text((d.slice_dir / name).read_text())
    two.r = two.loop()
    two.r.state = {**copy.deepcopy(d.r.state), "slice": two.slice_dir.name,
                   "phases": {}}
    two.r._owned = two.r._owns_state = True
    two.r._ensure_report()
    return two


def makes(d, pid, root, path="src/another.py"):
    """Phase `pid`'s one commit in `root`, landed there."""
    was = d.head(root)
    local_commit(root, path)
    lands(d, pid, root, was)


def delivers(d):
    """Delivery to its end, and the slice over: the checks it ran."""
    assert d.deliver() is False
    delivery_rounds.tested(d.r)
    d.r.devlock.release(lambda *_: None)
    return checks(d.r)


def document(d):
    return Path(json.loads((d.slice_dir / "bailout.json").read_text())
                ["document"])


def answers(path, label, by="ada", at="2026-12-24T09:00:00Z"):
    """The one ask of the document at `path` answered, as Pilot writes it."""
    text = path.read_text()
    [block] = re.findall(r"^```decision id=\S+\n.*?^```$", text, re.M | re.S)
    lines = [f"answer: {label}", *([f"by: {by}"] if by else []), f"at: {at}"]
    path.write_text(text.replace(block, "\n".join(
        [block.removesuffix("```").rstrip("\n"), *lines, "```"])))
