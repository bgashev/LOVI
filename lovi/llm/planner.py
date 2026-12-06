"""Задача в несколько этапов: «напиши пост, озвучь, сделай обложку, собери в zip».

Модель сама составляет план, человек его правит, потом этапы идут по очереди: каждый получает
то, что сделал предыдущий. Здесь только логика без окон, чтобы её можно было проверить."""
import json
import re

from ..toolwork import Cancelled, Failed  # noqa: F401

KINDS = ("text", "voice", "image", "pack")
TITLES = {"text": "Текст", "voice": "Озвучка", "image": "Обложка", "pack": "Архив"}
WORKING = {"text": "Пишу текст", "voice": "Озвучиваю", "image": "Рисую обложку",
           "pack": "Собираю архив"}
HINTS = {"text": "что написать", "voice": "пусто — озвучу написанный текст",
         "image": "что нарисовать", "pack": "пусто — положу всё сделанное"}
LIMIT = 7
DONE = {"text": "", "voice": "аудио", "image": "картинка", "pack": "zip"}

# какие слова в просьбе говорят о каком этапе
WORDS = (("text", r"(напиши|придумай|сочини|составь|сгенерируй|подготовь)\w*\s+(\w+\s+){0,3}"
                  r"(текст|пост|сценари|статью|описани|подпис|заметк|рассказ|стих|историю|письм|реч)"),
         ("voice", r"(озвуч|озвуч[ие]ть|голосом|начитай|прочитай вслух|аудио|войс|voice)"),
         ("image", r"(обложк|картинк|постер|баннер|иллюстраци|изображени|превью|аватар|арт\b)"),
         ("pack", r"(\bzip\b|\bрар\b|\brar\b|\b7z\b|архив|упакуй|запакуй|собери (всё|все) (это )?в)"))

SYSTEM = (
    "Ты составляешь план из нескольких этапов для задачи пользователя. Доступные этапы: "
    "text (написать текст), voice (озвучить текст голосом), image (нарисовать картинку, "
    "например обложку), pack (собрать результаты в один zip-архив). "
    "Ответь ТОЛЬКО JSON без пояснений в виде "
    '{"title": "короткое название задачи", "steps": [{"kind": "text", "prompt": "..."}]}. '
    f"Этапов от 2 до {LIMIT}, порядок важен: следующий этап получает результат предыдущего. "
    "В prompt для text напиши, что именно написать (тема, стиль, длина, язык). "
    "Для voice оставь prompt пустым, если надо озвучить написанный текст. "
    "Для image опиши картинку по-английски, одной строкой, с настроением и светом. "
    "Для pack prompt пустой. Не добавляй этапов, о которых не просили.")


def wants(question):
    """Просьба из двух и больше разных этапов («текст и озвучка», «сделай и собери в zip»)."""
    text = " " + question.lower().replace("ё", "е") + " "
    if re.match(r"\s*(как|почему|зачем|что такое|можешь ли|умеешь|где)\b", text):
        return False
    found = {kind for kind, pattern in WORDS if re.search(pattern, text)}
    return len(found) >= 2 and ("text" in found or "image" in found or "voice" in found)


def quick(question):
    """План по ключевым словам: запасной вариант, когда модель не ответила как надо."""
    text = " " + question.lower().replace("ё", "е") + " "
    found = []
    for kind, pattern in WORDS:
        match = re.search(pattern, text)
        if match:
            found.append((match.start(), kind))
    order = {kind: n for n, kind in enumerate(KINDS)}
    kinds = [kind for _, kind in sorted(set(found), key=lambda f: order[f[1]])]
    steps = []
    for kind in kinds:
        prompt = ""
        if kind == "text":
            prompt = question.strip()
        elif kind == "image":
            prompt = question.strip()
        steps.append({"kind": kind, "prompt": prompt})
    return {"title": title_of(question), "steps": steps}


def title_of(question):
    words = re.sub(r"\s+", " ", question).strip(" .!?")
    return (words[:42].rsplit(" ", 1)[0] if len(words) > 42 else words) or "Задача"


def tidy(steps):
    """Только известные этапы, без пустых повторов, архив строго в конце."""
    out = []
    for step in steps if isinstance(steps, list) else []:
        if not isinstance(step, dict) or step.get("kind") not in KINDS:
            continue
        kind = step["kind"]
        prompt = str(step.get("prompt") or "").strip()[:600]
        if kind == "pack" and any(s["kind"] == "pack" for s in out):
            continue
        out.append({"kind": kind, "prompt": prompt})
    packs = [s for s in out if s["kind"] == "pack"]
    out = [s for s in out if s["kind"] != "pack"] + packs
    return out[:LIMIT]


def parse(text, question=""):
    """JSON из ответа модели (с ограждением или без) → {"title", "steps"}; иначе quick()."""
    body = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    found = re.search(r"\{.*\}", body, re.S)
    if found:
        try:
            data = json.loads(found[0])
            steps = tidy(data.get("steps"))
            if len(steps) >= 2:
                title = str(data.get("title") or "").strip()[:60] or title_of(question)
                return {"title": title, "steps": steps}
        except (ValueError, AttributeError):
            pass
    return quick(question)


def missing(steps, have):
    """Чего не хватает для запуска: have(kind) → есть ли модель. [(номер, что сказать)]."""
    lacking = []
    for number, step in enumerate(steps):
        kind = step["kind"]
        if kind in ("voice", "image") and not have(kind):
            lacking.append((number, "нужна модель голоса" if kind == "voice"
                            else "нужна модель картинок"))
        if kind == "voice" and not any(s["kind"] == "text" for s in steps[:number]) \
                and not step["prompt"]:
            lacking.append((number, "нечего озвучивать: добавь этап «Текст» раньше"))
        if kind == "pack" and not any(s["kind"] in ("text", "voice", "image")
                                      for s in steps[:number]):
            lacking.append((number, "в архиве пока нечего"))
    return lacking


def execute(steps, tools, state, cancelled):
    """Идём по этапам. tools[kind](prompt, state) → путь к файлу или текст.

    state: {"stage": номер, "share": 0..1, "text": последний текст, "files": [пути],
    "results": [краткие итоги]} — карточка смотрит в него, пока всё идёт."""
    state.update(stage=0, share=0.0, text="", files=[], results=[], error="")
    for number, step in enumerate(steps):
        if cancelled():
            raise Cancelled()
        state["stage"], state["share"] = number, 0.0
        result = tools[step["kind"]](step["prompt"], state)
        state["share"] = 1.0
        if step["kind"] == "text":
            state["text"] = result
            state["results"].append(f"{len(result)} знаков")
        else:
            if isinstance(result, str) and result not in state["files"]:
                state["files"].append(result)
            state["results"].append(DONE[step["kind"]])
        state["note"] = ""
    state["stage"] = len(steps)
    return state["files"]

