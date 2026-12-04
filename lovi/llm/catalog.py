"""Витрина моделей. Здесь только адрес репозитория и вариант сжатия: точное имя файла,
размер и контрольную сумму программа спрашивает у Hugging Face перед скачиванием."""

# ключ, название, репозиторий, сжатие, ≈ГБ, лицензия, для чего, что умеет, думает ли
MODELS = (
    ("qwen35-2b", "Qwen 3.5 · 2B", "lmstudio-community/Qwen3.5-2B-GGUF", "Q4_K_M", 1.3,
     "Apache 2.0", "Слабый компьютер", "Быстрые ответы, черновики, короткие тексты", True),
    ("phi4-mini", "Phi-4 mini", "unsloth/Phi-4-mini-instruct-GGUF", "Q4_K_M", 2.5,
     "MIT", "Лёгкая", "Логика и английский; по-русски слабее остальных", False),
    ("qwen35-4b", "Qwen 3.5 · 4B", "lmstudio-community/Qwen3.5-4B-GGUF", "Q4_K_M", 2.7,
     "Apache 2.0", "Начни с неё", "Разумный баланс для ноутбука с 8 ГБ", True),
    ("gemma4-e2b", "Gemma 4 · E2B", "ggml-org/gemma-4-E2B-it-GGUF", "Q4_0", 2.8,
     "Apache 2.0", "Лёгкая от Google", "Переписать, перевести, ответить на вопрос", True),
    ("gemma4-e4b", "Gemma 4 · E4B", "ggml-org/gemma-4-E4B-it-GGUF", "Q4_0", 4.6,
     "Apache 2.0", "Тексты", "Заметно связнее младшей, всё ещё лёгкая", True),
    ("qwen35-9b", "Qwen 3.5 · 9B", "lmstudio-community/Qwen3.5-9B-GGUF", "Q4_K_M", 5.6,
     "Apache 2.0", "Для 16 ГБ", "Сценарии, разбор текста, код", True),
    ("gemma4-12b", "Gemma 4 · 12B", "ggml-org/gemma-4-12B-it-GGUF", "Q4_0", 7.2,
     "Apache 2.0", "Умнее", "Длинные тексты и аккуратные переводы", True),
    ("gpt-oss-20b", "gpt-oss · 20B", "ggml-org/gpt-oss-20b-GGUF", "MXFP4", 12.1,
     "Apache 2.0", "GPT от OpenAI", "Открытая модель OpenAI: рассуждения и код", True),
    ("gemma4-26b", "Gemma 4 · 26B", "ggml-org/gemma-4-26B-A4B-it-GGUF", "Q4_0", 14.6,
     "Apache 2.0", "Мощный ПК", "Качество ближе к большим моделям", True),
    ("qwen36-35b", "Qwen 3.6 · 35B", "ggml-org/Qwen3.6-35B-A3B-GGUF", "Q4_K_M", 20.5,
     "Apache 2.0", "Самая большая", "Нужно 32 ГБ памяти и больше", True),
)
KEYS = ("key", "name", "repo", "quant", "gb", "license", "tag", "about", "thinks")


def models():
    return [dict(zip(KEYS, row)) for row in MODELS]


def find(key):
    return next((m for m in models() if m["key"] == key), None)
