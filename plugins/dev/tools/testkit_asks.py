"""The stores the suites of the asks, their checks and their document share, and an answer
written into a document as Pilot writes one.
"""

import contextlib
import re

import asks


@contextlib.contextmanager
def clock(at):
    """asks' clock stopped at `at` (`_now_iso`, the time an ask is put)."""
    was = asks._now_iso
    asks._now_iso = lambda: at
    try:
        yield
    finally:
        asks._now_iso = was


T1 = "2026-11-15T09:30:00.123456+01:00"
T2 = "2026-11-16T14:05:07.654321+01:00"


def every_kind() -> dict:
    """A store with an ask of every kind and shape a stage writes."""
    store = asks.new_store("The requirements of slice 031", summary="What slice 031 builds",
                           step="t2", context=["The slice adds the phone's layout."])
    asks.append(store, "decision", "Which layout the phone gets", "Two are possible.",
                options=[("Stacked", "one column"), "Tabs"], recommend="Stacked",
                check="slice 031 completed")
    asks.append(store, "decision", "Card the stale citation", "It is out of scope.",
                proposal="card it in KC\nwith the quoted line")
    asks.append(store, "question", "Which week the release goes out", "No date is set.",
                default="The first Monday of the month")
    asks.append(store, "question", "Who owns the copy", "Nobody is named.")
    asks.append(store, "action", "Restart the store environment", "It holds a stale clone.",
                options=["Works", "Doesn't"], check="env pilot-store running", due="test")
    asks.append(store, "action", "Rotate the token", "It expires tomorrow.")
    return store


def with_answer(text: str, bid: str, lines: list[str]) -> str:
    """`text` with answer lines written into block `bid` as the record writes
    them: after the last line of its mapping, at its first key's indentation
    — in a rendered block, the column of the fence, before its close."""
    out = text.split("\n")
    start = out.index(next(line for line in out if re.fullmatch(rf"```\w+ id={bid}", line)))
    close = out.index("```", start + 1)
    return "\n".join(out[:close] + lines + out[close:])
