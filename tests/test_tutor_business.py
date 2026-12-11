"""tests/test_tutor_business.py — Business Japanese in the tutor: role-play, email review, target politeness."""
import pytest

from core.tutor import EMAIL_SLUGS, POLITENESS, SCENARIOS, TutorContext, TutorMode, build_system_prompt
from models.grammar import Grammar
from tests.test_tutor import _events, fake_ollama  # noqa: F401  (pytest fixture)
from tools.seed import load_grammar

# ── Prompts ──────────────────────────────────────────────────────────────────

def test_roleplay_prompt_has_the_scenario_and_the_reference_forms():
    sc = SCENARIOS["phone_client"]
    prompt = build_system_prompt(TutorMode.ROLEPLAY, TutorContext(
        jlpt_level="N3", scenario=sc, reference=["少々お待ちください: Please wait a moment."]))

    assert "Mode: ROLEPLAY" in prompt
    assert sc.title_ja in prompt and sc.partner in prompt and sc.goal in prompt
    assert "- 少々お待ちください: Please wait a moment." in prompt
    assert '"Tip:"' in prompt and "終わり" in prompt
    assert f"The scene has started with your line: {sc.opening}" in prompt
    assert "never the learner's" in prompt


def test_roleplay_without_a_scenario_falls_back_to_chat():
    prompt = build_system_prompt(TutorMode.ROLEPLAY, TutorContext(jlpt_level="N3"))
    assert "Mode: CHAT" in prompt


def test_email_review_prompt_asks_for_the_whole_email_and_every_change():
    prompt = build_system_prompt(TutorMode.EMAIL_REVIEW, TutorContext(jlpt_level="N3"))
    assert "Mode: EMAIL_REVIEW" in prompt
    assert "お世話になっております" in prompt and "original → corrected" in prompt


@pytest.mark.parametrize("politeness", list(POLITENESS))
def test_correct_prompt_names_the_target_politeness(politeness):
    prompt = build_system_prompt(TutorMode.CORRECT, TutorContext(politeness=politeness))
    assert f"Target politeness: {POLITENESS[politeness]}" in prompt


def test_correct_without_a_target_is_unchanged():
    assert "Target politeness" not in build_system_prompt(TutorMode.CORRECT, TutorContext())
    # politeness only applies to CORRECT
    assert "Target politeness" not in build_system_prompt(TutorMode.CHAT, TutorContext(politeness="business"))


def test_every_scenario_and_email_reference_exists_in_the_grammar_data():
    """A typo in a slug would silently drop that form from the prompt."""
    slugs = {p["slug"] for p in load_grammar()}
    for sc in SCENARIOS.values():
        assert set(sc.slugs) <= slugs, sc.id
        assert sc.title and sc.title_ja and sc.partner and sc.learner and sc.goal and sc.opening
    assert set(EMAIL_SLUGS) <= slugs


# ── Router ───────────────────────────────────────────────────────────────────

async def _biz_point(session, slug, pattern, meaning):
    session.add(Grammar(slug=slug, level=None, category="business", pattern=pattern, meaning_en=meaning,
                        formation="", nuance="", style="business",
                        examples=[{"jp": pattern, "en": meaning, "answer": pattern}]))
    await session.flush()


@pytest.mark.asyncio
async def test_scenarios_endpoint(client):
    scenarios = (await client.get("/api/tutor/scenarios")).json()
    assert [s["id"] for s in scenarios] == list(SCENARIOS)
    assert {"id", "title", "title_ja", "learner", "goal", "opening"} <= set(scenarios[0])


@pytest.mark.asyncio
async def test_roleplay_sends_the_scenario_and_its_keigo_cards(client, session, fake_ollama):  # noqa: F811
    await _biz_point(session, "biz-shoushou", "少々お待ちください", "Please wait a moment.")
    await _biz_point(session, "biz-owabi", "お詫び申し上げます", "I sincerely apologise.")  # another scenario's

    res = await client.post("/api/tutor/chat", json={"message": "始めてください。", "mode": "ROLEPLAY",
                                                     "scenario": "phone_client"})
    assert res.status_code == 200
    assert _events(res.text)

    system = fake_ollama[0][1]["messages"][0]["content"]
    assert SCENARIOS["phone_client"].title_ja in system
    assert "- 少々お待ちください: Please wait a moment." in system
    assert "お詫び申し上げます" not in system


@pytest.mark.asyncio
async def test_roleplay_needs_a_known_scenario(client, fake_ollama):  # noqa: F811
    for body in ({"message": "x", "mode": "ROLEPLAY"},
                 {"message": "x", "mode": "ROLEPLAY", "scenario": "nope"}):
        res = await client.post("/api/tutor/chat", json=body)
        assert res.status_code == 422
        assert "phone_client" in res.json()["detail"]
    assert fake_ollama == []


@pytest.mark.asyncio
async def test_email_review_sends_the_email_phrases(client, session, fake_ollama):  # noqa: F811
    await _biz_point(session, "biz-osewa", "お世話になっております", "Thank you for your continued support.")

    email = "田中様\nお世話になります。\n資料を送ります。\nよろしく。"
    res = await client.post("/api/tutor/chat", json={"message": email, "mode": "EMAIL_REVIEW"})
    assert res.status_code == 200

    messages = fake_ollama[0][1]["messages"]
    assert "Mode: EMAIL_REVIEW" in messages[0]["content"]
    assert "- お世話になっております: Thank you for your continued support." in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": email}     # line breaks kept


@pytest.mark.asyncio
async def test_correct_sends_the_target_politeness(client, fake_ollama):  # noqa: F811
    res = await client.post("/api/tutor/chat", json={"message": "明日行く。", "mode": "CORRECT", "politeness": "business"})
    assert res.status_code == 200
    assert f"Target politeness: {POLITENESS['business']}" in fake_ollama[0][1]["messages"][0]["content"]

    bad = await client.post("/api/tutor/chat", json={"message": "x", "mode": "CORRECT", "politeness": "rude"})
    assert bad.status_code == 422
