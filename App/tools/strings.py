# Developer tool: lists every text of the interface and checks the translation files.
#
#   py tools\strings.py              report: missing / unused / broken {placeholders} for each language
#   py tools\strings.py --list       print every English text (one per line, as Python literals)
#
# Texts come from tr('...') calls in the code and from data files (tweaks.json, games.json) and tables
# (page names, presets, theme names...) that are translated with tr(variable).
import os, sys, ast, json, re, string

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)


def from_code():
    found = []
    for root, _, files in os.walk(os.path.join(APP, 'iconic')):
        for n in files:
            if not n.endswith('.py') or root.endswith('lang'):
                continue
            tree = ast.parse(open(os.path.join(root, n), encoding='utf-8').read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, 'id', None) == 'tr' and node.args:
                    a = node.args[0]
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        found.append(a.value)
                    elif isinstance(a, ast.Call) and isinstance(getattr(a.func, 'value', None), ast.Dict):
                        # tr({'left': 'Left', ...}.get(key, 'Left'))
                        found += [v.value for v in a.func.value.values if isinstance(v, ast.Constant)]
    return found


def from_data():
    out = []
    with open(os.path.join(APP, 'assets', 'tweaks.json'), encoding='utf-8') as f:
        for t in json.load(f)['tweaks']:
            out += [t['name'], t['desc']]
    with open(os.path.join(APP, 'assets', 'games.json'), encoding='utf-8') as f:
        for g in json.load(f)['games']:
            if g.get('note'):
                out.append(g['note'])
            for c in g['controls']:
                out.append(c['label'])
                out += [o for o in c.get('options', []) if re.search('[A-Za-z]{2}', o)]
    from iconic.core import tweaks, crosshair, color, inputs, disk
    out += list(tweaks.CATEGORIES)
    out += [n for n, _ in crosshair.PRESETS]
    out += list(color.PRESET_NAMES.values())
    out += ['[key] ' + w for w in inputs.WORDS]
    out += [h for h in disk.HINTS.values() if h]
    from iconic.ui import theme
    out += [t['name'] for t in theme.THEMES.values()]
    from iconic.ui import window
    out += [name for _, name, _ in window.PAGES]
    from iconic.ui.pages import games, clicker, macros, settings
    for name, desc in list(games.PRESET_INFO.values()) + list(games.BOOST_INFO.values()):
        out += [name, desc]
    out += [n for n, _ in clicker.SPEEDS]
    out += [t for _, t in macros.ADD] + list(macros.TITLES.values())
    out += [n for n, _ in settings.SettingsPage.TABS]
    return out


def all_strings():
    seen, out = set(), []
    for s in from_code() + from_data():
        if s and s not in seen and re.search('[A-Za-z]{2}', s):
            seen.add(s)
            out.append(s)
    return out


def fields(s):
    return sorted(f for _, f, _, _ in string.Formatter().parse(s) if f)


def report():
    keys = all_strings()
    print('%d texts' % len(keys))
    from iconic.lang import LANGUAGES
    import importlib
    bad = 0
    for code, name in LANGUAGES:
        if code == 'en':
            continue
        try:
            T = importlib.import_module('iconic.lang.' + code).T
        except Exception as e:
            print('%s: cannot load (%s)' % (code, e))
            bad += 1
            continue
        missing = [k for k in keys if k not in T]
        unused = [k for k in T if k not in keys]
        broken = [k for k in keys if k in T and fields(k) != fields(T[k])]
        print('%s (%s): %d translated, %d missing, %d unused, %d broken placeholders'
              % (code, name, len(keys) - len(missing), len(missing), len(unused), len(broken)))
        for k in missing[:40]:
            print('   missing: %r' % k)
        for k in broken[:20]:
            print('   broken:  %r -> %r' % (k, T[k]))
        for k in unused[:20]:
            print('   unused:  %r' % k)
        bad += len(missing) + len(broken)
    return bad


if __name__ == '__main__':
    if '--list' in sys.argv:
        for s in all_strings():
            print(repr(s))
    else:
        sys.exit(1 if report() else 0)
