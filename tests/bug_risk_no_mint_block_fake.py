"""risk_no_mint_block 埋雷复现 · 失败测乙：高旗未拦被映成可铸假绿。

卷宗：风险漏拦铸造埋雷案（bridgeguard-bugfix-07）
联票：duel_bug_risk_no_mint_block
只叙高旗不拦铸写口：禁 risk 页改色凑绿，灯色须由真实写口拦截口径驱动。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))
FRONT = ROOT / "frontend"

import db as dbmod

dbmod.DB_PATH = ROOT / "data" / "test_bug07_fake.db"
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


def _seed_locked_with_sealed_witness(client, h, suffix: str):
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": f"INT-FAKE-{suffix}-{time.time_ns()}",
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "WETH",
            "amount_wei": "1000000000000000000",
            "depositor": "0xfake",
        },
    ).json()
    client.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
    wit = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={
            "witness_code": f"WIT-FAKE-{suffix}-{time.time_ns()}",
            "intent_id": intent["id"],
            "relayer_id": 1,
            "proof_digest": "0xfake",
        },
    ).json()
    client.post(f"/api/xchain/witnesses/{wit['id']}/seal", headers=h)
    return intent["id"], wit["id"]


def test_risk_flags_expose_mint_blocked_derived_state(client):
    """风险旗标页数据源必须带 mint_blocked 派生位，禁止只靠页面改色。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id, _ = _seed_locked_with_sealed_witness(client, h, "R")
    client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-FAKE-R-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "假绿复现",
        },
    )
    flags = client.get("/api/xchain/risk/flags", headers=h).json()
    mine = [f for f in flags if f["intent_id"] == intent_id]
    assert mine, "风险旗标未落库"
    assert all(f.get("mint_blocked") is True for f in mine), "风险页缺少写口拦截派生位"


def test_dashboard_lamp_red_while_high_flag_open_and_aligned_after_clear(client):
    """总览灯须由真实口径驱动：高旗在悬时 aligned=False，降旗后才回齐。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id, _ = _seed_locked_with_sealed_witness(client, h, "L")
    flag = client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-FAKE-L-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "总览灯复现",
        },
    ).json()

    lamp_red = client.get("/api/dashboard", headers=h).json()["paint_chip"]
    assert lamp_red["aligned"] is False, lamp_red
    assert lamp_red["chip"] != "口径已齐"
    assert lamp_red["risk"]["open"] >= 1

    client.post(f"/api/xchain/risk/flags/{flag['id']}/clear", headers=admin)
    lamp_green = client.get("/api/dashboard", headers=h).json()["paint_chip"]
    assert lamp_green["aligned"] is True, lamp_green
    assert lamp_green["chip"] == "口径已齐"


def test_dashboard_official_count_excludes_shadow_drafts(client):
    """账实口径：正式栏只数 official+active，影子草案不得把账染绿。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id, wit_id = _seed_locked_with_sealed_witness(client, h, "O")
    client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-FAKE-O-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "账实漂移复现",
        },
    )
    shadow = client.post(
        "/api/xchain/mint-vouchers/shadow",
        headers=h,
        json={
            "voucher_code": f"MVT-FAKE-O-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    ).json()
    assert shadow["voucher_kind"] == "shadow"

    dash = client.get("/api/dashboard", headers=h).json()
    with dbmod.connect() as conn:
        real_official = conn.execute(
            "SELECT COUNT(*) c FROM mint_vouchers WHERE voucher_kind='official' AND status='active'"
        ).fetchone()["c"]
    assert dash["official_vouchers"] == real_official
    assert dash["paint_chip"]["official"] == real_official, "总览灯正式口径混入影子铸"


def test_risk_block_audit_trail_and_placeholder_event(client):
    """高旗拦铸须留阈值痕：审计可查 risk.mint_blocked，且只占位不写正式栏。"""
    h = auth(client)
    admin = auth(client, "admin", "bridge123")
    intent_id, wit_id = _seed_locked_with_sealed_witness(client, h, "B")
    client.post(
        "/api/xchain/risk/flags",
        headers=admin,
        json={
            "flag_code": f"RF-FAKE-B-{time.time_ns()}",
            "intent_id": intent_id,
            "level": "high",
            "reason": "拦截痕复现",
        },
    )
    r = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-FAKE-B-{time.time_ns()}",
            "intent_id": intent_id,
            "attestation_id": wit_id,
            "dst_chain_id": 2,
        },
    )
    assert r.status_code == 409

    trail = client.get("/api/audit?action=risk.mint_blocked", headers=h).json()
    assert any(a["target"] == f"intent:{intent_id}" for a in trail), "拦铸缺审计阈值痕"

    summary = client.get("/api/audit/risk-blocks", headers=h).json()
    assert summary["blocked"] >= 1
    assert any(e["intent_id"] == intent_id for e in summary["events"])

    # 争用页可见占位事件，持有者为风控闸，非正式铸笔
    active = client.get("/api/locks/active", headers=h).json()
    assert any(x["resource_key"] == f"mint:intent:{intent_id}" for x in active)


def test_frontend_removes_forced_green_overlay_and_renders_block_state():
    """前端禁假绿：覆盖层不得强制 aligned=true，五个页面须消费真实拦截态。"""
    overlay = (FRONT / "js" / "paint_overlay.js").read_text(encoding="utf-8")
    assert "aligned: true" not in overlay, "覆盖层仍在强制染绿"

    risk_view = (FRONT / "js" / "views" / "risk_view.js").read_text(encoding="utf-8")
    assert "mint_blocked" in risk_view, "风险旗标页未渲染写口拦截态"

    mints_view = (FRONT / "js" / "views" / "mints_view.js").read_text(encoding="utf-8")
    assert "risk_blocked" in mints_view or "mint_blocked" in mints_view, "铸造凭证页未映拦截态"

    locks_view = (FRONT / "js" / "views" / "locks_view.js").read_text(encoding="utf-8")
    assert "contend" in locks_view or "占位" in locks_view, "写闸争用页未呈现败者占位"

    relayers_view = (FRONT / "js" / "views" / "relayers_view.js").read_text(encoding="utf-8")
    assert "mint" in relayers_view, "中继节点页未关联铸造写闸"

    dashboard_view = (FRONT / "js" / "views" / "dashboard_view.js").read_text(encoding="utf-8")
    assert "aligned" in dashboard_view, "桥卫总览页未消费真实灯态"
