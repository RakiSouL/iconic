# settings.json in %APPDATA%\Iconic: defaults, load, save and upgrade from older versions.
import os, json
from .system import DATA_DIR
from .boost import DEFAULTS as BOOST

SETTINGS_FILE = os.path.join(DATA_DIR, 'settings.json')

APPEARANCE = {'theme': 'dark', 'accent': 'theme', 'gradient': 'theme', 'bg_style': 'flat', 'font': 'segoe', 'font_size': 'm',
              'corners': 'soft', 'density': 'normal', 'nav_icons': True, 'nav_compact': False, 'opacity': 100, 'fade': False,
              'anim': True, 'show_help': True, 'shadow': True}
GENERAL = {'lang': 'en', 'start_page': 'home', 'remember_window': True, 'toasts': True, 'low_priority': True, 'tray': True,
           'autostart': True, 'update_check': True}
DEFAULTS = dict(APPEARANCE, **GENERAL)
DEFAULTS.update({
    'color_on': False, 'color': {'sat': 100, 'bri': 0, 'con': 100, 'temp': 0}, 'color_profiles': {}, 'color_monitor': 'all',
    'games': {}, 'boost': BOOST,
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


# ---------------------------------------------------------------- upgrade from older versions
# Settings of tools removed in 1.2 (crosshair, auto clicker, macros) are dropped; 1.3 turned the Games page into Boost.
OLD_TOOLS = ('crosshair_on', 'crosshair_hotkey', 'crosshair', 'crosshair_profiles', 'clicker', 'macros', 'macro_sel',
             'autoclick', 'titlebar', 'license', 'license_expect', 'billing_url')
OLD_PAGES = ('cross', 'clicker', 'macros', 'macro', 'mirino', 'autoclick')


def upgrade(s, raw):
    """Settings written by older versions: Iconic 0.x (Italian only) and the tools removed in 1.2."""
    if raw and raw.get('settings_version', 0) < 1 and 'lang' not in raw:
        s['lang'] = 'it'   # who used 0.x had the Italian-only version
    old = raw.get('settings_version', 0) if raw else 2
    s['settings_version'] = 3
    for k in OLD_TOOLS + ('games_sel',):
        s.pop(k, None)
    for k in ('start_page', 'last_page'):
        if s.get(k) in OLD_PAGES:
            s[k] = 'home'
        elif s.get(k) == 'games':      # 1.3: the Games page became Boost
            s[k] = 'boost'
    for gs in s.get('games', {}).values():
        if isinstance(gs, dict):
            gs.pop('crosshair', None)
            if old < 3 and gs.get('auto') and gs.get('color_profile') and not s['boost'].get('color_profile'):
                s['boost']['color_profile'] = gs['color_profile']   # the game color profile of 1.x goes to Boost
