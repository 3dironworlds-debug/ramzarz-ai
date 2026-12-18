# Ramzarz AI — Multi-Horizon Cryptocurrency Forecasting Lab

![Ramzarz AI — research edition](assets/social-preview.png)

**A bilingual desktop research application for inspecting cryptocurrency time-series forecasts, model disagreement and historical error.**

[فارسی](README_FA.md) · [Architecture](docs/ARCHITECTURE.md) · [Verification](docs/VALIDATION.md) · [Application screenshots](assets/SCREENSHOTS.md)

**Version 0.3.6 | Python / PySide6 | XGBoost + Amazon Chronos-2 | Research preview**

## Application screenshots

![English dashboard — actual Windows interface](assets/dashboard-en.png)

*English dashboard in the real application, using synthetic OHLCV; no model forecasts or live prices.*

[Persian dashboard (RTL)](assets/dashboard-fa.png) · [Bilingual screenshot gallery](assets/SCREENSHOTS.md)

## About the creator and AI-assisted development

**Iron Crow — Unity game developer & AI-assisted project engineer.**

My primary specialization is game development in Unity. I engineered this project: its concept, functional requirements, workflows, roadmap and overall direction are mine. Coding and implementation were carried out with the assistance of OpenAI's GPT models (ChatGPT), under my direction. All projects in my GitHub portfolio are AI-assisted creations. I use this collaboration to explore practical software outside my core specialization and to make the resulting tools available for independent review and improvement.

- **Project engineering, design direction and requirements:** Iron Crow (`3dironworlds-debug`).
- **Coding and implementation assistance:** OpenAI GPT / ChatGPT.
- **Forecasting engines:** XGBoost and Amazon Chronos-2; GPT is credited for development assistance, not represented as the market prediction engine.

## What it does

- 25 configured cryptocurrency pairs, public OHLCV via CCXT, and local SQLite storage.
- Automatic provider selection from Binance, OKX, Bybit, KuCoin and Gate.io (subject to service availability and applicable terms).
- 24 hourly and 30 daily forecast horizons, anchored to the analysis time.
- Direct XGBoost regressors for individual grid horizons; a probabilistic Chronos-2 curve with historical covariates; per-horizon ensemble weighting.
- Empirical signed-residual intervals, temporal validation, Chronos walk-forward evaluation, and a heuristic confidence score.
- Closed-candle filtering, interval calibration/coverage diagnostics, SQLite forecast history, technical indicators, candlestick chart and JSON audit export.
- Persian RTL and English LTR interfaces; local language preference persists without changing stored data or model parameters.
- Local CPU/GPU inference; model download is required once for Chronos-2. Live synchronization requires network access. No exchange order placement, wallet or automatic trading functionality.

## Windows quick start

1. Install Python 3.11 (recommended) or 3.12, with Python available on PATH.
2. Run `START.bat` to create a virtual environment, install dependencies (including PyTorch), then launch the app. Both dependency files pin PySide6 6.8.3 for Windows compatibility. The original installer attempts CUDA 11.8 PyTorch and falls back to CPU when that installation fails. Check drivers and platform compatibility separately.
3. First model setup downloads the pinned Chronos-2 snapshot (approximately 478 MB of weights). The code verifies the expected size and SHA-256. This download was not tested in the release environment.
4. Choose an asset, synchronize its history, and run analysis. If history is stale, refresh first. Actual required history can exceed 500 candles due to feature warm-up and validation needs.
5. Select **English** or **فارسی** in the sidebar, then close and reopen the program to apply the layout direction and language.
6. Later, use `RUN_ONLY.bat`. To override language for one run: `.venv\Scripts\python.exe -m app.main --language en` (or `fa`).

### Screenshots without heavy AI downloads

`CAPTURE_SCREENSHOTS.bat` uses an installed Python environment containing the UI dependencies. Alternatively, install `requirements-ui.txt` in a dedicated environment and run `python -m app.capture_screenshots`. The tool renders the **actual application window** in both languages using separate temporary SQLite databases containing deterministic synthetic candles. It performs no market sync, model download or fabricated forecast. It saves two PNGs and updates the [gallery](assets/SCREENSHOTS.md). The screenshot preview is labeled synthetic, not live market data.

## Research limitations and safety

This software is for research and education, not financial advice or an execution system. A confidence score is not a probability of profit; the P10–P90 interval is an empirical estimate, not a guaranteed 80% coverage interval. No independent live-market benchmark, profitability claim, regulatory certification or full Chronos-2/GPU run was established for this release. Market data from different providers may be combined under the inherited logical dataset; provider-specific differences, missing data, market regime changes, correlated forecast errors, transaction costs and the approximate within-minute evaluation method all affect interpretation. No source or model should be considered reliable merely because it is included here.

## Verification

```bash
python -m unittest discover -s tests -v
python -m app.verify_alignment
python -m app.verify_calibration
```

The maintainer reported all 14 review tests passing on Windows, including the reduced CPU XGBoost fit. A Qt DLL import failure was resolved for screenshot capture by pinning PySide6 6.8.3; both actual Windows preview screenshots are included. The full Chronos-2/CUDA and live-market workloads have not been verified. GitHub Actions checks the pinned XGBoost core and Windows Qt capture separately; new release CI results are pending until the workflow runs. See [verification details](docs/VALIDATION.md).

## Data and contributions

Runtime data, logs, downloaded weights, reports and environments are excluded from version control. Do not commit credentials, private reports or third-party datasets. Issues and pull requests with reproducible cases, data provenance, test results and documentation are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

Released under the [MIT License](LICENSE). Third-party models, libraries and market data retain their own applicable terms; they are not relicensed by this project.
