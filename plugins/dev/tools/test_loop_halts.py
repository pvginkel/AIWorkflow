"""Tests for loop_halts — the notices of the account's limits, the reset they state, and
what a halt says of itself.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_loop_halts.py` or via pytest.
"""

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import loop_errors  # noqa: E402
import loop_halts  # noqa: E402
from testkit_loop import SESSION_LIMIT_TEXT, WEEKLY_LIMIT_TEXT  # noqa: E402

# -- session-limit parsing ----------------------------------------------------

def test_session_limit_reset_parsing():
    parse = loop_halts.parse_session_limit_reset
    tz = ZoneInfo("Europe/Amsterdam")
    now = datetime(2026, 7, 20, 21, 0, tzinfo=tz)
    reset = parse("resets 10:10pm (Europe/Amsterdam)", now=now)
    assert reset == datetime(2026, 7, 20, 22, 10, tzinfo=tz)
    # a reset already past today is tomorrow's
    reset = parse("resets 8pm (Europe/Amsterdam)", now=now)
    assert reset == datetime(2026, 7, 21, 20, 0, tzinfo=tz)
    # a reset over a day away has its date, and never a year
    assert parse("resets Dec 3, 11am (Europe/Amsterdam)", now=now) \
        == datetime(2026, 12, 3, 11, 0, tzinfo=tz)
    assert parse("resets Jul 20, 8pm (Europe/Amsterdam)", now=now) \
        == datetime(2026, 7, 20, 20, 0, tzinfo=tz), "just past, not next year"
    assert parse("resets Jan 2, 9:30am (Europe/Amsterdam)", now=now) \
        == datetime(2027, 1, 2, 9, 30, tzinfo=tz)
    for unread in ("resets Feb 30, 9am", "resets Foo 3, 9am",
                   "resets Thu 10am"):
        assert parse(f"{unread} (Europe/Amsterdam)", now=now) is None
    assert parse("resets sometime later") is None
    assert parse("resets 9:75pm (Europe/Amsterdam)", now=now) is None
    assert parse("resets 9pm (Mars/Olympus)", now=now) is None


def test_session_limit_notice_detection():
    class R:
        result_text = SESSION_LIMIT_TEXT
    assert loop_halts.session_limit_notice(R()) == SESSION_LIMIT_TEXT

    class R2:
        result_text = "all done, verdict written"
    assert loop_halts.session_limit_notice(R2()) is None
    # as kc hands a failed turn over: no reply, the text an error
    failed = kc_session.SessionResult()
    failed.error_text = SESSION_LIMIT_TEXT
    assert loop_halts.session_limit_notice(failed) == SESSION_LIMIT_TEXT


def test_usage_limit_notice_detection():
    """Every rejection on record in the transcripts of 2026 but the session
    limit's, where a turn failed on it; no prose that quotes one."""
    def notice(error="", reply=""):
        result = kc_session.SessionResult()
        result.error_text, result.result_text = error, reply
        return loop_halts.usage_limit_notice(result)

    for text in (WEEKLY_LIMIT_TEXT,
                 "You've hit your weekly limit · resets Dec 3, 11am "
                 "(Europe/Amsterdam)",
                 "You've hit your limit · resets 4pm (UTC)",
                 "You\u2019ve hit your Opus limit · resets 9am (UTC)",
                 "You're out of extra usage · resets 1pm (Europe/Amsterdam)",
                 "You're out of usage credits · resets 1pm (UTC)"):
        assert notice(text) == text
        assert notice(f"I started on the plan.\n\n{text}\n") == text, (
            "a turn that answered before it failed")
        assert notice(reply=text) is None, "a turn that did not fail"
    for text in ("", SESSION_LIMIT_TEXT, "API Error: 529 Overloaded",
                 "Usage credits are required for this model.",
                 f"The log says: {WEEKLY_LIMIT_TEXT}",
                 f"{WEEKLY_LIMIT_TEXT}\n\nAPI Error: 500"):
        assert notice(text) is None, text


def test_a_limit_with_no_reset_to_read_is_named_by_its_notice():
    halt = loop_halts.UsageLimitHalt("in the [P1] session",
                                     "You've hit your monthly spend limit")
    assert loop_halts.halted_said(loop_halts.halt_facts(halt)) == (
        "in the [P1] session — the account's usage limit, no reset time "
        "read: You've hit your monthly spend limit")
    assert loop_halts.halt_cause(halt)[1] == "once it has reset"
    pilots = loop_errors.Halted("before P2")
    assert loop_halts.halt_facts(pilots) == {"at": "before P2"}
    assert loop_halts.halted_said({}) == "at a safe point"


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
