"""Реверс клипа и лёгкие копии для предпросмотра: тяжёлая работа FFmpeg в стороне от окна."""
import os
import shutil
import subprocess
import tempfile
import threading

from PySide6.QtCore import QObject, Signal

from .. import convert, journal
from ..convert import NO_WINDOW, Failed
from .media import _cache_name, tonemap
from .ramp import DEPTHS

PIECE = 4.0         # с: фильтр reverse держит кусок в памяти целиком, поэтому кусками
HEAVY = 2000        # сторона кадра, с которой предпросмотр идёт по лёгкой копии


def reverse(path, start, span, video, sound, hdr, cache, progress=lambda share: None, cancelled=lambda: False):
    """Отрезок файла задом наперёд отдельным файлом. Возвращает путь."""
    os.makedirs(cache, exist_ok=True)
    ext = ".mp4" if video else ".m4a"
    target = os.path.join(cache, _cache_name(path, f"-back-{round(start * 1000)}-{round(span * 1000)}{ext}"))
    if os.path.exists(target) and os.path.getsize(target):
        return target
    work = tempfile.mkdtemp(prefix=".lovi-back-", dir=cache)
    try:
        pieces, count = [], max(1, int(-(-span // PIECE)))
        for number in range(count - 1, -1, -1):
            begin = number * PIECE
            length = min(PIECE, span - begin)
            if length < .05:
                continue
            name = f"p{number:05d}.mkv"
            command = [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error",
                       "-ss", f"{start + begin:.6f}", "-t", f"{length:.6f}", "-i", path]
            if video:
                command += ["-vf", f"{tonemap(hdr)}reverse,{DEPTHS}", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "14"]
            else:
                command += ["-vn"]
            command += ["-af", "areverse", "-c:a", "pcm_s16le"] if sound else ["-an"]
            convert.run_ffmpeg([*command, "-progress", "pipe:1", "-nostats", os.path.join(work, name)], length,
                               lambda share, n=count - 1 - number: progress((n + share) / (count + .3)), cancelled)
            pieces.append(name)
        listing = os.path.join(work, "list.txt")
        with open(listing, "w", encoding="utf-8") as file:
            file.write("".join(f"file '{name}'\n" for name in pieces))
        out = os.path.join(work, "out" + ext)
        convert.run_ffmpeg([convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-f", "concat",
                            "-safe", "0", "-i", listing, "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                            "-progress", "pipe:1", "-nostats", out], span, lambda share: None, cancelled)
        os.replace(out, target)
        return target
    finally:
        shutil.rmtree(work, ignore_errors=True)


def heavy(clip) -> bool:
    return clip.kind == "video" and max(clip.width, clip.height) >= HEAVY


class Proxies(QObject):
    """Лёгкие копии (540p) для больших роликов. Делаются по одной; готовый ролик всегда из оригинала."""
    ready = Signal()

    def __init__(self, cache, parent=None):
        super().__init__(parent)
        self.cache, self.enabled = cache, True
        self.queue, self.made, self.lock = [], {}, threading.Lock()
        self.thread, self.process, self.closed = None, None, False

    def target(self, path):
        return os.path.join(self.cache, _cache_name(path, "-light.mp4"))

    def source(self, clip):
        """Чем показывать клип в окне: копией, если готова, иначе оригиналом (и копию ставим в очередь)."""
        if not self.enabled or not heavy(clip):
            return clip.path
        done = self.made.get(clip.path)
        if done:
            return done
        try:
            target = self.target(clip.path)
        except OSError:
            return clip.path
        if os.path.exists(target) and os.path.getsize(target):
            self.made[clip.path] = target
            return target
        with self.lock:
            if clip.path not in self.made and not self.closed:
                self.made[clip.path] = ""            # уже в очереди
                self.queue.append((clip.path, clip.hdr, target))
                if self.thread is None or not self.thread.is_alive():
                    self.thread = threading.Thread(target=self.run, daemon=True)
                    self.thread.start()
        return clip.path

    def run(self):
        while True:
            with self.lock:
                if not self.queue or self.closed:
                    self.thread = None
                    return
                path, hdr, target = self.queue.pop(0)
            try:
                self.build(path, hdr, target)
            except (OSError, Failed):
                journal.note()

    def build(self, path, hdr, target):
        os.makedirs(self.cache, exist_ok=True)
        part = target + ".part.mp4"
        self.process = subprocess.Popen(
            [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-i", path, "-vf",
             f"{tonemap(hdr)}scale='if(gt(iw,ih),-2,540)':'if(gt(iw,ih),540,-2)',format=yuv420p", "-c:v",
             "libx264", "-preset", "veryfast", "-crf", "24", "-g", "15", "-c:a", "aac", "-b:a", "160k",
             "-threads", "2", part], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        code = self.process.wait()
        if code or self.closed:
            if os.path.exists(part):
                os.remove(part)
            return
        os.replace(part, target)
        self.made[path] = target
        self.ready.emit()

    def close(self):
        self.closed = True
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
