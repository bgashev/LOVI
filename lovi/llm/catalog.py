"""Витрина моделей. Здесь только адрес репозитория и вариант сжатия: точное имя файла,
размер и контрольную сумму программа спрашивает у Hugging Face перед скачиванием."""

# ключ, название, репозиторий, сжатие, ≈ГБ, лицензия, для чего, что умеет, думает ли
MODELS = (
    ("qwen35-08b", "Qwen 3.5 · 0.8B", "unsloth/Qwen3.5-0.8B-GGUF", "Q4_K_M", 0.5,
     "Apache 2.0", "Самая лёгкая", "Старый ноутбук: короткие ответы", True),
    ("qwen35-2b", "Qwen 3.5 · 2B", "lmstudio-community/Qwen3.5-2B-GGUF", "Q4_K_M", 1.3,
     "Apache 2.0", "Слабый компьютер", "Быстрые ответы, черновики, короткие тексты", True),
    ("phi4-mini", "Phi-4 mini", "unsloth/Phi-4-mini-instruct-GGUF", "Q4_K_M", 2.5,
     "MIT", "Лёгкая", "Логика и английский; по-русски слабее остальных", False),
    ("qwen35-4b", "Qwen 3.5 · 4B", "lmstudio-community/Qwen3.5-4B-GGUF", "Q4_K_M", 3.4,
     "Apache 2.0", "Начни с неё", "Разумный баланс для ноутбука с 8 ГБ", True),
    ("gemma4-e2b", "Gemma 4 · E2B", "ggml-org/gemma-4-E2B-it-GGUF", "Q4_0", 2.8,
     "Apache 2.0", "Лёгкая от Google", "Переписать, перевести, ответить на вопрос", True),
    ("gemma4-e4b", "Gemma 4 · E4B", "ggml-org/gemma-4-E4B-it-GGUF", "Q4_0", 4.6,
     "Apache 2.0", "Тексты", "Заметно связнее младшей, всё ещё лёгкая", True),
    ("r1-8b", "DeepSeek R1 · 8B", "unsloth/DeepSeek-R1-0528-Qwen3-8B-GGUF", "Q4_K_M", 5.0,
     "MIT", "Рассуждения", "Задачи по шагам: расчёты и логика", True),
    ("qwen35-9b", "Qwen 3.5 · 9B", "lmstudio-community/Qwen3.5-9B-GGUF", "Q4_K_M", 6.5,
     "Apache 2.0", "Для 16 ГБ", "Сценарии, разбор текста, код", True),
    ("gemma4-12b", "Gemma 4 · 12B", "ggml-org/gemma-4-12B-it-GGUF", "Q4_0", 7.2,
     "Apache 2.0", "Умнее", "Длинные тексты и аккуратные переводы", True),
    ("gpt-oss-20b", "gpt-oss · 20B", "ggml-org/gpt-oss-20b-GGUF", "MXFP4", 12.1,
     "Apache 2.0", "GPT от OpenAI", "Открытая модель OpenAI: рассуждения и код", True),
    ("mistral-24b", "Mistral Small · 24B", "unsloth/Mistral-Small-3.2-24B-Instruct-2506-GGUF",
     "Q4_K_M", 14.3, "Apache 2.0", "Европейская", "Живые тексты и инструкции", False),
    ("gemma4-26b", "Gemma 4 · 26B", "ggml-org/gemma-4-26B-A4B-it-GGUF", "Q4_0", 14.6,
     "Apache 2.0", "Мощный ПК", "Качество ближе к большим моделям", True),
    ("qwen36-27b", "Qwen 3.6 · 27B", "ggml-org/Qwen3.6-27B-GGUF", "Q4_K_M", 19.1,
     "Apache 2.0", "Код", "Сильная в коде, нужна мощная машина", True),
    ("qwen36-35b", "Qwen 3.6 · 35B", "ggml-org/Qwen3.6-35B-A3B-GGUF", "Q4_K_M", 20.5,
     "Apache 2.0", "Самая большая", "Нужно 32 ГБ памяти и больше", True),
    ("qwen38-27b", "Qwen 3.8 · 27B", "unsloth/Qwen3.8-27B-GGUF", "Q4_K_M", 16.6,
     "Apache 2.0", "Новинка 2026", "Свежая и сильная: тексты, код, рассуждения", True),
    ("gemma4-31b", "Gemma 4 · 31B", "ggml-org/gemma-4-31B-it-GGUF", "Q4_0", 18.0,
     "Apache 2.0", "Старшая Gemma", "Самые связные тексты из семейства Google", True),
    ("tlite-8b", "T-lite 2.1 · 8B", "t-tech/T-lite-it-2.1-GGUF", "Q4_K_M", 5.0,
     "Apache 2.0", "Русские тексты", "Доучена на русском: письма, посты, команды", False),
    ("qolda-5b", "Qolda · 5B", "issai/Qolda-AVL-5B-GGUF", "Q4_K_M", 2.5,
     "Apache 2.0", "Казахский", "Казахский, русский и английский на слабом компьютере", False),
    ("qolda-9b", "Qolda · 9B", "issai/Qolda-AVL-9B-GGUF", "Q4_K_M", 5.0,
     "Apache 2.0", "Казахский", "Казахский, русский и английский: тексты и перевод", False),
    ("qwen4-35b", "Qwen 4 · 35B", "unsloth/Qwen4-35B-A3B-GGUF", "Q3_K_XL", 19.4,
     "Apache 2.0", "Новинка декабря", "Большие задачи; часть модели читает с быстрого диска", True),
    ("muse-30b", "Muse Glimmer 1.5 · 30B", "ggml-org/Muse-Glimmer-1.5-30B-GGUF", "Q4_K_M", 19.3,
     "Apache 2.0", "Для видеокарты", "Сложный код и длинные задачи", True),
)
# скачать надо больше, чем занимает в памяти: таблица слов Qwen 4 остаётся на диске
DISK = {"qwen4-35b": 30.9}
# больше не предлагаем: кто уже скачал, пользуется дальше, остальным не показываем
OLD = ("phi4-mini", "r1-8b", "mistral-24b", "qwen36-27b", "qwen36-35b")
KAZAKH = ("qolda-5b", "qolda-9b")
# оценки на глаз, для выбора: тексты, русский, код, рассуждения, скорость (1–5)
RATES = {
    "qwen35-08b": (1, 1, 1, 1, 5), "qwen35-2b": (2, 2, 1, 2, 5), "phi4-mini": (2, 1, 3, 3, 4),
    "qwen35-4b": (3, 3, 2, 3, 4), "gemma4-e2b": (3, 3, 1, 2, 4), "gemma4-e4b": (4, 3, 2, 3, 3),
    "r1-8b": (3, 2, 3, 4, 2), "qwen35-9b": (4, 4, 3, 4, 3), "gemma4-12b": (4, 4, 3, 4, 2),
    "gpt-oss-20b": (3, 3, 4, 5, 2), "mistral-24b": (4, 3, 3, 3, 1),
    "gemma4-26b": (5, 4, 4, 4, 1), "qwen36-27b": (4, 4, 5, 5, 1), "qwen36-35b": (5, 4, 5, 5, 1),
    "qwen38-27b": (5, 4, 5, 5, 1), "gemma4-31b": (5, 5, 4, 5, 1),
    "tlite-8b": (4, 5, 3, 3, 3), "qolda-5b": (3, 3, 2, 2, 4), "qolda-9b": (3, 4, 2, 3, 3),
    "qwen4-35b": (5, 4, 5, 5, 3), "muse-30b": (5, 4, 5, 5, 1),
}
RATE_NAMES = ("Тексты", "Русский язык", "Код", "Рассуждения", "Скорость")


# модели чата, которые качаются вместе с «глазом» (mmproj): читают картинки и «Текст с экрана».
# Вес выше уже с ним: 9B = 5,6 + 0,9 ГБ, 4B = 2,7 + 0,7 ГБ
SEES = ("qwen35-4b", "qwen35-9b")

TOP = ("qwen35-2b", "gemma4-e2b", "qwen35-4b", "gemma4-e4b", "qwen35-9b", "gemma4-12b",
       "gemma4-26b")   # семь моделей окна «Подбор»; цифры и слова о них — в fitness.py
DEFAULT, SMALL, TINY = "qwen35-9b", "qwen35-4b", "qwen35-2b"   # что советуем скачать первым


def starter(ram, fit, fast=True):
    """Модель под этот компьютер. 9B — где есть на чём считать быстро; без этого 4B: команды
    она понимает не хуже, а отвечает вдвое быстрее. 2B — только если не влезает и 4B."""
    if fast and fit(find(DEFAULT)["gb"], ram) != "no":
        return DEFAULT
    return SMALL if fit(find(SMALL)["gb"], ram) != "no" else TINY


def disk(model):
    """Сколько ГБ скачается."""
    return DISK.get(model["key"], model["gb"])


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
    found = [dict(zip(KEYS, row)) for row in MODELS]
    found += [dict(item, new=True) for item in _overlay["add"]]
    for model in found:
        model.update(_overlay["moved"].get(model["key"], {}))
    return found


def find(key):
    return next((m for m in models() if m["key"] == key), None)

NEW = ("qwen4-35b", "muse-30b", "qolda-9b")  # пометка «новая»
