# Architecture

```mermaid
flowchart LR
    E[Public exchange OHLCV] --> M[MarketDataService / CCXT]
    M --> D[(SQLite market.db)]
    D --> F[Closed candles and indicators]
    F --> X[XGBoost direct regressors]
    F --> C[Chronos-2 local forecast]
    X --> A[Time alignment and residual calibration]
    C --> A
    A --> P[H01-H24 / D01-D30 ensemble]
    P --> D
    P --> R[JSON audit report]
    D --> U[Qt bilingual dashboard]
    P --> U
```

- `app/market_data.py`: public exchange selection, history discovery, synchronization, provider persistence, daily/monthly aggregation. Logical dataset `market_auto` is retained for compatibility; this does not establish uniform exchange provenance.
- `app/database.py`: SQLite schema, migrations, candle upsert, forecast persistence and one-minute approximate outcome evaluation. In 0.3.5 an evaluation is deferred until the target minute closes and only uses its containing minute.
- `app/indicators.py`: technical feature engineering. Original indicator keys remain stable in reports.
- `app/predictor.py`: per-horizon direct regression, purged temporal validation, residual calibration, Chronos walk-forward metrics, time alignment, weighting and report data. The model receives completed candles. Stale source data is rejected rather than generating a potentially unbounded horizon grid.
- `app/model_manager.py`: pinned model acquisition and local loading, SHA-256/size check, CPU/CUDA selection.
- `app/report_manager.py`: v4 JSON report; legacy keys retained, English labels and review instructions added.
- `app/main_window.py`, `app/chart.py`, `app/styles.py`: seven Qt tabs, worker threads, indicators, forecast comparisons, history, DB stats, reports and logs.
- `app/i18n.py`, `app/translations.json`: locale strings, numeric formatting, persistent preference. Switch is applied at restart to keep worker messages and UI consistent. Historical logs and raw upstream exceptions may preserve their original language.
- `app/capture_screenshots.py`: isolated, deterministic, offline Qt capture. No live quote or generated forecasts are shown.

## Methodology caveats

XGBoost training excludes targets whose timestamps touch or cross validation features. Calibration residuals with targets crossing the coverage split are also excluded. This mitigates overlap, but adjacent horizons and residuals can remain correlated; it is not a fully independent prospective benchmark. Chronos metrics and final interval coverage still need independent verification. One-minute OHLCV interpolation is an approximation, not observed tick-level truth. The inherited storage architecture can mix providers. Transaction costs and execution are not modeled. These limitations must be considered before interpreting any forecast.
