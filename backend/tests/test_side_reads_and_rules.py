"""旁读与配网规的联动：本会话 SSID 真源是开闸快照，不随配网规漂移；
在线灯、回退痕旁读都要走到；完整入网也须沿单一目标走完。
"""
from __future__ import annotations


def test_rules_change_does_not_drift_open_session_policy(client):
    """开闸后即快照策略；改配网规不得追溯已开会话（单一真源、防双 SSID 并行）。"""
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "锁首次下发"}).json()
    sid = s["id"]
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"})

    # 把配网规默认改成「跟随最新下发」。
    r = client.post("/api/配网规", json={"ssid_policy": "跟随最新下发"})
    assert r.status_code == 200 and r.json()["ssid_policy"] == "跟随最新下发"

    # 已开会话仍按快照的「锁首次下发」走。
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"})
    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert truth["ssid_policy"] == "锁首次下发"
    assert truth["consume_ssid"] == "SSID-A"

    # 新开会话才取新规则。
    s2 = client.post("/api/配网闸/开闸", json={"device_id": 2}).json()
    assert s2["ssid_policy"] == "跟随最新下发"


def test_rollback_side_read_and_target_after_rollback(client):
    """回退痕旁读要走到；半截回退后本会话再无有效凭证、目标清空、灯熄。"""
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "跟随最新下发"}).json()
    sid = s["id"]
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"})
    client.post("/api/在线灯/拨灯", json={"device_id": 1, "lamp": "亮"})

    r = client.post("/api/回退痕/半截回退", json={"session_id": sid, "note": "演练回退"})
    assert r.status_code == 200

    marks = client.get("/api/回退痕").json()
    assert any(m["session_id"] == sid for m in marks)

    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert truth["consume_ssid"] is None  # 无可消费凭证，不臆造目标

    lamps = {l["device_id"]: l for l in client.get("/api/在线灯").json()}
    assert lamps[1]["lamp"] == "熄"


def test_full_join_walks_single_target_and_lights_lamp(client):
    """锁首次臂：下发 A、下发 B、握满三步——每步都消费 A，在线灯亮。"""
    s = client.post("/api/配网闸/开闸", json={"device_id": 1, "ssid_policy": "锁首次下发"}).json()
    sid = s["id"]
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"})
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"})
    ssids = []
    for _ in range(3):
        ssids.append(client.post("/api/握手轨/推进一步", json={"session_id": sid}).json()["ssid"])
    assert ssids == ["SSID-A", "SSID-A", "SSID-A"]

    lamps = {l["device_id"]: l for l in client.get("/api/在线灯").json()}
    assert lamps[1]["lamp"] == "亮"

    proj_log = client.get("/api/核读廊").json()
    online = [p for p in proj_log if p["kind"] == "在线"]
    assert any("SSID-A" in p["projection"] for p in online)
