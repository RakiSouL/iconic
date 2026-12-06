# Games: a real optimizer. Changes the graphics settings inside each game's own config file
# (textures, shadows, effects, resolution, FPS...), with one-click presets from Potato to Quality,
# backups of the original file, and optional Windows boosts per game.
import os
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QWidget, QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout, QComboBox, QFileDialog,
                               QButtonGroup, QSizePolicy)
from ...lang import tr
from ...core import settings as cfgmod, games, tweaks, system, nvidia
from ...core.color import PRESETS as COLOR_PRESETS, PRESET_NAMES as COLOR_NAMES
from ..widgets import Page, label, help_label, line, Switch, Segmented, ask, run_batch, summarize, toast

PRESET_INFO = {
    'potato': ('Potato', 'Everything at the minimum, textures included. The game looks simple and blocky, but runs on any PC.'),
    'performance': ('Performance', 'Low graphics with good visibility: the choice of competitive players.'),
    'balanced': ('Balanced', 'Medium settings: looks good and stays smooth.'),
    'quality': ('Quality', 'High settings for strong PCs.'),
}

BOOST_INFO = {
    'cpu': ('High CPU priority', 'Windows gives the game more processor time than the programs in the background.'),
    'gpu': ('Use the powerful graphics card', 'On laptops with two graphics cards, the game always uses the faster one.'),
    'fso': ('Disable fullscreen optimizations', 'Can reduce input lag and stutter in some games.'),
}


class PresetTile(QPushButton):
    """A big checkable button with a title and a description that wraps (as tall as its text needs)."""

    def __init__(self, key):
        super().__init__()
        self.setObjectName('preset')
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        name, desc = PRESET_INFO[key]
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 12)
        v.setSpacing(3)
        for w in (label(tr(name), 'tile'), label(tr(desc), 'muted', True)):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            v.addWidget(w)
        v.addStretch(1)
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)   # same height for the whole row
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return max(80, self.layout().heightForWidth(w))

    def sizeHint(self):
        return QSize(180, self.heightForWidth(180))

    def minimumSizeHint(self):
        return QSize(120, 80)


def short_path(p, keep=4):
    """C:\\...\\Saved\\Config\\WindowsClient\\GameUserSettings.ini: long paths would make the page wider than the window."""
    parts = p.split(os.sep)
    if len(parts) <= keep + 1:
        return p
    return os.sep.join([parts[0], '...'] + parts[-keep:])


class ControlRow:
    """One graphics setting: name on the left, options on the right, and what the game uses now."""

    def __init__(self, page, c, grid, row):
        self.c, self.page = c, page
        self.name = label(tr(c['label']))
        self.name.setMinimumWidth(170)
        self.now = label('', 'small')
        box = QVBoxLayout()
        box.setSpacing(0)
        box.addWidget(self.name)
        box.addWidget(self.now)
        grid.addLayout(box, row, 0)
        if c.get('type') == 'fps':
            self.w = QComboBox()
            self.w.setMinimumWidth(170)
            self.w.activated.connect(lambda _: page.on_control())
            grid.addWidget(self.w, row, 1, Qt.AlignmentFlag.AlignLeft)
        else:
            self.w = Segmented([(tr(o), i) for i, o in enumerate(c['options'])], None, allow_none=True)
            self.w.changed.connect(lambda _: page.on_control())
            grid.addWidget(self.w, row, 1, Qt.AlignmentFlag.AlignLeft)
        self.cur = None

    def is_fps(self):
        return self.c.get('type') == 'fps'

    def text_of(self, v):
        if v is None:
            return tr('custom value')
        if self.is_fps():
            return tr('Unlimited') if v == 'unl' else tr('{n} FPS', n=v)
        return tr(self.c['options'][v])

    def load(self, cur, avail):
        self.cur = cur
        if self.is_fps():
            self.w.clear()
            self.w.addItem(tr("Don't change"), None)
            self.w.addItem(tr('Unlimited'), 'unl')
            vals = list(games.FPS_CHOICES)
            if isinstance(cur, int) and cur not in vals:
                vals = sorted(vals + [cur])
            for n in vals:
                self.w.addItem(tr('{n} FPS', n=n), n)
            self.set(cur)
        else:
            self.w.set_value(cur)
        self.w.setEnabled(avail)
        self.name.setEnabled(avail)
        tip = '' if avail else tr('This setting is not in your config file (start the game once, or it may be from another version).')
        self.w.setToolTip(tip)
        self.name.setToolTip(tip)

    def set(self, v):
        if self.is_fps():
            i = self.w.findData(v) if v is not None else 0
            self.w.setCurrentIndex(max(0, i))
        else:
            self.w.set_value(v)

    def value(self):
        if not self.w.isEnabled():
            return None
        return self.w.currentData() if self.is_fps() else self.w.value

    def pending(self):
        v = self.value()
        return v is not None and v != self.cur

    def mark(self):
        if not self.w.isEnabled():
            self.now.setText(tr('Not found in the file'))
            self.now.setObjectName('small')
        elif self.pending():
            self.now.setText(tr('Now: {value}', value=self.text_of(self.cur)))
            self.now.setObjectName('changed')
        else:
            self.now.setText(tr('custom value') if self.cur is None else '')
            self.now.setObjectName('small')
        self.now.style().unpolish(self.now)
        self.now.style().polish(self.now)


class GamesPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Games'), tr("A real optimizer: changes the graphics inside each game's own settings file, "
                                              'textures included. The original file is always saved first.'))
        self.g = None
        self.st = {}
        self.rows = []
        self.gseg = Segmented([(g['name'], g['id']) for g in win.games], win.s.get('games_sel') or win.games[0]['id'])
        self.gseg.changed.connect(self.select)
        self.v.addWidget(self.gseg, 0, Qt.AlignmentFlag.AlignLeft)

        # status of the config file
        c, l = self.card()
        top = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(2)
        self.title = label('', 'h2')
        self.path = label('', 'muted', True)
        self.path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        box.addWidget(self.title)
        box.addWidget(self.path)
        top.addLayout(box, 1)
        self.pills = QHBoxLayout()
        self.pills.setSpacing(6)
        top.addLayout(self.pills)
        l.addLayout(top)
        brow = QHBoxLayout()
        self.b_folder = QPushButton(tr('Open folder'))
        self.b_folder.clicked.connect(self.open_folder)
        self.b_unlock = QPushButton(tr('Unlock file'))
        self.b_unlock.clicked.connect(self.unlock)
        b_ref = QPushButton(tr('Read again'))
        b_ref.clicked.connect(self.on_show)
        brow.addWidget(self.b_folder)
        brow.addWidget(self.b_unlock)
        brow.addWidget(b_ref)
        brow.addStretch(1)
        l.addLayout(brow)
        self.note = help_label('')
        l.addWidget(self.note)
        self.v.addWidget(c)

        # presets
        self.v.addWidget(label(tr('Quick presets'), 'h2'))
        pg = QGridLayout()
        pg.setSpacing(10)
        self.pgroup = QButtonGroup(self)
        self.ptiles = {}
        for i, key in enumerate(games.PRESETS):
            t = PresetTile(key)
            t.clicked.connect(lambda _=False, k=key: self.use_preset(k))
            self.pgroup.addButton(t)
            self.ptiles[key] = t
            pg.addWidget(t, 0, i)
            pg.setColumnStretch(i, 1)
        self.v.addLayout(pg)

        # graphics settings (built per game)
        c2, self.l2 = self.card(spacing=10)
        head = QHBoxLayout()
        head.addWidget(label(tr('Graphics settings'), 'h2'), 1)
        b_cur = QPushButton(tr('Back to current'))
        b_cur.clicked.connect(self.back_to_current)
        head.addWidget(b_cur)
        self.l2.addLayout(head)
        self.l2.addWidget(help_label(tr('The highlighted option is what the game uses now. Pick what you want, then press Apply.')))
        self.grid_host = QWidget()
        self.grid_host.setObjectName('cont')
        self.grid = None
        self.l2.addWidget(self.grid_host)
        self.v.addWidget(c2)

        # file options
        c3, l3 = self.card()
        r = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(1)
        box.addWidget(label(tr('Lock the file after applying')))
        box.addWidget(label(tr('Makes the file read-only so the game cannot change your settings back. '
                               'Unlock it to change graphics from inside the game.'), 'muted', True))
        r.addLayout(box, 1)
        self.lock = Switch()
        self.lock.toggled.connect(self.save_game_opts)
        r.addWidget(self.lock)
        l3.addLayout(r)
        self.v.addWidget(c3)

        # NVIDIA driver: potato textures (like NVIDIA Profile Inspector)
        self.nv_card, ln = self.card()
        rn = QHBoxLayout()
        bn = QVBoxLayout()
        bn.setSpacing(1)
        bn.addWidget(label(tr('Potato textures (NVIDIA)'), 'h2'))
        bn.addWidget(label(tr('The NVIDIA driver uses the blurriest textures: flat colors like clay, cleaner view and a few more FPS. '
                              'It changes the game profile of the driver, not the game files. Works best with the Performance or DirectX 11 mode. '
                              'Takes effect the next time you start the game.'), 'muted', True))
        rn.addLayout(bn, 1)
        self.nv_sw = Switch()
        self.nv_sw.toggled.connect(self.on_nvidia)
        rn.addWidget(self.nv_sw)
        ln.addLayout(rn)
        self.v.addWidget(self.nv_card)
        self._nv_ok = None

        # Windows boosts
        self.boost_card, l4 = self.card()
        l4.addWidget(label(tr('Windows boosts for this game'), 'h2'))
        self.bsw = {}
        for i, kind in enumerate(games.BOOSTS):
            if i:
                l4.addWidget(line())
            name, desc = BOOST_INFO[kind]
            rr = QHBoxLayout()
            bx = QVBoxLayout()
            bx.setSpacing(1)
            bx.addWidget(label(tr(name)))
            bx.addWidget(label(tr(desc), 'muted', True))
            rr.addLayout(bx, 1)
            sw = Switch()
            sw.toggled.connect(lambda on, k=kind: self.on_boost(k, on))
            rr.addWidget(sw)
            self.bsw[kind] = sw
            l4.addLayout(rr)
        l4.addWidget(line())
        er = QHBoxLayout()
        self.exe_lbl = label('', 'muted', True)
        er.addWidget(self.exe_lbl, 1)
        b_exe = QPushButton(tr('Locate .exe'))
        b_exe.clicked.connect(self.locate_exe)
        er.addWidget(b_exe)
        l4.addLayout(er)
        self.v.addWidget(self.boost_card)

        # automatic profile
        c5, l5 = self.card()
        r5 = QHBoxLayout()
        b5 = QVBoxLayout()
        b5.setSpacing(1)
        b5.addWidget(label(tr('When the game starts'), 'h2'))
        b5.addWidget(help_label(tr('Iconic turns on a color profile while the game is open, and turns it off when you close it.')))
        r5.addLayout(b5, 1)
        self.auto = Switch()
        self.auto.toggled.connect(self.save_game_opts)
        r5.addWidget(self.auto)
        l5.addLayout(r5)
        r6 = QHBoxLayout()
        r6.addWidget(label(tr('Color profile')))
        self.color_combo = QComboBox()
        self.color_combo.setMinimumWidth(200)
        self.color_combo.activated.connect(lambda _: self.save_game_opts())
        r6.addWidget(self.color_combo)
        r6.addStretch(1)
        l5.addLayout(r6)
        self.v.addWidget(c5)
        self.v.addStretch(1)

        # bottom bar
        self.count = label(tr('No changes'), 'muted')
        b_rest = QPushButton(tr('Restore original'))
        b_rest.clicked.connect(self.restore)
        b_prev = QPushButton(tr('Preview'))
        b_prev.clicked.connect(self.preview)
        self.b_apply = QPushButton(tr('Apply'))
        self.b_apply.setObjectName('primary')
        self.b_apply.setMinimumWidth(130)
        self.b_apply.clicked.connect(self.apply)
        self.foot.addWidget(self.count, 1)
        for b in (b_rest, b_prev, self.b_apply):
            self.foot.addWidget(b)
        self.footbar.show()
        self._loading = False
        self.select(self.gseg.value)

    # ------------------------------------------------------------ game selection
    def gs(self):
        return self.win.s['games'].setdefault(self.g['id'], {})

    def select(self, gid):
        self.g = next((g for g in self.win.games if g['id'] == gid), self.win.games[0])
        self.win.s['games_sel'] = self.g['id']
        self.title.setText(self.g['name'])
        self.note.setText(tr(self.g.get('note', '')))
        self.note.setVisible(bool(self.g.get('note')) and bool(self.win.s.get('show_help', True)))
        self._build_rows()
        self.on_show()
        self.scroll.verticalScrollBar().setValue(0)

    def _build_rows(self):
        old = self.grid_host.layout()
        if old is not None:
            QWidget().setLayout(old)    # moves the old layout and its widgets away so they get deleted
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 4, 0, 0)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(10)
        self.grid.setColumnStretch(2, 1)
        self.rows = [ControlRow(self, c, self.grid, i) for i, c in enumerate(self.g['controls'])]
        self.relayout()

    def on_show(self):
        if self.g is None:
            return
        self._loading = True
        try:
            self.st = games.state(self.g)
        except Exception:
            system.log_error('games state')
            self.st = {'path': games.config_path(self.g), 'exists': False, 'running': False, 'locked': False,
                       'choices': {}, 'available': {}, 'backup': False}
        st = self.st
        self.path.setText(short_path(st['path']) if st['exists'] else tr('Settings file not found. Start {game} once and change any '
                                                                         'setting, then press Read again.', game=self.g['name']))
        self.path.setToolTip(st['path'])
        while self.pills.count():
            w = self.pills.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        if st['exists']:
            self.pills.addWidget(label(tr('File found'), 'pill_ok'))
        else:
            self.pills.addWidget(label(tr('Not found'), 'pill_bad'))
        if st['running']:
            self.pills.addWidget(label(tr('Game running'), 'pill_warn'))
        if st['locked']:
            self.pills.addWidget(label(tr('Locked'), 'pill_muted'))
        if st['backup']:
            self.pills.addWidget(label(tr('Backup saved'), 'pill_acc'))
        self.b_folder.setEnabled(st['exists'])
        self.b_unlock.setVisible(st['locked'])
        for r in self.rows:
            r.load(st['choices'].get(r.c['id']), bool(st['available'].get(r.c['id'])))
        gs = self.gs()
        self.lock.set_silent(bool(gs.get('lock')))
        self.auto.set_silent(bool(gs.get('auto')))
        self.color_combo.clear()
        self.color_combo.addItem(tr('None'), '')
        for k in COLOR_PRESETS:
            self.color_combo.addItem(tr(COLOR_NAMES[k]), k)
        for n in self.win.s['color_profiles']:
            self.color_combo.addItem(n, n)
        i = self.color_combo.findData(gs.get('color_profile', ''))
        self.color_combo.setCurrentIndex(max(0, i))
        self.boost_card.setVisible(bool(self.g.get('boost')))
        if self._nv_ok is None:
            self._nv_ok = nvidia.available()
        nv = bool(self.g.get('nvidia_potato')) and self._nv_ok
        self.nv_card.setVisible(nv)
        if nv:
            self.nv_sw.set_silent(nvidia.is_on(self.g))
        if self.g.get('boost'):
            self.refresh_boosts()
        self._loading = False
        self.on_control()

    # ------------------------------------------------------------ presets and controls
    def choices(self):
        return {r.c['id']: r.value() for r in self.rows}

    def pending(self):
        return [r for r in self.rows if r.pending()]

    def on_control(self):
        if self._loading:
            return
        for r in self.rows:
            r.mark()
        sel = {k: v for k, v in self.choices().items() if v is not None}
        match = None
        for key in games.PRESETS:
            pc = games.preset_choices(self.g, key)
            pc = {k: v for k, v in pc.items() if self.st.get('available', {}).get(k)}
            if pc and all(sel.get(k) == v for k, v in pc.items()):
                match = key
                break
        self.pgroup.setExclusive(False)
        for k, t in self.ptiles.items():
            t.setChecked(k == match)
        self.pgroup.setExclusive(True)
        n = len(self.pending())
        self.count.setText(tr('No changes') if n == 0 else tr('{n} settings will change', n=n))
        self.b_apply.setText(tr('Apply') if n == 0 else tr('Apply ({n})', n=n))
        self.b_apply.setEnabled(n > 0)

    def use_preset(self, key):
        if not self.st.get('exists'):
            ask(self.win, tr('Settings file not found'), tr('Start {game} once and change any setting, then press Read again.',
                                                            game=self.g['name']))
            self.on_control()
            return
        pc = games.preset_choices(self.g, key)
        for r in self.rows:
            if r.c['id'] in pc and r.w.isEnabled():
                r.set(pc[r.c['id']])
        self.on_control()

    def back_to_current(self):
        for r in self.rows:
            r.set(r.cur)
        self.on_control()

    # ------------------------------------------------------------ apply / preview / restore
    def _check_closed(self):
        if games.running(self.g):
            ask(self.win, tr('Close {game} first', game=self.g['name']),
                tr('The game rewrites its settings when it closes, so the changes would be lost. Close it, then press Apply again.'))
            return False
        return True

    def preview(self):
        if not self.st.get('exists'):
            return
        info = games.preview(self.g, self.choices())
        if not info['changes']:
            ask(self.win, tr('No changes'), tr('The file already has these settings.'))
            return
        lines = ['%s:  %s  →  %s' % (k, o.strip('"'), n.strip('"')) for k, o, n in info['changes'][:24]]
        if len(info['changes']) > 24:
            lines.append('...')
        ask(self.win, tr('Lines that will change in the file'), '\n'.join(lines) + '\n\n' + tr('Nothing has been changed yet.'))

    def apply(self):
        pend = self.pending()
        if not pend or not self._check_closed():
            return
        text = '\n'.join('• %s: %s → %s' % (tr(r.c['label']), r.text_of(r.cur), r.text_of(r.value())) for r in pend[:16])
        text += '\n\n' + tr('A copy of the original file is saved: "Restore original" puts it back.')
        if not ask(self.win, tr('Apply to {game}?', game=self.g['name']), text, tr('Apply'), tr('Cancel')):
            return
        g, ch, lock = self.g, self.choices(), self.lock.isChecked()
        results = run_batch(self.win, tr('Applying the settings'), [(g['name'], lambda log: games.apply(g, ch, lock, log))])
        self.on_show()
        summarize(self.win, results, tr('Done'), results[0][2] if results else '',
                  '\n\n' + tr('Start the game to see the new graphics.'))

    def restore(self):
        if not games.original_backup(self.g):
            ask(self.win, tr('Nothing to restore'), tr('No original backup yet: Iconic makes one the first time it changes the file.'))
            return
        if not self._check_closed():
            return
        if not ask(self.win, tr('Restore the original file?'), tr('Puts back the {game} settings file as it was before Iconic changed it.',
                                                                  game=self.g['name']), tr('Restore'), tr('Cancel')):
            return
        g = self.g
        results = run_batch(self.win, tr('Restoring'), [(g['name'], lambda log: games.restore(g, log))])
        self.on_show()
        summarize(self.win, results, tr('Done'), tr('Original settings restored.'))

    def unlock(self):
        games.unlock(self.g)
        toast(tr('File unlocked'), 'lock')
        self.on_show()

    def open_folder(self):
        p = self.st.get('path', '')
        if p and os.path.isfile(p):
            system.open_folder(os.path.dirname(p))

    # ------------------------------------------------------------ options saved per game
    def save_game_opts(self, *_):
        if self._loading:
            return
        gs = self.gs()
        gs['lock'] = self.lock.isChecked()
        gs['auto'] = self.auto.isChecked()
        gs['color_profile'] = self.color_combo.currentData() or ''
        cfgmod.save(self.win.s)

    # ------------------------------------------------------------ Windows boosts
    def exe(self):
        return self.gs().get('exe', '')

    def refresh_boosts(self):
        exe = self.exe()
        bk = tweaks.load_backup()
        for kind, sw in self.bsw.items():
            t = games.boost_tweak(self.g, kind, exe)
            sw.set_silent(t is not None and tweaks.state(t, bk) == 'on')
        if exe:
            self.exe_lbl.setText(tr('Game program: {path}', path=exe))
        else:
            self.exe_lbl.setText(tr('Start the game once while Iconic is open so it can find the game program, or locate the .exe yourself. '
                                    'Needed for the graphics card and fullscreen boosts.'))

    def on_boost(self, kind, on):
        if self._loading:
            return
        t = games.boost_tweak(self.g, kind, self.exe())
        if t is None:
            self.bsw[kind].set_silent(False)
            ask(self.win, tr('Game program not found'), tr('Start the game once while Iconic is open, or press "Locate .exe".'))
            return
        msgs = []
        ok = tweaks.apply(t, msgs.append) if on else tweaks.revert(t, msgs.append)
        if ok:
            toast(tr('Boost on') if on else tr('Boost off'), 'rocket')
        else:
            ask(self.win, tr('Not applied'), msgs[-1] if msgs else '')
        self.refresh_boosts()

    def on_nvidia(self, on):
        if self._loading:
            return
        if on and not ask(self.win, tr('Potato textures?'),
                          tr('Iconic changes the {game} profile of the NVIDIA driver, like NVIDIA Profile Inspector. It does not touch the game, '
                             'but anti-cheat rules are up to the publisher: use it at your own risk. You can turn it off here or with Restore everything.',
                             game=self.g['name']), tr('Turn on'), tr('Cancel')):
            self.nv_sw.set_silent(False)
            return
        try:
            nvidia.apply(self.g) if on else nvidia.restore(self.g)
        except Exception as e:
            system.log_error('nvidia')
            ask(self.win, tr('Not applied'), tr('Iconic could not change the NVIDIA settings. Update the NVIDIA driver and try again.') + chr(10) * 2 + str(e))
        ok = nvidia.is_on(self.g)
        self.nv_sw.set_silent(ok)
        if ok == on:
            toast(tr('Potato textures on: restart the game') if on else tr('Potato textures off'), 'games')

    def locate_exe(self):
        start = os.path.dirname(self.exe()) if self.exe() else os.environ.get('ProgramFiles', 'C:\\')
        names = ' '.join(self.g['process'])
        p, _ = QFileDialog.getOpenFileName(self.win, tr('Locate the game program'), start, '%s (%s);;%s (*.exe)' % (self.g['name'], names, tr('Programs')))
        if p:
            self.gs()['exe'] = os.path.normpath(p)
            cfgmod.save(self.win.s)
            self.refresh_boosts()
