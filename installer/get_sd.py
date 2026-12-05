"""Положить в сборку движок картинок и видео: sd-cli из выпуска stable-diffusion.cpp (MIT).

Версия и отпечатки закреплены. Запуск: python installer/get_sd.py <папка>"""
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile

TAG, SHORT = "master-920-2f88688", "2f88688"
BUILDS = {"win32": (f"sd-master-{SHORT}-bin-win-vulkan-x64.zip", "63e84439c20dde75487a933066318ae01353e9e80ee70e031acad48e857e1cb9"),
          "darwin": (f"sd-master-{SHORT}-bin-Darwin-macOS-26.6.2-arm64.zip", "3f229ee34485e5c6b697c05702886fd86a66f386cdba73bf866f585f5d3223ad")}
BASE = "https://github.com/leejet/stable-diffusion.cpp/releases/download/"


def main(target):
    name, wanted = BUILDS[sys.platform]
    with tempfile.TemporaryDirectory() as temp:
        archive = os.path.join(temp, name)
        urllib.request.urlretrieve(f"{BASE}{TAG}/{name}", archive)
        with open(archive, "rb") as file:
            got = hashlib.sha256(file.read()).hexdigest()
        if got != wanted:
            raise SystemExit(f"{name}: отпечаток не совпал ({got})")
        os.makedirs(target, exist_ok=True)
        with zipfile.ZipFile(archive) as box:
            for item in box.namelist():
                low = item.lower()
                if "/" in item or not (low.startswith("sd-cli") or
                                       low.endswith((".dll", ".dylib", ".txt"))):
                    continue
                with box.open(item) as source, open(os.path.join(target, item), "wb") as out:
                    shutil.copyfileobj(source, out)
        if sys.platform == "win32":
            system = os.path.join(os.environ["SystemRoot"], "System32")
            for item in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "vcomp140.dll"):
                shutil.copy2(os.path.join(system, item), os.path.join(target, item))
        else:
            os.chmod(os.path.join(target, "sd-cli"), 0o755)
        print("sd engine:", ", ".join(sorted(os.listdir(target))))


if __name__ == "__main__":
    main(sys.argv[1])
