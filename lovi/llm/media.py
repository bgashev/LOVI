"""Картинки и видео (stable-diffusion.cpp) и озвучка (sherpa-onnx, а клонирование голоса —
llama-tts) на своём компьютере."""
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
from . import engine

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"

# части: (репозиторий Hugging Face, путь в нём, ключ командной строки)
IMAGE = (
    dict(key="zimage", adult=True, name="Z-Image Turbo", gb=6.7, ram=16, license="Apache 2.0",
         tag="Лучшее качество", about="Фотореализм и надписи на английском",
         tip="Нужна видеокарта от 4 ГБ, без неё картинка рисуется очень долго.",
         args=("--cfg-scale", "1.0", "--steps", "8"), side=1024,
         rate=(("Реализм", 5), ("Детали", 4), ("Скорость", 3), ("Слабый ПК", 2)),
         parts=(("leejet/Z-Image-Turbo-GGUF", "z_image_turbo-Q4_K.gguf", "--diffusion-model"),
                ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "--vae"),
                ("unsloth/Qwen3-4B-Instruct-2507-GGUF",
                 "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "--llm"))),
    dict(key="sd15", adult=True, name="Stable Diffusion 1.5", gb=1.8, ram=8, license="OpenRAIL-M",
         tag="Слабый компьютер", about="Старая, но лёгкая: эскизы и фоны",
         tip="Запросы лучше писать по-английски. Лица и руки выходят слабо.",
         args=("--cfg-scale", "7", "--steps", "20"), side=512,
         rate=(("Реализм", 2), ("Детали", 2), ("Скорость", 4), ("Слабый ПК", 4)),
         parts=(("second-state/stable-diffusion-v1-5-GGUF",
                 "stable-diffusion-v1-5-pruned-emaonly-Q8_0.gguf", "-m"),)),
    dict(key="flux2k", name="FLUX.2 klein 4B", gb=5.3, ram=16, license="Apache 2.0",
         tag="Быстрое качество", about="Новое поколение: чёткие картинки за 4 шага",
         tip="Запросы лучше по-английски. Нужна видеокарта, иначе очень долго.",
         args=("--cfg-scale", "1.0", "--steps", "4"), side=1024, new=True,
         rate=(("Реализм", 4), ("Детали", 5), ("Скорость", 4), ("Слабый ПК", 2)),
         parts=(("leejet/FLUX.2-klein-4B-GGUF", "flux-2-klein-4b-Q4_0.gguf",
                 "--diffusion-model"),
                ("Comfy-Org/flux2-klein-4B", "split_files/vae/flux2-vae.safetensors", "--vae"),
                ("unsloth/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf", "--llm"))),
    dict(key="zimage-full", adult=True, name="Z-Image", gb=7.9, ram=16, license="Apache 2.0",
         tag="Разнообразие", about="Полная версия: больше стилей и вариантов, но медленнее",
         tip="Рисует в несколько раз дольше, чем Turbo. Нужна видеокарта.",
         args=("--cfg-scale", "5.0", "--steps", "28"), side=1024, new=True,
         rate=(("Реализм", 5), ("Детали", 5), ("Скорость", 1), ("Слабый ПК", 1)),
         parts=(("unsloth/Z-Image-GGUF", "z-image-Q4_K_M.gguf", "--diffusion-model"),
                ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "--vae"),
                ("unsloth/Qwen3-4B-Instruct-2507-GGUF",
                 "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "--llm"))),
)
VIDEO = (
    dict(key="wan5b", adult=True, name="Wan 2.2 · 5B", gb=8.5, ram=16, license="Apache 2.0",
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
    dict(key="wan13", adult=True, name="Wan 2.1 · 1.3B", gb=6.6, ram=16, license="Apache 2.0",
         tag="Карта послабее", about="Короткий ролик 480p: легче, чем Wan 2.2",
         tip="Хватает видеокарты поскромнее. Запрос лучше по-английски.",
         args=("-M", "vid_gen", "--cfg-scale", "6.0", "--sampling-method", "euler",
               "--flow-shift", "3.0", "--steps", "20", "--video-frames", "33", "--fps", "16"),
         side=832, new=True,
         rate=(("Реализм", 3), ("Движение", 3), ("Скорость", 3), ("Слабый ПК", 3)),
         parts=(("Comfy-Org/Wan_2.1_ComfyUI_repackaged",
                 "split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
                 "--diffusion-model"),
                ("Comfy-Org/Wan_2.1_ComfyUI_repackaged",
                 "split_files/vae/wan_2.1_vae.safetensors", "--vae"),
                ("city96/umt5-xxl-encoder-gguf", "umt5-xxl-encoder-Q4_K_M.gguf", "--t5xxl"))),
    # настройки автора модели: CFG 1, сдвиг 5; шагов он советует 50, берём 30 ради времени
    dict(key="hunyuan15", name="HunyuanVideo 1.5", gb=12.7, ram=32,
         license="Tencent Hunyuan Community",
         tag="32 ГБ памяти", about="Ролик 480p на пару секунд: упор на плавное движение",
         tip="Нужны видеокарта от 8 ГБ и 32 ГБ памяти. Запрос лучше по-английски. "
             "Лицензия не действует в ЕС, Великобритании и Южной Корее.",
         args=("-M", "vid_gen", "--cfg-scale", "1.0", "--sampling-method", "euler",
               "--flow-shift", "5.0", "--steps", "30", "--video-frames", "49", "--fps", "24"),
         side=832, new=True,
         rate=(("Реализм", 4), ("Движение", 5), ("Скорость", 2), ("Слабый ПК", 1)),
         parts=(("jayn7/HunyuanVideo-1.5_T2V_480p-GGUF",
                 "480p_distilled/hunyuanvideo1.5_480p_t2v_cfg_distilled-Q4_K_M.gguf",
                 "--diffusion-model"),
                ("Comfy-Org/HunyuanVideo_1.5_repackaged",
                 "split_files/vae/hunyuanvideo15_vae_fp16.safetensors", "--vae"),
                ("mradermacher/Qwen2.5-VL-7B-Instruct-GGUF",
                 "Qwen2.5-VL-7B-Instruct.Q4_K_M.gguf", "--llm"),
                ("Comfy-Org/HunyuanVideo_1.5_repackaged",
                 "split_files/text_encoders/byt5_small_glyphxl_fp16.safetensors", "--t5xxl"))),
    # ускоренная (distilled) сборка: CFG 1 и 8 шагов; кадров должно быть 8k+1
    dict(key="ltx23", name="LTX-2.3", gb=25.6, ram=32, license="LTX-2 Community License",
         tag="Видео со звуком", about="Ролик на пару секунд сразу со звуком",
         tip="Нужны видеокарта от 8 ГБ и 32 ГБ памяти, качать около 26 ГБ. Запрос лучше "
             "по-английски, звуки тоже можно описать. Крупным компаниям нужна платная лицензия.",
         args=("-M", "vid_gen", "--cfg-scale", "1.0", "--sampling-method", "euler",
               "--steps", "8", "--video-frames", "49", "--fps", "24"),
         side=832, new=True,
         rate=(("Реализм", 5), ("Движение", 4), ("Скорость", 2), ("Слабый ПК", 1)),
         parts=(("unsloth/LTX-2.3-GGUF", "distilled-1.1/ltx-2.3-22b-distilled-1.1-Q4_K_M.gguf",
                 "--diffusion-model"),
                ("unsloth/LTX-2.3-GGUF", "vae/ltx-2.3-22b-distilled_video_vae.safetensors",
                 "--vae"),
                ("unsloth/LTX-2.3-GGUF", "vae/ltx-2.3-22b-distilled_audio_vae.safetensors",
                 "--audio-vae"),
                ("unsloth/gemma-3-12b-it-qat-GGUF", "gemma-3-12b-it-qat-Q4_K_M.gguf", "--llm"),
                ("unsloth/LTX-2.3-GGUF",
                 "text_encoders/ltx-2.3-22b-distilled_embeddings_connectors.safetensors",
                 "--embeddings-connectors"))),
)


def _voice(key, name, code, size, tag, about, license_):
    return dict(key=key, name=name, gb=size / 1e9, ram=4, license=license_, tag=tag, about=about,
                tip="Работает и без видеокарты. Перед рекламой проверь условия голоса.",
                archive=(SHERPA + f"vits-piper-{code}.tar.bz2", size),
                rate=(("Естественность", 3), ("Скорость", 5), ("Слабый ПК", 5)))


SUPERTONIC = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2"
CLONE = "ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF"
KAZAKH = re.compile("[әғқңөұүһі]", re.I)
VOICE = (
    dict(key="supertonic", name="Supertonic 3", gb=0.13, ram=4, license="OpenRAIL-M",
         tag="10 голосов", about="Живая и чистая речь, 31 язык, очень быстро",
         tip="Работает без видеокарты. Казахского нет. Номер голоса выбирается у поля ввода.",
         archive=(SHERPA + SUPERTONIC, 128774318), voices=10, new=True,
         rate=(("Естественность", 4), ("Скорость", 5), ("Слабый ПК", 5))),
    dict(key="qwen3tts", name="Qwen3-TTS · клон", gb=2.3, ram=16, license="Apache 2.0",
         tag="Клонирует голос", about="Читает текст голосом из твоего образца записи",
         tip="Клонируй только свой голос или с согласия человека. Образец: 5–20 секунд "
             "чистой речи. Казахского нет. Без видеокарты — долго.",
         engine="clone", new=True,
         rate=(("Естественность", 5), ("Скорость", 2), ("Слабый ПК", 2)),
         parts=((CLONE, "Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf", "-m"),
                (CLONE, "mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf", "--mmproj"))),
    _voice("irina", "Ирина", "ru_RU-irina-medium", 67153308, "Русский, женский",
           "Спокойный дикторский голос", "см. карточку голоса"),
    _voice("dmitri", "Дмитрий", "ru_RU-dmitri-medium", 67188551, "Русский, мужской",
           "Ровный мужской голос", "см. карточку голоса"),
    _voice("issai", "Қазақша", "kk_KZ-issai-high", 129278805, "Казахский",
           "Для двуязычных объявлений", "CC BY 4.0 (ISSAI)"),
    _voice("amy", "Amy", "en_US-amy-medium", 67223746, "Английский, женский",
           "Для английских вставок", "см. карточку голоса"),
)
# музыка: движок audio.cpp (Apache 2.0), модели одним файлом GGUF. ACE-Step берём в bf16:
# в q8_0 его планировщик сбивается и сочиняет не то (так написано в документации движка)
GGUF = "audio-cpp/audio.cpp-gguf"
MUSIC = (
    dict(key="acestep", family="ace_step", name="ACE-Step 1.5", gb=10.1, ram=16, license="MIT",
         tag="Песни и минусовки", about="Музыка по описанию: с вокалом по твоим словам или без",
         tip="Опиши жанр, настроение и инструменты. Слова песни пиши после строки «Слова:». "
             "Нужна хорошая видеокарта.",
         parts=((GGUF, "ACE-Step1.5-GGUF/turbo/ace-step-1.5-turbo-bf16.gguf", "--model"),),
         rate=(("Качество", 4), ("Русский вокал", 3), ("Скорость", 4), ("Слабый ПК", 1)),
         new=True),
    dict(key="heartmula", family="heartmula", name="HeartMuLa 3B", gb=7.7, ram=16,
         license="Apache 2.0", tag="Песня по словам",
         about="Поёт твой текст: английский, китайский, японский, корейский, испанский",
         tip="Русского и казахского нет. Нужны слова после «Слова:», а в описании метки "
             "по-английски через запятую. Нужна хорошая видеокарта.",
         parts=((GGUF, "HeartMuLa-GGUF/heartmula-q8_0.gguf", "--model"),),
         rate=(("Вокал", 4), ("Русский вокал", 1), ("Скорость", 2), ("Слабый ПК", 1)),
         new=True),
)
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
LENGTHS = (30, 60, 120, 180)
LYRICS = re.compile(r"^[ \t]*(слова|текст(?: песни)?|lyrics)[ \t]*:[ \t]*", re.I | re.M)
KINDS = {"image": IMAGE, "video": VIDEO, "voice": VOICE, "music": MUSIC}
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


def music_path():
    exe = "audiocpp_cli.exe" if os.name == "nt" else "audiocpp_cli"
    if frozen():
        here = Path(sys.executable).parent
        base = here.parent / "Resources" if sys.platform == "darwin" else here
        own = next((base / "audio").rglob(exe), None)
        return str(own) if own else None
    return os.environ.get("LOVI_AUDIO") or shutil.which("audiocpp_cli")


def music_problem():
    return "" if music_path() else "в этой сборке нет движка музыки"


def split_lyrics(text):
    """(описание, слова): слова — всё после строки «Слова:»."""
    found = LYRICS.search(text)
    if not found:
        return text.strip(), ""
    return text[:found.start()].strip(), text[found.end():].strip()


def sung_language(lyrics):
    if KAZAKH.search(lyrics):
        return "kk"
    return "ru" if re.search("[а-яё]", lyrics, re.I) else "en"


def music_command(binary, model, files, prompt, seconds, output, backend="", seed=-1):
    about, lyrics = split_lyrics(prompt)
    (_, path, flag), = model["parts"]
    line = [binary, "--task", "gen", "--family", model["family"],
            flag, files[path.rsplit("/", 1)[-1]],
            "--backend", backend or ("metal" if sys.platform == "darwin" else "vulkan"),
            "--out", output]
    if seed >= 0:
        line += ["--seed", str(seed)]
    if model["family"] == "ace_step":
        if not about:
            about = "song"
        line += ["--task-route", "text2music", "--text", about,
                 "--lyrics", lyrics or "[Instrumental]", "--duration-seconds", str(seconds),
                 "--session-option", "ace_step.mem_saver=true"]
        if lyrics:  # иначе планировщик переписывает описание и может убрать вокал
            line += ["--language", sung_language(lyrics),
                     "--request-option", "use_cot_caption=false"]
        return line
    if not lyrics:
        raise Failed("HeartMuLa поёт только по словам: добавь их после строки «Слова:». "
                     "Для музыки без вокала возьми ACE-Step")
    if re.search("[а-яё" + "әғқңөұүһі]", lyrics, re.I):
        raise Failed("HeartMuLa не поёт по-русски и по-казахски: возьми ACE-Step")
    tags = ",".join(t.strip() for t in re.split(r"[,;\n]+", about) if t.strip()) or "pop"
    return line + ["--lyrics", lyrics, "--request-option", f"tags={tags}",
                   "--request-option", f"duration_sec={seconds}",
                   "--session-option", "heartmula.mem_saver=true"]


def make_music(store, key, prompt, seconds, output, progress, cancelled, popen=subprocess.Popen,
               binary=None):
    if forbidden(prompt):
        raise Failed(FORBIDDEN)
    binary = binary or music_path()
    if not binary:
        raise Failed(music_problem())
    if len(prompt) > 6000:
        raise Failed("слишком длинный текст: сократи слова песни")
    model = find(key)
    line = music_command(binary, model, model_files(store, key), prompt, seconds, output)
    # хода по шагам движок не сообщает, поэтому только подпись
    try:
        run_engine(line, lambda share, _: progress(share, "Сочиняю музыку"), cancelled, popen)
    except Failed as problem:
        if not NO_MEMORY.search(str(problem)):
            raise
        # видеопамяти не хватило: тот же расчёт на процессоре, дольше, но получится
        progress(.05, "Видеопамяти мало: считаю на процессоре, это дольше")
        run_engine(line, lambda share, _: progress(share, "Сочиняю музыку на процессоре"),
                   cancelled, popen, env={"GGML_VK_VISIBLE_DEVICES": "999"})
    if not os.path.isfile(output):
        raise Failed("движок закончил, но файла нет")
    progress(1.0, "Готово")
    return output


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


MARKS = re.compile(r"```.*?```|`|\*\*|__|~~|^#{1,6}\s*|^\s*[-*•]\s+|^\s*>\s*|!?\[([^\]]*)\]\([^)]*\)",
                   re.M | re.S)
LINKS = re.compile(r"https?://\S+|www\.\S+")
SKIP = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]")


def speakable(text):
    """Разметка, ссылки и значки голосу не нужны: на них модели часто обрывают фразу."""
    text = MARKS.sub(lambda m: m.group(1) or "", text)
    text = LINKS.sub(" ", text)
    text = SKIP.sub("", text).replace("—", " — ").replace("«", "").replace("»", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def sentences(text, limit=160):
    parts = []
    for piece in re.split(r"(?<=[.!?…;:])\s+|\n+", speakable(text)):
        while len(piece) > limit:
            cut = piece.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            parts.append(piece[:cut])
            piece = piece[cut:].strip()
        if piece:
            parts.append(piece)
    return parts


def language(text):
    """Язык озвучки по буквам текста; казахского у новых голосов нет."""
    if KAZAKH.search(text):
        raise Failed("этот голос не знает казахского: выбери голос «Қазақша»")
    return "ru" if re.search("[а-яё]", text, re.I) else "en"


def _tts(folder):
    import sherpa_onnx
    style = next(Path(folder).rglob("tts.json"), None)
    if style:
        return _supertonic(style.parent)
    root = next((p.parent for p in Path(folder).rglob("tokens.txt")), None)
    net = next(root.glob("*.onnx"), None) if root else None
    if not net:
        raise Failed("файлы голоса повреждены: удали голос и скачай заново")
    config = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
            model=str(net), tokens=str(root / "tokens.txt"),
            data_dir=str(root / "espeak-ng-data")), num_threads=2))
    return sherpa_onnx.OfflineTts(config)


def _supertonic(root):
    import sherpa_onnx
    part = {name: str(root / f"{name}.int8.onnx") for name in
            ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")}
    model = sherpa_onnx.OfflineTtsSupertonicModelConfig(
        tts_json=str(root / "tts.json"), unicode_indexer=str(root / "unicode_indexer.bin"),
        voice_style=str(root / "voice.bin"), **part)
    voice = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(supertonic=model, num_threads=2)))

    class Voice:
        def generate(self, text, sid=0, speed=1.0):
            how = sherpa_onnx.GenerationConfig()
            how.sid, how.speed, how.num_steps = sid, speed, 8
            how.extra = {"lang": language(text)}
            return voice.generate(text, how)

    return Voice()


def say(voice, part, sid, speed, depth=0):
    """Одна фраза → [(звук, частота)]. Модель иногда проглатывает хвост длинной фразы:
    если звука заметно меньше, чем нужно на столько букв, режем пополам и говорим по кускам."""
    import numpy as np
    made = voice.generate(part, sid=sid, speed=speed)
    samples = np.asarray(made.samples, np.float32)
    letters = len(re.findall(r"\w", part))
    seconds = len(samples) / max(1, made.sample_rate)
    need = letters / (22.0 * max(.5, speed))   # самая быстрая речь — ~22 буквы в секунду
    if letters > 12 and seconds < need * .6 and depth < 3:
        middle = part.rfind(" ", 0, len(part) // 2 + 8)
        if middle > 8:
            return say(voice, part[:middle].strip(), sid, speed, depth + 1) \
                + say(voice, part[middle:].strip(), sid, speed, depth + 1)
    return [(samples, made.sample_rate)] if len(samples) else []


def speak(store, key, text, speed, output, progress, cancelled, load=_tts, sid=0):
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
        pieces, rate = say(voice, part, sid, speed), rate
        for samples, rate in pieces:
            sound += [samples, np.zeros(int(rate * .18), np.float32)]
    if not sound:
        raise Failed("голос ничего не произнёс: попробуй другой текст или другой голос")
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
def frozen():
    return bool(getattr(sys, "frozen", False))


def child_command(job):
    if frozen():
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

    if job.get("serve"):
        return speak_serve(job["folder"])
    try:
        speak(Folder(), "", job["text"], job["speed"], job["output"], progress, lambda: False,
              sid=job.get("sid", 0))
    except Exception as error:
        print("!" + str(error).replace("\n", " ")[:250], flush=True)
        return 1
    return 0


def speak_serve(folder, source=None, load=_tts):
    """Модель открыта один раз: задания приходят строками JSON, на каждое отвечаем ok или !причина."""
    voice = None
    for raw in source or sys.stdin.buffer:
        try:
            job = json.loads(raw.decode("utf-8"))
            if voice is None:
                voice = load(ascii_copy(folder))
            loaded = voice

            class Folder:
                def place(self, _):
                    return Path(folder)

            speak(Folder(), "", job["text"], job["speed"], job["output"], lambda *_: None,
                  lambda: False, load=lambda _: loaded, sid=job.get("sid", 0))
            print("ok", flush=True)
        except Exception as error:
            print("!" + str(error).replace("\n", " ")[:250], flush=True)
    return 0


def speak_apart(store, key, text, speed, output, progress, cancelled, popen=subprocess.Popen,
                sid=0):
    with tempfile.TemporaryDirectory() as temp:
        job = os.path.join(temp, "job.json")
        with open(job, "w", encoding="utf-8") as file:
            json.dump({"folder": str(store.place(key)), "text": text, "speed": speed,
                       "output": output, "sid": sid}, file, ensure_ascii=False)
        flags = 0x08000000 if os.name == "nt" else 0
        root = str(Path(__file__).resolve().parents[2])
        log = os.path.join(temp, "err.txt")
        errors = open(log, "wb")
        process = popen(child_command(job), stdout=subprocess.PIPE, stderr=errors,
                        stdin=subprocess.DEVNULL, creationflags=flags,
                        cwd=None if getattr(sys, "frozen", False) else root,
                        env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        problem, tail = "", ""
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
            errors.close()
            try:
                with open(log, encoding="utf-8", errors="replace") as file:
                    tail = (file.read().strip().splitlines() or [""])[-1][:160]
            except OSError:
                pass
    if code or not os.path.isfile(output):
        raise Failed(problem or (f"движок озвучки завершился с кодом {code}: {tail}" if code
                                 else "озвучить не получилось"))
    return output


# --- клонирование голоса (llama-tts из той же сборки llama.cpp) --------------------------
def clone_engine():
    server = engine.server_path()
    if not server:
        return None
    tool = Path(server).with_name("llama-tts.exe" if os.name == "nt" else "llama-tts")
    return str(tool) if tool.is_file() else None


def chunks(text, limit=320):
    """Куски по несколько предложений: движок на каждый кусок открывает модель заново."""
    made = []
    for part in sentences(text, limit):
        if made and len(made[-1]) + len(part) < limit:
            made[-1] += " " + part
        else:
            made.append(part)
    return made


def sample_to_wav(sample, target):
    """Образец голоса любого формата (хоть из видео) — в wav: первые полминуты."""
    import imageio_ffmpeg
    flags = 0x08000000 if os.name == "nt" else 0
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error", "-i", sample,
                           "-vn", "-t", "30", "-ac", "1", "-ar", "24000", target],
                          capture_output=True, creationflags=flags)
    if done.returncode or not os.path.isfile(target):
        raise Failed("не получилось прочитать образец голоса: возьми другую запись")


def speak_clone(store, key, text, sample, output, progress, cancelled, binary=None,
                popen=subprocess.Popen, convert=sample_to_wav):
    binary = binary or clone_engine()
    if not binary:
        raise Failed("в этой сборке нет движка клонирования голоса")
    parts = chunks(text)
    if not parts:
        raise Failed("нечего озвучивать")
    lang = language(text)
    files = model_files(store, key)
    model = find(key)
    flags = 0x08000000 if os.name == "nt" else 0
    with tempfile.TemporaryDirectory() as temp:
        # внутри только короткие латинские имена: путь с русскими буквами движок не осилит
        progress(.03, "Слушаю образец")
        convert(sample, os.path.join(temp, "ref.wav"))
        line = [binary]
        for (_, path, flag) in model["parts"]:
            line += [flag, files[path.rsplit("/", 1)[-1]]]
        sound, form = [], None
        for index, part in enumerate(parts):
            progress(.05 + .9 * index / len(parts),
                     f"Говорю твоим голосом: {index + 1} из {len(parts)}")
            name = f"part{index}.wav"
            process = popen([*line, "-p", part, "--tts-lang", lang, "--tts-speaker-file",
                             "ref.wav", "-n", "1200", "-o", name], cwd=temp,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, creationflags=flags)
            try:
                while True:
                    if cancelled():
                        raise Cancelled()
                    try:
                        code = process.wait(timeout=.3)
                        break
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if process.poll() is None:
                    process.kill()
            made = os.path.join(temp, name)
            if code or not os.path.isfile(made):
                raise Failed("движок голоса не справился. Возможно, не хватило памяти")
            with wave.open(made, "rb") as piece:
                form = piece.getparams()
                sound.append(piece.readframes(piece.getnframes()))
        pause = bytes(int(form.framerate * .18) * form.nchannels * form.sampwidth)
        with wave.open(output, "wb") as out:
            out.setparams(form)
            out.writeframes(pause.join(sound))
    progress(1.0, "Готово")
    return output


if __name__ == "__main__":
    sys.exit(speak_child(sys.argv[1]))
