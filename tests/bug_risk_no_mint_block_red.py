"""risk_no_mint_block 埋雷复现 · 失败测甲：高旗未拦仍增正式铸造。

卷宗：风险漏拦铸造埋雷案（bridgeguard-bugfix-07）
联票：duel_bug_risk_no_mint_block
甲闸口径：高旗仍铸时乐观锁整笔回滚，铸造正式区禁止落笔。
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

dbmod.DB_PATH = ROOT / "data" / "test_bug07_red.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def auth(client, user="operator", password="mint123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _seed_locked_intent(client, h, suffix: str) -> int:
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": f"INT-RED-{suffix}-{time.time_ns()}",
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "WETH",
            "amount_wei": "1000000000000000000",
            "depositor": "0xred",
        },
    ).json()
    client.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
    return intent["id"]


def _seed_sealed_witness(client, h, intent_id: int, suffix: str) -> int:
    wit = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={
            "witness_code": f"WIT-RED-{suffix}-{time.time_ns()}",
            "intent_id": intent_id,
            "relayer_id": 1,
            "proof_digest": "0xred",
        },
    ).json()
    client.post(f"/api/xchain/witnesses/{wit['id']}/seal", headers=h)
    return wit["id"]


def _official_count(client, h) -> int:
    rows = client.get("/api/xchain/mint-vouchers", headers=h).json()
    return sum(1 for x in rows if x["voucher_kind"] == "official" and x["status"] == "active")


def test_high_flag_blocks_official_mint_write(client):
    """高风险旗标高悬时，正式铸造写口必须整笔拒写，正式栏零增。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id = _seed_locked_intent(client, h, "A")
    wit_id = _seed_sealed_witness(client, h, intent_id, "A")

    flag = client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-RED-A-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "risk_no_mint_block 埋雷复现",
        },
    )
    assert flag.status_code == 200, flag.text

    before = _official_count(client, h)
    voucher_code = f"MVT-RED-A-{time.time_ns()}"
    r = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": voucher_code,
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    assert r.status_code == 409, r.text
    after = _official_count(client, h)
    assert after == before, "高旗拦铸失败：正式铸造凭证仍发生增量"

    # 整笔回滚痕：意图阶段不得被推到 minting，本笔不得留 mint.official 审计与孤儿沿革
    intent = client.get(f"/api/xchain/lock-intents/{intent_id}", headers=h).json()
    assert intent["status"] == "locked"
    mint_audits = client.get("/api/audit?action=mint.official", headers=h).json()
    assert all(a["target"] != voucher_code for a in mint_audits), "被拦铸笔不得留 mint.official 审计"
    vouchers = client.get("/api/xchain/mint-vouchers", headers=h).json()
    assert all(v["voucher_code"] != voucher_code for v in vouchers), "整笔回滚后正式区不得残留本笔凭证"
    with dbmod.connect() as conn:
        orphans = conn.execute(
            "SELECT COUNT(*) c FROM change_history ch WHERE ch.entity_type='mint_vouchers' "
            "AND NOT EXISTS (SELECT 1 FROM mint_vouchers m WHERE m.id=ch.entity_id)"
        ).fetchone()["c"]
        assert orphans == 0


def test_only_high_level_threshold_blocks(client):
    """阈值痕：medium 旗不拦铸，high 旗拦铸。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")

    mid = _seed_locked_intent(client, h, "M")
    mwit = _seed_sealed_witness(client, h, mid, "M")
    client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-RED-M-{time.time_ns()}",
            "intent_id": mid,
            "level": "medium",
            "reason": "中旗阈值对照",
        },
    )
    ok = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-RED-M-{time.time_ns()}",
            "intent_id": mid,
            "attestation_id": mwit,
            "dst_chain_id": 2,
        },
    )
    assert ok.status_code == 200, ok.text

    hid = _seed_locked_intent(client, h, "H")
    hwit = _seed_sealed_witness(client, h, hid, "H")
    client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-RED-H-{time.time_ns()}",
            "intent_id": hid,
            "level": "high",
            "reason": "高旗阈值对照",
        },
    )
    blocked = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-RED-H-{time.time_ns()}",
            "intent_id": hid,
            "attestation_id": hwit,
            "dst_chain_id": 2,
        },
    )
    assert blocked.status_code == 409, blocked.text


def test_clear_flag_then_official_mint_allowed(client):
    """降旗后写口恢复：证明旗标确实被写口 consult，而非恒拦/恒放。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id = _seed_locked_intent(client, h, "C")
    wit_id = _seed_sealed_witness(client, h, intent_id, "C")
    flag = client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-RED-C-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "降旗复验",
        },
    ).json()

    blocked = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-RED-C1-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    assert blocked.status_code == 409

    cleared = client.post(f"/api/xchain/risk/flags/{flag['id']}/clear", headers=admin)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["status"] == "cleared"

    ok = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-RED-C2-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["voucher_kind"] == "official"


def test_shadow_draft_under_high_flag_and_promote_after_clear(client):
    """乙闸：高旗下只许影子铸草案；降旗前禁止升正，降旗后新版本升正。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id = _seed_locked_intent(client, h, "S")
    wit_id = _seed_sealed_witness(client, h, intent_id, "S")
    flag = client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-RED-S-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "影子闸复验",
        },
    ).json()

    before = _official_count(client, h)
    shadow = client.post(
        "/api/xchain/mint-vouchers/shadow",
        headers=h,
        json={
            "voucher_code": f"MVT-RED-S-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    assert shadow.status_code == 200, shadow.text
    body = shadow.json()
    assert body["voucher_kind"] == "shadow"
    assert body["status"] == "draft", "影子凭证在高旗下只能是草案，禁止 active 落账"
    assert _official_count(client, h) == before, "影子草案不得计入正式栏"

    promote_blocked = client.post(f"/api/xchain/mint-vouchers/{body['id']}/promote", headers=h)
    assert promote_blocked.status_code == 409, promote_blocked.text

    client.post(f"/api/xchain/risk/flags/{flag['id']}/clear", headers=admin)
    promoted = client.post(f"/api/xchain/mint-vouchers/{body['id']}/promote", headers=h)
    assert promoted.status_code == 200, promoted.text
    pbody = promoted.json()
    assert pbody["voucher_kind"] == "official"
    assert pbody["status"] == "active"
    assert _official_count(client, h) == before + 1
