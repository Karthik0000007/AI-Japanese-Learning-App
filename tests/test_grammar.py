"""tests/test_grammar.py — Grammar data is well-formed; grammar is browsable and studied as cloze cards."""
import re

import pytest

from core import clock
from core.furigana import BLANK, blank_out, mark_answer, ruby_reading, strip_ruby
from core.text_normalize import is_kana
from models.grammar import Grammar
from models.srs import ItemType, SRSCard
from tools.seed import grammar_row, load_grammar

POINTS = load_grammar()


# ── The data files ───────────────────────────────────────────────────────────

def test_slugs_are_unique():
    slugs = [p["slug"] for p in POINTS]
    assert len(slugs) == len(set(slugs))


@pytest.mark.parametrize("point", POINTS, ids=lambda p: p["slug"])
def test_point_is_complete(point):
    assert point["level"] in {"N5", "N4", "N3", "N2", "N1", None}
    assert point.get("category", "jlpt") in {"jlpt", "keigo", "business"}
    assert point["pattern"] and point["meaning_en"] and point["formation"] and point["nuance"]
    assert point.get("style", "neutral") in {"casual", "neutral", "polite", "formal", "written"}
    assert len(point["examples"]) >= 2


@pytest.mark.parametrize("point", POINTS, ids=lambda p: p["slug"])
def test_examples_make_good_cloze_cards(point):
    for ex in point["examples"]:
        assert ex["en"], ex
        # The blanked part appears exactly once, so the card has exactly one blank
        assert ex["jp"].count(ex["answer"]) == 1, ex
        # Typing mode: the answer can be typed in kana (or romaji). A kanji answer
        # (に関して) carries its kana reading, and only a kanji answer needs one.
        if is_kana(ex["answer"]):
            assert "answer_reading" not in ex, ex
        else:
            assert is_kana(ex.get("answer_reading", "")), ex
        # Other right answers (keigo: いらっしゃいます / おいでになります) are typed in kana
        assert all(is_kana(a) for a in ex.get("alternatives", [])), ex
        assert isinstance(ex.get("hint", ""), str), ex


def test_keigo_cards_say_which_form_is_wanted():
    keigo = [p for p in POINTS if p.get("category") == "keigo"]
    assert len(keigo) >= 30
    for p in keigo:
        assert p["level"] is None
        assert all(ex.get("hint") for ex in p["examples"]), p["slug"]


@pytest.mark.parametrize("point", POINTS, ids=lambda p: p["slug"])
def test_furigana_matches_the_sentence(point):
    for ex in point["examples"]:
        ruby = ex.get("ruby")
        if not ruby:
            continue
        assert strip_ruby(ruby) == ex["jp"], ex
        for reading in re.findall(r"<rt>(.*?)</rt>", ruby):
            assert is_kana(reading), (reading, ex["jp"])
        # The blank lands in the visible text, not in a reading, and covers exactly the answer
        assert strip_ruby(blank_out(ruby, ex["answer"])) == blank_out(ex["jp"], ex["answer"])
        # A kanji answer's reading agrees with its furigana
        if "answer_reading" in ex:
            marked = mark_answer(ruby, ex["answer"])
            span = marked[marked.index("<mark>") + 6:marked.index("</mark>")]
            assert ruby_reading(span) == ex["answer_reading"], ex


def test_n3_has_grammar():
    assert sum(1 for p in POINTS if p["level"] == "N3") >= 30


def test_search_key_drops_the_tilde_and_notes():
    row = grammar_row({"slug": "x", "level": "N3", "pattern": "〜ように (purpose)", "meaning_en": "so that",
                       "examples": []}, 0)
    assert row["pattern_key"] == "ように"


def test_blank_out_skips_readings():
    ruby = "<ruby>程<rt>ほど</rt></ruby>よいほど"
    assert blank_out(ruby, "ほど") == f"<ruby>程<rt>ほど</rt></ruby>よい{BLANK}"


KANJI_ANSWER = "<ruby>彼<rt>かれ</rt></ruby>に<ruby>関<rt>かん</rt></ruby>しては<ruby>知<rt>し</rt></ruby>らない。"


def test_blank_out_crosses_ruby_tags_for_kanji_answers():
    assert blank_out(KANJI_ANSWER, "に関して") == f"<ruby>彼<rt>かれ</rt></ruby>{BLANK}は<ruby>知<rt>し</rt></ruby>らない。"


def test_mark_answer_keeps_furigana():
    assert mark_answer(KANJI_ANSWER, "に関して") == (
        "<ruby>彼<rt>かれ</rt></ruby><mark>に<ruby>関<rt>かん</rt></ruby>して</mark>は<ruby>知<rt>し</rt></ruby>らない。")
    assert mark_answer("毎日歩く。", "歩く") == "毎日<mark>歩く</mark>。"


def test_blank_never_cuts_a_ruby_element_in_half():
    """Half of 関係 is still blanked as the whole word, so the HTML stays valid."""
    assert blank_out("<ruby>関係<rt>かんけい</rt></ruby>がある", "関") == f"{BLANK}がある"


def test_ruby_reading():
    assert ruby_reading(KANJI_ANSWER) == "かれにかんしてはしらない。"


def test_kanji_pattern_is_found_by_its_reading():
    row = grammar_row({"slug": "x", "level": "N2", "pattern": "〜に関して", "pattern_reading": "〜にかんして",
                       "meaning_en": "about", "examples": []}, 0)
    assert row["pattern_key"] == "に関して にかんして"
    assert "pattern_reading" not in row


# ── API ──────────────────────────────────────────────────────────────────────

async def _grammar(session, slug="n3-test", level="N3", category="jlpt", pattern="〜ようにする") -> Grammar:
    g = Grammar(
        slug=slug, level=level, category=category, pattern=pattern, meaning_en="to make a point of",
        formation="Vる＋ようにする", nuance="habit", pattern_key=pattern.replace("〜", ""), freq_rank=0,
        examples=[
            {"jp": "毎日歩くようにしている。", "en": "I make a point of walking every day.", "answer": "ようにしている",
             "ruby": "<ruby>毎日<rt>まいにち</rt></ruby><ruby>歩<rt>ある</rt></ruby>くようにしている。"},
            {"jp": "早く寝るようにします。", "en": "I'll try to sleep early.", "answer": "ようにします"},
        ],
    )
    session.add(g)
    await session.flush()
    return g


@pytest.mark.asyncio
async def test_list_and_search_grammar(client, session):
    await _grammar(session)
    await _grammar(session, slug="n2-test", level="N2", pattern="〜にかかわらず")

    n3 = (await client.get("/api/grammar?level=N3")).json()
    assert [g["slug"] for g in n3["items"]] == ["n3-test"]
    for query in ["ように", "ヨウニ", "〜ようにする", "point of"]:
        found = (await client.get("/api/grammar", params={"search": query})).json()
        assert "n3-test" in [g["slug"] for g in found["items"]], query
    assert (await client.get("/api/grammar/n3-test")).json()["pattern"] == "〜ようにする"
    assert (await client.get("/api/grammar/nope")).status_code == 404


@pytest.mark.asyncio
async def test_grammar_cards_are_cloze_and_rotate_examples(client, session):
    g = await _grammar(session)
    new = (await client.post("/api/cards/new?deck=N3&type=grammar")).json()
    card = next(c for c in new if c["item_id"] == g.id)
    assert card["item_type"] == "grammar"
    assert card["example"]["cloze"] == f"毎日歩く{BLANK}。"
    assert BLANK in card["example"]["cloze_ruby"] and "<rt>まいにち</rt>" in card["example"]["cloze_ruby"]
    assert card["example"]["answer_ruby"].endswith("<mark>ようにしている</mark>。")

    # Typing mode checks the blanked part
    for answer in ["ようにしている", "younishiteiru", "youni shiteiru", "ように　している"]:
        check = (await client.post(f"/api/cards/{card['card_id']}/check", json={"answer": answer})).json()
        assert check["correct"] is True, answer
    check = (await client.post(f"/api/cards/{card['card_id']}/check", json={"answer": "ことにしている"})).json()
    assert check["correct"] is False

    # After one successful review, the card shows the next example
    await client.post("/api/cards/review", json={"card_id": card["card_id"], "grade": 4})
    srs = await session.get(SRSCard, card["card_id"])
    srs.due_date = clock.today_local()
    await session.flush()
    due = (await client.get("/api/cards/due?type=grammar")).json()
    assert due[0]["example"]["answer"] == "ようにします"


@pytest.mark.asyncio
async def test_kanji_answer_can_be_typed_as_kanji_kana_or_romaji(client, session):
    g = Grammar(slug="n2-ni-kanshite", level="N2", pattern="〜に関して", meaning_en="about; regarding",
                pattern_key="に関して にかんして", freq_rank=0, examples=[
                    {"jp": "彼に関しては知らない。", "en": "I don't know about him.", "answer": "に関して",
                     "answer_reading": "にかんして", "ruby": KANJI_ANSWER.replace("しては<ruby>知", "しては<ruby>知")}])
    session.add(g)
    await session.flush()
    card = (await client.post("/api/cards/new?deck=N2&type=grammar")).json()[0]
    assert card["example"]["cloze"] == f"彼{BLANK}は知らない。"
    assert "<mark>に<ruby>関<rt>かん</rt></ruby>して</mark>" in card["example"]["answer_ruby"]
    for answer in ["に関して", "にかんして", "ニカンシテ", "nikanshite"]:
        check = (await client.post(f"/api/cards/{card['card_id']}/check", json={"answer": answer})).json()
        assert check["correct"] is True, answer
    check = (await client.post(f"/api/cards/{card['card_id']}/check", json={"answer": "について"})).json()
    assert check["correct"] is False
    found = (await client.get("/api/grammar", params={"search": "kanshite"})).json()
    assert [x["slug"] for x in found["items"]] == ["n2-ni-kanshite"]


@pytest.mark.asyncio
async def test_grammar_counts_in_level_progress(client, session):
    await _grammar(session)
    before = next(s for s in (await client.get("/api/progress")).json()["level_stats"] if s["level"] == "N3")
    session.add(SRSCard(item_type=ItemType.grammar, item_id=(await _grammar(session, slug="n3-b")).id,
                        due_date=clock.today_local()))
    await session.flush()
    after = next(s for s in (await client.get("/api/progress")).json()["level_stats"] if s["level"] == "N3")
    assert after["total"] == before["total"] + 1
    assert after["young"] == before["young"] + 1


@pytest.mark.asyncio
async def test_business_deck_takes_keigo_and_business_grammar(client, session):
    await _grammar(session, slug="biz-1", level=None, category="business", pattern="お世話になっております")
    await _grammar(session)
    new = (await client.get("/api/cards/new?deck=business&type=grammar")).json()
    assert [c["slug"] for c in new] == ["biz-1"]


@pytest.mark.asyncio
async def test_keigo_is_in_the_business_deck_and_accepts_alternatives(client, session):
    session.add(Grammar(slug="keigo-kuru", level=None, category="keigo", pattern="来る → いらっしゃる",
                        meaning_en="come", formation="f", nuance="n", style="formal",
                        examples=[{"jp": "お客様が受付にお見えになりました。", "en": "A customer has arrived.",
                                   "answer": "お見えになりました", "answer_reading": "おみえになりました",
                                   "hint": "来る・尊敬語", "alternatives": ["いらっしゃいました"]}]))
    await session.flush()

    cards = (await client.post("/api/cards/new?deck=business&type=grammar")).json()
    assert [c["slug"] for c in cards] == ["keigo-kuru"]
    assert cards[0]["example"]["hint"] == "来る・尊敬語"
    assert (await client.get("/api/cards/new?deck=N3&type=grammar")).json() == []   # not in JLPT decks

    card_id = cards[0]["card_id"]
    for answer, ok in [("お見えになりました", True), ("omieninarimashita", True),
                       ("いらっしゃいました", True), ("来ました", False)]:
        res = (await client.post(f"/api/cards/{card_id}/check", json={"answer": answer})).json()
        assert res["correct"] is ok, answer
