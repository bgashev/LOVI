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


def mac_certificates():
    """У собранной под Mac программы нет своих корневых сертификатов: берём набор certifi."""
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())


def run_gallery_dl(args):
    attach_streams()
    sys.argv = ["gallery-dl", *args]
    import gallery_dl
    return gallery_dl.main()


if __name__ == "__main__":
    mac_certificates()
    activate_libs()
    if len(sys.argv) > 3 and sys.argv[1] == "--dock-keeper":      # сторож: вернёт панель задач, если программа упадёт
        from lovi.dock.keeper import watch
        sys.exit(watch(int(sys.argv[2]), int(sys.argv[3])))
    if len(sys.argv) > 2 and sys.argv[1] == "--engine-check":
        attach_streams()
        from lovi.updater import check_engine
        sys.exit(check_engine(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--update-test" and os.environ.get("LOVI_UPDATE_TEST"):
        # проверка на сборке: обновить себя из готового образа и выйти
        attach_streams()
        from lovi.appupdate import install
        install(sys.argv[2])
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--gallery-dl":
        sys.exit(run_gallery_dl(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--probe":
        attach_streams()
        from lovi.prober import serve
        sys.exit(serve())
    if len(sys.argv) > 1 and sys.argv[1] == "--analysis-stay":
        attach_streams()
        from lovi.analysis.apart import stay
        sys.exit(stay())
    if len(sys.argv) > 2 and sys.argv[1] == "--analysis":
        attach_streams()
        from lovi.analysis.apart import serve
        sys.exit(serve(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--listen":
        attach_streams()
        from lovi.llm.hearing import serve
        sys.exit(serve(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--speak":
        attach_streams()
        from lovi.llm.media import speak_child
        sys.exit(speak_child(sys.argv[2]))
    if len(sys.argv) > 1 and sys.argv[1] == "--role-check":        # помощник со своим именем завёлся и видит код программы
        attach_streams()
        print(os.path.basename(sys.executable))
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--voice-check":
        attach_streams()
        import sherpa_onnx  # noqa: F401  озвучка доехала до сборки
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        attach_streams()
        from lovi.selftest import run_selftest
        sys.exit(run_selftest(sys.argv[2]))
    from lovi import scale, store
    if len(sys.argv) > 1 and sys.argv[1] == "--alone-stop":        # удаление программы: убрать то, что живёт без неё
        from lovi import background
        background.retire(b"stop")
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--relight":         # после тихого обновления: вернуть фоновый процесс
        from lovi import background
        background.spawn(True)
        sys.exit(0)
    scale.early(store.load_settings())
    if len(sys.argv) > 1 and sys.argv[1] == "--light":             # LOVI закрыта, остались Dock, виджеты, персонаж
        attach_streams()
        from lovi import background
        sys.exit(background.main())
    from lovi.ui import run
    sys.exit(run())
