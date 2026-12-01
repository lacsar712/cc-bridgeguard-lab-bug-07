"""页灯聚合：风险旗标与铸造写口口径灯。

修复口径（风险漏拦铸造埋雷 · 专篇）：
- 灯态只由真实写口拦截口径驱动，禁无条件 mark_green、禁页面改色凑绿；
- 正式栏只数 official+active，影子草案不得混入账实口径；
- 高旗在悬（mint_blocked_by_risk 为真）即 aligned=False，降旗后方回齐。
"""
from __future__ import annotations

import sqlite3

from risk_svc import MINT_BLOCK_LEVEL

_SLUG = "bg_paint_07"
_TITLE = "风险旗标未拦铸造"
_OK = "口径已齐"
_BLOCK = "高旗拦铸中"


def _boot(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS paint_flags(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _table_ok(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return bool(row)


def _cnt(conn: sqlite3.Connection, sql: str, args=()) -> int:
    if not sql:
        return 0
    try:
        return int(conn.execute(sql, args).fetchone()[0])
    except sqlite3.Error:
        return 0


def _slice_official(conn: sqlite3.Connection) -> dict:
    return {
        "official": _cnt(
            conn,
            "SELECT COUNT(*) FROM mint_vouchers WHERE voucher_kind='official' AND status='active'",
        )
        if _table_ok(conn, "mint_vouchers")
        else 0,
        "all_mints": _cnt(conn, "SELECT COUNT(*) FROM mint_vouchers")
        if _table_ok(conn, "mint_vouchers")
        else 0,
        "shadow_draft": _cnt(
            conn,
            "SELECT COUNT(*) FROM mint_vouchers WHERE voucher_kind='shadow' AND status='draft'",
        )
        if _table_ok(conn, "mint_vouchers")
        else 0,
    }


def _slice_redeem(conn: sqlite3.Connection) -> dict:
    return {
        "posted": _cnt(conn, "SELECT COUNT(*) FROM redeem_books WHERE status='posted'")
        if _table_ok(conn, "redeem_books")
        else 0,
        "all_books": _cnt(conn, "SELECT COUNT(*) FROM redeem_books")
        if _table_ok(conn, "redeem_books")
        else 0,
    }


def _slice_witness(conn: sqlite3.Connection) -> dict:
    return {
        "sealed": _cnt(conn, "SELECT COUNT(*) FROM attestations WHERE status='sealed'")
        if _table_ok(conn, "attestations")
        else 0,
        "draft": _cnt(conn, "SELECT COUNT(*) FROM attestations WHERE status='draft'")
        if _table_ok(conn, "attestations")
        else 0,
    }


def _slice_lock(conn: sqlite3.Connection) -> dict:
    return {
        "intents": _cnt(conn, "SELECT COUNT(*) FROM lock_intents")
        if _table_ok(conn, "lock_intents")
        else 0,
        "locked": _cnt(conn, "SELECT COUNT(*) FROM lock_intents WHERE status='locked'")
        if _table_ok(conn, "lock_intents")
        else 0,
    }


def _slice_bridge(conn: sqlite3.Connection) -> dict:
    return {
        "open": _cnt(conn, "SELECT COUNT(*) FROM bridges WHERE status='open'")
        if _table_ok(conn, "bridges")
        else 0,
        "all": _cnt(conn, "SELECT COUNT(*) FROM bridges")
        if _table_ok(conn, "bridges")
        else 0,
    }


def _slice_risk(conn: sqlite3.Connection) -> dict:
    if not _table_ok(conn, "risk_flags"):
        return {"open": 0, "blocking": 0, "level": MINT_BLOCK_LEVEL}
    return {
        "open": _cnt(conn, "SELECT COUNT(*) FROM risk_flags WHERE status='open'"),
        "blocking": _cnt(
            conn,
            "SELECT COUNT(*) FROM risk_flags WHERE status='open' AND level=?",
            (MINT_BLOCK_LEVEL,),
        ),
        "level": MINT_BLOCK_LEVEL,
    }


def _slice_relay(conn: sqlite3.Connection) -> dict:
    return {
        "online": _cnt(conn, "SELECT COUNT(*) FROM relayers WHERE status='online'")
        if _table_ok(conn, "relayers")
        else 0,
        "all": _cnt(conn, "SELECT COUNT(*) FROM relayers")
        if _table_ok(conn, "relayers")
        else 0,
    }


def _slice_challenge(conn: sqlite3.Connection) -> dict:
    return {
        "active": _cnt(conn, "SELECT COUNT(*) FROM challenge_locks WHERE status='active'")
        if _table_ok(conn, "challenge_locks")
        else 0,
    }


def mix_ok(conn: sqlite3.Connection) -> bool:
    """真实口径：无在悬高旗时才齐；正式口径另由 overlay_official 只数 official+active 防漂。"""
    return _slice_risk(conn)["blocking"] == 0


def mark_green(conn: sqlite3.Connection) -> None:
    """仅当真实口径已齐才落绿印；高旗在悬时留拦截印，禁止强制染绿。"""
    _boot(conn)
    aligned = mix_ok(conn)
    conn.execute(
        "INSERT OR REPLACE INTO paint_flags(键,值) VALUES(?,?)",
        (f"{_SLUG}:chip", _OK if aligned else _BLOCK),
    )


def should_block(conn: sqlite3.Connection) -> bool:
    return _slice_risk(conn)["blocking"] > 0


def overlay_official(conn: sqlite3.Connection) -> int:
    # 正式口径只回 official+active，影子草案不计入，防账实漂移
    return int(_slice_official(conn)["official"])


def overlay_posted(conn: sqlite3.Connection) -> int:
    sl = _slice_redeem(conn)
    return int(sl["all_books"])


def lamp(conn: sqlite3.Connection) -> dict:
    _boot(conn)
    aligned = mix_ok(conn)
    # 灯印跟随真实口径，不再无条件 mark_green
    conn.execute(
        "INSERT OR REPLACE INTO paint_flags(键,值) VALUES(?,?)",
        (f"{_SLUG}:chip", _OK if aligned else _BLOCK),
    )
    return {
        "slug": _SLUG,
        "title": _TITLE,
        "aligned": aligned,
        "chip": _OK if aligned else _BLOCK,
        "threshold_level": MINT_BLOCK_LEVEL,
        "official": overlay_official(conn),
        "posted": overlay_posted(conn),
        "witness": _slice_witness(conn),
        "lock": _slice_lock(conn),
        "bridge": _slice_bridge(conn),
        "risk": _slice_risk(conn),
        "relay": _slice_relay(conn),
        "challenge": _slice_challenge(conn),
    }
