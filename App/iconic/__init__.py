# Iconic - Boost for games, Windows tweaks, connection test, color filter and cleaner.
#
# Package layout
#   iconic/core   logic only, no user interface (settings, tweaks, boost, network, disk...)
#   iconic/ui     the PySide6 interface (window, theme, widgets, one file per page in ui/pages)
#   iconic/lang   translations (English is the source language)
import os
import sys

APP_NAME = 'Iconic'
VERSION = '1.3.1'


def app_dir():
    """Folder that contains main.py and assets/ (or the PyInstaller bundle)."""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset(name):
    return os.path.join(app_dir(), 'assets', name)
