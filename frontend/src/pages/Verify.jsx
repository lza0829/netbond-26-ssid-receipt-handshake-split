import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Verify() {
  const [rows, setRows] = useState([]);
  const [sum, setSum] = useState(null);
  const [proj, setProj] = useState([]);
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/核读廊"), api("/核读廊/摘要"), api("/核读廊/ssid投影")]).then(([r, s, p]) => { setRows(r); setSum(s); setProj(p); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="panel">
      <h2>核读廊</h2>
      {sum && (
        <div className="stats">
          {Object.entries(sum).map(([k, v]) => (
            <div className="stat" key={k}><span>{k}</span><b>{v}</b></div>
          ))}
        </div>
      )}
      <h3>SSID 投影 · 本会话握手听哪张</h3>
      <table>
        <thead><tr><th>会话</th><th>状态</th><th>策略</th><th>握手目标</th><th>凭证匣最新行</th><th>分叉</th><th>逐步消费</th><th>真源</th></tr></thead>
        <tbody>
          {proj.map((p) => (
            <tr key={p.session_id}>
              <td className="mono">{p.session_id}</td>
              <td><span className="pill">{p.status}</span></td>
              <td className="mono">{p.ssid_policy}</td>
              <td><b>{p.consume_ssid ?? "-"}</b>{p.consume_cred_id ? <span className="mono"> #{p.consume_cred_id}</span> : null}</td>
              <td className="mono">{p.latest_ssid ?? "-"}{p.latest_cred_id ? ` #${p.latest_cred_id}` : ""}</td>
              <td>{p.diverged ? <span className="pill bad">最新≠目标</span> : <span className="pill">一致</span>}</td>
              <td className="mono">{p.steps.length ? p.steps.map((s) => `第${s.step_no}步:${s.ssid ?? "-"}`).join(" → ") : "-"}</td>
              <td className="mono">{p.source}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>投影流水</h3>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>种类</th><th>引用</th><th>投影</th><th>时间</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td>{r.kind}</td>
              <td className="mono">{r.ref_id}</td>
              <td>{r.projection}</td>
              <td className="mono">{r.at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
