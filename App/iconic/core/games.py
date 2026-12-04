# Game optimizer: reads and edits each game's own config file (graphics, textures, FPS...), with backups,
# plus optional Windows boosts per game (CPU priority, high-performance GPU, fullscreen optimizations).
import os, re, glob, json, time, shutil, stat
from .. import asset
from ..lang import tr
from . import system as sysx
from .system import DATA_DIR, write_log, reg_get

try:
    import psutil
except ImportError:
    psutil = None

BACKUPS = os.path.join(DATA_DIR, 'game_backups')
PRESETS = ['potato', 'performance', 'balanced', 'quality']
FPS_CHOICES = [30, 60, 75, 120, 144, 165, 240, 360]
KEEP_BACKUPS = 10


def load_games():
    with open(asset('games.json'), 'r', encoding='utf-8') as f:
        games = json.load(f)['games']
    for g in games:
        if isinstance(g.get('process'), str):
            g['process'] = [g['process']]
    return games


# ---------------------------------------------------------------- config file
def _expand(p):
    p = p.replace('%STEAM%', sysx.steam_dir()).replace('%DOCUMENTS%', sysx.documents_dir())
    return os.path.expandvars(p)


def config_path(g):
    """Newest existing config file of the game, or the first expected path if none exists."""
    found, first = [], ''
    for pat in g['config']:
        p = _expand(pat)
        first = first or p
        if any(c in p for c in '*?['):
            found += [m for m in glob.glob(p) if os.path.isfile(m)]
        elif os.path.isfile(p):
            found.append(p)
    if found:
        return max(found, key=lambda m: os.path.getmtime(m))
    return first


def _encoding(raw):
    if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
        return 'utf-16'
    if raw.startswith(b'\xef\xbb\xbf'):
        return 'utf-8-sig'
    return 'utf-8'


def _read(path):
    raw = open(path, 'rb').read()
    enc = _encoding(raw)
    return raw.decode(enc, errors='replace'), enc


# (?=\r?$): the line end, also in files with Windows line breaks (\r\n), which are kept as they are
RX = {'ini': r'^([ \t]*{k}[ \t]*=[ \t]*)([^\r\n]*?)([ \t]*)(?=\r?$)',
      'colon': r'^({k}:)([^\r\n]*?)([ \t]*)(?=\r?$)',
      'kv': r'^([ \t]*"{k}"[ \t]+")([^"\r\n]*)(")',
      'xml': r'(<{k}\s+value=")([^"]*)(")'}
FLAGS = {'ini': re.M | re.I, 'colon': re.M, 'kv': re.M | re.I, 'xml': 0}


def _rx(fmt, key):
    return re.compile(RX[fmt].replace('{k}', re.escape(key)), FLAGS[fmt])


def _kind(v):
    v = str(v).strip()
    if v.startswith('"'):
        return 'quoted'
    if v.lower() in ('true', 'false'):
        return 'bool'
    try:
        float(v)
        return 'num'
    except ValueError:
        return 'str'


def _same(a, b):
    a, b = str(a).strip(), str(b).strip()
    if a.lower() == b.lower():
        return True
    try:
        return abs(float(a) - float(b)) < 1e-6
    except ValueError:
        return False


def read_values(text, fmt, keys):
    out = {}
    for k in keys:
        m = _rx(fmt, k).search(text)
        if m:
            out[k] = m.group(2)
    return out


def edit_text(text, fmt, edits):
    """Changes only lines that already exist and hold the same kind of value (number, true/false, text).
    Returns (new_text, [(key, old, new)], [skipped keys])."""
    changes, missing = [], []
    for key, new in edits.items():
        rx = _rx(fmt, key)
        m = rx.search(text)
        if not m or _kind(m.group(2)) != _kind(new):
            missing.append(key)
            continue
        if not _same(m.group(2), new):
            changes.append((key, m.group(2), new))
        text = rx.sub(lambda mm, new=new: mm.group(1) + new + mm.group(3), text)
    return text, changes, missing


# ---------------------------------------------------------------- controls <-> file values
def fmt_num(n, fmt):
    return '%.6f' % float(n) if fmt == 'float6' else str(int(float(n)))


def all_keys(g):
    keys = []
    for c in g['controls']:
        keys += [c['key']] if c.get('type') == 'fps' else list(c['keys'])
    return keys


def edits_for(g, choices):
    out = {}
    for c in g['controls']:
        v = choices.get(c['id'])
        if v is None:
            continue
        if c.get('type') == 'fps':
            out[c['key']] = fmt_num(c['unlimited'] if v == 'unl' else v, c.get('fmt', 'int'))
        else:
            for k, vals in c['keys'].items():
                out[k] = vals[v]
    return out


def choices_from(g, values):
    """Which option of each control matches the file now (None = custom value or not in the file)."""
    out = {}
    for c in g['controls']:
        if c.get('type') == 'fps':
            v = values.get(c['key'])
            try:
                n = float(str(v).strip('"'))
            except (TypeError, ValueError):
                out[c['id']] = None
                continue
            unl = float(c['unlimited'])
            out[c['id']] = 'unl' if (n <= 0 or (unl > 0 and n >= unl)) else int(round(n))
            continue
        present = [k for k in c['keys'] if k in values]
        idx = None
        if present:
            for i in range(len(c['options'])):
                if all(_same(values[k], c['keys'][k][i]) for k in present):
                    idx = i
                    break
        out[c['id']] = idx
    return out


def available(g, values):
    out = {}
    for c in g['controls']:
        keys = [c['key']] if c.get('type') == 'fps' else list(c['keys'])
        out[c['id']] = any(k in values for k in keys)
    return out


def preset_choices(g, preset):
    return dict(g.get('presets', {}).get(preset, {}))


def state(g):
    path = config_path(g)
    st = {'path': path, 'exists': os.path.isfile(path), 'running': running(g), 'locked': False, 'values': {},
          'choices': {}, 'available': {}, 'backup': bool(original_backup(g))}
    if st['exists']:
        try:
            text, _ = _read(path)
            st['values'] = read_values(text, g['format'], all_keys(g))
            st['locked'] = not os.access(path, os.W_OK)
        except OSError:
            sysx.log_error('games.state')
    st['choices'] = choices_from(g, st['values'])
    st['available'] = available(g, st['values'])
    return st


def preview(g, choices):
    path = config_path(g)
    info = {'path': path, 'exists': os.path.isfile(path), 'running': running(g), 'changes': [], 'missing': []}
    if info['exists']:
        text, _ = _read(path)
        _, info['changes'], info['missing'] = edit_text(text, g['format'], edits_for(g, choices))
    return info


# ---------------------------------------------------------------- apply / restore
def _set_readonly(path, on):
    try:
        mode = os.stat(path).st_mode
        os.chmod(path, (mode & ~stat.S_IWRITE) if on else (mode | stat.S_IWRITE))
    except OSError:
        pass


def original_backup(g):
    d = os.path.join(BACKUPS, g['id'])
    if not os.path.isdir(d):
        return ''
    for n in os.listdir(d):
        if n.startswith('original') or n == 'originale.ini':
            return os.path.join(d, n)
    return ''


def _source(g):
    try:
        with open(os.path.join(BACKUPS, g['id'], 'source.txt'), 'r', encoding='utf-8') as f:
            p = f.read().strip()
            if p:
                return p
    except OSError:
        pass
    return config_path(g)


def apply(g, choices, lock, log):
    path = config_path(g)
    if not os.path.isfile(path):
        log(tr('Config file not found: start {game} once, then try again.', game=g['name']))
        return False
    if running(g):
        log(tr('Close {game} first: the game rewrites its settings when it exits.', game=g['name']))
        return False
    text, enc = _read(path)
    new, changes, missing = edit_text(text, g['format'], edits_for(g, choices))
    d = os.path.join(BACKUPS, g['id'])
    os.makedirs(d, exist_ok=True)
    ext = os.path.splitext(path)[1] or '.txt'
    if not original_backup(g):
        shutil.copy2(path, os.path.join(d, 'original' + ext))
        with open(os.path.join(d, 'source.txt'), 'w', encoding='utf-8') as f:
            f.write(path)
    shutil.copy2(path, os.path.join(d, time.strftime('%Y%m%d-%H%M%S') + ext))
    olds = sorted(n for n in os.listdir(d) if n[:1].isdigit())
    for n in olds[:-KEEP_BACKUPS]:
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass
    _set_readonly(path, False)
    with open(path, 'wb') as f:
        f.write(new.encode(enc))
    if lock:
        _set_readonly(path, True)
    write_log('game profile applied to %s: %d lines' % (g['id'], len(changes)))
    msg = tr('{n} settings changed.', n=len(changes))
    if missing:
        msg += ' ' + tr('{n} skipped (not in your file).', n=len(missing))
    if lock:
        msg += ' ' + tr('File locked.')
    log(msg)
    return True


def restore(g, log):
    orig = original_backup(g)
    if not orig:
        log(tr('No original backup yet: Iconic makes one the first time it changes the file.'))
        return False
    if running(g):
        log(tr('Close {game} first.', game=g['name']))
        return False
    target = _source(g)
    _set_readonly(target, False)
    shutil.copy2(orig, target)
    _set_readonly(target, False)
    write_log('original config restored for %s' % g['id'])
    log(tr('Original settings restored.'))
    return True


def unlock(g):
    p = config_path(g)
    if os.path.isfile(p):
        _set_readonly(p, False)


# games no longer in the list: "Restore everything" still puts back the files Iconic changed before
REMOVED = [
    {'id': 'minecraft', 'name': 'Minecraft', 'process': ['javaw.exe'], 'cmd_contains': 'minecraft',
     'config': ['%APPDATA%\\.minecraft\\options.txt']},
    {'id': 'gta5', 'name': 'GTA V', 'process': ['GTA5.exe', 'GTA5_Enhanced.exe'],
     'config': ['%DOCUMENTS%\\Rockstar Games\\GTA V\\settings.xml', '%DOCUMENTS%\\Rockstar Games\\GTAV Enhanced\\settings.xml']},
]


def _removed(games):
    known = {g['id'] for g in games}
    return [g for g in REMOVED if g['id'] not in known and original_backup(g) and os.path.isfile(_source(g))]


def restore_all(games, log):
    n = bad = 0
    for g in list(games) + _removed(games):
        if original_backup(g):
            if restore(g, log):
                n += 1
            else:
                bad += 1
    return n, bad


# ---------------------------------------------------------------- running processes
_cache = {'t': 0.0, 'procs': {}}


def _snapshot():
    now = time.time()
    if now - _cache['t'] > 1.5:
        procs = {}
        if psutil is not None:
            try:
                for p in psutil.process_iter(['name']):
                    n = (p.info.get('name') or '').lower()
                    if n:
                        procs.setdefault(n, []).append(p.pid)
            except Exception:
                pass
        _cache['t'], _cache['procs'] = now, procs
    return _cache['procs']


def _pids(g):
    procs = _snapshot()
    needle = g.get('cmd_contains', '').lower()
    for exe in g['process']:
        for pid in procs.get(exe.lower(), []):
            if needle:
                try:
                    if needle not in ' '.join(psutil.Process(pid).cmdline()).lower():
                        continue
                except Exception:
                    continue
            yield pid


def running(g):
    return next(_pids(g), None) is not None


def exe_path(g):
    for pid in _pids(g):
        try:
            return psutil.Process(pid).exe()
        except Exception:
            pass
    return ''


# ---------------------------------------------------------------- Windows boosts
IFEO = r'HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options'
GPU_PREF = r'HKCU\Software\Microsoft\DirectX\UserGpuPreferences'
LAYERS = r'HKCU\Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers'
FSO_FLAG = 'DISABLEDXMAXIMIZEDWINDOWEDMODE'
BOOSTS = ['cpu', 'gpu', 'fso']


def boost_tweak(g, kind, exe=''):
    """A Tweak object for tweaks.apply / revert / state, so boosts get the same backups as the other tweaks."""
    from .tweaks import Tweak
    if kind == 'cpu':
        changes = [{'path': IFEO + '\\' + p + '\\PerfOptions', 'name': 'CpuPriorityClass', 'value': 3, 'type': 'DWord'}
                   for p in g['process']]
    elif not exe:
        return None
    elif kind == 'gpu':
        changes = [{'path': GPU_PREF, 'name': exe, 'value': 'GpuPreference=2;', 'type': 'String'}]
    else:
        ok, cur, _ = reg_get(LAYERS, exe)
        cur = str(cur or '').strip() if ok else ''
        value = cur if FSO_FLAG in cur else ((cur + ' ' + FSO_FLAG) if cur else '~ ' + FSO_FLAG)
        changes = [{'path': LAYERS, 'name': exe, 'value': value, 'type': 'String'}]
    return Tweak(id='game_%s_%s' % (g['id'], kind), cat='Gaming', name='%s (%s)' % (g['name'], kind), desc='', changes=changes)
