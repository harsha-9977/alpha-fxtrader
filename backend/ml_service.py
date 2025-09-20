import joblib, os, numpy as np, pandas as pd

MODEL_PATH = "models/trading_model.joblib"

class MLService:
    def __init__(self):
        self.model = None
        self.scaler = None
        self.ready = False
        if os.path.exists(MODEL_PATH):
            d = joblib.load(MODEL_PATH)
            self.model = d.get("model")
            self.scaler = d.get("scaler")
            self.ready = True

    def features_from_series(self, closes: list):
        # closes: recent close prices list (most recent last)
        s = pd.Series(closes)
        df = pd.DataFrame({'close': s})
        # reuse same feature logic as training
        delta = df['close'].diff().fillna(0)
        up = delta.clip(lower=0).rolling(14).mean()
        down = -delta.clip(upper=0).rolling(14).mean()
        rsi = 100 - (100 / (1 + up / (down.replace(0,1))))
        X = []
        ret1 = df['close'].pct_change(1).fillna(0).iloc[-1]
        ret3 = df['close'].pct_change(3).fillna(0).iloc[-1]
        sma5 = df['close'].rolling(5).mean().iloc[-1]
        sma15 = df['close'].rolling(15).mean().iloc[-1]
        bb_width = (df['close'].rolling(20).std().iloc[-1] if len(df)>=20 else 0) / df['close'].iloc[-1]
        rsi_val = rsi.fillna(50).iloc[-1]
        X = [ret1, ret3, sma5, sma15, bb_width, rsi_val]
        return X

    def recommend(self, closes: list):
        if not self.ready:
            return {"rec": "HOLD", "reason": "model_not_loaded"}
        X = self.features_from_series(closes)
        Xs = self.scaler.transform([X])
        pred = self.model.predict(Xs)[0]
        proba = None
        try:
            proba = max(self.model.predict_proba(Xs)[0])
        except Exception:
            proba = None
        mapping = {1: "BUY", 0: "HOLD", -1: "SELL"}
        return {"rec": mapping.get(pred, "HOLD"), "score": float(proba) if proba is not None else None}
