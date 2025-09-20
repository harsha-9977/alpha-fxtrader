# train_ml.py
"""
Robust trainer for AlphaFxTrader
- normalizes column names
- cleans numeric columns (removes % and commas)
- builds features from 'close'
- trains SVM or MLP and saves joblib model + scaler

Usage:
    python -u train_ml.py svm
    python -u train_ml.py mlp 20000   # optional: sample first N rows for quick training
"""
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.svm import SVC
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report
import joblib, os, sys, time, re, warnings

DATA_CSV = "fx_history.csv"  # path (backend root)

# helper to coerce messy numeric strings to float
def to_float_safe(x):
    if pd.isna(x):
        return np.nan
    try:
        s = str(x).strip()
        # remove % sign and remember if percent
        is_pct = False
        if s.endswith('%'):
            is_pct = True
            s = s[:-1]
        # remove commas and any stray spaces
        s = s.replace(',', '').strip()
        # empty -> NaN
        if s == "":
            return np.nan
        val = float(s)
        if is_pct:
            # convert percent to fractional (e.g., 67% -> 0.67)
            return val / 100.0
        return val
    except Exception:
        # fallback: try regex to extract first number
        m = re.search(r"[-+]?\d*\.\d+|\d+", str(x))
        if m:
            try:
                return float(m.group(0))
            except:
                return np.nan
        return np.nan

def make_features(df):
    """Build features from clean df['close']"""
    X = pd.DataFrame(index=df.index)
    X['ret1'] = df['close'].pct_change(1).fillna(0)
    X['ret3'] = df['close'].pct_change(3).fillna(0)
    # use bfill for early rows
    X['sma5'] = df['close'].rolling(5).mean().fillna(method='bfill')
    X['sma15'] = df['close'].rolling(15).mean().fillna(method='bfill')
    X['bb_width'] = (df['close'].rolling(20).std().fillna(0)) / df['close']
    delta = df['close'].diff().fillna(0)
    up = delta.clip(lower=0).rolling(14).mean()
    down = -delta.clip(upper=0).rolling(14).mean()
    rsi = 100 - (100 / (1 + up / (down.replace(0, 1))))
    X['rsi'] = rsi.fillna(50)
    return X

def make_labels(df, thr=0.0005):
    """Label: 1 buy, -1 sell, 0 hold for next-step return threshold"""
    future = df['close'].shift(-1)
    ret = (future - df['close']) / df['close']
    labels = ret.apply(lambda x: 1 if x > thr else (-1 if x < -thr else 0))
    return labels

def load_and_clean(path):
    print(f"[INFO] Loading CSV: {path}")
    df = pd.read_csv(path, low_memory=False)
    print(f"[INFO] Raw shape: {df.shape}")
    # normalize column names
    df.columns = [c.lower().strip() for c in df.columns]
    print("[INFO] Columns after normalization (sample):", df.columns.tolist()[:15])
    # key column must be 'close'
    if 'close' not in df.columns:
        raise RuntimeError("CSV missing 'close' column after normalization.")
    # list of columns we'll try to coerce to numeric if present
    numeric_candidates = [
        'close','open','high','low','volume_ticks','current price','return','logreturn',
        'sma10','sma50','ema20','atr14','rsi14','bband_upper','bband_lower','volatility20'
    ]
    # coerce columns that exist
    for col in numeric_candidates:
        if col in df.columns:
            print(f"[INFO] Cleaning numeric column: {col}")
            df[col] = df[col].apply(to_float_safe)
    # Ensure close has no NaNs (forward/backfill)
    if df['close'].isna().any():
        print("[WARN] NaNs found in close — filling forward then backfill")
        # use ffills/bfills compatibly
        df['close'] = df['close'].ffill().bfill()
    # for any other numeric-like columns fill NaN with forward fill (where applicable)
    for col in df.columns:
        if pd.api.types.is_float_dtype(df[col]) or pd.api.types.is_integer_dtype(df[col]):
            if df[col].isna().any():
                df[col] = df[col].ffill().bfill().fillna(0)
    print("[INFO] Clean complete. Sample:")
    print(df[['close']].head(5))
    return df

def main(model_type='svm', sample_rows=None):
    print("=== AlphaFxTrader ML Training (robust) ===")
    if not os.path.exists(DATA_CSV):
        print("[WARN] CSV not found, synthesizing small dataset.")
        df = pd.DataFrame({'close': np.cumsum(np.random.normal(scale=0.001, size=5000)) + 1.1})
    else:
        df = load_and_clean(DATA_CSV)
        if sample_rows:
            print(f"[INFO] Sampling first {sample_rows} rows for quick training")
            df = df.head(sample_rows)

    # Build features + labels
    print("[INFO] Building features & labels")
    X = make_features(df)
    y = make_labels(df)
    # drop rows where label is NaN (end of series)
    mask = ~y.isna()
    X, y = X.loc[mask], y.loc[mask]
    print(f"[INFO] Features shape: {X.shape}, Labels shape: {y.shape}")
    print("[INFO] Label distribution (before cleanup):\n", y.value_counts())

    # If any label class has <2 samples, drop it (to allow stratify)
    value_counts = y.value_counts()
    tiny_classes = value_counts[value_counts < 2].index.tolist()
    if tiny_classes:
        print(f"[WARN] Dropping tiny classes (count<2): {tiny_classes}")
        mask2 = ~y.isin(tiny_classes)
        X, y = X.loc[mask2], y.loc[mask2]
        print("[INFO] After dropping tiny classes, label distribution:\n", y.value_counts())

    # If there is still a '0' label but extremely rare, we can drop class 0 explicitly
    if 0 in y.unique():
        # check counts
        c0 = (y == 0).sum()
        if c0 < 2:
            print(f"[WARN] Dropping class 0 (only {c0} samples)")
            mask3 = y != 0
            X, y = X.loc[mask3], y.loc[mask3]
            print("[INFO] After dropping class 0, label distribution:\n", y.value_counts())

    # final sanity: ensure at least 2 classes remain
    classes_remaining = y.nunique()
    if classes_remaining < 2:
        raise RuntimeError("[ERROR] Not enough classes to train after cleanup. Need at least 2 classes.")

    # scale
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    print("[INFO] Scaling complete")

    # stratify if possible
    stratify_arg = y if y.nunique() > 1 else None
    # but ensure each class has at least 2 samples for the stratify to work
    class_counts = y.value_counts()
    if class_counts.min() < 2:
        print("[WARN] Some classes have <2 samples; falling back to non-stratified split")
        stratify_arg = None

    # train/test
    try:
        X_train, X_test, y_train, y_test = train_test_split(
            Xs, y, test_size=0.2, random_state=42, stratify=stratify_arg
        )
    except ValueError as e:
        print("[WARN] Stratified split failed:", e)
        print("[WARN] Falling back to non-stratified split")
        X_train, X_test, y_train, y_test = train_test_split(
            Xs, y, test_size=0.2, random_state=42, stratify=None
        )

    print(f"[INFO] Train size: {len(y_train)}, Test size: {len(y_test)}")
    print("[INFO] Final training label distribution (train):\n", pd.Series(y_train).value_counts())

    # choose model
    if model_type == 'svm':
        print("[INFO] Using SVM (may be slower).")
        model = SVC(probability=True, class_weight='balanced')
    else:
        print("[INFO] Using MLP (neural net).")
        # increase verbose? MLP verbose can be noisy; keep silent but will show timing
        model = MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=500)

    # train
    t0 = time.time()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        model.fit(X_train, y_train)
    t1 = time.time()
    print(f"[INFO] Training finished in {t1 - t0:.2f}s")

    # eval
    preds = model.predict(X_test)
    print("\n=== Classification Report ===")
    print(classification_report(y_test, preds))

    # save
    os.makedirs("models", exist_ok=True)
    outpath = "models/trading_model.joblib"
    joblib.dump({"model": model, "scaler": scaler}, outpath)
    print(f"[INFO] Saved model -> {outpath}")

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else 'svm'
    # optional third arg to sample rows quick: python train_ml.py svm 20000
    sample = int(sys.argv[2]) if len(sys.argv) > 2 else None
    main(mode, sample)
