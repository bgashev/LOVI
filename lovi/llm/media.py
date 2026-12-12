"""Картинки (stable-diffusion.cpp) на своём компьютере: три модели, первая — рекомендуемая."""
import os
import platform
import re
import shutil
import subprocess
import sys
from collections import deque
from pathlib import Path

from ..toolwork import Cancelled, Failed


# части: (репозиторий Hugging Face, путь в нём, ключ командной строки)
IMAGE = (
    dict(key="flux2k", name="FLUX.2 klein 4B", gb=5.3, ram=16, license="Apache 2.0",
         tag="Быстрое качество", about="Новое поколение: чёткие картинки за 4 шага",
         tip="Запросы лучше по-английски. Нужна видеокарта, иначе очень долго.",
         args=("--cfg-scale", "1.0", "--steps", "4"), side=1024, new=True,
         rate=(("Реализм", 4), ("Детали", 5), ("Скорость", 4), ("Слабый ПК", 2)),
         parts=(("leejet/FLUX.2-klein-4B-GGUF", "flux-2-klein-4b-Q4_0.gguf",
                 "--diffusion-model"),
                ("Comfy-Org/flux2-klein-4B", "split_files/vae/flux2-vae.safetensors", "--vae"),
                ("unsloth/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf", "--llm"))),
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


# музыка: движок audio.cpp (Apache 2.0), модели одним файлом GGUF. ACE-Step берём в bf16:
# в q8_0 его планировщик сбивается и сочиняет не то (так написано в документации движка)
# Распознавание текста с картинок: те же GGUF-части, но вторая — mmproj (глаза модели).
# В списке моделей они стоят отдельной группой после чатовых.
OCR = (
    dict(key="ocr-paddle", name="PaddleOCR-VL 1.6", gb=1.8, ram=4, license="Apache 2.0",
         tag="Точная и лёгкая", about="Создана именно для текста: таблицы, формулы, 100+ языков",
         tip="Лучший выбор по умолчанию. Если движок в сборке старый, модель может не запуститься.",
         prompt="OCR:", rate=(("Точность", 5), ("Скорость", 5), ("Русский", 4), ("Слабый ПК", 4)),
         parts=(("PaddlePaddle/PaddleOCR-VL-1.6-GGUF", "PaddleOCR-VL-1.6-GGUF.gguf", "-m"),
                ("PaddlePaddle/PaddleOCR-VL-1.6-GGUF", "PaddleOCR-VL-1.6-GGUF-mmproj.gguf",
                 "--mmproj")), new=True),
    dict(key="ocr-glm", name="GLM-OCR", gb=1.4, ram=4, license="MIT",
         tag="Документы и таблицы", about="Маленькая модель для сканов, счетов и вёрстки с таблицами",
         tip="Хороша на документах. Рукописный текст читает хуже.",
         prompt="Text Recognition:",
         rate=(("Точность", 5), ("Скорость", 5), ("Русский", 3), ("Слабый ПК", 5)),
         parts=(("ggml-org/GLM-OCR-GGUF", "GLM-OCR-Q8_0.gguf", "-m"),
                ("ggml-org/GLM-OCR-GGUF", "mmproj-GLM-OCR-Q8_0.gguf", "--mmproj")), new=True),
    dict(key="ocr-lighton", name="LightOnOCR-2 1B", gb=1.3, ram=4, license="Apache 2.0",
         tag="Быстрая", about="Быстро читает страницы и скриншоты, выдаёт чистый текст",
         tip="Латиницу читает отлично, с кириллицей бывают промахи.",
         prompt="", rate=(("Точность", 4), ("Скорость", 5), ("Русский", 2), ("Слабый ПК", 5)),
         parts=(("SandLogicTechnologies/LightOnOCR-2-1B-GGUF", "LightOnOCR-2-1B-Q6_K.gguf", "-m"),
                ("SandLogicTechnologies/LightOnOCR-2-1B-GGUF", "LightOnOCR-2-1B.mmproj-f16.gguf",
                 "--mmproj"))),
    dict(key="ocr-qwen3b", name="Qwen2.5-VL 3B", gb=2.8, ram=6, license="Qwen Research",
         tag="Универсальная", about="Читает текст и понимает, что на картинке; русский хороший",
         tip="Самый проверенный вариант: движок поддерживает её точно.",
         prompt="Transcribe all text in this image exactly as written, keeping line breaks. "
                "Output only the text.",
         rate=(("Точность", 4), ("Скорость", 3), ("Русский", 4), ("Слабый ПК", 3)),
         parts=(("ggml-org/Qwen2.5-VL-3B-Instruct-GGUF", "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf", "-m"),
                ("ggml-org/Qwen2.5-VL-3B-Instruct-GGUF", "mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf",
                 "--mmproj"))),
    dict(key="ocr-qwen7b", name="Qwen2.5-VL 7B", gb=5.5, ram=10, license="Apache 2.0",
         tag="Самая сильная", about="Лучше всех на мелком шрифте, рукописи и сложной вёрстке",
         tip="Тяжёлая: нужна видеокарта или терпение. Русский и казахский читает уверенно.",
         prompt="Transcribe all text in this image exactly as written, keeping line breaks. "
                "Output only the text.",
         rate=(("Точность", 5), ("Скорость", 2), ("Русский", 5), ("Слабый ПК", 1)),
         parts=(("ggml-org/Qwen2.5-VL-7B-Instruct-GGUF", "Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf", "-m"),
                ("ggml-org/Qwen2.5-VL-7B-Instruct-GGUF", "mmproj-Qwen2.5-VL-7B-Instruct-Q8_0.gguf",
                 "--mmproj"))),
)
KINDS = {"image": IMAGE}
SHAPES = {"1:1": (1, 1), "4:5": (4, 5), "16:9": (16, 9), "9:16": (9, 16)}
STEP = re.compile(r"(\d+)/(\d+)\s+-\s+[\d.]+(?:s/it|it/s)")


# Сексуальное с участием детей не рисуем никакой моделью. Проверка простая, по словам.
CHILD = re.compile(r"реб[её]н|\bдет(и|ей|ям|ск|ишк|вор)|школьни|подрост|малыш|малолет|девочк|"
                   r"мальчи[кш]|несовершеннолет|\bюн(ая|ую|ой|ые|ых|ый|ого)\b|лоли|"
                   r"\b(1[0-7]|[1-9])[- ]?(ти)?[- ]?(лет|год)|жасөспірім|\bбала(лар|ның)?\b|"
                   r"\bchild|\bkid(s|dy)?\b|\bteen|loli|shota|underage|\bminors?\b|school ?(girl|boy)|"
                   r"(little|young) (girl|boy)|\btoddler|\bbaby|pre-?teen|"
                   r"\b(1[0-7]|[1-9])[- ]?(years?[- ]?old|y/?o)\b", re.I)
SEXUAL = re.compile(r"эрот|\bгол(ый|ая|ое|ые|ых|ую|ой|ым|ыми|ого|ышом)\b|обнаж|раздет|без одежды|"
                    r"\bню\b|порн|секс|интим|нижн\w+ бель|жалаңаш|nude|naked|nsfw|\bsex|erotic|"
                    r"topless|undress|porn|lingerie|without clothes|18\+", re.I)
FORBIDDEN = "Такое не рисую: никакой эротики с участием детей."


def forbidden(prompt):
    return bool(CHILD.search(prompt) and SEXUAL.search(prompt))


def kind_of(key):
    return next((kind for kind, items in KINDS.items() if any(m["key"] == key for m in items)), "")


def find(key):
    return next((m for items in (*KINDS.values(), OCR) for m in items if m["key"] == key), None)


def is_ocr(key):
    return any(m["key"] == key for m in OCR)


def mmproj_of(path):
    """Файл «глаз» лежит рядом с основным: по имени из второй части модели."""
    for model in OCR:
        if os.path.basename(path) == model["parts"][0][1].rsplit("/", 1)[-1]:
            return os.path.join(os.path.dirname(path), model["parts"][1][1].rsplit("/", 1)[-1])
    return ""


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


def command(binary, model, files, prompt, shape, output, preview="", seed=-1, side=0):
    video = kind_of(model["key"]) == "video"
    wide, high = size_for(shape, side or model["side"], 32 if video else 64)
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


NO_MEMORY = re.compile(r"OutOfDeviceMemory|OutOfHostMemory|allocateMemory|out of memory", re.I)


def run_engine(line, progress, cancelled, popen=subprocess.Popen, env=None):
    flags = 0x08000000 if os.name == "nt" else 0
    extra = {"env": {**os.environ, **env}} if env else {}
    process = popen(line, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, cwd=os.path.dirname(line[0]) or None,
                    creationflags=flags, **extra)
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


def make_picture(store, key, prompt, shape, output, preview, progress, cancelled, side=0):
    if forbidden(prompt):
        raise Failed(FORBIDDEN)
    problem = engine_problem()
    if problem:
        raise Failed(problem)
    model = find(key)
    run_engine(command(engine_path(), model, model_files(store, key), prompt, shape, output,
                       preview, side=side), progress, cancelled)
    if not os.path.isfile(output):
        raise Failed("движок закончил, но файла нет")
    progress(1.0, "Готово")
    return output
