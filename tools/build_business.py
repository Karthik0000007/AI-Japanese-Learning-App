"""
tools/build_business.py — Build data/business_vocab.json: the words of the "business" deck.

Input:  data/business_words.txt, a hand-written list ("word reading" per line).
Output: data/business_vocab.json, one entry per listed word:
  • a word that is already in the JLPT N5–N1 data (data/jlpt_core.json.gz), with the
    same reading, is copied from it, level included: the seed only adds the "business"
    tag to that row. A different spelling of the same JMdict entry counts (見積もり is
    the N1 word 見積り), a different reading does not (明日 みょうにち is not 明日 あした);
  • any other word gets its meaning, part of speech, frequency and an example sentence
    from JMdict_e_examp (like tools/build_jlpt.py) and no JLPT level.

Every listed word must be in JMdict; the build stops and names the ones that are not.

Run:  python -m tools.build_business     (needs data/sources/, see tools/build_jlpt.py)
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path
from typing import Any

from lxml import etree

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.furigana import has_kanji, to_ruby  # noqa: E402
from tools.build_jlpt import _examples, _freq_bucket, _src, pick_example  # noqa: E402
from tools.build_sample import XML_LANG, short_pos  # noqa: E402

DATA_DIR = Path(__file__).parent.parent / "data"
WORD_LIST = DATA_DIR / "business_words.txt"
CORE = DATA_DIR / "jlpt_core.json.gz"
OUTPUT = DATA_DIR / "business_vocab.json"
TAG = "business"


def read_word_list(path: Path = WORD_LIST) -> dict[tuple[str, str], str | None]:
    """{(word, reading): meaning or None} in list order; a katakana word is its own reading.

    "横ばい よこばい = levelling off" overrides JMdict's first meaning ("crawling sideways").
    """
    words: dict[tuple[str, str], str | None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            head, _, meaning = line.partition(" = ")
            parts = head.split()
            key = (parts[0], parts[1] if len(parts) > 1 else parts[0])
            if key in words:
                sys.exit(f"Listed twice in {path.name}: {key}")
            words[key] = meaning.strip() or None
    return words


def main() -> None:
    words = read_word_list()

    with gzip.open(CORE, "rt", encoding="utf-8") as f:
        core = {(v["word"], v["reading"]): v for v in json.load(f)["vocab"]}

    found = lookup(set(words))
    missing = [w for w in words if w not in found]
    if missing:
        sys.exit(f"Not in JMdict, fix {WORD_LIST.name}: {missing}")

    entries, in_core = [], 0
    for (word, reading), own_meaning in words.items():
        info = found[(word, reading)]
        # The JLPT row for this word: exact, or another spelling of the same entry and reading
        twins = [(word, reading)] + sorted(k for k in info["keys"] if k[1] == reading and k != (word, reading))
        core_key = next((k for k in twins if k in core), None)
        if core_key:
            in_core += 1
            entries.append({k: core[core_key][k] for k in ENTRY_FIELDS})
            continue
        example = pick_example(info["examples"])
        entries.append({
            "word": word,
            "reading": reading,
            "meaning": own_meaning or info["meaning"],
            "part_of_speech": info["pos"],
            "jlpt_level": None,
            "freq_rank": info["freq"],
            "example_jp": example[0] if example else None,
            "example_en": example[1] if example else None,
            "example_ruby": to_ruby(example[0]) if example and has_kanji(example[0]) else None,
        })

    data = {
        "source": (
            "Word list written for this project (data/business_words.txt, MIT). Meanings, parts of "
            "speech and example sentences: JMdict (c) EDRDG, CC BY-SA 4.0, with Tatoeba sentences "
            "(CC BY 2.0 FR). Built by tools/build_business.py."
        ),
        "tag": TAG,
        "words": entries,
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    with_example = sum(1 for e in entries if e["example_jp"])
    print(f"[business] {len(entries)} words: {in_core} already in the JLPT lists (tagged), "
          f"{len(entries) - in_core} business-only; {with_example} with an example sentence.")
    print(f"[business] Wrote {OUTPUT}")


ENTRY_FIELDS = ["word", "reading", "meaning", "part_of_speech", "jlpt_level", "freq_rank",
                "example_jp", "example_en", "example_ruby"]


def lookup(wanted: set[tuple[str, str]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The most common JMdict entry for each wanted (word, reading)."""
    best: dict[tuple[str, str], tuple[tuple[int, int], dict[str, Any]]] = {}
    with gzip.open(_src("JMdict_e_examp.gz"), "rb") as f:
        for _, entry in etree.iterparse(f, tag="entry"):
            kebs = [k.text for k in entry.findall("k_ele/keb")]
            rebs = [r.text for r in entry.findall("r_ele/reb")]
            keys = {(reb, reb) for reb in rebs} | {(keb, reb) for keb in kebs for reb in rebs}
            hits = keys & wanted
            if hits:
                rank = (_freq_bucket(entry), int(entry.findtext("ent_seq")))
                sense = entry.find("sense")
                glosses = [g.text for g in sense.findall("gloss") if g.text and g.get(XML_LANG, "eng") == "eng"]
                pos = sense.find("pos")
                info = {
                    "keys": keys,
                    "meaning": "; ".join(glosses[:3]),
                    "pos": short_pos(pos.text if pos is not None else ""),
                    "freq": rank[0],
                    "examples": _examples(entry),
                }
                for key in hits:
                    if key not in best or rank < best[key][0]:
                        best[key] = (rank, info)
            entry.clear()
    return {key: info for key, (_, info) in best.items()}


if __name__ == "__main__":
    main()
