"""Что сейчас впереди: видео или плеер. По этому Visor сам включает «Пульт». Windows и macOS."""
import ctypes
import sys

AVAILABLE = sys.platform in ("win32", "darwin")
PLAYERS = {"vlc", "potplayer", "potplayermini", "potplayermini64", "mpc-hc", "mpc-hc64", "mpc-be64", "mpv", "wmplayer",
           "kmplayer", "gom", "video.ui", "microsoft.media.player", "kinopoisk", "iina", "quicktime player", "tv"}
# «Название - YouTube - Браузер» — это ролик; главная («YouTube - Браузер») остаётся с курсором
PAGES = (" - youtube", "youtube music", "netflix", "кинопоиск", " - twitch", "vk видео", "rutube")


def watching(title, program):
    """Смотрят ли видео: по заголовку окна и имени программы без «.exe»."""
    low = (title or "").lower()
    return (program or "").lower() in PLAYERS or any(mark in low for mark in PAGES)


def front():
    """(заголовок, программа) окна впереди; ("", "") — не вышло узнать."""
    if not AVAILABLE:
        return "", ""
    if sys.platform == "darwin":
        from .. import macwin
        return macwin.front()
    try:
        from ..hotkey import system
        window = system.front()
        if not window:
            return "", ""
        title = ctypes.create_unicode_buffer(300)
        system.user.GetWindowTextW(window, title, 300)
        return title.value, system.owner(window)
    except Exception:               # окно закрылось на лету или система не дала
        return "", ""
