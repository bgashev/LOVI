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


def start_flag():
    """Пометка «запуск не дошёл до окна» — для LOVI-Update.exe. Только стандартная библиотека: сама LOVI может быть сломана."""
    base = os.environ.get("LOVI_DATA") or os.path.join(os.environ.get("APPDATA") or "", "LOVI")
    return os.path.join(base, "starting.flag")


def starting():
    if sys.platform == "win32":
        try:
            os.makedirs(os.path.dirname(start_flag()), exist_ok=True)
            with open(start_flag(), "w"):
                pass
        except OSError:
            pass


def started():
    try:
        os.remove(start_flag())
    except OSError:
        pass


def crashed():
    """LOVI упала на запуске: зовём отдельный обновлятор, вдруг уже вышло исправление."""
    helper = os.path.join(os.path.dirname(sys.executable), "LOVI-Update.exe")
    if sys.platform == "win32" and getattr(sys, "frozen", False) and os.path.isfile(helper):
        try:
            import subprocess
            subprocess.Popen([helper, "--crash"], env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"), close_fds=True)
        except OSError:
            pass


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
    if len(sys.argv) > 1 and sys.argv[1] == "--alone-stop":        # удаление программы: убрать то, что живёт без неё
        from lovi import background
        background.retire(b"stop")
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--relight":         # после тихого обновления: вернуть фоновый процесс
        from lovi import background
        background.spawn(True)
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--face-signin":     # камера для входа в Windows по лицу
        from lovi.signin import helper
        sys.exit(helper.main())
    if len(sys.argv) > 2 and sys.argv[1] == "--signin-setup":    # включить или выключить вход (с правами)
        from lovi.signin import setup
        sys.exit(setup.main(sys.argv[2]))
    if len(sys.argv) > 1 and sys.argv[1] == "--locker-keeper":   # сторож Locker: запирает открытое обратно
        from lovi.locker import keeper
        sys.exit(keeper.main())
    if len(sys.argv) > 2 and sys.argv[1] in ("--locker-gate", "--locker-open"):   # окно PIN: запертая программа или файл
        attach_streams()
        from lovi.locker import gate
        sys.exit(gate.main(sys.argv[1:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--light":             # LOVI закрыта, остались Dock, виджеты, персонаж
        attach_streams()
        from lovi import scale, store
        scale.early(store.load_settings())
        from lovi import background
        sys.exit(background.main())
    starting()
    try:
        from lovi import scale, store
        scale.early(store.load_settings())
        from lovi.ui import run
        code = run()
    except Exception:
        crashed()
        raise
    started()
    sys.exit(code)
