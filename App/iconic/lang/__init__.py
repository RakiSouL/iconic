# Translations. The interface is written in English; every visible text goes through tr().
# Each language file (it.py, es.py, ...) holds a dict T = {'English text': 'translated text'}.
# Texts with {placeholders} keep the same placeholders in every language.
import importlib

LANGUAGES = [('en', 'English'), ('it', 'Italiano'), ('es', 'Español'), ('fr', 'Français'), ('de', 'Deutsch')]
LOCALES = {'en': 'en_US', 'it': 'it_IT', 'es': 'es_ES', 'fr': 'fr_FR', 'de': 'de_DE'}
DEFAULT = 'en'
_state = {'code': DEFAULT, 'table': {}}


def set_language(code):
    codes = [c for c, _ in LANGUAGES]
    code = code if code in codes else DEFAULT
    table = {}
    if code != 'en':
        try:
            table = importlib.import_module('iconic.lang.' + code).T
        except Exception:
            table = {}
    _state['code'], _state['table'] = code, table
    return code


def current():
    return _state['code']


def tr(source, /, **kw):
    out = _state['table'].get(source) or source
    if kw:
        try:
            return out.format(**kw)
        except (KeyError, IndexError, ValueError):
            return source.format(**kw)
    return out


def number(value, decimals=1):
    """Decimal separator of the current language (comma for it/es/fr/de)."""
    s = ('%.' + str(decimals) + 'f') % value
    return s.replace('.', ',') if _state['code'] in ('it', 'es', 'fr', 'de') else s
