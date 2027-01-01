"""Сборка ролика на видеокарте.

Берём первый кодировщик, который на этом компьютере правда собирает кадр: наличие в списке FFmpeg
ещё не значит, что есть железо и драйвер. Не вышло посреди ролика: export соберёт его процессором
и до перезапуска видеокарту больше не тронет."""
import functools
import subprocess
import sys

from .. import convert

WIDE = ("h264_nvenc", "h264_qsv", "h264_amf")       # NVIDIA, Intel, AMD
_broken = set()


@functools.lru_cache(maxsize=None)
def works(name):
    try:
        return subprocess.run([convert.tool(), "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                               "color=c=black:s=640x360:d=0.2", "-pix_fmt", "yuv420p", "-c:v", name, "-f", "null", "-"],
                              capture_output=True, timeout=30, creationflags=convert.NO_WINDOW).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def pick():
    names = ("h264_videotoolbox",) if sys.platform == "darwin" else WIDE
    return next((name for name in names if name not in _broken and works(name)), None)


def drop(name):
    _broken.add(name)


def video(name, crf):
    """Параметры кодировщика при качестве, близком к libx264 с этим crf."""
    if name == "h264_nvenc":
        return ["-c:v", name, "-preset", "p5", "-rc", "vbr", "-cq", str(crf + 2), "-b:v", "0"]
    if name == "h264_qsv":
        return ["-c:v", name, "-preset", "medium", "-global_quality", str(crf + 1)]
    if name == "h264_amf":
        return ["-c:v", name, "-quality", "quality", "-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf + 2)]
    if name == "h264_videotoolbox":
        return ["-c:v", name, "-q:v", str(max(30, min(70, 115 - crf * 3)))]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf)]
