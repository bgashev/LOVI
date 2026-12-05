"""Ноты «по записи»: голос и сопровождение разбираются по отдельности. Без Qt."""
from .. import toolwork
from . import backing, beatnet, dsp, notenet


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
