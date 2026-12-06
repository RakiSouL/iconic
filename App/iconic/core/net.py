# Connection: which adapter is used (cable or Wi-Fi), a line test (ping to the router and to the internet, jitter, loss)
# and a DNS test that can switch Windows to the fastest DNS, with a backup to go back.
# Nothing here can lower the ping to a game server: that depends on distance and on the line. It shows where a problem is.
import os, json, time, random, socket, struct, ctypes, statistics
from ctypes import wintypes as wt
from .system import DATA_DIR, run

BACKUP = os.path.join(DATA_DIR, 'dns_backup.json')
INTERNET = ('1.1.1.1', '8.8.8.8')
DNS = [('Cloudflare', ('1.1.1.1', '1.0.0.1')), ('Google', ('8.8.8.8', '8.8.4.4')), ('Quad9', ('9.9.9.9', '149.112.112.112'))]
TEST_NAMES = ('epicgames.com', 'ea.com', 'steampowered.com', 'discord.com', 'youtube.com', 'twitch.tv', 'microsoft.com', 'riotgames.com')


# ---------------------------------------------------------------- adapter in use
def connection():
    """{'name', 'index', 'kind' ('cable'|'wifi'|'other'), 'gateway', 'dns': [...], 'speed'} of the adapter with the default route."""
    ps = ("$c = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1; "
          "if ($c) { [pscustomobject]@{ name = $c.InterfaceAlias; index = $c.InterfaceIndex; "
          "gateway = $c.IPv4DefaultGateway.NextHop; media = [string]$c.NetAdapter.PhysicalMediaType; "
          "desc = $c.NetAdapter.InterfaceDescription; speed = [string]$c.NetAdapter.LinkSpeed; "
          "dns = @(($c.DNSServer | Where-Object { $_.AddressFamily -eq 2 }).ServerAddresses) } | ConvertTo-Json -Compress }")
    p = run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], timeout=30)
    try:
        d = json.loads(p.stdout.strip() or 'null')
    except ValueError:
        d = None
    if not d:
        return None
    media = (d.get('media') or '') + ' ' + (d.get('desc') or '')
    low = media.lower()
    kind = 'wifi' if ('802.11' in media or 'wireless' in low or 'wi-fi' in low or 'wlan' in low) else (
        'cable' if '802.3' in media or 'ethernet' in low else 'other')
    dns = d.get('dns') or []
    if isinstance(dns, str):
        dns = [dns]
    return {'name': d.get('name', ''), 'index': int(d.get('index') or 0), 'kind': kind, 'gateway': d.get('gateway') or '',
            'dns': [x for x in dns if x], 'speed': d.get('speed') or ''}


# ---------------------------------------------------------------- ping (ICMP, no administrator needed)
class _Reply(ctypes.Structure):
    _fields_ = [('Address', wt.ULONG), ('Status', wt.ULONG), ('RoundTripTime', wt.ULONG), ('DataSize', wt.USHORT),
                ('Reserved', wt.USHORT), ('Data', ctypes.c_void_p), ('Ttl', ctypes.c_ubyte), ('Tos', ctypes.c_ubyte),
                ('Flags', ctypes.c_ubyte), ('OptionsSize', ctypes.c_ubyte), ('OptionsData', ctypes.c_void_p)]


def ping(ip, timeout_ms=1000):
    """Round trip in ms (float) or None if lost."""
    ic = ctypes.windll.iphlpapi
    ic.IcmpCreateFile.restype = wt.HANDLE
    ic.IcmpSendEcho.argtypes = [wt.HANDLE, wt.ULONG, ctypes.c_void_p, wt.WORD, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, wt.DWORD]
    ic.IcmpCloseHandle.argtypes = [wt.HANDLE]
    h = ic.IcmpCreateFile()
    try:
        addr = struct.unpack('<L', socket.inet_aton(ip))[0]
        data = b'iconic-ping-test'
        buf = ctypes.create_string_buffer(ctypes.sizeof(_Reply) + len(data) + 64)
        t0 = time.perf_counter()
        n = ic.IcmpSendEcho(h, addr, data, len(data), None, buf, len(buf), timeout_ms)
        dt = (time.perf_counter() - t0) * 1000
        if not n:
            return None
        r = _Reply.from_buffer_copy(buf.raw[:ctypes.sizeof(_Reply)])
        if r.Status != 0:
            return None
        return float(r.RoundTripTime) if r.RoundTripTime else min(dt, 1.0)
    finally:
        ic.IcmpCloseHandle(h)


def line_stats(ip, count=20, pause=0.05, stop=None):
    """{'avg', 'jitter', 'loss', 'best', 'worst'} in ms and % over count pings, or None if every ping was lost."""
    times, lost = [], 0
    for _ in range(count):
        if stop and stop():
            break
        r = ping(ip)
        if r is None:
            lost += 1
        else:
            times.append(r)
        time.sleep(pause)
    total = len(times) + lost
    if not times:
        return None
    jitter = statistics.mean(abs(a - b) for a, b in zip(times, times[1:])) if len(times) > 1 else 0.0
    return {'avg': statistics.mean(times), 'jitter': jitter, 'loss': 100.0 * lost / max(total, 1),
            'best': min(times), 'worst': max(times)}


def verdict(router, internet, kind):
    """Short advice keys for the UI: what the numbers mean."""
    out = []
    if router and (router['avg'] > 10 or router['jitter'] > 5 or router['loss'] > 0):
        out.append('router_bad_wifi' if kind == 'wifi' else 'router_bad')
    if internet is None:
        out.append('no_internet')
    else:
        if internet['loss'] >= 2:
            out.append('loss')
        if internet['jitter'] > 15:
            out.append('jitter')
        if internet['avg'] > 60:
            out.append('slow')
    if kind == 'wifi' and 'router_bad_wifi' not in out:
        out.append('wifi_tip')
    return out or ['good']


# ---------------------------------------------------------------- DNS test
def _query(server, name, timeout=1.5):
    """Time in ms of one DNS A query sent to server, or None."""
    qid = random.randint(0, 65535)
    pkt = struct.pack('>HHHHHH', qid, 0x0100, 1, 0, 0, 0)
    pkt += b''.join(bytes([len(p)]) + p.encode('ascii') for p in name.split('.')) + b'\x00' + struct.pack('>HH', 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        t0 = time.perf_counter()
        s.sendto(pkt, (server, 53))
        while True:
            data, _ = s.recvfrom(1500)
            if len(data) >= 4 and struct.unpack('>H', data[:2])[0] == qid:
                if data[3] & 0x0F not in (0, 3):
                    return None
                return (time.perf_counter() - t0) * 1000
    except (socket.timeout, OSError):
        return None
    finally:
        s.close()


def dns_time(server, rounds=2):
    """Median ms of the test names on one server; None if it does not answer."""
    times = []
    for _ in range(rounds):
        for n in TEST_NAMES:
            t = _query(server, n)
            if t is not None:
                times.append(t)
    if len(times) < len(TEST_NAMES):
        return None
    return statistics.median(times)


def dns_candidates(current):
    """[(label, (servers...))]: the DNS in use now, then the public ones not already in use."""
    out = []
    if current:
        out.append(('current', tuple(current[:2])))
    for name, servers in DNS:
        if not current or servers[0] not in current:
            out.append((name, servers))
    return out


# ---------------------------------------------------------------- change DNS (IPv4 of the adapter in use), with backup
def _netsh(*args):
    p = run(['netsh', 'interface', 'ipv4'] + list(args), timeout=30)
    if p.returncode != 0:
        raise RuntimeError((p.stdout or p.stderr or 'netsh %d' % p.returncode).strip()[:200])


def _static_dns(index):
    """DNS written by hand on the adapter (registry NameServer), [] if they come from the router (DHCP)."""
    ps = ("$g = (Get-NetAdapter -InterfaceIndex %d).InterfaceGuid; "
          "(Get-ItemProperty ('HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces\\' + $g)).NameServer" % int(index))
    p = run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], timeout=30)
    return [x for x in p.stdout.replace(',', ' ').split() if x.count('.') == 3]


def backup_info():
    try:
        with open(BACKUP, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def set_dns(conn, servers):
    if not backup_info():
        with open(BACKUP, 'w', encoding='utf-8') as f:
            json.dump({'index': conn['index'], 'name': conn['name'], 'static': _static_dns(conn['index'])}, f)
    idx = str(conn['index'])
    _netsh('set', 'dnsservers', 'name=' + idx, 'source=static', 'address=' + servers[0], 'register=primary', 'validate=no')
    for i, s in enumerate(servers[1:], 2):
        _netsh('add', 'dnsservers', 'name=' + idx, 'address=' + s, 'index=%d' % i, 'validate=no')
    run(['ipconfig', '/flushdns'], timeout=30)


def restore_dns():
    """Puts back the DNS saved before the first change. Returns False if Iconic never changed them."""
    b = backup_info()
    if not b:
        return False
    idx = str(b['index'])
    if b.get('static'):
        _netsh('set', 'dnsservers', 'name=' + idx, 'source=static', 'address=' + b['static'][0], 'register=primary', 'validate=no')
        for i, s in enumerate(b['static'][1:], 2):
            _netsh('add', 'dnsservers', 'name=' + idx, 'address=' + s, 'index=%d' % i, 'validate=no')
    else:
        _netsh('set', 'dnsservers', 'name=' + idx, 'source=dhcp')
    run(['ipconfig', '/flushdns'], timeout=30)
    os.remove(BACKUP)
    return True
