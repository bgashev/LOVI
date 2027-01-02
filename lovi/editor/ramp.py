"""Кривая скорости: где ролик летит, а где тянется.

Кривая задана точками [доля отрезка, скорость], между точками скорость меняется ровно. Клип с кривой, как и
клип задом наперёд, переезжает на отдельный файл: тогда предпросмотр и экспорт показывают одно и то же."""
import math
import os
import shutil
import subprocess
import tempfile
import wave

import numpy as np

from .. import convert
from .media import _cache_name, tonemap

SLOWEST, FASTEST = .25, 4.0
DEPTHS = "format=pix_fmts=yuv420p|yuv420p10le"      # 10 бит исходника (Log) не режутся до 8

PRESETS = (
    ("hero", "Герой", [[0, 1.6], [.35, 1.6], [.5, .35], [.65, 1.6], [1, 1.6]]),
    ("bullet", "Пуля", [[0, 3.0], [.3, 3.0], [.45, .3], [.7, .3], [.85, 3.0], [1, 3.0]]),
    ("rush", "Разгон", [[0, .5], [.5, 1.0], [1, 3.0]]),
    ("brake", "Тормоз", [[0, 3.0], [.5, 1.0], [1, .5]]),
    ("in", "Влёт", [[0, 3.5], [.25, 1.0], [1, 1.0]]),
    ("out", "Вылет", [[0, 1.0], [.75, 1.0], [1, 3.5]]),
    ("pulse", "Пульс", [[0, 2.2], [.25, .6], [.5, 2.2], [.75, .6], [1, 2.2]]),
    ("flat", "Своя", [[0, 1.0], [.25, 1.0], [.5, 1.0], [.75, 1.0], [1, 1.0]]),
)


def clean(points):
    """Точки по порядку, от 0 до 1, скорости в пределах."""
    found = sorted([min(1.0, max(0.0, float(u))), min(FASTEST, max(SLOWEST, float(v)))] for u, v in points)
    if len(found) < 2:
        raise ValueError("мало точек")
    found[0][0], found[-1][0] = 0.0, 1.0
    return found


class Map:
    """Соответствие «секунда исходного отрезка ↔ секунда готового» для отрезка длиной span."""

    def __init__(self, points, span):
        self.span, self.parts, done = span, [], 0.0
        points = clean(points)
        for (u, a), (w, b) in zip(points, points[1:]):
            s, e = u * span, w * span
            if e - s < 1e-9:
                continue
            k = (b - a) / (e - s)                       # скорость = a + k·(s − начало)
            long = (e - s) / a if abs(k) < 1e-9 else math.log(b / a) / k
            self.parts.append((s, e, a, k, done, long))
            done += long
        self.total = done

    def out(self, s):
        """Где на готовом отрезке окажется секунда s исходного."""
        s = min(max(s, 0.0), self.span)
        for start, end, a, k, before, long in self.parts:
            if s <= end + 1e-9:
                d = s - start
                return before + (d / a if abs(k) < 1e-9 else math.log1p(k * d / a) / k)
        return self.total

    def back(self, t):
        """Обратно: какая секунда исходного идёт в момент t готового."""
        t = min(max(t, 0.0), self.total)
        for start, end, a, k, before, long in self.parts:
            if t <= before + long + 1e-9:
                d = t - before
                return start + (d * a if abs(k) < 1e-9 else a * math.expm1(k * d) / k)
        return self.span

    def speed(self, s):
        s = min(max(s, 0.0), self.span)
        for start, end, a, k, _, _ in self.parts:
            if s <= end + 1e-9:
                return a + k * (s - start)
        return 1.0


def picture_filter(way):
    """setpts: то же преобразование, что Map.out, но на языке FFmpeg."""
    expr = ""
    for start, end, a, k, before, long in reversed(way.parts):
        d = f"(T-STARTT-{start:.6f})"
        here = f"{before:.6f}+{d}/{a:.6f}" if abs(k) < 1e-9 else f"{before:.6f}+log(max(0.001,1+({k / a:.8f})*{d}))/({k:.8f})"
        expr = here if not expr else f"if(lt(T-STARTT,{end:.6f}),{here},{expr})"
    return f"setpts='({expr})/TB'"


RATE, FRAME, REACH = 48000, 2048, 480          # звук: частота, длина окна и насколько искать стык


def stretch(samples, way):
    """Растянуть звук по кривой, не меняя высоту голоса (WSOLA).

    Каждое окно берётся ровно оттуда, где в этот миг картинка, и чуть сдвигается, чтобы волна сошлась
    с предыдущей: поэтому звук не уплывает от видео, сколько бы раз ни менялась скорость."""
    hop = FRAME // 2
    count = round(way.total * RATE)
    pad = np.zeros((FRAME + REACH, 2), np.float32)
    source = np.concatenate([pad, samples, pad, pad])
    mono = source.mean(axis=1)
    window = np.hanning(FRAME + 1)[:-1].astype(np.float32)[:, None]
    out = np.zeros((count + 2 * FRAME, 2), np.float32)
    after = None                                    # как звучал бы прошлый кусок дальше
    for n in range(count // hop + 2):
        middle = way.back(n * hop / RATE) * RATE
        at = int(round(middle)) - hop + len(pad)
        at = min(max(at, REACH), len(source) - FRAME - REACH - hop)
        if after is not None:
            near = mono[at - REACH:at + REACH + FRAME]
            at += int(np.argmax(np.correlate(near, after, "valid"))) - REACH
        out[n * hop:n * hop + FRAME] += source[at:at + FRAME] * window
        after = mono[at + hop:at + hop + FRAME].copy()
    return out[hop:hop + count]


def _listen(path, start, span):
    raw = subprocess.run([convert.tool(), "-hide_banner", "-nostdin", "-v", "error", "-ss", f"{start:.6f}", "-t", f"{span:.6f}",
                          "-i", path, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"],
                         capture_output=True, creationflags=convert.NO_WINDOW)
    if raw.returncode:
        raise convert.Failed("не читается звук клипа")
    return np.frombuffer(raw.stdout, np.float32).reshape(-1, 2)


def bake(path, start, span, points, fps, video, sound, hdr, cache, progress=lambda share: None, cancelled=lambda: False):
    """Отрезок файла с кривой скорости отдельным файлом. Возвращает (путь, длина)."""
    way = Map(points, span)
    os.makedirs(cache, exist_ok=True)
    ext = ".mp4" if video else ".m4a"
    code = "_".join(f"{round(u * 100)}x{round(v * 100)}" for u, v in clean(points))
    target = os.path.join(cache, _cache_name(path, f"-ramp-{round(start * 1000)}-{round(span * 1000)}-{fps}-{code}{ext}"))
    if os.path.exists(target) and os.path.getsize(target):
        return target, way.total
    work = tempfile.mkdtemp(prefix=".lovi-ramp-", dir=cache)
    try:
        command = [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error",
                   "-ss", f"{start:.6f}", "-t", f"{span:.6f}", "-i", path]
        if sound:
            heard = os.path.join(work, "sound.wav")
            with wave.open(heard, "wb") as file:
                file.setnchannels(2)
                file.setsampwidth(2)
                file.setframerate(RATE)
                made = stretch(_listen(path, start, span), way)
                file.writeframes((np.clip(made, -1, 1) * 32767).astype("<i2").tobytes())
            command += ["-i", heard]
        if video:
            command += ["-map", "0:v:0", "-vf", f"{tonemap(hdr)}{picture_filter(way)},fps={fps},{DEPTHS}", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "14"]
        if sound:
            command += ["-map", "1:a:0", "-c:a", "aac", "-b:a", "256k"]
        out = os.path.join(work, "out" + ext)
        convert.run_ffmpeg([*command, "-t", f"{way.total:.6f}", "-progress", "pipe:1", "-nostats", out],
                           way.total, progress, cancelled)
        os.replace(out, target)
        return target, way.total
    finally:
        shutil.rmtree(work, ignore_errors=True)
