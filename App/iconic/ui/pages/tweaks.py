# Tweaks: Windows optimizations by category. Choose, then Apply; everything can be undone.
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QFrame, QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout, QStackedWidget
from ...lang import tr
from ...core import tweaks
from ..widgets import Page, label, Switch, Segmented, ask, run_batch, summarize


class TweakTile(QFrame):
    changed = Signal()

    def __init__(self, t):
        super().__init__()
        self.t = t
        self.current = False
        self.setObjectName('card')
        self.setProperty('pending', False)
        self.setToolTip(t.desc)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(label(t.name, 'tile', True), 1)
        self.switch = Switch()
        self.switch.toggled.connect(self._ch)
        top.addWidget(self.switch)
        v.addLayout(top)
        pills = QHBoxLayout()
        pills.setSpacing(6)
        if t.rec:
            pills.addWidget(label(tr('Recommended'), 'pill_acc'))
        if t.reboot:
            pills.addWidget(label(tr('Restart'), 'pill_muted'))
        if t.risk != 'low':
            pills.addWidget(label(tr('Careful'), 'pill_warn'))
        if tweaks.one_off(t):
            pills.addWidget(label(tr('One-off'), 'pill_muted'))
        pills.addStretch(1)
        v.addLayout(pills)
        d = label(t.desc, 'muted', True)
        v.addWidget(d)
        v.addStretch(1)

    def _ch(self, _):
        self.mark()
        self.changed.emit()

    def pending(self):
        return self.switch.isChecked() != self.current

    def mark(self):
        self.setProperty('pending', self.pending())
        self.style().unpolish(self)
        self.style().polish(self)

    def sync(self, bk):
        self.current = tweaks.state(self.t, bk) == 'on'
        self.switch.set_silent(self.current)
        self.mark()

    def reset(self):
        self.switch.set_silent(self.current)
        self.mark()


class TweaksPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Tweaks'), tr('Choose what to turn on, then press Apply. Every change can be undone.'))
        cats = [c for c in tweaks.CATEGORIES if any(t.cat == c for t in win.tweaks)]
        self.seg = Segmented([(tr(c), c) for c in cats], cats[0])
        self.stack = QStackedWidget()
        self.cat_index = {}
        self.tiles = []
        for i, cat in enumerate(cats):
            w = QWidget()
            w.setObjectName('cont')
            g = QGridLayout(w)
            g.setContentsMargins(0, 0, 0, 0)
            g.setSpacing(12)
            g.setColumnStretch(0, 1)
            g.setColumnStretch(1, 1)
            ts = [t for t in win.tweaks if t.cat == cat]
            for j, t in enumerate(ts):
                tile = TweakTile(t)
                tile.changed.connect(self.update_count)
                self.tiles.append(tile)
                g.addWidget(tile, j // 2, j % 2)
            g.setRowStretch(len(ts) // 2 + 1, 1)
            self.stack.addWidget(w)
            self.cat_index[cat] = i
        self.seg.changed.connect(lambda c: self.stack.setCurrentIndex(self.cat_index[c]))
        self.v.addWidget(self.seg, 0, Qt.AlignmentFlag.AlignLeft)
        self.v.addWidget(self.stack)
        self.v.addStretch(1)
        self.count = label(tr('No changes'), 'muted')
        self.rp = Switch(True)
        b_undo = QPushButton(tr('Undo selection'))
        b_undo.clicked.connect(self.reset_all)
        b_prev = QPushButton(tr('Preview'))
        b_prev.clicked.connect(self.preview)
        self.b_apply = QPushButton(tr('Apply'))
        self.b_apply.setObjectName('primary')
        self.b_apply.setMinimumWidth(130)
        self.b_apply.clicked.connect(self.apply)
        b_all = QPushButton(tr('Restore all'))
        b_all.clicked.connect(win.restore_everything)
        self.foot.addWidget(self.count, 1)
        self.foot.addWidget(label(tr('Restore point'), 'muted'))
        self.foot.addWidget(self.rp)
        self.foot.addSpacing(10)
        for b in (b_all, b_undo, b_prev, self.b_apply):
            self.foot.addWidget(b)
        self.footbar.show()
        self.update_count()

    def on_show(self):
        bk = tweaks.load_backup()
        for t in self.tiles:
            t.sync(bk)
        self.update_count()

    def pending(self):
        return [t for t in self.tiles if t.pending()]

    def update_count(self):
        n = len(self.pending())
        self.count.setText(tr('No changes') if n == 0 else tr('{n} pending', n=n))
        self.b_apply.setText(tr('Apply') if n == 0 else tr('Apply ({n})', n=n))
        self.b_apply.setEnabled(n > 0)

    def reset_all(self):
        for t in self.tiles:
            t.reset()
        self.update_count()

    def preview(self):
        pend = self.pending()
        if not pend:
            ask(self.win, tr('No changes'), tr('Turn some switches on or off to see the preview.'))
            return
        lines = [(tr('Turn on: ') if t.switch.isChecked() else tr('Undo: ')) + t.t.name for t in pend]
        ask(self.win, tr('Preview'), '\n'.join(lines[:20]) + '\n\n' + tr('Nothing has been changed yet.'))

    def apply(self):
        pend = self.pending()
        if not pend:
            return
        risky = [t.t.name for t in pend if t.switch.isChecked() and t.t.risk != 'low']
        text = tr('{n} changes. The original values are saved and you can undo everything.', n=len(pend))
        if risky:
            text += '\n\n' + tr('Careful, these have a bigger impact: {names}.', names=', '.join(risky))
        if not ask(self.win, tr('Apply the changes?'), text, tr('Apply'), tr('Cancel')):
            return
        jobs = []
        if self.rp.isChecked() and any(t.switch.isChecked() for t in pend):
            jobs.append((tr('Restore point'), self._restore_point))
        for tile in pend:
            if tile.switch.isChecked():
                jobs.append((tile.t.name, lambda log, t=tile.t: tweaks.apply(t, log)))
            else:
                jobs.append((tile.t.name, lambda log, t=tile.t: tweaks.revert(t, log)))
        results = run_batch(self.win, tr('Applying the changes'), jobs)
        self.on_show()
        reboot = any(t.t.reboot and t.switch.isChecked() for t in pend)
        summarize(self.win, results, tr('Done'), tr('{n} changes applied.', n=len(pend)),
                  ('\n' + tr('Some of them need a restart or a new sign-in to Windows.')) if reboot else '')

    @staticmethod
    def _restore_point(log):
        try:
            tweaks.restore_point()
            log(tr('Restore point created'))
        except Exception as e:
            log(str(e))
        return True
