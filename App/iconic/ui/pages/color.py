# Color: vibrance, contrast, brightness and temperature of all screens or of one screen.
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QPushButton, QHBoxLayout, QVBoxLayout, QComboBox, QLineEdit
from ...lang import tr
from ...core import settings as cfg
from ...core.color import PRESETS, PRESET_NAMES, monitors, monitor_device
from ..widgets import Page, label, help_label, Switch, Segmented, SliderRow, ask


class ColorPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Color'), tr('Vibrance, contrast and brightness of the screen, on any graphics card.'))
        c, l = self.card()
        r = QHBoxLayout()
        box = QVBoxLayout()
        box.addWidget(label(tr('Color filter'), 'h2'))
        box.addWidget(help_label(tr('Stays on while Iconic is open (icon near the clock).')))
        r.addLayout(box, 1)
        self.sw = Switch(win.s['color_on'])
        self.sw.toggled.connect(self.on_switch)
        r.addWidget(self.sw)
        l.addLayout(r)
        self.mon_row = QHBoxLayout()
        self.mon_label = label(tr('Screen'))
        self.mon = QComboBox()
        self.mon.activated.connect(self.on_monitor)
        self.mon_row.addWidget(self.mon_label)
        self.mon_row.addWidget(self.mon, 1)
        l.addLayout(self.mon_row)
        self.mon_note = help_label(tr('On a single screen Windows allows brightness, contrast and temperature only: vibrance needs All screens.'))
        l.addWidget(self.mon_note)
        self.v.addWidget(c)
        self.preset = Segmented([(tr(PRESET_NAMES[k]), k) for k in PRESETS], None, allow_none=True)
        self.preset.changed.connect(self.on_preset)
        self.v.addWidget(self.preset, 0, Qt.AlignmentFlag.AlignLeft)
        c2, l2 = self.card()
        self.rows = {'sat': SliderRow(tr('Vibrance'), 0, 200, 100, '%'), 'con': SliderRow(tr('Contrast'), 70, 130, 100, '%'),
                     'bri': SliderRow(tr('Brightness'), -30, 30, 0), 'temp': SliderRow(tr('Temperature'), -20, 20, 0)}
        for s in self.rows.values():
            s.changed.connect(self.on_slider)
            l2.addWidget(s)
        self.v.addWidget(c2)
        c3, l3 = self.card()
        l3.addWidget(label(tr('Saved profiles'), 'h2'))
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.activated.connect(self.on_profile)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr('Profile name'))
        save = QPushButton(tr('Save'))
        save.clicked.connect(self.save_profile)
        self.delete = QPushButton(tr('Delete'))
        self.delete.setObjectName('danger')
        self.delete.setToolTip(tr('Delete the selected profile'))
        self.delete.clicked.connect(self.delete_profile)
        row.addWidget(self.combo, 1)
        row.addWidget(self.delete)
        row.addWidget(self.name, 1)
        row.addWidget(save)
        l3.addLayout(row)
        self.v.addWidget(c3)
        self.v.addWidget(help_label(tr('In exclusive fullscreen games the filter may not show: use borderless mode.')))
        self.v.addStretch(1)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.commit)
        self.load()

    def load(self):
        for k, s in self.rows.items():
            s.set_silent(self.win.s['color'][k])
        self.sw.set_silent(self.win.s['color_on'])
        self.combo.clear()
        self.combo.addItem(tr('Choose a profile...'))
        for n in self.win.s['color_profiles']:
            self.combo.addItem(n)
        self.delete.setEnabled(False)
        self.load_monitors()

    def load_monitors(self):
        names = {}
        for sc in QApplication.screens():
            try:
                names[monitor_device(sc.nativeInterface().handle())] = (sc.manufacturer().split(' ')[0] + ' ' + sc.model()).strip()
            except Exception:
                pass
        mons = monitors()
        cur = self.win.s.get('color_monitor', 'all')
        self.mon.clear()
        self.mon.addItem(tr('All screens'), 'all')
        for i, (dev, w, h, primary) in enumerate(mons):
            text = '%d. %s  %dx%d' % (i + 1, names.get(dev) or tr('Screen {n}', n=i + 1), w, h)
            self.mon.addItem(text + ('  ' + tr('(main)') if primary else ''), dev)
        i = self.mon.findData(cur)
        self.mon.setCurrentIndex(max(0, i))
        many = len(mons) > 1 or i > 0
        self.mon_label.setVisible(many)
        self.mon.setVisible(many)
        self.single = self.mon.currentData() != 'all'
        self.mon_note.setVisible(self.single)
        self.rows['sat'].setEnabled(not self.single)

    def on_show(self):
        self.load()

    def values(self):
        return {k: s.value() for k, s in self.rows.items()}

    def on_slider(self):
        self.preset.set_value(None)
        self.timer.start(50)

    def on_preset(self, key):
        for k, v in PRESETS[key].items():
            self.rows[k].set_silent(v)
        self.commit()

    def on_monitor(self, _):
        self.win.s['color_monitor'] = self.mon.currentData() or 'all'
        self.load_monitors()
        self.commit()

    def on_switch(self, on):
        self.win.s['color_on'] = on
        self.commit()

    def commit(self):
        self.win.s['color'] = self.values()
        if not self.win.apply_color():
            self.sw.set_silent(False)
            self.win.s['color_on'] = False
            ask(self.win, tr('Filter not applied'), tr('Windows refused the request. Close the Magnifier or other color filters and try again.'))
        cfg.save(self.win.s)

    def on_profile(self, _):
        vals = self.win.s['color_profiles'].get(self.combo.currentText()) if self.combo.currentIndex() > 0 else None
        self.delete.setEnabled(bool(vals))
        if vals:
            for k, v in vals.items():
                self.rows[k].set_silent(v)
            self.commit()

    def save_profile(self):
        n = self.name.text().strip()
        if n:
            self.win.s['color_profiles'][n] = self.values()
            cfg.save(self.win.s)
            self.name.clear()
            self.load()

    def delete_profile(self):
        n = self.combo.currentText()
        if self.combo.currentIndex() <= 0 or n not in self.win.s['color_profiles']:
            return
        if not ask(self.win, tr('Delete profile?'), tr('"{name}" will be removed. Games that use it go back to no color profile.', name=n),
                   tr('Delete'), tr('Cancel')):
            return
        del self.win.s['color_profiles'][n]
        for gs in self.win.s['games'].values():
            if isinstance(gs, dict) and gs.get('color_profile') == n:
                gs['color_profile'] = ''
        cfg.save(self.win.s)
        self.load()
