# Settings: look (themes, colors), interface (text, shapes, menu, window), general (language, startup) and data.
import os, json
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont, QIcon, QPixmap, QPainterPath, QLinearGradient
from PySide6.QtWidgets import (QWidget, QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout, QComboBox, QButtonGroup,
                               QAbstractButton, QSizePolicy, QFileDialog, QColorDialog)
from ... import VERSION
from ...lang import tr, LANGUAGES, current as current_lang
from ...core import settings as cfgmod, system
from .. import theme
from ..theme import P, THEMES, THEME_ORDER, ACCENTS
from ..widgets import Page, label, setting_row, Switch, Segmented, SliderRow, CurrentStack, ask, toast


def _mock(p, r, t):
    """A tiny Iconic window painted with the colors of theme t."""
    p.fillRect(r, QColor(t['bg']))
    sw = r.width() * 0.27
    side = QRectF(r.left(), r.top(), sw, r.height())
    g = QLinearGradient(0, side.top(), 0, side.bottom())
    g.setColorAt(0, QColor(t['side_top']))
    g.setColorAt(1, QColor(t['side']))
    p.fillRect(side, QBrush(g))
    p.fillRect(QRectF(side.right(), r.top(), 1, r.height()), QColor(t['border']))
    acc = QLinearGradient(0, 0, 40, 0)
    acc.setColorAt(0, QColor(t['accent']))
    acc.setColorAt(1, QColor(t['accent2']))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(acc))
    p.drawEllipse(QRectF(side.left() + 8, r.top() + 8, 8, 8))
    for i in range(4):
        y = r.top() + 25 + i * 11
        if i == 1:
            soft = QColor(t['accent'])
            soft.setAlpha(50)
            p.setBrush(soft)
            p.drawRoundedRect(QRectF(side.left() + 4, y - 3, sw - 8, 10), 3, 3)
            p.fillRect(QRectF(side.left() + 4, y - 3, 2, 10), QColor(t['accent']))
        p.setBrush(QColor(t['text'] if i == 1 else t['muted']))
        p.drawRoundedRect(QRectF(side.left() + 10, y, sw * 0.5, 3.5), 1.5, 1.5)
    cx = side.right() + 10
    cw = r.right() - cx - 10
    p.setBrush(QColor(t['text']))
    p.drawRoundedRect(QRectF(cx, r.top() + 9, cw * 0.42, 5), 2.5, 2.5)
    p.setBrush(QBrush(acc))
    p.drawRoundedRect(QRectF(cx, r.top() + 18, 14, 2.5), 1, 1)
    card = QRectF(cx, r.top() + 26, cw, r.height() - 33)
    cg = QLinearGradient(card.topLeft(), card.bottomRight())
    cg.setColorAt(0, QColor(t['card_top']))
    cg.setColorAt(1, QColor(t['card']))
    p.setBrush(QBrush(cg))
    p.setPen(QPen(QColor(t['border']), 1))
    p.drawRoundedRect(card, 6, 6)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(t['text']))
    p.drawRoundedRect(QRectF(card.left() + 8, card.top() + 8, card.width() * 0.38, 3.5), 1.5, 1.5)
    p.setBrush(QColor(t['muted']))
    p.drawRoundedRect(QRectF(card.left() + 8, card.top() + 16, card.width() * 0.55, 3), 1.5, 1.5)
    swr = QRectF(card.right() - 25, card.top() + 7, 17, 10)
    p.setBrush(QColor(t['accent']))
    p.drawRoundedRect(swr, 5, 5)
    p.setBrush(QColor(t.get('knob', '#FFFFFF')))
    p.drawEllipse(QRectF(swr.right() - 9, swr.top() + 1, 8, 8))
    btn = QRectF(card.left() + 8, card.bottom() - 15, 34, 9)
    bg = QLinearGradient(btn.left(), 0, btn.right(), 0)
    bg.setColorAt(0, QColor(t['accent']))
    bg.setColorAt(1, QColor(t['accent2']))
    p.setBrush(QBrush(bg))
    p.drawRoundedRect(btn, 4.5, 4.5)
    p.setBrush(QColor(t['btn']))
    p.setPen(QPen(QColor(t['border']), 1))
    p.drawRoundedRect(QRectF(btn.right() + 5, btn.top(), 26, 9), 4.5, 4.5)


class ThemeTile(QAbstractButton):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMinimumSize(132, 112)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(theme.theme_name(key) + (' · ' + tr('follows the light or dark mode of Windows') if key == 'auto' else ''))

    def sizeHint(self):
        return QSize(150, 112)

    @staticmethod
    def _pal(key):
        t = dict(THEMES[key])
        if t['grad'] is False:
            t['accent2'] = t['accent']
        return t

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        prev = QRectF(3, 3, W - 6, H - 30)
        path = QPainterPath()
        path.addRoundedRect(prev, 10, 10)
        p.save()
        p.setClipPath(path)
        if self.key == 'auto':
            _mock(p, prev, self._pal('light'))
            tri = QPainterPath()
            tri.moveTo(prev.right(), prev.top())
            tri.lineTo(prev.right(), prev.bottom())
            tri.lineTo(prev.left(), prev.bottom())
            tri.closeSubpath()
            p.setClipPath(path.intersected(tri))
            _mock(p, prev, self._pal('dark'))
        else:
            _mock(p, prev, self._pal(self.key))
        p.restore()
        sel, hov = self.isChecked(), self.underMouse()
        p.setBrush(Qt.BrushStyle.NoBrush)
        if sel:
            p.setPen(QPen(QColor(P['accent']), 2.2))
            p.drawRoundedRect(prev.adjusted(-1, -1, 1, 1), 11, 11)
            c = QRectF(prev.right() - 22, prev.top() + 6, 16, 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P['accent']))
            p.drawEllipse(c)
            pen = QPen(QColor(P['on_accent']), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPolyline([QPointF(c.left() + 4.5, c.center().y()), QPointF(c.left() + 7, c.center().y() + 2.6),
                            QPointF(c.right() - 4, c.top() + 5)])
        else:
            p.setPen(QPen(QColor(P['muted'] if hov else P['border']), 1))
            p.drawRoundedRect(prev.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        f = QFont(self.font())
        f.setBold(sel)
        p.setFont(f)
        p.setPen(QColor(P['text'] if (sel or hov) else P['muted']))
        p.drawText(QRectF(0, H - 25, W, 22), Qt.AlignmentFlag.AlignCenter, theme.theme_name(self.key))


def _page():
    w = QWidget()
    w.setObjectName('cont')
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(12)
    return w, lay


def _dot(col):
    pm = QPixmap(14, 14)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(col))
    p.drawEllipse(QRectF(1, 1, 12, 12))
    p.end()
    return pm


class SettingsPage(Page):
    TABS = [('Look', 'look'), ('Interface', 'ui'), ('General', 'gen'), ('Data', 'data')]

    def __init__(self, win):
        super().__init__(win, tr('Settings'), tr('Change how Iconic looks and works. Every change applies at once.'))
        self.s = win.s
        self.ctl = {}
        self.tabs = Segmented([(tr(n), k) for n, k in self.TABS], 'look')
        self.stack = CurrentStack()
        for build in (self._look, self._ui, self._gen, self._data):
            self.stack.addWidget(build())
        self.tabs.changed.connect(self._tab)
        self.v.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignLeft)
        self.v.addWidget(self.stack)
        self.v.addStretch(1)
        self.op_timer = QTimer(self)
        self.op_timer.setSingleShot(True)
        self.op_timer.timeout.connect(lambda: cfgmod.save(self.s))
        self.load()

    def _tab(self, key):
        self.stack.setCurrentIndex([k for _, k in self.TABS].index(key))
        self.relayout()

    def _seg(self, key, options):
        sg = Segmented(options, self.s.get(key, cfgmod.DEFAULTS.get(key)))
        sg.changed.connect(lambda v, k=key: self.win.save_look(**{k: v}))
        self.ctl[key] = sg
        return sg

    def _switch(self, key, on_change=None, look=False):
        sw = Switch(bool(self.s.get(key, cfgmod.DEFAULTS.get(key, True))))

        def tog(on):
            if look:
                self.win.save_look(**{key: on})
            else:
                self.s[key] = on
                cfgmod.save(self.s)
            if on_change:
                on_change(on)
        sw.toggled.connect(tog)
        self.ctl[key] = sw
        return sw

    # ------------------------------------------------------------ Look
    def _look(self):
        w, lay = _page()
        c, l = self.card()
        top = QHBoxLayout()
        top.addWidget(label(tr('Theme'), 'h2'))
        top.addStretch(1)
        self.theme_name = label('', 'muted')
        top.addWidget(self.theme_name)
        l.addLayout(top)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.tiles = {}
        group = QButtonGroup(self)
        for i, key in enumerate(THEME_ORDER):
            t = ThemeTile(key)
            t.clicked.connect(lambda _=False, k=key: self.win.save_look(theme=k))
            group.addButton(t)
            self.tiles[key] = t
            grid.addWidget(t, i // 4, i % 4)
        for col in range(4):
            grid.setColumnStretch(col, 1)
        l.addLayout(grid)
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Colors'), 'h2'))
        box = QVBoxLayout()
        box.setSpacing(1)
        box.addWidget(label(tr('Main color')))
        box.addWidget(label(tr('Buttons, switches, sliders and selections.'), 'muted', True))
        l.addLayout(box)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.acc_group = QButtonGroup(self)
        self.acc_btns = {}
        b = QPushButton(tr("Theme's"))
        b.setObjectName('seg')
        b.setCheckable(True)
        b.clicked.connect(lambda: self.pick_accent('theme'))
        self.acc_group.addButton(b)
        self.acc_btns['theme'] = b
        row.addWidget(b)
        for col in ACCENTS:
            sw = QPushButton()
            sw.setObjectName('swatch')
            sw.setCheckable(True)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setStyleSheet('background:%s;' % col)
            sw.setToolTip(col)
            sw.clicked.connect(lambda _=False, c_=col: self.pick_accent(c_))
            self.acc_group.addButton(sw)
            self.acc_btns[col] = sw
            row.addWidget(sw)
        for key, text, fn in (('windows', 'Windows', lambda: self.pick_accent('windows')), ('custom', tr('Other...'), self.custom_accent)):
            b = QPushButton(text)
            b.setObjectName('seg')
            b.setCheckable(True)
            b.clicked.connect(fn)
            self.acc_group.addButton(b)
            self.acc_btns[key] = b
            row.addWidget(b)
        row.addStretch(1)
        l.addLayout(row)
        setting_row(l, tr('Accent style'), tr('A blend of two colors or one solid color on buttons and sliders.'),
                    self._seg('gradient', [(tr("Theme's"), 'theme'), (tr('Gradient'), 'on'), (tr('Solid'), 'off')]))
        setting_row(l, tr('Background'), tr('A soft glow of the main color in the top-left corner.'),
                    self._seg('bg_style', [(tr('Flat'), 'flat'), (tr('Glow'), 'glow')]))
        lay.addWidget(c)
        lay.addStretch(1)
        return w

    def pick_accent(self, val):
        if val == 'windows' and not system.windows_accent():
            ask(self.win, tr('Color not available'), tr('Iconic cannot read the accent color of Windows.'))
            self.refresh_tiles()
            return
        self.win.save_look(accent=val)

    def custom_accent(self):
        cur = self.s.get('accent', 'theme')
        c = QColorDialog.getColor(QColor(cur if str(cur).startswith('#') else P['accent']), self.win, tr('Main color'))
        if c.isValid():
            self.win.save_look(accent=c.name().upper())
        else:
            self.refresh_tiles()

    def refresh_tiles(self):
        key = self.s.get('theme', 'dark')
        for k, t in self.tiles.items():
            t.setChecked(k == key)
            t.update()
        name = theme.theme_name(key)
        if key == 'auto':
            name += ' · ' + (tr('now light') if theme.STATE.get('auto_light') else tr('now dark'))
        self.theme_name.setText(name)
        acc = self.s.get('accent', 'theme')
        btn = self.acc_btns.get(acc) or (self.acc_btns['custom'] if str(acc).startswith('#') else self.acc_btns['theme'])
        btn.setChecked(True)
        cb = self.acc_btns['custom']
        cb.setIcon(QIcon(_dot(acc)) if str(acc).startswith('#') and acc not in self.acc_btns else QIcon())

    def restyle(self):
        self.refresh_tiles()

    # ------------------------------------------------------------ Interface
    def _ui(self):
        w, lay = _page()
        c, l = self.card()
        l.addWidget(label(tr('Text and shapes'), 'h2'))
        self.font_combo = QComboBox()
        for key, name, fam, _ in theme.available_fonts():
            self.font_combo.addItem(name, key)
        self.font_combo.setMinimumWidth(190)
        self.font_combo.activated.connect(lambda _: self.win.save_look(font=self.font_combo.currentData()))
        setting_row(l, tr('Font'), '', self.font_combo, True)
        setting_row(l, tr('Text size'), '', self._seg('font_size', [(tr('Small'), 's'), (tr('Normal'), 'm'), (tr('Large'), 'l'),
                                                                       (tr('Very large'), 'xl')]))
        setting_row(l, tr('Corners'), tr('Rounding of the window, cards, buttons and fields.'),
                    self._seg('corners', [(tr('Sharp'), 'square'), (tr('Soft'), 'soft'), (tr('Round'), 'round'), (tr('Pill'), 'pill')]))
        setting_row(l, tr('Density'), tr('Space between items and height of the controls.'),
                    self._seg('density', [(tr('Compact'), 'compact'), (tr('Normal'), 'normal'), (tr('Comfortable'), 'comfy')]))
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Side menu'), 'h2'))
        setting_row(l, tr('Icons in the menu'), '', self._switch('nav_icons', look=True), True)
        setting_row(l, tr('Compact menu'), tr('Icons only: more room for the pages. Hover to see the names.'),
                    self._switch('nav_compact', look=True))
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Window and effects'), 'h2'))
        self.op = SliderRow(tr('Opacity'), 70, 100, int(self.s.get('opacity', 100)), '%')
        self.op.changed.connect(self.on_opacity)
        l.addWidget(self.op)
        setting_row(l, tr('Window shadow'), tr('A soft shadow around the rounded window.'), self._switch('shadow', look=True))
        setting_row(l, tr('Page transition'), tr('A short fade when you change page.'), self._switch('fade'))
        setting_row(l, tr('Animations'), tr('Animated switches, menu and notices. Off uses less power.'),
                    self._switch('anim', look=True))
        setting_row(l, tr('Show descriptions and tips'), tr('Page subtitles and explanation notes.'),
                    self._switch('show_help', look=True))
        lay.addWidget(c)
        lay.addStretch(1)
        return w

    def on_opacity(self):
        self.s['opacity'] = self.op.value()
        self.win.setWindowOpacity(self.op.value() / 100.0)
        self.op_timer.start(400)

    # ------------------------------------------------------------ General
    def _gen(self):
        w, lay = _page()
        c, l = self.card()
        l.addWidget(label(tr('Language'), 'h2'))
        self.lang_combo = QComboBox()
        for code, name in LANGUAGES:
            self.lang_combo.addItem(name, code)
        self.lang_combo.setMinimumWidth(190)
        self.lang_combo.activated.connect(self.on_lang)
        setting_row(l, tr('Language of Iconic'), tr('Iconic restarts to change the language.'), self.lang_combo, True)
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Startup and window'), 'h2'))
        self.start_combo = QComboBox()
        from ..window import PAGES
        for key, name, _ in PAGES:
            self.start_combo.addItem(tr(name), key)
        self.start_combo.addItem(tr('Settings'), 'settings')
        self.start_combo.addItem(tr('Last page used'), 'last')
        self.start_combo.setMinimumWidth(190)
        self.start_combo.activated.connect(self.on_start)
        setting_row(l, tr('Page at startup'), '', self.start_combo, True)
        setting_row(l, tr('Remember size and position'), tr('Opens the window where you left it.'), self._switch('remember_window'))
        setting_row(l, tr('Keep running when I close the window'),
                    tr('Color filter, crosshair, hotkeys and game profiles keep working from the icon near the clock.'),
                    self._switch('tray'))
        setting_row(l, tr('Start with Windows'),
                    tr('Opens Iconic in the background when you turn on the PC, so filter, crosshair and hotkeys are ready.'),
                    self._switch('autostart', self.on_autostart))
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Gaming'), 'h2'))
        r = QHBoxLayout()
        r.setSpacing(10)
        test = QPushButton(tr('Try'))
        test.clicked.connect(lambda: toast(tr('This is how notices look'), 'cross'))
        r.addWidget(test)
        r.addWidget(self._switch('toasts', lambda on: self.win.apply_look()))
        setting_row(l, tr('On-screen notices'), tr('A small notice at the top when you use a hotkey or a game profile starts.'), r, True)
        setting_row(l, tr('Give priority to games'), tr('Iconic uses less CPU while you play (low priority). Recommended.'),
                    self._switch('low_priority', system.set_priority))
        lay.addWidget(c)
        lay.addStretch(1)
        return w

    def on_lang(self, _):
        code = self.lang_combo.currentData()
        if code == self.s.get('lang'):
            return
        self.s['lang'] = code
        cfgmod.save(self.s)
        # the question is asked in the new language, so whoever picked it can read it
        from ... import lang
        old = lang.current()
        lang.set_language(code)
        title, text = tr('Restart Iconic?'), tr('The new language is used after a restart.')
        yes, no = tr('Restart now'), tr('Later')
        lang.set_language(old)
        if ask(self.win, title, text, yes, no):
            self.win.restart()

    def on_autostart(self, on):
        from ...core import autostart
        if autostart.command() is not None and not autostart.sync(on):
            ask(self.win, tr('Not changed'), tr('Windows did not accept the change. Try again, or open Iconic as administrator.'))

    def on_start(self, _):
        self.s['start_page'] = self.start_combo.currentData()
        cfgmod.save(self.s)

    # ------------------------------------------------------------ Data
    def _data(self):
        w, lay = _page()
        c, l = self.card()
        l.addWidget(label(tr('Settings'), 'h2'))
        r = QHBoxLayout()
        r.setSpacing(8)
        for text, fn in ((tr('Export...'), self.export), (tr('Import...'), self.import_)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r.addWidget(b)
        setting_row(l, tr('Backup copy'), tr('Save or load look, color profiles, crosshairs, macros and game options in a file.'), r, True)
        b = QPushButton(tr('Reset look'))
        b.clicked.connect(self.reset_look)
        setting_row(l, tr('Default look'), tr('Theme, colors, fonts and menu go back to how they were at the first start.'), b)
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Data and restore'), 'h2'))
        b = QPushButton(tr('Open folder'))
        b.clicked.connect(lambda: system.open_folder(system.DATA_DIR))
        setting_row(l, tr('Data folder'), system.DATA_DIR, b, True, wrap=False)
        b = QPushButton(tr('Restore everything'))
        b.clicked.connect(self.win.restore_everything)
        setting_row(l, tr('Put Windows and the games back as they were'), tr('Undoes the tweaks and game settings applied by Iconic.'), b)
        lay.addWidget(c)

        c, l = self.card()
        l.addWidget(label(tr('Updates'), 'h2'))
        setting_row(l, tr('Look for updates'),
                    tr('Once a day Iconic asks GitHub if there is a new version and asks you before installing it. Nothing about you is sent.'),
                    self._switch('update_check'), True)
        b = QPushButton(tr('Check now'))
        b.clicked.connect(lambda: self.win.updater.check(True) if getattr(self.win, 'updater', None) else None)
        setting_row(l, tr('Version {v}', v=VERSION), '', b)
        lay.addWidget(c)
        lay.addStretch(1)
        return w

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self.win, tr('Export settings'),
                                              os.path.join(system.documents_dir(), 'Iconic-settings.json'), 'JSON (*.json)')
        if not path:
            return
        data = {k: v for k, v in self.s.items() if k not in cfgmod.PRIVATE}
        data['_iconic'] = VERSION
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            ask(self.win, tr('Settings exported'), path)
        except Exception as e:
            ask(self.win, tr('Export failed'), str(e))

    def import_(self):
        path, _ = QFileDialog.getOpenFileName(self.win, tr('Import settings'), system.documents_dir(), 'JSON (*.json)')
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict) or '_iconic' not in data:
                raise ValueError(tr('The file is not an Iconic export.'))
        except Exception as e:
            ask(self.win, tr('Invalid file'), str(e))
            return
        if not ask(self.win, tr('Import the settings?'), tr('They replace the current ones. Iconic restarts to apply them.'),
                   tr('Import and restart'), tr('Cancel')):
            return
        keep = {k: self.s[k] for k in cfgmod.PRIVATE if k in self.s}
        clean = {k: v for k, v in data.items() if k not in cfgmod.PRIVATE and not k.startswith('_')}
        merged = cfgmod.merge(cfgmod.DEFAULTS, clean)
        cfgmod.upgrade(merged, clean if str(data.get('_iconic', '0')).startswith('0.') else dict(clean, settings_version=1))
        merged.update(keep)
        merged['settings_version'] = 1
        self.s.clear()
        self.s.update(merged)
        cfgmod.save(self.s)
        self.win.restart()

    def reset_look(self):
        if not ask(self.win, tr('Reset the look?'), tr('Theme, colors, fonts, shapes and menu go back to how they were at the first start.'),
                   tr('Reset'), tr('Cancel')):
            return
        self.win.save_look(**cfgmod.APPEARANCE)
        self.load()

    # ------------------------------------------------------------ sync the controls with the settings
    def load(self):
        s = self.s
        for key in ('gradient', 'bg_style', 'font_size', 'corners', 'density'):
            self.ctl[key].set_value(s.get(key, cfgmod.APPEARANCE[key]))
        for key, sw in self.ctl.items():
            if isinstance(sw, Switch):
                sw.set_silent(bool(s.get(key, cfgmod.DEFAULTS.get(key, True))))
        i = self.font_combo.findData(s.get('font', 'segoe'))
        self.font_combo.setCurrentIndex(max(0, i))
        i = self.start_combo.findData(s.get('start_page', 'home'))
        self.start_combo.setCurrentIndex(max(0, i))
        i = self.lang_combo.findData(s.get('lang', current_lang()))
        self.lang_combo.setCurrentIndex(max(0, i))
        self.op.set_silent(int(s.get('opacity', 100)))
        self.refresh_tiles()

    def on_show(self):
        self.load()
