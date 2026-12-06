# Windows tweaks: catalog (assets/tweaks.json), one-off actions, apply and undo with a backup of the original values.
import os, re, json, shutil, subprocess
from dataclasses import dataclass, field
from typing import List, Optional
from .. import asset
from ..lang import tr
from . import system as sysx
from .system import DATA_DIR, run, write_log, reg_get, reg_set, reg_del_value, key_exists, reg_type

BACKUP_FILE = os.path.join(DATA_DIR, 'backup.json')
CATEGORIES = ['System', 'Privacy', 'Gaming', 'Network', 'Interface', 'Advanced', 'Maintenance']


@dataclass
class Tweak:
    id: str
    cat: str
    name: str
    desc: str
    risk: str = 'low'
    rec: bool = False
    reboot: bool = False
    changes: List[dict] = field(default_factory=list)
    action: Optional[str] = None


def load_catalog():
    with open(asset('tweaks.json'), 'r', encoding='utf-8') as f:
        data = json.load(f)
    out = []
    for t in data['tweaks']:
        t = dict(t, name=tr(t['name']), desc=tr(t['desc']))
        out.append(Tweak(**t))
    return out


# ---------------------------------------------------------------- one-off actions
GUID_RX = re.compile(r'([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})')
CLASSIC = r'HKCU\Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}'


def _ultimate_on():
    existing = None
    for line in run(['powercfg', '/list']).stdout.splitlines():
        if 'Iconic Ultimate' in line:
            m = GUID_RX.search(line)
            if m:
                existing = m.group(1)
    cur = run(['powercfg', '/getactivescheme']).stdout
    m = GUID_RX.search(cur)
    if m and 'Iconic Ultimate' not in cur:
        with open(os.path.join(DATA_DIR, 'prevplan.txt'), 'w') as f:
            f.write(m.group(1))
    if not existing:
        o = run(['powercfg', '-duplicatescheme', 'e9a42b02-d5df-448d-aa00-03f14749eb61']).stdout
        m = GUID_RX.search(o)
        if not m:
            raise RuntimeError(tr('The Ultimate Performance plan is not available on this PC'))
        existing = m.group(1)
        run(['powercfg', '-changename', existing, 'Iconic Ultimate Performance'])
    run(['powercfg', '-setactive', existing], check=True)


def _ultimate_off():
    pf = os.path.join(DATA_DIR, 'prevplan.txt')
    prev = '381b4222-f694-41f0-9685-ff5bb260df2e'
    if os.path.exists(pf):
        prev = open(pf).read().strip() or prev
    run(['powercfg', '-setactive', prev])
    for line in run(['powercfg', '/list']).stdout.splitlines():
        if 'Iconic Ultimate' in line:
            m = GUID_RX.search(line)
            if m:
                run(['powercfg', '-delete', m.group(1)])


def _classic_on():
    import winreg
    hive, sub = sysx._split(CLASSIC + r'\InprocServer32')
    with winreg.CreateKeyEx(hive, sub, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, '', 0, winreg.REG_SZ, '')


def _classic_off():
    run(['reg', 'delete', CLASSIC, '/f'])


def _clean_dir(path):
    if not path or not os.path.isdir(path):
        return
    for e in os.scandir(path):
        try:
            if e.is_dir(follow_symlinks=False):
                shutil.rmtree(e.path, ignore_errors=True)
            else:
                os.remove(e.path)
        except OSError:
            pass


def _temp_clean():
    _clean_dir(os.environ.get('TEMP', ''))
    _clean_dir(os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Temp'))


def restore_point():
    p = run(['powershell', '-NoProfile', '-Command',
             "Checkpoint-Computer -Description 'Iconic' -RestorePointType MODIFY_SETTINGS -ErrorAction Stop"])
    if p.returncode != 0:
        raise RuntimeError(tr('Restore point not created (System Protection is off or one was already made in the last 24 hours)'))


ACTIONS = {
    'hibernate': (lambda: run(['powercfg', '/hibernate', 'off'], check=True), lambda: run(['powercfg', '/hibernate', 'on'])),
    'ultimate': (_ultimate_on, _ultimate_off),
    'classicmenu': (_classic_on, _classic_off),
    'reserved': (lambda: run(['dism', '/Online', '/Set-ReservedStorageState', '/State:Disabled'], check=True),
                 lambda: run(['dism', '/Online', '/Set-ReservedStorageState', '/State:Enabled'])),
    'restorepoint': (restore_point, None),
    'diskcleanup': (lambda: subprocess.Popen(['cleanmgr', '/d', os.environ.get('SystemDrive', 'C:').rstrip(':')]), None),
    'temp': (_temp_clean, None),
}


def one_off(t):
    return bool(t.action) and ACTIONS[t.action][1] is None


# ---------------------------------------------------------------- backup, apply, undo
def load_backup():
    try:
        with open(BACKUP_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_backup(b):
    with open(BACKUP_FILE, 'w', encoding='utf-8') as f:
        json.dump(b, f, indent=2)


def _skip(c):
    return c.get('opt') and not key_exists(c['path'])


def state(t, backup=None):
    """'on', 'off' or 'action' (one-off action that cannot be undone)."""
    if t.action:
        if ACTIONS[t.action][1] is None:
            return 'action'
        return 'on' if t.id in (backup if backup is not None else load_backup()) else 'off'
    n = ok = 0
    for c in t.changes:
        if _skip(c):
            continue
        n += 1
        ex, val, _ = reg_get(c['path'], c['name'])
        if ex and str(val) == str(c['value']):
            ok += 1
    return 'on' if n and ok == n else 'off'


def apply(t, log):
    try:
        if t.action:
            ACTIONS[t.action][0]()
            if ACTIONS[t.action][1] is not None:
                b = load_backup()
                b.setdefault(t.id, [])
                save_backup(b)
        else:
            entries = []
            for c in t.changes:
                if _skip(c):
                    continue
                ex, val, typ = reg_get(c['path'], c['name'])
                entries.append({'path': c['path'], 'name': c['name'], 'existed': ex, 'value': val,
                                'type': typ if ex else reg_type(c.get('type', 'DWord'))})
            b = load_backup()
            if t.id not in b:
                b[t.id] = entries
                save_backup(b)
            for c in t.changes:
                if not _skip(c):
                    reg_set(c['path'], c['name'], c['value'], reg_type(c.get('type', 'DWord')))
        log(tr('{name}: applied', name=t.name))
        write_log('applied: %s' % t.id)
        return True
    except Exception as e:
        log('%s: %s' % (t.name, e))
        write_log('error %s: %s' % (t.id, e))
        return False


def revert_entries(tid):
    b = load_backup()
    for e in b.get(tid, []):
        if e['existed']:
            reg_set(e['path'], e['name'], e['value'], e['type'])
        else:
            reg_del_value(e['path'], e['name'])
    b.pop(tid, None)
    save_backup(b)


def revert(t, log):
    try:
        if t.action:
            undo = ACTIONS[t.action][1]
            if undo is None:
                log(tr('{name}: this action cannot be undone', name=t.name))
                return False
            undo()
            b = load_backup()
            b.pop(t.id, None)
            save_backup(b)
        else:
            revert_entries(t.id)
        log(tr('{name}: restored', name=t.name))
        write_log('restored: %s' % t.id)
        return True
    except Exception as e:
        log('%s: %s' % (t.name, e))
        write_log('error restoring %s: %s' % (t.id, e))
        return False


def restore_all(tweaks, log):
    """Undoes every tweak applied by Iconic, including the per-game Windows boosts. Returns (done, failed)."""
    n = bad = 0
    b = load_backup()
    known = {t.id for t in tweaks}
    for t in tweaks:
        if t.id in b and not one_off(t):
            if revert(t, log):
                n += 1
            else:
                bad += 1
    for tid in list(b):
        if tid not in known:
            try:
                revert_entries(tid)
                n += 1
            except Exception as e:
                log('%s: %s' % (tid, e))
                bad += 1
    return n, bad
