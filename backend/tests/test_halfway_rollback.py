"""脚本④：二次下发半截失败须退到二次下发前（握手目标还原）。

场景：下发 SSID-A 并握一步 → 二次下发 SSID-B 中途失败（fail_midway）。
断言：目标还原为 A、半截的 B 不留行、策略无漂移、脏半截态从核读廊与配网闸同时翻出。
两臂都要验。
"""
from __future__ import annotations
import pytest


def _setup(client, policy):
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": policy}).json()
    sid = s["id"]
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"})
    client.post("/api/握手轨/推进一步", json={"session_id": sid})
    return sid


@pytest.mark.parametrize("policy", ["锁首次下发", "跟随最新下发"])
def test_halfway_issue_rolls_back_to_pre_issue(client, policy):
    sid = _setup(client, policy)

    before = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert before["consume_ssid"] == "SSID-A"
    before_proj_count = len([p for p in client.get("/api/核读廊").json() if p["kind"] == "凭证"])

    r = client.post(
        "/api/凭证匣/下发",
        json={"device_id": 1, "session_id": sid, "ssid": "SSID-B", "fail_midway": True},
    )
    assert r.status_code == 500
    assert "已回滚" in r.json()["detail"]

    after = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    # 握手目标回到二次下发前（A），钉证编号不变。
    assert after["consume_ssid"] == "SSID-A"
    assert after["consume_cred_id"] == before["consume_cred_id"]
    assert after["ssid_pin_cred_id"] == before["ssid_pin_cred_id"]

    # 半截的 B 不留行：会话内不存在 SSID-B 的任何凭证。
    creds = [c for c in client.get("/api/凭证匣").json() if c["session_id"] == sid]
    assert {c["ssid"] for c in creds} == {"SSID-A"}
    assert all(c["status"] == "有效" for c in creds)

    # 无成功的凭证投放投影（半截没留下）。
    after_proj_count = len([p for p in client.get("/api/核读廊").json() if p["kind"] == "凭证"])
    assert after_proj_count == before_proj_count

    # 脏半截态从核读廊（回退投影）翻出。
    proj_log = client.get("/api/核读廊").json()
    assert any(p["kind"] == "回退" and "二次下发半截" in p["projection"] for p in proj_log)

    # 也从配网闸（会话行 half_issue）同时翻出。
    sess = [s for s in client.get("/api/配网闸").json() if s["id"] == sid][0]
    assert sess["half_issue"] is True
    assert sess["consume_ssid"] == "SSID-A"


def test_after_halfway_rollback_can_still_advance_on_original_target(client):
    """半截打断后，握手仍可沿原目标 A 继续。"""
    sid = _setup(client, "锁首次下发")
    client.post(
        "/api/凭证匣/下发",
        json={"device_id": 1, "session_id": sid, "ssid": "SSID-B", "fail_midway": True},
    )
    step = client.post("/api/握手轨/推进一步", json={"session_id": sid}).json()
    assert step["step_no"] == 2
    assert step["ssid"] == "SSID-A"
