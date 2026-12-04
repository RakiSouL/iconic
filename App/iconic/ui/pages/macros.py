# Macros: sequences of keys, clicks, waits and text. Record what you do or build it step by step,
# give it a hotkey, choose how many times it repeats.
import copy, time
from PySide6.QtCore import Qt, QTimer, QSize, Signal, QItemSelectionModel
from PySide6.QtWidgets import (QWidget, QPushButton, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QLineEdit, QSpinBox,
                               QAbstractItemView, QGridLayout)
from ...lang import tr, number
from ...core import settings as cfgmod, inputs
from .. import theme
from ..widgets import Page, Dialog, label, help_label, line, icon_button, Switch, Segmented, KeyButton, ask, toast, FlowLayout

COUNTDOWN = 3
ADD = [('key', 'Key'), ('click', 'Click'), ('wait', 'Wait'), ('text', 'Text'), ('move', 'Move'), ('scroll', 'Scroll')]
TITLES = {'key': 'Key', 'click': 'Mouse click', 'wait': 'Wait', 'text': 'Type text', 'move': 'Move the mouse', 'scroll': 'Scroll'}


def new_step(t):
    if t == 'key':
        return {'t': 'key', 'k': 'E', 'mods': [], 'act': 'press', 'hold': 30}
    if t == 'click':
        return {'t': 'click', 'b': 'left', 'dbl': False, 'act': 'click', 'pos': None}
    if t == 'wait':
        return {'t': 'wait', 'ms': 500}
    if t == 'text':
        return {'t': 'text', 's': ''}
    if t == 'move':
        x, y = inputs.cursor_pos()
        return {'t': 'move', 'x': x, 'y': y}
    return {'t': 'scroll', 'n': -3}


def new_macro(name):
    return {'id': 'm%d' % int(time.time() * 1000), 'name': name, 'hotkey': '', 'repeat': 'once', 'times': 5,
            'speed': 1.0, 'stop_move': False, 'steps': []}


def run_seconds(m):
    ms = 0
    for s in m.get('steps', []):
        if s.get('t') == 'wait':
            ms += int(s.get('ms', 0))
        elif s.get('t') == 'key' and s.get('act', 'press') == 'press':
            ms += int(s.get('hold', 30))
    return ms / 1000.0 / max(0.1, float(m.get('speed', 1.0)))


# ---------------------------------------------------------------- step editor
class PointPicker(QWidget):
    """X / Y boxes and a button that saves where the mouse is after a short countdown."""

    def __init__(self, x=0, y=0):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.x, self.y = QSpinBox(), QSpinBox()
        for sp, v in ((self.x, x), (self.y, y)):
            sp.setRange(-10000, 20000)
            sp.setValue(int(v))
            sp.setFixedWidth(92)
        self.b = QPushButton(tr('Pick with the mouse'))
        self.b.clicked.connect(self.pick)
        for w in (label('X'), self.x, label('Y'), self.y, self.b):
            h.addWidget(w)
        h.addStretch(1)
        self.left = 0
        self.t = QTimer(self)
        self.t.setInterval(1000)
        self.t.timeout.connect(self._tick)

    def pick(self):
        if self.t.isActive():
            return
        self.left = COUNTDOWN
        self.b.setText(tr('Move the mouse... {n}', n=self.left))
        self.t.start()

    def _tick(self):
        self.left -= 1
        if self.left > 0:
            self.b.setText(tr('Move the mouse... {n}', n=self.left))
            return
        self.t.stop()
        x, y = inputs.cursor_pos()
        self.x.setValue(x)
        self.y.setValue(y)
        self.b.setText(tr('Pick with the mouse'))

    def value(self):
        return [self.x.value(), self.y.value()]


class StepDialog(Dialog):
    def __init__(self, parent, step):
        t = step['t']
        super().__init__(parent, tr(TITLES[t]), width=520)
        self.s = copy.deepcopy(step)
        b = self.body
        if t == 'key':
            r = QHBoxLayout()
            r.addWidget(label(tr('Key')))
            self.key = KeyButton(step.get('k', 'E'), step.get('mods', []), allow_mods=True, allow_none=False, hotkey=False)
            r.addWidget(self.key)
            r.addStretch(1)
            b.addLayout(r)
            b.addWidget(label(tr('Click the box, then press the key (Ctrl, Shift and Alt combinations work too).'), 'muted', True))
            self.act = Segmented([(tr('Press'), 'press'), (tr('Hold down'), 'down'), (tr('Release'), 'up')], step.get('act', 'press'))
            b.addWidget(self.act, 0, Qt.AlignmentFlag.AlignLeft)
            hr = QHBoxLayout()
            self.hold_lbl = label(tr('Keep it pressed for'))
            self.hold = QSpinBox()
            self.hold.setRange(1, 60000)
            self.hold.setSuffix(' ms')
            self.hold.setValue(int(step.get('hold', 30)))
            hr.addWidget(self.hold_lbl)
            hr.addWidget(self.hold)
            hr.addStretch(1)
            b.addLayout(hr)
            self.act.changed.connect(self._key_mode)
            self._key_mode(self.act.value)
            b.addWidget(label(tr('"Hold down" and "Release" are for keys that must stay pressed, like running while you do other steps.'),
                              'muted', True))
        elif t == 'click':
            self.btn = Segmented([(tr('Left'), 'left'), (tr('Right'), 'right'), (tr('Middle'), 'middle')], step.get('b', 'left'))
            act = 'double' if step.get('dbl') and step.get('act', 'click') == 'click' else step.get('act', 'click')
            self.act = Segmented([(tr('Click'), 'click'), (tr('Double click'), 'double'), (tr('Press down'), 'down'), (tr('Release'), 'up')], act)
            pos = step.get('pos')
            self.where = Segmented([(tr('Where the mouse is'), 'cursor'), (tr('At a point'), 'point')], 'point' if pos else 'cursor')
            self.pp = PointPicker(*(pos or inputs.cursor_pos()))
            for w in (label(tr('Button'), 'muted'), self.btn, label(tr('Action'), 'muted'), self.act, label(tr('Where'), 'muted'), self.where):
                b.addWidget(w, 0, Qt.AlignmentFlag.AlignLeft)
            b.addWidget(self.pp)
            self.where.changed.connect(lambda v: self.pp.setEnabled(v == 'point'))
            self.pp.setEnabled(bool(pos))
        elif t == 'wait':
            r = QHBoxLayout()
            self.ms = QSpinBox()
            self.ms.setRange(0, 3600000)
            self.ms.setSingleStep(50)
            self.ms.setSuffix(' ms')
            self.ms.setValue(int(step.get('ms', 500)))
            self.ms.setFixedWidth(150)
            self.ms.valueChanged.connect(self._wait_hint)
            r.addWidget(self.ms)
            self.ms_hint = label('', 'muted')
            r.addWidget(self.ms_hint)
            r.addStretch(1)
            b.addLayout(r)
            q = QHBoxLayout()
            for txt, v in (('100 ms', 100), ('250 ms', 250), ('500 ms', 500), ('1 s', 1000), ('5 s', 5000)):
                qb = QPushButton(txt)
                qb.clicked.connect(lambda _=False, v=v: self.ms.setValue(v))
                q.addWidget(qb)
            q.addStretch(1)
            b.addLayout(q)
            b.addWidget(label(tr('1000 ms = 1 second.'), 'muted'))
            self._wait_hint(self.ms.value())
        elif t == 'text':
            self.text_edit = QLineEdit(step.get('s', ''))
            self.text_edit.setPlaceholderText(tr('Text to type'))
            b.addWidget(self.text_edit)
            b.addWidget(label(tr('Iconic types it letter by letter where the cursor is. Accents and symbols work too.'), 'muted', True))
        elif t == 'move':
            self.pp = PointPicker(step.get('x', 0), step.get('y', 0))
            b.addWidget(self.pp)
            b.addWidget(label(tr('Coordinates in pixels from the top-left corner of the main screen.'), 'muted', True))
        elif t == 'scroll':
            n = int(step.get('n', -3))
            self.dir = Segmented([(tr('Up'), 1), (tr('Down'), -1)], 1 if n > 0 else -1)
            r = QHBoxLayout()
            self.notches = QSpinBox()
            self.notches.setRange(1, 100)
            self.notches.setValue(max(1, abs(n)))
            r.addWidget(self.dir)
            r.addWidget(self.notches)
            r.addWidget(label(tr('notches')))
            r.addStretch(1)
            b.addLayout(r)
        self.add_button(tr('Cancel'), False)
        self.add_button(tr('Save'), True, primary=True)

    def _key_mode(self, v):
        self.hold.setVisible(v == 'press')
        self.hold_lbl.setVisible(v == 'press')

    def _wait_hint(self, v):
        self.ms_hint.setText(tr('= {n} seconds', n=number(v / 1000.0, 2)))

    def step(self):
        t = self.s['t']
        s = self.s
        if t == 'key':
            s.update(k=self.key.name or 'E', mods=self.key.mods, act=self.act.value, hold=self.hold.value())
        elif t == 'click':
            a = self.act.value
            s.update(b=self.btn.value, act='click' if a == 'double' else a, dbl=(a == 'double'),
                     pos=self.pp.value() if self.where.value == 'point' else None)
        elif t == 'wait':
            s['ms'] = self.ms.value()
        elif t == 'text':
            s['s'] = self.text_edit.text()
        elif t == 'move':
            s['x'], s['y'] = self.pp.value()
        elif t == 'scroll':
            s['n'] = self.notches.value() * (self.dir.value or 1)
        return s


def edit_step(parent, step):
    d = StepDialog(parent, step)
    d.exec()
    return d.step() if d.clicked is True else None


# ---------------------------------------------------------------- step list
class StepList(QListWidget):
    reordered = Signal()
    delete_pressed = Signal()
    edit_pressed = Signal()

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setIconSize(QSize(18, 18))
        self.setMinimumHeight(280)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    def dropEvent(self, e):
        super().dropEvent(e)
        self.reordered.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Delete:
            self.delete_pressed.emit()
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.edit_pressed.emit()
        else:
            super().keyPressEvent(e)


# ---------------------------------------------------------------- page
class MacrosPage(Page):
    def __init__(self, win):
        super().__init__(win, tr('Macros'), tr('Repeat sequences of keys, clicks and text with one key. Record what you do, '
                                               'or build the macro step by step.'))
        self.jobs = {}
        self._last = None          # (macro id, status) of the last run that ended
        self.rec = None
        self.count_left, self.count_id = 0, None
        self._loading = True
        if not win.s['macros']:
            win.s['macros'].append(new_macro(tr('My first macro')))
        body = QHBoxLayout()
        body.setSpacing(14)

        # ---- library
        cl, ll = self.card(margins=(12, 12, 12, 12), spacing=6)
        hl = QHBoxLayout()
        hl.addWidget(label(tr('Your macros'), 'h2'), 1)
        ll.addLayout(hl)
        self.mlist = QListWidget()
        self.mlist.setMinimumHeight(260)
        self.mlist.currentRowChanged.connect(self.select)
        ll.addWidget(self.mlist, 1)
        br = QHBoxLayout()
        b_new = QPushButton(tr('New'))
        b_new.setObjectName('primary')
        b_new.clicked.connect(self.new)
        b_dup = icon_button('copy', tr('Duplicate'))
        b_dup.clicked.connect(self.duplicate)
        b_del = icon_button('delete', tr('Delete'))
        b_del.clicked.connect(self.delete)
        br.addWidget(b_new, 1)
        br.addWidget(b_dup)
        br.addWidget(b_del)
        ll.addLayout(br)
        cl.setFixedWidth(206)
        body.addWidget(cl, 0)

        # ---- editor
        ed = QVBoxLayout()
        ed.setSpacing(12)
        ch, lh = self.card()
        r1 = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr('Macro name'))
        self.name.textEdited.connect(self.on_name)
        r1.addWidget(self.name, 1)
        self.b_run = QPushButton(tr('Run'))
        self.b_run.setObjectName('bigstart')
        self.b_run.setMinimumWidth(150)
        self.b_run.clicked.connect(self.on_run_button)
        r1.addWidget(self.b_run)
        lh.addLayout(r1)
        self.status = label('', 'muted', True)
        lh.addWidget(self.status)
        lh.addWidget(line())
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        g.addWidget(label(tr('Hotkey')), 0, 0)
        self.hk = KeyButton('')
        self.hk.changed.connect(self.on_hotkey)
        hk_row = QHBoxLayout()
        hk_row.addWidget(self.hk)
        hk_row.addSpacing(8)
        hk_row.addWidget(label(tr('starts it, press again to stop'), 'muted'))
        hk_row.addStretch(1)
        g.addLayout(hk_row, 0, 1)
        g.addWidget(label(tr('Repeat')), 1, 0)
        rr = QHBoxLayout()
        self.repeat = Segmented([(tr('Once'), 'once'), (tr('A number of times'), 'times'), (tr('Until I stop it'), 'loop')], 'once')
        self.repeat.changed.connect(self.on_repeat)
        self.times = QSpinBox()
        self.times.setRange(2, 100000)
        self.times.setSuffix(' ' + tr('times'))
        self.times.setFixedWidth(120)
        self.times.valueChanged.connect(lambda v: self.set_opt('times', v))
        rr.addWidget(self.repeat)
        rr.addWidget(self.times)
        rr.addStretch(1)
        g.addLayout(rr, 1, 1)
        g.addWidget(label(tr('Speed')), 2, 0)
        sr = QHBoxLayout()
        self.speed = Segmented([('0.5×', 0.5), ('1×', 1.0), ('2×', 2.0), ('4×', 4.0)], 1.0)
        self.speed.changed.connect(lambda v: self.set_opt('speed', v))
        sr.addWidget(self.speed)
        sr.addStretch(1)
        g.addLayout(sr, 2, 1)
        mr = QHBoxLayout()
        self.stop_move = Switch()
        self.stop_move.toggled.connect(lambda v: self.set_opt('stop_move', v))
        mr.addWidget(self.stop_move)
        mr.addSpacing(8)
        mr.addWidget(label(tr('Stop if I move the mouse')))
        mr.addStretch(1)
        g.addLayout(mr, 3, 1)
        g.setColumnStretch(1, 1)
        lh.addLayout(g)
        ed.addWidget(ch)

        cs, ls = self.card()
        top = QHBoxLayout()
        top.addWidget(label(tr('Steps'), 'h2'))
        self.steps_info = label('', 'muted')
        top.addWidget(self.steps_info, 1)
        self.b_rec = QPushButton(tr('Record'))
        self.b_rec.setToolTip(tr('Records your keys and clicks until you press Esc.'))
        self.b_rec.clicked.connect(self.toggle_record)
        if theme.icon_font():
            self.b_rec.setIcon(theme.glyph_icon(theme.ICONS['record']))
        top.addWidget(self.b_rec)
        ls.addLayout(top)
        tools = FlowLayout(spacing=6)       # wraps to a second line when the words are long (other languages)
        add_lbl = label(tr('Add:'), 'muted')
        tools.addWidget(add_lbl)
        for t, txt in ADD:
            b = QPushButton(tr(txt))
            if theme.icon_font():
                b.setIcon(theme.glyph_icon(theme.ICONS[t]))
            b.clicked.connect(lambda _=False, t=t: self.add_step(t))
            tools.addWidget(b)
        add_lbl.setMinimumHeight(b.sizeHint().height())
        ls.addLayout(tools)
        self.slist = StepList()
        self.slist.itemDoubleClicked.connect(lambda _: self.edit_current())
        self.slist.reordered.connect(self.on_reordered)
        self.slist.delete_pressed.connect(self.delete_steps)
        self.slist.edit_pressed.connect(self.edit_current)
        self.slist.itemSelectionChanged.connect(self.update_tools)
        ls.addWidget(self.slist)
        self.empty = label(tr('No steps yet. Press Record and do what the macro should repeat (Esc to finish), '
                              'or add steps with the buttons above.'), 'muted', True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(80)
        ls.addWidget(self.empty)
        bottom = QHBoxLayout()
        bottom.setSpacing(2)
        self.tb = {}
        for key, tip, fn in (('up', tr('Move up'), lambda: self.move_step(-1)), ('down', tr('Move down'), lambda: self.move_step(1)),
                             ('edit', tr('Edit'), self.edit_current), ('copy', tr('Duplicate'), self.dup_steps),
                             ('delete', tr('Delete'), self.delete_steps)):
            b = icon_button(key, tip)
            b.clicked.connect(fn)
            bottom.addWidget(b)
            self.tb[key] = b
        bottom.addStretch(1)
        self.rec_pos = Switch(True)
        self.rec_pos.setToolTip(tr('Clicks are repeated in the same place where you made them.'))
        bottom.addWidget(label(tr('Record mouse position'), 'muted'))
        bottom.addSpacing(6)
        bottom.addWidget(self.rec_pos)
        ls.addLayout(bottom)
        ls.addWidget(help_label(tr('Double-click a step to change it. Drag steps to change their order.')))
        ed.addWidget(cs)
        body.addLayout(ed, 1)
        self.v.addLayout(body)
        self.v.addWidget(help_label(tr('Esc always stops every macro. Some games with anti-cheat do not accept simulated input.')))
        self.v.addStretch(1)

        self.t_status = QTimer(self)
        self.t_status.setInterval(120)
        self.t_status.timeout.connect(self._poll)
        self.t_count = QTimer(self)
        self.t_count.setInterval(1000)
        self.t_count.timeout.connect(self._tick)
        self._loading = False
        self.fill_list()

    # ------------------------------------------------------------ library
    @property
    def macros(self):
        return self.win.s['macros']

    def cur(self):
        i = self.mlist.currentRow()
        return self.macros[i] if 0 <= i < len(self.macros) else None

    def save(self):
        cfgmod.save(self.win.s)

    def _item_text(self, m):
        txt = m.get('name') or tr('Untitled')
        if m.get('hotkey'):
            txt += '   ·   ' + inputs.key_label(m['hotkey'])
        if self.is_running(m['id']):
            txt = '▶  ' + txt
        return txt

    def fill_list(self, sel=None):
        if not self.macros:
            self.macros.append(new_macro(tr('Macro {n}', n=1)))
        self.mlist.blockSignals(True)
        self.mlist.clear()
        for m in self.macros:
            self.mlist.addItem(self._item_text(m))
        self.mlist.blockSignals(False)
        i = self.win.s.get('macro_sel', 0) if sel is None else sel
        i = max(0, min(int(i), len(self.macros) - 1))
        self.mlist.setCurrentRow(i)
        self.select(i)

    def refresh_names(self):
        for i, m in enumerate(self.macros):
            it = self.mlist.item(i)
            if it is not None and it.text() != self._item_text(m):
                it.setText(self._item_text(m))

    def select(self, i):
        m = self.cur()
        if m is None:
            return
        self.win.s['macro_sel'] = i
        self._loading = True
        self.name.setText(m.get('name', ''))
        self.hk.set_key(m.get('hotkey', ''))
        self.repeat.set_value(m.get('repeat', 'once'))
        self.times.setValue(max(2, int(m.get('times', 5))))
        self.times.setVisible(m.get('repeat') == 'times')
        self.speed.set_value(float(m.get('speed', 1.0)))
        self.stop_move.set_silent(bool(m.get('stop_move')))
        self._loading = False
        self.fill_steps()
        self.update_run()

    def new(self):
        names = {m.get('name') for m in self.macros}
        n = len(self.macros) + 1
        while tr('Macro {n}', n=n) in names:
            n += 1
        self.macros.append(new_macro(tr('Macro {n}', n=n)))
        self.save()
        self.fill_list(len(self.macros) - 1)
        self.name.setFocus()
        self.name.selectAll()

    def duplicate(self):
        m = self.cur()
        if m is None:
            return
        d = copy.deepcopy(m)
        d['id'] = new_macro('')['id']
        d['name'] = tr('{name} (copy)', name=m.get('name', ''))
        d['hotkey'] = ''
        self.macros.insert(self.mlist.currentRow() + 1, d)
        self.save()
        self.fill_list(self.mlist.currentRow() + 1)

    def delete(self):
        m = self.cur()
        if m is None:
            return
        if not ask(self.win, tr('Delete "{name}"?', name=m.get('name', '')), tr('The macro and its {n} steps will be deleted.',
                                                                              n=len(m.get('steps', []))), tr('Delete'), tr('Cancel')):
            return
        self.stop_macro(m['id'])
        i = self.mlist.currentRow()
        self.macros.pop(i)
        self.save()
        self.fill_list(max(0, i - 1))

    def on_name(self, txt):
        m = self.cur()
        if m is not None:
            m['name'] = txt.strip()
            self.refresh_names()
            self.save()

    def set_opt(self, k, v):
        m = self.cur()
        if self._loading or m is None:
            return
        m[k] = v
        self.save()
        self.update_info()

    def on_repeat(self, v):
        self.times.setVisible(v == 'times')
        self.set_opt('repeat', v)

    def on_hotkey(self, name, _mods):
        m = self.cur()
        if m is None:
            return
        if name in inputs.HOTKEY_FORBIDDEN:
            ask(self.win, tr('Key not allowed'), tr('Choose another key: {key} is needed to use the PC.', key=inputs.key_label(name)))
            self.hk.set_key(m.get('hotkey', ''))
            return
        who = self.win.hotkey_owner(name, m['id'])
        if who:
            ask(self.win, tr('Hotkey already used'), tr('{key} is already used by {who}. Choose another key.',
                                                        key=inputs.key_label(name), who=who))
            self.hk.set_key(m.get('hotkey', ''))
            return
        m['hotkey'] = name
        self.save()
        self.refresh_names()
        self.update_run()

    # ------------------------------------------------------------ steps
    def fill_steps(self, select=None):
        m = self.cur()
        steps = m.get('steps', []) if m else []
        self.slist.clear()
        icons = bool(theme.icon_font())
        for i, s in enumerate(steps):
            it = QListWidgetItem('%d.   %s' % (i + 1, inputs.describe(s)))
            it.setData(Qt.ItemDataRole.UserRole, i)
            if icons and s.get('t') in theme.ICONS:
                it.setIcon(theme.glyph_icon(theme.ICONS[s['t']]))
            self.slist.addItem(it)
        self.slist.setVisible(bool(steps))
        self.empty.setVisible(not steps)
        if select is not None and steps:
            rows = select if isinstance(select, (list, tuple)) else [select]
            for r in rows:
                if 0 <= r < len(steps):
                    self.slist.item(r).setSelected(True)
            last = max(0, min(rows[-1], len(steps) - 1))
            self.slist.setCurrentRow(last, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.slist.scrollToItem(self.slist.item(last))
        self.update_info()
        self.update_tools()

    def selected_rows(self):
        return sorted(self.slist.row(it) for it in self.slist.selectedItems())

    def update_tools(self):
        rows = self.selected_rows()
        n = len(self.cur().get('steps', [])) if self.cur() else 0
        one = len(rows) == 1
        self.tb['up'].setEnabled(one and rows[0] > 0)
        self.tb['down'].setEnabled(one and rows[0] < n - 1)
        self.tb['edit'].setEnabled(one)
        self.tb['copy'].setEnabled(bool(rows))
        self.tb['delete'].setEnabled(bool(rows))

    def update_info(self):
        m = self.cur()
        if m is None:
            return
        n = len(m.get('steps', []))
        if not n:
            self.steps_info.setText('')
            return
        sec = run_seconds(m)
        self.steps_info.setText(tr('{n} steps · about {s} s each time', n=n, s=number(sec, 1)))

    def add_step(self, t):
        m = self.cur()
        if m is None:
            return
        s = edit_step(self.win, new_step(t))
        if s is None:
            return
        rows = self.selected_rows()
        at = rows[-1] + 1 if rows else len(m['steps'])
        m['steps'].insert(at, s)
        self.save()
        self.fill_steps(at)

    def edit_current(self):
        m = self.cur()
        rows = self.selected_rows()
        if m is None or len(rows) != 1:
            return
        s = edit_step(self.win, m['steps'][rows[0]])
        if s is not None:
            m['steps'][rows[0]] = s
            self.save()
            self.fill_steps(rows[0])

    def move_step(self, d):
        m = self.cur()
        rows = self.selected_rows()
        if m is None or len(rows) != 1:
            return
        i, j = rows[0], rows[0] + d
        if 0 <= j < len(m['steps']):
            m['steps'][i], m['steps'][j] = m['steps'][j], m['steps'][i]
            self.save()
            self.fill_steps(j)

    def dup_steps(self):
        m = self.cur()
        rows = self.selected_rows()
        if m is None or not rows:
            return
        block = [copy.deepcopy(m['steps'][r]) for r in rows]
        at = rows[-1] + 1
        m['steps'][at:at] = block
        self.save()
        self.fill_steps(list(range(at, at + len(block))))

    def delete_steps(self):
        m = self.cur()
        rows = self.selected_rows()
        if m is None or not rows:
            return
        for r in reversed(rows):
            m['steps'].pop(r)
        self.save()
        self.fill_steps(min(rows[0], len(m['steps']) - 1) if m['steps'] else None)

    def on_reordered(self):
        m = self.cur()
        if m is None:
            return
        order = [self.slist.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.slist.count())]
        if sorted(order) == list(range(len(m['steps']))):
            m['steps'] = [m['steps'][i] for i in order]
            self.save()
        self.fill_steps(self.selected_rows() or None)

    # ------------------------------------------------------------ recording
    def is_recording(self):
        return self.rec is not None

    def toggle_record(self):
        if self.rec is not None:
            self.rec.stop.set()
            return
        if self.cur() is None:
            return
        self.rec = inputs.Recorder(with_pos=self.rec_pos.isChecked())
        self.rec.start()
        self.b_rec.setText(tr('Stop recording'))
        self.status.setText(tr('Recording... do what the macro should do, then press Esc.'))
        toast(tr('Recording: press Esc to finish'), 'record')
        self.t_status.start()

    def _finish_record(self):
        rec, self.rec = self.rec, None
        self.b_rec.setText(tr('Record'))
        g = self.win.frameGeometry()
        k = self.win.devicePixelRatioF()     # the recorder works in real screen pixels, Qt in scaled ones

        def inside(x, y):
            return self.win.isVisible() and g.contains(int(x / k), int(y / k))
        steps = rec.steps(drop_inside=inside)
        m = self.cur()
        if m is None:
            return
        if not steps:
            self.update_run()
            toast(tr('Nothing recorded'), 'info')
            return
        rows = self.selected_rows()
        at = rows[-1] + 1 if rows else len(m['steps'])
        m['steps'][at:at] = steps
        self.save()
        self.fill_steps(list(range(at, at + len(steps))))
        self.update_run()
        toast(tr('{n} steps recorded', n=len(steps)), 'check')
        self.win.bring_up()

    # ------------------------------------------------------------ run
    def is_running(self, mid):
        j = self.jobs.get(mid)
        return j is not None and j.alive()

    def on_run_button(self):
        m = self.cur()
        if m is None:
            return
        if self.is_running(m['id']):
            self.stop_macro(m['id'])
        elif self.count_id == m['id']:
            self.cancel_countdown()
        elif self.count_id is None:
            if not m.get('steps'):
                ask(self.win, tr('The macro is empty'), tr('Add some steps or record them first.'))
                return
            self.count_id = m['id']
            self.count_left = COUNTDOWN
            self.t_count.start()
            self.update_run()

    def cancel_countdown(self):
        self.t_count.stop()
        self.count_id = None
        self.update_run()

    def _tick(self):
        self.count_left -= 1
        if self.count_left > 0:
            self.update_run()
            return
        mid = self.count_id
        self.t_count.stop()
        self.count_id = None
        self.start_macro(mid)

    def find(self, mid):
        return next((m for m in self.macros if m.get('id') == mid), None)

    def start_macro(self, mid):
        m = self.find(mid)
        if m is None or self.is_running(mid) or not m.get('steps'):
            return
        if self.count_id == mid:
            self.cancel_countdown()
        self.jobs[mid] = inputs.Job(inputs.run_macro, copy.deepcopy(m))
        self.t_status.start()
        self.refresh_names()
        self.update_run()

    def stop_macro(self, mid):
        j = self.jobs.get(mid)
        if j is not None:
            j.stop.set()

    def toggle_macro(self, mid):
        if self.is_running(mid):
            self.stop_macro(mid)
        else:
            self.start_macro(mid)

    def _poll(self):
        if self.rec is not None and not self.rec.alive():
            self._finish_record()
        ended = [mid for mid, j in self.jobs.items() if not j.alive()]
        for mid in ended:
            j = self.jobs.pop(mid)
            m = self.find(mid)
            if m is not None and not self.win.isActiveWindow():
                toast(tr('{name}: {reason}', name=m.get('name', ''), reason=j.status.get('reason') or tr('Stopped')), 'macros')
            self._last = (mid, j.status)
        if ended:
            self.refresh_names()
        self.update_run()
        if not self.jobs and self.rec is None:
            self.t_status.stop()

    def update_run(self):
        m = self.cur()
        if m is None:
            return
        running = self.is_running(m['id'])
        counting = self.count_id == m['id']
        self.b_run.setText(tr('Stop') if running else (tr('Cancel') if counting else tr('Run')))
        self.b_run.setProperty('running', running)
        self.b_run.style().unpolish(self.b_run)
        self.b_run.style().polish(self.b_run)
        self.b_rec.setEnabled(not running)
        if self.rec is not None:
            return
        key = m.get('hotkey')
        if running:
            n = self.jobs[m['id']].status.get('count', 0)
            msg = tr('Running... {n} times so far.', n=n) if m.get('repeat') != 'once' else tr('Running...')
            self.status.setText(msg + '  ' + (tr('Press {key} or Esc to stop.', key=inputs.key_label(key)) if key else tr('Press Esc to stop.')))
        elif counting:
            self.status.setText(tr('Starts in {n}... go to the window where the macro should work.', n=self.count_left))
        else:
            prefix = ''
            if self._last and self._last[0] == m['id'] and self._last[1].get('reason'):
                prefix = self._last[1]['reason'].rstrip('.') + '.  '
            start = tr('Press Run (it starts after {n} seconds) or {key}.', n=COUNTDOWN, key=inputs.key_label(key)) if key \
                else tr('Press Run: it starts after {n} seconds, so you can switch to the game. Set a hotkey to start it at once.', n=COUNTDOWN)
            self.status.setText(prefix + start)

    # ------------------------------------------------------------ hotkeys (called by the window)
    def hotkeys(self):
        if self.rec is not None:
            return []
        return [(m['hotkey'], (lambda mid=m['id']: self.toggle_macro(mid)), None) for m in self.macros if m.get('hotkey')]

    def stop_all(self):
        was = bool(self.jobs) or self.rec is not None or self.count_id is not None
        if self.count_id is not None:
            self.cancel_countdown()
        for mid in list(self.jobs):
            self.stop_macro(mid)
        if self.rec is not None:
            self.rec.stop.set()
        return was

    def on_show(self):
        self.refresh_names()
        self.update_run()
