#!/usr/bin/env python3
"""What stops a loop that is no agent's outcome: Pilot's halt file, and the account's
usage limits, which end a session with the API's notice as its text.

The session limit is waited out, by the reset its notice states
(`parse_session_limit_reset`); any other limit halts the loop as Pilot's file does
(`UsageLimitHalt`). Stdlib only.
"""

import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from loop_errors import Halted

# The account's session-limit window: a session killed by it surfaces the
# API's notice ("You've hit your session limit · resets 10:10pm
# (Europe/Amsterdam)") as its whole output instead of doing any work. That is
# an account state, not an agent outcome — the driver waits it out and
# redispatches the same round.
SESSION_LIMIT_RE = re.compile(r"you[’']ve hit your session limit", re.IGNORECASE)
SESSION_LIMIT_RESET_RE = re.compile(
    r"resets\s+(?:(?P<month>[a-z]{3})\s+(?P<day>\d{1,2}),?\s+)?"
    r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>[ap]\.?m\.?)"
    r"(?:\s*\((?P<zone>[^)]+)\))?", re.IGNORECASE)
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
          "oct", "nov", "dec")
SESSION_LIMIT_GRACE = 300         # the stated reset is approximate: wait past it
SESSION_LIMIT_FALLBACK = 1800     # no parseable reset: retry in half an hour
SESSION_LIMIT_MAX_SLEEP = 12 * 3600   # no single wait may exceed this

# Every other rejection over the account's usage: the weekly limit, a model's
# own, extra usage or credits run out. It can hold for days, so nothing waits
# it out: the driver halts (`UsageLimitHalt`, AIWF-327). As the API words them:
# "You've hit your weekly limit · resets 11am (Europe/Amsterdam)", with the date
# where the reset is over a day away, "resets Dec 3, 11am"; "You're out of extra
# usage · resets …".
USAGE_LIMIT_RE = re.compile(
    r"you[’']ve (?:hit|reached) your (?!session limit)[^\n]*?\blimit\b"
    r"|you[’']re out of (?:extra usage|usage credits)\b", re.IGNORECASE)

# Pilot's halt (docs/pilot.md § The nudge and the halt): Pilot writes this file
# into the environment while a usage halt or the project's pause holds, and
# deletes it when neither does. Present, the loop stops at its next safe
# point and exits EXIT_HALTED; present at the start, it does not start. A
# module constant so the suites point it away from the host's own.
HALT_FILE = Path("/work/.quota-limit-halt-requested")
HALT_POLL = 60        # seconds between looks at it during a long sleep
EXIT_HALTED = 7       # the run's, and the plan loop's; never `wait`'s 5 or 6


def halt_requested() -> bool:
    """Whether Pilot's halt file is present now. Read at every safe point,
    never cached: Pilot deletes it when the halt lifts."""
    return HALT_FILE.exists()


def session_limit_notice(result) -> str | None:
    """The API's session-limit notice in a session's final text, or None."""
    text = getattr(result, "result_text", "") or ""
    if SESSION_LIMIT_RE.search(text):
        return text.strip()
    last = failed_on(result)
    return last if SESSION_LIMIT_RE.match(last) else None


def failed_on(result) -> str:
    """What a failed turn ended on: the last paragraph of its text, since a
    turn that answered before it failed has those answers above it. Empty for
    a turn that did not fail."""
    text = (getattr(result, "error_text", "") or "").strip()
    return re.split(r"\n\s*\n", text)[-1].strip()


def usage_limit_notice(result) -> str | None:
    """The API's notice of any other usage limit (USAGE_LIMIT_RE) where a
    session ended on it, or None. Only a failed turn ends on one, so a session
    that quotes it is none."""
    last = failed_on(result)
    return last if USAGE_LIMIT_RE.match(last) else None


class UsageLimitHalt(Halted):
    """A halt the driver raises itself (AIWF-327): the account's usage limit
    ended a session, `notice` the API's words. It goes the way of Pilot's
    halt, with no halt file behind it: Pilot writes that from its own reading
    of the quota, which can come later. PilotApp slice 074's P4 met the weekly
    limit first, spent its nudge and its recoveries on it, and bailed
    `blocked`, an error to diagnose where only time could help. `resets_at` is
    the reset the notice states, None where it states none that reads."""

    def __init__(self, where: str, notice: str):
        super().__init__(where)
        self.notice = " ".join(notice.split())[:200]
        reset = parse_session_limit_reset(self.notice)
        self.resets_at = (reset.astimezone().isoformat(timespec="minutes")
                          if reset else None)


def halt_facts(halt: Halted) -> dict:
    """A halt as its record holds it: `at`, where the loop stood, and at a
    usage limit `limit`, the API's notice, and `resets_at`."""
    facts = {"at": halt.where}
    if isinstance(halt, UsageLimitHalt):
        facts.update(limit=halt.notice, resets_at=halt.resets_at)
    return facts


def halted_said(facts: dict) -> str:
    """A halt's record (`halt_facts`) as `wait`'s `halted:` line says it."""
    where = facts.get("at") or "at a safe point"
    if not facts.get("limit"):
        return where
    resets = (f"resets {facts['resets_at']}" if facts.get("resets_at")
              else "no reset time read")
    return f"{where} — the account's usage limit, {resets}: {facts['limit']}"


def halt_cause(halt: Halted) -> tuple[str, str]:
    """Why a loop halted and when it can go on, as its log says them."""
    if isinstance(halt, UsageLimitHalt):
        return (f"the account's usage limit ended the session ({halt.notice})",
                f"once it has reset, {halt.resets_at}" if halt.resets_at
                else "once it has reset")
    return f"{HALT_FILE} is present", "once it is gone"


def parse_session_limit_reset(text: str,
                              now: datetime | None = None) -> datetime | None:
    """The moment the limit window reopens, from the notice's stated reset
    ("resets 10:10pm (Europe/Amsterdam)", "resets Dec 3, 11am (…)").

    A 12-hour clock, so without a date a reset that already passed today is
    tomorrow's. A date has no year: one more than a day past is next year's.
    Returns None when the text states no parseable time, or names
    a zone this host does not know — the caller then falls back to a short
    fixed wait rather than guessing a wall-clock offset."""
    match = SESSION_LIMIT_RESET_RE.search(text)
    if not match:
        return None
    zone = match.group("zone")
    if zone:
        try:
            tz = ZoneInfo(zone.strip())
        except (KeyError, ValueError):
            return None
    else:
        tz = datetime.now().astimezone().tzinfo
    minute = int(match.group("minute") or 0)
    if minute > 59:
        return None
    hour = int(match.group("hour")) % 12
    if match.group("ampm").lower().startswith("p"):
        hour += 12
    now = now.astimezone(tz) if now else datetime.now(tz)
    reset = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if match.group("month"):
        try:
            reset = reset.replace(
                month=MONTHS.index(match.group("month").lower()) + 1,
                day=int(match.group("day")))
            if reset < now - timedelta(days=1):
                reset = reset.replace(year=reset.year + 1)
        except ValueError:
            return None
    elif reset <= now:
        reset += timedelta(days=1)
    return reset
