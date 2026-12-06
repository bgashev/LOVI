"""Отдельные окна LOVI (BETA): фото, видео и звук, PDF, CDR, архивы, торренты.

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
    "archive": (".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz",
                ".cbz", ".cbr", ".iso", ".cab"),
    "torrent": (".torrent",),
}
TITLES = {"photo": "Фото", "player": "Плеер", "pdf": "PDF", "cdr": "CDR", "archive": "Архив",
          "torrent": "Торрент"}


def kind_of(path):
    if path.startswith("magnet:?"):
        return "torrent"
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
        window.load(path if path.startswith("magnet:") else os.path.abspath(path))
    return window


def prepare(host, kind):
    """Собрать окно просмотрщика заранее, не показывая: первое открытие станет мгновенным."""
    import importlib
    windows = getattr(host, "viewers", None)
    if windows is None:
        windows = {}
        if host is not None:
            host.viewers = windows
    if kind not in windows:
        windows[kind] = importlib.import_module(f".{kind}", __package__).Viewer(host)


def show_here(widget, path):
    """Открыть файл своим просмотрщиком LOVI прямо в программе (без запуска другого процесса).
    False — для этого файла нашего окна нет, пусть открывает система."""
    kind = kind_of(path)
    if kind not in ("photo", "player", "pdf") or not os.path.isfile(path):
        return False
    open_viewer(widget.window(), kind, path)
    return True
