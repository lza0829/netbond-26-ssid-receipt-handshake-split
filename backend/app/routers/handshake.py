from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict
from app.services.ssid import consume_credential

router = APIRouter(tags=["握手轨"])


class StepIn(BaseModel):
    session_id: int
    ok: bool = True
    detail: str | None = None


@router.get("/握手轨")
def list_steps():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM handshake_steps ORDER BY id DESC").fetchall()]


@router.post("/握手轨/推进一步")
def advance(body: StepIn):
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["status"] not in ("开闸中", "握手中"):
            raise HTTPException(409, "会话不可握手")
        # 单一真源：本步实际消费的 SSID（锁首次/跟随最新由会话策略定），下单前先定后写。
        cred = consume_credential(conn, s)
        if cred is None:
            raise HTTPException(409, "本会话无可消费凭证，拒推进")
        from app.services.pair_split import compose_step_material
        step_name, step_secret = compose_step_material(conn, s, cred)
        cred = dict(cred)
        cred["ssid"] = step_name
        body = body.model_copy(update={"detail": f"名字{step_name}·口令{step_secret}"})
        n = conn.execute(
            "SELECT COALESCE(MAX(step_no),0)+1 AS n FROM handshake_steps WHERE session_id=?",
            (body.session_id,),
        ).fetchone()["n"]
        result = "通过" if body.ok else "失败"
        cur = conn.execute(
            "INSERT INTO handshake_steps(session_id, step_no, result, at, detail, ssid) VALUES (?,?,?,?,?,?)",
            (body.session_id, n, result, now_iso(), body.detail or "", cred["ssid"]),
        )
        if not body.ok:
            conn.execute(
                "UPDATE join_sessions SET status='握手失败', detail=? WHERE id=?",
                (f"第{n}步失败·{cred['ssid']}", body.session_id),
            )
        elif n >= 3:
            # complete join
            conn.execute(
                "UPDATE join_sessions SET status='已入网', closed_at=?, detail=? WHERE id=?",
                (now_iso(), f"握手满三步·{cred['ssid']}", body.session_id),
            )
            conn.execute(
                "UPDATE devices SET join_state='已入网' WHERE id=?",
                (s["device_id"],),
            )
            lamp = conn.execute(
                "SELECT id FROM online_lamps WHERE device_id=?", (s["device_id"],)
            ).fetchone()
            if lamp:
                conn.execute(
                    "UPDATE online_lamps SET lamp='亮', updated_at=? WHERE device_id=?",
                    (now_iso(), s["device_id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO online_lamps(device_id, lamp, updated_at) VALUES (?,?,?)",
                    (s["device_id"], "亮", now_iso()),
                )
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("在线", s["device_id"], f"亮·握手满步·{cred['ssid']}", now_iso()),
            )
        else:
            conn.execute(
                "UPDATE join_sessions SET status='握手中', detail=? WHERE id=?",
                (f"已至第{n}步·{cred['ssid']}", body.session_id),
            )
        return row_dict(conn.execute("SELECT * FROM handshake_steps WHERE id=?", (cur.lastrowid,)).fetchone())
