# verify_backend.py — quick end-to-end backend checks
import requests, websocket, time, json, sys, joblib
from pprint import pprint

BASE = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000/ws/rates"

def ok(name, details=""):
    print(f"[OK] {name} {details}")

def err(name, details=""):
    print(f"[ERR] {name} {details}")

def check_rest(path, expect_json=True, method="get", params=None):
    url = BASE + path
    try:
        r = requests.request(method, url, params=params, timeout=8)
        if r.status_code != 200:
            err(path, f"status={r.status_code}")
            return None
        if expect_json:
            try:
                j = r.json()
                ok(path, f"json_len={len(str(j))}")
                return j
            except Exception as e:
                err(path, f"json_parse_err: {e}")
                return None
        else:
            ok(path, f"status={r.status_code}")
            return r.text
    except Exception as e:
        err(path, f"request_err: {e}")
        return None

def check_ws():
    try:
        ws = websocket.create_connection(WS, timeout=5)
        # receive one message (wait a little)
        msg = ws.recv()
        data = json.loads(msg)
        ok("ws/rates", f"received_ts={data.get('ts')}")
        ws.close()
    except Exception as e:
        err("ws/rates", str(e))

def check_model_file():
    try:
        d = joblib.load("models/trading_model.joblib")
        if 'model' in d and 'scaler' in d:
            ok("models/trading_model.joblib", "model+scaler present")
        else:
            err("models/trading_model.joblib", f"keys={list(d.keys())}")
    except Exception as e:
        err("models/trading_model.joblib", str(e))

if __name__ == '__main__':
    print("=== AlphaFxTrader Backend Verification ===\n")
    print("1) REST /api/clients")
    clients = check_rest("/api/clients")
    print("\n2) REST /api/rates")
    rates = check_rest("/api/rates")
    print("\n3) Place sample trade (POST)")
    trade = check_rest("/api/trades", method="post", params={"client_id":1,"pair":"EURUSD","action":"BUY","amount":1000})
    print("\n4) Client detail /api/clients/1")
    client1 = check_rest("/api/clients/1")
    print("\n5) Recommendation")
    rec = check_rest("/api/recommendation", params={"pair":"EURUSD"})
    print("\n6) WebSocket tick (one message)")
    check_ws()
    print("\n7) Model file check")
    check_model_file()
    print("\n=== done ===")
