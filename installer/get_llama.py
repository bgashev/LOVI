"""Положить в сборку движок нейросетей: llama-server и llama-tts из официального выпуска
llama.cpp.

Версия закреплена. Запуск: python installer/get_llama.py <папка>"""
import hashlib
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

TAG = "b11669"
NAMES = {"win32": f"llama-{TAG}-bin-win-vulkan-x64.zip",       # видеокарта через Vulkan или процессор
         "darwin": f"llama-{TAG}-bin-macos-arm64.tar.gz"}      # Apple Silicon, Metal
BASE = "https://github.com/ggml-org/llama.cpp/releases/download/"


def main(target):
    name = NAMES[sys.platform]
    with tempfile.TemporaryDirectory() as temp:
        archive = os.path.join(temp, name)
        urllib.request.urlretrieve(f"{BASE}{TAG}/{name}", archive)
        with open(archive, "rb") as file:
            print(name, "sha256", hashlib.sha256(file.read()).hexdigest())
        unpacked = os.path.join(temp, "x")
        if name.endswith(".zip"):
            with zipfile.ZipFile(archive) as box:
                box.extractall(unpacked)
        else:
            with tarfile.open(archive) as box:
                box.extractall(unpacked, filter="data")
        server = "llama-server.exe" if sys.platform == "win32" else "llama-server"
        root = next((folder for folder, _, files in os.walk(unpacked) if server in files), None)
        if not root:
            raise SystemExit("llama-server not found in the release archive")
        voice = server.replace("server", "tts")  # клонирование голоса
        if voice not in os.listdir(root):
            raise SystemExit(f"{voice} not found in the release archive")
        os.makedirs(target, exist_ok=True)
        for item in sorted(os.listdir(root)):
            path = os.path.join(root, item)
            low = item.lower()
            library = low.endswith((".dll", ".dylib", ".metal")) or low.startswith("license")
            if item not in (server, voice) and not library:  # остальные программы проекта не нужны
                continue
            shutil.copy2(path, os.path.join(target, item), follow_symlinks=False)
        if sys.platform == "win32":  # на чистой Windows этих библиотек может не быть
            system = os.path.join(os.environ["SystemRoot"], "System32")
            for item in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
                shutil.copy2(os.path.join(system, item), os.path.join(target, item))
        else:
            for item in (server, voice):
                os.chmod(os.path.join(target, item), 0o755)
        print("engine:", ", ".join(sorted(os.listdir(target))).encode("ascii", "replace").decode())


if __name__ == "__main__":
    main(sys.argv[1])
