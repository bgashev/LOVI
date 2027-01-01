"""Где считать нейросети: процессор или видеокарта (DirectML в Windows, CoreML на Mac).

Видеокарта включается в настройках. Скорость обеих проверяется на первых же кусках работы,
дальше остаётся быстрейшая. Любая ошибка видеокарты — тихий переход на процессор."""
import threading
import time

from .. import cores, store

PROVIDERS = (("DmlExecutionProvider", "DirectML"), ("CoreMLExecutionProvider", "CoreML"))
verdicts = {}  # модель → "gpu" или "cpu": что оказалось быстрее
last = {"where": "cpu"}


def enabled() -> bool:
    return bool(store.load_settings().get("gpu"))


def provider():
    """(имя провайдера, как назвать) или None, если ускорять нечем."""
    try:
        import onnxruntime
        have = onnxruntime.get_available_providers()
    except Exception:
        return None
    return next((item for item in PROVIDERS if item[0] in have), None)


class Net:
    """Как InferenceSession (get_inputs и run), но сама выбирает, где считать."""

    def __init__(self, path, make_options, fresh=None, on=None, threads=0):
        self.on, self.threads = on, threads      # своя галочка вместо общей и своё число потоков
        self.path = str(path)
        self.make_options = make_options
        self.lock = threading.Lock()
        self.cpu = self.gpu = None
        self.broken = False
        self.calls = 0
        self.gpu_time = 0.0
        self.new = fresh  # подмена для проверок: new(путь, настройки, на_видеокарте)
        self._cpu()  # сразу: битая модель должна обнаружиться при открытии

    def _create(self, on_gpu):
        options = self.make_options()
        options.intra_op_num_threads = self.threads or cores.calm()
        if on_gpu:
            options.enable_mem_pattern = False  # так требует DirectML
        if self.new:
            return self.new(self.path, options, on_gpu)
        import onnxruntime
        names = ["CPUExecutionProvider"]
        if on_gpu:
            found = provider()
            if not found:
                raise RuntimeError("нет видеокарты для расчётов")
            names.insert(0, found[0])
        return onnxruntime.InferenceSession(self.path, options, providers=names)

    def _cpu(self):
        if self.cpu is None:
            self.cpu = self._create(False)
        return self.cpu

    def get_inputs(self):
        return self._cpu().get_inputs()

    def get_outputs(self):
        return self._cpu().get_outputs()

    def run(self, outputs, feed):
        with self.lock:
            verdict = verdicts.get(self.path)
            if self.broken or verdict == "cpu" or not (self.on or enabled)() or not (self.new or provider()):
                last["where"] = "cpu"
                return self._cpu().run(outputs, feed)
            try:
                if self.gpu is None:
                    self.gpu = self._create(True)
                began = time.perf_counter()
                result = self.gpu.run(outputs, feed)
                spent = time.perf_counter() - began
                if any(getattr(r, "dtype", None) is not None and r.dtype.kind == "f"
                       and not _finite(r) for r in result):
                    raise RuntimeError("видеокарта посчитала мусор")
            except Exception:
                self.broken, self.gpu = True, None
                last["where"] = "cpu"
                return self._cpu().run(outputs, feed)
            last["where"] = "gpu"
            if verdict is None:
                self.calls += 1
                if self.calls == 2:  # первый запуск не в счёт: видеокарта к нему готовится
                    self.gpu_time = spent
                elif self.calls == 3:
                    began = time.perf_counter()
                    result = self._cpu().run(outputs, feed)
                    slower = self.gpu_time >= time.perf_counter() - began
                    verdicts[self.path] = "cpu" if slower else "gpu"
                    if slower:
                        self.gpu = None
            return result


def _finite(values):
    import numpy
    return bool(numpy.isfinite(values).all())
