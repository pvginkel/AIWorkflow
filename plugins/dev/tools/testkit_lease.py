"""A project with a lease on its stage whose origin moves, over real git: the slice, the loop that
notes what each sweep ran on, and a loop at Acceptance's door. Stdlib only.
"""

from pathlib import Path

from testkit_driver import PROJECT
from testkit_git import sh
from testkit_loop import FetchingLoop
from testkit_phase import real_code_slice
from testkit_slice import rc


def leased_slice(tmp, config=None):
    """`real_code_slice` for a project with a lease, `test_phase` and
    `take_origin` on, or with `config`, and no doc phase: a run ends at its
    Acceptance, which pushes."""
    slice_dir, repo, other = real_code_slice(tmp, push=True)
    (repo / ".aiworkflowrc").write_text(
        rc(doc=False, devlock=True, take_origin=True) if config is None
        else config)
    sh(repo, "commit", "-qam", "a lease and a test phase")
    sh(repo, "push", "-q", "origin", "main")
    sh(other, "pull", "-q")
    (Path(tmp) / "specs" / "scripts").mkdir()
    return slice_dir, repo, other


class LeasedLoop(FetchingLoop):
    """FetchingLoop that notes, per sweep, the head it ran on and whether the
    lease was held; `in_sweep` has a call to make inside sweep `n`."""

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.swept = []       # (sweep, the code repo's head, lease held)
        self.in_sweep = {}
        self.fetched = []     # whether the lease was held, per fetch

    def _fetch_origin(self, root):
        self.fetched.append(self.devlock.held)
        super()._fetch_origin(root)

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        n = self.state["sweep_runs"]
        if verb == "lint":
            self.swept.append((n, sh(root, "rev-parse", "HEAD"),
                               self.devlock.held))
            if n in self.in_sweep:
                self.in_sweep[n]()
        return super()._run_sweep_cmd(root, component, verb, out_dir,
                                      component_dir)


def origin_loop(slice_dir, repo, *more, loop=FetchingLoop):
    """A loop at Acceptance's door over the code repo, and the repos in
    `more`: their bases on record, nothing else run."""
    r = loop(slice_dir, [], repo_root=repo)
    r.project_dirs = {PROJECT: repo}
    r.state = {"phases": {}, "bases": {str(root): "main"
                                       for root in (repo, *more)}}
    return r
