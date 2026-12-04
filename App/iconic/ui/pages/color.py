# Color: vibrance, contrast, brightness and temperature of the whole screen.
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QPushButton, QHBoxLayout, QVBoxLayout, QComboBox, QLineEdit
from ...lang import tr
from ...core import settings as cfg
from ...core.color import PRESETS, PRESET_NAMES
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
        row.addWidget(self.combo, 1)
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
        vals = self.win.s['color_profiles'].get(self.combo.currentText())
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
