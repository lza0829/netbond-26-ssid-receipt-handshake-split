"""二次下发与握手步进「并发半截」：目标不得出现双 SSID 并行/撕裂。

做法：并发地推进一步与二次下发，事后校验：
  - 每条步骤消费者记录的 SSID 单调（锁首次全程 A；跟最新 A…A→B…B，不回摆）；
  - 任一时刻本会话只有一个可消费凭证（无并行双目标）；
  - 终态真源与投影一致。
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor


def _open(client, device_id, policy):
    return client.post("/api/配网闸/开闸", json={"device_id": device_id, "ssid_policy": policy}).json()["id"]


def _steps(client, sid):
    rows = [r for r in client.get("/api/握手轨").json() if r["session_id"] == sid]
    return [r["ssid"] for r in sorted(rows, key=lambda r: (r["step_no"], r["id"]))]


def _valid_creds(client, sid):
    return [c for c in client.get("/api/凭证匣").json() if c["session_id"] == sid and c["status"] == "有效"]


def test_concurrent_advance_and_reissue_lock_first(client):
    sid = _open(client, 1, "锁首次下发")
    client.post("/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-A"})

    def do_step(_):
        return client.post("/api/握手轨/推进一步", json={"session_id": sid}).status_code

    def do_reissue():
        return client.post(
            "/api/凭证匣/下发", json={"device_id": 1, "session_id": sid, "ssid": "SSID-B"}
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(do_step, i) for i in range(3)] + [ex.submit(do_reissue)]
        for f in futs:
            assert f.result() in (200, 409, 500)

    # 锁首次：无论并发怎么交叠，所有已记录步骤都只消费 A（不同目标不并行）。
    ssids = set(_steps(client, sid))
    assert ssids == {"SSID-A"}
    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    assert truth["consume_ssid"] == "SSID-A"


def test_concurrent_advance_and_reissue_follow_latest(client):
    sid = _open(client, 2, "跟随最新下发")
    client.post("/api/凭证匣/下发", json={"device_id": 2, "session_id": sid, "ssid": "SSID-A"})

    def do_step(_):
        return client.post("/api/握手轨/推进一步", json={"session_id": sid}).status_code

    def do_reissue():
        return client.post(
            "/api/凭证匣/下发", json={"device_id": 2, "session_id": sid, "ssid": "SSID-B"}
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(do_step, i) for i in range(3)] + [ex.submit(do_reissue)]
        for f in futs:
            assert f.result() in (200, 409, 500)

    ssids = _steps(client, sid)
    # 单调：一旦出现 B 就不再回摆到 A（无撕裂的目标）。
    seen_b = False
    for s in ssids:
        if s == "SSID-B":
            seen_b = True
        else:
            assert not seen_b, f"目标回摆: {ssids}"
    # 任一时刻至多一个有效凭证（无并行双目标）。
    assert len(_valid_creds(client, sid)) <= 1
    truth = client.get(f"/api/配网闸/{sid}/ssid真源").json()
    proj = [p for p in client.get("/api/核读廊/ssid投影").json() if p["session_id"] == sid][0]
    assert truth["consume_ssid"] == proj["consume_ssid"]
