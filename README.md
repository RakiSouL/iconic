<p align="center"><img src="Sito/img/logo.png" width="96" alt="Iconic logo"></p>

<h1 align="center">Iconic</h1>

<p align="center"><b>More FPS, less noise.</b> A free, open-source Windows app for gamers:<br>
game graphics optimizer with Potato mode, NVIDIA potato textures, connection test, Windows tweaks, color filter and cleaner.</p>

<p align="center">
  <a href="https://github.com/RakiSouL/iconic/releases/latest/download/Iconic-Setup.exe"><b>Download the installer</b></a> ·
  <a href="https://github.com/RakiSouL/iconic/releases/latest/download/Iconic-Windows.zip">Portable zip</a> ·
  <a href="https://rakisoul.github.io/iconic/">Website</a>
</p>

![Iconic game optimizer](Sito/img/games.png)

## Features

- **Game optimizer** – changes the graphics inside each game's own settings file, textures included, for Fortnite, Counter-Strike 2, Apex Legends and PUBG. Presets *Potato*, *Performance*, *Balanced*, *Quality*, or every option by hand. Preview of the changed lines, automatic backup, "Restore original" and an optional read-only lock.
- **Potato textures (NVIDIA)** – for Fortnite and Apex Legends, sets a high texture LOD bias in the game's NVIDIA driver profile (like NVIDIA Profile Inspector) for flat, clay-like colors; one switch to undo.
- **Windows boosts per game** – high CPU priority, the powerful graphics card on laptops, fullscreen optimizations off, plus a color profile that turns on while the game runs.
- **Connection** – line test to the router and the internet (ping, jitter, packet loss) with plain advice, a DNS speed test that switches to the fastest one (with a way back), and network tweaks. It cannot lower the ping to a game server, and says so.
- **Windows tweaks** – privacy, gaming, network and interface tweaks with a restore point and one-click undo.
- **Color filter** – vibrance, contrast, brightness and temperature on any GPU, on all screens or on a single monitor; saved profiles.
- **Cleaner** – cache and temporary files, plus a disk analysis of what fills your drive.
- **Your look** – rounded frameless window, 15 themes plus Automatic, accent colors, fonts, density and more.
- **Starts with Windows** in the background (icon near the clock) and **updates itself** after asking you.
- **5 languages** – English, Italiano, Español, Français, Deutsch.

## Safety

Iconic saves the original values before every change and can put everything back (*Settings → Data → Restore everything*). It has no account, collects no data and keeps its data in `%APPDATA%\Iconic`. On its own its only connection is the update check (the line and DNS tests run only when you press them): once a day it asks GitHub for the latest release and, if you accept, downloads the installer and verifies its SHA-256 before running it (*Settings → Data → Look for updates* turns it off).

Windows SmartScreen may warn about the installer because it is not code-signed yet: choose *More info → Run anyway*. Iconic asks for administrator rights because tweaks and game boosts change system settings.

Publishers give no official guarantees about third-party tools: respect the rules of the games you play.

## Run from source

Windows 10/11 and Python 3.10 to 3.13 (tested with 3.12). PySide6 must stay below 6.9:

```powershell
cd App
py -m pip install -r requirements.txt
py main.py
```

`py main.py --no-admin` starts without asking for administrator rights (tweaks will not work).

## Build

From the `App` folder:

- `Crea-EXE.bat` – builds `build\dist\Iconic\Iconic.exe` with PyInstaller and the portable zip in `Versioni`.
- `Crea-Setup.bat` – builds the installer with Inno Setup 6 (`tools\Iconic.iss`).

## Project layout

```
App/
  main.py              entry point (asks for administrator rights)
  assets/              logo, tweak catalog (tweaks.json), supported games (games.json)
  iconic/core/         logic without UI: settings, tweaks, games, NVIDIA, network, disk, color, updates, autostart
  iconic/ui/           window, themes, shared widgets
  iconic/ui/pages/     one file per page
  iconic/lang/         translations (English is the source language)
  tools/strings.py     checks the translations
Sito/                  the website (GitHub Pages)
```

## Translations

Texts in the code are English, inside `tr('...')`. Each file in `App/iconic/lang` maps the English text to the translation. After a change run `py tools\strings.py` from `App`: it must report 0 missing and 0 broken for every language.

## License

[MIT](LICENSE). Iconic is not affiliated with Microsoft, Epic Games, Valve, Electronic Arts or Krafton.

The Windows download also contains Qt and Qt for Python (LGPL 3.0), Python (PSF license) and psutil (BSD license): see [App/licenses](App/licenses/THIRD-PARTY-NOTICES.txt). `Crea-EXE.bat` copies that folder next to `Iconic.exe`.
