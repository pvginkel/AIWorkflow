#!/usr/bin/env python3
"""The index of the run records: every records file of the data folder reduced to what the labeller
reads of it, and the opaque blob a caller hands back so that an unchanged one is not read again
(docs/labeller.md § Running it; `runner-state.md` § The run records).

`labeller_records.Records.load` is the index as a whole. A name a suite replaces is read through
this module, as `labeller_index._reduce(…)`. It writes nothing anywhere. Stdlib only.
"""

import base64
import json
import os
import re
import tomllib
import zlib
from pathlib import Path

import labeller_version
from labeller_basics import _base, _epoch, _int, _num, _str

INDEX_FORMAT = 4            # bump when the blob's content changes shape
MAX_BLOB = 16 * 1024 * 1024
STATE_FILES = {"plan_state.json": "plan", "state.json": "run"}
CLOSE_OUT_MEASURES = (("entries", "close_out_entries"), ("fixed", "close_out_fixed"),
                      ("carded", "close_out_carded"), ("closed", "close_out_closed"))


# ---------------------------------------------------------------- reducing one file

def _phase_of(h: dict):
    """A row's phase: `phase`, or the task runner's `task`, its name for a phase."""
    return h.get("phase") if h.get("phase") is not None else h.get("task")


def _reduce_row(h: dict, stage: str) -> dict:
    phase = _phase_of(h) if stage == "run" else None
    f = h.get("findings")
    return {"ts": _str(h.get("ts")), "start": _str(h.get("started_at")),
            "dur": _num(h.get("duration_s")), "phase": _str(phase),
            "role": _str(h.get("role")) or "unknown", "round": _int(h.get("round")),
            "outcome": _str(h.get("outcome")), "session": _str(h.get("session")),
            "kind": _str(h.get("kind")), "site": _str(h.get("site")),
            "findings": len(f) if isinstance(f, list) else None}


def _reduce_tail(doc: dict) -> dict:
    """What a run's record holds of its steps after the phases that no history row says: the
    order they are in (`tail`), the red a test-fixer's round was given where it is one of
    Delivery's (`fixers`, by the round), the run whose red a phase was appended for (`reds`, by
    the phase), and the last phase each run of the docs was handed (`docs`, by the run)."""
    fixers = {str(_int(d.get("round"))): str(d["delivery"])
              for d in doc.get("base_dispatches") or [] if isinstance(d, dict)
              and d.get("role") == "test-fixer" and _str(d.get("delivery"))}
    held = doc.get("red_phases")
    reds = {str(pid): rec["sweep"] for pid, rec in
            (held if isinstance(held, dict) else {}).items()
            if isinstance(rec, dict) and isinstance(rec.get("sweep"), (int, str))}
    ds = doc.get("doc_phase")
    ds = ds if isinstance(ds, dict) else {}
    docs = {str(_int(d.get("run"))): str(d["phases"][-1])
            for d in [*(ds.get("earlier") or []), ds]
            if isinstance(d, dict) and _int(d.get("run")) and d.get("phases")}
    return {"tail": _int(doc.get("tail")), "fixers": fixers, "reds": reds, "docs": docs}


def _reduce_state(doc: dict, stage: str) -> dict:
    """The facts of a state file the labeller reads, and nothing else: what a rewrite that
    changes none of them leaves the same."""
    if not isinstance(doc, dict):
        return {}
    phases_doc = doc.get("phases") if isinstance(doc.get("phases"), dict) else None
    if phases_doc is None and isinstance(doc.get("tasks"), dict):
        phases_doc = doc["tasks"]            # the task runner's name for a phase
    phases = {}
    for pid, p in (phases_doc or {}).items():
        p = p if isinstance(p, dict) else {}
        landed = p.get("landed") if isinstance(p.get("landed"), dict) else {}
        phases[str(pid)] = {"status": _str(p.get("status")), "target": _str(p.get("target")),
                            "root": _str(landed.get("root")) or _str(p.get("worktree"))}
    labels = {}
    for step in doc.get("progress") or []:
        if isinstance(step, dict) and str(step.get("code", "")).endswith(".code"):
            code = str(step["code"])
            if code.startswith("P"):
                labels[code[1:-5]] = _str(step.get("label"))
    if stage == "run":
        done = doc.get("run_phase") == "done" if "run_phase" in doc else doc.get("phase") == "done"
    else:
        done = doc.get("phase") == "done"
    ex = doc.get("exit") if isinstance(doc.get("exit"), dict) else None
    inf = doc.get("in_flight") if isinstance(doc.get("in_flight"), dict) else None
    orch = doc.get("orchestrator") if isinstance(doc.get("orchestrator"), dict) else {}
    targets = doc.get("target_roots")
    return {
        "created_at": _str(doc.get("created_at")),
        "orch": _str(orch.get("session")),
        "done": bool(done),
        "exit": {"code": _int(ex.get("code")), "ts": _str(ex.get("ts"))} if ex else None,
        "tasks": "tasks" in doc,
        "appended": [str(p) for p in doc.get("appended_phases") or []],
        "known": [str(p) for p in doc.get("known_phases") or []],
        "phases": phases,
        "labels": labels,
        "roots": [str(t) for t in targets] if isinstance(targets, list) else [],
        "rows": [_reduce_row(h, stage) for h in doc.get("history") or [] if isinstance(h, dict)],
        "in_flight": None if inf is None else {
            "phase": _str(_phase_of(inf)) if stage == "run" else None,
            "role": _str(inf.get("role")) or "unknown", "round": _int(inf.get("round")),
            "session": _str(inf.get("session")), "start": _str(inf.get("started_at")),
            "kind": _str(inf.get("kind")), "site": _str(inf.get("site"))},
        **(_reduce_tail(doc) if stage == "run" else {}),
    }


def _reduce_slice_json(doc: dict) -> dict:
    if not isinstance(doc, dict):
        return {}
    out = {k: doc[k] for k in ("card", "title") if k in doc}
    plan = doc.get("plan")
    if isinstance(plan, dict):
        out["plan"] = {k: _int(plan.get(k)) for k in ("phases", "acceptance_criteria")
                       if _int(plan.get(k)) is not None}
    co = doc.get("close_out")
    if isinstance(co, dict):
        out["close_out"] = {k: _int(co.get(k)) for k, _ in CLOSE_OUT_MEASURES
                            if _int(co.get(k)) is not None}
    prf = doc.get("plan_review_findings")
    if isinstance(prf, dict):
        out["prf"] = {str(r): len(f) for r, f in prf.items() if isinstance(f, list)}
    crf = doc.get("code_review_findings")
    if isinstance(crf, dict):
        out["crf"] = {str(p): {str(r): len(f) for r, f in rounds.items() if isinstance(f, list)}
                      for p, rounds in crf.items() if isinstance(rounds, dict)}
    fc = doc.get("filing_commit")
    if isinstance(fc, dict) and _str(fc.get("subject")) and _epoch(fc.get("authored_at")):
        out["filing"] = [str(fc["subject"]), str(fc["authored_at"])]
    return out


def _reduce_counts(counts) -> list[list]:
    """A record's `test_counts` (D7): [repo, component, tests, passed] each, where it reads."""
    out = []
    for c in counts if isinstance(counts, list) else []:
        if isinstance(c, dict) and _str(c.get("component")) and _int(c.get("tests")) is not None:
            out.append([_base(c.get("repo")), _str(c.get("component")), _int(c.get("tests")),
                        c.get("passed") is True])
    return out


def _reduce_gate(doc: dict) -> dict:
    if not isinstance(doc, dict):
        return {}
    projects = []
    for p in doc.get("projects") or []:
        if isinstance(p, dict):
            projects.append([_str(p.get("project")), _str(p.get("outcome")),
                             _reduce_counts(p.get("test_counts"))])
    return {"ts": _str(doc.get("ts")), "start": _str(doc.get("started_at")),
            "dur": _num(doc.get("duration_s")), "phase": _str(doc.get("phase")),
            "role": _str(doc.get("role")), "repo": _base(doc.get("repo")), "projects": projects,
            "counts": _reduce_counts(doc.get("test_counts"))}


def _reduce_sweep(doc: dict) -> dict:
    if not isinstance(doc, dict):
        return {}
    # A run made again in some repos alone (it has `since`) keeps the others' rows of the run
    # before it. What tells such a row is its log, which lies in that run's folder: `since` and
    # the row's `held` do not, where two repos have a suite over the files of a third and one of
    # the two ran.
    folder = f"r{_int(doc.get('run'))}" if "since" in doc else None
    results = []
    for r in doc.get("results") or []:
        if isinstance(r, dict):
            kept = folder is not None and Path(str(r.get("log"))).parent.name != folder
            results.append({"repo": _base(r.get("repo")), "component": _str(r.get("component")),
                            "verb": _str(r.get("verb")), "outcome": _str(r.get("outcome")),
                            "dur": _num(r.get("duration_s")),
                            "reused": bool(r.get("reused")) or kept,
                            "counts": _reduce_counts(r.get("test_counts"))})
    return {"run": _int(doc.get("run")), "ran_at": _str(doc.get("ran_at")), "results": results}


def _reduce_groups(raw: bytes, stem: str) -> dict:
    g = tomllib.loads(raw.decode())
    projects = []
    for p in g.get("project") or []:
        if isinstance(p, dict):
            projects.append({"name": _str(p.get("name")), "summary": _str(p.get("summary")),
                             "slices": [str(s) for s in p.get("slices") or []]})
    return {"spec_repo": _str(g.get("spec_repo")) or stem, "repo": _str(g.get("repo")),
            "projects": projects}


def _reduce(rel: str, path: Path) -> dict | None:
    """One records file -> what the labeller keeps of it, or None for a file it does not read
    (or cannot: a half-written or broken file counts as absent)."""
    parts = rel.split("/")
    try:
        raw = path.read_bytes()
        if parts[0] == "groups":
            return {"t": "groups", **_reduce_groups(raw, path.stem)}
        doc = json.loads(raw)
    except (OSError, ValueError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None
    if parts[0] == "projects":
        rules = doc.get("file_classes") if isinstance(doc, dict) else None
        return {"t": "project", "repo": _str(doc.get("repo")) if isinstance(doc, dict) else None,
                "rules": rules if isinstance(rules, list) else []}
    name = parts[-1]
    if len(parts) == 4 and name in STATE_FILES:
        return {"t": "state", "stage": STATE_FILES[name], **_reduce_state(doc, STATE_FILES[name])}
    if len(parts) == 4 and name == "slice.json":
        return {"t": "slice", **_reduce_slice_json(doc)}
    if len(parts) == 5 and parts[3] == "gates" and "_gate_" in name or (
            len(parts) == 5 and parts[3] == "gates" and re.match(r"[a-z-]+_\d+\.json$", name)):
        return {"t": "gate", "name": name, **_reduce_gate(doc)}
    if len(parts) == 5 and parts[3] == "sweeps" and re.match(r"r\d+\.json$", name):
        return {"t": "sweep", **_reduce_sweep(doc)}
    return None


def _walk(data_dir: Path) -> dict[str, tuple[Path, list[int]]]:
    """Every records file the labeller reads, relative path -> (path, [size, mtime_ns, ino])."""
    out: dict[str, tuple[Path, list[int]]] = {}
    _find_files(out, data_dir / "groups", "groups", ".toml")
    _find_files(out, data_dir / "projects", "projects", ".json")
    for spec in _folders_of(data_dir / "runs"):
        for sl in _folders_of(spec.path):
            _find_slice(out, sl.path, f"runs/{spec.name}/{sl.name}")
    return out


def _folders_of(d) -> list[os.DirEntry]:
    """The folders right below `d`, by name; none where it cannot be read."""
    try:
        return sorted((e for e in os.scandir(d) if e.is_dir()), key=lambda e: e.name)
    except OSError:
        return []


def _find_slice(out: dict, d, rel: str) -> None:
    """A slice's records files: its state files and slice.json, and those of its gates and
    sweeps."""
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.name in STATE_FILES or e.name == "slice.json":
                    if e.is_file():
                        _found(out, e, f"{rel}/{e.name}")
                elif e.name in ("gates", "sweeps") and e.is_dir():
                    _find_files(out, Path(e.path), f"{rel}/{e.name}", ".json")
    except OSError:
        pass


def _find_files(out: dict, d: Path, rel: str, suffix: str) -> None:
    """The files of one folder that end in `suffix`."""
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.name.endswith(suffix) and e.is_file():
                    _found(out, e, f"{rel}/{e.name}")
    except OSError:
        pass


def _found(out: dict, entry: os.DirEntry, rel: str) -> None:
    """One records file with its key, unless it is gone by now."""
    try:
        st = entry.stat()
    except OSError:
        return
    out[rel] = (Path(entry.path), [st.st_size, st.st_mtime_ns, st.st_ino])


# ---------------------------------------------------------------- the blob

def _blob_prefix(data_dir: Path) -> str:
    """The format and the labeller's major: a minor or a patch reads the last blob."""
    return f"{INDEX_FORMAT}:{labeller_version.major(labeller_version.VERSION)}:"


def _decode_blob(blob, data_dir: Path) -> tuple[dict, dict, dict]:
    """(files, units, chunks) of a blob of this major written for this data folder; else empty.
    The blob is its head, then each slice's rows' chunk, in the head's `chunks` order, all
    joined by `.`; a chunk is decoded only when one of its rows is read."""
    if not isinstance(blob, str) or not blob.startswith(_blob_prefix(data_dir)):
        return {}, {}, {}
    head, *chunks = blob[len(_blob_prefix(data_dir)):].split(".")
    try:
        doc = json.loads(zlib.decompress(base64.b64decode(head)))
    except (ValueError, zlib.error, TypeError):
        return {}, {}, {}
    if not isinstance(doc, dict) or doc.get("dir") != str(data_dir):
        return {}, {}, {}
    files, units, order = doc.get("files"), doc.get("units"), doc.get("chunks")
    if not isinstance(files, dict):
        return {}, {}, {}
    if not isinstance(units, dict) or not isinstance(order, list) or len(order) != len(chunks):
        return files, {}, {}
    return files, units, dict(zip(order, chunks, strict=True))


def _encode_blob(files: dict, units: dict, chunks: dict, data_dir: Path) -> str | None:
    """The blob: every file's key and what it holds for the labeller, and each slice's units
    under its files' keys, with their rows in a chunk of their own; none past MAX_BLOB."""
    order = sorted(chunks)
    raw = json.dumps({"dir": str(data_dir), "files": files, "units": units, "chunks": order},
                     separators=(",", ":"))
    text = ".".join([_blob_prefix(data_dir) + base64.b64encode(zlib.compress(raw.encode(), 1))
                     .decode(), *(chunks[k] for k in order)])
    return text if len(text) <= MAX_BLOB else None


def _encode_chunk(doc: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(doc, separators=(",", ":"))
                                          .encode(), 6)).decode()


def _decode_chunk(chunk) -> dict | None:
    """A slice's chunk: its files' reduced contents and its units' order, meta and rows; None
    for a broken one."""
    try:
        doc = json.loads(zlib.decompress(base64.b64decode(chunk)))
    except (ValueError, zlib.error, TypeError):
        return None
    return doc if isinstance(doc, dict) else None
