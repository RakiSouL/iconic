# Iconic - Windows tweaks, game optimizer, crosshair, color filter, cleaner, auto clicker and macros.
#
# Package layout
#   iconic/core   logic only, no user interface (settings, tweaks, games, input, disk...)
#   iconic/ui     the PySide6 interface (window, theme, widgets, one file per page in ui/pages)
#   iconic/lang   translations (English is the source language)
import os
import sys

APP_NAME = 'Iconic'
VERSION = '1.0'


def app_dir():
    """Folder that contains main.py and assets/ (or the PyInstaller bundle)."""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset(name):
    return os.path.join(app_dir(), 'assets', name)
