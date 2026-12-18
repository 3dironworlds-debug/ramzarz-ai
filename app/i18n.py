"""Process-wide locale, set before constructing Qt widgets or starting workers."""
import json
import os
from pathlib import Path
from .config import DATA_DIR

TRANSLATIONS = json.loads(Path(__file__).with_name('translations.json').read_text(encoding='utf-8'))
PREF = DATA_DIR / 'language.json'
_locale = 'fa'


def language():
    return _locale


def select_language(override=None):
    global _locale
    try:
        saved = json.loads(PREF.read_text(encoding='utf-8')).get('language', 'fa')
    except (OSError, ValueError, AttributeError):
        saved = 'fa'
    choice = override if override is not None else saved
    if choice not in ('fa', 'en'):
        choice = 'fa'
    _locale = choice
    return choice


def save_language(choice):
    if choice not in ('fa', 'en'):
        raise ValueError('Unsupported language')
    PREF.parent.mkdir(parents=True, exist_ok=True)
    temp = PREF.with_suffix('.tmp')
    temp.write_text(json.dumps({'language': choice}), encoding='utf-8')
    os.replace(temp, PREF)


def tr(text):
    return TRANSLATIONS.get(text, text) if _locale == 'en' else text


def format_number(value, decimals=2):
    try:
        s = f'{float(value):,.{decimals}f}'
    except (ValueError, TypeError, OverflowError):
        return str(value)
    return s.translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')) if _locale == 'fa' else s


def horizon_label(key):
    if not key:
        return '—'
    key = {'hourly':'H01','daily':'D01','monthly':'D30'}.get(key,key)
    if key[:1] in ('H','D') and key[1:].isdigit():
        step = int(key[1:])
        if _locale == 'fa':
            return format_number(step, 0) + (' ساعت' if key[0]=='H' else ' روز')
        unit = 'hour' if key[0]=='H' else 'day'
        return f'{step} {unit}' + ('s' if step != 1 else '')
    return key
