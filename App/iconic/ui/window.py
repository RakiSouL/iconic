# Main window: frameless with rounded corners and a soft shadow, own minimize/maximize/close buttons,
# drag from the empty top area or the side menu, resize from the edges. Also: side menu, tray icon,
# global hotkeys, game watcher, color filter and crosshair overlay.
import os, sys, ctypes, threading
from PySide6.QtCore import Qt, QTimer, QSize, QByteArray, QRectF, QPoint, QVariantAnimation, QEasingCurve, QPropertyAnimation, QProcess
from PySide6.QtGui import QColor, QPainter, QPen, QIcon, QPixmap, QAction, QGuiApplication, QCursor
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QStackedWidget,
                               QButtonGroup, QSystemTrayIcon, QMenu, QGraphicsOpacityEffect)
from .. import asset, VERSION
from ..lang import tr
from ..core import settings as cfg, tweaks, games, system, autostart
from ..core.color import ColorEngine, PRESETS as COLOR_PRESETS
from ..core import inputs
from . import theme
from .theme import P
from .widgets import label, ask, run_batch, summarize, toast, CAPTURE, _toast
from .overlay import CrosshairOverlay
from .pages.home import HomePage
from .pages.tweaks import TweaksPage
from .pages.games import GamesPage
from .pages.crosshair import CrosshairPage
from .pages.color import ColorPage
from .pages.cleaner import CleanerPage
from .pages.clicker import ClickerPage
from .pages.macros import MacrosPage
from .pages.settings import SettingsPage

PAGES = [('home', 'Home', HomePage), ('tweak', 'Tweaks', TweaksPage), ('games', 'Games', GamesPage),
         ('cross', 'Crosshair', CrosshairPage), ('color', 'Color', ColorPage), ('disk', 'Cleaner', CleanerPage),
         ('clicker', 'Auto Clicker', ClickerPage), ('macros', 'Macros', MacrosPage)]


class SideBar(QFrame):
    """Side menu. Pressing on its empty parts moves the window."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName('side')

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.win.start_move()

    def mouseDoubleClickEvent(self, e):
        self.win.toggle_max()


class TitleBar(QWidget):
    """Empty strip with the window buttons: no title, drag it to move the window."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName('titlebar')
        self.setFixedHeight(40)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 6, 8, 0)
        h.setSpacing(2)
        h.addStretch(1)
        self.b_min = self._btn('min', 'winbtn', tr('Minimize'), win.showMinimized)
        self.b_max = self._btn('max', 'winbtn', tr('Maximize'), win.toggle_max)
        self.b_close = self._btn('close', 'winclose', tr('Close'), win.close)
        for b in (self.b_min, self.b_max, self.b_close):
            h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)

    def _btn(self, glyph, obj, tip, fn):
        b = QPushButton(theme.ICONS[glyph])
        b.setObjectName(obj)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(fn)
        return b

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.win.start_move()

    def mouseDoubleClickEvent(self, e):
        self.win.toggle_max()


class MainWindow(QWidget):
    def __init__(self, s):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.s = s
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setWindowTitle('Iconic')
        self.setWindowIcon(QIcon(asset('logo.png')))
        self.tweaks = tweaks.load_catalog()
        self.games = games.load_games()
        self.color = ColorEngine()
        self.overlay = CrosshairOverlay()
        self.auto_active = {}
        self.hk_state = {}
        self.quitting = self.ready = self._max = False
        self._normal_geom = None
        self._styled = False

        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        self.frame = QWidget()
        self.frame.setObjectName('frame')
        self.frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.frame.setCursor(Qt.CursorShape.ArrowCursor)
        outer.addWidget(self.frame)
        fl = QHBoxLayout(self.frame)
        fl.setContentsMargins(1, 1, 1, 1)
        fl.setSpacing(0)

        self.side = SideBar(self)
        self.side.setFixedWidth(210)
        sv = QVBoxLayout(self.side)
        sv.setContentsMargins(14, 18, 14, 14)
        sv.setSpacing(3)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(asset('logo.png')).scaled(28, 28, Qt.AspectRatioMode.KeepAspectRatio,
                                                         Qt.TransformationMode.SmoothTransformation))
        head.addWidget(logo)
        self.brand = label('Iconic', 'brand')
        head.addWidget(self.brand)
        head.addStretch(1)
        sv.addLayout(head)
        sv.addSpacing(16)

        self.main = QWidget()
        self.main.setObjectName('main')
        self.main.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        mv = QVBoxLayout(self.main)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(0)
        self.titlebar = TitleBar(self)
        mv.addWidget(self.titlebar)
        self.stack = QStackedWidget()
        mv.addWidget(self.stack, 1)
        fl.addWidget(self.side)
        fl.addWidget(self.main, 1)

        self.pages, self.nav = {}, {}
        group = QButtonGroup(self)
        for key, text, cls in PAGES:
            self._add_page(key, tr(text), cls, sv, group)
        sv.addStretch(1)
        self._add_page('settings', tr('Settings'), SettingsPage, sv, group)
        self.version = label('v' + VERSION, 'small')
        sv.addWidget(self.version)

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QIcon(asset('logo.png')), self)
            menu = QMenu()
            a1 = QAction(tr('Open Iconic'), self)
            a1.triggered.connect(self.bring_up)
            a2 = QAction(tr('Quit'), self)
            a2.triggered.connect(self.quit_app)
            menu.addAction(a1)
            menu.addAction(a2)
            self.tray.setContextMenu(menu)
            self.tray.setToolTip('Iconic')
            self.tray.activated.connect(lambda r: self.bring_up() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()
            self._menu = menu

        self.t_hot = QTimer(self)
        self.t_hot.timeout.connect(self.poll_hotkeys)
        self.t_hot.start(20)
        self.t_watch = QTimer(self)
        self.t_watch.timeout.connect(self.watch_games)
        self.t_watch.start(2000)
        self.t_auto = QTimer(self)
        self.t_auto.timeout.connect(self._auto_theme)
        self.t_auto.start(3000)

        self.resize(1140, 780)
        self.setMinimumSize(940, 640)
        if s.get('remember_window', True) and s.get('win_geom'):
            try:
                self.restoreGeometry(QByteArray.fromBase64(s['win_geom'].encode('ascii')))
            except Exception:
                system.log_error('geometry')
        self.apply_look()
        system.set_priority(bool(s.get('low_priority', True)))
        self.apply_color()
        self.sync_overlay()
        start = s.get('start_page', 'home')
        if start == 'last':
            start = s.get('last_page', 'home')
        self.go(start if start in self.pages else 'home')
        self.ready = True
        if s.get('remember_window', True) and s.get('win_max'):
            QTimer.singleShot(0, self.toggle_max)

    # ------------------------------------------------------------ pages and menu
    def _add_page(self, key, text, cls, layout, group):
        page = cls(self)
        self.pages[key] = page
        self.stack.addWidget(page)
        b = QPushButton(text)
        b.setObjectName('nav')
        b.setCheckable(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setProperty('_text', text)
        b.clicked.connect(lambda _=False, k=key: self.go(k))
        group.addButton(b)
        self.nav[key] = b
        layout.addWidget(b)

    def go(self, key):
        if key not in self.pages:
            key = 'home'
        prev = self.stack.currentWidget()
        page = self.pages[key]
        self.stack.setCurrentWidget(page)
        self.nav[key].setChecked(True)
        try:
            page.on_show()
        except Exception:
            system.log_error('on_show ' + key)
        if self.ready:
            self.s['last_page'] = key
        if self.s.get('fade') and prev is not page and self.ready:
            self._fade(page)

    def _fade(self, w):
        try:
            if w.graphicsEffect() is not None:
                return
            eff = QGraphicsOpacityEffect(w)
            eff.setOpacity(0.0)
            w.setGraphicsEffect(eff)
            a = QPropertyAnimation(eff, b'opacity', w)
            a.setDuration(150)
            a.setStartValue(0.0)
            a.setEndValue(1.0)
            a.setEasingCurve(QEasingCurve.Type.OutCubic)
            a.finished.connect(lambda w=w: w.setGraphicsEffect(None))
            w._fade_anim = a
            a.start()
        except Exception:
            system.log_error('fade')

    # ------------------------------------------------------------ look
    def margin(self):
        if self._max:
            return 0
        return 14 if self.s.get('shadow', True) else 6

    def apply_look(self, animate=False):
        s = self.s
        theme.apply_app(s)
        _toast['enabled'] = bool(s.get('toasts', True))
        _toast['font'] = theme.font_entry(s)[2]
        m = self.margin()
        self.layout().setContentsMargins(m, m, m, m)
        self.setWindowOpacity(max(0.6, min(1.0, s.get('opacity', 100) / 100.0)))
        self.titlebar.b_max.setText(theme.ICONS['restore' if self._max else 'max'])
        self.titlebar.b_max.setToolTip(tr('Restore') if self._max else tr('Maximize'))
        self.apply_sidebar(animate)
        self.apply_density()
        self.apply_help(bool(s.get('show_help', True)))
        for p in self.pages.values():
            if hasattr(p, 'restyle'):
                p.restyle()
        self.update()

    def save_look(self, **kv):
        self.s.update(kv)
        cfg.save(self.s)
        self.apply_look(animate=True)

    def apply_sidebar(self, animate=False):
        compact = bool(self.s.get('nav_compact'))
        icons = (bool(self.s.get('nav_icons', True)) or compact) and bool(theme.icon_font())
        for key, b in self.nav.items():
            txt = b.property('_text')
            if compact and icons:
                b.setText('')
                b.setToolTip(txt)
            else:
                b.setText(('  ' + txt) if icons else txt)
                b.setToolTip('')
            if icons and key in theme.ICONS:
                b.setIcon(theme.glyph_icon(theme.ICONS[key]))
                b.setIconSize(QSize(18, 18))
            else:
                b.setIcon(QIcon())
        compact = compact and icons
        if bool(self.side.property('compact')) != compact:
            self.side.setProperty('compact', compact)
            for w in [self.side] + self.side.findChildren(QPushButton):
                w.style().unpolish(w)
                w.style().polish(w)
        self.brand.setVisible(not compact)
        self.version.setVisible(not compact)
        self.side.layout().setContentsMargins(10 if compact else 14, 18, 10 if compact else 14, 14)
        target = 64 if compact else 210
        if animate and theme.STATE['anim'] and self.side.width() != target:
            a = QVariantAnimation(self.side)
            a.setDuration(180)
            a.setStartValue(self.side.width())
            a.setEndValue(target)
            a.setEasingCurve(QEasingCurve.Type.OutCubic)
            a.valueChanged.connect(lambda v: self.side.setFixedWidth(int(v)))
            self.side._anim = a
            a.start()
        else:
            self.side.setFixedWidth(target)

    def apply_density(self):
        d = theme.DENSITY.get(self.s.get('density', 'normal'), 1.0)
        for fr in self.findChildren(QFrame, 'card'):
            lay = fr.layout()
            if lay is None:
                continue
            m0 = fr.property('_m0')
            if m0 is None:
                m = lay.contentsMargins()
                m0 = [m.left(), m.top(), m.right(), m.bottom(), lay.spacing()]
                fr.setProperty('_m0', m0)
            lay.setContentsMargins(*[round(x * d) for x in m0[:4]])
            if m0[4] >= 0:
                lay.setSpacing(max(2, round(m0[4] * d)))
        for p in self.pages.values():
            p.v.setContentsMargins(round(36 * d), 4, round(36 * d), round(24 * d))
            p.v.setSpacing(max(6, round(12 * d)))

    def apply_help(self, show):
        for lab in self.findChildren(QLabel):
            if lab.property('help'):
                lab.setVisible(show)

    def _auto_theme(self):
        if self.s.get('theme') == 'auto' and system.windows_light() != theme.STATE.get('auto_light'):
            self.apply_look()

    # ------------------------------------------------------------ frameless window: shadow, move, resize, maximize
    def paintEvent(self, e):
        if self._max:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))   # keeps the margin clickable (fully transparent pixels let clicks through)
        m = self.margin()
        if not self.s.get('shadow', True) or m <= 6:
            return
        r = QRectF(self.frame.geometry()).translated(0, 2)
        rad = theme.win_radius(self.s)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(1, m):
            a = int(34 * (1.0 - i / float(m)) ** 2)
            if a <= 0:
                continue
            p.setPen(QPen(QColor(0, 0, 0, a), 1.0))
            p.drawRoundedRect(r.adjusted(-i, -i, i, i), rad + i, rad + i)

    def _edges(self, pos):
        if self._max:
            return Qt.Edge(0)
        r = self.frame.geometry()
        if r.contains(pos):
            return Qt.Edge(0)
        k = 16
        x, y = pos.x(), pos.y()
        out_l, out_r, out_t, out_b = x < r.left(), x > r.right(), y < r.top(), y > r.bottom()
        e = Qt.Edge(0)
        if out_l or ((out_t or out_b) and x < r.left() + k):
            e |= Qt.Edge.LeftEdge
        if out_r or ((out_t or out_b) and x > r.right() - k):
            e |= Qt.Edge.RightEdge
        if out_t or ((out_l or out_r) and y < r.top() + k):
            e |= Qt.Edge.TopEdge
        if out_b or ((out_l or out_r) and y > r.bottom() - k):
            e |= Qt.Edge.BottomEdge
        return e

    def _cursor_for(self, e):
        L, R, T, B = Qt.Edge.LeftEdge, Qt.Edge.RightEdge, Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        if (e & L and e & T) or (e & R and e & B):
            return Qt.CursorShape.SizeFDiagCursor
        if (e & R and e & T) or (e & L and e & B):
            return Qt.CursorShape.SizeBDiagCursor
        if e & (L | R):
            return Qt.CursorShape.SizeHorCursor
        if e & (T | B):
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    def mouseMoveEvent(self, e):
        if not e.buttons():
            self.setCursor(self._cursor_for(self._edges(e.position().toPoint())))

    def leaveEvent(self, e):
        self.unsetCursor()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        edges = self._edges(e.position().toPoint())
        if edges and self.windowHandle() is not None:
            self.windowHandle().startSystemResize(edges)

    def start_move(self):
        if self._max:
            # leave the maximized state and keep the window under the mouse
            pos = QCursor.pos()
            self.toggle_max()
            g = self.geometry()
            self.move(int(pos.x() - g.width() / 2), max(0, pos.y() - 20))
        if self.windowHandle() is not None:
            self.windowHandle().startSystemMove()

    def toggle_max(self):
        scr = self.screen() or QGuiApplication.primaryScreen()
        if self._max:
            self._max = theme.STATE['max'] = False
            self.apply_look()
            if self._normal_geom is not None:
                self.setGeometry(self._normal_geom)
        else:
            self._normal_geom = self.geometry()
            self._max = theme.STATE['max'] = True
            self.apply_look()
            self.setGeometry(scr.availableGeometry())

    def showEvent(self, e):
        super().showEvent(e)
        if not self._styled and sys.platform == 'win32':
            self._styled = True
            try:   # minimize box: clicking the taskbar button minimizes / restores the window
                hwnd = int(self.winId())
                u = ctypes.windll.user32
                st = u.GetWindowLongW(hwnd, -16)
                u.SetWindowLongW(hwnd, -16, st | 0x00020000 | 0x00080000)
            except Exception:
                system.log_error('window style')

    # ------------------------------------------------------------ hotkeys
    def poll_hotkeys(self):
        binds = []
        if not self.pages['macros'].is_recording():     # while recording, keys belong to the macro
            binds.append((self.s.get('crosshair_hotkey', 'F8'), self.toggle_crosshair, None))
            for key in ('clicker', 'macros'):
                try:
                    binds += self.pages[key].hotkeys()
                except Exception:
                    system.log_error('hotkeys ' + key)
        binds.append(('Esc', self.stop_all, None))
        names = {b[0] for b in binds if b[0]}
        now = {}
        for n in names:
            now[n] = inputs.name_down(n)
        if CAPTURE['on'] or not self.ready:
            self.hk_state.update(now)
            return
        for name, press, release in binds:
            if not name:
                continue
            was, down = self.hk_state.get(name, False), now[name]
            try:
                if down and not was and press:
                    press()
                elif was and not down and release:
                    release()
            except Exception:
                system.log_error('hotkey ' + name)
        self.hk_state.update(now)

    def hotkey_owner(self, name, me):
        """Who else uses this hotkey ('' if nobody). me: 'cross', 'clicker' or the id of a macro."""
        if not name:
            return ''
        uses = [('cross', tr('Crosshair'), self.s.get('crosshair_hotkey')),
                ('clicker', tr('Auto Clicker'), self.s['clicker'].get('hotkey'))]
        for m in self.s['macros']:
            uses.append((m.get('id'), tr('Macro "{name}"', name=m.get('name', '')), m.get('hotkey')))
        for key, who, k in uses:
            if k == name and key != me:
                return who
        return ''

    def stop_all(self):
        stopped = False
        for key in ('clicker', 'macros'):
            try:
                stopped = self.pages[key].stop_all() or stopped
            except Exception:
                system.log_error('stop ' + key)
        if stopped:
            toast(tr('Stopped with Esc'), 'stop')

    # ------------------------------------------------------------ color filter and crosshair
    def apply_color(self):
        c = self.s['color']
        if self.s['color_on']:
            return self.color.apply(c['sat'], c['bri'], c['con'], c['temp'], self.s.get('color_monitor', 'all'))
        self.color.reset()
        return True

    def sync_overlay(self):
        self.overlay.update_cfg(self.s['crosshair'])
        if self.s['crosshair_on']:
            self.overlay.show()
        else:
            self.overlay.hide()

    def toggle_crosshair(self):
        self.s['crosshair_on'] = not self.s['crosshair_on']
        cfg.save(self.s)
        self.sync_overlay()
        self.pages['cross'].sw.set_silent(self.s['crosshair_on'])
        toast(tr('Crosshair on') if self.s['crosshair_on'] else tr('Crosshair off'), 'cross')

    # ------------------------------------------------------------ games started / closed
    def profile_values(self, name):
        return COLOR_PRESETS.get(name) or self.s['color_profiles'].get(name)

    def watch_games(self):
        changed = False
        for g in self.games:
            gs = self.s['games'].get(g['id'], {})
            running = games.running(g)
            if running and g.get('boost'):
                exe = games.exe_path(g)
                if exe and gs.get('exe') != exe:
                    self.s['games'].setdefault(g['id'], {})['exe'] = exe
                    changed = True
            if not gs.get('auto'):
                continue
            active = g['id'] in self.auto_active
            if running and not active:
                self.auto_active[g['id']] = True
                vals = self.profile_values(gs.get('color_profile', '')) if gs.get('color_profile') else None
                if vals:
                    self.color.apply(vals['sat'], vals['bri'], vals['con'], vals['temp'], self.s.get('color_monitor', 'all'))
                if gs.get('crosshair'):
                    self.overlay.update_cfg(self.s['crosshair'])
                    self.overlay.show()
                toast(tr('{game} profile on', game=g['name']), 'games')
            elif active and not running:
                del self.auto_active[g['id']]
                self.apply_color()
                self.sync_overlay()
        if changed:
            cfg.save(self.s)

    # ------------------------------------------------------------ restore everything
    def restore_everything(self):
        if not ask(self, tr('Restore everything?'),
                   tr('Puts Windows and the game files back to the original values saved by Iconic, and turns off color filter and crosshair.'),
                   tr('Restore'), tr('Cancel')):
            return

        def job(log):
            a, b = tweaks.restore_all(self.tweaks, log)
            c, d = games.restore_all(self.games, log)
            return (b + d) == 0
        results = run_batch(self, tr('Restoring'), [(tr('Tweaks and games'), job)])
        self.s['color_on'] = False
        self.s['crosshair_on'] = False
        cfg.save(self.s)
        self.color.reset()
        self.overlay.hide()
        for p in self.pages.values():
            p.on_show()
        summarize(self, results, tr('Everything restored'), tr('Windows and the games are back as they were.'))

    # ------------------------------------------------------------ window
    def bring_up(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if getattr(self, 'updater', None) is not None and self.updater.pending:
            QTimer.singleShot(400, self.updater.offer)

    def after_start(self):
        """Things that can wait until the window is up: start with Windows and the update check."""
        from .updater import Updater
        self.updater = Updater(self)
        if self.tray is not None:
            self.tray.messageClicked.connect(self.bring_up)
        if '--no-admin' not in sys.argv:
            on = bool(self.s.get('autostart', True))
            threading.Thread(target=lambda: autostart.sync(on), daemon=True).start()
        QTimer.singleShot(8000, self.updater.check_auto)

    def _close_server(self):
        if getattr(self, 'server', None) is not None:
            self.server.close()
            self.server = None

    def quit_app(self):
        self.quitting = True
        self.close()

    def restart(self):
        self._close_server()
        try:
            if getattr(sys, 'frozen', False):
                QProcess.startDetached(sys.executable, [])
            else:
                exe = sys.executable
                pw = exe.replace('python.exe', 'pythonw.exe')
                exe = pw if os.path.exists(pw) else exe
                from .. import app_dir
                QProcess.startDetached(exe, [os.path.join(app_dir(), 'main.py')])
        except Exception:
            system.log_error('restart')
        self.quit_app()

    def closeEvent(self, e):
        try:
            if self.s.get('remember_window', True):
                if self._max and self._normal_geom is not None:
                    cur = self.geometry()
                    self.setGeometry(self._normal_geom)
                    self.s['win_geom'] = bytes(self.saveGeometry().toBase64()).decode('ascii')
                    self.setGeometry(cur)
                else:
                    self.s['win_geom'] = bytes(self.saveGeometry().toBase64()).decode('ascii')
                self.s['win_max'] = self._max
            cfg.save(self.s)
        except Exception:
            system.log_error('close')
        if self.s.get('tray', True) and self.tray is not None and not self.quitting:
            e.ignore()
            self.hide()
            if not self.s.get('tray_told'):
                self.s['tray_told'] = True
                cfg.save(self.s)
                toast(tr('Iconic keeps running near the clock'), 'info')
            return
        for key in ('clicker', 'macros'):
            try:
                self.pages[key].stop_all()
            except Exception:
                pass
        self._close_server()
        self.color.shutdown()
        self.overlay.close()
        if self.tray:
            self.tray.hide()
        e.accept()
        QApplication.instance().quit()
