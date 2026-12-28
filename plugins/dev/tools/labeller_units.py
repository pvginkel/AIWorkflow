#!/usr/bin/env python3
"""One slice's Work Units, compiled from its run records: their keys, kinds, nesting, attributes,
outcomes, rework, what occasioned them, measures and anchors, and the driver's Test Runs
(docs/labeller-rules.md § Work Units). Stdlib only.
"""

import json
from pathlib import Path

import labeller_index
import labeller_vocab
from labeller_basics import _ROW_JSON, _base, _digest_rows, _digest_text, _epoch, _iso
from labeller_index import CLOSE_OUT_MEASURES, _encode_chunk

_OWN_OUTCOMES = labeller_vocab.UNIT_OUTCOMES

# ---------------------------------------------------------------- the records' vocabulary

STAGE_ORDER = ("triage", "plan", "run", "close-out")
STAGE_TITLES = {"triage": "Triage", "plan": "Plan", "run": "Run", "close-out": "Close out"}
GATE_ROLES = ("gate", "doc-gate", "wrap-up-gate", "delivery-gate", "fixes-gate",
              "fixes-doc-gate")
GATE_TITLES = {"gate": "Gate", "doc-gate": "Doc gate", "wrap-up-gate": "Wrap-up gate",
               "delivery-gate": "Delivery gate", "fixes-gate": "Fixes gate",
               "fixes-doc-gate": "Fixes doc gate"}
NOT_UNITS = ("orchestrator",)
# A run state's `tail` where its steps after the phases are today's (`run_tail.TAIL`, not
# imported: it brings the driver's modules along). A run without it keeps what it was labelled.
TAIL = 2
# What Delivery can leave between a test agent's round and the next: its gate, the full test run
# it makes for origin's commits, and the test-fixers of either.
DELIVERY_ROLES = ("delivery-gate", "sweep", "test-fixer")
# labeller-rules.md § Work Units, `outcome` (t17-labeller-2.md D5, ruled 2026-11-16): a history
# word that means one of the record's six takes it; every other word the driver writes is a Unit
# Outcome of its own, declared in labeller_vocab (`UNIT_OUTCOMES`); a word in neither has none.
FOLDED_OUTCOMES: dict[str, str] = {
    "done": "done", "clean": "done",
    "signoff": "signoff", "go": "signoff",
    "issues": "issues", "critical": "issues", "findings": "issues",
    "red": "red", "green": "green",
    "question": "question", "questions": "question",
    # a code-writer's or a test agent's `action` (AIWF-266): a stop on an act outside the run,
    # the operator's as a question is
    "action": "question",
}
# The history words of a stop the operator's answer resumes: the round after one is its
# continuation, occasioned by it and never rework.
STOP_OUTCOMES = ("question", "action")


# ---------------------------------------------------------------- one slice's units

class _Slice:
    """One slice's records, and its units once compiled. A slice the blob holds unchanged
    keeps its files' reduced contents in its chunk, unread, and its head's `sessions`,
    `task_runner` and `facts` stand for them."""

    def __init__(self, spec: str, folder: str):
        self.spec, self.folder = spec, folder
        self.key = f"{spec}/{folder}"
        self.states: dict[str, dict] = {}
        self.facts: dict = {}
        self.gates: list[dict] = []
        self.sweeps: list[dict] = []
        self._compiled = None
        self._sessions: set[str] | None = None
        self._task_runner: bool | None = None
        self.sig: list = []                       # its files' keys, which its units follow
        self.reds: dict[str, dict] = {}           # rel -> its file's reduced contents
        self.cached: dict | None = None           # its units as the blob held them
        self.chunk: str | None = None             # and its chunk: their rows, its files
        self.data_dir: Path | None = None

    def take(self, rel: str, red: dict) -> None:
        self.reds[rel] = red
        t = red.get("t")
        if t == "state":
            self.states[red["stage"]] = red
        elif t == "slice":
            self.facts = red
        elif t == "gate":
            self.gates.append(red)
        elif t == "sweep":
            self.sweeps.append(red)

    def use_cache(self, head: dict, chunk: str) -> None:
        self.cached, self.chunk = head, chunk
        self._sessions = set(head["sessions"])
        self._task_runner = head["task_runner"]
        self.facts = head["facts"]

    def read_again(self) -> None:
        """Its files' reduced contents read from the data folder again, for a broken chunk."""
        self.states, self.gates, self.sweeps, self.reds = {}, [], [], {}
        for rel, *_ in self.sig:
            red = labeller_index._reduce(rel, self.data_dir / rel) if self.data_dir else None
            if red is not None:
                self.take(rel, red)

    def sessions(self) -> set[str]:
        if self._sessions is not None:
            return self._sessions
        out = set()
        for st in self.states.values():
            if st.get("orch"):
                out.add(st["orch"])
            out.update(r["session"] for r in st.get("rows") or [] if r.get("session"))
            inf = st.get("in_flight")
            if inf and inf.get("session"):
                out.add(inf["session"])
        self._sessions = out
        return out

    @property
    def task_runner(self) -> bool:
        if self._task_runner is None:
            self._task_runner = any(st.get("tasks") for st in self.states.values())
        return self._task_runner

    def compiled(self) -> "_Units":
        if self._compiled is None:
            self._compiled = _Units(self, self.cached, self.chunk if self.cached else None)
            self.cached = None
        return self._compiled

    def to_head(self) -> dict:
        return {**self.compiled().to_cache(), "sessions": sorted(self.sessions()),
                "task_runner": self.task_runner, "facts": self.facts}

    def to_chunk(self) -> str:
        """Its chunk of the blob: the one it was read from, else its units' rows and order
        and its files' reduced contents."""
        if self.chunk is None:
            self.chunk = _encode_chunk({"files": self.reds, **self.compiled().to_chunk_doc()})
        return self.chunk


def _row_start(r: dict) -> float | None:
    start = _epoch(r.get("start"))
    if start is not None:
        return start
    ts, dur = _epoch(r.get("ts")), r.get("dur")
    return ts - dur if ts is not None and dur is not None else None


def _unit(key, kind, part_of, title, **kw) -> dict:
    row = {"key": key, "kind": kind, "part_of": part_of, "occasioned_by": None,
           "rework_kind": None, "title": title, "variant": None, "role": None, "round": None,
           "outcome": None, "started_at": None, "ended_at": None, "card": None, "measures": []}
    row.update(kw)
    return row


def _measures(pairs) -> list[dict]:
    return [{"measure": m, "amount": a} for m, a in pairs if a is not None]


class _Units:
    """A slice's Work Units in an order where a unit's `part_of` and `occasioned_by` stand
    before it, with what ties and anchors read off them."""

    # What the blob's head keeps of a slice's units: what `stamps` reads. Their order, meta,
    # rows, row digests and stages' members go into the slice's chunk, read only when one of
    # them is asked for (`label`), never by `stamps`.
    CACHED = ("up", "loose", "whole", "stages", "by_session", "windows", "roles", "orch",
              "anchor", "test_runs")
    CHUNKED = ("order", "meta", "rows", "dig", "members")

    def __init__(self, sl: _Slice, cached: dict | None = None, chunk: str | None = None):
        self.slice = sl
        self._order: list[str] | None = []           # every unit's key, in order
        # key -> [kind, variant, part_of, occasioned_by, place in order]
        self._meta: dict[str, list] | None = {}
        self._json: dict[str, str] | None = {}       # key -> its row's JSON
        self._dig: dict[str, str] | None = {}        # key -> the digest of its row's JSON
        self._members: dict[str, list[str]] | None = {}   # stage key -> its units, it first
        # key -> the digest of its row and every row above it (`Records._up`), where they
        # are all this slice's; `loose` the keys of the others
        self.up: dict[str, str] = {}
        self.loose: list[str] = []
        self.whole: str = ""                         # the digest of the slice's state
        self.stages: dict[str, str] = {}             # stage key -> its members' rows' digest
        self.by_session: dict[str, str] = {}         # session -> its units' rows' digest
        self._above: dict[str, frozenset] | None = {}   # key -> those keys, while building
        self.windows: dict[str, list] = {}           # session -> [(start, end, key)]
        self.roles: dict[str, str] = {}              # session -> its first row's role
        self.orch: dict[str, list] = {}              # session -> [(created, stage key)]
        self.anchor: dict[str, str] = {}             # stage key -> anchor session
        self.test_runs: dict[str, list] = {}         # stage key -> driver Test Runs
        self._rows: dict[str, dict] = {}
        self._pending: list = []                     # units added before the chunk is read
        self._added: dict[str, str] = {}             # their row digests
        self.chunk = chunk
        if cached is not None:
            for name in self.CACHED:
                setattr(self, name, cached[name])
            self._order = self._meta = self._json = self._dig = self._members = None
        else:
            self._build()
            meta, up = self._meta, self.up
            self.whole = _digest_rows([self._dig[k] for k in self._order
                                       if meta[k][0] != "stage" or meta[k][1] in ("plan", "run")])
            self.loose = [k for k in self._order if k not in up]
            self.stages = {st: _digest_rows(sorted({up[k] for k in keys}))
                           for st, keys in self._members.items() if all(k in up for k in keys)}
            for sid in {*self.windows, *self.orch}:
                keys = [w[2] for w in self.windows.get(sid, ())] + \
                    [st for _, st in self.orch.get(sid, ())]
                if keys and all(k in up for k in keys):
                    self.by_session[sid] = _digest_rows(sorted({up[k] for k in keys}))
        self._above = None

    def to_cache(self) -> dict:
        return {name: getattr(self, name) for name in self.CACHED}

    def to_chunk_doc(self) -> dict:
        return {"order": self.order, "meta": self.meta, "rows": self.json, "dig": self.dig,
                "members": self.members}

    order = property(lambda self: self._open() or self._order)
    meta = property(lambda self: self._open() or self._meta)
    json = property(lambda self: self._open() or self._json)
    dig = property(lambda self: self._open() or self._dig)
    members = property(lambda self: self._open() or self._members)

    def _open(self) -> None:
        """The chunk read, once: the units' order, meta, rows, row digests and members; a
        broken one is built again from the slice's files."""
        if self._order is not None:
            return
        doc = labeller_index._decode_chunk(self.chunk)
        types = (("order", list), ("meta", dict), ("rows", dict), ("dig", dict),
                 ("members", dict))
        if isinstance(doc, dict) and all(isinstance(doc.get(k), t) for k, t in types) and \
                set(doc["order"]) == set(doc["meta"]) == set(doc["rows"]) == set(doc["dig"]) \
                and all(k in doc["dig"] for k in self.up):
            got = doc
        else:
            self.slice.read_again()
            got = _Units(self.slice).to_chunk_doc()
        self._order, self._meta, self._json = got["order"], got["meta"], got["rows"]
        self._dig, self._members = got["dig"], got["members"]
        for row, stage_key in self._pending:
            self._place(row, _ROW_JSON(row), stage_key)
        self._pending = []

    def has(self, key: str) -> bool:
        if self._order is None:
            return key in self.up or key in self._added or key in self.loose
        return key in self._dig

    def digest_of(self, key: str) -> str:
        return self._added.get(key) or self.dig[key]

    def row(self, key: str) -> dict | None:
        if key not in self._rows:
            if not self.has(key):
                return None
            self._rows[key] = json.loads(self.json[key])
        return self._rows[key]

    def _place(self, row: dict, text: str, stage_key: str | None) -> None:
        key = row["key"]
        if key in self._meta:
            return
        self._order.append(key)
        self._meta[key] = [row["kind"], row["variant"], row["part_of"], row["occasioned_by"],
                           len(self._order) - 1]
        self._json[key] = text
        self._dig[key] = _digest_text(text)
        if stage_key is not None:
            self._members.setdefault(stage_key, []).append(key)

    def _add(self, row: dict, stage_key: str | None) -> dict:
        key = row["key"]
        text = _ROW_JSON(row)
        if self._order is None:
            self._pending.append((row, stage_key))
            self._added[key] = _digest_text(text)
        else:
            self._place(row, text, stage_key)
        if self._above is not None:
            above = [x for x in (row["part_of"], row["occasioned_by"]) if x]
            if all(x in self._above for x in above):
                closure = {key}.union(*(self._above[x] for x in above))
                self._above[key] = frozenset(closure)
                self.up[key] = _digest_rows(sorted(self._dig[x] for x in closure))
        self._rows[key] = row
        return row

    def _build(self) -> None:
        spans = {stage: self._span(st) for stage in ("plan", "run")
                 if (st := self.slice.states.get(stage)) is not None}
        self._add(self._slice_row(spans), None)
        for stage, span in spans.items():
            self._add_stage(stage, *span)

    @staticmethod
    def _span(st: dict) -> tuple[float | None, float | None, bool]:
        """A stage's start, its end where it is done, and whether it is."""
        end = None
        if st.get("done"):
            ex = st.get("exit") or {}
            rows = st.get("rows") or []
            end = _epoch(ex.get("ts")) if ex.get("code") == 0 else None
            if end is None and rows:
                end = _epoch(rows[-1].get("ts"))
        return _epoch(st.get("created_at")), end, bool(st.get("done"))

    def _slice_row(self, spans: dict[str, tuple]) -> dict:
        facts = self.slice.facts
        starts = [created for created, _, _ in spans.values() if created is not None]
        _, end, done = spans.get("run", (None, None, False))
        plan = facts.get("plan") or {}
        return _unit(
            self.slice.key, "slice", None, facts.get("title") or self.slice.folder,
            card=facts.get("card"), started_at=_iso(min(starts) if starts else None),
            ended_at=_iso(end) if done else None, outcome="done" if done else None,
            measures=_measures([("planned_phases", plan.get("phases")),
                                ("acceptance_criteria", plan.get("acceptance_criteria"))]))

    def _add_stage(self, stage: str, created: float | None, end: float | None,
                   done: bool) -> None:
        """A stage's unit, those of its history, and the session that anchors it."""
        sl = self.slice
        st, st_key = sl.states[stage], f"{sl.key}|{stage}"
        co = (sl.facts.get("close_out") or {}) if stage == "run" else {}
        self._add(_unit(st_key, "stage", sl.key, STAGE_TITLES[stage], variant=stage,
                        started_at=_iso(created), ended_at=_iso(end) if done else None,
                        outcome="done" if done else None,
                        measures=_measures((m, co.get(k)) for k, m in CLOSE_OUT_MEASURES)),
                  st_key)
        if st.get("orch"):
            self.orch.setdefault(st["orch"], []).append((created, st_key))
            self.anchor[st_key] = st["orch"]
        self._history(stage, st_key, st)
        if st_key not in self.anchor:
            first = next((r["session"] for r in st.get("rows") or [] if r.get("session")), None)
            if first:
                self.anchor[st_key] = first

    def _history(self, stage: str, st_key: str, st: dict) -> None:
        history = _History(self, stage, st_key, st)
        if stage == "run":
            history.add_phases()
        history.add_rows()

    @staticmethod
    def _outcome(r: dict) -> str | None:
        word = r["outcome"]
        return FOLDED_OUTCOMES.get(word) or (word if word in _OWN_OUTCOMES else None)

    def stage_keys(self) -> list[str]:
        return list(self.members)

    def close_out_row(self, stage: str) -> dict:
        """An old slice's triage or close-out stage, which no state file records."""
        key = f"{self.slice.key}|{stage}"
        if not self.has(key):
            self._add(_unit(key, "stage", self.slice.key, STAGE_TITLES[stage], variant=stage),
                      None)
        return self.row(key)


class _History:
    """The units of one stage's history: a run's phases, then each row and the round in flight, in
    their order. What occasioned a round, and whether it is rework, is read off the rows before
    it."""

    def __init__(self, units: _Units, stage: str, key: str, st: dict):
        self.units, self.slice = units, units.slice
        self.stage, self.key, self.st = stage, key, st
        self.rows: list[dict] = st.get("rows") or []
        self.appended = set(st.get("appended") or [])
        self.tail = st.get("tail") == TAIL
        self.completion = self._completion()
        self.triples: dict[tuple, int] = {}
        self.role_counts: dict[tuple, int] = {}
        self.last: dict[str | None, tuple[str, str | None]] = {}
        self.seen: dict[str | None, list[tuple[str, dict]]] = {}     # phase -> [(key, row)]
        self.sweep_n = 0
        self.sweeps_by_run = {s.get("run"): s for s in self.slice.sweeps}
        self.gate_files = {(g.get("phase"), g.get("role"), g.get("ts")): g
                           for g in self.slice.gates}

    def _completion(self) -> int | None:
        """The place of a run's completion consult where its row does not say so: the first consult
        outside the phases, which names no site."""
        if self.stage != "run":
            return None
        first = next((i for i, r in enumerate(self.rows)
                      if r["role"] == "consult" and r["phase"] is None), None)
        return first if first is not None and not self.rows[first]["site"] else None

    # -- the phases

    def add_phases(self) -> None:
        st = self.st
        phase_rows: dict[str | None, list[dict]] = {}
        for r in self.rows:
            phase_rows.setdefault(r["phase"], []).append(r)
        for pid in self._phases():
            info = (st.get("phases") or {}).get(pid) or {}
            mine = phase_rows.get(pid) or []
            first = next((r for r in mine if r["role"] not in GATE_ROLES), None) or (
                mine[0] if mine else None)
            merged = info.get("status") == "merged"
            self.units._add(_unit(
                f"{self.key}|P{pid}", "phase", self.key,
                (st.get("labels") or {}).get(pid) or f"P{pid}",
                started_at=_iso(_row_start(first)) if first else None,
                ended_at=_iso(_epoch(mine[-1]["ts"])) if merged and mine else None,
                outcome="done" if merged else None), self.key)

    def _phases(self) -> list[str]:
        """The run's phases: the plan's in their order, then those that its state, a row or the
        round in flight alone names."""
        order = list(self.st.get("known") or [])
        named = [*(self.st.get("phases") or {}), *(r["phase"] for r in self.rows),
                 (self.st.get("in_flight") or {}).get("phase")]
        for pid in named:
            if pid is not None and pid not in order:
                order.append(pid)
        return order

    # -- the rows

    def add_rows(self) -> None:
        for i, r in enumerate(self.rows):
            self._add_row(r, i, _row_start(r), _epoch(r.get("ts")))
        inf = self.st.get("in_flight")
        if inf:
            self._add_row({
                "ts": None, "start": inf.get("start"), "dur": None, "phase": inf.get("phase"),
                "role": inf.get("role") or "unknown", "round": inf.get("round"),
                "outcome": None, "session": inf.get("session"), "kind": inf.get("kind"),
                "site": inf.get("site"), "findings": None}, None, _epoch(inf.get("start")), None)

    def _add_row(self, r: dict, i: int | None, start: float | None, end: float | None) -> None:
        """One row's unit; `i` is its place in the history, None for the round in flight."""
        role, phase = r["role"], r["phase"]
        if role not in NOT_UNITS:
            if role == "sweep" and self.stage == "run":
                key = self._add_sweep(r, start, end)
            elif role in GATE_ROLES:
                key = self._add_gate(r, start, end)
            else:
                key = self._add_dispatch(r, i, start, end)
            self.seen.setdefault(phase, []).append((key, r))
        self.last[phase] = (role, r["outcome"])

    def _above(self, phase: str | None) -> str:
        """The unit a row is part of: its phase's, else the stage's."""
        return f"{self.key}|P{phase}" if phase is not None else self.key

    def _key_of(self, r: dict) -> tuple[str, int | None]:
        """A round's key and its number, counted where its row has none."""
        rnd = r["round"]
        if rnd is None:
            rc = (r["phase"], r["role"])
            self.role_counts[rc] = self.role_counts.get(rc, 0) + 1
            rnd = self.role_counts[rc]
        t = (r["phase"], r["role"], rnd)
        self.triples[t] = self.triples.get(t, 0) + 1
        n = self.triples[t]
        return f"{self._above(r['phase'])}|{r['role']}|{rnd}" + (f".{n}" if n > 1 else ""), rnd

    def _add_sweep(self, r: dict, start: float | None, end: float | None) -> str:
        self.sweep_n += 1
        key = f"{self.key}|sweep|{self.sweep_n}"
        # The run's own number, which one that stopped the run took without a row. An older run
        # keeps the place it was labelled by.
        n = (r["round"] or self.sweep_n) if self.tail else self.sweep_n
        title = f"Gate sweep {n}" if not self.tail else \
            "Full test run" + (f" {n}" if n > 1 else "")
        self.units._add(_unit(key, "sweep", self.key, title, round=n,
                              outcome=self.units._outcome(r), started_at=_iso(start),
                              ended_at=_iso(end)), self.key)
        rec = self.sweeps_by_run.get(n)
        if rec is not None:
            self.units.test_runs.setdefault(self.key, []).extend(
                _sweep_runs(rec, key, start, end))
        return key

    def _add_gate(self, r: dict, start: float | None, end: float | None) -> str:
        role, phase = r["role"], r["phase"]
        key, rnd = self._key_of(r)
        self.units._add(_unit(key, "gate", self._above(phase),
                              f"{GATE_TITLES.get(role, role)} {rnd}", variant=role, round=rnd,
                              outcome=self.units._outcome(r), started_at=_iso(start),
                              ended_at=_iso(end)), self.key)
        rec = self.gate_files.get((phase, role, r.get("ts")))
        if rec is not None:
            info = ((self.slice.states["run"].get("phases") or {}).get(phase) or {}) \
                if phase is not None and "run" in self.slice.states else {}
            repo = _base(info.get("root")) or _base(info.get("target"))
            self.units.test_runs.setdefault(self.key, []).extend(
                _gate_runs(rec, key, repo, start, end))
        return key

    def _add_dispatch(self, r: dict, i: int | None, start: float | None,
                      end: float | None) -> str:
        role = r["role"]
        key, rnd = self._key_of(r)
        reviews = role in ("code-reviewer", "plan-reviewer") and i is not None
        self.units._add(_unit(
            key, "dispatch", self._above(r["phase"]), f"{role} {rnd}",
            variant=r["kind"] or r["site"], role=role, round=r["round"] or rnd,
            outcome=self.units._outcome(r) if i is not None else None,
            started_at=_iso(start), ended_at=_iso(end),
            occasioned_by=self._occasion(r), rework_kind=self._rework(r, i),
            measures=_measures([("review_findings", self._findings(r))]) if reviews else []),
            self.key)
        if r.get("session"):
            self.units.windows.setdefault(r["session"], []).append((start, end, key))
            self.units.roles.setdefault(r["session"], role)
        return key

    def _findings(self, r: dict) -> int | None:
        """How many findings a review has: by its row, else by the slice's record."""
        if r["findings"] is not None:
            return r["findings"]
        rnd, facts = str(r["round"]), self.slice.facts
        if r["role"] == "code-reviewer":
            return ((facts.get("crf") or {}).get(str(r["phase"])) or {}).get(rnd)
        if r["role"] == "plan-reviewer":
            return (facts.get("prf") or {}).get(rnd)
        return None

    # -- what the rows before a round say of it

    def _back(self, phase: str | None, pred) -> str | None:
        """The unit of the latest row of `phase` that `pred` holds for."""
        for k, r in reversed(self.seen.get(phase) or []):
            if pred(r):
                return k
        return None

    def _red_gate(self, phase: str | None) -> str | None:
        return self._back(phase, lambda x: x["role"] in GATE_ROLES and x["outcome"] == "red")

    def _before(self, role: str, phase: str | None) -> dict | None:
        """The row before a round of `role` in its phase; before a test agent's round, what
        Delivery did since the last one is passed over."""
        over = DELIVERY_ROLES if self.tail and role == "test-agent" else ()
        return next((r for _, r in reversed(self.seen.get(phase) or [])
                     if r["role"] not in over), None)

    def _red_unit(self, run: int | str | None) -> str | None:
        """The unit of a red run as a red phase's or a test-fixer's record names it
        (`red_run.plan`, `delivery_gate._gate_row`): a full test run by its number, which its
        row has as `round` whatever its place, or one of Delivery's by its name. That is
        its gate, the last red run of it, or a build, which has no unit."""
        if isinstance(run, int):
            return self._back(None, lambda x: x["role"] == "sweep" and x["round"] == run)
        if run is not None and run.endswith(" gate"):
            return self._back(None, lambda x: x["role"] == "delivery-gate"
                              and x["outcome"] == "red")
        return None

    def _occasion(self, r: dict) -> str | None:
        """The unit that a round was started for."""
        role, phase = r["role"], r["phase"]
        prev = self._before(role, phase)
        stop = self._answered_stop(r, prev)
        if stop:
            return stop
        if role == "code-writer":
            return self._writers_occasion(phase, r["kind"], prev)
        if role == "test-fixer":
            return self._fixers_occasion(r)
        if role == "doc-writer" and (r["round"] or 1) > 1:
            # a later run of the docs, for what merged since the one before it
            pid = (self.st.get("docs") or {}).get(str(r["round"]))
            return f"{self.key}|P{pid}" if self.units.has(f"{self.key}|P{pid}") else None
        if role == "consult" and phase is not None:
            return self._back(phase, lambda x: x["role"] == "code-reviewer")
        if role == "plan-writer" and (r["round"] or 1) > 1:
            return self._back(None, lambda x: x["role"] == "plan-reviewer")
        return None

    def _answered_stop(self, r: dict, prev: dict | None) -> str | None:
        """The round of the same role that stopped on the operator, where this one goes on from
        the answer."""
        role = r["role"]
        if not (role.endswith("-writer") or role == "test-agent"):
            return None
        if r["kind"] == "ruling" or (prev is not None and prev["role"] == role
                                     and prev["outcome"] in STOP_OUTCOMES):
            return self._back(r["phase"], lambda x: x["role"] == role
                              and x["outcome"] in STOP_OUTCOMES)
        return None

    def _writers_occasion(self, phase: str | None, kind: str | None,
                          prev: dict | None) -> str | None:
        """What a code-writer's round fixes: a review's findings, a red gate or a red run. A row
        with no kind goes by the row before it."""
        if kind == "review-fix" or (kind is None and prev is not None
                                    and prev["role"] == "code-reviewer"
                                    and prev["outcome"] == "issues"):
            # a phase's own review, or the slice review (0.10.145)
            # whose fix phase this is
            return (self._back(phase, lambda x: x["role"] == "code-reviewer")
                    or self._back(None, lambda x: x["role"] == "code-reviewer"))
        if kind == "gate-fix" or (kind is None and prev is not None and (
                (prev["role"] in GATE_ROLES and prev["outcome"] == "red")
                or prev["role"] == "test-fixer")):
            return self._red_gate(phase)
        if kind == "red-fix":
            return self._red_unit((self.st.get("reds") or {}).get(phase))
        return None

    def _fixers_occasion(self, r: dict) -> str | None:
        """The red a test-fixer was given: its phase's gate, or a run after the phases."""
        if r["phase"] is not None:
            return self._red_gate(r["phase"])
        red = (self.st.get("fixers") or {}).get(str(r["round"]))
        return self._red_unit(red) if red else self._back(None, lambda x: x["role"] == "sweep")

    def _rework(self, r: dict, i: int | None) -> str | None:
        if self.stage != "run":
            return None
        role, phase = r["role"], r["phase"]
        if role == "consult":
            if r["site"]:
                return "consult" if r["site"] == "completion" else "rework"
            return "consult" if i is not None and i == self.completion else "rework"
        if phase is not None and phase in self.appended:
            return "rework"
        prev = self.last.get(phase)
        if self.tail and role == "test-agent" and (was := self._before(role, phase)):
            prev = (was["role"], was["outcome"])
        cont = prev is not None and prev[0] == role and prev[1] in (*STOP_OUTCOMES, "blocked")
        return "rework" if (r["round"] or 0) >= 2 and not cont else None


def _count_runs(counts, key: str, repo: str | None, started, ended) -> list[dict]:
    """The Test Runs of a record's kept counts (D7): one per suite, `tests` its count."""
    return [{"work_unit": key, "suite": f"{c_repo or repo}/{component}/test",
             "passed": passed, "tests": tests, "retries_allowed": None,
             "started_at": _iso(started), "ended_at": _iso(ended)}
            for c_repo, component, tests, passed in counts or []]


def _sweep_runs(rec: dict, key: str, start, end) -> list[dict]:
    """A sweep's Test Runs: one per suite a `verb: test` result that ran in the sweep itself
    counted."""
    out = []
    ended = _epoch(rec.get("ran_at")) or end
    for r in rec.get("results") or []:
        if r.get("verb") != "test" or r.get("outcome") not in ("green", "red") or r.get("reused"):
            continue
        dur = r.get("dur")
        started = ended - dur if ended is not None and dur is not None else start
        out.extend(_count_runs(r.get("counts"), key, r.get("repo"), started, ended))
    return out


def _gate_runs(rec: dict, key: str, repo: str | None, start, end) -> list[dict]:
    """A gate's Test Runs: a phase gate's one per suite a `projects` entry's tests counted, a
    stage gate's one per suite its record counted."""
    started, ended = _epoch(rec.get("start")) or start, _epoch(rec.get("ts")) or end
    out = _count_runs(rec.get("counts"), key, rec.get("repo") or repo, started, ended)
    for project, outcome, *counts in rec.get("projects") or []:
        if outcome not in ("green", "red") or project in (None, "spec_check", "migration_check"):
            continue
        out.extend(_count_runs(counts[0] if counts else None, key, repo, started, ended))
    return out


# What the blob's head holds of each slice.
_HEAD = (*_Units.CACHED, "sessions", "task_runner", "facts")


# What the blob's head holds of each slice.
_HEAD = (*_Units.CACHED, "sessions", "task_runner", "facts")
