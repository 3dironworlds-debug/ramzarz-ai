# Changelog

## 0.3.5 — Bilingual research publication

- Added Persian/English interface localization, persistent language preference, number formatting and restart-based RTL/LTR switch.
- Preserved technical identifiers, legacy database/report fields and Persian release history.
- Added English horizon labels and review instructions to the JSON report.
- Corrected candlestick body width on the timestamp axis and cleared prior forecasts when changing the selected asset.
- Purged overlapping XGBoost training/validation targets and calibration/coverage targets; rejected stale market input and deferred outcome evaluation until the target minute closes.
- Added offline real-window screenshot capture with isolated synthetic data, core tests, CI, documentation and publication tools.
- Full GUI, Chronos-2, CUDA, and live-market validation remain pending. This is a research release.

## 0.3.4 and earlier

See [original Persian release history](HISTORY_FA.md).
