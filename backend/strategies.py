# strategies.py
import pandas as pd
import numpy as np

def sma_signals(series: pd.Series, short=5, long=15):
    """Simple SMA crossover: BUY when short > long, SELL when short < long."""
    df = pd.DataFrame({'close': series})
    df['sma_short'] = df['close'].rolling(short).mean()
    df['sma_long'] = df['close'].rolling(long).mean()
    df['signal'] = 0
    df.loc[df['sma_short'] > df['sma_long'], 'signal'] = 1
    df.loc[df['sma_short'] < df['sma_long'], 'signal'] = -1
    return df[['close','sma_short','sma_long','signal']]

def rsi_signals(series: pd.Series, period=14, buy_thr=30, sell_thr=70):
    """
    RSI-based signals using crossings:
      - BUY when RSI crosses up through buy_thr (prev < buy_thr and cur >= buy_thr)
      - SELL when RSI crosses down through sell_thr (prev > sell_thr and cur <= sell_thr)
    Returns DataFrame with columns: close, rsi, signal (1 buy, -1 sell, 0 hold)
    """
    df = pd.DataFrame({'close': series})
    delta = df['close'].diff()
    up = delta.clip(lower=0).rolling(period).mean()
    down = -delta.clip(upper=0).rolling(period).mean()

    # compute RSI; avoid divide-by-zero by replacing zero down with NaN
    rsi = 100 - (100 / (1 + up / down.replace(0, np.nan)))
    df['rsi'] = rsi.fillna(50)

    # previous value to detect crossings
    df['rsi_prev'] = df['rsi'].shift(1).fillna(df['rsi'])

    df['signal'] = 0
    buy_mask = (df['rsi_prev'] < buy_thr) & (df['rsi'] >= buy_thr)
    sell_mask = (df['rsi_prev'] > sell_thr) & (df['rsi'] <= sell_thr)
    df.loc[buy_mask, 'signal'] = 1
    df.loc[sell_mask, 'signal'] = -1

    return df[['close', 'rsi', 'signal']]


def bollinger_signals(series: pd.Series, window=20, n_std=2):
    """Bollinger band mean-reversion: BUY when price < lower band, SELL when > upper band."""
    df = pd.DataFrame({'close': series})
    ma = df['close'].rolling(window).mean()
    std = df['close'].rolling(window).std()
    df['bb_up'] = ma + n_std * std
    df['bb_low'] = ma - n_std * std
    df['signal'] = 0
    df.loc[df['close'] < df['bb_low'], 'signal'] = 1
    df.loc[df['close'] > df['bb_up'], 'signal'] = -1
    return df[['close','bb_up','bb_low','signal']]

# -------------------------
# Simple backtester
# -------------------------
def backtest_from_signals(df_signals: pd.DataFrame, init_cash=100000, volume=1000):
    """
    df_signals must have columns: close, signal (1 buy, -1 sell, 0 hold).
    Trading logic:
      - on signal change from <=0 to 1 => BUY volume units at next open price (we use close here)
      - on signal change from >=0 to -1 => SELL volume units (close)
    Returns dict: trades list, pnl, equity series, metrics.
    """
    trades = []
    equity = []
    cash = init_cash
    position = 0.0  # number of units (not dollar exposure)
    last_price = None

    signals = df_signals['signal'].fillna(0).astype(int)
    closes = df_signals['close']

    for i in range(len(df_signals)-1):
        cur = signals.iat[i]
        nxt = signals.iat[i+1]  # act on next candle to avoid lookahead
        price = float(closes.iat[i+1])
        last_price = price

        # Buy signal
        if cur <= 0 and nxt == 1:
            # buy 'volume' units
            qty = volume
            cost = qty * price
            if cash >= cost:
                cash -= cost
                position += qty
                trades.append({"ts_index": i+1, "action": "BUY", "qty": qty, "price": price})
        # Sell signal
        elif cur >= 0 and nxt == -1:
            qty = min(position, volume)
            if qty > 0:
                proceeds = qty * price
                cash += proceeds
                position -= qty
                trades.append({"ts_index": i+1, "action": "SELL", "qty": qty, "price": price})

        # compute mark-to-market equity
        mv = position * (last_price if last_price is not None else closes.iat[i])
        equity.append({"ts_index": i, "cash": cash, "position": position, "mv": mv, "total": cash + mv})

    # final equity point
    if last_price is not None:
        equity.append({"ts_index": len(df_signals)-1, "cash": cash, "position": position, "mv": position*last_price, "total": cash + position*last_price})

    # metrics
    pnl = (cash + position * (last_price if last_price is not None else 0)) - init_cash
    wins = sum(1 for t in trades if t['action']=="SELL")  # crude
    trade_count = len(trades)
    return {
        "trades": trades,
        "equity": equity,
        "metrics": {"pnl": pnl, "trade_count": trade_count, "wins": wins}
    }
