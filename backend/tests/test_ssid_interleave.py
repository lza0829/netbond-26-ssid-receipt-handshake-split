"""脚本①：二次下发与握手步进交错。

场景：开闸 → 下发 SSID-A → 推进一步（消费 A）→ 二次下发 SSID-B → 继续推进。
两臂对「后续握手 consumable SSID」须相反且可核：
  - 锁首次下发：后续步仍钉 SSID-A（首次证），哪怕匣面最新行已是 B。
  - 跟随最新下发：后续步吃 SSID-B，首次证作废。
"""
from __future__ import annotations

OPEN = "锁首次下发"
FOLLOW = "跟随最新下发"


def _open(client, device_id, policy):
    r = client.post("/api/配网闸/开闸", json={"device_id": device_id, "ssid_policy": policy})
    assert r.status_code == 200, r.text
    return r.json()


def _issue(client, device_id, sid, ssid, **kw):
    r = client.post("/api/凭证匣/下发", json={"device_id": device_id, "session_id": sid, "ssid": ssid, **kw})
    return r


def _step(client, sid, ok=True):
    r = client.post("/api/握手轨/推进一步", json={"session_id": sid, "ok": ok})
    assert r.status_code == 200, r.text
    return r.json()


def _truth(client, sid):
    return client.get(f"/api/配网闸/{sid}/ssid真源").json()


def _proj(client, sid):
    return [p for p in client.get("/api/核读廊/ssid投影").json() if p["session_id"] == sid][0]


def _run_arm(client, device_id, policy):
    sid = _open(client, device_id, policy)["id"]

    rA = _issue(client, device_id, sid, "SSID-A")
    assert rA.status_code == 200, rA.text
    assert rA.json()["assignment"] == "首次下发"
    assert rA.json()["new_ssid"] == "SSID-A"

    s1 = _step(client, sid)
    assert s1["step_no"] == 1 and s1["ssid"] == "SSID-A"

    # 二次下发：回执必须同时带新旧 SSID。
    rB = _issue(client, device_id, sid, "SSID-B")
    assert rB.status_code == 200, rB.text
    rb = rB.json()
    assert rb["assignment"] == "二次下发"
    assert rb["old_ssid"] == "SSID-A"
    assert rb["new_ssid"] == "SSID-B"

    # 交错后继续步进：记录本步实际消费的 SSID。
    s2 = _step(client, sid)
    assert s2["step_no"] == 2

    truth = _truth(client, sid)
    proj = _proj(client, sid)
    return {"sid": sid, "rb": rb, "step2": s2, "truth": truth, "proj": proj}


def test_interleave_lock_first_arm(client):
    out = _run_arm(client, 1, OPEN)
    # 锁首次：后续步仍钉 A；latest 行是 B；分叉在投影里翻出。
    assert out["rb"]["consume_ssid"] == "SSID-A"
    assert out["step2"]["ssid"] == "SSID-A"
    assert out["truth"]["consume_ssid"] == "SSID-A"
    assert out["proj"]["latest_ssid"] == "SSID-B"
    assert out["proj"]["consume_ssid"] == "SSID-A"
    assert out["proj"]["diverged"] is True
    # 首次证仍有效。
    creds = {c["ssid"]: c for c in client.get("/api/凭证匣").json() if c["session_id"] == out["sid"]}
    assert creds["SSID-A"]["status"] == "有效"


def test_interleave_follow_latest_arm(client):
    out = _run_arm(client, 1, FOLLOW)
    # 跟随最新：后续步吃 B；首次证作废；投影不外显分叉。
    assert out["rb"]["consume_ssid"] == "SSID-B"
    assert out["step2"]["ssid"] == "SSID-B"
    assert out["truth"]["consume_ssid"] == "SSID-B"
    assert out["proj"]["latest_ssid"] == "SSID-B"
    assert out["proj"]["diverged"] is False
    creds = {c["ssid"]: c for c in client.get("/api/凭证匣").json() if c["session_id"] == out["sid"]}
    assert creds["SSID-A"]["status"] == "已作废"


def test_interleave_arms_are_opposite(client):
    """同一「握手中再下发新 SSID」场景下，两臂对后续 consumable SSID 必须相反。"""
    lock = _run_arm(client, 1, OPEN)
    follow = _run_arm(client, 2, FOLLOW)
    assert lock["step2"]["ssid"] == "SSID-A"
    assert follow["step2"]["ssid"] == "SSID-B"
    assert lock["step2"]["ssid"] != follow["step2"]["ssid"]
    # 两臂都能从握手轨与核读廊投影同屏分清。
    assert lock["proj"]["ssid_policy"] == "锁首次下发"
    assert follow["proj"]["ssid_policy"] == "跟随最新下发"
    assert [s["ssid"] for s in lock["proj"]["steps"]] == ["SSID-A", "SSID-A"]
    assert [s["ssid"] for s in follow["proj"]["steps"]] == ["SSID-A", "SSID-B"]
