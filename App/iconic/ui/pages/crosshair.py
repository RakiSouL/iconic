# Crosshair: an always-on-top crosshair in the middle of the screen, with presets and share codes.
import re
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout, QComboBox, QLineEdit, QSpinBox, QColorDialog
from ...lang import tr
from ...core import settings as cfgmod, crosshair as xh
from ..overlay import CrossPreview
from ..widgets import Page, label, help_label, Switch, Segmented, SliderRow, KeyButton, ask


class CrosshairPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Crosshair'), tr('A crosshair always in the middle of the screen. Works in borderless or windowed games.'))
        cfg = dict(xh.CROSS_DEFAULT, **win.s['crosshair'])
        body = QHBoxLayout()
        body.setSpacing(18)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(12)
        right.setSpacing(12)
        self.preview = CrossPreview()
        left.addWidget(self.preview)
        self.bgseg = Segmented([(tr('Dark'), 'dark'), (tr('Light'), 'light'), (tr('Green'), 'green')], 'dark')
        self.bgseg.changed.connect(self.on_bg)
        left.addWidget(self.bgseg, 0, Qt.AlignmentFlag.AlignLeft)
        cp, lp = self.card()
        lp.addWidget(label(tr('Presets'), 'h2'))
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (n, over) in enumerate(xh.PRESETS):
            b = QPushButton(tr(n))
            b.clicked.connect(lambda _=False, o=over: self.apply_cfg(dict(xh.CROSS_DEFAULT, **o)))
            grid.addWidget(b, i // 3, i % 3)
        lp.addLayout(grid)
        left.addWidget(cp)
        cs, ls = self.card()
        ls.addWidget(label(tr('Saved crosshairs and sharing'), 'h2'))
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.activated.connect(self.on_profile)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr('Name'))
        save = QPushButton(tr('Save'))
        save.clicked.connect(self.save_profile)
        row.addWidget(self.combo, 1)
        row.addWidget(self.name, 1)
        row.addWidget(save)
        ls.addLayout(row)
        row2 = QHBoxLayout()
        copy = QPushButton(tr('Copy code'))
        copy.clicked.connect(self.copy_code)
        paste = QPushButton(tr('Paste code'))
        paste.clicked.connect(self.paste_code)
        row2.addWidget(copy)
        row2.addWidget(paste)
        row2.addStretch(1)
        ls.addLayout(row2)
        left.addWidget(cs)
        left.addStretch(1)

        c0, l0 = self.card()
        r = QHBoxLayout()
        box = QVBoxLayout()
        box.addWidget(label(tr('Show the crosshair'), 'h2'))
        hrow = QHBoxLayout()
        hrow.addWidget(label(tr('Hotkey'), 'muted'))
        self.hk = KeyButton(win.s.get('crosshair_hotkey', 'F8'))
        self.hk.changed.connect(self.on_hotkey)
        hrow.addWidget(self.hk)
        hrow.addStretch(1)
        box.addLayout(hrow)
        r.addLayout(box, 1)
        self.sw = Switch(win.s['crosshair_on'])
        self.sw.toggled.connect(self.on_show_toggle)
        r.addWidget(self.sw)
        l0.addLayout(r)
        right.addWidget(c0)
        self.style_seg = Segmented([(tr('Cross'), 'cross'), ('T', 'tee'), (tr('Chevron'), 'chevron'), (tr('Circle'), 'circle'),
                                    (tr('Square'), 'square'), (tr('Dot'), 'dot')], cfg['style'])
        self.style_seg.changed.connect(lambda _: self.update_cfg())
        right.addWidget(self.style_seg, 0, Qt.AlignmentFlag.AlignLeft)
        c, l = self.card()
        self.sl = {'size': SliderRow(tr('Size'), 2, 60, cfg['size']), 'thickness': SliderRow(tr('Thickness'), 1, 10, cfg['thickness']),
                   'gap': SliderRow(tr('Center gap'), 0, 40, cfg['gap']), 'rotation': SliderRow(tr('Rotation'), 0, 90, cfg['rotation'], '°'),
                   'opacity': SliderRow(tr('Opacity'), 10, 100, cfg['opacity'], '%')}
        for s in self.sl.values():
            s.changed.connect(self.update_cfg)
            l.addWidget(s)
        right.addWidget(c)
        cc, lc = self.card()
        lc.addWidget(label(tr('Color'), 'h2'))
        sw = QHBoxLayout()
        for col in ('#FFFFFF', '#00E676', '#FF1744', '#00E5FF', '#FFEA00', '#E040FB'):
            b = QPushButton()
            b.setObjectName('swatch')
            b.setStyleSheet('background:%s;' % col)
            b.clicked.connect(lambda _=False, c_=col: self.set_color(c_))
            sw.addWidget(b)
        self.hex = QLineEdit(cfg['color'])
        self.hex.setFixedWidth(100)
        self.hex.editingFinished.connect(self.on_hex)
        more = QPushButton(tr('More...'))
        more.clicked.connect(self.pick)
        sw.addWidget(self.hex)
        sw.addWidget(more)
        sw.addStretch(1)
        lc.addLayout(sw)
        right.addWidget(cc)
        ce, le = self.card()
        le.addWidget(label(tr('Details'), 'h2'))
        self.outline = Switch(cfg['outline'])
        self.dot = Switch(cfg['dot'])
        self.ring = Switch(cfg['ring'])
        for name, sw_ in ((tr('Dark outline'), self.outline), (tr('Center dot'), self.dot), (tr('Outer ring'), self.ring)):
            rr = QHBoxLayout()
            rr.addWidget(label(name), 1)
            rr.addWidget(sw_)
            le.addLayout(rr)
            sw_.toggled.connect(lambda _: self.update_cfg())
        self.sl2 = {'dot_size': SliderRow(tr('Dot'), 1, 12, cfg['dot_size']), 'ring_size': SliderRow(tr('Ring'), 4, 80, cfg['ring_size']),
                    'ring_thick': SliderRow(tr('Ring thickness'), 1, 6, cfg['ring_thick'])}
        for s in self.sl2.values():
            s.changed.connect(self.update_cfg)
            le.addWidget(s)
        right.addWidget(ce)
        cp2, lp2 = self.card()
        lp2.addWidget(label(tr('Position'), 'h2'))
        off = QHBoxLayout()
        self.ox, self.oy = QSpinBox(), QSpinBox()
        for sp, v in ((self.ox, cfg['ox']), (self.oy, cfg['oy'])):
            sp.setRange(-600, 600)
            sp.setValue(v)
            sp.valueChanged.connect(lambda _: self.update_cfg())
        self.scr = QComboBox()
        for i, _ in enumerate(QApplication.screens()):
            self.scr.addItem(tr('Screen {n}', n=i + 1), i)
        self.scr.setCurrentIndex(min(cfg['screen'], max(0, self.scr.count() - 1)))
        self.scr.activated.connect(lambda _: self.update_cfg())
        for w in (label('X'), self.ox, label('Y'), self.oy, self.scr):
            off.addWidget(w)
        off.addStretch(1)
        lp2.addLayout(off)
        right.addWidget(cp2)
        right.addStretch(1)
        body.addLayout(left, 5)
        body.addLayout(right, 6)
        self.v.addLayout(body)
        self.v.addWidget(help_label(tr('The crosshair is a transparent window on top of the screen: it does not touch game files or '
                                       'processes. Publishers give no official guarantees: use it at your own risk in games with anti-cheat.')))
        self.v.addStretch(1)
        self.color = cfg['color']
        self.load_profiles()
        self.refresh_preview()

    def cfg(self):
        d = {'style': self.style_seg.value, 'color': self.color, 'outline': self.outline.isChecked(), 'dot': self.dot.isChecked(),
             'ring': self.ring.isChecked(), 'ox': self.ox.value(), 'oy': self.oy.value(), 'screen': self.scr.currentData() or 0}
        d.update({k: s.value() for k, s in self.sl.items()})
        d.update({k: s.value() for k, s in self.sl2.items()})
        return d

    def refresh_preview(self):
        self.preview.cfg = self.cfg()
        self.preview.update()

    def update_cfg(self):
        self.hex.setText(self.color)
        self.win.s['crosshair'] = self.cfg()
        cfgmod.save(self.win.s)
        self.refresh_preview()
        self.win.sync_overlay()

    def on_bg(self, v):
        self.preview.bg = v
        self.preview.update()

    def set_color(self, c):
        self.color = c
        self.update_cfg()

    def on_hex(self):
        t = self.hex.text().strip()
        if re.fullmatch(r'#[0-9A-Fa-f]{6}', t):
            self.set_color(t.upper())
        else:
            self.hex.setText(self.color)

    def pick(self):
        c = QColorDialog.getColor(QColor(self.color), self)
        if c.isValid():
            self.set_color(c.name().upper())

    def on_show_toggle(self, on):
        self.win.s['crosshair_on'] = on
        cfgmod.save(self.win.s)
        self.win.sync_overlay()

    def on_hotkey(self, name, _mods):
        who = self.win.hotkey_owner(name, 'cross')
        if who:
            ask(self.win, tr('Hotkey already used'), tr('{key} is already used by {who}. Choose another key.',
                                                        key=self.hk.text(), who=who))
            self.hk.set_key(self.win.s.get('crosshair_hotkey', 'F8'))
            return
        self.win.s['crosshair_hotkey'] = name
        cfgmod.save(self.win.s)

    def load_profiles(self):
        self.combo.clear()
        self.combo.addItem(tr('Choose a crosshair...'))
        for n in self.win.s['crosshair_profiles']:
            self.combo.addItem(n)

    def on_profile(self, _):
        c = self.win.s['crosshair_profiles'].get(self.combo.currentText())
        if c:
            self.apply_cfg(dict(xh.CROSS_DEFAULT, **c))

    def apply_cfg(self, c):
        self.style_seg.set_value(c['style'])
        for k, s in list(self.sl.items()) + list(self.sl2.items()):
            s.set_silent(c[k])
        self.color = c['color']
        for sw_, k in ((self.outline, 'outline'), (self.dot, 'dot'), (self.ring, 'ring')):
            sw_.set_silent(c[k])
        for sp, k in ((self.ox, 'ox'), (self.oy, 'oy')):
            sp.blockSignals(True)
            sp.setValue(c[k])
            sp.blockSignals(False)
        self.scr.setCurrentIndex(min(c['screen'], max(0, self.scr.count() - 1)))
        self.update_cfg()

    def save_profile(self):
        n = self.name.text().strip()
        if n:
            self.win.s['crosshair_profiles'][n] = self.cfg()
            cfgmod.save(self.win.s)
            self.name.clear()
            self.load_profiles()

    def copy_code(self):
        QApplication.clipboard().setText(xh.encode(self.cfg()))
        ask(self.win, tr('Code copied'), tr('Send it to a friend: they can load the same crosshair with "Paste code".'))

    def paste_code(self):
        c = xh.decode(QApplication.clipboard().text())
        if c is None:
            ask(self.win, tr('Invalid code'), tr('Copy a code that starts with ICX1- first.'))
        else:
            self.apply_cfg(c)

    def on_show(self):
        self.sw.set_silent(self.win.s['crosshair_on'])
        self.hk.set_key(self.win.s.get('crosshair_hotkey', 'F8'))
