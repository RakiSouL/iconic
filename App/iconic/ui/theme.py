# Themes, colors, fonts and the application style sheet.
# P is the live palette (colors of the current theme); widgets that paint by hand read it at paint time.
import os, colorsys
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QFontDatabase, QIcon, QPixmap, QPalette, QGuiApplication
from PySide6.QtWidgets import QApplication
from ..core import system
from ..lang import tr

P = {}
META = {'mode': 'dark', 'grad': False, 'name': ''}
STATE = {'anim': True, 'max': False, 'auto_light': None, 'icon_font': None}


# ---------------------------------------------------------------- color helpers
def _hex(q):
    return q.name().upper()


def mix(a, b, t):
    ca, cb = QColor(a), QColor(b)
    return _hex(QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                       round(ca.blue() + (cb.blue() - ca.blue()) * t)))


def rgba(c, a):
    q = QColor(c)
    return 'rgba(%d,%d,%d,%.2f)' % (q.red(), q.green(), q.blue(), a)


def lum(c):
    q = QColor(c)

    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(q.red()) + 0.7152 * ch(q.green()) + 0.0722 * ch(q.blue())


def on_color(c):
    return '#0E0F12' if lum(c) > 0.4 else '#FFFFFF'


def shift(c, deg):
    q = QColor(c)
    h, l, s = colorsys.rgb_to_hls(q.redF(), q.greenF(), q.blueF())
    r, g, b = colorsys.hls_to_rgb((h + deg / 360.0) % 1.0, l, s)
    return _hex(QColor.fromRgbF(r, g, b))


def _fit(c, dark):
    L = lum(c)
    if dark and L < 0.10:
        return mix(c, '#FFFFFF', 0.35)
    if not dark and L > 0.55:
        return mix(c, '#000000', 0.35)
    return c


# ---------------------------------------------------------------- themes
def _theme(name, mode, bg, side, card, border, text, muted, accent, accent2=None, grad=False, side_top=None, card_top=None,
           btn=None, btn_hover=None, sw_off=None, scroll=None, green=None, orange=None, red=None, knob='#FFFFFF'):
    dark = mode == 'dark'
    st = ('#3FB950', '#D29922', '#F85149') if dark else ('#1A7F37', '#9A6700', '#CF222E')
    return dict(name=name, mode=mode, grad=grad, bg=bg, side=side, side_top=side_top or side, card=card, card_top=card_top or card,
                border=border, text=text, muted=muted, accent=accent, accent2=accent2 or shift(accent, 35),
                btn=btn or mix(card, text, 0.07), btn_hover=btn_hover or mix(card, text, 0.12),
                sw_off=sw_off or mix(card, text, 0.18 if dark else 0.22), scroll=scroll or mix(card, text, 0.2 if dark else 0.25),
                green=green or st[0], orange=orange or st[1], red=red or st[2], knob=knob)


THEMES = {
    # Dark and Light use the colors of the logo (orange to red-pink): they are the default look of Iconic
    'dark': _theme('Dark', 'dark', '#101216', '#14171C', '#171A20', '#252A33', '#E7E9EE', '#8A92A0', '#F05A1F', '#FF2E63',
                   btn='#1D2128', btn_hover='#262B34', sw_off='#343A45', scroll='#3A404B'),
    'light': _theme('Light', 'light', '#F5F6F8', '#EEF0F3', '#FFFFFF', '#DCE0E6', '#1B1F24', '#656D76', '#C9460F', '#E0245E',
                    btn='#EEF0F3', btn_hover='#E3E6EB', sw_off='#C5CBD3', scroll='#C0C6CE'),
    'violet': _theme('Violet night', 'dark', '#0D0B16', '#100E1C', '#16132A', '#282244', '#F2F0FA', '#8D88A8', '#8B6CFF', '#FF5C93',
                     grad=True, side_top='#171229', card_top='#1D1936', btn='#211C38', btn_hover='#2D2650', sw_off='#332D52',
                     scroll='#3A3360', green='#3DDC97', orange='#FFB547', red='#FF5C7A'),
    'lavender': _theme('Lavender', 'light', '#F4F2FA', '#ECE8F7', '#FFFFFF', '#E1DCF0', '#1B1730', '#776F94', '#6B4BFF', '#FF4F86',
                       grad=True, side_top='#F3F0FC', btn='#ECE8F7', btn_hover='#E0DAF2', sw_off='#CFC8E6', scroll='#C3BBDD',
                       green='#16B877', orange='#D97706', red='#E5484D'),
    'amoled': _theme('AMOLED', 'dark', '#000000', '#000000', '#0A0A0B', '#1E1E22', '#F2F2F3', '#8C8C94', '#00C2FF', '#3D5AFE',
                     btn='#141416', btn_hover='#1C1C20', sw_off='#2A2A2F', scroll='#2A2A2F'),
    'neon': _theme('Neon', 'dark', '#07070F', '#0A0A16', '#101020', '#24244A', '#F0EEFF', '#8E8AB8', '#00E5FF', '#FF2BD6',
                   grad=True, side_top='#0F0F22', card_top='#14142A', btn='#17172E', btn_hover='#20203E', sw_off='#2B2B52',
                   scroll='#2B2B52', green='#39FF9E', orange='#FFC845', red='#FF4D8D'),
    'ocean': _theme('Ocean', 'dark', '#0A1220', '#0D1728', '#111D31', '#1E2F4A', '#E3ECF8', '#8296B4', '#2DD4BF', '#3B82F6',
                    grad=True, side_top='#0F1B30', card_top='#14233A', btn='#172741', btn_hover='#1E3150', sw_off='#263A5A',
                    scroll='#2A3F60'),
    'arctic': _theme('Arctic', 'dark', '#242933', '#272D38', '#2E3440', '#3B4252', '#ECEFF4', '#A3ABB9', '#88C0D0', '#81A1C1',
                     card_top='#313846', btn='#363D4A', btn_hover='#3E4655', sw_off='#4C566A', scroll='#4C566A',
                     green='#A3BE8C', orange='#EBCB8B', red='#BF616A'),
    'forest': _theme('Forest', 'dark', '#0D1410', '#101914', '#141E18', '#233328', '#E5EFE8', '#86A08F', '#34D399', '#A3E635',
                     grad=True, side_top='#132019', card_top='#17241C', btn='#1A271F', btn_hover='#213128', sw_off='#2A3D31',
                     scroll='#2F4537'),
    'mint': _theme('Mint', 'light', '#F2F8F5', '#E8F3ED', '#FFFFFF', '#D3E6DB', '#13241B', '#5C7A69', '#0F9D6E', '#22C55E',
                   btn='#EAF4EE', btn_hover='#DDEDE3', sw_off='#BFD8C9', scroll='#B6D1C1', green='#15803D', orange='#B45309',
                   red='#DC2626'),
    'sunset': _theme('Sunset', 'dark', '#15100F', '#1A1312', '#1F1615', '#352522', '#F7ECE8', '#A88F88', '#FF7A45', '#FF3D7F',
                     grad=True, side_top='#221715', card_top='#261A18', btn='#2A1E1C', btn_hover='#352623', sw_off='#3F2D29',
                     scroll='#45322E'),
    'sakura': _theme('Sakura', 'light', '#FCF5F8', '#F7ECF1', '#FFFFFF', '#F0DAE4', '#2B1820', '#92707E', '#E0457B', '#F472B6',
                     grad=True, side_top='#FBF1F6', btn='#F8EDF2', btn_hover='#F2E0E8', sw_off='#E5C9D5', scroll='#DDBFCC',
                     green='#16A34A', orange='#D97706', red='#DC2626'),
    'graphite': _theme('Graphite', 'dark', '#161618', '#1A1A1D', '#1F1F23', '#2E2E33', '#EDEDEF', '#9B9BA4', '#F5A524', '#F97316',
                       btn='#27272B', btn_hover='#303035', sw_off='#3A3A40', scroll='#3E3E44'),
    'sand': _theme('Sand', 'light', '#F7F2EA', '#F0E9DD', '#FFFCF7', '#E4D9C6', '#2A2216', '#85775E', '#B4652A', '#D99A3E',
                   btn='#F1EADF', btn_hover='#E8DECF', sw_off='#D6C8B0', scroll='#CFC0A6', green='#3F7D20', orange='#B45309',
                   red='#B91C1C'),
    'contrast': _theme('High contrast', 'dark', '#000000', '#000000', '#000000', '#FFFFFF', '#FFFFFF', '#E0E0E0', '#FFE500',
                       '#FFE500', btn='#000000', btn_hover='#1A1A1A', sw_off='#6B6B6B', scroll='#FFFFFF', green='#00FF7F',
                       orange='#FFB000', red='#FF4D4D'),
}
THEME_ORDER = ['auto', 'dark', 'light', 'violet', 'lavender', 'amoled', 'neon', 'ocean', 'arctic', 'forest', 'mint', 'sunset',
               'sakura', 'graphite', 'sand', 'contrast']


def theme_name(key):
    return tr('Automatic') if key == 'auto' else tr(THEMES[key]['name'])


ACCENTS = ['#3B82F6', '#8B5CF6', '#EC4899', '#EF4444', '#F97316', '#EAB308', '#22C55E', '#14B8A6', '#06B6D4']
FONTS = [('segoe', 'Segoe UI', 'Segoe UI', 'Segoe UI Semibold'),
         ('variable', 'Segoe UI Variable', 'Segoe UI Variable Text', 'Segoe UI Variable Display Semibold'),
         ('bahn', 'Bahnschrift', 'Bahnschrift', 'Bahnschrift SemiBold'),
         ('calibri', 'Calibri', 'Calibri', 'Calibri'),
         ('trebuchet', 'Trebuchet MS', 'Trebuchet MS', 'Trebuchet MS'),
         ('verdana', 'Verdana', 'Verdana', 'Verdana'),
         ('consolas', 'Consolas', 'Consolas', 'Consolas')]
FONT_SCALE = {'s': 0.92, 'm': 1.0, 'l': 1.1, 'xl': 1.22}
RADIUS = {'square': 0.3, 'soft': 1.0, 'round': 1.5, 'pill': None}
WIN_RADIUS = {'square': 4, 'soft': 12, 'round': 16, 'pill': 20}
DENSITY = {'compact': 0.72, 'normal': 1.0, 'comfy': 1.25}

# Segoe Fluent Icons / Segoe MDL2 Assets
ICONS = {'home': '', 'tweak': '', 'boost': '', 'net': '', 'color': '', 'disk': '', 'settings': '',
         'min': '', 'max': '', 'restore': '', 'close': '',
         'add': '', 'delete': '', 'edit': '', 'up': '', 'down': '', 'play': '',
         'stop': '', 'record': '', 'wait': '', 'text': '', 'move': '', 'scroll': '',
         'key': '', 'click': '', 'copy': '', 'folder': '', 'refresh': '', 'lock': '',
         'check': '', 'info': '', 'warning': '', 'rocket': ''}


# ---------------------------------------------------------------- palette
def theme_key(s):
    k = s.get('theme', 'dark')
    if k == 'auto':
        STATE['auto_light'] = system.windows_light()
        return 'light' if STATE['auto_light'] else 'dark'
    return k if k in THEMES else 'dark'


def resolve(base, accent='theme', gradient='theme'):
    t = dict(base)
    dark = t['mode'] == 'dark'
    custom = None
    if accent == 'windows':
        custom = system.windows_accent()
        custom = _fit(custom, dark) if custom else None
    elif isinstance(accent, str) and accent.startswith('#') and len(accent) == 7:
        custom = accent.upper()
    if custom:
        t['accent'], t['accent2'] = custom, shift(custom, 35)
    use_grad = t['grad'] if gradient == 'theme' else gradient == 'on'
    if use_grad and t['accent2'] == t['accent']:
        t['accent2'] = shift(t['accent'], 35)
    if not use_grad:
        t['accent2'] = t['accent']
    a = t['accent']
    t['accent_hover'] = mix(a, '#FFFFFF', 0.16 if dark else 0.14)
    t['accent_soft'] = rgba(a, 0.16 if dark else 0.12)
    t['hover'] = rgba(a, 0.09 if dark else 0.07)
    t['handle_border'] = a
    t['on_accent'] = on_color(mix(a, t['accent2'], 0.5))
    t['orange_soft'] = rgba(t['orange'], 0.15)
    t['red_soft'] = rgba(t['red'], 0.15)
    t['green_soft'] = rgba(t['green'], 0.15)
    meta = {'mode': t.pop('mode'), 'grad': use_grad, 'name': t.pop('name')}
    t.pop('grad')
    return t, meta


def set_palette(s):
    pal, meta = resolve(THEMES[theme_key(s)], s.get('accent', 'theme'), s.get('gradient', 'theme'))
    P.clear()
    P.update(pal)
    META.clear()
    META.update(meta)


def font_entry(s):
    key = s.get('font', 'segoe')
    return next((f for f in FONTS if f[0] == key), FONTS[0])


def available_fonts():
    fams = set(QFontDatabase.families())
    return [f for f in FONTS if f[2] in fams or f[0] == 'segoe']


def icon_font():
    if STATE['icon_font'] is None:
        fams = set(QFontDatabase.families())
        STATE['icon_font'] = next((f for f in ('Segoe Fluent Icons', 'Segoe MDL2 Assets') if f in fams), '')
    return STATE['icon_font']


def win_radius(s):
    return 0 if STATE['max'] else WIN_RADIUS.get(s.get('corners', 'soft'), 12)


# ---------------------------------------------------------------- style sheet
QSS = """
* { font-family: @font@; font-size: @fs@px; color: @text@; }
QWidget#frame { background: @border@; border-radius: @r_win@px; }
QFrame#side { background: @side_bg@; border: none; border-right: 1px solid @border@; border-top-left-radius: @r_in_win@px; border-bottom-left-radius: @r_in_win@px; }
QWidget#main { background: @main_bg@; border-top-right-radius: @r_in_win@px; border-bottom-right-radius: @r_in_win@px; }
QWidget#page, QWidget#cont, QWidget#titlebar { background: transparent; }
QScrollArea > QWidget > QWidget#cont { background: transparent; }
QWidget#footbar { background: @side@; border-top: 1px solid @border@; border-bottom-right-radius: @r_in_win@px; }
QPushButton#winbtn { background: transparent; border: none; border-radius: 6px; min-height: 30px; max-height: 30px; min-width: 42px; max-width: 42px; padding: 0; font-family: '@icon_font@'; font-size: 10px; color: @muted@; }
QPushButton#winbtn:hover { background: @btn_hover@; color: @text@; border: none; }
QPushButton#winclose { background: transparent; border: none; border-radius: 6px; min-height: 30px; max-height: 30px; min-width: 42px; max-width: 42px; padding: 0; font-family: '@icon_font@'; font-size: 10px; color: @muted@; }
QPushButton#winclose:hover { background: #E81123; color: #FFFFFF; border: none; }
QLabel#brand { font-family: @font_head@; font-size: @fs_h2@px; font-weight: 600; }
QPushButton#nav { text-align: left; padding: @nav_py@px 12px; border: none; border-left: 3px solid transparent; border-radius: @r_nav@px; background: transparent; font-size: @fs_nav@px; min-height: 20px; color: @muted@; }
QPushButton#nav:hover { background: @hover@; color: @text@; border: none; border-left: 3px solid transparent; }
QPushButton#nav:checked { background: @nav_checked_bg@; border-left: 3px solid @accent@; color: @text@; font-weight: 600; }
QFrame#side[compact="true"] QPushButton#nav { text-align: center; padding: @nav_py@px 0; }
QFrame#card { background: @card_bg@; border: 1px solid @border@; border-radius: @r_card@px; }
QFrame#card[pending="true"] { border: 1px solid @accent@; background: @card_pending_bg@; }
QFrame#dialog { background: @card@; border: 1px solid @border@; border-radius: @r_dialog@px; }
QFrame#accentbar { background: @bar_bg@; border: none; border-radius: 2px; }
QFrame#line { background: @border@; border: none; max-height: 1px; min-height: 1px; }
QFrame#step { background: @btn@; border: 1px solid transparent; border-radius: @r_btn@px; }
QFrame#step:hover { border: 1px solid @border@; }
QFrame#step[current="true"] { border: 1px solid @accent@; }
QLabel { background: transparent; }
QLabel#h1 { font-family: @font_head@; font-size: @fs_h1@px; font-weight: 600; }
QLabel#h2 { font-family: @font_head@; font-size: @fs_h2@px; font-weight: 600; }
QLabel#big { font-family: @font_head@; font-size: @fs_big@px; font-weight: 600; }
QLabel#mid { font-family: @font_head@; font-size: @fs_mid@px; font-weight: 600; }
QLabel#tile { font-size: @fs_tile@px; font-weight: 600; }
QLabel#cat { color: @muted@; font-size: @fs_sm@px; font-weight: 600; }
QLabel#muted { color: @muted@; }
QLabel#small { color: @muted@; font-size: @fs_s@px; }
QLabel#ok { color: @green@; font-weight: 600; }
QLabel#bad { color: @red@; font-weight: 600; }
QLabel#changed { color: @accent@; font-weight: 600; }
QLabel#glyph { font-family: '@icon_font@'; font-size: 16px; color: @accent@; }
QLabel#hero { font-family: @font_head@; font-size: @fs_hero@px; font-weight: 600; }
QLabel#pill_acc { color: @accent@; background: @accent_soft@; border-radius: @r_pill@px; padding: 1px 8px; font-size: @fs_s@px; font-weight: 600; }
QLabel#pill_muted { color: @muted@; background: @btn@; border-radius: @r_pill@px; padding: 1px 8px; font-size: @fs_s@px; }
QLabel#pill_warn { color: @orange@; background: @orange_soft@; border-radius: @r_pill@px; padding: 1px 8px; font-size: @fs_s@px; font-weight: 600; }
QLabel#pill_ok { color: @green@; background: @green_soft@; border-radius: @r_pill@px; padding: 1px 8px; font-size: @fs_s@px; font-weight: 600; }
QLabel#pill_bad { color: @red@; background: @red_soft@; border-radius: @r_pill@px; padding: 1px 8px; font-size: @fs_s@px; font-weight: 600; }
QPushButton { background: @btn@; border: 1px solid @border@; border-radius: @r_btn@px; padding: 0 16px; min-height: @btn_h@px; font-weight: 500; }
QPushButton:hover { background: @btn_hover@; border: 1px solid @accent@; }
QPushButton:disabled { color: @muted@; border: 1px solid @border@; }
QPushButton#primary, QPushButton#bigstart { background: @primary_bg@; color: @on_accent@; font-weight: 600; border: none; }
QPushButton#primary:hover, QPushButton#bigstart:hover { background: @primary_bg_hover@; border: none; }
QPushButton#primary:disabled { background: @btn@; color: @muted@; border: 1px solid @border@; }
QPushButton#bigstart { min-height: @big_h@px; padding: 0 26px; font-size: @fs_h2@px; }
QPushButton#bigstart[running="true"] { background: @red@; color: #FFFFFF; }
QPushButton#danger { color: @red@; }
QPushButton#danger:hover { border: 1px solid @red@; }
QPushButton#danger:disabled { color: @muted@; border: 1px solid @border@; }
QPushButton#seg { background: transparent; border: 1px solid transparent; border-radius: @r_seg@px; padding: 0 12px; min-height: @seg_h@px; color: @muted@; }
QPushButton#seg:hover { color: @text@; background: @hover@; border: 1px solid transparent; }
QPushButton#seg:checked { background: @accent_soft@; color: @text@; border: 1px solid @accent@; }
QPushButton#seg:disabled { color: @border@; }
QFrame#segbar { background: @card@; border: 1px solid @border@; border-radius: @r_segbar@px; }
QPushButton#preset { text-align: left; padding: 8px 14px; min-height: @preset_h@px; background: @card_bg@; border: 1px solid @border@; border-radius: @r_card@px; }
QPushButton#preset:hover { border: 1px solid @muted@; }
QPushButton#preset:checked { border: 2px solid @accent@; background: @accent_soft@; }
QPushButton#keycap { font-weight: 600; min-width: 96px; }
QPushButton#keycap[capturing="true"] { border: 1px solid @accent@; color: @accent@; background: @accent_soft@; }
QPushButton#icon { background: transparent; border: none; min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; padding: 0; font-family: '@icon_font@'; font-size: 13px; color: @muted@; border-radius: 6px; }
QPushButton#icon:hover { background: @btn_hover@; color: @text@; border: none; }
QPushButton#icon:disabled { color: @border@; }
QPushButton#swatch { border-radius: 13px; min-height: 26px; max-height: 26px; min-width: 26px; max-width: 26px; padding: 0; border: 2px solid @border@; }
QPushButton#swatch:hover { border: 2px solid @accent@; }
QPushButton#swatch:checked { border: 3px solid @text@; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox { background: @bg@; border: 1px solid @border@; border-radius: @r_in@px; padding: @in_py@px 10px; min-height: @in_h@px; selection-background-color: @accent@; selection-color: @on_accent@; }
QSpinBox, QDoubleSpinBox, QComboBox { min-height: @in_h2@px; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid @accent@; }
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover { border: 1px solid @muted@; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url("@arrow@"); width: 10px; height: 10px; }
QComboBox { padding-right: 26px; }
QComboBox QAbstractItemView { background: @card@; border: 1px solid @border@; selection-background-color: @accent_soft@; selection-color: @text@; outline: none; }
QCheckBox { spacing: 8px; }
QSlider::groove:horizontal { height: 4px; background: @border@; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @bar_bg@; border-radius: 2px; }
QSlider::handle:horizontal { background: @knob@; border: 2px solid @handle_border@; width: 14px; height: 14px; margin: -8px 0; border-radius: 9px; }
QSlider::sub-page:horizontal:disabled { background: @border@; }
QSlider::handle:horizontal:disabled { background: @border@; border: 2px solid @border@; }
QProgressBar { background: @btn@; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; text-align: center; color: transparent; }
QProgressBar::chunk { background: @bar_bg@; border-radius: 4px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 8px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: @scroll@; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @muted@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { height: 8px; background: transparent; margin: 0; }
QScrollBar::handle:horizontal { background: @scroll@; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QTreeWidget { background: transparent; border: 1px solid @border@; border-radius: @r_card@px; outline: 0; }
QTreeWidget::item { height: 30px; }
QTreeWidget::item:selected { background: @accent_soft@; color: @text@; }
QHeaderView::section { background: @card@; color: @muted@; border: none; padding: 6px 8px; font-weight: 600; }
QListWidget { background: transparent; border: none; outline: 0; padding: 0; }
QListWidget::item { padding: 8px 10px; border-radius: @r_btn@px; margin: 1px 0; }
QListWidget::item:hover { background: @hover@; }
QListWidget::item:selected { background: @accent_soft@; color: @text@; }
QToolTip { background: @card@; color: @text@; border: 1px solid @accent@; padding: 6px; border-radius: 6px; }
QMenu { background: @card@; border: 1px solid @border@; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background: @accent_soft@; }
"""


def metrics(s):
    fe = font_entry(s)
    f = FONT_SCALE.get(s.get('font_size', 'm'), 1.0)
    d = DENSITY.get(s.get('density', 'normal'), 1.0)
    dd = d ** 0.8
    btn_h, seg_h, in_h = round(34 * dd * f), round(28 * dd * f), round(22 * f)
    in_py = max(2, round(5 * d))
    corners = s.get('corners', 'soft')
    if corners == 'pill':
        r = dict(r_card=22, r_btn=btn_h // 2, r_in=(in_h + 2 * in_py + 2) // 2, r_seg=seg_h // 2, r_segbar=(seg_h + 8) // 2,
                 r_nav=round(20 * dd * f), r_pill=10)
    else:
        k = RADIUS.get(corners, 1.0)
        r = dict(r_card=round(12 * k), r_btn=round(8 * k), r_in=round(8 * k), r_seg=round(6 * k), r_segbar=round(9 * k),
                 r_nav=round(6 * k), r_pill=max(3, round(8 * k)))
    rw = win_radius(s)
    r.update(r_win=rw, r_in_win=max(0, rw - 1), r_dialog=max(8, r['r_card'] + 2))
    dark = META.get('mode') == 'dark'
    grad = META.get('grad')
    lin = 'qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 %s, stop:1 %s)'
    if s.get('bg_style') == 'glow':
        glow = mix(P['bg'], P['accent'], 0.14 if dark else 0.08)
        main_bg = 'qradialgradient(cx:0.1, cy:0, radius:1.1, fx:0.1, fy:0, stop:0 %s, stop:0.7 %s, stop:1 %s)' % (glow, P['bg'], P['bg'])
    else:
        main_bg = P['bg']
    m = dict(font="'%s'" % fe[2], font_head="'%s', '%s'" % (fe[3], fe[2]), icon_font=icon_font() or 'Segoe MDL2 Assets',
             fs=round(13 * f), fs_s=round(11 * f), fs_sm=round(12 * f), fs_nav=round(14 * f), fs_h1=round(26 * f), fs_h2=round(15 * f),
             fs_big=round(22 * f), fs_mid=round(18 * f), fs_tile=round(14 * f), fs_hero=round(30 * f),
             btn_h=btn_h, seg_h=seg_h, in_h=in_h, in_h2=round(20 * f), in_py=in_py, nav_py=max(5, round(10 * d)),
             big_h=round(50 * dd * f), preset_h=round(54 * dd * f), main_bg=main_bg,
             side_bg='qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %s, stop:1 %s)' % (P['side_top'], P['side']),
             card_bg='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 %s, stop:1 %s)' % (P['card_top'], P['card']),
             card_pending_bg=('qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 %s, stop:1 %s)' % (P['accent_soft'], P['card'])) if grad else P['card'],
             nav_checked_bg=(lin % (P['accent_soft'], 'rgba(0,0,0,0)')) if grad else P['accent_soft'],
             primary_bg=(lin % (P['accent'], P['accent2'])) if grad else P['accent'],
             primary_bg_hover=(lin % (P['accent_hover'], P['accent2'])) if grad else P['accent_hover'],
             bar_bg=(lin % (P['accent'], P['accent2'])) if grad else P['accent'])
    m.update(r)
    m['arrow'] = arrow_file(P['muted'])
    return m


def arrow_file(color):
    """Arrow of the drop-down lists, drawn in the theme color and cached in the data folder."""
    d = os.path.join(system.DATA_DIR, 'ui')
    path = os.path.join(d, 'arrow_%s.png' % QColor(color).name()[1:].upper())
    if not os.path.exists(path):
        try:
            os.makedirs(d, exist_ok=True)
            pm = QPixmap(40, 40)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(color), 5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPolyline([QPointF(8, 14), QPointF(20, 26), QPointF(32, 14)])
            p.end()
            pm.save(path, 'PNG')
        except Exception:
            system.log_error('arrow')
            return ''
    return path.replace('\\', '/')


def build_qss(s):
    vals = dict(P)
    vals.update({k: str(v) for k, v in metrics(s).items()})
    out = QSS
    for k in sorted(vals, key=len, reverse=True):
        out = out.replace('@' + k + '@', str(vals[k]))
    return out


def qpalette():
    pal = QPalette()
    for role, key in ((QPalette.ColorRole.Window, 'bg'), (QPalette.ColorRole.WindowText, 'text'), (QPalette.ColorRole.Base, 'bg'),
                      (QPalette.ColorRole.AlternateBase, 'card'), (QPalette.ColorRole.Text, 'text'), (QPalette.ColorRole.Button, 'btn'),
                      (QPalette.ColorRole.ButtonText, 'text'), (QPalette.ColorRole.Highlight, 'accent'),
                      (QPalette.ColorRole.HighlightedText, 'on_accent'), (QPalette.ColorRole.ToolTipBase, 'card'),
                      (QPalette.ColorRole.ToolTipText, 'text'), (QPalette.ColorRole.PlaceholderText, 'muted'),
                      (QPalette.ColorRole.Link, 'accent'), (QPalette.ColorRole.Light, 'btn_hover'), (QPalette.ColorRole.Mid, 'border'),
                      (QPalette.ColorRole.Dark, 'side'), (QPalette.ColorRole.Shadow, 'bg')):
        pal.setColor(role, QColor(P[key]))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(P['muted']))
    return pal


def apply_app(s):
    """Palette, font and style sheet of the whole application."""
    set_palette(s)
    STATE['anim'] = bool(s.get('anim', True))
    app = QApplication.instance()
    if app is None:
        return
    f = QFont(font_entry(s)[2])
    f.setPointSizeF(10 * FONT_SCALE.get(s.get('font_size', 'm'), 1.0))
    app.setFont(f)
    app.setPalette(qpalette())
    qss = build_qss(s)
    if app.styleSheet() != qss:
        app.setStyleSheet(qss)


# ---------------------------------------------------------------- icons
def glyph_pixmap(ch, color, size=18):
    try:
        scr = QGuiApplication.primaryScreen()
        dpr = scr.devicePixelRatio() if scr else 1.0
    except Exception:
        dpr = 1.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    f = QFont(icon_font())
    f.setPixelSize(int(size * 0.88))
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, ch)
    p.end()
    return pm


def glyph_icon(ch, size=18, on_color_key='accent'):
    ic = QIcon()
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Active, QIcon.Mode.Selected):
        ic.addPixmap(glyph_pixmap(ch, P['muted'], size), mode, QIcon.State.Off)
        ic.addPixmap(glyph_pixmap(ch, P[on_color_key], size), mode, QIcon.State.On)
    return ic
