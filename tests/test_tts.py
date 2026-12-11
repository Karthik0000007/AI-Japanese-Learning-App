"""tests/test_tts.py — /api/tts speed option and real Japanese audio (when pyopenjtalk is installed)."""
import pytest
from httpx import ASGITransport, AsyncClient

from core.tts import check_tts_available
from main import app

needs_tts = pytest.mark.skipif(not check_tts_available(), reason="pyopenjtalk is not installed")


async def _post(json: dict):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.post("/api/tts", json=json)


@pytest.mark.asyncio
async def test_speed_is_passed_to_the_synthesizer(monkeypatch):
    seen = {}

    async def fake_synthesize(text, speed=1.0):
        seen.update(text=text, speed=speed)
        return b"RIFF"

    monkeypatch.setattr("routers.tts.check_tts_installed", lambda: True)
    monkeypatch.setattr("routers.tts.synthesize", fake_synthesize)

    res = await _post({"text": "ゆっくり", "speed": 0.8})
    assert res.status_code == 200
    assert seen == {"text": "ゆっくり", "speed": 0.8}

    res = await _post({"text": "ふつう"})          # no speed: normal
    assert seen["speed"] == 1.0


@pytest.mark.asyncio
@pytest.mark.parametrize("speed", [0.5, 1.5, 0])
async def test_speed_out_of_range_is_rejected(monkeypatch, speed):
    monkeypatch.setattr("routers.tts.check_tts_installed", lambda: True)
    res = await _post({"text": "こんにちは", "speed": speed})
    assert res.status_code == 422


@needs_tts
@pytest.mark.asyncio
async def test_real_tts_returns_wav_and_slow_is_longer():
    normal = await _post({"text": "今日は雨です"})
    slow = await _post({"text": "今日は雨です", "speed": 0.8})

    for res in (normal, slow):
        assert res.status_code == 200
        assert res.headers["content-type"] == "audio/wav"
        assert res.content[:4] == b"RIFF" and res.content[8:12] == b"WAVE"
    assert len(slow.content) > len(normal.content)
