# Connection: cable or Wi-Fi, a line test (router and internet: ping, jitter, loss), the fastest DNS and network tweaks.
# Honest by design: Iconic cannot lower the ping to a game server, it shows where a problem is and fixes what it can.
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout
from ...lang import tr
from ...core import net, tweaks, system
from ..widgets import Page, label, help_label, line, Switch, ask, toast

ADVICE = {
    'good': 'The line is fine: low ping, stable, nothing lost. If a game still lags, the cause is the distance to its server or the server itself.',
    'router_bad_wifi': 'The link to the router is weak or unstable because of the Wi-Fi. Move closer to the router, use the 5 GHz network or, best of all, a cable.',
    'router_bad': 'The link to the router is unstable: check the cable and restart the router.',
    'no_internet': 'The internet does not answer the ping. Check the connection (some networks block ping).',
    'loss': 'Some packets get lost on the way: in games this means teleports and shots that do not count. Restart the router; if it stays, call your provider.',
    'jitter': 'The ping changes a lot (jitter): something else is using the line, like downloads, streaming or other devices at home.',
    'slow': 'The ping to the internet is high. Normal on some mobile or satellite lines; otherwise ask your provider.',
    'wifi_tip': 'You are on Wi-Fi: a cable gives a lower and steadier ping.',
}
KINDS = {'cable': 'Cable', 'wifi': 'Wi-Fi', 'other': 'Other connection'}


class _Worker(QThread):
    done = Signal(object, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(), '')
        except Exception as e:
            system.log_error('connection')
            self.done.emit(None, str(e))


def _ms(v):
    return '-' if v is None else ('%.0f ms' % v if v >= 10 else '%.1f ms' % v)


class ConnectionPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Connection'), tr('Check your line, pick the fastest DNS and turn off what slows the network. '
                                                  'Nothing can lower the distance to a game server: Iconic shows where a problem is.'))
        self.conn, self.jobs, self.dns_rows, self.best = None, [], [], None

        # adapter in use
        c, l = self.card()
        top = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(1)
        box.addWidget(label(tr('Your connection'), 'h2'))
        self.kind = label(tr('Looking...'))
        box.addWidget(self.kind)
        self.dns_now = label('', 'muted', True)
        box.addWidget(self.dns_now)
        top.addLayout(box, 1)
        b = QPushButton(tr('Refresh'))
        b.clicked.connect(self.refresh)
        top.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(top)
        self.v.addWidget(c)

        # line test
        c, l = self.card()
        top = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(1)
        box.addWidget(label(tr('Line test'), 'h2'))
        box.addWidget(help_label(tr('20 pings to your router and to the internet (Cloudflare). Takes about 15 seconds: close downloads first.')))
        top.addLayout(box, 1)
        self.b_test = QPushButton(tr('Start test'))
        self.b_test.setObjectName('primary')
        self.b_test.clicked.connect(self.test_line)
        top.addWidget(self.b_test, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(top)
        g = QGridLayout()
        g.setHorizontalSpacing(24)
        for col, t in enumerate(('', tr('Ping'), tr('Jitter'), tr('Packets lost'))):
            g.addWidget(label(t, 'muted'), 0, col)
        self.cells = {}
        for row, (key, t) in enumerate((('router', tr('Router')), ('internet', tr('Internet'))), 1):
            g.addWidget(label(t), row, 0)
            for col, k in enumerate(('avg', 'jitter', 'loss'), 1):
                lab = label('-', 'h2')
                g.addWidget(lab, row, col)
                self.cells[(key, k)] = lab
        g.setColumnStretch(4, 1)
        l.addLayout(g)
        self.advice = label('', 'muted', True)
        l.addWidget(self.advice)
        self.v.addWidget(c)

        # DNS
        c, l = self.card()
        top = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(1)
        box.addWidget(label(tr('DNS'), 'h2'))
        box.addWidget(help_label(tr('The DNS turns names like epicgames.com into addresses. A faster one makes launchers, stores and '
                                    'pages open sooner; it does not change the ping in a match.')))
        top.addLayout(box, 1)
        self.b_dns = QPushButton(tr('Test DNS'))
        self.b_dns.clicked.connect(self.test_dns)
        top.addWidget(self.b_dns, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(top)
        self.dns_grid = QGridLayout()
        self.dns_grid.setHorizontalSpacing(24)
        l.addLayout(self.dns_grid)
        self.dns_note = label('', 'muted', True)
        l.addWidget(self.dns_note)
        r = QHBoxLayout()
        self.b_use = QPushButton(tr('Use the fastest'))
        self.b_use.setObjectName('primary')
        self.b_use.clicked.connect(self.use_best)
        self.b_back = QPushButton(tr('Back to the previous DNS'))
        self.b_back.clicked.connect(self.dns_back)
        r.addWidget(self.b_use)
        r.addWidget(self.b_back)
        r.addStretch(1)
        l.addLayout(r)
        self.v.addWidget(c)

        # network tweaks
        c, l = self.card()
        l.addWidget(label(tr('Network tweaks'), 'h2'))
        self.tsw = {}
        for i, t in enumerate(x for x in win.tweaks if x.cat == 'Network'):
            if i:
                l.addWidget(line())
            rr = QHBoxLayout()
            bx = QVBoxLayout()
            bx.setSpacing(1)
            bx.addWidget(label(t.name))
            bx.addWidget(label(t.desc + ('  ' + tr('Needs a restart.') if t.reboot else ''), 'muted', True))
            rr.addLayout(bx, 1)
            sw = Switch()
            sw.toggled.connect(lambda on, t=t: self.on_tweak(t, on))
            rr.addWidget(sw)
            self.tsw[t.id] = (t, sw)
            l.addLayout(rr)
        self.v.addWidget(c)
        self.v.addStretch(1)
        self._loaded = False

    # ------------------------------------------------------------ helpers
    def _run(self, fn, done):
        w = _Worker(fn)
        w.done.connect(done)
        w.finished.connect(lambda: self.jobs.remove(w) if w in self.jobs else None)
        self.jobs.append(w)
        w.start()

    def on_show(self):
        bk = tweaks.load_backup()
        for t, sw in self.tsw.values():
            sw.set_silent(tweaks.state(t, bk) == 'on')
        self.b_back.setEnabled(bool(net.backup_info()))
        self.b_use.setEnabled(self.best is not None)
        if not self._loaded:
            self._loaded = True
            self.refresh()

    def refresh(self):
        self.kind.setText(tr('Looking...'))
        self._run(net.connection, self._got_conn)

    def _got_conn(self, c, err):
        self.conn = c
        if not c:
            self.kind.setText(tr('No connection found'))
            self.dns_now.setText('')
            return
        parts = [tr(KINDS[c['kind']]), c['name']] + ([c['speed']] if c['speed'] else [])
        self.kind.setText(' · '.join(parts))
        dns = ', '.join(c['dns']) or '-'
        self.dns_now.setText(tr('DNS in use: {dns}', dns=dns) + ('   ' + tr('(set by Iconic)') if net.backup_info() else ''))

    # ------------------------------------------------------------ line test
    def test_line(self):
        if not self.conn:
            return
        self.b_test.setEnabled(False)
        self.b_test.setText(tr('Testing...'))
        conn = self.conn

        def job():
            r = net.line_stats(conn['gateway'], 20) if conn.get('gateway') else None
            i = net.line_stats(net.INTERNET[0], 20)
            return r, i, conn['kind']
        self._run(job, self._line_done)

    def _line_done(self, res, err):
        self.b_test.setEnabled(True)
        self.b_test.setText(tr('Test again'))
        if res is None:
            self.advice.setText(err)
            return
        r, i, kind = res
        for key, st in (('router', r), ('internet', i)):
            self.cells[(key, 'avg')].setText(_ms(st['avg']) if st else tr('no answer'))
            self.cells[(key, 'jitter')].setText(_ms(st['jitter']) if st else '-')
            self.cells[(key, 'loss')].setText(('%.0f%%' % st['loss']) if st else '-')
        self.advice.setText('\n'.join(tr(ADVICE[k]) for k in net.verdict(r, i, kind)))

    # ------------------------------------------------------------ DNS
    def test_dns(self):
        if not self.conn:
            return
        self.b_dns.setEnabled(False)
        self.b_dns.setText(tr('Testing...'))
        cands = net.dns_candidates(self.conn['dns'])
        self._run(lambda: [(n, s, net.dns_time(s[0])) for n, s in cands], self._dns_done)

    def _clear_dns(self):
        """Old results no longer hold once the DNS changed: test again to compare."""
        while self.dns_grid.count():
            w = self.dns_grid.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.dns_note.setText('')
        self.best = None
        self.b_use.setText(tr('Use the fastest'))
        self.b_dns.setText(tr('Test DNS'))

    def _dns_done(self, res, err):
        self.b_dns.setEnabled(True)
        self._clear_dns()
        self.b_dns.setText(tr('Test again'))
        if not res:
            self.dns_note.setText(err)
            return
        ok = [x for x in res if x[2] is not None]
        fastest = min(ok, key=lambda x: x[2]) if ok else None
        for row, (n, servers, ms) in enumerate(res):
            name = (tr('Current (set by Iconic)') if net.backup_info() else tr('Current (from the router)')) if n == 'current' else n
            self.dns_grid.addWidget(label(name + ('  ✓' if fastest and n == fastest[0] else '')), row, 0)
            self.dns_grid.addWidget(label(', '.join(servers), 'muted'), row, 1)
            self.dns_grid.addWidget(label(_ms(ms) if ms is not None else tr('no answer')), row, 2)
        self.dns_grid.setColumnStretch(3, 1)
        cur = next((x[2] for x in res if x[0] == 'current'), None)
        self.best = None
        if fastest and fastest[0] != 'current' and (cur is None or fastest[2] < cur * 0.8 and cur - fastest[2] >= 3):
            self.best = fastest
            self.dns_note.setText(tr('{name} is faster than the DNS you use now.', name=fastest[0]))
        else:
            self.dns_note.setText(tr('Your DNS is already among the fastest: no need to change it.'))
        self.b_use.setEnabled(self.best is not None)
        self.b_use.setText(tr('Use {name}', name=self.best[0]) if self.best else tr('Use the fastest'))

    def use_best(self):
        if not self.best or not self.conn:
            return
        name, servers, _ = self.best
        if not ask(self.win, tr('Use {name}?', name=name),
                   tr('Windows will use the DNS of {name} ({servers}) on "{adapter}". You can go back with "Back to the previous DNS" '
                      'or Restore everything.', name=name, servers=', '.join(servers), adapter=self.conn['name']), tr('Change'), tr('Cancel')):
            return
        try:
            net.set_dns(self.conn, servers)
            toast(tr('DNS changed'), 'check')
        except Exception as e:
            system.log_error('dns')
            ask(self.win, tr('Not applied'), str(e))
        self._clear_dns()
        self.on_show()
        self.refresh()

    def dns_back(self):
        try:
            net.restore_dns()
            toast(tr('DNS back as before'), 'check')
        except Exception as e:
            system.log_error('dns restore')
            ask(self.win, tr('Not applied'), str(e))
        self._clear_dns()
        self.on_show()
        self.refresh()

    # ------------------------------------------------------------ tweaks
    def on_tweak(self, t, on):
        msgs = []
        ok = tweaks.apply(t, msgs.append) if on else tweaks.revert(t, msgs.append)
        if not ok:
            ask(self.win, tr('Not applied'), msgs[-1] if msgs else '')
        elif t.reboot:
            toast(tr('Done: restart the PC to finish'), 'check')
        self.on_show()
