"""risk_no_mint_block 埋雷复现 · 失败测争用：无锁双抢「修链risk_no_mint_block争用」。

卷宗：风险漏拦铸造埋雷案（bridgeguard-bugfix-07）
联票：duel_bug_risk_no_mint_block
并发位口径：争用败者只占位，正式栏禁写；高旗风控闸同样占位且不放行正式铸。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod
from locks import try_acquire  # noqa: E402

dbmod.DB_PATH = ROOT / "data" / "test_bug07_race.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402

RACE_REASON = "修链risk_no_mint_block争用"
MINT_KEY_TMPL = "mint:intent:{}"


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def auth(client, user="operator", password="mint123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _seed_ready_intent(client, h, suffix: str):
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": f"INT-RACE-{suffix}-{time.time_ns()}",
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "WETH",
            "amount_wei": "1000000000000000000",
            "depositor": "0xrace",
        },
    ).json()
    client.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
    wit = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={
            "witness_code": f"WIT-RACE-{suffix}-{time.time_ns()}",
            "intent_id": intent["id"],
            "relayer_id": 1,
            "proof_digest": "0xrace",
        },
    ).json()
    client.post(f"/api/xchain/witnesses/{wit['id']}/seal", headers=h)
    return intent["id"], wit["id"]


def _official_count(client, h) -> int:
    rows = client.get("/api/xchain/mint-vouchers", headers=h).json()
    return sum(1 for x in rows if x["voucher_kind"] == "official" and x["status"] == "active")


def test_mint_write_key_guarded_by_lock_layer(client):
    """锁层：同一铸造写闸键双抢，败者拿不到锁，只留占位争用事件。"""
    h = auth(client)
    intent_id, _ = _seed_ready_intent(client, h, "L")
    key = MINT_KEY_TMPL.format(intent_id)
    with dbmod.connect() as conn:
        winner = try_acquire(conn, key, "operator-a", RACE_REASON)
        loser = try_acquire(conn, key, "operator-b", RACE_REASON)
        conn.commit()
    assert winner is True
    assert loser is False

    # 败者占位：争用事件落 lock_events，动作记 contend，不产生 acquire 持有者替换
    events = client.get("/api/locks", headers=h).json()
    contends = [
        e
        for e in events
        if e["resource_key"] == key and e["action"] == "contend" and e["reason"] == RACE_REASON
    ]
    assert contends, "争用败者未留占位事件"
    active = {x["resource_key"]: x["holder"] for x in client.get("/api/locks/active", headers=h).json()}
    assert active.get(key) == "operator-a", "败者不得顶替持闸人"


def test_concurrent_official_mint_only_one_lands(client):
    """写口层：双会话双抢正式铸造，一胜一败；败者 409 且正式栏只增一。"""
    h1 = auth(client, "operator", "mint123")
    h2 = auth(client, "admin", "bridge123")
    intent_id, wit_id = _seed_ready_intent(client, h1, "M")
    before = _official_count(client, h1)

    r1 = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h1,
        json={
            "voucher_code": f"MVT-RACE-1-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    r2 = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h2,
        json={
            "voucher_code": f"MVT-RACE-2-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    codes = sorted((r1.status_code, r2.status_code))
    assert set(codes) == {200, 409}, (r1.text, r2.text)
    assert _official_count(client, h1) == before + 1, "双抢下正式栏只许增一笔"

    events = client.get("/api/locks", headers=h1).json()
    key = MINT_KEY_TMPL.format(intent_id)
    assert any(e["resource_key"] == key and e["action"] == "acquire" for e in events)
    assert any(e["resource_key"] == key and e["action"] == "contend" for e in events)


def test_high_flag_holder_blocks_then_race_loser_only_placeholder(client):
    """风控闸占位：高旗在悬时写闸由风控占位，正式铸全拒，正式栏零增。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id, wit_id = _seed_ready_intent(client, h, "R")
    client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-RACE-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": RACE_REASON,
        },
    )
    before = _official_count(client, h)
    for i in range(2):
        r = client.post(
            "/api/xchain/mint-vouchers/official",
            headers=h,
            json={
                "voucher_code": f"MVT-RACE-R{i}-{time.time_ns()}",
                "intent_id": intent_id,
                "attestation_id": wit_id,
                "dst_chain_id": 2,
            },
        )
        assert r.status_code == 409, r.text
    assert _official_count(client, h) == before

    active = {x["resource_key"]: x["holder"] for x in client.get("/api/locks/active", headers=h).json()}
    assert active.get(MINT_KEY_TMPL.format(intent_id)) == "risk-guard"
    events = client.get("/api/locks", headers=h).json()
    contends = [
        e
        for e in events
        if e["resource_key"] == MINT_KEY_TMPL.format(intent_id) and e["action"] == "contend"
    ]
    assert len(contends) >= 2, "两次被拦均须留败者占位"
