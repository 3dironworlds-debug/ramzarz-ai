import ast
import re
import unittest
from pathlib import Path
from app import i18n
from app.coins import COINS
from app.config import EXCHANGE_NAMES_FA, TIMEFRAMES

class LocalizationTests(unittest.TestCase):
    def test_literal_catalog_coverage(self):
        for path in (Path(__file__).resolve().parents[1] / "app").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    text = node.args[0].value
                    if re.search(r"[\u0600-\u06ff]", text):
                        self.assertIn(text, i18n.TRANSLATIONS, str(path))
    def test_dynamic_catalog_coverage(self):
        for text in [*(c[1] for c in COINS), *EXCHANGE_NAMES_FA.values(), *(v["fa"] for v in TIMEFRAMES.values())]:
            self.assertIn(text, i18n.TRANSLATIONS)
    def test_invalid_override(self):
        self.assertEqual(i18n.select_language("invalid"), "en")
    def test_chart_labels(self):
        self.addCleanup(i18n.select_language, "en")
        for locale in ("fa", "en"):
            i18n.select_language(locale)
            self.assertEqual(i18n.tr("قیمت (USDT)"), "Price (USDT)" if locale == "en" else "قیمت (USDT)")
