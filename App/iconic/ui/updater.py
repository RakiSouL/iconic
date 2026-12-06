# Asks about a new version of Iconic: check once a day (and from Settings), download, verify, install and reopen.
import sys, time, subprocess
from PySide6.QtCore import QThread, Signal, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QSystemTrayIcon
from .. import VERSION
from ..lang import tr
from ..core import settings as cfg, system, update
from .widgets import Dialog, ProgressDialog, ask

DAY = 20 * 3600


class _Check(QThread):
    done = Signal(object, str)

    def run(self):
        try:
            self.done.emit(update.latest(), '')
        except Exception as e:
            self.done.emit(None, str(e))


class _Download(QThread):
    progress = Signal(int, int)
    done = Signal(str, str)

    def __init__(self, info):
        super().__init__()
        self.info = info

    def run(self):
        try:
            self.done.emit(update.download(self.info, lambda d, t: self.progress.emit(d, t)), '')
        except Exception as e:
            system.log_error('update download')
            self.done.emit('', str(e))


class Updater:
    def __init__(self, win):
        self.win, self.s = win, win.s
        self.job, self.pending, self.manual = None, None, False
        self.timer = QTimer(win)
        self.timer.timeout.connect(self.check_auto)
        self.timer.start(3 * 3600 * 1000)     # Iconic can stay open near the clock for days

    @staticmethod
    def allowed():
        return getattr(sys, 'frozen', False) or '--check-updates' in sys.argv

    def check_auto(self):
        if self.allowed() and self.s.get('update_check', True) and time.time() - float(self.s.get('update_last', 0) or 0) > DAY:
            self.check(False)

    def check(self, manual=True):
        if self.job is not None:
            return
        self.manual = manual
        self.job = _Check()
        self.job.done.connect(self._checked)
        self.job.start()

    def _checked(self, info, err):
        self.job = None
        if info is None:
            if self.manual:
                ask(self.win, tr('Cannot check for updates'), tr('No connection to GitHub. Check the internet connection and try again.'))
            return
        self.s['update_last'] = time.time()
        cfg.save(self.s)
        new = update.newer(info['version'])
        if not new or (not self.manual and info['tag'] == self.s.get('update_skip')):
            if self.manual:
                ask(self.win, tr('Iconic is up to date'), tr('You have the latest version, {v}.', v=VERSION))
            return
        self.pending = info
        if self.win.isVisible() and not self.win.isMinimized():
            self.offer()
        elif self.win.tray is not None:
            self.win.tray.showMessage(tr('Iconic {v} is available', v=info['version']), tr('Click here to update.'),
                                      QSystemTrayIcon.MessageIcon.Information, 15000)

    def offer(self):
        """Shows the waiting update, if any (also called when the window comes back from the tray)."""
        info, self.pending = self.pending, None
        if not info:
            return
        d = Dialog(self.win, tr('Iconic {v} is available', v=info['version']),
                   tr('You have version {old}. Install the new one now? Iconic closes and opens again by itself in about a minute: '
                      'your settings and profiles stay.', old=VERSION))
        d.add_button(tr('Skip this version'), 'skip')
        d.add_button(tr('Later'), 'later')
        d.add_button(tr('Install'), 'install', primary=True)
        d.exec()
        if d.clicked == 'skip':
            self.s['update_skip'] = info['tag']
            cfg.save(self.s)
        elif d.clicked == 'install':
            self.install(info)

    def install(self, info):
        if not info.get('sha256') or not info.get('url'):
            # an old release without a verified installer: let the user download it from the site
            QDesktopServices.openUrl(QUrl(info.get('page') or update.PAGE))
            return
        dlg = ProgressDialog(self.win, tr('Downloading Iconic {v}', v=info['version']))
        job = _Download(info)
        out = {}
        job.progress.connect(lambda d, t: (dlg.status.setText('%.1f / %.1f MB' % (d / 1048576, t / 1048576) if t else '%.1f MB' % (d / 1048576)),
                                           dlg.bar.setValue(int(1000 * d / t) if t else 0)))
        job.done.connect(lambda p, e: out.update(path=p, err=e))
        job.finished.connect(dlg.accept)
        job.start()
        dlg.exec()
        job.wait()
        if not out.get('path'):
            ask(self.win, tr('Update not installed'), tr('The download failed or the file did not pass the safety check, so nothing was changed. '
                                                         'Try again later or download Iconic from the site.'))
            return
        try:
            subprocess.Popen([out['path'], '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/RELAUNCH'], close_fds=True)
        except Exception:
            system.log_error('update run')
            ask(self.win, tr('Update not installed'), tr('Windows did not start the installer. Try again later or download Iconic from the site.'))
            return
        self.win.quit_app()
