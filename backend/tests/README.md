# 配网栓 · SSID 单一真源改造 · 测试说明

## 背景
同一配网会话可能被二次下发凭证（新 SSID）。本仓库用一个**单一真源**兜住：
每个会话开闸时快照一个互斥策略，握手每一步、凭证下发回执、读侧投影都从同一处取“本会话听哪张 SSID”。

- `锁首次下发`：会话钉住首次下发的有效凭证；二次下发**不得偷改**握手目标，旧证保持有效。
- `跟随最新下发`：握手跟随最新一张有效凭证；二次下发时旧证作废、目标切换。

开闸即快照，改 `配网规` 不追溯已开会话（防双 SSID 并行）。
二次下发中途失败 → 整个下单事务回滚到二次下发前，并从「核读廊/回退痕/配网闸」三处旁读出痕迹。
关闸/入网/失败/回退会后不可再下发（关闸后再下发=另题，独立夹具，不与握手中二次下发混账）。

## 运行
```bash
# 后端依赖（本机已有 venv 时跳过）
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt pytest httpx

cd backend
../.venv/bin/python -m pytest -q
```

## 用例对照（需求 → 文件）
| 需求 | 用例 |
| --- | --- |
| 二次下发与握手步进交错；两臂相反可核 | `tests/test_ssid_interleave.py` |
| 锁首次：最新行不得偷改握手目标 | `tests/test_lock_first_no_hijack.py` |
| 跟最新：首次证命运=作废 | `tests/test_follow_latest_first_cred.py` |
| 半截回滚目标还原（两臂）+ 脏态双旁读 | `tests/test_halfway_rollback.py` |
| 关闸后再下发另题、独立夹具 | `tests/test_reissue_after_close.py` |
| 并发半截不双 SSID 并行；SSID 单调 | `tests/test_concurrent_issue_step.py` |
| 配网规快照不漂移、回退痕、在线灯、完整入网 | `tests/test_side_reads_and_rules.py` |

可复核读侧接口：
- `GET /api/配网闸/{id}/ssid真源` — 策略、钉证、可消费凭证、逐步消费记录
- `GET /api/核读廊/ssid投影` — 每会话「握手目标 vs 凭证匣最新行」与 `diverged` 分叉标记
- `GET /api/配网闸` — 每行 `consume_ssid` / `consume_cred_id` / `half_issue`
