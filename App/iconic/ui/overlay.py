# Crosshair drawing: the transparent always-on-top overlay and the preview on the Crosshair page.
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QLinearGradient
from PySide6.QtWidgets import QApplication, QWidget
from ..core.crosshair import CROSS_DEFAULT


def draw_crosshair(p, cfg, cx, cy):
    col = QColor(cfg['color'])
    col.setAlphaF(max(0.05, min(1.0, cfg['opacity'] / 100.0)))
    out = QColor(0, 0, 0, int(col.alpha() * 0.9))
    size, th, gap, style = cfg['size'], cfg['thickness'], cfg['gap'], cfg['style']
    rot = cfg.get('rotation', 0)
    p.save()
    p.translate(round(cx), round(cy))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, bool(rot) or style in ('circle', 'chevron') or bool(cfg.get('ring')))
    if rot:
        p.rotate(rot)
    half = th / 2.0

    def bar(x, y, w, h):
        if cfg['outline']:
            p.fillRect(QRectF(x - 1, y - 1, w + 2, h + 2), out)
        p.fillRect(QRectF(x, y, w, h), col)

    def line(x1, y1, x2, y2):
        if cfg['outline']:
            pen = QPen(out, th + 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        pen = QPen(col, th)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def ring(r, w):
        p.setBrush(Qt.BrushStyle.NoBrush)
        if cfg['outline']:
            p.setPen(QPen(out, w + 2))
            p.drawEllipse(QPointF(0, 0), r, r)
        p.setPen(QPen(col, w))
        p.drawEllipse(QPointF(0, 0), r, r)

    if style in ('cross', 'tee'):
        bar(-gap - size, -half, size, th)
        bar(gap, -half, size, th)
        bar(-half, gap, th, size)
        if style == 'cross':
            bar(-half, -gap - size, th, size)
    elif style == 'chevron':
        k = size * 0.7
        line(0, gap, -k, gap + k)
        line(0, gap, k, gap + k)
    elif style == 'square':
        s = size / 2.0 + gap
        bar(-s, -s, 2 * s, th)
        bar(-s, s - th, 2 * s, th)
        bar(-s, -s, th, 2 * s)
        bar(s - th, -s, th, 2 * s)
    elif style == 'circle':
        ring(size / 2.0 + gap, th)
    elif style == 'dot':
        d = max(3.0, size / 2.0)
        bar(-d / 2, -d / 2, d, d)
    if cfg.get('ring') and style != 'circle':
        ring(cfg['ring_size'], cfg['ring_thick'])
    if cfg.get('dot') and style != 'dot':
        d = cfg['dot_size']
        bar(-d / 2.0, -d / 2.0, d, d)
    p.restore()


def overlay_extent(cfg):
    e = max(cfg['size'] + cfg['gap'] + cfg['thickness'], cfg['size'] / 2.0 + cfg['gap'] + cfg['thickness'])
    if cfg.get('ring'):
        e = max(e, cfg['ring_size'] + cfg['ring_thick'])
    return int(e * 1.45 + 10)


class CrosshairOverlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool |
                         Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.cfg = dict(CROSS_DEFAULT)

    def update_cfg(self, cfg):
        self.cfg = dict(CROSS_DEFAULT, **cfg)
        n = 2 * overlay_extent(self.cfg)
        self.resize(n, n)
        screens = QApplication.screens()
        i = self.cfg.get('screen', 0)
        scr = screens[i] if 0 <= i < len(screens) else QApplication.primaryScreen()
        g = scr.geometry()
        self.move(int(g.center().x() - n / 2 + self.cfg['ox']), int(g.center().y() - n / 2 + self.cfg['oy']))
        self.update()

    def paintEvent(self, e):
        draw_crosshair(QPainter(self), self.cfg, self.width() / 2.0, self.height() / 2.0)


class CrossPreview(QWidget):
    BG = {'dark': ('#3A4252', '#1F242E'), 'light': ('#E2E5EA', '#CBD0D8'), 'green': ('#5A8F45', '#3D6B2E')}

    def __init__(self):
        super().__init__()
        self.cfg = dict(CROSS_DEFAULT)
        self.bg = 'dark'
        self.setMinimumSize(300, 190)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a, b = self.BG[self.bg]
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor(a))
        g.setColorAt(1, QColor(b))
        p.setBrush(QBrush(g))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 14, 14)
        draw_crosshair(p, self.cfg, self.width() / 2.0, self.height() / 2.0)
