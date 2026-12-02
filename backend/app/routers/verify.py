from __future__ import annotations
from fastapi import APIRouter
from app.db import db
from app.services.common import row_dict
from app.services.ssid import consume_credential, normalize_policy, ssid_source_label

router = APIRouter(tags=["核读廊"])


@router.get("/核读廊")
def list_proj():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM verify_proj ORDER BY id DESC LIMIT 80").fetchall()]


@router.get("/核读廊/ssid投影")
def ssid_projection():
    """本会话「握手听哪张 SSID」的读侧投影：单一真源实时计算，供与凭证匣/握手轨对拍。

    每行同时给出：会话策略、钉住首证、可消费凭证、凭证匣最新行、逐步消费记录，
    并在 `diverged` 标出「最新行 SSID ≠ 后续握手可消费 SSID」的分叉（锁首次臂预期为真）。
    """
    with db() as conn:
        from app.services.pair_split import project_pairs
        project_pairs(conn)
        sessions = conn.execute(
            "SELECT * FROM join_sessions ORDER BY id DESC"
        ).fetchall()
        out = []
        for s in sessions:
            cred = consume_credential(conn, s)
            latest = conn.execute(
                "SELECT * FROM credentials WHERE session_id=? ORDER BY id DESC LIMIT 1",
                (s["id"],),
            ).fetchone()
            steps = conn.execute(
                "SELECT step_no, result, ssid FROM handshake_steps WHERE session_id=? ORDER BY step_no",
                (s["id"],),
            ).fetchall()
            consume_ssid = cred["ssid"] if cred else None
            latest_ssid = latest["ssid"] if latest else None
            out.append(
                {
                    "session_id": s["id"],
                    "device_id": s["device_id"],
                    "status": s["status"],
                    "ssid_policy": normalize_policy(s["ssid_policy"]),
                    "ssid_pin_cred_id": s["ssid_pin_cred_id"],
                    "consume_cred_id": cred["id"] if cred else None,
                    "consume_ssid": consume_ssid,
                    "latest_cred_id": latest["id"] if latest else None,
                    "latest_ssid": latest_ssid,
                    "source": ssid_source_label(s, cred),
                    "diverged": (latest_ssid is not None and consume_ssid != latest_ssid),
                    "steps": [row_dict(r) for r in steps],
                }
            )
        return out


@router.get("/核读廊/摘要")
def summary():
    with db() as conn:
        devices = conn.execute("SELECT COUNT(*) AS c FROM devices WHERE join_state!='已撤'").fetchone()["c"]
        open_s = conn.execute(
            "SELECT COUNT(*) AS c FROM join_sessions WHERE status IN ('开闸中','握手中')"
        ).fetchone()["c"]
        valid_c = conn.execute("SELECT COUNT(*) AS c FROM credentials WHERE status='有效'").fetchone()["c"]
        lit = conn.execute("SELECT COUNT(*) AS c FROM online_lamps WHERE lamp='亮'").fetchone()["c"]
        return {
            "在册设备": devices,
            "开闸中会话": open_s,
            "有效凭证": valid_c,
            "在线灯亮": lit,
        }
