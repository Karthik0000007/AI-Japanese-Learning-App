"""
tools/setup.py — First-run orchestrator.

Checks all dependencies, runs Alembic migrations and seeds the JLPT data.

Run: python tools/setup.py
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

# Allow importing from the repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

SECTION = "=" * 60


def banner(title: str) -> None:
    print(f"\n{SECTION}\n  {title}\n{SECTION}")


# ─── Step 1: PostgreSQL ────────────────────────────────────────────────────────

async def check_postgres() -> None:
    banner("Step 1/4 — Check PostgreSQL")
    from sqlalchemy import text

    from config import settings
    from database.db import engine

    print(f"  URL: {settings.database_url.split('@')[-1]}")
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        print("  [OK] PostgreSQL connection OK")
    except Exception as exc:
        print(f"  [FAIL] Cannot connect: {exc}")
        print("\n  Fix: Start PostgreSQL and set DATABASE_URL in .env")
        print("  Quickstart with Docker:")
        print(
            "    docker run -d --name jlpt-postgres \\n"
            "      -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=jlpt_trainer \\n"
            "      -p 5432:5432 postgres:16"
        )
        sys.exit(1)
    finally:
        await engine.dispose()


# ─── Step 2: Alembic ──────────────────────────────────────────────────────────

def run_migrations() -> None:
    banner("Step 2/4 — Run Alembic migrations")
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        capture_output=False,
    )
    if result.returncode != 0:
        print("  [FAIL] Alembic migration failed.")
        sys.exit(1)
    print("  [OK] Schema at head")


# ─── Step 3: Ollama ───────────────────────────────────────────────────────────

async def check_ollama() -> None:
    banner("Step 3/4 — Check Ollama")
    from config import settings
    from core.tutor import check_ollama_health

    ok = await check_ollama_health()
    if ok:
        print(f"  [OK] Ollama running — model '{settings.ollama_model}' available")
    else:
        print(f"  [WARN] Ollama not running or model '{settings.ollama_model}' not pulled")
        print("  The AI Tutor will be unavailable until you run:")
        print("    ollama serve")
        print(f"    ollama pull {settings.ollama_model}")
        print("  (continuing setup — this is non-fatal)")


# ─── Step 4: Seed database ────────────────────────────────────────────────────

async def seed_database() -> None:
    banner("Step 4/4 — Seed JLPT database")

    # The JLPT N5–N1 data is committed (data/jlpt_core.json.gz): nothing to download.
    print("  Seeding JLPT N5–N1 vocabulary and kanji (idempotent)...")
    from tools.seed import main as seed_main
    await seed_main()


# ─── Main ─────────────────────────────────────────────────────────────────────

async def async_main() -> None:
    print("\n" + "=" * 60)
    print("   Offline AI Japanese Language Trainer — First-Run Setup")
    print("=" * 60 + "\n")

    # Create .env if missing
    if not Path(".env").exists() and Path(".env.example").exists():
        shutil.copy(".env.example", ".env")
        print("  Created .env from .env.example — edit it to customise settings.\n")

    await check_postgres()
    run_migrations()
    await check_ollama()
    await seed_database()

    print(f"\n{SECTION}")
    print("  Setup complete! Start the app with:")
    print()
    print("    uvicorn main:app --reload")
    print()
    print("  Then open: http://localhost:8000")
    print(f"{SECTION}\n")


if __name__ == "__main__":
    asyncio.run(async_main())
