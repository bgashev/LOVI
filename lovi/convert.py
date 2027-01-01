"""Движок конвертера: фото (Pillow), видео и звук (FFmpeg), пачка фото в PDF.

Оригиналы не трогаются, готовые файлы не перезаписываются: всё пишется в черновик
и переименовывается только после успеха."""
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from PIL import Image, ImageCms, ImageOps

from . import engine, pdfmaker
from . import journal

VIDEO_TYPES = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg",
               ".ts", ".mts", ".m2ts", ".3gp")
AUDIO_TYPES = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aif", ".aiff")
KINDS = ("img", "vid", "aud")
FORMATS = {
    "img": (("JPG", "открывается везде"), ("PNG", "с прозрачностью"), ("WEBP", "лёгкий для сайта"),
            ("AVIF", "новое поколение"), ("TIFF", "для печати"), ("PDF", "всё в один файл"),
            ("ICO", "значок"), ("BMP", "без сжатия")),
    "vid": (("MP4", "играет везде"), ("MOV", "для монтажа"), ("MKV", "все дорожки"),
            ("WEBM", "для сайта"), ("AVI", "старые плееры"), ("GIF", "анимация"),
            ("MP3", "только звук")),
    "aud": (("MP3", "играет везде"), ("WAV", "для монтажа"), ("FLAC", "без потерь"),
            ("M4A", "AAC, Apple"), ("OGG", "открытый"), ("OPUS", "голос, мессенджеры")),
}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Failed(Exception):
    """Причина, которую можно показать человеку."""


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".gif":  # анимацию превращаем как ролик, иначе она потерялась бы
        try:
            with Image.open(path) as image:
                return "vid" if getattr(image, "n_frames", 1) > 1 else "img"
        except Exception:
            return "img"
    if ext in pdfmaker.TYPES:
        return "img"
    if ext in VIDEO_TYPES:
        return "vid"
    if ext in AUDIO_TYPES:
        return "aud"
    return None


@dataclass
class Job:
    sources: list
    kind: str
    fmt: str
    folder: str
    name: str = ""
    options: dict = field(default_factory=dict)


@dataclass
class Outcome:
    outputs: list = field(default_factory=list)
    error: str = ""
    seconds: float = 0.0
    skipped: list = field(default_factory=list)


def free_path(folder, stem, ext):
    path, number = os.path.join(folder, f"{stem}.{ext}"), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({number}).{ext}")
        number += 1
    return path


def draft(folder, ext):
    handle, path = tempfile.mkstemp(prefix=".lovi-", suffix="." + ext, dir=folder)
    os.close(handle)
    return path


# --- фото ---------------------------------------------------------------
def _rgb_from_cmyk(image):
    profile = image.info.get("icc_profile")
    if profile:
        try:
            return ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                             ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            journal.note()
    result = image.convert("RGB")
    result.info.pop("icc_profile", None)
    return result


def _resize(image, size):
    if size in ("2048", "1080"):
        limit = int(size)
        if max(image.size) > limit:
            scale = limit / max(image.size)
        else:
            return image
    elif size == "half":
        scale = .5
    else:
        return image
    target = (max(round(image.width * scale), 1), max(round(image.height * scale), 1))
    return image.resize(target, Image.LANCZOS)


def _prepare(frame, fmt):
    """Цветовой режим под формат: прозрачность и CMYK сохраняются там, где можно."""
    icc = frame.info.get("icc_profile")
    if frame.mode == "CMYK":
        if fmt in ("JPG", "TIFF"):
            return frame, icc
        frame = _rgb_from_cmyk(frame)
        return frame, None
    if fmt in ("JPG", "BMP"):
        return pdfmaker._flatten(frame), icc
    if frame.mode.startswith(("I", "F")):
        return pdfmaker._flatten(frame), icc
    if frame.mode in ("RGB", "RGBA", "L") or (frame.mode == "LA" and fmt in ("PNG", "TIFF")):
        return frame, icc
    alpha = frame.mode in ("LA", "PA", "La", "RGBa") or "transparency" in frame.info
    return frame.convert("RGBA" if alpha else "RGB"), icc if frame.mode != "P" else None


def _save_picture(frame, fmt, target, options, dpi):
    quality = options.get("quality", "great")
    frame = _resize(frame, options.get("size", "orig")) if fmt != "ICO" else frame
    frame, icc = _prepare(frame, fmt)
    extra = {"icc_profile": icc} if icc and fmt in ("JPG", "PNG", "WEBP", "TIFF", "AVIF") else {}
    if dpi and fmt in ("JPG", "PNG", "TIFF", "BMP"):
        extra["dpi"] = dpi
    if fmt == "JPG":
        value = {"max": 95, "great": 88, "light": 74}[quality]
        frame.save(target, "JPEG", quality=value, subsampling=0 if quality == "max" else 2,
                   optimize=True, **extra)
    elif fmt == "PNG":
        frame.save(target, "PNG", **extra)
    elif fmt == "WEBP":
        if max(frame.size) > 16383:
            raise Failed("WEBP не берёт стороны больше 16383 px: выбери размер меньше")
        value = {"max": 95, "great": 85, "light": 72}[quality]
        frame.save(target, "WEBP", quality=value, method=4, **extra)
    elif fmt == "AVIF":
        value = {"max": 85, "great": 70, "light": 52}[quality]
        frame.save(target, "AVIF", quality=value, speed=6, **extra)
    elif fmt == "TIFF":
        frame.save(target, "TIFF", compression="tiff_adobe_deflate", **extra)
    elif fmt == "BMP":
        frame.save(target, "BMP", **extra)
    else:  # значок: квадрат с прозрачными полями и всеми ходовыми размерами
        art = frame.convert("RGBA")
        side = max(art.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(art, ((side - art.width) // 2, (side - art.height) // 2))
        square = square.resize((256, 256), Image.LANCZOS)
        square.save(target, "ICO", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])


def picture(job, progress, cancelled):
    path = job.sources[0]
    ext, outputs, parts = job.fmt.lower(), [], []
    stem = job.name or os.path.splitext(os.path.basename(path))[0]
    try:
        with Image.open(path) as image:
            count = getattr(image, "n_frames", 1) if image.format == "TIFF" else 1
            keep = image.info.get("dpi")
            for number in range(count):
                if cancelled():
                    raise pdfmaker.Cancelled()
                image.seek(number)
                image.load()
                frame = ImageOps.exif_transpose(image)
                parts.append(draft(job.folder, ext))
                _save_picture(frame, job.fmt, parts[-1], job.options, keep)
                progress((number + 1) / count)
        for number, part in enumerate(parts):  # страницы TIFF становятся отдельными файлами
            name = stem if len(parts) == 1 else f"{stem} (стр. {number + 1})"
            target = free_path(job.folder, name, ext)
            os.replace(part, target)
            outputs.append(target)
    except (pdfmaker.Cancelled, Failed):
        raise
    except PermissionError:
        raise Failed("нет доступа к файлу или папке")
    except Exception as error:
        raise Failed(pdfmaker.reason(error))
    finally:
        for part in parts:
            if os.path.exists(part):
                os.remove(part)
    return Outcome(outputs)


# --- видео и звук ---------------------------------------------------------
def tool():
    path = engine.ffmpeg_path()
    if not path:
        raise Failed("не найден FFmpeg")
    return path


def probe(path):
    """Длительность и дорожки из отчёта самого FFmpeg (ffprobe не обязателен)."""
    run = subprocess.run([tool(), "-hide_banner", "-nostdin", "-i", path], capture_output=True,
                         timeout=60, creationflags=NO_WINDOW)
    text = run.stderr.decode("utf-8", "replace")
    found = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    duration = int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3]) if found else 0.0
    streams = [(m[1], m[2]) for m in re.finditer(r"Stream #\d+:\d+.*?: (Video|Audio|Subtitle): (.+)", text)]
    video = [s for k, s in streams if k == "Video" and "attached pic" not in s]
    audio = [s for k, s in streams if k == "Audio"]
    subtitles = [s.split()[0].strip(",") for k, s in streams if k == "Subtitle"]
    if not video and not audio:
        raise Failed("файл повреждён или это не видео и не звук")
    return {"duration": duration, "video": video, "audio": audio, "subtitles": subtitles}


def video_frame(path, duration, side=96):
    """Кадр для строки списка: PNG в памяти или None."""
    run = subprocess.run(
        [tool(), "-v", "error", "-nostdin", "-ss", f"{min(duration * .15, 5):.2f}", "-i", path,
         "-frames:v", "1", "-vf", f"scale={side}:{side}:force_original_aspect_ratio=increase,"
         f"crop={side}:{side}", "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, timeout=60, creationflags=NO_WINDOW)
    return run.stdout or None


def _scale(size):
    if size == "orig":
        return "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    n = int(size)  # «720p» — короткая сторона, у вертикального ролика это ширина
    return (f"scale=w='if(gt(iw,ih),-2,trunc(min({n},iw)/2)*2)'"
            f":h='if(gt(iw,ih),trunc(min({n},ih)/2)*2,-2)'")


def arguments(job, info):
    """(что до -i, что после) для выбранного формата."""
    fmt, options = job.fmt, job.options
    quality, size = options.get("quality", "great"), options.get("size", "orig")
    audio_only = fmt in ("MP3", "WAV", "FLAC", "M4A", "OGG", "OPUS")
    if audio_only:
        if not info["audio"]:
            raise Failed("в файле нет звука")
        rate = options.get("rate", "orig")
        bits = options.get("bitrate", "320" if job.kind == "aud" else "192") + "k"
        deep = re.search(r"\b(s24|s32|flt|dbl)|24 bit", info["audio"][0])
        codec = {"MP3": ["libmp3lame", "-b:a", bits], "M4A": ["aac", "-b:a", bits],
                 # Vorbis отказывается от высокого битрейта у моно, поэтому уровень качества
                 "OGG": ["libvorbis", "-q:a", {"320k": "9", "256k": "8", "192k": "6"}.get(bits, "4")],
                 "OPUS": ["libopus", "-b:a", bits],
                 "WAV": ["pcm_s24le" if deep else "pcm_s16le"], "FLAC": ["flac"]}[fmt]
        out = ["-map", "0:a:0", "-vn", "-c:a", *codec]
        if fmt == "OPUS":
            out += ["-ar", "48000"]
        elif rate != "orig":
            out += ["-ar", rate]
        elif fmt == "MP3" and re.search(r"\b(88200|96000|176400|192000) Hz", info["audio"][0]):
            out += ["-ar", "48000"]
        if fmt == "M4A":
            out += ["-movflags", "+faststart"]
        return [], out
    if not info["video"]:
        raise Failed("в файле нет картинки")
    if fmt == "GIF":
        total = info["duration"]
        start = float(options.get("start", 0))
        end = float(options.get("end", 6))
        if total and start >= total - .1:  # короткий ролик: фрагмент берётся с начала
            start, end = 0.0, end - start
        width, fps = options.get("width", "480"), options.get("fps", "15")
        chain = (f"fps={fps},scale='min({width},iw)':-2:flags=lanczos,split[a][b];"
                 "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4")
        return (["-ss", f"{start:.2f}", "-t", f"{max(end - start, .5):.2f}"],
                ["-filter_complex", chain, "-loop", "0", "-an"])
    maps = ["-map", "0:v:0"]
    # дорожки без декодера (пространственный звук iPhone) не берём: на них FFmpeg падает
    sound = [(n, a) for n, a in enumerate(info["audio"]) if not a.startswith(("none", "apac"))]
    sound = sound if fmt == "MKV" else sound[:1]
    for number, _ in sound:
        maps += ["-map", f"0:a:{number}"]
    if fmt == "MKV":
        maps += ["-map", "0:s?"]
    subs = []
    if fmt == "MKV" and info["subtitles"]:
        subs = ["-c:s", "srt" if "mov_text" in info["subtitles"] else "copy"]
    # максимум без смены размера: подходящие дорожки перекладываются без перекодирования
    fits = (info["video"][0].startswith("h264") and "yuv420p" in info["video"][0]
            and all(a.startswith(("aac", "mp3")) for _, a in sound))
    if fmt in ("MP4", "MOV", "MKV") and quality == "max" and size == "orig" and fits:
        out = [*maps, "-c:v", "copy", "-c:a", "copy", *subs]
    elif fmt == "WEBM":
        crf = {"max": "26", "great": "32", "light": "40"}[quality]
        out = [*maps, "-vf", _scale(size), "-c:v", "libvpx-vp9", "-crf", crf, "-b:v", "0",
               "-row-mt", "1", "-deadline", "good", "-cpu-used", "3", "-pix_fmt", "yuv420p",
               "-c:a", "libopus", "-b:a", "128k", "-ac", "2"]
    elif fmt == "AVI":
        q = {"max": "2", "great": "4", "light": "8"}[quality]
        out = [*maps, "-vf", _scale(size), "-c:v", "mpeg4", "-vtag", "XVID", "-q:v", q,
               "-pix_fmt", "yuv420p", "-c:a", "libmp3lame", "-b:a", "192k", "-ac", "2"]
    else:
        crf = {"max": "17", "great": "21", "light": "28"}[quality]
        out = [*maps, "-vf", _scale(size), "-c:v", "libx264", "-preset", "medium", "-crf", crf,
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", *subs]
    if fmt in ("MP4", "MOV"):
        out += ["-movflags", "+faststart"]
    return [], out


def run_ffmpeg(command, length, progress, cancelled):
    """Запуск с ходом работы и отменой. Команда сама содержит «-progress pipe:1»."""
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors,
                                   creationflags=NO_WINDOW)

        def watch():  # отмена срабатывает, даже когда FFmpeg молчит
            while process.poll() is None:
                if cancelled():
                    process.kill()
                    return
                time.sleep(.1)

        guard = threading.Thread(target=watch, daemon=True)
        guard.start()
        try:
            for line in process.stdout:
                key, _, value = line.decode("ascii", "replace").strip().partition("=")
                if key == "out_time_us" and value.isdigit() and length:
                    progress(min(int(value) / 1e6 / length, .99))
        finally:
            if process.poll() is None and cancelled():
                process.kill()
            process.wait()
            guard.join(1)
            process.stdout.close()
        if cancelled():
            raise pdfmaker.Cancelled()
        if process.returncode:
            errors.seek(0)
            tail = deque(errors.read().decode("utf-8", "replace").splitlines(), 6)
            text = " ".join(tail)
            if "No space left" in text:
                raise Failed("на диске кончилось место")
            if "Permission denied" in text:
                raise Failed("нет доступа к файлу или папке")
            raise Failed("FFmpeg не справился: " + (tail[-1][-120:] if tail else "без объяснений"))


def media(job, progress, cancelled):
    path = job.sources[0]
    info = probe(path)
    before, after = arguments(job, info)
    ext = job.fmt.lower()
    length = float(before[3]) if before else info["duration"]
    part = draft(job.folder, ext)
    command = [tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", *before, "-i", path,
               *after, "-progress", "pipe:1", "-nostats", part]
    try:
        run_ffmpeg(command, length, progress, cancelled)
        if os.path.getsize(part) < 32:
            raise Failed("получился пустой файл")
        stem = job.name or os.path.splitext(os.path.basename(path))[0]
        target = free_path(job.folder, stem, ext)
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return Outcome([target])


def document(job, progress, cancelled):
    try:
        result = pdfmaker.make_pdf(job.sources, job.folder, job.name, cancelled=cancelled,
                                   progress=lambda a, b: progress(a / b), **job.options)
    except ValueError as error:
        raise Failed(str(error).lower())
    return Outcome([result.path], skipped=result.skipped)


def convert(job, progress=lambda value: None, cancelled=lambda: False):
    """Одна задача. Ошибка возвращается в итоге, отмена бросает Cancelled."""
    started = time.monotonic()
    try:
        os.makedirs(job.folder, exist_ok=True)
        if job.fmt == "PDF":
            outcome = document(job, progress, cancelled)
        elif job.kind == "img":
            outcome = picture(job, progress, cancelled)
        else:
            outcome = media(job, progress, cancelled)
    except pdfmaker.Cancelled:
        raise
    except Failed as error:
        outcome = Outcome(error=str(error))
    except (OSError, shutil.Error):
        outcome = Outcome(error="не получилось записать файл: проверь папку и место на диске")
    except Exception as error:
        outcome = Outcome(error=str(error)[:140] or "неизвестная ошибка")
    outcome.seconds = time.monotonic() - started
    return outcome
