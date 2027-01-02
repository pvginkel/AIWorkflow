#!/usr/bin/env python3
"""The project's commands as Delivery runs them: what each has in its environment, how a `follow`
says that the push ended, the driver's cap, and the end of one that a killed driver left running.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

import time
from collections.abc import Callable
from pathlib import Path

import project_command
from project_command import DIR_ENV

# What a delivery command's environment holds beside the driver's own
# (docs/project-contract.md § Delivery), and DIR_ENV. A `follow` command gets
# the file for a red build's failing tests too, under the name every gate's test
# command has it by, and one for its failed stages (`RunLoop._build_lists`).
PROJECT_ENV = "DEV_PROJECT_ROOT"
REPO_ENV = "DEV_PUSH_REPO"
BRANCH_ENV = "DEV_PUSH_BRANCH"
COMMIT_ENV = "DEV_PUSH_COMMIT"
RANGE_ENV = "DEV_PUSH_RANGE"

# A `follow` command's exits; any other says that it could not tell.
DELIVERED, BUILD_RED, ROLLOUT_FAILED = 0, 1, 2
FOLLOW_SAID = {DELIVERED: "delivered", BUILD_RED: "the build is red",
               ROLLOUT_FAILED: "the rollout failed"}

# The driver's own cap on one command, past which it is ended. The project's
# command has deadlines of its own, the build's and the roll's. This one is for
# a command that hangs.
COMMAND_TIMEOUT = 3 * 3600
# How often a `follow` is looked at for Pilot's halt while it runs.
POLL_S = 15


def _command(loop, rnd: dict, root: Path, base: str, ends: tuple, what: str,
             cmd: str, halts: bool = False, lists: bool = False,
             on: dict | None = None) -> dict:
    """One of the project's commands run on `root`'s push: {cmd, exit, log,
    dir}, `exit` None for one ended at COMMAND_TIMEOUT. Its output is
    `delivery/r<N>/<Repo>_<what>.log` in the slice folder, a second run's
    `…_2.log`, and the folder of that name is the command's own. Given
    `lists`, it has the files for what a red build is red on as well. Given
    `halts`, Pilot's halt ends it: a `follow` only reads, and can be started
    again. Given `on`, the row of the push it makes, it is on record there as
    `cut` while it runs: a stop leaves its log and its files named."""
    where = loop.slice_dir / "delivery" / f"r{rnd['round']}"
    where.mkdir(parents=True, exist_ok=True)
    n, name = 1, f"{root.name}_{what}"
    while (where / f"{name}.log").exists():
        n += 1
        name = f"{root.name}_{what}_{n}"
    log_path, own = where / f"{name}.log", where / name
    own.mkdir(exist_ok=True)
    tip, head = ends
    env = {PROJECT_ENV: str(loop.repo_root), REPO_ENV: str(root),
           BRANCH_ENV: base, COMMIT_ENV: head,
           RANGE_ENV: f"{tip}..{head}" if tip else head, DIR_ENV: str(own),
           **(loop._build_lists(log_path) if lists else {})}
    ran = {"cmd": cmd, "exit": None, "log": str(log_path), "dir": str(own)}
    if on is not None:
        on[what] = {**ran, "cut": True}
        loop._save_state()
    loop.log(f"[delivery] {root.name}: `{cmd}` ({what}) started, its output in "
             f"{log_path}")
    t0 = time.monotonic()
    code = loop._delivery_exec(
        cmd, root, env, log_path,
        f"while `{cmd}` followed {root.name}'s build" if halts else None)
    loop.log(f"[delivery] {root.name}: `{cmd}` ({what}) → "
             + (f"ended at the driver's {COMMAND_TIMEOUT}s cap" if code is None
                else f"exit {code}")
             + f" ({int(time.monotonic() - t0)}s)")
    return {**ran, "exit": code}


def execute(loop, cmd: str, cwd: Path, env: dict[str, str], log_path: Path,
            halt_where: str | None) -> int | None:
    """`cmd` through `sh -c` from `cwd`, `env` over the driver's own, its
    output into `log_path`: its exit code, None where it outlived
    COMMAND_TIMEOUT. It is ended with everything it started where the driver
    stops waiting for it, for whatever reason: a wrapper left behind would
    push on its own (project_command.py). `halt_where` names the wait to
    Pilot's halt, which ends it; without one the halt waits for the command."""
    return project_command.run(
        cmd, cwd, env, log_path, COMMAND_TIMEOUT, POLL_S,
        (lambda: loop._halt_point(halt_where)) if halt_where else None)


def _exited(ran: dict) -> str:
    return (f"exit {ran['exit']}" if ran["exit"] is not None else
            f"no exit within the driver's cap of {COMMAND_TIMEOUT // 3600} "
            "hours")


def end_left(loop, say: Callable[[str], None] | None = None) -> None:
    """A command of the project's that outlived a driver killed alone ended,
    before it can push what a resume is about to change. `say` takes the lines
    on it in the log's place, for a start that Pilot's halt keeps from being a
    run: it writes none."""
    say = say or loop.log
    folder = loop.slice_dir / "delivery"
    if not folder.is_dir():
        return
    ended, stuck = project_command.end_left(DIR_ENV, folder)
    if ended:
        say("[delivery] ended what the driver before this one had left "
            f"running: pid {', '.join(map(str, ended))}")
    if stuck:
        say("[delivery] could not end what the driver before this one had "
            f"left running: pid {', '.join(map(str, stuck))}. It may still "
            "push")
