"""Игры для общего списка программ: Steam, Epic и всё, что Windows сама распознала как игру.

Сетевого ничего нет: читаются файлы библиотек и реестр этого компьютера."""
import glob
import json
import os
import re

# служебное рядом с игрой: это не то, что запускает человек
SERVICE = re.compile(r"unins|crash|redist|setup|install|vc_?redist|dxsetup|directx|dotnet|anticheat|report|"
                     r"helper|updat|benchmark|server|cefprocess|eac_")
PLAIN = {"bin", "bin64", "bin32", "binaries", "win64", "win32", "x64", "x86", "retail", "game", "shipping"}
NOT_GAMES = {"steamworks common redistributables", "steam linux runtime", "proton"}


def letters(text):
    return re.sub(r"[^a-zа-я0-9]", "", text.lower())


def main_exe(folder, title="", depth=3):
    """Главный exe игры: похожий на название, «Shipping» у Unreal, иначе самый крупный."""
    found = []
    base = folder.rstrip("/\\").count(os.sep)
    for at, dirs, files in os.walk(folder):
        if at.count(os.sep) - base >= depth:
            dirs[:] = []
        for name in files:
            stem, ext = os.path.splitext(name.lower())
            if ext != ".exe" or SERVICE.search(stem):
                continue
            path = os.path.join(at, name)
            like = any(w and (w in letters(stem) or letters(stem) in w) for w in (letters(title), letters(os.path.basename(folder))))
            try:
                found.append(((stem.endswith("shipping"), like and len(letters(stem)) > 2, os.path.getsize(path)), path))
            except OSError:
                pass
    return max(found)[1] if found else ""


def value(text, key):
    found = re.search(r'"%s"\s+"((?:[^"\\]|\\.)*)"' % key, text, re.I)
    return found[1].replace("\\\\", "\\") if found else ""


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read()
    except OSError:
        return ""


def steam(root):
    """[(название, exe)] из всех библиотек Steam, в том числе на других дисках."""
    libs = [root] + [p.replace("\\\\", "\\") for p in
                     re.findall(r'"path"\s+"([^"]+)"', read(os.path.join(root, "steamapps", "libraryfolders.vdf")))]
    out, seen = [], set()
    for lib in libs:
        for manifest in glob.glob(os.path.join(glob.escape(lib), "steamapps", "appmanifest_*.acf")):
            text = read(manifest)
            title, folder = value(text, "name"), value(text, "installdir")
            if not title or not folder or title in seen or any(title.lower().startswith(w) for w in NOT_GAMES):
                continue
            exe = main_exe(os.path.join(lib, "steamapps", "common", folder), title)
            if exe:
                seen.add(title)
                out.append((title, exe))
    return out


def epic(manifests):
    out = []
    for item in glob.glob(os.path.join(glob.escape(manifests), "*.item")):
        try:
            made = json.loads(read(item))
            exe = os.path.normpath(os.path.join(made["InstallLocation"], made["LaunchExecutable"]))
            if made["LaunchExecutable"] and os.path.isfile(exe):
                out.append((made["DisplayName"], exe))
        except (ValueError, KeyError, TypeError):
            pass
    return out


def named(exe):
    """Название по папке игры: служебные папки вроде Binaries\\Win64 пропускаем."""
    parts = re.split(r"[/\\]", exe)
    for part in reversed(parts[1:-1]):
        if part.lower() not in PLAIN:
            return part
    return os.path.splitext(parts[-1])[0]


def recognised():
    """Что Windows (Игровая панель) запомнила как игры: из любого источника, после первого запуска."""
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore\Children") as store:
            for number in range(winreg.QueryInfoKey(store)[0]):
                try:
                    with winreg.OpenKey(store, winreg.EnumKey(store, number)) as child:
                        exe = winreg.QueryValueEx(child, "MatchedExeFullPath")[0]
                except OSError:
                    continue
                if exe.lower().endswith(".exe") and os.path.isfile(exe):
                    out.append((named(exe), exe))
    except OSError:
        pass
    return out


def installed():
    """Все найденные игры на Windows: сначала магазины (там точные названия)."""
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            out += steam(os.path.normpath(winreg.QueryValueEx(key, "SteamPath")[0]))
    except OSError:
        pass
    out += epic(os.path.join(os.environ.get("PROGRAMDATA", ""), "Epic", "EpicGamesLauncher", "Data", "Manifests"))
    return out + recognised()
