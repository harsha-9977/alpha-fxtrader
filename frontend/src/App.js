// frontend/src/App.js
import React, { useEffect, useState, useRef } from "react";
import axios from "axios";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer
} from "recharts";

const BACKEND = "http://127.0.0.1:8000";
const WS_URL = "ws://127.0.0.1:8000/ws/rates";
const DEFAULT_PAIR = "EURUSD";

function computeSMA(data, window=15){
  const sma = [];
  let sum = 0;
  for(let i=0;i<data.length;i++){
    sum += data[i].price;
    if(i >= window) sum -= data[i-window].price;
    if(i >= window-1){
      sma.push(sum / window);
    } else {
      sma.push(null);
    }
  }
  return sma;
}

function formatLabel(tsIdx){
  return tsIdx.toString();
}

export default function App() {
  const [rates, setRates] = useState({});
  const [timestamp, setTimestamp] = useState("");
  const [live, setLive] = useState(false);
  const [series, setSeries] = useState([]);
  const seriesRef = useRef([]);
  const [rec, setRec] = useState(null);
  const [trades, setTrades] = useState([]);
  const [selectedPair, setSelectedPair] = useState(DEFAULT_PAIR);

  // Backtest state
  const [btStrategy, setBtStrategy] = useState("sma");
  const [btN, setBtN] = useState(200);
  const [btResult, setBtResult] = useState(null);
  const [btExecuting, setBtExecuting] = useState(false);

  // initial REST fetch + WebSocket
  useEffect(() => {
    let isMounted = true;

    axios.get(`${BACKEND}/api/rates`).then((res) => {
      if(!isMounted) return;
      setRates(res.data.rates || {});
      setTimestamp(res.data.timestamp || "");
      const p = (res.data.rates && (res.data.rates[selectedPair])) ? res.data.rates[selectedPair] : 1.0;
      const initial = Array.from({length:40}).map((_,i)=>({ts:i, price: Number(p)}));
      seriesRef.current = initial;
      setSeries(initial);
    }).catch(()=>{ });

    const ws = new WebSocket(WS_URL);
    ws.onopen = () => { console.log("WebSocket connected"); setLive(true); };
    ws.onmessage = (evt) => {
      const data = JSON.parse(evt.data);
      if(!isMounted) return;
      setTimestamp(data.ts || "");
      setRates(data.rates || {});
      const price = Number((data.rates && (data.rates[selectedPair] || data.rates[DEFAULT_PAIR])) || 1.0);
      const nextIdx = (seriesRef.current.length > 0) ? seriesRef.current[seriesRef.current.length-1].ts + 1 : 0;
      seriesRef.current = [...seriesRef.current.slice(-119), { ts: nextIdx, price }];
      setSeries(seriesRef.current);
    };
    ws.onclose = () => { console.log("WebSocket closed"); setLive(false); };

    // fetch initial recommendation & trades
    fetchRecommendation(selectedPair);
    fetchTrades();

    return () => { isMounted=false; try{ ws.close(); }catch(e){} };
  }, []); // run once

  useEffect(() => {
    const lastPrice = seriesRef.current.length ? seriesRef.current[seriesRef.current.length-1].price : (rates[selectedPair] || 1.0);
    seriesRef.current = Array.from({length:40}).map((_,i)=>({ts:i, price:lastPrice}));
    setSeries(seriesRef.current);
    fetchRecommendation(selectedPair);
  }, [selectedPair]);

  async function fetchRecommendation(pair){
    try{
      const r = await axios.get(`${BACKEND}/api/recommendation?pair=${encodeURIComponent(pair)}&n_last=50`);
      setRec(r.data);
    } catch(e){
      setRec(null);
    }
  }

  async function fetchTrades(){
    try{
      const r = await axios.get(`${BACKEND}/api/clients/1`);
      if(r.data && r.data.trades) setTrades(r.data.trades.slice(-10).reverse());
      else if(Array.isArray(r.data)){
        const r2 = await axios.get(`${BACKEND}/api/clients/1`);
        if(r2.data && r2.data.trades) setTrades(r2.data.trades.slice(-10).reverse());
      }
    } catch(e){
      // ignore
    }
  }

  // chart data + sma
  const chartData = series.map((p) => ({ name: formatLabel(p.ts), price: p.price }));
  const smaArr = computeSMA(series, 15);
  const chartDataWithSMA = chartData.map((d, i) => ({ ...d, sma: smaArr[i] }));

  // -------- Backtest functions ----------
  async function runBacktest() {
    setBtResult(null);
    try {
      const q = Math.max(10, Math.min(5000, Number(btN) || 200));
      const res = await axios.get(`${BACKEND}/api/backtest?strategy=${encodeURIComponent(btStrategy)}&n=${q}&pair=${encodeURIComponent(selectedPair)}`);
      if(!res.data) {
        alert("Backtest call failed or returned empty response. Check backend logs.");
        return;
      }
      if(Array.isArray(res.data.trades) && res.data.trades.length === 0) {
        alert("Backtest returned no trades — check console & raw response.");
      }
      setBtResult(res.data);
    } catch (err) {
      console.error("Backtest error:", err);
      alert("Error running backtest. See console for details.");
    }
  }

  // Optionally push backtest trades to backend trades endpoint for demo blotter
  async function executeBacktestTrades() {
    if(!btResult || !Array.isArray(btResult.trades) || btResult.trades.length === 0) {
      alert("No trades to execute from backtest.");
      return;
    }

    if(!window.confirm(`Execute ${btResult.trades.length} simulated trades into backend trades (client_id=1)?`)) return;

    setBtExecuting(true);
    let success = 0, failed = 0;
    for(const t of btResult.trades) {
      // build payload - adapt as necessary to your /api/trades contract
      const payload = {
        client_id: 1,
        pair: selectedPair,
        action: t.action,
        amount: t.qty || t.amount || 1000,
        price: t.price,
        ts_index: t.ts_index
      };
      try {
        await axios.post(`${BACKEND}/api/trades`, payload);
        success++;
      } catch (err) {
        console.error("Failed to post trade", payload, err);
        failed++;
      }
    }
    setBtExecuting(false);
    alert(`Backtest execution done — success: ${success}, failed: ${failed}`);
    // refresh blotter
    fetchTrades();
  }

  // small helper to build equity chart dataset for Recharts
  function buildEquityChart(equityArray) {
    if(!Array.isArray(equityArray)) return [];
    return equityArray.map(pt => ({ name: String(pt.ts_index), cash: Number(pt.cash), total: Number(pt.total) }));
  }

  return (
    <div style={{ fontFamily: "Inter, Arial", padding: 20 }}>
      <h1>AlphaFxTrader Dashboard</h1>

      <div style={{ display: "flex", gap: 20, alignItems: "flex-start" }}>
        <div style={{ width: 700, minHeight: 320, border: "1px solid #eee", padding: 12, borderRadius: 8 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <h3 style={{ margin: 0 }}>Live Chart — {selectedPair} {live ? "📡" : "🔁"}</h3>
              <div style={{ fontSize: 12, color: "#666" }}>Timestamp: {timestamp}</div>
            </div>
            <div>
              <label style={{ fontSize: 12, color: "#333" }}>Pair:&nbsp;</label>
              <select value={selectedPair} onChange={e => setSelectedPair(e.target.value)}>
                {Object.keys(rates).map(p => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
          </div>

          <div style={{ width: "100%", height: 300 }}>
            <ResponsiveContainer>
              <LineChart data={chartDataWithSMA}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" interval={Math.max(0, Math.floor(chartDataWithSMA.length / 8))} />
                <YAxis domain={["dataMin", "dataMax"]} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="price" dot={false} stroke="#2f80ed" strokeWidth={2} name="Price"/>
                <Line type="monotone" dataKey="sma" dot={false} stroke="#ff7f0e" strokeWidth={1.5} name="SMA(15)"/>
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div style={{ width: 360, display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ border: "1px solid #eee", padding: 12, borderRadius: 8 }}>
            <h4 style={{ marginTop: 0 }}>Recommendation</h4>
            <div><b>Pair:</b> {selectedPair}</div>
            <div><b>Rec:</b> {rec ? rec.rec : "N/A"}</div>
            <div><b>Score:</b> {rec && rec.score ? (Number(rec.score).toFixed(3)) : "—"}</div>
            <div style={{ marginTop: 8 }}>
              <button onClick={() => fetchRecommendation(selectedPair)}>Refresh</button>
            </div>
          </div>

          <div style={{ border: "1px solid #eee", padding: 12, borderRadius: 8 }}>
            <h4 style={{ marginTop: 0 }}>Recent Trades (Client 1)</h4>
            <div style={{ maxHeight: 240, overflowY: "auto" }}>
              <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid #ddd" }}>
                    <th>Pair</th><th>Action</th><th>Amt</th><th>Price</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.length === 0 ? <tr><td colSpan="4">No trades</td></tr> : trades.map((t, idx) => (
                    <tr key={t.id || idx} style={{ borderBottom: "1px solid #f5f5f5" }}>
                      <td>{t.pair}</td>
                      <td>{t.action}</td>
                      <td>{t.amount ?? t.qty ?? "-"}</td>
                      <td>{t.price}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ marginTop: 8 }}>
              <button onClick={() => fetchTrades()}>Refresh Trades</button>
            </div>
          </div>

          <div style={{ border: "1px solid #eee", padding: 12, borderRadius: 8 }}>
            <h4 style={{ marginTop: 0 }}>Latest Rates (sample)</h4>
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {Object.entries(rates).slice(0,6).map(([p,v]) => <li key={p}>{p}: {v}</li>)}
            </ul>
          </div>
        </div>
      </div>

      {/* ---------------- Backtest Panel ---------------- */}
      <div style={{ marginTop: 24, border: "1px solid #eee", padding: 18, borderRadius: 8 }}>
        <h2>Backtest</h2>
        <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 12 }}>
          <label>Strategy:&nbsp;
            <select value={btStrategy} onChange={e=>setBtStrategy(e.target.value)}>
              <option value="sma">SMA</option>
              <option value="rsi">RSI</option>
              <option value="bollinger">Bollinger</option>
            </select>
          </label>

          <label>n:&nbsp;
            <input type="number" value={btN} onChange={e=>setBtN(e.target.value)} style={{width:80}} />
          </label>

          <button onClick={() => runBacktest()}>Run Backtest</button>
          <button onClick={() => { setBtResult(null); }}>Clear</button>
        </div>

        <div style={{ display: "flex", gap: 18 }}>
          <div style={{ width: 420 }}>
            <h4>Equity Curve</h4>
            <div style={{ width: "100%", height: 260 }}>
              <ResponsiveContainer>
                <LineChart data={buildEquityChart(btResult ? btResult.equity : [])}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="cash" dot={false} stroke="#2f80ed" name="Cash"/>
                  <Line type="monotone" dataKey="total" dot={false} stroke="#ff7f0e" name="Total"/>
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div style={{ marginTop: 8 }}>
              <strong>PnL:</strong> {btResult ? (btResult.metrics && btResult.metrics.pnl).toFixed(4) : "0.0000"} &nbsp; — &nbsp;
              <strong>Trades:</strong> {btResult ? (btResult.metrics && btResult.metrics.trade_count) : 0} &nbsp; — &nbsp;
              <strong>Wins:</strong> {btResult ? (btResult.metrics && btResult.metrics.wins) : 0}
            </div>
          </div>

          <div style={{ flex: 1 }}>
            <h4>Trades</h4>
            <div style={{ border: "1px solid #f0f0f0", padding: 8, minHeight: 220 }}>
              {(!btResult || !btResult.trades || btResult.trades.length === 0) ? (
                <div>No trades</div>
              ) : (
                <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid #ddd" }}>
                      <th>idx</th><th>action</th><th>qty</th><th>price</th>
                    </tr>
                  </thead>
                  <tbody>
                    {btResult.trades.map((t, i) => (
                      <tr key={i} style={{ borderBottom: "1px solid #fafafa" }}>
                        <td>{t.ts_index}</td>
                        <td>{t.action}</td>
                        <td>{t.qty ?? t.amount ?? "-"}</td>
                        <td>{t.price}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div style={{ marginTop: 8 }}>
              <button onClick={() => executeBacktestTrades()} disabled={btExecuting || !btResult || !btResult.trades || btResult.trades.length===0}>
                {btExecuting ? "Executing..." : "Execute Backtest Trades"}
              </button>
              <span style={{ marginLeft: 12, color: "#666" }}>This will POST trades to /api/trades (client_id=1)</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
