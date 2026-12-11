"""
core/clock.py — The one place the app asks "what time is it?" and "what day is it?".

Two clocks, kept apart on purpose:
  * Timestamps (created_at, reviewed_at, …) are stored as *naive UTC* datetimes,
    matching the existing columns (SQLModel is pinned to keep naive datetimes).
  * The study day ("due today", the daily new-card limit, the streak) follows the
    learner's time zone, settings.app_timezone (default Asia/Tokyo). Without this,
    a server on UTC would start the day at 09:00 in Japan.

Tests monkeypatch now_utc() to freeze time; everything else derives from it.
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from config import settings


def local_tz() -> ZoneInfo:
    return ZoneInfo(settings.app_timezone)


def now_utc() -> datetime:
    """Current time as naive UTC, the format stored in the database."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_local_date(utc_naive: datetime) -> date:
    """The learner's calendar date for a stored (naive UTC) timestamp."""
    return utc_naive.replace(tzinfo=timezone.utc).astimezone(local_tz()).date()


def today_local() -> date:
    """Today's date in the learner's time zone."""
    return to_local_date(now_utc())


def local_midnight_utc() -> datetime:
    """When today started in the learner's time zone, as naive UTC (for DB comparisons)."""
    midnight = datetime.combine(today_local(), time.min, tzinfo=local_tz())
    return midnight.astimezone(timezone.utc).replace(tzinfo=None)
