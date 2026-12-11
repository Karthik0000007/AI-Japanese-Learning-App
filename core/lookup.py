"""
core/lookup.py — Which dictionary words to try for a piece of selected Japanese text.

The lookup popup (select text in a tutor reply or an example) asks
GET /api/vocab/lookup?q=…; this module turns the selection into search keys,
best first, the way pop-up dictionaries scan text:

  1. the whole selection                       会議
  2. the dictionary form of its first word     読みませんでした → 読む, お電話 → 電話
     and, if it is not conjugated, its reading  打ち合わせ → うちあわせ (also finds 打合せ)
     (needs pyopenjtalk, which is optional; without it this step is skipped)
  3. the selection cut short, longest first    会議の資料を → 会議の資料, 会議の, 会議

Every key is a search_key() (hiragana, NFKC), the form stored in vocab.word_key
and vocab.reading_key, so カイギ and かいぎ find 会議 too.
"""
from __future__ import annotations

import re

from core.text_normalize import kata_to_hira, search_key

MAX_SELECTION = 12        # longer selections are cut: dictionary words are short
_EDGE = " 　「」『』（）()［］[]【】、。，．,.!?！？…・〜~\"'\n\t"
_KANJI = re.compile(r"[一-鿿㐀-䶿々]")
_JAPANESE = re.compile(r"[ぁ-ゖァ-ヺー一-鿿㐀-䶿々]")


def has_japanese(text: str) -> bool:
    return bool(_JAPANESE.search(text))


def base_forms(text: str) -> list[str]:
    """
    The dictionary form of the first word of `text` (読みました → [読む]) and, when the word
    is written as in the dictionary, its reading too, which finds other spellings
    (打ち合わせ → [打ち合わせ, うちあわせ]). [] without pyopenjtalk.
    """
    try:
        import pyopenjtalk
    except ImportError:
        return []
    for word in pyopenjtalk.run_frontend(text):
        # Skip punctuation, particles and the polite お／ご in front of the word (「を読む」 → 読む)
        if word["pos"] in ("記号", "助詞", "接頭詞") or not has_japanese(word["string"]):
            continue
        orig = word.get("orig") or word["string"]
        if orig in ("*", word["string"]):
            return [word["string"], kata_to_hira(word["read"])]
        return [orig]
    return []


def lookup_terms(selection: str) -> list[str]:
    """Search keys to try for `selection`, best first, without repeats."""
    text = selection.strip(_EDGE)[:MAX_SELECTION]
    if not has_japanese(text):
        return []
    terms = [text, *base_forms(text)]
    # Shorter and shorter starts of the selection; a single character only if it is a kanji
    terms += [text[:n] for n in range(len(text) - 1, 0, -1) if n > 1 or _KANJI.match(text[0])]
    return list(dict.fromkeys(k for k in (search_key(t) for t in terms) if k))
