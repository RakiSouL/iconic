# Cleaner: frees space from caches and temporary files, and shows what fills the disk.
import os, time
from PySide6.QtCore import Qt, QTimer, QThread, Signal, QRectF
from PySide6.QtGui import QColor, QPainter, QBrush, QLinearGradient
from PySide6.QtWidgets import (QWidget, QPushButton, QHBoxLayout, QVBoxLayout, QStackedWidget, QTreeWidget, QTreeWidgetItem,
                               QStyledItemDelegate, QProgressBar, QFileDialog, QHeaderView, QAbstractItemView)
from ...lang import tr
from ...core import disk, system
from ..theme import P
from ..widgets import Page, label, help_label, Switch, Segmented, ask, run_batch, summarize

FRAC = Qt.ItemDataRole.UserRole + 1
NODE = Qt.ItemDataRole.UserRole
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
LEFT = Qt.AlignmentFlag.AlignLeft


class BarDelegate(QStyledItemDelegate):
    def paint(self, p, opt, idx):
        frac = idx.data(FRAC)
        if frac is None:
            return super().paint(p, opt, idx)
        r = opt.rect.adjusted(6, 9, -6, -9)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P['btn']))
        p.drawRoundedRect(r, 4, 4)
        w = max(3.0, r.width() * max(0.0, min(1.0, frac)))
        g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0, QColor(P['accent']))
        g.setColorAt(1, QColor(P['accent2']))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(r.left(), r.top(), w, r.height()), 4, 4)
        p.setPen(QColor(P['on_accent']))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, '%d%%' % round(frac * 100))
        p.restore()


def _tree(headers, widths):
    t = QTreeWidget()
    t.setHeaderLabels(headers)
    t.setUniformRowHeights(True)
    t.setMinimumHeight(360)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.header().setStretchLastSection(False)
    t.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for i, w in enumerate(widths, 1):
        t.setColumnWidth(i, w)
    return t


class ScanThread(QThread):
    def __init__(self, sc):
        super().__init__()
        self.sc = sc

    def run(self):
        self.sc.run()


class QuickThread(QThread):
    one = Signal(str, object)

    def __init__(self, cats):
        super().__init__()
        self.cats = cats

    def run(self):
        for c in self.cats:
            try:
                self.one.emit(c['id'], disk.scan_category(c))
            except Exception:
                self.one.emit(c['id'], 0)


class CleanerPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Cleaner'), tr('See what fills your disk and free what you do not need.'))
        self.cats = disk.categories()
        self.rows, self.qthread, self.sthread, self.sc = {}, None, None, None
        self.last_quick = 0
        self.root_path = disk.drives()[0]
        self.seg = Segmented([(tr('Clean up'), 'clean'), (tr('Disk analysis'), 'scan')], 'clean')
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_clean())
        self.stack.addWidget(self._build_scan())
        self.seg.changed.connect(lambda v: self.stack.setCurrentIndex(0 if v == 'clean' else 1))
        self.v.addWidget(self.seg, 0, LEFT)
        self.v.addWidget(self.stack)
        self.v.addStretch(1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._progress)

    # ------------------------------------------------------------ clean up
    def _build_clean(self):
        w = QWidget()
        w.setObjectName('cont')
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        c, l = self.card()
        top = QHBoxLayout()
        box = QVBoxLayout()
        self.total_lbl = label(tr('Looking for useless files...'), 'big')
        self.total_sub = label('', 'muted', True)
        box.addWidget(self.total_lbl)
        box.addWidget(self.total_sub)
        top.addLayout(box, 1)
        b_re = QPushButton(tr('Scan again'))
        b_re.clicked.connect(self.quick_scan)
        self.b_clean = QPushButton(tr('Clean selected'))
        self.b_clean.setObjectName('primary')
        self.b_clean.clicked.connect(self.clean)
        top.addWidget(b_re)
        top.addWidget(self.b_clean)
        l.addLayout(top)
        lay.addWidget(c)
        for cat in self.cats:
            c, l = self.card()
            r = QHBoxLayout()
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(label(cat['name'], 'h2'))
            box.addWidget(label(cat['desc'], 'muted', True))
            r.addLayout(box, 1)
            size = label('...', 'h2')
            size.setMinimumWidth(90)
            size.setAlignment(RIGHT)
            sw = Switch(cat['rec'])
            sw.toggled.connect(self.update_total)
            r.addWidget(size)
            r.addSpacing(10)
            r.addWidget(sw)
            l.addLayout(r)
            lay.addWidget(c)
            self.rows[cat['id']] = {'cat': cat, 'lbl': size, 'sw': sw, 'bytes': 0}
        lay.addWidget(help_label(tr('Iconic only empties known cache and temporary folders, never documents or programs. Files in use are skipped.')))
        lay.addStretch(1)
        return w

    def on_show(self):
        if time.time() - self.last_quick > 600:
            self.quick_scan()

    def quick_scan(self):
        if self.qthread is not None and self.qthread.isRunning():
            return
        self.last_quick = time.time()
        for r in self.rows.values():
            r['lbl'].setText('...')
            r['bytes'] = 0
        self.total_lbl.setText(tr('Looking for useless files...'))
        self.b_clean.setEnabled(False)
        self.qthread = QuickThread([r['cat'] for r in self.rows.values()])
        self.qthread.one.connect(self._one)
        self.qthread.finished.connect(self._quick_done)
        self.qthread.start()

    def _one(self, cid, size):
        r = self.rows.get(cid)
        if r:
            r['bytes'] = int(size)
            r['lbl'].setText(disk.fmt(size))
            self.update_total()

    def _quick_done(self):
        self.b_clean.setEnabled(True)
        self.update_total()

    def selected(self):
        return [r for r in self.rows.values() if r['sw'].isChecked() and r['bytes'] > 0]

    def update_total(self, *_):
        sel = sum(r['bytes'] for r in self.selected())
        allb = sum(r['bytes'] for r in self.rows.values())
        self.total_lbl.setText(tr('{size} to free', size=disk.fmt(sel)))
        self.total_sub.setText(tr('Found in total: {size}. Turn the items below on or off, then press Clean.', size=disk.fmt(allb)))

    def clean(self):
        sel = self.selected()
        if not sel:
            ask(self.win, tr('Nothing to clean'), tr('No selected item has files to delete.'))
            return
        tot = sum(r['bytes'] for r in sel)
        names = '\n'.join('• %s (%s)' % (r['cat']['name'], disk.fmt(r['bytes'])) for r in sel)
        if not ask(self.win, tr('Clean {size}?', size=disk.fmt(tot)), names + '\n\n' + tr('Close browsers and games to free everything.'),
                   tr('Clean'), tr('Cancel')):
            return
        self.freed, self.failed = 0, 0
        jobs = [(r['cat']['name'], lambda log, c=r['cat']: self._clean_one(c, log)) for r in sel]
        results = run_batch(self.win, tr('Cleaning'), jobs)
        summarize(self.win, results, tr('Clean up done'), tr('Space freed: {size}.', size=disk.fmt(self.freed)),
                  ('\n' + tr('Files used by other programs were left in place.')) if self.failed else '')
        self.last_quick = 0
        self.quick_scan()

    def _clean_one(self, cat, log):
        freed, failed = disk.clean_category(cat)
        self.freed += freed
        self.failed += failed
        log(tr('{size} freed', size=disk.fmt(freed)))
        return True

    # ------------------------------------------------------------ analysis
    def _build_scan(self):
        w = QWidget()
        w.setObjectName('cont')
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        c, l = self.card()
        drv = disk.drives()
        self.drive_seg = Segmented([(d.rstrip('\\') or d, d) for d in drv], drv[0])
        self.drive_seg.changed.connect(self._set_root)
        row = QHBoxLayout()
        row.addWidget(label(tr('Drive'), 'muted'))
        row.addWidget(self.drive_seg)
        b_dir = QPushButton(tr('Folder...'))
        b_dir.clicked.connect(self._pick_dir)
        self.b_scan = QPushButton(tr('Analyze'))
        self.b_scan.setObjectName('primary')
        self.b_scan.clicked.connect(self.start_scan)
        self.b_stop = QPushButton(tr('Cancel'))
        self.b_stop.clicked.connect(self.stop_scan)
        self.b_stop.setEnabled(False)
        row.addStretch(1)
        row.addWidget(b_dir)
        row.addWidget(self.b_stop)
        row.addWidget(self.b_scan)
        l.addLayout(row)
        self.usage = label('', 'muted', True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        l.addWidget(self.usage)
        l.addWidget(self.bar)
        self.status = label(tr('Press Analyze to see what takes space. On a big drive it can take a few minutes.'), 'muted', True)
        l.addWidget(self.status)
        lay.addWidget(c)
        c2, l2 = self.card()
        l2.addWidget(label(tr('What fills your disk'), 'h2'))
        self.summary = label(tr('No analysis yet.'), 'muted', True)
        l2.addWidget(self.summary)
        lay.addWidget(c2)
        self.rseg = Segmented([(tr('Folders'), 'dirs'), (tr('Biggest files'), 'files'), (tr('File types'), 'types')], 'dirs')
        lay.addWidget(self.rseg, 0, LEFT)
        self.rstack = QStackedWidget()
        self.tree = _tree([tr('Name'), tr('Size'), tr('Share')], [110, 170])
        self.tree.setItemDelegateForColumn(2, BarDelegate(self.tree))
        self.tree.itemExpanded.connect(self._expand)
        self.tree.itemDoubleClicked.connect(lambda it, _: self._open(it.data(0, NODE)))
        self.ftree = _tree([tr('Name'), tr('Size'), tr('Path'), tr('Note')], [110, 330, 330])
        self.ftree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.ftree.itemDoubleClicked.connect(lambda it, _: system.open_folder(it.text(2)))
        self.ttree = _tree([tr('Type'), tr('Size'), tr('Share')], [110, 170])
        self.ttree.setItemDelegateForColumn(2, BarDelegate(self.ttree))
        for t in (self.tree, self.ftree, self.ttree):
            self.rstack.addWidget(t)
        self.rseg.changed.connect(lambda v: self.rstack.setCurrentIndex({'dirs': 0, 'files': 1, 'types': 2}[v]))
        lay.addWidget(self.rstack)
        lay.addWidget(help_label(tr('Double-click a folder to open it in File Explorer, or a file to show where it is. '
                                    'Nothing is deleted from here: you decide what to remove.')))
        lay.addStretch(1)
        self._set_root(drv[0])
        return w

    def _set_root(self, path):
        self.root_path = path
        t, u, f = disk.usage(path)
        if t:
            self.usage.setText(tr('{drive}: {used} used of {total}, {free} free', drive=path, used=disk.fmt(u), total=disk.fmt(t), free=disk.fmt(f)))
            self.bar.setValue(int(1000.0 * u / t))
        else:
            self.usage.setText(path)
            self.bar.setValue(0)

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self.win, tr('Choose the folder to analyze'), self.root_path)
        if d:
            self.root_path = os.path.normpath(d)
            self.usage.setText(tr('Folder: {path}', path=self.root_path))
            self.bar.setValue(0)

    def start_scan(self):
        if self.sthread is not None and self.sthread.isRunning():
            return
        self.sc = disk.Scanner(self.root_path)
        self.sthread = ScanThread(self.sc)
        self.sthread.finished.connect(self._scanned)
        self.b_scan.setEnabled(False)
        self.b_stop.setEnabled(True)
        for t in (self.tree, self.ftree, self.ttree):
            t.clear()
        self.summary.setText(tr('Analyzing...'))
        self.sthread.start()
        self.timer.start(250)

    def stop_scan(self):
        if self.sc:
            self.sc.cancel = True

    def _progress(self):
        sc = self.sc
        if sc:
            cur = sc.current if len(sc.current) < 70 else sc.current[:30] + '...' + sc.current[-37:]
            self.status.setText(tr('Analyzing: {path}   ·   {n} files   ·   {size}', path=cur, n=sc.nfiles, size=disk.fmt(sc.nbytes)))

    def _scanned(self):
        self.timer.stop()
        self.b_scan.setEnabled(True)
        self.b_stop.setEnabled(False)
        sc = self.sc
        if sc is None or sc.tree is None:
            return
        try:
            self._fill(sc)
        except Exception:
            system.log_error('cleaner fill')

    def _fill(self, sc):
        root = sc.tree
        msg = tr('Analysis canceled: {n} files, {size}, in {s} seconds.') if sc.cancel else tr('Analysis done: {n} files, {size}, in {s} seconds.')
        msg = msg.format(n=sc.nfiles, size=disk.fmt(sc.nbytes), s=round(sc.seconds))
        if sc.errors:
            msg += ' ' + tr('{n} items could not be read (permissions).', n=sc.errors)
        self.status.setText(msg)
        tot = max(root.size, 1)
        lines = ['%s  %s  (%d%%)' % (c.name, disk.fmt(c.size), round(100.0 * c.size / tot)) for c in root.children[:6]]
        for n, s, p in root.files[:3]:
            lines.append('%s  %s' % (n, disk.fmt(s)))
        self.summary.setText('\n'.join(lines) or tr('No folder above 8 MB.'))
        item = self._mk(root, 1.0)
        self.tree.addTopLevelItem(item)
        item.setExpanded(True)
        for sz, path in sc.top_files():
            it = QTreeWidgetItem([os.path.basename(path), disk.fmt(sz), path, disk.hint_for(path)])
            it.setTextAlignment(1, RIGHT)
            self.ftree.addTopLevelItem(it)
        for ext, sz in sc.top_ext():
            it = QTreeWidgetItem([ext, disk.fmt(sz), ''])
            it.setData(2, FRAC, sz / float(max(sc.nbytes, 1)))
            it.setTextAlignment(1, RIGHT)
            self.ttree.addTopLevelItem(it)

    def _mk(self, node, frac):
        it = QTreeWidgetItem([node.name, disk.fmt(node.size), ''])
        it.setData(0, NODE, node)
        it.setData(2, FRAC, frac)
        it.setTextAlignment(1, RIGHT)
        if node.children or node.files:
            it.addChild(QTreeWidgetItem(['...']))
        return it

    def _expand(self, it):
        node = it.data(0, NODE)
        if node is None or it.childCount() != 1 or it.child(0).data(0, NODE) is not None or it.child(0).text(0) != '...':
            return
        it.takeChild(0)
        tot = max(node.size, 1)
        shown = 0
        for ch in node.children[:300]:
            it.addChild(self._mk(ch, ch.size / float(tot)))
            shown += ch.size
        for n, s, p in node.files[:30]:
            f = QTreeWidgetItem([n, disk.fmt(s), ''])
            f.setData(2, FRAC, s / float(tot))
            f.setTextAlignment(1, RIGHT)
            it.addChild(f)
            shown += s
        rest = node.size - shown
        if rest > 0:
            o = QTreeWidgetItem([tr('(other small files and folders)'), disk.fmt(rest), ''])
            o.setData(2, FRAC, rest / float(tot))
            o.setTextAlignment(1, RIGHT)
            it.addChild(o)

    def _open(self, node):
        if node is not None and os.path.isdir(node.path):
            os.startfile(node.path)
