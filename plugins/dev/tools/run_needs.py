#!/usr/bin/env python3
"""What a run needs before its first dispatch: the actions owed before it, done; the tool
containers and the services its repos ask for, running in the pod; and `kc project setup` in
each of its repos. The checks of the tools and of the services are the plan loop's too.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from collections.abc import Iterable, Sequence
from pathlib import Path

import kc_environment
from close_out_edits import strike_entry
from close_out_store import ReportError
from gate_commands import GATE_OUTCOME_LABELS, ResolvedTarget, kc_outcome
from kc_environment import (
    ENV_CONFIG_REL,
    MANIFEST_REL,
    RUN_RELAUNCH,
    SETUP_TIMEOUT,
    config_services,
    missing_services,
    missing_services_details,
    missing_tools,
    missing_tools_details,
)
from loop_basics import _read_json, _read_text
from loop_errors import Bailout
from plan_phases import parse_plan
from plan_rulings import Ruling
from run_questions import _prerun_ask, prerun_status
from run_rulings import RunRulings


def tools_waived(root: Path,
                 rulings: list[tuple[Ruling, ResolvedTarget]]) -> bool:
    """Whether plan.md's `## Driver rulings` waive every sweep verb for all
    of the repo at `root` — a gate ruling (test) and accept rulings for lint
    and for build covering each component kc lists, a repo-level ruling
    counting for every component. Then nothing the run must pass needs the
    repo's tools. The repo is the unit, not the component: the scan reads a
    manifest file, not a component's statements, and the full test run
    runs every component of a repo the run touched anyway. A repo kc cannot
    list is held to its tools."""
    if RunRulings._covering(rulings, root, None) is None:
        return False
    try:
        components = kc_environment.load_project_dirs(Path(root))
    except Bailout:
        return False

    def covered(kind: str, verb: str, component: str) -> bool:
        of_kind = [(r, t) for r, t in rulings
                   if r.kind == kind and r.verb == verb]
        return RunRulings._covering(of_kind, root, component) is not None

    return all(covered("gate", "test", c) and covered("accept", "lint", c)
               and covered("accept", "build", c) for c in components)


def tools_check(roots: Sequence[Path],
                rulings: list[tuple[Ruling, ResolvedTarget]],
                host_root: Path, log, relaunch: str = RUN_RELAUNCH
                ) -> str | None:
    """The missing-tools message for `roots` (a bail's `details`), None
    when the pod runs every tool their manifests call — or when it cannot
    say which it runs (logged as a warning, and the check passes). A repo
    the rulings waive whole (`tools_waived`) is not held to its tools."""
    seen: set[Path] = set()
    held = []
    for root in roots:
        key = Path(root).resolve()
        if key not in seen and (key / MANIFEST_REL).is_file():
            seen.add(key)
            held.append(key)
    if not held:
        return None
    try:
        running = kc_environment.running_tools()
    except ValueError as e:
        log(f"warning: tool check skipped — {e}")
        return None
    held = [root for root in held
            if not (missing_tools([root], host_root, running)
                    and tools_waived(root, rulings))]
    missing = missing_tools(held, host_root, running)
    return (missing_tools_details(missing, host_root, relaunch)
            if missing else None)


def services_check(roots: Sequence[Path],
                   rulings: list[tuple[Ruling, ResolvedTarget]],
                   host_root: Path, log, relaunch: str = RUN_RELAUNCH
                   ) -> str | None:
    """The missing-services message for the host when it is among `roots`
    (a bail's `details`), None when the pod runs every service the host's
    environment config declares — or when it cannot say which it runs
    (logged as a warning, and the check passes). Only the host is held
    (AIWF-75, AIWF-131): its config is the pod's, while another Target
    repo's declares services for that repo's own workspace, and nothing in
    it says which its gates use — KubeCoder slice 244 stopped in planning
    over Ansible's terraform-backend-git for a phase editing one sentence of
    Ansible's docs, whose gates never touch it, and PilotProjects'
    pilot-sync, which its gate never uses, put a warning in every start's
    log. Such a repo's services are not read here: they are named to the
    fix round of a gate gone red there (`RunLoop._unrun_services_hint`).
    kc is asked only when the host's config declares a service and the
    rulings do not waive the host whole (`tools_waived`: no gate it must
    pass runs its suites)."""
    host = Path(host_root).resolve()
    if (host not in {Path(root).resolve() for root in roots}
            or not config_services(_read_text(host / ENV_CONFIG_REL))
            or tools_waived(host, rulings)):
        return None
    try:
        running = kc_environment.running_services()
    except ValueError as e:
        log(f"warning: service check skipped — {e}")
        return None
    missing = missing_services([host], host_root, running)
    return (missing_services_details(missing, host_root, relaunch)
            if missing else None)


class RunNeeds:
    """`RunLoop`'s checks at its start, and its repos' setup."""

    def _tool_roots(self) -> list[Path]:
        """The repos whose tools the run needs: each pending phase's Target
        repo, resolved as `_plan_targets` resolves it (a target a phase
        still has to create, or one that does not resolve — a plan problem
        `_load_plan` reports — is skipped), plus the code repos of the run's
        `bases`, which the full test run covers (a resume's are on disk).
        A dry run holds no state of its own and reads the run's."""
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            phases = []
        roots: list[Path] = []
        for index, phase in enumerate(phases):
            if phase.done or not phase.target:
                continue
            try:
                root = self._pending_root(phases, index)
            except ValueError:
                continue
            if root is not None:
                roots.append(root)
        state = self.state or _read_json(self.state_path)
        bases = state.get("bases") if isinstance(state, dict) else None
        roots.extend(Path(key) for key in sorted(bases or {})
                     if not self._is_spec_root(Path(key)))
        return roots

    def _assert_prerun(self) -> None:
        """The actions the run needs before it starts (AIWF-88,
        `prerun_status`), before any dispatch, fresh and resumed alike: one
        whose checks all hold is struck by the driver, which says so; any
        still open bails `prerun_action`, an operator question whose
        document is an `action` per open one. Once every one is met, their
        ids are kept in `prerun_held` and never evaluated again — the checks
        gate the start, and the run that started owns what it found."""
        held = self.state.setdefault("prerun_held", [])
        status = prerun_status(self.slice_dir, self.repo_root, self.spec_root,
                               skip=held)
        for action in status:
            if not (action["met"] and action["results"] and not action["struck"]):
                continue
            checked = "; ".join(check for check, _, _ in action["results"])
            try:
                strike_entry(self.slice_dir, action["id"],
                             f"its checks hold: {checked}", by="the run loop")
                self.log(f"pre-run {action['id']} struck: its checks hold "
                         f"({checked})")
            except ReportError as e:
                self.log(f"pre-run {action['id']} met but not struck ({e})")
        open_ = [a for a in status if not a["met"]]
        if open_:
            lines = []
            for a in open_:
                why = "; ".join(f"`{c}` — {w}" for c, ok, w in a["results"] if not ok) \
                    or "no check shows it done, and nobody struck it"
                lines.append(f"- {a['id']} — {a['headline']}: {why}")
            raise Bailout(
                "prerun_action", question=True,
                details=f"{len(open_)} action(s) owed before this run are not "
                        "done:\n" + "\n".join(lines),
                asks=[_prerun_ask(a) for a in open_])
        held.extend(a["id"] for a in status)
        self._save_state()

    def _missing_tools(self) -> str | None:
        """The missing-tools message for this run's repos (`tools_check`),
        None when the pod runs every tool they call."""
        return tools_check(self._tool_roots(), self._current_rulings(),
                           self.repo_root, self.log)

    def _assert_tools(self) -> None:
        """Bail `missing_tools` (an operator question) while a repo the run
        needs calls a tool container this pod does not run. Asked here, not
        met at the gate: a code-writer handed a gate that cannot run spends
        its session finding that out, and the fix restarts the
        environment."""
        details = self._missing_tools()
        if details:
            raise Bailout("missing_tools", question=True, details=details)

    def _missing_services(self) -> str | None:
        """The missing-services message for this run's repos
        (`services_check`, over `_tool_roots`: the host alone is held), None
        when the pod runs every service the host's environment config
        declares."""
        return services_check(self._tool_roots(), self._current_rulings(),
                              self.repo_root, self.log)

    def _assert_services(self) -> None:
        """Bail `missing_services` (an operator question) while the host
        repo the run needs declares a service this pod does not run —
        `_assert_tools`' reason, for a suite that reaches postgres on
        localhost instead of a sidecar through cexec. Another repo's are
        named to the fix round of a gate gone red there
        (`_unrun_services_hint`)."""
        details = self._missing_services()
        if details:
            raise Bailout("missing_services", question=True, details=details)

    def _setup_targets(self) -> None:
        """`kc project setup` once in each repo the run needs
        (`_tool_roots`) that carries a kc manifest, before the first
        dispatch — fresh and resumed alike. A gate that fails on install
        state rather than the change sends an executor into fix rounds on
        code that is fine: Architecture slice 034 P11 met `No module named
        'click'` (a sibling Target never set up), KubeCoder slice 238 P1 `No
        module named 'croniter'` (a venv behind its lockfile), and `kc
        project setup` fixed both in about a minute. A red or timed-out
        setup warns and the run goes on — the phase gate decides; exit 3 is
        a repo that defines no setup. SETUP_TIMEOUT bounds a hung setup to
        15 minutes per repo."""
        self._setup_repos(self._tool_roots())

    def _setup_repos(self, roots: Iterable[Path]) -> None:
        """`kc project setup` in each of `roots` with a kc manifest, once
        (`_setup_targets`), and once a tree: a repo this driver last set up on
        the tree that is checked out there now is passed over, whatever that
        setup came to. So whoever is about to have a session or a gate work in
        a repo can ask, with no word on what moved there."""
        seen: set[Path] = set()
        argv = ["kc", "project", "setup"]
        for root in [Path(r).resolve() for r in roots]:
            if root in seen or not (root / MANIFEST_REL).is_file():
                continue
            seen.add(root)
            tree = self._tree_now(root)
            if tree is not None and self._set_up.get(root) == tree:
                continue
            self._set_up[root] = tree
            log_path = self.slice_dir / "setup" / f"{root.name}.log"
            goes_on = "the run goes on; the gate decides"
            t0 = time.monotonic()
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with open(log_path, "w") as log_file:
                    returncode = self._setup_exec(argv, root, log_file)
            except subprocess.TimeoutExpired:
                self.log(f"warning: [setup] {root.name} timed out after "
                         f"{SETUP_TIMEOUT}s (output in {log_path}) — "
                         f"{goes_on}")
                continue
            except OSError as e:
                self.log(f"warning: [setup] {root.name}: `{' '.join(argv)}` "
                         f"could not run ({e}) — {goes_on}")
                continue
            duration_s = int(time.monotonic() - t0)
            outcome = kc_outcome(returncode)
            if outcome == "red":
                self.log(f"warning: [setup] {root.name} → RED (exit "
                         f"{returncode}, {duration_s}s, output in "
                         f"{log_path}) — {goes_on}")
                continue
            self.log(f"[setup] {root.name} → {GATE_OUTCOME_LABELS[outcome]} "
                     f"({duration_s}s)"
                     + (" — the repo defines no setup"
                        if outcome == "nothing_ran" else ""))

    def _setup_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """One `kc project setup`'s exit code, its output into `log_file` —
        the subprocess seam of `_setup_targets`, isolated for tests."""
        return subprocess.run(
            argv, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            timeout=SETUP_TIMEOUT).returncode
