"""routers/progress.py — Study statistics and review forecast."""
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import core.srs as srs_engine
from config import settings
from core import clock
from database.db import get_session
from models.srs import (
    ForecastDay,
    LevelStats,
    ProgressResponse,
    ReviewLog,
    SRSCard,
)
from models.vocab import JLPTLevel

router = APIRouter(prefix="/api/progress", tags=["progress"])


@router.get("", response_model=ProgressResponse)
async def get_progress(db: AsyncSession = Depends(get_session, scope="function")) -> ProgressResponse:
    # ── Per-level stats ───────────────────────────────────────────────────────
    level_stats: list[LevelStats] = []
    for level in JLPTLevel:
        d = await srs_engine.get_level_stats(db, level)
        level_stats.append(LevelStats(**d))

    # ── All-time accuracy ─────────────────────────────────────────────────────
    total_result = await db.execute(select(func.count()).select_from(ReviewLog))
    total_reviews: int = total_result.scalar_one()

    correct_result = await db.execute(
        select(func.count()).select_from(ReviewLog).where(ReviewLog.grade >= 3)
    )
    correct_reviews: int = correct_result.scalar_one()
    accuracy = correct_reviews / total_reviews if total_reviews > 0 else 0.0

    # ── 7-day forecast ────────────────────────────────────────────────────────
    # Day 0 also counts overdue cards: they are due today too.
    forecast: list[ForecastDay] = []
    today = clock.today_local()
    for i in range(7):
        day = today + timedelta(days=i)
        due_on_day = SRSCard.due_date <= day if i == 0 else SRSCard.due_date == day
        cnt_result = await db.execute(
            select(func.count()).select_from(SRSCard).where(due_on_day)
        )
        cnt: int = cnt_result.scalar_one()
        forecast.append(ForecastDay(date=day.isoformat(), count=cnt))

    # ── Streak ────────────────────────────────────────────────────────────────
    streak = await _calc_streak(db)

    return ProgressResponse(
        streak_days=streak,
        level_stats=level_stats,
        weekly_forecast=forecast,
        all_time_accuracy=round(accuracy, 4),
        total_reviews=total_reviews,
    )


async def _calc_streak(db: AsyncSession) -> int:
    """
    Count consecutive study days with at least one review, in the learner's time zone.

    The streak ends today, or yesterday if there is no review yet today: a streak
    should not show 0 in the morning just because today's reviews haven't started.
    """
    # reviewed_at is naive UTC: tag it as UTC, convert to local time, take the date.
    local_day = func.date(
        func.timezone(settings.app_timezone, func.timezone("UTC", ReviewLog.reviewed_at))
    )
    result = await db.execute(select(local_day).group_by(local_day))
    review_days = {row[0] for row in result.all()}

    streak = 0
    current = clock.today_local()
    if current not in review_days:
        current -= timedelta(days=1)
    while current in review_days:
        streak += 1
        current -= timedelta(days=1)
    return streak
