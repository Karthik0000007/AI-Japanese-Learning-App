"""
tests/e2e — Browser tests (Playwright) against a running, seeded app.

Skipped unless E2E_BASE_URL is set, so `pytest tests/` needs no browser:

    pip install -r requirements-dev.txt && python -m playwright install chromium
    python -m tools.seed                      # the tests expect the JLPT data
    E2E_BASE_URL=http://127.0.0.1:8000 pytest tests/e2e -v

E2E_BROWSER_CHANNEL=chrome uses an installed Chrome instead of Playwright's Chromium.
The tests change settings through the API; each test puts back what it changed.
They also review a few cards and may save a sentence, so use a database you can throw away.
"""
import json
import os
import urllib.request

import pytest

BASE_URL = os.getenv("E2E_BASE_URL", "").rstrip("/")


def api(path: str, body=None):
    """GET (or POST with a JSON body) to the app; returns the decoded JSON."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE_URL + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.load(res)


def set_setting(key: str, value) -> None:
    api("/api/settings", {"key": key, "value": value})


@pytest.fixture(autouse=True)
def restore_settings():
    """Whatever a test changes in Settings (through the API or the page) is put back."""
    before = api("/api/settings")
    yield
    after = api("/api/settings")
    for key, value in before.items():
        if after.get(key) != value:
            set_setting(key, value)


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        channel = os.getenv("E2E_BROWSER_CHANNEL") or None
        b = p.chromium.launch(channel=channel, headless=True)
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    """A fresh page; any error in the browser console fails the test."""
    context = browser.new_context(base_url=BASE_URL, locale="ja-JP", timezone_id="Asia/Tokyo",
                                  viewport={"width": 1200, "height": 900})
    pg = context.new_page()
    errors = []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    context.close()
    assert errors == [], f"browser console errors: {errors}"
