from __future__ import annotations
import os
import sys
import tempfile
from pathlib import Path

# 让 `app` 可导入（backend 目录），并在导入 app 前钉死测试库路径。
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
_TMP = tempfile.mkdtemp(prefix="netbond-test-")
os.environ["NETBOND_DB"] = str(Path(_TMP) / "test.db")

import pytest  # noqa: E402

_TABLES = [
    "credentials",
    "handshake_steps",
    "rollback_marks",
    "online_lamps",
    "rotate_jobs",
    "verify_proj",
    "join_sessions",
    "devices",
    "join_rules",
]


@pytest.fixture()
def client():
    """每个用例一套干净的种子库，柱间不串味。"""
    from app.db import db, init_schema
    from app.seed import seed_if_empty

    with db() as conn:
        init_schema(conn)
        for t in _TABLES:
            conn.execute(f"DELETE FROM {t}")
    seed_if_empty()

    from app.main import app

    from fastapi.testclient import TestClient

    return TestClient(app)
