"""Скачивание: yt-dlp для видео и звука, gallery-dl для фото и каруселей."""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import cookiejar, journal, links, subs, telegram, threads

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
# звук: формат и битрейты (сверху лучшие). Качество в загрузке: "mp3-320", "flac", "orig"
AUDIO_FORMATS = [("orig", "Оригинал"), ("mp3", "MP3"), ("m4a", "M4A"),
                 ("flac", "FLAC"), ("wav", "WAV")]
AUDIO_RATES = {"mp3": ["320", "256", "v0", "192", "128"],
               "m4a": ["auto", "256", "192", "128"]}
RATE_DEFAULT = {"mp3": "v0", "m4a": "auto"}  # прежнее поведение MP3 и M4A
KBPS = {"mp3-v0": 240, "mp3": 240, "flac": 900, "wav": 1536}


def split_audio(quality):
    """(формат, битрейт) из строки качества; не звук даёт ("", "")."""
    name, _, rate = str(quality).partition("-")
    if name not in dict(AUDIO_FORMATS):
        return "", ""
    return name, rate or RATE_DEFAULT.get(name, "")


def join_audio(name, rate=""):
    """Обратно в строку качества. Настройки по умолчанию пишутся коротко: mp3, m4a."""
    if name not in AUDIO_RATES or rate not in AUDIO_RATES[name] or rate == RATE_DEFAULT[name]:
        return name
    return f"{name}-{rate}"


def audio_size(quality, duration, source=0):
    """Примерный вес в байтах; source — вес родной дорожки. 0, если неизвестен."""
    name, rate = split_audio(quality)
    if rate.isdigit():
        return int(rate) * 125 * (duration or 0)
    if name == "orig" or name == "m4a":
        return source
    return KBPS.get(join_audio(name, rate), KBPS.get(f"{name}-{rate}", 0)) * 125 * (duration or 0)


# видео: качество и контейнер. "1080" — это MP4, остальное пишется "1080.mkv"
VIDEO_FORMATS = [("mp4", "MP4"), ("mkv", "MKV"), ("webm", "WEBM"), ("mov", "MOV")]
RESOLUTIONS = (2160, 1440, 1080, 720, 480, 360, 240, 144)
THUMBS = [("thumb", "JPG"), ("thumb-png", "PNG"), ("thumb-webp", "WEBP"),
          ("thumb-orig", "Оригинал")]


def split_video(quality):
    """(высота или best, контейнер) из строки качества; не видео даёт ("", "")."""
    res, _, name = str(quality).partition(".")
    if res != "best" and not res.isdigit():
        return "", ""
    return res, name if name in dict(VIDEO_FORMATS) else "mp4"


def join_video(res, name="mp4"):
    return res if name == "mp4" or name not in dict(VIDEO_FORMATS) else f"{res}.{name}"


URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)


class Cancelled(Exception):
    pass


class Failure(RuntimeError):
    """Понятная человеку ошибка; stale — похоже, загрузчик устарел."""

    def __init__(self, message, stale=False):
        super().__init__(message)
        self.stale = stale


# так выглядят поломки после изменений на площадке (вход, сеть и 404 сюда не входят)
STALE_SIGNS = ("unable to extract", "http error 403", "403 forbidden", "signature",
               "nsig", "failed to parse", "failed to extract", "please report this issue",
               "latest version", "requested format is not available", "no video formats found")


def failure(raw: str) -> Failure:
    message = explain(raw)
    low = raw.lower()
    network = ("timed out", "getaddrinfo", "failed to resolve", "connection")
    stale = (message != NEED_LOGIN and any(sign in low for sign in STALE_SIGNS)
             and not any(sign in low for sign in network))
    return Failure(message, stale)


class Gate:
    """Не даёт менять загрузчики, пока ими кто-то пользуется."""

    def __init__(self):
        self.users = 0
        self._lock = threading.Lock()

    @contextlib.contextmanager
    def use(self):
        with self._lock:
            self.users += 1
        try:
            yield
        finally:
            with self._lock:
                self.users -= 1

    def alone(self, action) -> bool:
        """Выполняет action, только если никого нет; новые подождут."""
        with self._lock:
            if self.users:
                return False
            action()
            return True


gate = Gate()


def find_urls(text: str) -> list:
    """Ссылки из текста: и без https://, и мобильные, и с метками слежки — в общем виде."""
    return links.find(text)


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


_running = threading.local()  # какая загрузка сейчас идёт в этом потоке


def _track_ffmpeg():
    """Один раз подменяем запуск ffmpeg внутри yt-dlp, чтобы знать его процесс."""
    from yt_dlp.downloader import external
    if getattr(external.Popen, "lovi", False):
        return
    original = external.Popen

    class Tracked(original):
        lovi = True

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            job = getattr(_running, "job", None)
            if job:
                job._proc = self
                if job.cancel.is_set():
                    self.kill()

    external.Popen = Tracked


def read_progress(path):
    """(секунд готово, байт записано) из отчёта ffmpeg -progress."""
    try:
        with open(path, "rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(stream.tell() - 600, 0))
            tail = stream.read().decode("ascii", "replace")
    except OSError:
        return None, 0
    values = dict(line.split("=", 1) for line in tail.splitlines() if "=" in line)
    try:
        return int(values["out_time_us"]) / 1e6, int(values.get("total_size") or 0)
    except (KeyError, ValueError):
        return None, 0


def clock_name(seconds):
    """«2.10» или «1.02.03» для имени файла."""
    hours, rest = divmod(int(seconds), 3600)
    minutes, seconds = divmod(rest, 60)
    return (f"{hours}.{minutes:02d}" if hours else str(minutes)) + f".{seconds:02d}"


class Job:
    """Одна загрузка. on_update(dict) вызывается из рабочего потока."""

    def __init__(self, url, quality, settings, on_update, items=None, playlist=None, cut=None):
        self.url, self.quality = url, quality  # best|высота|звук (см. split_audio)|thumb|photos
        self.items = sorted(items or [])        # номера выбранных фото, с 1
        self.settings = dict(settings)
        self.on_update = on_update
        self.cancel = threading.Event()
        self.files = []
        self.playlist = playlist  # {"title", "videos": [{"n", "url", "title"}], "total"}
        self.note = ""            # что не получилось, когда остальное скачано
        self._proc = None
        # [с, по] в секундах: скачать только кусок одного ролика (звук или видео)
        media = not (playlist or quality.startswith(("thumb", "photos", "sub:")))
        self.cut = (int(cut[0]), int(cut[1])) if cut and media else None
        self.progress_file = ""

    def stop(self):
        self.cancel.set()
        proc = self._proc
        if proc and proc.poll() is None:
            proc.kill()

    def run(self) -> list:
        with gate.use():
            return self._run()

    def _run(self) -> list:
        folder = Path(self.settings["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        if self.playlist:
            return self._playlist(folder)
        if telegram.post_of(self.url):
            order = [self._telegram]
        elif threads.post_of(self.url):
            order = [self._threads]
        elif self.quality == "photos":
            order = [self._gallery]
        elif subs.split_quality(self.quality)[0]:
            order = [self._subtitles]
        else:
            order = [self._video]
        errors = []
        self.stable = False
        for method in order:                          # список может расти: обрыв защиты повторяем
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
                if "ssl" in str(exc).lower() and method == self._video and order.count(self._video) < 3:
                    # сначала просто ещё раз, потом другим защищённым соединением (как у браузера)
                    self.stable = order.count(self._video) == 2
                    order.append(method)
                    self.cancel.wait(1.5)
                    continue
                errors.append(str(exc))
        raise failure(" | ".join(errors))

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
                            "speed": data.get("speed"), "eta": data.get("eta"),
                            "bytes": data.get("bytes")})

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
            raise failure(errors[0] if errors else "файлы не найдены")
        if errors:
            self.note = f"Не скачались: {len(errors)} из {count}. {explain(errors[0])}"
        return self.files

    # --- Telegram -----------------------------------------------------
    def _telegram(self, folder):
        post = telegram.post_of(self.url)
        self.on_update({"state": "Качаю", "detail": "", "progress": None})
        items, _, lost = telegram_post(post, self.settings)
        wanted = [(n, item) for n, item in enumerate(items, 1)
                  if not self.items or n in self.items]
        with open_url(self.settings) as ydl:
            from yt_dlp.networking import Request
            for done, (number, item) in enumerate(wanted):
                target = Path(folder) / telegram.file_name(post, number, item)
                part = target.with_name(target.name + ".part")
                try:
                    with ydl.urlopen(Request(item["link"])) as answer, open(part, "wb") as out:
                        total, got = int(answer.headers.get("Content-Length") or 0), 0
                        while chunk := answer.read(262144):
                            if self.cancel.is_set():
                                raise Cancelled()
                            out.write(chunk)
                            got += len(chunk)
                            share = min(got / total, 1.0) if total else 0.0
                            self.on_update({"state": "Качаю", "title": target.name,
                                            "progress": (done + share) / len(wanted),
                                            "detail": f"файл {done + 1} из {len(wanted)}",
                                            "bytes": got})
                    os.replace(part, target)
                finally:
                    part.unlink(missing_ok=True)
                self.files.append(str(target))
        if lost:
            self.note = telegram.TOO_BIG

    # --- Threads ------------------------------------------------------
    def _threads(self, folder):
        post = threads.post_of(self.url)
        self.on_update({"state": "Качаю", "detail": "", "progress": None})
        items, _ = threads_post(post, self.settings)
        wanted = [(n, item) for n, item in enumerate(items, 1)
                  if not self.items or n in self.items]
        from yt_dlp.networking import Request
        with open_url(self.settings) as ydl:
            for done, (number, item) in enumerate(wanted):
                if self.cancel.is_set():
                    raise Cancelled()
                target = Path(folder) / threads.file_name(post, number, item)
                part = target.with_name(target.name + ".part")
                try:
                    with ydl.urlopen(Request(item["link"], headers={"User-Agent": threads.AGENT})) \
                            as answer, open(part, "wb") as out:
                        total, got = int(answer.headers.get("Content-Length") or 0), 0
                        while chunk := answer.read(262144):
                            if self.cancel.is_set():
                                raise Cancelled()
                            out.write(chunk)
                            got += len(chunk)
                            share = min(got / total, 1.0) if total else 0.0
                            self.on_update({"state": "Качаю", "title": target.name,
                                            "progress": (done + share) / len(wanted),
                                            "detail": f"файл {done + 1} из {len(wanted)}",
                                            "bytes": got})
                    os.replace(part, target)
                finally:
                    part.unlink(missing_ok=True)
                self.files.append(str(target))

    # --- yt-dlp -------------------------------------------------------
    def video_options(self, folder, log, prefix=""):
        res, box = split_video(self.quality)
        suffix = f" {res}p" if res.isdigit() else ""
        if box not in ("", "mp4"):
            # своё имя: перепаковка не должна задеть уже скачанный MP4
            suffix += f" {box}"
        if self.quality.startswith("thumb-"):
            suffix = " cover-" + self.quality[6:]
        audio, rate = split_audio(self.quality)
        if audio:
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
        if getattr(self, "stable", False):
            target = browser_target()
            if target:
                opts["impersonate"] = target
        deno = deno_path()
        if deno:
            opts["js_runtimes"] = {"deno": {"path": deno}}
        if audio:
            if audio == "m4a" and rate == "auto":
                opts["format"] = "ba[ext=m4a]/ba/b"
            elif audio == "m4a":  # другой источник, иначе ffmpeg просто скопирует AAC
                opts["format"] = "ba[ext=webm]/ba/b"
            else:
                opts["format"] = "ba/b"
            opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                # best: дорожка вынимается без перекодирования
                "preferredcodec": "best" if audio == "orig" else audio,
                "preferredquality": rate if rate.isdigit() else "0"}]
        elif self.quality.startswith("thumb"):
            opts["skip_download"] = True
            opts["writethumbnail"] = True
            kind = self.quality.partition("-")[2] or "jpg"
            if kind != "orig":
                opts["postprocessors"] = [{"key": "FFmpegThumbnailsConvertor",
                                           "format": kind, "when": "before_dl"}]
        else:
            opts["format"] = "bv*+ba/b" if ffmpeg else "b"
            box = box or "mp4"
            order = [f"res:{res}" if res.isdigit() else "res"]
            if box == "webm":  # свои дорожки VP9 и Opus; если их нет, берём что есть
                opts["format"] = "bv*[ext=webm]+ba[ext=webm]/b[ext=webm]/" + opts["format"]
                opts["merge_output_format"] = "webm/mkv"
                opts["format_sort"] = order + ["vcodec:vp9", "acodec:opus"]
            else:
                opts["merge_output_format"] = box
                # H.264 + AAC открываются в любом монтажном софте; для MOV кодек важнее высоты
                opts["format_sort"] = (["vcodec:h264"] + order if box == "mov"
                                       else order + ["vcodec:h264"]) + ["acodec:m4a"]
                if box != "mp4" and ffmpeg:
                    opts["postprocessors"] = [{"key": "FFmpegVideoRemuxer",
                                               "preferedformat": box}]
        if self.cut:
            self._cut_options(opts, ffmpeg)
        opts.update(cookie_options(self.settings))
        return opts

    def _cut_options(self, opts, ffmpeg):
        """Кусок качает сам ffmpeg: только нужное место, без перекодирования."""
        if not ffmpeg:
            raise RuntimeError("Для фрагмента нужен ffmpeg: обнови загрузчики в настройках.")
        from yt_dlp.utils import download_range_func
        mark = "-".join(clock_name(value) for value in self.cut)
        opts["outtmpl"] = opts["outtmpl"].replace(".%(ext)s", f" [{mark}].%(ext)s")
        opts["download_ranges"] = download_range_func(None, [self.cut])

    @contextlib.contextmanager
    def _watch_cut(self, options):
        """Пока ffmpeg вырезает кусок, yt-dlp молчит: сами читаем его отчёт о ходе
        и держим сам процесс, чтобы «Отмена» остановила его сразу."""
        if not self.cut:
            yield
            return
        handle, self.progress_file = tempfile.mkstemp(suffix=".progress")
        os.close(handle)
        options["external_downloader_args"] = {"ffmpeg_o": ["-progress", self.progress_file]}
        _track_ffmpeg()
        _running.job = self
        # заранее: yt-dlp переписывает шаблон имени внутри options
        folder = os.path.dirname(options["outtmpl"]).replace("%%", "%")
        done = threading.Event()
        length = self.cut[1] - self.cut[0]

        def watch():
            while not done.wait(.3):
                seconds, size = read_progress(self.progress_file)
                if seconds is None:
                    continue
                self.on_update({"state": "Качаю фрагмент", "bytes": size,
                                "progress": min(max(seconds / length, 0.0), .99),
                                "detail": f"{int(min(seconds, length))} из {length} с"})

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            done.set()
            watcher.join(2)
            _running.job = None
            with contextlib.suppress(OSError):
                os.remove(self.progress_file)
            self.progress_file = ""
            if self.cancel.is_set():  # обрывок куска не докачать: убираем
                mark = "[" + "-".join(clock_name(value) for value in self.cut) + "]"
                with contextlib.suppress(OSError):
                    for name in os.listdir(folder):
                        if mark in name and name.endswith(".part"):
                            os.remove(os.path.join(folder, name))

    def _video(self, folder, url=None, prefix="", suffix=""):
        import yt_dlp
        log = _Log()
        options = self.video_options(folder, log, prefix)
        if suffix:  # своё имя, чтобы не задеть уже скачанное видео
            options["outtmpl"] = options["outtmpl"].replace(".%(ext)s", f"{suffix}.%(ext)s")
        with self._watch_cut(options), yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url or self.url, download=True)
        if self.quality.startswith("thumb"):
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

    # --- субтитры -----------------------------------------------------
    def _subtitles(self, folder):
        """Файл субтитров или видео с дорожкой внутри."""
        kind, code = subs.split_quality(self.quality)
        label = re.sub(r"[^\w-]", "", code) or "sub"
        if kind == "in":
            ffmpeg = ffmpeg_path()
            if not ffmpeg:
                raise RuntimeError("Для субтитров в видео нужен FFmpeg.")
        with tempfile.TemporaryDirectory(prefix="lovi-sub-") as temp:
            cues, name = self._fetch_cues(temp, code)
            if kind != "in":
                target = Path(folder) / f"{name}.{label}.{kind}"
                # BOM: монтажные программы и Блокнот иначе путают кириллицу
                target.write_text(subs.render(cues, kind), newline="\n",
                                  encoding="utf-8" if kind == "vtt" else "utf-8-sig")
                self.files = [str(target)]
                return
            track = Path(temp) / "track.srt"
            track.write_text(subs.render(cues, "srt"), encoding="utf-8")
            wanted, self.quality = self.quality, str(self.settings.get("quality") or "best")
            try:
                self._video(folder, suffix=f" sub-{label}")
            finally:
                self.quality = wanted
            if not self.files:
                return
            self.on_update({"state": "Вшиваю субтитры", "detail": ""})
            video = Path(self.files[0])
            mp4 = video.suffix.lower() in (".mp4", ".m4v", ".mov")
            result = video if mp4 else video.with_suffix(".mkv")
            made = video.with_name(f"{video.stem}.lovi-tmp{result.suffix}")
            command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(video), "-i", str(track),
                       "-map", "0:v?", "-map", "0:a?", "-map", "1:0", "-c", "copy",
                       "-c:s", "mov_text" if mp4 else "srt", "-metadata:s:s:0",
                       f"language={subs.ISO3.get(subs.base(code), 'und')}",
                       "-disposition:s:0", "default", str(made)]
            try:
                self._proc = subprocess.Popen(
                    command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if self.cancel.is_set():
                    self._proc.kill()
                error = self._proc.communicate()[1]
                if self.cancel.is_set():
                    raise Cancelled()
                if self._proc.returncode:
                    raise RuntimeError("Не получилось вшить субтитры: "
                                       + error.decode("utf-8", "replace")[-200:])
                os.replace(made, result)
            finally:
                made.unlink(missing_ok=True)
            if result != video:
                video.unlink(missing_ok=True)
            self.files = [str(result)]

    def _fetch_cues(self, temp, code):
        """Скачивает дорожку во временную папку: (реплики, имя ролика для файла)."""
        import yt_dlp
        opts = self.video_options(temp, _Log())
        opts.update({"skip_download": True, "writesubtitles": True, "writeautomaticsub": True,
                     "subtitleslangs": [re.escape(code)], "subtitlesformat": "vtt/srt/best",
                     "outtmpl": os.path.join(temp.replace("%", "%%"),
                                             "%(title).80B [%(id).40B].%(ext)s")})
        opts.pop("postprocessors", None)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(self.url, download=True)
        entry = ((info or {}).get("requested_subtitles") or {}).get(code) or {}
        path = entry.get("filepath")
        if not path or not os.path.isfile(path):
            raise RuntimeError("Субтитры на этом языке получить не удалось.")
        cues = subs.parse(Path(path).read_text(encoding="utf-8", errors="replace"))
        if not cues:
            raise RuntimeError("В субтитрах пусто.")
        return cues, Path(path).name[:-len(f".{code}.{entry.get('ext', 'vtt')}")]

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
        update["bytes"] = data.get("downloaded_bytes")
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


def gallery_command(settings, extra, url) -> list:
    from . import roles
    cmd = roles.command("loader", "--gallery-dl", "--config-ignore", *extra)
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
    url = expand(links.normalize(url), settings)
    found = threads.post_of(url)
    if found:
        items, title = threads_post(found, settings)
        return {"kind": "photo", "url": url, "title": title, "headers": {},
                "items": [{"url": item["thumb"], "video": item["video"]} for item in items]}
    post = telegram.post_of(url)
    if post:
        items, title, _ = telegram_post(post, settings)
        return {"kind": "photo", "url": url, "title": title, "headers": {},
                "items": [{"url": item["thumb"], "video": item["video"]} for item in items]}
    if playlist_of(url) or channel_of(url):
        try:
            return (probe_playlist if playlist_of(url) else probe_channel)(url, settings)
        except Exception as exc:
            raise failure(str(exc)) from None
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
    # второй способ на ссылке с видео честно отвечает «не поддерживается» и заслонял настоящую причину
    useful = [e for e in errors if "unsupported url" not in e.lower()] or errors
    raise failure(" | ".join(useful))


def open_url(settings):
    """yt-dlp как простой качальщик: свои сертификаты и сетевые настройки."""
    import yt_dlp
    return yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "logger": _Log(),
                             "socket_timeout": 30})


def telegram_post(post, settings):
    from yt_dlp.networking import Request
    try:
        with open_url(settings) as ydl:
            page = ydl.urlopen(Request(telegram.page_address(post))).read(3_000_000)
    except Exception as exc:
        raise failure(str(exc)) from None
    try:
        return telegram.read(page.decode("utf-8", "replace"), post)
    except ValueError as exc:
        raise Failure(str(exc)) from None


def threads_post(post, settings):
    """Медиа поста Threads со страницы поста."""
    from yt_dlp.networking import Request
    try:
        with open_url(settings) as ydl:
            page = ydl.urlopen(Request(threads.page_address(post),
                                       headers={"User-Agent": threads.AGENT})).read(6_000_000)
    except Exception as exc:
        raise failure(str(exc)) from None
    try:
        return threads.read(page.decode("utf-8", "replace"), post)
    except ValueError as exc:
        raise Failure(str(exc)) from None


def expand(url, settings):
    """Короткие ссылки «поделиться» (instagram.com/share/…, pin.it) — в настоящий адрес."""
    if not links.needs_resolve(url):
        return url
    from yt_dlp.networking import Request
    try:
        ydl = open_url(settings)
    except Exception:
        return url
    with ydl:
        return links.resolve(url, lambda address: ydl.urlopen(Request(address)))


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
    with gate.use(), yt_dlp.YoutubeDL(opts) as ydl:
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
    found = describe_video(url, info)
    found["subs"] = subs.tracks(info)
    return found


CODECS = (("H.264", ("avc", "h264")), ("H.265", ("hvc", "hev", "h265")), ("VP9", ("vp9", "vp09")),
          ("AV1", ("av01", "av1")))  # по порядку, в каком их выбирает загрузка в MP4 и MKV


def codec_name(vcodec):
    low = str(vcodec or "").lower()
    return next((name for name, starts in CODECS if low.startswith(starts)), "")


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
        picked = [top] + [r for r in RESOLUTIONS if r < top and r in sizes]
        for index, res in enumerate(picked[:9]):
            # максимум качаем без ограничения, остальное по высоте
            key = "best" if index == 0 else str(res)
            choices.append((key, f"{res}p", sizes[res]))
    has_audio = any(f.get("acodec") != "none" for f in formats)
    # пропорции самой крупной картинки: по ним строится превью
    frames = [(f["width"], f["height"]) for f in formats + [info]
              if f.get("vcodec") != "none" and f.get("width") and f.get("height")]
    frame = max(frames, key=lambda s: s[0] * s[1]) if frames else None
    webm = any(f.get("ext") == "webm" and f.get("vcodec") != "none" for f in formats)
    h264 = max((min(f["width"], f["height"]) for f in formats if f.get("width") and f.get("height")
                and str(f.get("vcodec")).startswith(("avc", "h264", "hvc", "hev"))), default=0)
    order, codecs = [name for name, _ in CODECS], {}
    for item in formats:  # каким кодеком придёт каждая высота
        name = codec_name(item.get("vcodec"))
        if name and item.get("width") and item.get("height"):
            res = min(item["width"], item["height"])
            codecs[res] = min(codecs.get(res, name), name, key=order.index)
    return {"webm": webm, "codecs": codecs, "h264_top": h264, "top": max(sizes, default=0), "kind": "video", "aspect": frame[0] / frame[1] if frame else None, "url": url, "title": info.get("title") or platform_of(url),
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


def fetch_subtitles(url, headers, settings) -> list:
    """Реплики для листа в окне действий. Пустой список, если не вышло."""
    if not url or urlparse(url).scheme not in ("http", "https"):
        return []
    try:
        import yt_dlp
        from yt_dlp.networking import Request
        opts = {"quiet": True, "no_warnings": True, "logger": _Log(), "socket_timeout": 20}
        opts.update(cookie_options(settings))
        with gate.use(), yt_dlp.YoutubeDL(opts) as ydl:
            data = ydl.urlopen(Request(url, headers=headers or {})).read(subs.LIMIT + 1)
        if len(data) > subs.LIMIT:
            return []
        return subs.parse(data.decode("utf-8", "replace"))
    except Exception:
        return []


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


_preloading = []


def preload():
    """Прочитать yt-dlp в фоне заранее, один раз: первый импорт тяжёлый и подвешивает окно."""
    if _preloading:
        return

    def read():
        try:
            import yt_dlp  # noqa: F401
        except ImportError:
            journal.note()

    _preloading.append(threading.Thread(target=read, daemon=True))
    _preloading[0].start()


def browser_target():
    """Соединение «как у Chrome» (curl_cffi): своя защита вместо питоновской. None, если библиотеки нет."""
    try:
        import curl_cffi  # noqa: F401
        from yt_dlp.networking.impersonate import ImpersonateTarget
    except ImportError:
        return None
    return ImpersonateTarget("chrome")


def explain(error: str) -> str:
    """Переводит техническую ошибку на человеческий."""
    low = error.lower()
    # так Instagram отвечает гостю или после частых запросов, даже если профиль открыт
    if "requested user could not be found" in low:
        return f"{NEED_LOGIN} Или попробуй позже."
    rules = [
        (("[ssl", "sslerror", "ssl:"), "Защищённое соединение с сайтом обрывается. Выключи VPN или проверку HTTPS в антивирусе и попробуй ещё раз."),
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
