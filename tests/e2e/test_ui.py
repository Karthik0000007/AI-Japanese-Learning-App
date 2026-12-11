"""tests/e2e/test_ui.py — The main things a learner does, in a real browser (see conftest.py)."""
import re

import pytest

from tests.e2e.conftest import BASE_URL, api, set_setting

pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.skipif(not BASE_URL, reason="set E2E_BASE_URL to run the browser tests")


def _study(decks, types=("vocab",), answer_mode="flip"):
    set_setting("study_decks", list(decks))
    set_setting("study_types", list(types))
    set_setting("answer_mode", answer_mode)
    set_setting("new_cards_per_day", 200)   # the most allowed: reruns on the same day still get new cards


def test_review_flow(page):
    """Start a review, reveal the card with Space, grade it with 3 (Good): the next card comes."""
    _study(["N5"])
    page.goto("/flashcards")
    page.wait_for_selector(".study-card")
    counter = page.get_by_text(re.compile(r"Card 1 / \d+"))
    total = int(counter.inner_text().split("/")[1])

    page.keyboard.press("Space")
    page.wait_for_selector(".study-back")
    page.keyboard.press("3")
    if total > 1:
        page.get_by_text("Card 2 / ").wait_for()
        assert page.locator(".study-back").count() == 0
    else:
        page.get_by_text("Session Complete!").wait_for()


def test_enter_that_confirms_ime_conversion_does_not_submit(page):
    """Audit A1: with a Japanese IME, Enter first confirms the conversion; only the next Enter submits."""
    _study(["N5"], answer_mode="type")
    page.goto("/flashcards")
    box = page.locator(".study-type input")
    box.fill("たべ")
    box.evaluate("""el => el.dispatchEvent(new KeyboardEvent('keydown',
        {key: 'Enter', keyCode: 229, isComposing: true, bubbles: true}))""")
    page.wait_for_timeout(300)
    assert page.locator(".type-result").count() == 0 and box.is_enabled()

    box.press("Enter")
    page.wait_for_selector(".type-result")


def test_katakana_search_finds_the_word(page):
    """Audit A3: タベル finds 食べる."""
    page.goto("/vocab")
    page.locator(".main-content input").first.fill("タベル")
    page.locator("td", has_text=re.compile("^食べる$")).first.wait_for()


def test_choosing_n3_in_settings_brings_n3_cards(page):
    _study(["N5"])
    page.goto("/settings")
    page.locator("label.chip", has_text="N3").click()     # add N3 ...
    page.wait_for_timeout(300)
    page.locator("label.chip", has_text="N5").click()     # ... then take N5 out
    page.wait_for_timeout(300)
    assert api("/api/settings")["study_decks"] == ["N3"]

    with page.expect_response(lambda r: r.url.endswith("/api/cards/new") and r.request.method == "POST") as res:
        page.goto("/flashcards")
    new_cards = res.value.json()
    assert new_cards and {c["jlpt_level"] for c in new_cards} == {"N3"}


def test_tutor_explains_how_to_turn_it_on_when_it_is_off(page):
    if api("/api/health")["ollama"] == "ok":
        pytest.skip("Ollama is running here")
    page.goto("/tutor")
    banner = page.locator(".service-banner")
    banner.wait_for()
    assert "docker compose --profile ai up" in banner.inner_text()


def test_japanese_interface(page):
    """Settings → 日本語 changes every label at once; the choice survives a reload."""
    set_setting("ui_language", "en")
    page.goto("/settings")
    page.locator("label.radio", has_text="日本語").first.locator("input").check()
    page.locator(".nav-link", has_text="ホーム").wait_for()
    assert page.evaluate("document.documentElement.lang") == "ja"

    page.goto("/")
    page.locator(".nav-link", has_text="フラッシュカード").wait_for()


def test_lookup_popup_on_an_example_sentence(page):
    """Select an example sentence: dictionary words appear, and the sentence can be saved to My deck."""
    page.goto("/grammar?level=N3")
    page.locator(".grammar-row .flex-row").first.click()
    sentence = page.locator(".example-jp span").first
    sentence.evaluate("""el => {
      const range = document.createRange(); range.selectNodeContents(el);
      const s = window.getSelection(); s.removeAllRanges(); s.addRange(range);
      el.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
    }""")
    page.locator(".lookup-hit").first.wait_for()
    assert "<rt>" not in page.locator(".lookup-text").inner_html()   # furigana are not part of the text

    page.locator(".lookup-save").click()
    page.locator(".mine-notice", has_text="Saved to My deck").wait_for()
    page.keyboard.press("Escape")
    assert page.locator(".lookup-popup").count() == 0
