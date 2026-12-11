"""tests/test_study_decks.py — Studying a chosen level or deck, settings, and typing-mode answers."""
from datetime import timedelta

import pytest

from core import clock
from core.text_normalize import matches_any, romaji_to_kana
from models.kanji import Kanji
from models.meta import Meta
from models.srs import ItemType, SRSCard
from models.vocab import Vocab


async def _vocab(session, word, reading, level, freq=30, tags=None) -> Vocab:
    v = Vocab(word=word, reading=reading, meaning="m", part_of_speech="noun",
              jlpt_level=level, freq_rank=freq, tags=tags or [])
    session.add(v)
    await session.flush()
    return v


async def _kanji(session, char, level, on=("ニチ",), kun=("ひ",)) -> Kanji:
    k = Kanji(character=char, on_yomi=list(on), kun_yomi=list(kun), meaning=["x"], jlpt_level=level, freq_rank=100)
    session.add(k)
    await session.flush()
    return k


async def _setting(session, key, value) -> None:
    await session.merge(Meta(key=key, value=value))
    await session.flush()


# ── New cards follow the study settings ──────────────────────────────────────

@pytest.mark.asyncio
async def test_new_cards_come_from_the_chosen_level(client, session):
    await _vocab(session, "猫", "ねこ", "N5")
    await _vocab(session, "様々", "さまざま", "N3")
    await _setting(session, "study_decks", '["N3"]')
    await _setting(session, "study_types", '["vocab"]')

    words = [c["word"] for c in (await client.get("/api/cards/new")).json()]
    assert words == ["様々"]


@pytest.mark.asyncio
async def test_query_parameters_override_the_settings(client, session):
    await _vocab(session, "猫", "ねこ", "N5")
    await _vocab(session, "様々", "さまざま", "N3")
    await _setting(session, "study_decks", '["N3"]')

    words = [c["word"] for c in (await client.get("/api/cards/new?deck=N5&type=vocab")).json()]
    assert words == ["猫"]


@pytest.mark.asyncio
async def test_common_words_come_first(client, session):
    await _vocab(session, "稀", "まれ", "N3", freq=48)
    await _vocab(session, "時間", "じかん", "N3", freq=1)
    words = [c["word"] for c in (await client.get("/api/cards/new?deck=N3&type=vocab")).json()]
    assert words == ["時間", "稀"]


@pytest.mark.asyncio
async def test_words_and_kanji_take_turns(client, session):
    await _vocab(session, "政治", "せいじ", "N3")
    await _vocab(session, "経済", "けいざい", "N3")
    await _kanji(session, "政", "N3")
    await _kanji(session, "経", "N3")

    new = (await client.get("/api/cards/new?deck=N3&type=vocab&type=kanji")).json()
    assert [c["item_type"] for c in new] == ["vocab", "kanji", "vocab", "kanji"]


@pytest.mark.asyncio
async def test_tag_deck_holds_tagged_words_only(client, session):
    await _vocab(session, "見積もり", "みつもり", "N1", tags=["business"])
    await _vocab(session, "猫", "ねこ", "N5")
    new = (await client.get("/api/cards/new?deck=business&type=vocab&type=kanji")).json()
    assert [c["word"] for c in new] == ["見積もり"]


@pytest.mark.asyncio
async def test_word_without_a_level_is_never_offered(client, session):
    """Dictionary-only rows (no JLPT level) stay out of every level deck."""
    await _vocab(session, "Α", "アルファ", None)
    for deck in ("N5", "N4", "N3", "N2", "N1"):
        assert (await client.get(f"/api/cards/new?deck={deck}&type=vocab")).json() == []


@pytest.mark.asyncio
async def test_daily_cap_is_shared_by_all_decks(client, session):
    await _setting(session, "new_cards_per_day", "2")
    await _vocab(session, "様々", "さまざま", "N3")
    await _vocab(session, "政治", "せいじ", "N2")
    await _vocab(session, "経済", "けいざい", "N2")

    first = (await client.post("/api/cards/new?deck=N3&type=vocab")).json()
    second = (await client.post("/api/cards/new?deck=N2&type=vocab")).json()
    assert len(first) == 1 and len(second) == 1


@pytest.mark.asyncio
async def test_unknown_deck_is_rejected(client):
    assert (await client.get("/api/cards/new?deck=N6")).status_code == 422


# ── Due cards ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_due_cards_cover_every_level_and_type(client, session):
    """Reviews of earlier levels keep coming while studying a new one."""
    n5 = await _vocab(session, "猫", "ねこ", "N5")
    n3 = await _vocab(session, "様々", "さまざま", "N3")
    kanji = await _kanji(session, "政", "N3")
    yesterday = clock.today_local() - timedelta(days=1)
    for item_type, item_id in [(ItemType.vocab, n5.id), (ItemType.vocab, n3.id), (ItemType.kanji, kanji.id)]:
        session.add(SRSCard(item_type=item_type, item_id=item_id, due_date=yesterday))
    await session.flush()

    due = (await client.get("/api/cards/due")).json()
    assert {c.get("word") or c.get("character") for c in due} == {"猫", "様々", "政"}
    only_n3 = (await client.get("/api/cards/due?level=N3")).json()
    assert {c.get("word") or c.get("character") for c in only_n3} == {"様々", "政"}


# ── Settings ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_settings_have_defaults(client):
    settings = (await client.get("/api/settings")).json()
    assert settings["study_decks"] == ["N5"]
    assert settings["card_front"] == "kanji"


@pytest.mark.asyncio
async def test_settings_are_saved_and_validated(client):
    ok = await client.post("/api/settings", json={"key": "study_decks", "value": ["N3", "N2"]})
    assert ok.status_code == 200
    assert (await client.get("/api/settings/study_decks")).json()["value"] == ["N3", "N2"]

    for key, bad in [("study_decks", ["N9"]), ("study_decks", []), ("new_cards_per_day", -1),
                     ("answer_mode", "guess"), ("card_front", 3)]:
        res = await client.post("/api/settings", json={"key": key, "value": bad})
        assert res.status_code == 422, (key, bad)
    assert (await client.post("/api/settings", json={"key": "db_version", "value": "x"})).status_code == 400


# ── Typing mode ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("romaji, kana", [
    ("taberu", "たべる"), ("kitte", "きって"), ("shinbun", "しんぶん"), ("kon'ya", "こんや"),
    ("onna", "おんな"), ("konnichiha", "こんにちは"), ("gakkou", "がっこう"), ("matcha", "まっちゃ"),
    ("jisho", "じしょ"), ("ko-hi-", "こーひー"), ("honn", "ほん"),
])
def test_romaji_to_kana(romaji, kana):
    assert romaji_to_kana(romaji) == kana


@pytest.mark.parametrize("answer", ["たべる", "タベル", "ﾀﾍﾞﾙ", "taberu", "TABERU", " たべる ", "食べる"])
def test_any_spelling_of_the_reading_is_right(answer):
    assert matches_any(answer, ["たべる", "食べる"])


@pytest.mark.parametrize("answer", ["たべた", "のむ", "", "tabe"])
def test_wrong_readings_are_wrong(answer):
    assert not matches_any(answer, ["たべる", "食べる"])


@pytest.mark.asyncio
async def test_check_endpoint_for_vocab_and_kanji(client, session):
    v = await _vocab(session, "食べる", "たべる", "N5")
    k = await _kanji(session, "食", "N5", on=("ショク", "ジキ"), kun=("く.う", "た.べる"))
    vcard = SRSCard(item_type=ItemType.vocab, item_id=v.id, due_date=clock.today_local())
    kcard = SRSCard(item_type=ItemType.kanji, item_id=k.id, due_date=clock.today_local())
    session.add_all([vcard, kcard])
    await session.flush()

    async def check(card, answer):
        return (await client.post(f"/api/cards/{card.id}/check", json={"answer": answer})).json()

    assert (await check(vcard, "taberu"))["correct"] is True
    assert (await check(vcard, "taberu"))["suggested_grade"] == 4
    wrong = await check(vcard, "nomu")
    assert wrong["correct"] is False and wrong["suggested_grade"] == 0 and "たべる" in wrong["accepted"]

    for answer in ["しょく", "ショク", "shoku", "たべる", "た", "くう"]:
        assert (await check(kcard, answer))["correct"] is True, answer
    assert (await check(kcard, "にち"))["correct"] is False


# ── Listening drill ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_listen_is_an_answer_mode(client):
    res = await client.post("/api/settings", json={"key": "answer_mode", "value": "listen"})
    assert res.status_code == 200
    assert (await client.get("/api/settings")).json()["answer_mode"] == "listen"


@pytest.mark.asyncio
async def test_listening_card_blanks_the_word_in_its_sentence(client, session):
    v = await _vocab(session, "参加", "さんか", "N3")
    v.example_jp = "会議に参加します。"
    v.example_ruby = "<ruby>会議<rt>かいぎ</rt></ruby>に<ruby>参加<rt>さんか</rt></ruby>します。"
    w = await _vocab(session, "食べる", "たべる", "N3", freq=40)
    w.example_jp = "パンを食べた。"        # conjugated: no blank possible
    await session.flush()

    cards = {c["word"]: c for c in (await client.get("/api/cards/new?deck=N3&type=vocab")).json()}
    assert cards["参加"]["example_cloze"] == "会議に＿＿＿します。"
    assert cards["参加"]["example_cloze_ruby"] == "<ruby>会議<rt>かいぎ</rt></ruby>に＿＿＿します。"
    assert cards["食べる"]["example_cloze"] is None   # the drill plays the word on its own
