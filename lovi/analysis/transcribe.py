"""Ноты «по записи»: голос и сопровождение разбираются по отдельности. Без Qt."""
from .. import toolwork
from . import backing, beatnet, dsp, notenet, pianonet

# чем слушать ноты: ключ → (название, пояснение)
NETS = {"fast": ("Быстрая", "Любая музыка, голос отдельно"),
        "piano": ("Transkun · рояль", "Только рояль, с педалью. 57 МБ и около 2 ГБ памяти")}


def slot(net):
    """Где в разборе лежат ноты этой нейросети."""
    return "heard_piano" if net == "piano" else "heard"


def hear_piano(audio, progress=lambda *_: None, cancelled=lambda: False, sessions=None):
    """То же, что hear, но рояль слушает Transkun: голос не отделяется, есть педаль."""
    if sessions is None:
        if not pianonet.ready():
            pianonet.fetch(lambda v: progress(
                .25 * v, f"Скачиваю Transkun ({pianonet.MEGABYTES} МБ, один раз)"), cancelled)
        sessions = pianonet.sessions()
    progress(.25, "Transkun слушает рояль")
    notes, pedal = pianonet.listen(
        audio, *sessions, lambda v: progress(.25 + .7 * v, "Transkun слушает рояль"), cancelled)
    return {"voice": [], "back": notes, "pedal": pedal}


def hear(audio, minus_cache, progress=lambda *_: None, cancelled=lambda: False,
         session=None, separate=None):
    """{"voice": ноты голоса, "back": ноты остального}. audio — (2, N) при 44100 Гц.

    session и separate(audio, cache) — подмены нейросетей в проверках."""
    if session is None:
        if not notenet.ready():
            progress(.02, "Скачиваю нейросеть нот")
            notenet.fetch(cancelled=cancelled)
        session = beatnet.session(notenet.NAME)
    progress(.05, "Отделяю голос")
    if separate is None:
        minus = backing.make(audio, minus_cache,
                             lambda v, line: progress(.05 + .6 * v, line), cancelled)
    else:
        minus = separate(audio, minus_cache)
    part = backing.share(audio, minus)
    low = lambda x: dsp.halve(x.mean(axis=0).astype("float32"))

    def listen(x, a, b, line):
        if cancelled():
            raise toolwork.Cancelled()
        return notenet.listen(low(x), session, lambda v: progress(a + (b - a) * v, line), cancelled)

    if part < backing.HARDLY:   # инструментал или соло рояля: делить нечего
        return {"voice": [], "back": listen(audio, .65, .95, "Слушаю ноты")}
    sung = listen(audio[:, :minus.shape[1]] - minus, .65, .8, "Слушаю голос")
    return {"voice": sung, "back": listen(minus, .8, .95, "Слушаю инструменты")}
