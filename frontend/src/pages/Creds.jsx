import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Creds() {
  const [rows, setRows] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState("");
  const [ssid, setSsid] = useState("home-edge");
  const [err, setErr] = useState("");
  const [receipt, setReceipt] = useState(null);
  const load = () => Promise.all([api("/凭证匣"), api("/配网闸")]).then(([c, s]) => { setRows(c); setSessions(s); if (!sessionId && s[0]) setSessionId(String(s[0].id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  const cur = sessions.find((s) => String(s.id) === String(sessionId));
  const issue = () => {
    setErr(""); setReceipt(null);
    api("/凭证匣/下发", { method: "POST", body: JSON.stringify({ device_id: cur.device_id, session_id: Number(sessionId), ssid }) })
      .then((r) => { setReceipt(r); return load(); })
      .catch((e) => setErr(String(e.message || e)));
  };
  return (
    <div className="panel">
      <h2>凭证匣</h2>
      <div className="row">
        <select value={sessionId} onChange={(e) => { setSessionId(e.target.value); setReceipt(null); }}>
          {sessions.map((s) => <option key={s.id} value={s.id}>会话{s.id} · 设备{s.device_id} · {s.status} · {s.ssid_policy}</option>)}
        </select>
        <input value={ssid} onChange={(e) => setSsid(e.target.value)} placeholder="SSID" />
        <button onClick={issue} disabled={!cur}>下发</button>
      </div>
      {cur && cur.half_issue && (
        <div className="err">本会话有「二次下发半截」痕迹（已回滚）；当前握手目标：{cur.consume_ssid ?? "（无）"}。详见核读廊 SSID 投影 / 回退痕。</div>
      )}
      {cur && (
        <p className="mono">
          本会话策略：{cur.ssid_policy} · 握手目标：<b>{cur.consume_ssid ?? "（尚无可消费凭证）"}</b>
          {cur.consume_cred_id ? `（凭证#${cur.consume_cred_id}）` : ""}
        </p>
      )}
      {receipt && (
        <div className="receipt mono">
          <div><span className="pill">{receipt.assignment}</span> · {receipt.ssid_policy}</div>
          <div>旧 SSID：{receipt.old_ssid ?? "（无）"}（{receipt.old_cred_id ? `凭证#${receipt.old_cred_id}` : "—"}）{receipt.old_cred_status ? ` · ${receipt.old_cred_status}` : ""}</div>
          <div>新 SSID：{receipt.new_ssid}（凭证#{receipt.new_cred_id}）</div>
          <div>下发后握手目标：<b>{receipt.consume_ssid ?? "（无）"}</b> · {receipt.source}</div>
        </div>
      )}
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>设备</th><th>会话</th><th>SSID</th><th>版本</th><th>状态</th><th>是否握手目标</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.device_id}</td>
              <td className="mono">{r.session_id ?? "-"}</td>
              <td>{r.ssid}</td>
              <td className="mono">v{r.token_ver}</td>
              <td><span className={"pill" + (r.status !== "有效" ? " bad" : "")}>{r.status}</span></td>
              <td>{cur && String(cur.consume_cred_id) === String(r.id) ? <span className="pill">握手目标</span> : <span className="mono">-</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
