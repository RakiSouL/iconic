# settings.json in %APPDATA%\Iconic: defaults, load, save and upgrade from older versions.
import os, json
from .system import DATA_DIR
from .crosshair import CROSS_DEFAULT

SETTINGS_FILE = os.path.join(DATA_DIR, 'settings.json')

APPEARANCE = {'theme': 'dark', 'accent': 'theme', 'gradient': 'theme', 'bg_style': 'flat', 'font': 'segoe', 'font_size': 'm',
              'corners': 'soft', 'density': 'normal', 'nav_icons': True, 'nav_compact': False, 'opacity': 100, 'fade': False,
              'anim': True, 'show_help': True, 'shadow': True}
GENERAL = {'lang': 'en', 'start_page': 'home', 'remember_window': True, 'toasts': True, 'low_priority': True, 'tray': True,
           'autostart': True, 'update_check': True}
CLICKER = {'cps': 10.0, 'button': 'left', 'double': False, 'random': 0, 'where': 'cursor', 'x': 0, 'y': 0, 'stop': 'never',
           'stop_clicks': 100, 'stop_secs': 10, 'stop_move': False, 'hotkey': 'F6', 'trigger': 'toggle'}
DEFAULTS = dict(APPEARANCE, **GENERAL)
DEFAULTS.update({
    'color_on': False, 'color': {'sat': 100, 'bri': 0, 'con': 100, 'temp': 0}, 'color_profiles': {}, 'color_monitor': 'all',
    'crosshair_on': False, 'crosshair_hotkey': 'F8', 'crosshair': CROSS_DEFAULT, 'crosshair_profiles': {},
    'games': {}, 'clicker': CLICKER, 'macros': [], 'macro_sel': 0,
})
# never exported to a backup file
PRIVATE = ('win_geom', 'win_max', 'last_page', 'license', 'license_expect', 'billing_url', 'settings_version',
           'color_monitor', 'update_skip', 'update_last')


def merge(base, over):
    out = json.loads(json.dumps(base))
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def load():
    try:
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    s = merge(DEFAULTS, data)
    upgrade(s, data)
    return s


def save(s):
    try:
        tmp = SETTINGS_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(s, f, indent=2, ensure_ascii=False)
        os.replace(tmp, SETTINGS_FILE)
    except Exception:
        pass


# ---------------------------------------------------------------- upgrade from 0.x
OLD_KEYS = {'Spazio': 'Space', 'Invio': 'Enter', 'Canc': 'Delete', 'Freccia su': 'Up', 'Freccia giù': 'Down',
            'Freccia sinistra': 'Left', 'Freccia destra': 'Right', 'Maiusc': 'Shift', 'Nessuno': ''}


def _key(k):
    return OLD_KEYS.get(k, k) if isinstance(k, str) else ''


def _step(old):
    t = old.get('t')
    if t == 'key':
        mod = _key(old.get('mod', ''))
        return {'t': 'key', 'k': _key(old.get('k', 'A')), 'mods': [mod] if mod else [], 'act': 'press', 'hold': int(old.get('hold', 30))}
    if t == 'click':
        return {'t': 'click', 'b': old.get('b', 'left'), 'dbl': bool(old.get('dbl')), 'act': 'click', 'pos': None}
    if t == 'wait':
        return {'t': 'wait', 'ms': int(old.get('ms', 100))}
    if t == 'text':
        return {'t': 'text', 's': str(old.get('s', ''))}
    return dict(old)


def upgrade(s, raw):
    """Converts settings written by Iconic 0.x (Italian key names, old clicker and macro format)."""
    if raw.get('settings_version', 0) >= 1:
        return
    s['settings_version'] = 1
    if 'lang' not in raw and raw:
        s['lang'] = 'it'   # who used 0.x had the Italian-only version
    s['crosshair_hotkey'] = _key(s.get('crosshair_hotkey', 'F8')) or 'F8'
    if s.get('start_page') == 'macro':
        s['start_page'] = 'clicker'
    if s.get('last_page') == 'macro':
        s['last_page'] = 'clicker'
    ac = raw.get('autoclick')
    if isinstance(ac, dict) and ac:
        c = s['clicker']
        ms = max(1, int(ac.get('interval', 100)))
        c['cps'] = round(min(100.0, max(0.1, 1000.0 / ms)), 1)
        c['button'] = ac.get('button', 'left')
        c['double'] = bool(ac.get('double'))
        c['stop_move'] = bool(ac.get('stop_move', False))
        if ac.get('mode') == 'count':
            c['stop'], c['stop_clicks'] = 'clicks', int(ac.get('count', 100))
        c['hotkey'] = _key(ac.get('hotkey', 'F6')) or 'F6'
    s.pop('autoclick', None)
    old = raw.get('macros')
    if isinstance(old, dict):
        out = []
        for i, (name, m) in enumerate(old.items()):
            out.append({'id': 'm%d' % (i + 1), 'name': name, 'hotkey': _key(m.get('hotkey', '')),
                        'repeat': {'inf': 'loop', 'n': 'times'}.get(m.get('repeat', 'once'), 'once'),
                        'times': int(m.get('repeat_n', 5)), 'speed': 1.0, 'stop_move': bool(m.get('stop_move')),
                        'steps': [_step(x) for x in m.get('steps', [])]})
        s['macros'] = out
    for k in ('titlebar', 'license', 'license_expect', 'billing_url'):
        s.pop(k, None)
