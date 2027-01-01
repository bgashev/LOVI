"""Тяжёлый счёт инструментов в отдельном процессе: голос, увеличение, фон.

Сам запуск, ход и отмена живут в analysis/apart.py. Здесь только то, что передаётся туда и
обратно. Каждая функция окна бросает apart.Unavailable, если процесс не поднялся: тогда
инструмент считает по-старому, у себя в потоке."""
import os

from .lazynp import np

from .analysis import apart
from . import journal


def _never(*_):
    return False


def outside():
    """Считать надо в другом процессе? В самом дочернем — уже нет."""
    return not apart.inside


def _give(image):
    """Картинка → массив, который понимают обе стороны."""
    return np.asarray(image.convert("RGBA" if "A" in image.getbands() else "RGB"))


def _picture(folder, name):
    from PIL import Image
    return Image.fromarray(np.load(os.path.join(folder, name)))


# --- со стороны окна -----------------------------------------------------------------
def split(path, targets, kind, studio, progress, cancelled):
    ask = {"path": str(path), "targets": [str(t) for t in targets], "kind": kind, "studio": studio}
    return apart.run("split", ask, None, progress, cancelled, litter=ask["targets"])[0]


def upscale(image, key, factor, progress, cancelled):
    """(картинка, сколько секунд считала сама нейросеть)."""
    made = []
    spent, _ = apart.run("upscale", {"key": key, "factor": factor}, None,
                         lambda share, _="": progress(share), cancelled, arrays={"in": _give(image)},
                         take=lambda folder: made.append(_picture(folder, "out.npy")))
    return made[0], spent


def mask(image, cancelled=_never):
    made = []
    apart.run("mask", {}, None, _never, cancelled, arrays={"in": _give(image)},
              take=lambda folder: made.append(_picture(folder, "out.npy")))
    return made[0]


def masks(paths, each, cancelled):
    """Маски пачки за один запуск нейросети. each(номер, маска или None) — по мере готовности."""
    def ready(folder, number):
        name = f"{number}.npy"
        found = _picture(folder, name) if os.path.exists(os.path.join(folder, name)) else None
        each(number, found)

    apart.run("masks", {"paths": [str(p) for p in paths]}, None, _never, cancelled, event=ready)


def erase(picture, selection, progress, cancelled, strong=False, variant=0):
    """«Стереть объект»: открытие нейросети замораживало окно на секунды, здесь оно никому не мешает."""
    made = []
    apart.run("erase", {"strong": strong, "variant": variant}, None, progress, cancelled, stay=True,
              arrays={"in": _give(picture), "mask": np.asarray(selection.convert("L"))},
              take=lambda folder: made.append(_picture(folder, "out.npy")))
    return made[0]


def book(ask, progress=_never, cancelled=_never):
    """Страницы сканера → PDF или картинки."""
    from .scan import book as own
    try:
        return apart.run("book", ask, None, progress, cancelled)[0]
    except apart.Unavailable:
        return own.make(ask, progress, cancelled)


def wake_eraser():
    """Инструмент открыли: нейросеть грузится заранее, пока человек выделяет."""
    import threading

    def work():
        try:
            apart.run("wake", {}, stay=True)
        except Exception:
            journal.note()                    # не вышло заранее — откроется при работе
    threading.Thread(target=work, daemon=True).start()


# --- со стороны дочернего процесса ---------------------------------------------------
def _split(folder, ask, progress, cancelled, tell):
    from . import voice
    return voice.make(ask["path"], ask["targets"], ask["kind"], progress, cancelled,
                      studio=ask["studio"])


def _upscale(folder, ask, progress, cancelled, tell):
    from .neural import upscaler
    clock = []
    made = upscaler.upscale(_picture(folder, "in.npy"), ask["key"], ask["factor"], progress,
                            cancelled, clock)
    np.save(os.path.join(folder, "out.npy"), _give(made))
    return clock[0]


def _mask(folder, ask, progress, cancelled, tell):
    from . import toolwork
    np.save(os.path.join(folder, "out.npy"), np.asarray(toolwork.raw_mask(_picture(folder, "in.npy"))))


def _masks(folder, ask, progress, cancelled, tell):
    from . import toolwork
    for number, path in enumerate(ask["paths"]):
        if cancelled():
            raise toolwork.Cancelled()
        try:
            found = toolwork.raw_mask(toolwork.on_white(toolwork.load_picture(path)[0]))
            np.save(os.path.join(folder, f"{number}.npy"), np.asarray(found))
        except toolwork.Failed:
            pass        # файл не открылся: окно само скажет об этом человеку
        tell({"ready": number})


def _erase(folder, ask, progress, cancelled, tell):
    from .neural import inpaint
    made = inpaint.erase(_picture(folder, "in.npy"), _picture(folder, "mask.npy"), progress, cancelled,
                         strong=ask.get("strong", False), variant=ask.get("variant", 0))
    np.save(os.path.join(folder, "out.npy"), _give(made))


def _wake(folder, ask, progress, cancelled, tell):
    from .neural import inpaint
    side = inpaint.SIDE
    inpaint.run_net(np.zeros((1, 3, side, side), np.float32), np.zeros((1, 1, side, side), np.float32))


def _score(folder, ask, progress, cancelled, tell):
    from .omr import reading
    return reading.recognise(_picture(folder, "in.npy"), progress, cancelled)


def _book(folder, ask, progress, cancelled, tell):
    from .scan import book
    return book.make(ask, progress, cancelled)


JOBS = {"book": _book, "score": _score, "erase": _erase, "wake": _wake, "split": _split, "upscale": _upscale, "mask": _mask, "masks": _masks}
