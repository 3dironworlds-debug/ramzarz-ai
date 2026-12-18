# Validation report — 0.3.6

## Maintainer's Windows review

- 14/14 review tests reported passing, including the small CPU XGBoost fit.
- The initial Qt import failed due to a Windows DLL procedure error. Pinning PySide6 6.8.3 and using native Windows rendering allowed the maintainer to capture the real English LTR and Persian RTL preview windows.
- Both supplied screenshots are included; the dataset is synthetic and the preview does not run forecasting models.
- The publishing script repeats local dependency checks, unit tests and the original alignment/calibration sanity checks before pushing, and waits for GitHub Actions before creating a prerelease.

## Final package checks in the preparation environment

- 16 tests discovered: 15 passed, 1 skipped (XGBoost was unavailable in this environment). No failures.
- Both image/README links and matching Qt dependency pins were verified by the new regression tests.
- Python compilation, time-alignment verification and calibration sanity checks passed.
- Native Windows Qt execution was not repeated here; the included Windows captures were supplied by the maintainer.

## Coverage and limitations

- The small XGBoost smoke test is not a full 54-horizon benchmark.
- Full interactive UI workflows, CUDA, pinned Chronos download/hash and inference, live CCXT provider sync and prospective market benchmarking remain unverified.
- Translation of raw diagnostic output and third-party controls may be partial.
- GitHub Actions results are pending until the new commit runs. CI checks do not establish forecasting accuracy or trading suitability.

## Historical 0.3.5 results

- Python compilation: app and tests passed.
- Core unit/integration checks: **10 passed**, covering locale preference/formatting, horizon labels, stable indicator keys, synthetic database isolation, purged temporal split, interpolation, evaluation after a minute closes, bilingual JSON metadata, and a small actual CPU XGBoost fit.
- Original `verify_alignment`: five configuration/schema checks passed on a new SQLite database.
- Original `verify_calibration`: closed-candle filter and residual quantile assertions passed on synthetic data. These are sanity checks, not a full end-to-end validation of all forecasting algorithms.
- Installed validation environment: NumPy 2.3.5, pandas 2.2.3, scikit-learn 1.8.0, XGBoost 3.1.3, CPU-only PyTorch 2.10.0. Release requirements pin XGBoost 3.0.5; the pinned version was unavailable in the preparation environment. The smoke test reduced the number of trees and tested two horizons, not the full forecast workload.
