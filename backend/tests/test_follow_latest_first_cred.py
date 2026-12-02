"""脚本③：跟最新臂下「首次证命运」——二次下发后首次证应作废。

场景：跟随最新臂开闸 → 下发 SSID-A → 下发 SSID-B。
断言：首次证（A）被标「已作废」，续步吃 B，真源投影与 latest 行一致。
"""
from __future__ import annotations


def test_follow_latest_first_cred_is_revoked(client):
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "跟随最新下发"}).json()
    sid = s["id"]

    a = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"}).json()
    b = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"}).json()

    assert b["old_ssid"] == "SSID-A"
    assert b["old_cred_id"] == a["id"]
    assert b["old_cred_status"] == "已作废"

    cred_a = [c for c in client.get("/api/凭证匣").json() if c["id"] == a["id"]][0]
    assert cred_a["status"] == "已作废"
    assert cred_a["revoked_at"]

    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert truth["consume_ssid"] == "SSID-B"
    assert truth["consume_cred_id"] == b["id"]

    step = client.post("/api/握手轨/推进一步", json={"session_id": sid}).json()
    assert step["ssid"] == "SSID-B"

    proj = [p for p in client.get("/api/核读廊/ssid投影").json() if p["session_id"] == sid][0]
    assert proj["consume_ssid"] == "SSID-B"
    assert proj["latest_ssid"] == "SSID-B"
    assert proj["diverged"] is False
