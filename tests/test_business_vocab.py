"""tests/test_business_vocab.py — The business deck's words: the data file, seeding the tag, browsing."""
import pytest
from sqlalchemy import insert, select

from core.furigana import strip_ruby
from core.text_normalize import search_key
from models.vocab import Vocab
from tools.build_business import read_word_list
from tools.seed import load_business, load_core, seed_tag_deck

LEVELS = {"N5", "N4", "N3", "N2", "N1"}


@pytest.fixture(scope="module")
def business():
    return load_business()


@pytest.fixture(scope="module")
def core_vocab():
    return {(v["word"], v["reading"]): v for v in load_core()[0]}


def _words(business) -> dict[tuple[str, str], dict]:
    return {(w["word"], w["reading"]): w for w in business["words"]}


# ── The data file ────────────────────────────────────────────────────────────

def test_every_listed_word_was_built(business):
    """data/business_vocab.json is up to date with data/business_words.txt (one entry per line)."""
    assert business["tag"] == "business"
    assert len(business["words"]) == len(read_word_list()) >= 350
    assert len(_words(business)) == len(business["words"])     # no duplicates


def test_entries_are_complete(business):
    for w in business["words"]:
        assert w["word"] and w["reading"] and w["meaning"], w
        assert w["jlpt_level"] in LEVELS | {None}, w
        assert isinstance(w["freq_rank"], int), w


def test_jlpt_words_match_the_jlpt_data_and_the_rest_are_new(business, core_vocab):
    """A JLPT word is copied from the JLPT data (only the tag is added); no word is added twice."""
    for key, w in _words(business).items():
        if w["jlpt_level"]:
            assert core_vocab[key]["jlpt_level"] == w["jlpt_level"], key
        else:
            assert key not in core_vocab, key


@pytest.mark.parametrize("word, reading, level", [
    ("打合せ", "うちあわせ", "N2"),   # listed as 打ち合わせ: the JLPT row's spelling is kept
    ("会議", "かいぎ", "N4"),
    ("稟議", "りんぎ", None),
    ("明日", "みょうにち", None),     # the formal reading, not the N5 word 明日 (あした)
])
def test_known_words(business, word, reading, level):
    assert _words(business)[(word, reading)]["jlpt_level"] == level


def test_own_meanings_replace_jmdicts_first_sense(business):
    """横ばい is "levelling off" at work, not JMdict's first sense "crawling sideways"."""
    assert _words(business)[("横ばい", "よこばい")]["meaning"].startswith("levelling off")


def test_example_furigana_matches_the_sentence(business):
    for w in business["words"]:
        if w["example_ruby"]:
            assert strip_ruby(w["example_ruby"]) == w["example_jp"], w["word"]


def test_word_list_reads_meanings_and_katakana(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("# comment\n稟議 りんぎ\nコスト\n横ばい よこばい = levelling off  # note\n", encoding="utf-8")
    assert read_word_list(path) == {
        ("稟議", "りんぎ"): None,
        ("コスト", "コスト"): None,
        ("横ばい", "よこばい"): "levelling off",
    }


# ── Seeding the tag ──────────────────────────────────────────────────────────

def _entry(word, reading, level):
    return {"word": word, "reading": reading, "meaning": "m", "part_of_speech": "noun", "jlpt_level": level,
            "freq_rank": 10, "example_jp": None, "example_en": None, "example_ruby": None}


async def _row(conn, word):
    return (await conn.execute(select(Vocab.jlpt_level, Vocab.tags).where(Vocab.word == word))).one()


@pytest.mark.asyncio
async def test_seeding_tags_jlpt_words_and_adds_the_others(db_conn):
    await db_conn.execute(insert(Vocab).values(
        word="見積り", reading="みつもり", meaning="estimate", part_of_speech="noun", jlpt_level="N1", tags=["mine"]))
    deck = {"tag": "business", "words": [_entry("見積り", "みつもり", "N1"), _entry("稟議", "りんぎ", None)]}

    await seed_tag_deck(db_conn, deck)
    await seed_tag_deck(db_conn, deck)          # twice: still one tag, one row

    assert await _row(db_conn, "見積り") == ("N1", ["mine", "business"])
    assert await _row(db_conn, "稟議") == (None, ["business"])
    assert len((await db_conn.execute(select(Vocab.id).where(Vocab.word == "稟議"))).all()) == 1


@pytest.mark.asyncio
async def test_a_word_taken_off_the_list_loses_only_that_tag(db_conn):
    deck = {"tag": "business", "words": [_entry("見積り", "みつもり", None), _entry("稟議", "りんぎ", None)]}
    await seed_tag_deck(db_conn, deck)
    await db_conn.execute(Vocab.__table__.update().where(Vocab.word == "見積り").values(tags=["business", "mine"]))

    await seed_tag_deck(db_conn, {"tag": "business", "words": deck["words"][1:]})

    assert (await _row(db_conn, "見積り")).tags == ["mine"]
    assert (await _row(db_conn, "稟議")).tags == ["business"]


# ── Studying and browsing ────────────────────────────────────────────────────

async def _vocab(session, word, reading, level, tags=()):
    session.add(Vocab(word=word, reading=reading, meaning="m", part_of_speech="noun",
                      jlpt_level=level, freq_rank=10, tags=list(tags),
                      word_key=search_key(word), reading_key=search_key(reading)))
    await session.flush()


@pytest.mark.asyncio
async def test_business_deck_offers_words_without_a_level(client, session):
    await _vocab(session, "稟議", "りんぎ", None, ["business"])
    await _vocab(session, "交渉", "こうしょう", "N3", ["business"])
    await _vocab(session, "猫", "ねこ", "N5")

    new = (await client.get("/api/cards/new?deck=business&type=vocab")).json()

    assert sorted(c["word"] for c in new) == ["交渉", "稟議"]
    assert all("business" in c["tags"] for c in new)


@pytest.mark.asyncio
async def test_vocab_browser_filters_by_tag_and_shows_business_words(client, session):
    await _vocab(session, "稟議", "りんぎ", None, ["business"])
    await _vocab(session, "交渉", "こうしょう", "N3", ["business"])
    await _vocab(session, "猫", "ねこ", "N5")
    await _vocab(session, "Α", "アルファ", None)        # dictionary-only: never browsed

    def words(resp):
        return sorted(v["word"] for v in resp.json()["items"])

    assert words(await client.get("/api/vocab?tag=business")) == ["交渉", "稟議"]
    assert words(await client.get("/api/vocab")) == ["交渉", "猫", "稟議"]
    assert words(await client.get("/api/vocab?level=N3")) == ["交渉"]
    assert words(await client.get("/api/vocab?search=ringi")) == ["稟議"]
    assert (await client.get("/api/vocab?tag=Bad-Tag")).status_code == 422
