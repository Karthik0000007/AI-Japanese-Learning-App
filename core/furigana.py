"""
core/furigana.py — Add furigana (reading aids) to Japanese text as HTML <ruby>.

  ruby_for_word("食べる", "たべる")  → "<ruby>食<rt>た</rt></ruby>べる"
  to_ruby("学校へ行く")              → "<ruby>学校<rt>がっこう</rt></ruby>へ<ruby>行<rt>い</rt></ruby>く"

ruby_for_word() is pure string logic. to_ruby() needs pyopenjtalk (optional, see
requirements-speech.txt) to split a sentence into words and read them; without it,
the text is returned unchanged, HTML-escaped. Furigana is only ever put over kanji:
the kana parts of a word (okurigana such as べる in 食べる) stay outside the <rt>.
"""
from __future__ import annotations

import html
import re

from core.text_normalize import kata_to_hira

# Kanji, plus 々 (repeat mark), 〆 and the counter ヶ, which take a reading like kanji do
_KANJI = r"一-鿿㐀-䶿々〆ヶ"
_KANJI_RUN = re.compile(f"([{_KANJI}]+)")
_HAS_KANJI = re.compile(f"[{_KANJI}]")
_RUBY_TAG = re.compile(r"<rt>.*?</rt>|<rp>.*?</rp>|<[^>]+>", re.S)


def has_kanji(text: str) -> bool:
    return bool(_HAS_KANJI.search(text))


def ruby_for_word(surface: str, reading: str) -> str:
    """
    Put the reading over the kanji parts of one word.

    The surface is split into kanji runs and kana; the kana must appear in the
    reading too, which pins down where each kanji run's reading starts and ends.
    e.g. 取り扱い / とりあつかい → 取(と) り 扱(あつか) い.
    If the reading cannot be aligned, the whole word gets one <rt>.
    """
    surface_esc = html.escape(surface)
    if not has_kanji(surface):
        return surface_esc
    reading = kata_to_hira(reading)

    parts = [p for p in _KANJI_RUN.split(surface) if p]
    pattern = "".join(
        "(.+?)" if _KANJI_RUN.fullmatch(p) else re.escape(kata_to_hira(p)) for p in parts
    )
    match = re.fullmatch(pattern, reading)
    if not match:
        return f"<ruby>{surface_esc}<rt>{html.escape(reading)}</rt></ruby>"

    out, group = [], 1
    for p in parts:
        if _KANJI_RUN.fullmatch(p):
            out.append(f"<ruby>{html.escape(p)}<rt>{html.escape(match.group(group))}</rt></ruby>")
            group += 1
        else:
            out.append(html.escape(p))
    return "".join(out)


def to_ruby(text: str) -> str:
    """Furigana for a whole sentence, using pyopenjtalk's word split and readings."""
    try:
        import pyopenjtalk
    except ImportError:
        return html.escape(text)

    # pyopenjtalk normalises some characters (full-width "２" comes back as "二"), so
    # its words are matched against the original text, which is always kept as is.
    words = [(w["string"], w["read"]) for w in pyopenjtalk.run_frontend(text)]
    out, pos = [], 0
    for i, (surface, reading) in enumerate(words):
        if text.startswith(surface, pos):
            # pyopenjtalk reads punctuation as "、": only kanji get furigana
            if has_kanji(surface) and reading and reading != "、":
                out.append(ruby_for_word(surface, reading))
            else:
                out.append(html.escape(surface))
            pos += len(surface)
        else:
            # A rewritten word: copy the original up to where the next word starts
            nxt = words[i + 1][0] if i + 1 < len(words) else ""
            end = text.find(nxt, pos + 1) if nxt else -1
            end = len(text) if end == -1 else end
            out.append(html.escape(text[pos:end]))
            pos = end
    out.append(html.escape(text[pos:]))
    result = "".join(out)
    # Safety net: never return furigana that changes the sentence
    return result if strip_ruby(result) == text else html.escape(text)


def strip_ruby(markup: str) -> str:
    """Plain text from ruby HTML: drop the <rt> readings and every tag."""
    return html.unescape(_RUBY_TAG.sub("", markup))


BLANK = "＿＿＿"
_TOKEN = re.compile(r"<[^>]+>|[^<]")
_RUBY_ELEMENT = re.compile(r"<ruby>.*?</ruby>", re.S)


def _answer_span(markup: str, answer: str) -> tuple[int, int] | None:
    """
    Where the first `answer` sits in plain text or ruby HTML, as (start, end) indexes.
    Only visible text is searched, never <rt> readings, so "ほど" cannot match a
    reading that happens to be ほど. A kanji answer such as に関して runs across tags
    (に<ruby>関<rt>かん</rt></ruby>して); the span is widened to whole <ruby>
    elements so a tag is never cut in half.
    """
    chars, where, in_rt = [], [], False
    for m in _TOKEN.finditer(markup):
        tok = m.group()
        if tok == "<rt>":
            in_rt = True
        elif tok == "</rt>":
            in_rt = False
        elif len(tok) == 1 and not in_rt:
            chars.append(tok)
            where.append(m.start())
    pos = "".join(chars).find(answer) if answer else -1
    if pos < 0:
        return None
    start, end = where[pos], where[pos + len(answer) - 1] + 1
    for el in _RUBY_ELEMENT.finditer(markup):
        if el.start() < start < el.end():
            start = el.start()
        if el.start() < end < el.end():
            end = el.end()
    return start, end


def blank_out(markup: str, answer: str, blank: str = BLANK) -> str:
    """Replace the first occurrence of `answer` with a blank, in plain text or ruby HTML."""
    span = _answer_span(markup, answer)
    if span is None:
        return markup
    return markup[:span[0]] + blank + markup[span[1]:]


def mark_answer(markup: str, answer: str) -> str:
    """Wrap the first `answer` in <mark>, keeping its furigana (for the back of a card)."""
    span = _answer_span(markup, answer)
    if span is None:
        return markup
    start, end = span
    return markup[:start] + "<mark>" + markup[start:end] + "</mark>" + markup[end:]


def ruby_reading(markup: str) -> str:
    """The kana reading of ruby HTML: 「に<ruby>関<rt>かん</rt></ruby>して」 → 「にかんして」."""
    return re.sub(r"<[^>]+>", "", re.sub(r"<ruby>[^<]*<rt>(.*?)</rt></ruby>", r"\1", markup))


_RUBY_WORD = re.compile(r"<ruby>([^<]*)<rt>[^<]*</rt></ruby>")


def drop_known_ruby(markup: str, known: set[str]) -> str:
    """
    Remove the furigana from words whose kanji are all in `known` (the "only on
    kanji above my level" setting): <ruby>学校<rt>がっこう</rt></ruby> → 学校 when 学 and 校 are known.
    """
    def keep_or_drop(m: re.Match) -> str:
        kanji = _HAS_KANJI.findall(m.group(1))
        return m.group(1) if kanji and all(k in known for k in kanji) else m.group(0)

    return _RUBY_WORD.sub(keep_or_drop, markup)


_ASCII_RUN = re.compile(r"([\x00-\x7f]+)")


def text_to_ruby(text: str) -> str:
    """
    Furigana for a tutor reply. Replies mix English and Japanese
    ("Sentence: この趣味_____、…"), and pyopenjtalk rewrites English, which would make
    to_ruby give up on the whole line. So only the Japanese runs between ASCII
    text go through to_ruby; everything else is just escaped.
    """
    return "".join(
        to_ruby(part) if has_kanji(part) else html.escape(part)
        for part in _ASCII_RUN.split(text)
    )
