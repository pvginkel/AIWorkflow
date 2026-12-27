#!/usr/bin/env python3
"""The small readings that the labeller's modules of the run records share: a stamp as seconds and
back, a value as text or a number, JSON in one form and its digest, a repo root's name.
Stdlib only.
"""

import base64
import hashlib
import json
import time
from datetime import UTC, datetime


def _epoch(ts) -> float | None:
    """An ISO stamp -> seconds since the epoch; a naive one is UTC."""
    if ts is None or ts == "":
        return None
    if isinstance(ts, datetime):
        dt = ts
    else:
        try:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.timestamp()


def _iso(t: float | None) -> str | None:
    """Seconds since the epoch -> `YYYY-MM-DDTHH:MM:SS.ffffffZ`."""
    if t is None:
        return None
    whole, us = divmod(round(t * 1_000_000), 1_000_000)
    return f"{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(whole))}.{us:06d}Z"


def _str(v) -> str | None:
    if v is None:
        return None
    s = str(v)
    return None if s in ("", "None", "null") else s


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


_CANON = json.JSONEncoder(sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode


def _canon(obj) -> str:
    return _CANON(obj)


# A unit's row is built with its keys in one order, so its JSON needs no sorting to be canonical.
_ROW_JSON = json.JSONEncoder(separators=(",", ":"), ensure_ascii=False).encode


def _digest(obj) -> str:
    raw = hashlib.sha256(_canon(obj).encode()).digest()
    return base64.urlsafe_b64encode(raw).decode()[:22]


def _digest_text(text: str) -> str:
    raw = hashlib.sha256(text.encode()).digest()
    return base64.urlsafe_b64encode(raw).decode()[:22]


def _digest_rows(texts: list[str]) -> str:
    """A digest of rows already in canonical JSON, which holds no newline."""
    raw = hashlib.sha256("\n".join(texts).encode()).digest()
    return base64.urlsafe_b64encode(raw).decode()[:22]


def _base(name: str | None) -> str | None:
    """A repo root's name: the last component of a path, as the run records name a repo."""
    s = _str(name)
    return s.rstrip("/").rsplit("/", 1)[-1] if s else None
