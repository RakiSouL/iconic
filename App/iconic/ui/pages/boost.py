# Boost: the page of the boost engine (core/boost.py), which runs in its own thread started by the window.
# When a game starts it gets the processor first, background apps move behind it, the power plan goes to the
# fastest one and the PC stays awake; when the game closes everything goes back. Plus the balancer.
import os, time
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QPushButton, QHBoxLayout, QVBoxLayout, QComboBox, QFileDialog
from ...lang import tr
from ...core import boost, settings as cfgmod, system
from ...core.color import PRESETS as COLOR_PRESETS, PRESET_NAMES as COLOR_NAMES
from ..widgets import Page, label, help_label, line, Switch, Segmented, setting_row, icon_button, FlowLayout, toast

PRIORITY_NAMES = {'high': 'High', 'above': 'Above normal', 'none': "Don't change"}


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif it.layout() is not None:
            _clear(it.layout())


class BoostPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Boost'), tr('When a game starts, Iconic gives it the processor first and moves the other programs '
                                             'behind it. When you close the game, everything goes back as it was.'))
        self.st, self._lib_key, self._sig = None, None, {}

        # status
        c, l = self.card()
        top = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(2)
        self.state = label(tr('Waiting for a game'), 'mid')
        box.addWidget(self.state)
        self.detail = label('', 'muted', True)
        box.addWidget(self.detail)
        top.addLayout(box, 1)
        self.sw_on = Switch()
        self.sw_on.toggled.connect(lambda on: self._set('on', on))
        top.addWidget(self.sw_on, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(top)
        self.pills_host = QWidget()
        self.pills = FlowLayout(self.pills_host, 6)
        l.addWidget(self.pills_host)
        self.v.addWidget(c)

        # what happens when a game starts
        c, l = self.card()
        l.addWidget(label(tr('When a game starts'), 'h2'))
        self.prio = Segmented([(tr(PRIORITY_NAMES[k]), k) for k in ('high', 'above', 'none')], 'high')
        self.prio.changed.connect(lambda v: self._set('priority', v))
        setting_row(l, tr('Game priority'), tr('High is right for almost every game. Some anti-cheats do not allow it: '
                                               'then the game keeps its priority and the rest still applies.'), self.prio, True)
        self.sw = {}
        for key, title, hint in (
                ('background', tr('Background apps behind the game'),
                 tr('Browsers, launchers, OneDrive, Dropbox and Spotify go below normal while you play. Discord stays as it is.')),
                ('power', tr('Fastest power plan'),
                 tr('High performance while you play (or Iconic Ultimate Performance, if you turned it on in Tweaks), '
                    'then the plan you had before.')),
                ('awake', tr('Keep the PC and the screen on'), tr('No sleep and no screen off while a game is open.')),
                ('stream', tr('Streaming apps first'),
                 tr('OBS, Streamlabs and Medal get a little more priority than the rest, so the recording does not stutter.'))):
            sw = Switch()
            sw.toggled.connect(lambda on, k=key: self._set(k, on))
            setting_row(l, title, hint, sw)
            self.sw[key] = sw
        self.color_combo = QComboBox()
        self.color_combo.setMinimumWidth(180)
        self.color_combo.activated.connect(lambda _: self._set('color_profile', self.color_combo.currentData() or ''))
        setting_row(l, tr('Color profile while playing'), tr('Turns on while a game is open and off when you close it.'),
                    self.color_combo)
        self.v.addWidget(c)

        # balancer
        c, l = self.card()
        r = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(1)
        box.addWidget(label(tr('Balancer'), 'h2'))
        box.addWidget(help_label(tr('When the processor is busy and a program in the background takes more than 15% of it for '
                                    '3 seconds, Iconic lowers its priority until it calms down. The game and the window in '
                                    'front are never touched.')))
        r.addLayout(box, 1)
        self.sw_bal = Switch()
        self.sw_bal.toggled.connect(lambda on: self._set('balancer', on))
        r.addWidget(self.sw_bal, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(r)
        self.bal_list = QVBoxLayout()
        self.bal_list.setSpacing(4)
        l.addLayout(self.bal_list)
        self.bal_note = label('', 'muted', True)
        l.addWidget(self.bal_note)
        self.v.addWidget(c)

        # games found
        c, l = self.card()
        r = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(1)
        self.lib_title = label(tr('Your games'), 'h2')
        box.addWidget(self.lib_title)
        box.addWidget(help_label(tr('Found in Steam, Epic, GOG, Ubisoft, Xbox, Riot and EA. A program from these folders counts '
                                    'as a game when it opens a window. Turn one off to leave it alone.')))
        r.addLayout(box, 1)
        b = QPushButton(tr('Add a game'))
        b.clicked.connect(self.add_game)
        r.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        b = QPushButton(tr('Look again'))
        b.clicked.connect(self.rescan)
        r.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(r)
        self.lib = QVBoxLayout()
        self.lib.setSpacing(6)
        l.addLayout(self.lib)
        self.v.addWidget(c)

        # activity
        c, l = self.card()
        l.addWidget(label(tr('Activity'), 'h2'))
        self.log = QVBoxLayout()
        self.log.setSpacing(3)
        l.addLayout(self.log)
        self.v.addWidget(c)
        self.v.addStretch(1)

    # ------------------------------------------------------------ settings
    def cfg(self):
        return self.win.s['boost']

    def _set(self, key, value):
        self.cfg()[key] = value
        cfgmod.save(self.win.s)
        self.win.boost_config()
        if key == 'on':
            toast(tr('Boost on') if value else tr('Boost off'), 'boost')

    def on_show(self):
        c = self.cfg()
        self.sw_on.set_silent(bool(c['on']))
        self.prio.set_value(c.get('priority', 'high'))
        for k, sw in self.sw.items():
            sw.set_silent(bool(c.get(k)))
        self.sw_bal.set_silent(bool(c.get('balancer')))
        self.color_combo.clear()
        self.color_combo.addItem(tr('None'), '')
        for k in COLOR_PRESETS:
            self.color_combo.addItem(tr(COLOR_NAMES[k]), k)
        for n in self.win.s['color_profiles']:
            self.color_combo.addItem(n, n)
        self.color_combo.setCurrentIndex(max(0, self.color_combo.findData(c.get('color_profile', ''))))
        self._lib_key, self._sig = None, {}
        self.update_status(self.win.boost_status)

    # ------------------------------------------------------------ games
    def add_game(self):
        path, _ = QFileDialog.getOpenFileName(self, tr('Add a game'), 'C:\\', tr('Programs') + ' (*.exe)')
        if not path:
            return
        path = os.path.normpath(path)
        extra = self.cfg().setdefault('extra', [])
        if path.lower() not in [x.lower() for x in extra]:
            extra.append(path)
            cfgmod.save(self.win.s)
            self.win.boost_config()
        self._lib_key = None
        self._library()

    def remove_extra(self, path):
        self.cfg()['extra'] = [x for x in self.cfg().get('extra', []) if x != path]
        cfgmod.save(self.win.s)
        self.win.boost_config()
        self._lib_key = None
        self._library()

    def toggle_game(self, d, on):
        off = [x for x in self.cfg().get('off', []) if x != os.path.normcase(d)]
        if not on:
            off.append(os.path.normcase(d))
        self.cfg()['off'] = off
        cfgmod.save(self.win.s)
        self.win.boost_config()

    def rescan(self):
        self.win.boost_rescan()
        toast(tr('Looking for games...'), 'refresh')

    def _library(self):
        games = self.win.boost_library
        extra = self.cfg().get('extra', [])
        key = (tuple(g['dir'] for g in games), tuple(extra))
        if key == self._lib_key:
            return
        self._lib_key = key
        _clear(self.lib)
        off = set(self.cfg().get('off', []))
        n = 0
        for g in games:
            self._lib_row(g['name'], '%s · %s' % (g['source'], g['dir']), os.path.normcase(g['dir']) not in off,
                          lambda on, d=g['dir']: self.toggle_game(d, on), n == 0)
            n += 1
        for x in extra:
            self._lib_row(os.path.splitext(os.path.basename(x))[0], tr('Added by you') + ' · ' + x, None,
                          lambda _=False, x=x: self.remove_extra(x), n == 0)
            n += 1
        if not n:
            self.lib.addWidget(label(tr('No games found yet. Press Look again after installing one, or add it by hand.'), 'muted', True))
        self.lib_title.setText(tr('Your games ({n})', n=n) if n else tr('Your games'))

    def _lib_row(self, name, sub, on, fn, first):
        if not first:
            self.lib.addWidget(line())
        r = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(0)
        box.addWidget(label(name))
        s = label(sub, 'small')
        s.setToolTip(sub)
        box.addWidget(s)
        r.addLayout(box, 1)
        if on is None:
            b = icon_button('delete', tr('Remove'))
            b.clicked.connect(fn)
            r.addWidget(b)
        else:
            sw = Switch(on)
            sw.toggled.connect(fn)
            r.addWidget(sw)
        self.lib.addLayout(r)

    # ------------------------------------------------------------ live status (every 1.5 s from the boost thread)
    def _changed(self, name, value):
        if self._sig.get(name) == value:
            return False
        self._sig[name] = value
        return True

    def update_status(self, st):
        self.st = st
        if not self.isVisible() and self._lib_key is not None:
            return
        self._library()
        if st is None:
            return
        c = self.cfg()
        games = st['games']
        if not c['on']:
            self.state.setText(tr('Boost is off'))
            self.detail.setText(tr('Turn it on and Iconic takes care of the next game you open.'))
        elif games:
            g = games[0]
            self.state.setText(tr('{game} is running', game=g['name']))
            self.detail.setText(tr('For {n} min. Close the game and everything goes back as it was.', n=g['minutes']) if g['minutes']
                                else tr('Just started. Close the game and everything goes back as it was.'))
        else:
            self.state.setText(tr('Waiting for a game'))
            self.detail.setText(tr('{n} games found. Open one and Boost starts by itself.', n=st['library'] + len(c.get('extra', []))))
        pills = []
        if c['on'] and games:
            g = games[0]
            if g['prio'] == 'protected':
                pills = [(tr('Protected by anti-cheat: priority unchanged'), 'pill_warn')]
            elif g['prio'] in PRIORITY_NAMES and g['prio'] != 'none':
                pills = [(tr('Priority {p}', p=tr(PRIORITY_NAMES[g['prio']])), 'pill_acc')]
            if st['plan']:
                pills.append((st['plan'], 'pill_acc'))
            if st['awake']:
                pills.append((tr('PC awake'), 'pill_acc'))
            if st['lowered']:
                pills.append((tr('{n} apps behind the game', n=len(st['lowered'])), 'pill_acc'))
            if st['boosted']:
                pills.append((tr('Streaming first'), 'pill_acc'))
        pills.append((tr('Processor {n}%', n=st['total']), 'pill_muted'))
        if self._changed('pills', pills):
            _clear(self.pills)
            for t, obj in pills:
                self.pills.addWidget(label(t, obj))
            self.pills_host.updateGeometry()

        rows = [(r['name'], tr('{cpu}% of the processor, slowed for {s} s', cpu=r['cpu'], s=r['seconds'])) for r in st['slowed']]
        if self._changed('bal', rows):
            _clear(self.bal_list)
            for name, txt in rows:
                row = QHBoxLayout()
                row.addWidget(label(name), 1)
                row.addWidget(label(txt, 'muted'))
                self.bal_list.addLayout(row)
        if not c.get('balancer'):
            self.bal_note.setText(tr('The balancer is off.'))
        elif st['slowed_total']:
            self.bal_note.setText(tr('Programs slowed down since Iconic started: {n}.', n=st['slowed_total']))
        else:
            self.bal_note.setText(tr('No program has needed it so far.'))

        events = list(reversed(st['events']))[:10]
        if not self._changed('log', [(t, key) for t, key, _ in events]):
            return
        _clear(self.log)
        for t, key, kw in events:
            row = QHBoxLayout()
            tl = label(time.strftime('%H:%M', time.localtime(t)), 'small')
            tl.setFixedWidth(44)
            row.addWidget(tl)
            row.addWidget(label(tr(boost.EVENTS[key], **kw), None, True), 1)
            self.log.addLayout(row)
        if not events:
            self.log.addWidget(label(tr('Nothing yet: what Boost does will show up here.'), 'muted'))
