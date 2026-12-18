"""LOVI AI внутри офисных инструментов: та же локальная модель, что в чате LOVI AI.

Word, Grid и PDF зовут rewrite() в фоне: модель правит текст по готовому указанию и возвращает
только результат, без пояснений. Ничего не уходит в интернет."""
import re

from ..toolwork import Failed

ASKS = {
    "better": "Улучши текст: сделай его ясным, грамотным и живым. Смысл, факты и язык оригинала сохрани.",
    "fix": "Исправь орфографию, пунктуацию и грамматику. Больше ничего не меняй.",
    "short": "Сократи текст примерно вдвое, сохранив главное.",
    "long": "Раскрой текст подробнее: добавь пояснения и детали, без воды и выдумок.",
    "formal": "Перепиши в деловом, вежливом тоне.",
    "simple": "Перепиши проще и понятнее, короткими предложениями.",
    "en": "Переведи на английский язык.",
    "kk": "Переведи на казахский язык.",
    "ru": "Переведи на русский язык.",
    "more": "Продолжи этот текст в том же стиле: один-два абзаца.",
    "sum": "Сделай выжимку: 3–6 коротких пунктов с главным.",
    "title": "Придумай короткий заголовок к этому тексту. Ответь только заголовком.",
}
TITLES = {"better": "Улучшить", "fix": "Исправить ошибки", "short": "Короче", "long": "Подробнее",
          "formal": "Деловой тон", "simple": "Проще", "en": "English", "kk": "Қазақша", "ru": "Русский",
          "more": "Продолжить", "sum": "Выжимка", "title": "Заголовок"}
SYSTEM = ("Ты — редактор текста внутри программы LOVI. Выполни указание и верни ТОЛЬКО готовый текст: "
          "без вступлений, кавычек, пояснений и разметки Markdown, если её не было в исходнике.")
LIMIT = 12000   # знаков за раз: больше модель не удержит вместе с ответом


def model_path(settings):
    """Скачанная модель чата LOVI AI или None."""
    from ..llm import catalog, store
    shelf = store.Store(settings.get("llm_folder") or None)
    chosen = settings.get("llm_model")
    if chosen and shelf.path(chosen):
        return shelf.path(chosen)
    for model in catalog.models():
        found = shelf.path(model["key"])
        if found:
            return found
    return None


def clean(text):
    """Убрать то, что модели любят дописывать: размышления, кавычки вокруг всего, «Вот текст:»."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = re.sub(r"^(вот|конечно|готово)[^\n:]{0,40}:\s*\n", "", text, flags=re.I)
    if len(text) > 2 and text[0] in "«\"“" and text[-1] in "»\"”":
        text = text[1:-1].strip()
    return text


def job(settings, mode, text, extra=""):
    """Задача для фоновой работы (progress, cancelled) → готовый текст."""
    ask = ASKS.get(mode, mode)
    source = (text or "").strip()
    if not source:
        raise Failed("нет текста: выдели фрагмент или напиши что-нибудь")
    if len(source) > LIMIT:
        raise Failed(f"слишком длинно для одного раза: выдели фрагмент до {LIMIT // 1000} тысяч знаков")

    def work(progress, cancelled):
        path = model_path(settings)
        if not path:
            raise Failed("сначала скачай LOVI AI: открой LOVI AI и нажми «Скачать»")
        from ..llm import engine
        server = engine.shared()
        progress(.05, "Запускаю LOVI AI")
        server.await_warm(path, progress, cancelled)
        server.start(path, progress, cancelled)
        progress(.6, "LOVI AI пишет")
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": f"{ask}{(' ' + extra) if extra else ''}\n\nТекст:\n{source}"}]
        answer = server.chat(messages, False, lambda *_: None, cancelled, temperature=.3)
        result = clean(answer[0] if isinstance(answer, (tuple, list)) else answer)
        if not result:
            raise Failed("модель вернула пустой ответ — попробуй ещё раз")
        progress(1.0, "Готово")
        return result

    return work
