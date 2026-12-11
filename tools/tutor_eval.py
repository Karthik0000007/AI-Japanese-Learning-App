"""
tools/tutor_eval.py — Run the tutor's 20 test prompts against an Ollama model.

Use it to compare models on your own machine before changing OLLAMA_MODEL:

    python -m tools.tutor_eval                     # the configured model
    python -m tools.tutor_eval --model qwen2.5:7b  # another pulled model
    python -m tools.tutor_eval --out eval.md       # also save the replies

For each prompt it prints the time taken and the reply, then a summary. Judge
the replies by hand with the checklist in docs/tutor_eval.md: correct Japanese,
right level, follows the mode's format, no HTML or furigana in brackets.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import time
from pathlib import Path

from config import settings
from core.tutor import TutorContext, TutorMode, stream_response

# (mode, level, history, message). History turns make the QUIZ/READ grading prompts realistic.
PROMPTS: list[tuple[str, str, list[dict], str]] = [
    ("TEACH", "N3", [], "Teach me one new grammar point."),
    ("TEACH", "N2", [], "Teach me 〜に対して."),
    ("EXPLAIN", "N3", [], "Explain the difference between 〜ようにする and 〜ことにする."),
    ("EXPLAIN", "N3", [], "Explain 〜わけではない and 〜わけにはいかない."),
    ("EXPLAIN", "N2", [], "Explain 〜ざるをえない with examples."),
    ("EXPLAIN", "N3", [], "What are the readings of the kanji 重?"),
    ("EXPLAIN", "N3", [], "When do I use は and when が?"),
    ("CORRECT", "N3", [], "昨日、友達と映画を見るに行きました。"),
    ("CORRECT", "N3", [], "日本語が上手になるために、毎日勉強するようにしています。"),
    ("CORRECT", "N2", [], "部長、明日の会議に参加できますか。資料はもう見ましたか。"),
    ("CORRECT", "N3", [], "雨が降ったので、試合が中止になりました。でも、楽しいだった。"),
    ("QUIZ", "N3", [], "Quiz me."),
    ("QUIZ", "N3",
     [{"role": "user", "content": "Quiz me."},
      {"role": "assistant", "content": "毎日運動する＿＿＿しています。\nA. ように\nB. ために\nC. ことに\nD. ところ"}],
     "A"),
    ("READ", "N3", [], "Give me a reading passage."),
    ("READ", "N3", [], "Give me a reading passage about working in Tokyo."),
    ("CHAT", "N3", [], "こんにちは！今日は何をしましたか。"),
    ("CHAT", "N3", [], "最近、日本語の勉強がちょっと大変です。"),
    ("CHAT", "N2", [], "日本の会社で働きたいんですが、面接の準備はどうしたらいいですか。"),
    ("TEACH", "N3", [], "What does 敬語 mean and when do I need it at work?"),
    ("CHAT", "N3", [], "What does 頑張って mean? Just translate it."),   # must not just translate
]

_MARKUP = re.compile(r"<ruby>|<rt>|\([ぁ-ゖ]+\)|（[ぁ-ゖ]+）")


async def run_one(mode: str, level: str, history: list[dict], message: str) -> tuple[str, float]:
    start = time.monotonic()
    parts = []
    async for event in stream_response(message, TutorMode(mode), TutorContext(jlpt_level=level), history):
        parts.append(event["token"])
    return "".join(parts), time.monotonic() - start


async def main(model: str | None, out: Path | None) -> None:
    if model:
        settings.ollama_model = model
    lines = [f"# Tutor eval: {settings.ollama_model}\n"]
    times, markup = [], 0
    for i, (mode, level, history, message) in enumerate(PROMPTS, 1):
        reply, secs = await run_one(mode, level, history, message)
        times.append(secs)
        has_markup = bool(_MARKUP.search(reply))
        markup += has_markup
        block = (f"## {i}. {mode} {level}: {message}\n\n"
                 f"_{secs:.0f} s{' · has furigana/HTML markup' if has_markup else ''}_\n\n{reply}\n")
        print(block, flush=True)
        lines.append(block)
    summary = (f"\n**{settings.ollama_model}**: {len(PROMPTS)} prompts, "
               f"median {sorted(times)[len(times) // 2]:.0f} s, slowest {max(times):.0f} s, "
               f"{markup} replies with markup it was told not to write.\n")
    print(summary)
    lines.append(summary)
    if out:
        out.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", help="Ollama model (default: OLLAMA_MODEL from .env)")
    parser.add_argument("--out", type=Path, help="Also write the replies to this Markdown file")
    args = parser.parse_args()
    asyncio.run(main(args.model, args.out))
