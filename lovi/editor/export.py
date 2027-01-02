"""Готовый ролик из проекта.

Три шага, чтобы память не росла с числом клипов: каждый кусок главной дорожки
пишется отдельным черновиком, черновики склеиваются без перекодирования, потом
поверх кладутся наложения и звук. Сбой не оставляет половину файла на месте готового."""
import functools
import os
from dataclasses import replace
import re
import shutil
import subprocess
import tempfile

from .. import convert, journal
from ..convert import Failed
from . import captions, colour, matte, grade, frames, gpu
from .media import tonemap
from .model import BLENDS, VOICES, BACKS, LAYERS, place, q

QUALITY = {"high": 18, "normal": 21, "small": 27}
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
        if clip.start - now > .5 / project.fps:
            result.append((None, q(clip.start - now)))
        result.append((clip, clip.dur))
        now = clip.end
    if total - now > .5 / project.fps:
        result.append((None, q(total - now)))
    return result


def _input(clip, length, fps):
    if clip.still:
        return ["-loop", "1", "-framerate", str(fps), "-t", f"{length:.6f}", "-i", clip.path]
    return ["-ss", f"{clip.src:.6f}", "-t", f"{length * clip.speed + .5:.6f}", "-i", clip.path]


def _volume(clip):
    """Громкость: ровная или по ключам. Суммой отрезков, без вложенных условий: ключей может быть много."""
    if not clip.vkeys:
        return f"volume={clip.volume:.3f}"
    keys = [(mark - clip.src, value) for mark, value in clip.vkeys]          # секунды исходника от начала клипа
    parts = [f"{keys[0][1]:.3f}"]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        parts.append(f"{vb - va:+.3f}*clip((t-({a:.4f}))/{max(1e-4, b - a):.4f},0,1)")
    return f"volume=volume='{''.join(parts)}':eval=frame"


def _sound(clip, length, rate):
    """Цепочка фильтров звука клипа: ровно length секунд."""
    chain = [f"aresample={rate}:async=1:first_pts=0",
             "aformat=sample_fmts=fltp:channel_layouts=stereo"]
    if clip.denoise:          # гул и шипение: срезаем низ и вычитаем ровный шум
        chain += ["highpass=f=70", f"afftdn=nr={6 + clip.denoise * 30:.1f}:nf=-30:tn=1"]
    if clip.voice:            # речь разборчивее: убрать гул и «коробку», поднять присутствие, подровнять
        chain += ["highpass=f=80", "equalizer=f=280:t=q:w=1:g=-3", "equalizer=f=3200:t=q:w=1:g=3",
                  "acompressor=threshold=0.125:ratio=3:attack=8:release=150:makeup=2"]
    if clip.loud:             # ровная громкость; ползунок громкости действует уже после
        chain += ["loudnorm=I=-16:TP=-1.5:LRA=11", f"aresample={rate}"]
    if clip.fxv:              # эффект голоса: после чистки, до громкости
        chain.append(next(row[2] for row in VOICES if row[0] == clip.fxv).format(r=rate))
    chain.append(_volume(clip))
    speed = clip.speed
    while speed < .5 - 1e-9:  # меньше половины atempo за один раз не умеет
        chain.append("atempo=0.5")
        speed *= 2
    if abs(speed - 1) > 1e-9:
        chain.append(f"atempo={speed:.4f}")
    fade_in, fade_out = min(clip.fade_in, length), min(clip.fade_out, length)
    if fade_in > 0:
        chain.append(f"afade=t=in:d={fade_in:.3f}")
    if fade_out > 0:
        chain.append(f"afade=t=out:st={length - fade_out:.3f}:d={fade_out:.3f}")
    chain += ["apad", f"atrim=0:{length:.6f}"]
    return ",".join(chain)


def sample_command(clip, t, rate, target, seconds=6.0):
    """Кусочек звука клипа со всей обработкой, с места головки: чтобы услышать эффект до сохранения."""
    at = t - clip.start if clip.start <= t < clip.end - .5 else 0.0
    length = min(seconds, clip.dur - at)
    part = replace(clip, src=clip.src + at * clip.speed, fade_in=0.0, fade_out=0.0)
    return [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-ss", f"{part.src:.6f}",
            "-t", f"{length * clip.speed + .5:.6f}", "-i", clip.path, "-vn", "-af", _sound(part, length, rate), target]


def _picture(clip, fps, size=None, deep=False):
    """Начало видеоцепочки клипа: скорость, ровные кадры, HDR, дрожание, поворот и зеркало."""
    chain = f"setpts=(PTS-STARTPTS)/{clip.speed:.4f}," if clip.speed != 1 else ""
    hdr = "" if clip.grade.get("cam") else tonemap(clip.hdr)
    chain += f"fps={fps},{hdr.replace('format=yuv420p,', 'format=yuv420p10le,') if deep else hdr}"
    window = size and grade.windowed(clip.grade)          # окно считается по видимому кадру: после поворота и обрезки
    if not window:
        chain += grade.filters(clip.grade)
    if clip.steady and not clip.still:
        chain += "deshake=rx=32:ry=32:edge=mirror,"       # убрать дрожание рук
    chain += {90: "transpose=1,", 180: "hflip,vflip,", 270: "transpose=2,"}.get(clip.rotate, "")
    chain += "hflip," if clip.mirror else ""
    if clip.cropped:  # после поворота и отражения: режем то, что видно на экране
        chain += (f"crop=iw*{1 - clip.crop_l - clip.crop_r:.4f}:ih*{1 - clip.crop_t - clip.crop_b:.4f}"
                  f":iw*{clip.crop_l:.4f}:ih*{clip.crop_t:.4f},")
    if window:
        chain += grade.filters(clip.grade, size, clip.id)
    return chain + colour.filters(clip, deep)


def _faded(clip, deep=False):
    """Прозрачность клипа, с запятой в начале."""
    return "" if clip.opacity >= 1 else f",format={'gbrap10le' if deep else 'rgba'},colorchannelmixer=aa={clip.opacity:.4f}"


def animated(clip):
    return clip is not None and bool(clip.anim_in or clip.anim_out or clip.motion or clip.fx or clip.keys or clip.join and clip.track == "main" or matte.active(clip))


def frames_commands(project, clip, length, out, background, deep=False):
    """Две команды для анимированного клипа: читать его кадры и записать готовый холст.

    background: клип главной дорожки (чёрный фон и звук), иначе прозрачный слой без звука."""
    wide, high = project.size
    w, h = frames.reading(project, clip)
    fps, rate = project.fps, project.rate
    head = [convert.tool(), "-hide_banner", "-nostdin", "-v", "error"]
    raw = "rgba64le" if deep else "bgra"
    source = [*head, *_input(clip, length, fps), "-an", "-vf",
              f"{_picture(clip, fps, (w, h), deep)}scale={w}:{h},setsar=1,format={raw}",
              "-frames:v", str(round(length * fps)), "-f", "rawvideo", "-"]
    writer = [convert.tool(), "-hide_banner", "-y", "-v", "error", "-f", "rawvideo",
              "-pix_fmt", raw, "-s", f"{wide}x{high}", "-r", str(fps), "-i", "-"]
    if not background:
        return source, [*writer, *(["-c:v", "ffv1", "-pix_fmt", "gbrap10le"] if deep else ["-c:v", "qtrle", "-pix_fmt", "argb"]), out]
    if clip.sound:
        writer += [*_input(clip, length, fps), "-filter_complex",
                   f"[1:a:0]{_sound(clip, length, rate)}[a]"]
    else:
        writer += ["-filter_complex", f"anullsrc=r={rate}:cl=stereo,atrim=0:{length:.6f}[a]"]
    return source, [*writer, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset",
                    "veryfast", "-crf", "12", "-pix_fmt", "yuv422p10le" if deep else "yuv420p", "-c:a", "pcm_s16le",
                    "-t", f"{length:.6f}", out]


def segment_command(project, clip, length, out, deep=False):
    wide, high = project.size
    fps, rate = project.fps, project.rate
    silence = f"anullsrc=r={rate}:cl=stereo,atrim=0:{length:.6f}[a]"
    pixels, over = ("yuv422p10le", ":format=yuv422p10") if deep else ("yuv420p", "")
    black = f"color=c=0x{BACKS[project.back][1:]}:s={wide}x{high}:r={fps}:d={length + 1:.6f}[bg]"
    inputs, graph = [], [black]
    if clip is None:
        graph += [f"[bg]format={pixels}[v]", silence]
    else:
        w, h, left, top = place(clip, wide, high)
        inputs = _input(clip, length, fps)
        graph.append(f"[0:v]{_picture(clip, fps, (w, h), deep)}scale={w}:{h},setsar=1{_faded(clip, deep)},"
                     f"setpts=PTS-STARTPTS[pic]")
        graph.append(f"[bg][pic]overlay={left}:{top}:eof_action=repeat{over},format={pixels}[v]")
        graph.append(f"[0:a:0]{_sound(clip, length, rate)}[a]" if clip.sound else silence)
    return [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
            "-frames:v", str(round(length * fps)), "-r", str(fps),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "8" if deep else "12", "-c:a", "pcm_s16le",
            "-t", f"{length:.6f}", "-progress", "pipe:1", "-nostats", out]


def last_frame(video, target):
    """Последний кадр готового куска: на нём начинается переход."""
    subprocess.run([convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-sseof", "-0.5", "-i", video, "-update", "1", target],
                   capture_output=True, timeout=120, creationflags=convert.NO_WINDOW)
    return target if os.path.exists(target) else None


def final_command(project, base, out, quality="normal", layers=None, subtitles=None, encoder=None, crf=None, bits=None, kbps=192, deep=False):
    """Поверх склеенной главной дорожки: наложения и дорожка звука."""
    wide, high = project.size
    total = project.duration()
    fps, rate = project.fps, project.rate
    inputs, graph = ["-i", base], []
    over = ":format=yuv422p10" if deep else ""                 # без этого overlay молча роняет картинку в 8 бит
    alpha = "gbrap10le" if deep else "rgba"
    video, mix, number = "0:v", ["[0:a]"], 1
    for clip in [c for track in LAYERS for c in project.on(track)]:  # надписи поверх всего
        if clip.kind == "adjust":                                    # красит всё, что уже лежит ниже
            chain = grade.filters(clip.grade) + colour.filters(clip, deep)
            if chain:
                graph.append(f"[{video}]split[under{clip.id}][pick{clip.id}]")
                graph.append(f"[pick{clip.id}]{chain}format={alpha},colorchannelmixer=aa={clip.opacity:.4f}[tone{clip.id}]")
                graph.append(f"[under{clip.id}][tone{clip.id}]overlay=0:0{over}:enable='between(t,{clip.start - .5 / fps:.6f},{clip.end - .5 / fps:.6f})'[adj{clip.id}]")
                video = f"adj{clip.id}"
            continue
        w, h, left, top = place(clip, wide, high)
        ready = (layers or {}).get(clip.id)  # анимированный слой уже нарисован во весь кадр
        if ready:
            left = top = 0
            inputs += ["-i", ready]
            graph.append(f"[{number}:v]format={alpha},setpts=PTS-STARTPTS+{clip.start:.6f}/TB"
                         f"[o{number}]")
        else:
            inputs += _input(clip, clip.dur, fps)
            graph.append(f"[{number}:v]{_picture(clip, fps, (w, h), deep)}format={alpha},scale={w}:{h},"
                         f"setsar=1{_faded(clip, deep)},trim=0:{clip.dur:.6f},setpts=PTS-STARTPTS+{clip.start:.6f}/TB"
                         f"[o{number}]")
        shown = f"enable='between(t,{clip.start - .5 / fps:.6f},{clip.end - .5 / fps:.6f})'"
        if clip.blend:
            # слой кладём на холст из «ничего не меняющего» цвета и смешиваем весь холст с кадром в RGB
            mode, neutral = next(row[2:] for row in BLENDS if row[0] == clip.blend)
            planes = "gbrp10le" if deep else "gbrp"
            graph.append(f"color=c={neutral}:s={wide}x{high}:r={fps}:d={total:.6f},format={planes}[back{number}]")
            graph.append(f"[back{number}][o{number}]overlay={left}:{top}:eof_action=pass:format={planes if deep else 'gbrp'},format={planes}[top{number}]")
            graph.append(f"[{video}]format={planes}[low{number}]")
            graph.append(f"[low{number}][top{number}]blend=all_mode={mode}:eof_action=repeat:{shown}[v{number}]")
        else:
            graph.append(f"[{video}][o{number}]overlay={left}:{top}:eof_action=pass{over}:{shown}[v{number}]")
        video = f"v{number}"
        if clip.sound:
            if ready:  # у нарисованного слоя звука нет: берём из исходника
                number += 1
                inputs += _input(clip, clip.dur, fps)
            graph.append(f"[{number}:a:0]{_sound(clip, clip.dur, rate)},"
                         f"adelay={round(clip.start * 1000)}:all=1[a{number}]")
            mix.append(f"[a{number}]")
        number += 1
    if subtitles:
        path, left, top = subtitles                  # картинки только полосы со строками и её место в кадре
        inputs += ["-f", "concat", "-safe", "0", "-i", path]
        graph.append(f"[{number}:v]fps={fps},format=rgba,setpts=PTS-STARTPTS[caps]")
        graph.append(f"[{video}][caps]overlay={left}:{top}:eof_action=pass{over}[vcaps]")
        video = "vcaps"
        number += 1
    for clip in [*project.on("sound"), *project.on("sound2")]:
        inputs += _input(clip, clip.dur, fps)
        graph.append(f"[{number}:a:0]{_sound(clip, clip.dur, rate)},"
                     f"adelay={round(clip.start * 1000)}:all=1[a{number}]")
        mix.append(f"[a{number}]")
        number += 1
    graph.append(f"[{video}]format={'yuv422p10le' if deep or quality == 'prores' else 'yuv420p'}[vout]")
    if len(mix) > 1:
        graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,"
                     f"alimiter=limit=0.97:level=disabled[aout]")
    else:
        graph.append("[0:a]anull[aout]")
    return [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]",
            "-frames:v", str(round(total * fps)),
            *_encoding(quality, encoder, crf, bits, kbps, os.path.splitext(out)[1][1:]),
            *(["-movflags", "+faststart"] if out.endswith((".mp4", ".mov")) else []), "-t", f"{total:.6f}",
            "-progress", "pipe:1", "-nostats", out]


CRF = {"h264": {"high": 18, "normal": 21, "small": 27}, "hevc": {"high": 18, "normal": 23, "small": 28}}


def _limits(encoder, rate):
    """Свой битрейт вместо CRF: (Мбит/с, постоянный ли)."""
    mbps, constant = rate
    value = f"{round(mbps * 1000)}k"
    peak = value if constant else f"{round(mbps * 1500)}k"
    out = ["-b:v", value, "-maxrate", peak, "-bufsize", value if constant else f"{round(mbps * 2000)}k"]
    if encoder == "h264_nvenc":
        return ["-c:v", encoder, "-preset", "p5", "-rc", "cbr" if constant else "vbr", *out]
    if encoder == "h264_amf":
        return ["-c:v", encoder, "-quality", "quality", "-rc", "cbr" if constant else "vbr_peak", *out]
    if encoder == "h264_qsv":
        return ["-c:v", encoder, "-preset", "medium", *out]
    if encoder == "h264_videotoolbox":
        return ["-c:v", encoder, *out]
    if encoder == "libx265":
        return ["-c:v", encoder, "-preset", "medium", *out, "-tag:v", "hvc1"]
    return ["-c:v", "libx264", "-preset", "medium", *out,
            *(["-minrate", value, "-x264-params", "nal-hrd=cbr"] if constant else [])]


def _encoding(quality, encoder, crf=None, rate=None, audio=192, box="mp4"):
    if box == "avi":          # старые плееры и экраны читают MPEG-4 со звуком MP3
        video = (["-b:v", f"{round(rate[0] * 1000)}k", "-maxrate", f"{round(rate[0] * (1000 if rate[1] else 1500))}k", "-bufsize", f"{round(rate[0] * 2000)}k"]
                 if rate else ["-q:v", str({18: 2, 21: 4, 27: 7}.get(crf or QUALITY.get(quality, 21), 4))])
        return ["-c:v", "mpeg4", "-vtag", "xvid", *video, "-c:a", "libmp3lame", "-b:a", f"{audio}k"]
    sound = ["-c:a", "aac", "-b:a", f"{audio}k"]
    tag = [] if box == "mkv" else ["-tag:v", "hvc1"]         # тег hvc1: без него айфон и Mac не открывают MP4
    if quality == "prores":
        return ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0", "-c:a", "pcm_s16le"]
    if rate and quality != "gif":
        out = _limits("libx265" if quality == "hevc" else encoder or "libx264", rate)
        if box == "mkv" and "-tag:v" in out:
            del out[out.index("-tag:v"):out.index("-tag:v") + 2]
        return [*out, *sound]
    if quality == "hevc":
        return ["-c:v", "libx265", "-preset", "medium", "-crf", str(crf or CRF["hevc"]["normal"]), *tag, *sound]
    return [*gpu.video(encoder, crf or QUALITY["normal" if quality == "gif" else quality]), *sound]


def extras(project, video, wanted, at, cancelled):
    """Что положить рядом с роликом: звук MP3, обложка из кадра, субтитры."""
    stem = os.path.splitext(video)[0]
    folder, name = os.path.split(stem)
    head = [convert.tool(), "-v", "error", "-y"]
    if "mp3" in wanted and any(c.sound or c.kind == "audio" for c in project.clips):
        convert.run_ffmpeg([*head, "-progress", "pipe:1", "-i", video, "-vn", "-c:a", "libmp3lame", "-q:a", "2",
                            convert.free_path(folder, name, "mp3")], project.duration(), lambda _: None, cancelled)
    if "cover" in wanted:
        spot = min(max(at, 0.0), max(0.0, project.duration() - 1 / project.fps))
        convert.run_ffmpeg([*head, "-progress", "pipe:1", "-ss", f"{spot:.3f}", "-i", video, "-frames:v", "1",
                            convert.free_path(folder, name, "png")], 1, lambda _: None, cancelled)
    if "srt" in wanted and project.words():
        with open(convert.free_path(folder, name, "srt"), "w", encoding="utf-8") as file:
            file.write(captions.srt(project))


def gif(video, target, length, progress, cancelled):
    """GIF из готового ролика: 15 кадров, ширина до 640, своя палитра на весь ролик."""
    convert.run_ffmpeg([convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-i", video, "-vf",
                        "fps=15,scale='min(640,iw)':-2:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];"
                        "[b][p]paletteuse=dither=bayer:bayer_scale=4", "-loop", "0", "-progress", "pipe:1",
                        "-nostats", target], length, progress, cancelled)


def render(project, target, quality="normal", progress=lambda *_: None,
           cancelled=lambda: False, crf=None, rate=None, audio=192, deep=False):
    """Собрать ролик в target. Бросает Failed или convert.pdfmaker.Cancelled."""
    if not project.clips:
        raise Failed("на ленте пусто")
    project = project.ready()  # скрытые и выключенные дорожки
    deep = deep and quality in ("hevc", "prores") or quality == "prores"       # ProRes всегда 10 бит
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
            out_part = os.path.join(work, name)
            if animated(clip):
                source, writer = frames_commands(project, clip, length, out_part, True, deep)
                under = last_frame(os.path.join(work, names[-1]), os.path.join(work, "under.png")) if clip.join and names else None
                frames.render(project, clip, length, source, writer, report(length), cancelled, under=under, deep=deep)
            else:
                convert.run_ffmpeg(segment_command(project, clip, length, out_part, deep),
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
        layers = {}
        for clip in [c for track in LAYERS for c in project.on(track)]:
            if animated(clip):
                layers[clip.id] = os.path.join(work, f"layer{clip.id}.{'mkv' if deep else 'mov'}")
                source, writer = frames_commands(project, clip, clip.dur, layers[clip.id], False, deep)
                frames.render(project, clip, clip.dur, source, writer, cancelled=cancelled,
                              background=False, deep=deep)
        box = os.path.splitext(target)[1][1:].lower()
        out = os.path.join(work, "out." + ("mov" if quality == "prores" else box if box in ("mkv", "avi") else "mp4"))
        sheet = captions.sheet(project, work)
        coding = {"crf": crf, "bits": rate, "kbps": audio, "deep": deep}
        encoder = None if quality in ("hevc", "prores") or box == "avi" else gpu.pick()
        try:
            convert.run_ffmpeg(shorten(final_command(project, base, out, quality, layers, sheet, encoder, **coding), work), total,
                               report(total), cancelled)
        except Failed:
            if encoder is None:
                raise
            journal.note()
            gpu.drop(encoder)           # видеокарта отказала: тот же ролик собираем процессором
            convert.run_ffmpeg(shorten(final_command(project, base, out, quality, layers, sheet, **coding), work), total,
                               report(total), cancelled)
        if quality == "gif":
            picture = os.path.join(work, "out.gif")
            gif(out, picture, total, lambda share: None, cancelled)
            out = picture
        os.replace(out, target)
        progress(1.0)
        return target
    finally:
        shutil.rmtree(work, ignore_errors=True)
