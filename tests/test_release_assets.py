import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseAssetTests(unittest.TestCase):
    def test_gallery_files_and_readme_links(self):
        for lang, readme in (("en", "README.md"), ("fa", "README_FA.md")):
            name = f"dashboard-{lang}.png"
            png = (ROOT / "assets" / name).read_bytes()
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", png[16:24])
            self.assertGreaterEqual(width, 800)
            self.assertGreaterEqual(height, 500)
            self.assertIn(f"assets/{name}", (ROOT / readme).read_text(encoding="utf-8"))
            self.assertIn(name, (ROOT / "assets/SCREENSHOTS.md").read_text(encoding="utf-8"))

    def test_qt_pin_is_consistent(self):
        for name in ("requirements.txt", "requirements-ui.txt"):
            entries = (ROOT / name).read_text(encoding="utf-8").splitlines()
            self.assertIn("PySide6==6.8.3", entries)
