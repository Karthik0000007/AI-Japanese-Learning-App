"""tests/test_sentences.py — Sentence mining, "My deck" and the lookup popup's dictionary search."""
import importlib.util

import pytest
from sqlalchemy import func, insert, select

from core.furigana import strip_ruby
from core.lookup import lookup_terms
from core.text_normalize import search_key
from models.sentence import Sentence
from models.srs import ItemType, ReviewLog, SRSCard
from models.vocab import Vocab
from tests.test_study_decks import _setting
from tools.seed import dictionary_rows, seed_dictionary

HAS_OPENJTALK = importlib.util.find_spec("pyopenjtalk") is not None
needs_openjtalk = pytest.mark.skipif(not HAS_OPENJTALK, reason="pyopenjtalk not installed")


async def _vocab(session, word, reading, level, freq=30, tags=None) -> Vocab:
    """A word with its search keys, as tools/seed.py stores it."""
    v = Vocab(word=word, reading=reading, meaning="m", part_of_speech="noun", jlpt_level=level,
              freq_rank=freq, tags=tags or [], word_key=search_key(word), reading_key=search_key(reading))
    session.add(v)
    await session.flush()
    return v


# ── Which words a selection is looked up as ─────────────────────────────────

def test_terms_start_with_the_whole_selection_then_get_shorter():
    terms = lookup_terms("「会議の資料」")
    assert terms[0] == "会議の資料"            # brackets around the selection are dropped
    assert terms[-3:] == ["会議の", "会議", "会"] or terms[-2:] == ["会議の", "会"]  # 会議 may come 2nd


def test_a_single_kana_is_never_looked_up():
    """の or か on its own would match dozens of words."""
    assert "か" not in lookup_terms("かいぎ")
    assert lookup_terms("かいぎ")[0] == "かいぎ"


def test_katakana_and_full_width_are_matched_as_stored():
    assert lookup_terms("カイギ")[0] == "かいぎ"


def test_text_without_japanese_has_no_terms():
    assert lookup_terms("Hello!") == []
    assert lookup_terms("  ") == []


@needs_openjtalk
def test_a_conjugated_verb_is_looked_up_in_its_dictionary_form():
    terms = lookup_terms("読みませんでした")
    assert terms.index("読む") < terms.index("読み")   # the verb before the noun 読み


@needs_openjtalk
def test_the_polite_prefix_is_skipped():
    """お電話 → 電話, not the single お (尾, 緒, 小, ...)."""
    assert lookup_terms("お電話ありがとうございます")[1] == "電話"
    assert lookup_terms("ご確認ください")[1] == "確認"


@needs_openjtalk
def test_a_word_is_also_looked_up_by_its_reading():
    """打ち合わせ is listed as 打合せ: its reading finds it, after the written forms."""
    terms = lookup_terms("打ち合わせをしました")
    assert terms.index("打ち合わせ") < terms.index("うちあわせ")


@needs_openjtalk
@pytest.mark.asyncio
async def test_lookup_finds_another_spelling(client, session):
    await _vocab(session, "打合せ", "うちあわせ", "N2")
    hits = (await client.get("/api/vocab/lookup", params={"q": "打ち合わせ"})).json()
    assert [h["word"] for h in hits] == ["打合せ"]


# ── GET /api/vocab/lookup ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_lookup_finds_the_longest_word_at_the_start(client, session):
    await _vocab(session, "会議", "かいぎ", "N4")
    await _vocab(session, "会", "かい", "N3")
    await _vocab(session, "資料", "しりょう", "N3")
    hits = (await client.get("/api/vocab/lookup", params={"q": "会議の資料を"})).json()
    assert [h["word"] for h in hits] == ["会議", "会"]


@pytest.mark.asyncio
async def test_lookup_includes_dictionary_only_words(client, session):
    """The browser hides words with no level and no deck; the popup shows them, after JLPT words."""
    await _vocab(session, "稟議", "りんぎ", None)
    hits = (await client.get("/api/vocab/lookup", params={"q": "稟議"})).json()
    assert [h["word"] for h in hits] == ["稟議"]


@pytest.mark.asyncio
async def test_lookup_puts_jlpt_words_before_dictionary_only_ones(client, session):
    await _vocab(session, "橋", "はし", None, freq=1)
    await _vocab(session, "箸", "はし", "N5", freq=40)
    hits = (await client.get("/api/vocab/lookup", params={"q": "ハシ"})).json()
    assert [h["word"] for h in hits] == ["箸", "橋"]


@needs_openjtalk
@pytest.mark.asyncio
async def test_lookup_of_a_conjugated_verb(client, session):
    await _vocab(session, "食べる", "たべる", "N5")
    hits = (await client.get("/api/vocab/lookup", params={"q": "食べました"})).json()
    assert hits[0]["word"] == "食べる"


@pytest.mark.asyncio
async def test_lookup_of_english_is_empty(client):
    assert (await client.get("/api/vocab/lookup", params={"q": "meeting"})).json() == []


# ── The optional full dictionary (seed --dictionary) ────────────────────────

def _jmdict(word, reading, meaning="dictionary meaning"):
    return {"word": word, "reading": reading, "meaning": meaning, "part_of_speech": "noun (common) (futsuumeishi)",
            "jlpt_level": "N4", "example_jp": None, "example_en": None}


def test_dictionary_rows_have_no_level_and_no_repeats():
    rows = dictionary_rows([_jmdict("稟議", "りんぎ"), _jmdict("稟議", "りんぎ", "other sense")])
    assert len(rows) == 1
    assert rows[0]["jlpt_level"] is None and rows[0]["reading_key"] == "りんぎ"
    assert rows[0]["part_of_speech"] == "noun"


@pytest.mark.asyncio
async def test_dictionary_seed_keeps_jlpt_words_and_fills_missing_keys(db_conn):
    """A JLPT word keeps its level and meaning; an old row without search keys gets them."""
    await db_conn.execute(insert(Vocab).values(
        word="会議", reading="かいぎ", meaning="meeting", part_of_speech="noun", jlpt_level="N4"))
    await seed_dictionary(db_conn, [_jmdict("会議", "かいぎ"), _jmdict("稟議", "りんぎ")])
    await seed_dictionary(db_conn, [_jmdict("稟議", "りんぎ")])        # twice: still one row

    rows = {r.word: r for r in (await db_conn.execute(
        select(Vocab.word, Vocab.jlpt_level, Vocab.meaning, Vocab.word_key).where(Vocab.word.in_(["会議", "稟議"]))
    )).all()}
    assert (rows["会議"].jlpt_level, rows["会議"].meaning, rows["会議"].word_key) == ("N4", "meeting", "会議")
    assert (rows["稟議"].jlpt_level, rows["稟議"].word_key) == (None, "稟議")


# ── "My deck": words ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_word_is_added_to_and_removed_from_my_deck(client, session):
    v = await _vocab(session, "稟議", "りんぎ", None, tags=["business"])
    assert (await client.post(f"/api/vocab/{v.id}/mine")).json()["tags"] == ["business", "mine"]
    assert (await client.post(f"/api/vocab/{v.id}/mine")).json()["tags"] == ["business", "mine"]  # once
    assert (await client.delete(f"/api/vocab/{v.id}/mine")).json()["tags"] == ["business"]
    assert (await client.post("/api/vocab/999999/mine")).status_code == 404


# ── Saving sentences ─────────────────────────────────────────────────────────

async def _save(client, jp, **extra):
    return await client.post("/api/sentences", json={"jp": jp, **extra})


@pytest.mark.asyncio
async def test_a_sentence_is_saved_once_with_furigana(client, session):
    first = (await _save(client, "会議の資料を\n読みました。", source="tutor")).json()
    assert first["created"] and first["jp"] == "会議の資料を 読みました。"   # one line
    assert strip_ruby(first["ruby"]) == first["jp"]
    if HAS_OPENJTALK:
        assert "<rt>かいぎ</rt>" in first["ruby"]

    again = (await _save(client, "会議の資料を 読みました。", en="I read the meeting papers.")).json()
    assert not again["created"] and again["id"] == first["id"]
    assert again["en"] == "I read the meeting papers."      # a meaning fills the empty one
    count = await session.scalar(select(func.count()).select_from(Sentence))
    assert count == 1


@pytest.mark.asyncio
async def test_saving_says_whether_my_deck_is_studied(client, session):
    await _setting(session, "study_decks", '["N3"]')
    assert (await _save(client, "了解しました。")).json()["deck_on"] is False
    await _setting(session, "study_decks", '["N3", "mine"]')
    assert (await _save(client, "了解しました。")).json()["deck_on"] is True


@pytest.mark.parametrize("body", [
    {"jp": "Thank you."},                      # no Japanese
    {"jp": ""},
    {"jp": "あ" * 301},
    {"jp": "はい。", "source": "web"},          # unknown source
])
@pytest.mark.asyncio
async def test_bad_sentences_are_refused(client, body):
    assert (await client.post("/api/sentences", json=body)).status_code == 422


# ── Studying them in the "mine" deck ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_my_deck_offers_saved_sentences_and_my_words(client, session):
    await _vocab(session, "稟議", "りんぎ", None, tags=["mine"])
    await _vocab(session, "猫", "ねこ", "N5")
    await _save(client, "お世話になっております。", en="Thank you for your continued support.")
    await _setting(session, "study_decks", '["mine"]')
    await _setting(session, "study_types", '["vocab"]')

    new = (await client.get("/api/cards/new")).json()
    assert [c["item_type"] for c in new] == ["vocab", "sentence"]
    sentence = new[1]
    assert sentence["jp"] == "お世話になっております。"
    assert sentence["meaning"] == "Thank you for your continued support."
    assert strip_ruby(sentence["ruby"]) == sentence["jp"]


@pytest.mark.asyncio
async def test_sentences_stay_out_of_other_decks_and_named_types(client, session):
    await _save(client, "お世話になっております。")
    assert (await client.get("/api/cards/new?deck=N5")).json() == []
    assert (await client.get("/api/cards/new?deck=mine&type=vocab")).json() == []
    assert len((await client.get("/api/cards/new?deck=mine&type=sentence")).json()) == 1


@pytest.mark.asyncio
async def test_a_sentence_card_is_reviewed_listed_and_deleted(client, session):
    saved = (await _save(client, "少々お待ちください。")).json()
    card = (await client.post("/api/cards/new?deck=mine&type=sentence")).json()[0]
    assert card["card_id"] and card["item_type"] == "sentence"

    review = await client.post("/api/cards/review", json={"card_id": card["card_id"], "grade": 4})
    assert review.status_code == 200
    listed = (await client.get("/api/sentences")).json()
    assert listed[0]["id"] == saved["id"] and listed[0]["due_date"] == review.json()["next_due"]

    assert (await client.delete(f"/api/sentences/{saved['id']}")).json() == {"ok": True}
    assert await session.get(Sentence, saved["id"]) is None
    left = await session.scalar(select(func.count()).select_from(SRSCard).where(SRSCard.item_type == ItemType.sentence))
    logs = await session.scalar(select(func.count()).select_from(ReviewLog).where(ReviewLog.card_id == card["card_id"]))
    assert left == 0 and logs == 0
    assert (await client.delete(f"/api/sentences/{saved['id']}")).status_code == 404
