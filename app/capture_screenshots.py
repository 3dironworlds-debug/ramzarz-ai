"""Render both locales from the actual app, using separate temporary synthetic databases."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    dest = root / 'assets'
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ramzarz-preview-') as tmp:
        tmp = Path(tmp)
        for locale in ('en','fa'):
            env = dict(os.environ, RAMZARZ_RUNTIME_DIR=str(tmp / locale))
            env.setdefault('QT_QPA_PLATFORM', 'windows' if sys.platform == 'win32' else 'offscreen')
            if sys.platform == 'win32' and os.environ.get('WINDIR'):
                fonts = Path(os.environ['WINDIR']) / 'Fonts'
                if fonts.is_dir():
                    env.setdefault('QT_QPA_FONTDIR', str(fonts))
            png = tmp / f'dashboard-{locale}.png'
            subprocess.run([sys.executable,'-m','app.main','--language',locale,'--preview','--capture',str(png)], cwd=root, env=env, check=True, timeout=120)
            if not png.is_file() or png.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
                raise RuntimeError(f'No valid {locale} screenshot created')
        for locale in ('en','fa'):
            (dest / f'dashboard-{locale}.png').write_bytes((tmp / f'dashboard-{locale}.png').read_bytes())
    (dest / 'SCREENSHOTS.md').write_text('# Actual application screenshots\n\nThese captures were rendered by the real Qt interface with synthetic OHLCV. No forecasts or live prices are represented.\n\n## English\n\n![English dashboard](dashboard-en.png)\n\n## فارسی\n\n![Persian dashboard](dashboard-fa.png)\n',encoding='utf-8')
    print('Created assets/dashboard-en.png and assets/dashboard-fa.png')


if __name__ == '__main__':
    main()
