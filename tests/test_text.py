"""tests/test_text.py — Japanese text normalisation and furigana (pure functions, no DB)."""
import pytest

from core.furigana import ruby_for_word, strip_ruby, to_ruby
from core.text_normalize import is_kana, kata_to_hira, reading_key, search_key

# ── Normalisation ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw", ["たべる", "タベル", "ﾀﾍﾞﾙ", " たべる "])
def test_kana_variants_share_one_search_key(raw):
    assert search_key(raw) == "たべる"


def test_full_width_ascii_is_folded():
    assert search_key("ｅａｔ") == search_key("EAT") == "eat"


def test_kanji_is_left_alone():
    assert search_key("食べる") == "食べる"


def test_kata_to_hira_keeps_the_long_vowel_mark():
    assert kata_to_hira("コーヒー") == "こーひー"


@pytest.mark.parametrize("raw, key", [("ニチ", "にち"), ("た.べる", "たべる"), ("-び", "び"), ("ひと.つ", "ひとつ")])
def test_kanjidic_reading_markup_is_removed(raw, key):
    assert reading_key(raw) == key


def test_is_kana():
    assert is_kana("たべる") and is_kana("コーヒー")
    assert not is_kana("食べる") and not is_kana("") and not is_kana("eat")


# ── Furigana ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("surface, reading, expected", [
    ("食べる", "たべる", "<ruby>食<rt>た</rt></ruby>べる"),
    ("学校", "ガッコウ", "<ruby>学校<rt>がっこう</rt></ruby>"),
    ("取り扱い", "とりあつかい", "<ruby>取<rt>と</rt></ruby>り<ruby>扱<rt>あつか</rt></ruby>い"),
    ("お母さん", "おかあさん", "お<ruby>母<rt>かあ</rt></ruby>さん"),
    ("たべる", "たべる", "たべる"),
])
def test_ruby_goes_over_the_kanji_only(surface, reading, expected):
    assert ruby_for_word(surface, reading) == expected


def test_unalignable_reading_covers_the_whole_word():
    """If the kana in the word are not in the reading, fall back to one <rt> for the word."""
    assert ruby_for_word("今日は", "きょうわ") == "<ruby>今日は<rt>きょうわ</rt></ruby>"


def test_strip_ruby_gives_back_the_text():
    assert strip_ruby("<ruby>学校<rt>がっこう</rt></ruby>へ<ruby>行<rt>い</rt></ruby>く") == "学校へ行く"


def test_to_ruby_reads_a_sentence():
    pytest.importorskip("pyopenjtalk")
    out = to_ruby("学校へ行く")
    assert out == "<ruby>学校<rt>がっこう</rt></ruby>へ<ruby>行<rt>い</rt></ruby>く"
    assert to_ruby("今日は雨です。") == "<ruby>今日<rt>きょう</rt></ruby>は<ruby>雨<rt>あめ</rt></ruby>です。"
