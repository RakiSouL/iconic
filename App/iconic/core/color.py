# Screen color filter. All screens: Windows Magnification API (works with any graphics card).
# One screen: the monitor's gamma ramp (brightness, contrast and temperature; no vibrance).
import ctypes
from ctypes import wintypes as wt

PRESETS = {'neutral': {'sat': 100, 'bri': 0, 'con': 100, 'temp': 0}, 'vivid': {'sat': 130, 'bri': 0, 'con': 105, 'temp': 0},
           'competitive': {'sat': 150, 'bri': 4, 'con': 110, 'temp': 0}, 'cinema': {'sat': 95, 'bri': -3, 'con': 110, 'temp': 6}}
PRESET_NAMES = {'neutral': 'Neutral', 'vivid': 'Vivid', 'competitive': 'Competitive', 'cinema': 'Cinema'}


def color_matrix(sat=100, bri=0, con=100, temp=0):
    s, c = max(0.0, sat / 100.0), max(0.3, con / 100.0)
    b, t = max(-0.3, min(0.3, bri / 100.0)), max(-0.3, min(0.3, temp / 100.0))
    w = (0.299, 0.587, 0.114)
    gains = ((1 + t) * c, c, (1 - t) * c)
    m = [[0.0] * 5 for _ in range(5)]
    for i in range(3):
        for j in range(3):
            m[i][j] = ((1 - s) * w[i] + (s if i == j else 0.0)) * gains[j]
    for j in range(3):
        m[4][j] = 0.5 - 0.5 * c + b
    m[3][3] = 1.0
    m[4][4] = 1.0
    return m


class _MonInfo(ctypes.Structure):
    _fields_ = [('cb', wt.DWORD), ('rc', wt.RECT), ('work', wt.RECT), ('flags', wt.DWORD), ('device', wt.WCHAR * 32)]


def monitor_device(hmon):
    """GDI device name (like DISPLAY1) of a monitor handle, '' if unknown."""
    try:
        u = ctypes.windll.user32
        u.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.c_void_p]
        m = _MonInfo()
        m.cb = ctypes.sizeof(_MonInfo)
        return m.device if u.GetMonitorInfoW(wt.HMONITOR(int(hmon)), ctypes.byref(m)) else ''
    except Exception:
        return ''


def monitors():
    """[(device, width, height, primary)] of the connected monitors, in Windows order."""
    out = []
    try:
        u = ctypes.windll.user32
        proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
        u.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.c_void_p]
        u.EnumDisplayMonitors.argtypes = [wt.HDC, ctypes.c_void_p, proto, wt.LPARAM]

        def cb(h, _dc, _rc, _lp):
            m = _MonInfo()
            m.cb = ctypes.sizeof(_MonInfo)
            if u.GetMonitorInfoW(h, ctypes.byref(m)):
                out.append((m.device, m.rc.right - m.rc.left, m.rc.bottom - m.rc.top, bool(m.flags & 1)))
            return True
        u.EnumDisplayMonitors(None, None, proto(cb), 0)
    except Exception:
        pass
    return sorted(out, key=lambda x: (len(x[0]), x[0]))


_Ramp = (wt.WORD * 256) * 3


def gamma_ramp(bri=0, con=100, temp=0):
    c = max(0.3, con / 100.0)
    b, t = max(-0.3, min(0.3, bri / 100.0)), max(-0.3, min(0.3, temp / 100.0))
    r = _Ramp()
    for ch, gain in enumerate((1 + t, 1.0, 1 - t)):
        for i in range(256):
            v = ((i / 255.0 - 0.5) * c + 0.5 + b) * gain
            r[ch][i] = int(max(0, min(65535, round(v * 65535))))
    return r


class _Gamma:
    """Per-monitor gamma ramps; keeps the original of every screen it touched to put it back."""
    def __init__(self):
        self.orig = {}
        try:
            self.gdi = ctypes.windll.gdi32
            self.gdi.CreateDCW.restype = wt.HDC
            self.gdi.CreateDCW.argtypes = [wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_void_p]
            self.gdi.GetDeviceGammaRamp.argtypes = [wt.HDC, ctypes.c_void_p]
            self.gdi.SetDeviceGammaRamp.argtypes = [wt.HDC, ctypes.c_void_p]
            self.gdi.DeleteDC.argtypes = [wt.HDC]
        except Exception:
            self.gdi = None

    def _call(self, device, fn, ramp):
        if not self.gdi:
            return False
        dc = self.gdi.CreateDCW('DISPLAY', device, None, None)
        if not dc:
            return False
        try:
            return bool(fn(dc, ctypes.byref(ramp)))
        finally:
            self.gdi.DeleteDC(dc)

    def set(self, device, ramp):
        if device not in self.orig:
            o = _Ramp()
            self.orig[device] = o if self._call(device, self.gdi.GetDeviceGammaRamp if self.gdi else None, o) else gamma_ramp()
        return self._call(device, self.gdi.SetDeviceGammaRamp if self.gdi else None, ramp)

    def restore(self, keep=None):
        for d in list(self.orig):
            if d != keep:
                self._call(d, self.gdi.SetDeviceGammaRamp, self.orig.pop(d))


class ColorEngine:
    def __init__(self):
        self.lib, self.ready = None, False
        self.gamma = _Gamma()

    def _init(self):
        if self.ready:
            return True
        try:
            self.lib = ctypes.windll.Magnification
            self.lib.MagInitialize.restype = ctypes.c_int
            self.lib.MagSetFullscreenColorEffect.restype = ctypes.c_int
            self.ready = bool(self.lib.MagInitialize())
        except Exception:
            self.ready = False
        return self.ready

    def _mag(self, sat, bri, con, temp):
        if not self._init():
            return False
        m = color_matrix(sat, bri, con, temp)
        arr = (ctypes.c_float * 25)(*[v for row in m for v in row])
        return bool(self.lib.MagSetFullscreenColorEffect(ctypes.byref(arr)))

    def apply(self, sat=100, bri=0, con=100, temp=0, monitor='all'):
        """monitor: 'all' or a GDI device name (that screen only, vibrance not available)."""
        if not monitor or monitor == 'all' or monitor not in [m[0] for m in monitors()]:
            self.gamma.restore()
            return self._mag(sat, bri, con, temp)
        if self.ready:
            self._mag(100, 0, 100, 0)
        self.gamma.restore(keep=monitor)
        return self.gamma.set(monitor, gamma_ramp(bri, con, temp))

    def reset(self):
        self.gamma.restore()
        if self.ready:
            self._mag(100, 0, 100, 0)

    def shutdown(self):
        self.gamma.restore()
        if self.ready:
            try:
                self._mag(100, 0, 100, 0)
                self.lib.MagUninitialize()
            except Exception:
                pass
            self.ready = False
