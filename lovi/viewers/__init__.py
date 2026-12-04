"""Просмотрщики LOVI (ALFA): фото, видео и звук, PDF, CDR.

Лёгкие отдельные окна, чтобы открывать ими файлы по умолчанию. Этот модуль не тянет Qt:
его читает и запуск программы, и меню Проводника."""
import os

KINDS = {
    "photo": (".jpg", ".jpeg", ".jfif", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff",
              ".heic", ".heif", ".avif", ".ico", ".svg"),
    "player": (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".wmv", ".flv", ".mpg", ".mpeg",
               ".ts", ".m2ts", ".mts", ".3gp", ".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg",
               ".opus", ".wma", ".aif", ".aiff"),
    "pdf": (".pdf",),
    "cdr": (".cdr", ".cdt", ".cmx"),
}
TITLES = {"photo": "Фото", "player": "Плеер", "pdf": "PDF", "cdr": "CDR"}


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    return next((kind for kind, found in KINDS.items() if ext in found), None)


def open_viewer(host, kind, path=None):
    """Окно просмотрщика (по одному на вид). host: главное окно LOVI или None."""
    import importlib
    windows = getattr(host, "viewers", None)
    if windows is None:
        windows = {}
        if host is not None:
            host.viewers = windows
    window = windows.get(kind)
    if window is None:
        module = importlib.import_module(f".{kind}", __package__)
        window = windows[kind] = module.Viewer(host)
    window.present()
    if path:
        window.load(os.path.abspath(path))
    return window
