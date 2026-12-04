# Auto Clicker: one big Start button, speed presets, where to click, when to stop, and a hotkey.
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout, QDoubleSpinBox, QSpinBox
from ...lang import tr, number
from ...core import settings as cfgmod, inputs
from ..widgets import Page, label, help_label, line, Switch, Segmented, SliderRow, KeyButton, ask, toast

SPEEDS = [('Slow', 5.0), ('Normal', 10.0), ('Fast', 20.0), ('Turbo', 50.0)]
COUNTDOWN = 3


class ClickerPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Auto Clicker'), tr('Clicks for you, as fast as you want. Choose the speed, press Start or the hotkey, '
                                                     'and press it again (or Esc) to stop.'))
        c = win.s['clicker']
        self.job = None
        self.count_left = 0
        self.count_for = None      # 'start' or 'pick'
        self._loading = True

        # ---- start card
        hero, lh = self.card(margins=(22, 18, 22, 18))
        top = QHBoxLayout()
        top.setSpacing(18)
        box = QVBoxLayout()
        box.setSpacing(2)
        self.state = label(tr('Ready'), 'hero')
        self.detail = label('', 'muted', True)
        box.addWidget(self.state)
        box.addWidget(self.detail)
        top.addLayout(box, 1)
        self.b_start = QPushButton(tr('Start'))
        self.b_start.setObjectName('bigstart')
        self.b_start.setMinimumWidth(190)
        self.b_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_start.clicked.connect(self.on_start_button)
        top.addWidget(self.b_start, 0, Qt.AlignmentFlag.AlignVCenter)
        lh.addLayout(top)
        lh.addWidget(line())
        hk = QHBoxLayout()
        hk.addWidget(label(tr('Hotkey')))
        self.hk = KeyButton(c.get('hotkey', 'F6'))
        self.hk.changed.connect(self.on_hotkey)
        hk.addWidget(self.hk)
        hk.addSpacing(14)
        self.trigger = Segmented([(tr('Press to start, press to stop'), 'toggle'), (tr('Clicks while held down'), 'hold')],
                                 c.get('trigger', 'toggle'))
        self.trigger.changed.connect(lambda v: self.set_opt('trigger', v))
        hk.addWidget(self.trigger)
        hk.addStretch(1)
        lh.addLayout(hk)
        self.v.addWidget(hero)

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        # ---- speed
        cs, ls = self.card()
        ls.addWidget(label(tr('Speed'), 'h2'))
        self.speed_seg = Segmented([(tr(n), v) for n, v in SPEEDS] + [(tr('Custom'), 'custom')], None, allow_none=True)
        self.speed_seg.changed.connect(self.on_speed_preset)
        ls.addWidget(self.speed_seg, 0, Qt.AlignmentFlag.AlignLeft)
        r = QHBoxLayout()
        self.cps = QDoubleSpinBox()
        self.cps.setRange(0.1, 100.0)
        self.cps.setDecimals(1)
        self.cps.setSingleStep(1.0)
        self.cps.setValue(float(c.get('cps', 10.0)))
        self.cps.setFixedWidth(110)
        self.cps.valueChanged.connect(self.on_cps)
        r.addWidget(self.cps)
        r.addWidget(label(tr('clicks per second')))
        r.addStretch(1)
        ls.addLayout(r)
        self.every = label('', 'muted')
        ls.addWidget(self.every)
        self.rand = SliderRow(tr('Random variation'), 0, 50, int(c.get('random', 0)), '%', width=150)
        self.rand.setToolTip(tr('Changes the time between clicks a little, so they look less like a machine.'))
        self.rand.changed.connect(lambda: self.set_opt('random', self.rand.value()))
        ls.addWidget(self.rand)
        ls.addStretch(1)
        grid.addWidget(cs, 0, 0)

        # ---- click type
        ck, lk = self.card()
        lk.addWidget(label(tr('Click'), 'h2'))
        self.button = Segmented([(tr('Left'), 'left'), (tr('Right'), 'right'), (tr('Middle'), 'middle')], c.get('button', 'left'))
        self.button.changed.connect(lambda v: self.set_opt('button', v))
        lk.addWidget(label(tr('Mouse button'), 'muted'))
        lk.addWidget(self.button, 0, Qt.AlignmentFlag.AlignLeft)
        self.double = Segmented([(tr('Single click'), False), (tr('Double click'), True)], bool(c.get('double')))
        self.double.changed.connect(lambda v: self.set_opt('double', v))
        lk.addWidget(label(tr('Type'), 'muted'))
        lk.addWidget(self.double, 0, Qt.AlignmentFlag.AlignLeft)
        lk.addStretch(1)
        grid.addWidget(ck, 0, 1)

        # ---- where
        cw, lw = self.card()
        lw.addWidget(label(tr('Where to click'), 'h2'))
        self.where = Segmented([(tr('Where the mouse is'), 'cursor'), (tr('Fixed point'), 'fixed')], c.get('where', 'cursor'))
        self.where.changed.connect(self.on_where)
        lw.addWidget(self.where, 0, Qt.AlignmentFlag.AlignLeft)
        pr = QHBoxLayout()
        self.px, self.py = QSpinBox(), QSpinBox()
        for sp, k in ((self.px, 'x'), (self.py, 'y')):
            sp.setRange(-10000, 20000)
            sp.setValue(int(c.get(k, 0)))
            sp.setFixedWidth(96)
            sp.valueChanged.connect(lambda v, k=k: self.set_opt(k, v))
        self.b_pick = QPushButton(tr('Pick the point'))
        self.b_pick.clicked.connect(self.pick_point)
        for w in (label('X'), self.px, label('Y'), self.py, self.b_pick):
            pr.addWidget(w)
        pr.addStretch(1)
        lw.addLayout(pr)
        self.pick_hint = label(tr('Press "Pick the point", then put the mouse where you want the clicks: '
                                  'Iconic saves the position after {n} seconds.', n=COUNTDOWN), 'muted', True)
        lw.addWidget(self.pick_hint)
        lw.addStretch(1)
        grid.addWidget(cw, 1, 0)

        # ---- stop
        cst, lst = self.card()
        lst.addWidget(label(tr('When to stop'), 'h2'))
        self.stop = Segmented([(tr('Manually'), 'never', tr('Clicks until you press the hotkey, Stop or Esc.')),
                               (tr('After N clicks'), 'clicks'), (tr('After a time'), 'time')], c.get('stop', 'never'))
        self.stop.changed.connect(self.on_stop_mode)
        lst.addWidget(self.stop, 0, Qt.AlignmentFlag.AlignLeft)
        sr = QHBoxLayout()
        self.n_clicks = QSpinBox()
        self.n_clicks.setRange(1, 1000000)
        self.n_clicks.setValue(int(c.get('stop_clicks', 100)))
        self.n_clicks.setFixedWidth(110)
        self.n_clicks.valueChanged.connect(lambda v: self.set_opt('stop_clicks', v))
        self.l_clicks = label(tr('clicks'))
        self.n_secs = QSpinBox()
        self.n_secs.setRange(1, 86400)
        self.n_secs.setValue(int(c.get('stop_secs', 10)))
        self.n_secs.setFixedWidth(110)
        self.n_secs.valueChanged.connect(lambda v: self.set_opt('stop_secs', v))
        self.l_secs = label(tr('seconds'))
        for w in (self.n_clicks, self.l_clicks, self.n_secs, self.l_secs):
            sr.addWidget(w)
        sr.addStretch(1)
        lst.addLayout(sr)
        mr = QHBoxLayout()
        mb = QVBoxLayout()
        mb.setSpacing(1)
        mb.addWidget(label(tr('Stop if I move the mouse')))
        self.move_hint = label(tr('Handy safety brake. Only when clicking where the mouse is.'), 'muted', True)
        mb.addWidget(self.move_hint)
        mr.addLayout(mb, 1)
        self.stop_move = Switch(bool(c.get('stop_move')))
        self.stop_move.toggled.connect(lambda v: self.set_opt('stop_move', v))
        mr.addWidget(self.stop_move)
        lst.addLayout(mr)
        lst.addStretch(1)
        grid.addWidget(cst, 1, 1)
        self.v.addLayout(grid)
        self.v.addWidget(help_label(tr('From the Start button the clicks begin after {n} seconds, so you have time to move the mouse. '
                                       'With the hotkey they begin at once. Esc always stops everything.', n=COUNTDOWN)))
        self.v.addStretch(1)

        self.t_count = QTimer(self)
        self.t_count.setInterval(1000)
        self.t_count.timeout.connect(self._tick)
        self.t_status = QTimer(self)
        self.t_status.setInterval(100)
        self.t_status.timeout.connect(self._status)
        self._loading = False
        self._sync_speed()
        self.on_where(self.where.value, save=False)
        self.on_stop_mode(self.stop.value, save=False)
        self.show_idle()

    # ------------------------------------------------------------ options
    @property
    def c(self):
        return self.win.s['clicker']

    def set_opt(self, k, v):
        if self._loading:
            return
        self.c[k] = v
        cfgmod.save(self.win.s)
        if not self.running():
            self.show_idle()

    def _sync_speed(self):
        v = self.cps.value()
        match = next((s for _, s in SPEEDS if abs(s - v) < 0.01), 'custom')
        self.speed_seg.set_value(match)
        ms = 1000.0 / v
        self.every.setText(tr('One click every {ms} ms', ms=number(ms, 0) if ms >= 10 else number(ms, 1)))

    def on_speed_preset(self, v):
        if v == 'custom':
            self.cps.setFocus()
            self.cps.selectAll()
            return
        self.cps.setValue(float(v))

    def on_cps(self, v):
        self._sync_speed()
        self.set_opt('cps', round(float(v), 1))

    def on_where(self, v, save=True):
        fixed = v == 'fixed'
        for w in (self.px, self.py, self.b_pick, self.pick_hint):
            w.setEnabled(fixed)
        self.stop_move.setEnabled(not fixed)
        if save:
            self.set_opt('where', v)

    def on_stop_mode(self, v, save=True):
        self.n_clicks.setVisible(v == 'clicks')
        self.l_clicks.setVisible(v == 'clicks')
        self.n_secs.setVisible(v == 'time')
        self.l_secs.setVisible(v == 'time')
        if save:
            self.set_opt('stop', v)

    def on_hotkey(self, name, _mods):
        if name in inputs.HOTKEY_FORBIDDEN:
            ask(self.win, tr('Key not allowed'), tr('Choose another key: {key} is needed to use the PC.', key=inputs.key_label(name)))
            self.hk.set_key(self.c.get('hotkey', 'F6'))
            return
        who = self.win.hotkey_owner(name, 'clicker')
        if who:
            ask(self.win, tr('Hotkey already used'), tr('{key} is already used by {who}. Choose another key.',
                                                        key=inputs.key_label(name), who=who))
            self.hk.set_key(self.c.get('hotkey', 'F6'))
            return
        self.set_opt('hotkey', name)

    # ------------------------------------------------------------ fixed point
    def pick_point(self):
        if self.count_for:
            return
        self.count_for = 'pick'
        self.count_left = COUNTDOWN
        self.b_pick.setText(tr('Move the mouse... {n}', n=self.count_left))
        self.t_count.start()

    # ------------------------------------------------------------ start / stop
    def running(self):
        return self.job is not None and self.job.alive()

    def on_start_button(self):
        if self.running():
            self.stop_click()
        elif self.count_for == 'start':
            self.cancel_countdown()
        elif not self.count_for:
            self.count_for = 'start'
            self.count_left = COUNTDOWN
            self._show_countdown()
            self.t_count.start()

    def _show_countdown(self):
        self.state.setText(tr('Starting in {n}...', n=self.count_left))
        self.detail.setText(tr('Move the mouse where you want to click. Press the button again to cancel.'))
        self.b_start.setText(tr('Cancel'))

    def cancel_countdown(self):
        self.t_count.stop()
        self.count_for = None
        self.b_pick.setText(tr('Pick the point'))
        self.show_idle()

    def _tick(self):
        self.count_left -= 1
        if self.count_for == 'pick':
            if self.count_left > 0:
                self.b_pick.setText(tr('Move the mouse... {n}', n=self.count_left))
                return
            self.t_count.stop()
            self.count_for = None
            x, y = inputs.cursor_pos()
            self.px.setValue(x)
            self.py.setValue(y)
            self.b_pick.setText(tr('Pick the point'))
            toast(tr('Point saved: {x}, {y}', x=x, y=y), 'check')
            return
        if self.count_left > 0:
            self._show_countdown()
            return
        self.t_count.stop()
        self.count_for = None
        self.start_click()

    def start_click(self):
        if self.running():
            return
        if self.count_for:
            self.t_count.stop()
            self.count_for = None
        self.job = inputs.Job(inputs.clicker, dict(self.c))
        self.b_start.setText(tr('Stop'))
        self.b_start.setProperty('running', True)
        self._repolish()
        self.state.setText(tr('Clicking...'))
        self.t_status.start()
        self._status()

    def stop_click(self):
        if self.job is not None:
            self.job.stop.set()

    def _status(self):
        if self.job is None:
            return
        n = self.job.status.get('count', 0)
        if self.job.alive():
            self.detail.setText(tr('{n} clicks so far. Press {key} or Esc to stop.', n=n, key=inputs.key_label(self.c.get('hotkey')))
                                if self.c.get('hotkey') else tr('{n} clicks so far. Press Esc to stop.', n=n))
            return
        self.t_status.stop()
        reason = self.job.status.get('reason') or tr('Stopped')
        self.job = None
        self.show_idle()
        self.state.setText(reason)
        self.detail.setText(tr('{n} clicks.', n=n) + '  ' + self._summary())
        if not self.win.isActiveWindow():
            toast(tr('Auto clicker stopped: {n} clicks', n=n), 'clicker')

    def _repolish(self):
        self.b_start.style().unpolish(self.b_start)
        self.b_start.style().polish(self.b_start)

    def _summary(self):
        c = self.c
        btn = {'left': tr('Left'), 'right': tr('Right'), 'middle': tr('Middle')}.get(c.get('button'), tr('Left'))
        what = tr('{button} double click', button=btn) if c.get('double') else tr('{button} click', button=btn)
        parts = [tr('{what}, {n} per second', what=what, n=number(float(c.get('cps', 10)), 1).rstrip('0').rstrip('.,'))]
        if c.get('where') == 'fixed':
            parts.append(tr('at {x}, {y}', x=c.get('x', 0), y=c.get('y', 0)))
        if c.get('stop') == 'clicks':
            parts.append(tr('stops after {n} clicks', n=c.get('stop_clicks', 100)))
        elif c.get('stop') == 'time':
            parts.append(tr('stops after {n} seconds', n=c.get('stop_secs', 10)))
        return ', '.join(parts) + '.'

    def show_idle(self):
        self.b_start.setText(tr('Start'))
        self.b_start.setProperty('running', False)
        self._repolish()
        self.state.setText(tr('Ready'))
        key = self.c.get('hotkey')
        start = tr('Press Start or {key}.', key=inputs.key_label(key)) if key else tr('Press Start.')
        self.detail.setText(self._summary() + '  ' + start)

    # ------------------------------------------------------------ hotkeys (called by the window)
    def hotkeys(self):
        key = self.c.get('hotkey')
        if not key:
            return []
        if self.c.get('trigger') == 'hold':
            return [(key, self.start_click, self.stop_click)]
        return [(key, self.toggle, None)]

    def toggle(self):
        if self.running():
            self.stop_click()
        else:
            self.start_click()

    def stop_all(self):
        was = self.running() or self.count_for == 'start'
        if self.count_for:
            self.cancel_countdown()
        self.stop_click()
        return was

    def on_show(self):
        self.hk.set_key(self.c.get('hotkey', ''))
