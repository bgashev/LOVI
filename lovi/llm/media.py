"""Модели LOVI AI кроме чатовой: распознавание текста с картинок (OCR). Рисования больше нет."""
import os
import re



# Рисование картинок убрано (18 дек 2026): модели FLUX.2 klein, Z-Image Turbo и SD 1.5 больше не
# предлагаются, а скачанные раньше папки этих моделей удаляются при запуске LOVI AI.
IMAGE = ()
RETIRED = ("flux2k", "zimage", "sd15")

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
KINDS = {}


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


