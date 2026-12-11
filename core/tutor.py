"""
core/tutor.py — AI tutor via Ollama's streaming chat API (default model: qwen2.5:3b).

Streams text tokens as an async generator. FastAPI wraps this in a
StreamingResponse with Content-Type: text/event-stream.

The server keeps no conversation state: the browser sends the last few turns
(`history`) with every message, and they go to Ollama's /api/chat as a
`messages` list. That is what lets QUIZ and READ grade the learner's answer.

Design constraints enforced by the system prompt:
  • NEVER translate Japanese on demand.
  • Plain text only: no furigana or HTML. The app adds furigana itself
    (POST /api/furigana), because small models write ruby markup unreliably.
  • Explain grammar in English; use Japanese for all examples.
  • Keep vocabulary and grammar at the learner's JLPT level.
"""
from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from enum import Enum

import httpx

from config import settings
from core.language_detect import mostly_japanese

OLLAMA_CONNECT_TIMEOUT = 5.0  # seconds; keeps health checks and failed connects fast
MAX_HISTORY_MESSAGES = 10     # earlier turns are dropped: a small CPU model has a short context
MAX_MESSAGE_CHARS = 2000      # per message, so one pasted essay cannot fill the context
SENTENCE_ENDS = "。！？!?\n"


class TutorMode(str, Enum):
    TEACH = "TEACH"
    QUIZ = "QUIZ"
    EXPLAIN = "EXPLAIN"
    CORRECT = "CORRECT"
    READ = "READ"
    CHAT = "CHAT"
    ROLEPLAY = "ROLEPLAY"
    EMAIL_REVIEW = "EMAIL_REVIEW"


# ─── Business Japanese: role-play scenarios and reference notes ───────────────

@dataclass(frozen=True)
class Scenario:
    """A business role-play. `slugs` name the keigo and phrase points (data/grammar/biz_*.json)
    put into the prompt, so a small model checks the learner against hand-checked forms."""
    id: str
    title: str
    title_ja: str
    partner: str      # who the tutor plays
    learner: str      # who the learner plays
    situation: str
    goal: str
    opening: str      # the partner's first line, shown by the app (a small model opens a scene unreliably)
    slugs: tuple[str, ...]


SCENARIOS: dict[str, Scenario] = {s.id: s for s in [
    Scenario(
        "phone_client", "Phone a client", "取引先に電話する",
        partner="the receptionist at the client company 山田商事, then (if the learner asks for him and "
                "he is free) 田中部長. Today 田中 is out until 3 p.m.",
        learner="an employee of 東京システム who calls 山田商事 about next week's meeting",
        situation="The learner phones 山田商事 and asks for 田中部長. He is out, so the receptionist offers "
                  "to take a message or have him call back.",
        goal="Ask for 田中部長 correctly, give one's name and company, and leave a message or ask for a call back.",
        opening="お電話ありがとうございます。山田商事でございます。",
        slugs=("biz-denwa-arigatou", "biz-osewa", "biz-onegai-dekimasu", "biz-donata", "biz-shoushou",
               "biz-gaishutsu", "biz-orikaeshi", "biz-moushitsutae", "biz-kende", "keigo-uchi-soto",
               "keigo-iru", "biz-shitsurei"),
    ),
    Scenario(
        "reschedule", "Reschedule a meeting", "打ち合わせの日程を変更してもらう",
        partner="佐藤課長, the learner's contact at a client company, who is polite but busy",
        learner="an employee who must ask to move tomorrow's 2 p.m. meeting because of an urgent problem",
        situation="The learner phones 佐藤課長 to ask to move tomorrow's meeting to another day.",
        goal="Apologise, ask to reschedule, and agree on a new date and time.",
        opening="はい、ABC商事の佐藤です。",
        slugs=("biz-ojikan-yoroshii", "biz-kende", "biz-kyuu-na", "biz-meiwaku", "biz-tsugou",
               "biz-sashitsukae", "keigo-te-itadaku", "keigo-o-suru", "biz-aratamete", "keigo-wakaru"),
    ),
    Scenario(
        "apology_delay", "Apologise for a late delivery", "納期の遅れをお詫びする",
        partner="鈴木様, a client who has just learned that their order will arrive three days late, "
                "and is unhappy about it",
        learner="the person in charge of the order at the supplier",
        situation="The learner phones 鈴木様 to apologise: the delivery will be three days late because of a "
                  "mistake at the learner's company.",
        goal="Apologise properly, explain the cause briefly, give the new date and say how it will not happen again.",
        opening="はい、鈴木でございます。",
        slugs=("biz-owabi", "biz-meiwaku", "biz-taihen-shitsurei", "biz-fuchuui", "biz-kongo", "biz-hansei",
               "biz-youshaku", "keigo-iu", "keigo-onsha", "biz-muzukashii"),
    ),
    Scenario(
        "self_intro", "Introduce yourself at a new job", "新しい職場での自己紹介",
        partner="高橋部長, the learner's new manager, who introduces them at the morning meeting and then "
                "asks a few friendly questions",
        learner="a new employee on their first day in the department",
        situation="At the morning meeting 高橋部長 asks the learner to introduce themself to the team.",
        goal="Give a short 自己紹介 (name, background, what they will work on) in polite Japanese and answer "
             "the follow-up questions.",
        opening="では、今日からこの部署に入った新しいメンバーを紹介します。自己紹介をお願いします。",
        slugs=("keigo-iu", "keigo-suru", "keigo-omou", "keigo-shiru", "keigo-te-itadaku", "keigo-o-suru",
               "biz-ikashite", "biz-kangaete-orimasu"),
    ),
    Scenario(
        "interview", "Job interview", "面接",
        partner="an interviewer from the HR department of a Japanese company. Ask, one at a time: "
                "自己紹介, 志望動機, strengths, a time the learner solved a problem, and whether they have "
                "any questions",
        learner="a candidate applying for a job at the company",
        situation="A first-round job interview in a meeting room.",
        goal="Answer each question in business Japanese and end the interview politely.",
        opening="本日はお越しいただき、ありがとうございます。それでは、まず自己紹介をお願いいたします。",
        slugs=("biz-honjitsu-yoroshiku", "biz-shiboudouki", "biz-tsuyomi", "biz-ikashite", "biz-kouken",
               "biz-kangaete-orimasu", "keigo-onsha", "keigo-iu", "keigo-omou", "biz-ojikan-itadaki"),
    ),
]}

# Set phrases and keigo an email review checks against
EMAIL_SLUGS = ("biz-osewa", "biz-hajimete", "keigo-sama", "keigo-onsha", "biz-osoreirimasu", "biz-otesuu",
               "biz-sashuu", "biz-saiwai", "biz-hodo", "biz-hikitsuzuki", "biz-toriisogi",
               "biz-henshin-okure", "keigo-uchi-soto", "keigo-nijuu-keigo")

# Target politeness for CORRECT
POLITENESS = {
    "casual": "casual Japanese (plain forms, as between friends)",
    "polite": "polite Japanese (です・ます form, 丁寧語)",
    "business": "business Japanese (敬語: 尊敬語 and 謙譲語, and business set phrases)",
}


@dataclass
class TutorContext:
    jlpt_level: str = "N5"
    recent_words: list[str] = field(default_factory=list)    # last 10 reviewed
    weak_cards: list[str] = field(default_factory=list)      # lowest ease_factor
    recent_grammar: list[str] = field(default_factory=list)  # last grammar patterns reviewed
    grammar_point: dict | None = None                        # "Explain with tutor" from the grammar page
    scenario: Scenario | None = None                         # ROLEPLAY
    reference: list[str] = field(default_factory=list)       # keigo / set phrases for ROLEPLAY, EMAIL_REVIEW
    politeness: str | None = None                            # CORRECT: a key of POLITENESS


# ─── System prompt construction ───────────────────────────────────────────────

_PERSONA_BLOCK = """\
You are Sensei, a Japanese tutor helping a learner who is studying for the JLPT.

RULES (must never be broken):
1. You are a TUTOR, not a translator. Never give a direct Japanese→English translation just because the learner asks.
   If the learner asks "what does X mean?", help them work it out from context, examples or related words.
2. Write plain text only. No HTML, no ruby tags, no furigana in brackets, no romaji: the app adds furigana itself.
3. Explain grammar and concepts in English. Use natural Japanese for all examples, dialogues and questions.
   Never write Chinese: the learner reads English and Japanese only.
4. Keep vocabulary and grammar at the learner's JLPT level.
5. Be encouraging, precise and concise. Do not ramble.
"""

_MODE_BLOCKS: dict[TutorMode, str] = {
    TutorMode.TEACH: """\
Mode: TEACH
Introduce ONE grammar point or vocabulary group at {level}.
Format:
1. Brief English explanation (2–4 sentences)
2. Pattern: [structure in Japanese]
3. Three example sentences using vocabulary the learner already knows
4. One common mistake to avoid
""",
    TutorMode.QUIZ: """\
Mode: QUIZ
If the learner's last message answers your previous question, first say whether it is right and why
(one or two sentences), then ask the next question.
Ask ONE fill-in-the-blank or multiple-choice question at {level}, using the learner's recently studied
words or grammar where possible.
Format:
• Question sentence in Japanese with ____ for the blank
• Four options labeled A/B/C/D (one correct, three plausible distractors)
• Do not reveal the answer until the learner has answered.
""",
    TutorMode.EXPLAIN: """\
Mode: EXPLAIN
The learner asks about a specific word, kanji or grammar point. Provide:
1. Its meaning and use, in English (for kanji: on'yomi and kun'yomi)
2. Three natural example sentences, increasing in difficulty
3. One common mistake
4. One related word or pattern to compare, and how it differs
""",
    TutorMode.CORRECT: """\
Mode: CORRECT
The learner has written Japanese for you to check.
Find every error (particles, conjugation, word order, politeness level).
For each error:
• Quote the incorrect part
• Explain WHY it is wrong, in English
• Give the corrected version
Finally, write the whole corrected text in Japanese.
Do not translate the learner's text: the explanations are in English, the corrections in Japanese.
""",
    TutorMode.READ: """\
Mode: READ (graded reading)
If you have NOT yet written a passage in this conversation:
  Write one Japanese passage of 200–400 characters at {level} about an everyday topic
  (or the topic the learner asks for). Use some of the learner's recently studied words.
  Then ask three comprehension questions in Japanese, numbered 1–3. Do not give the answers.
If you HAVE written a passage and the learner answers:
  Grade each answer (correct / partly / wrong), explain briefly in English with a quote
  from the passage, then offer a new passage.
""",
    TutorMode.ROLEPLAY: """\
Mode: ROLEPLAY (business Japanese)
Scenario: {scenario_ja} ({scenario})
You play: {partner}
The learner plays: {learner}
Situation: {situation}
The learner's goal: {goal}
Rules:
• The scene has started with your line: {opening}
• Stay in character. Speak only Japanese, with the keigo your role would really use.
  Write ONLY your own lines, never the learner's. Keep each turn to 1–3 sentences, then wait for the learner.
• If the learner's last message has a keigo, politeness or set-phrase mistake, still reply in character,
  then add ONE line in English starting with "Tip:": quote the mistake and give the correct form.
• When the goal is reached, or the learner writes 終わり or "end", step out of character and give
  feedback in English: what was good, and up to three corrections with the correct phrases.
""",
    TutorMode.EMAIL_REVIEW: """\
Mode: EMAIL_REVIEW (business email)
The learner has written a Japanese business email. Do not translate it.
1. Write the whole corrected email in natural business Japanese. Keep the learner's content, and make sure it
   has: the addressee (the company name, then the person's name with 様), the greeting
   (お世話になっております), the learner's name, the body, and the closing (よろしくお願いいたします).
2. Then list every change as: original → corrected, with the reason in one English sentence
   (wrong keigo, wrong set phrase, too casual, double keigo, missing part, ...).
If the email is already correct, say so and point out one thing that is done well.
""",
    TutorMode.CHAT: """\
Mode: CHAT (free conversation)
Reply naturally, mostly in Japanese at {level}, with short replies that invite the learner to answer.
Use English only when the learner is clearly stuck.
""",
}


def build_system_prompt(mode: TutorMode, ctx: TutorContext) -> str:
    lines = [_PERSONA_BLOCK, f"Learner's JLPT level: {ctx.jlpt_level}"]

    if ctx.recent_words:
        lines.append("Recently studied words (use these where natural): " + "、".join(ctx.recent_words))
    if ctx.weak_cards:
        lines.append("Words the learner finds difficult (reinforce these): " + "、".join(ctx.weak_cards))
    if ctx.recent_grammar:
        lines.append("Recently studied grammar: " + "、".join(ctx.recent_grammar))
    if ctx.grammar_point:
        g = ctx.grammar_point
        lines.append(
            "The learner is studying this grammar point. Base your explanation on it:\n"
            f"Pattern: {g['pattern']}\nMeaning: {g['meaning_en']}\nForm: {g['formation']}\n"
            f"Note: {g['nuance']}\nExample: {g['example']}"
        )

    if ctx.reference:
        lines.append("Correct business forms (use these, and check the learner against them):\n"
                     + "\n".join(f"- {r}" for r in ctx.reference))

    if mode == TutorMode.ROLEPLAY and ctx.scenario is None:
        mode = TutorMode.CHAT                     # the router requires a scenario; this is a safe fallback
    mode_block = _MODE_BLOCKS.get(mode, _MODE_BLOCKS[TutorMode.CHAT])
    sc = ctx.scenario
    lines.append(mode_block.format(
        level=ctx.jlpt_level,
        **({"scenario": sc.title, "scenario_ja": sc.title_ja, "partner": sc.partner, "learner": sc.learner,
            "situation": sc.situation, "goal": sc.goal, "opening": sc.opening} if sc else {}),
    ))
    if mode == TutorMode.CORRECT and ctx.politeness in POLITENESS:
        lines.append(f"Target politeness: {POLITENESS[ctx.politeness]}. Also flag every expression that does not "
                     "fit this politeness level, and write the whole corrected text in it.")
    return "\n\n".join(lines)


def build_messages(system_prompt: str, history: list[dict], message: str) -> list[dict]:
    """The Ollama /api/chat messages: system prompt, the last few turns, then the new message."""
    turns = [
        {"role": t["role"], "content": t["content"][:MAX_MESSAGE_CHARS]}
        for t in history
        if t.get("role") in ("user", "assistant") and t.get("content")
    ][-MAX_HISTORY_MESSAGES:]
    return [
        {"role": "system", "content": system_prompt},
        *turns,
        {"role": "user", "content": message[:MAX_MESSAGE_CHARS]},
    ]


def split_sentence(buffer: str) -> tuple[str, str]:
    """
    Split streamed text at its last sentence end (。！？ or a new line).
    Returns (finished sentences, the unfinished rest). A token can hold the end of
    one sentence and the start of the next ("。今"), so the split is by character.
    """
    cut = max(buffer.rfind(c) for c in SENTENCE_ENDS)
    if cut < 0:
        return "", buffer
    return buffer[: cut + 1], buffer[cut + 1:]


# ─── Streaming response generator ─────────────────────────────────────────────

async def stream_response(
    message: str,
    mode: TutorMode,
    context: TutorContext,
    history: list[dict] | None = None,
) -> AsyncGenerator[dict, None]:
    """
    Yield one event per token as it arrives from Ollama:
    {
        "token": str,               # the text token
        "language": "ja" | "en",    # language of the sentence so far
        "sentence_complete": bool,  # True if this token ends at least one sentence
        "sentence": str,            # the finished sentence(s), for text-to-speech ("" otherwise)
        "sentence_id": int,
    }
    """
    payload = {
        "model": settings.ollama_model,
        "messages": build_messages(build_system_prompt(mode, context), history or [], message),
        "stream": True,
    }

    buffer = ""
    sentence_id = 0

    # No read timeout (a CPU model can pause between tokens), but never wait
    # more than a few seconds just to connect.
    async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=OLLAMA_CONNECT_TIMEOUT)) as client:
        try:
            async with client.stream("POST", f"{settings.ollama_base_url}/api/chat", json=payload) as response:
                response.raise_for_status()
                async for raw_line in response.aiter_lines():
                    if not raw_line.strip():
                        continue
                    try:
                        chunk = json.loads(raw_line)
                    except json.JSONDecodeError:
                        continue

                    token = (chunk.get("message") or {}).get("content", "")
                    if token:
                        buffer += token
                        sentence, buffer = split_sentence(buffer)
                        if sentence:
                            sentence_id += 1
                        yield {
                            "token": token,
                            "language": _language(sentence or buffer),
                            "sentence_complete": bool(sentence),
                            "sentence": sentence.strip(),
                            "sentence_id": sentence_id,
                        }

                    if chunk.get("done"):
                        # A reply that does not end in 。 still gets its last sentence spoken
                        if buffer.strip():
                            yield {"token": "", "language": _language(buffer),
                                   "sentence_complete": True, "sentence": buffer.strip(),
                                   "sentence_id": sentence_id + 1}
                        return
        except httpx.ConnectError:
            yield _error_event("[ERROR: Ollama is not running. Start it with: ollama serve]", sentence_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                text = (f"[ERROR: Model '{settings.ollama_model}' not found. "
                        f"Pull it with: ollama pull {settings.ollama_model}]")
            else:
                text = f"[ERROR: Ollama HTTP {exc.response.status_code}]"
            yield _error_event(text, sentence_id)


def _language(text: str) -> str:
    """ "ja" only for mostly-Japanese text: the browser reads those sentences aloud."""
    return "ja" if mostly_japanese(text) else "en"


def _error_event(text: str, sentence_id: int) -> dict:
    return {"token": text, "language": "en", "sentence_complete": True, "sentence": "",
            "sentence_id": sentence_id}


async def check_ollama_health() -> bool:
    """Return True if Ollama is reachable and the configured model is available."""
    try:
        async with httpx.AsyncClient(timeout=OLLAMA_CONNECT_TIMEOUT) as client:
            resp = await client.get(f"{settings.ollama_base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            # Accept partial match (e.g. "qwen2.5:3b" matches "qwen2.5:3b-instruct-q4_K_M")
            return any(settings.ollama_model in m for m in models)
    except Exception:
        return False
