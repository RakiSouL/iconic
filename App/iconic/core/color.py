# Screen color filter through the Windows Magnification API (works with any graphics card).
import ctypes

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


class ColorEngine:
    def __init__(self):
        self.lib, self.ready = None, False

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

    def apply(self, sat=100, bri=0, con=100, temp=0):
        if not self._init():
            return False
        m = color_matrix(sat, bri, con, temp)
        arr = (ctypes.c_float * 25)(*[v for row in m for v in row])
        return bool(self.lib.MagSetFullscreenColorEffect(ctypes.byref(arr)))

    def reset(self):
        if self.ready:
            self.apply(100, 0, 100, 0)

    def shutdown(self):
        if self.ready:
            try:
                self.apply(100, 0, 100, 0)
                self.lib.MagUninitialize()
            except Exception:
                pass
            self.ready = False
