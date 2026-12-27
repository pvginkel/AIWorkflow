#!/usr/bin/env python3
"""A transcript's tie: the Work Units, stages and slices it served, and which of them each of its
Launches carried out (docs/labeller-rules.md § Work Units, *How a session is tied to its unit*).

`labeller_records.Records.tie` makes one from the run records. Stdlib only.
"""

from labeller_basics import _epoch

PILOT_SLACK_S = 5.0         # a Launch's Pilot Session: created at or before its start + 5 s


class Tie:
    """What the run records (and the context) say a transcript served.

    `units` is every Work Unit its labels may name, whichever Launch names which; `unit_for`
    picks a Launch's. `anchors` are the stages it is the anchor of, `named` the slices its own
    content named (the stamp's `<named>`), `slices` the slices it serves. `stage` is an
    adoption rule's stage, or R3's phase unit. A plain class rather than a dataclass, whose
    module costs a `stamps` call its import."""

    FIELDS = ("session_id", "agent_id", "agent_type", "rule", "role", "units", "anchors",
              "adopted_group", "named", "slices", "pilot", "stage")

    def __init__(self, session_id: str, agent_id: str | None = None,
                 agent_type: str | None = None, rule: str | None = None,
                 role: str | None = None, units: tuple = (), anchors: tuple = (),
                 adopted_group: str | None = None, named: tuple = (), slices: tuple = (),
                 pilot: bool = False, stage: str | None = None, _windows=None, _stages=None,
                 _sessions=None, _fixed: str | None = None, _digest: str | None = None):
        self.session_id, self.agent_id, self.agent_type = session_id, agent_id, agent_type
        self.rule, self.role, self.units, self.anchors = rule, role, units, anchors
        self.adopted_group, self.named, self.slices = adopted_group, named, slices
        self.pilot, self.stage = pilot, stage
        self._windows = [] if _windows is None else _windows      # (start, end, key)
        self._stages = [] if _stages is None else _stages         # (created, stage_key)
        self._sessions = [] if _sessions is None else _sessions   # (created, clarification)
        self._fixed = _fixed
        self._digest = _digest      # `units`' rows' digest, where the records held it

    def __repr__(self) -> str:
        return "Tie(" + ", ".join(f"{f}={getattr(self, f)!r}" for f in self.FIELDS) + ")"

    def __eq__(self, other) -> bool:
        return type(other) is Tie and self.__dict__ == other.__dict__

    __hash__ = None

    def copy(self) -> "Tie":
        """A shallow copy, as `copy.copy` makes one, for less."""
        out = object.__new__(Tie)
        out.__dict__.update(self.__dict__)
        return out

    @property
    def is_anchor(self) -> bool:
        return bool(self.anchors)

    def unit_for(self, started_at) -> str | None:
        """The lowest Work Unit a Launch starting at `started_at` carried out (labeller-rules.md
        § Work Units, *How a session is tied to its unit*)."""
        if self.agent_id is not None:
            return None
        if self._fixed is not None:
            return self._fixed
        t = _epoch(started_at)
        if self.rule == "dispatch":
            return self._dispatch_for(t)
        if self.rule == "stage":
            return self._stage_for(t)
        return None

    def _dispatch_for(self, t: float | None) -> str | None:
        ended = [w for w in self._windows if w[1] is not None]
        running = [w for w in self._windows if w[1] is None]
        if t is None:
            return (running or ended or [(None, None, None)])[0][2]
        for start, end, key in ended:
            if (start if start is not None else end) <= t <= end:
                return key
        for start, _, key in running:
            if start is None or start <= t + PILOT_SLACK_S:
                return key
        later = sorted((w for w in ended if w[1] >= t), key=lambda w: w[1])
        if later:
            return later[0][2]
        return running[0][2] if running else None

    def _stage_for(self, t: float | None) -> str | None:
        if self._sessions and t is not None:
            cur = None
            for created, clar in self._sessions:
                if created is not None and created <= t + PILOT_SLACK_S:
                    cur = clar
            if cur:
                return self.slices[0] if self.slices else None
        if not self._stages:
            return None
        if t is None or len(self._stages) == 1:
            return self._stages[0][1]
        pick = self._stages[0][1]
        for created, key in self._stages:
            if created is not None and created <= t + PILOT_SLACK_S:
                pick = key
        return pick


# The Sessions of a conversation Pilot handed none with: one object, so that its ties are cached.
_NO_SESSIONS: tuple = ()
# A sub-agent's main thread that no run record names: all a sub-agent's tie reads of it.
_UNTIED = Tie("")
