import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Handshake() {
  const [rows, setRows] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState("");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/握手轨"), api("/配网闸")]).then(([h, s]) => { setRows(h); setSessions(s); if (!sessionId && s[0]) setSessionId(String(s[0].id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  const cur = sessions.find((s) => String(s.id) === String(sessionId));
  const step = (ok) => api("/握手轨/推进一步", { method: "POST", body: JSON.stringify({ session_id: Number(sessionId), ok, detail: ok ? undefined : "人为失败" }) }).then(load).catch((e) => setErr(String(e.message || e)));
  return (
    <div className="panel">
      <h2>握手轨</h2>
      <div className="row">
        <select value={sessionId} onChange={(e) => setSessionId(e.target.value)}>
          {sessions.map((s) => <option key={s.id} value={s.id}>会话{s.id} · {s.status} · {s.ssid_policy}</option>)}
        </select>
        <button onClick={() => step(true)}>推进一步</button>
        <button className="warn" onClick={() => step(false)}>故意失败</button>
      </div>
      {cur && (
        <p className="mono">
          本会话策略：<b>{cur.ssid_policy}</b> · 下一步将消费的 SSID：<b>{cur.consume_ssid ?? "（无可消费凭证）"}</b>
          {cur.consume_cred_id ? `（凭证#${cur.consume_cred_id}）` : ""}
        </p>
      )}
      {cur && cur.half_issue && (
        <div className="err">本会话有「二次下发半截」痕迹（已回滚）；续步目标：{cur.consume_ssid ?? "（无）"}。</div>
      )}
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>会话</th><th>步号</th><th>结果</th><th>消费SSID</th><th>时间</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.session_id}</td>
              <td className="mono">{r.step_no}</td>
              <td><span className={"pill" + (r.result === "失败" ? " bad" : "")}>{r.result}</span></td>
              <td className="mono">{r.ssid || "-"}</td>
              <td className="mono">{r.at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
