"""Скрытый помощник: простую просьбу «нарисуй кота» текстовая модель переписывает так, как её
лучше всего поймёт генеративная нейросеть, и уже этот текст уходит в картинку, видео или музыку.

Просьба человека в чате не меняется: переписанное видно только движку. Не вышло (нет модели,
она не ответила, ответ странный) — молча берётся исходный текст."""
import re

from . import media

ADAPTING = "Адаптирую ваш промт под нейросеть"
KINDS = ("image", "video", "music")
LIMIT = {"image": 700, "video": 700, "music": 420}

COMMON = (
    "You are a prompt engineer for generative AI models. The user wrote a short, casual request in "
    "Russian, possibly with typos, slang or missing details. Rewrite it into one excellent prompt "
    "in English that a generative model will understand perfectly.\n"
    "Rules:\n"
    "- Fix typos and infer what the user clearly means; never change their idea, subject, count of "
    "objects, colors, mood or style they named. Do not invent unrelated objects or a story.\n"
    "- Add only what makes the result better and is consistent with the idea: composition, setting, "
    "lighting, materials, level of detail, style.\n"
    "- Any text that must appear in the result (a sign, a title, a caption, a logo word) stays "
    "verbatim in its original language and script, in double quotes.\n"
    "- Output ONLY the final prompt: one paragraph, no quotes around it, no title, no explanations, "
    "no markdown, no lists, no negative prompt.\n")

SPECIFIC = {
    "image": "Target: a text-to-image model. Describe subject, setting, composition and camera "
             "angle, lighting, color palette, medium or photographic style, mood. "
             "Natural descriptive sentences, 50-110 words.",
    "video": "Target: a text-to-video model. Describe the scene, the subject and its motion, camera "
             "movement, lighting, atmosphere and pace in present tense, as one continuous shot. "
             "50-110 words.",
    "music": "Target: a text-to-music model. Output a comma-separated list of tags and short "
             "phrases: genre, mood, tempo (BPM), key instruments, vocal type if the user wants "
             "vocals, production style. 15-35 words total. Do not write lyrics.",
}

PREFIX = re.compile(r"^\s*(?:final\s+)?(?:enhanced\s+)?(?:prompt|промт)\s*[:\-]\s*", re.I)
REFUSAL = re.compile(r"\b(i can('|no)t|i'm sorry|as an ai|unable to)\b", re.I)


def enabled(settings):
    return bool(settings.get("adapt_prompt", True))


def tidy(text, kind):
    """Ответ модели → чистый промт или "" (тогда берём исходный)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = PREFIX.sub("", text).strip().strip("`").strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'«»":
        text = text[1:-1].strip()
    text = re.sub(r"[*_#]+", "", text)
    text = " ".join(text.split())
    if len(text) < 8 or REFUSAL.search(text[:80]) or media.forbidden(text):
        return ""
    return text[:LIMIT[kind]].rsplit(" ", 1)[0] if len(text) > LIMIT[kind] else text


def adapt(server, kind, wanted, cancelled):
    """Исходная просьба → промт для нейросети (английский). Пустая строка — не получилось."""
    if kind == "music":   # слова песни остаются как есть: переписываем только описание звучания
        about, lyrics = media.split_lyrics(wanted)
        if not about:
            return ""
    else:
        about, lyrics = wanted, ""
    pieces = []
    history = [{"role": "system", "content": COMMON + SPECIFIC[kind]},
               {"role": "user", "content": about}]
    server.chat(history, False, lambda _, piece: pieces.append(piece or ""), cancelled,
                temperature=.4)
    fixed = tidy("".join(pieces), kind)
    if not fixed:
        return ""
    return f"{fixed}\n\nСлова:\n{lyrics}" if lyrics else fixed
