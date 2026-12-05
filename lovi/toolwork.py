"""Движок «Инструментов»: страницы PDF, обрезка видео и звука, удаление фона.

Всё считается на этом компьютере. Оригиналы не трогаются, готовое пишется
в черновик и переименовывается только после успеха."""
import hashlib
import os
import platform
import re
import subprocess
import sys
import threading
import urllib.request
from array import array

from . import convert, pdfmaker, store
from .convert import Failed, draft, free_path

Cancelled = pdfmaker.Cancelled


def _stem(path):
    return os.path.splitext(os.path.basename(path))[0]


def _never(*_):
    return False


# --- PDF ------------------------------------------------------------------
def _open(path):
    import pikepdf
    try:
        return pikepdf.Pdf.open(path)
    except pikepdf.PasswordError:
        raise Failed("PDF закрыт паролем") from None
    except (pikepdf.PdfError, OSError):
        raise Failed("не получается прочитать PDF") from None


def page_count(path):
    with _open(path) as document:
        return len(document.pages)


def parse_ranges(text, total):
    """«1-3, 5, 8-» → [[0, 1, 2], [4], [7, …]]: каждый кусок станет отдельным файлом."""
    groups = []
    for part in re.split(r"[,;]+", text.replace("–", "-").replace("—", "-")):
        part = part.replace(" ", "")
        if not part:
            continue
        found = re.fullmatch(r"(\d{0,6})(-?)(\d{0,6})", part)
        if not found or not (found[1] or found[3]):
            raise Failed(f"не понимаю «{part}». Пример: 1-3, 5, 8-")
        first = int(found[1] or 1)
        last = int(found[3] or total) if found[2] else first
        if not (1 <= first <= total and 1 <= last <= total):
            raise Failed(f"в документе только {total} стр.")
        step = 1 if last >= first else -1
        groups.append(list(range(first - 1, last - 1 + step, step)))
    if not groups:
        raise Failed("напиши номера страниц, например 1-3, 5")
    return groups


def _save(document, folder, stem):
    part = draft(folder, "pdf")
    try:
        document.remove_unreferenced_resources()
        document.save(part)
        target = free_path(folder, stem, "pdf")
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)


def build_pdf(pages, folder, stem, progress=_never, cancelled=_never):
    """pages: [(файл, номер страницы с нуля, четверти поворота)] → один новый PDF.

    Этим пользуются все три инструмента: выбор, склейка и порядок страниц."""
    import pikepdf
    if not pages:
        raise Failed("не выбрано ни одной страницы")
    sources, result = {}, pikepdf.Pdf.new()
    try:
        for done, (path, number, quarters) in enumerate(pages):
            if cancelled():
                raise Cancelled()
            if path not in sources:
                sources[path] = _open(path)
            result.pages.append(sources[path].pages[number])
            if quarters % 4:
                result.pages[-1].rotate(quarters % 4 * 90, relative=True)
            progress((done + 1) / len(pages) * .9)
        return _save(result, folder, stem)
    finally:
        result.close()
        for document in sources.values():
            document.close()


def split_pdf(path, groups, folder, progress=_never, cancelled=_never):
    """Каждая группа страниц → отдельный файл. Много файлов складываются в свою папку."""
    stem = _stem(path)
    if len(groups) > 1:
        base = os.path.join(folder, stem + " — страницы")
        target, number = base, 2
        while os.path.exists(target):
            target = f"{base} ({number})"
            number += 1
        os.makedirs(target)
        folder = target
    made = []
    try:
        for done, group in enumerate(groups):
            if len(group) == 1:
                label = f"стр. {group[0] + 1}"
            else:
                label = f"стр. {group[0] + 1}-{group[-1] + 1}"
            made.append(build_pdf([(path, n, 0) for n in group], folder, f"{stem} — {label}",
                                  cancelled=cancelled))
            progress((done + 1) / len(groups))
    except BaseException:  # прервали или не вышло: половину набора не оставляем
        for file in made:
            if os.path.exists(file):
                os.remove(file)
        if len(groups) > 1 and not os.listdir(folder):
            os.rmdir(folder)
        raise
    return made


# --- обрезка видео и звука -------------------------------------------------
def media_info(path):
    info = convert.probe(path)
    if info["duration"] < .2:
        raise Failed("не вижу длительность этого файла")
    return info


def frame_at(path, second, width=320):
    """Кадр в указанный момент: PNG в памяти или b""."""
    run = subprocess.run(
        [convert.tool(), "-v", "error", "-nostdin", "-ss", f"{max(second, 0):.3f}", "-i", path,
         "-map", "0:v:0", "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2",
         "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, timeout=60, creationflags=convert.NO_WINDOW)
    return run.stdout


def waveform(path, duration, count=240, cancelled=_never, absolute=False):
    """Высоты столбиков 0..1 для дорожки звука: от самого громкого или от предела записи."""
    rate = max(200, min(8000, int(4_000_000 / max(duration, 1))))
    process = subprocess.Popen(
        [convert.tool(), "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-ac", "1",
         "-ar", str(rate), "-f", "s16le", "-"], stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, creationflags=convert.NO_WINDOW)
    step = max(int(rate * duration / count), 1) * 2
    peaks = []
    try:
        while len(peaks) < count and not cancelled():
            chunk = process.stdout.read(step)
            if not chunk:
                break
            samples = array("h", chunk[:len(chunk) // 2 * 2])
            peaks.append(max(max(samples), -min(samples)) if samples else 0)
    finally:
        process.kill()
        process.wait()
        process.stdout.close()
    top = 32767 if absolute else max(peaks, default=0) or 1
    return [min(p / top, 1.0) for p in peaks]


AUDIO_CODECS = {"mp3": ["libmp3lame", "-b:a", "320k"], "m4a": ["aac", "-b:a", "256k"],
                "aac": ["aac", "-b:a", "256k"], "ogg": ["libvorbis", "-q:a", "8"],
                "opus": ["libopus", "-b:a", "192k"], "flac": ["flac"], "wav": ["pcm_s16le"]}


def trim_plan(path, info, start, end, exact=False, fade=False):
    """(расширение, параметры до -i, параметры после) для куска [start, end]."""
    duration = info["duration"]
    start = min(max(float(start), 0.0), duration)
    end = min(max(float(end), 0.0), duration)
    length = end - start
    if length < .2:
        raise Failed("кусок слишком короткий")
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    before = ["-ss", f"{start:.3f}", "-t", f"{length:.3f}"]
    video = bool(info["video"]) and "." + ext not in convert.AUDIO_TYPES
    if video:
        if not exact:
            return ext, before, ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy",
                                 "-avoid_negative_ts", "make_zero"]
        out_ext = ext if ext in ("mp4", "mov", "mkv", "m4v") else "mp4"
        # только основная дорожка: вторую (пространственный звук iPhone) FFmpeg не читает
        after = ["-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k"]
        if out_ext != "mkv":
            after += ["-movflags", "+faststart"]
        return out_ext, before, after
    if not info["audio"]:
        raise Failed("в файле нет звука")
    if not fade and ext in AUDIO_CODECS and ext != "flac":
        return ext, before, ["-map", "0:a:0", "-vn", "-c:a", "copy"]
    out_ext = ext if ext in AUDIO_CODECS else "mp3"
    codec = list(AUDIO_CODECS[out_ext])
    if out_ext == "wav" and re.search(r"\b(s24|s32|flt|dbl)|24 bit", info["audio"][0]):
        codec = ["pcm_s24le"]
    after = ["-map", "0:a:0", "-vn"]
    if fade:
        soft = min(1.0, length / 3)
        after += ["-af", f"afade=t=in:d={soft:.2f},afade=t=out:st={length - soft:.2f}:d={soft:.2f}"]
    return out_ext, before, after + ["-c:a", *codec]


def preview(path, start, end, target, fade=False):
    """Выбранный кусок в WAV для прослушивания: его играет сама система."""
    length = max(end - start, .2)
    command = [convert.tool(), "-y", "-v", "error", "-nostdin", "-ss", f"{max(start, 0):.3f}",
               "-t", f"{length:.3f}", "-i", path, "-map", "0:a:0", "-vn"]
    if fade:
        soft = min(1.0, length / 3)
        command += ["-af", f"afade=t=in:d={soft:.2f},afade=t=out:st={length - soft:.2f}:"
                           f"d={soft:.2f}"]
    command += ["-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", target]
    run = subprocess.run(command, capture_output=True, timeout=180,
                         creationflags=convert.NO_WINDOW)
    if run.returncode or not os.path.exists(target):
        raise Failed("не получается прочитать звук")
    return target


def trim(path, start, end, folder, exact=False, fade=False, progress=_never, cancelled=_never):
    info = media_info(path)
    ext, before, after = trim_plan(path, info, start, end, exact, fade)
    part = draft(folder, ext)
    try:
        convert.run_ffmpeg([convert.tool(), "-y", "-v", "error", "-nostdin", *before, "-i", path,
                            *after, "-progress", "pipe:1", part],
                           float(before[3]), progress, cancelled)
        if not os.path.getsize(part):
            raise Failed("получился пустой файл")
        target = free_path(folder, _stem(path) + " — фрагмент", ext)
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)


# --- правка звука ----------------------------------------------------------
# a, b — выделение; cut — вырезать его (иначе оставить); fi, fo — плавные края, с;
# vol — громкость (1 — как есть); speed — скорость без изменения высоты голоса
EDIT = {"cut": False, "fi": 0.0, "fo": 0.0, "vol": 1.0, "speed": 1.0, "norm": False,
        "mono": False}
FADE_MOST = 10.0
SOUND_OUT = ("mp3", "wav", "m4a")


def edit_pieces(duration, edit):
    """Какие куски исходника идут в итог."""
    a = min(max(float(edit["a"]), 0.0), duration)
    b = min(max(float(edit["b"]), a), duration)
    pieces = ((0.0, a), (b, duration)) if edit["cut"] else ((a, b),)
    return [(p, q) for p, q in pieces if q - p > .05]


def edit_length(duration, edit):
    return sum(q - p for p, q in edit_pieces(duration, edit)) / edit["speed"]


def edit_fades(length, edit):
    """Края не длиннее 10 секунд и вместе не длиннее самого куска."""
    soft_in = min(max(edit["fi"], 0.0), FADE_MOST, length)
    return soft_in, min(max(edit["fo"], 0.0), FADE_MOST, max(length - soft_in, 0.0))


def edit_changes(edit):
    """Меняется ли сам звук, а не только границы."""
    return bool(edit["cut"] or edit["norm"] or edit["mono"] or edit["fi"] > 0 or edit["fo"] > 0
                or abs(edit["vol"] - 1) > .001 or abs(edit["speed"] - 1) > .001)


def quiet_edges(peaks, duration, a, b):
    """Сдвинуть границы внутрь мимо тишины. peaks — абсолютные высоты 0..1."""
    if not peaks or not any(peaks):
        return a, b
    floor = max(.012, max(peaks) * .03)
    step = duration / len(peaks)
    loud = [i for i, level in enumerate(peaks)
            if level > floor and (i + 1) * step > a and i * step < b]
    if not loud:
        return a, b
    start, end = max(a, loud[0] * step - .05), min(b, (loud[-1] + 1) * step + .05)
    return (start, end) if end - start >= .2 else (a, b)


def edit_plan(info, edit):
    """(параметры до -i, граф фильтров, длительность итога)."""
    if not info["audio"]:
        raise Failed("в файле нет звука")
    pieces = edit_pieces(info["duration"], edit)
    if not pieces:
        raise Failed("вырезано всё: сохранять нечего")
    length = edit_length(info["duration"], edit)
    if length < .2:
        raise Failed("кусок слишком короткий")
    before, head = [], "[0:a:0]"
    if len(pieces) == 2:
        (_, a), (b, _) = pieces
        head = (f"[0:a:0]asplit=2[x][y];[x]atrim=end={a:.3f},asetpts=PTS-STARTPTS[p0];"
                f"[y]atrim=start={b:.3f},asetpts=PTS-STARTPTS[p1];[p0][p1]concat=n=2:v=0:a=1,")
    else:
        (p, q), = pieces
        before = ["-ss", f"{p:.3f}", "-t", f"{q - p:.3f}"]
    rate = re.search(r"(\d+) Hz", info["audio"][0])
    chain = []
    if abs(edit["speed"] - 1) > .001:
        chain.append(f"atempo={edit['speed']:.3f}")
    if edit["norm"]:  # выравнивание поднимает частоту до 192 кГц, возвращаем свою
        chain += ["loudnorm=I=-14:TP=-1.5:LRA=11", f"aresample={rate[1] if rate else 44100}"]
    if abs(edit["vol"] - 1) > .001:
        chain.append(f"volume={edit['vol']:.3f}")
    soft_in, soft_out = edit_fades(length, edit)
    if soft_in > .01:
        chain.append(f"afade=t=in:st=0:d={soft_in:.2f}")
    if soft_out > .01:
        chain.append(f"afade=t=out:st={max(length - soft_out, 0):.3f}:d={soft_out:.2f}")
    return before, head + ",".join(chain or ["anull"]) + "[out]", length


def edit_command(path, info, edit, out_ext, target):
    """Команда сохранения; без обработки и в том же формате звук не пережимается."""
    before, graph, length = edit_plan(info, edit)
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    head = [convert.tool(), "-y", "-v", "error", "-nostdin", *before, "-i", path]
    # WAV пересохраняется без потерь и так, зато режется точно, а копия — по крупным блокам
    if not edit_changes(edit) and ext == out_ext != "wav":
        return [*head, "-map", "0:a:0", "-vn", "-c:a", "copy", target], length
    codec = list(AUDIO_CODECS[out_ext])
    if out_ext == "wav" and re.search(r"\b(s24|s32|flt|dbl)|24 bit", info["audio"][0]):
        codec = ["pcm_s24le"]
    after = ["-filter_complex", graph, "-map", "[out]", "-vn", "-c:a", *codec]
    if edit["mono"]:
        after += ["-ac", "1"]
    if out_ext == "mp3" and re.search(r"\b(88200|96000|176400|192000) Hz", info["audio"][0]):
        after += ["-ar", "48000"]
    if out_ext == "m4a":
        after += ["-movflags", "+faststart"]
    return [*head, *after, target], length


def export_edit(path, edit, out_ext, folder, progress=_never, cancelled=_never):
    info = media_info(path)
    part = draft(folder, out_ext)
    try:
        command, length = edit_command(path, info, edit, out_ext, part)
        command[-1:] = ["-progress", "pipe:1", part]
        convert.run_ffmpeg(command, length, progress, cancelled)
        if not os.path.getsize(part):
            raise Failed("получился пустой файл")
        whole = not edit["cut"] and edit["a"] < .05 and edit["b"] > info["duration"] - .05
        target = free_path(folder, _stem(path) + (" — правка" if whole else " — фрагмент"),
                           out_ext)
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)


def preview_edit(path, info, edit, target):
    """Итог в WAV для прослушивания — со всеми настройками."""
    before, graph, _ = edit_plan(info, edit)
    command = [convert.tool(), "-y", "-v", "error", "-nostdin", *before, "-i", path,
               "-filter_complex", graph, "-map", "[out]", "-vn", "-ac",
               "1" if edit["mono"] else "2", "-ar", "44100", "-c:a", "pcm_s16le", target]
    run = subprocess.run(command, capture_output=True, timeout=180,
                         creationflags=convert.NO_WINDOW)
    if run.returncode or not os.path.exists(target):
        raise Failed("не получается прочитать звук")
    return target


# --- удаление фона -----------------------------------------------------------
# IS-Net (DIS, лицензия Apache 2.0): скачивается один раз, дальше работает без интернета
MODEL_URL = ("https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
             "isnet-general-use.onnx")
MODEL_SHA = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"
MODEL_SIZE = 178648008
SIDE = 1024
_session = None


def unsupported(system=None, release=None):
    """Почему на этой системе фон не убрать, или "". Проверяется до загрузки нейросети."""
    system = system or sys.platform
    if system != "darwin":
        return ""
    release = release if release is not None else platform.mac_ver()[0]
    major = release.split(".")[0]
    # «10.16» так отвечают новые macOS программам, собранным по-старому
    if major.isdigit() and int(major) < 14 and release != "10.16":
        return f"Удаление фона работает на macOS 14 и новее, а здесь {release}"
    return ""


def model_path():
    return store.data_dir() / "models" / "isnet-general-use.onnx"


def model_ready():
    return fetched(model_path().name, MODEL_SIZE)


def fetched(name, size):
    try:
        return (store.data_dir() / "models" / name).stat().st_size == size
    except OSError:
        return False


def download(url, name, size, sha, progress=_never, cancelled=_never, opener=None):
    """Качает нейросеть и сверяет отпечаток: чужой или оборванный файл не годится."""
    if fetched(name, size):
        return
    target = store.data_dir() / "models" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    # у каждой загрузки свой черновик: отменённая не должна стереть чужой
    part = target.with_name(f"{name}.{os.getpid()}-{threading.get_ident()}.part")
    if opener is None:
        from . import appupdate
        opener = getattr(appupdate, "_open", urllib.request.urlopen)
    digest, done = hashlib.sha256(), 0
    try:
        with opener(url) as answer, open(part, "wb") as file:
            while True:
                if cancelled():
                    raise Cancelled()
                chunk = answer.read(1 << 18)
                if not chunk:
                    break
                file.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(min(done / size, 1.0))
        if digest.hexdigest() != sha:
            raise Failed("нейросеть скачалась не целиком, попробуй ещё раз")
        os.replace(part, target)
    except OSError as error:
        if "No space" in str(error):
            raise Failed("на диске кончилось место") from None
        raise Failed("нейросеть не скачалась: проверь интернет") from None
    finally:
        if part.exists():
            part.unlink()


def fetch_model(progress=_never, cancelled=_never, opener=None):
    download(MODEL_URL, model_path().name, MODEL_SIZE, MODEL_SHA, progress, cancelled, opener)


def open_net(name):
    try:
        import onnxruntime
        from .neural import device

        def options():
            made = onnxruntime.SessionOptions()
            made.log_severity_level = 3
            return made

        return device.Net(store.data_dir() / "models" / name, options)
    except Exception as error:
        raise Failed("нейросеть не запустилась: " + str(error)[:100]) from None


def session():
    global _session
    if _session is None:
        _session = open_net(model_path().name)
    return _session


def raw_mask(image, net=None):
    """Маска переднего плана 1024×1024 прямо из нейросети: самое долгое, считается один раз."""
    import numpy
    from PIL import Image
    net = net or session()
    small = image.convert("RGB").resize((SIDE, SIDE), Image.LANCZOS)
    pixels = numpy.asarray(small, dtype=numpy.float32)
    pixels = pixels / max(float(pixels.max()), 1e-6) - .5
    feed = {net.get_inputs()[0].name: pixels.transpose(2, 0, 1)[None]}
    raw = net.run(None, feed)[0][0, 0]
    low, high = float(raw.min()), float(raw.max())
    raw = (raw - low) / max(high - low, 1e-6)
    return Image.fromarray((raw.clip(0, 1) * 255).astype(numpy.uint8), "L")


def refine(mask, edge=0, soft=0):
    """Доработка края. edge: -4…4, минус поджимает внутрь (убирает кайму), плюс расширяет.
    soft: -5…5, минус делает край жёстче, плюс мягче."""
    from PIL import ImageFilter
    if edge:
        kind = ImageFilter.MinFilter if edge < 0 else ImageFilter.MaxFilter
        mask = mask.filter(kind(2 * min(abs(int(edge)), 4) + 1))
    if soft > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(soft * .9))
    elif soft < 0:
        gain = 1 + min(-soft, 5) * .9
        mask = mask.point([min(max(round((v - 127.5) * gain + 127.5), 0), 255)
                           for v in range(256)])
    return mask


def load_picture(path, side=0):
    """(картинка RGBA с учётом поворота камеры, цветовой профиль). side уменьшает для показа."""
    from PIL import Image, ImageOps
    try:
        with Image.open(path) as source:
            profile = source.info.get("icc_profile")
            if side:
                source.draft("RGB", (side, side))
            image = ImageOps.exif_transpose(source)
            image.load()
    except Exception:
        raise Failed("не получается открыть картинку") from None
    if image.mode == "CMYK":
        image, profile = convert._rgb_from_cmyk(image), None
    if image.mode.startswith(("I", "F")):
        image = pdfmaker._flatten(image)
    image = image.convert("RGBA")
    if side:
        image.thumbnail((side, side), Image.LANCZOS)
    return image, profile


def clean_edge(image, alpha):
    """Убирает цветную кайму: полупрозрачным пикселям края возвращает цвет самого объекта,
    взятый по соседству изнутри, вместо подмешанного цвета старого фона."""
    import numpy
    from PIL import Image, ImageFilter
    small = image.convert("RGB")
    small.thumbnail((SIDE, SIDE), Image.LANCZOS)
    inside = alpha.resize(small.size, Image.BILINEAR)
    sure = inside.point([255 if v >= 242 else 0 for v in range(256)])
    sure = sure.filter(ImageFilter.MinFilter(5))  # без самой кромки: она уже подкрашена
    if not sure.getbbox():
        return image
    only = Image.composite(small, Image.new("RGB", small.size), sure)
    colors = numpy.asarray(small, dtype=numpy.float32).copy()
    empty = numpy.ones(colors.shape[:2], bool)
    for radius in (3, 10, 32):  # сначала ближайшие соседи, дальше всё шире
        summed = numpy.asarray(only.filter(ImageFilter.GaussianBlur(radius)), numpy.float32)
        weight = numpy.asarray(sure.filter(ImageFilter.GaussianBlur(radius)), numpy.float32) / 255
        fill = empty & (weight > .04)
        colors[fill] = summed[fill] / weight[fill][:, None]
        empty &= ~fill
    own = Image.fromarray(colors.clip(0, 255).astype(numpy.uint8), "RGB")
    own = own.resize(image.size, Image.BILINEAR)
    strength = alpha.point([min(round((255 - v) * 1.8), 255) for v in range(256)])
    result = Image.composite(own, image.convert("RGB"), strength).convert("RGBA")
    result.putalpha(image.getchannel("A"))
    return result


def compose(image, mask, back="clear", edge=0, soft=0, clean=False, edits=None):
    """Накладывает маску и фон. back: clear, цвет («white», «#ff5c39») или «image:путь»."""
    from PIL import Image, ImageChops, ImageOps
    alpha = refine(mask, edge, soft).resize(image.size, Image.LANCZOS)
    if edits is not None:  # поверх маски нейросети идут правки кистью
        alpha = edits.apply(alpha)
    result = clean_edge(image, alpha) if clean else image.copy()
    result.putalpha(ImageChops.darker(image.getchannel("A"), alpha))  # прежняя прозрачность жива
    if back == "clear":
        return result
    if back.startswith("image:"):
        scene, _ = load_picture(back[6:])
        base = ImageOps.fit(scene, image.size, Image.LANCZOS)  # заполняет кадр, лишнее обрезано
        solid = Image.new("RGBA", image.size, "white")
        solid.alpha_composite(base)
        base = solid
    else:
        base = Image.new("RGBA", image.size, back)
    base.alpha_composite(result)
    return base.convert("RGB")


def cutout(path, folder, back="clear", net=None, cancelled=_never, edge=0, soft=0, masks=None,
           clean=False, edits=None):
    """Убирает фон и сохраняет результат. masks хранит найденные маски: смена фона и краёв
    после этого происходит без повторного запуска нейросети."""
    from PIL import Image
    image, profile = load_picture(path)
    mask = masks.get(path) if masks is not None else None
    if mask is None:
        flat = Image.new("RGBA", image.size, "white")
        flat.alpha_composite(image)
        mask = raw_mask(flat, net)
        if masks is not None:
            masks[path] = mask
    if cancelled():
        raise Cancelled()
    image = compose(image, mask, back, edge, soft, clean, edits)
    ext = "png" if back == "clear" else "jpg"
    part = draft(folder, ext)
    try:
        extra = {"icc_profile": profile} if profile else {}
        if ext == "jpg":
            image.save(part, "JPEG", quality=94, subsampling=0, **extra)
        else:
            image.save(part, "PNG", **extra)
        target = free_path(folder, _stem(path) + " — без фона", ext)
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)
