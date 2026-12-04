# Reusable widgets: labels, switch, segmented buttons, slider rows, pages, key capture,
# rounded dialogs (ask), progress dialog for batches of jobs and on-screen toasts.
from PySide6.QtCore import (Qt, QTimer, QThread, Signal, QRectF, QRect, QPoint, QSize, QVariantAnimation, QPropertyAnimation,
                            QEvent)
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QFontMetrics, QCursor, QGuiApplication
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QScrollArea,
                               QSlider, QDialog, QAbstractButton, QButtonGroup, QProgressBar, QGraphicsDropShadowEffect, QLayout)
from . import theme
from .theme import P
from ..lang import tr
from ..core import inputs, system

CAPTURE = {'on': False}     # True while a KeyButton waits for a key: global hotkeys are paused


def label(text, obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


def help_label(text):
    """Explanations that 'Show descriptions and tips' in Settings can hide."""
    l = label(text, 'muted', True)
    l.setProperty('help', True)
    return l


def line():
    f = QFrame()
    f.setObjectName('line')
    return f


def card(margins=(18, 14, 18, 14), spacing=8):
    c = QFrame()
    c.setObjectName('card')
    l = QVBoxLayout(c)
    l.setContentsMargins(*margins)
    l.setSpacing(spacing)
    return c, l


def icon_button(glyph, tip=''):
    b = QPushButton(theme.ICONS.get(glyph, glyph))
    b.setObjectName('icon')
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    return b


class FlowLayout(QLayout):
    """Puts widgets in a row and wraps to a new line when there is no room (long translations)."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.items = []
        self.gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._place(QRect(0, 0, w, 0), False)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._place(r, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self.items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _place(self, r, apply):
        x, y, row_h = r.x(), r.y(), 0
        for it in self.items:
            sz = it.sizeHint()
            if x > r.x() and x + sz.width() > r.right() + 1:
                x, y, row_h = r.x(), y + row_h + self.gap, 0
            if apply:
                it.setGeometry(QRect(QPoint(x, y), sz))
            x += sz.width() + self.gap
            row_h = max(row_h, sz.height())
        return y + row_h - r.y()


def setting_row(l, title, hint, widget, first=False, wrap=True):
    """Title + grey hint on the left, a control on the right; a thin line above (except the first row)."""
    if not first:
        l.addWidget(line())
    r = QHBoxLayout()
    r.setSpacing(16)
    box = QVBoxLayout()
    box.setSpacing(1)
    box.addWidget(label(title))
    if hint:
        h = label(hint, 'muted', wrap)
        if not wrap:
            h.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(h)
    r.addLayout(box, 1)
    if isinstance(widget, QWidget):
        r.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
    else:
        r.addLayout(widget)
    l.addLayout(r)
    return r


# ---------------------------------------------------------------- switch
class Switch(QAbstractButton):
    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 28)
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(130)
        self._anim.valueChanged.connect(self._set)
        self.toggled.connect(self._go)

    def _set(self, v):
        self._pos = float(v)
        self.update()

    def _go(self, c):
        self._anim.stop()
        if not theme.STATE['anim']:
            self._set(1.0 if c else 0.0)
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if c else 0.0)
        self._anim.start()

    def set_silent(self, c):
        self.blockSignals(True)
        self.setChecked(c)
        self.blockSignals(False)
        self._pos = 1.0 if c else 0.0
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        off, on = QColor(P['sw_off']), QColor(P['accent'])
        t = self._pos
        col = QColor(int(off.red() + (on.red() - off.red()) * t), int(off.green() + (on.green() - off.green()) * t),
                     int(off.blue() + (on.blue() - off.blue()) * t))
        if not self.isEnabled():
            col.setAlphaF(0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(0, 0, 46, 28), 14, 14)
        p.setBrush(QColor(P.get('knob', '#FFFFFF')))
        p.drawEllipse(QRectF(2 + t * 18, 2, 24, 24))


# ---------------------------------------------------------------- segmented buttons
class Segmented(QFrame):
    changed = Signal(object)

    def __init__(self, options, current=None, allow_none=False):
        super().__init__()
        self.setObjectName('segbar')
        h = QHBoxLayout(self)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for opt in options:
            lab, val = opt[0], opt[1]
            b = QPushButton(lab)
            b.setObjectName('seg')
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if len(opt) > 2 and opt[2]:
                b.setToolTip(opt[2])
            b.clicked.connect(lambda _=False, v=val: self._click(v))
            self.group.addButton(b)
            self.buttons[val] = b
            h.addWidget(b)
        self.value = None
        self.set_value(current if (current in self.buttons or allow_none) else options[0][1])

    def _click(self, v):
        self.value = v
        self.changed.emit(v)

    def set_value(self, v):
        if v in self.buttons:
            self.value = v
            self.buttons[v].setChecked(True)
        else:
            self.value = None
            self.group.setExclusive(False)
            for b in self.buttons.values():
                b.setChecked(False)
            self.group.setExclusive(True)


class SliderRow(QWidget):
    changed = Signal()

    def __init__(self, text, lo, hi, val, unit='', width=120):
        super().__init__()
        self.unit = unit
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 3, 0, 3)
        l = label(text)
        l.setMinimumWidth(width)
        self.s = QSlider(Qt.Orientation.Horizontal)
        self.s.setRange(lo, hi)
        self.s.setValue(val)
        self.val = label('')
        self.val.setFixedWidth(56)
        self.val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(l)
        h.addWidget(self.s, 1)
        h.addWidget(self.val)
        self.s.valueChanged.connect(self._ch)
        self._show()

    def _show(self):
        self.val.setText('%d%s' % (self.s.value(), self.unit))

    def _ch(self, _):
        self._show()
        self.changed.emit()

    def value(self):
        return self.s.value()

    def set_silent(self, v):
        self.s.blockSignals(True)
        self.s.setValue(int(v))
        self.s.blockSignals(False)
        self._show()


class CurrentStack(QWidget):
    """Like QStackedWidget, but only as tall as the visible page (the others are hidden)."""

    def __init__(self):
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._pages, self._cur = [], 0

    def addWidget(self, w):
        self._lay.addWidget(w)
        self._pages.append(w)
        w.setVisible(len(self._pages) - 1 == self._cur)

    def setCurrentIndex(self, i):
        self._cur = i
        for j, w in enumerate(self._pages):
            w.setVisible(j == i)

    def currentIndex(self):
        return self._cur

    def currentWidget(self):
        return self._pages[self._cur] if self._pages else None


# ---------------------------------------------------------------- page
class Page(QWidget):
    """Scrollable page: big title, accent bar, optional description, content in self.v, optional bottom bar."""

    def __init__(self, win, title, subtitle=''):
        super().__init__()
        self.win = win
        self.setObjectName('page')
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(self.scroll, 1)
        cont = QWidget()
        cont.setObjectName('cont')
        self.scroll.setWidget(cont)
        self.v = QVBoxLayout(cont)
        self.v.setContentsMargins(36, 4, 36, 24)
        self.v.setSpacing(12)
        self.title_label = label(title, 'h1')
        self.v.addWidget(self.title_label)
        bar = QFrame()
        bar.setObjectName('accentbar')
        bar.setFixedSize(46, 4)
        self.v.addWidget(bar)
        if subtitle:
            self.v.addWidget(help_label(subtitle))
        self.v.addSpacing(4)
        self.foot = QHBoxLayout()
        self.foot.setContentsMargins(36, 12, 36, 14)
        self.footbar = QWidget()
        self.footbar.setObjectName('footbar')
        self.footbar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.footbar.setLayout(self.foot)
        self.footbar.hide()
        outer.addWidget(self.footbar)

    def on_show(self):
        pass

    def card(self, margins=(18, 14, 18, 14), spacing=8):
        return card(margins, spacing)

    def relayout(self):
        QTimer.singleShot(0, lambda: QApplication.postEvent(self.scroll, QEvent(QEvent.Type.LayoutRequest)))


# ---------------------------------------------------------------- key capture
class KeyButton(QPushButton):
    """Click it, then press a key (or a mouse side button). Backspace clears, Esc cancels."""
    changed = Signal(str, list)

    def __init__(self, name='', mods=None, allow_mods=False, allow_none=True, hotkey=True):
        super().__init__()
        self.setObjectName('keycap')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.name, self.mods = name or '', list(mods or [])
        self.allow_mods, self.allow_none, self.hotkey = allow_mods, allow_none, hotkey
        self.capturing = False
        self.clicked.connect(self.start)
        self.refresh()

    def set_key(self, name, mods=None):
        self.name, self.mods = name or '', list(mods or [])
        self.refresh()

    def refresh(self):
        if self.capturing:
            self.setText(tr('Press a key...'))
        else:
            self.setText(inputs.combo_label(self.name, self.mods) if self.name else tr('None'))
        self.setProperty('capturing', self.capturing)
        self.style().unpolish(self)
        self.style().polish(self)

    def start(self):
        if self.capturing:
            return
        self.capturing = True
        CAPTURE['on'] = True
        self.refresh()
        self.setFocus()
        self.grabKeyboard()
        self.grabMouse()
        self.setToolTip(tr('Press a key. Backspace = none, Esc = cancel.'))

    def stop(self):
        if not self.capturing:
            return
        self.capturing = False
        self.releaseKeyboard()
        self.releaseMouse()
        QTimer.singleShot(250, lambda: CAPTURE.update(on=False))
        self.refresh()

    def _done(self, name, mods=()):
        self.name, self.mods = name, list(mods)
        self.stop()
        self.changed.emit(self.name, self.mods)

    def event(self, e):
        if getattr(self, 'capturing', False) and e.type() == QEvent.Type.KeyPress:
            self._key(e)
            return True
        return super().event(e)

    def _key(self, e):
        vk = e.nativeVirtualKey()
        if vk == 0x1B:
            self.stop()
            return
        if vk in (0x08, 0x2E) and self.allow_none:
            self._done('', [])
            return
        name = inputs.VK_NAMES.get(vk, '')
        if name in inputs.MODIFIERS:
            if not self.allow_mods:
                self._done(name, [])
            return
        if not name:
            return
        mods = []
        if self.allow_mods:
            m = e.modifiers()
            if m & Qt.KeyboardModifier.ControlModifier:
                mods.append('Ctrl')
            if m & Qt.KeyboardModifier.ShiftModifier:
                mods.append('Shift')
            if m & Qt.KeyboardModifier.AltModifier:
                mods.append('Alt')
        self._done(name, mods)

    def keyReleaseEvent(self, e):
        if self.capturing and self.allow_mods:
            name = inputs.VK_NAMES.get(e.nativeVirtualKey(), '')
            if name in inputs.MODIFIERS:
                self._done(name, [])
                return
        super().keyReleaseEvent(e)

    def mousePressEvent(self, e):
        if not self.capturing:
            return super().mousePressEvent(e)
        b = e.button()
        if b == Qt.MouseButton.MiddleButton:
            self._done('Mouse middle', [])
        elif b == Qt.MouseButton.BackButton:
            self._done('Mouse 4', [])
        elif b == Qt.MouseButton.ForwardButton:
            self._done('Mouse 5', [])
        else:
            self.stop()

    def focusOutEvent(self, e):
        self.stop()
        super().focusOutEvent(e)


# ---------------------------------------------------------------- rounded dialogs
class Dialog(QDialog):
    def __init__(self, parent, title, text='', width=460):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._drag = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        self.box = QFrame()
        self.box.setObjectName('dialog')
        sh = QGraphicsDropShadowEffect(self.box)
        sh.setBlurRadius(28)
        sh.setOffset(0, 4)
        sh.setColor(QColor(0, 0, 0, 120))
        self.box.setGraphicsEffect(sh)
        outer.addWidget(self.box)
        self.lay = QVBoxLayout(self.box)
        self.lay.setContentsMargins(24, 20, 24, 20)
        self.lay.setSpacing(10)
        self.title = label(title, 'h2', True)
        self.lay.addWidget(self.title)
        self.text = label(text, 'muted', True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setVisible(bool(text))
        self.lay.addWidget(self.text)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.lay.addLayout(self.body)
        self.btns = QHBoxLayout()
        self.btns.setSpacing(8)
        self.btns.addStretch(1)
        self.lay.addSpacing(6)
        self.lay.addLayout(self.btns)
        self.setFixedWidth(width)
        self.clicked = None

    def add_button(self, text, value=True, primary=False):
        b = QPushButton(text)
        if primary:
            b.setObjectName('primary')
            b.setDefault(True)
        b.setMinimumWidth(96)
        b.clicked.connect(lambda _=False, v=value: self._finish(v))
        self.btns.addWidget(b)
        return b

    def _finish(self, v):
        self.clicked = v
        self.accept() if v else self.reject()

    def showEvent(self, e):
        super().showEvent(e)
        self.adjustSize()
        par = self.parentWidget()
        g = par.window().geometry() if par is not None else QGuiApplication.primaryScreen().availableGeometry()
        self.move(int(g.center().x() - self.width() / 2), int(g.center().y() - self.height() / 2))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


def ask(parent, title, text='', yes=None, no=None):
    d = Dialog(parent, title, text)
    if no:
        d.add_button(no, False)
    d.add_button(yes or tr('OK'), True, primary=True)
    d.exec()
    return d.clicked is True


# ---------------------------------------------------------------- background jobs
class Job(QThread):
    done = Signal(bool, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        msgs = []
        try:
            ok = bool(self.fn(msgs.append))
        except Exception as e:
            ok = False
            msgs.append(str(e))
            system.log_error('job')
        self.done.emit(ok, msgs[-1] if msgs else '')


class BatchWorker(QThread):
    progress = Signal(int, int, str)
    result = Signal(str, bool, str)

    def __init__(self, jobs):
        super().__init__()
        self.jobs = jobs

    def run(self):
        n = len(self.jobs)
        for i, (name, fn) in enumerate(self.jobs):
            self.progress.emit(i, n, name)
            msgs = []
            try:
                ok = bool(fn(msgs.append))
            except Exception as e:
                ok = False
                msgs.append(str(e))
            self.result.emit(name, ok, msgs[-1] if msgs else '')
            self.msleep(120)
        self.progress.emit(n, n, tr('Done'))
        self.msleep(250)


class ProgressDialog(Dialog):
    def __init__(self, parent, title):
        super().__init__(parent, title)
        self.status = label('...', 'muted')
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.body.addWidget(self.status)
        self.body.addWidget(self.bar)

    def update_progress(self, i, n, text):
        self.status.setText('%s   (%d/%d)' % (text, min(i + 1, n), n) if i < n else tr('Done'))
        self.bar.setValue(int(1000 * i / max(n, 1)))

    def keyPressEvent(self, e):
        pass   # cannot be closed with Esc while working


def run_batch(win, title, jobs):
    dlg = ProgressDialog(win, title)
    worker = BatchWorker(jobs)
    results = []
    worker.progress.connect(dlg.update_progress)
    worker.result.connect(lambda n, ok, m: results.append((n, ok, m)))
    worker.finished.connect(dlg.accept)
    worker.start()
    dlg.exec()
    worker.wait()
    return results


def summarize(win, results, ok_title, ok_text, extra=''):
    bad = [(n, m) for n, ok, m in results if not ok]
    if not bad:
        ask(win, ok_title, ok_text + extra)
    else:
        lines = '\n'.join('• %s: %s' % (n, m) for n, m in bad[:6])
        ask(win, tr('Done, with some errors'), tr('{ok} of {n} operations succeeded.', ok=len(results) - len(bad), n=len(results))
            + '\n\n' + lines)


# ---------------------------------------------------------------- toast
class Toast(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool |
                         Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.text, self.glyph, self._out = '', '', False
        self.font_family = 'Segoe UI'
        self.t = QTimer(self)
        self.t.setSingleShot(True)
        self.t.timeout.connect(self._fade_out)
        self.anim = QPropertyAnimation(self, b'windowOpacity', self)
        self.anim.finished.connect(self._done)

    def _font(self):
        f = QFont(self.font_family)
        f.setPixelSize(15)
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def show_msg(self, text, glyph=''):
        self.text, self.glyph = text, (theme.ICONS.get(glyph, glyph) if theme.icon_font() else '')
        w = QFontMetrics(self._font()).horizontalAdvance(text) + (70 if self.glyph else 44)
        self.resize(w, 48)
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        self.move(int(g.center().x() - w / 2), g.top() + 40)
        self.anim.stop()
        self._out = False
        if theme.STATE['anim']:
            if not self.isVisible():
                self.setWindowOpacity(0.0)
            self.show()
            self.anim.setDuration(140)
            self.anim.setStartValue(self.windowOpacity())
            self.anim.setEndValue(1.0)
            self.anim.start()
        else:
            self.setWindowOpacity(1.0)
            self.show()
        self.raise_()
        self.update()
        self.t.start(1600)

    def _fade_out(self):
        if not theme.STATE['anim']:
            self.hide()
            return
        self._out = True
        self.anim.setDuration(260)
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _done(self):
        if self._out:
            self.hide()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        bg = QColor(P['card'])
        bg.setAlpha(245)
        p.setBrush(bg)
        p.setPen(QPen(QColor(P['accent']), 1.2))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        x = 22
        if self.glyph:
            p.setPen(QColor(P['accent']))
            f = QFont(theme.icon_font())
            f.setPixelSize(17)
            p.setFont(f)
            p.drawText(QRectF(18, 0, 24, self.height()), Qt.AlignmentFlag.AlignCenter, self.glyph)
            x = 50
        p.setPen(QColor(P['text']))
        p.setFont(self._font())
        p.drawText(QRectF(x, 0, self.width() - x - 18, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text)


_toast = {'w': None, 'enabled': True, 'font': 'Segoe UI'}


def toast(text, glyph=''):
    try:
        if not _toast['enabled']:
            return
        if _toast['w'] is None:
            _toast['w'] = Toast()
        _toast['w'].font_family = _toast['font']
        _toast['w'].show_msg(text, glyph)
    except Exception:
        system.log_error('toast')
