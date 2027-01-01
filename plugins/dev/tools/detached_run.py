#!/usr/bin/env python3
"""A loop's driver that runs detached, and the commands that follow it from outside: its
start in a session of its own, `wait`, `stop` and `status`. Stdlib only.

A caller's background task is killed at its own cap, and a slice outlives it. Nobody is left
to take the driver's exit code, so it goes to disk: `exit` in the loop's state file, the
driver's last write, which a resume clears. A run with no `exit` and no live driver was killed
from outside. Whether one is live is told by the lock, or, on the host that the state file's
`driver` names, by its pid. A pod's `ps` cannot see a driver in another environment, so
`status` prints that record beside the lock.

`wait` also publishes the steps that the driver keeps in its state file (pilot_progress.py).
The driver never does.
"""

import contextlib
import os
import signal
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

import loop_locks
import loop_log
import pilot_steps
import step_lists
from loop_basics import _clip, _read_json
from loop_errors import NewerPlugin
from loop_halts import EXIT_HALTED, halted_said
from loop_locks import driver_line, holder_note, note_fields, recorded_driver_live
from plugin_install import TOOLS_DIR, newest_copy
from spec_repo_push import spec_unpushed_line
from step_lists import _append_wait_line, steps_shown


def fixes_lines(fx) -> list[str]:
    """What the fixes pass came to, a line per entry — `landed: B3 <commit>`,
    `carded: T4 — <reason>`, `pending: D2` while it runs — then `asks: E9 —
    <headline>` for each entry the pass wrote that comes to the operator, whose
    document is answered already; or one line where it took nothing: what
    `wait` prints at its end and `status` under its state line."""
    if not isinstance(fx, dict):
        return []
    entries = fx.get("entries") or {}
    if not entries:
        return [f"fixes: {fx.get('reason') or 'nothing was ruled fix now'}"]
    out = []
    for eid, ent in entries.items():
        state = ent.get("state") if isinstance(ent, dict) else None
        if state == "landed":
            out.append(f"landed: {eid} {ent.get('commit') or '(no commit)'}")
        elif state == "carded":
            out.append(f"carded: {eid} — "
                       + _clip(ent.get("reason") or "its fix did not land", 240))
        else:
            out.append(f"pending: {eid}")
    out += [f"asks: {ask['id']} — {_clip(ask['headline'], 240)}"
            for ask in fx.get("asks") or ()]
    return out


def _exit_status(exc: BaseException) -> int:
    """The process exit code an exception leaving `run` turns into."""
    if isinstance(exc, SystemExit):
        if exc.code is None:
            return 0
        return exc.code if isinstance(exc.code, int) else 1
    if isinstance(exc, KeyboardInterrupt):
        return 130
    if isinstance(exc, NewerPlugin):
        return 3        # the bail's, until that plugin's loop has the run
    return 1


# The detached driver's control records on the handshake pipe, after
# whatever it wrote to stderr: started (its pid) or the code it exited with
# before it got there. NUL-led, so no message a refusal prints can be one.
DETACH_MARK = b"\0run_loop: "


def detach(body, log_path: Path) -> tuple[int | None, int, str]:
    """Run `body(started)` in a detached grandchild — double fork, its own
    session, stdin and stdout on /dev/null — and return in the parent
    (pid, 0, text) once it has called `started()`, or (None, code, text)
    when it exited before that. `text` is what it wrote to stderr until
    then: until `started()` its stderr is the handshake pipe, so a refusal
    reaches the caller as it does an attached run; after it, stderr is
    log.txt (`loop_log.take_stderr`), so no traceback is lost. The grandchild
    never returns into the caller's stack.

    Beside another thread it refuses, with code 1: the child is a fork with
    no exec, where a lock that thread held stays held for good, and a child
    stuck before `started()` hangs this process with it."""
    if threading.active_count() != 1:
        others = ", ".join(repr(t.name) for t in threading.enumerate()
                           if t is not threading.current_thread())
        return None, 1, ("Error: cannot detach the driver: another thread "
                         f"runs in this process ({others}), and a lock it "
                         "holds at the fork would stay held in the driver "
                         "for good. Detach before that thread starts.\n")
    sys.stdout.flush()
    sys.stderr.flush()
    read_fd, write_fd = os.pipe()
    first = os.fork()
    if first == 0:
        try:
            os.close(read_fd)
            os.setsid()
            if os.fork() == 0:
                _detached_child(body, log_path, write_fd)
        finally:
            os._exit(0)
    os.close(write_fd)
    data = b""
    with os.fdopen(read_fd, "rb") as pipe:
        while True:
            chunk = pipe.read1(65536)
            if not chunk:
                break
            data += chunk
            mark = data.find(DETACH_MARK)
            if mark >= 0 and b"\n" in data[mark:]:
                break
    os.waitpid(first, 0)
    mark = data.find(DETACH_MARK)
    if mark < 0:
        return None, 1, (data.decode(errors="replace")
                         + "Error: the detached driver died before it "
                           "started\n")
    text = data[:mark].decode(errors="replace")
    verb, _, value = data[mark + len(DETACH_MARK):].decode(
        errors="replace").partition(" ")
    if verb == "started":
        return int(value), 0, text
    return None, int(value), text


def _detached_child(body, log_path: Path, pipe_fd: int) -> None:
    # A shell's background job may start with SIGINT ignored, and a driver
    # that ignores it is one `stop` cannot interrupt.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    null = os.open(os.devnull, os.O_RDWR)
    os.dup2(null, 0)
    os.dup2(null, 1)
    os.dup2(pipe_fd, 2)
    os.close(null)
    # Fresh writers on fds 1 and 2: whatever sys.stdout and sys.stderr were
    # in the parent (a test runner's capture), the driver's are these.
    sys.stdout = open(1, "w", buffering=1, closefd=False)
    sys.stderr = open(2, "w", buffering=1, closefd=False,
                      errors="backslashreplace")
    started = False

    def start() -> None:
        nonlocal started
        sys.stderr.flush()
        os.write(pipe_fd, DETACH_MARK + f"started {os.getpid()}\n".encode())
        loop_log.take_stderr(log_path)
        os.close(pipe_fd)
        started = True

    try:
        body(start)
        code = 0
    except SystemExit as e:
        if e.code is not None and not isinstance(e.code, int):
            print(e.code, file=sys.stderr)
        code = _exit_status(e)
    except BaseException as e:
        traceback.print_exc()
        code = _exit_status(e)
    with contextlib.suppress(Exception):
        sys.stdout.flush()
        sys.stderr.flush()
    if not started:
        os.write(pipe_fd, DETACH_MARK + f"exit {code}\n".encode())
    os._exit(code)


def run_detached(loop, slice_arg: Path,
                 script: Path = TOOLS_DIR / "run_loop.py",
                 method: str = "run", first=None) -> None:
    """`run --detach`, either loop's, and `fixes --detach`: the driver goes
    on in its own session, and this process says how to wait on it. `loop`
    has `log_path`, an `on_start` it calls past its refusals, and the
    `method` it runs (`run()`, or the fixes pass's `fixes()`); `script` is
    the loop's own file, whose `stop` and `wait` the lines name. `first`,
    where given, is called once the driver has started and before the lines
    hand the run back — a launch's first publication (`publish_pending_first`,
    `publish_as_it_stood`, planning_steps's `publish_launch`); whatever it
    raises is dropped, so it never fails the launch."""

    def body(started) -> None:
        loop.on_start = started
        getattr(loop, method)()

    pid, code, text = detach(body, loop.log_path)
    if text:
        sys.stderr.write(text)
        sys.stderr.flush()
    if pid is None:
        sys.exit(code)
    if first is not None:
        with contextlib.suppress(Exception):
            first()
    print(f"driver detached: pid {pid} — it outlives this shell; "
          f"`{script.name} stop` interrupts it", flush=True)
    print(f"next: python3 {newest_copy(script)} wait "
          f"{os.path.abspath(slice_arg)}", flush=True)
    print(wait_timeout_line(), flush=True)


# `wait` — what the stage's session waits on inside its turn (pilot.md § A
# turn's end is the run's end): a foreground call under the Bash tool's cap,
# re-armed with nothing read in between. Its output is a signal for that
# session, never a report: one state line, then what it needs to act. Each
# return costs the session a model call, so the call is as long as the cap
# lets it be (`wait_default`).
WAIT_DEFAULT = 540          # inside the tool's ten minutes, where no cap is set
WAIT_CEILING = 3300         # the longest default, whatever the cap
WAIT_HEADROOM = 60          # seconds the default leaves under the cap
WAIT_FOR_HELP = (
    "give up waiting after this long (default: a minute under the Bash "
    "tool's cap, BASH_MAX_TIMEOUT_MS in this environment, at most "
    f"{WAIT_CEILING}; {WAIT_DEFAULT} where it is unset); refused under "
    f"{WAIT_DEFAULT}, or under a shorter default, while the driver runs")
WAIT_POLL = 10              # seconds between lock probes
WAIT_RUNNING = 5            # wait's own exit codes, not the run's
WAIT_KILLED = 6
STOP_WAIT = 120
STOP_POLL = 1


BASH_TOOL_MAX_MS = 600000  # the Bash tool's own maximum, where no cap is set


def bash_cap_ms(environ=None) -> int | None:
    """The Bash tool's cap on a foreground call, in milliseconds —
    BASH_MAX_TIMEOUT_MS, which the host's settings put in a session's
    environment — where it is a positive whole number; None otherwise."""
    env = os.environ if environ is None else environ
    try:
        cap_ms = int((env.get("BASH_MAX_TIMEOUT_MS") or "").strip())
    except ValueError:
        return None
    return cap_ms if cap_ms > 0 else None


def wait_default(environ=None) -> int:
    """`wait`'s seconds when `--for` gives none: WAIT_HEADROOM under the
    Bash tool's cap on a foreground call (`bash_cap_ms`), and at most
    WAIT_CEILING. Unset, not a whole number, or a cap that leaves nothing
    under it: WAIT_DEFAULT, inside the tool's own ten minutes."""
    cap_ms = bash_cap_ms(environ)
    if cap_ms is None:
        return WAIT_DEFAULT
    seconds = min(WAIT_CEILING, cap_ms // 1000 - WAIT_HEADROOM)
    return seconds if seconds > 0 else WAIT_DEFAULT


def wait_floor(environ=None) -> int:
    """The shortest `--for` a `wait` on a live driver takes: the default
    itself (`wait_default`), so the full wait or none. Claude Code 2.1.354
    tells a session on Opus 5.6 after a long command to "make slow commands
    finish sooner", and two stage sessions took their waits down to
    `--for 10`, over 850 calls each, every one a read of the whole
    conversation (AIWF-312). The floor was nine minutes at first, which a
    hurried session could still settle on: six waits where one does
    (AIWF-317). No skill passes `--for`."""
    return wait_default(environ)


def wait_timeout_line(environ=None) -> str:
    """The line after every `next:` line that names a `wait`: the `timeout`
    the session's Bash call for that wait takes — the cap (`bash_cap_ms`),
    or BASH_TOOL_MAX_MS where none is set. Since 0.10.39, 12 of 221 stage
    waits passed 600000 on a host that allows 3600000, ran past it and were
    moved to the background (AIWF-132's review)."""
    return f"timeout: {bash_cap_ms(environ) or BASH_TOOL_MAX_MS}"


def _ended_lines(code: int, slice_dir: Path) -> list[str]:
    """What an ended run leaves for the session: the exit, and by it where a
    halt stopped, or a stop's reason with the document to register and an
    `attach:` line per file it carries — or, for an error, the record to
    diagnose from."""
    lines = [f"ended: exit {code}"]
    if code == EXIT_HALTED:
        halts = (_read_json(slice_dir / "state.json") or {}).get("halts") or []
        lines.append(f"halted: {halted_said(halts[-1] if halts else {})}")
        return lines
    if code not in (3, 4):
        return lines
    bail = _read_json(slice_dir / "bailout.json") or {}
    lines.append(f"reason: {bail.get('reason')}"
                 + (f" (P{bail['phase']})" if bail.get("phase") else ""))
    if bail.get("document"):
        lines.append(f"document: {bail['document']}")
    lines += [f"attach: {os.path.abspath(slice_dir / rel)}"
              for rel in bail.get("attach") or () if isinstance(rel, str)]
    lines.append(f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}")
    return lines


def _wait_relaunch(state: dict, where: str) -> str:
    """The relaunch `wait` names for a driver gone with no exit on record:
    the fixes pass's own command where the driver was the pass's, else the
    run's resume."""
    driver = state.get("driver") if isinstance(state, dict) else None
    if isinstance(driver, dict) and driver.get("pass") == "fixes":
        return f"fixes {where} --detach"
    return f"run {where} --resume --detach"


def wait_on_driver(slice_dir: Path, state_name: str, lock_name: str,
                   log_name: str, for_seconds: float | None, script: Path,
                   relaunch: str, ended) -> None:
    """Either loop's `wait`: block while the driver runs or until
    `for_seconds` pass (None: `wait_default()`), then print the signal and
    exit with its code —
    `running`, with the step the driver's state file holds active and how
    long it has run in it (`running: P4 code, 12m`,
    pilot_steps.active_summary; bare where no step is active), and the
    wait to re-arm with its `timeout:` line (5), `ended(record, slice_dir)`'s lines
    for the exit recorded in `state_name` (0), or `gone` and the relaunch
    with `relaunch`'s flags (6) — or, `relaunch` a callable, the command
    `relaunch(state, where)` names. Each command it names is the installed
    plugin's where that is newer (`newest_copy`), as the loop's is by then, so
    that the waits move on with it. Liveness is the flock or, on this host,
    the pid the state file records (`recorded_driver_live`), read again at
    each probe: a lock put back under a live driver is not `gone`.

    A `for_seconds` under `wait_floor()` is refused while the driver runs (2),
    with the wait to run instead. It is not raised: the session sized its Bash
    call's `timeout` to the short wait, and a longer one would run past that
    and be moved to the background.

    Meanwhile it publishes the driver's steps to Pilot (pilot_progress), the
    list `steps_shown` reads — a fixes pass's, the close-out continuation's:
    at its first probe, at every probe that finds the list changed, and once
    more as it returns, each step's mark computed at the publication against
    the `gate_mark_minutes` of the repo it is run from (`gate_mark_minutes`),
    so a code round's gate still running marks its step as soon as it passes
    them. The driver holds no Pilot credential — this process
    is the Pilot session's, so its token is the live one. What could not be
    published goes to the slice's log `log_name`, never to the output: the
    signal and the exit code are the same with Pilot there, failing or
    absent."""
    state_path = slice_dir / state_name
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    if not state_path.exists():
        print(f"Error: {state_path} does not exist — the driver never "
              "started", file=sys.stderr)
        sys.exit(2)
    lock_path = slice_dir / lock_name
    where = os.path.abspath(slice_dir)

    def again() -> str:
        return (f"next: python3 {newest_copy(script)} wait {where}\n"
                f"{wait_timeout_line()}")

    def running(state) -> bool:
        driver = state.get("driver") if isinstance(state, dict) else None
        return (loop_locks.lock_held(lock_path)
                or recorded_driver_live(driver) is not None)

    if for_seconds is None:
        for_seconds = wait_default()
    elif for_seconds < wait_floor() and running(_read_json(state_path)):
        print(f"Error: --for {for_seconds:g} is too short. The loop runs on "
              "its own, so a shorter wait finishes nothing sooner, and each "
              "return costs the session a call. Run the wait as it stands "
              f"here, with no --for:\n{again()}", file=sys.stderr)
        sys.exit(2)
    deadline = time.monotonic() + for_seconds
    progress = step_lists.StatePublisher(
        state_path, lambda text: _append_wait_line(slice_dir / log_name, text),
        gate_mark_minutes=step_lists.gate_mark_minutes())
    progress.publish(force=True)
    while running(_read_json(state_path)):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(WAIT_POLL, remaining))
        progress.publish()

    progress.publish(force=True)
    state = _read_json(state_path) or {}
    record = state.get("exit")
    if running(state):
        stands = pilot_steps.active_summary(steps_shown(state))
        code, lines = WAIT_RUNNING, [
            f"running: {stands}" if stands else "running", again()]
    elif record is not None:
        code, lines = 0, ended(record, slice_dir)
    else:
        tail = (relaunch(state, where) if callable(relaunch)
                else f"run {where} {relaunch}")
        code, lines = WAIT_KILLED, [
            "gone: the driver left no exit record",
            f"next: python3 {newest_copy(script)} {tail}"]
    print("\n".join(lines), flush=True)
    sys.exit(code)


def cmd_stop(args) -> None:
    """SIGINT the slice's driver — its KeyboardInterrupt path: leases given
    back, state current, the in-flight session left for the resume to
    reattach, exit 130 — and wait for it to let the lock go. Only the
    driver's own pid: the session it runs is the resume's to pick up."""
    slice_dir = Path(args.slice_dir)
    sys.exit(stop_driver(slice_dir / "run.lock", slice_dir / "state.json"))


def stop_driver(lock_path: Path, state_path: Path | None) -> int:
    """SIGINT the driver holding `lock_path` — the pid its note names, on
    this host only — wait up to STOP_WAIT for it to let the lock go, and
    answer `stop`'s exit code: 0 stopped · 1 no driver running, or still
    running after the wait · 2 the driver is on another host, or the note
    names no pid. With `state_path`, the exit the driver recorded there is
    printed; the plan loop, which records none, passes None. Shared by both
    loops' `stop`."""
    if not loop_locks.lock_held(lock_path):
        print(f"no driver is running {lock_path.parent}: {lock_path.name} "
              "is free")
        return 1
    fields = note_fields(holder_note(lock_path))
    here = socket.gethostname()
    if fields.get("host") != here:
        env = fields.get("environment")
        where = f" (environment {env})" if env and env != "(unset)" else ""
        print(f"Error: the driver holding {lock_path} runs on host "
              f"{fields.get('host') or '(unknown)'}{where}, not on {here} — "
              "its pid means nothing here.", file=sys.stderr)
        return 2
    try:
        pid = int(fields.get("pid", ""))
    except ValueError:
        print(f"Error: {lock_path} names no driver pid.", file=sys.stderr)
        return 2
    try:
        os.kill(pid, signal.SIGINT)
    except ProcessLookupError:
        print(f"Error: pid {pid} from {lock_path} is not running, yet the "
              "lock is held.", file=sys.stderr)
        return 1
    print(f"sent SIGINT to the driver (pid {pid}); waiting up to "
          f"{STOP_WAIT}s for it to stop", flush=True)
    deadline = time.monotonic() + STOP_WAIT
    while loop_locks.lock_held(lock_path):
        if time.monotonic() >= deadline:
            print(f"the driver (pid {pid}) still holds {lock_path.name} "
                  f"after {STOP_WAIT}s")
            return 1
        time.sleep(STOP_POLL)
    if state_path is None:
        print("stopped")
        return 0
    record = (_read_json(state_path) or {}).get("exit")
    if record is None:
        print("stopped, but it left no exit record")
    else:
        print(f"stopped: exit {record.get('code')}")
    return 0


def cmd_status(args) -> None:
    slice_dir = Path(args.slice_dir).resolve()
    state = _read_json(slice_dir / "state.json")
    if not state:
        print("no state.json — the run loop has not started this slice")
        return
    # bailout.json is unlinked at the start of every run, so one present
    # means this run stopped in the stage run_phase names.
    bailed = " (bailed)" if (slice_dir / "bailout.json").exists() else ""
    print(f"slice {state['slice']}  run_phase={state['run_phase']}{bailed}  "
          f"generation={state.get('generation', 0)}  "
          f"bail-outs={len(state.get('bailouts', []))}")
    print(f"  {driver_line(state.get('driver'), slice_dir / 'run.lock')}")
    if isinstance(state.get("spec_unpushed"), dict):
        print(f"  {spec_unpushed_line(state['spec_unpushed'])}")
    fx = state.get("fixes")
    if isinstance(fx, dict):
        print(f"  fixes pass: stage {fx.get('stage')}"
              + (f", {fx['outcome']}" if fx.get("outcome") else "")
              + (f" — {fx['reason']}" if fx.get("reason") else ""))
        for line in fixes_lines(fx):
            print(f"    {line}")
    for pid in state.get("known_phases", []):
        ps = state.get("phases", {}).get(pid)
        if not ps:
            print(f"  P{pid}: pending")
            continue
        print(f"  P{pid}: {ps['status']}"
              + (f" (stage {ps['stage']})" if ps.get("stage") else "")
              + f"  executor×{ps['executor_rounds']} "
                f"gate×{ps.get('gate_runs', 0)}")
    rv = state.get("review")
    if isinstance(rv, dict) and rv.get("runs"):
        print(f"  slice review: {rv['runs']} review(s), round "
              f"{rv.get('round')} of its cycle"
              + (", a question open" if rv.get("question") else ""))
    for h in state.get("history", [])[-8:]:
        print(f"  {h['ts']}  {('P' + h['phase']) if h.get('phase') else '-'}"
              f"  {h['role']} r{h['round']} → {h['outcome']}")
