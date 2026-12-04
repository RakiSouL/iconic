# Starts the application: settings, language, theme, main window.
import sys, ctypes, traceback
from PySide6.QtCore import QLocale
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


def run():
    sys.excepthook = _excepthook
    try:   # own taskbar group and icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Iconic.App')
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    s = cfgmod.load()
    code = lang.set_language(s.get('lang', lang.DEFAULT))
    QLocale.setDefault(QLocale(lang.LOCALES.get(code, 'en_US')))    # number boxes use the decimal sign of the language
    from . import theme
    theme.apply_app(s)
    from .window import MainWindow     # after the language: pages translate their texts when they are built
    win = MainWindow(s)
    win.show()
    cfgmod.save(s)
    return app.exec()
