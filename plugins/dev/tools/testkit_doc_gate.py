"""A gate after the full test run whose tests run over a selection: the loop that scripts it over
real git, one run of it, and one measured where it goes red. And such a gate whose container is
lost. Stdlib only.
"""

import contextlib
from pathlib import Path

import kc_environment
import loop_git
from testkit_driver import RunLoop, patched
from testkit_environment import LOST_LINE
from testkit_gate import split_components
from testkit_git import sh
from testkit_loop import RealGitLoop
from testkit_measured import SelectingLoop
from testkit_slice import DOC_SELECTING_RC
from testkit_sweep import tail_repo

FRONT, BACK = (f"kc project test --project {c}" for c in ("frontend",
                                                          "backend"))


class DocSelectingLoop(SelectingLoop, RealGitLoop):
    """SelectingLoop over real git whose gates after the full test run are the
    driver's own: their `kc project test` is `suites`' (component, "gate"), as
    a phase gate's is, and their lint and build are green but for the ones
    `reds` names, as `<component> <verb>`. `doc_runs` is every command it ran,
    in order: (that name, what the seam was given beside the command and its
    log). The measurement runs in the repo itself (`tree`) and in a worktree
    (`base`, `whole base`); `checkouts` is, for each run there, the tree of its
    HEAD and what git finds changed in it."""

    _run_doc_gate = RunLoop._run_doc_gate

    def __init__(self, slice_dir, script, reds=(), **kw):
        super().__init__(slice_dir, script, **kw)
        self.reds = set(reds)
        self.doc_runs = []
        self.checkouts = []

    def _doc_gate_exec(self, argv, log_file, *given):
        name = f"{argv[4]} {argv[2]}"
        self.doc_runs.append((name, given))
        if argv[2] != "test":
            return 1 if name in self.reds else 0
        return self._runs("tree", argv, self.repo_root, log_file,
                          *(given or (None,)))

    def _base_exec(self, argv, cwd, log_file, env=None):
        if Path(cwd).resolve() == self.repo_root.resolve():
            return self._runs("tree", argv, cwd, log_file, env)
        self.checkouts.append((sh(cwd, "rev-parse", "HEAD^{tree}"),
                               sh(cwd, "status", "--porcelain")))
        return super()._base_exec(argv, cwd, log_file, env)


def selecting_tail(tmp, config=DOC_SELECTING_RC, **kw):
    """tail_repo over a DocSelectingLoop, swept: (the loop, the repo), what
    the sweep ran forgotten."""
    r, repo = tail_repo(tmp, config=config, loop=DocSelectingLoop, **kw)
    r.selections.clear()
    return r, repo


def gate_record(r):
    """The record of the gate's caller, in the loop's own state, so that
    every save writes it."""
    ds = r.state["wrap_up"] = {"gate_runs": 0}
    return ds


@contextlib.contextmanager
def in_the_split(r):
    with patched(kc_environment, load_project_dirs=split_components), \
            patched(loop_git, WORKTREE_ROOT=r.worktree_root):
        yield


def doc_gate(r, ds):
    """One run of a gate after the full test run, over what a red run before it
    went by too: (green, the commands it ran)."""
    before = len(r.doc_runs)
    with in_the_split(r):
        green, _ = r._run_doc_gate(ds, **r._red_doc_selection(ds))
    return green, [name for name, _ in r.doc_runs[before:]]


def doc_measured(r, ds):
    """One run of a gate after the full test run and, on a red, its
    measurement, an older one entered in the report: (green, the measurement,
    None for a red that has none)."""
    with in_the_split(r):
        green, log_path = r._run_doc_gate(ds, **r._red_doc_selection(ds))
        m = None if green else r._measure_doc_red(ds, log_path)
        if m is not None and m["older"]:
            r._report_older_doc_red(m)
    return green, m


def log_of(r):
    return (r.slice_dir / "log.txt").read_text()


def suite_greens(r):
    """The suites' greens a later gate can take: [(component, run)]."""
    return [(g["component"], g["run"]) for g in r.state["gate_greens"]
            if g["verb"] == "test"]


OF_BOTH = ["backend/api.py", "frontend/App.tsx"]


def lost_on_test(argv, log_file):
    """A gate run after the full test run whose `kc project test` loses the
    modern-app tool container; lint and build green."""
    if argv[2] != "test":
        return 0
    log_file.write("> vitest run\n" + LOST_LINE)
    return 1
