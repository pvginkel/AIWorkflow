"""A phase gated over a project whose test command lists the tests that go red, and runs a
list of them or a selection: the loops that script such a suite, the measurement of a red, and
what the test-fixer on one of the full test run's is told. Stdlib only.
"""

import os
from pathlib import Path

import failed_tests
import kc_environment
from testkit_driver import PROJECT, patched
from testkit_gate import TREE, KcExitLoop, tree_is
from testkit_loop import TAIL, V, run_to_exit
from testkit_script import DONE, FIXER_FIXES
from testkit_slice import T_SORT, flat, landed_in, load_state, make_slice, rc


class ListingLoop(KcExitLoop):
    """KcExitLoop over a project whose `kc project test` reads the driver's
    two variables. `suites` holds each command's runs in order, by (component
    — None for the bare command — and where it ran): `gate`, the whole suite
    on the tree, `tree` and `base`, a list alone there, `whole base`, the
    whole suite on the merge base. A step is (exit code, the tests it lists —
    None: no file), or a callable returning one; green with an empty list
    once spent. `test_runs` is every one of them: (component, where, the
    tests it was given)."""

    def __init__(self, slice_dir, script, suites=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.suites = {key: list(steps)
                       for key, steps in (suites or {}).items()}
        self.test_runs = []
        self.envs = []   # (argv, the variables it ran with)
        # this suite may itself be a gate's, run with one of them set
        self.outside = self._outside()

    @staticmethod
    def _outside():
        return [os.environ.get(name) for name in (failed_tests.FAILED_TESTS_ENV,
                                                  failed_tests.RERUN_TESTS_ENV)]

    def _runs(self, where, argv, cwd, log_file, env):
        self.envs.append((list(argv), env))
        assert self._outside() == self.outside
        if argv[:3] != ["kc", "project", "test"]:
            assert not env, f"{argv} was given {env}"
            return None
        if self._sweeping:
            assert list(env or ()) == [failed_tests.FAILED_TESTS_ENV], env
            return None
        env = env or {}
        given = env.get(failed_tests.RERUN_TESTS_ENV)
        listed = env.get(failed_tests.FAILED_TESTS_ENV)
        where = {("tree", True): "tree", ("tree", False): "gate",
                 ("base", True): "base", ("base", False): "whole base",
                 }[where, bool(given)]
        component = argv[4] if len(argv) > 3 else None
        self.test_runs.append(
            (component, where, Path(given).read_text().split("\n")[:-1]
             if given else None))
        # a list an earlier run left is never there when a run begins
        assert not listed or not Path(listed).exists()
        steps = self.suites.get((component, where)) or []
        step = steps.pop(0) if steps else (0, [])
        rc_, names = step() if callable(step) else step
        if names is not None and listed:
            Path(listed).write_text("".join(f"{n}\n" for n in names))
        log_file.write(f"{' '.join(argv)} ({where}): exit {rc_}\n")
        return rc_

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = self._runs("tree", argv, cwd, log_file, env)
        return (super()._gate_exec(argv, cwd, log_file, env) if rc_ is None
                else rc_)

    def _base_exec(self, argv, cwd, log_file, env=None):
        assert (Path(cwd) / ".git").is_file(), "not in a worktree"
        self.base_runs.append((list(argv), Path(cwd)))
        rc_ = self._runs("base", argv, cwd, log_file, env)
        return (super()._base_exec(argv, cwd, log_file, env) if rc_ is None
                else rc_)


def listing_run(tmp, script, touched=(), target=PROJECT, components=None,
                setup=None, tree=TREE, config=None, loop=ListingLoop, **kw):
    """One phase gated by the driver's own gate over a ListingLoop."""
    slice_dir, repo = make_slice(tmp, phases=[("1", "First phase", target)],
                                 config=config)
    r = loop(slice_dir, script, repo_root=repo, **kw)
    r.fake_git.diff_files = "\n".join(touched)
    if setup is not None:
        setup(r)
    with patched(kc_environment, **(
            {"load_project_dirs": components} if components else {})), \
            tree_is(tree):
        code = run_to_exit(r)
    return slice_dir, r, code


def one_suite(gate, tree=(), base=(), whole_base=(), component=PROJECT):
    return {(component, "gate"): list(gate), (component, "tree"): list(tree),
            (component, "base"): list(base),
            (component, "whole base"): list(whole_base)}


def measurement(slice_dir):
    [m] = load_state(slice_dir)["phases"]["1"]["measurements"]
    return m


FIXED = [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL]

SELECTING_RC = rc() + "\n[phase_gate]\nselection = true\n"
SELECTION_ENVS = (failed_tests.CHANGED_FILES_ENV, failed_tests.NAMED_TESTS_ENV)


class SelectingLoop(ListingLoop):
    """ListingLoop whose sweep's suites are scripted too, under (component,
    "sweep") and, for the red one's re-run, (component, "sweep alone"), its
    failing tests alone, (component, "sweep base"), those on the commit
    before the slice, and (component, "sweep again"), the whole suite; and
    which reads the selection's variables. `selections` is every `kc project
    test` in order: (component, where, the paths and the names its two files
    held as it ran — None where it was given neither). `kc_envs` is every kc
    command with the variables it ran with, the gate's and the sweep's, and
    `swept_envs` the sweep's tests: (its repo's name, component, them).
    `swept_lists` is every list the sweep ran alone: (component, where, the
    tests it was given)."""

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.selections = []
        self.kc_envs = []
        self.swept_envs = []
        self.swept_lists = []

    def _runs(self, where, argv, cwd, log_file, env):
        self.kc_envs.append((list(argv), env))
        if argv[2] != "test":
            return super()._runs(where, argv, cwd, log_file, env)
        given = dict(env or {})
        files = [given.pop(name, None) for name in SELECTION_ENVS]
        assert (files[0] is None) == (files[1] is None)
        assert files[0] is None or failed_tests.RERUN_TESTS_ENV not in given
        component = argv[4] if len(argv) > 3 else None
        if self._sweeping:
            alone = given.get(failed_tests.RERUN_TESTS_ENV)
            where = ("sweep base" if where == "base" else
                     "sweep alone" if alone else
                     "sweep again" if log_file.name.endswith("_rerun.log")
                     else "sweep")
            assert bool(alone) is (where in ("sweep base", "sweep alone"))
            assert given
            self.swept_envs.append((Path(cwd).name, component, env))
            if alone:
                self.swept_lists.append((
                    component, where, Path(alone).read_text().split("\n")[:-1]))
            listed = given.get(failed_tests.FAILED_TESTS_ENV)
            assert not listed or not Path(listed).exists()
            steps = self.suites.get((component, where)) or []
            step = steps.pop(0) if steps else (0, [])
            rc_, names = step() if callable(step) else step
            if listed and names is not None:
                Path(listed).write_text("".join(f"{n}\n" for n in names))
            log_file.write(f"{' '.join(argv)} ({where}): exit {rc_}\n")
        else:
            rc_ = super()._runs(where, argv, cwd, log_file, given)
            where = self.test_runs[-1][1]
        self.selections.append((component, where, None if files[0] is None else
                                tuple(Path(f).read_text().split("\n")[:-1]
                                      for f in files)))
        return rc_

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = self._runs("tree", argv, cwd, log_file, env)
        return (KcExitLoop._gate_exec(self, argv, cwd, log_file, env)
                if rc_ is None else rc_)


def selecting_run(tmp, script, touched=("app.py",), config=SELECTING_RC, **kw):
    return listing_run(tmp, script, touched, config=config,
                       loop=SelectingLoop, **kw)


def names_tests(*tests, then=None):
    """A code-writer round that named `tests` in its verdict; `then` is its
    effect."""
    return ("code-writer", {**DONE, "tests": list(tests)},
            *([then] if then else []))


class Printing:
    """A ListingLoop whose test commands print too: `prints` holds the text of
    each command's runs in order, keyed as `suites` is."""

    def __init__(self, slice_dir, script, prints=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.prints = {key: list(texts)
                       for key, texts in (prints or {}).items()}

    def _runs(self, where, argv, cwd, log_file, env):
        rc_ = super()._runs(where, argv, cwd, log_file, env)
        if rc_ is not None and self.test_runs and (
                texts := self.prints.get(self.test_runs[-1][:2])):
            log_file.write(texts.pop(0))
        return rc_


class PrintingLoop(Printing, ListingLoop):
    pass


SWEEP_RED = {(PROJECT, "sweep"): [(1, [T_SORT])],
             (PROJECT, "sweep alone"): [(1, [T_SORT])]}
# its re-run's mark, once the commit before the slice placed it
SWEEP_RED_MARK = ("reproduced, the failing tests alone: 1 of 1 red again; 1 "
                  "the slice's")


def suite_steps(sweep, alone=(), base=(), again=(), component=PROJECT):
    """SelectingLoop's `suites` for one suite of the sweep."""
    return {(component, "sweep"): [sweep], (component, "sweep alone"): [*alone],
            (component, "sweep base"): [*base],
            (component, "sweep again"): [*again]}


def told_of_a_sweep_row(tmp, row):
    """What the test-fixer on sweep row `row` is told, flat, and the repo."""
    slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
    row = {"repo": str(repo), "component": PROJECT, "verb": "test",
           "outcome": "red", "log": "/s/t.log", **row}
    r = SelectingLoop(slice_dir, [], repo_root=repo)
    r.state = {"phases": {"1": {"status": "merged", "target": PROJECT,
                                **landed_in(repo, "base123", "abc123")}}}
    return flat(r._sweep_fixer_prompt(row, "main", None, [T_SORT], 1,
                                      Path(tmp) / "v.json")), repo
