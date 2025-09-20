// src/components/BacktestPanel.jsx
import React, { useState } from "react";
import axios from "axios";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer
} from "recharts";

const BACKEND = "http://127.0.0.1:8000";

function smallFmt(v) {
  if (v === null || v === undefined) return "—";
  return Number(v).toFixed(4);
}

export default function BacktestPanel({ baseApi }) {
  const api = baseApi || BACKEND;
  const [strategy, setStrategy] = useState("rsi");
  const [n, setN] = useState(200);
  const [running, setRunning] = useState(false);
  const [btResult, setBtResult] = useState(null);
  const [execStatus, setExecStatus] = useState(null); // {running:true, successes:.., fails: [...]}

    async function runBacktest() {
    setRunning(true);
    setBtResult(null);
    setExecStatus(null);
    try {
      const r = await axios.get(`${api}/api/backtest`, { params: { strategy, n } });
      console.log("BACKTEST RESPONSE:", r);         // <--- inspect full response object
      // Save raw response body for debugging
      setBtResult(r.data ?? null);

      if (!r.data || !Array.isArray(r.data.trades) || r.data.trades.length === 0) {
        // show debug info inline so you can see what's returned
        alert("Backtest returned no trades — check console & raw response below.");
      }
    } catch (e) {
      console.error("backtest failed", e);
      alert("Backtest request failed; check backend logs and browser console.");
    } finally {
      setRunning(false);
    }
  }

  async function executeTradesToBackend() {
    if (!btResult || !btResult.trades || btResult.trades.length === 0) {
      alert("No trades to execute from backtest.");
      return;
    }
    setExecStatus({ running: true, successes: 0, fails: [] });
    const trades = btResult.trades;
    // Post each trade to /api/trades using client_id=1
    for (let i = 0; i < trades.length; i++) {
      const t = trades[i];
      try {
        // map fields: trade object may have qty or amount; ensure amount param is numeric not units
        const amount = t.qty ?? t.amount ?? 1000;
        // construct pair/action exactly as backend expects
        const params = new URLSearchParams({
          client_id: 1,
          pair: t.pair ?? "EURUSD",
          action: t.action ?? "BUY",
          amount: amount
        });
        const url = `${api}/api/trades?${params.toString()}`;
        // POST with empty body (endpoint takes query params)
        const res = await axios.post(url);
        setExecStatus(s => ({ ...s, successes: (s.successes ?? 0) + 1 }));
      } catch (err) {
        console.error("exec trade failed", t, err);
        setExecStatus(s => ({ ...s, fails: [...(s.fails || []), { trade: t, e: (err.message || err).toString() }] }));
      }
    }
    setExecStatus(s => ({ ...s, running: false }));
    // trigger UI-level refresh by reloading client trades (the parent App fetches trades from /api/clients/1 using its Refresh button)
    // We'll also fetch client trades here and optionally send them to window so user can refresh manually.
    try {
      await axios.get(`${api}/api/clients/1`);
    } catch (_) { /* ignore */ }
    alert("Execute complete. Check Recent Trades (Client 1) and server logs.");
  }

  // chart helpers
  const equity = btResult?.equity ?? [];
  const equitySeries = equity.map(e => ({ name: e.ts_index, cash: e.cash, total: e.total }));

  return (
    <div style={{ border: "1px solid #eee", padding: 18, borderRadius: 8, background: "#fff" }}>
      <h2 style={{ marginTop: 0 }}>Backtest</h2>

      <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 12 }}>
        <label>Strategy:&nbsp;
          <select value={strategy} onChange={e => setStrategy(e.target.value)}>
            <option value="sma">SMA</option>
            <option value="rsi">RSI</option>
            <option value="bollinger">Bollinger</option>
          </select>
        </label>

        <label>n:&nbsp;
          <input style={{ width: 80 }} value={n} onChange={e => setN(Number(e.target.value))} />
        </label>

        <button onClick={runBacktest} disabled={running}>
          {running ? "Running…" : "Run Backtest"}
        </button>

        <div style={{ marginLeft: 12 }}>
          <button onClick={executeTradesToBackend} disabled={!btResult || execStatus?.running}>
            {execStatus?.running ? `Executing… (${execStatus.successes ?? 0})` : "Execute Trades"}
          </button>
        </div>
      </div>

      <div style={{ display: "flex", gap: 18, alignItems: "flex-start" }}>
        <div style={{ width: 320 }}>
          <h4>Equity Curve</h4>
          <div style={{ width: 320, height: 200 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={equitySeries}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" interval="preserveEnd" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="cash" stroke="#2f80ed" dot={false} name="Cash" />
                <Line type="monotone" dataKey="total" stroke="#2ecc71" dot={false} name="Total" />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div style={{ marginTop: 6 }}>
            <small>PnL: <b>{btResult?.metrics?.pnl ? btResult.metrics.pnl.toFixed(4) : "0.0000"}</b> — Trades: <b>{btResult?.metrics?.trade_count ?? 0}</b> — Wins: <b>{btResult?.metrics?.wins ?? 0}</b></small>
          </div>
        </div>

        <div style={{ flex: 1 }}>
          <h4>Trades</h4>
          <div style={{ border: "1px solid #f0f0f0", padding: 8, borderRadius: 6, minHeight: 180 }}>
            {(!btResult || !btResult.trades || btResult.trades.length === 0) ? (
              <div style={{ color: "#666" }}>No trades</div>
            ) : (
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid #eee" }}>
                    <th style={{ width: 36 }}>idx</th>
                    <th>action</th>
                    <th>qty</th>
                    <th>price</th>
                  </tr>
                </thead>
                <tbody>
                  {btResult.trades.map((t, idx) => (
                    <tr key={idx} style={{ borderBottom: "1px solid #fafafa" }}>
                      <td>{t.ts_index ?? idx}</td>
                      <td>{t.action}</td>
                      <td>{t.qty ?? t.amount ?? 1000}</td>
                      <td>{smallFmt(t.price)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div style={{ marginTop: 8 }}>
            <button onClick={() => { setBtResult(null); setExecStatus(null); }}>Clear</button>
          </div>

          {execStatus && (
            <div style={{ marginTop: 8, fontSize: 13 }}>
              <div>Executed: {execStatus.successes ?? 0}</div>
              <div>Failed: {execStatus.fails?.length ?? 0}</div>
              {execStatus.fails?.length > 0 && (
                <details style={{ marginTop: 6 }}>
                  <summary style={{ cursor: "pointer" }}>Show failures</summary>
                  <ul>
                    {execStatus.fails.map((f, i) => <li key={i}><b>{f.trade?.pair}</b> {f.trade?.action} — {f.e}</li>)}
                  </ul>
                </details>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
