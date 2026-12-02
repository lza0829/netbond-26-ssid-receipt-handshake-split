from __future__ import annotations
from fastapi import APIRouter
from pydantic import BaseModel
from app.db import db
from app.services.common import row_dict
from app.services.ssid import SSID_POLICIES, normalize_policy

router = APIRouter(tags=["配网规"])


class RulesIn(BaseModel):
    window_sec: int | None = None
    contend: str | None = None
    rollback_default: str | None = None
    rotate_policy: str | None = None
    # 新开闸会话取用的默认 SSID 策略（两臂互斥，仅影响此后开闸，不追溯已开会话）。
    ssid_policy: str | None = None


@router.get("/配网规/ssid策略")
def list_ssid_policies():
    """两臂互斥的可选项：锁首次下发 / 跟随最新下发。"""
    return {
        "policies": list(SSID_POLICIES),
        "default": normalize_policy(None),
    }


@router.get("/配网规")
def get_rules():
    with db() as conn:
        return row_dict(conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone())


@router.post("/配网规")
def set_rules(body: RulesIn):
    with db() as conn:
        cur = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        window_sec = body.window_sec if body.window_sec is not None else cur["window_sec"]
        contend = body.contend or cur["contend"]
        rollback_default = body.rollback_default or cur["rollback_default"]
        rotate_policy = body.rotate_policy or cur["rotate_policy"]
        ssid_policy = normalize_policy(body.ssid_policy) if body.ssid_policy else normalize_policy(cur["ssid_policy"])
        conn.execute(
            "UPDATE join_rules SET window_sec=?, contend=?, rollback_default=?, rotate_policy=?, ssid_policy=? WHERE id=1",
            (window_sec, contend, rollback_default, rotate_policy, ssid_policy),
        )
        return row_dict(conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone())
