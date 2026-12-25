"""Прочитать текст и QR-коды с картинки, которую приложили в разговор LOVI AI."""
import threading

from PySide6.QtCore import QObject, Signal

from . import deeds, engine, smart


class Reader(QObject):
    done = Signal(int, str, object, str)        # заказ, текст, QR, ошибка
    step = Signal(int, float, str)

    def __init__(self, host):
        super().__init__(host)
        self.host, self.order, self.then = host, 0, None
        self.stop = threading.Event()
        self.done.connect(self.finished)
        self.step.connect(self.progress)

    def read(self, image, then):
        """then(текст, qr, None[, ошибка]) в главном потоке. Новое чтение отменяет прежнее."""
        self.stop.set()
        self.order += 1
        order, settings, self.then = self.order, dict(self.host.settings), then
        self.stop = stop = threading.Event()
        way = smart.plan(settings)
        server = smart.shared_server(self.host) if way[0] == "smart" else None

        def step(share, caption=""):
            self.step.emit(order, share, caption)

        def job():
            try:
                text = None
                if way[0] == "smart":
                    try:
                        text = deeds.strip(smart.read(engine.pillow(image), way[2], way[3], server, step, stop.is_set))
                    except Exception:           # модель занята или не встала: читаем быстрым движком
                        if stop.is_set():
                            return
                if stop.is_set():
                    return
                if text is None:
                    text, codes = engine.recognize(image, settings, step)
                else:
                    codes = engine.codes(engine.pillow(image))
                self.done.emit(order, text, codes, "")
            except engine.Failed as problem:
                self.done.emit(order, "", [], str(problem))
            except Exception as problem:        # непредвиденное тоже должно дойти до человека
                self.done.emit(order, "", [], f"распознавание сорвалось: {problem}")

        threading.Thread(target=job, daemon=True).start()

    def progress(self, order, share, caption):
        chat = getattr(self.then, "__self__", None)
        if order == self.order and chat is not None:
            chat.status_line.setText(f"{caption} · {share * 100:.0f}%" if share < 1 else caption)

    def finished(self, order, text, codes, error):
        if order != self.order or self.then is None:
            return
        then, self.then = self.then, None
        then(text, codes, None, error) if error else then(text, codes, None)


def shared(host):
    if getattr(host, "screentext", None) is None:
        host.screentext = Reader(host)
    return host.screentext
