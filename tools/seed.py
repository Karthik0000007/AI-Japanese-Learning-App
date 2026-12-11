"""
tools/seed.py — Insert vocab and kanji into PostgreSQL.

Data sources:
  (default)  data/jlpt_core.json.gz: real JLPT N5–N1 vocabulary (~8,000 words, most
             with an example sentence) and kanji (~2,200), built by tools/build_jlpt.py
             and committed to the repo, so the app needs no downloads.
  --sample   data/sample_n5.json: a small N5 set (168 words, 80 kanji) for tests.
  Always     data/grammar/*.json: grammar points written for this project.
  Not with --sample: data/business_vocab.json, the words of the "business" deck
             (tools/build_business.py): JLPT words in it get the "business" tag,
             the others are added without a JLPT level.
  --dictionary  (optional, on its own) every JMdict word, for the lookup popup only:
             ~200,000 rows with no level and no deck, so no study deck offers them.
             Words already in the database keep their level, meaning and examples.
             Downloads data/JMdict_e.gz (~10 MB) the first time.

Idempotent, and repairs old data:
  • vocab is unique on (word, reading) and kanji on character. A row that already
    exists gets its *content* updated (level, meaning, examples, search keys), so
    a database seeded with wrong levels is fixed by seeding again. Study progress
    (srs_cards) and a word's extra deck tags are never touched.
  • The N5–N1 data is the only source of JLPT levels: a word or kanji that is not
    in it (left over from an older import, or added for lookup only) keeps its row
    but loses its level, so it never appears in a JLPT study deck.
  • meta defaults are only inserted when missing, so settings the user has
    changed are never overwritten.

Run: python -m tools.seed               (JLPT N5–N1)
     python -m tools.seed --sample      (small N5 sample)
     python -m tools.seed --dictionary  (add the full dictionary for lookups)
"""
from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import re
import sys
from pathlib import Path
from typing import Any

# Allow `python tools/seed.py` as well as `python -m tools.seed`
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import literal_column, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from config import settings
from core.text_normalize import reading_key, search_key
from database.db import engine
from models.grammar import Grammar
from models.kanji import Kanji
from models.meta import META_DEFAULTS, Meta
from models.vocab import Vocab

DATA_DIR = Path(__file__).parent.parent / "data"
CORE_JSON_GZ = DATA_DIR / "jlpt_core.json.gz"
SAMPLE_JSON = DATA_DIR / "sample_n5.json"
BUSINESS_JSON = DATA_DIR / "business_vocab.json"
GRAMMAR_DIR = DATA_DIR / "grammar"

BATCH_SIZE = 500  # Rows per INSERT statement

# Columns that describe the item itself and may be refreshed by a re-seed
VOCAB_CONTENT = ["meaning", "part_of_speech", "jlpt_level", "freq_rank",
                 "example_jp", "example_en", "example_ruby", "word_key", "reading_key"]
GRAMMAR_CONTENT = ["level", "category", "pattern", "meaning_en", "formation", "nuance",
                   "style", "examples", "freq_rank", "pattern_key"]
KANJI_CONTENT = ["on_yomi", "kun_yomi", "meaning", "stroke_count", "jlpt_level", "freq_rank",
                 "example_word", "example_sentence", "reading_keys", "meaning_text"]


def load_core() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with gzip.open(CORE_JSON_GZ, "rt", encoding="utf-8") as f:
        data = json.load(f)
    return data["vocab"], data["kanji"]


def load_sample() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with open(SAMPLE_JSON, encoding="utf-8") as f:
        sample = json.load(f)
    return sample["vocab"], sample["kanji"]


def load_business() -> dict[str, Any]:
    """{"tag": "business", "words": [...]}: the business deck's words (tools/build_business.py)."""
    return json.loads(BUSINESS_JSON.read_text(encoding="utf-8"))


def load_grammar() -> list[dict[str, Any]]:
    """Every grammar point in data/grammar/*.json, in file order."""
    points = []
    for path in sorted(GRAMMAR_DIR.glob("*.json")):
        points += json.loads(path.read_text(encoding="utf-8"))["points"]
    return points


def grammar_row(point: dict[str, Any], order: int) -> dict[str, Any]:
    """A grammar point plus its search key ("〜ようにする" → "ようにする") and its order in the file."""
    bare = re.sub(r"\s*[（(].*?[)）]", "", point["pattern"]).replace("〜", "")
    point = dict(point)
    # Kanji patterns (〜に関して) carry their reading, so にかんして / kanshite also find them
    reading = point.pop("pattern_reading", "").replace("〜", "")
    return {
        "category": "jlpt",
        "formation": "",
        "nuance": "",
        "style": "neutral",
        **point,
        "freq_rank": order,
        "pattern_key": " ".join(dict.fromkeys(k for k in (search_key(bare), search_key(reading)) if k)),
    }


def vocab_row(entry: dict[str, Any]) -> dict[str, Any]:
    """A vocab entry from a data file, plus its search keys."""
    return {**entry, "word_key": search_key(entry["word"]), "reading_key": search_key(entry["reading"])}


def kanji_row(entry: dict[str, Any]) -> dict[str, Any]:
    """A kanji entry from a data file, plus its search keys (readings as hiragana, meanings as text)."""
    readings = dict.fromkeys(reading_key(r) for r in entry["on_yomi"] + entry["kun_yomi"])
    return {
        **entry,
        "reading_keys": " ".join(r for r in readings if r),
        "meaning_text": " ".join(entry["meaning"]).lower(),
    }


async def _upsert(conn, model, rows: list[dict[str, Any]], key: list[str], content: list[str]) -> int:
    """Insert new rows and refresh the content columns of existing ones. Returns the number inserted."""
    inserted = 0
    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        stmt = pg_insert(model).values(batch)
        present = [c for c in content if c in batch[0]]   # only columns this data file provides
        stmt = stmt.on_conflict_do_update(
            index_elements=key,
            set_={c: stmt.excluded[c] for c in present},
        ).returning(literal_column("xmax = 0"))           # true for inserted rows, false for updated
        result = await conn.execute(stmt)
        inserted += sum(1 for (was_inserted,) in result if was_inserted)
    return inserted


async def seed_vocab(conn, entries: list[dict[str, Any]]) -> int:
    print(f"[seed] Upserting {len(entries)} vocab entries...")
    inserted = await _upsert(conn, Vocab, [vocab_row(e) for e in entries], ["word", "reading"], VOCAB_CONTENT)
    print(f"[seed] Vocab: {inserted} new rows, {len(entries) - inserted} refreshed.")
    return inserted


async def seed_grammar(conn, points: list[dict[str, Any]]) -> int:
    print(f"[seed] Upserting {len(points)} grammar points...")
    rows = [grammar_row(p, i) for i, p in enumerate(points)]
    inserted = await _upsert(conn, Grammar, rows, ["slug"], GRAMMAR_CONTENT)
    print(f"[seed] Grammar: {inserted} new rows, {len(points) - inserted} refreshed.")
    return inserted


async def seed_kanji(conn, entries: list[dict[str, Any]]) -> int:
    print(f"[seed] Upserting {len(entries)} kanji entries...")
    inserted = await _upsert(conn, Kanji, [kanji_row(e) for e in entries], ["character"], KANJI_CONTENT)
    print(f"[seed] Kanji: {inserted} new rows, {len(entries) - inserted} refreshed.")
    return inserted


async def seed_meta(conn) -> None:
    """Insert default settings that are missing; never overwrite the user's values."""
    for key, value in META_DEFAULTS.items():
        stmt = pg_insert(Meta).values(key=key, value=value).on_conflict_do_nothing(index_elements=["key"])
        await conn.execute(stmt)
    print(f"[seed] Meta: {len(META_DEFAULTS)} defaults ensured.")


async def seed_tag_deck(conn, deck: dict[str, Any]) -> None:
    """Add a tag deck's own words (no JLPT level), then make the tag match the list exactly.

    Run after the JLPT data: a JLPT word in the list keeps its row and level and only
    gains the tag. A word taken off the list loses the tag (its row and cards stay).
    """
    tag, words = deck["tag"], deck["words"]
    inserted = await _upsert(conn, Vocab, [vocab_row(w) for w in words if w["jlpt_level"] is None],
                             ["word", "reading"], VOCAB_CONTENT)
    listed = {"tag": tag, "words": [w["word"] for w in words], "readings": [w["reading"] for w in words]}
    in_list = """EXISTS (SELECT 1 FROM unnest(CAST(:words AS text[]), CAST(:readings AS text[])) AS l(word, reading)
                         WHERE l.word = vocab.word AND l.reading = vocab.reading)"""
    added = await conn.execute(
        text(f"UPDATE vocab SET tags = array_append(tags, :tag) WHERE NOT (:tag = ANY(tags)) AND {in_list}"),
        listed,
    )
    removed = await conn.execute(
        text(f"UPDATE vocab SET tags = array_remove(tags, :tag) WHERE :tag = ANY(tags) AND NOT {in_list}"),
        listed,
    )
    print(f"[seed] Deck '{tag}': {len(words)} words ({inserted} new rows); "
          f"tag added to {added.rowcount}, removed from {removed.rowcount}.")


async def clear_unlisted_levels(conn, vocab: list[dict[str, Any]], kanji: list[dict[str, Any]]) -> None:
    """Remove the JLPT level from every word and kanji that is not in the N5–N1 data."""
    # The lists go in as arrays (one parameter each): an 8,000-item IN (...) is too deep for Postgres.
    res_v = await conn.execute(
        text(
            """
            UPDATE vocab SET jlpt_level = NULL
            WHERE jlpt_level IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM unnest(CAST(:words AS text[]), CAST(:readings AS text[])) AS l(word, reading)
                WHERE l.word = vocab.word AND l.reading = vocab.reading)
            """
        ),
        {"words": [v["word"] for v in vocab], "readings": [v["reading"] for v in vocab]},
    )
    res_k = await conn.execute(
        text(
            "UPDATE kanji SET jlpt_level = NULL "
            "WHERE jlpt_level IS NOT NULL AND NOT (character = ANY(CAST(:chars AS text[])))"
        ),
        {"chars": [k["character"] for k in kanji]},
    )
    if res_v.rowcount or res_k.rowcount:
        print(f"[seed] Cleared the JLPT level of {res_v.rowcount} vocab and {res_k.rowcount} kanji "
              "rows that are not in the N5–N1 lists (kept for lookup only).")


def dictionary_rows(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """JMdict entries as level-less vocab rows, one per (word, reading)."""
    from tools.build_sample import short_pos  # "noun (common) (futsuumeishi)" → "noun"

    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for e in entries:
        row = {**e, "jlpt_level": None, "part_of_speech": short_pos(e["part_of_speech"])}
        rows.setdefault((e["word"], e["reading"]), vocab_row(row))
    return list(rows.values())


async def seed_dictionary(conn, entries: list[dict[str, Any]]) -> int:
    """Add dictionary-only words. Existing rows only get their search keys (older imports lack them)."""
    rows = dictionary_rows(entries)
    print(f"[seed] Adding {len(rows)} dictionary words (lookup only)...")
    inserted = await _upsert(conn, Vocab, rows, ["word", "reading"], ["word_key", "reading_key"])
    print(f"[seed] Dictionary: {inserted} new rows; {len(rows) - inserted} words were already there.")
    return inserted


async def main_dictionary() -> None:
    from tools.fetch_jmdict import download_jmdict, parse_jmdict

    entries = parse_jmdict(download_jmdict(), overlay={})
    async with engine.begin() as conn:
        await seed_dictionary(conn, entries)
    await engine.dispose()
    print("[seed] Done!")


async def main(sample: bool = False) -> None:
    print(f"[seed] Connecting to {settings.database_url.split('@')[-1]}...")
    if sample:
        print(f"[seed] Using the small sample {SAMPLE_JSON.name}")
        vocab, kanji = load_sample()
    else:
        print(f"[seed] Using JLPT N5–N1 data {CORE_JSON_GZ.name}")
        vocab, kanji = load_core()

    async with engine.begin() as conn:
        await seed_vocab(conn, vocab)
        await seed_kanji(conn, kanji)
        if not sample:
            await clear_unlisted_levels(conn, vocab, kanji)
            await seed_tag_deck(conn, load_business())
        await seed_grammar(conn, load_grammar())
        await seed_meta(conn)
    await engine.dispose()
    print("[seed] Done!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the database with vocab and kanji.")
    parser.add_argument(
        "--sample",
        action="store_true",
        help="load the small N5 sample (data/sample_n5.json) instead of the JLPT N5–N1 data",
    )
    parser.add_argument(
        "--dictionary",
        action="store_true",
        help="only add every JMdict word for the lookup popup (no level, never studied)",
    )
    args = parser.parse_args()
    asyncio.run(main_dictionary() if args.dictionary else main(sample=args.sample))
