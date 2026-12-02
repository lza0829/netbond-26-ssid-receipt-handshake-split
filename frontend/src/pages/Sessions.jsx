import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Sessions() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [rules, setRules] = useState(null);
  const [deviceId, setDeviceId] = useState("");
  const [policy, setPolicy] = useState("");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/配网闸"), api("/待入网册"), api("/配网规")]).then(([s, d, r]) => {
    setRows(s); setDevices(d); setRules(r);
    if (!policy) setPolicy(r.ssid_policy);
    if (!deviceId && d[0]) setDeviceId(String(d[0].id));
  }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="panel">
      <h2>配网闸</h2>
      <div className="row">
        <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)}>
          {devices.map((d) => <option key={d.id} value={d.id}>{d.id} · {d.name}</option>)}
        </select>
        <select value={policy} onChange={(e) => setPolicy(e.target.value)} title="本会话 SSID 真源策略（开闸即快照）">
          {["锁首次下发", "跟随最新下发"].map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
        <button onClick={() => api("/配网闸/开闸", { method: "POST", body: JSON.stringify({ device_id: Number(deviceId), ssid_policy: policy }) }).then(load).catch((e) => setErr(String(e.message || e)))}>开闸</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>会话</th><th>设备</th><th>状态</th><th>SSID策略</th><th>握手目标SSID</th><th>窗秒</th><th>开闸时</th><th></th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.device_id}</td>
              <td><span className={"pill" + (r.status.includes("失败") || r.status.includes("回退") ? " bad" : "")}>{r.status}</span>{r.half_issue && <span className="pill bad"> 半截已回滚</span>}</td>
              <td className="mono">{r.ssid_policy}</td>
              <td><b>{r.consume_ssid ?? "-"}</b>{r.consume_cred_id ? <span className="mono"> #{r.consume_cred_id}</span> : null}</td>
              <td className="mono">{r.window_sec}</td>
              <td className="mono">{r.opened_at}</td>
              <td><button className="ghost" onClick={() => api(`/配网闸/${r.id}/关闸`, { method: "POST" }).then(load).catch((e) => setErr(String(e.message || e)))}>关闸</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
