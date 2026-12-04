# Crosshair settings and the shareable code (ICX1-...).
import json, re, base64

CROSS_DEFAULT = {'style': 'cross', 'size': 10, 'thickness': 2, 'gap': 4, 'rotation': 0, 'color': '#00E676', 'opacity': 100,
                 'outline': True, 'dot': False, 'dot_size': 3, 'ring': False, 'ring_size': 16, 'ring_thick': 2,
                 'ox': 0, 'oy': 0, 'screen': 0}
LIMITS = {'size': (2, 60), 'thickness': (1, 10), 'gap': (0, 40), 'rotation': (0, 90), 'opacity': (10, 100), 'dot_size': (1, 12),
          'ring_size': (4, 80), 'ring_thick': (1, 6), 'ox': (-600, 600), 'oy': (-600, 600), 'screen': (0, 8)}
STYLES = ('cross', 'tee', 'chevron', 'circle', 'square', 'dot')
PRESETS = [
    ('Classic', {}),
    ('Dot', {'style': 'dot', 'size': 6, 'color': '#FF1744'}),
    ('Circle', {'style': 'circle', 'size': 14, 'gap': 0, 'color': '#00E5FF'}),
    ('Chevron', {'style': 'chevron', 'size': 10, 'thickness': 3, 'gap': 2, 'color': '#FFFFFF'}),
    ('T', {'style': 'tee', 'color': '#FFEA00'}),
    ('Cross + ring', {'ring': True, 'ring_size': 18, 'gap': 5, 'color': '#FFFFFF'}),
    ('X', {'rotation': 45, 'gap': 3, 'color': '#E040FB'}),
    ('Square', {'style': 'square', 'size': 8, 'gap': 2, 'color': '#00E676'}),
]


def encode(cfg):
    raw = json.dumps(cfg, separators=(',', ':'), sort_keys=True).encode()
    return 'ICX1-' + base64.urlsafe_b64encode(raw).decode().rstrip('=')


def decode(code):
    try:
        code = code.strip()
        if not code.startswith('ICX1-'):
            return None
        b = code[5:]
        data = json.loads(base64.urlsafe_b64decode(b + '=' * (-len(b) % 4)).decode())
        out = dict(CROSS_DEFAULT)
        for k, v in data.items():
            if k not in CROSS_DEFAULT:
                continue
            if k in LIMITS:
                lo, hi = LIMITS[k]
                out[k] = max(lo, min(hi, int(v)))
            elif k == 'style':
                out[k] = v if v in STYLES else 'cross'
            elif k == 'color':
                out[k] = v if re.fullmatch(r'#[0-9A-Fa-f]{6}', str(v)) else CROSS_DEFAULT['color']
            else:
                out[k] = bool(v)
        return out
    except Exception:
        return None
