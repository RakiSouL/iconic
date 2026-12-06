# Updates: asks GitHub for the latest release of Iconic, downloads the installer and checks it before running it.
# The only internet connection Iconic makes. Nothing about the user or the PC is sent.
import os, re, json, hashlib, tempfile, urllib.request
from .. import VERSION

REPO = 'RakiSouL/iconic'
API = 'https://api.github.com/repos/%s/releases/latest' % REPO
PAGE = 'https://github.com/%s/releases/latest' % REPO
SETUP_ASSET = 'Iconic-Setup.exe'
ALLOWED_HOSTS = ('https://github.com/', 'https://objects.githubusercontent.com/', 'https://release-assets.githubusercontent.com/')


def parse(v):
    """'v1.10' -> (1, 10). Unknown parts count as 0."""
    return tuple(int(x) for x in re.findall(r'\d+', str(v))[:4]) or (0,)


def newer(remote, local=VERSION):
    a, b = parse(remote), parse(local)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={'User-Agent': 'Iconic/' + VERSION, 'Accept': 'application/vnd.github+json'})
    return urllib.request.urlopen(req, timeout=timeout)


def latest():
    """{'version', 'tag', 'url', 'sha256', 'size', 'page'} of the latest release, or raises on network errors."""
    with _get(API) as r:
        data = json.loads(r.read().decode('utf-8'))
    tag = data.get('tag_name', '')
    info = {'tag': tag, 'version': tag.lstrip('vV'), 'url': '', 'sha256': '', 'size': 0, 'page': data.get('html_url') or PAGE}
    for a in data.get('assets', []):
        if a.get('name') == SETUP_ASSET:
            digest = a.get('digest') or ''
            info.update(url=a.get('browser_download_url', ''), size=int(a.get('size') or 0),
                        sha256=digest[7:].lower() if digest.startswith('sha256:') else '')
    return info


def download(info, progress=None):
    """Downloads the installer into %TEMP% and checks size and SHA-256. Returns its path or raises ValueError."""
    url = info.get('url', '')
    if not url.startswith(ALLOWED_HOSTS) or not re.fullmatch(r'[0-9a-f]{64}', info.get('sha256', '')):
        raise ValueError('no verified installer in the release')
    folder = os.path.join(tempfile.gettempdir(), 'Iconic-update')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'Iconic-%s-Setup.exe' % re.sub(r'[^0-9A-Za-z.]', '', info.get('version', 'new')))
    h, done, total = hashlib.sha256(), 0, info.get('size') or 0
    with _get(url, 60) as r, open(path, 'wb') as f:
        if not r.geturl().startswith(ALLOWED_HOSTS):
            raise ValueError('unexpected download address')
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if h.hexdigest() != info['sha256'] or (total and done != total):
        try:
            os.remove(path)
        except Exception:
            pass
        raise ValueError('the downloaded file is damaged or not the original')
    return path
