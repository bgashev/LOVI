"""Настоящий движок 3D: TripoSG (VAST-AI-Research, лицензия MIT). Из картинки получается сетка GLB.

TripoSG работает на PyTorch и видеокарте NVIDIA (от 8 ГБ), поэтому живёт отдельно от программы:
в своей папке «3d-runtime» ставится собственный Python с PyTorch, туда же кладётся код движка, а
веса докачиваются при первом запуске. Программа общается с ним как с обычной командой и
следит за её строками. Так ничего не ломается в самой LOVI Studio, а удалить движок можно
стерев одну папку.

Только Windows с видеокартой NVIDIA: на других системах нужен CUDA, и остаётся пробный объект."""
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from .. import store as appstore
from ..toolwork import Cancelled, Failed
from . import mesh3d

PYTHON_API = "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest"
PYTHON_PATTERN = r"cpython-3\.11\.\d+\+\d+-x86_64-pc-windows-msvc-install_only\.tar\.gz$"
REPO_ZIP = "https://codeload.github.com/VAST-AI-Research/TripoSG/zip/refs/heads/main"
TORCH_INDEX = "https://download.pytorch.org/whl/cu124"
PACKAGES = ("diffusers", "transformers", "einops", "huggingface_hub", "opencv-python-headless",
            "trimesh", "omegaconf", "scikit-image", "numpy<2", "peft", "jaxtyping", "typeguard",
            "pymeshlab", "scipy", "safetensors", "accelerate", "pillow")
SIZE_TEXT = "около 4 ГБ, потом ещё около 3 ГБ весов при первой работе"
STEP = re.compile(r"(\d+)\s*/\s*(\d+)")
FLAGS = 0x08000000 if os.name == "nt" else 0


def folder():
    path = appstore.data_dir() / "3d-runtime"
    path.mkdir(parents=True, exist_ok=True)
    return path


def python_exe():
    return folder() / "py" / "python" / "python.exe"


def repo_dir():
    return folder() / "repo"


def supported():
    """Можно ли вообще: Windows и видеокарта NVIDIA. Вернёт причину отказа или пустую строку."""
    if sys.platform != "win32":
        return "Настоящая 3D-генерация пока только на Windows с видеокартой NVIDIA."
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total",
                              "--format=csv,noheader"], capture_output=True, text=True,
                             timeout=8, creationflags=FLAGS)
        if out.returncode != 0 or not out.stdout.strip():
            raise OSError
    except (OSError, subprocess.SubprocessError):
        return "Не нашёл видеокарту NVIDIA: настоящая 3D-генерация без неё не запустится."
    try:
        gb = max(int(line.split(",")[1].split()[0]) for line in out.stdout.splitlines()) / 1024
    except (IndexError, ValueError):
        return ""
    return "" if gb >= 7.5 else f"Видеопамяти {gb:.0f} ГБ, а нужно от 8 ГБ."


def ready():
    mark = folder() / "ready.json"
    return mark.exists() and python_exe().exists() and (repo_dir() / "scripts").exists()


def remove():
    shutil.rmtree(folder(), ignore_errors=True)


# --- установка ---------------------------------------------------------------------------
def fetch(url, target, progress, cancelled, low, high, caption):
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI-Studio"})
    with urllib.request.urlopen(request, timeout=30) as answer, open(target, "wb") as out:
        total = int(answer.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled():
                raise Cancelled()
            chunk = answer.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total:
                progress(low + (high - low) * done / total, f"{caption} · {done >> 20} из {total >> 20} МБ")


def stream(command, progress, cancelled, low, high, caption, env=None, cwd=None, popen=subprocess.Popen,
           keep=None):
    """Запустить команду и по её строкам двигать полосу в пределах low…high."""
    process = popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                    cwd=cwd, env=env, creationflags=FLAGS, text=True, encoding="utf-8",
                    errors="replace")
    done, tail, share = threading.Event(), [], low

    def watch():
        while not done.wait(.3):
            if cancelled():
                process.kill()
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        for line in process.stdout:
            line = line.strip()
            if not line:
                continue
            tail = (tail + [line])[-30:]
            if keep is not None and len(keep) < 600:
                keep.append(line)
            share = min(high - .001, share + (high - low) * .004)
            step = STEP.search(line) if "it/s" in line or "s/it" in line else None
            if step and int(step[2]) > 1:
                share = max(share, low + (high - low) * int(step[1]) / int(step[2]))
            progress(share, caption)
        code = process.wait()
    finally:
        done.set()
        if process.poll() is None:
            process.kill()
    if cancelled():
        raise Cancelled()
    if code != 0:
        bad = [t for t in tail if "error" in t.lower()] or tail
        raise Failed("; ".join(bad[-2:])[:300])


def install(progress, cancelled, popen=subprocess.Popen):
    """Python → PyTorch → пакеты → код TripoSG. Уже сделанное не повторяется."""
    problem = supported()
    if problem:
        raise Failed(problem)
    root = folder()
    temp = root / "download"
    temp.mkdir(exist_ok=True)
    if not python_exe().exists():
        progress(.01, "Ищу Python")
        request = urllib.request.Request(PYTHON_API, headers={"User-Agent": "LOVI-Studio"})
        with urllib.request.urlopen(request, timeout=30) as answer:
            assets = json.loads(answer.read())["assets"]
        found = next((a for a in assets if re.search(PYTHON_PATTERN, a["name"])), None)
        if not found:
            raise Failed("не нашёл Python для движка")
        archive = temp / "python.tar.gz"
        fetch(found["browser_download_url"], archive, progress, cancelled, .02, .06, "Скачиваю Python")
        progress(.07, "Распаковываю Python")
        shutil.rmtree(root / "py", ignore_errors=True)
        with tarfile.open(archive) as tar:
            tar.extractall(root / "py")
        archive.unlink(missing_ok=True)
    py = str(python_exe())
    stream([py, "-m", "pip", "install", "--no-warn-script-location", "torch", "torchvision",
            "--index-url", TORCH_INDEX], progress, cancelled, .08, .62, "Ставлю PyTorch", popen=popen)
    stream([py, "-m", "pip", "install", "--no-warn-script-location", *PACKAGES],
           progress, cancelled, .62, .82, "Ставлю пакеты", popen=popen)
    try:   # быстрый обход сетки; без него движок берёт обычный (медленнее, но работает)
        stream([py, "-m", "pip", "install", "--no-warn-script-location", "diso"],
               progress, cancelled, .82, .86, "Ускоряю", popen=popen)
    except Failed:
        pass
    if not (repo_dir() / "scripts").exists():
        archive = temp / "triposg.zip"
        fetch(REPO_ZIP, archive, progress, cancelled, .86, .95, "Скачиваю код движка")
        shutil.rmtree(repo_dir(), ignore_errors=True)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(temp / "unpacked")
        inner = next((temp / "unpacked").iterdir())
        shutil.move(str(inner), str(repo_dir()))
        archive.unlink(missing_ok=True)
    shutil.rmtree(temp, ignore_errors=True)
    stub()
    (root / "ready.json").write_text(json.dumps({"engine": "TripoSG"}), encoding="utf-8")
    progress(1.0, "Движок готов")


def stub():
    """Если быстрый обход сетки не поставился, подставляем заглушку: движок падает на нём только
    при вызове, а обычный путь работает."""
    probe = subprocess.run([str(python_exe()), "-c", "import diso"], capture_output=True,
                           creationflags=FLAGS)
    folder_ = folder() / "stubs"
    folder_.mkdir(exist_ok=True)
    target = folder_ / "diso.py"
    if probe.returncode == 0:
        target.unlink(missing_ok=True)
        return
    target.write_text("class DiffDMC:\n    def __init__(self, *a, **k):\n"
                      "        raise ImportError('diso не установлен')\n", encoding="utf-8")


# --- работа ------------------------------------------------------------------------------
def command(image, output, faces=30000):
    return [str(python_exe()), "-m", "scripts.inference_triposg", "--image-input", str(image),
            "--output-path", str(output), "--faces", str(faces)]


def from_image(image, output, progress, cancelled, popen=subprocess.Popen):
    """Картинка → GLB. Первый запуск докачивает веса (около 3 ГБ) — это видно в подписи.
    Движок пишет во временный файл с латинским именем, а потом файл переезжает на место:
    русские буквы в пути и относительные пути его иногда ломают."""
    import time
    if not ready():
        raise Failed("3D-движок не установлен")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(repo_dir()), str(folder() / "stubs")]), PYTHONIOENCODING="utf-8", HF_HUB_DISABLE_SYMLINKS_WARNING="1")
    work = folder() / "run"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    plain = work / "out.glb"
    started, log = time.time() - 2, []
    try:
        stream(command(image, plain), progress, cancelled, .05, .93, "Собираю объёмную форму",
               env=env, cwd=str(repo_dir()), popen=popen, keep=log)
    finally:
        try:
            (folder() / "last-run.log").write_text("\n".join(log), encoding="utf-8")
        except OSError:
            pass
    found = plain if plain.exists() else None
    if found is None:   # движок сохранил не туда: ищем свежий GLB рядом с кодом и в папке запуска
        fresh = [p for root in (repo_dir(), work, Path.cwd()) for p in root.glob("*.glb")
                 if p.stat().st_mtime >= started]
        found = max(fresh, key=lambda p: p.stat().st_mtime, default=None)
    if found is None:
        bad = [t for t in log if re.search(r"error|traceback|exception|cuda|memory", t, re.I)] or log
        why = "; ".join(bad[-2:])[:260]
        raise Failed("движок закончил, но файла нет" + (f": {why}" if why else "")
                     + " (полный разбор — в 3d-runtime/last-run.log)")
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(found, output)
    shutil.rmtree(work, ignore_errors=True)
    return mesh3d.load(output)
