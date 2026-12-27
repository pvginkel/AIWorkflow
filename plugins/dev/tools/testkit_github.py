"""A GitHub Target's clone, faked onto a checkout beside the slice's repos. Stdlib only.
"""

from pathlib import Path

import github_target
from testkit_driver import patched


def fake_clone(tmp, manifest=True):
    """(the clone, the `ensure_clone` calls as (target, owned), the patch)
    — a GitHub Target resolving to a checkout under a tmp scratch root."""
    scratch = Path(tmp) / "scratch"
    clone = scratch / "Widget"
    (clone / ".git").mkdir(parents=True)
    if manifest:
        (clone / ".kubecoder").mkdir()
        (clone / ".kubecoder" / "project.yaml").write_text("projects: []\n")
    calls = []

    def ensure(target, *, owned=False):
        calls.append((target, owned))
        return clone

    return clone, calls, patched(github_target, SCRATCH_ROOT=scratch,
                                 ensure_clone=ensure)
