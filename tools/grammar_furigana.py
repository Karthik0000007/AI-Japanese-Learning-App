"""
tools/grammar_furigana.py — Add furigana to the example sentences in data/grammar/*.json.

Fills the "ruby" field of every example that does not have one yet, using
pyopenjtalk (core/furigana.py). Existing "ruby" values are kept, so readings
corrected by hand are never overwritten. To regenerate one, delete its "ruby".

Run: python -m tools.grammar_furigana            (all files in data/grammar/)
     python -m tools.grammar_furigana --check    (only report examples without ruby)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.furigana import has_kanji, mark_answer, ruby_reading, strip_ruby, to_ruby  # noqa: E402
from core.text_normalize import is_kana  # noqa: E402

GRAMMAR_DIR = Path(__file__).parent.parent / "data" / "grammar"


def fill_answer_reading(ex: dict, check_only: bool) -> int:
    """A kanji answer (に関して) gets its kana reading from the furigana, for typing mode."""
    if is_kana(ex["answer"]) or ex.get("answer_reading") or not ex.get("ruby") or check_only:
        return 0
    marked = mark_answer(ex["ruby"], ex["answer"])
    span = marked[marked.index("<mark>") + 6:marked.index("</mark>")]
    ex["answer_reading"] = ruby_reading(span)
    return 1


def fill(path: Path, check_only: bool) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = changed = 0
    for point in data["points"]:
        for ex in point["examples"]:
            if ex.get("ruby") or not has_kanji(ex["jp"]):
                changed += fill_answer_reading(ex, check_only)
                continue
            missing += 1
            if not check_only:
                ruby = to_ruby(ex["jp"])
                if strip_ruby(ruby) != ex["jp"]:
                    sys.exit(f"{path.name} {point['slug']}: furigana changed the sentence")
                ex["ruby"] = ruby
                fill_answer_reading(ex, check_only)
    if not check_only and (missing or changed):
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return missing


def main() -> None:
    parser = argparse.ArgumentParser(description="Add furigana to grammar examples.")
    parser.add_argument("--check", action="store_true", help="report missing furigana, change nothing")
    args = parser.parse_args()
    try:
        import pyopenjtalk  # noqa: F401
    except ImportError:
        if not args.check:
            sys.exit("pyopenjtalk is needed: pip install -r requirements-speech.txt")

    for path in sorted(GRAMMAR_DIR.glob("*.json")):
        n = fill(path, args.check)
        print(f"[furigana] {path.name}: {n} example(s) {'without' if args.check else 'given'} furigana")


if __name__ == "__main__":
    main()
