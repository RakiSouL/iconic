# Windows helpers: data folder, log, commands, registry, theme of Windows, process priority.
import os, sys, time, subprocess, ctypes, traceback

try:
    import winreg
except ImportError:  # only for tests outside Windows
    winreg = None

DATA_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'Iconic')
LOG_FILE = os.path.join(DATA_DIR, 'log.txt')
ERROR_FILE = os.path.join(DATA_DIR, 'errors.txt')
os.makedirs(DATA_DIR, exist_ok=True)
NOWINDOW = 0x08000000


def run(cmd, check=False, timeout=None):
    p = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=timeout,
                       creationflags=NOWINDOW if os.name == 'nt' else 0)
    if check and p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or 'exit code %d' % p.returncode).strip()[:300])
    return p


def write_log(line):
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write('%s  %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), line))
    except Exception:
        pass


def log_error(where):
    """Writes the current exception to errors.txt (Settings > Data > Open folder)."""
    try:
        with open(ERROR_FILE, 'a', encoding='utf-8') as f:
            f.write('%s %s\n%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), where, traceback.format_exc()))
    except Exception:
        pass


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def set_priority(low):
    try:
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000 if low else 0x20)
    except Exception:
        pass


# ---------------------------------------------------------------- registry
def _split(path):
    hive, _, sub = path.partition('\\')
    return {'HKLM': winreg.HKEY_LOCAL_MACHINE, 'HKCU': winreg.HKEY_CURRENT_USER}[hive], sub


def reg_get(path, name):
    hive, sub = _split(path)
    try:
        with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as k:
            v, t = winreg.QueryValueEx(k, name)
            return True, v, t
    except OSError:
        return False, None, None


def reg_set(path, name, value, typ):
    hive, sub = _split(path)
    with winreg.CreateKeyEx(hive, sub, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def reg_del_value(path, name):
    hive, sub = _split(path)
    try:
        with winreg.OpenKey(hive, sub, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def key_exists(path):
    hive, sub = _split(path)
    try:
        with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ):
            return True
    except OSError:
        return False


def reg_type(name):
    return winreg.REG_DWORD if name == 'DWord' else winreg.REG_SZ


# ---------------------------------------------------------------- Windows look
def windows_light():
    try:
        ok, v, _ = reg_get(r'HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize', 'AppsUseLightTheme')
        return bool(ok and int(v) == 1)
    except Exception:
        return False


def windows_accent():
    try:
        ok, v, _ = reg_get(r'HKCU\Software\Microsoft\Windows\DWM', 'AccentColor')
        if ok:
            v = int(v) & 0xFFFFFFFF
            return '#%02X%02X%02X' % (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
        ok, v, _ = reg_get(r'HKCU\Software\Microsoft\Windows\DWM', 'ColorizationColor')
        if ok:
            return '#%06X' % (int(v) & 0xFFFFFF)
    except Exception:
        pass
    return None


def windows_language():
    """Two-letter code of the Windows display language (e.g. 'it')."""
    try:
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x09: 'en', 0x10: 'it', 0x0A: 'es', 0x0C: 'fr', 0x07: 'de'}.get(lid, 'en')
    except Exception:
        return 'en'


# ---------------------------------------------------------------- folders
def documents_dir():
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def steam_dir():
    if winreg is not None:
        ok, v, _ = reg_get(r'HKCU\Software\Valve\Steam', 'SteamPath')
        if ok and v:
            return os.path.normpath(v)
    for p in (r'C:\Program Files (x86)\Steam', r'C:\Program Files\Steam'):
        if os.path.isdir(p):
            return p
    return r'C:\Program Files (x86)\Steam'


def open_folder(path):
    try:
        if os.path.isfile(path):
            subprocess.Popen('explorer /select,"%s"' % path)
        elif os.path.isdir(path):
            os.startfile(path)
    except Exception:
        log_error('open_folder')


def frozen():
    return getattr(sys, 'frozen', False)
