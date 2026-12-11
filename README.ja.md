# 🗾 オフライン AI 日本語トレーナー

[![CI](https://github.com/Karthik0000007/AI-Japanese-Learning-App/actions/workflows/ci.yml/badge.svg)](https://github.com/Karthik0000007/AI-Japanese-Learning-App/actions/workflows/ci.yml)

自分のパソコンで動く、日本語の勉強アプリです。
JLPT の N5 から N1 までの単語・漢字・文法を、フラッシュカードで勉強できます。
復習の日は SM-2 というアルゴリズムが決めます。
ビジネス日本語(敬語、決まった表現、ビジネス用語)のデッキもあります。
AI の先生(チューター)も使えますが、これはオプションです。
Docker のコマンド一つで起動できます。
インストールした後は、インターネットがなくても使えます。

English: [README.md](README.md)

| N3 の単語カード | N3 の文法カード | ダッシュボード |
|---|---|---|
| ![N3 の単語カードと例文](docs/screenshots/flashcards.png) | ![N3 の文法カード:空欄の文と説明](docs/screenshots/grammar.png) | ![ダッシュボード](docs/screenshots/dashboard.png) |

| AI チューターのビジネス・ロールプレイ | 選んだ日本語を辞書で調べるポップアップ |
|---|---|
| ![電話のロールプレイ](docs/screenshots/tutor.png) | ![選んだ文の単語と「マイデッキに保存」](docs/screenshots/lookup.png) |

スクリーンショットの画面は英語です。設定で日本語の画面にもできます。

---

## クイックスタート

必要なのは [Docker](https://docs.docker.com/get-docker/) だけです。

```bash
docker compose up --build
```

ブラウザで **http://localhost:8000** を開きます。
最初の起動で、データベースが作られて、マイグレーションが実行されます。
そして、JLPT N5〜N1 のデータ(単語 約 8,000 個、ほとんどに例文があります。漢字 約 2,200 個)が入ります。
だから、すぐにフラッシュカードが使えます。
データは Docker のボリュームに保存されます。

**AI チューターも使う場合:**

```bash
docker compose --profile ai up --build
```

初めてのときは、Ollama と `qwen2.5:3b` モデルをダウンロードします。
モデルは約 1.9 GB で、ノートパソコンの CPU でも動きます。

`ai` プロファイルがなくても、チューター以外は全部使えます。
チューターの画面には、使えるようにする方法が表示されます。
止めるときは `Ctrl+C` か `docker compose down` です。
データも消したいときは `-v` を付けます。

---

## 機能

- **SM-2 のフラッシュカード** — カードを Again / Hard / Good / Easy で評価します。次の復習の日はアプリが決めます。新しいカードは一日の数に上限があります。
- **本物の JLPT N5〜N1 のデータ** — 単語 約 8,000 個と漢字 約 2,200 個。レベルは Jonathan Waller さんの JLPT リストのものです([データの出典](#データの出典))。例文とふりがなもあります。
- **N3 と N2 の文法** — 282 個(N3 128 個、N2 154 個)。形、似ている文法との違い、ふりがな付きの例文があります。穴埋めのカードで勉強します。答えは漢字、かな、ローマ字のどれでも書けます(に関して、にかんして、nikanshite)。
- **日本語に強い検索** — タベル、ﾀﾍﾞﾙ、たべる、taberu、食べる のどれでも 食べる が見つかります。漢字は読み方(ニチ、にち、nichi)や意味(sun)でも探せます。
- **単語・漢字・文法のブラウザ** — レベルで絞り込めます。漢字は音読み、訓読み、意味、画数、例の単語が見られます。
- **英語と日本語の画面** — 設定で画面全体を日本語にできます。「日本語 + 英語のヒント」にすると、ラベルにマウスを乗せたときに英語が出ます。文言は `static/i18n/en.json` と `ja.json` にあります(ライブラリは使っていません)。テストで、コードと合っているか確認します。
- **勉強の設定** — レベル(例: N3 + N2)、カードの種類、一日の数、答え方(めくる、読み方を入力する、聞いて入力する)、ふりがな(全部の漢字、自分のレベルより上の漢字だけ、なし)を選べます。
- **聞き取りの練習** — 例文を聞いて(🐢 ゆっくりも選べます)、空欄の単語や文法を入力します。
- **ビジネス日本語** — ビジネスのデッキ(敬語 32 個、メール・電話・会議・依頼・お詫び・面接の決まった表現 64 個、ビジネス用語 383 個)と、それをまとめたビジネスのページがあります。
- **文を集める・辞書で調べる** — チューターの答えや例文の日本語を選ぶと、ポップアップに辞書の単語が出ます(読みませんでした → 読む、お電話 → 電話)。🔊 で聞けて、「＋」でマイデッキに入れられます。選んだ文も、文のカードとして保存できます。例文の横の「＋」は、英語の意味と一緒に保存します。**マイデッキ**のページで、保存したものを見たり消したりできます。勉強のデッキに入れると、復習に出てきます。`python -m tools.seed --dictionary` で JMdict 全部(約 20 万語)を、調べるためだけに入れられます。
- **進歩のページ** — 連続で勉強した日数、正解率、レベルごとの進み具合、7 日間の復習予定が見られます。
- **AI チューター(オプション)** — モードは八つです(TEACH、QUIZ、EXPLAIN、CORRECT、READ、CHAT、ROLEPLAY、EMAIL)。自分が勉強しているレベルで話します。ROLEPLAY はビジネスの場面(取引先への電話、日程の変更、お詫び、自己紹介、面接)で相手の役をします。そのとき、その場面の敬語のカードを参考にします。EMAIL はビジネスメールを直して、直したところを全部説明します。CORRECT は、くだけた日本語・です・ます・ビジネスの日本語のどれに合わせるか選べます。前の会話を覚えているので、QUIZ と READ(レベルに合った文章と質問三つ)は答えを採点できます。ふりがなはアプリが付けます。ただ翻訳するだけのことはしません。**小さいモデルなので、間違えることがあります**(画面にも書いてあります)。
- **日本語の音声** — 単語、例文、チューターの文を読み上げます(pyopenjtalk。Docker イメージに入っています)。
- **音声入力(オプション)** — 声でチューターに話せます(Whisper)。
- **オフラインで、プライバシーも安心** — クラウドの API は使いません。チューターのモデルは自分のパソコンの Ollama で動きます。画面のライブラリもアプリの中に入っています。インターネットが必要なのは、インストールのときと、辞書や AI モデルを最初にダウンロードするときだけです。
- **AI がないときも分かりやすい** — 画面は `/api/health` を確認します。使えない機能のボタンは押せなくなります。そして、使えるようにする方法を表示します。

---

## アーキテクチャ

```mermaid
flowchart LR
    subgraph Browser["ブラウザ: Vue 3、ビルドなし"]
        UI[ダッシュボード / カード / 単語 / 漢字 / 文法 / ビジネス / マイデッキ / チューター / 進歩]
    end

    subgraph App["FastAPI アプリ (ポート 8000)"]
        R[routers/*: cards, vocab, kanji, grammar, sentences, progress, settings, furigana, health]
        SRS[core/srs.py: SM-2]
        TUT[core/tutor.py: SSE]
        STT[core/whisper.py: オプション]
        TTS[core/tts.py: pyopenjtalk]
    end

    DB[(PostgreSQL 16)]
    OLL[Ollama: qwen2.5:3b、オプション]
    SEED[tools/seed.py + data/jlpt_core.json.gz + data/grammar + data/business_vocab.json]

    UI -- JSON / 音声 --> R
    UI -- SSE --> TUT
    R --> SRS --> DB
    R --> DB
    TUT --> OLL
    UI --> STT
    UI --> TTS
    SEED --> DB
```

| 部分 | 技術 | 場所 |
|---|---|---|
| API サーバー | FastAPI + Uvicorn(非同期) | `main.py`、`routers/` |
| データベース | PostgreSQL 16、asyncpg、SQLModel | `models/`、`database/db.py` |
| マイグレーション | Alembic。起動のたびに実行 | `alembic/versions/0001`〜`0008` |
| 復習の計算 | SM-2。Python だけで書いた | `core/srs.py` |
| AI チューター | Ollama のチャット API。SSE で送る | `core/tutor.py`、`routers/tutor.py` |
| 音声入力 | OpenAI Whisper(`base`)。オプション | `core/whisper.py`、`routers/speech.py` |
| 音声出力とふりがな | pyopenjtalk(Docker イメージに入っています) | `core/tts.py`、`core/furigana.py`、`routers/tts.py`、`routers/furigana.py` |
| 画面 | Vue 3.5 + Vue Router 4.6 + DOMPurify。ファイルで同梱 | `templates/index.html`、`static/` |
| データ | JLPT リスト + JMdict + KANJIDIC2。文法とビジネス用語は自作 | `tools/build_jlpt.py`、`tools/build_business.py`、`data/jlpt_core.json.gz`、`data/grammar/`、`data/business_vocab.json` |
| パッケージ | Docker Compose: `db`、`app`、`ollama`(`ai` プロファイル) | `Dockerfile`、`docker-compose.yml` |

主な API(`/docs` で試せます):

| メソッド | エンドポイント | 目的 |
|---|---|---|
| GET | `/api/health` | データベース、チューター、音声入力、音声出力の状態 |
| GET | `/api/cards/due` ・ `/api/cards/new` | 今日のカード ・ 次の新しいカード(見るだけ) |
| POST | `/api/cards/new` ・ `/api/cards/{id}/check` | 新しいカードを始める ・ 入力した答えを確認する |
| POST | `/api/cards/review` | カードを評価する(`card_id`、`grade` 0〜5) |
| POST / PATCH | `/api/cards/sessions` | 勉強のセッションを始める / 終わる |
| GET | `/api/vocab` ・ `/api/kanji` ・ `/api/grammar` | 一覧と検索 |
| GET | `/api/vocab/lookup?q=` | 選んだ日本語の辞書の単語(ポップアップ) |
| POST / DELETE | `/api/vocab/{id}/mine` | 単語をマイデッキに入れる ・ 外す |
| GET / POST / DELETE | `/api/sentences` | 保存した文: 一覧 ・ 保存 ・ 削除(カードも消します) |
| GET | `/api/progress` | 連続日数、正解率、レベル、予定 |
| GET / POST | `/api/settings` | デッキ、カードの種類、一日の数、答え方、ふりがな、画面の言語 |
| POST | `/api/tutor/chat` | チューターの答え(SSE)。前の会話(`history`)も送ります。Ollama がないときは 503 |
| GET | `/api/tutor/level` ・ `/api/tutor/scenarios` | チューターのレベル ・ ロールプレイの場面 |
| POST | `/api/furigana` | 文にふりがなを付けます(設定に合わせます) |
| POST | `/api/tts` ・ `/api/speech-to-text` | 音声を出す(`speed` 0.7〜1.2) ・ 音声を文字にする。ないときは 503 |

---

## SM-2 のしくみ

カードには、易しさの数字(最初は 2.5)、次の復習までの日数、成功した回数があります。
「Easy」だけがこの数字を上げます。「Good」は少し下げて、失敗はもっと下げます。でも 1.3 より下にはなりません。
評価が 3 より下(「Again」)なら失敗です。カードは 1 日後からやり直しになります。「Hard」は 3 なので、成功のまま少し難しくなります。
成功したカードは、1 日後、6 日後、その後は「前の日数 × 易しさの数字」(切り上げ)の後に出てきます。
次の復習の日は「復習した日 + 日数」なので、覚えたカードはだんだん出なくなり、難しいカードはすぐまた出てきます。
一日は日本時間(`APP_TIMEZONE`、最初は `Asia/Tokyo`)の 0 時に始まります。

---

## オプションの AI 機能と必要なパソコン

| 機能 | 使い方 | 必要なもの |
|---|---|---|
| AI チューター | Docker: `docker compose --profile ai up`。手動: [Ollama](https://ollama.com/download) を入れて、`ollama pull qwen2.5:3b` | `qwen2.5:3b` は、空いているメモリが **約 4 GB** あれば、CPU だけで動きます。`qwen2.5:7b`(`OLLAMA_MODEL` で設定)は日本語がもっと自然ですが、約 8 GB 必要で、GPU がないと遅いです。比べ方と結果は [docs/tutor_eval.md](docs/tutor_eval.md) にあります。 |
| 日本語の音声(pyopenjtalk) | Docker イメージに入っています。手動: `pip install -r requirements-tts.txt`(Linux ではビルドするので、C++ コンパイラと cmake が必要です) | 軽いです。どの CPU でも動きます。最初に辞書(約 100 MB)をダウンロードします。 |
| 音声入力(Whisper) | 手動のセットアップ: `pip install -r requirements-speech.txt` | CPU で動きます。メモリは約 1 GB です。最初に `base` モデル(約 140 MB)をダウンロードします。 |

Docker のイメージには日本語の音声が入っています。小さくするために、Whisper は入れていません。

---

## 手動のセットアップ(Docker なし)

Python 3.10〜3.12 と PostgreSQL 16 が必要です。

```bash
pip install -r requirements.txt
pip install -r requirements-tts.txt      # 日本語の音声とふりがな
pip install -r requirements-speech.txt   # オプション: 音声入力(上の行も含みます)
cp .env.example .env                     # DATABASE_URL を書く
uvicorn main:app --reload                # 起動するとテーブルができる
python -m tools.seed                     # JLPT N5〜N1 のデータ。何回実行しても大丈夫
```

**http://localhost:8000** を開きます。

データを入れる処理は、何回実行しても重複しません。勉強の記録と設定も消えません。
古いバージョンで入れたデータのレベルも直します。
`python -m tools.seed --sample` は、テスト用の小さい N5 のデータだけを入れます。
`python -m tools.seed --dictionary`(オプション、約 1 分)は、ポップアップで調べるために JMdict の単語を全部入れます。レベルがないので、勉強のデッキには出てきません。

`.env` の主な設定: `DATABASE_URL`、`OLLAMA_BASE_URL`、`OLLAMA_MODEL`、`APP_TIMEZONE`、`WHISPER_MODEL`、`WHISPER_DEVICE`、`LOG_LEVEL`。
デッキや一日の数などの勉強の設定は、データベースに保存されます。設定のページ(`/api/settings`)で変えます。

---

## テストの実行

SM-2 のテストは Python だけで動きます。
ほかのテストには、`jlpt_trainer_test` という PostgreSQL のデータベースが必要です。
Ollama、Whisper、音声出力は**いりません**。

```bash
docker run --rm -d --name jlpt-test-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=jlpt_trainer_test -p 5432:5432 postgres:16
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
ruff check .
docker stop jlpt-test-db
```

ポートやパスワードが違うときは、`TEST_DATABASE_URL` を設定します。

**ブラウザのテスト**(Playwright、`tests/e2e/`)は、動いているアプリを操作します。
復習、IME の入力(かな漢字変換を決める Enter で送信しないこと)、カタカナの検索、N3 のデッキ、「チューターがない」のバナー、日本語の画面、辞書のポップアップをテストします。
`E2E_BASE_URL` がないときはスキップします。カードを復習したり文を保存したりするので、消してもいいデータベースで実行してください。

```bash
python -m playwright install chromium
E2E_BASE_URL=http://127.0.0.1:8000 pytest tests/e2e -v
```

CI([.github/workflows/ci.yml](.github/workflows/ci.yml))は、push と pull request のたびに三つのことをします。
`postgres:16` で lint とテスト。uvicorn に対してブラウザのテスト。`docker compose up --build` で起動して、同じブラウザのテスト。

---

## 設計で決めたこと

**一人で使うアプリなのに、なぜ PostgreSQL?**
PostgreSQL の機能を実際に使っているからです。
漢字の読み方は JSONB の配列で保存して、GIN インデックスで速く検索します。
データを入れるときは `INSERT … ON CONFLICT DO UPDATE` を使います。だから、何回実行しても安全です。
非同期のサーバーは、同時にいくつもの処理をします(例えば、タブが二つのときや、チューターが答えている間に復習するとき)。SQLite だと、書き込みが一つずつになってしまいます。
それに、Docker Compose なら、ユーザーは PostgreSQL の準備を何もしなくていいです。

**チューターに、なぜ SSE を使う?**
チューターのデータは、サーバーからブラウザへの一方向だけです。だから WebSocket は必要ありません。
SSE はふつうの HTTP です。FastAPI の `StreamingResponse` で作れて、ブラウザは `fetch` で読めます。
どちらにも、新しいライブラリはいりません。
ふつうの HTTP なので、流し始める前なら、ふつうの `503` の JSON エラーも返せます。

**なぜ画面のビルドをしない?**
画面は十一です。
Vue、Vue Router、DOMPurify は、`static/vendor/` の三つのファイルです(バージョンとチェックサムは `VERSIONS.md`)。
Node.js も `npm install` も CDN もいりません。だから、オフラインで使えます。
その代わり、TypeScript やファイル一つのコンポーネントは使えません。このサイズなら、それで大丈夫です。

---

## データの出典

このアプリは **JMdict**(日英辞書)と **KANJIDIC2**(漢字辞書)を使っています。
これらのファイルは [EDRDG](https://www.edrdg.org/)(Electronic Dictionary Research and Development Group)のものです。
[EDRDG のライセンス](https://www.edrdg.org/edrdg/licence.html)に従って、[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) で使っています。

- JMdict: https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project
- KANJIDIC2: https://www.edrdg.org/wiki/index.php/KANJIDIC_Project

**JLPT のレベル**は、Jonathan Waller さんの JLPT リスト([tanos.co.uk](http://www.tanos.co.uk/jlpt/)、Creative Commons BY)のものです。
MIT ライセンスの二つのコピーを、決まったコミットで使っています: [open-anki-jlpt-decks](https://github.com/jamsinclair/open-anki-jlpt-decks)(単語)と [kanji-data](https://github.com/davidluzgouveia/kanji-data)(漢字、`jlpt_new`)。

**例文**は [Tatoeba](https://tatoeba.org/)([CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/))のものです。EDRDG の `JMdict_e_examp` で辞書とつながっています。ふりがなは pyopenjtalk で作ったので、たまに間違っていることがあります。

`data/jlpt_core.json.gz`(N5〜N1、`tools/build_jlpt.py` で作成)と `data/sample_n5.json`(テスト用、`tools/build_sample.py` で作成)は、これらから作ったデータで、CC BY-SA 4.0 です。詳しくは [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) にあります。

**文法**(`data/grammar/`)は、このプロジェクトのために書いたもので、コードと同じ MIT ライセンスです。ふりがなは `tools/grammar_furigana.py` で作って、手で確認しました。

**ビジネス用語**: リスト `data/business_words.txt`(383 語)は、このプロジェクトで作りました(MIT)。`tools/build_business.py` が JMdict で調べて、`data/business_vocab.json`(CC BY-SA 4.0)を作ります。JLPT の単語はそのレベルのまま `business` のタグが付きます。ほかの単語はレベルなしで、ビジネスのデッキで勉強します。

---

## 次に良くしたいこと

1. **もっと正確なチューター。** CPU で動く小さいモデルは、自分でも間違えます。ロールプレイで、外の人に自分の会社の部長を敬語で話したりします(ウチとソト)。CORRECT では `qwen2.5:7b` でも、文の意味を変えて「直す」ことがあります([docs/tutor_eval.md](docs/tutor_eval.md))。GPU の大きいモデルや、答えを敬語のカードで確認するしくみがあるといいです。
2. **集めた文の意味。** チューターの答えから保存した文には、英語の意味がありません。今はカードの裏で辞書のポップアップが使えます。チューターがあるときは、意味を付けられるようにしたいです。
3. **タイムゾーンのある日時にする。** 今は UTC の時間をタイムゾーンなしで保存しています。だから、SQLModel を 0.0.37 に固定しています。
