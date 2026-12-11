# 🗾 Offline AI Japanese Trainer

[![CI](https://github.com/Karthik0000007/AI-Japanese-Learning-App/actions/workflows/ci.yml/badge.svg)](https://github.com/Karthik0000007/AI-Japanese-Learning-App/actions/workflows/ci.yml)

A self-hosted Japanese study app: JLPT-ordered flashcards with SM-2 spaced
repetition, vocabulary and kanji browsers, and an optional AI tutor that runs
on your own computer. One command starts it with Docker, and it works with no
internet connection once it is installed.

日本語版: [README.ja.md](README.ja.md)

| N3 word card | N3 grammar card | Dashboard |
|---|---|---|
| ![An N3 word card with its example sentence](docs/screenshots/flashcards.png) | ![An N3 grammar card: the blanked pattern and its notes](docs/screenshots/grammar.png) | ![Dashboard](docs/screenshots/dashboard.png) |

| Business role-play in the AI tutor | Lookup popup on selected Japanese |
|---|---|
| ![The tutor's phone-call role-play](docs/screenshots/tutor.png) | ![Dictionary words for a selected sentence, with "Save to My deck"](docs/screenshots/lookup.png) |

---

## Quick Start

Only [Docker](https://docs.docker.com/get-docker/) is needed.

```bash
docker compose up --build
```

Open **http://localhost:8000**. The first start creates the database, runs the
migrations and loads the JLPT N5–N1 data (about 8,000 words, most with an example
sentence, and 2,200 kanji), so the flashcards work straight away. Your data is kept
in a Docker volume.

**Add the AI tutor** (downloads Ollama and the `qwen2.5:3b` model, about 1.9 GB,
on the first run; it runs on a laptop CPU):

```bash
docker compose --profile ai up --build
```

Without the `ai` profile everything except the tutor works, and the tutor page
shows how to turn it on. Stop with `Ctrl+C` or `docker compose down`; add `-v`
to delete the data as well.

---

## Features

- **Flashcards with SM-2 spaced repetition** — grade each card Again / Hard /
  Good / Easy; the app schedules the next review. Daily cap on new cards.
- **Real JLPT N5–N1 content** — about 8,000 words and 2,200 kanji, levelled with
  Jonathan Waller's JLPT lists (see [Data Attribution](#data-attribution)), with
  example sentences and furigana.
- **N3 and N2 grammar** — 282 grammar points (128 N3, 154 N2) with formation,
  nuance notes that compare look-alike patterns, and example sentences with
  furigana, studied as fill-in-the-blank cards. Type the answer in kanji, kana or
  romaji (に関して, にかんして and nikanshite all count).
- **Japanese-aware search** — タベル, ﾀﾍﾞﾙ, たべる, taberu and 食べる all find 食べる;
  kanji can be found by any reading (ニチ, にち, nichi) or meaning (sun).
- **Vocabulary, kanji and grammar browsers** — filter by level; kanji show on-yomi,
  kun-yomi, meanings, stroke count and an example word.
- **English or Japanese interface** — switch the whole app to 日本語 in Settings, or to
  日本語 with the English shown when you hover over a label. The text lives in
  `static/i18n/en.json` and `ja.json` (no library); a test checks they match the code.
- **Study settings** — choose levels (e.g. N3 + N2), card types, cards per day,
  how to answer (flip, type the reading, or listen and type), and furigana: on
  every kanji, only on kanji above your level, or off.
- **Listening drill** — hear the example sentence (🐢 slower on request) and type
  the missing word or grammar; dictation of the word itself when the sentence
  does not contain it as written.
- **Business Japanese** — a Business deck (32 keigo points, 64 set phrases for
  email, phone, meetings, requests, apologies and interviews, and 383 business
  words) and a Business page that links them with the tutor's role-plays.
- **Sentence mining and lookup** — select Japanese in a tutor reply or an example
  sentence: a popup lists the dictionary words in it (読みませんでした finds 読む,
  お電話 finds 電話), each with 🔊 and "＋ My deck", and saves the selection as a
  sentence card. "＋" next to any example sentence saves it with its English. The
  **My deck** page lists what you saved; turn it on as a study deck to review it.
  `python -m tools.seed --dictionary` adds all of JMdict (~200,000 words) for lookups only.
- **Progress page** — day streak, all-time accuracy, per-level progress and a
  7-day review forecast.
- **AI tutor (optional)** — eight modes (TEACH, QUIZ, EXPLAIN, CORRECT, READ, CHAT,
  ROLEPLAY, EMAIL) at the level you study. ROLEPLAY plays the other side of a business
  situation (phoning a client, rescheduling, apologising, a self-introduction, an
  interview) with the matching keigo cards as its reference; EMAIL corrects a business
  email and lists every change; CORRECT can aim at casual, です・ます or business Japanese. It remembers the last turns, so QUIZ and READ (a graded
  reading passage with three questions) mark your answers. Replies stream in; the
  app then adds furigana itself, following your furigana setting. "Explain with
  tutor" on a grammar point gives the tutor that point's notes. It is told not to
  simply translate for you.
- **Japanese audio** — every word, example sentence and tutor sentence can be read
  aloud (pyopenjtalk; included in the Docker image).
- **Voice input (optional)** — speak to the tutor (Whisper).
- **Works offline and privately** — no cloud APIs. The tutor model runs locally
  in Ollama, and the frontend libraries are bundled. The internet is needed only
  to install and, the first time, to download the dictionaries and AI models.
- **Clear behaviour when AI is off** — the UI checks `/api/health`, disables
  buttons for missing services and explains how to enable them.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Browser: Vue 3, no build step"]
        UI[Dashboard / Flashcards / Vocab / Kanji / Grammar / Business / My deck / Tutor / Progress]
    end

    subgraph App["FastAPI app (port 8000)"]
        R[routers/*: cards, vocab, kanji, grammar, sentences, progress, settings, furigana, health]
        SRS[core/srs.py: SM-2]
        TUT[core/tutor.py: SSE stream]
        STT[core/whisper.py: optional]
        TTS[core/tts.py: pyopenjtalk]
    end

    DB[(PostgreSQL 16)]
    OLL[Ollama: qwen2.5:3b, optional]
    SEED[tools/seed.py + data/jlpt_core.json.gz + data/grammar + data/business_vocab.json]

    UI -- JSON / audio --> R
    UI -- SSE --> TUT
    R --> SRS --> DB
    R --> DB
    TUT --> OLL
    UI --> STT
    UI --> TTS
    SEED --> DB
```

| Layer | Technology | Where |
|---|---|---|
| API server | FastAPI + Uvicorn (async) | `main.py`, `routers/` |
| Database | PostgreSQL 16, asyncpg, SQLModel | `models/`, `database/db.py` |
| Migrations | Alembic, run on every start | `alembic/versions/0001`–`0008` |
| Spaced repetition | SM-2, pure Python | `core/srs.py` |
| AI tutor | Ollama chat API, streamed as Server-Sent Events | `core/tutor.py`, `routers/tutor.py` |
| Speech-to-text | OpenAI Whisper (`base`), optional | `core/whisper.py`, `routers/speech.py` |
| Text-to-speech and furigana | pyopenjtalk (in the Docker image) | `core/tts.py`, `core/furigana.py`, `routers/tts.py`, `routers/furigana.py` |
| Frontend | Vue 3.5 + Vue Router 4.6 + DOMPurify, vendored | `templates/index.html`, `static/` |
| Data | JLPT lists + JMdict + KANJIDIC2; authored grammar and business words | `tools/build_jlpt.py`, `tools/build_business.py`, `data/jlpt_core.json.gz`, `data/grammar/`, `data/business_vocab.json` |
| Packaging | Docker Compose: `db`, `app`, `ollama` (profile `ai`) | `Dockerfile`, `docker-compose.yml` |

Main API endpoints (interactive docs at `/docs`):

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Status of the database, tutor, speech and TTS |
| GET | `/api/cards/due` · `/api/cards/new` | Cards due today · preview new cards |
| POST | `/api/cards/new` · `/api/cards/{id}/check` | Introduce new cards · check a typed answer |
| POST | `/api/cards/review` | Grade a card (`card_id`, `grade` 0–5) |
| POST / PATCH | `/api/cards/sessions` | Open / close a study session |
| GET | `/api/vocab` · `/api/kanji` · `/api/grammar` | Paginated browse and search |
| GET | `/api/vocab/lookup?q=` | Dictionary words for selected text (the lookup popup) |
| POST / DELETE | `/api/vocab/{id}/mine` | Add a word to My deck · take it out |
| GET / POST / DELETE | `/api/sentences` | Saved sentences: list · save · delete (with its card) |
| GET | `/api/progress` | Streak, accuracy, level stats, forecast |
| GET / POST | `/api/settings` | Study decks, card types, cards per day, answer mode, furigana |
| POST | `/api/tutor/chat` | Tutor reply as an SSE stream, with the last turns as `history` (503 if Ollama is off) |
| GET | `/api/tutor/level` | The level the tutor uses (the hardest level you study) |
| GET | `/api/tutor/scenarios` | The business role-play scenarios |
| POST | `/api/furigana` | Furigana HTML for any text, following the furigana setting |
| POST | `/api/tts` · `/api/speech-to-text` | Audio out (`speed` 0.7–1.2) · audio in (503 if not installed) |

---

## How SM-2 Works

Every card stores an ease factor (starting at 2.5), an interval in days and a
count of successful reviews. Only "easy" raises the ease factor; "good" lowers
it a little and failures lower it more, but never below 1.3. A grade below 3 ("again")
counts as a failure, so the card starts again with a 1-day interval; "hard" (3) passes
but lowers the ease factor. A passed
card comes back after 1 day, then after 6 days, and after that after the
previous interval times the ease factor, rounded up. The due date is the review
date plus the new interval, so known cards appear less and less often while
difficult ones come back soon.

---

## Optional AI Features and Hardware

| Feature | How to enable | Hardware |
|---|---|---|
| AI tutor | Docker: `docker compose --profile ai up`. Manual: install [Ollama](https://ollama.com/download), then `ollama pull qwen2.5:3b` | The default `qwen2.5:3b` runs on a laptop CPU with about **4 GB free RAM**. `qwen2.5:7b` (set `OLLAMA_MODEL`) writes better Japanese but needs about 8 GB and replies more slowly without a GPU. Compare models on your machine with `python -m tools.tutor_eval --model <name>` ([docs/tutor_eval.md](docs/tutor_eval.md)). |
| Japanese audio (pyopenjtalk) | Included in the Docker image. Manual: `pip install -r requirements-tts.txt` (on Linux this compiles pyopenjtalk, which needs a C++ compiler and cmake) | Light; runs on any CPU. Downloads its dictionary (~100 MB) once. |
| Voice input (Whisper) | Manual setup: `pip install -r requirements-speech.txt` | Runs on CPU, about 1 GB RAM. Downloads the `base` model (~140 MB) on first use. |

The Docker image includes Japanese audio but not Whisper, to keep it small.

---

## Manual Setup (without Docker)

Needs Python 3.10–3.12 and PostgreSQL 16 (a local install or
`docker run -d -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=jlpt_trainer -p 5432:5432 postgres:16`).

```bash
pip install -r requirements.txt
pip install -r requirements-tts.txt      # Japanese audio and furigana
pip install -r requirements-speech.txt   # optional: voice input (includes the line above)
cp .env.example .env                     # then set DATABASE_URL
uvicorn main:app --reload                # creates the tables on startup
python -m tools.seed                     # JLPT N5–N1 data; safe to run again
```

Open **http://localhost:8000**.

Seeding is idempotent: running it again adds no duplicates, keeps your study
progress and settings, and repairs the levels of a database filled by an older
version. `python -m tools.seed --sample` loads only a small N5 set (used by tests).
`python -m tools.seed --dictionary` (optional, ~1 minute) adds every JMdict word for the
lookup popup; they get no level, so no study deck offers them.
To rebuild the data itself from its sources, see `tools/build_jlpt.py`.

Main settings in `.env`: `DATABASE_URL`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`,
`WHISPER_MODEL`, `WHISPER_DEVICE`, `LOG_LEVEL`. The daily new-card cap and the
JLPT focus are stored in the database and changed through `/api/settings`.

---

## Running Tests

The SM-2 tests are pure Python. The other tests need a PostgreSQL database
called `jlpt_trainer_test` (the suite creates and drops its tables). Ollama,
Whisper and TTS are **not** needed.

```bash
docker run --rm -d --name jlpt-test-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=jlpt_trainer_test -p 5432:5432 postgres:16
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
ruff check .
docker stop jlpt-test-db
```

If your Postgres uses another port or password, set `TEST_DATABASE_URL`, for
example `postgresql+asyncpg://postgres:secret@localhost:5433/jlpt_trainer_test`.

**Browser tests** (Playwright, in `tests/e2e/`) drive a running, seeded app: a review,
IME input (the Enter that confirms a kana→kanji conversion must not submit), katakana
search, choosing the N3 deck, the "tutor is off" banner, the Japanese interface and the
lookup popup. They are skipped unless `E2E_BASE_URL` is set. Use a database you can
throw away: they review cards and save a sentence.

```bash
python -m playwright install chromium
E2E_BASE_URL=http://127.0.0.1:8000 pytest tests/e2e -v
```

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs on every push and pull
request: lint and tests against a `postgres:16` service; the browser tests against
uvicorn; and `docker compose up --build` followed by the same browser tests.

---

## Design Decisions

**Why PostgreSQL, even for one user?**
The data fits PostgreSQL features I actually use. Kanji readings are stored as
JSONB arrays with GIN indexes for fast reading search. Seeding uses
`INSERT … ON CONFLICT DO UPDATE` on unique keys, so it is safe to run again.
The async server can handle several requests at once (two browser tabs, the
tutor streaming while you review) without SQLite's single-writer locking. And
with Docker Compose, a PostgreSQL server costs the user nothing to set up.

**Why Server-Sent Events for the tutor?**
The tutor only sends data one way, from the server to the browser, so a
WebSocket would be more than needed. SSE is plain HTTP: FastAPI's
`StreamingResponse` produces it and the browser reads it with `fetch`. No extra
libraries are needed on either side. Because it is ordinary HTTP, the endpoint
can still return a normal `503` JSON error before the stream starts.

**Why no frontend build step?**
The UI is eleven views. Vue, Vue Router and DOMPurify are three pinned files in
`static/vendor/` (versions and checksums in `VERSIONS.md`), so the app needs no
Node.js, no `npm install` and no CDN, which keeps the offline promise. The
trade-off: no TypeScript, no single-file components and no minification of my
own code. That is acceptable at this size.

---

## Data Attribution

This app uses the **JMdict** (Japanese–English dictionary) and **KANJIDIC2**
(kanji dictionary) files. These files are the property of the
[Electronic Dictionary Research and Development Group](https://www.edrdg.org/)
(EDRDG) and are used in conformance with the Group's
[licence](https://www.edrdg.org/edrdg/licence.html), under the
[Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/) licence.

- JMdict: https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project
- KANJIDIC2: https://www.edrdg.org/wiki/index.php/KANJIDIC_Project

**JLPT levels** come from Jonathan Waller's JLPT lists ([tanos.co.uk](http://www.tanos.co.uk/jlpt/),
Creative Commons BY), through two MIT-licensed copies pinned to fixed commits:
[open-anki-jlpt-decks](https://github.com/jamsinclair/open-anki-jlpt-decks) (vocabulary) and
[kanji-data](https://github.com/davidluzgouveia/kanji-data) (kanji, field `jlpt_new`).

**Example sentences** come from the [Tatoeba Project](https://tatoeba.org/)
([CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/)), as linked to dictionary
entries in EDRDG's `JMdict_e_examp`. Their furigana is generated by pyopenjtalk and can
occasionally be wrong.

`data/jlpt_core.json.gz` (N5–N1, built by `tools/build_jlpt.py`) and `data/sample_n5.json`
(a small N5 set for tests, built by `tools/build_sample.py`) are derived from these sources
and shared under CC BY-SA 4.0. Details, versions and counts: [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

**Grammar points** in `data/grammar/` are written for this project and shared under the
MIT licence with the code. Their furigana is generated by `tools/grammar_furigana.py`
and checked by hand.

**Business words**: the list `data/business_words.txt` (383 words) is written for this
project (MIT). `tools/build_business.py` looks each word up in JMdict and writes
`data/business_vocab.json` (CC BY-SA 4.0, like the other JMdict data). A word that is
already a JLPT word keeps its level and is tagged `business`; the others have no level
and are studied through the Business deck.

---

## What I Would Improve Next

1. **A more accurate tutor.** A small CPU model still makes mistakes of its own: keigo
   slips in role-plays (honorifics for one's own boss to an outside caller), and in
   CORRECT mode even `qwen2.5:7b` sometimes "fixes" a sentence into one with another
   meaning (see [docs/tutor_eval.md](docs/tutor_eval.md)). A larger model on a GPU, or
   checking its replies against the keigo cards, would help.
2. **Meanings for mined sentences.** A sentence saved from a tutor reply has no English;
   the card back offers the lookup popup instead. The tutor could fill it in when it is on.
3. **Timezone-aware timestamps.** Times are stored as naive UTC, which is why
   SQLModel is pinned to 0.0.37. UTC-aware columns would allow upgrades.
