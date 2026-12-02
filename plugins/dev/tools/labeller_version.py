"""The labeller's own version (docs/labeller.md § Running it), semver.

Pilot relabels a conversation whole only when the labeller's major differs from
the one it was labelled under; a minor or a patch keeps its labels, and so does
every release of the plugin that leaves the labeller alone. The labeller's own
version-keyed state (the checkpoint, the run records' blob, the file rules'
digest) follows the same rule. `test_labeller_version.py` fails a change to the
labeller's code released without a bump here.

Read it at call time as `labeller_version.VERSION`, never imported by name, so
that a test can patch it.
"""

VERSION = "1.0.2"


def major(version: str) -> str:
    """The leading dot-separated field: "1.2.3" -> "1"."""
    return str(version).split(".", 1)[0]
