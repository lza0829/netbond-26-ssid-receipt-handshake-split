"""关闸后再下发 SSID：另题，独立夹具，不得与「握手中二次下发」混账。

- 独立夹具：显式关闸到「已关闸」，再尝试下发。
- 断言：关闸后下发被拒；握手目标冻结不因该次下发而漂移；
  也不得拿「握手中二次下发」的断言（旧证作废/目标切换）来冒充本场景。
"""
from __future__ import annotations
import pytest


@pytest.mark.parametrize("policy", ["锁首次下发", "跟随最新下发"])
def test_reissue_after_close_is_rejected_and_target_frozen(client, policy):
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": policy}).json()
    sid = s["id"]
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"})
    client.post("/api/握手轨/推进一步", json={"session_id": sid})

    # 关闸。
    closed = client.post(f"/api/配网闸/{sid}/关闸")
    assert closed.status_code == 200
    assert closed.json()["status"] == "已关闸"

    frozen = client.get(f"/api/配网闸/{sid}/ssid真源").json()

    # 关闸后再下发 SSID：拒，且不产生新行。
    r = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"})
    assert r.status_code == 409

    creds = [c for c in client.get("/api/凭证匣").json() if c["session_id"] == sid]
    assert {c["ssid"] for c in creds} == {"SSID-A"}

    # 握手目标冻结：下发被拒后真源与关闸时完全一致。
    after = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert after["consume_ssid"] == frozen["consume_ssid"]
    assert after["consume_cred_id"] == frozen["consume_cred_id"]

    # 关闸后不可推进。
    step = client.post("/api/握手轨/推进一步", json={"session_id": sid})
    assert step.status_code == 409


def test_close_gate_path_does_not_share_midhandshake_assertions(client):
    """显式区分：关闸路径下，首次证不会被「作废」——那是二次下发的语义，不适用。"""
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "跟随最新下发"}).json()
    sid = s["id"]
    a = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"}).json()
    client.post(f"/api/配网闸/{sid}/关闸")
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"})

    cred_a = [c for c in client.get("/api/凭证匣").json() if c["id"] == a["id"]][0]
    # 关闸后下发被拒，故 A 证命运不因「雷同于二次下发」而被作废。
    assert cred_a["status"] == "有效"

    # 恢复为可直接继续使用的最小断言：本夹具只断言关闸路径，不冒充二次下发。
    pending = client.get("/api/待入网册").json()
    assert any(d["id"] == 1 for d in pending)
