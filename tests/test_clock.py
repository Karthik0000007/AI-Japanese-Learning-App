"""tests/test_clock.py — The study day follows the learner's time zone (Asia/Tokyo by default).

Every test freezes the clock at 2026-12-10 23:30 UTC, which is 08:30 on 12-11 in Japan:
the hour where a UTC server and a Japanese learner disagree about what "today" is.
"""
from datetime import date, datetime

import pytest

import core.srs as srs_engine
from config import settings
from core import clock
from models.meta import Meta
from models.srs import ItemType, ReviewLog, SRSCard
from models.vocab import Vocab

NOW_UTC = datetime(2026, 12, 10, 23, 30)          # 08:30 JST on 2026-12-11


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setattr(settings, "app_timezone", "Asia/Tokyo")
    monkeypatch.setattr(clock, "now_utc", lambda: NOW_UTC)


# ── Pure clock ────────────────────────────────────────────────────────────────

def test_today_is_the_japanese_date(frozen):
    """At 23:30 UTC it is already the next morning in Japan."""
    assert clock.today_local() == date(2026, 12, 11)


def test_local_midnight_in_utc(frozen):
    """00:00 JST on 12-11 is 15:00 UTC on 12-10."""
    assert clock.local_midnight_utc() == datetime(2026, 12, 10, 15, 0)


def test_other_time_zones_work(monkeypatch):
    """APP_TIMEZONE is configurable: at the same instant it is still 12-10 in London."""
    monkeypatch.setattr(clock, "now_utc", lambda: NOW_UTC)
    monkeypatch.setattr(settings, "app_timezone", "Europe/London")
    assert clock.today_local() == date(2026, 12, 10)


# ── Database behaviour ────────────────────────────────────────────────────────

async def _vocab(session, word: str, reading: str) -> Vocab:
    v = Vocab(word=word, reading=reading, meaning="x", part_of_speech="noun", jlpt_level="N5")
    session.add(v)
    await session.flush()
    return v


async def _card(session, item_id: int, **fields) -> SRSCard:
    card = SRSCard(item_type=ItemType.vocab, item_id=item_id, due_date=date(2026, 12, 11), **fields)
    session.add(card)
    await session.flush()
    return card


@pytest.mark.asyncio
async def test_yesterdays_cards_do_not_count_toward_todays_cap(frozen, session):
    """A card introduced at 20:00 JST on 12-10 belongs to yesterday, so today's cap of 1 is still free.
    (With a UTC day it would count as 'today' and block every new card until 09:00 JST.)"""
    await session.merge(Meta(key="new_cards_per_day", value="1"))
    old = await _vocab(session, "水", "みず")
    await _card(session, old.id, created_at=datetime(2026, 12, 10, 11, 0))   # 20:00 JST 12-10
    await _vocab(session, "火", "ひ")

    items = await srs_engine.get_new_items(session, ["N5"], [ItemType.vocab])
    assert [v.word for _, v in items] == ["火"]


@pytest.mark.asyncio
async def test_new_card_is_due_on_the_japanese_date(frozen, session):
    v = await _vocab(session, "山", "やま")
    card = await srs_engine.create_card(session, ItemType.vocab, v.id)
    assert card.due_date == date(2026, 12, 11)


@pytest.mark.asyncio
async def test_streak_counts_japanese_days(frozen, client, session):
    """Reviews at 23:00 JST (12-10) and 01:00 JST (12-11) share one UTC date but are two study days."""
    v = await _vocab(session, "川", "かわ")
    card = await _card(session, v.id)
    session.add(ReviewLog(card_id=card.id, grade=4, reviewed_at=datetime(2026, 12, 10, 14, 0)))
    session.add(ReviewLog(card_id=card.id, grade=4, reviewed_at=datetime(2026, 12, 10, 16, 0)))
    await session.flush()

    res = await client.get("/api/progress")
    assert res.json()["streak_days"] == 2


@pytest.mark.asyncio
async def test_streak_survives_until_todays_first_review(frozen, client, session):
    """Studied yesterday but not yet today: the streak is still 1, not 0."""
    v = await _vocab(session, "木", "き")
    card = await _card(session, v.id)
    session.add(ReviewLog(card_id=card.id, grade=4, reviewed_at=datetime(2026, 12, 10, 3, 0)))  # 12:00 JST 12-10
    await session.flush()

    res = await client.get("/api/progress")
    assert res.json()["streak_days"] == 1


@pytest.mark.asyncio
async def test_forecast_day_0_includes_overdue_cards(frozen, client, session):
    v = await _vocab(session, "金", "きん")
    await _card(session, v.id)                                    # due today
    v2 = await _vocab(session, "土", "つち")
    overdue = await _card(session, v2.id)
    overdue.due_date = date(2026, 12, 1)
    await session.flush()

    forecast = (await client.get("/api/progress")).json()["weekly_forecast"]
    assert forecast[0] == {"date": "2026-12-11", "count": 2}
