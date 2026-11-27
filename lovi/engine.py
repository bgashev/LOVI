"""Скачивание: yt-dlp для видео и звука, gallery-dl для фото и каруселей."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import cookiejar

QUALITIES = [
    ("best", "Максимум"),
    ("1080", "1080p"),
    ("720", "720p"),
    ("480", "480p"),
    ("mp3", "MP3"),
]
PLATFORMS = {
    "youtube.com": "YouTube", "youtu.be": "YouTube", "instagram.com": "Instagram",
    "tiktok.com": "TikTok", "pinterest.com": "Pinterest", "pin.it": "Pinterest",
    "x.com": "X", "twitter.com": "X", "vk.com": "VK", "vk.ru": "VK",
    "vkvideo.ru": "VK", "facebook.com": "Facebook", "fb.watch": "Facebook",
    "threads.net": "Threads", "threads.com": "Threads", "reddit.com": "Reddit",
    "vimeo.com": "Vimeo", "soundcloud.com": "SoundCloud", "t.me": "Telegram",
}
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)


class Cancelled(Exception):
    pass


def find_urls(text: str) -> list:
    found = []
    for url in URL_RE.findall(text or ""):
        url = url.rstrip(".,;)]}»")
        if urlparse(url).netloc and url not in found:
            found.append(url)
    return found


def platform_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    for domain, name in PLATFORMS.items():
        if host == domain or host.endswith("." + domain):
            return name
    return host.removeprefix("www.") or "Ссылка"


PLAYLIST_LIMIT = 1000
CHANNEL_LIMIT = 300  # свежие ролики канала: весь большой канал разбирался бы минутами
CHANNEL_TABS = [("videos", "Видео"), ("shorts", "Shorts"), ("streams", "Эфиры")]


def photo_first(url: str) -> bool:
    """Ссылки, за которыми чаще прячутся фото или карусели."""
    name, path = platform_of(url), urlparse(url).path
    if name == "Instagram":
        return path.startswith("/p/")
    if name == "TikTok":
        return "/photo/" in path
    return name in ("Pinterest", "X", "Reddit")


def ffmpeg_path():
    if getattr(sys, "frozen", False):  # свой FFmpeg лежит внутри программы
        if sys.platform == "darwin":  # внутри LOVI.app
            own = Path(sys._MEIPASS) / "ffmpeg" / "ffmpeg"
        else:                         # рядом с LOVI.exe
            own = Path(sys.executable).parent / "ffmpeg" / "ffmpeg.exe"
        if own.is_file():
            return str(own)
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def deno_path():
    """Deno нужен yt-dlp для YouTube."""
    exe = "deno.exe" if os.name == "nt" else "deno"
    bundled = Path(getattr(sys, "_MEIPASS", "")) / exe
    if getattr(sys, "frozen", False) and bundled.is_file():
        return str(bundled)
    try:
        import deno
        return deno.find_deno_bin()
    except Exception:
        return shutil.which("deno")


class _Log:
    def __init__(self):
        self.errors = []

    def debug(self, msg):
        pass

    info = warning = debug

    def error(self, msg):
        self.errors.append(str(msg))


class Job:
    """Одна загрузка. on_update(dict) вызывается из рабочего потока."""

    def __init__(self, url, quality, settings, on_update, items=None, playlist=None):
        self.url, self.quality = url, quality  # best|высота|mp3|m4a|thumb|photos
        self.items = sorted(items or [])        # номера выбранных фото, с 1
        self.settings = dict(settings)
        self.on_update = on_update
        self.cancel = threading.Event()
        self.files = []
        self.playlist = playlist  # {"title", "videos": [{"n", "url", "title"}], "total"}
        self.note = ""            # что не получилось, когда остальное скачано
        self._proc = None

    def stop(self):
        self.cancel.set()
        proc = self._proc
        if proc and proc.poll() is None:
            proc.kill()

    def run(self) -> list:
        folder = Path(self.settings["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        if self.playlist:
            return self._playlist(folder)
        if self.quality == "photos":
            order = [self._gallery]
        else:
            order = [self._video]
        errors = []
        for method in order:
            if self.cancel.is_set():
                raise Cancelled()
            try:
                self.files = []
                method(folder)
                if self.cancel.is_set():
                    raise Cancelled()
                if self.files:
                    return self.files
                errors.append("файлы не найдены")
            except Cancelled:
                raise
            except Exception as exc:
                if self.cancel.is_set():
                    raise Cancelled()
                errors.append(str(exc))
        raise RuntimeError(explain(" | ".join(errors)))

    def _playlist(self, root):
        """Ролики по очереди в папку плейлиста. Сбой одного не останавливает остальные."""
        folder = root / folder_name(self.playlist.get("title"))
        folder.mkdir(parents=True, exist_ok=True)
        videos = self.playlist["videos"]
        count = len(videos)
        digits = max(2, len(str(self.playlist.get("total") or count)))
        report, errors = self.on_update, []
        try:
            for done, video in enumerate(videos):
                if self.cancel.is_set():
                    raise Cancelled()
                number, best = video["n"], [0.0]

                def send(data, mark="run", number=number, done=done, best=best):
                    best[0] = max(best[0], data.get("progress") or 0.0)
                    report({"item": number, "mark": mark, "part": best[0],
                            "step": (done + 1, count),
                            "progress": (done + (best[0] if mark == "run" else 1)) / count,
                            "state": f"Ролик {done + 1} из {count}",
                            "detail": data.get("detail", ""),
                            "speed": data.get("speed"), "eta": data.get("eta")})

                self.on_update = send
                send({})
                before = len(self.files)
                try:
                    prefix = (f"{number:0{digits}d}. "
                              if self.playlist.get("numbered", True) else "")
                    self._video(folder, video["url"], prefix)
                    if len(self.files) == before:
                        raise RuntimeError("файлы не найдены")
                    send({}, "ok")
                except Cancelled:
                    raise
                except Exception as exc:
                    if self.cancel.is_set():
                        raise Cancelled()
                    errors.append(str(exc))
                    send({}, "fail")
        finally:
            self.on_update = report
        if self.cancel.is_set():
            raise Cancelled()
        if not self.files:
            raise RuntimeError(explain(errors[0] if errors else "файлы не найдены"))
        if errors:
            self.note = f"Не скачались: {len(errors)} из {count}. {explain(errors[0])}"
        return self.files

    # --- yt-dlp -------------------------------------------------------
    def video_options(self, folder, log, prefix=""):
        suffix = f" {self.quality}p" if self.quality.isdigit() else ""
        if self.quality in ("mp3", "m4a"):
            # своё имя: конвертация не должна задеть уже скачанное видео
            suffix = f" audio-{self.quality}"
        opts = {
            # метка качества в имени: иначе 720p «уже скачан» после 1080p
            # знак % в названии папки не должен стать частью шаблона
            "outtmpl": os.path.join(str(folder).replace("%", "%%"),
                                    f"{prefix}%(title).80B [%(id).40B]{suffix}.%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True,
            "noprogress": True, "logger": log, "windowsfilenames": True,
            "retries": 5, "socket_timeout": 30,
            "progress_hooks": [self._progress], "postprocessor_hooks": [self._post],
        }
        ffmpeg = ffmpeg_path()
        if ffmpeg:
            opts["ffmpeg_location"] = ffmpeg
        deno = deno_path()
        if deno:
            opts["js_runtimes"] = {"deno": {"path": deno}}
        if self.quality in ("mp3", "m4a"):
            opts["format"] = "ba[ext=m4a]/ba/b" if self.quality == "m4a" else "ba/b"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                       "preferredcodec": self.quality, "preferredquality": "0"}]
        elif self.quality == "thumb":
            opts["skip_download"] = True
            opts["writethumbnail"] = True
            opts["postprocessors"] = [{"key": "FFmpegThumbnailsConvertor",
                                       "format": "jpg", "when": "before_dl"}]
        else:
            opts["format"] = "bv*+ba/b" if ffmpeg else "b"
            opts["merge_output_format"] = "mp4"
            # H.264 + AAC открываются в любом монтажном софте
            sort = ["vcodec:h264", "acodec:m4a"]
            if self.quality != "best":
                sort = [f"res:{self.quality}"] + sort
            else:
                sort = ["res"] + sort
            opts["format_sort"] = sort
        opts.update(cookie_options(self.settings))
        return opts

    def _video(self, folder, url=None, prefix=""):
        import yt_dlp
        log = _Log()
        with yt_dlp.YoutubeDL(self.video_options(folder, log, prefix)) as ydl:
            info = ydl.extract_info(url or self.url, download=True)
        if self.quality == "thumb":
            for thumb in (info or {}).get("thumbnails") or []:
                path = thumb.get("filepath")
                if path and os.path.isfile(path):
                    self.files.append(path)
            return
        entries = info.get("entries") if info else None
        for item in (list(entries) if entries is not None else [info]):
            for part in (item or {}).get("requested_downloads") or []:
                path = part.get("filepath")
                if path and os.path.isfile(path):
                    self.files.append(path)

    def _progress(self, data):
        if self.cancel.is_set():
            raise Cancelled()
        info = data.get("info_dict") or {}
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        update = {"title": info.get("title"), "state": "Качаю"}
        if total:
            update["progress"] = min(data.get("downloaded_bytes", 0) / total, 1.0)
        speed, eta = data.get("speed"), data.get("eta")
        parts = []
        if speed:
            parts.append(f"{speed / 1048576:.1f} МБ/с")
        if eta is not None:
            parts.append(f"ещё {int(eta)} с")
        update["detail"] = " · ".join(parts)
        update["speed"], update["eta"] = speed, eta
        self.on_update(update)

    def _post(self, data):
        if self.cancel.is_set():
            raise Cancelled()
        if data.get("status") == "started":
            self.on_update({"state": "Обрабатываю", "detail": "склейка и конвертация"})

    # --- gallery-dl ---------------------------------------------------
    def gallery_command(self, folder):
        account = highlights_of(self.url)
        if account:  # папка аккаунта, внутри по папке на каждую подборку
            extra = ["-d", str(Path(folder) / account), "-o",
                     'directory=["{highlight_title|\'Без названия\'}"]']
        else:
            extra = ["-D", str(folder)]
        if self.items:
            extra += ["--range", ",".join(map(str, self.items))]
        return gallery_command(self.settings, extra, self.url)

    def _gallery(self, folder):
        self.on_update({"state": "Качаю фото", "detail": "", "progress": None})
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        self._proc = subprocess.Popen(
            self.gallery_command(folder), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
            text=True, encoding="utf-8", errors="replace", creationflags=flags)
        if self.cancel.is_set():
            self._proc.kill()
        tail = []
        for line in self._proc.stdout:
            line = line.strip()
            path = line[2:] if line.startswith("# ") else line
            if path and os.path.isfile(path):
                self.files.append(path)
                self.on_update({"state": "Качаю фото", "title": Path(path).name,
                                "detail": f"файлов: {len(self.files)}"})
            elif line:
                tail = (tail + [line])[-4:]
        code = self._proc.wait()
        if code and not self.files:
            raise RuntimeError(" ".join(tail) or f"gallery-dl: код {code}")


def cookie_source(settings) -> str:
    """Файл cookies для выбранного способа входа (или пусто)."""
    mode = settings.get("cookies_mode")
    if mode == "file":
        return settings.get("cookies_file") or ""
    if mode == "browser" and cookiejar.path().is_file():
        return str(cookiejar.path())
    return ""


def cookie_options(settings) -> dict:
    mode = settings.get("cookies_mode")
    if mode == "firefox":
        return {"cookiesfrombrowser": ("firefox",)}
    source = cookie_source(settings)
    if source:
        # yt-dlp перезаписывает cookies, поэтому даём ему отдельную копию
        from .store import data_dir
        copy = data_dir() / f"cookies-{threading.get_ident()}.txt"
        shutil.copyfile(source, copy)
        return {"cookiefile": str(copy)}
    return {}


ENTRY = Path(__file__).resolve().parent.parent / "main.py"


def gallery_command(settings, extra, url) -> list:
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--gallery-dl"]
    else:
        cmd = [sys.executable, str(ENTRY), "--gallery-dl"]
    cmd += ["--config-ignore", *extra]
    mode = settings.get("cookies_mode")
    if mode == "firefox":
        cmd += ["--cookies-from-browser", "firefox"]
    elif cookie_source(settings):
        cmd += ["--cookies", cookie_source(settings), "-o", "cookies-update=false"]
    return cmd + ["--", url]


# --- разбор ссылки: что с ней можно сделать ---------------------------
IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "bmp", "avif", "heic"}


# --- профили: у них есть разделы -----------------------------------------
HIGHLIGHTS_LIMIT = 200


def highlights_of(url) -> str:
    """Имя аккаунта, если это ссылка на его хайлайты, иначе пусто."""
    profile = profile_of(url)
    return profile[1] if profile and profile[0] == "Instagram" and profile[2] == "highlights" else ""


SECTIONS = {
    "Instagram": [("posts", "Публикации"), ("highlights", "Хайлайты"), ("avatar", "Аватар")],
    "TikTok": [("posts", "Видео"), ("stories", "Истории"), ("avatar", "Аватар")],
}
NOT_USERS = {"p", "reel", "reels", "tv", "stories", "explore", "accounts", "direct", "share", "s"}


def profile_of(url):
    """(площадка, имя, раздел из ссылки или None), если это ссылка на профиль."""
    name = platform_of(url)
    parts = [p for p in urlparse(url).path.split("/") if p]
    if name not in SECTIONS or not 1 <= len(parts) <= 2:
        return None
    if name == "Instagram":
        user = parts[0]
        if user.lower() in NOT_USERS or not re.fullmatch(r"[\w.]+", user):
            return None
    else:
        if not re.fullmatch(r"@[\w.-]+", parts[0]):
            return None
        user = parts[0][1:]
    section = parts[1].lower() if len(parts) == 2 else None
    if section and section not in dict(SECTIONS[name]):
        return None
    return name, user, section


def probe_profile(profile, settings) -> dict:
    name, user, asked = profile
    base = (f"https://www.instagram.com/{user}/" if name == "Instagram"
            else f"https://www.tiktok.com/@{user}/")
    titles = dict(SECTIONS[name])

    def look(section):
        # TikTok разбирает каждый пост отдельно, поэтому берём меньше
        if section == "highlights":  # подборок много, и отдаются они небыстро
            return list_files(base + section + "/", settings, HIGHLIGHTS_LIMIT, 170)[0]
        limit = 30 if name == "TikTok" and section == "posts" else 60
        return list_files(base + section + "/", settings, limit)[0]

    def pack(section, items, note=""):
        headers = {"User-Agent": "Mozilla/5.0"}
        if name == "TikTok":
            headers["Referer"] = "https://www.tiktok.com/"
        reason = note or ("" if items else "Здесь пока пусто.")
        return {"kind": "photo", "url": base + section + "/", "title": "@" + user,
                "items": items, "headers": headers,
                "profile": {"platform": name, "base": base, "section": section,
                            "sections": [list(s) for s in SECTIONS[name]],
                            "note": reason, "login": NEED_LOGIN in reason}}

    section = asked or "posts"
    try:
        items = look(section)
        if items or asked:
            return pack(section, items)
        problem = ""
    except Exception as exc:
        problem = explain(str(exc))
        if asked:
            return pack(section, [], problem)
    # ссылка на профиль целиком: если публикации не открылись, покажем хотя бы аватар
    try:
        avatar = look("avatar")
    except Exception:
        avatar = []
    if not avatar:
        raise RuntimeError(problem or "файлы не найдены")
    reason = problem or "Здесь пока пусто."
    return pack("avatar", avatar, f"{titles[section]}: {reason}")


def preview_of(link, meta, image):
    """Картинка для плитки: у видео берём обложку из сведений о посте."""
    if image:
        return link
    found = [meta.get("display_url"), meta.get("thumbnail")]
    video = meta.get("video")
    if isinstance(video, dict):
        found += [video.get("cover"), video.get("originCover")]
    try:
        found.append(meta["imagePost"]["cover"]["imageURL"]["urlList"][0])
    except (KeyError, IndexError, TypeError):
        pass
    return next((x for x in found if isinstance(x, str) and x.startswith("http")), None)


def probe(url, settings) -> dict:
    """Ничего не скачивает, только узнаёт, что лежит по ссылке."""
    if playlist_of(url) or channel_of(url):
        try:
            return (probe_playlist if playlist_of(url) else probe_channel)(url, settings)
        except Exception as exc:
            raise RuntimeError(explain(str(exc))) from None
    profile = profile_of(url)
    if profile:
        return probe_profile(profile, settings)
    order = [probe_photos, probe_video] if photo_first(url) else [probe_video, probe_photos]
    errors = []
    for method in order:
        try:
            return method(url, settings)
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError(explain(" | ".join(errors)))


def playlist_of(url):
    """Номер плейлиста, если это ссылка на плейлист YouTube целиком.

    Ссылка на ролик внутри плейлиста (watch?v=...&list=...) по-прежнему качает один ролик."""
    parts = urlparse(url)
    if platform_of(url) != "YouTube" or parts.path.rstrip("/") != "/playlist":
        return None
    return parse_qs(parts.query).get("list", [None])[0]


def channel_of(url):
    """(адрес канала, раздел из ссылки или None), если это ссылка на канал YouTube."""
    address = urlparse(url)
    if platform_of(url) != "YouTube" or address.netloc.lower().endswith("youtu.be"):
        return None
    parts = [p for p in address.path.split("/") if p]
    if parts and parts[0].startswith("@") and len(parts[0]) > 1:
        size = 1
    elif len(parts) > 1 and parts[0] in ("channel", "c", "user"):
        size = 2
    else:
        return None
    tab = parts[size] if len(parts) > size else None
    known = dict(CHANNEL_TABS)
    return ("https://www.youtube.com/" + "/".join(parts[:size]), tab if tab in known else None)


def folder_name(title) -> str:
    """Название плейлиста, годное для имени папки в Windows."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(title or ""))
    name = " ".join(name.split())[:80].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        name = "_" + name
    return name or "Плейлист"


DEAD_TITLES = ("[Private video]", "[Deleted video]", "[Unavailable video]")


def probe_playlist(url, settings) -> dict:
    return describe_playlist(url, flat_list(url, settings, PLAYLIST_LIMIT))


def probe_channel(url, settings) -> dict:
    """Раздел канала. Без раздела в ссылке берётся первый, где что-то есть."""
    base, asked = channel_of(url)
    found = None
    for tab, _ in ([(asked, "")] if asked else CHANNEL_TABS):
        try:
            info = flat_list(f"{base}/{tab}", settings, CHANNEL_LIMIT)
        except Exception as exc:
            if "does not have a" not in str(exc):
                raise
            info = {}
        found = describe_channel(base, tab, info)
        if found["items"]:
            return found
    if not asked:
        raise RuntimeError("На этом канале пока нет роликов.")
    return found


def flat_list(url, settings, limit) -> dict:
    """Только перечень роликов, без разбора каждого."""
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": _Log(),
            "extract_flat": "in_playlist", "playlistend": limit, "socket_timeout": 30}
    deno = deno_path()
    if deno:
        opts["js_runtimes"] = {"deno": {"path": deno}}
    opts.update(cookie_options(settings))
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False) or {}


def describe_channel(base, tab, info) -> dict:
    name = str(info.get("channel") or info.get("uploader") or "").strip()
    if not name:
        name = unquote(base.rsplit("/", 1)[-1]).lstrip("@")
    items = list_items(info)
    live = [item for item in items if not item["dead"]]
    return {"kind": "playlist", "url": f"{base}/{tab}", "title": name,
            "channel": {"base": base, "tab": tab, "full": len(items) >= CHANNEL_LIMIT},
            "items": items, "aspect": 16 / 9, "headers": {}, "thumb": big_thumb(live)}


def big_thumb(live):
    return live[0]["thumb"].replace("mqdefault", "hqdefault") if live else ""


def list_items(info) -> list:
    items = []
    for number, entry in enumerate(info.get("entries") or [], 1):
        entry = entry or {}
        ident = str(entry.get("id") or "")
        title = str(entry.get("title") or "")
        note = ""
        if not ident or title in DEAD_TITLES:
            note, title = "удалено или скрыто автором", "Видео недоступно"
        elif entry.get("live_status") in ("is_live", "is_upcoming"):
            note = ("эфир ещё идёт" if entry["live_status"] == "is_live"
                    else "эфир ещё не начался")
        dead = bool(note)
        items.append({
            "n": number, "dead": dead, "note": note, "title": title or "Без названия",
            "url": entry.get("url") or f"https://www.youtube.com/watch?v={ident}",
            "duration": int(entry.get("duration") or 0),
            "thumb": "" if dead else f"https://i.ytimg.com/vi/{ident}/mqdefault.jpg"})
    return items


def describe_playlist(url, info) -> dict:
    items = list_items(info)
    live = [item for item in items if not item["dead"]]
    if not live:
        raise RuntimeError("В этом плейлисте нет доступных роликов.")
    return {"kind": "playlist", "url": url, "title": str(info.get("title") or "Плейлист"),
            "items": items, "aspect": 16 / 9, "headers": {},
            "thumb": big_thumb(live)}


def probe_video(url, settings) -> dict:
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": _Log(),
            "noplaylist": True, "extract_flat": "in_playlist", "socket_timeout": 30}
    deno = deno_path()
    if deno:
        opts["js_runtimes"] = {"deno": {"path": deno}}
    opts.update(cookie_options(settings))
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not info:
        raise RuntimeError("файлы не найдены")
    if info.get("_type") == "playlist" or info.get("entries") is not None:
        raise RuntimeError("Это подборка. Дай ссылку на один пост или видео.")
    if str(info.get("ext", "")).lower() in IMAGE_EXT:
        raise RuntimeError("это картинка")
    return describe_video(url, info)


def describe_video(url, info) -> dict:
    formats = info.get("formats") or [info]
    duration = info.get("duration")

    def size(item):
        value = item.get("filesize") or item.get("filesize_approx")
        if not value and item.get("tbr") and duration:
            value = item["tbr"] * 125 * duration
        return value or 0

    audio = max((size(f) for f in formats if f.get("vcodec") == "none"), default=0)
    sizes = {}
    for item in formats:
        if item.get("vcodec") == "none":
            continue
        sides = [v for v in (item.get("width"), item.get("height")) if v]
        if not sides:
            continue
        res, total = min(sides), size(item)
        if total and item.get("acodec") == "none":
            total += audio
        sizes[res] = max(sizes.get(res, 0), total)
    choices = []
    if sizes:
        top = max(sizes)
        picked = [top] + [r for r in (2160, 1440, 1080, 720, 480, 360) if r < top and r in sizes]
        for index, res in enumerate(picked[:6]):
            # максимум качаем без ограничения, остальное по высоте
            key = "best" if index == 0 else str(res)
            choices.append((key, f"{res}p", sizes[res]))
    has_audio = any(f.get("acodec") != "none" for f in formats)
    # пропорции самой крупной картинки: по ним строится превью
    frames = [(f["width"], f["height"]) for f in formats + [info]
              if f.get("vcodec") != "none" and f.get("width") and f.get("height")]
    frame = max(frames, key=lambda s: s[0] * s[1]) if frames else None
    return {"kind": "video", "aspect": frame[0] / frame[1] if frame else None, "url": url, "title": info.get("title") or platform_of(url),
            "duration": duration, "thumb": info.get("thumbnail"),
            "headers": info.get("http_headers") or {},
            "qualities": choices or [("best", "Максимум", 0)], "audio": has_audio,
            "audio_size": audio}


def list_files(url, settings, limit=60, wait=90):
    """(файлы, название) по ссылке через gallery-dl, без скачивания."""
    cmd = gallery_command(settings, ["-J", "--range", f"1-{limit}"], url)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    result = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, env=env,
                            encoding="utf-8", errors="replace", timeout=wait,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    start = result.stdout.find("[")
    if start < 0:
        raise RuntimeError(result.stderr.strip()[-300:] or "файлы не найдены")
    messages = json.loads(result.stdout[start:])
    items, title, errors = [], "", []
    for message in messages:
        if message[0] == -1:
            errors.append(str(message[-1].get("message") or message[-1].get("error")))
        if message[0] != 3:
            continue
        link, meta = message[1], message[2]
        ext = str(meta.get("extension") or "").lower()
        image = ext in IMAGE_EXT and link.startswith("http")
        item = {"url": preview_of(link, meta, image), "video": not image}
        if meta.get("highlight_title"):
            item["group"] = str(meta["highlight_title"])
        items.append(item)
        for key in ("title", "description", "content", "filename"):
            if not title and isinstance(meta.get(key), str) and meta[key].strip():
                title = " ".join(meta[key].split())[:120]
    if not items and (errors or "[error]" in result.stderr):
        raise RuntimeError(" ".join(errors) or result.stderr.strip()[-300:])
    return items, title


def probe_photos(url, settings) -> dict:
    items, title = list_files(url, settings)
    if not items:
        raise RuntimeError("файлы не найдены")
    if len(items) == 1 and items[0]["video"]:
        raise RuntimeError("это одно видео")
    return {"kind": "photo", "url": url, "title": title or platform_of(url), "items": items,
            "headers": {}}


def fetch_image(url, headers=None) -> bytes:
    """Байты превью; ошибки не важны, вернём пусто."""
    if not url or urlparse(url).scheme not in ("http", "https"):
        return b""
    try:
        request = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(12_000_001)
        return data if len(data) <= 12_000_000 else b""
    except Exception:
        return b""


NEED_LOGIN = "Площадка просит вход в аккаунт."


def explain(error: str) -> str:
    """Переводит техническую ошибку на человеческий."""
    low = error.lower()
    # так Instagram отвечает гостю или после частых запросов, даже если профиль открыт
    if "requested user could not be found" in low:
        return f"{NEED_LOGIN} Или попробуй позже."
    rules = [
        (("login", "log in", "sign in", "cookies", "rate-limit", "private", "authoriz"),
         NEED_LOGIN),
        (("unsupported url",), "Эта ссылка не поддерживается."),
        (("http error 404", "not found", "unavailable", "removed"),
         "Пост удалён, скрыт или ссылка неверная."),
        (("403", "forbidden"), "Площадка отказала. Нажми «Обновить загрузчики»."),
        (("timed out", "connection", "resolve", "getaddrinfo"),
         "Нет связи с сайтом. Проверь интернет или VPN."),
    ]
    for keys, message in rules:
        if any(key in low for key in keys):
            return message
    if "это подборка" in low:
        return "Это подборка. Дай ссылку на один пост или видео."
    clean = re.sub(r"\x1b\[[0-9;]*m", "", error).replace("ERROR: ", "")
    return clean[:160]
