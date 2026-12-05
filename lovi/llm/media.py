"""Картинки и видео (stable-diffusion.cpp) и озвучка (sherpa-onnx) на своём компьютере."""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from collections import deque
from pathlib import Path

from ..toolwork import Cancelled, Failed

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"

# части: (репозиторий Hugging Face, путь в нём, ключ командной строки)
IMAGE = (
    dict(key="zimage", name="Z-Image Turbo", gb=6.7, ram=16, license="Apache 2.0",
         tag="Лучшее качество", about="Фотореализм и надписи на английском",
         tip="Нужна видеокарта от 4 ГБ, без неё картинка рисуется очень долго.",
         args=("--cfg-scale", "1.0", "--steps", "8"), side=1024,
         rate=(("Реализм", 5), ("Детали", 4), ("Скорость", 3), ("Слабый ПК", 2)),
         parts=(("leejet/Z-Image-Turbo-GGUF", "z_image_turbo-Q4_K.gguf", "--diffusion-model"),
                ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "--vae"),
                ("unsloth/Qwen3-4B-Instruct-2507-GGUF",
                 "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "--llm"))),
    dict(key="sd15", name="Stable Diffusion 1.5", gb=1.8, ram=8, license="OpenRAIL-M",
         tag="Слабый компьютер", about="Старая, но лёгкая: эскизы и фоны",
         tip="Запросы лучше писать по-английски. Лица и руки выходят слабо.",
         args=("--cfg-scale", "7", "--steps", "20"), side=512,
         rate=(("Реализм", 2), ("Детали", 2), ("Скорость", 4), ("Слабый ПК", 4)),
         parts=(("second-state/stable-diffusion-v1-5-GGUF",
                 "stable-diffusion-v1-5-pruned-emaonly-Q8_0.gguf", "-m"),)),
)
VIDEO = (
    dict(key="wan5b", name="Wan 2.2 · 5B", gb=8.5, ram=16, license="Apache 2.0",
         tag="Мощная видеокарта", about="Ролик на пару секунд по описанию",
         tip="Реально только с видеокартой от 8 ГБ. Запрос лучше по-английски.",
         args=("-M", "vid_gen", "--cfg-scale", "6.0", "--sampling-method", "euler",
               "--flow-shift", "3.0", "--steps", "20", "--video-frames", "49", "--fps", "24"),
         side=832,
         rate=(("Реализм", 4), ("Движение", 4), ("Скорость", 1), ("Слабый ПК", 1)),
         parts=(("QuantStack/Wan2.2-TI2V-5B-GGUF", "Wan2.2-TI2V-5B-Q4_K_M.gguf",
                 "--diffusion-model"),
                ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
                 "split_files/vae/wan2.2_vae.safetensors", "--vae"),
                ("city96/umt5-xxl-encoder-gguf", "umt5-xxl-encoder-Q4_K_M.gguf", "--t5xxl"))),
)


def _voice(key, name, code, size, tag, about, license_):
    return dict(key=key, name=name, gb=size / 1e9, ram=4, license=license_, tag=tag, about=about,
                tip="Работает и без видеокарты. Перед рекламой проверь условия голоса.",
                archive=(SHERPA + f"vits-piper-{code}.tar.bz2", size),
                rate=(("Естественность", 3), ("Скорость", 5), ("Слабый ПК", 5)))


VOICE = (
    _voice("irina", "Ирина", "ru_RU-irina-medium", 67153308, "Русский, женский",
           "Спокойный дикторский голос", "см. карточку голоса"),
    _voice("dmitri", "Дмитрий", "ru_RU-dmitri-medium", 67188551, "Русский, мужской",
           "Ровный мужской голос", "см. карточку голоса"),
    _voice("issai", "Қазақша", "kk_KZ-issai-high", 129278805, "Казахский",
           "Для двуязычных объявлений", "CC BY 4.0 (ISSAI)"),
    _voice("amy", "Amy", "en_US-amy-medium", 67223746, "Английский, женский",
           "Для английских вставок", "см. карточку голоса"),
)
KINDS = {"image": IMAGE, "video": VIDEO, "voice": VOICE}
SHAPES = {"1:1": (1, 1), "4:5": (4, 5), "16:9": (16, 9), "9:16": (9, 16)}
STEP = re.compile(r"(\d+)/(\d+)\s+-\s+[\d.]+(?:s/it|it/s)")


def kind_of(key):
    return next((kind for kind, items in KINDS.items() if any(m["key"] == key for m in items)), "")


def find(key):
    return next((m for items in KINDS.values() for m in items if m["key"] == key), None)


def size_for(shape, side, step=64):
    """Ширина и высота под формат: длинная сторона side, кратно step."""
    wide, high = SHAPES.get(shape, (1, 1))
    scale = side / max(wide, high)
    return tuple(max(step, round(v * scale / step) * step) for v in (wide, high))


def engine_path():
    exe = "sd-cli.exe" if os.name == "nt" else "sd-cli"
    if getattr(sys, "frozen", False):
        here = Path(sys.executable).parent
        base = here.parent / "Resources" if sys.platform == "darwin" else here
        own = base / "sd" / exe
        return str(own) if own.is_file() else None
    return os.environ.get("LOVI_SD") or shutil.which("sd-cli")


def engine_problem():
    """Почему картинки и видео здесь не запустятся, или пустая строка."""
    if sys.platform == "darwin":
        major = int((platform.mac_ver()[0] or "0").split(".")[0])
        if major < 26:
            return "картинки и видео на Mac работают только с macOS 26 и новее"
    return "" if engine_path() else "в этой сборке нет движка картинок"


def command(binary, model, files, prompt, shape, output, preview="", seed=-1):
    video = kind_of(model["key"]) == "video"
    wide, high = size_for(shape, model["side"], 32 if video else 64)
    line = [binary, *model["args"]]
    for (_, path, flag) in model["parts"]:
        line += [flag, files[path.rsplit("/", 1)[-1]]]
    line += ["-p", prompt, "-W", str(wide), "-H", str(high), "--seed", str(seed),
             "-o", output, "--offload-to-cpu", "--vae-tiling", "--diffusion-fa"]
    if preview:
        line += ["--preview", "proj", "--preview-path", preview, "--preview-interval", "1"]
    return line


def lines(stream):
    """Строки вывода движка: ход он переписывает через \\r."""
    buffer = b""
    while True:
        chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)
        if not chunk:
            break
        buffer += chunk
        *done, buffer = re.split(rb"[\r\n]", buffer)
        for line in done:
            if line:
                yield line.decode("utf-8", "replace")
    if buffer:
        yield buffer.decode("utf-8", "replace")


def run_engine(line, progress, cancelled, popen=subprocess.Popen):
    flags = 0x08000000 if os.name == "nt" else 0
    process = popen(line, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, cwd=os.path.dirname(line[0]) or None,
                    creationflags=flags)
    tail, share = deque(maxlen=40), .03
    progress(share, "Загружаю модель")
    import threading
    done = threading.Event()

    def watch():  # «Стоп» должен действовать, даже когда движок молчит
        while not done.wait(.3):
            if cancelled():
                process.kill()
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        for text in lines(process.stdout):
            tail.append(text)
            step = STEP.search(text)
            if step:
                now, total = int(step[1]), max(1, int(step[2]))
                share = max(share, .1 + .82 * min(1.0, now / total))
                progress(share, f"Рисую: шаг {now} из {total}")
        code = process.wait()
    finally:
        done.set()
        if process.poll() is None:
            process.kill()
    if cancelled():
        raise Cancelled()
    if code != 0:
        bad = [t.strip() for t in tail if "error" in t.lower()]
        reason = " ".join(bad[-2:])[:250]
        raise Failed("движок не справился" + (f": {reason}" if reason else
                     ". Возможно, не хватило памяти"))


def model_files(store, key):
    place = store.place(key)
    return {f.name: str(f) for f in place.rglob("*") if f.is_file()}


def make_picture(store, key, prompt, shape, output, preview, progress, cancelled):
    problem = engine_problem()
    if problem:
        raise Failed(problem)
    model = find(key)
    run_engine(command(engine_path(), model, model_files(store, key), prompt, shape, output,
                       preview), progress, cancelled)
    if not os.path.isfile(output):
        raise Failed("движок закончил, но файла нет")
    progress(1.0, "Готово")
    return output


def make_video(store, key, prompt, shape, output, preview, progress, cancelled):
    """Движок пишет AVI, в MP4 переводит ffmpeg, который уже есть в программе."""
    raw = os.path.splitext(output)[0] + ".avi"
    make_picture(store, key, prompt, shape, raw, preview, progress, cancelled)
    import imageio_ffmpeg
    flags = 0x08000000 if os.name == "nt" else 0
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error", "-i", raw,
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", output],
                          capture_output=True, creationflags=flags)
    if done.returncode or not os.path.isfile(output):
        return raw  # AVI тоже откроется плеером
    os.remove(raw)
    return output


def sentences(text, limit=300):
    parts = []
    for piece in re.split(r"(?<=[.!?…])\s+|\n+", text.strip()):
        while len(piece) > limit:
            cut = piece.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            parts.append(piece[:cut])
            piece = piece[cut:].strip()
        if piece:
            parts.append(piece)
    return parts


def _tts(folder):
    import sherpa_onnx
    root = next((p.parent for p in Path(folder).rglob("tokens.txt")), None)
    net = next(root.glob("*.onnx"), None) if root else None
    if not net:
        raise Failed("файлы голоса повреждены: удали голос и скачай заново")
    config = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
            model=str(net), tokens=str(root / "tokens.txt"),
            data_dir=str(root / "espeak-ng-data")), num_threads=2))
    return sherpa_onnx.OfflineTts(config)


def speak(store, key, text, speed, output, progress, cancelled, load=_tts):
    import numpy as np
    parts = sentences(text)
    if not parts:
        raise Failed("нечего озвучивать")
    progress(.05, "Открываю голос")
    # путь к данным произношения с русскими буквами библиотека на Windows не читает
    folder = ascii_copy(store.place(key))
    voice = load(folder)
    sound, rate = [], 22050
    for index, part in enumerate(parts):
        if cancelled():
            raise Cancelled()
        progress(.1 + .85 * index / len(parts), "Озвучиваю")
        made = voice.generate(part, sid=0, speed=speed)
        rate = made.sample_rate
        sound += [np.asarray(made.samples, np.float32), np.zeros(int(rate * .18), np.float32)]
    data = (np.clip(np.concatenate(sound[:-1]), -1, 1) * 32767).astype("<i2")
    with wave.open(output, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data.tobytes())
    progress(1.0, "Готово")
    return output


def ascii_copy(folder):
    folder = Path(folder)
    if os.name != "nt" or str(folder).isascii():
        return folder
    base = Path(os.environ.get("PROGRAMDATA") or tempfile.gettempdir())
    target = base / "LOVI" / "voices" / folder.name
    if not target.is_dir():
        shutil.copytree(folder, target)
    return target


# --- озвучка отдельным процессом ------------------------------------------------------
# у sherpa-onnx своя копия onnxruntime: в одном процессе с нашей она может не ужиться
def child_command(job):
    if getattr(sys, "frozen", False):
        return [sys.executable, "--speak", job]
    return [sys.executable, "-m", "lovi.llm.media", job]


def speak_child(job_path):
    """Тело дочернего процесса: задание в файле, ход — строками в stdout."""
    with open(job_path, encoding="utf-8") as file:
        job = json.load(file)

    class Folder:
        def place(self, _):
            return Path(job["folder"])

    def progress(share, caption):
        print(f"@{share:.3f} {caption}", flush=True)

    try:
        speak(Folder(), "", job["text"], job["speed"], job["output"], progress, lambda: False)
    except Exception as error:
        print("!" + str(error).replace("\n", " ")[:250], flush=True)
        return 1
    return 0


def speak_apart(store, key, text, speed, output, progress, cancelled, popen=subprocess.Popen):
    with tempfile.TemporaryDirectory() as temp:
        job = os.path.join(temp, "job.json")
        with open(job, "w", encoding="utf-8") as file:
            json.dump({"folder": str(store.place(key)), "text": text, "speed": speed,
                       "output": output}, file, ensure_ascii=False)
        flags = 0x08000000 if os.name == "nt" else 0
        root = str(Path(__file__).resolve().parents[2])
        process = popen(child_command(job), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                        stdin=subprocess.DEVNULL, creationflags=flags,
                        cwd=None if getattr(sys, "frozen", False) else root,
                        env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        problem = ""
        try:
            for line in lines(process.stdout):
                if cancelled():
                    raise Cancelled()
                if line.startswith("@"):
                    share, _, caption = line[1:].partition(" ")
                    progress(float(share), caption)
                elif line.startswith("!"):
                    problem = line[1:]
            code = process.wait()
        finally:
            if process.poll() is None:
                process.kill()
    if code or not os.path.isfile(output):
        raise Failed(problem or "озвучить не получилось")
    return output


if __name__ == "__main__":
    sys.exit(speak_child(sys.argv[1]))
