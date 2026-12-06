# Start with Windows: a Task Scheduler task that opens Iconic in the background (icon near the clock) at logon.
# A task and not the Run registry key, because Iconic runs as administrator: the task starts it without the UAC prompt.
import os, sys, subprocess, tempfile
from xml.sax.saxutils import escape

FOLDER = '\\Iconic\\'
NO_WINDOW = 0x08000000


def _user():
    dom, user = os.environ.get('USERDOMAIN', ''), os.environ.get('USERNAME', '')
    return (dom + '\\' + user) if dom else user


def task_name():
    user = ''.join(c for c in os.environ.get('USERNAME', 'user') if c.isalnum() or c in ' -_.') or 'user'
    return FOLDER + 'Start ' + user


def command():
    """(program, arguments) that start Iconic in the background; None when running from source."""
    if not getattr(sys, 'frozen', False):
        return None
    return sys.executable, '--background'


def _schtasks(*args):
    try:
        r = subprocess.run(['schtasks', *args], capture_output=True, encoding='oem', errors='replace', creationflags=NO_WINDOW, timeout=20)
        return r.returncode == 0, r.stdout
    except Exception:
        return False, ''


def is_enabled():
    ok, out = _schtasks('/Query', '/TN', task_name(), '/XML')
    cmd = command()
    if not ok:
        return False
    return cmd is None or escape(cmd[0]).lower() in out.lower()


def _xml(exe, args):
    return '''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Opens Iconic in the background when you sign in. Turn it off in Iconic, Settings.</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{user}</UserId><Delay>PT10S</Delay></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{user}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <StartWhenAvailable>false</StartWhenAvailable>
    <AllowHardTerminate>true</AllowHardTerminate>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>"{exe}"</Command><Arguments>{args}</Arguments>
    <WorkingDirectory>{cwd}</WorkingDirectory></Exec></Actions>
</Task>
'''.format(user=escape(_user()), exe=escape(exe), args=escape(args), cwd=escape(os.path.dirname(exe)))


def enable():
    cmd = command()
    if cmd is None:
        return False
    path = os.path.join(tempfile.gettempdir(), 'iconic-task.xml')
    try:
        with open(path, 'w', encoding='utf-16') as f:
            f.write(_xml(*cmd))
        ok, _ = _schtasks('/Create', '/TN', task_name(), '/XML', path, '/F')
    except Exception:
        ok = False
    finally:
        try:
            os.remove(path)
        except Exception:
            pass
    return ok


def disable():
    if not _schtasks('/Query', '/TN', task_name())[0]:
        return True
    return _schtasks('/Delete', '/TN', task_name(), '/F')[0]


def sync(on):
    """Makes the task match the setting (also after Iconic was moved or updated). Returns True when it matches."""
    if command() is None:
        return False
    if on:
        return is_enabled() or enable()
    return disable()
