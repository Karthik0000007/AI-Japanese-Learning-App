"""tests/test_jlpt_data.py — The committed JLPT N5–N1 data (data/jlpt_core.json.gz) is sound."""
from collections import Counter

import pytest

from core.furigana import strip_ruby
from tools.seed import load_core

LEVELS = {"N5", "N4", "N3", "N2", "N1"}


@pytest.fixture(scope="module")
def core():
    return load_core()


def test_every_level_has_a_sensible_amount_of_vocab(core):
    """The real JLPT lists hold roughly 700 / 650 / 2,100 / 1,800 / 2,700 words."""
    vocab, _ = core
    counts = Counter(v["jlpt_level"] for v in vocab)
    assert 600 <= counts["N5"] <= 800
    assert 550 <= counts["N4"] <= 800
    assert 1500 <= counts["N3"] <= 2500
    assert 1500 <= counts["N2"] <= 2500
    assert 2000 <= counts["N1"] <= 3500


def test_every_level_has_a_sensible_amount_of_kanji(core):
    """N3 and N2 are split properly (the old KANJIDIC2 field merges them)."""
    _, kanji = core
    counts = Counter(k["jlpt_level"] for k in kanji)
    assert 70 <= counts["N5"] <= 110
    assert 150 <= counts["N4"] <= 200
    assert 300 <= counts["N3"] <= 450
    assert 300 <= counts["N2"] <= 450
    assert 1000 <= counts["N1"] <= 1400


def test_vocab_entries_are_complete_and_unique(core):
    vocab, _ = core
    assert len({(v["word"], v["reading"]) for v in vocab}) == len(vocab)
    for v in vocab:
        assert v["word"] and v["reading"] and v["meaning"], v
        assert v["jlpt_level"] in LEVELS, v
        assert isinstance(v["freq_rank"], int), v


def test_kanji_entries_are_complete_and_unique(core):
    _, kanji = core
    assert len({k["character"] for k in kanji}) == len(kanji)
    for k in kanji:
        assert len(k["character"]) == 1, k
        assert k["meaning"] and (k["on_yomi"] or k["kun_yomi"]), k
        assert k["jlpt_level"] in LEVELS, k


@pytest.mark.parametrize("word, reading, level", [
    ("食べる", "たべる", "N5"),
    ("様々", "さまざま", "N3"),     # from the N3 list
    ("作法", "さほう", "N3"),
    ("相変わらず", "あいかわらず", "N3"),
])
def test_known_words_have_their_list_level(core, word, reading, level):
    vocab, _ = core
    match = [v for v in vocab if v["word"] == word and v["reading"] == reading]
    assert [v["jlpt_level"] for v in match] == [level]


@pytest.mark.parametrize("character, level", [("日", "N5"), ("政", "N3"), ("議", "N3"), ("経", "N3")])
def test_known_kanji_have_their_list_level(core, character, level):
    _, kanji = core
    assert next(k["jlpt_level"] for k in kanji if k["character"] == character) == level


def test_most_words_have_an_example_sentence(core):
    vocab, _ = core
    with_example = [v for v in vocab if v["example_jp"]]
    assert len(with_example) / len(vocab) > 0.8
    assert all(v["example_en"] for v in with_example)


def test_example_furigana_matches_the_sentence(core):
    """Removing the furigana from example_ruby gives back example_jp exactly."""
    vocab, _ = core
    ruby = [v for v in vocab if v["example_ruby"]]
    assert ruby, "examples should carry furigana"
    for v in ruby:
        assert strip_ruby(v["example_ruby"]) == v["example_jp"], v["word"]


def test_kanji_example_words_are_not_harder_than_the_kanji(core):
    vocab, kanji = core
    order = {lvl: i for i, lvl in enumerate(["N5", "N4", "N3", "N2", "N1"])}
    level_of = {f"{v['word']} ({v['reading']})": v["jlpt_level"] for v in vocab}
    for k in kanji:
        if k["example_word"]:
            assert k["character"] in k["example_word"]
            assert order[level_of[k["example_word"]]] <= order[k["jlpt_level"]], k
