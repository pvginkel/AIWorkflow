"""A text that a commit of the slice's has and origin must never get: the review's finding on it,
and what the doc phase would be handed. Stdlib only.
"""

from testkit_driver import PROJECT
from testkit_git import sh

PRIVATE = "what the invented customer wrote"
LEAK = {"id": "F1", "target": PROJECT, "severity": "Blocker",
        "impact": "blocking", "category": "functional",
        "anchor": "contradiction", "summary": "notes.md quotes a private chat"}

ASKS = ("code-writer", {"outcome": "question", "summary": "Which one?"})


def write(repo, path, text):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    sh(repo, "add", path)


def handed(d, loop):
    """Every file the doc phase would write from, as text."""
    ds = {"run": 1, "phases": list(loop.state["phases"]), "rounds": 0,
          "commits": [], "earlier": []}
    loop._write_doc_diffs(ds)
    return "".join(path.read_text()
                   for path in (d.slice_dir / "doc_phase").glob("*.diff"))
