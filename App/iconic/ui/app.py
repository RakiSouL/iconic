# Starts the application: settings, language, theme, main window.
import sys, ctypes, traceback
from PySide6.QtCore import QLocale
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication
from .. import APP_NAME
from .. import lang
from ..core import settings as cfgmod, system


def _excepthook(kind, value, tb):
    try:
        system.write_log('unexpected error:\n' + ''.join(traceback.format_exception(kind, value, tb)))
    except Exception:
        pass
    sys.__excepthook__(kind, value, tb)


def _instance_name():
    import os
    return 'Iconic-' + ''.join(c for c in os.environ.get('USERNAME', '') if c.isalnum())


def _already_running(name, msg=b'show'):
    """If Iconic is already open (maybe hidden near the clock), sends it msg (show or quit) and returns True."""
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(400):
        return False
    sock.write(msg)
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


def _quit_running(name):
    """--quit (used by the uninstaller): closes the open Iconic properly, so the screen colors go back first."""
    import time
    if _already_running(name, b'quit'):
        for _ in range(50):
            time.sleep(0.1)
            probe = QLocalSocket()
            probe.connectToServer(name)
            if not probe.waitForConnected(100):
                break
            probe.abort()
    return 0


def _serve(win, name):
    QLocalServer.removeServer(name)
    win.server = QLocalServer(win)

    def incoming():
        c = win.server.nextPendingConnection() if win.server else None
        if c is None:
            return

        def read():
            if b'quit' in bytes(c.readAll()):
                win.quit_app()
            else:
                win.bring_up()
        c.readyRead.connect(read)
        c.disconnected.connect(c.deleteLater)
    win.server.newConnection.connect(incoming)
    win.server.listen(name)


def run():
    sys.excepthook = _excepthook
    try:   # own taskbar group and icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Iconic.App')
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    background = '--background' in sys.argv
    name = _instance_name()
    if '--quit' in sys.argv:
        return _quit_running(name)
    if _already_running(name):
        return 0
    s = cfgmod.load()
    code = lang.set_language(s.get('lang', lang.DEFAULT))
    QLocale.setDefault(QLocale(lang.LOCALES.get(code, 'en_US')))    # number boxes use the decimal sign of the language
    from . import theme
    theme.apply_app(s)
    from .window import MainWindow     # after the language: pages translate their texts when they are built
    win = MainWindow(s)
    _serve(win, name)
    if not background or win.tray is None:
        win.show()
    cfgmod.save(s)
    win.after_start()
    return app.exec()
