# Validation report — 0.3.5

## Executed during packaging

- Python compilation: app and tests passed.
- Core unit/integration checks: **10 passed**, covering locale preference/formatting, horizon labels, stable indicator keys, synthetic database isolation, purged temporal split, interpolation, evaluation after a minute closes, bilingual JSON metadata, and a small actual CPU XGBoost fit.
- Original `verify_alignment`: five configuration/schema checks passed on a new SQLite database.
- Original `verify_calibration`: closed-candle filter and residual quantile assertions passed on synthetic data. These are sanity checks, not a full end-to-end validation of all forecasting algorithms.
- Installed validation environment: NumPy 2.3.5, pandas 2.2.3, scikit-learn 1.8.0, XGBoost 3.1.3, CPU-only PyTorch 2.10.0. Release requirements pin XGBoost 3.0.5; the pinned version was unavailable in the preparation environment. The smoke test reduced the number of trees and tested two horizons, not the full forecast workload.

## Not executed / pending

- Real Qt window launch and screenshot capture: PySide6 and pyqtgraph were unavailable, and dependency installation failed. No mock screenshot is presented as a real capture.
- Windows installer/PowerShell execution, CUDA, pinned Chronos download/hash and full model inference.
- Real CCXT provider sync, complete 54-horizon runs and independent prospective market benchmarking.
- GitHub Actions status and remote publication.

CI is prepared to exercise core checks with pinned XGBoost and capture the real Windows Qt interface using synthetic data. A passing CI result would not establish forecast accuracy or trading suitability.
