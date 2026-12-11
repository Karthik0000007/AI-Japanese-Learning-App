"""
tools/build_jlpt.py — Build data/jlpt_core.json.gz: real JLPT N5–N1 vocabulary and kanji.

JMdict and KANJIDIC2 have no (current) JLPT levels, so the levels come from
Jonathan Waller's JLPT lists, and everything else from the EDRDG dictionaries:

  Which words, at which level   Waller's lists, via jamsinclair/open-anki-jlpt-decks (MIT)
  Which kanji, at which level   Waller's lists, via davidluzgouveia/kanji-data, field jlpt_new (MIT)
  Part of speech, frequency,    JMdict_e_examp (EDRDG, CC BY-SA 4.0): JMdict with Tatoeba
  example sentences             example sentences (CC BY 2.0 FR) attached to each entry
  Kanji readings and meanings   KANJIDIC2 (EDRDG, CC BY-SA 4.0)

The sources are pinned to fixed commits (see SOURCES) and listed in docs/DATA_SOURCES.md.
The output is committed to the repo, so the app and Docker image need no downloads;
re-run this script only to change the data.

Run:  python -m tools.build_jlpt --download     (first time: fetch sources into data/sources/)
      python -m tools.build_jlpt                (rebuild from the downloaded sources)

Example-sentence furigana needs pyopenjtalk (requirements-speech.txt); without it the
build still works and leaves example_ruby empty.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

from lxml import etree

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.furigana import has_kanji, to_ruby  # noqa: E402
from tools.build_sample import XML_LANG, short_pos  # noqa: E402

DATA_DIR = Path(__file__).parent.parent / "data"
SRC_DIR = DATA_DIR / "sources"
KANJIDIC_GZ = DATA_DIR / "kanjidic2.xml.gz"
OUTPUT = DATA_DIR / "jlpt_core.json.gz"
REPORT = DATA_DIR / "build_report.txt"

VOCAB_COMMIT = "1ad66734417aca9dbcca6b2d5ee440cb13ab3ba0"   # jamsinclair/open-anki-jlpt-decks
KANJI_COMMIT = "00fd7079c3890f430759536f91aa5e854ec0ca4f"   # davidluzgouveia/kanji-data
LEVELS = ["N5", "N4", "N3", "N2", "N1"]                     # easiest first: the first level wins

SOURCES: dict[str, str] = {
    **{
        f"{lvl.lower()}.csv":
        f"https://raw.githubusercontent.com/jamsinclair/open-anki-jlpt-decks/{VOCAB_COMMIT}/src/{lvl.lower()}.csv"
        for lvl in LEVELS
    },
    "kanji.json": f"https://raw.githubusercontent.com/davidluzgouveia/kanji-data/{KANJI_COMMIT}/kanji.json",
    "JMdict_e_examp.gz": "http://ftp.edrdg.org/pub/Nihongo/JMdict_e_examp.gz",
    "kanjidic2.xml.gz": "http://www.edrdg.org/kanjidic/kanjidic2.xml.gz",
}

# Example sentences: short enough to read on a card, long enough to give context
EXAMPLE_MIN, EXAMPLE_MAX, EXAMPLE_IDEAL = 6, 32, 14

_NOTE = re.compile(r"\s*[（(][^)）]*[)）]\s*")   # "かび (～がはえる)" → "かび"
_AFFIX = "～〜"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--download", action="store_true", help="download the pinned sources first")
    args = parser.parse_args()
    if args.download:
        download()

    missing = [name for name in SOURCES if not _src(name).exists()]
    if missing:
        sys.exit(f"Missing sources {missing}. Run: python -m tools.build_jlpt --download")

    report: list[str] = []
    words = read_word_lists(report)
    vocab = attach_jmdict(words, report)
    kanji = build_kanji(vocab, report)

    data = {
        "source": (
            "JLPT levels: Jonathan Waller's JLPT lists (tanos.co.uk, CC BY) via open-anki-jlpt-decks and "
            "kanji-data (MIT). Dictionary data: JMdict and KANJIDIC2, (c) EDRDG, CC BY-SA 4.0. Example "
            "sentences: Tatoeba (CC BY 2.0 FR). Built by tools/build_jlpt.py."
        ),
        "vocab": vocab,
        "kanji": kanji,
    }
    # mtime=0 makes the gzip byte-identical between identical builds (clean git diffs)
    with open(OUTPUT, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        gz.write(json.dumps(data, ensure_ascii=False, indent=0).encode("utf-8"))

    summary = summarize(vocab, kanji)
    REPORT.write_text("\n".join([summary, "", *report]) + "\n", encoding="utf-8")
    print(summary)
    print(f"[jlpt] Wrote {OUTPUT} ({OUTPUT.stat().st_size // 1024} KB); details in {REPORT}")


def _src(name: str) -> Path:
    # KANJIDIC2 may already be cached in data/ by tools/fetch_kanjidic.py
    if name == "kanjidic2.xml.gz" and KANJIDIC_GZ.exists():
        return KANJIDIC_GZ
    return SRC_DIR / name


def download() -> None:
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        print(f"[jlpt] Downloading {url}")
        urllib.request.urlretrieve(url, SRC_DIR / name)


# ─── Word lists ───────────────────────────────────────────────────────────────

def clean_form(text: str) -> str:
    """First written form, without notes: "丸い; 円い" → "丸い", "しかく しかくい" → "しかく"."""
    text = _NOTE.sub(" ", text).strip()
    return re.split(r"\s*;\s*|\s+", text)[0] if text else ""


def read_word_lists(report: list[str]) -> list[dict[str, Any]]:
    """Every (word, reading) once, at the easiest level whose list contains it, in list order."""
    seen: set[tuple[str, str]] = set()
    words = []
    for level in LEVELS:
        with open(_src(f"{level.lower()}.csv"), encoding="utf-8") as f:
            for row in csv.DictReader(f):
                word = clean_form(row["expression"])
                reading = clean_form(row["reading"]) or word
                if not word.strip(_AFFIX):
                    continue                     # e.g. a bare "～" row
                if reading.endswith("する") and not word.endswith("る"):
                    reading = reading[:-2]       # "運動 (うんどうする)" is the noun 運動 + する
                                                 # (but 刷る really is read する)
                if (word, reading) in seen:
                    report.append(f"duplicate, kept the easier level: {word} ({reading}) also in {level}")
                    continue
                seen.add((word, reading))
                words.append({
                    "word": word,
                    "reading": reading,
                    "meaning": re.sub(r"\s+", " ", row["meaning"]).strip(),
                    "jlpt_level": level,
                })
    return words


# ─── JMdict: part of speech, frequency, example sentences ────────────────────

def _lookup_keys(word: str, reading: str) -> list[tuple[str, str]]:
    """JMdict keys to try, most exact first: "～製" is the entry 製, "コピーする" the noun コピー."""
    w, r = word.strip(_AFFIX), reading.strip(_AFFIX)
    keys = [(w, r)]
    if w.endswith("する") and r.endswith("する") and len(w) > 2:
        keys.append((w[:-2], r[:-2]))
    return keys


def _freq_bucket(entry: etree._Element) -> int:
    """Lower = more common. JMdict nf01..nf48 are bands of 500 words; other priority tags ≈ 49."""
    tags = [p.text for p in entry.iter("ke_pri", "re_pri")]
    nf = [int(t[2:]) for t in tags if t.startswith("nf")]
    if nf:
        return min(nf)
    return 49 if set(tags) & {"ichi1", "news1", "spec1", "spec2", "gai1"} else 60


def _examples(entry: etree._Element) -> list[tuple[str, str, str]]:
    """(japanese, english, word-as-used) for every example sentence in the entry."""
    out = []
    for ex in entry.iter("example"):
        jp = en = None
        for sent in ex.findall("ex_sent"):
            if sent.get(XML_LANG) == "jpn":
                jp = sent.text
            elif sent.get(XML_LANG) == "eng":
                en = sent.text
        if jp and en:
            out.append((jp.strip(), en.strip(), ex.findtext("ex_text") or ""))
    return out


def pick_example(examples: list[tuple[str, str, str]]) -> tuple[str, str] | None:
    """The sentence closest to EXAMPLE_IDEAL characters that really contains the word."""
    usable = [
        (jp, en) for jp, en, used in examples
        if EXAMPLE_MIN <= len(jp) <= EXAMPLE_MAX and used and used in jp
    ]
    if not usable:
        return None
    return min(usable, key=lambda e: (abs(len(e[0]) - EXAMPLE_IDEAL), e[0]))


def attach_jmdict(words: list[dict[str, Any]], report: list[str]) -> list[dict[str, Any]]:
    wanted = {key for w in words for key in _lookup_keys(w["word"], w["reading"])}
    best: dict[tuple[str, str], tuple[tuple[int, int], dict[str, Any]]] = {}

    with gzip.open(_src("JMdict_e_examp.gz"), "rb") as f:
        for _, entry in etree.iterparse(f, tag="entry"):
            kebs = [k.text for k in entry.findall("k_ele/keb")]
            rebs = [r.text for r in entry.findall("r_ele/reb")]
            keys = {(reb, reb) for reb in rebs} | {(keb, reb) for keb in kebs for reb in rebs}
            hits = keys & wanted
            if hits:
                rank = (_freq_bucket(entry), int(entry.findtext("ent_seq")))
                pos = entry.find("sense/pos")
                info = {
                    "pos": short_pos(pos.text if pos is not None else ""),
                    "freq": rank[0],
                    "examples": _examples(entry),
                }
                for key in hits:
                    if key not in best or rank < best[key][0]:
                        best[key] = (rank, info)
            entry.clear()

    vocab = []
    for w in words:
        found = next((best[k] for k in _lookup_keys(w["word"], w["reading"]) if k in best), None)
        info = found[1] if found else None
        if info is None:
            report.append(f"not in JMdict (kept, no examples): {w['word']} ({w['reading']}) {w['jlpt_level']}")
        example = pick_example(info["examples"]) if info else None
        vocab.append({
            **w,
            "part_of_speech": info["pos"] if info else "",
            "freq_rank": info["freq"] if info else 60,
            "example_jp": example[0] if example else None,
            "example_en": example[1] if example else None,
            "example_ruby": to_ruby(example[0]) if example and has_kanji(example[0]) else None,
        })
    return vocab


# ─── Kanji ────────────────────────────────────────────────────────────────────

def build_kanji(vocab: list[dict[str, Any]], report: list[str]) -> list[dict[str, Any]]:
    with open(_src("kanji.json"), encoding="utf-8") as f:
        levels = {
            ch: f"N{info['jlpt_new']}"
            for ch, info in json.load(f).items() if info.get("jlpt_new")
        }

    rows = []
    with gzip.open(_src("kanjidic2.xml.gz"), "rb") as f:
        for _, char in etree.iterparse(f, tag="character"):
            literal = char.findtext("literal")
            if literal in levels:
                freq = char.findtext("misc/freq")
                rows.append({
                    "character": literal,
                    "on_yomi": [r.text for r in char.iter("reading") if r.get("r_type") == "ja_on"],
                    "kun_yomi": [r.text for r in char.iter("reading") if r.get("r_type") == "ja_kun"],
                    "meaning": [m.text for m in char.iter("meaning") if m.get("m_lang") is None],
                    "stroke_count": int(char.findtext("misc/stroke_count")),
                    "jlpt_level": levels[literal],
                    "freq_rank": int(freq) if freq else None,
                    "example_word": None,
                    "example_sentence": None,
                })
            char.clear()

    missing = sorted(set(levels) - {r["character"] for r in rows})
    if missing:
        report.append(f"kanji with a JLPT level but not in KANJIDIC2: {''.join(missing)}")

    # Example word: the most common word at the kanji's level or easier that uses it,
    # preferring a compound (日本) over the kanji written alone (日)
    order = {lvl: i for i, lvl in enumerate(LEVELS)}
    for row in rows:
        ch = row["character"]
        candidates = [
            v for v in vocab
            if ch in v["word"] and order[v["jlpt_level"]] <= order[row["jlpt_level"]]
        ]
        if candidates:
            v = min(candidates, key=lambda v: (v["word"].strip(_AFFIX) == ch, v["freq_rank"], len(v["word"])))
            row["example_word"] = f"{v['word']} ({v['reading']})"

    rows.sort(key=lambda r: (order[r["jlpt_level"]], r["freq_rank"] is None, r["freq_rank"] or 0))
    return rows


def summarize(vocab: list[dict[str, Any]], kanji: list[dict[str, Any]]) -> str:
    lines = ["level   vocab  with-example  kanji"]
    for lvl in LEVELS:
        v = [x for x in vocab if x["jlpt_level"] == lvl]
        ex = sum(1 for x in v if x["example_jp"])
        k = sum(1 for x in kanji if x["jlpt_level"] == lvl)
        lines.append(f"{lvl:<6} {len(v):>6} {ex:>13} {k:>6}")
    lines.append(f"total  {len(vocab):>6} {sum(1 for x in vocab if x['example_jp']):>13} {len(kanji):>6}")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
