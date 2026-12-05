"""Положить в сборку движок музыки: audiocpp_cli из выпуска audio.cpp (Apache 2.0).

Версия и отпечатки закреплены. Запуск: python installer/get_audio.py <папка>"""
import hashlib
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

TAG = "v0.9.7"
BUILDS = {"win32": (f"audio-{TAG}-bin-windows-x64-vulkan.zip", "cb0ba56ec98371c535703a1f2b86ea295a1298edfcd6aadb3d6d1fd468d992be"),
          "darwin": (f"audio-{TAG}-bin-macos-arm64-metal.tar.gz", "10a56675e169c68a3c61fbf87d9243e3cb549352e74babc919cdf93ab86f215f")}
BASE = "https://github.com/0xShug0/audio.cpp/releases/download/"
# из архива не нужны: сервер, упаковщик моделей и веб-морда
SKIP = ("audiocpp_server", "audiocpp_gguf", "audiocpp_model_manager", "webui")


def main(target):
    name, wanted = BUILDS[sys.platform]
    target = Path(target)
    with tempfile.TemporaryDirectory() as temp:
        archive = os.path.join(temp, name)
        urllib.request.urlretrieve(f"{BASE}{TAG}/{name}", archive)
        with open(archive, "rb") as file:
            got = hashlib.sha256(file.read()).hexdigest()
        if got != wanted:
            raise SystemExit(f"{name}: отпечаток не совпал ({got})")
        # раскладку архива сохраняем: рядом с программой лежат её служебные файлы
        if name.endswith(".zip"):
            with zipfile.ZipFile(archive) as box:
                box.extractall(target)
        else:
            with tarfile.open(archive) as box:
                box.extractall(target, filter="data")
    for item in sorted(target.rglob("*"), reverse=True):
        if item.name.lower().startswith(SKIP) and item.exists():
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    exe = "audiocpp_cli.exe" if sys.platform == "win32" else "audiocpp_cli"
    found = next(target.rglob(exe), None)
    if not found:
        raise SystemExit(f"в архиве нет {exe}")
    if sys.platform == "win32":
        system = Path(os.environ["SystemRoot"]) / "System32"
        for item in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "vcomp140.dll"):
            shutil.copy2(system / item, found.parent / item)
    else:
        found.chmod(0o755)
    print("audio engine:", found.relative_to(target))


if __name__ == "__main__":
    main(sys.argv[1])
