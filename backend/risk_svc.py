"""高风险意图旗标。

风控阈值痕：仅 level=high 且 status=open 的旗标拦截铸造写口；
medium/low 只留观测，不拦写。旗标拦截由铸造写口 consult，禁止只在页面改色。
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list, record_change
from locks import release as release_lock

# 风控阈值：达到该等级且在悬的旗标必拦正式铸造
MINT_BLOCK_LEVEL = "high"
RISK_GUARD_HOLDER = "risk-guard"


def open_blocking_flags(conn, intent_id: int):
    """在悬高旗游标：供写口逐行 consult。"""
    return conn.execute(
        "SELECT * FROM risk_flags WHERE intent_id=? AND level=? AND status='open' ORDER BY id DESC",
        (intent_id, MINT_BLOCK_LEVEL),
    )


def list_open_blocking_flags(conn, intent_id: int):
    return open_blocking_flags(conn, intent_id).fetchall()


def mint_blocked_by_risk(conn, intent_id) -> bool:
    """高旗在悬即拦铸；intent_id 为空的全局旗不拦具体写口。"""
    if intent_id is None:
        return False
    return open_blocking_flags(conn, int(intent_id)).fetchone() is not None


def flag_with_block_state(row) -> dict:
    d = row_to_dict(row)
    d["mint_blocked"] = (
        d.get("intent_id") is not None
        and d.get("level") == MINT_BLOCK_LEVEL
        and d.get("status") == "open"
    )
    return d


router = APIRouter(prefix="/api/xchain/risk", tags=["risk"])


class FlagBody(BaseModel):
    flag_code: str = Field(min_length=2, max_length=32)
    intent_id: int | None = None
    level: str = "medium"
    reason: str


@router.get("/flags")
def list_flags(user=Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("SELECT * FROM risk_flags ORDER BY id DESC").fetchall()
        return [flag_with_block_state(r) for r in rows]


@router.post("/flags")
def raise_flag(body: FlagBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM risk_flags WHERE flag_code=?", (body.flag_code,)).fetchone():
            raise HTTPException(409, "旗标重复")
        cur = conn.execute(
            "INSERT INTO risk_flags(flag_code,intent_id,level,reason,status,created_at,cleared_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.flag_code, body.intent_id, body.level, body.reason, "open", time.time(), None),
        )
        conn.commit()
        return flag_with_block_state(
            conn.execute("SELECT * FROM risk_flags WHERE id=?", (cur.lastrowid,)).fetchone()
        )


@router.post("/flags/{flag_id}/clear")
def clear_flag(flag_id: int, user=Depends(require_roles("admin"))):
    """降旗：旗标 cleared 后铸造写口自动恢复，禁先铸后降旗。"""
    with connect() as conn:
        row = conn.execute("SELECT * FROM risk_flags WHERE id=?", (flag_id,)).fetchone()
        if not row:
            raise HTTPException(404, "旗标不存在")
        if row["status"] == "cleared":
            return flag_with_block_state(row)
        conn.execute(
            "UPDATE risk_flags SET status='cleared', cleared_at=? WHERE id=?",
            (time.time(), flag_id),
        )
        record_change(conn, "risk_flags", flag_id, "status", row["status"], "cleared", user["username"])
        # 降旗即撤风控占位，铸造写口恢复；禁先铸后降旗
        if row["intent_id"] is not None:
            release_lock(conn, f"mint:intent:{row['intent_id']}", "risk-guard")
        conn.commit()
        return flag_with_block_state(
            conn.execute("SELECT * FROM risk_flags WHERE id=?", (flag_id,)).fetchone()
        )
