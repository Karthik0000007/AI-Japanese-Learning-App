# Offline AI Japanese Trainer — app image.
# Includes Japanese text-to-speech (pyopenjtalk). Whisper speech-to-text is not
# installed, to keep the image small; that endpoint answers 503.

# ── Stage 1: build pyopenjtalk ──────────────────────────────────────────────
# pyopenjtalk publishes no Linux wheel, so it is compiled here. Only the built
# wheels are copied into the final image, not the compiler.
FROM python:3.11-slim AS tts-build

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential cmake \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-tts.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements-tts.txt

# ── Stage 2: the app ────────────────────────────────────────────────────────
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first so code changes don't invalidate these layers
COPY requirements.txt requirements-tts.txt ./
RUN pip install -r requirements.txt

COPY --from=tts-build /wheels /wheels
RUN pip install --no-index --find-links /wheels -r requirements-tts.txt \
    && rm -rf /wheels \
    # Download the OpenJTalk dictionary now (as root, into the package folder),
    # so audio works offline and the app user never needs to write there.
    && python -c "import pyopenjtalk; pyopenjtalk.g2p('テスト')"

# Run as an unprivileged user
RUN useradd --create-home --uid 1000 app
COPY --chown=app:app . .
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=8)"

# 1. migrate  2. load JLPT words, kanji and grammar (idempotent)  3. serve
CMD ["sh", "-c", "python -m alembic upgrade head && python -m tools.seed && exec uvicorn main:app --host 0.0.0.0 --port 8000"]
