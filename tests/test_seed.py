"""tests/test_seed.py — The bundled data is valid, seeding is idempotent and repairs old rows."""
from datetime import date

import pytest
from sqlalchemy import func, insert, select, update

from models.kanji import Kanji
from models.meta import Meta
from models.srs import SRSCard
from models.vocab import Vocab
from tools.seed import clear_unlisted_levels, load_core, load_sample, seed_kanji, seed_meta, seed_vocab


async def _count(conn, model) -> int:
    return (await conn.execute(select(func.count()).select_from(model))).scalar_one()


def test_sample_file_has_n5_vocab_and_kanji():
    """The bundled sample holds about 150 N5 words and 80 N5 kanji, with no duplicates."""
    vocab, kanji = load_sample()

    assert 140 <= len(vocab) <= 200
    assert len(kanji) == 80
    assert {v["jlpt_level"] for v in vocab} == {"N5"}
    assert {k["jlpt_level"] for k in kanji} == {"N5"}
    assert len({(v["word"], v["reading"]) for v in vocab}) == len(vocab)
    assert len({k["character"] for k in kanji}) == len(kanji)
    assert all(v["meaning"] for v in vocab)
    assert all(k["meaning"] and (k["on_yomi"] or k["kun_yomi"]) for k in kanji)


@pytest.mark.asyncio
async def test_seeding_twice_creates_no_duplicates(db_conn):
    """Seeding the sample a second time inserts zero rows and leaves the counts unchanged."""
    vocab, kanji = load_sample()

    assert await seed_vocab(db_conn, vocab) == len(vocab)
    assert await seed_kanji(db_conn, kanji) == len(kanji)
    await seed_meta(db_conn)
    counts = [await _count(db_conn, m) for m in (Vocab, Kanji, Meta)]

    assert await seed_vocab(db_conn, vocab) == 0
    assert await seed_kanji(db_conn, kanji) == 0
    await seed_meta(db_conn)
    assert [await _count(db_conn, m) for m in (Vocab, Kanji, Meta)] == counts


@pytest.mark.asyncio
async def test_seeding_keeps_user_settings(db_conn):
    """Re-seeding never overwrites a setting the user has changed."""
    await seed_meta(db_conn)
    await db_conn.execute(update(Meta).where(Meta.key == "new_cards_per_day").values(value="5"))

    await seed_meta(db_conn)

    value = (await db_conn.execute(select(Meta.value).where(Meta.key == "new_cards_per_day"))).scalar_one()
    assert value == "5"


@pytest.mark.asyncio
async def test_reseeding_fixes_a_wrong_level_and_keeps_the_card(db_conn):
    """A database seeded with a wrong level (the old importer labelled everything N4) is repaired
    by seeding again, and the learner's SRS card for that word survives."""
    vocab, _ = load_sample()
    taberu = next(v for v in vocab if v["word"] == "食べる")
    vocab_id = (await db_conn.execute(
        insert(Vocab).values(word="食べる", reading="たべる", meaning="old", part_of_speech="", jlpt_level="N4")
        .returning(Vocab.id)
    )).scalar_one()
    await db_conn.execute(insert(SRSCard).values(
        item_type="vocab", item_id=vocab_id, ease_factor=2.5, interval_days=6, reps=2, due_date=date.today(),
    ))

    await seed_vocab(db_conn, [taberu])

    row = (await db_conn.execute(select(Vocab).where(Vocab.id == vocab_id))).one()
    assert row.jlpt_level == "N5"
    assert row.meaning == taberu["meaning"]
    card = (await db_conn.execute(select(SRSCard).where(SRSCard.item_id == vocab_id))).one()
    assert card.reps == 2


@pytest.mark.asyncio
async def test_seeding_fills_search_keys(db_conn):
    """Katakana readings and kanji readings are stored as hiragana keys for search."""
    vocab, kanji = load_core()
    await seed_vocab(db_conn, [v for v in vocab if v["word"] in ("食べる", "コーヒー")])
    await seed_kanji(db_conn, [k for k in kanji if k["character"] == "日"])

    keys = dict((await db_conn.execute(select(Vocab.word, Vocab.reading_key))).all())
    assert keys["食べる"] == "たべる"
    assert keys["コーヒー"] == "こーひー"
    nichi = (await db_conn.execute(select(Kanji).where(Kanji.character == "日"))).one()
    assert "にち" in nichi.reading_keys.split()
    assert "ひ" in nichi.reading_keys.split()
    assert "sun" in nichi.meaning_text


@pytest.mark.asyncio
async def test_core_data_seeds_every_level(db_conn):
    """Seeding the committed N5–N1 data gives study items at every level."""
    vocab, kanji = load_core()
    assert await seed_vocab(db_conn, vocab) == len(vocab)
    assert await seed_kanji(db_conn, kanji) == len(kanji)

    levels = dict((await db_conn.execute(
        select(Vocab.jlpt_level, func.count()).group_by(Vocab.jlpt_level)
    )).all())
    assert set(levels) == {"N5", "N4", "N3", "N2", "N1"}
    assert levels["N3"] > 1500


@pytest.mark.asyncio
async def test_words_outside_the_lists_lose_their_level(db_conn):
    """Rows from an old import that are not in the N5–N1 lists stay (for lookup) but leave the decks."""
    vocab, kanji = load_sample()
    await db_conn.execute(insert(Vocab).values(
        word="Α", reading="アルファ", meaning="alpha", part_of_speech="", jlpt_level="N5"))
    await seed_vocab(db_conn, vocab)

    await clear_unlisted_levels(db_conn, vocab, kanji)

    alpha = (await db_conn.execute(select(Vocab.jlpt_level).where(Vocab.word == "Α"))).scalar_one()
    assert alpha is None
    taberu = (await db_conn.execute(select(Vocab.jlpt_level).where(Vocab.word == "食べる"))).scalar_one()
    assert taberu == "N5"
