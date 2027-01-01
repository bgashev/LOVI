import json
import os

from lovi.hotkey import games


def make(path, size=1):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(b"x" * size)
    return path


def test_steam_and_epic(tmp_path):
    root = str(tmp_path / "Steam")
    make(os.path.join(root, "steamapps", "libraryfolders.vdf"))
    with open(os.path.join(root, "steamapps", "appmanifest_1.acf"), "w") as file:
        file.write('"AppState" { "name" "Hollow Knight" "installdir" "Hollow Knight" }')
    folder = os.path.join(root, "steamapps", "common", "Hollow Knight")
    exe = make(os.path.join(folder, "hollow_knight.exe"), 10)
    make(os.path.join(folder, "UnityCrashHandler64.exe"), 99)
    make(os.path.join(folder, "tools.exe"), 50)
    assert games.steam(root) == [("Hollow Knight", exe)]
    game = make(str(tmp_path / "Epic" / "Fort" / "fort.exe"))
    with open(tmp_path / "a.item", "w") as file:
        json.dump({"DisplayName": "Fort", "InstallLocation": os.path.dirname(game), "LaunchExecutable": "fort.exe"}, file)
    assert games.epic(str(tmp_path)) == [("Fort", game)]


def test_name_from_folder():
    assert games.named(r"D:\Games\Stalker 2\Binaries\Win64\s2.exe") == "Stalker 2"


def test_unfinished_word():
    from lovi.hotkey import spell
    assert spell.typo("доделао", before=["Что", "ещё", "не"]) == "доделано"
    assert spell.typo("сделао", before=["он"]) == "сделал"
