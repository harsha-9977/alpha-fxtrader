# Alpha FXTrader

A full-stack foreign-exchange trading prototype combining simulated price streams, a client trade blotter, machine-learning recommendations and strategy backtesting.

Built with **Python, FastAPI, React, SQLite and scikit-learn**. This is a portfolio MVP: the running application generates prices locally and does not connect to a broker or execute real trades.

## What the project demonstrates

- A FastAPI backend delivering six simulated currency pairs through REST and WebSockets.
- A React interface with Recharts for market visualisation and a backtest panel.
- Client and trade persistence using SQLModel and SQLite.
- Python data cleaning, technical-indicator feature engineering and classification.
- Saved model/scaler loading for BUY, HOLD and SELL recommendations.
- SMA, RSI and Bollinger-band strategy implementations with an illustrative backtester.

## Reviewer guide

| Area | Entry point | What to inspect |
| --- | --- | --- |
| API and price streaming | [backend/main.py](backend/main.py) | Routes, simulated ticks, database integration |
| Model training | [backend/train_ml.py](backend/train_ml.py) | Cleaning, features, labels, SVM/MLP training |
| Model inference | [backend/ml_service.py](backend/ml_service.py) | Loading artifacts and transforming recent closes |
| Trading strategies | [backend/strategies.py](backend/strategies.py) | Signals and equity calculations |
| Frontend | [frontend/src/App.js](frontend/src/App.js) | Market UI and API integration |

## How it works

The backend updates simulated rates every second and broadcasts them through `/ws/rates`. REST routes expose rates, clients and recorded trades. The recommendation endpoint constructs a simulated sequence of recent closes and passes its features through a saved classifier. The backtest endpoint generates a separate simulated price series and applies the selected strategy.

### Machine-learning workflow

`train_ml.py` reads `backend/fx_history.csv`, normalises column names and converts numeric strings, including percentages and comma-separated values. If the CSV is unavailable, it generates a synthetic close-price series.

| Feature | Meaning |
| --- | --- |
| `ret1`, `ret3` | One-step and three-step percentage changes |
| `sma5`, `sma15` | Rolling mean prices |
| `bb_width` | Rolling standard deviation divided by price |
| `rsi` | RSI-style momentum feature |

Next-step returns are converted into BUY (`1`), HOLD (`0`) and SELL (`-1`) labels using a configurable threshold in the training function. The script supports a balanced SVM or an MLP with hidden layers `(64, 32)`, prints a classification report and saves the model and scaler together.

## Run locally

Use a recent Python 3 version, Node.js and npm. Run backend commands from `backend/`: artifact and database paths are relative to that directory.

```bash
git clone https://github.com/harsha-9977/alpha-fxtrader.git
cd alpha-fxtrader/backend
python -m venv .venv
```

Activate the environment:

```bash
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1
```

```bash
python -m pip install -r requirements.txt
python train_ml.py mlp
uvicorn main:app --reload --port 8000
```

Alternatively, train the SVM with `python train_ml.py svm`. Both modes write `models/trading_model.joblib`; retraining replaces that artifact. The application can start without it, but recommendations return HOLD with `model_not_loaded`.

In another terminal:

```bash
cd alpha-fxtrader/frontend
npm install
npm start
```

Open the frontend at `http://localhost:3000` and API documentation at `http://localhost:8000/docs`. Use the client seed script, `python seed.py`, from `backend/` if you need demo client records; inspect it before running against an existing database.

## API reference

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/rates` | Current simulated rates |
| WebSocket | `/ws/rates` | Price updates |
| GET | `/api/clients` | Client list |
| GET | `/api/clients/{client_id}` | Client and trades |
| POST | `/api/trades` | Record a demo trade using query parameters |
| GET | `/api/recommendation?pair=EURUSD&n_last=50` | Classifier recommendation |
| GET | `/api/backtest?strategy=sma&n=200` | Simulated strategy backtest |

Backtest strategies are `sma`, `rsi` and `bollinger`. Results include trades, equity and basic metrics.

## Evaluation and current limitations

The trainer prints precision, recall and F1 through `classification_report`. No independently reproduced performance or profitability figures are claimed here.

- The current trainer scales before its random train/test split and backfills early rolling features. Chronological validation and a scaler fitted only on training data are needed before interpreting financial predictive performance.
- The final row has no future return, but the current label function assigns it HOLD rather than excluding it.
- The backtester uses a signal and close price from the same next row. Execution timing should be revised before using it to assess a trading strategy.
- Transaction costs, spreads and slippage are not modelled. The `wins` field counts sell trades rather than profitable trades.
- Trade input validation, authentication and risk limits need further work before any production use.
- Dependencies are not pinned, so model serialization compatibility may vary across environments.

## Next improvements

Add chronological or walk-forward evaluation, train-only preprocessing, reproducible dataset metadata and model metrics. Then strengthen trade validation, introduce realistic execution costs and add API integration tests.

## Author

[Harsha A P](https://github.com/harsha-9977)
