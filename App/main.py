# Starts Iconic. It reopens itself as administrator, because tweaks and game boosts change system settings.
import sys, os, ctypes


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate():
    exe = sys.executable
    if getattr(sys, 'frozen', False):
        params = ''
    else:
        pw = exe.replace('python.exe', 'pythonw.exe')
        exe = pw if os.path.exists(pw) else exe
        params = '"%s"' % os.path.abspath(sys.argv[0])
    extra = ' '.join('"%s"' % a for a in sys.argv[1:])
    params = (params + ' ' + extra).strip()
    ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, None, 1)


if __name__ == '__main__':
    if sys.platform != 'win32':
        print('Iconic works only on Windows.')
        sys.exit(1)
    if not is_admin() and '--no-admin' not in sys.argv:
        elevate()
        sys.exit(0)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from iconic.ui.app import run
    sys.exit(run())
