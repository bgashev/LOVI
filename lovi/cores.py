"""Сколько потоков дать тяжёлому счёту (нейросетям), чтобы компьютеру осталось ядро на всё прочее."""
import functools
import os
import sys


@functools.lru_cache(maxsize=None)
def physical() -> int:
    """Настоящие ядра: потоки одного ядра считают не вдвое быстрее."""
    if sys.platform == "win32":
        try:
            import ctypes
            kernel, size = ctypes.windll.kernel32, ctypes.c_ulong(0)
            kernel.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))   # 0: по записи на ядро
            buffer = ctypes.create_string_buffer(size.value)
            if size.value and kernel.GetLogicalProcessorInformationEx(0, buffer, ctypes.byref(size)):
                raw, at, found = buffer.raw, 0, 0
                while at < size.value:
                    step = int.from_bytes(raw[at + 4:at + 8], "little")
                    if not step:
                        break
                    at, found = at + step, found + 1
                if found:
                    return found
        except (OSError, AttributeError, ValueError):
            pass
    return os.cpu_count() or 4


def calm() -> int:
    """Все ядра, кроме одного (на больших процессорах — двух). Не меньше двух там, где они есть."""
    count = physical()
    return max(min(count, 2), count - (2 if count > 4 else 1))
