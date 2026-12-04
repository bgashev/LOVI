"""Готовый ролик из проекта.

Три шага, чтобы память не росла с числом клипов: каждый кусок главной дорожки
пишется отдельным черновиком, черновики склеиваются без перекодирования, потом
поверх кладутся наложения и звук. Сбой не оставляет половину файла на месте готового."""
import functools
import os
import re
import shutil
import subprocess
import tempfile

from .. import convert
from ..convert import Failed
from .media import tonemap
from .model import FPS, place, q

QUALITY = {"high": 18, "normal": 21, "small": 27}
RATE = 48000
LONG = 8000  # Windows не берёт команду длиннее 32 тысяч знаков: большой граф идёт файлом


@functools.lru_cache(maxsize=1)
def _script_flag():
    """Как этой версии FFmpeg передать граф фильтров файлом."""
    text = subprocess.run([convert.tool(), "-version"], capture_output=True, timeout=60,
                          creationflags=convert.NO_WINDOW).stdout.decode("utf-8", "replace")
    old = re.match(r"ffmpeg version n?[456]\.", text)
    return "-filter_complex_script" if old else "-/filter_complex"


def shorten(command, folder):
    at = command.index("-filter_complex")
    if len(command[at + 1]) < LONG:
        return command
    script = os.path.join(folder, "graph.txt")
    with open(script, "w", encoding="utf-8") as file:
        file.write(command[at + 1])
    return [*command[:at], _script_flag(), script, *command[at + 2:]]


def segments(project):
    """Главная дорожка по порядку: [(клип или None для чёрной паузы, длина)]."""
    result, now = [], 0.0
    total = project.duration()
    for clip in project.on("main"):
        if clip.start - now > .5 / FPS:
            result.append((None, q(clip.start - now)))
        result.append((clip, clip.dur))
        now = clip.end
    if total - now > .5 / FPS:
        result.append((None, q(total - now)))
    return result


def _input(clip, length):
    if clip.kind == "image":
        return ["-loop", "1", "-framerate", str(FPS), "-t", f"{length:.6f}", "-i", clip.path]
    return ["-ss", f"{clip.src:.6f}", "-t", f"{length + .5:.6f}", "-i", clip.path]


def _sound(clip, length):
    """Цепочка фильтров звука клипа: ровно length секунд."""
    chain = [f"aresample={RATE}:async=1:first_pts=0",
             "aformat=sample_fmts=fltp:channel_layouts=stereo", f"volume={clip.volume:.3f}"]
    fade_in, fade_out = min(clip.fade_in, length), min(clip.fade_out, length)
    if fade_in > 0:
        chain.append(f"afade=t=in:d={fade_in:.3f}")
    if fade_out > 0:
        chain.append(f"afade=t=out:st={length - fade_out:.3f}:d={fade_out:.3f}")
    chain += ["apad", f"atrim=0:{length:.6f}"]
    return ",".join(chain)


def segment_command(project, clip, length, out):
    wide, high = project.size
    silence = f"anullsrc=r={RATE}:cl=stereo,atrim=0:{length:.6f}[a]"
    black = f"color=c=black:s={wide}x{high}:r={FPS}:d={length + 1:.6f}[bg]"
    inputs, graph = [], [black]
    if clip is None:
        graph += ["[bg]format=yuv420p[v]", silence]
    else:
        w, h, left, top = place(clip, wide, high)
        inputs = _input(clip, length)
        graph.append(f"[0:v]fps={FPS},{tonemap(clip.hdr)}scale={w}:{h},setsar=1,"
                     f"setpts=PTS-STARTPTS[pic]")
        graph.append(f"[bg][pic]overlay={left}:{top}:eof_action=repeat,format=yuv420p[v]")
        graph.append(f"[0:a:0]{_sound(clip, length)}[a]" if clip.sound else silence)
    return [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
            "-frames:v", str(round(length * FPS)), "-r", str(FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-c:a", "pcm_s16le",
            "-t", f"{length:.6f}", "-progress", "pipe:1", "-nostats", out]


def final_command(project, base, out, quality="normal"):
    """Поверх склеенной главной дорожки: наложения и дорожка звука."""
    wide, high = project.size
    total = project.duration()
    inputs, graph = ["-i", base], []
    video, mix, number = "0:v", ["[0:a]"], 1
    for clip in project.on("over"):
        w, h, left, top = place(clip, wide, high)
        inputs += _input(clip, clip.dur)
        graph.append(f"[{number}:v]fps={FPS},{tonemap(clip.hdr)}format=rgba,scale={w}:{h},"
                     f"setsar=1,trim=0:{clip.dur:.6f},setpts=PTS-STARTPTS+{clip.start:.6f}/TB"
                     f"[o{number}]")
        graph.append(f"[{video}][o{number}]overlay={left}:{top}:eof_action=pass:"
                     f"enable='between(t,{clip.start - .5 / FPS:.6f},"
                     f"{clip.end - .5 / FPS:.6f})'[v{number}]")
        video = f"v{number}"
        if clip.sound:
            graph.append(f"[{number}:a:0]{_sound(clip, clip.dur)},"
                         f"adelay={round(clip.start * 1000)}:all=1[a{number}]")
            mix.append(f"[a{number}]")
        number += 1
    for clip in project.on("sound"):
        inputs += _input(clip, clip.dur)
        graph.append(f"[{number}:a:0]{_sound(clip, clip.dur)},"
                     f"adelay={round(clip.start * 1000)}:all=1[a{number}]")
        mix.append(f"[a{number}]")
        number += 1
    graph.append(f"[{video}]format=yuv420p[vout]")
    if len(mix) > 1:
        graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,"
                     f"alimiter=limit=0.97:level=disabled[aout]")
    else:
        graph.append("[0:a]anull[aout]")
    return [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]",
            "-frames:v", str(round(total * FPS)),
            "-c:v", "libx264", "-preset", "medium", "-crf", str(QUALITY[quality]),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{total:.6f}",
            "-progress", "pipe:1", "-nostats", out]


def render(project, target, quality="normal", progress=lambda *_: None,
           cancelled=lambda: False):
    """Собрать ролик в target. Бросает Failed или convert.pdfmaker.Cancelled."""
    if not project.clips:
        raise Failed("на ленте пусто")
    gone = project.missing()
    if gone:
        raise Failed("пропал файл: " + os.path.basename(gone[0]))
    if os.path.abspath(target) in {os.path.abspath(c.path) for c in project.clips}:
        raise Failed("нельзя записать ролик поверх его же исходника")
    folder = os.path.dirname(os.path.abspath(target))
    os.makedirs(folder, exist_ok=True)
    work = tempfile.mkdtemp(prefix=".lovi-edit-", dir=folder)
    try:
        parts = segments(project)
        total = project.duration()
        whole, done, names = total * 2, 0.0, []

        def report(length):
            return lambda share: progress((done + share * length) / whole)

        for number, (clip, length) in enumerate(parts):
            name = f"s{number:05d}.mkv"
            convert.run_ffmpeg(segment_command(project, clip, length, os.path.join(work, name)),
                               length, report(length), cancelled)
            names.append(name)
            done += length
        listing = os.path.join(work, "list.txt")
        with open(listing, "w", encoding="utf-8") as file:
            file.write("".join(f"file '{name}'\n" for name in names))
        base = os.path.join(work, "base.mkv")
        convert.run_ffmpeg([convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error",
                            "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy",
                            "-progress", "pipe:1", "-nostats", base], total,
                           lambda *_: None, cancelled)
        for name in names:  # черновики больше не нужны: не держим двойной объём
            os.remove(os.path.join(work, name))
        out = os.path.join(work, "out.mp4")
        convert.run_ffmpeg(shorten(final_command(project, base, out, quality), work), total,
                           report(total), cancelled)
        os.replace(out, target)
        progress(1.0)
        return target
    finally:
        shutil.rmtree(work, ignore_errors=True)
