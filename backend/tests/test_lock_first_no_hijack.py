"""脚本②：锁首次下发时，匣面最新行不得偷改握手目标。

场景：锁首次臂开闸 → 下发 SSID-A → 下发 SSID-B（匣面最新行变 B）
→ 续步 consumable 仍钉 SSID-A；会话钉住凭证仍是 A 的编号。
"""
from __future__ import annotations


def test_lock_first_latest_row_cannot_hijack_target(client):
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "锁首次下发"}).json()
    sid = s["id"]

    a = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"}).json()
    b = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"}).json()

    # 匣面最新行确已变为 B。
    creds = [c for c in client.get("/api/凭证匣").json() if c["session_id"] == sid]
    latest = max(creds, key=lambda c: c["id"])
    assert latest["ssid"] == "SSID-B"

    # 但握手目标仍钉首次下发的 A。
    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert truth["ssid_policy"] == "锁首次下发"
    assert truth["ssid_pin_cred_id"] == a["id"]
    assert truth["consume_cred_id"] == a["id"]
    assert truth["consume_ssid"] == "SSID-A"

    # 续步实际消费仍是 A，且 A 证维持有效。
    step = client.post("/api/握手轨/推进一步", json={"session_id": sid}).json()
    assert step["ssid"] == "SSID-A"
    step = client.post("/api/握手轨/推进一步", json={"session_id": sid}).json()
    assert step["ssid"] == "SSID-A"

    # B 的二次下发回执已如实标注「目标未改」。
    assert b["assignment"] == "二次下发"
    assert b["consume_ssid"] == "SSID-A"

    cred_a = [c for c in client.get("/api/凭证匣").json() if c["id"] == a["id"]][0]
    assert cred_a["status"] == "有效"


def test_legacy_session_without_pin_pins_actual_first_cred(client):
    """老库会话无钉证时，二次下发须把首证（此前可消费的那张）钉住，而非钉新证。"""
    from app.db import db as _db

    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "锁首次下发"}).json()
    sid = s["id"]
    a = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"}).json()
    # 模拟老库：会话已有可消费凭证但从未物化钉证。
    with _db() as conn:
        conn.execute("UPDATE join_sessions SET ssid_pin_cred_id=NULL WHERE id=?", (sid,))

    b = client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"}).json()
    assert b["consume_ssid"] == "SSID-A"
    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert truth["ssid_pin_cred_id"] == a["id"]
    assert truth["consume_ssid"] == "SSID-A"
