"""
core/text_normalize.py — Make Japanese text comparable for search and answer checking.

Japanese has several ways to write the same thing:
  * full-width vs half-width:  ｅａｔ = eat,  ﾀﾍﾞﾙ = タベル  (fixed by NFKC)
  * katakana vs hiragana:      タベル = たべる,  on'yomi ニチ = にち
  * dictionary markup:         kun'yomi "た.べる" (okurigana dot), "-び" (affix dash)

search_key() folds all of these to one form, so stored keys and user input match.
"""
from __future__ import annotations

import unicodedata

_KATA_START, _KATA_END = ord("ァ"), ord("ヶ")   # ァ..ヶ map 1:1 onto ぁ..ゖ
_KATA_TO_HIRA_OFFSET = 0x60


def nfkc(s: str) -> str:
    """Unicode NFKC: full-width ASCII → ASCII, half-width katakana → full-width."""
    return unicodedata.normalize("NFKC", s).strip()


def kata_to_hira(s: str) -> str:
    return "".join(
        chr(ord(c) - _KATA_TO_HIRA_OFFSET) if _KATA_START <= ord(c) <= _KATA_END else c
        for c in s
    )


def search_key(s: str) -> str:
    """The comparable form of any user input or stored word/reading."""
    return kata_to_hira(nfkc(s)).lower()


def reading_key(reading: str) -> str:
    """A KANJIDIC2 reading without its markup: "た.べる" → "たべる", "-び" → "び", "ニチ" → "にち"."""
    return search_key(reading.replace(".", "").replace("-", ""))


def is_kana(s: str) -> bool:
    """True if s is non-empty and written only in hiragana/katakana (and the long-vowel mark)."""
    return bool(s) and all("ぁ" <= c <= "ゖ" or "ァ" <= c <= "ヺ" or c == "ー" for c in s)


# ─── Romaji → hiragana (Hepburn, plus the common wāpuro spellings) ───────────

_ROMAJI: dict[str, str] = {}


def _add(row: str, kana: str) -> None:
    for syllable, k in zip(row.split(), kana.split()):
        _ROMAJI[syllable] = k


_add("a i u e o", "あ い う え お")
for _c, _kana in {
    "k": "か き く け こ", "g": "が ぎ ぐ げ ご", "s": "さ し す せ そ", "z": "ざ じ ず ぜ ぞ",
    "t": "た ち つ て と", "d": "だ ぢ づ で ど", "n": "な に ぬ ね の", "h": "は ひ ふ へ ほ",
    "b": "ば び ぶ べ ぼ", "p": "ぱ ぴ ぷ ぺ ぽ", "m": "ま み む め も", "r": "ら り る れ ろ",
}.items():
    _add(" ".join(_c + v for v in "aiueo"), _kana)
for _c, _i in {"k": "き", "g": "ぎ", "n": "に", "h": "ひ", "b": "び", "p": "ぴ", "m": "み", "r": "り"}.items():
    _add(f"{_c}ya {_c}yu {_c}yo", f"{_i}ゃ {_i}ゅ {_i}ょ")
_add("ya yu yo wa wo wi we", "や ゆ よ わ を うぃ うぇ")
_add("shi chi tsu fu ji si ti tu hu zi di du", "し ち つ ふ じ し ち つ ふ じ ぢ づ")
_add("sha shu sho she sya syu syo", "しゃ しゅ しょ しぇ しゃ しゅ しょ")
_add("cha chu cho che cya cyu cyo tya tyu tyo", "ちゃ ちゅ ちょ ちぇ ちゃ ちゅ ちょ ちゃ ちゅ ちょ")
_add("ja ju jo je jya jyu jyo zya zyu zyo", "じゃ じゅ じょ じぇ じゃ じゅ じょ じゃ じゅ じょ")
_add("fa fi fe fo vu va vi ve vo", "ふぁ ふぃ ふぇ ふぉ ゔ ゔぁ ゔぃ ゔぇ ゔぉ")
_add("thi dhi twu", "てぃ でぃ とぅ")
_add("xa xi xu xe xo la li lu le lo", "ぁ ぃ ぅ ぇ ぉ ぁ ぃ ぅ ぇ ぉ")
_add("xya xyu xyo lya lyu lyo xtsu ltsu xtu ltu", "ゃ ゅ ょ ゃ ゅ ょ っ っ っ っ")
_ROMAJI.update({"n'": "ん", "-": "ー"})
_ROMAJI_MAX = max(len(k) for k in _ROMAJI)
_VOWELS_Y = set("aiueoy")


def romaji_to_kana(text: str) -> str:
    """
    "taberu" → "たべる", "kitte" → "きって", "shinbun" → "しんぶん", "kon'ya" → "こんや".
    Letters that do not form a syllable are kept as they are.
    """
    s, out, i = text.lower(), [], 0
    while i < len(s):
        c = s[i]
        nxt = s[i + 1] if i + 1 < len(s) else ""
        # Double consonant → small っ (kitte, zasshi, matcha)
        if c == nxt and c.isalpha() and c not in "aiueon":
            out.append("っ")
            i += 1
            continue
        if c == "t" and s.startswith("tch", i):
            out.append("っ")
            i += 1
            continue
        # "nn": ん, and if a vowel follows, the second n starts the next syllable
        # (Hepburn "onna" = おんな, "konnichiwa" = こんにちわ; IME-style "honn" = ほん)
        if c == "n" and nxt == "n":
            after = s[i + 2] if i + 2 < len(s) else ""
            out.append("ん")
            i += 1 if after in _VOWELS_Y else 2
            continue
        # n before a consonant or at the end → ん (shinbun, hon)
        if c == "n" and nxt not in _VOWELS_Y and nxt != "'":
            out.append("ん")
            i += 1
            continue
        for size in range(_ROMAJI_MAX, 0, -1):
            chunk = s[i:i + size]
            if chunk in _ROMAJI:
                out.append(_ROMAJI[chunk])
                i += size
                break
        else:
            out.append(c)
            i += 1
    return "".join(out)


def answer_key(answer: str) -> str:
    """A typed answer in comparable form: spaces dropped (Japanese has none), romaji → kana."""
    key = "".join(search_key(answer).split())
    if key and key.isascii():
        key = kata_to_hira(romaji_to_kana(key))
    return key


def matches_any(answer: str, accepted: list[str]) -> bool:
    """True if the typed answer equals one accepted spelling (kana/width/romaji-insensitive)."""
    key = answer_key(answer)
    return bool(key) and key in {reading_key(a.strip("～〜")) for a in accepted if a}


def search_variants(query: str) -> tuple[str, str | None]:
    """
    The comparable search key, plus a kana version when the query is romaji
    ("taberu" → "たべる"). The kana version is None for English words that do not
    spell out kana ("eat" → "えあt" is not kana, so it is only searched as English).
    """
    key = search_key(query)
    if key and key.isascii():
        kana = romaji_to_kana(key)
        if is_kana(kana):
            return key, kana
    return key, None
