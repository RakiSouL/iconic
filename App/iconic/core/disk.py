# Disk analysis and cleanup (no interface).
import os, time, heapq, shutil, glob, stat, ctypes
from collections import defaultdict
from ..lang import tr, number

REPARSE = 0x400
MIN_KEEP = 8 * 1024 * 1024
MIN_FILE = 16 * 1024 * 1024


def fmt(n):
    n = float(n)
    for u in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or u == 'TB':
            return ('%.0f %s' % (n, u)) if u == 'B' else '%s %s' % (number(n, 1), u)
        n /= 1024.0


class Node:
    __slots__ = ('name', 'path', 'size', 'children', 'files', 'nfiles')

    def __init__(self, name, path):
        self.name, self.path, self.size, self.nfiles = name, path, 0, 0
        self.children, self.files = [], []


class Scanner:
    TOP = 300

    def __init__(self, root):
        self.root = root
        self.cancel = False
        self.done = False
        self.nfiles = 0
        self.nbytes = 0
        self.errors = 0
        self.current = root
        self.top = []
        self.ext = defaultdict(int)
        self.tree = None
        self.seconds = 0.0

    def run(self):
        t0 = time.time()
        name = os.path.basename(self.root.rstrip('\\/')) or self.root
        try:
            self.tree = self._scan(self.root, name)
        except RecursionError:
            self.errors += 1
        self.seconds = time.time() - t0
        self.done = True

    def _push(self, size, path):
        if len(self.top) < self.TOP:
            heapq.heappush(self.top, (size, path))
        elif size > self.top[0][0]:
            heapq.heappushpop(self.top, (size, path))

    def _scan(self, path, name):
        node = Node(name, path)
        self.current = path
        subdirs = []
        fsize = 0
        try:
            with os.scandir(path) as it:
                for e in it:
                    if self.cancel:
                        break
                    try:
                        st = e.stat(follow_symlinks=False)
                        if getattr(st, 'st_file_attributes', 0) & REPARSE:
                            continue
                        if e.is_dir(follow_symlinks=False):
                            subdirs.append((e.name, e.path))
                        else:
                            sz = st.st_size
                            fsize += sz
                            node.nfiles += 1
                            self.nfiles += 1
                            self.nbytes += sz
                            self.ext[os.path.splitext(e.name)[1].lower() or tr('(no extension)')] += sz
                            self._push(sz, e.path)
                            if sz >= MIN_FILE:
                                node.files.append((e.name, sz, e.path))
                    except OSError:
                        self.errors += 1
        except OSError:
            self.errors += 1
        total = fsize
        for n, p in subdirs:
            if self.cancel:
                break
            ch = self._scan(p, n)
            total += ch.size
            node.nfiles += ch.nfiles
            if ch.size >= MIN_KEEP:
                node.children.append(ch)
        node.size = total
        node.children.sort(key=lambda c: -c.size)
        node.files.sort(key=lambda f: -f[1])
        del node.files[30:]
        return node

    def top_files(self):
        return sorted(self.top, reverse=True)

    def top_ext(self, n=25):
        return sorted(self.ext.items(), key=lambda kv: -kv[1])[:n]


def drives():
    out = []
    if os.name == 'nt':
        try:
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            for i in range(26):
                if (mask >> i) & 1:
                    d = chr(65 + i) + ':\\'
                    if ctypes.windll.kernel32.GetDriveTypeW(d) == 3:
                        out.append(d)
        except Exception:
            pass
    return out or [os.path.abspath(os.sep)]


def usage(path):
    try:
        u = shutil.disk_usage(path)
        return u.total, u.used, u.free
    except OSError:
        return 0, 0, 0


HINTS = {
    'hiberfil.sys': 'Hibernation file: you can turn it off in Tweaks (Hibernation off).',
    'pagefile.sys': 'Page file: Windows needs it, leave it.',
    'swapfile.sys': 'System file for apps: leave it.',
    'memory.dmp': 'Crash dump: the Cleaner removes it.',
}


def hint_for(path):
    h = HINTS.get(os.path.basename(path).lower(), '')
    return tr(h) if h else ''


# ---------- pulizia ----------
def _e(name):
    return os.environ.get(name, '')


def categories():
    L, A, P, W = _e('LOCALAPPDATA'), _e('APPDATA'), _e('PROGRAMDATA'), _e('WINDIR') or 'C:\\Windows'
    j = os.path.join
    browsers = []
    for base in (j(L, 'Google', 'Chrome', 'User Data'), j(L, 'Microsoft', 'Edge', 'User Data'),
                 j(L, 'BraveSoftware', 'Brave-Browser', 'User Data')):
        for sub in ('Cache', 'Code Cache', 'GPUCache'):
            browsers.append(j(base, '*', sub))
    browsers.append(j(L, 'Mozilla', 'Firefox', 'Profiles', '*', 'cache2'))
    return [
        dict(id='temp_user', name=tr('User temporary files'), rec=True, paths=[_e('TEMP')],
             desc=tr('Leftovers of installers and programs. Windows recreates them when needed.')),
        dict(id='temp_win', name=tr('Windows temporary files'), rec=True, paths=[j(W, 'Temp')],
             desc=tr('The system Temp folder.')),
        dict(id='browser', name=tr('Browser cache'), rec=True, paths=browsers,
             desc=tr('Chrome, Edge, Brave and Firefox. Passwords and cookies are kept. Close the browsers first.')),
        dict(id='discord', name=tr('Discord and Steam cache'), rec=True,
             paths=[j(A, 'discord', 'Cache'), j(A, 'discord', 'Code Cache'), j(A, 'discord', 'GPUCache'), j(L, 'Steam', 'htmlcache')],
             desc=tr('Images and data downloaded by the apps. They fill up again with use.')),
        dict(id='wu', name=tr('Downloaded Windows updates'), rec=True, paths=[j(W, 'SoftwareDistribution', 'Download')],
             desc=tr('Update packages already installed, or downloaded again when needed.')),
        dict(id='dumps', name=tr('Error reports and dumps'), rec=True,
             paths=[j(L, 'CrashDumps'), j(P, 'Microsoft', 'Windows', 'WER', 'ReportArchive'), j(P, 'Microsoft', 'Windows', 'WER', 'ReportQueue'),
                    j(W, 'Minidump'), j(W, 'MEMORY.DMP')],
             desc=tr('Files left by crashes of programs and of Windows.')),
        dict(id='thumbs', name=tr('Thumbnail cache'), rec=False,
             paths=[j(L, 'Microsoft', 'Windows', 'Explorer', 'thumbcache_*.db'), j(L, 'Microsoft', 'Windows', 'Explorer', 'iconcache_*.db')],
             desc=tr('Previews of pictures and videos. File Explorer rebuilds them, but it can take a while.')),
        dict(id='shader', name=tr('Graphics card shader cache'), rec=False,
             paths=[j(L, 'NVIDIA', 'DXCache'), j(L, 'NVIDIA', 'GLCache'), j(L, 'D3DSCache'), j(L, 'AMD', 'DxCache'), j(L, 'AMD', 'GLCache'),
                    j(P, 'NVIDIA Corporation', 'NV_Cache')],
             desc=tr('Games rebuild it on the next start, which can stutter a little the first time. Useful if it is huge or causes problems.')),
        dict(id='recycle', name=tr('Recycle Bin'), rec=False, special='recycle', paths=[],
             desc=tr('Empties the Recycle Bin of every drive. Files cannot be recovered.')),
    ]


def path_size(path):
    if os.path.isfile(path):
        try:
            return os.path.getsize(path), 1
        except OSError:
            return 0, 0
    total = files = 0
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                        if getattr(st, 'st_file_attributes', 0) & REPARSE:
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += st.st_size
                            files += 1
                    except OSError:
                        pass
        except OSError:
            pass
    return total, files


class _RBInfo(ctypes.Structure):
    _fields_ = [('cbSize', ctypes.c_uint32), ('i64Size', ctypes.c_int64), ('i64NumItems', ctypes.c_int64)]


def recycle_size():
    if os.name != 'nt':
        return 0
    try:
        info = _RBInfo()
        info.cbSize = ctypes.sizeof(_RBInfo)
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) == 0:
            return int(info.i64Size)
    except Exception:
        pass
    return 0


def scan_category(cat):
    if cat.get('special') == 'recycle':
        cat['matched'] = []
        return recycle_size()
    matched = []
    for pat in cat['paths']:
        if pat:
            matched += glob.glob(pat)
    cat['matched'] = matched
    return sum(path_size(m)[0] for m in matched)


def _safe(p):
    p = os.path.normpath(p)
    parts = [x for x in p.split(os.sep) if x]
    if len(parts) < 2:
        return False
    low = p.lower()
    bad = set()
    for k in ('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'PROGRAMDATA', 'WINDIR', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'SYSTEMROOT'):
        v = os.environ.get(k)
        if v:
            bad.add(os.path.normpath(v).lower())
    sd = os.environ.get('SYSTEMDRIVE')
    if sd:
        for x in ('users', 'windows', 'program files', 'program files (x86)'):
            bad.add(os.path.normpath(os.path.join(sd + os.sep, x)).lower())
    return low not in bad


def _remove(path, st):
    try:
        os.remove(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE)
        os.remove(path)


def _wipe(path, stats):
    try:
        entries = list(os.scandir(path))
    except OSError:
        stats['failed'] += 1
        return
    for e in entries:
        try:
            st = e.stat(follow_symlinks=False)
            if getattr(st, 'st_file_attributes', 0) & REPARSE:
                continue
            if e.is_dir(follow_symlinks=False):
                _wipe(e.path, stats)
                try:
                    os.rmdir(e.path)
                except OSError:
                    pass
            else:
                _remove(e.path, st)
                stats['freed'] += st.st_size
        except OSError:
            stats['failed'] += 1


def clean_category(cat):
    stats = {'freed': 0, 'failed': 0}
    if cat.get('special') == 'recycle':
        before = recycle_size()
        try:
            if ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7) in (0, 1):
                stats['freed'] = before
        except Exception:
            stats['failed'] += 1
        return stats['freed'], stats['failed']
    for m in cat.get('matched', []):
        if not _safe(m):
            continue
        if os.path.isfile(m):
            try:
                sz = os.path.getsize(m)
                _remove(m, None)
                stats['freed'] += sz
            except OSError:
                stats['failed'] += 1
        else:
            _wipe(m, stats)
    return stats['freed'], stats['failed']
