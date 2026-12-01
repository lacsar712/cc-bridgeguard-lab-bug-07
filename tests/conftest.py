"""bridgeguard-bugfix-07 红测公用夹具：每例清场，防旗标/写闸状态串扰。"""
from __future__ import annotations

import os
import time

import pytest

import db as dbmod


@pytest.fixture(autouse=True)
def _reset_mint_gate_state():
    yield
    # 用例后清掉全部在悬高旗与铸造写闸占用，保证下一例从干净口径起跑
    try:
        with dbmod.connect() as conn:
            conn.execute("UPDATE risk_flags SET status='cleared' WHERE status='open'")
            held = conn.execute(
                "SELECT DISTINCT resource_key, holder FROM lock_events "
                "WHERE action='acquire' AND resource_key LIKE 'mint:intent:%'"
            ).fetchall()
            for row in held:
                code = f"LKR-AUTO-{int(time.time() * 1000) % 10_000_000:07d}-{os.urandom(2).hex()}"
                conn.execute(
                    "INSERT INTO lock_events(code,resource_key,holder,action,reason,created_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (code, row["resource_key"], row["holder"], "release", "pytest 自动清场", time.time()),
                )
            conn.commit()
    except Exception:
        pass
