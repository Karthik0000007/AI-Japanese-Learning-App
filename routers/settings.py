"""routers/settings.py — Read and write user configuration from the meta table."""
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

from core.settings_store import VALIDATORS, read_all, read_setting
from database.db import get_session
from models.meta import META_DEFAULTS, Meta

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingUpdate(SQLModel):
    key: str
    value: Any  # Will be JSON-serialized before storage


@router.get("")
async def get_all_settings(db: AsyncSession = Depends(get_session, scope="function")) -> dict[str, Any]:
    """Every setting as key → value; keys never changed by the user show their default."""
    return await read_all(db)


@router.get("/{key}")
async def get_setting(key: str, db: AsyncSession = Depends(get_session, scope="function")) -> Any:
    if key not in META_DEFAULTS:
        raise HTTPException(status_code=404, detail=f"Setting '{key}' not found.")
    return {"key": key, "value": await read_setting(db, key)}


@router.post("")
async def upsert_setting(
    payload: SettingUpdate,
    db: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    validate = VALIDATORS.get(payload.key)
    if validate is None:
        raise HTTPException(
            status_code=400,
            detail=f"Key '{payload.key}' is not an editable setting. Allowed: {sorted(VALIDATORS)}",
        )
    if not validate(payload.value):
        raise HTTPException(status_code=422, detail=f"Invalid value for '{payload.key}': {payload.value!r}")

    serialized = json.dumps(payload.value)
    row = (await db.execute(select(Meta).where(Meta.key == payload.key))).scalar_one_or_none()
    if row is None:
        db.add(Meta(key=payload.key, value=serialized))
    else:
        row.value = serialized
    return {"ok": True, "key": payload.key, "value": payload.value}
