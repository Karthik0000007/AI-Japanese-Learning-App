"""tests/test_search.py — Japanese-aware vocab and kanji search (audit A3, A4)."""
import pytest

from core.text_normalize import romaji_to_kana, search_variants
from models.kanji import Kanji
from models.vocab import Vocab
from tools.seed import kanji_row, vocab_row


async def _add_words(session) -> None:
    for word, reading, meaning, freq in [
        ("食べる", "たべる", "to eat", 10),
        ("食べ物", "たべもの", "food", 20),
        ("食堂", "しょくどう", "dining hall; cafeteria", 30),
        ("雨", "あめ", "rain", 40),
    ]:
        session.add(Vocab(**vocab_row({"word": word, "reading": reading, "meaning": meaning,
                                       "part_of_speech": "", "jlpt_level": "N5", "freq_rank": freq})))
    # A dictionary-only row (no level) is never shown in the browser
    session.add(Vocab(**vocab_row({"word": "食べ放題", "reading": "たべほうだい", "meaning": "all you can eat",
                                   "part_of_speech": "", "jlpt_level": None})))
    await session.flush()


async def _add_kanji(session) -> None:
    for char, on, kun, meaning in [
        ("日", ["ニチ", "ジツ"], ["ひ", "-び", "-か"], ["day", "sun", "Japan"]),
        ("人", ["ジン", "ニン"], ["ひと", "-り", "-と"], ["person"]),
        ("本", ["ホン"], ["もと"], ["book", "origin"]),
        ("曜", ["ヨウ"], [], ["weekday"]),
        ("寸", ["スン"], [], ["measurement"]),   # N1, read すん: "sun" in romaji
    ]:
        level = "N1" if char == "寸" else "N5"
        session.add(Kanji(**kanji_row({"character": char, "on_yomi": on, "kun_yomi": kun,
                                       "meaning": meaning, "jlpt_level": level, "freq_rank": 1})))
    await session.flush()


async def _words(client, query) -> list[str]:
    r = await client.get("/api/vocab", params={"search": query})
    assert r.status_code == 200
    return [v["word"] for v in r.json()["items"]]


async def _kanji(client, query) -> list[str]:
    r = await client.get("/api/kanji", params={"search": query})
    assert r.status_code == 200
    return [k["character"] for k in r.json()["items"]]


# ── Vocab ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["食べる", "たべる", "タベル", "ﾀﾍﾞﾙ", "taberu", "TABERU", "ｔａｂｅｒｕ"])
async def test_every_way_of_typing_taberu_finds_it_first(session, client, query):
    await _add_words(session)
    words = await _words(client, query)
    assert words[0] == "食べる"


@pytest.mark.asyncio
async def test_full_width_english_matches_like_ascii(session, client):
    await _add_words(session)
    assert await _words(client, "ｅａｔ") == await _words(client, "eat") == ["食べる"]


@pytest.mark.asyncio
async def test_exact_match_comes_before_prefix_and_contains(session, client):
    await _add_words(session)
    # 食べる is more frequent, but 食べ物 matches たべもの exactly
    assert await _words(client, "たべもの") == ["食べ物"]
    assert await _words(client, "たべ") == ["食べる", "食べ物"]
    # an English word inside a longer meaning is still found
    assert await _words(client, "cafeteria") == ["食堂"]


@pytest.mark.asyncio
async def test_dictionary_only_rows_are_not_browsed(session, client):
    await _add_words(session)
    assert "食べ放題" not in await _words(client, "たべ")


@pytest.mark.asyncio
async def test_like_wildcards_are_literal(session, client):
    await _add_words(session)
    assert await _words(client, "%") == []
    assert await _words(client, "_") == []


@pytest.mark.asyncio
async def test_english_word_that_is_not_romaji_still_searches_meanings(session, client):
    await _add_words(session)
    assert await _words(client, "rain") == ["雨"]
    assert await _words(client, "ame") == ["雨"]


# ── Kanji ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["日", "ニチ", "にち", "nichi", "ひ", "sun", "ＳＵＮ"])
async def test_every_way_of_looking_up_hi_finds_it_first(session, client, query):
    await _add_kanji(session)
    chars = await _kanji(client, query)
    assert chars[0] == "日"


@pytest.mark.asyncio
async def test_kun_suffix_readings_are_searchable(session, client):
    """KANJIDIC writes suffix readings as -び; searching び still finds 日."""
    await _add_kanji(session)
    assert "日" in await _kanji(client, "び")


@pytest.mark.asyncio
async def test_a_word_finds_each_of_its_kanji(session, client):
    await _add_kanji(session)
    assert set(await _kanji(client, "日本")) == {"日", "本"}


@pytest.mark.asyncio
async def test_english_meaning_and_romaji_reading_rank_by_level(session, client):
    """"sun" is both the meaning of 日 (N5) and the reading of 寸 (N1): the easier kanji comes first."""
    await _add_kanji(session)
    assert await _kanji(client, "sun") == ["日", "寸"]
    assert await _kanji(client, "sunn") == ["寸"]


@pytest.mark.asyncio
async def test_exact_reading_beats_partial_reading(session, client):
    """ひ is a whole reading of 日 but only the start of ひと (人)."""
    await _add_kanji(session)
    assert await _kanji(client, "ひ") == ["日", "人"]


# ── Helpers ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("romaji, kana", [("kitte", "きって"), ("shinbun", "しんぶん"),
                                          ("gakkou", "がっこう"), ("kon'ya", "こんや")])
def test_romaji_to_kana(romaji, kana):
    assert romaji_to_kana(romaji) == kana


def test_search_variants():
    assert search_variants("Taberu") == ("taberu", "たべる")
    assert search_variants("eat") == ("eat", None)
    assert search_variants("タベル") == ("たべる", None)
