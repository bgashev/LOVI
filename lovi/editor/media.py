"""Что за файл положили в редактор: длина, размер, звук, миниатюры и волна."""
import functools
import hashlib
import os
import re
import subprocess
from array import array

from PIL import Image, ImageOps

from .. import convert, pdfmaker
from ..convert import NO_WINDOW, Failed

HDR = {"arib-std-b67", "smpte2084"}


def _run(args, timeout=120):
    return subprocess.run([convert.tool(), "-hide_banner", "-nostdin", *args],
                          capture_output=True, timeout=timeout, creationflags=NO_WINDOW)


@functools.lru_cache(maxsize=1)
def can_tonemap():
    names = _run(["-filters"]).stdout.decode("utf-8", "replace")
    return " zscale " in names and " tonemap " in names


def tonemap(hdr):
    """Фильтры, которые не дают HDR с айфона стать блёклым. Пусто для обычного видео."""
    if hdr not in HDR or not can_tonemap():
        return ""
    return ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")


def read_report(text):
    """Размер (уже с учётом поворота), звук и HDR из отчёта FFmpeg о файле."""
    video = next((line for line in re.findall(r"Stream #\d+:\d+.*?: Video: (.+)", text)
                  if "attached pic" not in line), "")
    size = re.search(r", (\d{2,5})x(\d{2,5})", video)
    width, height = (int(size[1]), int(size[2])) if size else (0, 0)
    sar = re.search(r"\bSAR (\d+):(\d+)", video)
    if sar and int(sar[1]) and int(sar[2]):
        width = round(width * int(sar[1]) / int(sar[2]))
    turn = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees|\brotate\s*:\s*(-?\d+)", text)
    if turn and round(abs(float(turn[1] or turn[2]))) % 180 == 90:
        width, height = height, width
    hdr = next((name for name in HDR if name in video), "")
    sound = bool(re.search(r"Stream #\d+:\d+.*?: Audio:", text))
    return {"width": width, "height": height, "hdr": hdr, "sound": sound}


def _cache_name(path, suffix):
    stat = os.stat(path)
    key = f"{os.path.abspath(path)}|{stat.st_size}|{stat.st_mtime_ns}"
    return hashlib.sha1(key.encode()).hexdigest()[:20] + suffix


def probe(path, cache):
    """Словарь для Project.add. Картинки сразу кладутся в кэш ровными PNG:
    так повёрнутые снимки и HEIC одинаково выглядят в окне и в готовом ролике."""
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path):
        raise Failed("файл не найден")
    if ext in pdfmaker.TYPES and ext != ".gif":
        os.makedirs(cache, exist_ok=True)
        target = os.path.join(cache, _cache_name(path, ".png"))
        try:
            if ext in (".heic", ".heif"):
                import pi_heif
                pi_heif.register_heif_opener()
            with Image.open(path) as image:
                image = ImageOps.exif_transpose(image).convert("RGBA")
                image.thumbnail((4096, 4096))
                if not os.path.exists(target):
                    image.save(target + ".part", "PNG")
                    os.replace(target + ".part", target)
                width, height = image.size
        except Exception:
            raise Failed("не получается открыть картинку") from None
        return {"path": target, "kind": "image", "length": 0.0, "width": width,
                "height": height, "sound": False, "hdr": "", "title": os.path.basename(path)}
    if ext not in convert.VIDEO_TYPES + convert.AUDIO_TYPES + (".gif",):
        raise Failed("такой файл в редактор не положить")
    report = _run(["-i", path], 60).stderr.decode("utf-8", "replace")
    info = convert.probe(path)
    if info["duration"] < .1:
        raise Failed("не получается узнать длину файла")
    kind = "video" if info["video"] and ext not in convert.AUDIO_TYPES else "audio"
    found = read_report(report)
    if kind == "audio" and not info["audio"]:
        raise Failed("в файле нет звука")
    return {"path": os.path.abspath(path), "kind": kind, "length": info["duration"],
            "title": os.path.basename(path), **found}


def frame(path, second, side=160, hdr=""):
    """Один кадр для миниатюры: PNG в памяти."""
    run = _run(["-v", "error", "-ss", f"{max(0, second):.3f}", "-i", path, "-frames:v", "1",
                "-vf", f"{tonemap(hdr)}scale=-2:{side}", "-f", "image2pipe", "-vcodec", "png",
                "-"], 60)
    return run.stdout or None


COVER = 720         # ширина обложки проекта: карточка в «Недавних» чёткая и на крупном масштабе экрана


def cover(path, second, wide, high, hdr=""):
    """Кадр для обложки: шириной COVER (у маленького файла — своей), PNG в памяти."""
    wide, high = max(2, wide), max(2, high)
    side = round(min(COVER, wide) * high / wide / 2) * 2
    return frame(path, second, max(2, min(1600, side)), hdr)


def freeze(path, second, cache, hdr=""):
    """Кадр в полном размере файлом: из него получается стоп-кадр."""
    os.makedirs(cache, exist_ok=True)
    target = os.path.join(cache, _cache_name(path, f"-{round(second * 1000)}.png"))
    for back in (0.0, .1, .5):  # в самом конце файла кадра может уже не быть
        if os.path.exists(target) and os.path.getsize(target):
            break
        _run(["-v", "error", "-y", "-ss", f"{max(0, second - back):.3f}", "-i", path,
              "-frames:v", "1", "-vf", (tonemap(hdr) or "") + "format=rgb24", target], 60)
    if not os.path.exists(target) or not os.path.getsize(target):
        raise Failed("не получилось снять стоп-кадр")
    return probe(target, cache)


def peaks(path, per_second=20):
    """Громкость по отрезкам, числа 0…1: для волны на дорожке."""
    rate = 4000
    run = _run(["-v", "error", "-i", path, "-map", "0:a:0?", "-ac", "1", "-ar", str(rate),
                "-f", "s16le", "-"], 300)
    samples = array("h")
    samples.frombytes(run.stdout[:len(run.stdout) // 2 * 2])
    step = rate // per_second
    return [max(map(abs, samples[i:i + step])) / 32768 for i in range(0, len(samples), step)]
