"""LOVI — лови видео и фото из соцсетей."""
import os
import sys

from lovi.store import activate_libs


def attach_streams():
    # в .exe без консоли стандартные потоки могут отсутствовать
    for fd, name, mode in ((0, "stdin", "r"), (1, "stdout", "w"), (2, "stderr", "w")):
        if getattr(sys, name) is None:
            try:
                stream = open(fd, mode, encoding="utf-8", errors="replace", buffering=1)
            except OSError:
                stream = open(os.devnull, mode)
            setattr(sys, name, stream)


def run_gallery_dl(args):
    attach_streams()
    sys.argv = ["gallery-dl", *args]
    import gallery_dl
    return gallery_dl.main()


if __name__ == "__main__":
    activate_libs()
    if len(sys.argv) > 1 and sys.argv[1] == "--gallery-dl":
        sys.exit(run_gallery_dl(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--probe":
        attach_streams()
        from lovi.prober import serve
        sys.exit(serve())
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        attach_streams()
        from lovi.selftest import run_selftest
        sys.exit(run_selftest(sys.argv[2]))
    from lovi.ui import run
    sys.exit(run())
