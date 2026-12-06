# NVIDIA "potato" textures: driver settings in the game's NVIDIA profile (like NVIDIA Profile Inspector), through NVAPI.
# A high texture LOD bias makes the driver use the smallest, blurriest textures: flat colors, more visibility, a few FPS more.
# The previous values are saved in %APPDATA%\Iconic\game_backups\nvidia_<game>.json and put back by restore().
import os, json, ctypes
from ctypes import c_void_p, c_uint32, c_int, c_uint8, c_uint16, byref, POINTER, Structure
from .system import DATA_DIR

LOD_BIAS = 0x00738E8F          # Texture filtering - LOD Bias (DX)
NEG_LOD = 0x0019BB68           # Texture filtering - Negative LOD bias: 0 allow, 1 clamp
TRANSP_SS = 0x10D48A85         # Antialiasing - Transparency Supersampling
POTATO = {LOD_BIAS: 0x45, NEG_LOD: 1, TRANSP_SS: 0x8}
BACKUPS = os.path.join(DATA_DIR, 'game_backups')
NOT_FOUND = -160               # NVAPI_SETTING_NOT_FOUND: the profile does not set it (driver default)

_UNI = c_uint16 * 2048


class _App(Structure):
    _fields_ = [('version', c_uint32), ('isPredefined', c_uint32), ('appName', _UNI), ('userFriendlyName', _UNI),
                ('launcher', _UNI), ('fileInFolder', _UNI), ('flags', c_uint32), ('commandLine', _UNI)]


class _Setting(Structure):
    _fields_ = [('version', c_uint32), ('settingName', _UNI), ('settingId', c_uint32), ('settingType', c_uint32),
                ('settingLocation', c_uint32), ('isCurrentPredefined', c_uint32), ('isPredefinedValid', c_uint32),
                ('predefined', c_uint8 * 4100), ('current', c_uint8 * 4100)]


class NvError(Exception):
    pass


class _Api:
    def __init__(self):
        nv = ctypes.CDLL('nvapi64.dll')
        qi = nv.nvapi_QueryInterface
        qi.restype = c_void_p
        qi.argtypes = [c_uint32]

        def fn(i, *args):
            p = qi(i)
            if not p:
                raise NvError('NVAPI function %08X missing' % i)
            return ctypes.CFUNCTYPE(c_int, *args)(p)
        self.init = fn(0x0150E828)
        self.create = fn(0x0694D52E, POINTER(c_void_p))
        self.load = fn(0x375DBD6B, c_void_p)
        self.save = fn(0xFCBC7E14, c_void_p)
        self.destroy = fn(0xDAD9CFF8, c_void_p)
        self.find_app = fn(0xEEE566B2, c_void_p, ctypes.c_wchar_p, POINTER(c_void_p), POINTER(_App))
        self.get = fn(0x73BF8338, c_void_p, c_void_p, c_uint32, POINTER(_Setting))
        self.set = fn(0x577DD202, c_void_p, c_void_p, POINTER(_Setting))
        self.delete = fn(0xE4A26362, c_void_p, c_void_p, c_uint32)
        if self.init() != 0:
            raise NvError('no NVIDIA driver')


_api = None


def _get_api():
    global _api
    if _api is None:
        _api = _Api()
    return _api


def available():
    """True on a PC with an NVIDIA graphics card and driver."""
    try:
        _get_api()
        return True
    except Exception:
        return False


class _Session:
    def __enter__(self):
        self.a = _get_api()
        self.h = c_void_p()
        if self.a.create(byref(self.h)) != 0 or self.a.load(self.h) != 0:
            raise NvError('cannot read the NVIDIA settings')
        return self

    def __exit__(self, *exc):
        self.a.destroy(self.h)

    def profile(self, exes):
        for exe in exes:
            app = _App()
            app.version = ctypes.sizeof(_App) | (4 << 16)
            prof = c_void_p()
            if self.a.find_app(self.h, exe, byref(prof), byref(app)) == 0 and prof.value:
                return prof
        raise NvError('the NVIDIA driver has no profile for this game')

    def value(self, prof, sid):
        st = _Setting()
        st.version = ctypes.sizeof(_Setting) | (1 << 16)
        r = self.a.get(self.h, prof, sid, byref(st))
        if r == NOT_FOUND:
            return None
        if r != 0:
            raise NvError('cannot read setting %08X (%d)' % (sid, r))
        return int.from_bytes(bytes(st.current)[:4], 'little')

    def write(self, prof, sid, val):
        if val is None:
            r = self.a.delete(self.h, prof, sid)
            if r not in (0, NOT_FOUND):
                raise NvError('cannot reset setting %08X (%d)' % (sid, r))
            return
        st = _Setting()
        st.version = ctypes.sizeof(_Setting) | (1 << 16)
        st.settingId = sid
        st.settingType = 0     # DWORD
        st.current[:4] = list(int(val).to_bytes(4, 'little'))
        r = self.a.set(self.h, prof, byref(st))
        if r != 0:
            raise NvError('cannot change setting %08X (%d)' % (sid, r))

    def commit(self):
        r = self.a.save(self.h)
        if r != 0:
            raise NvError('Windows did not let Iconic save the NVIDIA settings (%d): open Iconic as administrator' % r)


def _backup_file(gid):
    return os.path.join(BACKUPS, 'nvidia_%s.json' % gid)


def is_on(game):
    """True when the potato textures are set in the game's NVIDIA profile."""
    try:
        with _Session() as s:
            prof = s.profile(game['process'])
            return all(s.value(prof, k) == v for k, v in POTATO.items())
    except Exception:
        return False


def apply(game):
    with _Session() as s:
        prof = s.profile(game['process'])
        path = _backup_file(game['id'])
        if not os.path.exists(path):      # keep the very first original values
            old = {'%08X' % k: s.value(prof, k) for k in POTATO}
            os.makedirs(BACKUPS, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(old, f)
        for k, v in POTATO.items():
            s.write(prof, k, v)
        s.commit()


def restore(game):
    """Puts back the values saved before apply() (or the driver defaults). Returns False if there was nothing to do."""
    path = _backup_file(game['id'])
    try:
        with open(path, encoding='utf-8') as f:
            old = {int(k, 16): v for k, v in json.load(f).items()}
    except Exception:
        old = None
    with _Session() as s:
        prof = s.profile(game['process'])
        if old is None:
            if not any(s.value(prof, k) == v for k, v in POTATO.items()):
                return False
            old = {k: None for k in POTATO}
        for k, v in old.items():
            s.write(prof, k, v)
        s.commit()
    try:
        os.remove(path)
    except Exception:
        pass
    return True
