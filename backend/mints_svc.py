"""目标链铸造凭证 — 正式证须先封存见证。

写口径（风险漏拦铸造修复 · 专篇，禁与赎回口径混用）：
- 甲闸：高旗仍铸时乐观锁整笔回滚，铸造正式区禁止落笔；
- 乙闸：漏拦铸造只许影子铸草案，降旗后新版本升正；
- 修链只许走甲闸或乙闸，禁止混闸。
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from locks import record_contend, release, try_acquire
from policies import count_official_mints, require_attestation_sealed
from risk_svc import mint_blocked_by_risk

router = APIRouter(prefix="/api/xchain/mint-vouchers", tags=["mint-vouchers"])

RACE_REASON = "修链risk_no_mint_block争用"


def _mint_key(intent_id: int) -> str:
    return f"mint:intent:{intent_id}"


class MintBody(BaseModel):
    voucher_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    attestation_id: int
    dst_chain_id: int
    minted_amount: str = "0"
    note: str = ""


@router.get("")
def list_vouchers(user=Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            "SELECT m.*, i.intent_code FROM mint_vouchers m "
            "JOIN lock_intents i ON i.id=m.intent_id ORDER BY m.id DESC"
        ).fetchall()
        out = []
        for row in rows:
            d = row_to_dict(row)
            # 铸造页消费真实写口拦截态，禁止把高旗未拦映成可铸假绿
            d["risk_blocked"] = mint_blocked_by_risk(conn, d["intent_id"])
            out.append(d)
        return out


@router.get("/{voucher_id}")
def get_voucher(voucher_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM mint_vouchers WHERE id=?", (voucher_id,)).fetchone()
        if not row:
            raise HTTPException(404, "凭证不存在")
        return row_to_dict(row)


@router.post("/official")
def mint_official(body: MintBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        before = count_official_mints(conn)
        key = _mint_key(body.intent_id)

        # 甲闸前置：高旗在悬，风控先占写闸，正式铸整笔拒写（败者只占位）
        if mint_blocked_by_risk(conn, body.intent_id):
            try_acquire(conn, key, "risk-guard", "高风险旗标拦截铸造写口")
            record_contend(conn, key, user["username"], RACE_REASON)
            audit(conn, user["username"], "risk.mint_blocked", f"intent:{body.intent_id}", body.voucher_code)
            conn.commit()
            raise HTTPException(409, "高风险旗标在悬：正式铸造写口已拦，整笔回滚禁落正式区")

        # 乐观写闸：同意图双抢只许一胜，败者 409 且正式栏禁写
        if not try_acquire(conn, key, user["username"], RACE_REASON):
            conn.commit()
            raise HTTPException(409, f"铸造写闸争用中：{key}，败者只占位禁落正式栏")

        try:
            att = require_attestation_sealed(conn, body.attestation_id)
            if att["intent_id"] != body.intent_id:
                raise HTTPException(409, "见证与锁定意图不匹配")
            if conn.execute(
                "SELECT id FROM mint_vouchers WHERE voucher_code=?", (body.voucher_code,)
            ).fetchone():
                raise HTTPException(409, "凭证号重复")
            intent = conn.execute(
                "SELECT * FROM lock_intents WHERE id=?", (body.intent_id,)
            ).fetchone()
            if not intent or intent["status"] not in ("locked", "minting"):
                raise HTTPException(409, "锁定意图状态不允许铸造")
            cur = conn.execute(
                "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
                "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    body.voucher_code,
                    body.intent_id,
                    body.attestation_id,
                    "official",
                    "active",
                    body.dst_chain_id,
                    body.minted_amount or intent["amount_wei"],
                    time.time(),
                    user["username"],
                    body.note,
                ),
            )
            vid = cur.lastrowid
            after = count_official_mints(conn)
            if after != before + 1:
                # 乐观锁计数异常：整笔回滚，正式区禁止落笔
                conn.rollback()
                raise HTTPException(500, "正式凭证计数异常")
            conn.execute(
                "UPDATE lock_intents SET status='minting' WHERE id=?", (body.intent_id,)
            )
            audit(conn, user["username"], "mint.official", body.voucher_code, body.minted_amount)
            record_change(
                conn, "mint_vouchers", vid, "voucher_kind", "", "official", user["username"]
            )
            conn.commit()
        except HTTPException:
            # 甲闸：任何拒写都整笔回滚，只保留锁/审计占位痕，正式栏零增
            conn.rollback()
            release(conn, key, user["username"])
            conn.commit()
            raise
        return get_voucher(vid, user)


@router.post("/shadow")
def mint_shadow(body: MintBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute(
            "SELECT id FROM mint_vouchers WHERE voucher_code=?", (body.voucher_code,)
        ).fetchone():
            raise HTTPException(409, "凭证号重复")
        # 乙闸：高旗下只许影子草案，正式区零增；无旗时影子同样只作草案不计正式账
        blocked = mint_blocked_by_risk(conn, body.intent_id)
        cur = conn.execute(
            "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
            "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.voucher_code,
                body.intent_id,
                body.attestation_id,
                "shadow",
                "draft",
                body.dst_chain_id,
                body.minted_amount,
                time.time(),
                user["username"],
                body.note,
            ),
        )
        vid = cur.lastrowid
        record_change(conn, "mint_vouchers", vid, "voucher_kind", "", "shadow", user["username"])
        if blocked:
            audit(
                conn,
                user["username"],
                "mint.shadow.draft",
                body.voucher_code,
                "高旗在悬：仅影子草案，禁落正式区",
            )
        conn.commit()
        return get_voucher(vid, user)


@router.post("/{voucher_id}/promote")
def promote_shadow(voucher_id: int, user=Depends(require_roles("operator", "admin"))):
    """乙闸升正：只许降旗后把影子草案升为新版本正式凭证，高旗在悬一律拒升。"""
    with connect() as conn:
        row = conn.execute("SELECT * FROM mint_vouchers WHERE id=?", (voucher_id,)).fetchone()
        if not row:
            raise HTTPException(404, "凭证不存在")
        if row["voucher_kind"] != "shadow":
            raise HTTPException(409, "仅影子草案可升正")
        if row["status"] != "draft":
            raise HTTPException(409, "仅草案态影子凭证可升正")

        key = _mint_key(row["intent_id"])
        if mint_blocked_by_risk(conn, row["intent_id"]):
            try_acquire(conn, key, "risk-guard", "高风险旗标拦截铸造写口")
            record_contend(conn, key, user["username"], RACE_REASON)
            audit(
                conn,
                user["username"],
                "risk.mint_blocked",
                f"intent:{row['intent_id']}",
                row["voucher_code"],
            )
            conn.commit()
            raise HTTPException(409, "高风险旗标在悬：影子凭证禁止升正")

        before = count_official_mints(conn)
        if not try_acquire(conn, key, user["username"], RACE_REASON):
            conn.commit()
            raise HTTPException(409, "铸造写闸争用中：升正败者只占位")
        try:
            att = require_attestation_sealed(conn, row["attestation_id"])
            if att["intent_id"] != row["intent_id"]:
                raise HTTPException(409, "见证与锁定意图不匹配")
            intent = conn.execute(
                "SELECT * FROM lock_intents WHERE id=?", (row["intent_id"],)
            ).fetchone()
            if not intent or intent["status"] not in ("locked", "minting"):
                raise HTTPException(409, "锁定意图状态不允许升正")
            conn.execute(
                "UPDATE mint_vouchers SET voucher_kind='official', status='active', "
                "minted_at=?, minted_by=? WHERE id=?",
                (time.time(), user["username"], voucher_id),
            )
            after = count_official_mints(conn)
            if after != before + 1:
                conn.rollback()
                raise HTTPException(500, "正式凭证计数异常")
            conn.execute(
                "UPDATE lock_intents SET status='minting' WHERE id=?", (row["intent_id"],)
            )
            audit(
                conn,
                user["username"],
                "mint.promote",
                row["voucher_code"],
                "影子草案降旗后升正",
            )
            record_change(
                conn, "mint_vouchers", voucher_id, "voucher_kind", "shadow", "official", user["username"]
            )
            conn.commit()
        except HTTPException:
            conn.rollback()
            release(conn, key, user["username"])
            conn.commit()
            raise
        return get_voucher(voucher_id, user)
