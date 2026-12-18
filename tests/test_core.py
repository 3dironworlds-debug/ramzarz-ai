import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
from app import i18n
from app.config import EXCHANGE_ID
from app.database import Database
from app.indicators import latest_indicator_snapshot
from app.predictor import Predictor, EnginePoint, ChronosMetric
from app.preview_data import seed
from app.report_manager import AnalysisReportManager
from app.verify_calibration import synthetic

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(i18n.select_language, 'fa')

    def test_language_roundtrip(self):
        with patch.object(i18n, 'PREF', self.root/'language.json'):
            self.assertEqual(i18n.select_language(), 'fa')
            i18n.save_language('en')
            self.assertEqual(i18n.select_language(), 'en')
            self.assertEqual(i18n.tr('آماده'), 'Ready')
            self.assertEqual(i18n.format_number(1234.5), '1,234.50')
            i18n.save_language('fa')
            self.assertEqual(i18n.select_language(), 'fa')
            self.assertEqual(i18n.format_number(1234.5), '۱,۲۳۴.۵۰')

    def test_invalid_language(self):
        with patch.object(i18n, 'PREF', self.root/'language.json'):
            i18n.PREF.write_text('{bad',encoding='utf-8')
            self.assertEqual(i18n.select_language(), 'fa')
            with self.assertRaises(ValueError): i18n.save_language('xx')

    def test_horizon_labels(self):
        i18n.select_language('en')
        self.assertEqual(i18n.horizon_label('H01'),'1 hour')
        self.assertEqual(i18n.horizon_label('D30'),'30 days')
        i18n.select_language('fa')
        self.assertEqual(i18n.horizon_label('H24'),'۲۴ ساعت')
        self.assertEqual(i18n.horizon_label('daily'),'۱ روز')

    def test_preview_isolation(self):
        path = self.root/'preview.db'
        db = seed(path, EXCHANGE_ID)
        self.assertEqual(db.candle_count(EXCHANGE_ID,'BTC/USDT','1h'),720)
        self.assertEqual(db.candle_count(EXCHANGE_ID,'BTC/USDT','1d'),720)
        with self.assertRaises(RuntimeError): seed(path,EXCHANGE_ID)
        self.assertEqual(len(db.recent_predictions('BTC/USDT')),0)

    def test_indicator_keys_stable(self):
        df = synthetic(720,3600000)
        i18n.select_language('fa'); a = latest_indicator_snapshot(df)
        i18n.select_language('en'); b = latest_indicator_snapshot(df)
        self.assertEqual(a,b)
        self.assertGreater(len(a),0)
        self.assertEqual(i18n.tr('نسبت حجم'),'Volume ratio')

    def test_purged_split(self):
        frame = pd.DataFrame({'ts':np.arange(100), 'target_ts':np.arange(100)+12})
        train, valid = Predictor._purged_split(frame,80)
        self.assertLess(train.target_ts.max(),valid.ts.min())
        self.assertEqual(len(train),68)
        self.assertEqual(len(valid),20)

    def test_xgboost_real_small_fit(self):
        # Actual model training on synthetic candles; reduced trees for a fast smoke test.
        import importlib.util
        if importlib.util.find_spec('xgboost') is None:
            self.skipTest('XGBoost not installed')
        from app.config import XGB_PARAMS
        db = Database(self.root/'xgb.db')
        p = Predictor(db)
        p._xgb_device = 'cpu'
        with patch.dict(XGB_PARAMS, {'n_estimators': 8, 'max_depth': 2, 'n_jobs': 1}):
            points = p._xgb_curve(synthetic(760,3600000),2,'1h')
        self.assertEqual(set(points), {1,2})
        for pt in points.values():
            self.assertTrue(np.isfinite(pt.predicted_price))
            self.assertLessEqual(pt.lower_price,pt.upper_price)
            self.assertGreater(pt.calibration_samples,0)
            self.assertTrue(0 <= pt.interval_coverage <= 1)

    def test_alignment_interpolation(self):
        p = object.__new__(Predictor)
        curve={1:EnginePoint(1,.01,101,98,104,.6,.02,.55,residual_q10=-.02,residual_q90=.03),2:EnginePoint(2,.03,103,99,107,.65,.03,.55,residual_q10=-.03,residual_q90=.04)}
        result=p._interpolate_point(curve,1.5,100,200)
        self.assertAlmostEqual(result.predicted_price,204)
        self.assertLess(result.lower_price,result.upper_price)

    def test_closed_minute_evaluation(self):
        db = Database(self.root/'market.db')
        ts = 1700000000000
        db.upsert_candles([(EXCHANGE_ID,'BTC/USDT','1m',ts,100,112,99,110,1)])
        db.save_prediction(dict(created_ts=ts-3600000,exchange=EXCHANGE_ID,symbol='BTC/USDT',horizon='H01',source_timeframe='1h',source_ts=ts-3600000,source_price=100,predicted_return=.04,predicted_price=104,lower_price=95,upper_price=115,direction_prob=.6,confidence=50,target_ts=ts+30000,analysis_ts=ts-3600000))
        db.evaluate_pending_predictions(EXCHANGE_ID,'BTC/USDT',ts+30000)
        self.assertTrue(pd.isna(db.recent_predictions('BTC/USDT').iloc[0].actual_price))
        db.evaluate_pending_predictions(EXCHANGE_ID,'BTC/USDT',ts+60000)
        self.assertAlmostEqual(db.recent_predictions('BTC/USDT').iloc[0].actual_price,105)

    def test_report_bilingual_metadata(self):
        db=seed(self.root/'report.db', EXCHANGE_ID)
        manager=AnalysisReportManager(db)
        i18n.select_language('en')
        payload=manager.build_payload('BTC/USDT','synthetic')
        self.assertIn('review_instructions_fa',payload)
        self.assertIn('review_instructions_en',payload)
        self.assertEqual(payload['app']['interface_language'],'en')
        self.assertEqual(payload['schema_version'],'ramzarz-ai-analysis-v4')

if __name__ == '__main__': unittest.main()
