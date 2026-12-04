# Mouse and keyboard through SendInput, plus the engines of the auto clicker, the macros and the macro recorder.
import ctypes, time, random, threading
from ctypes import wintypes
from ..lang import tr, number

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wintypes.DWORD), ('wParamL', wintypes.WORD), ('wParamH', wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ('u',)
    _fields_ = [('type', wintypes.DWORD), ('u', _U)]


# ---------------------------------------------------------------- key names (stored in settings) <-> virtual keys
KEYS = {}
for _c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789':
    KEYS[_c] = ord(_c)
for _i in range(1, 25):
    KEYS['F%d' % _i] = 0x6F + _i
for _i in range(10):
    KEYS['Num %d' % _i] = 0x60 + _i
KEYS.update({'Space': 0x20, 'Enter': 0x0D, 'Tab': 0x09, 'Esc': 0x1B, 'Backspace': 0x08, 'Delete': 0x2E, 'Insert': 0x2D,
             'Home': 0x24, 'End': 0x23, 'Page Up': 0x21, 'Page Down': 0x22, 'Up': 0x26, 'Down': 0x28, 'Left': 0x25,
             'Right': 0x27, 'Shift': 0x10, 'Ctrl': 0x11, 'Alt': 0x12, 'Win': 0x5B, 'Caps Lock': 0x14, 'Num Lock': 0x90,
             'Scroll Lock': 0x91, 'Pause': 0x13, 'Print Screen': 0x2C, 'Num *': 0x6A, 'Num +': 0x6B, 'Num -': 0x6D,
             'Num .': 0x6E, 'Num /': 0x6F, ';': 0xBA, '=': 0xBB, ',': 0xBC, '-': 0xBD, '.': 0xBE, '/': 0xBF, '`': 0xC0,
             '[': 0xDB, '\\': 0xDC, ']': 0xDD, "'": 0xDE, '<': 0xE2,
             'Mouse left': 0x01, 'Mouse right': 0x02, 'Mouse middle': 0x04, 'Mouse 4': 0x05, 'Mouse 5': 0x06})
VK_NAMES = {}
for _n, _v in KEYS.items():
    VK_NAMES.setdefault(_v, _n)
VK_NAMES.update({0xA0: 'Shift', 0xA1: 'Shift', 0xA2: 'Ctrl', 0xA3: 'Ctrl', 0xA4: 'Alt', 0xA5: 'Alt', 0x5C: 'Win'})
MODIFIERS = ('Ctrl', 'Shift', 'Alt', 'Win')
MOUSE_KEYS = ('Mouse left', 'Mouse right', 'Mouse middle', 'Mouse 4', 'Mouse 5')
HOTKEY_FORBIDDEN = ('Mouse left', 'Mouse right', 'Esc')
EXTENDED = {0x26, 0x28, 0x25, 0x27, 0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x5B, 0x5C, 0x6F, 0x90, 0x2C}
WORDS = ('Space', 'Enter', 'Delete', 'Insert', 'Home', 'End', 'Page Up', 'Page Down', 'Up', 'Down', 'Left', 'Right',
         'Caps Lock', 'Num Lock', 'Scroll Lock', 'Pause', 'Print Screen', 'Mouse left', 'Mouse right', 'Mouse middle',
         'Mouse 4', 'Mouse 5', 'Ctrl', 'Shift')


def key_label(name):
    """Name shown to the user. Key names are translated as '[key] Delete' so they can differ from the same
    word used elsewhere (the Delete key is 'Canc' in Italian, the Delete button is 'Elimina')."""
    if not name:
        return tr('None')
    if name not in WORDS:
        return name
    t = tr('[key] ' + name)
    return name if t.startswith('[key] ') else t


def combo_label(name, mods=()):
    return ' + '.join([key_label(m) for m in mods] + [key_label(name)])


# ---------------------------------------------------------------- sending input
MOUSE_FLAGS = {'left': (0x2, 0x4), 'right': (0x8, 0x10), 'middle': (0x20, 0x40)}


def send(items):
    arr = (INPUT * len(items))(*items)
    ctypes.windll.user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))


def _mouse(flag, data=0):
    i = INPUT()
    i.type = 0
    i.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flag, 0, 0)
    return i


def _key(vk, down):
    i = INPUT()
    i.type = 1
    sc = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    i.ki = KEYBDINPUT(0, sc, 0x8 | (0 if down else 0x2) | (0x1 if vk in EXTENDED else 0), 0, 0)
    return i


def mouse_button(button='left', act='click', double=False):
    d, u = MOUSE_FLAGS.get(button, MOUSE_FLAGS['left'])
    if act == 'down':
        items = [_mouse(d)]
    elif act == 'up':
        items = [_mouse(u)]
    else:
        items = [_mouse(d), _mouse(u)] * (2 if double else 1)
    send(items)


def key_event(vk, down):
    if vk in (0x01, 0x02, 0x04):        # mouse buttons used as keys in a macro
        mouse_button({1: 'left', 2: 'right', 4: 'middle'}[vk], 'down' if down else 'up')
    elif vk in (0x05, 0x06):            # side buttons (Mouse 4 / Mouse 5)
        send([_mouse(0x80 if down else 0x100, 1 if vk == 0x05 else 2)])
    else:
        send([_key(vk, down)])


def type_text(text):
    for ch in text:
        for up in (0, 2):
            i = INPUT()
            i.type = 1
            i.ki = KEYBDINPUT(0, ord(ch), 0x4 | up, 0, 0)
            send([i])


def scroll(notches):
    send([_mouse(0x0800, int(notches) * 120)])


def move_to(x, y):
    ctypes.windll.user32.SetCursorPos(int(x), int(y))


def cursor_pos():
    p = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def key_down(vk):
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def name_down(name):
    vk = KEYS.get(name or '', 0)
    return bool(vk) and key_down(vk)


def begin_period():
    try:
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass


def end_period():
    try:
        ctypes.windll.winmm.timeEndPeriod(1)
    except Exception:
        pass


def _moved(base, thr):
    x, y = cursor_pos()
    return abs(x - base[0]) > thr or abs(y - base[1]) > thr


def _sleep(sec, stop, base=None, thr=8):
    end = time.perf_counter() + sec
    while True:
        rem = end - time.perf_counter()
        if rem <= 0:
            return True
        if stop.is_set():
            return False
        if base is not None and _moved(base, thr):
            return False
        time.sleep(min(rem, 0.004))


# ---------------------------------------------------------------- auto clicker
def clicker(cfg, stop, st):
    fixed = cfg.get('where') == 'fixed'
    watch = bool(cfg.get('stop_move')) and not fixed
    base = cursor_pos()
    cps = max(0.1, min(100.0, float(cfg.get('cps', 10))))
    interval = 1.0 / cps
    jit = interval * max(0, min(50, int(cfg.get('random', 0)))) / 100.0
    mode = cfg.get('stop', 'never')
    max_clicks = max(1, int(cfg.get('stop_clicks', 100)))
    t_end = time.perf_counter() + max(1, int(cfg.get('stop_secs', 10)))
    n = 0
    while not stop.is_set():
        if watch and _moved(base, 8):
            st['reason'] = tr('Mouse moved')
            return
        if mode == 'clicks' and n >= max_clicks:
            st['reason'] = tr('Done')
            return
        if mode == 'time' and time.perf_counter() >= t_end:
            st['reason'] = tr('Done')
            return
        if fixed:
            move_to(cfg.get('x', 0), cfg.get('y', 0))
        mouse_button(cfg.get('button', 'left'), 'click', bool(cfg.get('double')))
        n += 1
        st['count'] = n
        wait = interval + (random.uniform(-jit, jit) if jit else 0)
        if not _sleep(max(0.001, wait), stop, base if watch else None):
            if not stop.is_set():
                st['reason'] = tr('Mouse moved')
            return


# ---------------------------------------------------------------- macros
STEP_TYPES = ('key', 'click', 'wait', 'text', 'move', 'scroll')
BUTTONS = {'left': 'left', 'right': 'right', 'middle': 'middle'}


def describe(s):
    t = s.get('t')
    if t == 'key':
        combo = combo_label(s.get('k', ''), s.get('mods', []))
        act = s.get('act', 'press')
        if act == 'down':
            return tr('Hold down {key}', key=combo)
        if act == 'up':
            return tr('Release {key}', key=combo)
        return tr('Press {key}', key=combo)
    if t == 'click':
        b = tr({'left': 'Left', 'right': 'Right', 'middle': 'Middle'}.get(s.get('b'), 'Left'))
        act = s.get('act', 'click')
        if act == 'down':
            txt = tr('{button} button down', button=b)
        elif act == 'up':
            txt = tr('{button} button up', button=b)
        else:
            txt = tr('{button} double click', button=b) if s.get('dbl') else tr('{button} click', button=b)
        pos = s.get('pos')
        return txt + (tr(' at {x}, {y}', x=pos[0], y=pos[1]) if pos else '')
    if t == 'wait':
        ms = int(s.get('ms', 100))
        return tr('Wait {n} s', n=number(ms / 1000.0, 2).rstrip('0').rstrip('.,')) if ms >= 1000 else tr('Wait {n} ms', n=ms)
    if t == 'text':
        txt = s.get('s', '')
        return tr('Type "{text}"', text=(txt[:40] + '...') if len(txt) > 40 else txt)
    if t == 'move':
        return tr('Move the mouse to {x}, {y}', x=s.get('x', 0), y=s.get('y', 0))
    if t == 'scroll':
        n = int(s.get('n', 1))
        return tr('Scroll up {n}', n=n) if n > 0 else tr('Scroll down {n}', n=-n)
    return '?'


def _do_step(s, stop, held, speed):
    t = s.get('t')
    if t == 'key':
        vk = KEYS.get(s.get('k', ''), 0)
        mods = [KEYS[m] for m in s.get('mods', []) if m in KEYS]
        act = s.get('act', 'press')
        if not vk:
            return
        if act == 'down':
            for m in mods + [vk]:
                key_event(m, True)
                held.add(m)
        elif act == 'up':
            for m in [vk] + mods[::-1]:
                key_event(m, False)
                held.discard(m)
        else:
            for m in mods + [vk]:
                key_event(m, True)
                held.add(m)
            _sleep(max(1, int(s.get('hold', 30))) / 1000.0 / speed, stop)
            for m in [vk] + mods[::-1]:
                key_event(m, False)
                held.discard(m)
    elif t == 'click':
        pos = s.get('pos')
        if pos:
            move_to(pos[0], pos[1])
        b = s.get('b', 'left')
        act = s.get('act', 'click')
        mouse_button(b, act, bool(s.get('dbl')))
        flag = {'left': 'Mouse left', 'right': 'Mouse right', 'middle': 'Mouse middle'}.get(b)
        if act == 'down':
            held.add(flag)
        elif act == 'up':
            held.discard(flag)
    elif t == 'wait':
        _sleep(max(0, int(s.get('ms', 100))) / 1000.0 / speed, stop)
    elif t == 'text':
        type_text(s.get('s', ''))
    elif t == 'move':
        move_to(s.get('x', 0), s.get('y', 0))
    elif t == 'scroll':
        scroll(int(s.get('n', 1)))


def _release(held):
    for h in list(held):
        try:
            if isinstance(h, str):
                b = {'Mouse left': 'left', 'Mouse right': 'right', 'Mouse middle': 'middle'}[h]
                mouse_button(b, 'up')
            else:
                key_event(h, False)
        except Exception:
            pass
    held.clear()


def run_macro(cfg, stop, st):
    steps = cfg.get('steps') or []
    if not steps:
        st['reason'] = tr('The macro has no steps')
        return
    watch = bool(cfg.get('stop_move'))
    speed = max(0.1, float(cfg.get('speed', 1.0)))
    mode, times = cfg.get('repeat', 'once'), max(1, int(cfg.get('times', 1)))
    held = set()
    loops = 0
    base = cursor_pos()
    try:
        while not stop.is_set():
            for s in steps:
                if stop.is_set():
                    break
                if watch and _moved(base, 8):
                    st['reason'] = tr('Mouse moved')
                    return
                _do_step(s, stop, held, speed)
                if s.get('t') == 'move' or (s.get('t') == 'click' and s.get('pos')):
                    base = cursor_pos()
            loops += 1
            st['count'] = loops
            if mode == 'once' or (mode == 'times' and loops >= times):
                st['reason'] = tr('Done')
                return
            time.sleep(0.001)
    finally:
        _release(held)


# ---------------------------------------------------------------- recorder
REC_KEYS = [v for n, v in KEYS.items() if n not in ('Esc',)]


class Recorder:
    """Watches keyboard and mouse buttons in a background thread and turns what you do into macro steps.
    Esc stops the recording (and is not recorded)."""

    def __init__(self, with_pos=True):
        self.with_pos = with_pos
        self.events = []
        self.stop = threading.Event()
        self.esc = False
        self.t = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.t.start()

    def alive(self):
        return self.t.is_alive()

    def _run(self):
        begin_period()
        try:
            state = {vk: key_down(vk) for vk in REC_KEYS}
            while not self.stop.is_set():
                if key_down(0x1B):
                    self.esc = True
                    break
                now = time.perf_counter()
                for vk in REC_KEYS:
                    d = key_down(vk)
                    if d != state[vk]:
                        state[vk] = d
                        self.events.append(('down' if d else 'up', VK_NAMES.get(vk, ''), now, cursor_pos()))
                time.sleep(0.005)
        finally:
            end_period()

    def steps(self, drop_inside=None):
        return build_steps(self.events, self.with_pos, drop_inside)


def build_steps(events, with_pos=True, drop_inside=None):
    """events: [(down|up, key name, seconds, (x, y))] -> macro steps.
    drop_inside(x, y) -> True for clicks on Iconic itself (the Stop button), which are left out."""
    evs = [e for e in events if e[1]]
    if drop_inside:
        cut = len(evs)
        while cut and evs[cut - 1][1] in MOUSE_KEYS and drop_inside(*evs[cut - 1][3]):
            cut -= 1
        evs = evs[:cut]
    raw, last = [], None
    for act, name, t, pos in evs:
        if last is not None:
            gap = int(round((t - last) * 1000 / 10.0)) * 10
            if gap >= 20:
                raw.append({'t': 'wait', 'ms': gap})
        last = t
        if name in ('Mouse left', 'Mouse right', 'Mouse middle'):
            b = {'Mouse left': 'left', 'Mouse right': 'right', 'Mouse middle': 'middle'}[name]
            raw.append({'t': 'click', 'b': b, 'dbl': False, 'act': act, 'pos': list(pos) if with_pos else None})
        else:
            raw.append({'t': 'key', 'k': name, 'mods': [], 'act': act, 'hold': 30})
    # merge "down, (wait), up" of the same key or button into a single press / click
    out, i = [], 0
    while i < len(raw):
        s = raw[i]
        if s.get('act') == 'down':
            j = i + 1
            hold = 0
            if j < len(raw) and raw[j]['t'] == 'wait':
                hold = raw[j]['ms']
                j += 1
            if j < len(raw) and raw[j].get('act') == 'up' and raw[j]['t'] == s['t'] and raw[j].get('k') == s.get('k') \
                    and raw[j].get('b') == s.get('b') and hold <= 1000:
                if s['t'] == 'key':
                    out.append(dict(s, act='press', hold=max(10, hold or 30)))
                else:
                    out.append(dict(s, act='click'))
                i = j + 1
                continue
        out.append(s)
        i += 1
    return out


# ---------------------------------------------------------------- background job
class Job:
    def __init__(self, fn, cfg):
        self.stop = threading.Event()
        self.status = {'count': 0, 'reason': ''}
        self.cfg = cfg
        self.t = threading.Thread(target=self._run, args=(fn,), daemon=True)
        self.t.start()

    def _run(self, fn):
        begin_period()
        try:
            fn(self.cfg, self.stop, self.status)
        except Exception as e:
            self.status['reason'] = tr('Error: {msg}', msg=e)
        finally:
            end_period()
            if not self.status['reason']:
                self.status['reason'] = tr('Stopped')

    def alive(self):
        return self.t.is_alive()
