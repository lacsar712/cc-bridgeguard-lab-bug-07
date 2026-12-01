"""中继节点心跳与路由。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/relayers", tags=["relayers"])


class HeartbeatBody(BaseModel):
    relayer_id: int
    status: str = "online"


@router.get("")
def list_relayers(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT r.*, b.bridge_code FROM relayers r JOIN bridges b ON b.id=r.bridge_id ORDER BY r.id"
            ).fetchall()
        )


@router.get("/mint-gate")
def mint_gate_contention(user=Depends(current_user)):
    """中继视角的铸造写闸：在持闸键与争用败者占位（mint:intent:* 专卷）。"""
    with connect() as conn:
        held = rows_to_list(
            conn.execute(
                "SELECT resource_key, holder, reason, created_at FROM lock_events e "
                "WHERE action='acquire' AND resource_key LIKE 'mint:intent:%' "
                "AND id > COALESCE((SELECT MAX(id) FROM lock_events WHERE resource_key=e.resource_key "
                "AND action='release'), 0) ORDER BY id DESC"
            ).fetchall()
        )
        contends = rows_to_list(
            conn.execute(
                "SELECT resource_key, holder, reason, created_at FROM lock_events "
                "WHERE action='contend' AND resource_key LIKE 'mint:intent:%' ORDER BY id DESC LIMIT 200"
            ).fetchall()
        )
        return {
            "held": held,
            "contend": contends,
            "placeholder_count": len(contends),
        }


@router.post("/heartbeat")
def heartbeat(body: HeartbeatBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM relayers WHERE id=?", (body.relayer_id,)).fetchone()
        if not row:
            raise HTTPException(404, "中继不存在")
        conn.execute(
            "UPDATE relayers SET status=?, last_heartbeat=? WHERE id=?",
            (body.status, time.time(), body.relayer_id),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM relayers WHERE id=?", (body.relayer_id,)).fetchone())
