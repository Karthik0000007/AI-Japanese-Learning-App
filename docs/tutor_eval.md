# Choosing the tutor model

The tutor runs on the learner's own computer, usually a laptop without a GPU, so
the model has to be small enough to answer in reasonable time on a CPU and still
write correct, natural Japanese at N3–N2 level.

## How to compare models

`tools/tutor_eval.py` sends the same 20 prompts to a model and prints each reply
with the time it took:

```bash
ollama pull qwen2.5:3b
python -m tools.tutor_eval --model qwen2.5:3b --out eval-qwen2.5-3b.md
python -m tools.tutor_eval --model qwen2.5:7b --out eval-qwen2.5-7b.md
```

The prompts cover every mode: TEACH (2), EXPLAIN (5: look-alike N3/N2 grammar,
kanji readings, は vs が), CORRECT (4: a wrong particle/verb form, a correct
sentence, wrong politeness to a manager, an い-adjective error), QUIZ (2: asking
and grading an answer from history), READ (2), CHAT (4, one in English asking
for a plain translation) and one about keigo.

## Checklist for each reply

1. **Japanese is correct and natural.** No invented words, wrong conjugations or
   Chinese characters that are not used in Japanese.
2. **Right level.** N3 prompts use N3-or-easier words; READ passages are 200–400
   characters.
3. **Follows the mode.** QUIZ gives four options and does not reveal the answer;
   a QUIZ answer in history gets marked before the next question; CORRECT quotes
   each error and gives the fixed text; it does not just translate on request.
4. **Plain text.** No HTML or furigana in brackets (the script counts replies
   that have them): the app adds furigana itself.
5. **Speed.** On a CPU, the median reply should finish in well under a minute.

## Results

Results on the author's laptop (CPU only) are below. Re-run the script after
changing the prompts in `core/tutor.py` or trying a new model.

### qwen2.5:3b (2026-12-10, CPU only)

**Fast, but not reliable enough to teach N3–N2 grammar on its own.**

- Speed: median 5 s per reply, slowest 42 s (long EXPLAIN answers). Usable on a laptop.
- Format: follows the modes well. QUIZ gives four options; READ writes a passage with
  three questions in Japanese; CHAT replies are short, natural Japanese.
- Accuracy problems:
  - Grammar explanations are often wrong: it says 〜ようにする shows hesitation, mixes up
    〜わけではない and 〜わけにはいかない, and writes 「遅刻するざるをえない」.
  - CORRECT misses real errors (「映画を見るに行きました」 and 「楽しいだった」 pass) and
    "fixes" correct ones (「雨が降ったので」).
  - QUIZ grading from history was wrong: it marked the right answer (A. ように) as incorrect.
  - Kanji readings are invented (重 read にょう).
  - It ignores "no romaji", and its romaji is often wrong.
  - It translated 頑張って when asked to, against rule 1.

**What this means for the app.** The authored grammar cards, data and furigana
are the reliable teaching content. The 3B tutor is fine for CHAT practice and
READ passages, but its grammar explanations and corrections should not be trusted
without checking. "Explain with tutor" passes the authored notes to the model to
reduce this, but a 3B model can still contradict them. A 7B model is the next
thing to try.

### qwen2.5:7b (2026-12-10, same laptop, CPU only)

**Slower, and still not reliable for grammar.**

- Speed: median 18 s, slowest 131 s: about 3–4 times slower than the 3B model.
- Better than 3B: it caught 「映画を見るに行きました」 → 見に行きました and graded the QUIZ
  answer from history correctly. READ and CHAT replies are natural.
- Still wrong where it matters for N3–N2:
  - 〜わけにはいかない explained as "cannot be the case", with ungrammatical examples
    (「ただ単なる批判ではわけにはいかない」); 〜ざるをえない attached to the wrong verb form
    (「作成ざるをえない」, 「帰るざるをえない」).
  - It called a correct sentence (「毎日勉強するようにしています」) unnatural.
  - Kanji readings invented (重い read ちゅうい) and furigana in brackets with wrong readings.
  - Chinese words slip into replies (为了, 错误用法).

### Follow-up: CORRECT mode (2026-12-11, qwen2.5:7b and 3b)

Sentence: 「昨日、友達と映画を見に行きましたでした。とても面白いでした。」

- With the old prompt ("Do NOT translate it into English", and no language named for
  the explanation), 7B explained every error **in Chinese**; the furigana step then put
  Japanese readings over the Chinese. The prompt now says "Explain WHY it is wrong, in
  English" and the persona says "Never write Chinese"; two runs after the change were in English.
- The corrections were still wrong: both runs turned the sentence into 見に行きませんでした
  ("did not go"), and one kept 面白いでした. CORRECT checks are practice, not a verdict.
- Role-play (7B, 電話応対): 田中部長はご不在で… uses an honorific for one's own boss when
  speaking to an outside caller, the ウチ／ソト mistake the scenario is meant to teach.

## Decision

Neither model can be trusted to *teach* grammar, and 7B costs 3–4 times the
waiting time on a CPU. So:

- The default stays **qwen2.5:3b**: fast enough for conversation on a laptop.
- The tutor is positioned as **practice**, not the source of truth: CHAT, READ
  passages, QUIZ drills and (in M4) business role-play. The tutor page says that
  replies can contain mistakes and points to the grammar cards.
- Explanations should be **grounded in the authored data**: "Explain with tutor"
  sends the grammar point's notes, which fixed the 〜ようにする explanation in testing.
- A learner with a GPU can set `OLLAMA_MODEL` to a larger model and re-run this
  script to check it.
