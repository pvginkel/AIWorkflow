"""labeller_records.py — the run records as the labeller reads them.

Part 2 of the labeller (`docs/labeller-rules.md` § Modules and build parts): `Records`, every slice
of the data folder with what ties a conversation and a transcript to its Work Units, the groups and
the adoption rules, and the stamp's record inputs. It reads the data folder alone
(`runner-state.md` § The run records) and writes nothing anywhere.

The rest of the part stands beside it: the index of the files and its opaque blob in
`labeller_index.py`, a slice's Work Units and the driver's Test Runs in `labeller_units.py`, the tie
in `labeller_ties.py`, and what a transcript's own content holds for the adoption rules in
`labeller_facts.py`.

    records, blob = Records.load(data_dir, blob)     # blob: the last answer's, or None
    records.use_pilot(request.get("pilot"))          # the request's `pilot` header
    tie = records.tie(conversation, transcript)
    tie.unit_for(launch_started_at)                   # the Launch's unit key, or None
    records.unit_rows(keys) / records.stage_rows(stage_key) / records.test_runs(stage_key)
    records.stamp_inputs(tie, conversation) / records.stamp(tie, conversation)

The operator's rulings on the driver's Test Runs and R5 (t17-labeller-2.md D7, D8) each sit
in one constant below.
"""

import re
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))

import labeller_index  # noqa: E402
from labeller_basics import _digest, _digest_rows, _epoch  # noqa: E402
from labeller_index import _decode_blob, _encode_blob, _walk  # noqa: E402
from labeller_ties import _NO_SESSIONS, _UNTIED, Tie  # noqa: E402
from labeller_units import _HEAD, _Slice, _Units  # noqa: E402

# ---------------------------------------------------------------- the rulings' switches

# The driver's Test Runs: a gate's and a sweep's record gives one per suite whose test count the
# driver kept (`test_counts`; t17-labeller-2.md D7, ruled 2026-11-16); one without gives none.
DRIVER_TEST_RUNS = True

# R5, the old slices' triage sessions (t17-labeller-2.md D8, ruled 2026-11-16): an interactive
# session no other rule ties files the adopted slices whose filing commit (`slice.json`'s
# `filing_commit`, the seed's) its own `git commit`s name, and is tied to one of them.
TRIAGE_SESSIONS = True
R5_NEEDLE = 50              # the subject's first normalised characters a commit's text holds
R5_MIN_NEEDLE = 12          # a shorter subject names nothing
R5_WINDOW_S = 2 * 86400     # within two days of the filing commit's author time

# ---------------------------------------------------------------- the stamp, and a tie's patterns

STAMP_FORMAT = "1"
PILOT_BRIEF_RE = re.compile(r"^\s*/dev:(plan|run)-slice\s+(\S+)")
SLICE_FOLDER_RE = re.compile(r"^\d+[a-z]?_")
FOLDER_RE = re.compile(r"(?:([A-Za-z]+Specs)/slices/(?:[a-z]+/)?)?\b(\d{3}[a-z]?_[a-z0-9_]+)")
SLICE_NO_RE = re.compile(r"\bslice\s+#?(\d{1,3}[a-z]?)\b", re.I)
CLOSE_OUT_RE = re.compile(r"close[- ]?out", re.I)
CLOSE_OUT_CMD_RE = re.compile(r"/(?:dev:)?close-out\s+(\S+)")
NAME_SAFE_RE = re.compile(r"[^A-Za-z0-9_.-]")
# A headless session's first prompt -> (stage, role) of a discarded attempt (R3).
R3_ROLES = (
    (re.compile(r"completing the plan|plan-reviewer (?:did not sign off|signed off)|"
                r"plan-reviewer's findings"), "plan", "plan-writer"),
    (re.compile(r"Review the plan"), "plan", "plan-reviewer"),
    (re.compile(r"Execute phase P?(\w+)|resolving review findings for phase P?(\w+)"),
     "run", "code-writer"),
    (re.compile(r"(?:Re-review phase|Review the complete branch diff for phase) P?(\w+)|"
                r"Review the complete branch|Review what slice|Re-review slice"),
     "run", "code-reviewer"),
    (re.compile(r"The phases of slice|\bconsult"), "run", "consult"),
)


# ---------------------------------------------------------------- the records

class Records:
    """Every slice of the data folder, the groups and the projects' file-class rules."""

    def __init__(self, data_dir: Path, files: dict, cached: dict | None = None):
        """`files` maps each records file to its [size, mtime_ns, ino, reduced contents]; a
        slice's file whose contents its chunk holds has 0 for them, and `cached` maps such a
        slice to (its files' keys, its head, its chunk)."""
        self.data_dir = data_dir
        self.slices: dict[str, _Slice] = {}
        self.group_files: dict[str, dict] = {}
        self.project_rules: dict[str, list] = {}
        self._by_session: dict[str, list[str]] = {}
        self._pilot: frozenset = frozenset()
        self._cache: dict = {}
        self._ups: dict[str, frozenset] = {}
        self._digs: dict[str, str] = {}             # key -> its row's digest, as _up meets it
        self._finds: dict = {}
        self._numbers: dict[str, dict] = {}         # spec repo -> (number, letter) -> slice
        self._folders: dict[str, dict[str, str]] = {}
        self._take_chunks(cached or {}, self._take_files(files))
        for key, sl in self.slices.items():
            for sid in sl.sessions():
                self._by_session.setdefault(sid, []).append(key)
            self._folders.setdefault(sl.spec, {})[sl.folder] = key

    def _take_files(self, files: dict) -> dict[str, list[str]]:
        """Every records file handed to its slice, or kept as a spec repo's groups or a project's
        rules. Gives the files whose contents their slice's chunk holds, by the slice."""
        lazy: dict[str, list[str]] = {}
        for rel in sorted(files):
            red = files[rel][3]
            if red is None:
                continue
            if red == 0 or red.get("t") in ("state", "slice", "gate", "sweep"):
                sl = self._slice_of(rel)
                sl.sig.append([rel, *files[rel][:3]])
                if red != 0:
                    sl.take(rel, red)
                else:
                    lazy.setdefault(sl.key, []).append(rel)
            elif red.get("t") == "groups":
                self.group_files[red["spec_repo"]] = red
            elif red.get("t") == "project":
                self.project_rules[red.get("repo") or Path(rel).stem] = red["rules"]
        return lazy

    def _slice_of(self, rel: str) -> _Slice:
        """The slice that a records file is of, made at its first one."""
        _, spec, folder, *_ = rel.split("/")
        sl = self.slices.get(f"{spec}/{folder}")
        if sl is None:
            sl = self.slices[f"{spec}/{folder}"] = _Slice(spec, folder)
            sl.data_dir = self.data_dir
        return sl

    def _take_chunks(self, cached: dict, lazy: dict[str, list[str]]) -> None:
        """What the blob holds of each slice: its units, where no file of it changed, else the
        contents of the files that did not."""
        for key, sl in self.slices.items():
            prev = cached.get(key)
            if prev is not None and prev[0] == sl.sig:
                sl.use_cache(prev[1], prev[2])
            elif key in lazy:
                self._take_unchanged(sl, lazy[key], prev)

    def _take_unchanged(self, sl: _Slice, rels: list[str], prev: tuple | None) -> None:
        """A slice whose files changed: the unchanged ones' contents from its old chunk, else from
        the data folder."""
        doc = labeller_index._decode_chunk(prev[2]) if prev is not None else None
        held = doc.get("files") if isinstance(doc, dict) else None
        held = held if isinstance(held, dict) else {}
        for rel in rels:
            red = held.get(rel)
            red = red if isinstance(red, dict) else labeller_index._reduce(
                rel, self.data_dir / rel)
            if red is not None:
                sl.take(rel, red)

    # -- loading

    @classmethod
    def load(cls, data_dir, blob=None) -> tuple["Records", str | None]:
        """The records of `data_dir`, and the blob to hand back next time. Only the files whose
        size, mtime_ns or inode differ from the blob's are read again; a missing, stale or
        foreign blob is rebuilt."""
        data_dir = Path(data_dir)
        old, old_units, old_chunks = _decode_blob(blob, data_dir)
        found = _walk(data_dir)
        files: dict[str, list] = {}
        changed = len(old) != len(found) or not old
        for rel, (path, key) in found.items():
            prev = old.get(rel)
            if isinstance(prev, list) and len(prev) == 4 and prev[:3] == key:
                files[rel] = prev
            else:
                files[rel] = [*key, labeller_index._reduce(rel, path)]
                changed = True
        cached = {}
        for key, prev in old_units.items():
            if isinstance(prev, list) and len(prev) == 2 and isinstance(prev[1], dict) and \
                    key in old_chunks and all(n in prev[1] for n in _HEAD):
                cached[key] = (prev[0], prev[1], old_chunks[key])
        records = cls(data_dir, files, cached)
        if any(sl.cached is None for sl in records.slices.values()) or \
                len(cached) != len(records.slices):
            changed = True
        if not changed:
            return records, blob
        heads = {key: [sl.sig, sl.to_head()] for key, sl in records.slices.items()}
        chunks = {key: sl.to_chunk() for key, sl in records.slices.items()}
        out = {rel: [*v[:3], 0] if v[3] is not None and rel.startswith("runs/") else v
               for rel, v in files.items()}
        return records, _encode_blob(out, heads, chunks, data_dir)

    def use_pilot(self, pilot) -> "Records":
        """The request's `pilot` header (or the list of its conversations): only the adoption
        rule and the stamp's Pilot bit read it."""
        if isinstance(pilot, dict):
            pilot = pilot.get("conversations")
        if pilot is self._pilot:
            return self
        ids = pilot if isinstance(pilot, frozenset) and all(type(c) is str for c in pilot) \
            else frozenset(str(c) for c in pilot or [])
        if ids != self._pilot:
            self._pilot = ids
            self._cache = {}
        return self

    # -- what other parts read

    @property
    def spec_repos(self) -> set[str]:
        """Every spec repo the records name: the `runs/` folders and the groups' `spec_repo`."""
        return {sl.spec for sl in self.slices.values()} | set(self.group_files)

    @property
    def spec_digest(self) -> str:
        """The digest of `spec_repos`, which every stamp covers: where a `git add -A` breaches
        `no_git_add_all` (D10) is a label of any transcript."""
        got = self.__dict__.get("_spec_dig")
        if got is None:
            got = self._spec_dig = _digest(sorted(self.spec_repos))
        return got

    def _units(self, slice_key: str) -> _Units | None:
        sl = self.slices.get(slice_key)
        return sl.compiled() if sl is not None else None

    def _row(self, key: str) -> dict | None:
        slice_key = key.split("|", 1)[0]
        units = self._units(slice_key)
        if units is None:
            return None
        row = units.row(key)
        if row is None and key.count("|") == 1 and key.endswith(("|close-out", "|triage")):
            row = units.close_out_row(key.rsplit("|", 1)[1])
        return row

    def _up(self, key: str) -> frozenset:
        """The unit and every unit above it through `part_of` and `occasioned_by`; empty for
        a key no unit has. Each unit's is taken once per load."""
        memo = self._ups
        if key in memo:
            return memo[key]
        stack, path = [key], []
        while stack:
            k = stack[-1]
            if k in memo:
                stack.pop()
                continue
            units = self._units(k.split("|", 1)[0])
            if units is None or (not units.has(k) and self._row(k) is None):
                memo[k] = frozenset()
                stack.pop()
                continue
            _, _, part_of, occ, _ = units.meta[k]
            above = [x for x in (part_of, occ) if x and x != k]
            todo = [x for x in above if x not in memo]
            if todo and k not in path:
                path.append(k)
                stack.extend(todo)
                continue
            out = {k}
            for x in above:
                out.update(memo.get(x, ()))
            memo[k] = frozenset(out)
            self._digs[k] = units.digest_of(k)
            stack.pop()
        return memo[key]

    def _closure(self, keys) -> list[str]:
        """The keys and every unit above them through `part_of` and `occasioned_by`, in an
        order where each unit's `part_of` and `occasioned_by` stand before it."""
        want: set[str] = set()
        for k in keys:
            if k:
                want |= self._up(k)

        def place(k: str) -> tuple[str, int]:
            slice_key = k.split("|", 1)[0]
            return slice_key, self._units(slice_key).meta[k][4]
        return sorted(want, key=place)

    def unit_rows(self, keys) -> list[dict]:
        """The whole row of every unit `keys` names and of every unit above them, ordered."""
        return [dict(self._row(k)) for k in self._closure(keys)]

    def stage_rows(self, stage_key: str) -> list[dict]:
        """An anchor's units: every unit of the stage, and the slice above it, ordered."""
        units = self._units(stage_key.split("|", 1)[0])
        if units is None:
            return []
        return self.unit_rows(units.members.get(stage_key) or [stage_key])

    def test_runs(self, stage_key: str) -> list[dict]:
        """The driver's Test Runs of a stage, which its anchor carries (D7)."""
        if not DRIVER_TEST_RUNS:
            return []
        return self.driver_test_runs(stage_key)

    def driver_test_runs(self, stage_key: str) -> list[dict]:
        """The driver's Test Runs of a stage, whatever `DRIVER_TEST_RUNS` says."""
        units = self._units(stage_key.split("|", 1)[0])
        return [dict(t) for t in (units.test_runs.get(stage_key) or [])] if units else []

    # -- the groups and adoption

    def _find(self, spec: str | None, ref: str | None) -> str | None:
        """A slice of one spec repo by its folder name, its path, or its number."""
        k = (spec, ref)
        if k not in self._finds:
            self._finds[k] = self._find_now(spec, ref)
        return self._finds[k]

    def _find_now(self, spec: str | None, ref: str | None) -> str | None:
        folders = self._folders.get(spec or "")
        if not folders or not ref:
            return None
        a = ref.strip().rstrip("/").split("/")[-1]
        if a in folders:
            return folders[a]
        m = re.match(r"(\d+)([a-z]?)(?:_|$)", a)
        if not m:
            return None
        numbers = self._numbers.get(spec)
        if numbers is None:
            numbers = self._numbers[spec] = {}
            for name, key in sorted(folders.items()):
                fm = re.match(r"(\d+)([a-z]?)_", name)
                if fm:
                    numbers.setdefault((int(fm.group(1)), fm.group(2)), key)
        return numbers.get((int(m.group(1)), m.group(2)))

    def adopted(self, slice_key: str) -> bool:
        """A slice of a spec repo with a groups file, run by no task runner and by no Pilot
        session (labeller-rules.md § Work Units, *The groups*)."""
        cache = self._cache.setdefault("adopted", {})
        if slice_key not in cache:
            sl = self.slices.get(slice_key)
            cache[slice_key] = bool(
                sl is not None and sl.spec in self.group_files and not sl.task_runner
                and not (sl.sessions() & self._pilot))
        return cache[slice_key]

    def pilot_ran(self, slice_key: str) -> bool:
        if not self._pilot:
            return False
        cache = self._cache.setdefault("pilot_ran", {})
        if slice_key not in cache:
            sl = self.slices.get(slice_key)
            cache[slice_key] = bool(sl is not None and sl.sessions() & self._pilot)
        return cache[slice_key]

    def groups(self) -> list[dict]:
        """The groups `vocabularies` declares: each groups file's projects, then a group of its
        own for each adopted slice no project lists. A key is `<SpecRepo>/<lowest folder>`."""
        if "groups" in self._cache:
            return self._cache["groups"]
        out, group_of = [], {}
        for spec in sorted(self.group_files):
            for p in self.group_files[spec].get("projects") or []:
                grp = self._project_group(spec, p, group_of)
                if grp is None:
                    continue
                for key in grp["slices"]:
                    group_of[key] = grp["key"]
                out.append(grp)
            for folder, key in sorted(self._folders.get(spec, {}).items()):
                if key in group_of or not self.adopted(key):
                    continue
                grp = {"key": key, "spec_repo": spec,
                       "name": self.slices[key].facts.get("title") or folder, "summary": None,
                       "slices": [key]}
                group_of[key] = key
                out.append(grp)
        self._cache["groups"] = out
        self._cache["group_of"] = group_of
        return out

    def _project_group(self, spec: str, p: dict, group_of: dict[str, str]) -> dict | None:
        """One project of a groups file as a group: the adopted slices it lists that no group
        before it has; None where that leaves none."""
        refs = p.get("slices") or []
        found = [self._find(spec, ref) for ref in refs]
        members = [key for key in found if key and key not in group_of and self.adopted(key)]
        if not members:
            return None
        lowest = min(key.split("/", 1)[1] if key else str(ref).rstrip("/").rsplit("/", 1)[-1]
                     for ref, key in zip(refs, found, strict=True))
        return {"key": f"{spec}/{lowest}", "spec_repo": spec, "name": p.get("name") or lowest,
                "summary": p.get("summary"), "slices": members}

    def group_of(self, slice_key: str) -> str | None:
        self.groups()
        return self._cache["group_of"].get(slice_key)

    # -- the tie

    def needs_facts(self, conversation: dict, transcript: dict) -> bool:
        """Whether only the transcript's own content can tie it (R2 to R5): a main thread no run
        record names, of a conversation Pilot does not know."""
        sid = str(conversation.get("session_id"))
        return (transcript.get("agent_id") is None and sid not in self._by_session
                and not conversation.get("sessions") and sid not in self._pilot)

    def tie(self, conversation: dict, transcript: dict) -> Tie:
        """A transcript's tie (labeller-rules.md § Work Units, *How a session is tied to its
        unit*). For R2 to R5 the transcript carries `facts` (`read_facts`), or, for `stamps`, its
        `held` stamp, whose `<named>` part stands for them."""
        sid = str(conversation.get("session_id"))
        agent_id = transcript.get("agent_id")
        sessions = conversation.get("sessions") or _NO_SESSIONS
        if agent_id is not None:
            main = self._main_tie(conversation)
            return Tie(sid, agent_id=agent_id, agent_type=transcript.get("agent_type"),
                       role=f"subagent:{transcript.get('agent_type')}"
                       if transcript.get("agent_type") else None,
                       slices=main.slices, pilot=main.pilot)
        hits = self._by_session.get(sid)
        if hits:
            return self._cached_tie(sid, hits, sessions).copy()
        m = PILOT_BRIEF_RE.match(str(sessions[0].get("brief") or "")) if sessions else None
        if m:
            return Tie(sid, rule="pilot", role=f"orchestrator:{m.group(1)}")
        if sessions or sid in self._pilot:
            return Tie(sid)
        named = transcript.get("named")
        if named is None and transcript.get("facts") is not None:
            named = self.named_from_facts(transcript["facts"])
        if named is None:
            named = _named_of(transcript.get("held"))
        return self._from_named(sid, named) if named else Tie(sid)

    def _main_tie(self, conversation: dict) -> Tie:
        sid = str(conversation.get("session_id"))
        hits = self._by_session.get(sid)
        if hits:
            return self._cached_tie(sid, hits, conversation.get("sessions") or _NO_SESSIONS)
        return _UNTIED

    def _cached_tie(self, sid: str, hits: list[str], sessions: list) -> Tie:
        cache = self._cache.setdefault("ties", {})
        k = (sid, id(sessions))
        if k not in cache or cache[k][0] is not sessions:
            cache[k] = (sessions, self._recorded_tie(sid, hits, sessions))
        return cache[k][1]

    def _recorded_tie(self, sid: str, hits: list[str], sessions: list) -> Tie:
        windows, stages, units, anchors, role, slices = [], [], [], [], None, []
        for slice_key in hits:
            u = self._units(slice_key)
            if sid in u.windows:
                windows.extend(u.windows[sid])
                role = role or u.roles.get(sid)
            if sid in u.orch:
                stages.extend(u.orch[sid])
            anchors.extend(k for k, s in u.anchor.items() if s == sid)
            slices.append(slice_key)
        windows.sort(key=lambda w: (w[1] is None, w[1] or 0))
        stages.sort(key=lambda s: (s[0] is None, s[0] or 0))
        units = [w[2] for w in windows] + [s[1] for s in stages]
        if windows:
            rule = "dispatch"
        else:
            rule = "stage"
            stage_name = stages[0][1].rsplit("|", 1)[1] if stages else None
            role = f"orchestrator:{stage_name}" if stage_name in ("plan", "run") else None
            if any(s.get("clarification") for s in sessions):
                units.extend(slices)
        # One slice's session: its units' rows' digest as the slice's units hold it, which is
        # `_rows_digest` over them, unless the context added the slice to them.
        digest = self._units(slices[0]).by_session.get(sid) \
            if len(slices) == 1 and len(units) == len(windows) + len(stages) else None
        group = None
        for slice_key in slices:
            if self.adopted(slice_key):
                group = self.group_of(slice_key)
                break
        return Tie(sid, rule=rule, role=role, units=tuple(dict.fromkeys(units)),
                   anchors=tuple(dict.fromkeys(anchors)), adopted_group=group,
                   slices=tuple(slices), pilot=any(self.pilot_ran(k) for k in slices),
                   _windows=windows, _stages=stages, _digest=digest,
                   _sessions=[(_epoch(s.get("created_at")), bool(s.get("clarification")))
                              for s in sessions])

    def named_from_facts(self, facts: dict) -> list[str]:
        """R2, R4, R5 and R3, in that order, on what a main transcript's own content holds
        (`read_facts`): the stamp's `<named>`. Every name a rule tried is listed, as named,
        `<SpecRepo>/<ref>`, up to the one that took the transcript, which carries the rule's
        unit after an `@`: `@plan`, `@run`, `@close-out`, R3's `@run.P<id>`, or R5's
        `@triage`, R5 listing every slice the session filed, `<SpecRepo>/<folder>`, the one
        it is tied to first."""
        return _Adoption(self, facts).named()

    def _filings(self) -> list[tuple[str, float, str]]:
        """(needle, author time, slice key) of every adopted slice whose filing commit the seed
        noted, the needle the first R5_NEEDLE normalised characters of its subject."""
        cache = self._cache
        if "filings" not in cache:
            out = []
            for key in sorted(self.slices):
                filing = self.slices[key].facts.get("filing")
                if not filing or not self.adopted(key):
                    continue
                needle = _norm(filing[0])[:R5_NEEDLE]
                at = _epoch(filing[1])
                if len(needle) >= R5_MIN_NEEDLE and at is not None:
                    out.append((needle, at, key))
            cache["filings"] = out
        return cache["filings"]

    def filings_digest(self) -> str:
        """What R5 reads of the records, for the stamp of a transcript it could tie: every
        adopted slice's filing commit, with its group."""
        cache = self._cache
        if "filings_digest" not in cache:
            cache["filings_digest"] = _digest([[n, a, k, self.group_of(k)]
                                               for n, a, k in self._filings()])
        return cache["filings_digest"]

    def _r5(self, commits) -> tuple[str, list[str]] | None:
        """R5 on a session's `git commit`s ([time, text after `commit`] each): the adopted
        slices whose filing commit's needle one of them holds within R5_WINDOW_S of its author
        time, in key order, and the slice it is tied to: of the group holding most of them,
        ties to the group of the lowest slice, its lowest slice."""
        texts = [(t, _norm(text)) for ts, text in commits
                 if (t := _epoch(ts)) is not None and isinstance(text, str)]
        if not texts:
            return None
        filed = [key for needle, at, key in self._filings()
                 if any(abs(t - at) < R5_WINDOW_S and needle in text for t, text in texts)]
        if not filed:
            return None
        per: dict[str, list[str]] = {}
        for key in filed:
            per.setdefault(self.group_of(key) or key, []).append(key)
        best = min(per.values(), key=lambda ks: (-len(ks), min(ks)))
        return min(best), filed

    def _from_named(self, sid: str, named) -> Tie:
        """An R2-R4 tie from its `<named>` alone: the slices that are adopted, the group, and
        the unit of the name that took it (the one with an `@`)."""
        slices, group, unit, rule = [], None, None, None
        for name in named:
            spec, _, ref = name.partition("/")
            ref, _, took = ref.partition("@")
            key = self._find(spec, ref)
            if not (key and self.adopted(key)):
                continue
            slices.append(key)
            if not took or unit is not None:
                continue
            units = self._units(key)
            stage, _, phase = took.partition(".")
            if stage == "close-out":
                unit, rule = units.close_out_row("close-out")["key"], "R4"
            elif stage == "triage":
                unit, rule = units.close_out_row("triage")["key"], "R5"
            elif stage in ("plan", "run"):
                unit = f"{key}|{stage}" if units.has(f"{key}|{stage}") else key
                rule = "adopted"
                if phase and units.has(f"{key}|run|{phase}"):
                    unit = f"{key}|run|{phase}"
            group = self.group_of(key)
        if unit is None:
            return Tie(sid, named=tuple(named), slices=tuple(dict.fromkeys(slices)))
        return Tie(sid, rule=rule, named=tuple(named), slices=tuple(dict.fromkeys(slices)),
                   adopted_group=group, stage=unit, units=(unit,), _fixed=unit)

    # -- the stamp

    def _updig(self, key: str) -> str | None:
        """The digest of a unit's row and of every row above it; None for a key no unit has.
        Taken when the units were built, else from `_up`, alike."""
        units = self._units(key.split("|", 1)[0])
        if units is None:
            return None
        got = units.up.get(key)
        if got is None:
            above = self._up(key)
            if not above:
                return None
            got = units.up[key] = _digest_rows(sorted(map(self._digs.__getitem__, above)))
        return got

    def _rows_digest(self, keys) -> str:
        """A digest of the rows of the units `keys` names and of every unit above them: of
        each unit's `_updig`, in their sorted order."""
        cache = self._cache.setdefault("rows", {})
        k = tuple(keys)
        if k not in cache:
            digs = {d for d in map(self._updig, k) if d is not None}
            cache[k] = _digest_rows(sorted(digs))
        return cache[k]

    def _stage_digest(self, stage_key: str) -> str:
        cache = self._cache.setdefault("stage", {})
        if stage_key not in cache:
            units = self._units(stage_key.split("|", 1)[0])
            rows = units.stages.get(stage_key) if units else None
            if rows is None:
                keys = (units.members.get(stage_key) if units else None) or [stage_key]
                rows = self._rows_digest(keys)
            cache[stage_key] = _digest([rows, self.test_runs(stage_key)])
        return cache[stage_key]

    def _slice_digest(self, slice_key: str) -> str:
        cache = self._cache.setdefault("slice", {})
        if slice_key not in cache:
            units = self._units(slice_key)
            cache[slice_key] = units.whole if units else _digest_rows([])
        return cache[slice_key]

    def stamp_inputs(self, tie: Tie, context: dict | None = None) -> dict:
        """The run records' half of the stamp's inputs (labeller.md § The stamp): the rows of every
        unit the tie's labels may name and every unit above them, for an anchor its stages' units
        and their Test Runs, the role, the adopted group, each named slice's state, the Pilot
        bit and the spec repos (`spec_digest`). `context` is `{"conversation", "transcript",
        "pilot"}`; where its `pilot` set is not the one the tie was taken under, the tie is
        taken again under it, in place, so that the caller's tie and these inputs agree."""
        context = context or {}
        pilot = context.get("pilot")
        if pilot is not None and pilot is not self._pilot:
            if frozenset(pilot) != self._pilot:
                self.use_pilot(pilot)
                if context.get("conversation") is not None and \
                        context.get("transcript") is not None:
                    fresh = self.tie(context["conversation"], context["transcript"])
                    tie.__dict__.update(fresh.__dict__)
            elif isinstance(pilot, frozenset):
                self._pilot = pilot         # the same set: the next asks compare by identity
        recs: dict = {"role": tie.role, "group": tie.adopted_group, "pilot": tie.pilot,
                      "spec_repos": self.spec_digest}
        if tie.named:
            recs["named"] = []
            for name in tie.named:
                spec, _, ref = name.partition("/")
                key = self._find(spec, ref.partition("@")[0])
                ok = bool(key and self.adopted(key))
                recs["named"].append((name, key, ok, self.group_of(key) if ok else None,
                                      self._slice_digest(key) if ok else None))
            recs["named"] = tuple(recs["named"])
        elif tie.units:
            recs["units"] = tie._digest or self._rows_digest(sorted(tie.units))
        conv, transcript = context.get("conversation"), context.get("transcript")
        if TRIAGE_SESSIONS and conv is not None and transcript is not None and \
                self.needs_facts(conv, transcript):
            recs["filings"] = self.filings_digest()
        if tie.anchors:
            recs["stages"] = tuple((s, self._stage_digest(s)) for s in tie.anchors)
        return recs

    def stamp(self, tie: Tie, context: dict | None = None) -> str:
        """A stamp text, `1:<digest>[:<named>]`, over the records' half alone (the command
        adds the context's)."""
        text = f"{STAMP_FORMAT}:{_digest(self.stamp_inputs(tie, context))}"
        return f"{text}:{','.join(tie.named)}" if tie.named else text


class _Adoption:
    """The adoption rules R2 to R5 on what one main transcript's own content holds. Each rule gives
    the name that took the transcript with the unit it is tied to, or None, and `names` has every
    name that one tried."""

    def __init__(self, records: Records, facts: dict):
        self.records, self.facts = records, facts
        self.spec = spec_of_cwd(facts.get("cwd"))
        self.names: list[str] = []

    def named(self) -> list[str]:
        """Every name tried, up to the rule that took the transcript, whose name carries its
        unit."""
        entry = self.facts.get("entrypoint")
        rules = ()
        if entry in ("cli", None):
            rules = (self._by_command, self._by_loop, self._by_close_out, self._by_filing)
        elif entry == "sdk-cli" and self.facts.get("first_prompt"):
            rules = (self._by_prompt,)
        took = next((t for rule in rules if (t := rule()) is not None), None)
        if took is not None:
            name, unit = took
            self.names[self.names.index(name)] = f"{name}@{unit}"
        return self.names

    def _hit(self, ref_spec: str | None, ref: str | None) -> str | None:
        """The slice a rule tried, by the name it was given, which `names` keeps; None where it is
        no adopted one."""
        ref = (ref or "").strip()
        ref = NAME_SAFE_RE.sub("", ref.split()[0].strip(".,;:'\"`").rstrip("/")
                               .rsplit("/", 1)[-1]) if ref else ""
        if not ref_spec or not ref:
            return None
        name = f"{ref_spec}/{ref}"
        if name not in self.names:
            self.names.append(name)
        key = self.records._find(ref_spec, ref)
        return name if key and self.records.adopted(key) else None

    def _in_text(self, text: str) -> str | None:
        """The first slice folder of the records that a text names, where it is adopted."""
        folders = self.records._folders
        for m in FOLDER_RE.finditer(text or ""):
            sp = m.group(1) or self.spec
            if sp in folders and m.group(2) in folders[sp]:
                return self._hit(sp, m.group(2))
        return None

    def _by_command(self) -> tuple[str, str] | None:
        """R2 on the first prompt's command, `/plan-slice` or `/run-slice`."""
        cmd = self.facts.get("first_cmd")
        verb = str(cmd[0]).split(":")[-1] if cmd else None
        if verb not in ("plan-slice", "run-slice"):
            return None
        name = self._hit(self.spec, cmd[1] if len(cmd) > 1 else "")
        return (name, verb.removesuffix("-slice")) if name else None

    def _by_loop(self) -> tuple[str, str] | None:
        """R2 on the runs of a slice loop, the run loop's before the plan loop's."""
        for loop, _verb, args in sorted(self.facts.get("loops") or [],
                                        key=lambda x: x[0] != "run_loop"):
            name = self._in_text(args)
            if name:
                return name, "plan" if loop == "plan_loop" else "run"
        return None

    def _by_close_out(self) -> tuple[str, str] | None:
        """R4: a close-out command, else a first prompt about a close-out."""
        cmds = [c for c in self.facts.get("cmds") or [] if str(c[0]).split(":")[-1] == "close-out"]
        prompt = self.facts.get("first_prompt") or ""
        name = None
        if cmds:
            name = self._hit(self.spec, cmds[0][1] if len(cmds[0]) > 1 else "")
        elif prompt and CLOSE_OUT_RE.search(prompt[:400]):
            name = self._in_text(prompt)
            if name is None:
                m = SLICE_NO_RE.search(prompt) or CLOSE_OUT_CMD_RE.match(prompt)
                name = self._hit(self.spec, m.group(1)) if m else None
        return (name, "close-out") if name else None

    def _by_filing(self) -> tuple[str, str] | None:
        """R5: the slices whose filing the session's own commits name, the one it is tied to
        first."""
        commits = self.facts.get("commits")
        filed = self.records._r5(commits) if TRIAGE_SESSIONS and commits else None
        if not filed:
            return None
        first, every = filed
        for key in (first, *every):
            if key not in self.names:
                self.names.append(key)
        return first, "triage"

    def _by_prompt(self) -> tuple[str, str] | None:
        """R3 on a headless session's first prompt: the first role it reads as, its phase with
        it."""
        prompt = self.facts["first_prompt"]
        for rx, stage, _role in R3_ROLES:
            m = rx.search(prompt[:400])
            if m:
                name = self._in_text(prompt)
                phase = NAME_SAFE_RE.sub("", next((g for g in m.groups() if g), None) or "")
                return (name, f"{stage}.P{phase}" if phase else stage) if name else None
        return None


def _named_of(held) -> list[str]:
    if not isinstance(held, str) or not held.startswith(f"{STAMP_FORMAT}:"):
        return []
    parts = held.split(":", 2)
    return [n for n in parts[2].split(",") if n] if len(parts) == 3 else []


def _norm(text: str) -> str:
    """A text as R5 compares it, the prototype's `_norm`: no quotes or backslashes, its
    whitespace one space, lower case."""
    return " ".join(re.sub(r"[\\'\"`]", " ", text or "").split()).lower()


def spec_of_cwd(cwd: str | None) -> str | None:
    """The spec repo of a session's working directory: /work/<Repo>[/…] or an older machine's
    /home/<user>/source/<Repo>[-2]; a spec repo is its own."""
    m = re.match(r"^/(?:work|home/[^/]+/source)/([^/]+)", cwd or "")
    if not m:
        return None
    name = re.sub(r"-\d+$", "", m.group(1))
    return name if name.endswith("Specs") else f"{name}Specs"
