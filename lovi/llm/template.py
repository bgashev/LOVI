"""Шаблон разговора внутри модели. У некоторых (Qolda) размышление вписано намертво: просьбу «не думай» они не слышат,
и короткий ответ тянется минутами. Для таких готовим рядом исправленный шаблон с выключателем."""
import os
import re
import struct

SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
HARD = re.compile(r"\{\{-?\s*'<\|im_start\|>assistant\\n<think>\\n'\s*-?\}\}")
SWITCH = ("{%- if enable_thinking is defined and enable_thinking is false %}{{- '<|im_start|>assistant\\n<think>\\n\\n</think>\\n\\n' }}"
          "{%- else %}{{- '<|im_start|>assistant\\n<think>\\n' }}{%- endif %}")


def read(path):
    """tokenizer.chat_template из файла GGUF; None — нет или файл не тот."""
    try:
        with open(path, "rb") as file:
            magic, _, _, count = struct.unpack("<4sIQQ", file.read(24))
            if magic != b"GGUF":
                return None

            def word():
                return file.read(struct.unpack("<Q", file.read(8))[0])

            def skip(kind):
                if kind == 8:
                    file.seek(struct.unpack("<Q", file.read(8))[0], 1)
                elif kind == 9:
                    inner, many = struct.unpack("<IQ", file.read(12))
                    if inner in SIZES:
                        file.seek(SIZES[inner] * many, 1)
                    else:
                        for _ in range(many):
                            skip(inner)
                else:
                    file.seek(SIZES[kind], 1)
            for _ in range(min(count, 4096)):
                name, kind = word(), struct.unpack("<I", file.read(4))[0]
                if name == b"tokenizer.chat_template" and kind == 8:
                    return word().decode("utf-8", "replace")
                skip(kind)
    except (OSError, struct.error, KeyError, MemoryError, OverflowError, ValueError):
        pass
    return None


def fixed(model, folder):
    """Путь к исправленному шаблону или None, если модель и так умеет не думать."""
    text = read(model)
    if not text or "enable_thinking" in text or not HARD.search(text):
        return None
    path = os.path.join(folder, "template-" + re.sub(r"\W+", "-", os.path.basename(model)) + ".jinja")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write(HARD.sub(lambda _: SWITCH, text))
        return path
    except OSError:
        return None
