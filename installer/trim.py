"""Убрать из собранной программы то, что в ней не нужно: лишние языки и отладочные файлы браузера Qt.

Запуск: python installer/trim.py <папка dist/LOVI или LOVI.app>"""
import sys
from pathlib import Path

KEEP = {"ru", "en-US", "en-GB"}          # en-US обязателен: на него Chromium откатывается сам
TALK = ("_ru", "_en")                    # переводы самого Qt


def extra(path: Path) -> bool:
    name, parent = path.name, path.parent.name
    if parent == "qtwebengine_locales" and path.suffix == ".pak":
        return path.stem not in KEEP
    if name == "qtwebengine_devtools_resources.pak" or name.endswith(".debug.pak"):
        return True
    return parent == "translations" and path.suffix == ".qm" and not path.stem.endswith(TALK)


def main(folder) -> float:
    saved = count = 0
    for path in sorted(Path(folder).rglob("*")):
        if not path.is_symlink() and path.is_file() and extra(path):
            saved, count = saved + path.stat().st_size, count + 1
            path.unlink()
    print(f"trim: removed {count} files, {saved / 1e6:.1f} MB")   # консоль сборки Windows не знает кириллицы
    return saved / 1e6


if __name__ == "__main__":
    main(sys.argv[1])
