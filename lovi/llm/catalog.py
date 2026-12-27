"""Три модели чата LOVI AI. Здесь только адрес репозитория и вариант сжатия: точное имя файла,
размер и контрольную сумму программа спрашивает у Hugging Face перед скачиванием."""

# ключ, название, репозиторий, сжатие, ≈ГБ, лицензия, для чего, что умеет, думает ли
MODELS = (
    ("qwen35-08b", "Qwen 3.5 · 0.8B", "unsloth/Qwen3.5-0.8B-GGUF", "Q4_K_M", 0.5,
     "Apache 2.0", "Самая лёгкая", "Старый ноутбук: короткие ответы", True),
    ("qwen35-2b", "Qwen 3.5 · 2B", "lmstudio-community/Qwen3.5-2B-GGUF", "Q4_K_M", 1.3,
     "Apache 2.0", "Начни с неё", "Лёгкая и быстрая: команды LOVI, короткие тексты", True),
    ("qwen35-4b", "Qwen 3.5 · 4B", "lmstudio-community/Qwen3.5-4B-GGUF", "Q4_K_M", 3.4,
     "Apache 2.0", "Умнее и с «глазом»", "Понимает команды увереннее и читает картинки", True),
)
# модели прошлых версий: LOVI ими больше не пользуется. Лежат на диске — просим удалить (сами не стираем)
LEGACY = {
    "qwen35-9b": "Qwen 3.5 · 9B", "gemma4-e2b": "Gemma 4 · E2B", "gemma4-e4b": "Gemma 4 · E4B",
    "gemma4-12b": "Gemma 4 · 12B", "gemma4-26b": "Gemma 4 · 26B", "gemma4-31b": "Gemma 4 · 31B",
    "phi4-mini": "Phi-4 mini", "r1-8b": "DeepSeek R1 · 8B", "gpt-oss-20b": "gpt-oss · 20B",
    "mistral-24b": "Mistral Small · 24B", "qwen36-27b": "Qwen 3.6 · 27B", "qwen36-35b": "Qwen 3.6 · 35B",
    "qwen38-27b": "Qwen 3.8 · 27B", "qwen4-35b": "Qwen 4 · 35B", "muse-30b": "Muse Glimmer 1.5 · 30B",
    "tlite-8b": "T-lite 2.1 · 8B", "qolda-5b": "Qolda · 5B", "qolda-9b": "Qolda · 9B",
    "ocr-paddle": "PaddleOCR-VL 1.6", "ocr-glm": "GLM-OCR", "ocr-lighton": "LightOnOCR-2",
    "ocr-qwen3b": "Qwen2.5-VL 3B", "ocr-qwen7b": "Qwen2.5-VL 7B",
    "flux2k": "FLUX.2 klein (картинки)", "zimage": "Z-Image Turbo (картинки)", "zimage-full": "Z-Image (картинки)",
    "sd15": "Stable Diffusion 1.5 (картинки)", "acestep": "ACE-Step (музыка)", "heartmula": "HeartMuLa (музыка)",
    "qwen3tts": "Qwen3-TTS (озвучка)", "supertonic": "Supertonic (озвучка)", "hunyuan15": "HunyuanVideo 1.5 (видео)",
    "ltx23": "LTX 2.3 (видео)", "wan13": "Wan 1.3B (видео)", "wan5b": "Wan 5B (видео)",
}
# оценки на глаз, для карточки «кому поручить код»: тексты, русский, код, рассуждения, скорость (1–5)
RATES = {"qwen35-08b": (1, 1, 1, 1, 5), "qwen35-2b": (2, 2, 1, 2, 5), "qwen35-4b": (3, 3, 2, 3, 4)}
RATE_NAMES = ("Тексты", "Русский язык", "Код", "Рассуждения", "Скорость")


# эта модель качается вместе с «глазом» (mmproj): читает картинки и «Текст с экрана».
# Вес выше уже с ним: 2,7 + 0,7 ГБ
SEES = ("qwen35-4b",)

DEFAULT, SMALL, TINY = "qwen35-2b", "qwen35-4b", "qwen35-08b"   # основная, с «глазом», совсем лёгкая


def starter(ram, fit):
    """Что скачать первым: 2B, она быстрая на любом компьютере. 0.8B — только если не влезает и она."""
    return TINY if fit(find(DEFAULT)["gb"], ram) == "no" else DEFAULT


def disk(model):
    """Сколько ГБ скачается."""
    return model["gb"]


def memory_for(gb):
    """Сколько памяти в компьютере желательно."""
    return 6 if gb < 2 else 8 if gb < 5 else 16 if gb < 8 else 24 if gb < 16 else 32


KEYS = ("key", "name", "repo", "quant", "gb", "license", "tag", "about", "thinks")


_overlay = {"add": [], "moved": {}, "retired": {}}


def overlay(data):
    """Свежий список с сервера (уже проверенный shelf.clean)."""
    _overlay.update(data)


def retired(key):
    """{"successor", "note"}, если модель больше не раздаём, иначе None."""
    return _overlay["retired"].get(key)


def models():
    found = [dict(zip(KEYS, row)) for row in MODELS]     # моделей всегда три: «add» из списка с сервера не берём
    for model in found:
        model.update(_overlay["moved"].get(model["key"], {}))
    return found


def find(key):
    return next((m for m in models() if m["key"] == key), None)
