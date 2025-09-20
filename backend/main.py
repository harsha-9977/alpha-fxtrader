# backend/main.py
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import asyncio, random, json, datetime

from sqlmodel import Session, select, create_engine, SQLModel
from models import Client, Trade
from ml_service import MLService

# ---------------------------------------------------------------------
# FastAPI app setup
# ---------------------------------------------------------------------
app = FastAPI(title="AlphaFxTrader MVP - WebSocket Feeder")

# CORS (for React frontend later)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------
# FX price simulation
# ---------------------------------------------------------------------
PAIRS = ["EURUSD", "USDJPY", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF"]
current_rates = {p: round(1.0 + random.random(), 6) for p in PAIRS}


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for conn in list(self.active_connections):
            try:
                await conn.send_text(message)
            except Exception:
                self.disconnect(conn)


manager = ConnectionManager()


async def _price_feeder():
    """Background task: mutate rates and broadcast every 1s."""
    while True:
        for p in PAIRS:
            delta = random.uniform(-0.0007, 0.0007)
            current_rates[p] = round(max(0.0001, current_rates[p] * (1 + delta)), 6)
        payload = {"ts": datetime.datetime.utcnow().isoformat(), "rates": current_rates}
        await manager.broadcast(json.dumps(payload))
        await asyncio.sleep(1.0)


# ---------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------
engine = create_engine("sqlite:///./alpha_fx.db", echo=False)


@app.on_event("startup")
async def startup_event():
    # start price feeder
    asyncio.create_task(_price_feeder())
    # ensure DB tables exist
    SQLModel.metadata.create_all(engine)


# ---------------------------------------------------------------------
# REST Endpoints
# ---------------------------------------------------------------------
@app.get("/api/rates")
def get_rates():
    return {"timestamp": datetime.datetime.utcnow().isoformat(), "rates": current_rates}


@app.websocket("/ws/rates")
async def websocket_rates(ws: WebSocket):
    """Clients subscribe here to receive live ticks."""
    await manager.connect(ws)
    try:
        while True:
            await asyncio.sleep(10)
    except WebSocketDisconnect:
        manager.disconnect(ws)

import traceback
from fastapi.responses import JSONResponse

from fastapi.encoders import jsonable_encoder

@app.get("/api/clients")
def list_clients():
    with Session(engine) as s:
        clients = s.exec(select(Client)).all()
        return jsonable_encoder(clients)  # ✅ lets FastAPI auto-handle datetimes


@app.get("/api/clients/{client_id}")
def get_client(client_id: int):
    with Session(engine) as s:
        client = s.get(Client, client_id)
        if not client:
            return {"error": "Client not found"}
        trades = s.exec(select(Trade).where(Trade.client_id == client_id)).all()
        return {
            "client": jsonable_encoder(client),   # ✅ serialize safely
            "trades": jsonable_encoder(trades),   # ✅ serialize safely
        }



@app.post("/api/trades")
def place_trade(client_id: int, pair: str, action: str, amount: float):
    price = current_rates.get(pair)
    if price is None:
        return {"error": "Unknown pair"}
    with Session(engine) as s:
        trade = Trade(
            client_id=client_id,
            pair=pair,
            action=action.upper(),
            amount=amount,
            price=price,
        )
        s.add(trade)
        s.commit()
        s.refresh(trade)
        return {"status": "ok", "trade": trade.dict()}





# ---------------------------------------------------------------------
# ML Recommendation
# ---------------------------------------------------------------------
mlsvc = MLService()


@app.get("/api/recommendation")
def recommendation(pair: str, n_last: int = 50):
    # make fake closes around current price for demo
    base = current_rates.get(pair, 1.0)
    closes = [round(base * (1 + random.uniform(-0.002, 0.002)), 6) for _ in range(n_last)]
    return mlsvc.recommend(closes)


# ---------------------------------------------------------------------
# Backtest Endpoint
# ---------------------------------------------------------------------
from fastapi import Query
from strategies import sma_signals, rsi_signals, bollinger_signals, backtest_from_signals

@app.get("/api/backtest")
def run_backtest(strategy: str = Query("sma"), n: int = Query(200)):
    """
    Run quick backtest on last n closes of EURUSD (simulated).
    """
    import pandas as pd
    import random

    # generate fake close prices around current EURUSD
    base = current_rates.get("EURUSD", 1.2)
    closes = [base * (1 + random.uniform(-0.002, 0.002)) for _ in range(n)]
    s = pd.Series(closes)

    if strategy == "sma":
        signals = sma_signals(s)
    elif strategy == "rsi":
        signals = rsi_signals(s)
    elif strategy == "bollinger":
        signals = bollinger_signals(s)
    else:
        return {"error": "Unknown strategy"}

    result = backtest_from_signals(signals)
    return result
