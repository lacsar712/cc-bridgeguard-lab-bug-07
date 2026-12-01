"""审计日志只读。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from auth import current_user
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def list_audit(
    user=Depends(current_user),
    action: str | None = Query(None),
    limit: int = Query(200, le=500),
):
    with connect() as conn:
        q = "SELECT * FROM audit_logs WHERE 1=1"
        args: list = []
        if action:
            q += " AND action LIKE ?"
            args.append(f"%{action}%")
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return rows_to_list(conn.execute(q, args).fetchall())


@router.get("/risk-blocks")
def risk_block_trail(user=Depends(current_user), limit: int = Query(100, le=500)):
    """风控阈值痕：高旗拦铸事件专卷，联票 risk.mint_blocked。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs WHERE action='risk.mint_blocked' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        events = []
        for row in rows:
            d = row_to_dict(row)
            # target 口径为 intent:<id>，解析出意图键供争用页/中继页联查
            d["intent_id"] = int(d["target"].split(":", 1)[1]) if str(d.get("target", "")).startswith("intent:") else None
            events.append(d)
        return {
            "action": "risk.mint_blocked",
            "blocked": len(events),
            "events": events,
        }
