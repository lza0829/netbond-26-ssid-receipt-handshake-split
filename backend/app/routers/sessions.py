from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict
from app.services.ssid import consume_credential, normalize_policy, ssid_source_label

router = APIRouter(tags=["配网闸"])


class OpenIn(BaseModel):
    device_id: int
    window_sec: int | None = None
    # 开闸时快照；缺省取配网规 ssid_policy。会话期间不随配网规漂移（单一真源）。
    ssid_policy: str | None = None


def _enrich(conn, row) -> dict:
    d = row_dict(row)
    cred = consume_credential(conn, row)
    d["consume_ssid"] = cred["ssid"] if cred else None
    d["consume_cred_id"] = cred["id"] if cred else None
    d["ssid_policy"] = normalize_policy(d.get("ssid_policy"))
    # 脏半截态：本会话有过二次下发半截（已回滚）痕迹，供配网闸旁读翻出。
    d["half_issue"] = (
        conn.execute(
            "SELECT 1 FROM rollback_marks WHERE session_id=? AND kind='二次下发半截' LIMIT 1",
            (row["id"],),
        ).fetchone()
        is not None
    )
    return d


@router.get("/配网闸")
def list_sessions():
    with db() as conn:
        rows = conn.execute("SELECT * FROM join_sessions ORDER BY id DESC").fetchall()
        return [_enrich(conn, r) for r in rows]


@router.get("/配网闸/{session_id}/ssid真源")
def ssid_truth(session_id: int):
    """本会话握手听哪张 SSID：策略、钉住凭证、可消费凭证与逐步消费记录，一处复核。"""
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        cred = consume_credential(conn, s)
        steps = conn.execute(
            "SELECT * FROM handshake_steps WHERE session_id=? ORDER BY step_no", (session_id,)
        ).fetchall()
        return {
            "session_id": session_id,
            "status": s["status"],
            "ssid_policy": normalize_policy(s["ssid_policy"]),
            "ssid_pin_cred_id": s["ssid_pin_cred_id"],
            "consume_cred_id": cred["id"] if cred else None,
            "consume_ssid": cred["ssid"] if cred else None,
            "source": ssid_source_label(s, cred),
            "steps": [row_dict(r) for r in steps],
        }


@router.post("/配网闸/开闸")
def open_session(body: OpenIn):
    with db() as conn:
        d = conn.execute("SELECT * FROM devices WHERE id=?", (body.device_id,)).fetchone()
        if not d:
            raise HTTPException(404, "设备不存在")
        if d["join_state"] == "已撤":
            raise HTTPException(409, "已撤设备不可开闸")
        rules = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        contend = rules["contend"] if rules else "互斥拒开"
        existing = conn.execute(
            "SELECT id FROM join_sessions WHERE device_id=? AND status IN ('开闸中','握手中')",
            (body.device_id,),
        ).fetchone()
        if existing and contend == "互斥拒开":
            raise HTTPException(409, "已有开闸会话，互斥拒开")
        win = body.window_sec or (rules["window_sec"] if rules else 120)
        # 单一真源：开闸即快照策略，此后会话内不再看配网规。
        policy = normalize_policy(body.ssid_policy or (rules["ssid_policy"] if rules else None))
        cur = conn.execute(
            "INSERT INTO join_sessions(device_id, status, window_sec, opened_at, detail, ssid_policy) VALUES (?,?,?,?,?,?)",
            (body.device_id, "开闸中", win, now_iso(), f"配网窗已开·{policy}", policy),
        )
        sid = cur.lastrowid
        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("会话", sid, f"开闸中·窗{win}s·{policy}", now_iso()),
        )
        return _enrich(conn, conn.execute("SELECT * FROM join_sessions WHERE id=?", (sid,)).fetchone())


@router.post("/配网闸/{session_id}/关闸")
def close_session(session_id: int):
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["status"] in ("已关闸", "已回退"):
            raise HTTPException(409, "会话已收口")
        conn.execute(
            "UPDATE join_sessions SET status='已关闸', closed_at=? WHERE id=?",
            (now_iso(), session_id),
        )
        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("会话", session_id, "已关闸·握手目标冻结", now_iso()),
        )
        return _enrich(conn, conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone())
