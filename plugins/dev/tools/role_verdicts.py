#!/usr/bin/env python3
"""What the run loop's sessions hand back, checked and counted: a role's verdict and the
outcomes it may have, a code-writer's handover, and the verdict of each criterion in
verification.json. Stdlib only.
"""

from pathlib import Path

from loop_basics import _read_json
from loop_errors import Bailout
from plugin_install import plugin_version
from run_prompts import NO_HANDOVER

VERDICTS = {
    "code-writer": {"done", "question", "action", "blocked"},
    "code-reviewer": {"signoff", "issues", "critical"},
    "test-agent": {"clean", "findings", "action", "blocked"},
    "test-fixer": {"clean", "issues", "blocked"},
    "doc-writer": {"done", "question", "blocked"},
    "wrap-up": {"done", "blocked"},
}
# The wrap-up's verdict beside its outcome: lists of entry ids, each optional,
# carried onto its history row as the agent reported them. A key the driver
# does not know is ignored, never a protocol failure — nothing about the
# wrap-up's verdict stops a run.
WRAP_UP_LISTS = ("fixed", "folded", "cards", "words", "left", "relabelled")

# verification.json's item schema (docs/plan-template.md § verification.json).
# A key outside it is one this driver does not act on — the agent that wrote
# it loads a plugin that does.
VERIFICATION_ITEM_KEYS = frozenset({
    "id", "area", "description", "owed_after", "owed_act", "owed_how",
    "owed_work", "verdict", "rationale", "evidence"})

# The verdicts a criterion takes, in the order the check's log counts them.
# `pass` and `fail` each rest on a rationale and evidence; `owed` is a
# criterion marked `owed_after` whose half the run can prove was proven,
# its rationale saying what, and the action it waits on settles it later. An
# acceptance round before the slice's last push rules one `owed` to that push
# too (`verdict_gaps`, `to_come`).
CRITERION_VERDICTS = ("pass", "fail", "owed")


def _has_evidence(evidence: object) -> bool:
    """At least one evidence entry: a string with text, or an object or
    list with something in it — the files hold both strings and objects."""
    return isinstance(evidence, list) and any(
        e.strip() if isinstance(e, str) else e for e in evidence)


def verdict_gaps(path: Path, to_come: bool = False) -> list[str]:
    """Each criterion in the verification.json at `path` without a verdict
    the driver accepts, as `<id>: <what is wrong>`; empty where every one
    has it. A file that does not parse, or holds no `items` list, is one
    gap of its own. `to_come` says that a push of the slice's and an acceptance
    round after it are still to come: until then `owed` needs no
    `owed_after`."""
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [f"{path.name}: does not parse as JSON with an `items` list"]
    gaps = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            gaps.append(f"item {i}: not an object")
            continue
        vid = item.get("id") or f"item {i}"
        verdict = item.get("verdict")
        if verdict not in CRITERION_VERDICTS:
            gaps.append(f"{vid}: no verdict" if verdict in (None, "")
                        else f"{vid}: `{verdict}` is not a verdict")
            continue
        missing = []
        if verdict == "owed" and not (to_come or item.get("owed_after")):
            missing.append("no `owed_after`")
        rationale = item.get("rationale")
        if not (isinstance(rationale, str) and rationale.strip()):
            missing.append("no rationale")
        if verdict != "owed" and not _has_evidence(item.get("evidence")):
            missing.append("no evidence")
        if missing:
            gaps.append(f"{vid}: `{verdict}` with " + " and ".join(missing))
    return gaps


def owed_verdicts(path: Path) -> dict[str, str]:
    """The criteria the verification.json at `path` rules `owed`, each with its
    rationale on one line."""
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    return {str(item["id"]): " ".join(str(item.get("rationale") or "").split())
            for item in (items if isinstance(items, list) else [])
            if isinstance(item, dict) and item.get("verdict") == "owed"
            and item.get("id")}


def failed_criteria(path: Path) -> list[tuple[str, str]]:
    """The criteria the verification.json at `path` rules `fail`, in order:
    each its id and its rationale on one line."""
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    return [(str(item.get("id") or f"item {i}"),
             " ".join(str(item.get("rationale") or "").split()))
            for i, item in enumerate(items if isinstance(items, list) else [],
                                     1)
            if isinstance(item, dict) and item.get("verdict") == "fail"]


def verdict_counts(path: Path) -> str:
    """The verdicts verification.json at `path` holds, counted for the log
    — `12 pass, 1 fail, 2 owed` — or `no criteria`."""
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    verdicts = [item.get("verdict") for item in items or []
                if isinstance(item, dict)]
    return ", ".join(f"{verdicts.count(v)} {v}" for v in CRITERION_VERDICTS
                     if v in verdicts) or "no criteria"


def assert_verification_keys(slice_dir: Path) -> None:
    """Bail (`protocol_failure`) when a verification.json item carries a key
    outside VERIFICATION_ITEM_KEYS, rather than silently ignore what it says.
    A missing or unparseable file is not this check's business."""
    data = _read_json(Path(slice_dir) / "verification.json")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return
    unknown = [f"{item.get('id') or f'item {i}'} `{key}`"
               for i, item in enumerate(items, 1) if isinstance(item, dict)
               for key in sorted(set(item) - VERIFICATION_ITEM_KEYS)]
    if unknown:
        raise Bailout(
            "protocol_failure",
            details="verification.json carries item key(s) this driver "
                    f"(plugin {plugin_version() or 'unknown'}) does not know: "
                    + ", ".join(unknown) + " — typically written by an agent "
                    "loading a newer plugin. Relaunch from the installed "
                    "plugin, or remove the key.")


def _protocol_failure_detail(role: str, returncode: int, verdict: dict | None,
                             verdict_name: str, valid: bool,
                             nudged: bool, recoveries: int = 0) -> str:
    """Explain why a dispatch is treated as a protocol failure.

    The return code and the verdict's validity are independent axes: a session
    can be killed (rc != 0) *after* it committed and wrote a perfectly good
    verdict — e.g. a SIGTERM'd worker exits 143 — so the two are reported
    separately. `recoveries` is how often the round was resumed to recover a
    report lost mid-wait before it came to this."""
    if verdict is None:
        vstate = "missing/unparseable"
    elif not valid:
        vstate = f"invalid outcome {verdict.get('outcome')!r}"
    else:
        vstate = f"valid outcome {verdict.get('outcome')!r}"
    tail = ""
    if nudged:
        tail = " (after one nudge"
        if recoveries:
            tail += (f" and {recoveries} mid-wait "
                     + ("recovery" if recoveries == 1 else "recoveries"))
        tail += ")"
    return (
        f"{role} session ended rc={returncode}; verdict file "
        f"{verdict_name}: {vstate}" + tail
    )


def _verdict_valid(role: str, verdict: dict | None) -> bool:
    """Whether a verdict file is one this role is allowed to have written.
    A role with no vocabulary in VERDICTS is held to parseable JSON only."""
    return verdict is not None and (
        role not in VERDICTS or verdict.get("outcome") in VERDICTS[role])


def handover_problem(handover) -> str | None:
    """What keeps a code-writer verdict's `handover` from being one the
    test-fixer can read — `{"changed": [{"behaviour", "plan_line"}],
    "breaks": [{"test", "behaviour"}]}`, either list absent for none —
    None when nothing does."""
    if not isinstance(handover, dict):
        return "it is not an object"
    if "changed" not in handover and "breaks" not in handover:
        return "it has neither `changed` nor `breaks`"
    for key, fields in (("changed", ("behaviour", "plan_line")),
                        ("breaks", ("test", "behaviour"))):
        items = handover.get(key, [])
        if not isinstance(items, list):
            return f"its `{key}` is not a list"
        for item in items:
            if not (isinstance(item, dict) and all(
                    isinstance(item.get(f), str) and item[f].strip()
                    for f in fields)):
                return (f"a `{key}` item lacks "
                        + " or ".join(f"`{f}`" for f in fields))
    return None


def handover_text(handovers) -> str:
    """The phase's handovers as the test-fixer reads them: each code-writer
    round's, in order — what it changed on purpose with the plan line, the
    existing tests it expected to break — and NO_HANDOVER for a round that
    gave none, or for the phase where none did."""
    rounds = sorted((int(k), h) for k, h in (handovers or {}).items()
                    if str(k).isdigit())
    if not any(h for _, h in rounds):
        return NO_HANDOVER
    lines: list[str] = []
    for k, h in rounds:
        if not isinstance(h, dict):
            lines.append(f"Code-writer round {k}: {NO_HANDOVER}")
            continue
        lines.append(f"Code-writer round {k}:")
        lines += [f"- changed on purpose: {c['behaviour']} — the plan line: "
                  f"{c['plan_line']}" for c in h.get("changed") or ()]
        lines += [f"- expected to break: {b['test']} — {b['behaviour']}"
                  for b in h.get("breaks") or ()]
        if not h.get("changed") and not h.get("breaks"):
            lines.append("- no behaviour changed on purpose, and no existing "
                         "test expected to break")
    return "\n".join(lines)
