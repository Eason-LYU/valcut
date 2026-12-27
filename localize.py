"""Localize presentation only. Machine keys, evidence and approvals stay stable."""
import ctypes
import json
import locale
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABELS = json.loads((ROOT / 'i18n.json').read_text(encoding='utf-8-sig'))

def language():
    value = os.environ.get('VALCUT_LANG')
    if value in ('en', 'zh'):
        return value
    from media import data_root
    try:
        value = (data_root() / 'language.txt').read_text(encoding='utf-8-sig').strip()
        if value in ('en', 'zh'):
            return value
    except (OSError, UnicodeError):
        pass
    if os.name == 'nt':
        lang = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), 'en')
    else:
        lang = locale.getlocale()[0] or 'en'
    return 'zh' if lang.startswith('zh') else 'en'

def tr(text, *args):
    template = LABELS.get(text, text) if language() == 'en' else text
    return template.format(*args) if args else template

def english_flag(text):
    for prefix in ('疑似重复 ', '疑似不完整，优先核对 '):
        if text.startswith(prefix):
            return LABELS[prefix] + text[len(prefix):]
    return LABELS.get(text, text)
