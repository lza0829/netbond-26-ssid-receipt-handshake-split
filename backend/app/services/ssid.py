from __future__ import annotations

SSID_POLICIES = ("锁首次下发", "跟随最新下发")
DEFAULT_SSID_POLICY = "锁首次下发"


def normalize_policy(policy: str | None) -> str:
    return policy if policy in SSID_POLICIES else DEFAULT_SSID_POLICY


def consume_credential(conn, session) -> dict | None:
    """本会话握手实际消费的凭证；本会话唯一「可消费 SSID」真源。

    两臂互斥：
      - 锁首次下发：钉住首次下发的有效凭证（即使凭证匣已出现更新行）。
      - 跟随最新下发：取本会话最新一张有效凭证。

    返回 None 表示本会话当前没有可消费的有效凭证（握手目标须为空，不得臆造）。
    """
    policy = normalize_policy(session["ssid_policy"])
    row = None
    if policy == "锁首次下发":
        pin = session["ssid_pin_cred_id"]
        if pin is not None:
            row = conn.execute(
                "SELECT * FROM credentials WHERE id=? AND session_id=? AND status='有效'",
                (pin, session["id"]),
            ).fetchone()
        if row is None:
            row = conn.execute(
                "SELECT * FROM credentials WHERE session_id=? AND status='有效' ORDER BY id ASC LIMIT 1",
                (session["id"],),
            ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM credentials WHERE session_id=? AND status='有效' ORDER BY id DESC LIMIT 1",
            (session["id"],),
        ).fetchone()
    return dict(row) if row else None


def consume_ssid(conn, session) -> str | None:
    cred = consume_credential(conn, session)
    return cred["ssid"] if cred else None


def ssid_source_label(session, cred: dict | None) -> str:
    policy = normalize_policy(session["ssid_policy"])
    if cred is None:
        return f"{policy}·无可消费凭证"
    if policy == "锁首次下发":
        return f"{policy}·钉首证#{cred['id']}·{cred['ssid']}"
    return f"{policy}·随最新#{cred['id']}·{cred['ssid']}"
