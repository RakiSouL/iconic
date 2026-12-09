# Boost (the idea of Velox, in one page): when a game starts, Iconic gives it the processor first, puts browsers,
# launchers and sync apps behind it, switches to the fastest power plan and keeps the PC awake. When the last game
# closes, everything goes back as it was. The balancer slows down, for a moment, a background program that hogs
# the processor, then gives it its priority back.
# Nothing is written to the games or their files: only the priority of running programs and the active power plan.
# A small state file lets Iconic put things back if it is closed in the middle of a game.
import os, re, json, glob, time, struct, ctypes
from collections import deque
from ctypes import wintypes as wt
from .system import DATA_DIR, run, steam_dir, write_log

try:
    import winreg
except ImportError:
    winreg = None

STATE_FILE = os.path.join(DATA_DIR, 'boost_state.json')
DEFAULTS = {'on': True, 'priority': 'high', 'background': True, 'power': True, 'awake': True, 'stream': False,
            'color_profile': '', 'balancer': True, 'off': [], 'extra': []}

NORMAL, BELOW, ABOVE, HIGH = 0x20, 0x4000, 0x8000, 0x80
PRIORITY = {'high': HIGH, 'above': ABOVE}
HIGH_PERFORMANCE = '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c'
GUID_RX = re.compile(r'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})')

# programs moved behind the game (below normal) while you play
BACKGROUND = {'chrome.exe', 'msedge.exe', 'firefox.exe', 'brave.exe', 'opera.exe', 'opera_gx.exe', 'vivaldi.exe',
              'epicgameslauncher.exe', 'epicwebhelper.exe', 'battle.net.exe', 'eadesktop.exe', 'upc.exe', 'galaxyclient.exe',
              'rockstarservice.exe', 'socialclubhelper.exe', 'onedrive.exe', 'dropbox.exe', 'googledrivefs.exe', 'megasync.exe',
              'microsoftedgeupdate.exe', 'googleupdate.exe', 'teams.exe', 'ms-teams.exe', 'whatsapp.exe', 'spotify.exe'}
# streaming programs put just above normal, so the stream does not stutter
STREAMING = {'obs64.exe', 'obs32.exe', 'obs.exe', 'streamlabs obs.exe', 'streamlabs desktop.exe', 'xsplit.core.exe',
             'twitchstudio.exe', 'medal.exe'}
# never slowed down by the balancer
SYSTEM = {'system', 'registry', 'memory compression', 'smss.exe', 'csrss.exe', 'wininit.exe', 'winlogon.exe', 'services.exe',
          'lsass.exe', 'svchost.exe', 'dwm.exe', 'audiodg.exe', 'fontdrvhost.exe', 'explorer.exe', 'sihost.exe', 'ctfmon.exe',
          'shellexperiencehost.exe', 'startmenuexperiencehost.exe', 'searchhost.exe', 'textinputhost.exe', 'conhost.exe',
          'iconic.exe', 'python.exe', 'pythonw.exe', 'taskmgr.exe', 'discord.exe'} | STREAMING

# parts of exe names inside game folders that are not the game
NOT_GAME_EXE = ('unins', 'setup', 'install', 'redist', 'vcredist', 'vc_redist', 'dxsetup', 'directx', 'dotnet', 'crash', 'report',
                'launcher', 'updater', 'update', 'patch', 'helper', 'easyanticheat', 'eac_', 'battleye', 'beservice', '_be.exe',
                'anticheat', 'cefprocess', 'webhelper', 'qtwebengine', 'prereq', 'cleanup', 'touchup', 'oalinst', 'physx',
                'python', 'java.exe', 'node.exe', 'ffmpeg', '7z', 'errorreporter', 'service', 'bootstrapper', 'start_protected_game',
                'uploader', 'config', 'server', 'elevate', 'subprocess', 'cefsharp', 'overlay', 'browser', 'notification',
                'socialclub', 'eosbootstrap', 'register', 'activation', 'unitycrashhandler', 'sentry', 'modmanager', 'repair',
                'riotclient', 'leagueclient', 'clientux', 'crashpad', 'steamservice', 'wallpaper32', 'wallpaper64')
# library entries that are tools, not games
NOT_GAME_NAME = ('redistributable', 'proton', 'steam linux runtime', 'steamvr', 'dedicated server', 'soundtrack', 'sdk',
                 'wallpaper engine', 'lossless scaling', 'obs studio', 'blender', 'benchmark', 'steamworks', 'riot client')

# what the UI shows in the activity list (translated by the page)
EVENTS = {
    'game_on': '{game} started',
    'game_off': '{game} closed after {minutes} min',
    'protected': '{game} is protected by its anti-cheat: its priority stays as it is',
    'plan_on': 'Power plan: {plan}',
    'plan_back': 'Power plan back to {plan}',
    'no_plan': 'This PC has no High performance power plan: the plan stays as it is',
    'lowered': 'Moved behind the game: {apps}',
    'streaming': 'Streaming first: {apps}',
    'slowed': '{app} slowed down: it was using {cpu}% of the processor',
    'restored': '{app} back to normal',
    'session_end': 'Game closed: priorities and power plan back as before',
    'recovered': 'Iconic was closed during a game: priorities and power plan put back',
}

# balancer thresholds (percent of the whole processor, seconds)
TOTAL_BUSY, PROC_BUSY, BUSY_FOR, CALM, HOLD_MIN = 30.0, 15.0, 3.0, 5.0, 6.0


def _norm(p):
    return os.path.normcase(os.path.normpath(p or ''))


# ---------------------------------------------------------------- installed games (read only)
def _steam(out):
    sd = steam_dir()
    libs = {sd}
    try:
        with open(os.path.join(sd, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as f:
            for m in re.finditer(r'"path"\s+"(.+?)"', f.read()):
                libs.add(m.group(1).replace('\\\\', '\\'))
    except OSError:
        pass
    for lib in libs:
        for mf in glob.glob(os.path.join(lib, 'steamapps', 'appmanifest_*.acf')):
            try:
                with open(mf, encoding='utf-8', errors='replace') as f:
                    t = f.read()
            except OSError:
                continue
            name = re.search(r'"name"\s+"(.+?)"', t)
            inst = re.search(r'"installdir"\s+"(.+?)"', t)
            if name and inst:
                out.append((name.group(1), os.path.join(lib, 'steamapps', 'common', inst.group(1)), 'Steam'))


def _epic(out):
    for mf in glob.glob(os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'Epic', 'EpicGamesLauncher', 'Data',
                                     'Manifests', '*.item')):
        try:
            with open(mf, encoding='utf-8', errors='replace') as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        cats = [str(c).lower() for c in d.get('AppCategories') or []]
        if cats and 'games' not in cats:
            continue
        if d.get('DisplayName') and d.get('InstallLocation'):
            out.append((d['DisplayName'], d['InstallLocation'], 'Epic'))


def _subkeys(path):
    if winreg is None:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    return
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as s:
                        vals = {}
                        j = 0
                        while True:
                            try:
                                n, v, _ = winreg.EnumValue(s, j)
                            except OSError:
                                break
                            vals[n.lower()] = v
                            j += 1
                        yield vals
                except OSError:
                    continue
    except OSError:
        return


def _registry_launchers(out):
    for v in _subkeys(r'SOFTWARE\WOW6432Node\GOG.com\Games'):
        if v.get('gamename') and v.get('path'):
            out.append((v['gamename'], v['path'], 'GOG'))
    for v in _subkeys(r'SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs'):
        d = (v.get('installdir') or '').rstrip('/\\')
        if d:
            out.append((os.path.basename(d), d, 'Ubisoft'))


def _folders(out):
    """Launchers that install every game in one folder: Xbox app, Riot, EA."""
    drives = [d + ':\\' for d in 'CDEFGHIJ' if os.path.isdir(d + ':\\')]
    pf = [os.environ.get('PROGRAMFILES', r'C:\Program Files'), os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)')]
    places = [(os.path.join(d, 'XboxGames'), 'Xbox') for d in drives] + [(os.path.join(d, 'Riot Games'), 'Riot') for d in drives]
    places += [(os.path.join(p, 'EA Games'), 'EA') for p in pf] + [(os.path.join(p, 'Origin Games'), 'EA') for p in pf]
    for root, src in places:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for n in names:
            full = os.path.join(root, n)
            if os.path.isdir(full) and (src != 'Xbox' or os.path.isdir(os.path.join(full, 'Content'))):
                out.append((n, full, src))


def scan_library():
    """Installed games found in the launchers' own data: [{'name', 'dir', 'source'}], sorted by name."""
    raw = []
    for fn in (_steam, _epic, _registry_launchers, _folders):
        try:
            fn(raw)
        except Exception as e:
            write_log('boost scan %s: %s' % (fn.__name__, e))
    seen, games = set(), []
    for name, d, src in raw:
        key = _norm(d)
        low = name.lower()
        if key in seen or not os.path.isdir(d) or any(x in low for x in NOT_GAME_NAME):
            continue
        seen.add(key)
        games.append({'name': name, 'dir': os.path.normpath(d), 'source': src})
    games.sort(key=lambda g: g['name'].lower())
    return games


# ---------------------------------------------------------------- Windows calls (replaced by mocks in the tests)
_K = None


def _k32():
    global _K
    if _K is None:
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.restype = wt.HANDLE
        k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.GetPriorityClass.argtypes = [wt.HANDLE]
        k.SetPriorityClass.argtypes = [wt.HANDLE, wt.DWORD]
        k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        _K = k
    return _K


def procs():
    """Every running program in one system call: [(pid, name, create, cpu_time, session)].
    create and cpu_time are in 100 ns units; (pid, create) tells a program apart from a new one with the same pid."""
    ntdll = ctypes.windll.ntdll
    size = 512 * 1024
    while True:
        buf = ctypes.create_string_buffer(size)
        ret = wt.ULONG()
        st = ntdll.NtQuerySystemInformation(5, buf, size, ctypes.byref(ret)) & 0xFFFFFFFF
        if st == 0xC0000004:            # buffer too small
            size = max(size * 2, ret.value + 65536)
            continue
        if st != 0:
            return []
        break
    out, off, raw = [], 0, buf.raw
    while True:
        nxt, = struct.unpack_from('<I', raw, off)
        create, user, kern = struct.unpack_from('<qqq', raw, off + 32)
        ln, = struct.unpack_from('<H', raw, off + 56)
        ptr, = struct.unpack_from('<Q', raw, off + 64)
        pid, = struct.unpack_from('<Q', raw, off + 80)
        sess, = struct.unpack_from('<I', raw, off + 100)
        name = ctypes.wstring_at(ptr, ln // 2) if ptr and ln else ('System' if pid == 4 else '')
        if pid:
            out.append((pid, name, create, user + kern, sess))
        if not nxt:
            return out
        off += nxt


def exe_of(pid):
    k = _k32()
    h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        n = wt.DWORD(1024)
        b = ctypes.create_unicode_buffer(1024)
        return b.value if k.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)) else ''
    finally:
        k.CloseHandle(h)


def get_prio(pid):
    k = _k32()
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    try:
        return k.GetPriorityClass(h) or None
    finally:
        k.CloseHandle(h)


def set_prio(pid, cls):
    """True if done, False if the program refused (anti-cheat, system), None if it is gone."""
    k = _k32()
    h = k.OpenProcess(0x0200, False, pid)          # PROCESS_SET_INFORMATION
    if not h:
        return None if ctypes.get_last_error() == 87 else False
    try:
        return bool(k.SetPriorityClass(h, cls))
    finally:
        k.CloseHandle(h)


def no_throttle(pid):
    """Windows does not slow the game down to save energy (EcoQoS off). Silent if not possible."""
    try:
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x0200, False, pid)    # PROCESS_SET_INFORMATION
        if not h:
            return

        class S(ctypes.Structure):
            _fields_ = [('Version', wt.ULONG), ('ControlMask', wt.ULONG), ('StateMask', wt.ULONG)]
        s = S(1, 1, 0)
        k.SetProcessInformation(h, 4, ctypes.byref(s), ctypes.sizeof(s))
        k.CloseHandle(h)
    except Exception:
        pass


def foreground_pid():
    try:
        u = ctypes.windll.user32
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
        return pid.value
    except Exception:
        return 0


def window_pids():
    """Programs with a visible, titled window of at least 320x200: games open one, their helpers do not."""
    out = set()
    try:
        u = ctypes.windll.user32
        proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def cb(h, _):
            if u.IsWindowVisible(h) and u.GetWindowTextLengthW(h) > 0:
                r = wt.RECT()
                u.GetWindowRect(h, ctypes.byref(r))
                if r.right - r.left >= 320 and r.bottom - r.top >= 200:
                    pid = wt.DWORD()
                    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
                    out.add(pid.value)
            return True
        u.EnumWindows(proto(cb), 0)
    except Exception:
        pass
    return out


def plan_active():
    m = GUID_RX.search(run(['powercfg', '/getactivescheme'], timeout=20).stdout)
    return m.group(1).lower() if m else ''


def plans():
    """{guid: name} of the power plans of this PC."""
    out = {}
    for ln in run(['powercfg', '/list'], timeout=20).stdout.splitlines():
        m = GUID_RX.search(ln)
        if m:
            n = re.search(r'\((.+?)\)', ln[m.end():])
            out[m.group(1).lower()] = n.group(1) if n else m.group(1)
    return out


def plan_set(guid):
    return run(['powercfg', '/setactive', guid], timeout=20).returncode == 0


def awake(on):
    """Keeps the PC and the screen on (called by the boost thread, which lives as long as Iconic)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 | 0x2 if on else 0))
    except Exception:
        pass




# ---------------------------------------------------------------- the engine
class Booster:
    """One round (tick) every 1.5 s, from the boost thread of the window. Everything it changes is written down
    in self.session / self.slowed (and in STATE_FILE) so it can be put back."""

    def __init__(self, cfg=None):
        self.cfg = dict(DEFAULTS, **(cfg or {}))
        self.library, self._dirs = [], []
        self.games = {}        # pid -> {'name', 'exe', 'create', 'start', 'prio'}
        self.session = None    # {'plan_before', 'plan_set', 'plan_name', 'awake', 'lowered': {pid: (create, orig, name)}, 'boosted': {}}
        self.slowed = {}       # pid -> {'name', 'create', 'orig', 'since', 'peak'}
        self.over = {}         # pid -> seconds above the balancer threshold
        self.events = deque(maxlen=40)
        self.slowed_total = 0
        self.total = 0.0       # processor in use, %
        self.fg = 0
        self._exe = {}         # (pid, create) -> exe path ('' if unknown)
        self._skip = set()     # (pid, create) of background programs already checked this session
        self._cpu = {}         # (pid, create) -> last cpu time
        self._last = None
        self.ncpu = os.cpu_count() or 1

    # ---- configuration and library
    def set_config(self, cfg):
        self.cfg = dict(DEFAULTS, **(cfg or {}))
        off = {_norm(x) for x in self.cfg['off']}
        self._dirs = [(_norm(g['dir']) + os.sep, g['name']) for g in self.library if _norm(g['dir']) not in off]

    def set_library(self, games):
        self.library = list(games)
        self.set_config(self.cfg)

    def _event(self, key, **kw):
        self.events.append((time.time(), key, kw))

    # ---- which running programs are games
    def _game_name(self, pid, name, create, windows):
        if not self._dirs and not self.cfg['extra']:
            return None
        key = (pid, create)
        exe = self._exe.get(key)
        if exe is None:
            exe = self._exe[key] = exe_of(pid)
        if not exe:
            return None
        ne = _norm(exe)
        if any(_norm(x) == ne for x in self.cfg['extra']):
            return os.path.splitext(os.path.basename(exe))[0]
        low = name.lower()
        if any(x in low for x in NOT_GAME_EXE):
            return None
        for d, gname in self._dirs:
            if ne.startswith(d):
                return gname if pid in windows else None
        return None

    # ---- one round
    def tick(self):
        now = time.time()
        dt = 1.5 if self._last is None else max(0.2, min(10.0, now - self._last))
        first = self._last is None
        self._last = now
        on = bool(self.cfg['on'])
        plist = procs()
        alive = {(pid, c) for pid, _, c, _, _ in plist}
        for d in (self._exe, self._cpu):
            for k in [k for k in d if k not in alive]:
                del d[k]
        self._skip &= alive
        self.fg = foreground_pid()

        # processor use of each program since the last round (% of the whole processor)
        cpu, busy = {}, 0
        for pid, _, c, t, _ in plist:
            prev = self._cpu.get((pid, c))
            self._cpu[(pid, c)] = t
            if prev is not None and not first:
                d = max(0, t - prev)
                busy += d
                cpu[pid] = 100.0 * d / (dt * 1e7 * self.ncpu)
        self.total = 0.0 if first else min(100.0, 100.0 * busy / (dt * 1e7 * self.ncpu))

        # games started and closed
        if on:
            known = {(pid, g['create']) for pid, g in self.games.items()}
            windows = window_pids()
            for pid, name, create, _, sess in plist:
                if sess == 0 or (pid, create) in known:
                    continue
                gname = self._game_name(pid, name, create, windows)
                if gname:
                    self._start_game(pid, name, create, gname)
        for pid in [pid for pid, g in self.games.items() if (pid, g['create']) not in alive]:
            g = self.games.pop(pid)
            self._event('game_off', game=g['name'], minutes=max(1, round((now - g['start']) / 60.0)))
        if not on and self.games:
            self._stop_games(alive)

        # the session: from the first game started to the last one closed
        if self.games and on:
            if self.session is None:
                self._begin()
            self._update_session(plist)
        elif self.session is not None:
            self._end(alive)
            self._event('session_end')

        self._balance(plist, cpu, dt)
        return self.status()

    def _start_game(self, pid, name, create, gname):
        g = {'name': gname, 'exe': name, 'create': create, 'start': time.time(), 'prio': 'none'}
        self.games[pid] = g
        self._event('game_on', game=gname)
        if pid in self.slowed:
            self.slowed.pop(pid)
        target = PRIORITY.get(self.cfg['priority'])
        if target:
            ok = set_prio(pid, target)
            g['prio'] = self.cfg['priority'] if ok else ('protected' if ok is False else 'none')
            if ok:
                no_throttle(pid)
            elif ok is False:
                self._event('protected', game=gname)

    def _stop_games(self, alive):
        """Boost turned off with a game open: the game goes back to normal priority."""
        for pid, g in list(self.games.items()):
            if g['prio'] in PRIORITY and (pid, g['create']) in alive and get_prio(pid) == PRIORITY[g['prio']]:
                set_prio(pid, NORMAL)
        self.games.clear()

    # ---- power plan, awake, background and streaming programs
    def _begin(self):
        self.session = {'plan_before': '', 'plan_set': '', 'plan_name': '', 'awake': False, 'lowered': {}, 'boosted': {},
                        'no_plan_told': False}
        self._skip = set()
        self._apply_power()
        self._save()

    def _apply_power(self):
        s = self.session
        if self.cfg['power'] and not s['plan_set'] and not s['plan_name'] and not s['no_plan_told']:
            try:
                cur = plan_active()
                all_plans = plans()
                best = next((g for g, n in all_plans.items() if 'Iconic Ultimate' in n), None) or (
                    HIGH_PERFORMANCE if HIGH_PERFORMANCE in all_plans else None)
                if best and best == cur:
                    s['plan_name'] = all_plans.get(best, '')      # already the fastest: nothing to put back later
                elif best and plan_set(best):
                    s.update(plan_before=cur, plan_set=best, plan_name=all_plans.get(best, ''))
                    self._event('plan_on', plan=s['plan_name'])
                else:
                    s['no_plan_told'] = True
                    self._event('no_plan')
            except Exception as e:
                s['no_plan_told'] = True
                write_log('boost power plan: %s' % e)
        elif not self.cfg['power'] and (s['plan_set'] or s['plan_name']):
            self._plan_back()
        if bool(self.cfg['awake']) != s['awake']:
            s['awake'] = bool(self.cfg['awake'])
            awake(s['awake'])

    def _plan_back(self):
        s = self.session
        try:
            if s['plan_set'] and s['plan_before'] and plan_active() == s['plan_set']:   # unless you changed it meanwhile
                plan_set(s['plan_before'])
                self._event('plan_back', plan=plans().get(s['plan_before'], s['plan_before']))
        except Exception as e:
            write_log('boost plan back: %s' % e)
        s['plan_set'] = s['plan_before'] = s['plan_name'] = ''

    def _update_session(self, plist):
        s = self.session
        self._apply_power()
        changed, lowered, boosted = False, [], []
        for pid, name, create, _, sess in plist:
            low = name.lower()
            for kind, d, applied, want, names, out in (('low', s['lowered'], BELOW, self.cfg['background'], BACKGROUND, lowered),
                                                       ('up', s['boosted'], ABOVE, self.cfg['stream'], STREAMING, boosted)):
                rec = d.get(pid)
                if rec and rec[0] != create:          # same pid, another program
                    d.pop(pid)
                    rec = None
                if rec:
                    if not want or (kind == 'low' and pid == self.fg):
                        if get_prio(pid) == applied:
                            set_prio(pid, rec[1])
                        d.pop(pid)
                        changed = True
                    continue
                if (not want or low not in names or sess == 0 or pid in self.games or pid in self.slowed
                        or (kind == 'low' and pid == self.fg) or (pid, create, kind) in self._skip):
                    continue
                self._skip.add((pid, create, kind))
                if get_prio(pid) == NORMAL and set_prio(pid, applied):
                    d[pid] = (create, NORMAL, name)
                    out.append(name)
                    changed = True
        if lowered:
            self._event('lowered', apps=', '.join(sorted(set(lowered), key=str.lower)))
        if boosted:
            self._event('streaming', apps=', '.join(sorted(set(boosted), key=str.lower)))
        if changed:
            self._save()

    def _end(self, alive):
        s = self.session
        for d, applied in ((s['lowered'], BELOW), (s['boosted'], ABOVE)):
            for pid, (create, orig, _) in d.items():
                if (pid, create) in alive and get_prio(pid) == applied:
                    set_prio(pid, orig)
        self._plan_back()
        if s['awake']:
            awake(False)
        self.session = None
        self._skip = set()
        self._save()

    # ---- balancer
    def _balance(self, plist, cpu, dt):
        if not self.cfg['balancer'] and not self.slowed:
            return
        info = {pid: (name, create, sess) for pid, name, create, _, sess in plist}
        changed = False
        now = time.time()
        # programs slowed down before: their priority comes back when they calm down
        for pid, r in list(self.slowed.items()):
            cur = info.get(pid)
            if cur is None or cur[1] != r['create']:
                self.slowed.pop(pid)
                changed = True
                continue
            c = cpu.get(pid, 0.0)
            r['peak'] = max(r['peak'], c)
            if get_prio(pid) != BELOW:          # someone else changed it: not Iconic's business any more
                self.slowed.pop(pid)
                changed = True
            elif not self.cfg['balancer'] or pid == self.fg or pid in self.games or (c < CALM and now - r['since'] >= HOLD_MIN):
                set_prio(pid, r['orig'])
                self.slowed.pop(pid)
                self._event('restored', app=r['name'])
                changed = True
        if self.cfg['balancer']:
            me = os.getpid()
            lowered = self.session['lowered'] if self.session else {}
            for pid, c in cpu.items():
                name, create, sess = info[pid]
                if (self.total < TOTAL_BUSY or c < PROC_BUSY or pid in self.slowed or pid <= 4 or pid == me or sess == 0
                        or pid == self.fg or pid in self.games or pid in lowered or name.lower() in SYSTEM):
                    self.over.pop(pid, None)
                    continue
                self.over[pid] = self.over.get(pid, 0.0) + dt
                if self.over[pid] < BUSY_FOR:
                    continue
                self.over.pop(pid, None)
                if get_prio(pid) == NORMAL and set_prio(pid, BELOW):
                    self.slowed[pid] = {'name': name, 'create': create, 'orig': NORMAL, 'since': now, 'peak': c}
                    self.slowed_total += 1
                    self._event('slowed', app=name, cpu=round(c))
                    changed = True
            for pid in [pid for pid in self.over if pid not in info]:
                self.over.pop(pid)
        if changed:
            self._save()

    # ---- give everything back (Boost off, Restore everything, Iconic closing)
    def release(self):
        try:
            alive = {(pid, c) for pid, _, c, _, _ in procs()}
        except Exception:
            alive = set()
        if self.games:
            self._stop_games(alive)
        if self.session is not None:
            self._end(alive)
        for pid, r in list(self.slowed.items()):
            if (pid, r['create']) in alive and get_prio(pid) == BELOW:
                set_prio(pid, r['orig'])
        self.slowed.clear()
        self._save()

    # ---- state file, to put things back after a crash
    def _save(self):
        data = {}
        if self.session:
            s = self.session
            data.update(plan_before=s['plan_before'], plan_set=s['plan_set'],
                        lowered=[[pid, c, o, BELOW] for pid, (c, o, _) in s['lowered'].items()],
                        boosted=[[pid, c, o, ABOVE] for pid, (c, o, _) in s['boosted'].items()])
        if self.slowed:
            data.setdefault('lowered', []).extend([pid, r['create'], r['orig'], BELOW] for pid, r in self.slowed.items())
        try:
            if data:
                with open(STATE_FILE, 'w', encoding='utf-8') as f:
                    json.dump(data, f)
            elif os.path.exists(STATE_FILE):
                os.remove(STATE_FILE)
        except OSError:
            pass

    def recover(self):
        """At start: if Iconic was closed during a game, put back the power plan and the priorities it changed."""
        try:
            with open(STATE_FILE, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
        try:
            if data.get('plan_set') and data.get('plan_before') and plan_active() == data['plan_set']:
                plan_set(data['plan_before'])
            alive = {(pid, c) for pid, _, c, _, _ in procs()}
            for pid, c, orig, applied in data.get('lowered', []) + data.get('boosted', []):
                if (pid, c) in alive and get_prio(pid) == applied:
                    set_prio(pid, orig)
            self._event('recovered')
        except Exception as e:
            write_log('boost recover: %s' % e)
        try:
            os.remove(STATE_FILE)
        except OSError:
            pass
        return True

    # ---- what the page shows
    def status(self):
        now = time.time()
        s = self.session or {}
        return {
            'on': bool(self.cfg['on']),
            'total': round(self.total),
            'games': [{'name': g['name'], 'exe': g['exe'], 'minutes': int((now - g['start']) // 60), 'prio': g['prio']}
                      for g in self.games.values()],
            'plan': s.get('plan_name', ''),
            'awake': bool(s.get('awake')),
            'lowered': sorted({r[2] for r in s.get('lowered', {}).values()}, key=str.lower),
            'boosted': sorted({r[2] for r in s.get('boosted', {}).values()}, key=str.lower),
            'slowed': [{'name': r['name'], 'cpu': round(r['peak']), 'seconds': int(now - r['since'])} for r in self.slowed.values()],
            'slowed_total': self.slowed_total,
            'events': list(self.events),
            'library': len(self.library),
        }
