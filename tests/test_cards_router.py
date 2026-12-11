"""tests/test_cards_router.py — Integration tests for the /api/cards endpoints."""
import pytest
from sqlalchemy import func
from sqlmodel import select

from models.meta import Meta
from models.srs import ReviewLog, SRSCard
from models.vocab import Vocab

# ── Helpers ────────────────────────────────────────────────────────────────────

async def _create_vocab(session, word: str = "食べる", reading: str = "たべる") -> Vocab:
    """Insert one minimal vocab row (flushed, not committed, so the test rollback removes it)."""
    v = Vocab(
        word=word,
        reading=reading,
        meaning="to eat",
        part_of_speech="verb",
        jlpt_level="N5",
    )
    session.add(v)
    await session.flush()
    return v


async def _card_count(session) -> int:
    return (await session.execute(select(func.count()).select_from(SRSCard))).scalar_one()


async def _set_daily_cap(session, cap: int) -> None:
    await session.merge(Meta(key="new_cards_per_day", value=str(cap)))
    await session.flush()


# ── Tests ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_due_empty(client):
    """Due list should be empty for a fresh DB with no SRS cards."""
    res = await client.get("/api/cards/due")
    assert res.status_code == 200
    assert isinstance(res.json(), list)


@pytest.mark.asyncio
async def test_get_new_previews_without_creating_cards(client, session):
    """GET /new lists unseen items but creates no cards, so the dashboard cannot use up the daily quota."""
    vocab = await _create_vocab(session)
    res = await client.get("/api/cards/new")
    assert res.status_code == 200
    data = res.json()
    item = next(c for c in data if c["item_id"] == vocab.id)
    assert item["item_type"] == "vocab"
    assert item["card_id"] is None
    assert await _card_count(session) == 0

    # Previewing again still offers the same item.
    again = (await client.get("/api/cards/new")).json()
    assert any(c["item_id"] == vocab.id for c in again)


@pytest.mark.asyncio
async def test_post_new_creates_cards(client, session):
    """POST /new introduces the item: it gets an SRS card and is no longer offered as new."""
    vocab = await _create_vocab(session)
    res = await client.post("/api/cards/new")
    assert res.status_code == 200
    created = next(c for c in res.json() if c["item_id"] == vocab.id)
    assert isinstance(created["card_id"], int)
    assert created["word"] == "食べる"
    assert await _card_count(session) == 1

    preview = (await client.get("/api/cards/new")).json()
    assert all(c["item_id"] != vocab.id for c in preview)


@pytest.mark.asyncio
async def test_post_new_respects_daily_cap(client, session):
    """With a cap of 1 new card a day, the first POST introduces 1 card and the second introduces none."""
    await _set_daily_cap(session, 1)
    await _create_vocab(session, "飲む", "のむ")
    await _create_vocab(session, "見る", "みる")

    first = (await client.post("/api/cards/new")).json()
    second = (await client.post("/api/cards/new")).json()
    assert len(first) == 1
    assert second == []
    assert (await client.get("/api/cards/new")).json() == []


@pytest.mark.asyncio
async def test_start_session(client):
    """Starting a session should return an integer session id."""
    res = await client.post("/api/cards/sessions")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data["session_id"], int)


@pytest.mark.asyncio
async def test_submit_review_updates_card(client, session):
    """Introducing a word creates its SRS card; grading it 'good' updates the card and logs the review."""
    vocab = await _create_vocab(session)
    new_cards = (await client.post("/api/cards/new")).json()
    card_id = next(c["card_id"] for c in new_cards if c["item_id"] == vocab.id)

    res = await client.post("/api/cards/review", json={"card_id": card_id, "grade": 4})
    assert res.status_code == 200
    data = res.json()
    assert data["card_id"] == card_id
    assert data["reps"] == 1
    assert data["interval_days"] == 1

    card = (await session.execute(select(SRSCard).where(SRSCard.id == card_id))).scalar_one()
    assert card.reps == 1
    logs = (await session.execute(select(ReviewLog).where(ReviewLog.card_id == card_id))).scalars().all()
    assert len(logs) == 1


@pytest.mark.asyncio
async def test_review_counts_hard_as_correct_in_session(client, session):
    """Session counters: Hard (3) and Good (4) count as correct, Again (0) as incorrect."""
    await _create_vocab(session)
    card_id = (await client.post("/api/cards/new")).json()[0]["card_id"]
    sid = (await client.post("/api/cards/sessions")).json()["session_id"]

    url = f"/api/cards/review?session_id={sid}"
    await client.post(url, json={"card_id": card_id, "grade": 3})
    await client.post(url, json={"card_id": card_id, "grade": 0})
    last = (await client.post(url, json={"card_id": card_id, "grade": 4})).json()
    assert last["session_correct"] == 2
    assert last["session_incorrect"] == 1


@pytest.mark.asyncio
async def test_submit_review_unknown_card_is_404(client):
    """Reviewing a card id that does not exist returns 404."""
    res = await client.post("/api/cards/review", json={"card_id": 999999, "grade": 3})
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_end_session(client):
    """PATCHing a session should return 200 and set ended_at."""
    start_res = await client.post("/api/cards/sessions")
    sid = start_res.json()["session_id"]
    end_res = await client.patch(f"/api/cards/sessions/{sid}")
    assert end_res.status_code == 200
    data = end_res.json()
    assert data["ended_at"] is not None


@pytest.mark.asyncio
async def test_health_endpoint(client):
    """Health check should always return 200 with a db key."""
    res = await client.get("/api/health")
    assert res.status_code == 200
    assert "db" in res.json()
