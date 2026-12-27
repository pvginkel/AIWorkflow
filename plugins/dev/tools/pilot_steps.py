#!/usr/bin/env python3
"""A loop's steps — the list both loops keep, the clock and the mark of each step, and
the list as Pilot takes it.

Both loops keep a list of the steps their run takes, `progress` in their
state file (plan_state.json, state.json): `{"code", "label", "state",
"kind"}` per step, the state `pending`, `active` or `done` and nothing else,
in the order the steps were taken, the ones not reached yet after them. A
step that opens a round past the first also carries `why`, one short line
saying what the round before left unsettled. The drivers edit it through
the pure helpers here and never send it anywhere: `wait` and the sessions
publish it (pilot_progress.py).

A step's code is `[P<phase>.]<name>[-<round>]`: round 1 has no suffix, the
phase id is the plan's (`P3.code`, `P3a.code-2`, `review-2`, `sweep`,
`write-2`). The names are a fixed set (RUN_KINDS, PLAN_KINDS), which
`debrief.py` and `labeller_records.py` read back out of the codes: the run
loop's `code`, `review` (the slice review, of no phase since 0.10.145; a
run before it reviewed each phase, `P3.review`), `sweep` (the full test
run), `wrap-up`, `docs`, `delivery` (the driver's own push and wait),
`acceptance`, `fixes` (the fixes pass, after the close-out is
answered) and `close-out` (the close-out's own continuation), an older run's
`consult` and `test` (OLD_KINDS), the plan
loop's `ground` (the grounding ahead of its passes), `write` and
`review`. A step's `kind`, what Pilot's estimate keys on, is
not its name but what the one map KIND_MAP gives the name in its loop
(`kind_of`): the run's `code` is `code-writer`, the plan's `review`
`plan-review`, apart from the run's `review`. The live publishing and the
seed (`seed_timings.py`) both take it from there.

Fields a step carries for its clock and its mark, which Pilot never sees
(`sanitize` sends only the `duration` and the `marked` they come to):

- `started`, the ISO time its clock's open stretch began (on a done step,
  the time it last started), and `spent`, the seconds its clock banked
  before it, which `wait`'s `running` line counts together
  (`active_summary`). The clock runs from a start (`start`) to the
  step's finish, which stores `duration`, the whole seconds of both, on the
  done step; it stops without finishing at a `pause` (a usage halt's sleep,
  the close-out's step while `fixes` runs, `paused` naming why) and runs
  again at `resume`; `bank` (a driver's clean exit) banks the open stretch
  into `spent`, and `restart_clock` (a resume) keeps `spent` and banks a
  killed driver's open stretch up to its last sign of life. A step
  finished without its clock ever running has no `duration`.
- `gate_s`, the seconds the round's finished gate runs took, and
  `gate_started`, the start of the one running (`gate_started`,
  `gate_ended`): past GATE_MARK_MINUTES of the two the step is published
  `marked`, and `marked`, kept on the step once the threshold is passed, so
  it stays marked to its done publication.

A step also carries `conversations`, which Pilot does see: the Claude Code
session ids of the rounds that did its work, in the order they came
(`add_conversation`).

A leaf: stdlib only, and it imports nothing of the plugin's.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime

PENDING = "pending"
ACTIVE = "active"
DONE = "done"
STATES = (PENDING, ACTIVE, DONE)

# The names a step's code is made of, which debrief.py and
# labeller_records.py read back: unchanged, whatever the kinds become.
RUN_KINDS = ("code", "review", "sweep", "wrap-up", "docs", "delivery",
             "acceptance", "fixes", "close-out")
# Those only a run on an older plugin took, which its list still carries: the
# completion consult, and the test phase before it was acceptance.
OLD_KINDS = ("consult", "test")
PLAN_KINDS = ("ground", "write", "review")
KINDS = frozenset(RUN_KINDS + OLD_KINDS + PLAN_KINDS)

RUN = "run"
PLAN = "plan"
# The one map from a loop's step name to the step's kind (D1): what Pilot's
# estimate keys on, for the live publishing and the seed alike. The plan's
# review and the run's stay apart. A kind once published is history: the two
# of OLD_KINDS keep theirs, and what took their place has a history of its own.
KIND_MAP = {
    RUN: {"code": "code-writer"} | {
        name: name for name in RUN_KINDS[1:] + OLD_KINDS},
    PLAN: {"ground": "plan-grounding", "write": "plan-writer",
           "review": "plan-review"},
}

# Pilot refuses the whole call over any one of these, so they are kept on
# this side (`sanitize`).
CODE_MAX = 64
LABEL_MAX = 120
WHY_MAX = 120
STEPS_MAX = 100
KIND_MAX = 64
DURATION_MAX = 2**31 - 1
CONVERSATION_MAX = 64
CONVERSATIONS_MAX = 100

# A code round's step is marked once its gate time passes this (D3); a repo
# sets its own in `.aiworkflowrc`'s `[progress] gate_mark_minutes`.
GATE_MARK_MINUTES = 40

_PHASE_RE = re.compile(r"^P([A-Za-z0-9]+)\.")
_CODE_RE = re.compile(r"^(?:P([A-Za-z0-9]+)\.)?(.+?)(?:-(\d+))?$")


# -- the list ------------------------------------------------------------------

def step_code(kind: str, round_: int = 1, phase: str | None = None) -> str:
    """The code of a step named `kind` (one of KINDS) — of phase `phase`
    (as the plan writes its id) when it has one, in round `round_`."""
    if kind not in KINDS:
        raise ValueError(f"unknown step kind {kind!r}")
    code = f"{kind}-{round_}" if round_ >= 2 else kind
    return f"P{phase}.{code}" if phase is not None else code


def kind_of(code: str, loop: str = RUN) -> str | None:
    """The kind of the step `code` in `loop` (RUN or PLAN), from KIND_MAP:
    a whole code (`P2.code-3` → `code-writer`, `review` in the plan →
    `plan-review`) or a bare name. None for a code whose name the loop's map
    lacks; ValueError for a loop that is neither."""
    if loop not in KIND_MAP:
        raise ValueError(f"unknown loop {loop!r}")
    if not isinstance(code, str) or not code:
        return None
    return KIND_MAP[loop].get(split_code(code)[1])


def phase_of(code: str) -> str | None:
    """The phase id a step's code names, or None for a step of no phase."""
    match = _PHASE_RE.match(code or "")
    return match.group(1) if match else None


def split_code(code: str) -> tuple[str | None, str, int]:
    """A step's code, not empty, as its phase id (None for a step of no
    phase), its name and its round: `P3a.review-2` → ("3a", "review", 2),
    `sweep` → (None, "sweep", 1)."""
    phase, kind, round_ = _CODE_RE.match(code).groups()
    return phase, kind, int(round_) if round_ else 1


def active_step(steps) -> dict | None:
    """The list's active step — the one whose clock runs where a paused one
    stands beside it — or None where none is."""
    if not isinstance(steps, list):
        return None
    active = [s for s in steps if isinstance(s, dict)
              and s.get("state") == ACTIVE]
    return next((s for s in active if not s.get("paused")),
                active[0] if active else None)


def clip_label(label: str) -> str:
    return label if len(label) <= LABEL_MAX else label[:LABEL_MAX - 1] + "…"


def clip_why(why) -> str | None:
    """A step's why as Pilot takes it: one line, each run of whitespace one
    space, cut at WHY_MAX with an ellipsis; None for a why that is no text
    or leaves nothing."""
    if not isinstance(why, str):
        return None
    line = " ".join(why.split())
    if not line:
        return None
    return line if len(line) <= WHY_MAX else line[:WHY_MAX - 1] + "…"


def make_step(code: str, label: str, state: str = PENDING,
              why: str | None = None, loop: str = RUN) -> dict:
    """A step of `loop` (RUN or PLAN), with its kind from KIND_MAP; the plan
    loop's callers pass PLAN, so that its review is the plan's."""
    step = {"code": code, "label": clip_label(label), "state": state}
    line = clip_why(why)
    if line is not None:
        step["why"] = line
    kind = kind_of(code, loop)
    if kind is not None:
        step["kind"] = kind
    return step


def phase_steps(phase_id: str, title: str, done: bool = False) -> list[dict]:
    """A phase's steps before any round of it ran: its code step, labelled
    with its title — the gate and the merge are the round's too."""
    state = DONE if done else PENDING
    return [make_step(step_code("code", 1, phase_id), f"P{phase_id} · {title}",
                      state)]


def pending_first(steps: list[dict]) -> list[dict]:
    """A copy of the list with every step pending and none carrying a
    duration — a fresh run's first publication, made before any step of it
    is published begun, so that each step stands listed ahead on Pilot's
    side when it starts (AIWF-200)."""
    return [{k: v for k, v in s.items() if k != "duration"} | {"state": PENDING}
            for s in steps if isinstance(s, dict)]


def _first_pending(steps: list[dict]) -> int:
    return next((i for i, s in enumerate(steps) if s.get("state") == PENDING),
                len(steps))


def taken(steps: list[dict], code: str) -> bool:
    """Whether step `code` was started already: on the list and no longer
    pending — a round dispatched again under its number, not a new one."""
    return any(s.get("code") == code and s.get("state") != PENDING
               for s in steps)


# -- the clock -----------------------------------------------------------------

def _moment(at) -> datetime | None:
    """`at` as a datetime with its offset: one given (a naive one taken as
    local), or an ISO text with its offset; None for anything else, a text
    with no offset included."""
    if isinstance(at, datetime):
        return at if at.tzinfo is not None else at.astimezone()
    if isinstance(at, str):
        try:
            then = datetime.fromisoformat(at)
        except ValueError:
            return None
        return then if then.tzinfo is not None else None
    return None


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(at) -> str:
    """`at` as the ISO text a step keeps: a text as given, a datetime
    written out, None as now."""
    if isinstance(at, str):
        return at
    return (_moment(at) if at is not None else _now()).isoformat()


def _between(start, end) -> float:
    """The seconds from `start` to `end`, 0 where either is not a time or
    the end comes first."""
    a, b = _moment(start), _moment(end)
    if a is None or b is None:
        return 0.0
    return max(0.0, (b - a).total_seconds())


def _spent(step: dict) -> float:
    spent = step.get("spent")
    return float(spent) if isinstance(spent, int | float) \
        and not isinstance(spent, bool) and spent == spent else 0.0


def _has_clock(step: dict) -> bool:
    """Whether the step's clock ever ran: a time it started, or seconds
    banked."""
    return step.get("started") is not None or "spent" in step


def _running(step: dict) -> bool:
    """Whether the step's clock has an open stretch: active, not paused,
    and a time it started. A done step keeps the time it last started, its
    clock stopped."""
    return step.get("state") == ACTIVE and not step.get("paused") \
        and step.get("started") is not None


def elapsed(step: dict, at=None) -> float:
    """The seconds the step's clock has run up to `at` (now where None):
    its banked seconds and its open stretch."""
    open_ = _between(step["started"], at if at is not None else _now()) \
        if _running(step) else 0.0
    return _spent(step) + open_


def _banked(step: dict, at) -> dict:
    """The step with its open stretch, up to `at`, added to `spent` and
    closed; a step with none as it is."""
    out = dict(step)
    if _running(out):
        out["spent"] = round(elapsed(out, at), 3)
        out.pop("started")
    return out


def _finished(step: dict, at) -> dict:
    """The step done at `at`: a step that was not done and whose clock ran
    stores its whole seconds as `duration`, an int, and keeps the time it
    last started; its running gate's stretch goes into `gate_s`. A step
    already done is left as it is, and a step whose clock never ran gets
    no duration."""
    if step.get("state") == DONE:
        return dict(step)
    out = _gate_closed(step, at)
    if _has_clock(out):
        out["spent"] = round(elapsed(out, at), 3)
        out["duration"] = int(_spent(out))
    else:
        out.pop("duration", None)
    out.pop("paused", None)
    out["state"] = DONE
    return out


def _resolve(steps: list[dict], code: str | None):
    """Whether a step is the one `code` names — the active ones whose clock
    runs, where `code` is None."""
    if code is not None:
        return lambda s: s.get("code") == code
    return lambda s: s.get("state") == ACTIVE and not s.get("paused")


def start(steps: list[dict], code: str, label: str,
          started: str | None = None, why: str | None = None,
          loop: str = RUN) -> list[dict]:
    """The list with step `code` active and every other active step done —
    both loops run one step at a time; a paused step (`pause`) alone stays
    as it is. A step not on the list goes in right before the first pending
    one, so the steps taken stay in the order they were taken, ahead of
    those not reached yet. Every step it touches carries its kind in
    `loop`.

    With `started`, an ISO time, the step's clock runs from it, and the
    steps it finishes stop at it (now, without one). A step started again —
    active already, or done and re-activated, a round reattached under its
    number — keeps the seconds it ran, its open stretch banked and its
    duration dropped until it is done again: the round counts whole. With
    `why`, the step takes that line, and without one it keeps the why it
    has."""
    at = started if started is not None else _now()
    out = [_finished(s, at) if s.get("state") == ACTIVE
           and s.get("code") != code and not s.get("paused") else dict(s)
           for s in steps]
    line = clip_why(why)
    kind = kind_of(code, loop)
    for i, s in enumerate(out):
        if s.get("code") != code:
            continue
        if started is not None:
            s = _banked(s, started)
            s["started"] = started
        s.pop("duration", None)
        s.pop("paused", None)
        s.update(label=clip_label(label), state=ACTIVE)
        if line is not None:
            s["why"] = line
        if kind is not None:
            s["kind"] = kind
        out[i] = s
        return out
    step = make_step(code, label, ACTIVE, why, loop)
    if started is not None:
        step["started"] = started
    out.insert(_first_pending(out), step)
    return out


def pause(steps: list[dict], at, code: str | None = None,
          reason: str = "paused") -> list[dict]:
    """The list with step `code`'s clock stopped at `at` — the active steps
    whose clock runs, where `code` is None — without finishing it: its open
    stretch banked, and `paused` naming `reason` until `resume`. A usage
    halt's sleep pauses the running step; the close-out pauses its own step
    while `fixes` runs. A step not active is left as it is."""
    match = _resolve(steps, code)
    return [dict(_banked(s, at), paused=reason)
            if match(s) and s.get("state") == ACTIVE and not s.get("paused")
            else dict(s) for s in steps]


def resume(steps: list[dict], at, code: str | None = None,
           reason: str | None = None) -> list[dict]:
    """The list with step `code`'s paused clock running again from `at` —
    every paused step, where `code` is None, of those paused for `reason`
    where it is given. A step not paused is left as it is."""
    def lifts(s: dict) -> bool:
        return bool(s.get("paused")) and (code is None or s.get("code") == code) \
            and (reason is None or s.get("paused") == reason)
    out = []
    for s in steps:
        s = dict(s)
        if lifts(s):
            s.pop("paused")
            if s.get("state") == ACTIVE:
                s["started"] = _iso(at)
        out.append(s)
    return out


def bank(steps: list[dict], at, code: str | None = None) -> list[dict]:
    """The list with step `code`'s open stretch — the active steps', where
    `code` is None — added to its banked seconds up to `at`, and closed: a
    driver's clean exit, so the time the run then stands stopped is not the
    step's. `restart_clock` opens it again."""
    match = _resolve(steps, code)
    return [_banked(s, at) if match(s) else dict(s) for s in steps]


def restart_clock(steps: list[dict], started: str,
                  last_seen=None) -> list[dict]:
    """The list with its active step's clock running from `started` — a
    resumed run's: the time the run stood stopped is no time spent in the
    step, the time it ran before is. An open stretch a killed driver left
    is banked up to `last_seen`, the old driver's last sign of life, where
    given, and dropped where not; one a clean exit banked is kept as it is.
    A paused step stays paused: its `resume` restarts it."""
    out = []
    for s in steps:
        s = dict(s)
        if s.get("state") == ACTIVE and not s.get("paused"):
            if s.get("started") is not None and last_seen is not None:
                s = _banked(s, last_seen)
            elif "spent" in s or s.get("started") is not None:
                s["spent"] = round(_spent(s), 3)
            s["started"] = started
        out.append(s)
    return out


def finish_active(steps: list[dict], at=None) -> list[dict]:
    """The list with every active step done at `at` (now where None), a
    paused one included."""
    at = at if at is not None else _now()
    return [_finished(s, at) if s.get("state") == ACTIVE else dict(s)
            for s in steps]


def finish_step(steps: list[dict], code: str, at=None) -> list[dict]:
    """The list with step `code` done at `at` (now where None) — a step
    the run reached and that had nothing to do, which gets no duration
    unless its clock ran."""
    at = at if at is not None else _now()
    return [_finished(s, at) if s.get("code") == code else dict(s)
            for s in steps]


def finish_phase(steps: list[dict], phase_id: str, at=None) -> list[dict]:
    """The list with every step of phase `phase_id` done at `at` (now where
    None) — the phase merged, whatever of it was still pending or active; a
    pending one gets no duration."""
    at = at if at is not None else _now()
    return [_finished(s, at) if phase_of(s.get("code", "")) == phase_id
            else dict(s) for s in steps]


def has_phase(steps: list[dict], phase_id: str) -> bool:
    return any(phase_of(s.get("code", "")) == phase_id for s in steps)


def insert_phase(steps: list[dict], phase_id: str, title: str,
                 order: list[str], done: bool = False) -> list[dict]:
    """The list with a phase's steps added — a phase the plan gained after
    the list was made. They go before the first pending step that
    closes the run (a step of no phase) or belongs to a phase later in the
    plan's document order `order`, so an appended phase sits where the run
    will take it; with none, at the end."""
    rank = {pid: i for i, pid in enumerate(order)}
    mine = rank.get(phase_id, len(order))

    def ahead(s: dict) -> bool:
        if s.get("state") != PENDING:
            return False
        other = phase_of(s.get("code", ""))
        return other is None or rank.get(other, -1) > mine

    at = next((i for i, s in enumerate(steps) if ahead(s)), len(steps))
    out = [dict(s) for s in steps]
    out[at:at] = phase_steps(phase_id, title, done)
    return out


def edit_step(steps: list[dict], code: str | None,
              edit: Callable[[dict], dict]) -> list[dict]:
    """The list with `edit` applied to step `code` — to the active step
    (`active_step`), where `code` is None; unchanged where no step is it."""
    target = active_step(steps) if code is None else next(
        (s for s in steps if isinstance(s, dict) and s.get("code") == code),
        None)
    return [edit(dict(s)) if s is target and target is not None else dict(s)
            for s in steps]


# -- a step's conversations ----------------------------------------------------

def clip_conversations(ids) -> list[str]:
    """Session ids as Pilot takes a step's: each a text, not blank, of at
    most CONVERSATION_MAX characters (a longer one dropped, not cut), each
    once, the first CONVERSATIONS_MAX of them, in the order given."""
    out: list[str] = []
    for i in ids if isinstance(ids, list) else []:
        if len(out) >= CONVERSATIONS_MAX:
            break
        if isinstance(i, str) and i.strip() and len(i) <= CONVERSATION_MAX \
                and i not in out:
            out.append(i)
    return out


def add_conversation(steps: list[dict], code: str | None,
                     session_id) -> list[dict]:
    """The list with `session_id` among step `code`'s conversations — the
    active step's, where `code` is None — after those it names already: an
    id it names, a blank one, one over CONVERSATION_MAX characters, or one
    past the first CONVERSATIONS_MAX, leaves it as it was (D5)."""
    def add(step: dict) -> dict:
        step["conversations"] = clip_conversations(
            clip_conversations(step.get("conversations")) + [session_id])
        return step
    return edit_step(steps, code, add)


# -- the gate mark -------------------------------------------------------------

def _minutes(minutes) -> int:
    return minutes if isinstance(minutes, int) and not isinstance(
        minutes, bool) and minutes > 0 else GATE_MARK_MINUTES


def gate_seconds(step: dict, at=None) -> float:
    """The seconds of the round's gate runs up to `at` (now where None):
    the finished ones' total and the running one's elapsed time — none on a
    done step, whose finish ended it (`finish_active` and its kin)."""
    gate = step.get("gate_s")
    total = float(gate) if isinstance(gate, int | float) \
        and not isinstance(gate, bool) else 0.0
    if step.get("gate_started") is not None and step.get("state") != DONE:
        total += _between(step["gate_started"],
                          at if at is not None else _now())
    return total


def gate_marked(step: dict, at=None,
                minutes: int = GATE_MARK_MINUTES) -> bool:
    """Whether the step is marked at `at`: marked already, or its gate
    seconds past `minutes` (D3)."""
    return step.get("marked") is True \
        or gate_seconds(step, at) > _minutes(minutes) * 60


def gate_started(step: dict, at) -> dict:
    """The step with a gate run started at `at` — one the driver runs for
    its round: the phase gate, the re-gate after a fix, the run on the
    merge base."""
    out = dict(step)
    out["gate_started"] = _iso(at)
    return out


def _gate_closed(step: dict, at) -> dict:
    out = dict(step)
    if out.get("gate_started") is not None:
        out["gate_s"] = round(gate_seconds(out, at), 3)
    out.pop("gate_started", None)
    return out


def gate_ended(step: dict, at, minutes: int = GATE_MARK_MINUTES) -> dict:
    """The step with its running gate ended at `at`, its seconds added to
    the round's, and `marked` kept on it once they pass `minutes`."""
    out = _gate_closed(step, at)
    if gate_marked(out, at, minutes):
        out["marked"] = True
    return out


def mark(step: dict, at=None, minutes: int = GATE_MARK_MINUTES) -> dict:
    """The step with `marked` kept on it where its gate seconds at `at`
    passed `minutes` — the mark persisted, so it stays to the done
    publication."""
    out = dict(step)
    if gate_marked(out, at, minutes):
        out["marked"] = True
    return out


# -- what `wait` says and what Pilot takes ---------------------------------------

def active_summary(steps, now: datetime | None = None) -> str | None:
    """Where a loop stands, for `wait`'s `running` line: its active step's
    phase, name and round as its code names them — `P4 code`, `P4 review
    r2`, `sweep r2`, `wrap-up`, `write r2` — and the whole minutes its
    clock has run, its banked seconds included, `, 12m` (`, <1m`,
    `, 1h05m`). None with no active step; no time for a step whose clock
    never ran, as one an older loop started, or whose start does not read
    as an ISO time. Never raises."""
    try:
        step = active_step(steps)
        code = step.get("code") if step else None
        if not isinstance(code, str) or not code:
            return None
        match = _CODE_RE.match(code)
        if match:
            phase, kind, round_ = match.groups()
            code = ((f"P{phase} " if phase else "") + kind
                    + (f" r{round_}" if round_ else ""))
        took = _took(step, now)
        return f"{code}, {took}" if took else code
    except Exception:
        return None


def _took(step: dict, now: datetime | None) -> str | None:
    started = step.get("started")
    if started is not None and _moment(started) is None:
        return None
    if not _has_clock(step):
        return None
    seconds = elapsed(step, now or _now())
    minutes = int(seconds // 60)
    if minutes < 1:
        return "<1m"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m" if hours else f"{minutes}m"


def _kind(step: dict, loop: str) -> str | None:
    kind = step.get("kind")
    if isinstance(kind, str) and kind.strip() and len(kind) <= KIND_MAX:
        return kind
    try:
        return kind_of(step.get("code"), loop)
    except ValueError:
        return None


def _duration(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float) \
            or value != value or value in (float("inf"), float("-inf")):
        return None
    return min(max(int(value), 0), DURATION_MAX)


def sanitize(steps, why: bool = False, *, at=None,
             gate_mark_minutes: int = GATE_MARK_MINUTES,
             loop: str = RUN) -> list[dict]:
    """The list as Pilot takes it, every step with all of Pilot's fields and
    none other, since a call clears a field it leaves out: a step whose code
    is empty or longer than CODE_MAX dropped, a repeated code kept at its
    first, an empty label replaced by the code, a label cut at LABEL_MAX, a
    state outside STATES left out, and of more than STEPS_MAX steps the last
    ones — the list is in the order the steps were taken, so the oldest done
    steps go first. With `why`, a step keeps its why as `clip_why` leaves
    it; without, no step carries one.

    Each step carries its `kind` (the one it holds, else KIND_MAP's for its
    code in `loop`; none where neither gives one), `marked`, always a bool,
    computed at `at` (now where None) against `gate_mark_minutes`
    (`gate_marked`), and `conversations`, always a list, clipped as
    `clip_conversations` clips them. A step sent `done` that carries a
    duration sends it, an int clipped to 0..DURATION_MAX; no other step
    sends one."""
    when = at if at is not None else _now()
    out: list[dict] = []
    seen: set[str] = set()
    for s in steps if isinstance(steps, list) else []:
        if not isinstance(s, dict):
            continue
        code = s.get("code")
        if not isinstance(code, str) or not code or len(code) > CODE_MAX \
                or code in seen:
            continue
        seen.add(code)
        label = s.get("label")
        if not isinstance(label, str) or not label.strip():
            label = code
        step = {"code": code, "label": clip_label(label)}
        if s.get("state") in STATES:
            step["state"] = s["state"]
        line = clip_why(s.get("why")) if why else None
        if line is not None:
            step["why"] = line
        kind = _kind(s, loop)
        if kind is not None:
            step["kind"] = kind
        duration = _duration(s.get("duration")) \
            if step.get("state") == DONE else None
        if duration is not None:
            step["duration"] = duration
        step["marked"] = gate_marked(s, when, gate_mark_minutes)
        step["conversations"] = clip_conversations(s.get("conversations"))
        out.append(step)
    return out[-STEPS_MAX:]


def has_why(steps: list[dict]) -> bool:
    return any(isinstance(s, dict) and clip_why(s.get("why")) is not None
               for s in steps)
