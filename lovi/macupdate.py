"""Обновление на Mac: берём LOVI.app из скачанного образа и подменяем себя после выхода."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MOVE_FIRST = "Перетащи LOVI в папку «Программы», открой оттуда и обнови ещё раз."

# ждёт выхода программы, меняет старую на новую; не вышло: возвращает старую и открывает образ
SWAP = r"""
pid="$1"; app="$2"; new="$3"; image="$4"; how="$5"; old="$app.old"
tries=0
while kill -0 "$pid" 2>/dev/null; do
  tries=$((tries+1))
  if [ "$tries" -gt 300 ]; then kill -9 "$pid" 2>/dev/null; fi
  sleep 0.2
done
rm -rf "$old"
if mv "$app" "$old" && mv "$new" "$app"; then
  rm -rf "$old"
else
  if [ ! -d "$app" ]; then mv "$old" "$app"; fi
  rm -rf "$new"
  if [ "$how" = window ]; then open "$image"; fi
fi
case "$how" in
  tray) open -g -n "$app" --args --tray ;;
  window) open -n "$app" ;;
esac
"""


def bundle(executable=None) -> Path:
    """Папка LOVI.app, из которой мы запущены."""
    for parent in Path(executable or sys.executable).resolve().parents:
        if parent.suffix == ".app":
            return parent
    raise RuntimeError("LOVI запущена не из приложения.")


def movable(app: Path) -> bool:
    """Нельзя обновиться, пока программа открыта прямо из образа или из карантинной копии."""
    text = app.as_posix()
    return ("/AppTranslocation/" not in text and not text.startswith("/Volumes/")
            and os.access(app.parent, os.W_OK))


def _run(*command):
    result = subprocess.run(command, capture_output=True, text=True, errors="replace",
                            stdin=subprocess.DEVNULL, timeout=600)
    if result.returncode:
        raise RuntimeError(f"{command[0]}: {result.stderr.strip()[-120:]}")


def install(image, relaunch=None) -> None:
    app = bundle()
    if not movable(app):
        raise RuntimeError(MOVE_FIRST)
    fresh = app.with_name(f".{app.stem}-new.app")
    shutil.rmtree(fresh, ignore_errors=True)
    mount = tempfile.mkdtemp(prefix="lovi-image-")
    _run("hdiutil", "attach", str(image), "-nobrowse", "-readonly", "-noautoopen",
         "-mountpoint", mount)
    try:
        _run("ditto", str(Path(mount) / "LOVI.app"), str(fresh))
        _run("codesign", "--verify", "--deep", str(fresh))  # копия цела
    except Exception:
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    finally:
        subprocess.run(["hdiutil", "detach", mount, "-force"], capture_output=True)
    subprocess.Popen(["/bin/sh", "-c", SWAP, "lovi-update", str(os.getpid()), str(app),
                      str(fresh), str(image), "window" if relaunch is None else relaunch],
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
