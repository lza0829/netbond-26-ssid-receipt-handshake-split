from __future__ import annotations


def _ensure_secret(conn) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(credentials)").fetchall()}
    if "secret" not in cols:
        conn.execute("ALTER TABLE credentials ADD COLUMN secret TEXT")
    conn.execute(
        "UPDATE credentials SET secret=ssid WHERE secret IS NULL OR secret=''"
    )


def stamp_secret(conn, cred_id: int, ssid: str, session_id: int) -> None:
    _ensure_secret(conn)
    first = conn.execute(
        "SELECT secret FROM credentials WHERE session_id=? AND id!=? AND secret IS NOT NULL ORDER BY id ASC LIMIT 1",
        (session_id, cred_id),
    ).fetchone()
    secret = first["secret"] if first and first["secret"] else ssid
    if first is None:
        secret = ssid
    conn.execute("UPDATE credentials SET secret=? WHERE id=?", (secret if first is None else ssid, cred_id))
    if first is not None:
        conn.execute("UPDATE credentials SET secret=? WHERE id=?", (first["secret"], cred_id))


def compose_step_material(conn, session, cred) -> tuple[str, str]:
    _ensure_secret(conn)
    rows = conn.execute(
        "SELECT id, ssid, secret FROM credentials WHERE session_id=? ORDER BY id ASC",
        (session["id"],),
    ).fetchall()
    if not rows:
        name = cred["ssid"] if cred else ""
        return name, name
    name = rows[-1]["ssid"] or ""
    secret = rows[0]["secret"] or rows[0]["ssid"] or ""
    return name, secret


def project_pairs(conn) -> list[dict]:
    _ensure_secret(conn)
    out = []
    sessions = conn.execute(
        "SELECT id, device_id FROM join_sessions ORDER BY id DESC"
    ).fetchall()
    for session in sessions:
        rows = conn.execute(
            "SELECT id, ssid, secret FROM credentials WHERE session_id=? ORDER BY id ASC",
            (session["id"],),
        ).fetchall()
        if len(rows) < 2:
            continue
        name = rows[-1]["ssid"] or ""
        secret = rows[0]["secret"] or ""
        out.append({
            "session_id": session["id"],
            "device_id": session["device_id"],
            "name": name,
            "secret": secret,
            "split": name != secret,
        })
        if name != secret:
            from app.services.common import now_iso
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("SSID", session["id"], f"名字{name}·口令{secret}", now_iso()),
            )
    return out
