# Changelog

## 0.3.6 — Localization and Windows compatibility

- English default for new or invalid language preferences; existing choices preserved.
- Qt locale and native Qt translation loading, localized chart axis labels.
- Handle report export filesystem errors and same-file selection.
- Add literal and dynamic translation catalog tests.
- Pin Qt 6.8.3 in both dependency sets after a Windows DLL compatibility issue; native Windows screenshot capture defaults.
- Add actual bilingual Windows screenshots in the documentation and refresh the versioned brand banner.
- 14 review tests reported passing on Windows; both preview windows captured successfully. Full interactive UI, live market, Chronos and CUDA verification pending. Raw diagnostics and third-party widgets may remain in their original language.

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
