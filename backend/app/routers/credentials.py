from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict
from app.services.ssid import consume_credential, normalize_policy, ssid_source_label

router = APIRouter(tags=["凭证匣"])


class IssueIn(BaseModel):
    device_id: int
    session_id: int
    ssid: str = "home-edge"
    # 仅测试/演练用：模拟下发到中途失败，验证半截回滚。生产调用不应传。
    fail_midway: bool = False


class _MidwayFail(Exception):
    """内部信号：让主事务回滚后，再独立落一条失败痕迹。"""


def _record_fail_mark(session_id: int, detail: str) -> None:
    """独立的旁读痕迹：回退已发生后再落，失败也不影响主流程。

    同时写入回退痕与核读廊投影，使半截脏态能从两处旁读翻出。
    """
    try:
        with db() as conn:
            mark = conn.execute(
                "INSERT INTO rollback_marks(session_id, kind, at, note) VALUES (?,?,?,?)",
                (session_id, "二次下发半截", now_iso(), detail),
            ).lastrowid
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("回退", mark, f"二次下发半截·已回滚·{detail}", now_iso()),
            )
    except Exception:
        pass


def _issue_tx(body: IssueIn) -> dict:
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["device_id"] != body.device_id:
            raise HTTPException(400, "会话与设备不匹配")
        if s["status"] in ("已关闸", "已回退", "已入网", "握手失败"):
            # 关闸后再下发SSID：另题，拒下发且不改动任何握手目标。
            raise HTTPException(409, "会话已收口，拒下发（关闸后再下发须重开闸）")
        if s["status"] not in ("开闸中", "握手中"):
            raise HTTPException(409, "会话未开闸，拒下发")

        policy = normalize_policy(s["ssid_policy"])
        before = consume_credential(conn, s)
        before_ssid = before["ssid"] if before else None
        before_cred_id = before["id"] if before else None
        steps_done = conn.execute(
            "SELECT COUNT(*) AS c FROM handshake_steps WHERE session_id=?", (body.session_id,)
        ).fetchone()["c"]
        assignment = "二次下发" if before_cred_id is not None else "首次下发"

        ver = (
            conn.execute(
                "SELECT COALESCE(MAX(token_ver),0)+1 AS v FROM credentials WHERE device_id=?",
                (body.device_id,),
            ).fetchone()["v"]
        )
        cid = conn.execute(
            "INSERT INTO credentials(device_id, session_id, ssid, token_ver, status, issued_at) VALUES (?,?,?,?,?,?)",
            (body.device_id, body.session_id, body.ssid, ver, "有效", now_iso()),
        ).lastrowid
        from app.services.pair_split import stamp_secret
        stamp_secret(conn, cid, body.ssid, body.session_id)

        old_cred_status = None
        if policy == "跟随最新下发":
            # 旧的有效凭证作废，握手目标随最新下发切换。
            if before_cred_id is not None:
                conn.execute(
                    "UPDATE credentials SET status='已作废', revoked_at=? WHERE session_id=? AND status='有效' AND id!=?",
                    (now_iso(), body.session_id, cid),
                )
                old_cred_status = "已作废"
        else:  # 锁首次下发
            # 首次下发才钉；二次下发不得偷改握手目标，旧证保持有效。
            if s["ssid_pin_cred_id"] is None:
                # 老库会话可能尚未物化钉证：钉住「此前已可消费的那张」即首证；
                # 仅当此前确无凭证（本次才是首次下发）时，才钉本次新证。
                pin_to = before_cred_id if before_cred_id is not None else cid
                conn.execute(
                    "UPDATE join_sessions SET ssid_pin_cred_id=? WHERE id=?", (pin_to, body.session_id)
                )
            old_cred_status = "保持有效" if before_cred_id is not None else None

        conn.execute(
            "UPDATE join_sessions SET status='握手中', detail=? WHERE id=?",
            (f"凭证已下发·{policy}", body.session_id),
        )

        # 单一真源：下发后立即复核可消费 SSID。
        s2 = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        after = consume_credential(conn, s2)
        after_ssid = after["ssid"] if after else None
        after_cred_id = after["id"] if after else None

        if body.fail_midway:
            # 模拟下发到中途失败：抛异常让本事务回滚到二次下发前。
            raise _MidwayFail(f"二次下发半截失败·此前目标 {before_ssid}·拟下发 {body.ssid}")

        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            (
                "凭证",
                cid,
                f"{assignment}·{policy}·{body.ssid}·目标{after_ssid}·v{ver}",
                now_iso(),
            ),
        )
        receipt = row_dict(conn.execute("SELECT * FROM credentials WHERE id=?", (cid,)).fetchone())
        return {
            **receipt,
            "assignment": assignment,
            "ssid_policy": policy,
            "old_ssid": before_ssid,
            "new_ssid": body.ssid,
            "old_cred_id": before_cred_id,
            "new_cred_id": cid,
            "old_cred_status": old_cred_status,
            "consume_ssid": after_ssid,
            "consume_cred_id": after_cred_id,
            "source": ssid_source_label(s2, after),
            "steps_done": steps_done,
        }


@router.get("/凭证匣")
def list_creds():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM credentials ORDER BY id DESC").fetchall()]


@router.post("/凭证匣/下发")
def issue_cred(body: IssueIn):
    """同一会话可多次下发；本会话「握手消费哪张 SSID」始终单一真源。"""
    try:
        return _issue_tx(body)
    except _MidwayFail as e:
        # 主事务已回滚到二次下发前；再落一条旁读痕迹供复核，然后如实报错。
        _record_fail_mark(body.session_id, str(e))
        raise HTTPException(500, f"{e}（已回滚，握手目标还原）") from e
