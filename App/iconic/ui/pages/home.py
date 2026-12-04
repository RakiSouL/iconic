# Home: status cards, CPU/RAM charts, drives and space that can be freed.
from collections import deque
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QVariantAnimation, QEasingCurve, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QFont
from PySide6.QtWidgets import QWidget, QFrame, QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout
from ...lang import tr
from ...core import tweaks, games, disk, system
from ..theme import P
from ..widgets import Page, label

try:
    import psutil
except Exception:
    psutil = None

CENTER = Qt.AlignmentFlag.AlignHCenter
LEFT = Qt.AlignmentFlag.AlignLeft


def _col(name, alpha=None):
    c = QColor(P[name])
    if alpha is not None:
        c.setAlpha(alpha)
    return c


class StatCard(QFrame):
    clicked = Signal()

    def __init__(self, title):
        super().__init__()
        self.setObjectName('card')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(2)
        v.addWidget(label(title, 'muted'))
        self.big = label('-', 'mid')
        self.small = label('', 'muted', True)
        v.addWidget(self.big)
        v.addWidget(self.small)

    def mousePressEvent(self, e):
        self.clicked.emit()


class Donut(QWidget):
    def __init__(self, size=112):
        super().__init__()
        self.setFixedSize(size, size)
        self.frac, self.target = 0.0, -1.0
        self.center, self.sub, self.level = '-', '', 0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(350)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._set)

    def _set(self, v):
        self.frac = float(v)
        self.update()

    def set_value(self, frac, center, sub='', level=0):
        frac = max(0.0, min(1.0, frac))
        self.center, self.sub, self.level = center, sub, level
        if abs(frac - self.target) > 0.01:
            self.anim.stop()
            self.anim.setStartValue(self.frac)
            self.anim.setEndValue(frac)
            self.anim.start()
            self.target = frac
        else:
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        rect = QRectF(10, 10, w - 20, h - 20)
        p.setPen(QPen(_col('btn'), 9))
        p.drawArc(rect, 0, 360 * 16)
        if self.frac > 0.004:
            p.setPen(QPen(_col('red' if self.level == 2 else ('orange' if self.level == 1 else 'accent')), 9,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawArc(rect, 90 * 16, -int(360 * 16 * self.frac))
        p.setPen(_col('text'))
        p.setFont(QFont('Segoe UI Semibold', 14))
        p.drawText(QRectF(0, h / 2 - 20, w, 26), Qt.AlignmentFlag.AlignCenter, self.center)
        p.setPen(_col('muted'))
        p.setFont(QFont('Segoe UI', 8))
        p.drawText(QRectF(0, h / 2 + 4, w, 16), Qt.AlignmentFlag.AlignCenter, self.sub)


class Spark(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(64)
        self.vals = deque([0.0] * 60, maxlen=60)

    def push(self, v):
        self.vals.append(float(v))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        n = len(self.vals)
        pts = [QPointF(w * i / (n - 1.0), h - 3 - (h - 8) * min(100.0, v) / 100.0) for i, v in enumerate(self.vals)]
        area = QPainterPath()
        area.moveTo(0, h)
        for q in pts:
            area.lineTo(q)
        area.lineTo(w, h)
        area.closeSubpath()
        p.fillPath(area, _col('accent', 40))
        ln = QPainterPath()
        ln.moveTo(pts[0])
        for q in pts[1:]:
            ln.lineTo(q)
        p.setPen(QPen(_col('accent'), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(ln)


class BarList(QWidget):
    def __init__(self):
        super().__init__()
        self.items, self.empty = [], ''

    def set_items(self, items, empty=''):
        self.items, self.empty = items, empty
        self.setMinimumHeight(max(30, 28 * len(items)))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        if not self.items:
            p.setPen(_col('muted'))
            p.drawText(QRectF(0, 0, w, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.empty)
            return
        mx = max(v for _, v, _ in self.items) or 1
        lw, vw = 190, 80
        for i, (name, val, txt) in enumerate(self.items):
            y = i * 28
            p.setPen(_col('text'))
            p.drawText(QRectF(0, y, lw - 8, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, lw - 12))
            bx, bw = lw, max(10, w - lw - vw - 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_col('btn'))
            p.drawRoundedRect(QRectF(bx, y + 8, bw, 8), 4, 4)
            p.setBrush(_col('accent'))
            p.drawRoundedRect(QRectF(bx, y + 8, max(5.0, bw * val / mx), 8), 4, 4)
            p.setPen(_col('muted'))
            p.drawText(QRectF(w - vw, y, vw, 24), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)


class HomePage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Home'))
        self.n = 0
        self.status = label('', 'muted', True)
        self.v.addWidget(self.status)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.cards = {}
        for i, (k, t) in enumerate((('tweak', tr('Tweaks')), ('games', tr('Games')), ('cross', tr('Crosshair')), ('color', tr('Color')))):
            c = StatCard(t)
            c.clicked.connect(lambda k=k: win.go(k))
            self.cards[k] = c
            grid.addWidget(c, 0, i)
        self.v.addLayout(grid)

        row = QHBoxLayout()
        row.setSpacing(12)
        c, l = self.card()
        l.addWidget(label(tr('Your PC'), 'h2'))
        dl = QHBoxLayout()
        self.cpu, self.ram = Donut(), Donut()
        dl.addStretch(1)
        for d, cap in ((self.cpu, tr('Processor')), (self.ram, tr('Memory'))):
            b = QVBoxLayout()
            b.setSpacing(2)
            b.addWidget(d, 0, CENTER)
            lab = label(cap, 'muted')
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            b.addWidget(lab)
            dl.addLayout(b)
            dl.addSpacing(18)
        dl.addStretch(1)
        l.addLayout(dl)
        l.addWidget(label(tr('Processor, last minute'), 'muted'))
        self.spark = Spark()
        l.addWidget(self.spark)
        row.addWidget(c, 1)
        c, l = self.card()
        l.addWidget(label(tr('Drives'), 'h2'))
        self.drv = QHBoxLayout()
        self.drv.setSpacing(12)
        l.addLayout(self.drv)
        self.drv_note = label('', 'muted', True)
        l.addWidget(self.drv_note)
        l.addStretch(1)
        row.addWidget(c, 1)
        self.v.addLayout(row)

        c, l = self.card()
        top = QHBoxLayout()
        top.addWidget(label(tr('Space you can free'), 'h2'), 1)
        self.free_total = label('', 'muted')
        top.addWidget(self.free_total)
        l.addLayout(top)
        self.free_bars = BarList()
        l.addWidget(self.free_bars)
        b = QPushButton(tr('Open the Cleaner'))
        b.clicked.connect(lambda: win.go('disk'))
        l.addWidget(b, 0, LEFT)
        self.v.addWidget(c)
        self.v.addStretch(1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1500)
        if psutil:
            psutil.cpu_percent(interval=None)

    def on_show(self):
        w = self.win
        self.n = 0
        try:
            bk = tweaks.load_backup()
            on = sum(1 for t in w.tweaks if tweaks.state(t, bk) == 'on')
            c = w.s['color']
            self.cards['tweak'].big.setText(tr('{n} active', n=on))
            self.cards['tweak'].small.setText(tr('of {n} available', n=len(w.tweaks)))
            self.cards['color'].big.setText(tr('On') if w.s['color_on'] else tr('Off'))
            self.cards['color'].small.setText(tr('Vibrance {s}%, contrast {c}%', s=c['sat'], c=c['con']))
            self.cards['cross'].big.setText(tr('On') if w.s['crosshair_on'] else tr('Off'))
            self.cards['cross'].small.setText(tr('Hotkey {key}', key=w.s['crosshair_hotkey'] or '-'))
            running = [g['name'] for g in w.games if games.running(g)]
            optimized = sum(1 for g in w.games if games.original_backup(g))
            self.cards['games'].big.setText(running[0] if running else tr('{n} optimized', n=optimized))
            self.cards['games'].small.setText(tr('Game running') if running else tr('of {n} supported games', n=len(w.games)))
            self.status.setText(tr('{n} tweaks active · color filter {color} · crosshair {cross}', n=on,
                                   color=tr('on') if w.s['color_on'] else tr('off'), cross=tr('on') if w.s['crosshair_on'] else tr('off')))
        except Exception:
            system.log_error('home cards')
        self._drives()
        self._results()

    def _tick(self):
        if not self.isVisible() or self.window().isMinimized():
            return
        self.n += 1
        try:
            if psutil:
                cpu = psutil.cpu_percent(interval=None)
                vm = psutil.virtual_memory()
                self.cpu.set_value(cpu / 100.0, '%d%%' % round(cpu), '', 2 if cpu > 90 else (1 if cpu > 75 else 0))
                self.ram.set_value(vm.percent / 100.0, '%d%%' % round(vm.percent),
                                   '%s / %s' % (disk.fmt(vm.used), disk.fmt(vm.total)), 2 if vm.percent > 92 else (1 if vm.percent > 80 else 0))
                self.spark.push(cpu)
            if self.n % 4 == 0:
                self._results()
            if self.n % 20 == 0:
                self._drives()
        except Exception:
            system.log_error('home tick')

    def _drives(self):
        while self.drv.count():
            it = self.drv.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        worst = None
        for d in disk.drives()[:4]:
            t, u, f = disk.usage(d)
            if not t:
                continue
            frac = u / float(t)
            dn = Donut(100)
            dn.set_value(frac, '%d%%' % round(frac * 100), '', 2 if frac > 0.92 else (1 if frac > 0.8 else 0))
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(2)
            bl.addWidget(dn, 0, CENTER)
            for txt, obj in ((d.rstrip('\\'), 'h2'), (tr('{size} free', size=disk.fmt(f)), 'muted')):
                lab = label(txt, obj)
                lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
                bl.addWidget(lab)
            self.drv.addWidget(box)
            if frac > 0.8 and (worst is None or frac > worst[1]):
                worst = (d.rstrip('\\'), frac)
        self.drv_note.setText(tr('Drive {d} is {p}% full.', d=worst[0], p=round(worst[1] * 100)) if worst
                              else tr('Enough space on every drive.'))

    def _results(self):
        dp = self.win.pages.get('disk')
        if dp is None:
            return
        rows = sorted((r for r in dp.rows.values() if r['bytes'] > 0), key=lambda r: -r['bytes'])
        tot = sum(r['bytes'] for r in rows)
        if not dp.last_quick:
            self.free_bars.set_items([], tr('Open the Cleaner to look for useless files.'))
        else:
            self.free_bars.set_items([(r['cat']['name'], r['bytes'], disk.fmt(r['bytes'])) for r in rows[:5]],
                                     tr('Nothing worth cleaning.'))
        self.free_total.setText(disk.fmt(tot) if tot else '')
